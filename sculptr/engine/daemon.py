"""Engine-side transfer scheduler with an outer recovery boundary.

The engine, not Blender, decides when a transfer stops. Blender is a client: its
heartbeat, focus state, and timer cadence are advisory telemetry. A transfer is
paused only when the client process is *confirmed* gone, when the user pauses or
cancels, or when the engine itself is shutting down — never on a missing
heartbeat, and never on a process state we could not determine.

The loop is wrapped so that a transient IPC or disk hiccup cannot end a
multi-gigabyte download: a failed write is retried with backoff and only a
sustained failure stops the engine, and it stops by pausing transfers with their
committed bytes already fsynced.

Progress that the UI reads is telemetry (job states); progress that survives a
crash is the transfer journal in `<models root>/.sculptr/downloads/`. Losing the
first must never lose the second.
"""

from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Mapping

from ..catalog import get_model
from ..diagnostics import DiagnosticsLog, redact
from ..process import EXITED, EngineAlreadyRunning, EngineLock, ProcessWatch, ReplaceRefused, set_idle_inhibition
from ..process import process_alive
from ..process import lock_identity
from ..stages import stage_of
from ..transfers import (
    ACTIVE,
    DISCARDED,
    DISCARDED_STATE,
    INSTALLED,
    IntentJournal,
    JournalError,
    PAUSED,
    PAUSED_STATE,
    QUEUED,
    REQUESTED,
    RETRYING,
    RESUMABLE_STATES,
    TransferStateJournal,
    VERIFYING,
    WAITING,
    new_attempt_id,
    partial_directory,
    pinned_from_catalog,
    scrub_persisted_authority,
    transfer_id,
    merged_records,
)
from .hub import (
    DEFAULT_SOCKET_TIMEOUT,
    DiskError,
    DownloadHooks,
    HubClient,
    HubError,
    IntegrityError,
    LicenseAuthorizationError,
    PermanentHTTPError,
    ResumeUnsupported,
    RetryController,
    RetryPolicy,
    TransferPaused,
    check_model,
    download_model,
)
from .protocol import (
    CancelledError,
    CommandError,
    atomic_write_json,
    make_state,
    read_json,
    validate_command,
)
from .system import ResourceSampler, clear_cache
from .storage import apply_cleanup, plan_cleanup, superseded as _transfer_superseded
# The workflow registry is the same declarative graph the Models tab reads, so
# component removal re-derives "what still needs this" instead of trusting a
# list the panel happened to send.
from ..workflow import COMPONENT_BY_ID, model_pins, plan as workflow_plan, plan_is_valid as workflow_plan_is_valid, stage_selection as workflow_stage_selection, StageCombinationRefused
from ..readiness import contained_path
from ..runtime_manifest import platform_key
from platform import machine as _machine


# Advisory only: how old the client heartbeat must be before we log that the UI
# looks stalled. Shutdown depends on the client process, not on this number.
DEFAULT_CLIENT_TIMEOUT = float(os.environ.get("SCULPTR_CLIENT_TIMEOUT", "120"))
DEFAULT_SHUTDOWN_GRACE = float(os.environ.get("SCULPTR_SHUTDOWN_GRACE", "10"))
# Progress-only state writes are coalesced to roughly this interval.
STATE_FLUSH_INTERVAL = float(os.environ.get("SCULPTR_STATE_FLUSH_INTERVAL", "0.35"))
PROGRESS_LOG_INTERVAL = 5.0
ENGINE_HEARTBEAT_INTERVAL = 1.0
INTENT_POLL_INTERVAL = 1.0
# How often the engine re-reads the journal for transfers that must resume without
# a new command: offline waits, backoff windows, and work left by a dead engine.
RESUME_SWEEP_INTERVAL = float(os.environ.get("SCULPTR_RESUME_SWEEP_SECONDS", "30"))
# A resume that leaves the journal exactly where it was is not progress: three
# identical attempts, then this transfer's own backoff window decides when the
# next sweep may try again, instead of a new attempt every sweep forever.
RESUME_STALL_ATTEMPTS = max(1, int(os.environ.get("SCULPTR_RESUME_STALL_ATTEMPTS", "3")))
RESUME_STALL_MAX_BACKOFF = float(os.environ.get("SCULPTR_RESUME_STALL_MAX_BACKOFF", "900"))
JOB_ARCHIVE_LIMIT = 200
# A provisioning command that finds the install lock held by a live process waits
# this long before it tries again; the request stays queued, it is not refused.
RUNNER_LOCK_DEFER_SECONDS = float(os.environ.get("SCULPTR_RUNNER_LOCK_DEFER_SECONDS", "15"))
# Provisioning actions only: reading status or health cannot collide with an
# install, so those stay immediate and answer truthfully while one runs.
PROVISIONING_ACTIONS = frozenset({"runtime_install", "runtime_repair", "runtime_update", "runtime_uninstall"})
# Downloads are wide and serial-ish: one per model, and a small global cap so one
# 8 GB transfer cannot starve a second request or saturate the link.
MAX_CONCURRENT_DOWNLOADS = min(
    4, max(1, int(os.environ.get("SCULPTR_MAX_CONCURRENT_DOWNLOADS", "2")))
)
# How long the engine tolerates repeated failures writing its own session files
# before it stops. Long enough to ride out a brief disk or antivirus hiccup.
IO_FAILURE_GRACE = float(os.environ.get("SCULPTR_IO_FAILURE_GRACE", "120"))
# A finished check reports `not_downloaded`, so it closes its writer like a
# terminal state instead of looking interrupted at engine shutdown. `paused` is
# terminal for the *job*: the transfer itself stays resumable in the journal.
TERMINAL_STATUSES = frozenset(
    {"cancelled", "completed", "failed", "installed", "not_downloaded", "paused"}
)
PROGRESS_STATUSES = {"check_model": "checking", "download_model": "downloading", "verify_artifacts": "verifying"}
# An inference action runs several stages inside ONE job record: the background
# worker reporting that ITS stage finished is not the job finishing. Sealing the
# writer there would bury every later stage of the same job -- and with them the
# result path the import side needs to find the generated file -- so only a write
# that closes the action's final stage counts as the job's own terminal state.
INFERENCE_ACTIONS = frozenset({"generate", "repaint_texture", "enhance_detail"})
FINAL_STAGE = "finalize"
# The worker profile that owns background removal, and the catalog identity whose
# pinned checkpoint it reads. One profile and one payload identity, named once
# here, so the automatic preprocessing path and the Models card cannot end up
# provisioning two different names for the same bytes.
SEGMENT_PROFILE = "segment"
SEGMENT_MODEL_ID = "feynobg"
# A worker's own per-item progress, carried beside the sentence that describes
# it so the panel's bar and its words come from one durable record. The names are
# allowlisted here: a worker reports counters, it cannot widen the job state.
COUNTER_KEYS = frozenset(
    {
        "images_completed",
        "images_total",
        "images_removed",
        "images_preserved",
        "files_completed",
        "files_total",
        "stage_started_at",
    }
)
# A worker may also name which items it finished, as one bounded list of names,
# when the panel wants to attribute progress to a specific item (which view this
# run already matted). Names only, never a path or a message: the row that says
# "Prepared" for one tile has to be able to point at the worker that said so.
COUNTER_TEXT_KEYS = frozenset({"views_prepared"})
# Transfer journal states, mapped to the job statuses the UI already renders.
_TRANSFER_STATUS = {
    "queued": "queued",
    ACTIVE: "downloading",
    "retrying": "retrying",
    WAITING: "waiting",
    VERIFYING: "verifying",
    PAUSED_STATE: "paused",
    INSTALLED: "installed",
    "failed": "failed",
    DISCARDED_STATE: "cancelled",
}


# Provisioning lives in its own module so the daemon stays a dispatcher: the
# runner shares the download engine's journals and reporting, not its HF client.
from .runtime_setup import RunnerInstaller, RuntimeSetupError
from ..runtime import (
    RUNNER_MODEL_ID,
    environment_interpreter,
    read_state as runner_read_state,
    runner_root,
    venv_base_missing,
)
from ..runtime_manifest import PROFILES as RUNNER_PROFILES, RUNNER_VERSION
from ..readiness import artifact_truth, ModelArtifactsMissing


class RuntimeNotInstalledError(RuntimeError):
    pass


class StateJournal:
    """Persists job state and keeps terminal state past the session directory.

    The UI process deletes the session directory when it replaces an engine, and
    that used to take every job state with it. Terminal states are mirrored under
    `<models root>/.sculptr/jobs/`, which survives and is readable by the UI and
    by the next engine.
    """

    def __init__(
        self,
        states_directory: Path,
        archive_directory: Path,
        log: DiagnosticsLog,
        *,
        flush_interval: float = STATE_FLUSH_INTERVAL,
    ) -> None:
        self.states_directory = states_directory
        self.archive_directory = archive_directory
        self.log = log
        self.flush_interval = max(0.0, float(flush_interval))

    def persist(self, state: dict[str, Any]) -> None:
        """Best-effort telemetry write. The transfer journal holds the truth."""
        try:
            atomic_write_json(self.states_directory / f"{state['job_id']}.json", state)
        except OSError as error:
            # A stalled session write must not cancel a running transfer; the UI
            # can still read durable progress from the transfer journal.
            self.log.event(
                "state_write_failed",
                job=state.get("job_id"),
                status=state.get("status"),
                error=redact(str(error))[:200],
                severity="warning",
            )
        if state.get("status") in TERMINAL_STATUSES:
            self.archive(state)

    def archive(self, state: dict[str, Any]) -> None:
        try:
            atomic_write_json(self.archive_directory / f"{state['job_id']}.json", state)
        except OSError as error:
            self.log.event(
                "state_archive_failed",
                job=state.get("job_id"),
                error=redact(str(error))[:200],
                severity="warning",
            )
            return
        self._prune()

    def _prune(self) -> None:
        try:
            entries = sorted(
                self.archive_directory.glob("*.json"),
                key=lambda path: path.stat().st_mtime,
                reverse=True,
            )
        except OSError:
            return
        for stale in entries[JOB_ARCHIVE_LIMIT:]:
            try:
                stale.unlink()
            except OSError:
                pass


class JobStateWriter:
    """One job's view of the journal: coalesce progress, force transitions."""

    def __init__(
        self,
        command: dict[str, Any],
        journal: StateJournal,
        on_terminal: Callable[[], None],
    ) -> None:
        self._command = command
        self._journal = journal
        self._on_terminal = on_terminal
        self._lock = threading.Lock()
        self._pending: dict[str, Any] | None = None
        self._next_write = 0.0
        self._transition_key: tuple[Any, ...] | None = None
        self._terminal = False
        # When each stage first wrote this job, from the stage's own first write.
        # The panel shows elapsed activity for a stage that exposes no fraction,
        # and measures it from here rather than from a redraw it cannot see.
        self._stage_started: dict[str, float] = {}

        # A worker's counters are facts about this job, not a snapshot of one
        # moment: once the segmenter says "4 images prepared", a later geometry
        # write must not silence the row that reports it. Only allowlisted names
        # are kept, and a later worker stating the same name overwrites it.
        self._counters: dict[str, Any] = {}

    def _job_status(self, status: str, phase: str) -> str:
        """Map a worker's stage-terminal word onto the job's own status.

        `completed` written by a stage of an inference action -- the background
        worker finishing its pass, a provisioning coming up healthy -- says nothing
        about the job: the geometry worker still has to run, and the record that
        closes the job is the one that names the result. Only that write may end
        the record, so an intermediate stage keeps the job's progress status and a
        later stage can still be recorded against it.
        """
        action = str(self._command.get("action") or "")
        if status != "completed" or action not in INFERENCE_ACTIONS:
            return status
        if stage_of(phase, status, action) == FINAL_STAGE:
            return status
        return PROGRESS_STATUSES.get(action, "running")

    def update(
        self,
        status: str,
        phase: str,
        message: str,
        *,
        completed_bytes: int = 0,
        total_bytes: int = 0,
        error_code: str | None = None,
        output: str | None = None,
        counters: Mapping | None = None,
        destination: Mapping | None = None,
        import_state: str | None = None,
        stages: list | None = None,
        geometry: str | None = None,
    ) -> dict[str, Any]:
        """Write at once for a status/phase transition or terminal state, else coalesce.

        `counters` carries a worker's own per-item progress (images done/total)
        beside the sentence that describes it, so the panel's bar and its words
        come from one durable record rather than from two claims that can
        disagree. Only the names below are carried: a worker cannot widen the
        job state with whatever it happens to write.
        """
        if counters:
            for key in COUNTER_KEYS:
                value = counters.get(key)
                if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0:
                    self._counters[key] = value
            for key in COUNTER_TEXT_KEYS:
                value = counters.get(key)
                # Bounded and name-shaped: a worker names items, it does not get
                # to hand the journal a message of arbitrary length.
                if isinstance(value, str) and value and len(value) <= 120:
                    self._counters[key] = value
        # A stage's own `completed` is not the job's: map it before anything is
        # written, so the record, its transition key, and the terminal rule all
        # speak the job's status and never a stage's.
        status = self._job_status(status, phase)
        state = self._state(
            status,
            phase,
            message,
            completed_bytes,
            total_bytes,
            error_code,
            output,
            destination=destination,
            import_state=import_state,
            stages=stages,
            geometry=geometry,
        )
        transition = (status, phase, error_code, output, import_state)
        with self._lock:
            if self._terminal:
                return state
            now = time.monotonic()
            if transition != self._transition_key or status in TERMINAL_STATUSES or now >= self._next_write:
                self._write_locked(state, transition)
                self._next_write = now + self._journal.flush_interval
            else:
                # Only the newest coalesced snapshot matters; older ones are noise.
                self._pending = state
            if status in TERMINAL_STATUSES:
                self._terminal = True
                self._pending = None
        if status in TERMINAL_STATUSES:
            self._on_terminal()
        return state

    def flush(self) -> None:
        """Persist the newest coalesced snapshot, if one is outstanding."""
        with self._lock:
            if self._pending is not None and not self._terminal:
                state = self._pending
                self._write_locked(
                    state,
                    (
                        state["status"],
                        state["phase"],
                        state.get("error_code"),
                        state.get("output"),
                        state.get("import_state"),
                    ),
                )
                self._pending = None

    def interrupt(self, reason: str) -> None:
        """Close a job the engine could not finish before it stopped."""
        self.update(
            "paused",
            "interrupted",
            f"Engine stopped ({reason}); saved bytes are resumable",
            error_code="engine_interrupted",
        )

    def _state(
        self,
        status: str,
        phase: str,
        message: str,
        completed_bytes: int,
        total_bytes: int,
        error_code: str | None,
        output: str | None,
        *,
        destination: Mapping | None = None,
        import_state: str | None = None,
        stages: list | None = None,
        geometry: str | None = None,
    ) -> dict[str, Any]:
        state = make_state(
            self._command["job_id"],
            self._command["action"],
            status,
            phase,
            message,
            completed_bytes=completed_bytes,
            total_bytes=total_bytes,
            error_code=error_code,
            output=output,
        )
        # Which Blender document this job's result belongs to, carried into every
        # write of the record so the durable row can answer that question long
        # after the session that queued it died. The command states it once; a
        # command that continues an existing job (a transport clean-up) inherits
        # the row's own destination rather than restating a newer one.
        recorded = self._command.get("destination")
        if not isinstance(recorded, dict) and isinstance(destination, Mapping):
            recorded = destination
        if isinstance(recorded, dict):
            state["destination"] = dict(recorded)
        # The stages THIS job was queued with, kept in every write of the record
        # so the five rows answer for the job rather than for the checkboxes the
        # panel happens to show while it runs: a toggle mid-flight cannot move a
        # stage that already ran or was skipped, and a row from an older build
        # names no stages, which leaves the panel's own view as the only answer.
        # A command that continues a job (a transport clean-up, an import
        # verdict) inherits the row's stage set rather than restating a newer one.
        recorded_stages = self._command.get("workflow")
        if not isinstance(recorded_stages, (list, tuple)) and isinstance(stages, (list, tuple)):
            recorded_stages = stages
        if isinstance(recorded_stages, (list, tuple)):
            state["workflow"] = [str(name)[:64] for name in recorded_stages][:8]
        recorded_geometry = self._command.get("geometry_component")
        if not isinstance(recorded_geometry, str) and isinstance(geometry, str):
            recorded_geometry = geometry
        if isinstance(recorded_geometry, str) and recorded_geometry:
            state["geometry_component"] = recorded_geometry[:64]
        if import_state:
            state["import_state"] = import_state
        if self._command.get("model_id"):
            state["model_id"] = self._command["model_id"]
        if self._command.get("transfer_id"):
            state["transfer_id"] = self._command["transfer_id"]
        for key, value in self._counters.items():
            state.setdefault(key, value)
        stage = stage_of(phase, status, self._command["action"])
        if stage:
            stamp = self._stage_started.get(stage)
            if stamp is None:
                stamp = time.time()
                self._stage_started[stage] = stamp
            state["stage_started_at"] = stamp
        return state

    def _write_locked(self, state: dict[str, Any], transition: tuple[Any, ...]) -> None:
        self._transition_key = transition
        self._journal.persist(state)


