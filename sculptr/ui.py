import os
import platform
import time
from pathlib import Path
from typing import Any, Mapping

import bpy

from .bridge import get_client
from .catalog import HUNYUAN_LICENSE_URL, HUNYUAN_V2_LICENSE_URL, MODELS, geometry_model_id
from .properties import get_models_directory, get_preferences
from .runtime import (
    RUNNER_MODEL_ID,
    artifact_plan as runner_artifact_plan,
    estimate as runner_estimate,
    status as runner_view,
)
from .runtime_manifest import ARTIFACTS as RUNNER_ARTIFACTS, PROFILES as RUNNER_PROFILES
# The four generation stages, answered from durable job state by the same module
# the engine stamps -- the panel adds no rule of its own about what a stage is.
from .stages import STAGE_TITLES, stage_of, stage_view
from .runtime_manifest import platform_key as runner_platform_key
# The Models tab draws the workflow registry, so it reads the same declaration
# the planner and the engine act on -- never a copy of it.
from .workflow import COMPONENTS as WORKFLOW_COMPONENTS, COMPONENT_BY_ID as WORKFLOW_COMPONENT_BY_ID, STAGES
from .persistence import note_settings
from .ui_helpers import (
    ACTIVE_STATUSES,
    BLANK_SLOT,
    IN_PROGRESS_STATUSES,
    TERMINAL_STATUSES,
    PROVISIONING_PHASE_FALLBACK,
    PROVISIONING_PHASE_WORDS,
    STATE_ICONS,
    STATE_LABELS,
    attempt_count,
    clamp_progress,
    # The RNA identifiers `UILayout.progress(type=)` accepts (Blender 5.2 lists
    # BAR and RING, whose NAMES are "Bar" and "Ring"), plus the one answer about
    # whether a requested style survives this build's enum.
    PROGRESS_BAR,
    PROGRESS_RING,
    PROGRESS_STYLE_NAMES,
    progress_style,
    card_line,
    TASK_LINE_MAX_CHARS,
    component_words,
    engine_words,
    hardware_words,
    failure_cause,
    failure_message,
    failure_stage,
    brief_cause,
    find_job,
    find_model_state,
    format_bytes,
    has_active_jobs,
    iter_jobs,
    iter_transfers,
    job_detail_line,
    normalize_status,
    readiness_line,
    read_field,
    resource_metric,
    result_path,
    saved_bytes_label,
    stage_icon,
    status_icon,
    status_label,
    storage_label,
    notice_line,
    transfer_progress,
    validate_image_path,
    folder_hint,
    blocking_label,
    # The row's whole budget and the two ways out, shared with the Folder panel
    # so the same blocker reads the same in both places.
    FOLDER_GATE_SUFFIX,
    FOLDER_GATE_WAIT_SUFFIX,
    FOLDER_HINT_MAX_CHARS,
    # The one view identity the tiles, the pickers and the drop destination read.
    IMAGE_VIEWS,
    IMAGE_SLOTS,
    VIEW_WORD,
    VIEW_NAME,
    VIEW_WORD_BY_NAME,
    # The gate words one job answers with, shared with the component card's queue
    # sentence so the same operation names itself the same in both places.
    operation_words,
    # The queue's own verb plus the human name of the component it acts on, so
    # the Tasks rows and the cards name one job the same way.
    task_words,
    job_moment,
    INPUT_EMPTY,
    INPUT_ORIGINAL,
    INPUT_PREPARED,
    INPUT_INVALID,
    # The transfer's own busy answer for the grey Generate gate.
    transfer_busy,
)


_SNAPSHOT = {}
_RUNTIME_ERROR = ""
_ENGINE_NOTICE = ""
_DISCARD_ARMED: dict[str, float] = {}
_DISCARD_WINDOW_SECONDS = 20.0
# Blender's preview pool, opened lazily by `_preview_icon` and closed at
# unregister by `release_preview_cache`; the two maps only remember ids and keys,
# the pixels live in the pool, so eviction is what keeps the atlas from growing.
_PREVIEW_COLLECTION = None
_PREVIEW_ICONS: dict[str, int] = {}
_PREVIEW_KEYS: dict[str, str] = {}
# An invisible label still claims a line, so a notice row keeps its height whether
# or not a message fills it: nothing above the progress bar shifts when the engine
# starts reporting a stalled transfer.
NOTICE_SLOT = " "
# A component's card names where its checkpoints answer and the location actions
# that make sense now; the rows are capped so a card with several pins stays one
# compact box, and the pins beyond the cap keep their actions on the card of the
# model that owns them.
_MAX_LOCATION_ROWS = 2
# How many pinned file paths one dependency row names before the rest are
# counted instead of listed, so a stage with a long manifest stays one box.
_MAX_DEPENDENCY_ROWS = 4
_LOCATION_ACTION = {
    "Locate External": "locate",
    "Relocate": "relocate",
    "Use Managed Copy": "managed",
    "Verify": "verify",
    "Verify Checksums": "verify_checksums",
    "Unregister": "unregister",
    "Remove Managed": "remove_managed",
}


def runtime_snapshot():
    return _SNAPSHOT


def engine_notice() -> str:
    """Last lifecycle answer the panel should show: deferred starts, pause reasons."""
    return _ENGINE_NOTICE


def set_engine_notice(message: str) -> None:
    """Record a lifecycle result for display; drawing itself stays read-only."""
    global _ENGINE_NOTICE
    _ENGINE_NOTICE = str(message or "")
    _tag_view3d_redraw()


def arm_discard(transfer_id: str) -> None:
    """Open the confirmation window for deleting this transfer's bytes."""
    _DISCARD_ARMED[transfer_id] = time.monotonic()


def discard_armed(transfer_id: str) -> bool:
    """True while a discard confirmation is still waiting for a second click."""
    opened = _DISCARD_ARMED.get(transfer_id)
    if opened is None:
        return False
    if time.monotonic() - opened > _DISCARD_WINDOW_SECONDS:
        _DISCARD_ARMED.pop(transfer_id, None)
        return False
    return True


def clear_discard(transfer_id: str) -> None:
    _DISCARD_ARMED.pop(transfer_id, None)


def _age_label(epoch: Any) -> str:
    """How long ago an engine timestamp was, in coarse units."""
    try:
        seconds = max(0, round(time.time() - float(epoch)))
    except (TypeError, ValueError):
        return ""
    if seconds < 60:
        return f"{seconds}s ago"
    if seconds < 3600:
        return f"{seconds // 60}m ago"
    return f"{seconds // 3600}h ago"



def _runtime_message() -> str:
    """What the Root panel's always-drawn row answers: a failure, or nothing.

    A presentation gap (a glyph this build rejects) belongs in the same row: the
    card stayed usable, but the reader deserves one sentence saying why a row
    lost its icon -- silence is how the reported crash hid for the tests.
    """
    if _RUNTIME_ERROR:
        return _RUNTIME_ERROR
    return _PRESENTATION_GAPS[0] if _PRESENTATION_GAPS else ""


def _tag_view3d_redraw():
    window_manager = getattr(bpy.context, "window_manager", None)
    if window_manager is None:
        return
    for window in window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()


def _poll_runtime():
    global _RUNTIME_ERROR, _SNAPSHOT
    settings = None
    try:
        # The desired workflow travels with the read, so the aggregate the card
        # draws is the aggregate of the checkboxes the user is looking at, not of
        # some assumed default set.
        settings = getattr(getattr(bpy.context, "scene", None), "sculptr", None)
        enabled = _workflow_enabled(settings) if settings else None
        snapshot = get_client(bpy.context).snapshot(enabled) or {}
        if not isinstance(snapshot, Mapping):
            raise TypeError("Engine returned an invalid status snapshot")
        snapshot = dict(snapshot)
        error = ""
    except Exception as exception:
        snapshot = _SNAPSHOT
        error = str(exception)
    if snapshot != _SNAPSHOT or error != _RUNTIME_ERROR:
        _SNAPSHOT = snapshot
        _RUNTIME_ERROR = error
        _tag_view3d_redraw()
    elif read_field(_SNAPSHOT, "blocking_work", ()) or ():
        # An activity repaint ONLY while the engine's own registry says work is
        # live: this is the same timer that carries the read (main thread, 0.5 s
        # apart), and the only motion it paints is the Ring's cycling factor, one
        # modulo of the monotonic clock. Idle work asks for nothing -- the row is
        # static, so an idle store never burns a redraw per frame.
        _tag_view3d_redraw()
    if settings is not None:
        # The settings the user last edited land here, on the same main-thread
        # timer that already carries the read -- never in a draw() and never on
        # the models root's behalf. `note_settings` writes only a fingerprint
        # change and only past its debounce window, so an edit is kept without
        # generating anything and a redraw that changed nothing spends no bytes.
        note_settings(settings)
    return 0.5


def start_runtime_poll():
    if not bpy.app.timers.is_registered(_poll_runtime):
        bpy.app.timers.register(_poll_runtime, first_interval=0.2, persistent=True)


def stop_runtime_poll():
    if bpy.app.timers.is_registered(_poll_runtime):
        bpy.app.timers.unregister(_poll_runtime)


def _catalog_models():
    if isinstance(MODELS, Mapping):
        return tuple(MODELS.items())
    models = []
    for model in MODELS:
        model_id = str(read_field(model, "id", read_field(model, "model_id", "")))
        models.append((model_id, model))
    return tuple(models)


def _model_name(model):
    return str(read_field(model, "name", read_field(model, "display_name", "Model")))


def _model_size(model):
    display_size = read_field(model, "display_size")
    if display_size:
        return str(display_size)
    size = read_field(
        model,
        "size_bytes",
        read_field(model, "selected_size", read_field(model, "download_size")),
    )
    return format_bytes(size)


def _model_id_containing(text):
    text = text.lower()
    for model_id, model in _catalog_models():
        if text in _model_name(model).lower() or text in model_id.lower():
            return model_id
    return ""


def _engine_failure():
    failure = _SNAPSHOT.get("failure") if isinstance(_SNAPSHOT, Mapping) else None
    return failure if isinstance(failure, Mapping) else None


def _status_head(text) -> str:
    """A status sentence without its pid or heartbeat decoration."""
    return str(text).split(" · ")[0].split(" (pid ")[0].strip().casefold()


def _restated_notice(notice, status_row) -> str:
    """Drop a notice clause that only repeats the status row drawn above it."""
    segments = [str(segment).strip() for segment in str(notice or "").split(" · ")]
    segments = [segment for segment in segments if segment]
    if segments and _status_head(segments[0]) and _status_head(segments[0]) == _status_head(
        status_row
    ):
        segments = segments[1:]
    return " · ".join(segments)


def _draw_engine_status(layout):
    """Say whether the engine is alive, what it last answered, and how to start it."""
    alive = bool(read_field(_SNAPSHOT, "engine_alive", False))
    pid = read_field(_SNAPSHOT, "engine_pid", None)
    label = "Engine running" if alive else "Engine stopped"
    if pid:
        label = f"{label} (pid {pid})"
    # The heartbeat belongs to the status row and a recorded death belongs to the
    # notice slot, both drawn every frame: an engine that dies must not grow this
    # section and slide the Change Folder / Open in Explorer buttons down, and the
    # engine's state is stated exactly once -- a second box repeating "Engine
    # stopped" was a second reading that could disagree with this row.
    heartbeat = read_field(_SNAPSHOT, "engine_heartbeat", None)
    heartbeat_age = _age_label(heartbeat) if (alive and heartbeat) else ""
    if heartbeat_age:
        label = f"{label} · Heartbeat {heartbeat_age}"
    row = layout.row()
    row.alert = not alive
    row.label(text=label, icon="CHECKMARK" if alive else "ERROR")
    notice = _restated_notice(engine_notice(), label)
    failure = _engine_failure()
    if failure:
        detail = str(read_field(failure, "message", "SculptR engine stopped"))
        code = str(read_field(failure, "error_code", read_field(failure, "reason", "")))
        parts = [failure_message(code, brief_cause(detail)) or brief_cause(detail)]
        reason = str(read_field(failure, "reason", ""))
        if reason and reason != code:
            parts.append(f"Reason: {reason}")
        exit_code = read_field(failure, "exit_code", None)
        if exit_code is not None:
            parts.append(f"Exit {exit_code}")
        recovered = str(read_field(failure, "recovered_at", ""))
        if recovered:
            parts.append(f"Last recovery: {_age_label(recovered)}")
        notice = " · ".join([notice] + parts) if notice else " · ".join(parts)
    notice_row = layout.row()
    notice_row.alert = bool(failure) or not alive
    notice_row.label(text=notice_line(notice) or NOTICE_SLOT, icon="INFO")
    lifecycle = layout.row(align=True)
    start = lifecycle.column()
    start.enabled = not alive
    start.operator("sculptr.initialize_engine", text="Start Engine", icon="PLAY")
    stop = lifecycle.column()
    stop.enabled = alive
    stop.operator("sculptr.stop_engine", text="Stop Engine", icon="QUIT")
    recover = lifecycle.column()
    recover.enabled = not alive
    recover.operator("sculptr.recover_engine", text="Recover", icon="FILE_REFRESH")
    layout.operator("sculptr.open_diagnostics", text="Open Diagnostics", icon="FILE_FOLDER")


def _cleanup_stamp(value) -> str:
    """The moment the engine wrote the row, as a date a reader can compare."""
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(float(value)))
    except (TypeError, ValueError):
        return str(value or "")[:16]


def _cleanup_report():
    """The cleanup's own state and answer, in one labelled slot.

    Only the engine can answer what a cleanup did, so the sentence is built from
    the job rows' numbers, never quoted from a message. The slot states the seven
    states a reader acts on: a request queued says so before any bytes answer; a
    request working says the engine is working; a finished apply reports what it
    actually removed (`Cleanup completed · X GB reclaimed`), a no-op says why
    nothing went away (`Nothing removed · reason`), a partial apply reports the
    removed bytes and what remains; a failure states the engine's own reason; and
    a preview stays labelled `Last cleanup: preview` with its date, because a
    preview is a plan from that moment, not the current state.
    """
    jobs = read_field(_SNAPSHOT, "jobs", []) or []
    active = None
    latest = None
    stamp_value = ""
    stamp: tuple = ()
    for job in jobs:
        if str(read_field(job, "action", "")) != "storage_cleanup":
            continue
        status = normalize_status(read_field(job, "status", ""))
        if status in ACTIVE_STATUSES:
            # A live request answers the slot before any finished row does: the
            # reader pressed a button and wants to know THIS one is working.
            active = job
            continue
        if status not in {"completed", "failed"}:
            continue
        when = read_field(job, "updated_at", "")
        try:
            key = (1, float(when), "")
        except (TypeError, ValueError):
            # The whole point of the slot is naming the NEWEST finished request
            # the engine wrote carries epoch numbers; a row that came back through
            # a text round-trip carries the same epoch as a string, and a lexical
            # compare puts `9876543210` before `1795390253.8` -- numbers order by
            # value; text orders after them and lexically among itself.
            key = (0, 0.0, str(when or ""))
        if latest is None or key > stamp:
            latest, stamp_value, stamp = job, when, key
    if active is not None:
        state = normalize_status(read_field(active, "status", ""))
        if state == "queued":
            return "Cleanup queued: waiting for the engine to run it"
        return "Cleaning: the engine is removing files now"
    if latest is None:
        return ""
    status = normalize_status(read_field(latest, "status", ""))
    phase = str(read_field(latest, "phase", "") or "").lower()
    removed = int(read_field(latest, "completed_bytes", 0) or 0)
    planned = int(read_field(latest, "total_bytes", 0) or 0)
    left = planned - removed
    error_code = str(read_field(latest, "error_code", "") or "")
    if phase == "applied":
        if removed and left <= 0:
            fact = f"Cleanup completed · {format_bytes(removed)} reclaimed"
        elif removed:
            fact = (
                f"Partial · {format_bytes(removed)} reclaimed · "
                f"{format_bytes(max(0, left))} left"
            )
        elif planned:
            # The plan named bytes and none went: the honest reason is which half
            # of the pass lost them -- candidates that refused removal are stated
            # by the error code the engine set; candidates that were already gone
            # when the pass reached them left nothing to say.
            fact = (
                "Nothing removed · candidates could not be removed"
                if error_code == "cleanup_incomplete"
                else "Nothing removed · the planned files were already gone"
            )
        else:
            fact = "Nothing removed · the plan found nothing removable"
    elif phase == "preview":
        fact = f"{format_bytes(planned)} reclaimable"
    else:
        fact = ""
    if status == "failed" and not fact:
        message = " ".join(str(read_field(latest, "message", "")).split())
        return f"{message[:69]}…" if len(message) > 70 else message
    parts = [f"Last cleanup: {phase or 'no phase recorded'}"]
    if status == "failed":
        # A pass the engine could not finish says so beside its phase: the phase
        # alone would read as a completed request that freed some of the plan.
        parts.append(" · failed")
    when = _cleanup_stamp(stamp_value)
    if when:
        parts.append(f", {when}")
    if fact:
        parts.append(f", {fact}")
    return "".join(parts)


