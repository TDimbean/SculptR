from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any, Iterable, Mapping

from .transfers import (
    ACTIVE,
    DISCARDED_STATE,
    FAILED,
    INSTALLED,
    PAUSED_STATE,
    QUEUED,
    RESUMABLE_STATES,
    RETRYING,
    VERIFYING,
    WAITING,
)
from .runtime import RUNNER_MODEL_ID
from .readiness import (
    STAGE_CORRUPTED,
    STAGE_MISSING,
    STAGE_RUNNER_MISSING,
    STAGE_RUNNER_UNHEALTHY,
    STAGE_SUPERSEDED,
    STAGE_UNATTESTED,
    STAGE_UNKNOWN,
    STAGE_VERIFIED,
)

IMAGE_EXTENSIONS = frozenset({".jpeg", ".jpg", ".png", ".webp"})
# The transfer journal vocabulary. `paused` belongs here: the user has not
# finished with the transfer, so its rows still show progress, Resume is offered,
# and the engine keeps the committed bytes. What the paused state does NOT do is
# claim a writer: nothing is writing, so the gate that blocks a models-folder
# change reads `IN_PROGRESS_STATUSES` instead — the bridge already treats a
# paused job as terminal (`ACTIVE_STATUSES` there omits `paused`).
ACTIVE_STATUSES = frozenset(
    {
        "checking",
        "downloading",
        "queued",
        "running",
        "retrying",
        "waiting",
        "verifying",
        "paused",
    }
)
# Subset that is making progress right now: progress bars, Cancel buttons.
IN_PROGRESS_STATUSES = ACTIVE_STATUSES - {"paused"}
# States the user reads as finished. `paused` is absent on purpose — it resumes.
TERMINAL_STATUSES = frozenset(
    {"cancelled", "completed", "discarded", "failed", "installed", "not_downloaded"}
)
# One canonical view identity, read by the tiles, the pickers, the drop handler
# and the generate payload. A slot has three names and they must never drift:
# the suffix of the scene property, the view name the engine consumes
# (`segmentation.SEGMENT_VIEW_NAMES`, the backend's `VIEW_NAMES`,
# `protocol.py`'s allowed set), and the word the sidebar draws. The ORDER here is
# the order the engine reads the views, so a reader comparing a tile with a
# dropped file has one mapping and no sentence in the panel can disagree with
# another about which slot a view is.
IMAGE_VIEWS = (
    ("main", "front", "Front"),
    ("left", "left", "Left"),
    ("right", "right", "Right"),
    ("back", "back", "Back"),
)
IMAGE_SLOTS = tuple(slot for slot, _view, _word in IMAGE_VIEWS)
VIEW_WORD = {slot: word for slot, _view, word in IMAGE_VIEWS}
VIEW_NAME = {slot: view for slot, view, _word in IMAGE_VIEWS}
# The inverse, for what the engine names (a worker reports the view it matted by
# its engine name) and the sidebar has to draw in the same word as the tile.
VIEW_WORD_BY_NAME = {view: word for _slot, view, word in IMAGE_VIEWS}
# The four words one input tile can state. `Original` is a readable file the run
# still has to prepare; `Prepared` is a view the running job already matted,
# named by the worker itself; `Invalid` carries the reason; `Empty` is no path.
INPUT_EMPTY = "Empty"
INPUT_ORIGINAL = "Original"
INPUT_PREPARED = "Prepared"
INPUT_INVALID = "Invalid"
# The panels' empty slot (`ui.NOTICE_SLOT`) is a single space that still claims
# a line. Helpers answer the same convention under their own name so a bounded
# "nothing to show" never has to import the drawing layer.
BLANK_SLOT = " "

STATE_LABELS = {
    "not_downloaded": "Not Downloaded",
    "checking": "Checking",
    "queued": "Queued",
    "downloading": "Downloading",
    "retrying": "Retrying",
    "waiting": "Waiting for network",
    "paused": "Paused — resume when ready",
    "verifying": "Verifying",
    "installed": "Installed",
    "running": "In Progress",
    "completed": "Completed",
    "cancelled": "Cancelled",
    "discarded": "Discarded",
    "failed": "Failed",
    "invalid": "Invalid request",
}

# What provisioning says it is doing, in the engine's own phase words. A card
# names the work with the engine's word rather than its own guess: a run that is
# building an environment must not read as a download, and a phase this map does
# not know reads the fallback, so the sentence stays true instead of inventing
# progress. Keys are the phases `runtime_setup` and the daemon actually report.
PROVISIONING_PHASE_WORDS = {
    "downloading": "downloading",
    "unpacking": "unpacking",
    "installing": "installing",
    "verifying": "verifying",
    "uninstalling": "uninstalling",
}
PROVISIONING_PHASE_FALLBACK = "working on"

STATE_ICONS = {
    "not_downloaded": "RADIOBUT_OFF",
    "checking": "VIEWZOOM",
    "queued": "TIME",
    "downloading": "IMPORT",
    "retrying": "FILE_REFRESH",
    "waiting": "LOOP_BACK",
    "paused": "PAUSE",
    "verifying": "FILE_TICK",
    "installed": "CHECKMARK",
    "running": "TIME",
    "completed": "CHECKMARK",
    "cancelled": "CANCEL",
    "discarded": "TRASH",
    "failed": "ERROR",
    "invalid": "ERROR",
}

# `UILayout.progress(type=)` takes Blender's RNA identifiers, NOT the human names
# bl_rna shows beside them. Blender 5.2's own metadata (`UILayout.bl_rna.functions`
# -> `progress` -> parameter `type`) lists exactly two enum items: identifier
# `BAR` (name "Bar") and identifier `RING` (name "Ring"), default `BAR`. Handing
# the display name raises TypeError inside `draw()`, which is how a Models-tab
# card stopped drawing at its progress slot. The identifiers are the only names
# this build may be handed, so they live here as one vocabulary the panel, the
# card's own choice of style, and the tests share.
PROGRESS_BAR = "BAR"
PROGRESS_RING = "RING"
PROGRESS_STYLES = (PROGRESS_BAR, PROGRESS_RING)
PROGRESS_STYLE_DEFAULT = PROGRESS_BAR
# The NAMES bl_rna shows beside those identifiers, kept for one purpose only:
# recognizing a request this panel no longer makes. They are never handed to the
# enum -- a draw that names a style by one of these is the resolved defect the
# Root panel must stop reporting, not a new one.
PROGRESS_STYLE_NAMES = ("Bar", "Ring")