class EngineDaemon:
    def __init__(
        self,
        session_directory: Path,
        models_directory: Path,
        nonce: str,
        *,
        hub: HubClient | None = None,
        client_timeout: float | None = None,
        client_pid: int | None = None,
        shutdown_grace: float | None = None,
        log: DiagnosticsLog | None = None,
    ) -> None:
        self.session_directory = session_directory.resolve()
        self.models_directory = models_directory.resolve()
        self.nonce = nonce
        self.log = log or DiagnosticsLog(self.models_directory / ".sculptr" / "logs" / "engine.log")
        self.hub = hub or HubClient(
            socket_timeout=DEFAULT_SOCKET_TIMEOUT, retry=RetryPolicy(), log=self.log
        )
        self.client_timeout = (
            float(client_timeout) if client_timeout is not None else DEFAULT_CLIENT_TIMEOUT
        )
        self.client_pid = client_pid
        self.shutdown_grace = (
            float(shutdown_grace) if shutdown_grace is not None else DEFAULT_SHUTDOWN_GRACE
        )
        self.commands_directory = self.session_directory / "commands"
        self.states_directory = self.session_directory / "states"
        self.signals_directory = self.session_directory / "signals"
        self.archive_directory = self.models_directory / ".sculptr" / "jobs"
        self.installs_directory = self.models_directory / ".sculptr" / "installs"
        self.journal = StateJournal(self.states_directory, self.archive_directory, self.log)
        # Durable transfer records: the engine is the only writer of these.
        self.transfers = TransferStateJournal(self.models_directory)
        # UI-owned intent records; the engine reads them to honour pause/discard.
        self.intents = IntentJournal(self.models_directory)
        self._stop = threading.Event()
        self._threads: set[threading.Thread] = set()
        self._writers: dict[str, JobStateWriter] = {}
        self._cancelled_jobs: set[str] = set()
        self._pause_flags: dict[str, threading.Event] = {}
        self._job_models: dict[str, str] = {}
        self._records: dict[str, dict[str, Any]] = {}
        self._progress_logged_at: dict[str, float] = {}
        self._active_models: set[str] = set()
        # Transfer ids this engine already reported as history; one line each per
        # engine lifetime, so a sweep cannot bury the log under a record that stays
        # on disk because nothing here may delete it.
        self._superseded_logged: set[str] = set()
        # Commands waiting for a provisioning to finish, keyed by job id and holding
        # the monotonic time they may try again. In-memory only on purpose: the
        # command file stays on disk, so an engine that dies mid-wait hands the
        # same request to its successor instead of losing it.
        self._command_deferrals: dict[str, float] = {}
        self._lock = threading.Lock()
        self._download_slots = threading.Semaphore(MAX_CONCURRENT_DOWNLOADS)
        self._started_at = time.monotonic()
        self._sampler = ResourceSampler(self.models_directory)
        self._sampler_thread: threading.Thread | None = None
        self._storage_thread: threading.Thread | None = None
        self._engine_lock: EngineLock | None = None
        self._shutdown_reason = "engine_exit"
        self._stall_reported_at = 0.0
        self._intent_checked_at = 0.0
        self._io_failed_at = 0.0
        self._io_failures = 0
        self._exit_recorded = False
        # A retained process handle (Windows) or pidfd (Linux) gives the engine a
        # client-lifetime answer it can wait on, rather than inferring death from
        # how often the UI writes a file.
        self._watch: ProcessWatch | None = (
            ProcessWatch(client_pid) if client_pid is not None else None
        )

    def run(self, poll_interval: float = 0.1) -> None:
        for directory in (
            self.commands_directory,
            self.states_directory,
            self.signals_directory,
            self.models_directory,
            self.archive_directory,
            self.installs_directory,
        ):
            directory.mkdir(parents=True, exist_ok=True)
        self.log.bind(session=self.nonce, pid=os.getpid())
        try:
            self._engine_lock = EngineLock(self.models_directory / ".sculptr" / "engine.lock").acquire()
        except EngineAlreadyRunning as error:
            self.log.event(
                "engine_already_running", holder=error.pid, models=str(self.models_directory)
            )
            raise
        self.log.event(
            "engine_start",
            models=str(self.models_directory),
            session=str(self.session_directory),
            client_pid=self.client_pid,
            client_lifetime_supported=self._watch.supported if self._watch else False,
            http_timeout=self.hub.socket_timeout,
            max_downloads=MAX_CONCURRENT_DOWNLOADS,
        )
        # Sampling starts here, not after the startup work: the panel answers what
        # the machine says, and that question has no dependency on what the engine
        # is about to do. Started after the startup sweep, the Resources panel had
        # no reading at all for the whole walk -- measured live over the user's
        # store (~124 k files): the first sample appeared 25-40 s after the engine
        # started, four rows of nothing beside a running engine.
        self._start_sampler()
        # A durable record an older build wrote still carries authority keys
        # nothing reads any more. They are removed here, on the engine lock this
        # engine already holds, so no second engine can be mid-write on them, and
        # only the count of what left is reported: the values stay where they are
        # until the file that held them is replaced. A record this pass cannot
        # rewrite still reads pruned, so a fault is logged and left to the next
        # engine rather than ending this one.
        try:
            scrub_persisted_authority(
                self.models_directory, engine_lock=self._engine_lock, log=self.log
            )
        except (ValueError, JournalError) as error:
            self.log.event("authority_scrub_skipped", error=str(error))
        # Persisted records are made honest BEFORE anything is reclaimed: a record
        # whose credited bytes are gone must say so, and the cleanup plan must
        # decide on states that agree with the disk it is about to act on.
        self._reconcile_installed_payloads()
        # Owned bytes that are conclusively disposable are reclaimed here, on the
        # engine lock this engine already holds, before any transfer resumes: a
        # sweep that starts downloading first would race a removal it cannot see.
        # The pass is a plan plus a per-file removal, so a fault leaves the rest
        # for the next engine, and a second pass over a clean root removes nothing.
        self._startup_storage_cleanup()
        next_heartbeat = 0.0
        next_sweep = 0.0
        try:
            self._start_sampler()
            while not self._stop.is_set():
                try:
                    now = time.monotonic()
                    if now >= next_heartbeat:
                        self._write_heartbeat()
                        next_heartbeat = now + ENGINE_HEARTBEAT_INTERVAL
                    if self._client_gone():
                        break
                    if now >= next_sweep:
                        # Repeated, not just startup: a transfer parked offline or
                        # waiting on backoff must resume while this engine lives,
                        # and a journal fault here is retried on the next sweep
                        # instead of ending the engine before it begins.
                        self._resume_transfers()
                        next_sweep = now + RESUME_SWEEP_INTERVAL
                    self._consume_commands()
                    self._sync_intents()
                    if self._io_failures:
                        # A clean round proves the fault was transient: the grace
                        # window must restart, or a single old failure would age the
                        # engine out minutes later.
                        self._io_failures = 0
                        self._io_failed_at = 0.0
                except (OSError, JournalError) as error:
                    if not self._note_io_failure(error):
                        break
                self._stop.wait(poll_interval)
        except (OSError, JournalError) as error:
            # Sampler or teardown hit storage trouble: pause work, do not cancel it.
            self._note_io_failure(error)
            self._shutdown_reason = "io_unavailable"
        except Exception as error:
            # Anything unexpected still has to leave an exit record behind, or the
            # client sees a silent disappearance instead of a diagnosable crash.
            self.log.exception("engine_crashed", fields={"error": redact(str(error))})
            self._shutdown_reason = "engine_crash"
        finally:
            self._shutdown()

    def stop(self, reason: str = "stop_called") -> None:
        self._shutdown_reason = reason
        self._stop.set()

    def _note_io_failure(self, error: OSError) -> bool:
        """Ride out a transient session/disk failure; stop only if it persists.

        Returns False when the failure is sustained enough that the engine should
        shut down — pausing transfers rather than cancelling them.
        """
        now = time.monotonic()
        self._io_failures += 1
        if self._io_failed_at == 0.0:
            self._io_failed_at = now
        elapsed = now - self._io_failed_at
        delay = min(30.0, 0.5 * (2 ** min(self._io_failures, 6)))
        self.log.event(
            "engine_io_failure",
            error=redact(str(error))[:200],
            consecutive=self._io_failures,
            elapsed=round(elapsed, 1),
            retry_in=round(delay, 1),
            severity="warning",
        )
        if elapsed >= IO_FAILURE_GRACE:
            self.log.event("engine_io_unavailable", elapsed=round(elapsed, 1))
            self._shutdown_reason = "io_unavailable"
            return False
        self._stop.wait(min(delay, 5.0))
        return True

    def _write_heartbeat(self) -> None:
        """Engine liveness for the UI. Failure is telemetry, never fatal."""
        try:
            atomic_write_json(
                self.session_directory / "engine-heartbeat.json",
                {"schema": 1, "session": self.nonce, "updated_at": time.time(), "pid": os.getpid()},
            )
        except OSError as error:
            self.log.event(
                "engine_heartbeat_failed", error=redact(str(error))[:200], severity="warning"
            )

    def _client_gone(self) -> bool:
        """End only on a *confirmed* client exit. Unknown is not dead.

        The UI process can stall (long import, big redraw, locked screen) without
        dying; a stalled UI still owns its downloads and gets them back when it
        resumes. So only `EXITED` from a process we can verify ends the engine.
        """
        if self._watch is None:
            return False
        state = self._watch.state()
        if state == EXITED:
            self._shutdown_reason = "client_gone"
            self.log.event("client_gone", client_pid=self.client_pid)
            return True
        age = self._client_heartbeat_age()
        if age > self.client_timeout and time.monotonic() - self._stall_reported_at >= 30.0:
            self._stall_reported_at = time.monotonic()
            self.log.event(
                "client_stalled",
                heartbeat_age=round(age, 1),
                client_pid=self.client_pid,
                process_state=state,
                action="keeping_engine_alive",
            )
        return False

    def _client_heartbeat_age(self) -> float:
        try:
            return max(0.0, time.time() - (self.session_directory / "client-heartbeat.json").stat().st_mtime)
        except OSError:
            return max(0.0, time.monotonic() - self._started_at)

    def _start_sampler(self) -> None:
        """Resource sampling runs on its own thread, away from the transfer loop.

        `nvidia-smi` and Windows counter reads can block or hit a transient
        sharing violation; neither may delay command handling or a checkpoint.
        The store walk gets its OWN thread for a second reason: a live store
        needed tens of seconds to walk (~124 k files, measured 18-38 s), and one
        document shared with the metrics meant the panel had no readings at all
        until that first walk finished, and each re-walk then aged the newest
        sample past the bridge's stale threshold. Two documents, two schedules,
        one question each.
        """
        thread = threading.Thread(target=self._sample_loop, name="sculptr-resources", daemon=True)
        self._sampler_thread = thread
        thread.start()
        measure = threading.Thread(target=self._storage_loop, name="sculptr-storage", daemon=True)
        self._storage_thread = measure
        measure.start()

    def _sample_loop(self) -> None:
        failures = 0
        while not self._stop.is_set():
            try:
                sample = self._sampler.sample()
                atomic_write_json(self.session_directory / "resources.json", sample)
                failures = 0
                self._stop.wait(1.0)
            except Exception as error:
                # Whatever the sampler or the write does wrong, the thread stays
                # alive: an exception that escaped this loop would end it
                # silently, and the panel would keep answering N/A beside an
                # engine that looks healthy. The reason is reported, the
                # readings that worked are unaffected, and the next sample gets
                # another chance.
                failures += 1
                delay = min(30.0, 1.0 * (2 ** min(failures, 5)))
                self.log.event(
                    "resources_stale",
                    error=redact(str(error))[:200],
                    consecutive=failures,
                    retry_in=round(delay, 1),
                    severity="warning",
                )
                self._stop.wait(delay)
        if self._sampler_thread is not None:
            self._sampler_thread = None

    def _storage_loop(self) -> None:
        """Measure the store on its own schedule and write its own document.

        The walk is the only expensive part of what the panel answers, so it gets
        its own thread and its own file: the metric rows stay fresh at about one
        write a second, and the store line reports the answer it actually has --
        including how long that walk cost and how many seconds ago it ran. A
        failure here is stated in the document (`status` plus `reason`), never
        carried over into the metrics.
        """
        written: tuple[str, str] | None = None
        failures = 0
        while not self._stop.is_set():
            try:
                measurement = self._sampler.measure_storage()
                # Nothing is rewritten while it is the same answer: the cached
                # value would otherwise be re-serialized on every metric round.
                key = (str(measurement.get("scanned_at") or ""), str(measurement.get("status") or ""))
                if key != written:
                    atomic_write_json(
                        self.session_directory / "storage.json",
                        {"schema": 1, "updated_at": time.time(), "storage": measurement},
                    )
                    written = key
                failures = 0
            except Exception as error:
                # A walk that failed is stated in the document the panel reads,
                # so the reader sees the reason rather than a store line that
                # silently stops answering. The thread still stays alive.
                failures += 1
                self.log.event(
                    "storage_measurement_failed",
                    error=redact(str(error))[:200],
                    consecutive=failures,
                    severity="warning",
                )
            self._stop.wait(1.0)
        if self._storage_thread is not None:
            self._storage_thread = None

    def _install_lock_fields(self) -> list[str]:
        """The raw evidence the runner install lock recorded, in its own order.

        The lock's content is the whole answer to "who holds this lock": the O_EXCL
        creation wrote it, so nothing else can claim a holder. A reader that cannot
        parse even a pid sees an empty list, which is the honest "unheld or corrupt"
        — a lock nobody can name defends nothing.
        """
        path = runner_root(self.models_directory) / ".installer-lock"
        try:
            with path.open("r", encoding="utf-8") as stream:
                return stream.readline().split()
        except OSError:
            return []

    def _installer_lock_holder(self) -> tuple[int | None, float | None]:
        """The pid and start time the runner install lock recorded, if readable.

        The lock's content is the whole evidence of who holds it: `<pid> <epoch>`
        (plus the operation identity T-069 added, which this reader ignores).
        Unreadable means unheld or corrupt, which is stale rather than live — a
        lock nobody can name cannot defend bytes against an engine that is about
        to write them.
        """
        fields = self._install_lock_fields()
        try:
            pid = int(fields[0])
        except (IndexError, ValueError):
            return None, None
        try:
            started = float(fields[1])
        except (IndexError, ValueError):
            started = None
        return pid, started

    def _install_lock_holder(self) -> dict[str, Any]:
        """Who owns the install lock, stated completely — or why nothing does.

        T-069's invariant: a panel may only say "this request waits for the install
        lock" once the lock's owner is nameable. The lock file is the OS-enforced
        authority, so everything in here comes from it plus one liveness probe:
        pid, whether that process is still on this machine, the moment the lock was
        acquired, and the operation whose job id the lock recorded. `state` answers
        the three cases a reader can be in — held by a live process, held by a
        process this machine cannot find (stale, recoverable), and no lock at all.
        Nothing is invented: an unreadable or unnamed lock says so.
        """
        fields = self._install_lock_fields()
        if not fields:
            return {
                "state": "free",
                "path": str(runner_root(self.models_directory) / ".installer-lock"),
                "holder_pid": None,
                "holder_alive": False,
                "acquired_at": None,
                "job_id": "",
                "action": "",
                "subject": "",
                "reason": "No install lock exists on this store",
            }
        try:
            pid = int(fields[0])
        except (IndexError, ValueError):
            return {
                "state": "unnamed",
                "path": str(runner_root(self.models_directory) / ".installer-lock"),
                "holder_pid": None,
                "holder_alive": False,
                "acquired_at": None,
                "job_id": "",
                "action": "",
                "subject": "",
                "reason": "The install lock names no process, so it is stale by the holder rule",
            }
        try:
            acquired = float(fields[1])
        except (IndexError, ValueError):
            acquired = None
        try:
            alive = process_alive(pid)
        except OSError:
            alive = False
        # A pid number is recycled, so "a process with this number is alive" is not
        # the holder's identity: the moment the process began is comparable with the
        # moment the lock was written, and a process that began AFTER the lock
        # cannot have written it. That number is a tenant, the holder is gone, and
        # the lock is stale -- reclaimable, not a claim that a live neighbour owns
        # the bytes. A probe the OS refuses answers unknown, and unknown never
        # reclaims: the safe direction is to wait, with a reason the reader can act
        # on, rather than to run a second installer over bytes that may be mid-write.
        stale, started, identity = lock_identity(pid, acquired)
        return {
            "state": "held" if not stale else "stale",
            "path": str(runner_root(self.models_directory) / ".installer-lock"),
            "holder_pid": pid,
            "holder_alive": alive,
            "holder_started_at": started,
            "holder_identity": identity,
            "acquired_at": acquired,
            "job_id": str(fields[2]) if len(fields) > 2 else "",
            "action": str(fields[3]) if len(fields) > 3 else "",
            "subject": " ".join(str(field) for field in fields[4:]) if len(fields) > 4 else "",
            "reason": (
                f"No process {pid} exists on this machine, so the lock is stale"
                if not alive
                else (
                    f"Process {pid} began after the lock was written, so the number is recycled and the holder is gone"
                    if identity == "reused"
                    else (
                        "A live process holds the install lock; this OS cannot check its identity, so the lock is not taken over"
                        if identity == "unknown"
                        else "A live process holds the install lock"
                    )
                )
            ),
        }

    def _provisioning_running(self) -> bool:
        """True only while a process that is actually alive holds the install lock.

        Age is not the test. A lock written by an engine that died mid-install used
        to age out hours later and refuse every new install during that window with
        a message that named no cause and offered nothing to do; the process that
        wrote it is gone, so its bytes belong to nobody. A pid this machine cannot
        find makes the lock stale, and the engine takes it over below.
        """
        pid, _started = self._installer_lock_holder()
        if pid is None:
            return False
        return process_alive(pid) and self._install_lock_holder()["holder_identity"] != "reused"

    def _startup_storage_cleanup(self) -> None:
        """Reclaim the bytes cleanup can prove are SculptR's and nobody's else.

        Runs on the engine lock this engine already holds, before the first sweep:
        a resuming transfer could otherwise be mid-write on a file the plan named.
        Automatic tier only — the manual kinds stay behind an explicit request the
        user confirms. What left is logged per file and summed, so a reader can
        compare the account before and after.
        """
        try:
            records = merged_records(self.models_directory, engine_alive=True)
            plan = plan_cleanup(
                self.models_directory,
                records,
                provisioning_running=self._provisioning_running(),
            )
        except (OSError, ValueError) as error:
            self.log.event("storage_cleanup_skipped", error=redact(str(error))[:200], severity="warning")
            return
        applied = apply_cleanup(plan, self.log)
        self.log.event(
            "storage_cleanup_startup",
            considered=plan.get("reclaimable_files", 0),
            bytes=plan.get("reclaimable_bytes", 0),
            removed=applied["removed_files"],
            reclaimed=applied["removed_bytes"],
            sculptr_bytes=plan.get("sculptr_bytes"),
            foreign_bytes=plan.get("foreign_bytes"),
            shared_bytes=plan.get("shared_bytes"),
            errors=len(applied["errors"]),
        )
        if applied["removed_files"]:
            # Bytes left the tree: the panel's next reading must measure the store
            # as it is now, not the account that predates this pass.
            self._sampler.invalidate_storage()

    def _externally_selected(self, locations: Mapping[str, Any], pin: str) -> bool:
        """True when a verified place outside the store answers this pin now."""
        entries = locations.get("locations") if isinstance(locations, dict) else None
        entry = (entries or {}).get(pin) if entries else None
        if not isinstance(entry, dict) or str(entry.get("selected") or "") != "external":
            return False
        return any(
            isinstance(place, dict) and str(place.get("state") or "") == "verified" and place.get("path")
            for place in (entry.get("external") or ())
        )

    def _reconcile_installed_payloads(self) -> None:
        """Make a persisted record honest when the bytes it credits are gone.

        A journal that reads `installed` while the file it credits is no longer on
        disk is not a completed transaction any more — the weights were deleted
        after the fact, by the user or by a removal elsewhere — and left alone it
        is the one state that lets the card say "Installed" with nothing behind it
        and offer nothing to press. Reconciling here is what keeps persisted jobs
        and real files in agreement after a restart: the record becomes `failed`
        with a reason the reader can act on, so Retry re-fetches and no
        presentation layer has to guess. Only records the current manifest still
        pins are examined; a superseded record's absent files are history, not a
        broken install. Nothing is re-fetched by this pass.
        """
        examined = 0
        repaired = []
        for record in self.transfers.iter():
            if record.get("state") != INSTALLED:
                continue
            model_id = str(record.get("model_id") or "")
            if not model_id or model_id == RUNNER_MODEL_ID:
                # The runner's own truth is the environment probe, which already
                # reports an environment the health check cannot find; its payload
                # paths are relative to the runner root, not the models root, so
                # joining them here would be a wrong answer, not a repair.
                continue
            if _transfer_superseded(record, self.models_directory):
                continue
            identifier = str(record.get("transfer_id") or "")
            if not identifier:
                continue
            missing = []
            locations = self._artifact_locations()
            for path, entry in (record.get("files") or {}).items():
                if not isinstance(entry, dict) or not entry.get("installed"):
                    continue
                if self._externally_selected(locations, str(path)):
                    # The bytes this transfer installed answer from a place the user
                    # registered and this build verified, so the store-relative path
                    # is not owed on disk -- readiness answers the model from the
                    # registered place, and saying otherwise here would fail a
                    # transfer whose checkpoint lives elsewhere by design.
                    continue
                try:
                    size = os.stat(self.models_directory / str(path)).st_size
                except OSError:
                    missing.append(str(path))
                    continue
                expected = entry.get("size")
                if isinstance(expected, int) and not isinstance(expected, bool) and expected >= 0:
                    if size != expected:
                        missing.append(str(path))
            examined += 1
            if not missing:
                continue
            repaired.append((identifier, model_id, len(missing)))
            self.log.event(
                "installed_payload_missing",
                transfer_id=identifier,
                model_id=model_id,
                missing=", ".join(missing)[:400],
                severity="warning",
            )
            self._finish(
                record,
                "failed",
                phase="payload_missing",
                message="Installed bytes are no longer on disk; press Retry to fetch them again",
                error_code="payload_missing",
            )
        if repaired:
            self.log.event(
                "installed_payload_reconciled",
                examined=examined,
                records=len(repaired),
                severity="warning",
            )

    def _storage_cleanup(self, command: dict[str, Any], writer: JobStateWriter, progress) -> None:
        """Report or act on the storage plan the user asked for.

        `preview` is the whole point of the manual tier: the user reads the bytes
        and the reason before anything can act on them, and this pass leaves every
        file in place. `apply` acts on the automatic tier unconditionally, and on
        the manual kinds only when the request carries the user's own confirmation
        — a job alone cannot ask for those removals, which is why the flag is part
        of the command and not a default.
        """
        payload = dict(command.get("payload") or {})
        tier = str(payload.get("tier") or "automatic")
        decision = str(payload.get("decision") or "preview")
        confirmed = payload.get("user_confirmed") is True
        if decision == "apply" and tier == "manual" and not confirmed:
            writer.update(
                "failed",
                "confirm",
                "Manual cleanup needs the user's confirmation",
                error_code="manual_cleanup_unconfirmed",
            )
            return
        try:
            plan = plan_cleanup(
                self.models_directory,
                merged_records(self.models_directory, engine_alive=True),
                provisioning_running=self._provisioning_running(),
                tier=tier,
            )
        except (OSError, ValueError) as error:
            writer.update("failed", "plan", f"Storage plan unavailable: {redact(str(error))[:200]}")
            return
        counts = {"completed_bytes": 0, "total_bytes": plan.get("reclaimable_bytes", 0)}
        summary = (
            f"Cleanup would free {plan.get('reclaimable_files', 0)} file(s) "
            f"({plan.get('reclaimable_bytes', 0)} bytes); nothing removed"
            if decision == "preview"
            else None
        )
        if decision == "preview":
            writer.update("completed", "preview", summary, **counts)
            self.log.event(
                "storage_cleanup_preview",
                tier=tier,
                files=plan.get("reclaimable_files", 0),
                bytes=plan.get("reclaimable_bytes", 0),
            )
            return
        applied = apply_cleanup(
            plan,
            self.log,
            confirm=True if tier != "manual" else confirmed,
            tiers=("automatic",) if tier != "manual" else ("automatic", "manual"),
        )
        message = (
            f"Cleanup removed {applied['removed_files']} file(s) "
            f"({applied['removed_bytes']} bytes)"
        )
        if applied["errors"]:
            message += f"; {len(applied['errors'])} could not be removed"
        writer.update(
            "completed" if not applied["errors"] else "failed",
            "applied",
            message,
            completed_bytes=applied["removed_bytes"],
            total_bytes=plan.get("reclaimable_bytes", 0),
            **({"error_code": "cleanup_incomplete"} if applied["errors"] else {}),
        )
        if decision == "apply":
            # Any apply pass, one that removed bytes or one that removed none,
            # makes the plan the panel quoted and the tree disagree: the pass
            # itself proved the candidates are gone or unremovable. Re-measure
            # immediately so the reclaimable figure the reader reads next is the
            # tree's own answer, not a cached scan from before the button.
            self._sampler.invalidate_storage()

    def _resume_transfers(self) -> None:
        """Re-open unfinished authorized transfers after a restart, same transfer id.

        Nothing is replayed from the command queue: the journal is the source of
        truth, so a command the UI never re-sends still resumes.
        """
        resumed = 0
        online: bool | None = None
        for record in self.transfers.iter():
            state = record.get("state")
            if state not in RESUMABLE_STATES and state != PAUSED_STATE:
                continue
            identifier = str(record.get("transfer_id") or "")
            if any(item.get("transfer_id") == identifier for item in self._records.values()):
                # Running in this engine already: the journal is current, not stale.
                continue
            intent = self.intents.load(identifier)
            model_id = str(record.get("model_id") or intent.get("model_id") or "")
            if not model_id:
                continue
            if _transfer_superseded(record, self.models_directory):
                # Same derivation the storage rules use: model id plus pinned
                # manifest. A record whose identity the current manifest does not
                # pin is history — resuming it would fetch a manifest nobody reads
                # and count bytes the current artifact does not own, which is how
                # the panel came to show three runner totals at once. Nothing here
                # deletes it: it stays on disk for the diagnostics reader, and this
                # sweep says so once instead of re-offering a transfer that cannot
                # advance.
                self._note_superseded_transfer(model_id, identifier)
                continue
            if intent.get("request") == DISCARDED:
                # A confirmed discard is the user's final decision and it applies
                # whatever state the transfer is in — including one the user
                # paused earlier. Closing it also removes its payload store.
                self._finish(record, DISCARDED_STATE, phase="discarded", message="Discarded by user")
                self._discard_payload(model_id, record)
                continue
            if state == PAUSED_STATE and intent.get("request") != REQUESTED:
                # A pause is the user's decision. It resumes only when the user
                # asks again, and then from the committed offset — never from zero.
                continue
            retry = record.get("retry") if isinstance(record.get("retry"), dict) else {}
            next_try = retry.get("next_attempt_at")
            if isinstance(next_try, (int, float)) and next_try > time.time():
                # Backoff survives an engine restart. The next sweep picks it up
                # instead of hammering a server that just refused this transfer.
                continue
            if intent.get("request") == PAUSED:
                self._finish(record, PAUSED_STATE, error_code="paused", message="Paused by user")
                continue
            authorization = intent.get("authorization") or record.get("authorization") or {}
            if authorization.get("license_required") and not authorization.get("license_authorized"):
                # Authorized later by the user; the intent keeps the intent paused.
                self._finish(
                    record,
                    PAUSED_STATE,
                    error_code="license_authorization_required",
                    message="License authorization required before resume",
                )
                continue
            if online is None:
                online = self._online_available()
            if not online:
                self._update(record, state=WAITING, error_code="offline", message="Waiting for network")
                continue
            if self._note_resume_stall(record, identifier):
                # The transfer is where it was when this engine last asked it to
                # continue, so a new attempt now would be a loop, not progress.
                # Its own durable backoff window decides when the next sweep may
                # try, and the record says what the reader can press. The check
                # runs before the claim: declining to start must not leave the
                # transfer claimed by an engine that never started it.
                continue
            if not self._claim_model(model_id):
                continue
            if model_id == RUNNER_MODEL_ID:
                # Provisioning owns its own channel and its own reporting. The
                # transfer it opened is keyed by the pseudo-model id, which the
                # catalog cannot resolve, so resuming it through `download_model`
                # asked the catalog for a model that is not one and answered
                # "Unknown model" every sweep. The runner handler is the same
                # transaction the card's Resume button sends: one installation
                # box, the workers this transfer covered, bytes resumed from the
                # offsets the journal already holds.
                command = self._runner_resume_command(record, identifier, state)
            else:
                command = {
                    "schema": 1,
                    "session": self.nonce,
                    "job_id": f"resume-{uuid.uuid4().hex[:12]}",
                    "action": "download_model",
                    "model_id": model_id,
                    "transfer_id": identifier,
                    "license_authorized": bool(authorization.get("license_authorized")),
                    "resumed_from": state,
                }
            self.log.event(
                "transfer_resume",
                transfer=identifier,
                model_id=model_id,
                action=command["action"],
                from_state=state,
                completed_bytes=record.get("completed_bytes"),
                total_bytes=record.get("total_bytes"),
            )
            self._spawn(command)
            resumed += 1
        if resumed:
            self.log.event("transfers_resumed", count=resumed)

    def _note_superseded_transfer(self, model_id: str, identifier: str) -> None:
        """Say once that a record is history, and leave it exactly where it is.

        The record stays on disk: an identity the current manifest stopped pinning
        is nobody's to erase, and a reader auditing the journals can still follow
        it. What must not happen is the engine treating it as work — a resume of a
        superseded transfer fetches bytes the current artifact does not own, and a
        sweep that re-announced it every thirty seconds would fill the log.
        """
        if identifier in self._superseded_logged:
            return
        self._superseded_logged.add(identifier)
        self.log.event(
            "superseded_transfer",
            transfer=identifier,
            model_id=model_id,
        )

    def _resume_progress_signature(self, record: dict[str, Any]) -> str:
        """What one transfer holds now: bytes, and each file's committed position.

        State is deliberately not part of it: this method's own caller writes a
        state when it stalls a resume, and a signature that moved with that write
        would hand the transfer back a fresh budget every sweep.
        """
        files = record.get("files") or {}
        positions = sorted(
            f"{path}:{int(entry.get('offset') or 0)}"
            f"{'*' if entry.get('installed') else ''}{'+' if entry.get('verified') else ''}"
            for path, entry in files.items()
            if isinstance(entry, dict)
        )
        return f"{int(record.get('completed_bytes') or 0)}|{','.join(positions)}"

    def _note_resume_stall(self, record: dict[str, Any], identifier: str) -> bool:
        """True when this sweep must not re-enqueue: the resume changed nothing.

        The counter travels in the transfer's own retry record, so an engine
        restart escalates the same transfer instead of starting a fresh budget,
        and the wait it opens is a window on the next sweep -- not a cancelled
        job and not a user pause: nothing here pretends the reader pressed a
        button, and the bytes the transfer holds stay untouched.
        """
        retry = dict(record.get("retry") or {})
        signature = self._resume_progress_signature(record)
        stalls = int(retry.get("resume_stalls") or 0)
        if retry.get("resume_progress") != signature:
            retry["resume_progress"] = signature
            retry["resume_stalls"] = 0
            self._update(record, retry=retry)
            return False
        stalls += 1
        retry["resume_stalls"] = stalls
        if stalls < RESUME_STALL_ATTEMPTS:
            self._update(record, retry=retry)
            return False
        delay = min(
            RESUME_SWEEP_INTERVAL * float(2 ** (stalls - RESUME_STALL_ATTEMPTS)),
            RESUME_STALL_MAX_BACKOFF,
        )
        message = "No progress since the last resume. Press Retry, then Repair."
        retry.update(
            {
                "consecutive_failures": int(retry.get("consecutive_failures") or 0) + 1,
                "last_error": message,
                "last_error_code": "resume_stalled",
                "next_attempt_at": time.time() + delay,
            }
        )
        self._update(
            record,
            retry=retry,
            state=RETRYING,
            phase="stalled",
            message=message,
            error_code="resume_stalled",
        )
        self.log.event(
            "resume_stalled",
            transfer=identifier,
            stalls=stalls,
            backoff_seconds=round(delay),
            severity="warning",
        )
        return True

    def _runner_resume_command(
        self, record: dict[str, Any], identifier: str, from_state: str
    ) -> dict[str, Any]:
        """The provisioning request that resumes one runner transfer.

        The workers come from the transfer's own manifest, so a resume provisions
        the set that transfer covered -- and re-credits, without re-fetching, the
        artifacts its journal already marks installed or verified. A manifest
        whose entries name no profile falls back to the pinned set, which is what
        the Runner card sends for one transaction.
        """
        profiles: list[str] = []
        for entry in record.get("manifest") or ():
            for name in entry.get("profiles") or ():
                if str(name) not in profiles:
                    profiles.append(str(name))
        if not profiles:
            profiles = [str(name) for name in RUNNER_PROFILES]
            self.log.event(
                "runner_resume_profile_names_missing",
                transfer=identifier,
                action="using_pinned_profiles",
                severity="warning",
            )
        return {
            "schema": 1,
            "session": self.nonce,
            "job_id": f"resume-{uuid.uuid4().hex[:12]}",
            "action": "runtime_install",
            "model_id": RUNNER_MODEL_ID,
            "transfer_id": identifier,
            "payload": {"profiles": profiles},
            "resumed_from": from_state,
        }

    def _online_available(self) -> bool:
        """Cheap pre-flight so a resume does not start against a dead network.

        Only a reachability failure means offline. Any other fault is treated as
        online: the hub retries with backoff and the no-progress window pauses the
        transfer, which is better than parking every resume on a probe that broke.
        """
        try:
            with socket.create_connection(("huggingface.co", 443), timeout=2.0):
                return True
        except OSError:
            return False
        except Exception as error:
            self.log.event(
                "online_probe_failed",
                error=redact(str(error)),
                severity="warning",
                action="treating_as_online",
            )
            return True

    def _spawn(self, command: dict[str, Any]) -> None:
        self.log.event(
            "job_start",
            job=command["job_id"],
            action=command["action"],
            model_id=command.get("model_id"),
            transfer=command.get("transfer_id"),
        )
        thread = threading.Thread(
            target=self._run_job,
            args=(command,),
            name=f"sculptr-{command['action']}-{command['job_id'][:8]}",
            daemon=True,
        )
        with self._lock:
            self._threads.add(thread)
            self._job_models[str(command["job_id"])] = str(command.get("model_id") or "")
        thread.start()

    def _sync_intents(self) -> None:
        """Honour user pause/discard decisions recorded in the intent journal."""
        now = time.monotonic()
        if now - self._intent_checked_at < INTENT_POLL_INTERVAL:
            return
        self._intent_checked_at = now
        for job_id, record in list(self._records.items()):
            identifier = str(record.get("transfer_id") or "")
            intent = self.intents.load(identifier)
            if not intent:
                continue
            request = intent.get("request")
            if request == PAUSED:
                flag = self._pause_flags.get(job_id)
                if flag is not None and not flag.is_set():
                    flag.set()
                    self.log.event("transfer_pause_requested", transfer=identifier, job=job_id)
            elif request == DISCARDED:
                self._cancelled_jobs.add(job_id)
                self.log.event("transfer_discard_requested", transfer=identifier, job=job_id)
        # A job queued behind a download slot has no journal record yet. It must
        # honour the same decisions, or a pause clicked while queued is ignored
        # until the hub happens to start writing.
        pending = [job_id for job_id in self._pause_flags if job_id not in self._records]
        if not pending:
            return
        for intent in self.intents.iter():
            model_id = str(intent.get("model_id") or "")
            request = intent.get("request")
            if not model_id or request not in (PAUSED, DISCARDED):
                continue
            identifier = str(intent.get("transfer_id") or "")
            for job_id in pending:
                if self._job_models.get(job_id) != model_id:
                    continue
                if request == PAUSED:
                    flag = self._pause_flags.get(job_id)
                    if flag is not None and not flag.is_set():
                        flag.set()
                        self.log.event("transfer_pause_requested", transfer=identifier, job=job_id)
                else:
                    self._cancelled_jobs.add(job_id)
                    self.log.event("transfer_discard_requested", transfer=identifier, job=job_id)

    def _shutdown(self) -> None:
        """Pause work in a recoverable order: evidence first, then join workers."""
        self._stop.set()
        for flag in self._pause_flags.values():
            flag.set()
        interrupted = sorted(self._records)
        # Record what was still in flight *before* draining: a worker that never
        # returns must still leave a resumable record behind.
        self._pause_active(reason=self._shutdown_reason)
        self._write_exit_record(interrupted)
        self._drain_workers()
        # A worker that outlived the drain grace may still hold an in-memory record.
        # Pause it now — before the records are dropped — so nothing is left ACTIVE.
        self._pause_active(reason=self._shutdown_reason)
        self._records.clear()
        self._pause_flags.clear()
        if self._sampler_thread is not None:
            self._sampler_thread.join(timeout=2.0)
            self._sampler_thread = None
        if self._storage_thread is not None:
            # Bounded and short: a walk that is still running when the engine is
            # asked to stop is not allowed to decide how long the stop takes. Its
            # document simply stays as the last measurement it completed.
            self._storage_thread.join(timeout=0.5)
            self._storage_thread = None
        if self._engine_lock is not None:
            if any(thread.is_alive() for thread in self._threads):
                # A worker is still inside a write. Keep the lock until this process
                # exits, which also ends that thread; releasing it early would let a
                # second engine touch the same payload while the first is still busy.
                self.log.event(
                    "engine_lock_held",
                    workers=",".join(t.name for t in self._threads if t.is_alive()),
                    severity="warning",
                )
            else:
                # Release only after every worker has been joined.
                self._engine_lock.release()
                self._engine_lock = None
        if self._watch is not None:
            self._watch.close()
            self._watch = None
        self.log.event("engine_exit", reason=self._shutdown_reason, interrupted=interrupted)

    def _pause_active(self, *, reason: str) -> None:
        """Mark every in-flight transfer paused, keeping its committed offsets."""
        skip = {INSTALLED, DISCARDED_STATE, PAUSED_STATE, "failed", "cancelled"}
        for snapshot in list(self._records.values()):
            identifier = str(snapshot.get("transfer_id") or "")
            if snapshot.get("state") in skip:
                # An already-paused record keeps the reason it was paused for;
                # rewriting it as `engine_stopped` would hide the real cause.
                continue
            try:
                for attempt in range(3):
                    try:
                        # Re-read the durable record: a worker may have committed a
                        # newer checkpoint (or closed the transfer) between the
                        # snapshot above and this write. Writing the snapshot would
                        # rewind recorded bytes; overwriting a closed state would
                        # hide the pause/install/discard reason the worker recorded.
                        record = self.transfers.load(identifier) or snapshot
                        if record.get("state") in skip:
                            break
                        self._update(
                            record,
                            state=PAUSED_STATE,
                            error_code="engine_stopped",
                            message=f"Engine stopped ({reason}); saved bytes are resumable",
                            phase="paused",
                        )
                        break
                    except (OSError, JournalError) as error:
                        if attempt == 2:
                            raise
                        time.sleep(0.2)
            except (OSError, JournalError) as error:
                # An ACTIVE record left behind would look live to the next engine
                # while nothing is writing it, so this failure is an error, not a
                # warning: it needs to be visible in diagnostics.
                self.log.event(
                    "transfer_pause_failed",
                    transfer=identifier,
                    error=redact(str(error)),
                    severity="error",
                )

    def _drain_workers(self) -> None:
        """Let workers commit and exit, join them within a budget, then close writers."""
        deadline = time.monotonic() + self.shutdown_grace
        for thread in tuple(self._threads):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            thread.join(timeout=min(max(0.0, remaining), 5.0))
        abandoned = sorted(thread.name for thread in self._threads if thread.is_alive())
        if abandoned:
            self.log.event(
                "workers_abandoned", workers=",".join(abandoned), grace=self.shutdown_grace
            )
        for job_id, writer in list(self._writers.items()):
            writer.interrupt(self._shutdown_reason)
            self._writers.pop(job_id, None)

    def _write_exit_record(self, interrupted: list[str]) -> None:
        """Write the exit record *before* draining, so a hung worker still explains itself."""
        record = {
            "schema": 1,
            "session": self.nonce,
            "pid": os.getpid(),
            "reason": self._shutdown_reason,
            "exited_at": time.time(),
            "active_jobs": sorted(self._writers),
            "interrupted_transfers": interrupted,
        }
        try:
            atomic_write_json(self.session_directory / "engine-exit.json", record)
        except OSError:
            self.log.event("exit_record_failed", reason=self._shutdown_reason, severity="warning")
        self._exit_recorded = True

    def _consume_commands(self) -> None:
        try:
            paths = sorted(self.commands_directory.glob("*.json"))
        except OSError as error:
            raise error
        for path in paths:
            try:
                command = validate_command(read_json(path), self.nonce)
            except (OSError, ValueError, json.JSONDecodeError, CommandError) as error:
                self._write_invalid_state(path.stem, str(error))
                try:
                    path.unlink()
                except OSError:
                    pass
                continue
            cancel_signal = self.signals_directory / f"{command['job_id']}.cancel"
            if cancel_signal.exists():
                # Cancelled before its worker ever started, and checked BEFORE the
                # deferral rule: a request that waits for a live install is still a
                # queued request, and the queue's Cancel control has to be able to
                # stop it now, not only once the lock frees. The command file goes
                # off the queue here so the sweep never picks it up again, and
                # nothing else is touched — no download opens, no installed file
                # goes, a resumable transfer keeps its journal and committed bytes.
                # The terminal Cancelled state is what keeps the row out of the
                # queue after a Blender restart, instead of re-animating as active.
                try:
                    path.unlink()
                except OSError:
                    self.log.event(
                        "command_unlink_failed", job=command["job_id"], severity="warning"
                    )
                    continue
                self._write_state(
                    command,
                    "cancelled",
                    "cancelled",
                    "Cancelled before it started; nothing was downloaded, installed, or removed",
                    error_code="user_cancelled",
                )
                self.log.event("queued_cancel", job=command["job_id"], action=command["action"])
                try:
                    # The marker is spent: leaving it would let a later request
                    # that happens to carry this job id vanish without a trace.
                    cancel_signal.unlink(missing_ok=True)
                except OSError:
                    self.log.event(
                        "cancel_signal_stuck", job=command["job_id"], severity="warning"
                    )
                continue
            if self._command_deferral_waiting(command):
                # The file stays where it is: a queued request that cannot act yet
                # is not a failed one, and the next sweep (or the next engine) picks
                # it up the same way.
                continue
            try:
                path.unlink()
            except OSError:
                # A command the UI is still replacing will be read again; leaving
                # it is safer than losing it on a transient sharing violation.
                self.log.event(
                    "command_unlink_failed", job=command["job_id"], severity="warning"
                )
                continue
            if command["action"] == "shutdown":
                try:
                    self._write_state(command, "completed", "shutdown", "Engine stopped")
                except OSError as error:
                    # Bookkeeping, never the decision. The live store showed the
                    # consequence of letting it raise: cleanup had pruned the
                    # session's `states` directory, the acknowledgement failed,
                    # `stop()` never ran and the engine kept running while the
                    # client waited -- `Stop Engine` timed out, the child was
                    # terminated with no exit record and no paused journals.
                    # The shutdown still happens; only the record is missing, and
                    # that missing record is named here.
                    self.log.event(
                        "state_write_failed",
                        job=command["job_id"],
                        phase="shutdown",
                        error=redact(str(error)),
                        severity="warning",
                    )
                requested = command.get("grace")
                if isinstance(requested, (int, float)) and not isinstance(requested, bool):
                    # The client asks for less than this engine's own budget when
                    # the shutdown is someone else's deadline -- disabling the
                    # add-on must not hold Blender's main thread for a whole grace
                    # period. The engine settles inside the smaller budget, so the
                    # client's wait sees an exit instead of a timed-out engine it
                    # then has to terminate. Nothing is skipped: the exit record,
                    # the paused transfers and the flushed writers all still run,
                    # only inside a shorter window and with a named abandonment.
                    self.shutdown_grace = min(self.shutdown_grace, max(0.2, float(requested)))
                self.stop(command.get("reason") or "shutdown_command")
                return
            model_id = command.get("model_id")
            if model_id and not self._claim_model(model_id):
                self._write_state(
                    command,
                    "failed",
                    "busy",
                    "Model already has an active job",
                    error_code="model_busy",
                )
                continue
            self._spawn(command)

    def _claim_model(self, model_id: str) -> bool:
        with self._lock:
            if model_id in self._active_models:
                return False
            self._active_models.add(model_id)
            return True

    def _command_deferral_waiting(self, command: dict[str, Any]) -> bool:
        """True while this command must wait for a provisioning that is live.

        Two commands for the same transaction can reach the engine at once — a
        double click, or a resume issued while an install still runs — and only one
        may own the bytes. The loser used to be buried as a failure the user read as
        "another install is running" with nothing to do about it. Here the request
        stays queued: its file stays on disk, and the sweep that finds the lock free
        runs it, so a wait costs a few seconds and never a lost click. Reading status
        or health is never deferred; those answer truthfully mid-install.
        """
        job_id = command["job_id"]
        now = time.monotonic()
        due = self._command_deferrals.get(job_id)
        if due is not None and now < due:
            return True
        if command["action"] not in PROVISIONING_ACTIONS or not self._provisioning_running():
            self._command_deferrals.pop(job_id, None)
            return False
        self._command_deferrals[job_id] = now + RUNNER_LOCK_DEFER_SECONDS
        self.log.event(
            "runner_command_deferred",
            job=job_id,
            action=command["action"],
            reason="provisioning is live; this request waits for it",
            retry_in=RUNNER_LOCK_DEFER_SECONDS,
        )
        return True

    def _requeue_command(self, command: dict[str, Any]) -> None:
        """Put a provisioning request back in the queue for the next sweep.

        Same job id, same validated payload: the request the lock race stole still
        has to reach the user. A fresh deferral window keeps the sweep from spinning
        on it, and a failed rewrite is logged rather than silently swallowing the
        click that asked for this install.
        """
        self._command_deferrals[command["job_id"]] = time.monotonic() + RUNNER_LOCK_DEFER_SECONDS
        try:
            atomic_write_json(self.commands_directory / f"{command['job_id']}.json", command)
        except OSError as error:
            self.log.event(
                "command_requeue_failed",
                job=command["job_id"],
                error=str(error)[:200],
                severity="warning",
            )

    def _runtime_lock(self, command: dict[str, Any]) -> tuple[Path | None, str]:
        """One installer per models root, enforced by the OS, not by a flag.

        The lock is created atomically (O_EXCL) so two engines, or an engine plus a
        reopened Blender session, cannot provision the same bytes at once. What
        makes a leftover lock reclaimable is the holder, not the clock: the file
        names the pid that wrote it, and a process this machine cannot find owned
        nothing any more. The old rule was an age window, and it produced a fault
        everyone saw: an engine killed mid-install left a lock that refused every
        later install for six hours straight with the message "another runner
        install is already running" — true of a corpse, useless to the user, and
        the reason provisioning never restarted.

        T-069 adds what the file RECORDS, not what it enforces: besides the pid and
        the moment of acquisition it names the operation that owns it (job id,
        action, subject). The panel's promise — a task that waits for a lock must
        be able to name the lock's owner — needs that identity, and the lock itself
        is the only honest place to read it back from, since the lock is the
        authority that the OS already enforces.
        """
        path = runner_root(self.models_directory) / ".installer-lock"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            return None, "lock_directory_unwritable"
        payload = dict(command.get("payload") or {})
        subject = " ".join(
            str(name) for name in (payload.get("profiles") or ()) if str(name)
        ) or str(command.get("model_id") or "")
        for _attempt in range(2):
            try:
                handle = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except OSError:
                holder = self._install_lock_holder()
                if holder["state"] == "held":
                    # Only a live process whose identity agrees with the lock may
                    # defend the bytes; a recycled pid or a corpse does not.
                    return None, "install_already_running"
                try:
                    path.unlink()
                except OSError:
                    self.log.event("runtime_lock_stuck", path=str(path), severity="warning")
                    return None, "install_already_running"
                self.log.event(
                    "runtime_lock_reclaimed",
                    holder_pid=holder["holder_pid"],
                    holder_identity=holder["holder_identity"],
                    reason=holder["reason"],
                )
                continue
            try:
                os.write(
                    handle,
                    f"{os.getpid()} {time.time()} {command['job_id']} {command['action']} {subject}\n".encode(),
                )
            finally:
                os.close(handle)
            self.log.event(
                "runtime_lock_acquired",
                job=command["job_id"],
                action=command["action"],
                subject=subject,
                pid=os.getpid(),
            )
            return path, ""
        return None, "install_already_running"

    def _release_runtime_lock(self, path: Path | None) -> None:
        if path is not None:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                # A lock we cannot remove is still owned by the OS; the stale rule
                # makes the next attempt safe.
                self.log.event("runtime_lock_stuck", path=str(path), severity="warning")

    def _runtime(self, command: dict[str, Any], writer: JobStateWriter, progress, cancelled) -> None:
        """Run one runner provisioning transaction through the job's reporting."""
        job_id = command["job_id"]
        payload = dict(command.get("payload") or {})
        profiles = tuple(dict.fromkeys(str(name) for name in (payload.get("profiles") or ())))

        def report(status: str, phase: str, message: str, **counts) -> None:
            writer.update(status, phase, message, **counts)
            self._log_progress(job_id, command["action"], phase, int(counts.get("completed_bytes") or 0),
                               int(counts.get("total_bytes") or 0), message)

        def paused() -> bool:
            return self._stop.is_set() or self._pause_flags[job_id].is_set()

        installer = RunnerInstaller(self.models_directory, self.intents, self.transfers, self.log, self.nonce)

        if command["action"] == "runtime_status":
            state = runner_read_state(self.models_directory) or {}
            if not state:
                writer.update("failed", "status", "Runner not installed", error_code="runtime_not_installed")
                return
            recorded = state.get("profiles") or {}
            pairs = recorded.items() if isinstance(recorded, dict) else [
                (entry.get("profile"), entry) for entry in recorded if isinstance(entry, dict)
            ]
            ready = [name for name, info in pairs if info.get("healthy")]
            writer.update(
                "completed",
                "status",
                f"{state.get('runner_version') or RUNNER_VERSION}: ready profiles {', '.join(ready) or 'none'}",
            )
            return

        if command["action"] == "runtime_health":
            results = installer.health(profiles or None)
            unhealthy = [name for name, info in results.items() if not (info or {}).get("healthy")]
            if unhealthy:
                writer.update("failed", "health", f"Health checks failed: {', '.join(unhealthy)}", error_code="runtime_unhealthy")
            else:
                writer.update("completed", "health", "Runner health checks passed")
            return

        lock, reason = self._runtime_lock(command)
        if lock is None:
            if reason == "install_already_running":
                # Reached only when a provisioning started between the queue check
                # and this lock. The request is put back and marked waiting: the
                # user sees one install running and this one behind it, and the
                # sentence says what to expect instead of blaming an invisible
                # neighbour. Nothing is lost, because the command file is rewritten
                # before this job's writer closes.
                self._requeue_command(command)
                holder = self._install_lock_holder()
                writer.update(
                    "queued",
                    "waiting",
                    (
                        f"Runner provisioning by process {holder['holder_pid']} "
                        f"(job {holder['job_id'] or 'unnamed'}) holds the install lock; "
                        "this request runs when it finishes"
                        if holder["state"] == "held"
                        else "The install lock names no live process; this request will take it over"
                    ),
                    error_code="runner_provisioning_busy",
                )
                return
            writer.update(
                "failed",
                "lock",
                "The install lock cannot be written here; provisioning is stopped and nothing was removed",
                error_code=reason,
            )
            return
        try:
            if command["action"] == "runtime_uninstall":
                installer.uninstall(report, cancelled)
                writer.update("completed", "uninstalled", "Runner environments removed")
                return
            result = installer.provision(command, report, cancelled, paused)
            # provision answers with a summary of the run; the per-profile verdicts
            # live under "health", which is the only thing that may mark the runner
            # Ready. Reading the summary itself as profiles crashed the job.
            outcome = (result or {}).get("health") or {}
            unhealthy = [name for name, info in outcome.items() if not (info or {}).get("healthy")]
            if unhealthy:
                # Transfer bytes completed; the runner is still not Ready. Claiming
                # otherwise would advertise support the health checks refused.
                writer.update(
                    "failed",
                    "health",
                    f"Artifacts installed, health checks failed: {', '.join(unhealthy)}",
                    error_code="runtime_unhealthy",
                )
            else:
                # The job closes with the numbers the transfer journal committed,
                # not with the phase the last progress report happened to be in:
                # provisioning that verified every artifact and health-checked
                # every profile owes a completed job, so a stopped engine cannot
                # mistake a finished transaction for an interrupted one.
                writer.update(
                    "completed",
                    "installed",
                    f"Runner ready: {', '.join(profiles) or 'no profile'}",
                    completed_bytes=int((result or {}).get("credited_bytes") or 0),
                    total_bytes=int((result or {}).get("total_bytes") or 0),
                )
        finally:
            self._release_runtime_lock(lock)

    def _protected_cache_paths(self) -> tuple[Path, ...]:
        """A cache workspace a live job still owns.

        `.sculptr/cache/jobs/<job_id>` is not packaging: it holds the cut-out
        images a generation is reading right now and the artifacts that let an
        interrupted job resume, so `Clear Cache` spares the ones a live job names.
        A workspace with no live state -- the job completed, failed, cancelled, or
        its state was archived -- is nobody's to keep and goes with the rest.
        """
        workspaces = self.models_directory / ".sculptr" / "cache" / "jobs"
        if not workspaces.is_dir():
            return ()
        protected = []
        for entry in workspaces.iterdir():
            try:
                status = str(json.loads((self.states_directory / f"{entry.name}.json").read_text(encoding="utf-8")).get("status") or "")
            except (OSError, json.JSONDecodeError, AttributeError):
                continue
            if status not in TERMINAL_STATUSES:
                protected.append(entry)
        return tuple(protected)

    def _run_job(self, command: dict[str, Any]) -> None:
        job_id = command["job_id"]
        writer = JobStateWriter(command, self.journal, lambda: self._writers.pop(job_id, None))
        self._writers[job_id] = writer
        self._pause_flags.setdefault(job_id, threading.Event())
        action = command["action"]
        running_status = PROGRESS_STATUSES.get(action, "running")
        cancelled = self._cancelled(command, job_id)

        def progress(
            phase: str,
            completed: int,
            total: int,
            message: str,
            *,
            files: tuple[int, int] | None = None,
        ) -> None:
            status = "installed" if phase == "installed" else running_status
            counters = None
            if files:
                # A verifier that counts whole files reports them here, so the
                # card's "2 / 7 files verified" is the verifier's own count and
                # never a byte fraction dressed up as a file count.
                done, items = files
                counters = {"files_completed": done, "files_total": items}
            writer.update(
                status,
                phase,
                message,
                completed_bytes=completed,
                total_bytes=total,
                counters=counters,
            )
            self._log_progress(job_id, action, phase, completed, total, message)

        try:
            if action == "check_model":
                self._check(command, writer, progress, cancelled)
            elif action == "download_model":
                self._download(command, writer, progress)
            elif action == "clear_cache":
                # Measured, not assumed: a Clear Cache that never started because
                # another operation owns the store is a different fact from one
                # that is walking files, and the reader has to see which of the
                # two happened. The removal itself counts what it took and what it
                # spared, so the Tasks row can answer `how far along` while it runs.
                wait_started = time.monotonic()
                with self._lock:
                    busy = any(thread is not threading.current_thread() for thread in self._threads)
                if busy:
                    writer.update(
                        "failed",
                        "waiting",
                        "Clear Cache did not start · another operation still holds the store",
                        error_code="cache_busy",
                    )
                    self.log.event(
                        "clear_cache_waiting",
                        job=job_id,
                        waited=round(time.monotonic() - wait_started, 3),
                        severity="warning",
                    )
                    return
                writer.update("running", "clearing", "Clearing cache")
                facts = clear_cache(
                    self.models_directory,
                    progress,
                    cancelled,
                    self._protected_cache_paths(),
                )
                self.log.event(
                    "cache_cleared",
                    job=job_id,
                    files=facts["files"],
                    bytes=facts["bytes"],
                    removed_files=facts["removed_files"],
                    removed_bytes=facts["removed_bytes"],
                    kept=len(facts["skipped"]),
                    walk_seconds=facts["walk_seconds"],
                    remove_seconds=facts["remove_seconds"],
                    cancelled=facts["cancelled"],
                )
                if facts["cancelled"]:
                    writer.update(
                        "cancelled",
                        "clearing",
                        f"Cache clear stopped · {facts['removed_files']} of {facts['files']} file(s) removed",
                    )
                    return
                summary = (
                    f"Cache cleared · {facts['removed_files']} of {facts['files']} file(s), "
                    f"{facts['removed_bytes']} bytes in {facts['walk_seconds'] + facts['remove_seconds']}s"
                )
                if facts["skipped"]:
                    summary += f" · {len(facts['skipped'])} live job workspace(s) kept"
                writer.update("completed", "complete", summary)
            elif action == "storage_cleanup":
                # Accounting and reclaim on request: the plan answers without
                # touching a file, and `apply` acts only on the automatic tier,
                # which protocol.py already limited to conclusive candidates.
                self._storage_cleanup(command, writer, progress)
            elif action == "verify_artifacts":
                # The full digest pass runs HERE, on the engine's own thread, so
                # hashing a multi-gigabyte checkpoint never sits in Blender's main
                # thread: the queue row carries the verified bytes, the total and
                # the final verdict while the interface stays responsive.
                self._verify_artifacts(command, writer, progress, cancelled)
            elif action == "component_remove":
                self._component_remove(command, writer, progress, cancelled)
            elif action == "transport_finalize":
                self._transport_finalize(command, writer)
            elif str(action).startswith("runtime_"):
                # One runner transaction; protocol.py already refused anything
                # outside its own RUNNER_ACTIONS set.
                self._runtime(command, writer, progress, cancelled)
            else:
                self._inference(command, writer, cancelled)
        except CancelledError:
            if command.get("transfer_id"):
                self._record_cancel(command, writer, job_id)
            else:
                interrupted = self._stop.is_set() and not self._cancel_requested(job_id)
                if interrupted:
                    writer.update(
                        "paused",
                        "interrupted",
                        f"Engine stopped ({self._shutdown_reason}); saved bytes are resumable",
                        error_code="engine_interrupted",
                    )
                    self.log.event(
                        "job_interrupted", job=job_id, action=action, reason=self._shutdown_reason
                    )
                else:
                    writer.update("cancelled", "cancelled", "Cancelled")
                    self.log.event("job_cancelled", job=job_id, action=action)
        except TransferPaused as error:
            # Covers user pause, no-progress window, and a failed checkpoint: all
            # three keep every fsynced byte and wait for an explicit or automatic
            # resume instead of restarting from zero.
            self._record_pause(writer, job_id, error)
        except LicenseAuthorizationError as error:
            writer.update(
                "failed",
                "license",
                str(error),
                error_code="license_authorization_required",
            )
            self.log.exception("job_license", fields={"job": job_id, "action": action})
        except ModelArtifactsMissing as error:
            # Its own answer, not a runner's and not a guess: the message names the
            # component the readiness authority could not prove, so the reader
            # presses Check on the right card rather than re-downloading a model
            # that may already be complete.
            writer.update("failed", "artifacts", redact(str(error)), error_code="model_artifacts_missing")
            self.log.exception(
                "job_artifacts",
                fields={
                    "job": job_id,
                    "action": action,
                    "stage": getattr(error, "stage", ""),
                    "artifact": getattr(error, "artifact", ""),
                },
            )
        except RuntimeSetupError as error:
            code = str(getattr(error, "code", "") or "setup")
            writer.update("failed", "runtime", redact(str(error)), error_code=f"runtime_{code}")
            self.log.exception(
                "job_runtime_setup",
                fields={"job": job_id, "action": action, "error_code": f"runtime_{code}"},
            )
        except RuntimeNotInstalledError:
            writer.update("failed", "runtime", "Runtime not installed", error_code="runtime_not_installed")
            self.log.exception("job_runtime", fields={"job": job_id, "action": action})
        except (HubError, ValueError, OSError, subprocess.SubprocessError) as error:
            code = _failure_code(error)
            writer.update("failed", _failure_phase(error), redact(str(error)), error_code=code)
            self.log.exception(
                "job_failed", fields={"job": job_id, "action": action, "error_code": code}
            )
        except Exception as error:  # A worker bug must never drop a job state silently.
            writer.update(
                "failed",
                "error",
                redact(f"Unexpected {error.__class__.__name__}: {error}"),
                error_code="engine_error",
            )
            self.log.exception("job_crashed", fields={"job": job_id, "action": action})
        finally:
            writer.flush()
            model_id = command.get("model_id")
            with self._lock:
                if model_id:
                    self._active_models.discard(model_id)
                self._threads.discard(threading.current_thread())
            self._records.pop(job_id, None)
            self._pause_flags.pop(job_id, None)
            self._job_models.pop(job_id, None)

    def _record_cancel(self, command: dict[str, Any], writer: JobStateWriter, job_id: str) -> None:
        """A cancelled download stays resumable: its bytes are kept, its intent waits."""
        record = self._records.get(job_id)
        identifier = command.get("transfer_id")
        intent = self.intents.load(str(identifier)) if identifier else {}
        discarded = intent.get("request") == DISCARDED
        if record is not None:
            try:
                self._finish(
                    record,
                    DISCARDED_STATE if discarded else PAUSED_STATE,
                    error_code="discarded" if discarded else "cancelled",
                    phase="discarded" if discarded else "cancelled",
                    message="Discarded by user"
                    if discarded
                    else "Cancelled; saved bytes kept until you resume or discard",
                )
            except (OSError, JournalError) as error:
                self.log.event(
                    "transfer_close_failed",
                    transfer=identifier,
                    error=redact(str(error))[:200],
                    severity="warning",
                )
        if discarded:
            self._discard_payload(str(command.get("model_id") or ""), record or {})
        writer.update(
            "cancelled",
            "discarded" if discarded else "cancelled",
            "Discarded" if discarded else "Cancelled — saved bytes kept",
            error_code="discarded" if discarded else "cancelled",
        )
        self.log.event(
            "transfer_cancelled",
            job=job_id,
            transfer=identifier,
            discarded=bool(discarded),
        )

    def _record_pause(self, writer: JobStateWriter, job_id: str, error: TransferPaused) -> None:
        record = self._records.get(job_id)
        message = redact(str(error))[:200] or "Transfer paused"
        if record is not None:
            if isinstance(error, ResumeUnsupported) and error.local_path:
                # This server will not honour ranges for this file. Recording that
                # fact makes the next resume restart the file from zero instead of
                # pausing on the same answer a second time.
                try:
                    record = self.transfers.mark_file(
                        record, error.local_path, resume_supported=False
                    )
                    self._records[job_id] = record
                except (OSError, JournalError) as mark_error:
                    self.log.event(
                        "transfer_mark_failed",
                        transfer=record.get("transfer_id"),
                        error=redact(str(mark_error))[:200],
                        severity="warning",
                    )
            try:
                self._finish(
                    record,
                    PAUSED_STATE,
                    error_code=error.reason,
                    phase="paused",
                    message=message,
                )
            except (OSError, JournalError) as write_error:
                self.log.event(
                    "transfer_pause_failed",
                    transfer=record.get("transfer_id"),
                    error=redact(str(write_error))[:200],
                    severity="warning",
                )
        writer.update(
            "paused",
            "paused",
            f"{message} — resume when ready",
            error_code=error.reason,
            completed_bytes=int((record or {}).get("completed_bytes") or 0),
            total_bytes=int((record or {}).get("total_bytes") or 0),
        )
        self.log.event(
            "transfer_paused", job=job_id, reason=error.reason, message=redact(str(error))[:200]
        )

    def _log_progress(
        self, job_id: str, action: str, phase: str, completed: int, total: int, message: str
    ) -> None:
        now = time.monotonic()
        stamps = self._progress_logged_at
        if now - stamps.get(job_id, 0.0) < PROGRESS_LOG_INTERVAL:
            return
        stamps[job_id] = now
        self.log.event(
            "job_progress",
            job=job_id,
            action=action,
            phase=phase,
            completed_bytes=completed,
            total_bytes=total,
            message=redact(message),
        )

    def _verify_artifacts(
        self,
        command: dict[str, Any],
        writer: JobStateWriter,
        progress,
        cancelled: Callable[[], bool],
    ) -> None:
        """One full-integrity pass over the artifact locations this store registers.

        The quick location check (a stat per registered place) stays an
        operator-side action; this is the slow half -- every byte hashed, the
        digest compared with the pin, and the result persisted through the
        location registry itself. Byte counters reach the queue row through the
        job's own `completed_bytes`/`total_bytes`, and per-file counts through
        the `files` counter, so the row reads `N of M bytes` while the hash runs
        and the final sentence is the pass's own summary.
        """
        from ..locations import verify_full

        payload = command.get("payload") if isinstance(command.get("payload"), dict) else {}
        wanted = payload.get("pins")
        pins = tuple(str(name) for name in wanted) if isinstance(wanted, (list, tuple)) and wanted else None
        writer.update("verifying", "measuring", "Measuring registered artifact bytes")
        facts = verify_full(self.models_directory, pins=pins, progress=progress, cancelled=cancelled)
        if facts["files"] == 0:
            self.log.event("artifact_verification", job=command["job_id"], files=0, reason="no_registered_places")
            writer.update(
                "completed",
                "complete",
                "No registered artifact place has bytes to verify; the store's own copies answer from Check's verdicts",
            )
            return
        if facts["cancelled"]:
            self.log.event(
                "artifact_verification_cancelled",
                job=command["job_id"],
                hashed=facts["hashed_files"],
                files=facts["files"],
            )
            writer.update(
                "cancelled",
                "hashing",
                f"Verification stopped · {facts['hashed_files']} of {facts['files']} file(s) re-proved, "
                f"{facts['bytes']:,} of {facts['total_bytes']:,} bytes hashed",
                completed_bytes=facts["bytes"],
                total_bytes=facts["total_bytes"],
            )
            return
        summary = (
            f"Artifact verification · {facts['hashed_files']} of {facts['files']} place(s) hashed, "
            f"{facts['bytes']:,} bytes · {facts['verified']} verified"
        )
        if facts["stale"]:
            summary += f" · {facts['stale']} stale"
        if facts["invalid"]:
            summary += f" · {facts['invalid']} INVALID"
        self.log.event(
            "artifact_verification",
            job=command["job_id"],
            files=facts["files"],
            hashed=facts["hashed_files"],
            bytes=facts["bytes"],
            total_bytes=facts["total_bytes"],
            verified=facts["verified"],
            stale=facts["stale"],
            invalid=facts["invalid"],
        )
        # The failing places are named in the record: a summary that said only a
        # count would send the reader back to the log to find WHICH checkpoint is
        # a different revision.
        writer.update(
            "completed",
            "complete",
            summary
            + (" · " + "; ".join(facts["details"][-3:]) if facts["invalid"] and facts["details"] else ""),
            completed_bytes=facts["bytes"],
            total_bytes=facts["total_bytes"],
        )

    def _check(
        self,
        command: dict[str, Any],
        writer: JobStateWriter,
        progress,
        cancelled: Callable[[], bool],
    ) -> None:
        model = get_model(command["model_id"])
        # Finals are written relative to the MODELS ROOT (`download_model` receives this
        # directory and `hub._remote_file` puts the repository's target_prefix inside
        # each local_path), so a per-model subdirectory is part of the local path, not
        # of the store. Asking inside models/<model_id> instead would verdict a pinned
        # model whose files sit under their prefix -- and every pinned model here does.
        directory = self.models_directory
        if not directory.exists():
            writer.update("not_downloaded", "complete", "Not Downloaded")
            return
        writer.update("checking", "metadata", "Reading pinned manifest")
        files = self.hub.resolve_model(model)
        installed, failing_path = check_model(directory, files, progress, cancelled)
        if installed:
            total = sum(item.size for item in files)
            writer.update(
                "installed", "complete", "Installed", completed_bytes=total, total_bytes=total
            )
            # The tree just changed shape: the next sample re-measures instead of
            # serving a number that predates this install.
            self._sampler.invalidate_storage()
        else:
            # The row names the file the verifier actually stopped at, in the
            # shape of the manifest, so the reader knows which file to Repair or
            # re-download; how many files did pass is the verifier's counter, not
            # this sentence's guess.
            writer.update(
                "not_downloaded",
                "complete",
                f"Verification failed · {failing_path}",
            )

    def _download(
        self,
        command: dict[str, Any],
        writer: JobStateWriter,
        progress: Callable[[str, int, int, str], None],
    ) -> None:
        """One transfer for one model: journal open, bounded slots, hub, close state."""
        model = get_model(command["model_id"])
        job_id = command["job_id"]
        identifier = str(command.get("transfer_id") or "") or transfer_id(
            model.model_id, pinned_from_catalog(model)
        )
        intent = self.intents.load(identifier)
        if not command.get("transfer_id"):
            # The UI records intent before it enqueues. A command without an
            # intent is a legacy or hand-written one: proceed with the
            # authorization it carries, and say so in the log.
            self.log.event("intent_missing", transfer=identifier, job=job_id, severity="warning")
        authorization = intent.get("authorization") or {
            "license_required": bool(model.restricted),
            "license_authorized": bool(command.get("license_authorized")),
        }
        if authorization.get("license_required") and not authorization.get("license_authorized"):
            raise LicenseAuthorizationError("License authorization required before download")
        # Bounded global concurrency, released on user cancel so a queued job that
        # the user abandons does not sit waiting for a slot it no longer needs.
        user_cancelled = self._user_cancelled(job_id, command)
        while not self._download_slots.acquire(timeout=0.5):
            if user_cancelled():
                raise CancelledError()
            if self._stop.is_set():
                # Shutdown is not a cancel. A queued job must stop waiting for a
                # slot it will never receive and leave its transfer resumable,
                # instead of consuming the whole drain grace and then being abandoned.
                raise TransferPaused(
                    "engine_stopped",
                    "Engine stopped before this transfer could start; saved bytes are resumable.",
                )
        try:
            manifest = self.hub.resolve_model(model)
            entries = [
                {
                    "repo_id": item.repo_id,
                    "revision": item.revision,
                    "remote_path": item.remote_path,
                    "local_path": item.local_path,
                    "size": item.size,
                    "sha256": item.sha256,
                    "git_sha1": item.git_sha1,
                }
                for item in manifest
            ]
            record = self.transfers.begin(
                {
                    "transfer_id": identifier,
                    "model_id": model.model_id,
                    "authorization": authorization,
                },
                entries,
                attempt_id=new_attempt_id(),
                session_id=self.nonce,
                state=ACTIVE,
            )
            self._records[job_id] = record
            hooks = DownloadHooks(
                progress=self._progress_callback(job_id, progress),
                checkpoint=self._checkpoint_callback(job_id),
                paused=self._pause_callback(job_id),
                state=self._state_callback(job_id, writer),
                cancelled=user_cancelled,
            )
            writer.update(
                "downloading",
                "downloading",
                "Downloading",
                completed_bytes=int(record.get("completed_bytes") or 0),
                total_bytes=int(record.get("total_bytes") or 0),
            )
            download_model(
                self.models_directory,
                model,
                self.hub,
                progress,
                user_cancelled,
                marker_path=self.installs_directory / f"{model.model_id}.json",
                log=self.log,
                hooks=hooks,
                controller=RetryController(),
                file_states=record.get("files") or {},
                model_id=model.model_id,
            )
            # The checkpoint and state callbacks keep `_records[job_id]` current:
            # finishing from the `begin()` snapshot would rewind the offsets and
            # report an installed transfer as if only the resumed prefix existed.
            current = self._records.get(job_id) or record
            self._records[job_id] = self._finish(
                current, INSTALLED, phase="installed", message="Installed"
            )
            # A finished download renamed `.part` files into their final paths and
            # may have dropped staging trees: the measured split has to follow.
            self._sampler.invalidate_storage()
        finally:
            self._download_slots.release()

    def _progress_callback(self, job_id: str, progress) -> Callable[[int], None]:
        def report(completed: int) -> None:
            record = self._records.get(job_id) or {}
            progress(
                "downloading",
                int(completed),
                int(record.get("total_bytes") or 0),
                f"Downloading {record.get('model_id') or ''}",
            )

        return report

    def _checkpoint_callback(self, job_id: str) -> Callable[[str, int, str | None], None]:
        """The hub has already fsynced these bytes; record the offset durably."""

        def commit(local_path: str, offset: int, etag: str | None) -> None:
            record = self._records.get(job_id)
            if record is None or record.get("state") == DISCARDED_STATE:
                return
            size = int((record.get("files") or {}).get(local_path, {}).get("size") or 0)
            # During shutdown these bytes were still really fsynced, so the offset is
            # recorded. The state stays paused, though: a late checkpoint from a
            # worker the engine already gave up on must not make it look live.
            stopping = self._stop.is_set()
            record = self.transfers.checkpoint(
                record,
                local_path,
                offset,
                etag=etag,
                state=PAUSED_STATE if stopping else ACTIVE,
                phase="paused" if stopping else "downloading",
            )
            if size and offset >= size:
                # Bytes are complete and fsynced: mark them verified before the hub
                # promotes the payload, so a crash mid-promotion is recoverable.
                record = self.transfers.mark_file(record, local_path, verified=True)
            self._records[job_id] = record

        return commit

    def _state_callback(self, job_id: str, writer) -> Any:
        def notice(state: str, error_code: str | None, message: str, retry_at: float | None) -> None:
            record = self._records.get(job_id)
            if record is None:
                return
            controller = record.get("retry") or {}
            retry = dict(controller)
            retry["next_attempt_at"] = retry_at
            retry["last_error_code"] = error_code
            retry["last_error"] = message[:200] if message else retry.get("last_error")
            record = self._update(record, state=state, error_code=error_code, message=message, retry=retry)
            self._records[job_id] = record
            status = _TRANSFER_STATUS.get(state, "downloading")
            writer.update(
                status,
                state,
                _state_message(state, message, retry_at),
                completed_bytes=int(record.get("completed_bytes") or 0),
                total_bytes=int(record.get("total_bytes") or 0),
                error_code=error_code,
            )

        return notice

    def _pause_callback(self, job_id: str) -> Callable[[], bool]:
        """Shutdown and user pause both mean: checkpoint, stop writing, stay resumable."""

        def paused() -> bool:
            flag = self._pause_flags.get(job_id)
            return self._stop.is_set() or (flag is not None and flag.is_set())

        return paused

    def _user_cancelled(self, job_id: str, command: dict[str, Any]) -> Callable[[], bool]:
        """Only a user decision cancels a download; engine stop pauses it instead."""
        signal_path = self.signals_directory / f"{command['job_id']}.cancel"

        def check() -> bool:
            if signal_path.exists():
                self._cancelled_jobs.add(job_id)
            return job_id in self._cancelled_jobs

        return check

    def _update(self, record: dict[str, Any], **changes: Any) -> dict[str, Any]:
        updated = self.transfers.update(record, **changes)
        return updated

    def _finish(
        self, record: dict[str, Any], state: str, *, error_code: str | None = None,
        message: str = "", phase: str = "",
    ) -> dict[str, Any]:
        return self.transfers.finish(record, state, error_code=error_code, message=message, phase=phase)

    def _discard_payload(self, model_id: str, record: dict[str, Any]) -> None:
        """Confirmed discard: remove the payload store for that model, never the install."""
        if not model_id:
            return
        directory = partial_directory(self.models_directory, model_id)
        if not directory.is_dir():
            return
        try:
            for path in sorted(directory.rglob("*"), key=lambda item: len(item.parts), reverse=True):
                if path.is_dir():
                    continue
                path.unlink()
            directory.rmdir()
        except OSError as error:
            self.log.event(
                "payload_discard_failed",
                model_id=model_id,
                error=redact(str(error))[:200],
                severity="warning",
            )
            return
        self.log.event("payload_discarded", model_id=model_id, files=len(record.get("files") or {}))

    def _component_remove(self, command: dict[str, Any], writer: JobStateWriter, progress, cancelled: Callable[[], bool]) -> None:
        """Drop exactly the artifacts ONE disabled component still owns.

        The engine re-derives the plan rather than trusting the request: an
        artifact another enabled component needs (the one venv both geometry
        modes pay, the one FeyNoBg payload four views share) is kept, and so is
        anything a live job may still read. Nothing here reaches a runner
        environment, which is why a profile this removal stops needing is only
        reported -- uninstalling half a virtual environment would leave an
        environment that answers Ready for nothing.
        """
        payload = command.get("payload") or {}
        component_id = str(payload["component_id"])
        enabled = tuple(str(name) for name in payload["enabled"])
        platform = platform_key(os.name, _machine())
        if not platform:
            writer.update(
                "failed",
                "platform",
                "No pinned manifest names this machine, so no artifact here is attributable; nothing removed",
                error_code="platform_unsupported",
            )
            return
        valid, why = workflow_plan_is_valid(enabled)
        if not valid:
            writer.update(
                "failed",
                "plan",
                f"The desired workflow is not a generation plan: {why}; nothing removed",
                error_code="plan_invalid",
            )
            return
        with self._lock:
            busy = any(thread is not threading.current_thread() for thread in self._threads)
        if busy:
            writer.update(
                "failed",
                "busy",
                "Work is already running; component removal waits until it stops",
                error_code="work_busy",
            )
            return
        keep = set(workflow_plan(enabled, platform)["model_paths"])
        victims: list[tuple[str, str, Path]] = []
        for model_id in COMPONENT_BY_ID[component_id]["models"]:
            for local_path in model_pins(model_id):
                # A path another enabled component's plan keeps is not this
                # component's to drop, however it got here.
                if local_path in keep:
                    continue
                path = contained_path(self.models_directory, local_path)
                if path is None:
                    continue
                victims.append((model_id, local_path, path))
        if not victims:
            writer.update(
                "completed",
                "nothing",
                f"{component_id} owns no artifact this store holds that an enabled component does not need",
            )
            return
        writer.update("running", "removing", f"Removing the artifacts of {component_id}")
        removed_files = 0
        freed_bytes = 0
        remaining: dict[str, list[str]] = {}
        for index, (model_id, local_path, path) in enumerate(victims, start=1):
            if cancelled():
                # The files already gone are gone; the job says so rather than
                # pretending a partial removal is a cancellation that restored
                # what the download had put there.
                raise CancelledError()
            try:
                size = path.stat().st_size if path.is_file() and not path.is_symlink() else 0
                if path.is_file() and not path.is_symlink():
                    path.unlink()
                    removed_files += 1
                    freed_bytes += size
            except OSError as error:
                writer.update(
                    "failed",
                    "remove",
                    f"Could not remove {local_path}: {error}; the rest of this component stayed in place",
                    error_code="component_remove_failed",
                )
                return
            remaining.setdefault(model_id, []).append(local_path)
            progress("removing", index, len(victims), f"Removing {local_path}")
        # A model whose every pinned path left loses its attestation, so its
        # card reads missing rather than verified-with-holes; a model that still
        # has a path on disk (shared documentation another plan kept) keeps it.
        for model_id, paths in remaining.items():
            still_there = False
            for local_path in model_pins(model_id):
                if local_path in set(paths):
                    continue
                path = contained_path(self.models_directory, local_path)
                if path is not None and path.is_file():
                    still_there = True
                    break
            if still_there:
                continue
            marker = self.installs_directory / f"{model_id}.json"
            if marker.is_file():
                try:
                    marker.unlink()
                except OSError:
                    pass
        self._sampler.invalidate_storage()
        writer.update(
            "completed",
            "removed",
            f"Removed {removed_files} artifact file(s) of {component_id} ({freed_bytes} bytes); shared and enabled files kept",
            completed_bytes=freed_bytes,
            total_bytes=freed_bytes,
        )
        self.log.event("component_removed", component=component_id, files=removed_files, bytes=freed_bytes)

    def _transport_finalize(self, command: dict[str, Any], writer: JobStateWriter) -> None:
        """Close ONE job's transport directory, and nothing wider.

        `clean` is only allowed for a job whose archived state says it completed:
        a directory of a job that failed or is still moving stays, so a retry can
        read the same result rather than regenerate it. Nothing under `.sculptr/`
        besides that exact directory is reachable here.
        """
        payload = command.get("payload") or {}
        job_id = str(payload["job_id"])
        directory = Path(str(payload.get("directory") or "")).resolve()
        transport_root = (self.models_directory / ".sculptr" / "transport").resolve()
        # The row this request continues, read once: its destination and its own
        # words for what happened travel into whatever state this write leaves
        # behind, so a clean-up cannot turn a documented destination into an
        # anonymous row -- and an anonymous row is never an authorized import.
        archive_path = self.archive_directory / f"{job_id}.json"
        archived = read_json(archive_path) if archive_path.is_file() else {}
        inherited = archived.get("destination") if isinstance(archived.get("destination"), Mapping) else None
        # The stages that job ran, read from the same row: a clean-up or an import
        # verdict must not leave a record that lost which stages it ran, because
        # the five rows answer for the job rather than for the checkboxes open now.
        inherited_stages = archived.get("workflow") if isinstance(archived.get("workflow"), (list, tuple)) else None
        inherited_geometry = archived.get("geometry_component") if isinstance(archived.get("geometry_component"), str) else None
        import_state = payload.get("import_state")
        if directory != transport_root and transport_root not in directory.parents:
            writer.update("failed", "transport", "Not inside the transport root; nothing removed", error_code="transport_scope", destination=inherited, stages=inherited_stages, geometry=inherited_geometry)
            return
        if payload.get("decision") != "clean":
            writer.update(
                "completed",
                "kept",
                f"Transport directory kept for {job_id}",
                destination=inherited,
                import_state=import_state,
                stages=inherited_stages,
                geometry=inherited_geometry,
            )
            return
        produced = str(archived.get("output") or "")
        if archived.get("status") != "completed" or not produced or Path(produced).parent.resolve() != directory:
            writer.update(
                "failed",
                "transport",
                f"The job {job_id} has no completed record that owns this directory, so it stays in place",
                error_code="transport_unfinished",
                destination=inherited,
                stages=inherited_stages,
                geometry=inherited_geometry,
            )
            return
        if not directory.is_dir():
            writer.update("completed", "cleaned", f"Transport directory of {job_id} is already gone", destination=inherited, stages=inherited_stages, geometry=inherited_geometry)
            return
        removed = 0
        failure = None
        for path in sorted(directory.rglob("*"), reverse=True):
            try:
                if path.is_file() or path.is_symlink():
                    path.unlink()
                    removed += 1
                elif path.is_dir():
                    path.rmdir()
            except OSError as error:
                failure = str(error)
                break
        if failure:
            writer.update("failed", "transport", f"Could not empty the transport directory: {failure}", error_code="transport_failed", destination=inherited, stages=inherited_stages, geometry=inherited_geometry)
            return
        try:
            directory.rmdir()
        except OSError:
            pass
        self._sampler.invalidate_storage()
        writer.update(
            "completed",
            "cleaned",
            f"Transport directory of {job_id} emptied ({removed} entries)",
            destination=inherited,
            import_state=import_state,
            stages=inherited_stages,
            geometry=inherited_geometry,
        )
        self.log.event("transport_cleaned", job=job_id, entries=removed)

    def _selected_root(self, model_id: str, locations: Mapping[str, Any]) -> tuple[Path, dict[str, str]]:
        """One directory the backend may load this model's checkpoints from, plus the places.

        An external selection is real only if the loader can be pointed at it, and
        the geometry loader finds a checkpoint as ONE ROOT plus the pinned checkpoint
        DIRECTORY NAMES inside it -- it scans that root for a directory named after
        each pin, so the root the backend needs is the shared PARENT of the
        checkpoint directories the registered places live in, not the directories
        themselves. A model answering some of its checkpoints from the store and
        others from elsewhere is refused here, naming why, rather than loading half
        a pair of weights. Root-level documents (a license, a notice) are not part
        of the checkpoint-root contract: the loader never reads them, so a store
        answer for one never blocks an external checkpoint selection. Returns
        (root, {pin: absolute place}) for that root.
        """
        truth = artifact_truth(self.models_directory, model_id, locations=locations)
        places = {
            str(entry["path"]): str(entry["place"])
            for entry in truth["artifacts"]
            if entry.get("source") == "external" and entry.get("place")
        }
        # Only checkpoint members (pins named as directory/file) take part in the
        # root: a place the loader loads as one unit lives in a checkpoint directory,
        # and the root is that directory's parent.
        checkpoint_places = {pin: place for pin, place in places.items() if "/" in pin}
        if not checkpoint_places:
            # Nothing the loader reads moved outside the store, so the store root
            # still answers everything the worker loads.
            return self.models_directory, {}
        # The comparison key is case-normalised (Windows), but the returned root
        # keeps the registered path's own spelling: a lowercased directory the
        # panel then has to show is a needless wart.
        parents: dict[str, str] = {}
        for place in checkpoint_places.values():
            parent = os.path.dirname(os.path.dirname(str(place)))
            parents.setdefault(os.path.normcase(parent), parent)
        if len(parents) > 1:
            raise ModelArtifactsMissing(
                "split_artifact_roots",
                f"{model_id} answers its pinned artifacts from {len(parents)} different parent directories, "
                "which is more than one checkpoint root; the backend loads its checkpoints from one "
                "directory, so every checkpoint directory this model needs must share one parent",
                artifact=sorted(checkpoint_places)[0],
            )
        root = Path(next(iter(parents.values())))
        # Every checkpoint member this model needs must answer from the chosen root,
        # because that is the only root the loader will look in. A checkpoint file
        # the store alone answers would be searched for in the wrong place, so the
        # request is refused here, naming the pin, rather than loading half a
        # checkpoint pair. A root-level document is not a checkpoint member: the
        # loader never opens one, so the store's copy of it stays usable.
        unnamed = sorted(
            str(entry["path"])
            for entry in truth["artifacts"]
            if str(entry["path"]) not in places and "/" in str(entry["path"])
        )
        if unnamed:
            raise ModelArtifactsMissing(
                "mixed_artifact_roots",
                f"{model_id} answers {unnamed[0]} only from the store while another of its artifacts answers "
                f"from {root}; this backend loads its checkpoints from one directory, so either register that "
                "whole checkpoint directory externally or keep the model's artifacts in the store",
                artifact=unnamed[0],
            )
        return root, places

    def _inference(self, command: dict[str, Any], writer: JobStateWriter, cancelled: Callable[[], bool]) -> None:
        action = command["action"]
        # Two roots, one rule. `transport` is the per-job directory a generated
        # result is carried in until Blender imports it (the import side closes it,
        # see _transport_finalize); `outputs` stays accepted so a result an older
        # build left behind can still be recovered. Neither becomes a permanent
        # accumulation: only the job that names its own directory may touch it.
        outputs = (self.models_directory / ".sculptr" / "outputs").resolve()
        transport = (self.models_directory / ".sculptr" / "transport").resolve()
        output = Path(command["output_directory"]).resolve()
        if output != transport and output != outputs and transport not in output.parents and outputs not in output.parents:
            raise ValueError("output_directory must be inside the SculptR transport or outputs directory")
        profile = "hi3d" if action == "enhance_detail" else "hunyuan"
        # The stage set this job carries is checked before any work starts. One
        # request feeds one view set and one geometry worker, so a job that
        # carries BOTH geometry modes can run neither, and the answer names the
        # rule instead of choosing one mode in silence -- the same rule the
        # Generate button states, from the same registry, so the two sides cannot
        # disagree about what a job may run.
        if action == "generate" and "workflow" in command:
            selected_stages, why_not = workflow_stage_selection(
                command["workflow"],
                geometry_component=str(command.get("geometry_component") or ""),
                model_id=str(command.get("model_id") or ""),
            )
            if not selected_stages:
                raise StageCombinationRefused(why_not)
        # Readiness is answered before any work starts, by the one authority the
        # panel and the bridge already read: the artifacts this model's current
        # pins name, checked against this build's install attestation. Asking
        # first means a model that is not proven installed cannot spend minutes
        # of background removal and only then be told to install something -- and
        # being a different error from a runner problem, its refusal never reads
        # like a missing model, nor a missing model like a broken environment.
        model_id = str(command.get("model_id") or "")
        locations = None
        if model_id:
            # The location document is read once for this request, so the gate and
            # the request that follows it cannot disagree about where an artifact
            # lives (the same single-reading rule the panel already follows).
            from ..locations import load as load_locations

            locations = load_locations(self.models_directory)
            truth = artifact_truth(self.models_directory, model_id, locations=locations)
            if truth["installed"] is False:
                raise ModelArtifactsMissing(
                    truth["stage"],
                    f"{action} needs {model_id}, whose artifacts this build cannot prove installed: "
                    f"{truth['detail']}",
                    artifact=truth["path"],
                )
        # Provisioning owns where each environment lives (`state.json`); the old
        # fixed `.sculptr/runtime/<profile>` layout is not consulted, so a
        # repaired or renamed environment can never be picked up by a stale path.
        state = runner_read_state(self.models_directory) or {}
        recorded = state.get("profiles") or {}
        pairs = recorded.items() if isinstance(recorded, dict) else [
            (entry.get("profile"), entry) for entry in recorded if isinstance(entry, dict)
        ]
        info = dict(pairs).get(profile) or {}
        runtime = Path(str(info.get("directory") or ""))
        # The recorded interpreter is not trusted as a path: it must be this
        # environment's own launcher, because starting any other interpreter --
        # Blender's bundled python, a system python, a sibling environment, a
        # distribution shim -- would import whatever that one happens to carry
        # instead of the pinned stack.
        try:
            interpreter = environment_interpreter(runtime, str(info.get("python") or ""))
        except ValueError as error:
            raise RuntimeSetupError(
                "environment_refused",
                f"The runner state names an interpreter that does not belong to this "
                f"environment ({error}). Press Repair on the Runner card to rebuild it.",
                artifact=profile,
            ) from error
        if not state.get("runner_version") or not info or not interpreter.is_file():
            raise RuntimeSetupError(
                "not_installed",
                "No provisioned runner environment for this worker profile; "
                "install the runner first.",
            )
        if not info.get("healthy"):
            raise RuntimeSetupError(
                "unhealthy",
                "The runner environment failed its health checks; use Repair on the Runner card.",
            )
        refusal = self._runner_base_refusal(runtime, profile)
        if refusal:
            raise RuntimeSetupError("runner_base_missing", refusal, artifact=profile)
        job_directory = self.models_directory / ".sculptr" / "cache" / "jobs" / command["job_id"]
        job_directory.mkdir(parents=True, exist_ok=True)
        request_path = job_directory / "request.json"
        runtime_state = job_directory / "runtime-state.json"
        # A job-owned workspace for the ephemeral cut-outs, separate from the
        # originals and the final output. Only descendants of THIS directory are
        # ever removed, and only after every consumer has released its handles.
        preprocessed_directory = job_directory / "preprocessed"
        # Background removal runs in its OWN isolated worker (segmenter_runner.py)
        # inside the provisioned environment: the pinned nobg/torchvision weights
        # and the segmenter model never load into Blender's Python, and never sit
        # on the GPU next to the geometry worker. Its output is a set of RGBA PNGs
        # at each view's ORIGINAL dimensions; those processed paths REPLACE the
        # originals in the request this same job then sends to the backend.
        root, places = self._selected_root(model_id, locations) if model_id else (self.models_directory, {})
        request = {**command, "model_directory": str(root)}
        if places:
            # The backend loads its checkpoints from one directory, so the request
            # carries that directory AND the exact registered places, which is what
            # lets the loader refuse a checkpoint that is not the one this build
            # selected -- a UI-only location switch could never be caught this way.
            request["artifact_paths"] = places
            # Which backend consumed which resolved path is a durable fact, not a
            # claim the panel makes: the engine log records the root and every
            # registered place this request hands the worker, beside the job id.
            self.log.event(
                "inference_artifact_roots",
                job=command["job_id"],
                model_id=model_id,
                backend_profile=profile,
                model_directory=str(root),
                artifact_paths=dict(places),
            )
        try:
            if command["action"] == "generate":
                processed = self._preprocess_views(
                    command,
                    writer,
                    cancelled,
                    job_directory=job_directory,
                    preprocessed_directory=preprocessed_directory,
                )
                if processed is False:
                    # Preprocessing already failed and recorded it; the backend
                    # must NOT launch on invalid input. The finally still cleans up.
                    atomic_write_json(request_path, request)
                    return
                if processed is not None:
                    request["inputs"] = processed
            atomic_write_json(request_path, request)
            self._run_inference_worker(
                command, writer, cancelled, request_path=request_path, runtime_state=runtime_state,
                runtime=runtime, interpreter=interpreter, job_directory=job_directory,
            )
        finally:
            # The cut-outs are transient: drop them whatever the outcome, once the
            # worker has stopped reading them. A cleanup failure is logged, never
            # allowed to hide the generation outcome that already happened.
            self._remove_job_workspace(preprocessed_directory)

    def _worker_script(self, name: str) -> Path:
        """The worker script beside this module, or a test's named stub.

        The default is the real script and nothing else changes how a run works.
        The override exists because the honest test of cancellation needs a child
        process that runs long enough to be stopped mid-flight, and asking for
        that with the real inference stack means running real inference; a stub
        that only counts seconds proves the same fact about the process, and the
        inference behaviour stays covered by its own tests unchanged.
        """
        override = str(getattr(self, f"{name}_override", "") or "")
        return Path(override) if override else Path(__file__).with_name(f"{name}.py")

    def _run_inference_worker(
        self,
        command: dict[str, Any],
        writer: JobStateWriter,
        cancelled: Callable[[], bool],
        *,
        request_path: Path,
        runtime_state: Path,
        runtime: Path,
        interpreter: Path,
        job_directory: Path,
    ) -> None:
        action = command["action"]
        runner = self._worker_script("inference_runner")
        flags = 0
        options: dict[str, Any] = {"start_new_session": True}
        if os.name == "nt":
            flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
            options = {}
        environment = self._runtime_environment()
        self.log.event(
            "inference_start",
            job=command["job_id"],
            action=action,
            runtime=str(runtime),
            interpreter=str(interpreter),
        )
        # The geometry worker's own voice, kept for the same reason the segmenter's
        # is: a death before the state write still leaves its output to quote.
        child_log = job_directory / "runtime-child.log"
        child_stream = open(child_log, "wb")
        process = subprocess.Popen(
            [
                str(interpreter),
                # The environment's own launcher is what resolves the pinned
                # packages, and this worker is SCRIPT-based: the backend modules
                # sit next to this script, and -I drops the script directory, so
                # the worker cannot run isolated. Measured against a real
                # virtual environment in tests/test_runner_worker_environment.py:
                # -I/-s leave the environment's own packages reachable (no sys.path
                # patch is needed for them) and -S is what removes them, so no
                # flag rule is assumed here -- the child verifies its own launcher,
                # prefix and base_prefix instead. -u only keeps progress lines
                # unbuffered. Nothing is injected: the child's environment is an
                # explicit allowlist that carries no PYTHONPATH or PYTHONHOME and
                # sets PYTHONNOUSERSITE=1.
                "-u",
                str(runner),
                "--request",
                str(request_path),
                "--state",
                str(runtime_state),
                # Named so the worker can refuse a run that is not executing
                # inside this environment; it never extends the search order.
                "--environment",
                str(runtime),
            ],
            cwd=job_directory,
            env=environment,
            stdout=child_stream,
            stderr=subprocess.STDOUT,
            creationflags=flags,
            shell=False,
            **options,
        )
        child_stream.close()
        writer.update("running", "starting", "Starting isolated runtime")
        last_update = 0.0
        while process.poll() is None:
            if cancelled():
                self._terminate(process)
                raise CancelledError()
            if runtime_state.exists() and runtime_state.stat().st_mtime > last_update:
                last_update = runtime_state.stat().st_mtime
                self._forward_runtime_state(command, writer, runtime_state)
            time.sleep(0.2)
        if runtime_state.exists():
            state = read_json(runtime_state)
            self._forward_runtime_state(command, writer, runtime_state)
            if state.get("status") == "completed" and process.returncode == 0:
                self.log.event("inference_completed", job=command["job_id"], action=action)
                return
            message = state.get("message") if isinstance(state.get("message"), str) else "Backend failed"
            code = state.get("error_code") if isinstance(state.get("error_code"), str) else "backend_failed"
            writer.update("failed", "backend", message, error_code=code)
            self.log.event(
                "inference_failed",
                job=command["job_id"],
                action=action,
                code=code,
                returncode=process.returncode,
                message=redact(message),
            )
            return
        report = self._child_exit_report(process.returncode, child_log, "Runtime")
        self.log.event(
            "inference_child_died",
            job=command["job_id"],
            action=action,
            returncode=process.returncode,
            message=redact(report),
        )
        raise subprocess.SubprocessError(report)

    @staticmethod
    def _runner_base_refusal(runtime: Path, profile: str) -> str | None:
        """Why this environment cannot run a worker now, in words the reader acts on.

        The launcher FILE is not the environment: a virtual environment's launcher
        is a redirector into the base build its `pyvenv.cfg` records, and that
        redirector exits with a bare code (measured: 103) when the build is gone --
        which is exactly the failure that reached the user as "Background
        preparation exited with code 103" with no cause attached. Naming the missing
        build and the Repair that rebuilds it from the on-disk archive turns that
        code into the one sentence a reader can act on.
        """
        missing = venv_base_missing(runtime)
        if missing is None:
            return None
        return (
            f"The {profile} worker environment was created from a Python build that is "
            f"no longer on disk ({missing}); a storage cleanup pass removed it, which is "
            "why its launcher cannot start. Press Repair on the Runner card to rebuild "
            "the environment from its archive before generating."
        )

    @staticmethod
    def _child_exit_report(returncode: int | None, log_path: Path, what: str) -> str:
        """The real cause of a worker death: its own last output, beside its code.

        A worker that dies before writing its state file still printed something --
        a missing-DLL error, a redirector's "No Python at ...", an import traceback --
        and a failure that reports only an exit code hides exactly the evidence the
        reader needs. The captured child output is the worker's own voice, so the
        sentence quotes its tail rather than paraphrasing the number.
        """
        tail = ""
        try:
            data = log_path.read_bytes()[-1600:]
            tail = data.decode("utf-8", "replace").strip()
        except OSError:
            tail = ""
        message = f"{what} exited with code {returncode}"
        if tail:
            message += f"; worker's last output: {tail[-500:]}"
        else:
            message += "; the worker produced no output before exiting"
        return message

    def _segment_environment(self) -> tuple[Path, Path]:
        """The provisioned background-removal environment, or empty paths.

        Read from the same runner state the Runner card reports, and never
        defaulted to the geometry profile's venv: the pinned nobg needs
        transformers 5.5, the geometry code was verified against 4.48, and one
        venv cannot carry both builds, so a shared environment would make one of
        the two profiles unhealthy the moment the other was installed.
        """
        state = runner_read_state(self.models_directory) or {}
        recorded = state.get("profiles") or {}
        pairs = recorded.items() if isinstance(recorded, dict) else [
            (entry.get("profile"), entry) for entry in recorded if isinstance(entry, dict)
        ]
        info = dict(pairs).get(SEGMENT_PROFILE) or {}
        if not info.get("healthy"):
            return Path(), Path()
        runtime = Path(str(info.get("directory") or ""))
        if not runtime.is_dir():
            return Path(), Path()
        try:
            interpreter = environment_interpreter(runtime, str(info.get("python") or ""))
        except ValueError:
            return Path(), Path()
        if not interpreter.is_file():
            return Path(), Path()
        return runtime, interpreter

    def _provision_segment_runtime(self, command: dict[str, Any], writer: JobStateWriter, cancelled: Callable[[], bool]) -> bool:
        """Provision the background-removal worker profile through this job's reporting.

        The first generation that needs a background removed may meet a store that
        has never carried this worker; provisioning is then part of that same job,
        reported in its phases and bytes, so the user watches work happen rather
        than receiving a failure that names a manual step. The install lock is the
        same one the Runner card takes, so two requests cannot write one venv.
        Returns whether the profile ended healthy; a False has already been
        recorded on the writer.
        """
        job_id = command["job_id"]
        # The pause flag belongs to the generation job that asked for this
        # provisioning; registering it here is a no-op on that path (its own flag
        # already exists) and makes an engine that reaches this helper directly
        # able to pause the transfer instead of faulting on a missing key.
        self._pause_flags.setdefault(job_id, threading.Event())

        def report(status: str, phase: str, message: str, **counts) -> None:
            writer.update(status, phase, message, **counts)
            self._log_progress(
                job_id,
                "runtime_install",
                phase,
                int(counts.get("completed_bytes") or 0),
                int(counts.get("total_bytes") or 0),
                message,
            )

        def paused() -> bool:
            return self._stop.is_set() or self._pause_flags[job_id].is_set()

        lock, reason = self._runtime_lock(command)
        if lock is None:
            holder = self._install_lock_holder()
            writer.update(
                "failed",
                "preprocess",
                (
                    "Background removal needs its worker environment and another "
                    "provisioning holds the install lock; retry this generation "
                    f"once that install finishes ({reason})"
                    if reason != "install_already_running"
                    else (
                        "Background removal needs its worker environment while a live "
                        f"provisioning (job {holder['job_id'] or 'unnamed'}, process {holder['holder_pid']}) "
                        "holds the install lock; retry this generation once it finishes"
                    )
                    if holder["state"] == "held"
                    else (
                        "Background removal needs its worker environment and the install lock is "
                        f"held by no live process (recorded process {holder['holder_pid']}); "
                        "the next attempt takes the lock over"
                    )
                ),
                error_code="segment_provisioning_busy",
            )
            return False
        try:
            installer = RunnerInstaller(self.models_directory, self.intents, self.transfers, self.log, self.nonce)
            result = installer.provision(
                {
                    "action": "runtime_install",
                    "job_id": job_id,
                    "payload": {"profiles": [SEGMENT_PROFILE]},
                },
                report,
                cancelled,
                paused,
            )
        finally:
            # The venv bytes are this transaction's; the lock goes back whether the
            # provisioning succeeded or was cancelled mid-wheel.
            self._release_runtime_lock(lock)
        outcome = (result or {}).get("health") or {}
        unhealthy = [name for name, info in outcome.items() if not (info or {}).get("healthy")]
        if unhealthy:
            writer.update(
                "failed",
                "preprocess",
                f"Background-removal worker provisioned but unhealthy: {', '.join(unhealthy)}",
                error_code="segment_environment_unhealthy",
            )
            return False
        if not (outcome or {}).get(SEGMENT_PROFILE, {}).get("healthy"):
            writer.update(
                "failed",
                "preprocess",
                "Background-removal worker environment did not report healthy",
                error_code="segment_environment_unhealthy",
            )
            return False
        report("completed", "worker", "Background-removal worker ready")
        return True

    def _segment_checkpoint_present(self) -> bool:
        """Whether the pinned checkpoint is a verified installation — the store's answer.

        The readiness authority decides, so this pipeline states no rule of its own:
        current pins, this build's install attestation, and the bytes on disk at
        the attested lengths. A half-written checkpoint (payload without a
        verified install) stays absent, which is what leaves the missing bytes to
        the resumable transfer.
        """
        return artifact_truth(self.models_directory, SEGMENT_MODEL_ID, locations=self._artifact_locations())["installed"] is True

    def _artifact_locations(self) -> Mapping[str, Any]:
        """This store's artifact-location document, read when a job asks for it."""
        from ..locations import load

        return load(self.models_directory)

    def _provision_segment_checkpoint(self, command: dict[str, Any], writer: JobStateWriter, cancelled: Callable[[], bool]) -> bool:
        """Download the pinned checkpoint through this job's reporting."""
        job_id = command["job_id"]
        identifier = transfer_id(SEGMENT_MODEL_ID, pinned_from_catalog(get_model(SEGMENT_MODEL_ID)))

        def progress(phase: str, completed: int, total: int, message: str) -> None:
            writer.update("running", "checkpoint", message, completed_bytes=completed, total_bytes=total)
            self._log_progress(job_id, "download_model", phase, completed, total, message)

        try:
            self._download(
                {
                    "action": "download_model",
                    "job_id": job_id,
                    "model_id": SEGMENT_MODEL_ID,
                    "transfer_id": identifier,
                    "license_authorized": True,
                },
                writer,
                progress,
            )
        except (CancelledError, TransferPaused):
            raise
        except (HubError, LicenseAuthorizationError, DiskError) as error:
            writer.update(
                "failed",
                "checkpoint",
                f"Background-removal checkpoint could not be provisioned: {error}",
                error_code="segment_checkpoint_unavailable",
            )
            return False
        if not self._segment_checkpoint_present():
            writer.update(
                "failed",
                "checkpoint",
                "Background-removal checkpoint download finished without a verified payload on disk",
                error_code="segment_checkpoint_unavailable",
            )
            return False
        writer.update("running", "checkpoint", "Background-removal checkpoint installed")
        return True

    def _segment_checkpoint_root(self, locations: Mapping[str, Any]) -> Path:
        """The directory the background-removal worker loads its checkpoint from.

        The store's copy is the default; an external place this build registered for
        the checkpoint answers instead, and only when every pinned artifact of that
        checkpoint answers from one directory -- the worker loads a directory, so a
        single file outside the store is not a checkpoint it can read, and the
        readiness gate refuses that case before a worker is ever launched.
        """
        store = self.models_directory / SEGMENT_MODEL_ID
        truth = artifact_truth(self.models_directory, SEGMENT_MODEL_ID, locations=locations)
        places = {
            str(entry["place"])
            for entry in truth["artifacts"]
            if entry.get("source") == "external" and entry.get("place")
        }
        if not places:
            return store
        parents = {os.path.normcase(os.path.dirname(place)) for place in places}
        if len(parents) != 1:
            raise ModelArtifactsMissing(
                "split_artifact_roots",
                f"the background-removal checkpoint answers from {len(parents)} different directories; "
                "register the whole checkpoint directory rather than single files",
                artifact=SEGMENT_MODEL_ID,
            )
        return Path(next(iter(parents)))

    def _preprocess_views(
        self,
        command: dict[str, Any],
        writer: JobStateWriter,
        cancelled: Callable[[], bool],
        *,
        job_directory: Path,
        preprocessed_directory: Path,
    ):
        """Launch the isolated background-removal worker; return its processed inputs.

        Returns a processed ``inputs`` map (view name -> processed path) when a
        view actually needed work, ``None`` when every view was already usable so
        the originals stay untouched, or ``False`` when preprocessing failed and
        the job has already been marked failed so the backend must not launch.
        Raises CancelledError when the user cancels between views or mid-inference.

        The segmenter loads, infers and EXITS in its own process, so the pinned
        torch/nobg allocations are reclaimed when it returns -- the geometry
        worker that follows starts with GPU memory already freed, which is why
        the two models never sit on the card together.

        Everything it needs -- the worker environment and the checkpoint -- is
        provisioned here through this job's own reporting when the store does not
        have it yet, and retained afterwards: a second generation in the same
        session pays neither the dependency install nor the gigabyte again.
        """
        inputs = command.get("inputs") or {}
        if not any(inputs.get(name) for name in ("front", "left", "right", "back")):
            return None
        preprocessed_directory.mkdir(parents=True, exist_ok=True)
        runtime, interpreter = self._segment_environment()
        refusal = self._runner_base_refusal(runtime, "background-removal") if runtime else None
        if refusal:
            writer.update("failed", "preprocess", refusal, error_code="runner_base_missing")
            return False
        if not interpreter.is_file():
            self.log.event("segment_autoprovision", job=command["job_id"], what="environment")
            if not self._provision_segment_runtime(command, writer, cancelled):
                return False
            runtime, interpreter = self._segment_environment()
            refusal = self._runner_base_refusal(runtime, "background-removal") if runtime else None
            if refusal:
                writer.update("failed", "preprocess", refusal, error_code="runner_base_missing")
                return False
            if not interpreter.is_file():
                writer.update(
                    "failed",
                    "preprocess",
                    "Background-removal worker environment is still not Ready after provisioning",
                    error_code="segment_environment_unready",
                )
                return False
        if not self._segment_checkpoint_present():
            self.log.event("segment_autoprovision", job=command["job_id"], what="checkpoint")
            if not self._provision_segment_checkpoint(command, writer, cancelled):
                return False
        segmenter_request_path = job_directory / "segmenter-request.json"
        segmenter_state = job_directory / "views-state.json"
        segmenter_request = {
            **command,
            "model_directory": str(self.models_directory),
            "segment_checkpoint": str(self._segment_checkpoint_root(self._artifact_locations())),
            "workspace": str(preprocessed_directory),
            "auto_remove": bool(command.get("auto_remove_background", True)),
        }
        atomic_write_json(segmenter_request_path, segmenter_request)
        runner = self._worker_script("segmenter_runner")
        flags = 0
        options: dict[str, Any] = {"start_new_session": True}
        if os.name == "nt":
            flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
            options = {}
        environment = self._runtime_environment()
        writer.update("running", "preprocess", "Preparing the input images")
        self.log.event("preprocessing_start", job=command["job_id"], action=command["action"])
        # The worker's own voice: stdout and stderr land beside the state file so a
        # death before any state write still leaves its traceback, import error or
        # redirector message on disk for the failure sentence to quote.
        child_log = job_directory / "segmenter-child.log"
        with open(child_log, "wb") as child_stream:
            process = subprocess.Popen(
                [
                    str(interpreter),
                    "-u",
                    str(runner),
                    "--request",
                    str(segmenter_request_path),
                    "--state",
                    str(segmenter_state),
                    "--environment",
                    str(runtime),
                ],
                cwd=job_directory,
                env=environment,
                stdout=child_stream,
                stderr=subprocess.STDOUT,
                creationflags=flags,
                shell=False,
                **options,
            )
        last_update = 0.0
        while process.poll() is None:
            if cancelled():
                self._terminate(process)
                raise CancelledError()
            if segmenter_state.exists() and segmenter_state.stat().st_mtime > last_update:
                last_update = segmenter_state.stat().st_mtime
                self._forward_preprocess_state(writer, segmenter_state)
            time.sleep(0.2)
        if not segmenter_state.exists():
            report = self._child_exit_report(process.returncode, child_log, "Background preparation")
            self.log.event(
                "preprocessing_child_died",
                job=command["job_id"],
                returncode=process.returncode,
                message=redact(report),
            )
            raise subprocess.SubprocessError(report)
        state = read_json(segmenter_state)
        self._forward_preprocess_state(writer, segmenter_state)
        if state.get("status") == "completed" and process.returncode == 0:
            processed = state.get("inputs")
            self.log.event(
                "preprocessing_completed",
                job=command["job_id"],
                removed=state.get("removed", 0),
                preserved=state.get("preserved", 0),
                device=state.get("device", ""),
                peak_memory_bytes=state.get("peak_memory_bytes", 0),
                inference_seconds=state.get("inference_seconds", 0),
            )
            return processed if isinstance(processed, dict) else None
        message = state.get("message") if isinstance(state.get("message"), str) else "Background preparation failed"
        code = state.get("error_code") if isinstance(state.get("error_code"), str) else "preprocessing_failed"
        writer.update("failed", "preprocess", message, error_code=code)
        self.log.event(
            "preprocessing_failed",
            job=command["job_id"],
            code=code,
            returncode=process.returncode,
            message=redact(message),
        )
        return False

    @staticmethod
    def _forward_preprocess_state(writer: JobStateWriter, path: Path) -> None:
        state = read_json(path)
        status = state.get("status")
        if status not in {"running", "completed", "failed"}:
            return
        message = state.get("message") if isinstance(state.get("message"), str) else status.title()
        phase = state.get("phase") if isinstance(state.get("phase"), str) else "preprocess"
        counters = {key: state[key] for key in COUNTER_KEYS if key in state}
        counters.update(
            {
                "images_removed": state.get("removed"),
                "images_preserved": state.get("preserved"),
            }
        )
        # Which views the worker has already matted, by name: the tile that
        # claims `Prepared` points at this list, so the claim is the worker's and
        # not the panel's guess about the order it processed the views in.
        views_done = state.get("views_done")
        if isinstance(views_done, list):
            named = [str(name).strip().lower() for name in views_done if isinstance(name, str)]
            if named:
                counters["views_prepared"] = ",".join(named)[:120]
        writer.update(status, phase, message, counters=counters)

    def _remove_job_workspace(self, directory: Path) -> None:
        """Delete only descendants of this exact job-owned directory.

        Guards against symlink/junction escapes and path traversal: every entry is
        resolved and must stay inside the root, a directory link that escapes is
        unlinked but never followed, and originals and the final 3D output live
        OUTSIDE this root so they can never be reached. Directories are removed
        bottom-up so the tree collapses cleanly. A cleanup failure is logged, never
        raised, so it cannot hide a generation outcome that already happened.
        """
        if not directory.exists():
            return
        root = Path(directory).resolve()
        removed = 0
        failures = 0
        for dirpath, dirnames, filenames in os.walk(root, topdown=False):
            for name in filenames:
                entry = Path(dirpath) / name
                try:
                    os.remove(str(entry))
                    removed += 1
                except OSError:
                    failures += 1
            for name in dirnames:
                link = Path(dirpath) / name
                # os.walk (follow_symlinks=False) does not descend into a linked
                # directory; it surfaces here, so remove the LINK, never its target.
                if link.is_symlink() or not root in Path(link).resolve().parents:
                    try:
                        (os.rmdir if link.is_dir(follow_symlinks=False) else os.remove)(str(link))
                        removed += 1
                    except OSError:
                        failures += 1
            current = Path(dirpath)
            if current == root:
                continue
            try:
                os.rmdir(str(current))
                removed += 1
            except OSError:
                failures += 1
        try:
            os.rmdir(str(root))
        except OSError:
            pass
        self.log.event("job_workspace_cleaned", removed=removed, failures=failures)

    @staticmethod
    def _runtime_environment() -> dict[str, str]:
        allowed = {
            "PATH",
            "SYSTEMROOT",
            "WINDIR",
            "CUDA_PATH",
            "CUDA_HOME",
            "LD_LIBRARY_PATH",
            "DYLD_LIBRARY_PATH",
            "HOME",
            "USERPROFILE",
            "TEMP",
            "TMP",
            "TMPDIR",
            "NVIDIA_VISIBLE_DEVICES",
            "CUDA_VISIBLE_DEVICES",
        }
        environment = {key: value for key, value in os.environ.items() if key in allowed}
        environment.update({"PYTHONNOUSERSITE": "1", "PYTHONUTF8": "1"})
        return environment

    def _forward_runtime_state(
        self, command: dict[str, Any], writer: JobStateWriter, path: Path
    ) -> None:
        state = read_json(path)
        status = state.get("status")
        if status not in {"running", "completed", "failed"}:
            return
        message = state.get("message") if isinstance(state.get("message"), str) else status.title()
        phase = state.get("phase") if isinstance(state.get("phase"), str) else "backend"
        # No byte accounting here: an inference pass has no transfer total, and
        # inventing "x of 100 bytes" would make the UI's byte display lie. The
        # record's percent is derived from byte counts, so a pass that moves no
        # bytes keeps its progress in the phase and message the worker writes;
        # the job writer carries no separate percent to forward into.
        writer.update(
            status,
            phase,
            message,
            error_code=state.get("error_code") if isinstance(state.get("error_code"), str) else None,
            output=state.get("output") if isinstance(state.get("output"), str) else None,
        )

    @staticmethod
    def _terminate(process: subprocess.Popen) -> None:
        if process.poll() is not None:
            return
        if os.name == "nt":
            process.terminate()
        else:
            os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            if os.name == "nt":
                process.kill()
            else:
                os.killpg(process.pid, signal.SIGKILL)

    def _cancelled(self, command: dict[str, Any], job_id: str) -> Callable[[], bool]:
        """Remember a user cancellation so it is not reported as an interruption.

        Inference jobs also stop when the engine stops: their output is worthless
        without a waiting client. Downloads use `_user_cancelled` instead, which
        ignores engine shutdown so the bytes are checkpointed instead of thrown away.
        """
        signal_path = self.signals_directory / f"{command['job_id']}.cancel"

        def check() -> bool:
            if signal_path.exists():
                self._cancelled_jobs.add(job_id)
            return self._stop.is_set() or job_id in self._cancelled_jobs

        return check

    def _cancel_requested(self, job_id: str) -> bool:
        return job_id in self._cancelled_jobs

    def _write_invalid_state(self, job_id: str, message: str) -> None:
        if not job_id or any(
            character not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
            for character in job_id
        ):
            job_id = "invalid-command"
        state = make_state(
            job_id, "invalid", "failed", "validation", redact(message), error_code="invalid_command"
        )
        self.journal.persist(state)
        self.log.event("command_rejected", job=job_id, message=redact(message))

    def _write_state(
        self,
        command: dict[str, Any],
        status: str,
        phase: str,
        message: str,
        *,
        completed_bytes: int = 0,
        total_bytes: int = 0,
        error_code: str | None = None,
        output: str | None = None,
    ) -> None:
        """Immediate write for states that must never be coalesced (rejections, shutdown)."""
        state = make_state(
            command["job_id"],
            command["action"],
            status,
            phase,
            message,
            completed_bytes=completed_bytes,
            total_bytes=total_bytes,
            error_code=error_code,
            output=output,
        )
        if command.get("model_id"):
            state["model_id"] = command["model_id"]
        # A directory the runtime owns may be gone by now: a foreign cleaner used
        # to prune the empty `states` tree of a live session (the live engine log
        # recorded `storage_cleanup_directory_removed ... \states`). The state of a
        # running engine is never optional, so the directory is restored here and
        # the restoration is recorded instead of swallowed.
        if not self.states_directory.is_dir():
            self.states_directory.mkdir(parents=True, exist_ok=True)
            self.log.event("runtime_state_directory_restored", path=str(self.states_directory), severity="warning")
        self.journal.persist(state)
        self.log.event(
            "job_state",
            job=command["job_id"],
            status=status,
            phase=phase,
            error_code=error_code,
            message=redact(message),
        )