def _draw_storage_cleanup(layout):
    """The storage line's second half: what could be reclaimed, on request.

    Nothing here removes anything by itself. The engine reclaims the conclusive
    automatic tier on its own at startup; this row reports what the manual tier
    would free — rebuildable caches and duplicate artifact copies — and the button
    under it asks again before it acts, so the user sees the bytes and the reason
    before any file goes. Fixed geometry, three rows drawn always whatever the
    state: the engine's own answer to the last request (empty until one ran), the
    plan the sampler measured, and the action row. A request that starts or
    finishes swaps text into those slots and adds nothing under the buttons.
    """
    answer = _cleanup_report()
    report = layout.row()
    report.label(text=answer or NOTICE_SLOT, icon="INFO")
    reclaimable, candidate_files, measured_at = _reclaimable_reading()
    detail = layout.row()
    if reclaimable > 0:
        stamp = _cleanup_stamp(measured_at)
        parts = [
            "Review Cleanup covers rebuildable caches, duplicate copies and parts a finished transfer left behind",
            f"{candidate_files:,} files" if candidate_files else "files counted now",
            format_bytes(reclaimable),
        ]
        detail.label(
            text=" · ".join(parts) + (f" · measured {stamp}" if stamp else " · measured now"),
            icon="INFO",
        )
    else:
        detail.label(text=NOTICE_SLOT)
    actions = layout.row(align=True)
    # Blender 5.2's `UILayout.operator` takes only its own RNA parameters
    # (`operator`, `text`, `text_ctxt`, `translate`, `icon`, `emboss`, `depress`,
    # `icon_value`, `search_weight`) -- a custom keyword raises
    # `UILayout.operator() was called with invalid keyword argument(s)`. The
    # operator's registered properties are set on the button that comes back
    # instead, which is what binds a button to one decision unambiguously.
    preview = actions.operator("sculptr.cleanup_storage", text="Review Cleanup", icon="INFO")
    preview.decision = "preview"
    preview.tier = "manual"
    apply = actions.operator("sculptr.cleanup_storage", text="Clean Up Files", icon="TRASH")
    apply.decision = "apply"
    apply.tier = "manual"


def _reclaimable_reading():
    """(manual-tier bytes, manual-tier files, measured_at) from the last scan.

    The bytes and the file count answer the same question in two units, and both
    carry the moment they were measured at: the bytes a preview quoted hours ago
    and the bytes a cleanup would free now answer different questions, and a
    reader comparing the two needs to know which scan each came from.
    """
    storage = read_field(_SNAPSHOT, "storage", {}) or {}
    if not isinstance(storage, Mapping):
        return 0, 0, ""
    plan = storage.get("cleanup")
    if not isinstance(plan, Mapping):
        return 0, 0, ""
    value = plan.get("manual_bytes")
    count = plan.get("manual_files")
    measured = storage.get("scanned_at") or storage.get("updated_at") or ""
    return (
        int(value) if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0,
        int(count) if isinstance(count, int) and not isinstance(count, bool) and count > 0 else 0,
        measured,
    )



def _generation_prerequisite(model_id):
    """(ready, why_not) for one model identity — the bridge's readiness answer.

    The authority lives in `.readiness` and the bridge answered it for the whole
    store in this snapshot; the panel reads that answer and adds no rule of its
    own. A model counts ready only when every artifact its current pins name is
    present, regular, not a symlink, and at the length this build's install
    verified — a directory existing proves nothing, and a job's state says nothing
    about installation at all. So a running generation cannot make this say
    "install", and an archived download state cannot make this say "installed"
    over bytes that are not there. When the authority cannot answer offline (a
    manifest stated only as a glob) the settled transaction record is the only
    evidence left, and it is used for nothing stronger than a status word.
    """
    readiness = _SNAPSHOT.get("generation_readiness")
    if isinstance(readiness, Mapping):
        answer = readiness.get(model_id)
        if isinstance(answer, Mapping) and answer.get("ready") is not None:
            return bool(answer.get("ready")), readiness_line(answer)
    truth = _SNAPSHOT.get("model_truth")
    if isinstance(truth, Mapping):
        entry = truth.get(model_id)
        if isinstance(entry, Mapping) and entry.get("installed") is not None:
            return bool(entry.get("installed")), readiness_line(entry)
    if not model_id:
        return False, ""
    return (
        normalize_status(find_model_state(_SNAPSHOT, model_id).get("status")) == "installed",
        "",
    )


def _draw_job_card(layout, job_id, title, import_state=None):
    if not job_id:
        return
    job = find_job(_SNAPSHOT, job_id)
    status = normalize_status(job.get("status", "queued"))
    progress = clamp_progress(job.get("progress", job.get("percent", 0.0)))
    summary = job_detail_line(job)

    box = layout.box()
    header = box.row()
    header.label(text=title)
    import_status = str((import_state or {}).get("status") or "")
    if status in ACTIVE_STATUSES:
        header.label(text=status_label(status, progress), icon=status_icon(status))
        box.progress(factor=progress, text=f"{progress:.0%}")
        cancel = box.operator("sculptr.cancel_job", text="Cancel", icon="CANCEL")
        cancel.job_id = job_id
    elif status == "completed" and import_state is not None:
        # The engine finishing is not the job finishing: a generation's last half
        # is Blender putting the mesh into THIS scene, and the card may only claim
        # Completed once that half is verified. The two sentences are separate
        # rows because Blender elides an overflowing label in the middle, and the
        # words that decide what the reader does next must survive the width.
        if import_status == "completed":
            header.label(text="Completed", icon="CHECKMARK")
        elif import_status in {"failed", "recovering"}:
            header.label(text="Geometry completed", icon="CHECKMARK")
            outcome = box.row()
            outcome.alert = True
            _row_label(outcome, "Blender import failed · Recovery available", "ERROR")
            affordances = box.row()
            _row_operator(affordances, "sculptr.retry_import", text="Retry Import", icon="FILE_REFRESH")
            _row_operator(affordances, "sculptr.open_result_folder", text="Open Output Folder", icon="FILE_FOLDER")
            _row_operator(affordances, "sculptr.save_glb", text="Save GLB")
        else:
            header.label(text="Mesh ready · import pending", icon="IMPORT")
    elif status == "completed":
        header.label(text=status_label(status, progress), icon=status_icon(status))
        output = result_path(job)
        if output:
            action = box.operator("sculptr.import_result", text="Import Result", icon="IMPORT")
            action.filepath = output
    if summary != BLANK_SLOT:
        detail_row = box.row()
        detail_row.alert = status == "failed"
        detail_row.label(text=summary, icon="ERROR" if status == "failed" else "INFO")
        if status == "failed":
            # The full text of a failure is longer than this row can hold, and
            # Blender elides an overflowing label in the middle -- which is how a
            # backend's whole instruction was buried. The whole text lives in the
            # logs and the job archives, and this button opens their folder from
            # the same row the summary sits on, so the card keeps its geometry.
            detail_row.operator("sculptr.open_diagnostics", text="Details", icon="FILE_FOLDER")


# Two durable states settle a runner transaction; no job row of either is work the
# card can act on any more.
_RUNNER_CLOSED_STATES = frozenset({"installed", "discarded"})


_PRESENTATION_GAPS: list[str] = []
_PRESENTATION_GAPS_SEEN: set[str] = set()


def _presentation_gaps() -> list[str]:
    """Rejected presentation attributes, named once each so a reader can see them."""
    return _PRESENTATION_GAPS


def _gap_sentence(kind: str, value: str) -> str:
    """One sentence naming one attribute this build rejected."""
    return f"Presentation: this Blender build does not accept the {kind} {value!r}."[:120]


def _presentation_gap(kind: str, value: str, error: BaseException | None = None) -> None:
    """Record one rejected attribute, once, without stopping the drawing.

    `error` is the raise that caused the rejection, or nothing when the caller
    already knows the value is outside this build's RNA enum; either way the
    drawing continues and only the reason is kept.
    """
    marker = f"{kind}:{value}"
    if marker in _PRESENTATION_GAPS_SEEN:
        return
    _PRESENTATION_GAPS_SEEN.add(marker)
    _PRESENTATION_GAPS.append(_gap_sentence(kind, value))
    del error


def _presentation_resolved(kind: str, value: str) -> None:
    """Retract a recorded gap once the very same attribute draws cleanly.

    The sentence is a claim about what this build accepts, so once the attribute
    is accepted the claim is false. Leaving it in the list keeps the Root panel
    alerting for the rest of the session with a reason the reader cannot act on
    any more -- a resolved presentation error reported as a live one. A gap whose
    value never drew successfully is never retracted: it is still true.
    """
    sentence = _gap_sentence(kind, value)
    if sentence not in _PRESENTATION_GAPS:
        return
    while sentence in _PRESENTATION_GAPS:
        _PRESENTATION_GAPS.remove(sentence)
    _PRESENTATION_GAPS_SEEN.discard(f"{kind}:{value}")


def _resolve_progress_style(style: str) -> None:
    """Retract every progress-style complaint the panel has now settled.

    Besides the style that just drew, this drops the sentences that blamed the
    NAMES bl_rna shows beside the identifiers ("Bar", "Ring"): the panel now
    hands an identifier, so such a sentence blames a request the panel no longer
    makes, and leaving it would keep the Root panel alerting for the rest of the
    session with a reason the reader cannot act on -- a resolved presentation
    error reported as a live one. A style this build truly rejects, drawn
    unchanged, is never dropped by this call: it never reaches a successful draw.
    """
    _presentation_resolved("type", style)
    for name in PROGRESS_STYLE_NAMES:
        _presentation_resolved("type", name)


def _row_label(row, text, icon=""):
    """One label, and if this build cannot name the glyph, the same row without it.

    The reported crash was exactly this: a name the icon enum does not carry
    raises TypeError inside `draw()`, and one raise left the Models tab showing a
    Runner card with nothing under it — the card was unusable while the add-on's
    state was fine. Losing a glyph is a presentation fact; the text, the rows and
    the presses stay, and the reason is recorded once so the reader can report it.

    A falsy icon ("" or None) means "no glyph wanted": the keyword is omitted,
    never handed to the enum, because Blender 5.2 rejects the empty string as an
    icon enum value and a rejected enum raises inside `draw()`. The TypeError
    fallback stays for a name the enum does not carry, so a genuine glyph miss is
    still recovered, but not a missing argument.
    """
    if not icon:
        row.label(text=str(text))
        return
    try:
        row.label(text=str(text), icon=str(icon))
    except TypeError as error:
        _presentation_gap("icon", str(icon), error)
        row.label(text=str(text))
        return
    _presentation_resolved("icon", str(icon))


def _row_operator(row, name, text="", icon=""):
    """One press, drawn even when this build rejects the glyph beside it."""
    if not icon:
        return row.operator(name, text=text)
    try:
        press = row.operator(name, text=text, icon=icon)
    except TypeError as error:
        _presentation_gap("icon", str(icon), error)
        return row.operator(name, text=text)
    _presentation_resolved("icon", str(icon))
    return press


def _row_progress(row, factor, text, kind):
    """One progress slot, drawn even when this build cannot name its style.

    `UILayout.progress(type=)` takes Blender's RNA identifiers, not the human
    names bl_rna shows beside them: Blender 5.2 lists exactly `BAR` (name "Bar")
    and `RING` (name "Ring"), default `BAR`, and rejects the display names --
    handing "Bar" raised TypeError inside `draw()` and stopped the card. So the
    style is checked against the identifiers before it is handed, and a name that
    is not one never reaches the enum: the slot still draws with Blender's own
    default, and the reader learns what was dropped.

    A Models-tab card has exactly one progress slot and its button row sits below
    it: if the slot were skipped the buttons would reflow and the card would read
    as a different shape per state. So the fallback keeps the slot -- Blender's
    own default -- and only the requested style is lost. A style this build really
    rejects (its enum lacks the identifier) still raises TypeError and is still
    recovered, but not a missing argument. A style that draws now is the reason
    any earlier sentence about it gets retracted.
    """
    style = progress_style(kind)
    if style is None:
        _presentation_gap("type", str(kind))
        return row.progress(factor=factor, text=text)
    try:
        drawn = row.progress(factor=factor, text=text, type=style)
    except TypeError as error:
        _presentation_gap("type", style, error)
        return row.progress(factor=factor, text=text)
    _resolve_progress_style(style)
    return drawn


def _runner_transaction_open() -> bool:
    """True while the runner's durable transfer says work can still advance.

    The durable transfer record is the authority for whether the transaction is
    settled; a job row is only the progress detail of a transaction that is still
    open. The live store keeps `paused` rows of a transfer that has since verified
    every pinned artifact: the row still offers pause/resume controls, and pressing
    them would act on bytes the transfer already finished. Two states settle a
    transaction -- `installed` and `discarded`; a `failed` or `paused` transfer can
    still take a retry, so its open job stays the card's own. A snapshot without
    the runner's record keeps the job row as the only witness it has.
    """
    by_model = _SNAPSHOT.get("transfers_by_model")
    record = by_model.get(RUNNER_MODEL_ID) if isinstance(by_model, Mapping) else None
    if not isinstance(record, Mapping):
        return True
    state = normalize_status(read_field(record, "_reconciled_state", read_field(record, "state", "")))
    return state not in _RUNNER_CLOSED_STATES


def _job_of_current_identity(job) -> bool:
    """True when the job belongs to the transfer identity the model still has.

    The job row is one writer's statement about one transaction; the model's
    current transfer identity is what the durable records agree on now. When the
    two disagree, the job is history of an identity the store no longer has, and
    history belongs to diagnostics: presenting it would offer pause and resume
    over bytes that are not there, and would state a progress bar the reader
    cannot act on. No identity knowledge in the snapshot means no opinion.
    """
    current = _SNAPSHOT.get("current_transfer_ids")
    if not isinstance(current, Mapping):
        return True
    model_id = str(read_field(job, "model_id", "") or RUNNER_MODEL_ID)
    identity = str(read_field(job, "transfer_id", "") or "")
    known = str(current.get(model_id) or "")
    return not (known and identity and identity != known)


def _runner_job(settings):
    """The provisioning job to render: a live one, never a finished transaction.

    The saved job id can vanish with a scene reload, and the durable job row in
    the snapshot is the same plumbing the engine wrote, so a fallback keeps an
    interrupted install visible. What the fallback must never do is present a
    transaction that already closed as the card's current state: a completed
    install is history, and history belongs to diagnostics: a terminal row found
    by scanning the archive is skipped, while the row the saved job id points at
    stays the card's own -- it is the last word the engine wrote about that
    transfer, and the presses the reader needs after a failure come from it --
    unless the transfer has since settled. Two more rules keep the card on the
    store's own work. A row of a transfer identity the model no longer has is
    history of a transaction the user already resolved -- the live archive keeps
    `runtime_install` rows of superseded transfers, and their pause/resume
    controls would sit over bytes the store does not have. And a `paused` row
    answers only while the transfer behind it can still advance: the live store
    keeps paused rows of a transfer that has since verified every pinned
    artifact, whose pause has nothing left to resume. A row that is genuinely
    moving (retrying, verifying) always answers, however the transfer record
    lags, because the engine is doing that work now.
    """

    def _answers(candidate: Mapping[str, Any]) -> bool:
        if not str(read_field(candidate, "action", "")).startswith("runtime_"):
            return False
        if not _job_of_current_identity(candidate):
            return False
        state = normalize_status(read_field(candidate, "status", ""))
        if state not in ACTIVE_STATUSES:
            return False
        if state not in IN_PROGRESS_STATUSES and not _runner_transaction_open():
            return False
        return True

    settings_job = getattr(settings, "runner_job_id", "")
    saved = find_job(_SNAPSHOT, settings_job)
    if saved and _answers(saved):
        return saved
    chosen = None
    for candidate in iter_jobs(_SNAPSHOT):
        if not _answers(candidate):
            continue
        chosen = candidate
    if chosen:
        return chosen
    # A terminal row of the transaction the reader is looking at now is still the
    # card's own: the engine wrote it as the last word about that transfer, and the
    # presses the reader needs after a failure come from it. A settled transfer is
    # excluded -- nothing about it waits for the reader any more.
    if saved and _job_of_current_identity(saved) and _runner_transaction_open():
        return saved
    return {}


