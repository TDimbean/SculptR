"""Process and file-IPC bridge between Blender and SculptR's engine.

Blender is a *client* of the download engine, never its scheduler. That rule
shapes this module:

* `snapshot()` only observes. It starts nothing, retires nothing, and reconfigures
  nothing, because Blender polls it several times a second and a poll must never
  interrupt a transfer.
* Lifecycle belongs to explicit calls: `configure()` (first start or a deliberate
  model-root change) and `recover()` (restart after the old process is *confirmed*
  gone). Both own their own backoff.
* There is no long-lived Blender heartbeat thread. The engine judges client
  lifetime from the client process id, and the UI writes a heartbeat only as
  rate-limited telemetry so a stalled UI can be reported without being killed.
* What the user asked for is recorded durably *before* a command file is written.
  `<models root>/.sculptr/downloads/intent/` survives Blender closing, so the
  next engine can resume the same logical transfer instead of replaying IPC.

Evidence outlives the session. Logs, engine stdout, and terminal job states live
under `<models root>/.sculptr/{logs,jobs}/` instead of inside the disposable
session directory, so a crash or a restart cannot delete the records needed to
explain it.
"""

from __future__ import annotations

import atexit
import json
import os
import platform
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import uuid
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any
from .runtime import RUNNER_MODEL_ID, journal_entries, runner_root
from .runtime_manifest import PROFILES as RUNNER_PROFILES
from .runtime_manifest import platform_key
from .readiness import readiness_for_store
# The workflow registry is the same declarative graph the Models tab draws, so
# the client reads the plan the engine will act on rather than restating it.
from .workflow import aggregate as workflow_aggregate, component_state as workflow_component_state, stage_registry as workflow_stage_registry

from .catalog import get_model
from .diagnostics import DEFAULT_BACKUPS, DEFAULT_LOG_BYTES, DiagnosticsLog, redact, rotate_if_needed
from .process import EXITED, probe, process_alive, lock_identity
from .transfers import (
    ACTIVE,
    DISCARDED,
    DISCARDED_STATE,
    IntentJournal,
    JournalError,
    PAUSED,
    PAUSED_STATE,
    QUEUED,
    RESUMABLE_STATES,
    REQUESTED,
    VERIFYING,
    WAITING,
    merged_records,
)
# One authority for "this transfer identity is gone": the engine already decides
# which records the user's current pins supersede, and a job state of a superseded
# identity must not answer a card in the bridge's place.
from .engine.storage import superseded as _transfer_superseded

SCHEMA_VERSION = 1
ALLOWED_ACTIONS = frozenset(
    {
        "check_model",
        "download_model",
        "generate",
        "repaint_texture",
        "enhance_detail",
        "clear_cache",
        "shutdown",
        # Mirrors engine/protocol.py ALLOWED_ACTIONS: the client refuses the
        # same set the engine accepts, so a stale panel cannot queue a runner
        # action the engine would then mis-validate.
        "runtime_install",
        "runtime_repair",
        "runtime_update",
        "runtime_uninstall",
        "runtime_health",
        "runtime_status",
        # Storage cleanup is a request the user makes through the panel, and the
        # engine mirrors the same action name: the client refuses what the engine
        # refuses, including a manual apply that carries no user confirmation.
        "storage_cleanup",
        # Component removal and transport lifetime, mirroring engine/protocol.py:
        # the client refuses what the engine refuses, so a stale panel cannot
        # queue an action the engine would then mis-validate.
        "component_remove",
        "transport_finalize",
    }
)
_BOOTSTRAP = (
    "import runpy,sys;"
    "sys.path.insert(0,sys.argv.pop(1));"
    "runpy.run_module('sculptr.engine',run_name='__main__')"
)
_RESERVED_COMMAND_FIELDS = frozenset({"schema", "session", "job_id", "action", "created_at"})
_JOB_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
# The keys a storage-cleanup request carries inside `payload`; protocol.py types
# the same names, so a request that spells one of them wrongly is refused there
# rather than silently downgraded to "automatic, preview".
_CLEANUP_PAYLOAD_KEYS = frozenset({"tier", "decision", "models_directory", "user_confirmed"})
# The keys a component-removal and transport request carry inside `payload`,
# mirroring engine/protocol.py's own typing of the same names.
_COMPONENT_PAYLOAD_KEYS = frozenset({"component_id", "enabled", "user_confirmed"})
_TRANSPORT_PAYLOAD_KEYS = frozenset({"job_id", "directory", "decision", "import_state", "detail"})
# The provisioning actions mirror engine/daemon.py's own PROVISIONING_ACTIONS:
# these are the requests that must take the runner install lock, so these are the
# requests a held lock can make this one wait. Naming them here rather than
# inferring "some job is running" is what lets the Tasks queue answer "waiting for
# the install lock held by process 15192 (job 5b2b…, since 17:19)" instead of the
# dead end the user could not escape.
_PROVISIONING_ACTIONS = frozenset(
    {"runtime_install", "runtime_repair", "runtime_update", "runtime_uninstall"}
)
# The steps whose engine code has no cancel checkpoint: the archive unpack and the
# worker-environment build run as whole steps (an extraction of a 2 GB archive, an
# installer subprocess), so a Cancel cannot enter them -- it takes effect when the
# step ends. Every other phase (the transfer's chunks, the per-artifact verification)
# consults the cancel signal, so there the worker stops on its next check. The list
# mirrors engine/runtime_setup.py's own reported phases.
_DEFERRED_CANCEL_PHASES = frozenset({"unpacking", "installing", "uninstalling"})


def _lock_acquired_label(acquired_at: Any) -> str:
    """When a lock was taken, in the reader's clock, or why that is unknown."""
    if not isinstance(acquired_at, (int, float)) or isinstance(acquired_at, bool):
        return "an unknown moment"
    return time.strftime("%H:%M", time.localtime(acquired_at))

# Rate limit for the client heartbeat written from UI calls. It is telemetry for
# "the UI looks stalled" logging, and the engine ignores it when deciding to quit.
BRIDGE_HEARTBEAT_INTERVAL = float(os.environ.get("SCULPTR_BRIDGE_HEARTBEAT", "2.0"))
# The sampler writes its document about once a second; an age past this means the
# thread stopped rather than the panel being between writes, and the panel says
# which of the two it is looking at.
RESOURCES_STALE_SECONDS = float(os.environ.get("SCULPTR_RESOURCES_STALE", "15.0"))
SHUTDOWN_GRACE_SECONDS = float(os.environ.get("SCULPTR_SHUTDOWN_GRACE", "10.0"))
# The grace the engine is ASKED for when the request comes from a deadline that
# belongs to Blender's main thread: a live drain budget equal to the wait the
# client performs is the arithmetic that made every stop time out (the bridge
# log recorded `shutdown_grace_exceeded grace=10.000`, then terminate + wait +
# kill + wait, i.e. up to ~14 seconds of a frozen interface beside an engine
# that looked healthy). The engine settles inside the smaller window it was
# handed -- exit record, paused transfers and flushed writers all still run, a
# worker that does not settle is named in `workers_abandoned` -- so the client
# sees an exit instead of a timeout, and a disable pays a bounded budget.
SHUTDOWN_REQUEST_GRACE_SECONDS = float(os.environ.get("SCULPTR_SHUTDOWN_REQUEST_GRACE", "4.0"))
DISABLE_SHUTDOWN_GRACE_SECONDS = float(os.environ.get("SCULPTR_DISABLE_SHUTDOWN_GRACE", "1.5"))
# The wait covers the grace the engine was handed plus the moment it writes the
# exit record; anything beyond that is a shutdown that must be terminated.
BRIDGE_SHUTDOWN_WAIT_SECONDS = SHUTDOWN_REQUEST_GRACE_SECONDS + 2.0
# An engine that dies again within this window is crash-looping; restarting it
# every poll would burn CPU and hide the original failure.
RESTART_BACKOFF_SECONDS = float(os.environ.get("SCULPTR_ENGINE_RESTART_BACKOFF", "5.0"))

# `paused` is terminal for a *job* but the transfer behind it stays resumable.
ACTIVE_STATUSES = frozenset(
    {"queued", "checking", "downloading", "retrying", "waiting", "verifying", "running"}
)
TERMINAL_STATUSES = frozenset(
    {"cancelled", "completed", "failed", "installed", "not_downloaded", "invalid", "paused"}
)
# Two durable transfer states settle a transaction: nothing about it can still
# advance, so its job rows are history and a row may only state the settled words.
_SETTLED_TRANSFER_STATES = frozenset({"installed", DISCARDED_STATE})
# The row vocabulary for a settled transfer: `cancelled` is what a discarded
# transaction already answers elsewhere in this panel.
_SETTLED_ROW_STATUS = {"installed": "installed", DISCARDED_STATE: "cancelled"}
_TRANSFER_MODEL_STATUS = {
    QUEUED: "queued",
    ACTIVE: "downloading",
    "retrying": "retrying",
    WAITING: "waiting",
    VERIFYING: "verifying",
    PAUSED_STATE: "paused",
    "failed": "failed",
    DISCARDED_STATE: "cancelled",
}
_INTERRUPTED_MESSAGE = "Engine stopped before this job finished; saved bytes resume automatically"


def logs_directory(model_root: str | os.PathLike[str]) -> Path:
    return Path(model_root) / ".sculptr" / "logs"


def jobs_directory(model_root: str | os.PathLike[str]) -> Path:
    return Path(model_root) / ".sculptr" / "jobs"


def _atomic_json(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")
    try:
        with temporary.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream, ensure_ascii=False, separators=(",", ":"))
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _volume_bytes(root: Path | None) -> dict[str, int]:
    """The volume's total and free bytes, from one OS call, or empty when unknown.

    The engine measures the tree it owns; the capacity of the volume under it needs
    no tree walk — `shutil.disk_usage` answers it in microseconds. Keeping that half
    of the answer on the bridge is what lets the panel state the volume separately
    even in a session where no engine measured the bytes yet, and it keeps the two
    questions from collapsing into the one misleading number the old line printed.
    """
    if not root:
        return {}
    try:
        usage = shutil.disk_usage(str(root))
    except OSError:
        return {}
    return {"total": int(usage.total), "free": int(usage.free)}