def _state_message(state: str, message: str, retry_at: float | None) -> str:
    """Actionable UI text: say what is happening and when the next attempt is."""
    if state == "retrying" and retry_at:
        seconds = max(1, int(round(retry_at - time.time())))
        return f"Retrying in {seconds}s — {message}" if message else f"Retrying in {seconds}s"
    if state == WAITING:
        return message or "Waiting for network"
    return message or state.title()


def _failure_code(error: BaseException) -> str:
    """Distinguish network trouble from storage trouble from integrity failure."""
    if isinstance(error, StageCombinationRefused):
        # The job's own stage configuration is the cause, so the code is
        # actionable by name: nothing here is missing, broken or unreachable --
        # the request asks for two geometry workers at once.
        return "stages_impossible"
    if isinstance(error, PermanentHTTPError):
        return f"http_{error.code}"
    if isinstance(error, ResumeUnsupported):
        return "resume_unsupported"
    if isinstance(error, IntegrityError):
        return "integrity_mismatch"
    if isinstance(error, DiskError):
        text = str(error).lower()
        if "free space" in text or "no space" in text:
            return "disk_full"
        return "disk_write"
    if isinstance(error, HubError):
        return "hub_error"
    if isinstance(error, ReplaceRefused):
        # The swap names what the reader has to fix, so the code follows the
        # reason: no space is not a lock, and a missing privilege is not either.
        return {
            "disk_full": "disk_full",
            "permission": "disk_write",
            "lock": "record_locked",
        }.get(error.reason, "swap_refused")
    if isinstance(error, subprocess.SubprocessError):
        return "backend_failed"
    if isinstance(error, OSError):
        return "io_error"
    return "engine_error"


def _failure_phase(error: BaseException) -> str:
    if isinstance(error, StageCombinationRefused):
        # No stage started, so the phase names the gate that refused the job.
        return "stages"
    if isinstance(error, ResumeUnsupported):
        return "resume"
    if isinstance(error, (DiskError, ReplaceRefused)):
        return "storage"
    if isinstance(error, IntegrityError):
        return "verifying"
    if isinstance(error, PermanentHTTPError):
        return "network"
    return "error"