def _runner_current_record() -> Mapping[str, Any]:
    """The durable runner transfer record the model really has, or {}."""
    by_model = _SNAPSHOT.get("transfers_by_model")
    record = by_model.get(RUNNER_MODEL_ID) if isinstance(by_model, Mapping) else None
    return record if isinstance(record, Mapping) else {}


def _runner_record_job() -> Mapping[str, Any]:
    """The card's transaction read from the durable transfer record, not a job row.

    A session that died leaves its job rows behind, and a scene reload loses the
    saved job id, so the card can end up with no row at all while the store still
    holds a runner transfer the user has not finished. Reading only the job rows
    then claims "Not Downloaded" and offers a fresh install -- a control that
    would start the transaction from zero over bytes that are already on disk.
    The durable record is the same authority the model cards read, so it decides
    here too: a transfer that can still advance is the card's transaction, with
    the bytes its file offsets credit. A settled or failed record is left to the
    other branches, which say what is installed and what a retry would do.
    """
    record = _runner_current_record()
    if not record:
        return {}
    state = normalize_status(read_field(record, "_reconciled_state", read_field(record, "state", "")))
    if state not in ACTIVE_STATUSES:
        return {}
    files = read_field(record, "files", {}) or {}
    saved = 0
    total = 0
    if isinstance(files, Mapping):
        for entry in files.values():
            if not isinstance(entry, Mapping):
                continue
            saved += int(read_field(entry, "offset", 0) or 0)
            total += int(read_field(entry, "size", 0) or 0)
    return {
        "job_id": "",
        "action": "runtime_install",
        "status": state,
        "model_id": RUNNER_MODEL_ID,
        "transfer_id": str(read_field(record, "transfer_id", "")),
        "message": str(read_field(record, "message", "") or ""),
        "phase": str(read_field(record, "phase", "") or ""),
        "error_code": str(read_field(record, "error_code", "") or ""),
        "completed_bytes": saved,
        "total_bytes": total,
        "updated_at": read_field(record, "updated_at", None),
    }


def _runner_artifact(job):
    """Which pinned artifact provisioning is on now, in words a reader can use.

    Identity comes from the durable transfer record and the pinned plan, never
    from the job's own phase word: a job says "downloading", the transfer record
    says which payload is at which offset, and the plan says what that payload is
    and what order it holds in the transaction. The label and purpose text are
    pinned with the manifest, so the sentence describes the artifact rather than
    a guess about a filename. Returns {} when the record or plan is unavailable,
    which is what keeps the card honest — a headline with no artifact in it, not
    an invented one.
    """
    transfer_id_value = str(read_field(job, "transfer_id", ""))
    record = None
    for candidate in iter_transfers(_SNAPSHOT):
        if str(read_field(candidate, "model_id", "")) != RUNNER_MODEL_ID:
            continue
        if transfer_id_value and str(read_field(candidate, "transfer_id", "")) == transfer_id_value:
            record = candidate
            break
    if record is None:
        # No record carries the job's identity, so the card reads the plan of the
        # transfer identity the model really has -- not of whichever runner record
        # the archive happens to hold first, which can be a superseded one.
        record = _runner_current_record()
    if record is None:
        return {}
    plan = runner_artifact_plan(runner_platform_key(os.name, platform.machine()), RUNNER_PROFILES)
    if not plan:
        return {}
    files = read_field(record, "files", {}) or {}
    total = len(plan)
    current = {}
    for entry in plan:
        held = files.get(str(entry["local_path"])) if isinstance(files, Mapping) else None
        if isinstance(held, Mapping) and held.get("installed"):
            continue
        current = entry
        break
    if not current:
        # Every pinned artifact is in place: the transaction is past its payloads,
        # so the card says so without naming an artifact that already finished.
        return {"ordinal": total, "total": total, "label": "", "purpose": ""}
    return {
        "ordinal": int(current["ordinal"]),
        "total": total,
        "label": str(current.get("label") or current["artifact_id"]),
        "purpose": str(current.get("purpose") or ""),
    }


def _runner_inventory_text() -> str:
    """One row's summary of the pinned runner artifacts, from the durable record.

    Counts come from the pinned plan plus the record's own credited files, never from
    a guess: a record that credits no files states no counts, and the bytes it
    announced are quoted as they were pinned. The full sentence per artifact -- what
    that payload is, why provisioning needs it, which environment it serves -- lives
    with the pinned manifest and in diagnostics, because a row per artifact would
    grow the card with the plan instead of keeping one bounded detail row.
    """
    plan = runner_artifact_plan(runner_platform_key(os.name, platform.machine()), RUNNER_PROFILES)
    record = _runner_current_record()
    files = read_field(record, "files", {}) or {}
    parts: list[str] = []
    if plan and isinstance(files, Mapping) and files:
        in_place = sum(
            1
            for entry in plan
            if isinstance(files.get(str(entry["local_path"])), Mapping)
            and files[str(entry["local_path"])].get("installed")
        )
        parts.append(
            f"{len(plan)} pinned artifacts verified"
            if in_place >= len(plan)
            else f"{in_place} of {len(plan)} artifacts verified"
        )
    total = int(read_field(record, "total_bytes", 0) or 0)
    if total:
        parts.append(format_bytes(total))
    return " · ".join(parts)


def _runner_view(context):
    """The Runner card's words and presses, decided from state before drawing.

    State read once, presentation second: the card's shape never depends on which
    state it found — only what its slots say. `headline`, `reason`, `artifact` and
    `detail` are four fixed text slots, `bar` is the one widget that exists only
    while a transaction is in flight, and `presses` is one button row of at most
    three. A transition — retrying to waiting to verifying, a stalled pause back
    to downloading — swaps text and buttons into the same slots, so nothing under
    the header shifts and the reader's eye keeps its place instead of chasing a
    card that grew by a line each time the engine changed its mind.
    """
    settings = context.scene.sculptr
    models_root = get_models_directory(context)
    job = _runner_job(settings)
    record_only = not job
    job = job or _runner_record_job()
    status = normalize_status(job.get("status")) if job else ""
    view = runner_view(models_root)
    host_platform = runner_platform_key(os.name, platform.machine())
    detail = str(
        read_field(job, "message", read_field(job, "detail", read_field(job, "error", "")))
    ) if job else ""
    error_code = str(read_field(job, "error_code", "") or "") if job else ""
    factor, saved, total = transfer_progress(job) if job else (0.0, 0, 0)
    in_flight = bool(job) and status in ACTIVE_STATUSES
    failed = bool(job) and status in {"failed", "invalid"}
    installed = bool(read_field(view, "installed", False))

    if in_flight:
        artifact = _runner_artifact(job)
        word = STATE_LABELS.get(status, status.replace("_", " ").title())
        # The engine's own phase names the work, so the card says "Installing
        # artifact 2 of 4" while it builds an environment and "downloading" only
        # while it really transfers bytes; an unknown phase admits it is working
        # without naming a step the engine never reported.
        phase = str(read_field(job, "phase", "") or "").lower()
        verb = PROVISIONING_PHASE_WORDS.get(phase, PROVISIONING_PHASE_FALLBACK)
        message = str(read_field(job, "message", ""))
        if artifact.get("label"):
            artifact_text = (
                f"Artifact {artifact['ordinal']} of {artifact['total']} · {artifact['label']}"
            )
            detail_text = artifact["purpose"][:120]
        else:
            artifact_text = ""
            detail_text = ""
        if artifact.get("label") and phase in ("downloading", "unpacking"):
            # Only a transfer phase names the artifact in the headline as the
            # object being moved; during an environment build the engine's own
            # words are the object, and naming an artifact there would claim
            # work the phase never reported.
            headline = (
                f"{word}: {verb} {artifact['label']} — "
                f"{format_bytes(saved)} / {format_bytes(total)}"
                if total
                else f"{word}: {verb} {artifact['label']} — {format_bytes(saved)}"
            )
        elif message:
            headline = f"{word}: {message}"
        elif total:
            # "Verifying: verifying" says the same word twice; when the state and
            # the phase agree there is nothing left to add, so the bytes carry on.
            step = f"{verb} — " if verb != word.strip().lower() else ""
            headline = f"{word}: {step}{format_bytes(saved)} / {format_bytes(total)}"
        else:
            headline = word
        reason = failure_message(error_code, detail) if error_code else detail
        presses = (
            (
                "sculptr.runtime_action",
                "Cancel",
                "CANCEL",
                "cancel",
                str(read_field(job, "job_id", "")),
            ),
            ("sculptr.open_diagnostics", "Details", "FILE_FOLDER", "", ""),
        )
        if status not in IN_PROGRESS_STATUSES or record_only:
            # Interrupted, or seen only through the durable record: either the
            # engine stopped mid-transaction, or no process owns the bytes any
            # more and the row a session would have carried is gone. A Cancel
            # names a job, and with no job row there is no job to name -- the
            # control the reader has is the way back in: Resume and Retry both
            # reopen the same intent journal, so the committed bytes stay.
            presses = (
                ("sculptr.runtime_action", "Resume", "PLAY", "resume", ""),
                ("sculptr.runtime_action", "Retry", "FILE_REFRESH", "install", ""),
            )
        return {
            "headline": headline,
            "icon": status_icon(status),
            "reason": reason,
            "alert": status == "paused",
            "artifact": artifact_text,
            "detail": detail_text,
            "bar": (factor, f"{format_bytes(saved)} / {format_bytes(total)}" if total else format_bytes(saved)),
            "presses": presses,
        }

    if failed:
        # The engine's own words, read twice: the error it actually hit and the
        # stage it stopped at. A generic sentence alone hides the failure the
        # reader needs in order to press the right button, and the map text is
        # used only when the journal carried no detail at all.
        cause = failure_cause(detail) or failure_message(error_code, detail)
        stage = failure_stage(detail, read_field(job, "phase", ""))
        return {
            "headline": STATE_LABELS.get(status, status.replace("_", " ").title()),
            "icon": status_icon(status),
            "reason": cause or "The runner job failed without a recorded reason.",
            "alert": True,
            "artifact": stage or "Stage: the job failed before naming one.",
            "detail": "Saved bytes stay. Retry, then Repair; engine.log holds detail.",
            "bar": (factor, f"{format_bytes(saved)} / {format_bytes(total)}" if total else format_bytes(saved)),
            "presses": (
                ("sculptr.runtime_action", "Retry", "FILE_REFRESH", "install", ""),
                ("sculptr.open_diagnostics", "Diagnostics", "FILE_FOLDER", "", ""),
            ),
        }

    if not installed:
        if host_platform not in RUNNER_ARTIFACTS:
            return {
                "headline": STATE_LABELS["not_downloaded"],
                "icon": STATE_ICONS["not_downloaded"],
                "reason": "",
                "alert": True,
                "artifact": "No pinned runner manifest exists for this platform; nothing can be installed.",
                "detail": "",
                "bar": (0.0, ""),
                "presses": (),
            }
        estimate = runner_estimate(host_platform)
        unknown = int(read_field(estimate, "unknown_sizes", 0) or 0)
        text = (
            f"Install estimate: {format_bytes(estimate.get('network_bytes', 0))} network, "
            f"{format_bytes(estimate.get('disk_bytes', 0))} disk"
        )
        if unknown:
            # Only size-pinned artifacts count in the number; unannounced transfers
            # are counted separately, never invented into the total.
            text += f"; {unknown} transfers with no announced size"
        return {
            "headline": STATE_LABELS["not_downloaded"],
            "icon": STATE_ICONS["not_downloaded"],
            "reason": "",
            "alert": False,
            "artifact": "",
            "detail": text,
            "bar": (0.0, ""),
            "presses": (("sculptr.runtime_action", "Download & Install Runner", "IMPORT", "install", ""),),
        }

    recorded = read_field(read_field(view, "state", {}) or {}, "profiles", {}) or {}
    healthy = [name for name, info in recorded.items() if bool(read_field(info, "healthy", False))]
    sick = [name for name in recorded if name not in healthy]
    health = f"{len(healthy)} of {len(recorded)} workers healthy"
    if sick:
        health += f"; needs repair: {', '.join(sick)}"
    artifact_text = f"Runner version {read_field(view, 'version', '')}"
    inventory = _runner_inventory_text()
    if inventory:
        artifact_text += f" · {inventory}"
    return {
        "headline": STATE_LABELS["installed"],
        "icon": STATE_ICONS["installed"],
        "reason": "",
        "alert": False,
        "artifact": artifact_text,
        # Bounded to one row whatever the workers are: a row per worker grew the
        # card with the plan, and the reader only needs the count and the names
        # that need attention.
        "detail": health,
        "bar": (1.0, ""),
        "presses": (
            # The icon name must exist in this build's icon enum: an unknown glyph
            # raises inside draw(), and one raise in the Models tab aborted every
            # card after it while the screen said nothing. Repair now asks for
            # TOOL_SETTINGS, a tool glyph this build's enum really names.
            ("sculptr.runtime_action", "Repair", "TOOL_SETTINGS", "repair", ""),
            ("sculptr.runtime_action", "Update", "FILE_REFRESH", "update", ""),
            ("sculptr.runtime_action", "Uninstall", "TRASH", "uninstall", ""),
        ),
    }


# The Boolean property each component card's checkbox IS: the same five settings
# `_workflow_enabled` reads and `properties.py` declares, so the card draws the
# setting itself instead of a label that only looks checked, and a click changes
# only the desired plan -- no download, install or removal follows a toggle.
# The Mesh Generation stage's checkbox is the derived `mesh_stage_enabled` view
# over its two geometry identities (T-074 P7): one stage control, no third truth.
STAGE_PROPERTY = {
    "background": "workflow_background",
    "mesh": "mesh_stage_enabled",
    "enhance": "workflow_enhance_detail",
    "texture": "workflow_texture_paint",
}
# Which stage cards currently show their dependency and file list. Module state,
# not a saved setting: a disclosure triangle is this session's reading position,
# and a reload folds every stage back to its header, its selector and its actions.
_STAGE_EXPANDED: dict[str, bool] = {}


def toggle_stage_expansion(stage_id: str) -> bool:
    """Flip one stage's disclosure, answering whether that stage exists."""
    if not any(entry.get("stage_id") == stage_id for entry in STAGES):
        return False
    _STAGE_EXPANDED[stage_id] = not _STAGE_EXPANDED.get(stage_id, False)
    return True


def stage_expanded(stage_id: str) -> bool:
    """Whether one stage card is drawn with its dependency list open."""
    return bool(_STAGE_EXPANDED.get(stage_id, False))


CARD_PROPERTY = {
    "background": "workflow_background",
    "shape_single": "workflow_shape_single",
    "shape_mv": "workflow_shape_mv",
    "texture_paint": "workflow_texture_paint",
    "enhance_detail": "workflow_enhance_detail",
}


def _workflow_enabled(settings) -> tuple[str, ...]:
    """The user's checkbox set, as component names and nothing else.

    A toggle changes only this tuple: nothing here downloads, deletes, or
    rebuilds an environment. The engine re-derives the plan from the same names
    (`sculptr/workflow.py`), so the card's numbers and the action's work are one
    answer rather than two lists that can disagree.
    """
    return tuple(
        name
        for name, flag in (
            ("background", getattr(settings, "workflow_background", False)),
            ("shape_single", getattr(settings, "workflow_shape_single", False)),
            ("shape_mv", getattr(settings, "workflow_shape_mv", False)),
            ("texture_paint", getattr(settings, "workflow_texture_paint", False)),
            ("enhance_detail", getattr(settings, "workflow_enhance_detail", False)),
        )
        if flag
    )


