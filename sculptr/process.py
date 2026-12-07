"""Process liveness, process-lifetime watching, and single-engine locking.

The engine has to answer one question before it may stop a download: did the
client process actually go away, or is its main thread merely busy? Blender only
runs `bpy.app.timers` when the main thread is free, so a heartbeat file can go
stale while Blender is alive and minimized. A file timestamp cannot tell those
apart; an OS process handle can.

Three states, not two:

* `ALIVE`   — the OS says the process is still running.
* `EXITED`  — the OS says the process finished (or the pid was reused).
* `UNKNOWN` — the OS refused to answer (access denied, unsupported platform).

`UNKNOWN` is never treated as death. A blocked, minimized, or unfocused client
is an attached client while it is alive.

Windows details use `ctypes` with explicit signatures: an unsigned `restype`
truncates a 64-bit `HANDLE` to 32 bits, which breaks the retained handle, so
handles are `c_void_p` (Constitution Article X: no third-party dependency).
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ALIVE = "alive"
EXITED = "exited"
UNKNOWN = "unknown"

_STILL_ACTIVE = 259
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_SYNCHRONIZE = 0x00100000
_WAIT_OBJECT_0 = 0x00000000
_WAIT_TIMEOUT = 0x00000102
_WAIT_FAILED = 0xFFFFFFFF
_ERROR_ACCESS_DENIED = 5
_ERROR_INVALID_PARAMETER = 87

# `pidfd_open` syscall numbers by architecture; the glibc wrapper is preferred
# when the loader exports it, these are the fallback for older glibc.
_SYS_PIDFD_OPEN = {
    "x86_64": 434,
    "amd64": 434,
    "aarch64": 283,
    "arm64": 283,
    "i386": 355,
    "i686": 355,
}


def _kernel32():
    import ctypes

    library = ctypes.windll.kernel32
    if getattr(library, "_sculptr_typed", False):
        return library
    library.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_bool, ctypes.c_ulong]
    # HANDLE is pointer-sized: c_ulong would truncate it on 64-bit Windows.
    library.OpenProcess.restype = ctypes.c_void_p
    library.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    library.WaitForSingleObject.restype = ctypes.c_ulong
    library.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
    library.GetExitCodeProcess.restype = ctypes.c_bool
    library.CloseHandle.argtypes = [ctypes.c_void_p]
    library.CloseHandle.restype = ctypes.c_bool
    library.GetLastError.argtypes = []
    library.GetLastError.restype = ctypes.c_ulong
    library._sculptr_typed = True
    return library


def _open_process_handle(pid: int):
    """Retained Windows handle as an integer, or `(None, last_error)` when refused.

    The handle stays a plain int here and is wrapped in `c_void_p` exactly once,
    at the call site. Wrapping it twice makes ctypes raise, which would turn
    every Windows probe into a crash instead of an answer.
    """
    handle = _kernel32().OpenProcess(
        _PROCESS_QUERY_LIMITED_INFORMATION | _SYNCHRONIZE, False, pid
    )
    if handle:
        return int(handle), 0
    return None, int(_kernel32().GetLastError())


def _close_handle(handle) -> None:
    import ctypes

    if handle is None:
        return
    try:
        _kernel32().CloseHandle(ctypes.c_void_p(handle))
    except OSError:
        pass


def _win_state(pid: int) -> str:
    """One-shot Windows state from a handle wait, never from an exit code.

    `GetExitCodeProcess` reports 259 both for "still running" and for a process
    that exited with code 259, so it is ambiguous; the wait is exact.
    """
    import ctypes

    handle, error = _open_process_handle(pid)
    if handle is None:
        if error == _ERROR_ACCESS_DENIED:
            return UNKNOWN
        if error == _ERROR_INVALID_PARAMETER:
            return EXITED
        return UNKNOWN
    try:
        kernel32 = _kernel32()
        result = int(kernel32.WaitForSingleObject(ctypes.c_void_p(handle), 0))
        if result == _WAIT_OBJECT_0:
            return EXITED
        if result == _WAIT_TIMEOUT:
            return ALIVE
        return UNKNOWN
    finally:
        _close_handle(handle)


def _posix_state(pid: int) -> str:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return EXITED
    except PermissionError:
        return ALIVE
    except OSError:
        # EINTR/EINVAL and friends say nothing about liveness.
        return UNKNOWN
    return ALIVE


def _start_identity(pid: int) -> str | None:
    """Kernel start time, used to notice pid reuse where no handle exists."""
    if not sys.platform.startswith("linux"):
        return None
    try:
        fields = Path(f"/proc/{pid}/stat").read_text(encoding="ascii", errors="replace").split()
    except (OSError, ValueError, IndexError):
        return None
    try:
        return fields[21]
    except IndexError:
        return None


def probe(pid: int | None) -> str:
    """Answer `ALIVE` / `EXITED` / `UNKNOWN` for one pid without keeping state."""
    if pid is None:
        return UNKNOWN
    try:
        candidate = int(pid)
    except (TypeError, ValueError):
        return UNKNOWN
    if candidate <= 0:
        return EXITED
    if sys.platform == "win32":
        return _win_state(candidate)
    if sys.platform.startswith("linux"):
        return _posix_state(candidate)
    state = _posix_state(candidate)
    # Without /proc a permission error is not proof of life either.
    return ALIVE if state == ALIVE else UNKNOWN


def process_alive(pid: int | None) -> bool:
    """True unless the OS confirmed the process finished.

    `UNKNOWN` counts as alive: the safe direction keeps a download running
    instead of destroying verified bytes on an unanswered question.
    """
    return probe(pid) != EXITED


# Seconds between 1601-01-01 and 1970-01-01 (134,774 days): the epoch the WOW64
# `GetProcessTimes` forwarder counts creation ticks from, confirmed against a
# spawned process on this machine.
_PROCESS_CREATION_EPOCH_SECONDS = 11_644_473_600.0

# How far after a lock's acquisition moment a holder may still be the holder: the
# process that wrote a lock began before it wrote it, and start-up leaves well
# under this, so a process created later than this is wearing a recycled number.
LOCK_IDENTITY_SLACK_SECONDS = 5.0


def process_creation_time(pid: int | None) -> float | None:
    """The moment a process began, as `time.time()` seconds, or None when refused.

    Liveness alone cannot name a lock's holder: pid numbers are recycled, so an
    unrelated process can wear the number a dead engine wrote. The moment a process
    began is its identity in the same clock the lock recorded, and it answers the
    one question that matters: a process that began AFTER the lock was written
    cannot have written it, so the holder is gone and the pid is a tenant.

    Windows answers from `GetProcessTimes` on a handle opened for the pid; its
    creation ticks run at 100-nanosecond intervals off the epoch that WOW64 names
    as 1601-01-01, so the constant is that epoch's distance from 1970. Linux answers
    from `/proc`: the process's own start ticks plus the machine's uptime place it on
    the wall clock. A refused or unparsable probe answers None -- never a guessed
    moment, and never a reclaim. A creation time the arithmetic places in the future
    is the same refusal: an epoch this OS changed would otherwise read as identity.
    """
    import datetime

    import datetime

    try:
        candidate = int(pid)
    except (TypeError, ValueError):
        return None
    if candidate <= 0:
        return None
    if sys.platform == "win32":
        ticks = _creation_ticks(candidate)
        if ticks is None:
            return None
        seconds = ticks / 1e7 - _PROCESS_CREATION_EPOCH_SECONDS
    elif _proc_exists(candidate):
        started = _posix_creation(candidate)
        if started is None:
            return None
        seconds = started
    else:
        return None
    now = time.time()
    if seconds > now + 300.0:
        return None
    return seconds


def lock_identity(pid: int, acquired_at: float | None) -> tuple[bool, float | None, str]:
    """`(stale, moment the holder began, identity)` for the process a lock recorded.

    The ONE rule the engine and the panel share, so neither can name a different
    owner of one lock: the holder is gone when no process answers the number, or
    when the process that answers it began after the lock was written -- a
    recycled number cannot have written the lock it now wears. A probe the OS
    refuses answers `unknown`, which is not stale: waiting on an unanswered
    question is safe, taking over bytes that may be mid-write is not.
    """
    started = process_creation_time(pid)
    identity = "unknown"
    if started is not None and acquired_at is not None:
        identity = "reused" if started > acquired_at + LOCK_IDENTITY_SLACK_SECONDS else "same"
    return ((not process_alive(pid)) or identity == "reused", started, identity)


def _creation_ticks(pid: int) -> int | None:
    """Raw 100-nanosecond creation ticks from the OS handle, or None."""
    import ctypes

    handle, _error = _open_process_handle(pid)
    if handle is None:
        return None
    values = [(ctypes.c_uint64 * 1)() for _ in range(4)]
    try:
        answered = int(_kernel32().GetProcessTimes(handle, *values))
    except OSError:
        _close_handle(handle)
        return None
    _close_handle(handle)
    if not answered or not values[0][0]:
        return None
    return int(values[0][0])


def _posix_creation(pid: int) -> float | None:
    """Wall-clock moment a Linux process began, from /proc, or None."""
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8") as stream:
            fields = stream.read().split()
        # Field 22 (1-based after the comm field, whose name may contain spaces).
        start_ticks = int(fields[19])
        with open("/proc/uptime", encoding="utf-8") as stream:
            uptime = float(stream.read().split()[0])
    except (OSError, IndexError, ValueError):
        return None
    return time.time() - uptime + start_ticks / 100.0


def _proc_exists(pid: int) -> bool:
    try:
        return Path(f"/proc/{pid}").is_dir()
    except OSError:
        return False


class ProcessWatch:
    """Lifetime monitor for one process, independent of any heartbeat file.

    On Windows the handle is retained, so pid reuse cannot fool it and
    `wait()` blocks on the kernel object instead of polling. On Linux a
    `pidfd` is used when available, otherwise pid plus kernel start identity,
    which detects reuse. Elsewhere the watch degrades to `UNKNOWN`, and callers
    must not treat `UNKNOWN` as death.
    """

    def __init__(self, pid: int | None) -> None:
        self.pid = None if pid is None else int(pid)
        self._handle = None
        self._pidfd: int | None = None
        self._start: str | None = None
        self._closed = False
        if self.pid is None or self.pid <= 0:
            return
        if sys.platform == "win32":
            handle, _ = _open_process_handle(self.pid)
            self._handle = handle
            return
        if sys.platform.startswith("linux"):
            descriptor = _pidfd_open(self.pid)
            if descriptor is not None:
                self._pidfd = descriptor
            else:
                self._start = _start_identity(self.pid)
                if self._start is None:
                    # No /proc entry right now: either already gone or unreadable.
                    self._start = None
            return

    @property
    def supported(self) -> bool:
        """False when this platform cannot distinguish death from ignorance."""
        return self._handle is not None or self._pidfd is not None or self._start is not None

    def state(self) -> str:
        if self.pid is None:
            return UNKNOWN
        if self._closed:
            return UNKNOWN
        if self._handle is not None:
            import ctypes

            kernel32 = _kernel32()
            result = int(kernel32.WaitForSingleObject(ctypes.c_void_p(self._handle), 0))
            if result == _WAIT_OBJECT_0:
                return EXITED
            if result == _WAIT_TIMEOUT:
                return ALIVE
            return UNKNOWN
        if self._pidfd is not None:
            return _pidfd_state(self._pidfd)
        if self._start is not None:
            current = _start_identity(self.pid)
            if current is None:
                return EXITED
            return ALIVE if current == self._start else EXITED
        return probe(self.pid)

    def alive(self) -> bool:
        """True unless the OS confirmed this process finished.

        `UNKNOWN` is not death: a stalled or unfocused UI still owns its
        downloads, so the safe direction is to keep the engine alive.
        """
        return self.state() != EXITED

    def wait(self, timeout: float | None = None) -> bool:
        """Block until the process is confirmed exited; False on timeout."""
        if self.state() == EXITED:
            return True
        if self._handle is not None:
            import ctypes

            kernel32 = _kernel32()
            milliseconds = (
                0xFFFFFFFF if timeout is None else max(0, int(round(timeout * 1000)))
            )
            result = int(
                kernel32.WaitForSingleObject(ctypes.c_void_p(self._handle), milliseconds)
            )
            return result == _WAIT_OBJECT_0
        if self._pidfd is not None:
            return _pidfd_wait(self._pidfd, timeout)
        # Polling fallback: coarse, used only where no kernel object exists.
        import time

        deadline_monotonic = None if timeout is None else time.monotonic() + max(0.0, timeout)
        while self.state() == ALIVE:
            if deadline_monotonic is not None and time.monotonic() >= deadline_monotonic:
                return False
            time.sleep(0.25)
        return self.state() == EXITED

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._handle is not None:
            _close_handle(self._handle)
            self._handle = None
        if self._pidfd is not None:
            try:
                os.close(self._pidfd)
            except OSError:
                pass
            self._pidfd = None

    def __enter__(self) -> "ProcessWatch":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def _pidfd_open(pid: int) -> int | None:
    import ctypes

    try:
        libc = ctypes.CDLL(None, use_errno=True)
    except OSError:
        return None
    try:
        if hasattr(libc, "pidfd_open"):
            libc.pidfd_open.argtypes = [ctypes.c_int, ctypes.c_uint]
            libc.pidfd_open.restype = ctypes.c_int
            descriptor = int(libc.pidfd_open(pid, 0))
        else:
            architecture = (getattr(sys, "machine", "") or "").lower()
            number = _SYS_PIDFD_OPEN.get(architecture)
            if number is None:
                return None
            libc.syscall.restype = ctypes.c_long
            descriptor = int(libc.syscall(number, pid, 0))
    except (OSError, ValueError, TypeError):
        return None
    if descriptor < 0:
        return None
    return descriptor


def _pidfd_state(descriptor: int) -> str:
    import select

    try:
        events = select.poll()
        events.register(descriptor, select.POLLIN)
        return EXITED if events.poll(0) else ALIVE
    except (OSError, ValueError):
        return UNKNOWN


def _pidfd_wait(descriptor: int, timeout: float | None) -> bool:
    import select

    try:
        events = select.poll()
        events.register(descriptor, select.POLLIN)
        milliseconds = -1 if timeout is None else max(0, int(round(timeout * 1000)))
        return bool(events.poll(milliseconds))
    except (OSError, ValueError):
        return False


# Bounded on both axes: a count AND a wall budget, so a hostile filesystem cannot
# turn every journal write into a two-second stall. Backoff doubles to a cap.
_REPLACE_TRIES = max(1, int(os.environ.get("SCULPTR_REPLACE_TRIES", "12")))
_REPLACE_BASE_WAIT = max(0.0, float(os.environ.get("SCULPTR_REPLACE_BASE_WAIT", "0.01")))
_REPLACE_MAX_WAIT = max(0.0, float(os.environ.get("SCULPTR_REPLACE_MAX_WAIT", "0.25")))
_REPLACE_BUDGET = max(0.0, float(os.environ.get("SCULPTR_REPLACE_BUDGET", "2.0")))

# `WinError` numbers, named after Microsoft's system error code tables
# (learn.microsoft.com, System Error Codes 0-499 / 1000-1299 / 1300-1699) so the
# classification below can be read against the documented text.
_ERROR_NOT_SAME_DEVICE = 17  # "The system cannot move the file to a different disk drive."
_ERROR_ALREADY_EXISTS = 183  # "Cannot create a file when that file already exists."
_ERROR_SHARING_VIOLATION = 32  # "The process cannot access the file because it is being used by another process."
_ERROR_LOCK_VIOLATION = 33  # "The process cannot access the file because another process has locked a portion of the file."
_ERROR_WRITE_PROTECT = 19  # "The media is write protected."
_ERROR_HANDLE_DISK_FULL = 39  # "The disk is full."
_ERROR_DISK_FULL = 112  # "There is not enough space on the disk."
_ERROR_NETWORK_ACCESS_DENIED = 65  # "Network access is denied."
_ERROR_PRIVILEGE_NOT_HELD = 1314  # "A required privilege is not held by the client."
# `_ERROR_ACCESS_DENIED = 5` ("Access is denied.") is declared with the process
# liveness codes above and shared here.

# Only these are retried. 32 and 33 name another process -- a handle, or a locked
# byte range -- so another attempt is a different attempt. 5 is included only
# because this repo's own live journal evidence is `[WinError 5] Access is
# denied` on a journal rename whose destination was still open in another
# handle: Python opens files without `FILE_SHARE_DELETE`, and an open that lacks
# it blocks a rename or a delete. The documented text of 5 is ambiguous -- ACLs,
# a read-only attribute and a handle conflict all answer it -- so the retry is
# bounded and, when it runs out, reported as a lock the user can Retry, never
# claimed to be a permission problem.
_SWAP_LOCK_CONFLICT_WINERRORS = frozenset(
    {
        _ERROR_ACCESS_DENIED,
        _ERROR_SHARING_VIOLATION,
        _ERROR_LOCK_VIOLATION,
    }
)

# Codes that name a shortage of space: waiting cannot create space, and the
# reader has to free some, so this is a storage answer -- not a lock answer.
_SWAP_DISK_FULL_WINERRORS = frozenset({_ERROR_DISK_FULL, _ERROR_HANDLE_DISK_FULL})
# Codes that name a missing privilege or a medium that cannot be written: no
# wait in this process changes permissions, and waiting would tell the reader
# that a reader held the record, which is not what happened.
_SWAP_PERMISSION_WINERRORS = frozenset(
    {
        _ERROR_PRIVILEGE_NOT_HELD,
        _ERROR_NETWORK_ACCESS_DENIED,
        _ERROR_WRITE_PROTECT,
    }
)
# What the tables say about the codes that the first pass of this guard treated
# as transient, so the reason can be checked against the documented text rather
# than remembered: 26 is `ERROR_NOT_DOS_DISK` ("The specified disk or diskette
# cannot be accessed."), 112 is `ERROR_DISK_FULL`, 1168 and 1169 are `ERROR_NOT_FOUND`
# ("Element not found.") and `ERROR_NO_MATCH` ("There was no match for the specified
# key in the index."), and 1314 is `ERROR_PRIVILEGE_NOT_HELD` ("A required privilege
# is not held by the client."). None describes a handle conflict; retrying 1314 in
# particular turned a missing privilege into a file-lock stall nothing can Retry.
# 17 (`ERROR_NOT_SAME_DEVICE`) and 183 (`ERROR_ALREADY_EXISTS`) name conditions a
# swap cannot satisfy either, and are neither space nor permission -- they are
# reported as `other`.

_SWAP_ADVICE = {
    "lock": "another process held the name; Retry once it releases it",
    "disk_full": "the volume has no space left; free space and Retry",
    "permission": "this process may not write there; check the folder's permissions and Retry",
    "other": "the name itself cannot carry the swap; Retry after the folder is fixed",
}


class ReplaceRefused(OSError):
    """The OS would not swap a finished temp file onto its name.

    `reason` is the actionable category: `lock` (a handle or a locked range of
    another process, already retried to the documented bound), `disk_full`,
    `permission` (a missing privilege or write-protected medium), or `other`
    (a name that cannot carry the swap). `permanent` answers whether retrying
    could ever help: True for every category except `lock`. Either way the
    destination is untouched -- a failed swap leaves the previous record exactly
    where it was, and the caller's own temp cleanup stays the only deletion in
    the path.
    """

    def __init__(
        self,
        message: str,
        *,
        cause: OSError,
        tries: int,
        waited_seconds: float,
        permanent: bool,
        reason: str,
    ) -> None:
        super().__init__(message)
        self.cause = cause
        self.tries = tries
        self.waited_seconds = waited_seconds
        self.permanent = permanent
        self.reason = reason
        self.winerror = getattr(cause, "winerror", None)


def _swap_reason(code: int | None, error: OSError) -> str:
    """Which answer the reader needs: space, permission, a lock, or the name."""
    if code in _SWAP_DISK_FULL_WINERRORS:
        return "disk_full"
    if code in _SWAP_PERMISSION_WINERRORS:
        return "permission"
    if code is None and isinstance(error, PermissionError):
        # No `WinError` to read (a POSIX errno): EACCES/EPERM name permission.
        return "permission"
    if code in _SWAP_LOCK_CONFLICT_WINERRORS:
        return "lock"
    return "other"


def _replace_retryable(error: OSError) -> bool:
    """Would another attempt be a different attempt, or the same refusal again?"""
    return getattr(error, "winerror", None) in _SWAP_LOCK_CONFLICT_WINERRORS


def replace_atomic(
    temporary: os.PathLike[str] | str,
    destination: os.PathLike[str] | str,
    *,
    tries: int | None = None,
    budget: float | None = None,
) -> None:
    """Rename a finished temp file onto its target, tolerating Windows readers.

    On Windows a rename fails while another handle has the destination open --
    even a read-only one, because Python opens files without `FILE_SHARE_DELETE`.
    A download journal must not lose a checkpoint because the UI was reading the
    same record, so the swap is retried with doubling backoff inside a documented
    count and a documented wall (`_REPLACE_TRIES`, `_REPLACE_BUDGET`,
    overridable from the environment) and reported after that. Only the refusals
    that name another process waiting (`_SWAP_LOCK_CONFLICT_WINERRORS`) are
    retried: a shortage of space, a missing privilege or a name that cannot
    carry the swap raises on the first attempt, because waiting over those turns
    a permanent failure into a stall no button can fix and would blame it on a
    file lock that never existed. The destination is never removed, so the record
    already on disk survives, and the raise is a `ReplaceRefused` that carries
    the cause, the tries and waiting spent, and the reason the reader acts on.
    """
    attempts = _REPLACE_TRIES if tries is None else max(1, int(tries))
    wall = _REPLACE_BUDGET if budget is None else max(0.0, float(budget))
    deadline = time.monotonic() + wall
    waited = 0.0
    last: OSError | None = None
    for attempt in range(attempts):
        try:
            os.replace(temporary, destination)
            return
        except OSError as error:
            last = error
            if not _replace_retryable(error):
                break
            if attempt + 1 >= attempts:
                break
            wait = min(_REPLACE_MAX_WAIT, _REPLACE_BASE_WAIT * (2**attempt))
            if wait <= 0.0 or time.monotonic() + wait > deadline:
                break
            time.sleep(wait)
            waited += wait
    assert last is not None
    code = getattr(last, "winerror", None)
    reason = _swap_reason(code, last)
    permanent = reason != "lock"
    spent = "on the first attempt, without waiting" if permanent else f"after {attempt + 1} attempts and {waited:.3f}s of waiting"
    raise ReplaceRefused(
        f"Could not swap {destination!r}: {last} "
        f"({_SWAP_ADVICE[reason]}) {spent}",
        cause=last,
        tries=attempt + 1,
        waited_seconds=waited,
        permanent=permanent,
        reason=reason,
    ) from last


class EngineAlreadyRunning(RuntimeError):
    def __init__(self, pid: int) -> None:
        super().__init__(
            f"SculptR engine already owns this models directory (pid {pid}); "
            "refusing to start a second engine that would write the same checkpoints"
        )
        self.pid = pid


class EngineLock:
    """Advisory exclusive lock held for the lifetime of one engine process.

    The OS releases the lock when the handle closes, including on a hard crash,
    so there is no stale-lock recovery to get wrong. The holder pid is written to
    a sidecar file that is *not* locked: on Windows a locked byte range also
    refuses reads from other processes, so reporting the pid from the lock file
    itself would always yield 0 and the rejected start could name nobody.

    Release deliberately does not unlink: a session or lock must never disappear
    while a worker might still write to it.
    """

    def __init__(self, path: os.PathLike[str] | str) -> None:
        self.path = Path(path)
        self.pid_path = Path(f"{self.path}.pid")
        self._stream = None

    def acquire(self) -> "EngineLock":
        if self._stream is not None:
            return self
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # "a+" never truncates: a competing holder keeps its content readable.
        stream = self.path.open("a+", encoding="utf-8")
        try:
            _lock_file(stream)
        except OSError:
            holder = _holder_pid(self.pid_path)
            stream.close()
            raise EngineAlreadyRunning(holder) from None
        stream.seek(0)
        stream.truncate()
        stream.write(f"{os.getpid()}\n")
        stream.flush()
        os.fsync(stream.fileno())
        self._stream = stream
        self._record_holder()
        return self

    def _record_holder(self) -> None:
        """Publish the holder pid where a loser can read it without touching the lock.

        Informational only: the byte lock is the authority, so a failure here must
        not stop an engine that is otherwise free to run.
        """
        try:
            temporary = Path(f"{self.pid_path}.tmp")
            with temporary.open("w", encoding="utf-8") as stream:
                stream.write(f"{os.getpid()}\n")
                stream.flush()
                os.fsync(stream.fileno())
            # Informational, and the engine is already holding the real lock: a
            # hostile filesystem may not cost this path the full swap budget.
            replace_atomic(temporary, self.pid_path, tries=2, budget=0.05)
        except OSError:
            pass

    def release(self) -> None:
        stream = self._stream
        self._stream = None
        if stream is None:
            return
        try:
            _unlock_file(stream)
        except OSError:
            pass
        try:
            stream.close()
        except OSError:
            pass

    @property
    def acquired(self) -> bool:
        """Whether this lock holds an active stream."""
        return self._stream is not None

    @property
    def _acquired(self) -> bool:
        """Alias for acquired, used by tests that check the internal flag."""
        return self.acquired

    def __enter__(self) -> "EngineLock":
        return self.acquire()

    def __exit__(self, *_: object) -> None:
        self.release()


def _lock_file(stream) -> None:
    # msvcrt.locking locks at the *current* file position. The file is opened
    # "a+", so the position is end-of-file and differs per holder: two processes
    # would lock different bytes and both believe they own the engine. Lock one
    # byte at offset 0 in every process instead.
    stream.seek(0)
    stream.flush()
    descriptor = stream.fileno()
    if sys.platform == "win32":
        import msvcrt

        msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
        return
    import fcntl

    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock_file(stream) -> None:
    stream.seek(0)
    descriptor = stream.fileno()
    if sys.platform == "win32":
        import msvcrt

        msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
        return
    import fcntl

    fcntl.flock(descriptor, fcntl.LOCK_UN)


def _holder_pid(path: Path) -> int:
    """The pid the last holder published. 0 when nothing was readable."""
    try:
        return int(path.read_text(encoding="utf-8").strip() or 0)
    except (OSError, ValueError):
        return 0


# Windows idle timer: a locked screen or an idle power plan can put the machine to
# sleep in the middle of a multi-gigabyte download. `ES_SYSTEM_REQUIRED` is a
# per-thread request, so a download thread that dies releases it automatically;
# callers still release explicitly on pause, finish, and failure.
_ES_CONTINUOUS = 0x80000000
_ES_SYSTEM_REQUIRED = 0x00000001


def set_idle_inhibition(enabled: bool) -> bool:
    """Ask Windows not to sleep while a transfer runs. Non-Windows: no-op.

    Returns the state the OS actually applied, so a caller can log when the
    request is unsupported instead of claiming protection it does not have.
    """
    if sys.platform != "win32":
        return False
    import ctypes

    try:
        library = ctypes.windll.kernel32
        setter = library.SetThreadExecutionState
        setter.argtypes = [ctypes.c_uint]
        setter.restype = ctypes.c_uint
        flags = _ES_CONTINUOUS | (_ES_SYSTEM_REQUIRED if enabled else 0)
        return bool(setter(flags))
    except (AttributeError, OSError, ValueError):
        return False