def progress_style(value: Any) -> str | None:
    """The RNA identifier for a requested progress style, None when it is not one.

    Blender's enum is exact on the identifier, so "Bar" -- the NAME bl_rna shows
    beside `BAR` -- is not a style this build can be handed. The caller decides
    whether to keep the slot with Blender's own default; this only answers whether
    the name survives this build's enum.
    """
    identifier = str(value)
    return identifier if identifier in PROGRESS_STYLES else None

# Plain-language text for the failure codes the engine writes into the journal,
# so a stalled download says what to do instead of naming an internal reason.
FAILURE_MESSAGES = {
    "http_400": "The server rejected this download. Re-check the model, then Resume.",
    "http_401": (
        "The download link expired or the repository refused the request. "
        "Retry or Resume; a gated repository needs access granted upstream."
    ),
    "http_403": (
        "The repository refused this download. Its license and access rules apply "
        "upstream; this add-on has nothing to accept."
    ),
    "http_404": "This file is no longer in the repository. Saved bytes are kept; re-check the model.",
    "http_405": "The server does not accept this request. Saved bytes are kept.",
    "http_410": "This file was removed from the repository. Saved bytes are kept.",
    "http_413": "The file is too large for the server to serve in one request.",
    "http_451": "The file is unavailable for legal reasons. Review the model's license.",
    "license_authorization_required": (
        "Authorization was missing on an older transfer record. Press Resume; "
        "it states the authorization and saved bytes continue."
    ),
    "disk_full": "Not enough free disk space. Free space and press Resume; saved bytes stay.",
    "disk_write": "The models folder could not be written. Check it is writable and press Resume.",
    "record_locked": "A reader held the record while it was replaced. Bytes kept. Press Retry.",
    "swap_refused": "The record could not be put in place. Its previous copy stays; press Retry.",
    "integrity_mismatch": "Saved bytes did not match the pinned checksum, so this file restarts from zero.",
    "digest_mismatch": "Saved bytes did not match the pinned checksum, so this file restarts from zero.",
    "resume_unsupported": "This server does not support partial downloads; the next attempt restarts this file from zero.",
    "no_progress": "No progress for a while. Bytes are saved; press Resume when the network recovers.",
    "resume_stalled": "A resume changed nothing, so the engine waits before trying again. Bytes kept.",
    "size_mismatch": "The saved offset is beyond the reported file size; resume re-reads the pinned manifest.",
    "offline": "No network connection. Bytes are saved and the engine retries by itself.",
    "dns": "The server could not be resolved. Bytes are saved and the engine retries by itself.",
    "connect": "The server could not be reached. Bytes are saved and the engine retries by itself.",
    "network": "The connection dropped mid-download. Bytes are saved and the engine retries by itself.",
    "checkpoint_failed": "Progress could not be saved, so the transfer paused to avoid losing bytes.",
    "engine_interrupted": "The engine stopped mid-download. Saved bytes resume on the next engine.",
    "engine_stopped": "The engine stopped mid-download. Saved bytes resume on the next engine.",
    "engine_error": "Engine internal error; its log names the stage. Bytes kept.",
    "hub_error": "The model repository returned an unexpected error. Saved bytes are kept.",
    "backend_failed": "The inference backend failed. Saved model bytes are unaffected.",
    "model_artifacts_missing": "A pinned model artifact is not verified installed; press Check.",
    "runtime_not_installed": "The inference runtime is not installed.",
    "io_error": "A disk or network read failed. Saved bytes are kept; press Resume.",
    # The claim is action-neutral: whichever operation holds the model's files, a
    # second one on the same model starts nothing and says so.
    "model_busy": "Another operation already owns this model's files; the running job has them. Nothing new was started.",
    "cache_busy": "A cache cleanup is already running.",
    "invalid_command": "The engine rejected this request. Try again after Recover.",
    "paused": "Paused. Saved bytes are kept.",
    "cancelled": "Cancelled. Saved bytes stay on disk.",
    "discarded": "Discarded. Downloaded bytes were deleted.",
}


def read_field(value: Any, name: str, default: Any = None) -> Any:
    if isinstance(value, Mapping):
        return value.get(name, default)
    return getattr(value, name, default)


def format_bytes(size: int | float | None) -> str:
    if size is None:
        return "N/A"
    value = max(0.0, float(size))
    units = ("B", "KB", "MB", "GB", "TB")
    unit = units[0]
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            break
        value /= 1024.0
    digits = 0 if unit == "B" else 1 if value >= 10 else 2
    return f"{value:.{digits}f} {unit}"


def validate_image_path(path: str, require_exists: bool = True) -> tuple[bool, str]:
    if not path:
        return False, "Choose an image"
    candidate = Path(path).expanduser()
    if candidate.suffix.lower() not in IMAGE_EXTENSIONS:
        return False, "Use PNG, JPG, JPEG, or WebP"
    if require_exists and not candidate.is_file():
        return False, "Image file does not exist"
    return True, ""