def _clock_label(epoch: Any) -> str:
    """An engine timestamp as the reader's clock sees it, to the minute."""
    try:
        value = float(epoch)
    except (TypeError, ValueError):
        return ""
    if value <= 0:
        return ""
    return time.strftime("%H:%M", time.localtime(value))


def _component_operation(models: tuple[str, ...]) -> dict[str, Any]:
    """What this component's own model rows say about the last operation.

    The card's words come from the job rows, in job order, so a queued job is
    `Queued`, a running `check_model` is `Checking`, and a finished one keeps
    its verdict and the file it stopped at until a newer job replaces the row.
    Nothing here invents an operation: a component whose models carry no job row
    at all is `Idle`, and that is the whole truth.
    """
    active: dict[str, Any] | None = None
    settled: dict[str, Any] | None = None
    for model_id in models:
        row = find_model_state(_SNAPSHOT, model_id)
        status = normalize_status(row.get("status"))
        if not status:
            continue
        entry = {
            "status": status,
            "job_id": str(row.get("job_id", "") or ""),
            "transfer_id": str(row.get("transfer_id", "") or ""),
            "model_id": model_id,
            "message": str(row.get("message", "") or ""),
            "action": str(row.get("action", "") or ""),
            "files_done": int(row.get("files_done") or 0),
            "files_total": int(row.get("files_total") or 0),
            "updated_at": row.get("updated_at"),
        }
        if status in ACTIVE_STATUSES:
            active = active or entry
        else:
            settled = settled or entry
    chosen = active or settled
    if chosen is None:
        return {
            "status": "idle",
            "words": "Idle",
            "sentence": "No operation yet",
            "active": False,
            "failed": False,
            "files_done": 0,
            "files_total": 0,
            "job_id": "",
            "transfer_id": "",
            "model_id": "",
            "updated_at": None,
        }
    words = status_label(chosen["status"])
    sentence = chosen["message"]
    if chosen["status"] == "queued":
        ahead, waiter = _queue_position_and_waiter(_SNAPSHOT, chosen["job_id"])
        parts = [sentence]
        if waiter:
            parts.append(f"waiting for {waiter}")
        if ahead:
            parts.append(f"{ahead} operation ahead" if ahead == 1 else f"{ahead} operations ahead")
        sentence = " · ".join(part for part in parts if part)
    if chosen["files_total"]:
        sentence = f"{sentence} · {chosen['files_done']} / {chosen['files_total']} files verified"
    if not active and chosen["status"] == "installed" and chosen["updated_at"]:
        sentence = f"{sentence} · last checked {_clock_label(chosen['updated_at'])}"
    elif (
        not active
        and chosen["status"] not in {"installed", "idle"}
        and chosen["updated_at"]
    ):
        # The card's last terminal operation keeps its moment whatever it was: a
        # Check that ended, a verification that failed, and a run that got
        # cancelled are all answers the reader wants dated, so a stale verdict
        # cannot read as the store's current state.
        stamp = _clock_label(chosen["updated_at"])
        if stamp:
            named = operation_words(chosen["action"], chosen["model_id"]) if chosen["action"] else ""
            sentence = f"{sentence} · {named or status_label(chosen['status'])} at {stamp}"
    if not active and chosen["status"] == "not_downloaded" and chosen["message"]:
        # The engine says a failed verification in its own words; a plain
        # `not_downloaded` verdict is a component that is simply not installed,
        # and that verdict keeps its readiness words and its Download.
        if chosen["message"].startswith("Verification failed"):
            words = "Failed"
    return {
        "status": chosen["status"],
        "words": words,
        "sentence": sentence,
        "active": active is not None,
        "files_done": chosen["files_done"],
        "files_total": chosen["files_total"],
        "job_id": chosen["job_id"],
        "transfer_id": chosen.get("transfer_id", ""),
        "model_id": chosen.get("model_id", ""),
        "updated_at": chosen.get("updated_at"),
        "failed": not active and (
            chosen["status"] in {"failed", "cancelled"} or words == "Failed"
        ),
    }


# The activity indicator's one cycle, in seconds. The factor for an operation the
# engine cannot measure is this much arithmetic on the monotonic clock -- no
# `bpy` in a timer, no background loop, no stored frame counter -- and the tab
# only asks for a redraw while work is live (see `start_runtime_poll`), so an
# idle store draws the same static row every time it is repainted.
SPINNER_CYCLE_SECONDS = 1.6


def _spinner_factor() -> float:
    """The cycling factor Blender's indeterminate Ring wants."""
    return (time.monotonic() % SPINNER_CYCLE_SECONDS) / SPINNER_CYCLE_SECONDS


def _card_activity(view: Mapping[str, Any]) -> tuple[str, float, str]:
    """What the card's progress slot draws: the kind, its factor, its words.

    Idle, ready and finished draw the READINESS bar -- a full bar is a verified
    component, an empty one is not -- because that is the fact the reader acts
    on when nothing is running. A running operation draws its own measured
    fraction from the engine's counters, never an estimate: files verified of
    files pinned, or bytes of bytes pinned. An operation the engine reports no
    counters for draws `RING` -- Blender's RNA identifier for its indeterminate
    spinner, whose display name is "Ring" and whose identifier is what the enum
    accepts -- whose only number is the clock cycle above: the row says what is
    happening and for how long, never a percentage the engine did not report.
    """
    operation = view["operation"]
    status = str(operation["status"])
    readiness = 1.0 if read_field(view["state"], "verified", None) is True else 0.0
    if status in {"queued", "waiting"}:
        # The clock icon on the row above is the queue's answer; the bar keeps
        # the readiness reading, because queued work has committed no bytes --
        # and it never animates, since nothing is happening yet.
        return PROGRESS_BAR, readiness, card_line(str(view["bar_text"]) or "Queued")
    if status == "paused":
        return PROGRESS_BAR, readiness, card_line(str(view["bar_text"]) or "Paused")
    if status in IN_PROGRESS_STATUSES:
        done, total = int(operation["files_done"]), int(operation["files_total"])
        unit = "files"
        if not total:
            unit = ""
            for record in iter_transfers(_SNAPSHOT or {}):
                if not isinstance(record, Mapping):
                    continue
                if operation["transfer_id"] and str(record.get("transfer_id") or "") != operation["transfer_id"]:
                    continue
                done = int(record.get("completed_bytes") or 0)
                total = int(record.get("total_bytes") or 0)
                if total:
                    unit = "bytes"
                    break
        words = status_label(status)
        phase = str(operation.get("phase") or "")
        if phase:
            words = phase
        if total:
            if unit == "files":
                return PROGRESS_BAR, clamp_progress(done / total), card_line(f"{words} · {done} of {total} {unit}")
            return PROGRESS_BAR, clamp_progress(done / total), card_line(
                f"{words} · {format_bytes(done)} of {format_bytes(total)}"
            )
        return PROGRESS_RING, _spinner_factor(), card_line(
            f"{words} · no counters yet · since {_clock_label(operation['updated_at']) or 'this moment'}"
        )
    return PROGRESS_BAR, readiness, card_line(str(view["bar_text"]))


def _queue_position_and_waiter(snapshot: Mapping[str, Any], job_id: str) -> tuple[int, str]:
    """How many live operations stand before this job, and which one owns its files.

    The answer is the bridge's own gate list, so the card that says `Queued`
    names the operation ahead of it in the same order the folder gate reads --
    never a second opinion about what the engine is holding.
    """
    entries = list(read_field(snapshot or {}, "blocking_work", ()) or ())
    jobs = [entry for entry in entries if str(entry.get("kind") or "") == "job"]
    own = None
    for entry in jobs:
        if str(entry.get("job_id") or "") == job_id:
            own = entry
            break
    if own is None:
        return 0, ""
    # The bridge already ranked this operation and named the job that owns the
    # same model's files; the card quotes both, so the queue the reader sees and
    # the gate the folder change obeys cannot disagree.
    stated = own.get("queue_position")
    position = int(stated) if isinstance(stated, int) and not isinstance(stated, bool) else 0
    ahead = position - 1 if position > 1 else 0
    wanted = str(own.get("waiting_for") or "")
    waiter = ""
    if wanted:
        for entry in jobs:
            if str(entry.get("job_id") or "") == wanted:
                # The card names the operation it waits for with the gate's own
                # words, the same words the Tasks queue quotes in its waiting
                # clause: one job, one name, everywhere it appears.
                waiter = operation_words(entry.get("action"), entry.get("model_id"))
                break
    return ahead, waiter


def _component_view(context, component_id: str) -> dict[str, Any]:
    """One component's card facts, read from the workflow view the poll took.

    `enabled` comes from the scene's checkbox and the other three concepts come
    from the registry's read of the store, which is what keeps a checked box from
    reading as ready and an unchecked one from reading as missing.
    """
    view = read_field(_SNAPSHOT or {}, "workflow", {}) or {}
    state = read_field(view, "states", {}).get(component_id, {})
    settings = getattr(context.scene, "sculptr", None)
    enabled = component_id in _workflow_enabled(settings) if settings else False
    words, icon, reason, bar_text = component_words(state, enabled)
    models = tuple(read_field(state, "models", {}) or {})
    operation = _component_operation(models)
    return {
        "state": state,
        "enabled": enabled,
        "models": models,
        "operation": operation,
        "headline": words,
        "icon": icon,
        "reason": reason,
        "bar_text": bar_text,
        "bytes": int(read_field(state, "bytes_on_disk", 0) or 0),
        "hardware": hardware_words(state, _SNAPSHOT or {}),
    }


def _draw_location_pin_rows(box, pin_rows: Mapping[str, Any], models: tuple) -> None:
    """One named row per pinned artifact, with its own action rows.

    The location document pins per-artifact paths, so each pinned file answers
    with its own labelled row and actions beside it; a model-level operation is
    never repeated anonymously for every dependency of the stage.
    """
    pins = {key: row for key, row in pin_rows.items() if str(key).split("/")[0] in models}
    for pin_key in sorted(pins):
        pin = pins[pin_key]
        artifact = str(pin_key).split("/", 1)[1] if "/" in str(pin_key) else str(pin_key)
        named = box.row()
        named.label(
            text=card_line(
                f"Files — {artifact} · selected {pin.get('selected') or 'store copy'}",
                limit=TASK_LINE_MAX_CHARS,
            ),
            icon="FILE_FOLDER",
        )
        available = list(pin.get("available") or ())
        primary = [label for label in available if label in {"Locate External", "Relocate", "Verify"}]
        rest = [label for label in available if label not in {"Locate External", "Relocate", "Verify"}]
        for group in (primary, rest):
            if group:
                actions = box.row(align=True)
                for label in group:
                    operator = actions.operator("sculptr.location_action", text=label, icon="FILE_TICK")
                    operator.action = _LOCATION_ACTION.get(label, "")
                    operator.pin = str(pin_key)
        unavailable = list(pin.get("unavailable") or ())
        if unavailable:
            blocked = box.row(align=True)
            for label, reason in unavailable:
                disabled = blocked.operator("sculptr.location_action", text=f"{label}: {reason}")
                disabled.action = _LOCATION_ACTION.get(label, "")
                disabled.pin = str(pin_key)


def _draw_generation_settings(layout, settings, context) -> None:
    """The Reduce Mesh / Target Vertices and Texture rows, in their own words.

    Extracted so a test can draw exactly these rows over a settings double and
    count the controls: one labelled vertex-target field, never a slider twin.
    """
    # One labeled numeric field, never a slider twin: Blender's number
    # field already answers click-type and drag. Reduce Mesh arms the
    # target; off is the as-sampled mesh every job ran before this row.
    reduce_row = layout.row(align=True)
    reduce_row.prop(settings, "reduce_mesh", text="Reduce Mesh")
    target = reduce_row.row()
    target.enabled = bool(getattr(settings, "reduce_mesh", False))
    target.prop(settings, "vertex_target", text="Target Vertices")

    # Texture and its resolution share one row when the sidebar carries it;
    # a narrow region falls to two rows rather than clipping either.
    texture_row = layout.row(align=True)
    texture_row.prop(settings, "use_texture", text="Texture", toggle=True)
    region_width = int(getattr(getattr(context, "region", None), "width", 300) or 300)
    resolution = texture_row.row() if region_width >= 240 else layout.row()
    resolution.enabled = bool(settings.use_texture)
    resolution.prop(settings, "texture_size", expand=True, text="")
    if settings.use_texture:
        layout.label(
            text=card_line(
                "Geometry models output untextured meshes; painted textures are "
                "the Texture Painting stage, not this job"
            ),
            icon="INFO",
        )