class BridgeClient:
    """Own one isolated engine process and its nonce-scoped session.

    Only `configure`, `recover`, and `stop` change lifecycle. `snapshot` reads,
    and durable transfer records — not the live session — decide what progress
    the UI can show when no engine exists.
    """

    def __init__(self, project_root: str | os.PathLike[str] | None = None) -> None:
        self._project_root = Path(project_root or Path(__file__).resolve().parents[1]).resolve()
        self._lock = threading.RLock()
        self._process: subprocess.Popen[bytes] | None = None
        self._log_stream: Any = None
        self._model_root: Path | None = None
        self._configured_root: Path | None = None
        self._session: Path | None = None
        # The hub never asks the user to accept a license, so it always asserts
        # authorization on the transfer intents and commands. The engine keeps
        # the field as a protocol invariant and can only refuse a hand-written
        # command that omits it; nothing reachable from the UI can be refused.
        self._license_authorized = True
        self._keep_system_awake = True
        self._pending: dict[str, dict[str, Any]] = {}
        self._failure: dict[str, Any] | None = None
        self._log: DiagnosticsLog | None = None
        self._intents: IntentJournal | None = None
        self._archive: dict[str, dict[str, Any]] = {}
        self._archive_stamps: dict[str, float] = {}
        self._engine_started_at: float | None = None
        self._restart_blocked_until: float | None = None
        self._heartbeat_written_at = 0.0
        self._transfers_read_at = 0.0
        self._transfers_cache: list[dict[str, Any]] = []
        self._transfers_current: dict[str, str] = {}
        # The current durable record per model when its transfer is settled
        # (`installed`/`discarded`): no job row of such an identity may answer a row.
        self._transfers_settled: dict[str, dict[str, Any]] = {}
        # The merged records depend on engine liveness, so a cache hit must not
        # cross an engine start or exit.
        self._transfers_alive = True
        # Readiness is a fact about the store and the recorded runner state, not
        # about the jobs; answered once per poll window and handed to every
        # consumer, so nothing downstream recomputes it.
        self._readiness_read_at = 0.0
        self._readiness_cache: tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]] = ({}, {})
        self._shutdown_done = False

    def __enter__(self) -> "BridgeClient":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Ensure cleanup when used as a context manager."""
        self.shutdown_once("__exit__")

    def shutdown_once(self, reason: str, *, grace: float | None = None) -> None:
        """Retire the session at most once, so a destructor cannot redo it.

        A destructor runs whenever the last reference to the client goes away,
        and Blender drops that reference while it tears its interpreter down at
        quit: clearing the `sculptr.bridge` module deallocates `_CLIENT`, and
        `__del__` then executes inside a finalizing interpreter whose C state is
        already partly gone. `%TEMP%\blender.crash.txt` recorded exactly that --
        `EXCEPTION_ACCESS_VIOLATION` in `python313.dll` with the Python backtrace
        `__del__` -> `stop` -> `_log_event` -> `event` -> `_emit`, faulting at
        `diagnostics.py:111`, the `datetime.now()` stamp of a second shutdown log.
        Real shutdown belongs to an explicit call (`unregister()` at quit, or
        `stop()` from an operator); the destructor is only a safety net, and this
        flag is what makes the net fire once instead of crashing at teardown.
        """
        if self._shutdown_done:
            return
        self._shutdown_done = True
        try:
            self.stop(reason, grace=grace)
        except Exception:
            pass

    def __del__(self):
        """Retire the session when nothing else retired it, once only."""
        self.shutdown_once("__del__")

    @property
    def model_root(self) -> Path | None:
        return self._model_root

    def _inhibit_sleep(self) -> None:
        """Prevent system sleep while transfers are active.
        
        On Windows: call SetThreadExecutionState with ES_SYSTEM_REQUIRED
        On Linux: use D-Bus to inhibit idle on session bus
        On other platforms: no-op but documented for consistency
        """
        if sys.platform == "win32":
            try:
                import ctypes
                kernel32 = ctypes.windll.kernel32
                # ES_SYSTEM_REQUIRED (0x1) prevents system from sleeping
                # SRES_CONTINUOUS (0x2) keeps the flag set after return
                result = kernel32.SetThreadExecutionState(
                    0x00000001 | 0x00000002
                )
                if not result:
                    self._log_event("sleep_inhibit_failed", error="SetThreadExecutionState failed")
            except Exception as e:
                self._log_event("sleep_inhibit_failed", error=str(e))
        elif sys.platform.startswith("linux"):
            try:
                import dbus
                bus = dbus.SystemBus()
                # Inhibit idle on GNOME/Unity/etc. desktop environments
                result = bus.call(
                    "org.freedesktop.Desktop" ".Inhibit",
                    None,  # application_name
                    "SculptR download",  # application_id
                    "Downloading model",  # reason
                    2  # inhibitor_type: IDLE_INHIBIT (value 2)
                )
                if not result:
                    self._log_event("sleep_inhibit_failed", error="D-Bus inhibit failed")
            except Exception as e:
                self._log_event("sleep_inhibit_failed", error=str(e))
        else:
            # Other platforms: no implementation needed
            pass

    @property
    def configured_root(self) -> Path | None:
        """The root the user last chose, even while no engine is running."""
        return self._configured_root or self._model_root

    @property
    def session(self) -> Path | None:
        return self._session

    @property
    def engine_pid(self) -> int | None:
        process = self._process
        return None if process is None else process.pid

    @property
    def failure(self) -> dict[str, Any] | None:
        return self._failure

    @property
    def log_path(self) -> Path | None:
        root = self._model_root or self._configured_root
        return None if root is None else logs_directory(root) / "engine.log"

    def configure(
        self,
        model_root: str | os.PathLike[str],
        license_authorized: bool = True,
        *,
        keep_system_awake: bool = True,
    ) -> "BridgeClient":
        """Explicit lifecycle entry: first start, or a deliberate root change.

        Changing the models root while bytes are still being written is refused:
        the session, the lock, and the journal all belong to the old root, and
        moving them mid-transfer is how a download loses its progress. The user
        pauses or discards first.
        """
        if not str(model_root).strip():
            raise ValueError("Model directory is required")

        root = Path(model_root).expanduser().resolve()
        with self._lock:
            # Close any existing log stream before reconfiguring so temp
            # directory cleanup can succeed.
            if self._log_stream is not None:
                try:
                    self._log_stream.close()
                except Exception:
                    pass
                self._log_stream = None
            self._license_authorized = bool(license_authorized)
            self._keep_system_awake = bool(keep_system_awake)
            if root == self._model_root and self._is_running():
                self._configured_root = root
                self._write_heartbeat()
                return self

            same_root = root == self._model_root
            if same_root:
                # Reached only when the engine process ended. Say why, keep the
                # evidence, and restart at most once instead of resetting.
                self._note_engine_exit()
                if self._restart_is_throttled():
                    return self
            elif self._model_root is not None:
                if self.has_busy_work():
                    # Refused: nothing about the current root is touched, so the
                    # unfinished transfers still resume from their own journal.
                    raise RuntimeError(
                        "A download is still running. Pause or cancel it before "
                        "changing the models folder."
                    )
            if same_root:
                self._retire(reason="engine_exit")
            else:
                self._retire(reason="model_root_changed")
                # The failure belongs to the old engine; the job archive stays, so
                # the user can still read what happened to earlier transfers.
                self._failure = None
                self._archive_stamps.clear()

            if root.exists() and not root.is_dir():
                raise NotADirectoryError(root)
            root.mkdir(parents=True, exist_ok=True)
            self._model_root = root
            self._configured_root = root
            self._log = DiagnosticsLog(logs_directory(root) / "bridge.log")
            self._intents = IntentJournal(root)
            self._session = self._new_session(root)
            # A live session re-opens the right to a shutdown: the flag tracks
            # "this session was retired", not "this client ever stopped".
            self._shutdown_done = False
            self._pending.clear()
            self._transfers_cache = []
            self._transfers_current = {}
            self._transfers_settled = {}
            self._transfers_alive = True
            self._log.bind(session=self._session.name, pid=os.getpid())
            self._log.event(
                "bridge_session",
                model_root=str(root),
                previous_failure=None if self._failure is None else self._failure.get("reason"),
            )
            self._inhibit_sleep()
            self._start()
            self._engine_started_at = time.monotonic()
            self._restart_blocked_until = None
            self._write_heartbeat(force=True)
            return self

    def recover(self, *, reason: str = "user_recovery") -> dict[str, Any]:
        """Restart deliberately, and only after the old process is confirmed gone.

        `probe()` answers `unknown` when we cannot verify a process; that is not
        proof of death, and starting a second engine against the same models root
        would give two writers to one journal. So recovery refuses until it sees
        `exited`, and otherwise reports what it is waiting for.
        """
        with self._lock:
            root = self._configured_root or self._model_root
            if root is None:
                raise RuntimeError("Configure a model directory first")
            process = self._process
            if process is not None:
                state = probe(process.pid)
                if state != EXITED:
                    self._log_event("recovery_deferred", process_state=state, pid=process.pid)
                    return {
                        "started": False,
                        "reason": "engine_not_confirmed_dead",
                        "process_state": state,
                        "engine_pid": process.pid,
                    }
            if self._restart_is_throttled():
                retry_in = max(0.0, (self._restart_blocked_until or 0.0) - time.monotonic())
                return {
                    "started": False,
                    "reason": "restart_backoff",
                    "retry_in_seconds": round(retry_in, 1),
                }
            self._failure = None
            self._restart_blocked_until = None
            try:
                self.configure(root, self._license_authorized, keep_system_awake=self._keep_system_awake)
            except (OSError, ValueError, RuntimeError) as error:
                # `RuntimeError` is the deliberate refusal to move the root while a
                # download is running: report it as a reason, never as a traceback.
                self._log_event("recovery_failed", message=str(error))
                return {"started": False, "reason": "start_failed", "message": str(error)}
            self._log_event("engine_recovered", reason=reason, pid=self.engine_pid)
            return {"started": True, "engine_pid": self.engine_pid, "reason": reason}

    def submit(self, action: str, payload: Mapping[str, Any] | None = None) -> str:
        if action not in ALLOWED_ACTIONS or action == "shutdown":
            raise ValueError(f"Unsupported action: {action}")
        if payload is not None and not isinstance(payload, Mapping):
            raise TypeError("Payload must be a mapping")

        values = dict(payload or {})
        if _RESERVED_COMMAND_FIELDS.intersection(values):
            raise ValueError("Payload contains reserved command fields")
        with self._lock:
            self._require_session()
            self._ensure_running()
            identity = _job_identity(values)
            duplicate = self._duplicate_job(action, identity)
            if duplicate is not None:
                # A repeated panel refresh must not queue a second job for the
                # same model, nor restart the engine behind a live download.
                self._log_event("submit_duplicate", action=action, job=duplicate, **identity)
                self._write_heartbeat()
                return duplicate
            job_id = uuid.uuid4().hex
            command = self._base_command(job_id, action)
            command.update(values)
            if action == "download_model":
                command["license_authorized"] = self._license_authorized
                intent = self._record_intent(str(identity.get("model_id") or ""))
                if intent:
                    # Intent is durable *before* the command exists: if Blender
                    # dies mid-submit, the next engine still knows what was asked.
                    command["transfer_id"] = intent["transfer_id"]
            if action.startswith("runtime_"):
                # A runner action states the transaction it owns: which workers
                # it provisions. Nothing else travels -- an older build also put
                # an acceptance and a place in this payload, and this narrowing
                # is what drops them, so no older decision can be revived here.
                declaration = dict(values.get("payload") or {})
                if "profiles" in values:
                    declaration["profiles"] = values["profiles"]
                command["payload"] = {
                    "profiles": [str(name) for name in (declaration.get("profiles") or ())],
                }
                if action == "runtime_install":
                    intent = self._record_runner_intent(command["payload"])
                    if intent:
                        # Durable before the command file exists: if Blender dies
                        # mid-click, the next engine still knows what was asked.
                        command["transfer_id"] = intent["transfer_id"]
            if action == "storage_cleanup":
                # The cleanup request travels as a payload, exactly as the runner
                # transaction does. It used to travel flat: `command.update(values)`
                # left `tier`/`decision` beside `action`, protocol.py typed the
                # missing payload as the defaults, and the engine then answered
                # every request as "automatic, preview" -- which is why the panel's
                # Apply button kept reporting `Cleanup would free N file(s) ...;
                # nothing removed` (the live engine log recorded `storage_cleanup_preview`
                # for every cleanup job, never `storage_cleanup_applied`) and why
                # the rebuildable tier the user was offered could never act.
                payload = {key: values[key] for key in _CLEANUP_PAYLOAD_KEYS if key in values}
                if "payload" in values and isinstance(values["payload"], Mapping):
                    payload.update(dict(values["payload"]))
                command["payload"] = payload
            if action == "component_remove":
                command["payload"] = {
                    key: values[key] for key in _COMPONENT_PAYLOAD_KEYS if key in values
                }
                if "payload" in values and isinstance(values["payload"], Mapping):
                    command["payload"].update(
                        {
                            key: candidate
                            for key, candidate in values["payload"].items()
                            if key in _COMPONENT_PAYLOAD_KEYS
                        }
                    )
            if action == "transport_finalize":
                command["payload"] = {
                    key: values[key] for key in _TRANSPORT_PAYLOAD_KEYS if key in values
                }
                if "payload" in values and isinstance(values["payload"], Mapping):
                    command["payload"].update(
                        {
                            key: candidate
                            for key, candidate in values["payload"].items()
                            if key in _TRANSPORT_PAYLOAD_KEYS
                        }
                    )
            _atomic_json(self._session / "commands" / f"{job_id}.json", command)
            self._pending[job_id] = {
                "job_id": job_id,
                "action": action,
                "status": "queued",
                "progress": 0.0,
                "message": "Queued",
                **identity,
            }
            self._log_event("submit", action=action, job=job_id, **identity)
            self._write_heartbeat()
            return job_id

    def cancel(self, job_id: str) -> dict[str, Any]:
        """Ask the engine to stop THIS job, identified by its exact id.

        Two channels, one meaning: the signal file is what a worker that has
        already started checks cooperatively, and dropping the client's own
        pending entry is what makes a request that has not started vanish from
        the queue immediately, before the engine's next sweep confirms it with a
        terminal Cancelled state. Nothing installed is removed and no committed
        byte is discarded by either — a cancelled download keeps its resumable
        data, which is what the engine's own `_record_cancel` answers with.

        The answer names the job and how it was found, so the operator can
        report the control's effect rather than assume it.
        """
        if not _valid_job_id(job_id):
            raise ValueError("Invalid job id")
        with self._lock:
            self._require_session()
            pending = self._pending.pop(job_id, None)
            live = self._live_states().get(job_id) or {}
            _atomic_json(
                self._session / "signals" / f"{job_id}.cancel",
                {"schema": SCHEMA_VERSION, "job_id": job_id, "created_at": time.time()},
            )
            self._log_event("cancel_requested", job=job_id)
            self._write_heartbeat()
            return {
                "job_id": job_id,
                "queued": pending is not None,
                "action": str((pending or live).get("action") or ""),
                "state": str(live.get("status") or (pending or {}).get("status") or ""),
            }

    def pause_transfer(self, transfer_id_value: str) -> dict[str, Any]:
        """Ask the engine to stop writing soon, keeping every committed byte."""
        return self._set_intent_request(transfer_id_value, PAUSED, "transfer_pause")

    def resume_transfer(self, transfer_id_value: str) -> dict[str, Any]:
        """Re-request a paused transfer, through the channel that owns it.

        With a running engine this enqueues a job carrying the same transfer id;
        without one the intent is enough, because the next engine resumes from the
        journal on startup. The channel matters and is not a formality: the runner
        transfer is provisioning, so a Resume that submitted `download_model` with
        model id `runner` asked the catalog for a model nobody has and failed as
        "Unknown model: runner" — the pressed button that did nothing. Provisioning
        re-checks what is already installed, so re-asking costs a read when the
        bytes are already in place.
        """
        with self._lock:
            record = self._set_intent_request(transfer_id_value, REQUESTED, "transfer_resume")
            model_id = str(record.get("model_id") or "")
            if self._is_running() and model_id:
                action = "runtime_install" if model_id == RUNNER_MODEL_ID else "download_model"
                payload = (
                    {"profiles": list(RUNNER_PROFILES)}
                    if model_id == RUNNER_MODEL_ID
                    else {"model_id": model_id, "transfer_id": transfer_id_value}
                )
                try:
                    job_id = self.submit(action, payload)
                    record["job_id"] = job_id
                except (OSError, RuntimeError, ValueError) as error:
                    self._log_event(
                        "transfer_resume_deferred",
                        transfer=transfer_id_value,
                        message=str(error)[:200],
                    )
            return record

    def discard_transfer(self, transfer_id_value: str) -> dict[str, Any]:
        """Confirmed discard: the engine stops the transfer and removes its payload."""
        with self._lock:
            record = self._set_intent_request(transfer_id_value, DISCARDED, "transfer_discard")
            model_id = str(record.get("model_id") or "")
            job_id = self._active_download_job(model_id)
            if job_id is not None:
                try:
                    self.cancel(job_id)
                except (OSError, RuntimeError, ValueError) as error:
                    self._log_event(
                        "transfer_discard_cancel_failed",
                        transfer=transfer_id_value,
                        job=job_id,
                        message=str(error)[:200],
                    )
            return record

    def authorize_transfer(self, transfer_id_value: str, authorized: bool) -> dict[str, Any]:
        """Record a license decision on the intent so a resume can proceed."""
        with self._lock:
            intents = self._require_intents()
            try:
                record = intents.authorize(transfer_id_value, bool(authorized))
            except KeyError as error:
                raise KeyError(f"Unknown transfer: {transfer_id_value}") from error
            self._log_event("transfer_authorized", transfer=transfer_id_value, authorized=bool(authorized))
            return record

    def transfer_records(self) -> list[dict[str, Any]]:
        """Durable intent + engine progress, readable with no engine running."""
        with self._lock:
            root = self._model_root or self._configured_root
            if root is None:
                return []
            now = time.monotonic()
            alive = self._is_running()
            # Transfer records change at most a few times a second; reading a
            # handful of small files every 0.5s poll would be pure overhead.
            # Liveness is part of the cache key: a dead engine leaves states the
            # session that wrote them will never advance, and the merge reports
            # those through the user's intent instead.
            if now - self._transfers_read_at >= 1.0 or alive != self._transfers_alive:
                self._transfers_read_at = now
                self._transfers_alive = alive
                try:
                    self._transfers_cache = merged_records(root, engine_alive=alive)
                    (
                        self._transfers_current,
                        self._transfers_settled,
                    ) = self._current_transfer_ids(root)
                except OSError as error:
                    self._log_event("transfers_read_failed", message=str(error)[:200])
            current = {str(identifier) for identifier in self._transfers_current.values()}
            stamped = []
            for record in self._transfers_cache:
                copy = dict(record)
                copy["superseded"] = str(copy.get("transfer_id") or "") not in current
                stamped.append(copy)
            return stamped

    def _artifact_locations(self) -> dict[str, Any]:
        """Where the user's registered places answer, and the actions that make sense now.

        The location document is read once per snapshot; nothing here opens or hashes
        a checkpoint, so the Models tab can name an external source and its actions
        without ever putting verification in the drawing path.
        """
        from .locations import actions, external_paths, load

        if not self._model_root:
            return {"pins": {}, "external_paths": []}
        document = load(self._model_root)
        rows: dict[str, Any] = {}
        for pin, entry in (document.get("locations") or {}).items():
            available, unavailable = actions(self._model_root, pin, document)
            rows[pin] = {
                "selected": str(entry.get("selected") or "managed"),
                "chosen": str(entry.get("chosen") or ""),
                "places": [
                    {
                        "path": str(place.get("path") or ""),
                        "state": str(place.get("state") or ""),
                        "consumers": list(place.get("consumers") or ()),
                    }
                    for place in (entry.get("external") or ())
                ],
                "available": list(available),
                "unavailable": [[name, reason] for name, reason in unavailable],
            }
        return {"pins": rows, "external_paths": sorted(external_paths(self._model_root, document))}

    def _readiness(self) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
        """The one readiness answer for this store: verified artifacts per model, plus readiness.

        This is the authority every consumer reads — the generation operator, the
        panel, the engine, the worker. It answers from the pinned manifest, this
        build's install attestation and the files on disk, so a job's state can
        neither install a model nor un-install it. A directory existing proves
        nothing here: each pinned artifact must be present, regular, not a symlink,
        and at the length the install verified.
        """
        root = self._model_root or self._configured_root
        if root is None:
            return {}, {}
        now = time.monotonic()
        if now - self._readiness_read_at >= 1.0:
            self._readiness_read_at = now
            try:
                self._readiness_cache = readiness_for_store(root)
            except OSError as error:
                self._log_event("readiness_failed", message=str(error)[:200])
        return self._readiness_cache

    def _transfers_by_model(self, transfers: list[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
        """The record the cards read per model: the current identity wins.

        A superseded record stays in `transfers` for diagnostics, but a card keyed
        by model_id must not land on an abandoned identity because that record
        happens to be last or newest — the live store has a `retrying` runner stall
        newer than the transfer the user has now, which is installed.
        """
        chosen: dict[str, dict[str, Any]] = {}
        stamp: dict[str, float] = {}
        for record in transfers:
            model_id = record.get("model_id")
            if not model_id:
                continue
            key = str(model_id)
            current = str(self._transfers_current.get(key) or "")
            if current and str(record.get("transfer_id") or "") != current:
                continue
            value = _timestamp(record)
            if key in chosen and value <= stamp[key]:
                continue
            chosen[key] = dict(record)
            stamp[key] = value
        return chosen

    def _current_transfer_ids(self, root: Path) -> tuple[dict[str, str], dict[str, dict[str, Any]]]:
        """The transfer_id, and the settled durable record, per model.

        The engine already answers which records its pins replaced, and the cards
        need the same answer: a job state of a gone identity is diagnostic history,
        not something that may re-animate a card. Newest non-superseded record wins.
        Alongside the id, a model whose current record says the transaction settled
        (`installed` or `discarded`, after the engine's own reconciliation) carries
        that record: a settled transaction has no open job any more, so a `paused`
        or `failed` row of it is history, and the settled words are what a row may
        state.
        """
        newest: dict[str, float] = {}
        current: dict[str, str] = {}
        settled: dict[str, dict[str, Any]] = {}
        for record in self._transfers_cache:
            model_id = record.get("model_id")
            if not model_id:
                continue
            key = str(model_id)
            try:
                if _transfer_superseded(record, root):
                    continue
            except OSError:
                continue
            stamp = _timestamp(record)
            if key in current and stamp <= newest[key]:
                continue
            current[key] = str(record.get("transfer_id") or "")
            newest[key] = stamp
            state = str(record.get("_reconciled_state") or record.get("state") or "")
            settled[key] = dict(record) if state in _SETTLED_TRANSFER_STATES else {}
        return current, settled

    def _blocking_work(self, lock: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
        """The operations that still own the models folder, each named and stated.

        One authority answers both "may I change the folder" and "why not": the
        panel and the operator read this list, so neither can show a gate that
        the other disagrees with. Three rules keep the gate honest:

        * a transfer whose identity a newer pin replaced is history — a retired
          `retrying` row beside an engine that finished that model holds nothing,
          and leaving it in the gate is what disabled Change Folder with no
          download running;
        * only work a live engine can advance counts; a session that died left
          `queued`/`active` states nothing will ever move, and `merged_records`
          reports those through the user's last intent instead;
        * an operation that waits says what it waits FOR, named by an authority —
          either the operation that owns the same model, or the install lock's own
          holder read from the lock file. T-069's invariant is that this list can
          never contain a `queued` entry whose blocker is unnamed, because "waiting
          for the install lock" with no owner is the dead end the user could not
          escape.

        Each entry carries the operation's identity, state, counters, the reason
        work is queued behind it, and whether a Cancel would actually do anything,
        so the panel can name the real blocker and offer only controls that act.

        The ORDER is the queue's own reading: operations making progress first,
        then queued requests in submission order (`created_at`), then durable
        transfer ownership. The Tasks section draws this list as it arrives, which
        is what keeps one running task above the tasks waiting behind it instead of
        an alphabetical reshuffle that hides which request comes next.
        """
        answer: list[dict[str, Any]] = []
        alive = self._is_running()
        if alive:
            seen: set[str] = set()
            active: list[dict[str, Any]] = []
            lock = dict(lock) if lock is not None else self._install_lock()
            for job in list(self._pending.values()) + list(self._live_states().values()):
                job_id = str(job.get("job_id") or "")
                if job_id in seen or str(job.get("status")) not in ACTIVE_STATUSES:
                    continue
                seen.add(job_id)
                active.append(
                    {
                        "kind": "job",
                        "action": str(job.get("action") or ""),
                        "model_id": str(job.get("model_id") or ""),
                        "state": str(job.get("status") or ""),
                        "job_id": job_id,
                        "message": str(job.get("message") or ""),
                        "phase": str(job.get("phase") or ""),
                        "progress": job.get("progress"),
                        "completed_bytes": job.get("bytes_done"),
                        "total_bytes": job.get("bytes_total"),
                        "files_done": job.get("files_done"),
                        "files_total": job.get("files_total"),
                        "created_at": job.get("created_at"),
                        "updated_at": job.get("updated_at"),
                        "error_code": str(job.get("error_code") or ""),
                        "waiting_for": "",
                        "waiting_reason": "",
                        "waiting_for_lock": (
                            job.get("action") in _PROVISIONING_ACTIONS
                            and lock["state"] == "held"
                            and str(lock.get("job_id") or "") != job_id
                        ),
                    }
                )
            # Rank and owner: a card that says `Queued` has to name what this
            # operation waits for and how many operations stand in front of it,
            # read from the same list the gate reads -- never a second opinion
            # about what the engine is holding.
            owner = {
                entry["model_id"]: entry
                for entry in active
                if entry["model_id"] and entry["state"] != "queued"
            }
            for entry in active:
                job_id = entry["job_id"]
                blocker = owner.get(entry["model_id"])
                if blocker and blocker["job_id"] != job_id:
                    entry["waiting_for"] = blocker["job_id"]
                    entry["waiting_reason"] = f"the {blocker['action']} already running for it"
                elif entry["waiting_for_lock"] and lock.get("job_id"):
                    # The install lock is the authority here: provisioning for the
                    # runner carries no model id, so the model-owner map cannot name
                    # it, and the lock file names exactly who holds the bytes.
                    entry["waiting_for"] = str(lock["job_id"])
                    entry["waiting_reason"] = (
                        f"the install lock held by process {lock['holder_pid']} "
                        f"since {_lock_acquired_label(lock['acquired_at'])}"
                    )
                # What a Cancel would actually do, answered from the engine's own
                # phase rather than guessed: `downloading` and verification consult
                # the cancel signal at every chunk and every artifact, so the worker
                # stops now; the archive unpack and the worker-environment build run
                # as steps the engine cannot enter, so the cancel takes effect when
                # that step ends. `unavailable` is the only case where the control
                # would do nothing, and the reason says so.
                phase = str(entry["phase"])
                if phase in _DEFERRED_CANCEL_PHASES:
                    entry["cancel_effect"] = "deferred"
                    entry["cancel_reason"] = "when this step ends"
                else:
                    entry["cancel_effect"] = "now"
                    entry["cancel_reason"] = ""
                entry["cancel_supported"] = True
            for position, entry in enumerate(self._queue_order(active), start=1):
                entry["queue_position"] = position
            answer.extend(self._queue_order(active))
        return answer + self._blocking_transfers()

    def _queue_order(self, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Progress-making operations first, then queued requests, by submission.

        A stable sort on (queued?, created_at): the engine starts a sweep in
        submission order, so the row a reader sees first is the row the engine
        will act on next, and a task finishing swaps places without the list
        reshuffling by name or archive stamp.
        """
        return sorted(entries, key=lambda entry: (entry["state"] == "queued", entry["created_at"] or 0.0))

    def _install_lock(self) -> dict[str, Any]:
        """Who owns the runner install lock, read from the lock itself.

        Same words and the same three states the engine reports from the same
        file, so the panel's Tasks section and the engine cannot name different
        owners of one lock: `held` means a process this machine can find, `stale`
        means the recorded process is gone (the engine takes such a lock over),
        `free` means no lock, and `unreadable` is a lock that names no process.
        Nothing is invented: a missing field stays missing rather than a guess.
        """
        root = self._model_root or self._configured_root
        path = runner_root(root) / ".installer-lock" if root else None
        if path is None:
            return {"state": "no store", "holder_pid": None, "holder_alive": False,
                    "acquired_at": None, "job_id": "", "action": "", "subject": "",
                    "path": "", "reason": "No models folder is configured"}
        try:
            with path.open("r", encoding="utf-8") as stream:
                fields = stream.readline().split()
        except FileNotFoundError:
            fields = []
        except OSError:
            return {"state": "unreadable", "holder_pid": None, "holder_alive": False,
                    "acquired_at": None, "job_id": "", "action": "", "subject": "",
                    "path": str(path), "reason": "The install lock cannot be read"}
        if not fields:
            return {"state": "free", "holder_pid": None, "holder_alive": False,
                    "acquired_at": None, "job_id": "", "action": "", "subject": "",
                    "path": str(path), "reason": "No install lock exists on this store"}
        try:
            pid = int(fields[0])
        except (IndexError, ValueError):
            return {"state": "unnamed", "holder_pid": None, "holder_alive": False,
                    "acquired_at": None, "job_id": "", "action": "", "subject": "",
                    "path": str(path), "reason": "The install lock names no process, so it is stale by the holder rule"}
        acquired: float | None = None
        try:
            acquired = float(fields[1])
        except (IndexError, ValueError):
            acquired = None
        alive = process_alive(pid)
        # The engine's own rule for who holds the lock, read from the same file:
        # a corpse or a recycled number is a lock nobody defends, an unanswered
        # identity is a lock that stays held rather than taken over.
        stale, started, identity = lock_identity(pid, acquired)
        return {
            "state": "held" if not stale else "stale",
            "holder_pid": pid,
            "holder_alive": alive,
            "holder_started_at": started,
            "holder_identity": identity,
            "acquired_at": acquired,
            "job_id": str(fields[2]) if len(fields) > 2 else "",
            "action": str(fields[3]) if len(fields) > 3 else "",
            "subject": " ".join(str(field) for field in fields[4:]) if len(fields) > 4 else "",
            "path": str(path),
            "reason": (
                f"Process {pid} began after the lock was written, so the number is recycled and the holder is gone"
                if alive and identity == "reused"
                else (
                    f"No process {pid} exists on this machine, so the lock is stale"
                    if not alive
                    else (
                        f"A live process {pid} holds the install lock; this OS cannot check its identity"
                        if identity == "unknown"
                        else f"A live process {pid} holds the install lock"
                    )
                )
            ),
        }

    def _blocking_transfers(self) -> list[dict[str, Any]]:
        """Durable transfer records that still own the folder, identity-checked.

        Read through `transfer_records`, the same view the cards draw from: its
        reconciliation already replaced a state no dead engine can advance with
        the user's last intent, and its `superseded` flag is the identity
        authority — the cards refuse to show a retired identity, so no card could
        ever pause or cancel it, and such a record must not hold the gate either.
        A paused transfer still counts: the bytes are owed and a folder change
        would break the resume, and the panel names it with its own control.
        """
        root = self._model_root or self._configured_root
        if root is None:
            return []
        answer = []
        for record in self.transfer_records():
            if record.get("superseded") is True:
                continue
            state = str(record.get("_reconciled_state") or record.get("state") or "")
            if state not in RESUMABLE_STATES:
                continue
            model_id = str(record.get("model_id") or "")
            answer.append(
                {
                    "kind": "transfer",
                    "action": "install_runner" if model_id == RUNNER_MODEL_ID else "download_model",
                    "model_id": model_id,
                    "state": state,
                    "transfer_id": str(record.get("transfer_id") or ""),
                    "job_id": "",
                    "queue_position": 0,
                    # A transfer owns bytes but owns no worker: nothing is executing
                    # a transfer record whose engine died, and the controls that
                    # act on it are the owning card's Pause / Resume / Discard.
                    # Cancel is not offered here because it would do nothing.
                    "cancel_supported": False,
                    "cancel_effect": "unavailable",
                    "cancel_reason": "no worker owns it",
                    "waiting_for": "",
                    "waiting_for_lock": False,
                    "message": "",
                    "phase": str(record.get("phase") or ""),
                    "updated_at": record.get("updated_at"),
                    "created_at": record.get("created_at"),
                }
            )
        return answer

    def has_busy_work(self) -> bool:
        """True when something still owns the models folder.

        Kept as the question the operator asks; the answer comes from
        `_blocking_work`, which says what it is. The older test of "a state
        string is resumable" counted a retired transfer's `retrying` row as
        running work, and that is the gate that trapped the user in front of
        Change Folder with nothing running.
        """
        return bool(self._blocking_work())

    def blocking_work(self) -> list[dict[str, Any]]:
        """The operations holding the models folder, for whoever asks.

        The Folder panel and Change Folder read this same list, which is what
        keeps the greyed button and the sentence beside it one answer, and lets
        the operator name the real blocker instead of a guessed download.
        """
        return self._blocking_work()

    def workflow_view(self, enabled: Iterable[str] | None = None) -> dict[str, Any]:
        """The five components' four concepts for this store, read once.

        `enabled` is the user's checkbox set and nothing else: with none supplied
        the answer carries the per-component facts and states no aggregate, since
        a plan is a question about a *desired* set. Nothing here downloads,
        deletes, or rebuilds anything — the card reports, the user presses.
        """
        key = platform_key(os.name, platform.machine())
        root = self._model_root
        # With no store configured there is nothing to read: the answer carries no
        # component facts and no aggregate, which is the honest state rather than
        # a read that invents a root to ask the readiness rules about.
        if root is None:
            return {"platform": key, "states": {}, "aggregate": None}
        # One evaluation per reading, shared by every consumer of it: the same
        # artifact truths the model cards and the Generate gate read are the ones
        # these stage rows are built from, so no card can call a stage ready while
        # the model beside it reads uninstalled, and the store is walked once per
        # snapshot rather than once per component.
        truths = self._readiness()[0]
        states = {row["component_id"]: row for row in workflow_stage_registry(root, key, truths=truths)}
        view = {"platform": key, "states": states}
        if enabled is not None:
            names = tuple(enabled)
            view["aggregate"] = workflow_aggregate(root, names, key, truths=truths)
        return view

    def component_bytes(self, component_id: str) -> int:
        """Bytes this store holds for one component, from the shared reading."""
        key = platform_key(os.name, platform.machine())
        if self._model_root is None:
            return 0
        return int(workflow_component_state(self._model_root, component_id, key, truths=self._readiness()[0])["bytes_on_disk"])

    def snapshot(self, workflow: Iterable[str] | None = None) -> dict[str, Any]:
        with self._lock:
            if self._session is None:
                return self._empty_snapshot()
            alive = self._is_running()
            # Read once per snapshot: the cards, the Tasks queue, the Runner card
            # and the Generate gate all consume this same reading, and the install
            # lock appears in it so a task that waits for the lock can name who
            # holds it (the engine and the bridge report the same three states from
            # the same file).
            install_lock = self._install_lock()
            if alive:
                # Read-only observation. Never restart or wipe here: the UI
                # polls this several times a second.
                self._write_heartbeat()
            else:
                self._note_engine_exit()

            jobs: dict[str, dict[str, Any]] = {}
            for state in self._read_archive().values():
                jobs[state["job_id"]] = _normalize_job(state["job_id"], state, None)
            for state in self._live_states().values():
                job_id = state["job_id"]
                jobs[job_id] = _normalize_job(job_id, state, jobs.get(job_id))
                if jobs[job_id]["status"] not in ACTIVE_STATUSES:
                    self._pending.pop(job_id, None)
            for job_id, pending in self._pending.items():
                jobs.setdefault(job_id, dict(pending))

            resources_document = _read_json(self._session / "resources.json")
            # The store measurement lives in its own document: it costs tens of
            # seconds on a live store, so it must not gate the metric readings.
            storage_document = _read_json(self._session / "storage.json")
            resources = _normalize_resources(resources_document)
            # How old the newest sample is, and why there is none: the sampler
            # writes about once a second, so an age beyond `RESOURCES_STALE_SECONDS`
            # means a thread that stopped sampling, and the panel says that
            # instead of leaving four rows of N/A beside an engine that looks
            # healthy. Nothing here invents a number.
            sampled_at = resources_document.get("updated_at")
            resources_age: float | None = None
            if isinstance(sampled_at, (int, float)) and not isinstance(sampled_at, bool):
                resources_age = max(0.0, time.time() - float(sampled_at))
            elif any(value is not None for metric in resources.values() for value in metric.values()):
                resources_age = 0.0
            resources_reason = ""
            if not alive:
                resources_reason = "No engine is running to sample"
            elif resources_age is None:
                resources_reason = "The engine has not sampled yet"
            elif resources_age > RESOURCES_STALE_SECONDS:
                resources_reason = f"The engine stopped sampling {int(resources_age)}s ago"
            storage = _normalize_storage(storage_document.get("storage"))
            if storage is None:
                # An older single-document writer (metrics plus store in one file)
                # still answers; the current sampler keeps them apart so a slow
                # walk cannot cost the readings.
                storage = _normalize_storage(resources_document.get("storage"))
            if storage is None:
                # No document yet: the only thing that measures the store is the
                # engine's sampler, so say which way that is missing rather than
                # leaving the panel with a number-shaped row that answers nothing.
                storage = {
                    "path": str(self._model_root),
                    "used": None,
                    "tree_bytes": None,
                    "deduped_bytes": None,
                    "sculptr_bytes": None,
                    "status": "unavailable",
                    "reason": (
                        "No engine is running to measure the store"
                        if not alive
                        else "The engine has not measured the store yet"
                    ),
                    **_volume_bytes(self._model_root),
                }
            transfers = self.transfer_records()
            process = self._process
            truths, readiness = self._readiness()
            locations = self._artifact_locations()
            return {
                "engine_alive": alive,
                "engine_returncode": None if process is None else process.poll(),
                "engine_pid": None if process is None else process.pid,
                "engine_heartbeat": _read_json(self._session / "engine-heartbeat.json"),
                "session": str(self._session),
                "jobs": jobs,
                "models": _models_from_jobs(jobs, transfers, self._transfers_current, self._transfers_settled),
                "model_truth": truths,
                "artifact_locations": locations,
                "generation_readiness": readiness,
                "transfers": transfers,
                "current_transfer_ids": dict(self._transfers_current),
                "transfers_by_model": self._transfers_by_model(transfers),
                "resources": resources,
                "resources_age": resources_age,
                "resources_reason": resources_reason,
                "storage": storage,
                "workflow": self.workflow_view(workflow),
                "blocking_work": self._blocking_work(install_lock),
                "install_lock": install_lock,
                "log_path": str(logs_directory(self._model_root) / "engine.log"),
                "bridge_log_path": str(logs_directory(self._model_root) / "bridge.log"),
                "jobs_path": str(jobs_directory(self._model_root)),
                "failure": self._failure,
            }

    def stop(self, reason: str = "bridge_stop", *, grace: float | None = None) -> None:
        with self._lock:
            # Marked before any work: an explicit stop is what the destructor
            # would otherwise repeat at interpreter teardown, and repeating it
            # there is what crashes Blender on quit.
            self._shutdown_done = True
            self._log_event("bridge_stop", reason=reason)
            # The engine pauses transfers on shutdown, so retiring the session
            # must not look like a user cancellation.
            self._retire(reason=reason, grace=grace)
            self._failure = None
            self._archive.clear()
            self._archive_stamps.clear()

    def _set_intent_request(
        self, transfer_id_value: str, request: str, event: str
    ) -> dict[str, Any]:
        intents = self._require_intents()
        try:
            record = intents.set_request(transfer_id_value, request)
        except KeyError as error:
            raise KeyError(f"Unknown transfer: {transfer_id_value}") from error
        except JournalError as error:
            raise RuntimeError(f"Cannot record transfer request: {error}") from error
        self._log_event(event, transfer=transfer_id_value, model_id=record.get("model_id"))
        return record

    def _require_intents(self) -> IntentJournal:
        root = self._model_root or self._configured_root
        if root is None:
            raise RuntimeError("Configure a model directory first")
        if self._intents is None or self._intents.models_root != root:
            self._intents = IntentJournal(root)
        return self._intents

    def _record_intent(self, model_id: str) -> dict[str, Any] | None:
        """Persist what the user asked for before any command file exists."""
        if not model_id:
            return None
        try:
            spec = get_model(model_id)
        except (KeyError, ValueError):
            self._log_event("intent_model_unknown", model_id=model_id, severity="warning")
            return None
        try:
            intents = self._require_intents()
            return intents.record(
                model_id,
                spec,
                license_required=bool(getattr(spec, "restricted", False)),
                license_authorized=self._license_authorized,
                request=REQUESTED,
            )
        except (JournalError, ValueError) as error:
            # Without intent the engine still honours the command's own
            # authorization; it just cannot promise recovery after a restart.
            # `ValueError` covers a catalog entry with nothing pinned in it.
            self._log_event(
                "intent_write_failed", model_id=model_id, message=str(error), severity="warning"
            )
            return None

    def _record_runner_intent(self, declaration: Mapping[str, Any]) -> dict[str, Any] | None:
        """Persist the runner request before any command file exists.

        The record states the request and the pinned manifest identity only. An
        older build added an authorization here -- a place and an acceptance --
        and those journal files are still on disk, so IntentJournal.load drops
        those keys every time a record is read back: nothing re-reads them and
        nothing can turn them into a control.
        """
        profiles = tuple(declaration.get("profiles") or ())
        if not profiles:
            return None
        try:
            pinned = journal_entries(platform_key(os.name, platform.machine()), profiles)
            intents = self._require_intents()
            return intents.request_pinned(RUNNER_MODEL_ID, pinned)
        except (JournalError, ValueError) as error:
            # Without the intent the engine still honours the command's own
            # declaration; it just cannot promise recovery after a restart.
            self._log_event(
                "intent_write_failed", runner=",".join(profiles), message=str(error), severity="warning"
            )
            return None

    def _has_active_job(self) -> bool:
        if self._session is None:
            return False
        if not self._is_running():
            # A dead engine is not writing. Leftover pending claims are stale, and
            # treating them as busy would block a folder change forever.
            self._pending.clear()
            return False
        if any(job.get("status") in ACTIVE_STATUSES for job in self._pending.values()):
            return True
        return any(
            state.get("status") in ACTIVE_STATUSES for state in self._live_states().values()
        )

    def _active_download_job(self, model_id: str) -> str | None:
        if not model_id:
            return None
        candidates = list(self._pending.values()) + list(self._live_states().values())
        for job in candidates:
            if job.get("action") == "download_model" and job.get("model_id") == model_id:
                if job.get("status") in ACTIVE_STATUSES:
                    return str(job.get("job_id"))
        return None

    def _base_command(
        self, job_id: str, action: str, *, reason: str | None = None, grace: float | None = None
    ) -> dict[str, Any]:
        self._require_session()
        command = {
            "schema": SCHEMA_VERSION,
            "session": self._session.name,
            "job_id": job_id,
            "action": action,
            "created_at": time.time(),
        }
        if reason is not None:
            command["reason"] = reason
        if grace is not None:
            command["grace"] = float(grace)
        return command

    def _build_command(self) -> list[str]:
        self._require_session()
        blender = sys.modules.get("bpy")
        python_args = getattr(getattr(blender, "app", None), "python_args", ()) or ()
        return [
            sys.executable,
            *python_args,
            "-I",
            "-s",
            "-u",
            "-c",
            _BOOTSTRAP,
            str(self._project_root),
            "--session",
            str(self._session),
            "--models",
            str(self._model_root),
            "--nonce",
            self._session.name,
            "--client-pid",
            str(os.getpid()),
        ]

    def _engine_environment(self) -> dict[str, str]:
        """Pass user-controlled engine behaviour through the child environment.

        The idle-sleep inhibitor is opt-out: holding `ES_SYSTEM_REQUIRED` only
        while a download thread exists prevents a locked-screen power save from
        pausing a multi-gigabyte transfer, and it is released with the thread.
        """
        environment = dict(os.environ)
        environment["SCULPTR_KEEP_SYSTEM_AWAKE"] = "1" if self._keep_system_awake else "0"
        return environment

    def _new_session(self, root: Path) -> Path:
        session = root / ".sculptr" / "session" / secrets.token_hex(16)
        for name in ("commands", "states", "signals"):
            (session / name).mkdir(parents=True, exist_ok=False)
        return session

    def _start(self) -> None:
        self._require_session()
        self._inhibit_sleep()
        stdout_path = logs_directory(self._model_root) / "engine-stdout.log"
        rotate_if_needed(stdout_path, max_bytes=DEFAULT_LOG_BYTES, backups=DEFAULT_BACKUPS)
        self._log_stream = stdout_path.open("ab", buffering=0)
        options: dict[str, Any] = {
            "cwd": str(self._project_root),
            "stdin": subprocess.DEVNULL,
            "stdout": self._log_stream,
            "stderr": subprocess.STDOUT,
            "close_fds": True,
            "env": self._engine_environment(),
        }
        if os.name == "nt":
            options["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
            startup = subprocess.STARTUPINFO()
            startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startup.wShowWindow = subprocess.SW_HIDE
            options["startupinfo"] = startup
        else:
            options["start_new_session"] = True
        try:
            self._process = subprocess.Popen(self._build_command(), **options)
            self._log.event("engine_started", pid=self._process.pid)
        except Exception:
            self._log_stream.close()
            self._log_stream = None
            raise

    def _retire(self, *, reason: str, grace: float | None = None) -> None:
        """Shut the engine down, keep its evidence, then drop the session."""
        process = self._process
        session = self._session
        exited = process is None or process.poll() is not None
        acknowledged = False
        if process is not None and not exited and session is not None:
            acknowledged = self._request_shutdown(process, session, reason, grace)
        # Close log stream before archiving so temp cleanup can succeed.
        if self._log_stream is not None:
            try:
                self._log_stream.close()
            except Exception:
                pass
            self._log_stream = None
        self._process = None
        self._pending.clear()
        if session is not None:
            # The session's job states and its exit record are the last evidence
            # of what the engine was doing. Deleting the session without them is
            # how a stopped engine's in-flight transfer forgot its progress -- the
            # next engine re-derived a download for bytes that were already
            # installed and asked for a model the catalog cannot name. A
            # shutdown the engine acknowledged paused its transfers itself; every
            # other way the engine went (timeout, escalation, crash) left states
            # mid-flight, and those are archived as paused.
            self._archive_states(session, interrupted=not acknowledged)
            self._preserve_exit_record(session)
            self._remove_session(session)
        self._session = None
        self._model_root = None
        self._engine_started_at = None
        self._restart_blocked_until = None

    def _request_shutdown(
        self, process: subprocess.Popen[bytes], session: Path, reason: str, grace: float | None = None
    ) -> None:
        job_id = uuid.uuid4().hex
        requested = SHUTDOWN_REQUEST_GRACE_SECONDS
        if grace is not None and grace > 0.0:
            requested = float(grace)
        try:
            _atomic_json(
                session / "commands" / f"{job_id}.json",
                self._base_command(job_id, "shutdown", reason=reason, grace=requested),
            )
            process.wait(timeout=min(SHUTDOWN_GRACE_SECONDS, requested + 2.0))
            # The engine answered the handshake: it paused its transfers and wrote
            # its own exit record. Only this return says so; anything below means
            # the child had to be forced down and its in-flight states still need
            # the bridge's archival.
            return True
        except (OSError, subprocess.TimeoutExpired):
            self._log_event(
                "shutdown_grace_exceeded",
                reason=reason,
                grace=round(min(SHUTDOWN_GRACE_SECONDS, requested + 2.0), 3),
            )
        # The escalation must never escape: an unguarded `kill`/`terminate` that
        # reports the child already gone (a race right after `terminate`) used to
        # abort `_retire` mid-teardown, which left the session directory and its
        # dead installer lock behind while the job states stayed unarchived -- the
        # orphaned state the reported freeze was followed by. Whatever this block
        # concludes, the teardown still archives the states and drops the session.
        try:
            process.terminate()
            try:
                process.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                try:
                    process.kill()
                except OSError as error:
                    self._log_event(
                        "engine_already_gone",
                        pid=process.pid,
                        reason=redact(str(error)),
                        severity="warning",
                    )
                    # Gone, but never acknowledged: whatever the engine was doing
                    # stopped mid-flight, so the states are archived as paused.
                    return False
                try:
                    process.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    self._log_event("engine_unkillable", pid=process.pid)
        except OSError as error:
            self._log_event(
                "shutdown_escalation_failed",
                reason=redact(str(error)),
                severity="warning",
            )
        return False

    def _archive_states(self, session: Path | None, *, interrupted: bool) -> None:
        """Copy job states to the durable archive before the session is deleted."""
        if session is None or self._model_root is None:
            return
        directory = jobs_directory(self._model_root)
        for state in self._live_states_from(session).values():
            job_id = state["job_id"]
            if interrupted and state.get("status") not in TERMINAL_STATUSES:
                state = {
                    **state,
                    "status": "paused",
                    "phase": "interrupted",
                    "message": _INTERRUPTED_MESSAGE,
                    "error_code": "engine_interrupted",
                    "updated_at": time.time(),
                }
            existing = self._archive.get(job_id)
            if existing is not None and _timestamp(existing) >= _timestamp(state):
                continue
            path = directory / f"{job_id}.json"
            try:
                _atomic_json(path, state)
                stamp = path.stat().st_mtime
            except OSError:
                continue
            self._archive[job_id] = state
            self._archive_stamps[path.name] = stamp
            self._log_event(
                "job_archived",
                job=job_id,
                status=state.get("status"),
                error_code=state.get("error_code"),
            )

    def _preserve_exit_record(self, session: Path | None) -> None:
        """Move the engine's exit record out of the session before it is deleted.

        The record is why the engine stopped -- reason, pid, the jobs that were
        open, the transfers it paused. Deleting the session threw it away, and
        the panel then had to say `exit_code_1` for an engine that stopped for a
        named reason. It lives in the control directory, which the cleanup
        scanner counts as control state and never offers as a candidate.
        """
        if session is None or self._model_root is None:
            return
        source = session / "engine-exit.json"
        try:
            record = _read_json(source)
        except OSError:
            return
        if not record:
            return
        target = self._model_root / ".sculptr" / "engine-exit.json"
        try:
            _atomic_json(target, record)
        except OSError as error:
            self._log_event(
                "engine_exit_record_lost",
                reason=redact(str(error)),
                severity="warning",
            )
            return
        source.unlink(missing_ok=True)
        self._log_event("engine_exit_record_kept", pid=record.get("pid"), reason=record.get("reason"))

    def _live_states(self) -> dict[str, dict[str, Any]]:
        return {} if self._session is None else self._live_states_from(self._session)

    def _live_states_from(self, session: Path) -> dict[str, dict[str, Any]]:
        states: dict[str, dict[str, Any]] = {}
        try:
            paths = sorted(session.glob("states/*.json"))
        except OSError:
            return states
        for path in paths:
            state = _read_json(path)
            job_id = str(state.get("job_id") or path.stem)
            if not _valid_job_id(job_id):
                continue
            state.setdefault("job_id", job_id)
            states[job_id] = state
        return states

    def _read_archive(self) -> dict[str, dict[str, Any]]:
        """Merge persisted terminal states, re-reading only files that changed."""
        if self._model_root is None:
            return self._archive
        directory = jobs_directory(self._model_root)
        try:
            paths = sorted(directory.glob("*.json"))
        except OSError:
            return self._archive
        for path in paths:
            try:
                stamp = path.stat().st_mtime
            except OSError:
                continue
            if self._archive_stamps.get(path.name) == stamp:
                continue
            state = _read_json(path)
            job_id = str(state.get("job_id") or path.stem)
            if not _valid_job_id(job_id):
                continue
            state.setdefault("job_id", job_id)
            self._archive[job_id] = state
            self._archive_stamps[path.name] = stamp
        return self._archive

    def _duplicate_job(
        self, action: str, identity: Mapping[str, Any]
    ) -> str | None:
        model_id = identity.get("model_id")
        if model_id is None:
            return None
        candidates = list(self._pending.values()) + list(self._live_states().values())
        for job in candidates:
            if job.get("action") != action or job.get("model_id") != model_id:
                continue
            if job.get("status") in ACTIVE_STATUSES:
                return str(job.get("job_id"))
        return None

    def _note_engine_exit(self) -> None:
        process = self._process
        if process is None or self._failure is not None:
            return
        if process.poll() is None:
            return
        self._failure = self._engine_failure()
        if self._failure is not None:
            self._log_event("engine_lost", **self._failure)

    def _engine_failure(self) -> dict[str, Any] | None:
        process = self._process
        if process is None:
            return None
        code = process.poll()
        if code is None:
            return None
        record = {} if self._session is None else _read_json(self._session / "engine-exit.json")
        if not record and self._model_root is not None:
            # The session was already dropped (a Stop Engine or a disable teardown
            # keeps its evidence in the control directory instead).
            record = _read_json(self._model_root / ".sculptr" / "engine-exit.json")
        reason = str(record.get("reason") or f"exit_code_{code}")
        detail = f"SculptR engine stopped ({reason}, exit code {code})"
        if self._model_root is not None:
            detail = f"{detail}. Diagnostics: {logs_directory(self._model_root) / 'engine.log'}"
        return {
            "reason": reason,
            "exit_code": code,
            "engine_pid": record.get("pid"),
            "active_jobs": list(record.get("active_jobs") or []),
            "interrupted_transfers": list(record.get("interrupted_transfers") or []),
            "message": detail,
        }

    def _restart_is_throttled(self) -> bool:
        """Delay restarts while an engine is crash-looping instead of spinning."""
        now = time.monotonic()
        if self._restart_blocked_until is not None and now < self._restart_blocked_until:
            self._log_event(
                "engine_restart_deferred",
                retry_in=round(self._restart_blocked_until - now, 2),
            )
            return True
        started = self._engine_started_at
        if started is not None and now - started < RESTART_BACKOFF_SECONDS:
            self._restart_blocked_until = now + RESTART_BACKOFF_SECONDS
            self._log_event(
                "engine_restart_deferred",
                retry_in=RESTART_BACKOFF_SECONDS,
                reason="crash_loop",
            )
            return True
        return False

    def _ensure_running(self) -> None:
        if self._is_running():
            return
        code = None if self._process is None else self._process.poll()
        reason = None if self._failure is None else self._failure.get("reason")
        detail = "" if reason is None else f" ({reason})"
        raise RuntimeError(
            f"SculptR engine is not running{detail}; exit code {code}. "
            "Use Recover in the SculptR panel to restart it; saved bytes resume."
        )

    def _is_running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def _require_session(self) -> None:
        if self._session is None or self._model_root is None:
            raise RuntimeError("Configure a model directory first")

    def _write_heartbeat(self, *, force: bool = False) -> None:
        """Telemetry only: the engine never quits because this file is old."""
        if self._session is None:
            return
        now = time.monotonic()
        if not force and now - self._heartbeat_written_at < BRIDGE_HEARTBEAT_INTERVAL:
            return
        self._heartbeat_written_at = now
        try:
            import json
            path = self._session / "client-heartbeat.json"
            with path.open("w", encoding="utf-8") as stream:
                json.dump(
                    {
                        "schema": SCHEMA_VERSION,
                        "session": self._session.name,
                        "pid": os.getpid(),
                        "updated_at": time.time(),
                    },
                    stream,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                # Inside the `with`: after it closes, the handle is dead and a
                # write here would raise ValueError, which an `except OSError`
                # would not catch -- that escaped into the UI poll as a
                # flickering "I/O operation on closed file." banner.
                stream.write("\n")
        except (OSError, ValueError) as error:
            # Telemetry only. A heartbeat write must never abort a poll, a
            # download, or the UI, so both disk faults (OSError) and a
            # mishandled stream (ValueError) are recorded and swallowed.
            self._log_event("heartbeat_failed", message=str(error)[:200])

    def _log_event(self, kind: str, **fields: Any) -> None:
        log = self._log
        if log is not None:
            log.event(kind, **fields)

    def _remove_session(self, session: Path) -> None:
        if self._model_root is None:
            return
        parent = (self._model_root / ".sculptr" / "session").resolve()
        resolved = session.resolve()
        if resolved.parent == parent and len(resolved.name) == 32:
            shutil.rmtree(resolved, ignore_errors=True)

    def _empty_snapshot(self) -> dict[str, Any]:
        """With no session, durable transfer records still drive the panel."""
        root = self._configured_root
        transfers = self.transfer_records()
        truths, readiness = self._readiness()
        locations = self._artifact_locations()
        return {
            "engine_alive": False,
            "engine_returncode": None,
            "engine_pid": None,
            "engine_heartbeat": {},
            "session": "",
            "jobs": {},
            "models": _models_from_jobs({}, transfers, self._transfers_current, self._transfers_settled),
            "model_truth": truths,
            "artifact_locations": locations,
            "generation_readiness": readiness,
            "transfers": transfers,
            "current_transfer_ids": dict(self._transfers_current),
            "transfers_by_model": self._transfers_by_model(transfers),
            "resources": _normalize_resources({}),
            "resources_age": None,
            "resources_reason": "No engine is running to sample",
            "storage": {
                "path": str(root or ""),
                "used": None,
                "tree_bytes": None,
                "deduped_bytes": None,
                "total": None,
                "free": None,
                "sculptr_bytes": None,
                "foreign_bytes": None,
                "shared_bytes": None,
                "categories": None,
                "files": None,
                "scanned_at": None,
                "cleanup": None,
                "status": "unavailable",
                "reason": (
                    "No engine is running to measure the store"
                    if root
                    else "No models folder is configured yet"
                ),
                **_volume_bytes(root),
            },
            "blocking_work": self._blocking_transfers(),
            # The lock keeps its own answer with no engine: a leftover lock is
            # exactly the state a reader needs here, because "no engine running"
            # plus a lock that names a dead process is what makes the NEXT start
            # work, and the panel says so instead of staying silent.
            "install_lock": self._install_lock(),
            # The workflow graph reads the store, not the engine, so it answers
            # even with no engine running -- that is what lets the card say
            # "2 components require installation" while everything is idle.
            "workflow": self.workflow_view(None) if root else None,
            "log_path": str(logs_directory(root) / "engine.log") if root else "",
            "bridge_log_path": str(logs_directory(root) / "bridge.log") if root else "",
            "jobs_path": str(jobs_directory(root)) if root else "",
            "failure": self._failure,
        }


def _timestamp(state: Mapping[str, Any]) -> float:
    try:
        return float(state.get("updated_at", state.get("created_at", 0.0)) or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _valid_job_id(value: str) -> bool:
    return bool(_JOB_ID_PATTERN.match(value))


def _job_identity(payload: Mapping[str, Any]) -> dict[str, Any]:
    model_id = payload.get("model_id") or payload.get("model")
    if model_id:
        return {"model_id": str(model_id)}
    profiles = payload.get("profiles")
    if not isinstance(profiles, (list, tuple)) or not profiles:
        # An operator may send the declaration nested; identity must see it
        # either way, or a panel refresh would queue a duplicate installer.
        nested = payload.get("payload")
        if isinstance(nested, Mapping):
            profiles = nested.get("profiles")
    if isinstance(profiles, (list, tuple)) and profiles:
        # Runner provisioning is one transaction: the identity is the profile set,
        # so a second click while it installs maps to the job already running
        # instead of queueing a second installer for the same bytes.
        return {"runner": ",".join(sorted(str(name) for name in profiles))}
    return {}


def _normalize_job(
    job_id: str,
    state: Mapping[str, Any],
    previous: Mapping[str, Any] | None,
) -> dict[str, Any]:
    result = dict(previous or {})
    result.update(state)
    percent = result.get("percent", 0.0)
    progress = result.get("progress", percent)
    try:
        progress = float(progress)
    except (TypeError, ValueError):
        progress = 0.0
    if "progress" not in result and progress > 1.0:
        progress /= 100.0
    result.update(
        {
            "job_id": job_id,
            "progress": max(0.0, min(1.0, progress)),
            "bytes_done": result.get("bytes_done", result.get("completed_bytes", 0)),
            "bytes_total": result.get("bytes_total", result.get("total_bytes", 0)),
            "message": result.get("message") or result.get("phase", ""),
        }
    )
    result.setdefault("action", "")
    result.setdefault("status", "running")
    return result


def _models_from_jobs(
    jobs: Mapping[str, Mapping[str, Any]],
    transfers: list[Mapping[str, Any]],
    current_ids: Mapping[str, str] | None = None,
    settled: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    """Model rows from job states, overlaid with durable transfer progress.

    The transfer journal is newer than the job state right after an engine exit —
    and exists when no engine ever ran — so progress from retained bytes must
    survive into the panel rather than showing an empty model list.

    A terminal job state of a transfer identity the model no longer has stops at
    being diagnostic history: the live archive holds 141 archived runner states,
    the newest `failed` with a transfer_id that is not the transfer the user has
    now and stamped later than that record, and answering with it would re-animate
    a transaction the user already resolved. Alongside that rule, a model whose
    current durable record says the transaction settled (`installed`/`discarded`,
    after the engine's own reconciliation) has no open job any more, so the settled
    words are what its row may state — the live store keeps a `paused` runner row
    of a transfer that has since verified every pinned artifact, and its pause
    controls would sit over bytes that already finished. A row whose own status is
    still moving answers for itself, because that is work the engine is doing now.
    """
    models: dict[str, dict[str, Any]] = {}
    updated: dict[str, float] = {}
    # An identity this build's pins replaced is history whatever state it stopped
    # in: `merged_records` already marks it, and a `paused`/`retrying` row of that
    # transaction is a diagnostic, not open work -- the engine answers a retired
    # transfer with a fresh transaction identity, never by resuming it. Checking
    # only rows that carry a transfer of their own keeps a Check, Remove or Verify
    # row in play: such a job owns no transfer, so nothing about it can be stale,
    # and dropping it was what let an older interrupted row outrank the verdict the
    # user had just asked for.
    retired = {
        str(record.get("transfer_id") or "")
        for record in transfers
        if record.get("superseded") is True
    }
    for job in jobs.values():
        model_id = job.get("model_id") or job.get("model")
        if not model_id:
            continue
        key = str(model_id)
        status = str(job.get("status", "not_downloaded"))
        job_transfer = str(job.get("transfer_id") or "")
        if job_transfer and job_transfer in retired:
            continue
        if (
            job_transfer
            and current_ids is not None
            and key in current_ids
            and job_transfer != current_ids[key]
            and status in TERMINAL_STATUSES
        ):
            continue
        timestamp = _timestamp(job)
        if timestamp < updated.get(key, -1.0):
            continue
        witness = settled.get(key) if settled is not None else None
        if (
            witness is not None
            and status in TERMINAL_STATUSES
            and job_transfer == str(witness.get("transfer_id") or "")
        ):
            settled_state = str(witness.get("_reconciled_state") or witness.get("state") or "")
            models[key] = {
                "status": _SETTLED_ROW_STATUS.get(settled_state, status),
                "progress": 1.0 if settled_state == "installed" else 0.0,
                "message": str(witness.get("message") or ""),
                "detail": str(witness.get("message") or ""),
                "job_id": job.get("job_id", ""),
                "bytes_done": int(witness.get("completed_bytes") or 0),
                "bytes_total": int(witness.get("total_bytes") or 0),
                "transfer_id": str(witness.get("transfer_id") or job_transfer),
                "error_code": "",
            }
            updated[key] = timestamp
            continue
        action = job.get("action")
        output = job.get("output") if isinstance(job.get("output"), Mapping) else {}
        if status == "running" and action == "check_model":
            status = "checking"
        elif status == "running" and action == "download_model":
            status = "downloading"
        elif status == "completed" and action in {"check_model", "download_model"}:
            status = "installed" if output.get("installed", True) else "not_downloaded"
        models[key] = {
            "status": status,
            "progress": job.get("progress", 0.0),
            "message": job.get("message", ""),
            "detail": job.get("message", ""),
            "job_id": job.get("job_id", ""),
            "bytes_done": job.get("bytes_done", 0),
            "bytes_total": job.get("bytes_total", 0),
            "transfer_id": job.get("transfer_id", ""),
            "error_code": job.get("error_code", ""),
            # The verifier's own file count, the views this run already matted,
            # and when the engine last wrote this row: a card states what it
            # counted and when, so a result that finished keeps its evidence
            # until something newer replaces it.
            "files_done": job.get("files_completed", 0),
            "files_total": job.get("files_total", 0),
            "views_prepared": job.get("views_prepared", ""),
            "action": job.get("action", ""),
            "updated_at": job.get("updated_at"),
        }
        updated[key] = timestamp
    for record in transfers:
        model_id = record.get("model_id")
        if not model_id:
            continue
        key = str(model_id)
        # A record the user's current pins superseded is diagnostic history: the
        # live runner archive holds three identities, the newest a `retrying`
        # stall, while the transfer the user has now is installed, and showing the
        # stall would offer to resume work that already finished.
        # A record the user's current pins superseded is diagnostic history: the
        # live runner archive holds three identities, the newest a `retrying`
        # stall, while the transfer the user has now is installed, and showing the
        # stall would offer to resume work that already finished. The identity
        # check covers both spellings of "retired": a model that still has a
        # current id but is watched by an older record, and a model whose every
        # record the pins replaced left it with no current id at all -- the live
        # store's runner sits in that second shape, where seven archived
        # transactions answered as one open `retrying` install.
        if record.get("superseded") is True:
            continue
        if current_ids is not None and key in current_ids and str(record.get("transfer_id") or "") != current_ids[key]:
            continue
        timestamp = _timestamp(record)
        if timestamp < updated.get(key, -1.0):
            continue
        status = _TRANSFER_MODEL_STATUS.get(str(record.get("state")), "")
        if not status:
            continue
        done = int(record.get("completed_bytes") or 0)
        total = int(record.get("total_bytes") or 0)
        retry = record.get("retry") if isinstance(record.get("retry"), Mapping) else {}
        models[key] = {
            "status": status,
            "progress": (done / total) if total > 0 else 0.0,
            "message": str(record.get("message") or ""),
            "detail": str(record.get("message") or ""),
            "job_id": "",
            "bytes_done": done,
            "bytes_total": total,
            "transfer_id": str(record.get("transfer_id") or ""),
            "error_code": str(record.get("error_code") or ""),
            "next_attempt_at": retry.get("next_attempt_at"),
            "intent_request": record.get("intent_request"),
        }
        updated[key] = timestamp
    return models


def _normalize_resources(document: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    unavailable = document.get("unavailable", {})
    unavailable = unavailable if isinstance(unavailable, Mapping) else {}
    for name in ("vram", "ram"):
        nested = document.get(name, {})
        nested = nested if isinstance(nested, Mapping) else {}
        used = nested.get("used", document.get(f"{name}_used_bytes"))
        total = nested.get("total", document.get(f"{name}_total_bytes"))
        percent = nested.get("percent")
        if percent is None:
            percent = (float(used) / float(total) * 100.0) if used is not None and total else None
        result[name] = {"used": used, "total": total, "percent": percent}
        if used is None and total is None and name in unavailable:
            result[name]["reason"] = str(unavailable[name])
    for name in ("cpu", "gpu"):
        nested = document.get(name, {})
        if isinstance(nested, Mapping) and "percent" in nested:
            percent = nested.get("percent")
        else:
            percent = document.get(f"{name}_percent", nested if isinstance(nested, (int, float)) else None)
        result[name] = {"percent": percent}
        if percent is None and name in unavailable:
            result[name]["reason"] = str(unavailable[name])
    return result


def _normalize_storage(value: Any) -> dict[str, Any] | None:
    """Keep the storage split intact across the wire.

    The engine reports SculptR's own bytes apart from the volume's; flattening
    that into "used of total" would put the two numbers the panel needs into one
    label again. Unknown keys mean an older engine, and the reader treats a
    missing split as "not measured", never as zero.
    """
    if not isinstance(value, Mapping):
        return None
    return {
        "path": str(value.get("path", "")),
        "used": value.get("used", value.get("folder_bytes")),
        "tree_bytes": value.get("tree_bytes"),
        "deduped_bytes": value.get("deduped_bytes"),
        "total": value.get("total", value.get("disk_total")),
        "free": value.get("free"),
        "sculptr_bytes": value.get("sculptr_bytes"),
        "foreign_bytes": value.get("foreign_bytes"),
        "shared_bytes": value.get("shared_bytes"),
        "categories": value.get("categories"),
        "files": value.get("files"),
        "scanned_at": value.get("scanned_at"),
        # Why a measurement is missing travels with it: the panel says "measuring"
        # or "unavailable: <reason>" instead of turning a gap into a guess. An
        # older engine that never says either gets the honest deduction.
        "status": str(value.get("status") or ("measured" if value.get("used") is not None else "unavailable")),
        "reason": str(value.get("reason") or ""),
        "measured_seconds": value.get("measured_seconds"),
        # What could be reclaimed stays a separate reading too: the panel reports
        # the reclaimable bytes beside the ones in use, and a plan is never folded
        # into either of those numbers.
        "cleanup": (
            {
                "automatic_bytes": plan.get("automatic_bytes"),
                "automatic_files": plan.get("automatic_files"),
                "manual_bytes": plan.get("manual_bytes"),
                "manual_files": plan.get("manual_files"),
            }
            if isinstance(plan := value.get("cleanup"), Mapping)
            else None
        ),
    }


_CLIENT = BridgeClient()


def get_client(context: Any = None) -> BridgeClient:
    """Return the shared client. Never configures: a poll must not start a process.

    Use `initialize()` from an explicit user action to bind a models root.
    """
    del context
    return _CLIENT


def settings_from_context(context: Any) -> tuple[str, bool, bool] | None:
    """Read the models root and the remaining user settings from Blender preferences.

    The second element is the license authorization the client will assert. The
    hub stopped offering an acceptance switch, so it stays True.
    """
    preferences = getattr(context, "preferences", None)
    addons = getattr(preferences, "addons", None)
    if addons is None:
        return None
    try:
        entries = list(addons.items())
    except (AttributeError, TypeError):
        try:
            entries = [(key, addons[key]) for key in addons.keys()]
        except (AttributeError, KeyError, TypeError):
            return None
    for key, addon in entries:
        if "sculptr" not in str(key).lower():
            continue
        values = getattr(addon, "preferences", None)
        if values is None:
            continue
        for name in ("model_root", "models_directory", "model_directory"):
            root = getattr(values, name, "")
            if root:
                keep_awake = bool(getattr(values, "keep_awake_while_downloading", True))
                return str(root), True, keep_awake
    return None


def initialize(context: Any = None, *, keep_system_awake: bool | None = None) -> BridgeClient:
    """Explicit one-time initialization from a user action, not from a timer.

    Starts the engine when none exists and recovers it when the old process is
    confirmed gone, so panel drawing never decides process lifecycle.
    """
    settings = settings_from_context(context) if context is not None else None
    client = _CLIENT
    if settings is None:
        root = client.configured_root
        if root is None:
            return client
        if client.engine_pid is None:
            client.recover(reason="initialize")
        return client
    root, authorized, awake_from_preferences = settings
    awake = bool(keep_system_awake) if keep_system_awake is not None else awake_from_preferences
    try:
        client.configure(root, authorized, keep_system_awake=awake)
    except RuntimeError as error:
        # Root change refused while bytes are still being written, or a restart
        # deferred by crash-loop backoff: report it instead of forcing it.
        client._log_event("initialize_deferred", message=str(error)[:200])
        if client.engine_pid is None:
            client.recover(reason="initialize")
    return client


def configure(
    model_root: str | os.PathLike[str],
    license_authorized: bool = True,
    *,
    keep_system_awake: bool = True,
) -> BridgeClient:
    return _CLIENT.configure(model_root, license_authorized, keep_system_awake=keep_system_awake)


def recover(*, reason: str = "user_recovery") -> dict[str, Any]:
    return _CLIENT.recover(reason=reason)


def submit(action: str, payload: Mapping[str, Any] | None = None) -> str:
    return _CLIENT.submit(action, payload)


def cancel(job_id: str) -> None:
    _CLIENT.cancel(job_id)


def pause_transfer(transfer_id_value: str) -> dict[str, Any]:
    return _CLIENT.pause_transfer(transfer_id_value)


def resume_transfer(transfer_id_value: str) -> dict[str, Any]:
    return _CLIENT.resume_transfer(transfer_id_value)


def discard_transfer(transfer_id_value: str) -> dict[str, Any]:
    return _CLIENT.discard_transfer(transfer_id_value)


def snapshot() -> dict[str, Any]:
    return _CLIENT.snapshot()


def stop() -> None:
    # `unregister()` and the interpreter exit hook both land here, and Blender
    # can reach the destructor right after them: `shutdown_once` keeps the
    # teardown net from repeating work an explicit call already finished.
    # The grace handed to the engine is the short disable budget: the teardown
    # runs on Blender's main thread and a full grace period is what froze the
    # interface while the engine still looked healthy.
    _CLIENT.shutdown_once("bridge_stop", grace=DISABLE_SHUTDOWN_GRACE_SECONDS)


# The interpreter exit hook is the last-resort shutdown. It stays because the
# module-level singleton guarantees a destructor fires at teardown, and a
# destructor that runs *during* finalization is where Blender's interpreter has
# already partly gone (`blender.crash.txt`: ACCESS_VIOLATION in `python313.dll`
# reached from `__del__` -> `stop` -> `_log_event` -> `event` -> `_emit`).
# `shutdown_once` is what keeps that teardown net from doing the work a second
# time; the work itself belongs to `unregister()` on quit or `stop()` from an
# operator, and the engine also watches the client PID, so a missed hook can
# stall a transfer but never orphan the models root.
atexit.register(stop)