def clamp_progress(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    if number > 1.0:
        number /= 100.0
    return min(1.0, max(0.0, number))


def normalize_status(value: Any) -> str:
    status = str(value or "not_downloaded").strip().lower().replace(" ", "_")
    aliases = {
        "not_found": "not_downloaded",
        "missing": "not_downloaded",
        "downloaded": "installed",
        "in_progress": "running",
        "error": "failed",
        "canceled": "cancelled",
        # Journal states that the UI renders with the job vocabulary.
        ACTIVE: "downloading",
        INSTALLED: "installed",
        FAILED: "failed",
        QUEUED: "queued",
        RETRYING: "retrying",
        WAITING: "waiting",
        VERIFYING: "verifying",
        PAUSED_STATE: "paused",
        DISCARDED_STATE: "discarded",
        "requested": "queued",
        "interrupted": "paused",
        "stopped": "paused",
    }
    return aliases.get(status, status)


def retry_countdown(retry: Any = None, *, now: float | None = None) -> int | None:
    """Seconds until the next attempt, or None when no retry is scheduled."""
    value = retry.get("next_attempt_at") if isinstance(retry, Mapping) else retry
    try:
        epoch = float(value)
    except (TypeError, ValueError):
        return None
    if epoch <= 0.0:
        return None
    return max(0, int(round(epoch - (time.time() if now is None else now))))


def failure_message(error_code: Any, detail: str = "") -> str:
    """Plain-language reason for a journal `error_code`, falling back to its text."""
    code = str(error_code or "").strip().lower()
    message = FAILURE_MESSAGES.get(code, "")
    if message:
        return message
    return detail or (code.replace("_", " ").title() if code else "")


# A failure row has to say what the engine actually hit, so the journal's own
# words are read twice: once for the underlying error, once for the stage it
# stopped at. The generic map above is a last resort for a record with no
# detail at all -- it is never what a technical reader wants, and a policy-era
# phrase can no longer stand in for either fact.
_CAUSE_RE = re.compile(r"\[WinError (\d+)\]\s*([^:;'\"|]+)")
# The whole message is kept as the cause when it is short enough to read as one
# row: 70 is the width every drawn row is pinned to, so a kept message cannot be
# elided in the middle and hide the fault it already names.
_CAUSE_WHOLE_MAX_CHARS = 70
_CAUSE_RE_FALLBACK = re.compile(
    r"([A-Za-z][A-Za-z_]*(?:Error|Exception|Fault))\s*:\s*([^:;'\"|]+)"
)
_STAGE_RE = re.compile(r"([A-Za-z ]*?)\s*failed for (\S+)")


def failure_cause(detail: Any) -> str:
    """The underlying error a journal message carries, with paths left out."""
    text = " ".join(str(detail or "").split())
    win = _CAUSE_RE.search(text)
    if win:
        return f"WinError {win.group(1)}: {win.group(2).strip()}"
    generic = _CAUSE_RE_FALLBACK.search(text)
    if generic:
        return f"{generic.group(1)}: {generic.group(2).strip()}"
    if ": " in text:
        # A message that already names its own problem ("Unknown model: runner") is
        # shown whole -- splitting it would keep the object and drop the fault. Only
        # a long retry-wrapped message needs its tail, which is where the errno lives.
        return text if len(text) <= _CAUSE_WHOLE_MAX_CHARS else text.rpartition(": ")[2]
    return text


def failure_stage(detail: Any, phase: Any = "") -> str:
    """The stage the engine stopped at: the verb it used and the artifact it named."""
    text = " ".join(str(detail or "").split())
    match = _STAGE_RE.search(text)
    if match:
        verb = match.group(1).strip() or "download"
        target = Path(match.group(2)).name
        return f"Stage: {verb} of {target}"
    if ": " in text:
        word = str(phase or "").strip().replace("_", " ")
        if word and word != "error":
            return f"Stage: {word}"
    return ""


# A Blender label lives on one row of fixed width: text past ~70 glyphs is elided
# in the MIDDLE of the label, so the tail of a long journal message -- where the
# errno and the way out live -- silently vanishes beside a card that looks healthy.
# A row therefore carries a SUMMARY, and the full text is read where it was
# written (engine log, bridge log, job archive) through the Diagnostics affordance,
# never in a label that cannot hold it.
CARD_ROW_MAX_CHARS = 70
# A queue row and its header read wider than a card row: the column they sit in
# is wider, and the clauses that name a blocker must survive whole -- an elided
# "waiting for…" is the dead end the requirement forbids.
TASK_LINE_MAX_CHARS = 96


def card_line(text: Any, *, limit: int = CARD_ROW_MAX_CHARS) -> str:
    """`text` collapsed to one line and cut at the row's own width, end marked."""
    collapsed = " ".join(str(text or "").split())
    if len(collapsed) <= limit:
        return collapsed
    return collapsed[: max(1, limit - 1)].rstrip() + "…"


def brief_cause(detail: Any) -> str:
    """The clause a too-long fault sentence ends with -- the reader's way out.

    `failure_cause` names the fault, and a backend's refusal can still run past
    one row; the clause Blender would elide is exactly the instruction the reader
    needs ("supply a transparent background"), so the last clause is what reads.
    """
    cause = failure_cause(detail)
    if len(cause) <= CARD_ROW_MAX_CHARS:
        return cause
    tail = cause.rpartition("; ")[2].strip() or cause.rpartition(": ")[2].strip()
    return card_line(tail or cause)


def readiness_line(answer: Any) -> str:
    """One Blender row for a readiness answer -- the blocking component named.

    The authority (`.readiness`) answers with a stage, the exact path or profile
    that failed, and a full sentence. A row can only carry the sentence up to its
    width, so the row carries the STAGE plus what it names, and the long sentence
    keeps living in the engine log, the bridge log and the job archive for the
    Diagnostics affordance to read. Nothing here decides readiness: the stage
    words come from the authority's own vocabulary.
    """
    if not isinstance(answer, Mapping):
        return ""
    stage = str(answer.get("stage") or "")
    if stage in (STAGE_VERIFIED, STAGE_UNKNOWN):
        # Ready, or undetermined offline: the authority cannot name a blocker, so
        # the row that names a blocker stays unclaimed and the caller's own
        # settled-record wording is what speaks.
        return ""
    subject = " ".join(str(answer.get("path") or "").split())
    model = answer.get("model")
    model_id = " ".join(
        str((model.get("model_id") if isinstance(model, Mapping) else "") or "").split()
    )

    def name(prefix: str) -> str:
        if subject and len(prefix) + 2 + len(subject) + 1 <= CARD_ROW_MAX_CHARS:
            return f"{prefix}: {subject}."
        who = model_id or "this model"
        return f"{prefix} for {who} -- press Check."

    if stage == STAGE_MISSING:
        return card_line(name("Missing artifact"))
    if stage == STAGE_UNATTESTED:
        return card_line(name("Artifact not attested by this install"))
    if stage == STAGE_CORRUPTED:
        return card_line(name("Artifact length disagrees with its install"))
    if stage == STAGE_SUPERSEDED:
        return card_line(f"{model_id or 'This model'} follows a manifest this build no longer uses -- press Check.")
    if stage == STAGE_RUNNER_UNHEALTHY:
        return card_line(f"Worker unhealthy ({subject or model_id}) -- press Repair on the Runner.")
    if stage == STAGE_RUNNER_MISSING:
        return card_line(f"No provisioned worker ({subject or model_id}) -- install the Runner.")
    return ""


def status_label(status: Any, progress: Any = None, detail: str = "", retry: Any = None) -> str:
    normalized = normalize_status(status)
    word = STATE_LABELS.get(normalized, normalized.replace("_", " ").title())
    label = word
    if normalized == "retrying":
        seconds = retry_countdown(retry)
        if seconds is not None:
            label = f"Retrying in {seconds}s"
    elif normalized in IN_PROGRESS_STATUSES and progress is not None:
        # CHANGED WITH T-069: the percentage appears ONLY when an operation
        # actually reported a fraction. A caller that passes nothing used to
        # print "(0%)", which is a number the engine never measured -- the
        # requirement forbids it, and an indeterminate operation keeps its
        # words and its spinner instead.
        label = f"{label} ({clamp_progress(progress):.0%})"
    if not detail:
        return label
    # "Installed: Installed" reads one word twice: when the engine's own words
    # repeat the state, the state already carries them and the duplicate adds
    # nothing -- it only makes the row longer than it needs to be. The compare
    # runs against the bare state word, not the decorated label, so a phase
    # word still collapses when the label carries a progress suffix.
    if detail.strip(" .:").casefold() == word.strip(" .:").casefold():
        return label
    # A detail longer than the row would be elided in the middle by Blender and
    # lose the errno at its tail, so the journal's own cause -- the fault it names
    # -- is what reads here, then the row's width is enforced.
    summary = detail if len(detail) <= CARD_ROW_MAX_CHARS else brief_cause(detail)
    return card_line(f"{label}: {summary}")


def job_detail_line(job: Mapping[str, Any]) -> str:
    """One row that says what a job hit: the way out first, then the stage.

    The journal's raw message is never drawn here: a generation backend's refusal
    runs past the card's row and Blender elides its middle, which buried the
    instruction the reader needed ("supply a transparent background"). The row
    keeps the clauses that fit, most actionable first, and the whole text stays
    in the logs and the job archives, which the Diagnostics affordance opens.
    """
    detail = str(job.get("message", job.get("detail", job.get("error", ""))) or "")
    code = job.get("error_code", job.get("code", ""))
    mapped = failure_message(code, "") if code else ""
    cause = brief_cause(detail) if detail else ""
    stage = failure_stage(detail, job.get("phase"))
    parts = [part for part in (cause, stage) if part]
    if not cause and mapped:
        parts.insert(0, mapped)
    if not parts:
        return BLANK_SLOT
    line = ""
    for part in parts:
        candidate = f"{line} · {part}" if line else part
        if len(candidate) <= CARD_ROW_MAX_CHARS:
            line = candidate
    if line:
        return line
    return card_line(parts[0])


def status_icon(status: Any) -> str:
    return STATE_ICONS.get(normalize_status(status), "RADIOBUT_OFF")


def iter_jobs(snapshot: Mapping[str, Any]) -> Iterable[Mapping[str, Any]]:
    jobs = snapshot.get("jobs", {}) if isinstance(snapshot, Mapping) else {}
    if isinstance(jobs, Mapping):
        for job_id, job in jobs.items():
            if isinstance(job, Mapping):
                yield {"job_id": job_id, **job}
    elif isinstance(jobs, list):
        yield from (job for job in jobs if isinstance(job, Mapping))


def find_job(snapshot: Mapping[str, Any], job_id: str) -> dict[str, Any]:
    if not job_id:
        return {}
    for job in iter_jobs(snapshot):
        if str(job.get("job_id", job.get("id", ""))) == job_id:
            return dict(job)
    return {}


def find_model_state(snapshot: Mapping[str, Any], model_id: str) -> dict[str, Any]:
    models = snapshot.get("models", {}) if isinstance(snapshot, Mapping) else {}
    if isinstance(models, Mapping) and isinstance(models.get(model_id), Mapping):
        state = dict(models[model_id])
        state["status"] = normalize_status(state.get("status"))
        return state

    matching = []
    current_ids = snapshot.get("current_transfer_ids", {}) if isinstance(snapshot, Mapping) else {}
    current_ids = current_ids if isinstance(current_ids, Mapping) else {}
    for job in iter_jobs(snapshot):
        payload = job.get("payload", {})
        job_model = job.get("model_id")
        if job_model is None and isinstance(payload, Mapping):
            job_model = payload.get("model_id")
        if job_model != model_id:
            continue
        # A terminal job state of a transfer identity the model no longer has is
        # diagnostic history, not a card state: the live archive holds archived
        # runner states whose newest is `failed` with an id the current transfer
        # is not, and answering with it re-animates a resolved transaction.
        current = str(current_ids.get(model_id) or "")
        job_transfer = str(job.get("transfer_id") or "")
        if (
            current
            and job_transfer != current
            and normalize_status(job.get("status")) in TERMINAL_STATUSES
        ):
            continue
        matching.append(job)
    if not matching:
        transfer = transfer_for_model(snapshot, model_id)
        if transfer:
            return {
                "status": normalize_status(transfer.get("state")),
                "progress": transfer_progress(transfer)[0],
                "message": str(transfer.get("message") or ""),
                "transfer_id": str(transfer.get("transfer_id") or ""),
                "bytes_done": int(transfer.get("completed_bytes") or 0),
                "bytes_total": int(transfer.get("total_bytes") or 0),
                "error_code": str(transfer.get("error_code") or ""),
            }
        return {"status": "not_downloaded", "progress": 0.0}
    state = dict(matching[-1])
    state["status"] = normalize_status(state.get("status"))
    return state


def iter_transfers(snapshot: Mapping[str, Any]) -> Iterable[Mapping[str, Any]]:
    """Durable transfer records: readable with no engine and no session."""
    transfers = snapshot.get("transfers", []) if isinstance(snapshot, Mapping) else []
    if isinstance(transfers, Mapping):
        yield from (record for record in transfers.values() if isinstance(record, Mapping))
    elif isinstance(transfers, list):
        yield from (record for record in transfers if isinstance(record, Mapping))


def find_transfer(snapshot: Mapping[str, Any], transfer_id_value: str) -> dict[str, Any]:
    if not transfer_id_value:
        return {}
    for record in iter_transfers(snapshot):
        if str(record.get("transfer_id", "")) == transfer_id_value:
            return dict(record)
    return {}


def transfer_for_model(snapshot: Mapping[str, Any], model_id: str) -> dict[str, Any]:
    """The newest transfer for a model; journals are already sorted oldest first."""
    if not model_id:
        return {}
    by_model = snapshot.get("transfers_by_model") if isinstance(snapshot, Mapping) else None
    if isinstance(by_model, Mapping) and isinstance(by_model.get(model_id), Mapping):
        return dict(by_model[model_id])
    matches = [
        dict(record) for record in iter_transfers(snapshot) if record.get("model_id") == model_id
    ]
    return matches[-1] if matches else {}


def transfer_progress(record: Mapping[str, Any]) -> tuple[float, int, int]:
    """(fraction, saved bytes, total bytes) from the durable checkpoint."""
    try:
        done = int(read_field(record, "completed_bytes", 0) or 0)
    except (TypeError, ValueError):
        done = 0
    try:
        total = int(read_field(record, "total_bytes", 0) or 0)
    except (TypeError, ValueError):
        total = 0
    return (min(1.0, max(0.0, done / total)) if total > 0 else 0.0), done, total


def attempt_count(record: Mapping[str, Any]) -> int:
    """One-based attempt number: the journal counts consecutive failures."""
    retry = read_field(record, "retry", {})
    if not isinstance(retry, Mapping):
        return 1
    try:
        failures = int(retry.get("consecutive_failures") or 0)
    except (TypeError, ValueError):
        failures = 0
    return max(1, failures + 1)


def saved_bytes_label(record: Mapping[str, Any]) -> str:
    """What a resume would reuse, so the user knows nothing was thrown away."""
    _, done, total = transfer_progress(record)
    if total > 0:
        return f"Saved {format_bytes(done)} of {format_bytes(total)}"
    if done > 0:
        return f"Saved {format_bytes(done)}"
    return "No bytes saved yet"


def transfer_busy(record: Mapping[str, Any]) -> bool:
    """The engine may still be writing bytes for this transfer's identity."""
    if read_field(record, "superseded", None) is True:
        # A retired identity is not work: the pins no longer describe it, so no
        # engine job writes its bytes and nothing can resume it. The live store
        # proved what that implies: a `retrying` record of a gone transfer kept
        # the Folder gate on forever -- "Download running" with nothing running,
        # the change button greyed with no way out -- because the cards already
        # refuse a retired identity, so no Pause or Cancel could ever clear it.
        # A record with no such flag keeps the old, conservative reading.
        return False
    state = str(read_field(record, "state", "") or "")
    return state in RESUMABLE_STATES or normalize_status(state) in IN_PROGRESS_STATUSES


def has_active_jobs(snapshot: Mapping[str, Any]) -> bool:
    """True while something still owns the models folder.

    The bridge answers that question once, as a list of the operations that
    hold it (`blocking_work`), and the panel reads the same answer the
    operator asks — two authorities is how the Folder hint came out saying
    "Download running" while Change Folder stayed clickable, and the other
    way round. The list is the authority; this fall-back reading is only for
    a snapshot from before it existed, and keeps the identity rule: a record
    the pins no longer describe is history, so a retired `retrying` row
    cannot hold the gate, and a job the user paused writes nothing.
    """
    blocking = snapshot.get("blocking_work") if isinstance(snapshot, Mapping) else None
    if isinstance(blocking, list):
        return any(entry for entry in blocking)
    if any(
        normalize_status(job.get("status")) in IN_PROGRESS_STATUSES for job in iter_jobs(snapshot)
    ):
        return True
    return any(transfer_busy(record) for record in iter_transfers(snapshot))


STAGE_ICONS = {
    "waiting": "INFO",
    "active": "TIME",
    "indeterminate": "TIME",
    "done": "CHECKMARK",
    "skipped": "RADIOBUT_OFF",
    "failed": "ERROR",
    "cancelled": "CANCEL",
}


def hardware_words(state: Mapping[str, Any], snapshot: Mapping[str, Any]) -> str:
    """The hardware line a component card carries, honest about what is untested.

    A reference document's recommendation is not this card's capacity: when the
    two disagree the only truthful reading is that this build cannot claim the
    component runs, and when no VRAM total is readable the same sentence holds.
    Nothing here rounds a 16 GB card up to a 21 GB recommendation.
    """
    need = state.get("recommended_vram_bytes")
    if not isinstance(need, int) or isinstance(need, bool) or need <= 0:
        return ""
    resources = snapshot.get("resources") if isinstance(snapshot, Mapping) else None
    metric = (resources or {}).get("vram") if isinstance(resources, Mapping) else None
    total = metric.get("total") if isinstance(metric, Mapping) else None
    wanted = format_bytes(int(need))
    if isinstance(total, (int, float)) and not isinstance(total, bool) and total > 0:
        if total < need:
            return f"Reference wants {wanted} VRAM; this card reports {format_bytes(int(total))}: untested, treated as unsupported"
        return f"Reference wants {wanted} VRAM; card reports {format_bytes(int(total))}: not measured here"
    return f"Reference wants {wanted} VRAM; no VRAM total readable: untested"


def stage_icon(state: str) -> str:
    """The icon a stage row carries; an unknown state stays neutral."""
    return STAGE_ICONS.get(str(state), "INFO")


# The gate words one engine action answers with, shared with the queue's own
# "waiting for" clause so the same job reads the same everywhere.
OPERATION_WORDS = {
    "install_runner": "Runner install",
    "download_model": "Transfer",
    "runtime_install": "Runner install",
    "runtime_repair": "Runner repair",
    "runtime_update": "Runner update",
    "runtime_uninstall": "Runner removal",
    "runtime_health": "Runner health check",
    "runtime_status": "Runner status read",
    "generate": "Generation",
    "component_remove": "Component removal",
    "transport_finalize": "Transport clean-up",
    "storage_cleanup": "Storage clean-up",
    "clear_cache": "Cache clear",
    "check_model": "Model check",
    "verify_artifacts": "Artifact verification",
}
# The same operations in the reader's own question: the task queue asks what the
# extension is DOING, so each row opens with the verb the user pressed and names
# the component it acts on. One mapping over the same action ids -- a second name
# for the same job would be the one queue that cannot agree with the other.
TASK_WORDS = {
    "install_runner": "Install",
    "runtime_install": "Install",
    "runtime_repair": "Repair",
    "runtime_update": "Update",
    "runtime_uninstall": "Remove",
    "runtime_health": "Check",
    "runtime_status": "Verify",
    "download_model": "Download",
    "check_model": "Check",
    "generate": "Generate",
    "component_remove": "Remove",
    "transport_finalize": "Cleanup",
    "storage_cleanup": "Cleanup",
    "clear_cache": "Cleanup",
    "verify_artifacts": "Verify",
}


# The actions whose subject is the worker environment, not a model: the same set
# the engine's provisioning actions and the bridge's `_PROVISIONING_ACTIONS`
# cover, so a queue row names the runner instead of standing alone as a verb.
RUNNER_TASK_ACTIONS = frozenset(
    {"install_runner", "runtime_install", "runtime_repair", "runtime_update",
     "runtime_uninstall", "runtime_health", "runtime_status"}
)


def task_words(action: str, model_id: str = "") -> str:
    """One operation as a verb plus the human name of what it acts on.

    The component's display name comes from the catalog, and the runner's
    identity is its own word, so "Install Hunyuan 3D 2.0 runtime" and "Check
    Four-View Geometry" name the same job the engine's registry names -- the
    reader never has to map a gate word back to a checkbox.
    """
    verb = TASK_WORDS.get(str(action or "")) or str(action or "").replace("_", " ").title()
    raw_model = str(model_id or "")
    # A runner job carries no model id in the queue: its identity is the worker
    # environment, and the reader needs that named, because "Install" alone next
    # to a card that owns no model is a row the reader cannot act on.
    if raw_model == RUNNER_MODEL_ID or (not raw_model and str(action or "") in RUNNER_TASK_ACTIONS):
        return f"{verb} Hunyuan runtime"
    display = raw_model
    try:
        from .catalog import CATALOG

        spec = CATALOG.get(raw_model)
        stated = getattr(spec, "name", None) if not isinstance(spec, Mapping) else spec.get("name")
        if isinstance(stated, str) and stated:
            display = stated
    except ImportError:
        pass
    return f"{verb} {display}"


def job_moment(job: Mapping[str, Any]) -> float:
    """When an operation last said anything, as a sortable number.

    `updated_at` falls back to `created_at`; an unreadable stamp sorts as the
    oldest, which is the honest reading of a row that never reported.
    """
    for key in ("updated_at", "created_at"):
        try:
            return float(job.get(key) or 0.0)
        except (TypeError, ValueError):
            continue
    return 0.0


def operation_words(action: str, model_id: str = "", *, verb: str = "") -> str:
    """One operation's own name: the gate word plus the card's name of its model.

    Shared by the Folder gate, the busy Generate gate and a queued component
    card, so the same job cannot read as a different operation in two places --
    a card that waits for "Running" names no operation at all. `verb` lets one
    caller state the same operation with its own tense ("Checking" a check that
    runs) without inventing a second identity for it.
    """
    raw_action = str(action or "")
    words = verb or OPERATION_WORDS.get(raw_action) or raw_action.replace("_", " ").title()
    raw_model = str(model_id or "")
    if raw_model:
        display = raw_model
        try:
            from .catalog import CATALOG

            spec = CATALOG.get(raw_model)
            stated = getattr(spec, "name", None)
            if isinstance(spec, Mapping):
                stated = spec.get("name")
            if isinstance(stated, str) and stated:
                display = stated
        except ImportError:
            pass
        words = f"{words} {display}"
    return words


def blocking_label(snapshot: Mapping[str, Any], limit: int = 96) -> str:
    """Name what holds the folder, in the words the reader can act on.

    The Folder panel used to blame "a download" whatever the store held, and
    that is the sentence that trapped the user: nothing was downloading, the
    thing that could not clear was a retired transfer the cards refuse to
    show. Here the operation says its own identity and state — model id, the
    state word, and how many — so the reader can match a control to it, and a
    long answer stays a bounded summary, never a raw unbounded string in a
    fixed-width label.
    """
    blocking = snapshot.get("blocking_work") if isinstance(snapshot, Mapping) else None
    if not isinstance(blocking, list) or not blocking:
        return BLANK_SLOT
    parts = []
    for entry in blocking[:2]:
        if not isinstance(entry, Mapping):
            continue
        raw_model = str(entry.get("model_id") or "")
        raw_action = str(entry.get("action") or "")
        state = normalize_status(str(entry.get("state") or ""))
        # A running check reads "Checking" on its card and "Checking" here: one
        # state, one verb, so a reader cannot think the gate blames a different
        # operation than the card does.
        verb = "Checking" if raw_action == "check_model" and state in {"checking", "verifying"} else ""
        head = operation_words(raw_action, raw_model, verb=verb)
        if not head:
            head = "Job"
        # The job's own sentence is the precise reason the reader wants -- what
        # stage it is in -- so the gate names the work rather than a status word.
        message = str(entry.get("message") or "").strip()
        if message and message.lower() not in {"queued", "running"}:
            head = f"{head}: {message}"
        # A queued operation says what it waits for, named by the same gate list
        # the folder reads: the queue the card shows and the gate obeys cannot
        # disagree about the same two jobs.
        wanted = str(entry.get("waiting_for") or "")
        if wanted and state in {"queued", "waiting"}:
            for other in blocking:
                if not isinstance(other, Mapping) or str(other.get("job_id") or "") != wanted:
                    continue
                other_action = str(other.get("action") or "")
                waiter = operation_words(other_action, str(other.get("model_id") or ""))
                head = f"{head} behind {waiter}"
                break
        parts.append(f"{head}: {state}" if state else head)
    if not parts:
        return BLANK_SLOT
    text = "; ".join(parts)
    omitted = len(blocking) - len(parts)
    count = f" (+{omitted} more)" if omitted > 0 else ""
    if len(text) + len(count) > limit:
        # Names and states are the actionable words: a fit is whole labels only.
        # Whatever does not fit whole is counted rather than cut mid-word -- an
        # ellipsis inside "Storage clean-up…" hides the very operation the reader
        # has to wait for. The count is recomputed for the labels actually kept,
        # so the answer and its count stay inside the row together.
        kept: list[str] = []
        for part in parts:
            trial = kept + [part]
            candidate = "; ".join(trial)
            candidate_count = (
                f" (+{len(blocking) - len(trial)} more)" if len(blocking) > len(trial) else ""
            )
            if len(candidate) + len(candidate_count) <= limit:
                kept = trial
        if kept:
            text = "; ".join(kept)
            omitted = len(blocking) - len(kept)
            count = f" (+{omitted} more)" if omitted > 0 else ""
        else:
            # Nothing whole fits: keep the label's leading words and mark the cut.
            reserve = len(f" (+{len(blocking) - 1} more)") if len(blocking) > 1 else 0
            cut = text[: max(0, limit - reserve - 1)]
            boundary = cut.rfind(" ")
            text = (cut[:boundary] if boundary > 0 else cut) + "…"
            count = f" (+{len(blocking) - 1} more)" if len(blocking) > 1 else ""
    return text + count


# One row of the Folder panel holds ~70 glyphs before Blender elides the middle,
# and this row must never be the victim: the blocker's own words get the rest of
# the row, the fixed way-out phrase keeps its share.
FOLDER_GATE_SUFFIX = " — pause, resume or discard it."
FOLDER_GATE_WAIT_SUFFIX = " — wait for it to finish."
FOLDER_HINT_MAX_CHARS = 70


def folder_hint(snapshot: Mapping[str, Any]) -> str:
    """The Folder panel's reason row: what holds the gate, plus the real way out.

    Blaming "a download" whatever the store held was the sentence that trapped
    the user — nothing was downloading and nothing could clear the gate — so
    the operation names itself and the reader's own control answers it. The way
    out follows the operation: pause/resume/discard belong to a transfer the
    cards own; a plain job (a cleanup, a check) has no such controls and ends on
    its own, so its way out is the wait. The total stays inside one row whatever
    the names are.
    """
    blocking = snapshot.get("blocking_work") if isinstance(snapshot, Mapping) else None
    controls = any(
        isinstance(entry, Mapping) and str(entry.get("kind") or "") == "transfer"
        for entry in (blocking or ())
    )
    suffix = FOLDER_GATE_SUFFIX if controls else FOLDER_GATE_WAIT_SUFFIX
    names = blocking_label(
        snapshot, limit=max(12, FOLDER_HINT_MAX_CHARS - len(suffix))
    )
    if names == BLANK_SLOT:
        return BLANK_SLOT
    return f"{names}{suffix}"


def notice_line(notice: Any) -> str:
    """A notice row's sentence: whole when it fits, otherwise head plus fault.

    Blender elides an overflowing label in the MIDDLE, so a long notice loses
    exactly where its errno sits. The clause the notice began with is what says
    WHEN the sentence stops mattering, and `brief_cause` names the fault, so
    neither half is invented and both halves read.
    """
    collapsed = " ".join(str(notice or "").split())
    if len(collapsed) <= CARD_ROW_MAX_CHARS:
        return collapsed
    head = collapsed.split(" · ")[0].split(": ")[0].strip()
    cause = brief_cause(collapsed)
    if head and len(head) + 3 + len(cause) <= CARD_ROW_MAX_CHARS:
        return f"{head} · {cause}"
    return card_line(collapsed)


def resource_metric(snapshot: Mapping[str, Any], name: str) -> tuple[float, str]:
    resources = snapshot.get("resources", {}) if isinstance(snapshot, Mapping) else {}
    metric = resources.get(name, {}) if isinstance(resources, Mapping) else {}
    if not isinstance(metric, Mapping):
        return 0.0, "N/A"

    # Where the number came from and how old it is: the sampler reads RAM and CPU
    # from Windows itself and VRAM and GPU utilization from nvidia-smi, and an
    # engine samples on an interval. A bare percentage cannot answer "is this
    # live?", so the row names the provider and the age of the sample, and an
    # unavailable metric names why instead of showing a hollow N/A.
    reason = str(metric.get("reason") or snapshot.get("resources_reason") or "")
    age = snapshot.get("resources_age")
    provider = ""
    if name in {"ram", "cpu"}:
        provider = "win"
    elif name in {"vram", "gpu"}:
        provider = "nvidia"

    percent = metric.get("percent")
    if percent is None and metric.get("used") is not None and metric.get("total"):
        percent = float(metric["used"]) / float(metric["total"])
    factor = clamp_progress(percent)
    if name in {"ram", "vram"} and metric.get("used") is not None and metric.get("total") is not None:
        if not metric.get("total"):
            return 0.0, f"N/A · {reason}" if reason else "N/A"
        details = f"{format_bytes(metric['used'])} / {format_bytes(metric['total'])}"
    elif percent is not None:
        details = f"{factor:.0%}"
    else:
        # A metric the sampler could not read: name the real reason (the sampler
        # carries it), never a blank N/A the reader has to guess about.
        return 0.0, f"N/A · {reason}" if reason else "N/A"
    parts = [details]
    if provider:
        parts.append(provider)
    if age is not None:
        parts.append(f"{int(age)}s")
    return factor, " · ".join(parts)


def storage_label(snapshot: Mapping[str, Any]) -> str:
    """One line, two facts: what SculptR owns and what the volume holds.

    The old line read "<tree bytes> used of <volume total>", which made the folder
    the user pointed the add-on at read as if it were the disk: 94 GB of models on
    a volume with 140 GB free looked like a nearly full drive, and neither number
    said which was which. `sculptr_bytes` answers the question the reader actually
    has — bytes this add-on can prove it owns — and the volume's total and free stay
    separate words beside it. An engine that predates the split still gets a
    sentence, worded from what it measured and no better.
    """
    storage = snapshot.get("storage", {}) if isinstance(snapshot, Mapping) else {}
    if not isinstance(storage, Mapping):
        return "Calculating SculptR storage..."
    owned = storage.get("sculptr_bytes")
    used = storage.get("used", storage.get("folder_bytes"))
    total = storage.get("total", storage.get("disk_total"))
    free = storage.get("free")
    if owned is not None and total is not None:
        if free is not None:
            return f"SculptR storage {format_bytes(owned)} · volume {format_bytes(total)} · {format_bytes(free)} free"
        return f"SculptR storage {format_bytes(owned)} of volume {format_bytes(total)}"
    if used is not None and total is not None:
        return f"SculptR folder {format_bytes(used)} · volume {format_bytes(total)}"
    if total is not None:
        # The capacity is an OS fact the bridge can always answer; the owned
        # bytes are a tree measurement only an engine session does. The engine
        # says WHY that measurement is missing — no sampler, a failed scan — so
        # the gap names itself instead of implying work that never happens or
        # staying a permanent dead end.
        status = str(storage.get("status") or "")
        reason = str(storage.get("reason") or "").strip()
        gap = (
            f"SculptR storage unavailable: {reason}"
            if status == "unavailable" and reason
            else "SculptR storage not measured yet"
        )
        if free is not None:
            return f"Volume {format_bytes(total)} · {format_bytes(free)} free · {gap}"
        return f"Volume {format_bytes(total)} · {gap}"
    return "SculptR storage not measured yet"


def result_path(job: Mapping[str, Any]) -> str:
    if not isinstance(job, Mapping):
        return ""
    for result in (job.get("result"), job.get("output")):
        if isinstance(result, str):
            return result
        if isinstance(result, Mapping):
            path = result.get("output", result.get("path", result.get("filepath", "")))
            if path:
                return str(path)
    return ""


def component_words(state: Mapping, enabled: bool) -> tuple[str, str, str, str]:
    """(status words, icon, reason, bar text) for one component card.

    Enabled, installed, verified and ready stay four answers because the reader
    has to be able to tell them apart: a component the user did not check says
    `Unchecked` even when every byte of it sits on disk, and a component whose
    weights are installed but whose action this build refuses by name says
    `Disabled` with the refusal as its reason — never `Ready`, and never a claim
    that a download would fix it. A manifest stated only as a glob answers
    `Cannot verify offline`, which is not the same as `Missing`.
    """
    if not isinstance(state, Mapping):
        return "Not read", "", "", ""
    on_disk = int(state.get("bytes_on_disk") or 0)
    announced = float(state.get("announced_bytes") or 0.0)
    installed_bytes = format_bytes(on_disk) if on_disk else ""
    blockers = tuple(str(item) for item in (state.get("blockers") or ()))
    if not enabled:
        return ("Unchecked · on disk" if on_disk else "Unchecked"), "", "", installed_bytes
    if not state.get("implemented"):
        return "Disabled", "", blockers[0] if blockers else str(state.get("capability_detail") or ""), installed_bytes
    if state.get("ready"):
        return "Ready", "CHECKMARK", "", installed_bytes
    verified = state.get("verified")
    if verified is None:
        return "Cannot verify offline", "INFO", blockers[0] if blockers else "", installed_bytes or format_bytes(announced)
    if verified is False:
        size = installed_bytes or (format_bytes(announced) if announced else "")
        return (f"Missing · {size}" if size else "Missing"), "ERROR", blockers[0] if blockers else "", ""
    return "Needs Environment", "INFO", blockers[0] if blockers else "", installed_bytes


def engine_words(aggregate: Mapping) -> tuple[str, str, str]:
    """(headline, detail, unused line) for the ONE aggregate Runtime/Engine card.

    The bytes a component still needs come from two sources and the card says
    which: the pinned runtime payload is exact, a model payload only has the
    length its source announces, so a total that rests on those sentences is
    labelled `announced`. `unused` is only ever an invitation to review: the
    engine removes nothing here.
    """
    if not isinstance(aggregate, Mapping):
        return "Workflow not read", "", ""
    if not aggregate.get("valid", False):
        reason = str(aggregate.get("valid_reason") or "")
        return (f"Workflow invalid · {reason}" if reason else "Workflow invalid"), "", ""
    environments = aggregate.get("environments") or {}
    healthy = sum(1 for info in environments.values() if info.get("healthy"))
    detail = f"{healthy} of {len(environments)} worker environments healthy" if environments else "No worker environment needed"
    unused = tuple(aggregate.get("unused_components") or ())
    unused_bytes = int(aggregate.get("unused_bytes") or 0)
    unused_line = (
        f"Unused assets available · {format_bytes(unused_bytes)}"
        if unused_bytes
        else "No unused assets in this store"
    )
    if aggregate.get("all_ready"):
        return "All enabled components ready", detail, unused_line
    needs = tuple(aggregate.get("needs_work") or ())
    install = tuple(aggregate.get("can_install") or ())
    runtime = int(aggregate.get("runtime_bytes") or 0)
    announced = float(aggregate.get("announced_bytes") or 0.0)
    total = runtime + announced
    size = f" · {format_bytes(total)}" if total else ""
    if not announced and runtime:
        size += " pinned"
    elif announced:
        size += " announced" if not runtime else " (model payload announced)"
    if install:
        noun = "component" if len(install) == 1 else "components"
        verb = "requires" if len(install) == 1 else "require"
        return f"{len(install)} {noun} {verb} installation{size}", detail, unused_line
    if needs:
        noun = "component" if len(needs) == 1 else "components"
        return f"{len(needs)} {noun} cannot run in this build", detail, unused_line
    return f"{len(aggregate.get('components') or ())} enabled components · not ready", detail, unused_line