def _draw_component_body(box, context, component_id: str, view: dict[str, Any]) -> None:
    """The rows below a component's header: what its bytes are doing, the way back
    in when they stopped, and where its checkpoints answer.

    The stage card and the standalone component card share this body, so one
    operation sentence, one bar and one set of location actions cannot differ
    between the two places they are drawn.
    """
    operation = view["operation"]
    state = view["state"]
    operation_row = box.row()
    # The operation row is the card's answer to "what is happening to these
    # bytes": the engine's own state word, its own file counters, what a queued
    # operation waits for and how many operations stand ahead of it, and the
    # verdict a finished check ended with -- including the file it stopped at. A
    # component whose models carry no job row at all says so, because "Idle" is
    # the truth the reader needs before pressing anything.
    if operation["status"] == "idle":
        # 5.2 rejects an empty string as an icon enum, so the icon keyword is
        # present only on the row that carries one.
        if view["models"]:
            operation_row.label(text="No operation yet", icon="INFO")
        else:
            operation_row.label(text=NOTICE_SLOT)
    else:
        # The row's icon is the state's own: a queued operation shows the clock,
        # a running one the work marker (its Ring or bar carries the motion), a
        # finished check the tick, and a failure the error the reader acts on.
        _row_label(
            operation_row,
            card_line(operation["sentence"]) or operation["words"],
            status_icon(operation["status"]),
        )
    bar_row = box.row()
    # A verified component reads as a full bar carrying what is on disk; a
    # missing one as an empty bar; a running operation as its own measured
    # fraction, or as Blender's indeterminate Ring when the engine reports no
    # counters at all. The slot exists whatever the state, so the button row
    # below never reflows.
    kind, factor, bar_words = _card_activity(view)
    _row_progress(bar_row, factor, bar_words, kind)
    if int(read_field(state, "recommended_vram_bytes", 0) or 0):
        # A reference document's recommendation and this card's capacity are
        # different facts, drawn as one sentence that says which one is unknown.
        hardware_row = box.row()
        hardware_row.label(text=card_line(str(view["hardware"])), icon="ERROR")
    actions = box.row(align=True)
    models = tuple(read_field(state, "models", {}) or {})
    # One transfer row per component's own payload: the card that owns the bytes
    # is the card that owns their controls, so Cancel/Pause/Discard stay where the
    # reader saw the progress, and the engine's job keeps its identity.
    in_flight = None
    for model_id in models:
        job = find_model_state(_SNAPSHOT, model_id)
        status = normalize_status(job.get("status"))
        if status in IN_PROGRESS_STATUSES:
            # Work still moving: the reader can stop it or stop the bytes.
            in_flight = (model_id, job, status)
            break
    if in_flight:
        model_id, job, status = in_flight
        job_id = str(job.get("job_id", job.get("id", "")))
        transfer_id = str(job.get("transfer_id", ""))
        cancel = actions.column()
        cancel.enabled = bool(job_id)
        operator = cancel.operator("sculptr.cancel_job", text="Cancel", icon="CANCEL")
        operator.job_id = job_id
        pause = actions.column()
        pause.enabled = bool(transfer_id)
        operator = pause.operator("sculptr.pause_transfer", text="Pause", icon="PAUSE")
        operator.transfer_id = transfer_id
        if transfer_id:
            if discard_armed(transfer_id):
                confirm = actions.column()
                confirm.alert = True
                operator = confirm.operator(
                    "sculptr.discard_transfer", text="Confirm Discard", icon="TRASH"
                )
                operator.decision = "confirm"
                operator.transfer_id = transfer_id
                keep = actions.column()
                operator = keep.operator("sculptr.discard_transfer", text="Keep", icon="CANCEL")
                operator.decision = "keep"
                operator.transfer_id = transfer_id
            else:
                discard = actions.column()
                operator = discard.operator("sculptr.discard_transfer", text="Discard", icon="TRASH")
                operator.transfer_id = transfer_id
    paused = None
    if not in_flight:
        for model_id in models:
            job = find_model_state(_SNAPSHOT, model_id)
            if normalize_status(job.get("status")) == "paused":
                paused = (model_id, job)
                break
    if paused:
        # A paused transfer is owed bytes: the card that owns them owns the way
        # back in, so Resume sits where the reader saw the progress stop. It is
        # never a second owner -- the engine's rows keep the runner's own
        # transaction, not this model's payload.
        model_id, job = paused
        transfer_id = str(job.get("transfer_id", ""))
        resume = actions.column()
        resume.enabled = bool(transfer_id)
        operator = resume.operator("sculptr.resume_transfer", text="Resume", icon="PLAY")
        operator.transfer_id = transfer_id
        if transfer_id:
            if discard_armed(transfer_id):
                confirm = actions.column()
                confirm.alert = True
                operator = confirm.operator(
                    "sculptr.discard_transfer", text="Confirm Discard", icon="TRASH"
                )
                operator.decision = "confirm"
                operator.transfer_id = transfer_id
                keep = actions.column()
                operator = keep.operator("sculptr.discard_transfer", text="Keep", icon="CANCEL")
                operator.decision = "keep"
                operator.transfer_id = transfer_id
            else:
                discard = actions.column()
                operator = discard.operator("sculptr.discard_transfer", text="Discard", icon="TRASH")
                operator.transfer_id = transfer_id
    unverified = next(
        (
            model_id
            for model_id in models
            if read_field(read_field(state, "models", {}), model_id, {}).get("installed") is not True
        ),
        "",
    )
    if view["enabled"] and unverified and not in_flight and not paused:
        download = actions.column()
        operator = download.operator("sculptr.model_action", text="Download", icon="IMPORT")
        operator.action = "download"
        operator.model_id = unverified
    check = actions.column()
    check.enabled = bool(models) and not in_flight
    operator = check.operator("sculptr.model_action", text="Check", icon="FILE_TICK")
    operator.action = "check"
    operator.model_id = models[0] if models else ""
    if operation["failed"]:
        # A failure keeps its way back: Retry re-queues this component's own
        # payload (bytes already saved are reused), Details opens the engine log
        # where the full sentence lives. Both are the failed operation's, named
        # by its row, so a card never offers to redo work that finished.
        retry = actions.column()
        retry.enabled = bool(operation["model_id"])
        operator = retry.operator("sculptr.model_action", text="Retry", icon="IMPORT")
        operator.action = "retry"
        operator.model_id = operation["model_id"]
        details = actions.column()
        details.enabled = bool(operation["job_id"])
        details.operator("sculptr.open_diagnostics", text="Details", icon="INFO")
    remove = actions.column()
    remove.enabled = bool(view["bytes"]) and not view["enabled"]
    if remove.enabled:
        operator = remove.operator("sculptr.component_remove", text="Remove", icon="TRASH")
        operator.component_id = component_id
    # Where an artifact answers is a fact the reader acts on, and the answer comes
    # from the snapshot the timer already read -- nothing here opens or hashes a file,
    # so registering and validating a place never sits in the drawing path.
    locations_view = read_field(_SNAPSHOT or {}, "artifact_locations", {}) or {}
    pin_rows = locations_view.get("pins") or {}
    if pin_rows:
        external_rows = [
            (str(row.get("path") or ""), str(row.get("place") or ""), str(row.get("state") or ""))
            for model_id in models
            for row in (read_field(read_field(state, "models", {}), model_id, {}).get("artifacts") or ())
            if str(row.get("source") or "") == "external"
        ]
        source_row = box.row()
        source_row.label(
            text=card_line(
                f"Checkpoint source — {external_rows[0][1]} ({external_rows[0][2]})"
                if external_rows
                else "Checkpoint source — this store's own copy",
            ),
            icon="INFO",
        )
        _draw_location_pin_rows(box, pin_rows, models)



def _stage_words(
    components: tuple[str, ...],
    views: dict[str, dict[str, Any]],
    on: tuple[str, ...],
) -> tuple[str, str, str]:
    """One stage card's headline, icon and reason, from its components' own answers.

    A stage never invents a readiness opinion: with one identity checked the card
    speaks with that identity's words; with the mesh stage's two alternatives both
    checked the card says so and points at the selector, because one job can only
    run one of them; with none checked it answers `Unchecked` the way the old
    component card did. The conflict replaces the reason row's sentence instead of
    adding a row, so a state transition never grows the card.
    """
    if on:
        primary = views[on[0]]
        if len(on) > 1:
            return (
                primary["headline"],
                primary["icon"],
                "Both geometry identities are checked, and one generation runs one of "
                "them: select the single model above to move the plan onto it",
            )
        return primary["headline"], primary["icon"], primary["reason"]
    first = views[components[0]]
    return first["headline"], first["icon"], first["reason"]


def _draw_stage_card(layout, context, stage: dict[str, Any]) -> dict[str, Any]:
    """One workflow stage: its global checkbox, its readiness answer, its model
    selector, and -- behind a disclosure triangle -- its dependency and file list.

    The card is grouped by the question a reader has ("can I get a mesh?"), not by
    catalog identity, and every fact inside it still comes from the authority that
    already owns it: the checkbox is the scene setting, the headline and reason are
    `component_words` over the registry's read, the bodies are the component card
    bodies, and the file list is the catalog's own pinned manifests. Nothing here
    downloads, deletes or re-decides anything.
    """
    stage_id = str(stage.get("stage_id") or "")
    components = tuple(str(item) for item in stage.get("components") or ())
    views = {component_id: _component_view(context, component_id) for component_id in components}
    settings = getattr(getattr(context, "scene", None), "sculptr", None)
    enabled_ids = set(_workflow_enabled(settings)) if settings is not None else set()
    on = tuple(component_id for component_id in components if component_id in enabled_ids)
    headline, icon, reason = _stage_words(components, views, on)
    box = layout.box()
    header = box.row()
    property_name = STAGE_PROPERTY.get(stage_id, "")
    if settings is not None and property_name:
        header.prop(settings, property_name, text=str(stage.get("label") or stage_id))
    else:
        header.label(text=str(stage.get("label") or stage_id))
    _row_label(header, str(headline), str(icon))
    reason_row = box.row()
    reason_row.alert = bool(reason) and str(headline) in {
        "Disabled",
        "Missing",
        "Needs Environment",
        "Cannot verify offline",
    }
    if reason:
        reason_row.label(text=card_line(str(reason)), icon="INFO")
    else:
        reason_row.label(text=NOTICE_SLOT)
    # The selector for alternative supported models. Mesh Generation answers the
    # question with its two geometry identities; a stage this build holds one model
    # for says so, because an absent alternative is a fact the reader needs before
    # wondering whether one is hidden somewhere.
    # A plain row: the selector is one row like every other row of the card, so
    # the geometry pins -- which count the align-tightened action rows -- do not
    # change shape when the selector appears or the stage holds one model.
    selector = box.row()
    if len(components) > 1:
        selector.label(text="Model:")
        for component_id in components:
            button = selector.operator(
                "sculptr.stage_variant",
                text=str(WORKFLOW_COMPONENT_BY_ID[component_id]["label"]),
                icon="CHECKMARK" if component_id in on else "FILE",
            )
            button.variant = component_id
    else:
        selector.label(text="Alternative models: none supported in this build")
    expanded = stage_expanded(stage_id)
    expand = box.row()
    toggle = expand.operator(
        "sculptr.stage_expand",
        text="Hide dependencies and files" if expanded else "Dependencies and files",
        icon="TRIA_DOWN" if expanded else "TRIA_RIGHT",
    )
    toggle.stage_id = stage_id
    for component_id in components:
        view = views[component_id]
        state = view["state"]
        model_row = box.row()
        # The row names the model identities the stage actually holds (catalog
        # names, never a second copy of the component label) and where its bytes
        # sit. One row whatever the state, so the bodies below never reflow.
        names = " · ".join(
            MODELS[model_id].name if model_id in MODELS else model_id
            for model_id in view["models"]
        )
        model_row.label(
            text=card_line(
                f"{names or WORKFLOW_COMPONENT_BY_ID[component_id]['label']} · "
                + (
                    "on disk" if int(read_field(state, "bytes_on_disk", 0) or 0)
                    else "nothing on disk"
                )
            ),
            icon="INFO",
        )
        _draw_component_body(box, context, component_id, view)
        if expanded:
            for model_id in tuple(read_field(state, "models", {}) or {}):
                spec = MODELS.get(model_id)
                if spec is None:
                    continue
                for repository in spec.repositories:
                    files = tuple(repository.files)
                    shown = files[: _MAX_DEPENDENCY_ROWS]
                    listing = ", ".join(str(getattr(item, "path", "")) for item in shown)
                    suffix = (
                        f", plus {len(files) - len(shown)} more pinned files"
                        if len(files) > len(shown)
                        else ""
                    )
                    detail = box.row()
                    detail.label(
                        text=card_line(
                            f"{repository.repo_id} @ {str(repository.revision)[:8]} · {listing}{suffix}"
                        ),
                        icon="IMPORT",
                    )
            for name, info in sorted((read_field(state, "environments", {}) or {}).items()):
                environment = box.row()
                environment.label(
                    text=card_line(
                        f"worker {read_field(info, 'profile', '')} ({name}) · "
                        + ("healthy" if read_field(info, "healthy", False) else "no healthy environment")
                    ),
                    icon="CHECKMARK" if read_field(info, "healthy", False) else "ERROR",
                )
            if str(read_field(state, "capability", "")) != "implemented":
                capability = box.row()
                capability.label(
                    text=card_line(str(read_field(state, "capability_detail", ""))), icon="ERROR"
                )
            hardware_note = str(read_field(state, "hardware_note", ""))
            if hardware_note:
                note = box.row()
                note.label(text=card_line(hardware_note), icon="INFO")
    return views[components[0]] if components else {}


def _engine_view(context) -> dict[str, Any]:
    """The ONE aggregate card's facts: the runner transaction plus the plan's needs.

    One box answers "can my workflow run?" because that is the question the
    reader has; the runner's own transaction rows stay beside the workflow's
    headline rather than under a second aggregate card, which is what let the
    two disagree about the same bytes before.
    """
    runner = _runner_view(context)
    view = read_field(_SNAPSHOT or {}, "workflow", {}) or {}
    aggregate = view.get("aggregate") or {}
    headline, detail_line, unused_line = (
        engine_words(aggregate) if aggregate else ("Workflow not read", "", "")
    )
    presses = tuple(runner["presses"])
    if aggregate and (
        tuple(aggregate.get("can_install") or ()) or tuple(aggregate.get("environments_missing") or ())
    ):
        presses += (("sculptr.download_missing", "Download Missing", "IMPORT", "", ""),)
    if aggregate and int(aggregate.get("unused_bytes") or 0):
        # Reviewing unused assets is the engine's own preview: manual tier, nothing
        # removed, so the reader sees the file list before any button acts on it.
        presses += (("sculptr.cleanup_storage", "Review Cleanup", "FILE_FOLDER", "", ""),)
    # A caller with no scene (a guard exercising the card alone) still gets the
    # card: the gate answer simply reports that nothing was read.
    settings = getattr(context.scene, "sculptr", None) if context is not None else None
    gate_word, gate_reason = _generation_gate(settings) if settings else ("Not read", "")
    environments = aggregate.get("environments") or {} if aggregate else {}
    healthy = sum(1 for info in environments.values() if isinstance(info, Mapping) and info.get("healthy"))
    runtime_line = (
        f"Runtime — {healthy} of {len(environments)} worker environments healthy"
        if environments
        else "Runtime — no worker environment needed"
    )
    enabled_components = tuple(aggregate.get("components") or ()) if aggregate else ()
    mode_word = str(getattr(settings, "image_mode", "single") or "single") if settings else ""
    workflow_line = (
        f"Workflow — {'Four Views' if mode_word == 'four' else 'Single Image'} · "
        f"{len(enabled_components)} "
        f"{'component' if len(enabled_components) == 1 else 'components'} enabled"
        if mode_word and enabled_components
        else "Workflow — not read"
    )
    return {
        "headline": headline,
        "icon": str(runner["icon"]),
        "reason": str(runner["reason"]),
        "alert": bool(runner["alert"]),
        "artifact": str(runner["artifact"]),
        "detail": " · ".join(word for word in (str(runner["detail"]), detail_line) if word),
        "unused": unused_line,
        # The installation truth and the generation answer are two questions, and
        # this card is the one place that states both: a store whose enabled
        # dependencies are all verified but whose generation is grey has to say
        # which of the two facts the grey belongs to, in the blocker's own words.
        "gate": f"Generation: {gate_word}" + (f" — {gate_reason}" if gate_reason else ""),
        "gate_word": gate_word,
        "gate_reason": gate_reason,
        "runtime": runtime_line,
        "workflow": workflow_line,
        "bar": runner["bar"],
        "presses": presses,
    }


def _draw_engine_card(layout, context, view=None) -> dict:
    """One installation/aggregate box for the whole workflow: ONE card.

    Never a card per worker, profile, package or component-dependency:
    provisioning is one transaction and the desired plan is one question, so the
    card states both in the same place and a status change swaps text in place.
    Geometry is fixed — header, notice, detail, unused line, bar, one button row
    — and `_engine_view` decides what fills each slot. Weights keep their own
    component cards; nothing on this card touches a checkpoint download.

    Every label and notice line is drawn every frame, empty slot included, so the
    row that carries the notice exists whether or not a message fills it.
    """
    view = _engine_view(context) if view is None else view
    box = layout.box()
    header = box.row()
    header.label(text="Runtime/Engine")
    _row_label(header, str(view["headline"]), str(view["icon"]))
    reason_row = box.row()
    reason_row.alert = bool(view["alert"])
    if str(view["reason"]):
        reason_row.label(text=str(view["reason"]), icon="ERROR" if view["alert"] else "INFO")
    else:
        reason_row.label(text=NOTICE_SLOT)
    detail_row = box.row()
    if str(view["artifact"]):
        _row_label(detail_row, str(view["artifact"]), "INFO")
    else:
        detail_row.label(text=NOTICE_SLOT)
    extra_row = box.row()
    if str(view["detail"]):
        _row_label(extra_row, str(view["detail"]), "INFO")
    else:
        extra_row.label(text=NOTICE_SLOT)
    unused_row = box.row()
    if str(view["unused"]):
        _row_label(unused_row, str(view["unused"]), "INFO")
    else:
        unused_row.label(text=NOTICE_SLOT)
    # The bar is drawn every frame whatever the state, so the button row keeps its
    # place: an installed runner reads as a full bar, nothing downloaded as an
    # empty one. A row that appears only while bytes are in flight pushes the
    # buttons down and pulls them back on the next redraw, which is the reflow
    # this card must not have.
    box.progress(
        factor=float(view["bar"][0]) if view["bar"] is not None else 0.0,
        text=str(view["bar"][1]) if view["bar"] is not None else "",
    )
    actions = box.row(align=True)
    for name, text, icon, action, job_id in view["presses"]:
        operator = _row_operator(actions, name, text, icon)
        if action:
            operator.action = action
        if job_id:
            operator.job_id = job_id
    return view


class _SculptRPanel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "SculptR"


class _SculptRChildPanel(_SculptRPanel):
    bl_parent_id = "SCULPTR_PT_root"


class SCULPTR_PT_root(_SculptRPanel, bpy.types.Panel):
    bl_idname = "SCULPTR_PT_root"
    bl_label = "SculptR"

    def draw(self, context):
        layout = self.layout
        layout.prop(context.scene.sculptr, "active_tab", expand=True)
        # The notice row exists ONLY when it has something to say. An earlier
        # build drew the box on every frame and filled it with a blank slot, and
        # what the user saw was a black rectangle under the tab selector that
        # belonged to nothing: a container is only allowed when its contents
        # carry meaning, so a clean frame carries no container at all.
        message = _runtime_message()
        if message:
            error = layout.box()
            error.alert = bool(_RUNTIME_ERROR or _PRESENTATION_GAPS)
            # The icon keyword is present ONLY in the error state: 5.2 rejects an
            # empty string as an icon enum, which would raise inside draw().
            if _RUNTIME_ERROR or _PRESENTATION_GAPS:
                error.label(text=message, icon="ERROR")
            else:
                error.label(text=message)


