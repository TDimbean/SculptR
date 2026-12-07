from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from .protocol import contained_path
from .storage import scan as _storage_scan


class ResourceSampler:
    def __init__(self, models_root: Path | None = None):
        self._previous_cpu = self._cpu_times()
        self._models_root = models_root
        self._storage_cache: tuple[float, dict[str, Any]] | None = None
        self._storage_seconds = 0.0

    def sample(self) -> dict[str, Any]:
        cpu = self._cpu_percent()
        ram_used, ram_total = self._memory()
        gpu, vram_used, vram_total = self._nvidia()
        result = {
            "schema": 1,
            "updated_at": time.time(),
            "cpu_percent": cpu,
            "ram_used_bytes": ram_used,
            "ram_total_bytes": ram_total,
            "gpu_percent": gpu,
            "vram_used_bytes": vram_used,
            "vram_total_bytes": vram_total,
        }
        # A metric that is missing keeps its reason in the same document, so the
        # panel can say which source answered nothing -- an absent nvidia-smi and
        # a CPU counter that gave no delta are different dead ends, and neither
        # is allowed to read as a blank N/A or as a made-up number.
        unavailable: dict[str, str] = {}
        if cpu is None:
            unavailable["cpu"] = "the CPU counters gave no usable delta"
        if ram_used is None or ram_total is None:
            unavailable["ram"] = "the OS memory counters returned nothing"
        if gpu is None or vram_used is None:
            unavailable["gpu"] = "nvidia-smi is absent or returned no utilization"
            unavailable["vram"] = "nvidia-smi is absent or returned no memory"
        if unavailable:
            result["unavailable"] = unavailable
        return result

    def measure_storage(self) -> dict[str, Any]:
        """The measured store split, on the engine's own schedule.

        The store walk used to be part of `sample`: one document, one round trip,
        and a live store that needed tens of seconds to walk. That cost every
        reading -- the panel showed four rows of nothing for the whole first walk
        of each session (measured live: the first `resources.json` appeared 36 s
        after the engine started, over a store of ~124 k files), and each later
        re-walk left the newest sample older than the bridge's stale threshold,
        so healthy readings were reported as "the engine stopped sampling". A
        measurement of the disk and a measurement of the machine answer different
        questions; only the fast one may gate the panel. `measure_storage` runs on
        its own thread and writes `storage.json`; `sample` never blocks on it.
        """
        return self._storage()

    def _storage(self) -> dict[str, Any]:
        """The measured split, cached, with the reason a measurement is missing.

        A walk of tens of thousands of files runs here, once per interval, on the
        engine's measurement thread -- never inside a panel's draw and never inside
        a metric sample (see `measure_storage`). The interval adapts to what
        a walk actually cost (a live store needed seconds, not milliseconds), and
        `invalidate_storage` makes the next measurement re-measure right after the
        events that change the answer: a download finishing, an install, a
        cleanup. `status` and `reason` are what the panel renders when the answer
        is not a number, so "not measured" never reads as a silent dead end.
        """
        now = time.monotonic()
        interval = max(30.0, min(600.0, self._storage_seconds * 8.0))
        if self._storage_cache is not None and now - self._storage_cache[0] < interval:
            return self._storage_cache[1]
        started = time.monotonic()
        reason = ""
        try:
            records = self._merged_transfer_records(self._models_root)
            report = _storage_scan(self._models_root, records)
        except Exception as error:  # a measurement failure must not outrank the metrics
            report = None
            reason = f"{type(error).__name__}: {error}"[:180]
        if report is not None:
            self._storage_seconds = time.monotonic() - started
        if report is None:
            value = {
                "path": str(self._models_root),
                "used": None,
                "total": None,
                "status": "unavailable",
                "reason": reason or "the storage scan failed",
                "measured_seconds": round(time.monotonic() - started, 2),
            }
            self._storage_cache = (now, value)
            return value
        root = Path(str(self._models_root))
        try:
            volume = shutil.disk_usage(root)
            total, free = volume.total, volume.free
        except OSError as error:
            total, free = None, None
            reason = f"{type(error).__name__}: {error}"[:180]
        manual = [
            candidate
            for candidate in report["candidates"]
            if str(candidate.get("tier")) == "manual"
        ]
        value = {
            "path": str(root),
            "used": report["deduped_bytes"],
            "total": total,
            "free": free,
            "tree_bytes": report["total_bytes"],
            "deduped_bytes": report["deduped_bytes"],
            "sculptr_bytes": report["sculptr_bytes"],
            "foreign_bytes": report["foreign_bytes"],
            "shared_bytes": report["shared_bytes"],
            "shared_paths": report["shared_paths"],
            "categories": report["bytes"],
            "files": report["files"],
            "scanned_at": report["scanned_at"],
            "status": "measured" if total is not None else "capacity_unavailable",
            "reason": reason,
            "measured_seconds": round(self._storage_seconds, 2),
            "cleanup": {
                "automatic_bytes": report["automatic_bytes"],
                "automatic_files": report["automatic_files"],
                "manual_bytes": sum(int(candidate["bytes"]) for candidate in manual),
                "manual_files": len(manual),
            },
        }
        self._storage_cache = (now, value)
        return value

    def invalidate_storage(self) -> None:
        """Drop the cached measurement so the next measurement re-walks."""
        self._storage_cache = None

    def _merged_transfer_records(self, root: Path) -> list[dict[str, Any]]:
        """The journals the storage rules need: intent joined with engine state.

        The engine writes state and the bridge writes intent; the answer to
        "is this transfer still owed bytes" needs both, and neither side alone
        has it. Read-only, so the sampler thread cannot disturb either writer.
        """
        from ..transfers import merged_records

        try:
            return list(merged_records(root, engine_alive=True))
        except OSError:
            return []

    def _cpu_percent(self) -> float | None:
        if sys.platform == "darwin":
            try:
                return round(min(100.0, os.getloadavg()[0] / max(1, os.cpu_count() or 1) * 100), 1)
            except OSError:
                return None
        current = self._cpu_times()
        previous = self._previous_cpu
        self._previous_cpu = current
        if current is None or previous is None:
            return None
        idle_delta = current[0] - previous[0]
        total_delta = current[1] - previous[1]
        if total_delta <= 0:
            return None
        return round(max(0.0, min(100.0, (1 - idle_delta / total_delta) * 100)), 1)

    @staticmethod
    def _cpu_times() -> tuple[int, int] | None:
        if sys.platform == "win32":
            idle = ctypes.c_ulonglong()
            kernel = ctypes.c_ulonglong()
            user = ctypes.c_ulonglong()
            if not ctypes.windll.kernel32.GetSystemTimes(
                ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)
            ):
                return None
            return idle.value, kernel.value + user.value
        if sys.platform.startswith("linux"):
            try:
                values = Path("/proc/stat").read_text(encoding="ascii").splitlines()[0].split()[1:]
                ticks = [int(value) for value in values]
            except (OSError, ValueError, IndexError):
                return None
            idle = ticks[3] + (ticks[4] if len(ticks) > 4 else 0)
            return idle, sum(ticks)
        try:
            load = os.getloadavg()[0]
        except (AttributeError, OSError):
            return None
        total = max(1, os.cpu_count() or 1) * 100
        busy = min(total, round(load * 100))
        return total - busy, total

    @staticmethod
    def _memory() -> tuple[int | None, int | None]:
        if sys.platform == "win32":
            class MemoryStatus(ctypes.Structure):
                _fields_ = [
                    ("length", ctypes.c_ulong),
                    ("memory_load", ctypes.c_ulong),
                    ("total_physical", ctypes.c_ulonglong),
                    ("available_physical", ctypes.c_ulonglong),
                    ("total_page_file", ctypes.c_ulonglong),
                    ("available_page_file", ctypes.c_ulonglong),
                    ("total_virtual", ctypes.c_ulonglong),
                    ("available_virtual", ctypes.c_ulonglong),
                    ("available_extended_virtual", ctypes.c_ulonglong),
                ]

            status = MemoryStatus()
            status.length = ctypes.sizeof(status)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return None, None
            return status.total_physical - status.available_physical, status.total_physical
        if sys.platform.startswith("linux"):
            try:
                rows = {}
                for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
                    key, value = line.split(":", 1)
                    rows[key] = int(value.split()[0]) * 1024
                total = rows["MemTotal"]
                return total - rows["MemAvailable"], total
            except (OSError, KeyError, ValueError):
                return None, None
        return None, None

    @staticmethod
    def _nvidia() -> tuple[float | None, int | None, int | None]:
        executable = shutil.which("nvidia-smi")
        if not executable:
            return None, None, None
        try:
            result = subprocess.run(
                [
                    executable,
                    "--query-gpu=utilization.gpu,memory.used,memory.total",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                check=True,
                text=True,
                timeout=2,
                shell=False,
            )
            values = [value.strip() for value in result.stdout.splitlines()[0].split(",")]
            return float(values[0]), int(values[1]) * 1_048_576, int(values[2]) * 1_048_576
        except (OSError, subprocess.SubprocessError, ValueError, IndexError):
            return None, None, None


def clear_cache(
    models_root: Path,
    progress=None,
    cancelled=None,
    protected=(),
) -> dict[str, Any]:
    """Empty the store's package cache with counted, cancellable steps and say what went.

    A blind `rmtree` answered nothing, and the reader of a `Clear Cache` needs
    those answers: how much is involved before anything is touched, whether the
    operation is working or standing in front of a held lock, what it removed and
    what it spared. The walk and the removal run here, on the engine's own thread
    -- never on Blender's main thread -- and report through `progress(status,
    phase, message, counters=...)` so the central Tasks queue can read
    `Clearing cache · 12,000 / 34,000 files` or `Clearing cache · 18 seconds
    elapsed` while the removal is still moving.

    `protected` names subtrees a live job still owns: today `.sculptr/cache/jobs/<id>`,
    whose cut-out images a generation is mid-way through reading and whose
    recovery artifacts let that job resume. Those are spared, and the count that
    stayed is reported rather than hidden. Installed models, the runner's
    provisioned environments and its uv package cache (`.sculptr/runner/cache`, a
    different directory) are outside this cache and were never in its reach.
    """
    control = models_root.resolve() / ".sculptr"
    if control.is_symlink():
        raise ValueError("SculptR control directory cannot be a symlink")
    cache_entry = control / "cache"

    def report(phase: str, message: str, files: tuple[int, int] | None = None) -> None:
        # Same contract the daemon's own `progress` closure answers: a phase, the
        # bytes it moved (a cache walk moves none), its sentence, and the whole
        # files it counted when it has a count to give.
        if progress is not None:
            progress(phase, 0, 0, message, files=files)

    if cache_entry.is_symlink():
        # The cache was replaced by a link somewhere else: the link is what a
        # previous run wrote, and nothing outside the store is followed.
        cache_entry.unlink()
        cache_entry.mkdir(parents=True, exist_ok=True)
        return {
            "files": 0,
            "bytes": 0,
            "removed_files": 0,
            "removed_bytes": 0,
            "skipped": [],
            "cancelled": False,
            "walk_seconds": 0.0,
            "remove_seconds": 0.0,
        }

    cache = contained_path(models_root, ".sculptr/cache")
    guarded = {Path(entry).resolve() for entry in protected}
    started = time.monotonic()
    victims: list[Path] = []
    empty_directories: list[Path] = []
    total_bytes = 0
    skipped: list[str] = []
    for directory, names, files in os.walk(cache, topdown=True):
        here = Path(directory).resolve()
        if here in guarded:
            skipped.append(str(here))
            names[:] = []
            files[:] = []
            continue
        for name in files:
            entry = Path(directory) / name
            if entry.is_symlink():
                continue
            try:
                total_bytes += entry.stat().st_size
            except OSError:
                continue
            victims.append(entry)
        if Path(directory) != cache:
            # Every directory the walk entered is a pruning candidate: a leaf
            # that only ever held files becomes empty once they are gone, and an
            # empty shell under the cache is not something a cache should keep.
            empty_directories.append(Path(directory))
    walked = time.monotonic() - started
    total = len(victims)
    report("enumerating", f"Clearing cache · {total} file(s) to remove", (0, total))
    removed_files = 0
    removed_bytes = 0
    interrupted = False
    last_report = time.monotonic()
    for position, entry in enumerate(victims, start=1):
        if cancelled is not None and cancelled():
            interrupted = True
            break
        try:
            removed_bytes += entry.stat().st_size
        except OSError:
            pass
        try:
            entry.unlink()
            removed_files += 1
        except OSError:
            continue
        now = time.monotonic()
        if now - last_report >= 2.0:
            elapsed = int(now - started)
            report(
                "clearing",
                f"Clearing cache · {removed_files} / {total} files · {elapsed} seconds elapsed",
                (removed_files, total),
            )
            last_report = now
    for directory in reversed(empty_directories):
        # A directory goes only once every file under it did, bottom-up, so the
        # walk's order is what makes this safe rather than a guess.
        if directory.resolve() in guarded or directory == cache:
            continue
        try:
            if not any(os.scandir(directory)):
                os.rmdir(directory)
        except OSError:
            continue
    cache.mkdir(parents=True, exist_ok=True)
    removal = time.monotonic() - started - walked
    report(
        "clearing",
        f"Clearing cache · {removed_files} / {total} files removed",
        (removed_files, total),
    )
    return {
        "files": total,
        "bytes": total_bytes,
        "removed_files": removed_files,
        "removed_bytes": removed_bytes,
        "skipped": skipped,
        "cancelled": interrupted,
        "walk_seconds": round(walked, 3),
        "remove_seconds": round(removal, 3),
    }