def _job_int(job: Mapping[str, Any], key: str) -> int:
    """A worker counter as an int, or 0 when the engine never stated one."""
    value = (job or {}).get(key)
    return int(value) if isinstance(value, int) and not isinstance(value, bool) else 0


def _slot_state(settings, slot: str) -> str:
    """One input tile's word, from the path the user set and this build's eyes.

    `Original` is a valid file the run still has to prepare; `Prepared` is one
    this run already matted -- and only a worker that names the view may say so
    (see `_prepared_views`), never a count; `Ready` is a file this run can use
    as it stands, because background removal is off and no matte is owed;
    `Invalid` is a path that does not read, with the reason it failed.
    """
    path = str(getattr(settings, f"{slot}_image", "") or "")
    if not path:
        return INPUT_EMPTY
    valid, message = validate_image_path(path)
    if not valid:
        return f"{INPUT_INVALID} · {message}"
    if not bool(getattr(settings, "workflow_background", False)):
        return "Ready"
    return INPUT_ORIGINAL


def _slot_image(settings, slot: str) -> str:
    return str(getattr(settings, f"{slot}_image", "") or "")


def _preview_icon(settings, slot: str) -> int:
    """Blender's own preview id for this slot's source file, 0 when there is none.

    The cache is Blender's (`bpy.utils.previews`), opened lazily and closed at
    unregister; keys carry the slot and the path, so re-choosing the same file
    reuses one thumbnail and a changed file drops the stale key. Nothing here
    decodes or stores image bytes: Blender's preview pool owns the pixels, and
    `previews.remove(collection)` at unregister releases the whole pool.
    """
    global _PREVIEW_COLLECTION
    path = _slot_image(settings, slot)
    if not path:
        return 0
    if _PREVIEW_COLLECTION is None:
        try:
            from bpy.utils import previews as preview_utils

            _PREVIEW_COLLECTION = preview_utils.new()
        except Exception:  # noqa: BLE001
            # No preview pool (headless, or a build without it) is a draw without
            # an icon, never a failure: the tile still names the view.
            _PREVIEW_COLLECTION = None
            _PREVIEW_ICONS.clear()
            return 0
    key = f"sculptr/{slot}/{path}"
    stale = _PREVIEW_KEYS.get(slot)
    if stale and stale != key:
        # A new file for this slot: forget the old thumbnail so its pixels leave
        # the pool instead of stacking up behind every re-pick.
        _PREVIEW_KEYS.pop(stale, None)
        _PREVIEW_ICONS.pop(stale, None)
        try:
            del _PREVIEW_COLLECTION[stale]
        except Exception:  # noqa: BLE001
            pass
    icon = _PREVIEW_ICONS.get(key)
    if icon is None:
        try:
            thumb = _PREVIEW_COLLECTION.load(key, path, "IMAGE")
            icon = int(thumb.icon_id)
        except Exception:  # noqa: BLE001
            icon = 0
        _PREVIEW_ICONS[key] = icon
    _PREVIEW_KEYS[slot] = key
    return icon


def release_preview_cache() -> None:
    """Dispose of Blender's preview pool when the add-on goes away."""
    global _PREVIEW_COLLECTION
    collection = _PREVIEW_COLLECTION
    _PREVIEW_COLLECTION = None
    _PREVIEW_ICONS.clear()
    _PREVIEW_KEYS.clear()
    if collection is None:
        return
    try:
        from bpy.utils import previews as preview_utils

        # The documented 5.2 disposal; the collection's own `__del__` only warns,
        # so removing it is what actually frees the thumbnail atlas.
        preview_utils.remove(collection)
    except Exception:  # noqa: BLE001
        try:
            collection.clear()
        except Exception:  # noqa: BLE001
            pass


def _prepared_views(job: Mapping[str, Any]) -> frozenset[str]:
    """The views this run already matted, as the worker itself named them.

    The segmenter reports the view it finished by name (`views_prepared`, a
    comma list it writes beside its own count), so a per-slot `Prepared` has a
    source; a count alone never authorises the claim for a particular view.
    """
    stated = (job or {}).get("views_prepared")
    if not isinstance(stated, str) or not stated:
        return frozenset()
    return frozenset(name.strip().lower() for name in stated.split(",") if name.strip())


def _input_tile(container, settings, slot: str, job: Mapping[str, Any], scale: int) -> None:
    """One view: its thumbnail, its state, and only the controls that own it.

    The preview is Blender's own drawing primitive for a file -- `template_icon`
    with the pool id of this slot's source, scaled to the size the user set. A
    `label(icon_value=...)` is a 16-pixel glyph whatever box surrounds it, which
    is why the old tiles showed an unreadable mark in a large empty frame; the
    scaled template element is the element that actually carries the image.

    The box takes its height from the content inside it: the rows it holds plus
    the height the icon needs at this scale. Nothing here declares a fixed
    height and then draws rows that spill past it, so a tile can never overlap
    the tile or the control under it.
    """
    word = VIEW_WORD[slot]
    path = _slot_image(settings, slot)
    icon = _preview_icon(settings, slot) if path else 0
    tile = container.box()
    # T-074 P8: the tile reserves NOTHING. `ui_units_y` declared a fixed height and
    # the rows drawn inside it could spill past what was reserved, which is the
    # overlap the report describes; a box whose height is the content's own height
    # cannot spill, at any preview scale and any sidebar width.
    header = tile.row()
    header.label(text=word, icon="IMAGE_DATA")
    if icon:
        preview = tile.row()
        preview.template_icon(icon_value=icon, scale=scale)
    state = _slot_state(settings, slot)
    if state == INPUT_ORIGINAL and VIEW_NAME[slot] in _prepared_views(job):
        state = INPUT_PREPARED
    # The header already names the view, so the state row carries only the state:
    # the same words never sit twice in one tile, and an empty slot's state IS
    # the "no image yet" fact that used to cost a second label.
    tile.label(text=state)
    actions = tile.row(align=True)
    _row_operator(actions, "sculptr.choose_image", text="Replace" if path else "Choose", icon="IMAGE_DATA").slot = slot
    if path:
        _row_operator(actions, "sculptr.clear_image", text="Clear", icon="X").slot = slot


def _input_tiles(layout, settings, slots: tuple[str, ...], job: Mapping[str, Any]) -> None:
    """Draw the views this way of working reads, as tiles in a 2x2 grid or stacked.

    The grid is two tiles per row and needs the wider sidebar; the stack fits
    every width. Both are real containers in one row each, never one row scaled
    up and other rows drawn over it, and the user picks which arrangement the
    sidebar they have open can carry (`image_arrangement`).
    """
    scale = getattr(settings, "preview_scale", 4)
    try:
        scale = max(2, min(5, int(scale)))
    except (TypeError, ValueError):
        scale = 4
    if len(slots) > 2 and str(getattr(settings, "image_arrangement", "grid")) == "grid":
        for pair in (slots[:2], slots[2:]):
            line = layout.row()
            for slot in pair:
                _input_tile(line, settings, slot, job, scale)
        return
    for slot in slots:
        _input_tile(layout, settings, slot, job, scale)


def _input_run_line(layout, settings, job: Mapping[str, Any]) -> None:
    """What this run is doing with the images, from the worker's own counters.

    The line belongs to the run, not to a view: the counters say how many views
    have been matted, and only the named list (`views_prepared`) says which.
    """
    line = layout.row()
    phase = str(job.get("phase") or "")
    status = str(job.get("status") or "")
    if phase in {
        "preprocess",
        "preparing",
        "worker",
        "segment",
        "segmenting",
    } or stage_of(phase, status, "generate") == "clean":
        done, total = _job_int(job, "images_completed"), _job_int(job, "images_total")
        named = ", ".join(
            VIEW_WORD_BY_NAME[name] for name in sorted(_prepared_views(job)) if name in VIEW_WORD_BY_NAME
        )
        detail = f" · {done} of {total} images" if total else ""
        line.label(text=f"Removing Background{detail} · {named}" if named else f"Removing Background{detail}")
    elif _job_int(job, "images_removed") or _job_int(job, "images_preserved"):
        # T-074 P8: a finished run's tally belongs over the images it prepared.
        # With no input left in any slot the message would be history floating over
        # empty inputs, so the row stays silent until something is set again.
        if any(_slot_image(settings, slot) for slot in IMAGE_SLOTS):
            line.label(
                text=(
                    f"Images prepared · {_job_int(job, 'images_removed')} background removed, "
                    f"{_job_int(job, 'images_preserved')} already transparent"
                )
            )


def _geometry_mode_reason(settings, component_id: str, four_view: bool) -> str:
    """Why one geometry input mode cannot run in this store, "" when it can.

    Two facts decide it, both already authorities elsewhere: the component the
    mode belongs to has to be in the plan the user checked, and the catalog
    identity that mode generates with has to be ready per the bridge's readiness
    answer (verified artifacts plus a healthy worker environment). The panel adds
    no third rule, so the grey button and the card that owns the component cannot
    disagree about the same two facts.
    """
    if component_id not in _workflow_enabled(settings):
        label = "Four-View Geometry" if four_view else "Single-Image Geometry"
        return f"{label} is unchecked on the Models tab, so it is not in the plan"
    model_id = geometry_model_id(four_view)
    ready, why_not = _generation_prerequisite(model_id)
    if not ready:
        return why_not or f"Install {MODELS[model_id].name} to generate this way"
    return ""


def _generation_gate(settings) -> tuple[str, str]:
    """(word, why) for whether one more generation could start right now.

    The Generate tab's big button obeys exactly these facts, so the Models tab's
    aggregate card can state the same answer without a second opinion: the views
    the selected mode owes, the readiness of the geometry identity that mode
    generates with, the texture identity when the user asked for a textured mesh,
    and the operations the busy gate names. `Available` means every enabled
    dependency is ready and nothing holds the folder; a blocked answer names the
    blocker in the same words its own card uses, never a generic download.
    """
    mode = str(getattr(settings, "image_mode", "single") or "single")
    four_view = mode == "four"
    generation_job_id = str(getattr(settings, "generation_job_id", "") or "")
    current = find_job(_SNAPSHOT, generation_job_id)
    if normalize_status(current.get("status")) in ACTIVE_STATUSES:
        return "Running", "this generation is already in flight"
    mode_ok, mode_reason = _mode_input_reason(settings, four_view)
    if not mode_ok:
        return "Blocked by the inputs", mode_reason
    other_busy = _other_work_notice(_SNAPSHOT, generation_job_id)
    if other_busy:
        return "Blocked by an operation", other_busy[0]
    shape_ready, shape_reason = _generation_prerequisite(geometry_model_id(four_view))
    if not shape_ready:
        return (
            "Blocked by a component",
            shape_reason or f"Install {MODELS[geometry_model_id(four_view)].name} to generate this way",
        )
    if bool(getattr(settings, "use_texture", False)):
        texture_ready, texture_reason = _generation_prerequisite(
            _model_id_containing("Enhance Texture")
        )
        if not texture_ready:
            return (
                "Blocked by a component",
                texture_reason or "Install and check the required models",
            )
    return "Available", ""


def _mode_input_reason(settings, four_view: bool) -> tuple[bool, str]:
    """(usable, why_not) for the views the selected mode actually sends.

    The route the engine takes follows the views that carry files, so the mode
    the reader selected has to agree with the files that are set: Four Views owes
    all four, Single Image owes Front alone and refuses a run whose side files
    would silently take the other route. This is the gate's half of one decision
    the tiles, this helper and the engine all state the same way.
    """
    slots = ("main", "left", "right", "back") if four_view else ("main",)
    for slot in slots:
        path = _slot_image(settings, slot)
        if not path:
            return False, f"Choose a file for the {VIEW_WORD[slot]} view to generate"
        valid, message = validate_image_path(path)
        if not valid:
            return False, f"{VIEW_WORD[slot]} image: {message}"
    if not four_view:
        extra = [VIEW_WORD[slot] for slot in ("left", "right", "back") if _slot_image(settings, slot)]
        if extra:
            return (
                False,
                f"{' and '.join(extra)} files are set, which sends the Four-View route: "
                "press Four Views or Clear those views",
            )
    return True, ""


def _mode_notice(settings, mode: str, single_reason: str, four_reason: str) -> str:
    """The one fact the mode selector leaves open, in the reader's words.

    A selected mode that cannot run states its own blocker. A runnable mode
    states the file this mode never reads, because a view that is set and unread
    is the one silence that would otherwise leave the reader guessing which of
    two grey buttons their own files explain.
    """
    if mode == "four":
        return four_reason
    if single_reason:
        return single_reason
    filled = [VIEW_WORD[slot] for slot in ("left", "right", "back") if _slot_image(settings, slot)]
    if filled:
        return (
            f"{' and '.join(filled)} files are set, but Single Image reads the Front view "
            "only — press Four Views to send them"
        )
    if four_reason:
        return f"Four Views cannot run here: {four_reason}"
    return ""


class SCULPTR_PT_image(_SculptRChildPanel, bpy.types.Panel):
    bl_idname = "SCULPTR_PT_image"
    bl_label = "Image"
    bl_order = 0

    @classmethod
    def poll(cls, context):
        return context.scene.sculptr.active_tab == "GENERATE"

    def draw(self, context):
        layout = self.layout
        settings = context.scene.sculptr
        job = find_job(_SNAPSHOT, settings.generation_job_id)
        # The mode comes first and states itself: which views this generation
        # reads is one explicit decision, not something the panel infers from
        # whichever files happen to be filled. A mode this store cannot run is
        # grey here and says exactly why, so a reader never hunts an unexplained
        # grey button further down the tab.
        mode = str(getattr(settings, "image_mode", "single") or "single")
        four_view = mode == "four"
        single_reason = _geometry_mode_reason(settings, "shape_single", False)
        four_reason = _geometry_mode_reason(settings, "shape_mv", True)
        selector = layout.row(align=True)
        single_column = selector.column()
        single_column.enabled = not single_reason
        picker = single_column.operator("sculptr.select_image_mode", text="Single Image", icon="IMAGE_DATA")
        picker.mode = "single"
        four_column = selector.column()
        four_column.enabled = not four_reason
        picker = four_column.operator("sculptr.select_image_mode", text="Four Views", icon="FILE_FOLDER")
        picker.mode = "four"
        # One row, always drawn, carries the one thing the selector leaves open:
        # why the mode the reader picked cannot run, or what the other mode would
        # read that this one does not. An empty slot says nothing was withheld.
        notice = _mode_notice(settings, mode, single_reason, four_reason)
        notice_row = layout.row()
        # The alert fires only for the mode the reader actually selected: the
        # other mode being grey is information, not a fault in this run.
        notice_row.alert = bool(four_reason if four_view else single_reason)
        notice_row.label(text=notice or NOTICE_SLOT, icon="INFO")
        # The mode row says HOW the tiles are arranged; the names belong to the
        # tiles alone, so no view is named twice in the same panel.
        layout.label(text=("Four-view inputs" if four_view else "Single-image input"))
        slots = tuple(slot for slot, _view, _word in IMAGE_VIEWS)
        if not four_view:
            slots = ("main",)
        _input_tiles(layout, settings, slots, job)
        _input_run_line(layout, settings, job)

        # A drop is a viewport gesture: 5.2 reports only the area the drop came
        # from, so no tile can be the target and no handler may guess one. The
        # destination is stated here, in words, and the buttons below state it.
        selected = VIEW_WORD[settings.last_image_slot if settings.last_image_slot in IMAGE_SLOTS else "main"]
        if not four_view:
            # T-074 P8: Single Image reads the Front view alone, so the Left, Right
            # and Back destination controls are hidden entirely rather than drawn
            # grey beside a slot the run never reads. The destination line stays:
            # it states the one destination this mode has, and a drop still lands
            # on it (the drop handler clamps to Front in this mode).
            selected = VIEW_WORD["main"]
        layout.label(text=f"Selected destination: {selected}", icon="IMPORT")
        if four_view:
            chooser = layout.row(align=True)
            for slot, _view, word in IMAGE_VIEWS:
                _row_operator(chooser, "sculptr.set_drop_view", text=word).slot = slot
        # The two explanatory sentences live in the button tooltips, not as
        # standalone rows: the reader already sees the four buttons and the
        # destination line; the paragraphs add nothing the tooltip cannot say.


class SCULPTR_PT_resources(_SculptRChildPanel, bpy.types.Panel):
    bl_idname = "SCULPTR_PT_resources"
    bl_label = "Resources"
    bl_order = 1

    @classmethod
    def poll(cls, context):
        return context.scene.sculptr.active_tab == "GENERATE"

    def draw(self, context):
        layout = self.layout
        for resource, label in (("vram", "VRAM"), ("ram", "RAM"), ("cpu", "CPU"), ("gpu", "GPU")):
            factor, details = resource_metric(_SNAPSHOT, resource)
            row = layout.row(align=True)
            label_column = row.column()
            label_column.ui_units_x = 4
            label_column.label(text=label)
            bar = row.column()
            bar.progress(factor=factor, text="")
            detail_column = row.column()
            detail_column.ui_units_x = 7
            detail_column.label(text=details)
        layout.separator()
        layout.operator("sculptr.clear_cache", icon="TRASH")
        _draw_job_card(layout, context.scene.sculptr.utility_job_id, "Cache")


def _other_work_notice(snapshot: Mapping[str, Any], own_job_id: str) -> tuple[str, ...]:
    """Live work that is not this generation, named precisely (the busy gate).

    One authority decides what holds the store -- the bridge's own answer to
    "what still owns these bytes" (`blocking_work`), the same list `Change
    Folder`, `Download Missing` and the component cards read. The panel used to
    scan every job row it could find, and the archive holds `paused` and
    `retrying` rows of transfers whose identity this build's pins already
    replaced and of sessions whose engine is gone: sixteen of those rows sat in
    the live store while nothing was running, so the Generate button read
    blocked by "Runner install (+15 more)" and the engine's own answer was empty.
    A gate built from the archive is a shrug; a gate built from the bridge's
    answer names the operation that actually holds the folder, or says none.
    """
    authority = read_field(snapshot or {}, "blocking_work", None)
    if isinstance(authority, list):
        entries = [
            entry
            for entry in authority
            if not own_job_id or str(entry.get("job_id") or "") != own_job_id
        ]
    else:
        # A reading that answers with no gate list at all (an older bridge, a
        # fixture that hands the raw journals): fall back to the same reading the
        # helper's busy question uses, including its identity rule, so the button
        # and the sentence beside it stay one answer there too.
        entries = [
            {
                "kind": "job",
                "action": str(job.get("action") or ""),
                "model_id": str(job.get("model_id") or ""),
                "state": normalize_status(job.get("status")),
                "job_id": str(job.get("job_id") or ""),
                "message": str(job.get("message") or ""),
            }
            for job in iter_jobs(snapshot or {})
            if normalize_status(job.get("status")) in IN_PROGRESS_STATUSES
            and not (own_job_id and str(job.get("job_id") or "") == own_job_id)
        ] + [
            {
                "kind": "transfer",
                "action": "download_model",
                "model_id": str(record.get("model_id") or ""),
                "state": normalize_status(record.get("state") or record.get("status") or ""),
                "transfer_id": str(record.get("transfer_id") or ""),
            }
            for record in iter_transfers(snapshot or {})
            if transfer_busy(record)
        ]
    if not entries:
        return ()
    # The way out follows the operation, and its share of the row is reserved
    # BEFORE the names are fitted: the names plus their own way out always land
    # inside one line, so nothing the reader needs gets elided in the middle.
    supports_controls = any(
        str(entry.get("kind") or "") == "transfer" for entry in entries
    )
    suffix = FOLDER_GATE_SUFFIX if supports_controls else FOLDER_GATE_WAIT_SUFFIX
    names = blocking_label(
        {"blocking_work": entries},
        limit=max(12, FOLDER_HINT_MAX_CHARS - len(suffix)),
    )
    return (f"{names}{suffix}",)


class SCULPTR_PT_settings(_SculptRChildPanel, bpy.types.Panel):
    bl_idname = "SCULPTR_PT_settings"
    bl_label = "Settings"
    bl_order = 2

    @classmethod
    def poll(cls, context):
        return context.scene.sculptr.active_tab == "GENERATE"

    def draw(self, context):
        layout = self.layout
        settings = context.scene.sculptr
        layout.label(text="Quality")
        layout.prop(settings, "quality", expand=True)

        # T-074 correction: mesh size is a VERTEX target, not a face budget. The
        # pinned backends sample marching cubes at a fixed octree resolution and
        # consume no face count at all, so the old "Target Faces" row promised a
        # topology the engine never honoured. This control names the vertex count
        # the engine decimates the sampled mesh toward (pymeshlab quadric edge
        # collapse, within tolerance where exact topology is impossible); 0 keeps
        # the mesh exactly as sampled. The job then reports the vertex and face
        # counts it actually reached. The legacy faces value still rides the
        # payload as the recorded budget and stays out of this row.
        _draw_generation_settings(layout, settings, context)
        layout.prop(settings, "seed", slider=True)

        mode = str(getattr(settings, "image_mode", "single") or "single")
        four_view = mode == "four"
        current_job = find_job(_SNAPSHOT, settings.generation_job_id)
        running = normalize_status(current_job.get("status")) in ACTIVE_STATUSES
        other_busy = _other_work_notice(_SNAPSHOT, settings.generation_job_id)
        # The route is the mode the reader selected, not whichever files happen
        # to carry paths: the tiles, this gate and the engine's own component all
        # answer to that one selector now, so a card and a grey button cannot
        # disagree about which views this generation sends.
        mode_ok, mode_reason = _mode_input_reason(settings, four_view)
        geometry_id = geometry_model_id(four_view)
        shape_ready, shape_reason = _generation_prerequisite(geometry_id)
        texture_ready, texture_reason = (
            _generation_prerequisite(_model_id_containing("Enhance Texture"))
            if settings.use_texture
            else (True, "")
        )
        action = layout.column()
        action.scale_y = 1.4
        if running:
            # Generate and Cancel share this slot: the click that follows a
            # generation stops the job that is running, in the same place, at the
            # same size, so the reader never hunts for a stop control that moved.
            action.enabled = bool(settings.generation_job_id)
            cancel = action.operator("sculptr.cancel_job", text="Cancel", icon="CANCEL")
            cancel.job_id = settings.generation_job_id
        else:
            action.enabled = mode_ok and shape_ready and texture_ready and not other_busy
            action.operator("sculptr.generate", icon="OUTLINER_OB_MESH")
        layout.label(text=f"Geometry model: {MODELS[geometry_id].name}", icon="INFO")
        if not mode_ok:
            # The selected mode's own views are the most specific reason there is:
            # a missing file or a mode that disagrees with the files set is the
            # reader's next action, before any blame about another operation.
            layout.label(text=mode_reason or "Choose a file for the selected views", icon="INFO")
        elif other_busy and not running:
            # The gate names the operation that still holds the store, so the
            # grey button has a blame the reader can act on rather than a shrug.
            layout.label(text=other_busy[0], icon="INFO")
        elif not shape_ready:
            # The reason names the component that blocks, so a reader can fix the
            # right thing: a pinned artifact missing from the store, an artifact
            # whose length disagrees with its install, or an unhealthy worker.
            layout.label(
                text=shape_reason or f"Install {MODELS[geometry_id].name} to generate this way",
                icon="INFO",
            )
        elif not texture_ready:
            layout.label(text=texture_reason or "Install and check the required models", icon="INFO")
        _draw_job_card(
            layout,
            settings.generation_job_id,
            "Generation",
            import_state={"status": settings.import_state, "detail": getattr(settings, "import_detail", "")},
        )


class SCULPTR_PT_progress(_SculptRChildPanel, bpy.types.Panel):
    bl_idname = "SCULPTR_PT_progress"
    bl_label = "Progress"
    bl_order = 4

    @classmethod
    def poll(cls, context):
        return context.scene.sculptr.active_tab == "GENERATE"

    def draw(self, context):
        layout = self.layout
        settings = context.scene.sculptr
        job = find_job(_SNAPSHOT, settings.generation_job_id)
        rows = stage_view(
            job,
            enhance_job=find_job(_SNAPSHOT, settings.enhance_job_id) or None,
            import_state={
                "status": settings.import_state,
                "result": settings.result_glb,
                "detail": getattr(settings, "import_detail", ""),
            },
        )
        # Five rows, always all present: one card whose last message stays on
        # screen cannot answer five questions, and this panel does not wait for a
        # stage to start to show that it exists. Each row answers for the JOB the
        # scene points at -- its stages come from the job's own record, so the
        # checkboxes below (what the user wants NEXT) cannot move a stage that
        # already ran or was skipped, and a row an older build wrote that names no
        # stages says `Unknown` rather than borrowing this panel's answer. The
        # three columns are the row's own answer: which stage and which runtime it
        # runs on, the state over the bar, and what that state means -- a bare
        # `Waiting`, `Skipped` or `Failed` would answer none of those, and nothing
        # here fills a bar from wall-clock time.
        for row in rows:
            line = layout.row(align=True)
            stage_column = line.column()
            stage_column.ui_units_x = 15
            stage_column.alert = row["state"] in {"failed", "cancelled"}
            stage_column.label(
                text=f"{row['title']} — {row['backend']}",
                icon=stage_icon(row["state"]),
            )
            bar = line.column()
            factor = row["factor"]
            # The bar carries the state word whatever its fill: a stage with no
            # real counter keeps the bar empty and says so through its elapsed
            # activity, because a percentage invented from wall-clock time is
            # exactly what this row must never show.
            bar.progress(factor=factor if factor is not None else 0.0, text=row["status"])
            meaning = line.column()
            meaning.ui_units_x = 26
            # A historical row that cannot establish whether the stage ran keeps its
            # Unknown answer first and shows the current capability gap only as the
            # secondary note beside it, so a reader never reads a capability gap as
            # proof that the stage did not run.
            secondary = row.get("detail_secondary") or ""
            meaning.label(
                text=(f"{row['detail']} · {secondary}" if secondary else row["detail"]) or NOTICE_SLOT,
                icon="INFO",
            )


class SCULPTR_PT_results(_SculptRChildPanel, bpy.types.Panel):
    bl_idname = "SCULPTR_PT_results"
    bl_label = "Results"
    bl_order = 5

    @classmethod
    def poll(cls, context):
        return context.scene.sculptr.active_tab == "GENERATE"

    def draw(self, context):
        # Read-only until the user presses Import: this panel's whole job is to
        # say what exists on disk and who owns it, because the import timer may
        # not receive a result that belongs to another project.
        from .operators import recoverable_results

        layout = self.layout
        jobs = (_SNAPSHOT or {}).get("jobs") or {}
        entries = recoverable_results(jobs) if isinstance(jobs, Mapping) else ()
        if not entries:
            layout.label(text="No generated result is on disk", icon="INFO")
            return
        header = layout.row()
        header.label(text=f"Results on disk: {len(entries)}", icon="FILE_FOLDER")
        for entry in entries[:3]:
            box = layout.box()
            words = f"{entry['job_id'][:8]} — {entry['belongs']}"
            if entry["imported"]:
                box.label(text=f"{words} · already received", icon="CHECKMARK")
                continue
            if entry["belongs"] == "this project":
                box.label(text=f"{words} · waiting for import", icon="IMPORT")
            elif entry["belongs"] == "same file, confirm":
                # Same saved file and scene, a runtime this module has not
                # minted: nothing may act automatically, so the row says what
                # pressing Import would do.
                box.label(text=f"{words} · same file, a new window · confirm to place it", icon="INFO")
            else:
                box.label(text=f"{words} · open that project to place it", icon="INFO")
            line = box.row()
            action = line.operator("sculptr.import_result", text="Import Result", icon="IMPORT")
            action.filepath = entry["path"]
            action.job_id = entry["job_id"]
            line.operator("sculptr.save_glb", text="Save GLB", icon="FILE_FOLDER")


class SCULPTR_PT_enhance(_SculptRChildPanel, bpy.types.Panel):
    bl_idname = "SCULPTR_PT_enhance"
    bl_label = "Enhance"
    bl_order = 3

    @classmethod
    def poll(cls, context):
        return context.scene.sculptr.active_tab == "GENERATE"

    def draw(self, context):
        layout = self.layout
        settings = context.scene.sculptr
        active_mesh = bool(context.active_object and context.active_object.type == "MESH")
        valid_main = validate_image_path(settings.main_image)[0]
        job = find_job(_SNAPSHOT, settings.enhance_job_id)
        running = normalize_status(job.get("status")) in ACTIVE_STATUSES
        texture_ready, texture_reason = _generation_prerequisite(
            _model_id_containing("Enhance Texture")
        )
        detail_ready, detail_reason = _generation_prerequisite(_model_id_containing("Hi3D"))

        actions = layout.row(align=True)
        repaint_column = actions.column()
        repaint_column.enabled = active_mesh and valid_main and texture_ready and not running
        repaint = repaint_column.operator("sculptr.enhance", text="Repaint Texture", icon="TEXTURE")
        repaint.action = "repaint_texture"
        detail_column = actions.column()
        detail_column.enabled = active_mesh and valid_main and detail_ready and not running
        detail = detail_column.operator("sculptr.enhance", text="Enhance Detail", icon="MOD_REMESH")
        detail.action = "enhance_detail"
        undo = layout.row()
        undo.enabled = active_mesh and not running
        undo.operator("sculptr.undo", icon="LOOP_BACK")

        if not active_mesh:
            layout.label(text="Select a mesh to enhance", icon="INFO")
        elif not valid_main:
            layout.label(text="Choose a valid main image to enhance", icon="INFO")
        elif not texture_ready or not detail_ready:
            layout.label(
                text=texture_reason
                or detail_reason
                or "Install required enhancement models",
                icon="INFO",
            )
        _draw_job_card(layout, settings.enhance_job_id, "Enhancement")


class SCULPTR_PT_folder(_SculptRChildPanel, bpy.types.Panel):
    bl_idname = "SCULPTR_PT_folder"
    bl_label = "Folder"
    bl_order = 0

    @classmethod
    def poll(cls, context):
        return context.scene.sculptr.active_tab == "MODELS"

    def draw(self, context):
        layout = self.layout
        preferences = get_preferences(context)
        path = get_models_directory(context)
        path_row = layout.row()
        path_row.enabled = False
        path_row.prop(preferences, "models_directory", text="", icon="FILE_FOLDER")
        # Two sentences, one per fact. SculptR's own bytes and the volume's capacity
        # are different questions, and the old single line read the tree size of a
        # user-configured folder as if it were the disk's usage.
        layout.label(text=storage_label(_SNAPSHOT))
        _draw_engine_status(layout)
        _draw_storage_cleanup(layout)

        buttons = layout.row(align=True)
        busy = has_active_jobs(_SNAPSHOT)
        change = buttons.column()
        change.enabled = not busy
        change.operator("sculptr.change_models_folder", text="Change Folder", icon="FILE_FOLDER")
        open_folder = buttons.column()
        open_folder.enabled = path.is_dir()
        open_folder.operator("sculptr.open_models_folder", text="Open in Explorer", icon="DISCLOSURE_TRI_RIGHT")
        hint = layout.row()
        # Drawn every frame, sentence or empty slot: a row that only appears while
        # a job runs is a new vertical block on a state transition, and it pushes
        # everything under it down. The reason the change button is grey belongs in
        # a slot that exists whatever the snapshot says.
        hint.alert = busy
        hint.label(
            text=(folder_hint(_SNAPSHOT) if busy else NOTICE_SLOT),
            icon="INFO",
        )


class SCULPTR_PT_license(_SculptRChildPanel, bpy.types.Panel):
    bl_idname = "SCULPTR_PT_license"
    bl_label = "License"
    bl_order = 2

    @classmethod
    def poll(cls, context):
        return context.scene.sculptr.active_tab == "MODELS"

    def draw(self, context):
        layout = self.layout
        # Passive attribution: the notice states whose artifacts these models
        # are. Nothing here gates, blocks, or waits for a statement, and no card
        # reads these rows -- install, repair, recover, and download actions all
        # work the same whether or not anyone has read them.
        layout.label(text="Hunyuan model license notice", icon="INFO")
        layout.label(text="This extension is only a hub for you to download and launch the models.")
        layout.label(text="License for their use can only be granted by Tencent")
        layout.label(text=f"Hunyuan 3D 2.1: {HUNYUAN_LICENSE_URL}")
        layout.label(text=f"Hunyuan 3D 2.0: {HUNYUAN_V2_LICENSE_URL}")


def _draw_readiness_summary(layout, view) -> None:
    """The four answers a reader needs before pressing Generate, in one place.

    Installation truth, the workflow the user selected, runtime health, and
    whether a generation may start now are four different questions, and a page
    that blends them into one sentence is how an installed-and-verified store ends
    up reading as a blocked generation. Each row carries one question's answer, in
    the words the card above it already uses, so the summary cannot disagree with
    the card -- it re-reads the same view, never a second opinion.
    """
    first = layout.row()
    _row_label(first, f"Store — {str(view['headline'])}", str(view["icon"]))
    second = layout.row()
    second.label(
        text=f"{str(view['workflow'])} · {str(view['runtime'])}",
        icon="INFO",
    )
    third = layout.row()
    # `gate` already carries the blocker's own words when there is one, so the
    # summary quotes it whole rather than restating the reason twice.
    third.label(text=str(view["gate"]), icon="INFO")


# The Tasks section draws this many of the queue's live operations as its own
# rows. The slots are fixed whatever the store says, so an operation arriving or
# finishing swaps words in place instead of pushing every card under it down --
# the frame may not grow on a state transition, and the header's counts stay
# exact, so a reader can never mistake this for a summary that hides a queue.
# Anything beyond the slots is named by the header's count and reachable through
# Diagnostics, which opens the same rows the engine wrote.
TASK_SLOTS = 3


_SESSION_STARTED = time.time()
_PREVIOUS_SESSION_ROWS = 8


def _task_history(snapshot: Mapping[str, Any]) -> tuple[dict[str, Any], ...]:
    """The operations that already ended, newest first, counted not resurrected.

    A terminal row is history: it never appears as live work, and it keeps its
    outcome and its moment so a reader can tell the last check's verdict without
    opening a log. Only the snapshot's own rows are read here, which is the same
    authority every other part of the tab consumes.
    """
    rows = []
    for job in iter_jobs(snapshot or {}):
        state = normalize_status(job.get("status"))
        if state in TERMINAL_STATUSES and job_moment(job) >= _SESSION_STARTED:
            rows.append((state, job))
    rows.sort(key=lambda pair: job_moment(pair[1]), reverse=True)
    return tuple({"state": state, "job": job} for state, job in rows)


def _archived_history(snapshot: Mapping[str, Any]) -> tuple[dict[str, Any], ...]:
    """Terminal operations that ended before this Blender session opened.

    The durable archive stays intact for diagnostics; the panel simply stops
    presenting it as this session's news. The split reads each job's own last
    moment against the moment this module loaded: a job that ended during an
    earlier session is archive, one that ended now is session news.
    """
    rows = []
    for job in iter_jobs(snapshot or {}):
        state = normalize_status(job.get("status"))
        if state in TERMINAL_STATUSES and job_moment(job) < _SESSION_STARTED:
            rows.append((state, job))
    rows.sort(key=lambda pair: job_moment(pair[1]), reverse=True)
    return tuple({"state": state, "job": job} for state, job in rows)


def _history_line(snapshot: Mapping[str, Any]) -> str:
    """One collapsed row for the operations that finished, in their own words."""
    history = _task_history(snapshot)
    if not history:
        return "History (this session) — nothing yet"
    failed = sum(1 for entry in history if entry["state"] in {"failed", "interrupted"})
    cancelled = sum(1 for entry in history if entry["state"] in {"cancelled", "paused"})
    finished = len(history) - failed - cancelled
    counts = []
    if finished:
        counts.append(f"{finished} finished")
    if failed:
        counts.append(f"{failed} failed")
    if cancelled:
        counts.append(f"{cancelled} cancelled")
    head = history[0]
    words = task_words(str(head["job"].get("action") or ""), str(head["job"].get("model_id") or ""))
    moment = _clock_label(head["job"].get("updated_at"))
    tail = f" · last {words} {status_label(head['state'])} at {moment}" if moment else ""
    return card_line(f"History — {' · '.join(counts)}{tail}", limit=TASK_LINE_MAX_CHARS)


def _task_headline(snapshot: Mapping[str, Any], rows: tuple[dict[str, Any], ...]) -> str:
    """The queue's own summary: what is running, queued or already failed."""
    running = sum(
        1
        for row in rows
        if row["state"] in IN_PROGRESS_STATUSES and row["state"] not in {"queued", "waiting"}
    )
    queued = sum(1 for row in rows if row["state"] in {"queued", "waiting"})
    paused = sum(1 for row in rows if row["state"] not in IN_PROGRESS_STATUSES)
    counts = []
    if running:
        counts.append(f"{running} running")
    if queued:
        counts.append(f"{queued} queued")
    if paused:
        counts.append(f"{paused} paused")
    if counts:
        header = f"Tasks — {', '.join(counts)}"
        shown = f" · {len(rows)} shown" if len(rows) > TASK_SLOTS else ""
        lock = read_field(snapshot or {}, "install_lock", {}) or {}
        waiting = any(row["state"] in {"queued", "waiting"} for row in rows)
        # The invariant in its own words: if anything says it waits for the
        # install lock, the holder is named here -- process, the moment it took
        # the lock, and the job the lock file records -- so the reader can find
        # who owns it instead of chasing a sentence that blames nothing.
        if waiting and lock.get("state") == "held":
            header += (
                f" · install lock held by process {lock.get('holder_pid')}"
                f" since {_clock_label(lock.get('acquired_at')) or 'an unknown moment'}"
                f" (job {lock.get('job_id') or 'unnamed'})"
            )
        elif waiting and lock.get("state") == "stale":
            # Stale-lock recovery, stated not hidden: the lock names no live
            # process, so the next sweep can take it over -- the rule that never
            # deletes a lock on age alone still lives in the engine. A recycled
            # pid is named as such: a process with that number is alive, but it
            # began after the lock was written, so it is not the holder.
            left = lock.get("holder_pid") or "an unknown process"
            if lock.get("holder_identity") == "reused":
                header += f" · install lock left by an ended process (pid {left} recycled)"
            else:
                header += f" · install lock names no live process (left by {left})"
        return card_line(header + shown, limit=TASK_LINE_MAX_CHARS)
    # Nothing live: an empty queue, stated as such. Archive outcomes are
    # history's business below, never this session's failures -- a fresh Blender
    # after a bad session must not open on "49 failed".
    return "Tasks — no active tasks"


def _draw_task_queue(layout) -> None:
    """The task queue above the cards: what is running, waiting, and why."""
    rows = _task_rows(_SNAPSHOT)
    header = layout.row()
    header.label(text=_task_headline(_SNAPSHOT, rows), icon="INFO")
    for slot in range(min(len(rows), TASK_SLOTS)):
        # An unaligned row: the columns beside each other are the operation and
        # its controls, and a `row(align=True)` here would join this slot's cells
        # into the action row the card geometry count already owns.
        row = layout.row()
        named = row.column()
        named.ui_units_x = 34
        controls = row.column()
        entry = rows[slot]
        words = entry["line"]
        # The cancel answer comes first, before the moment: a row's width is
        # bounded, and the fact that decides whether a control exists is the one
        # that must never be elided.
        if entry["cancel_effect"] == "deferred":
            words = f"{words} · Cancel acts {entry['cancel_reason']}"
        if entry["cancel_effect"] == "unavailable" and entry["cancel_reason"]:
            words = f"{words} · no Cancel: {entry['cancel_reason']}"
        if entry["activity"]:
            words = f"{words} · last {entry['activity']}"
        _row_label(named, card_line(words, limit=TASK_LINE_MAX_CHARS), status_icon(entry["state"]))
        if entry["job_id"]:
            controls.operator("sculptr.open_diagnostics", text="Details", icon="INFO")
            if entry["cancel_effect"] in {"now", "deferred"}:
                cancel = controls.operator("sculptr.cancel_job", text="Cancel", icon="CANCEL")
                cancel.job_id = entry["job_id"]
    history = layout.row()
    history.label(text=_history_line(_SNAPSHOT), icon="INFO")
    _draw_previous_sessions(layout)


def _draw_previous_sessions(layout) -> None:
    """Archived earlier-session operations, collapsed unless asked for.

    The archive is kept whole for diagnostics; this section is its only place
    in the Tasks panel, and an empty archive draws nothing at all rather than
    a container that says nothing (the same rule the Root notice obeys).
    """
    older = _archived_history(_SNAPSHOT)
    if not older:
        return
    settings = None
    try:
        settings = getattr(bpy.context.scene, "sculptr", None)
    except Exception:
        settings = None
    if settings is None:
        layout.label(
            text=card_line(
                f"Previous Sessions — {len(older)} archived operations; open the "
                "job archive to inspect them",
                limit=TASK_LINE_MAX_CHARS,
            ),
            icon="INFO",
        )
        return
    box = layout.box()
    box.prop(settings, "show_previous_sessions", text=f"Previous Sessions — {len(older)} archived", toggle=True)
    if not settings.show_previous_sessions:
        return
    for entry in older[:_PREVIOUS_SESSION_ROWS]:
        words = task_words(
            str(entry["job"].get("action") or ""), str(entry["job"].get("model_id") or "")
        )
        moment = _clock_label(entry["job"].get("updated_at"))
        tail = f" at {moment}" if moment else ""
        box.label(
            text=card_line(
                f"{status_label(entry['state'])} · {words}{tail}",
                limit=TASK_LINE_MAX_CHARS,
            ),
            icon=status_icon(entry["state"]),
        )
    rest = len(older) - _PREVIOUS_SESSION_ROWS
    if rest > 0:
        box.label(text=card_line(f"… and {rest} more in the job archive"))


def _task_rows(snapshot: Mapping[str, Any]) -> tuple[dict[str, Any], ...]:
    """The task queue the engine itself names, in the reader's words, in queue order.

    `blocking_work` is the single authority for what still owns the models folder
    -- the same list the Folder gate, `Change Folder`, the component cards and the
    Generate gate read -- so this reading cannot invent work the engine never
    started, an archived row of a transfer whose identity this build's pins
    replaced never reanimates here, and its order is the queue's own: progress-
    making operations first, queued requests after them in the order the engine
    submitted them. A row whose engine died is absent, which is the honest answer
    for a dead worker: nothing is running, and this section says so rather than
    holding a gate forever.
    """
    entries = read_field(snapshot or {}, "blocking_work", ()) or ()
    named: dict[str, Mapping[str, Any]] = {}
    for entry in entries:
        if isinstance(entry, Mapping) and str(entry.get("job_id") or ""):
            named[str(entry.get("job_id"))] = entry
    lock = read_field(snapshot or {}, "install_lock", {}) or {}
    rows = []
    for entry in entries:
        if not isinstance(entry, Mapping):
            continue
        action = str(entry.get("action") or "")
        model_id = str(entry.get("model_id") or "")
        state = normalize_status(str(entry.get("state") or ""))
        job_id = str(entry.get("job_id") or "")
        transfer_id = str(entry.get("transfer_id") or "")
        head = task_words(action, model_id) or "Operation"
        parts = [status_label(state)]
        position = int(entry.get("queue_position") or 0)
        if position and len(entries) > 1:
            # The position first: a row's width is bounded and the wait clause is
            # the last thing printed, so it is never the part that gets elided.
            parts.append(f"#{position}")
        progress = _operation_progress(snapshot, job_id, transfer_id)
        if progress:
            parts.append(progress)
        elif state not in {"queued", "waiting"}:
            phase = str(entry.get("phase") or "")
            if phase:
                parts.append(phase)
        waiting_for = str(entry.get("waiting_for") or "")
        if waiting_for and state in {"queued", "waiting"}:
            wanted = named.get(waiting_for)
            if wanted:
                parts.append(
                    f"waiting for {operation_words(str(wanted.get('action') or ''), str(wanted.get('model_id') or ''))}"
                )
            elif job_id and waiting_for == str(lock.get("job_id") or "") and lock.get("state") == "held":
                parts.append(
                    f"waiting for the install lock held by process {lock.get('holder_pid')}"
                    f" since {_clock_label(lock.get('acquired_at')) or 'an unknown moment'}"
                )
            else:
                # The invariant holds even here: the blocker keeps its id when this
                # view cannot show it, so the reader can look that job up rather
                # than be told "Waiting" with nothing to act on.
                parts.append(f"waiting for job {waiting_for} (not in this queue)")
        elif entry.get("waiting_for_lock") and lock.get("state") == "held":
            parts.append(
                f"waiting for the install lock held by process {lock.get('holder_pid')}"
                f" since {_clock_label(lock.get('acquired_at')) or 'an unknown moment'}"
            )
        rows.append(
            {
                "line": f"{head} — {' · '.join(parts)}",
                "state": state,
                "job_id": job_id,
                "transfer_id": transfer_id,
                "model_id": model_id,
                "activity": _clock_label(entry.get("updated_at")),
                "cancel_effect": str(entry.get("cancel_effect") or ("" if job_id else "unavailable")),
                "cancel_reason": str(entry.get("cancel_reason") or ""),
            }
        )
    return tuple(rows)


def _operation_progress(snapshot: Mapping[str, Any], job_id: str, transfer_id: str) -> str:
    """An operation's own counters, in the one shape both of them answer."""
    if job_id:
        job = find_job(snapshot, job_id)
        done, total = _job_int(job, "files_done"), _job_int(job, "files_total")
        if not total:
            done, total = _job_int(job, "images_completed"), _job_int(job, "images_total")
        if total:
            return f"{done} of {total} done"
        # Byte-measured work (full artifact verification, hashing checkpoints)
        # states its own progress: verified bytes over total bytes, from the job
        # record the engine writes, never a fraction this row invents.
        done, total = _job_int(job, "bytes_done"), _job_int(job, "bytes_total")
        if total:
            return f"{format_bytes(done)} of {format_bytes(total)} bytes"
    if transfer_id:
        for record in iter_transfers(snapshot or {}):
            if str(record.get("transfer_id") or "") != transfer_id:
                continue
            done = int(record.get("completed_bytes") or 0)
            total = int(record.get("total_bytes") or 0)
            if total:
                return f"{format_bytes(done)} of {format_bytes(total)} bytes"
    return ""


class SCULPTR_PT_models(_SculptRChildPanel, bpy.types.Panel):
    bl_idname = "SCULPTR_PT_models"
    bl_label = "Models"
    bl_order = 1

    @classmethod
    def poll(cls, context):
        return context.scene.sculptr.active_tab == "MODELS"

    def draw(self, context):
        layout = self.layout
        # Four workflow STAGES rather than five component cards (T-074 P7): the
        # question the reader has is grouped by what they want to happen --
        # background gone, mesh, detail, paint -- and a model card answers it only
        # after the reader works out which catalog identity implements it. Each
        # stage card carries its global checkbox, its readiness answer, its model
        # selector for the alternatives this build supports, and its component
        # bodies; the dependency and file list opens only when asked. The four
        # concepts (enabled, installed, verified, ready) stay four separate words,
        # and toggling a checkbox changes only the desired plan -- the
        # download/delete decisions live in these buttons, which the user presses.
        # The task queue sits ABOVE the cards: what the extension is doing now,
        # what is queued behind it, what each request waits for and how to stop it
        # is the question a reader asks before acting on any card, and the answer
        # comes from the engine's own operation registry -- the same `blocking_work`
        # the cards, the Folder gate and the Generate gate consume, never a second
        # queue that could disagree with them.
        _draw_task_queue(layout)
        for stage in STAGES:
            _draw_stage_card(layout, context, stage)
        # The engine view is read once and drawn by the card and the summary
        # below: both answer from the same reading, so the summary cannot
        # disagree with the card about the same store.
        engine_view = _engine_view(context)
        _draw_engine_card(layout, context, engine_view)
        _draw_readiness_summary(layout, engine_view)


CLASSES = (
    SCULPTR_PT_root,
    SCULPTR_PT_image,
    SCULPTR_PT_resources,
    SCULPTR_PT_settings,
    SCULPTR_PT_progress,
    SCULPTR_PT_results,
    SCULPTR_PT_enhance,
    SCULPTR_PT_folder,
    SCULPTR_PT_license,
    SCULPTR_PT_models,
)
