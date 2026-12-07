from __future__ import annotations

import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any

from ..process import replace_atomic


SCHEMA = 1
ALLOWED_ACTIONS = {
    "check_model",
    "download_model",
    "generate",
    "repaint_texture",
    "enhance_detail",
    "clear_cache",
    # Component removal: drop the artifacts of ONE disabled component, exactly
    # those this build can prove it owns. The engine re-derives the desired plan
    # and refuses anything an enabled component or a live job still needs.
    "component_remove",
    # Transport lifetime: a generated result lives in a per-job directory until
    # Blender has imported it; this closes that directory once the import side
    # has verified the objects. It is not a store-wide cleanup and reaches no
    # model weights.
    "transport_finalize",
    "shutdown",
    # Runner provisioning: one installation transaction and its controls. The
    # actions exist here so a hand-written command cannot reach provisioning
    # with a payload that skips the notice acceptance the engine re-checks
    # (see engine/runtime_setup.py provision()).
    "runtime_install",
    "runtime_repair",
    "runtime_update",
    "runtime_uninstall",
    "runtime_health",
    "runtime_status",
    # Storage accounting: report what SculptR owns, and remove only what cleanup
    # can prove it owns. "preview" answers without touching a file; "apply" acts
    # on the automatic tier, which is the only tier the engine may act on alone.
    "storage_cleanup",
    # Full artifact integrity verification: hash the bytes at every registered
    # external place (and the managed copy answering a registered pin) off the
    # engine's own thread, reported through the task queue. The quick stat-based
    # location check stays an operator-side action; only this hashes checkpoints.
    "verify_artifacts",
}
RUNNER_ACTIONS = ALLOWED_ACTIONS - {
    "check_model",
    "download_model",
    "generate",
    "repaint_texture",
    "enhance_detail",
    "clear_cache",
    "component_remove",
    "transport_finalize",
    "shutdown",
    "storage_cleanup",
    "verify_artifacts",
}
JOB_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
IMAGE_SUFFIXES = {".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"}
MESH_SUFFIXES = {".glb", ".gltf", ".obj", ".ply"}


class CancelledError(Exception):
    pass


class CommandError(ValueError):
    pass


def atomic_write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream, ensure_ascii=False, separators=(",", ":"))
            stream.flush()
            os.fsync(stream.fileno())
        replace_atomic(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)


def read_json(path: Path, maximum_bytes: int = 1_048_576) -> dict[str, Any]:
    if path.stat().st_size > maximum_bytes:
        raise ValueError("JSON file is too large")
    with path.open("r", encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError("JSON root must be an object")
    return value


def contained_path(root: Path, relative: str) -> Path:
    candidate = Path(relative)
    if candidate.is_absolute() or not relative or ".." in candidate.parts:
        raise ValueError(f"Unsafe relative path: {relative}")
    resolved_root = root.resolve()
    resolved = (resolved_root / candidate).resolve()
    if not resolved.is_relative_to(resolved_root):
        raise ValueError(f"Path escapes root: {relative}")
    return resolved


def make_state(
    job_id: str,
    action: str,
    status: str,
    phase: str,
    message: str,
    *,
    completed_bytes: int = 0,
    total_bytes: int = 0,
    error_code: str | None = None,
    output: str | None = None,
) -> dict[str, Any]:
    percent = 0
    if total_bytes > 0:
        percent = min(100, max(0, round(completed_bytes * 100 / total_bytes)))
    elif status in {"installed", "completed"}:
        percent = 100
    state: dict[str, Any] = {
        "schema": SCHEMA,
        "job_id": job_id,
        "action": action,
        "status": status,
        "phase": phase,
        "percent": percent,
        "completed_bytes": completed_bytes,
        "total_bytes": total_bytes,
        "message": message,
        "updated_at": time.time(),
    }
    if error_code:
        state["error_code"] = error_code
    if output:
        state["output"] = output
    return state


def validate_command(command: dict[str, Any], expected_session: str) -> dict[str, Any]:
    if command.get("schema") != SCHEMA:
        raise CommandError("Unsupported command schema")
    if command.get("session") != expected_session:
        raise CommandError("Session token does not match")
    job_id = command.get("job_id")
    if not isinstance(job_id, str) or not JOB_ID_PATTERN.fullmatch(job_id):
        raise CommandError("Invalid job ID")
    action = command.get("action")
    if action not in ALLOWED_ACTIONS:
        raise CommandError("Unsupported action")
    if action == "shutdown" and "grace" in command:
        grace = command["grace"]
        if isinstance(grace, bool) or not isinstance(grace, (int, float)) or not 0.0 < grace <= 30.0:
            raise CommandError("shutdown grace must be a bounded positive number")
    if action in {"check_model", "download_model"}:
        if not isinstance(command.get("model_id"), str):
            raise CommandError("Model action requires model_id")
        if action == "download_model" and not isinstance(command.get("license_authorized", False), bool):
            raise CommandError("license_authorized must be boolean")
    if action in {"generate", "repaint_texture", "enhance_detail"}:
        _validate_inference(command, action)
    if action in RUNNER_ACTIONS:
        _validate_runner(command, action)
    if action == "storage_cleanup":
        _validate_storage(command)
    if action == "verify_artifacts":
        _validate_verify(command)
    if action == "component_remove":
        _validate_component(command)
    if action == "transport_finalize":
        _validate_transport(command)
    return command


def _validate_storage(command: dict[str, Any]) -> None:
    """Type the cleanup request: which tier, and whether anything may act.

    Two decisions travel here and nothing else. `tier` says how far the search
    reaches — "automatic" is the narrow, conclusive kind, "manual" is the
    rebuildable kind the user has to agree to — and `decision` says whether this
    job only reports ("preview") or removes ("apply"). An engine job that says
    apply for the manual tier without the user's confirmation is refused here.
    """
    payload = command.get("payload")
    if not isinstance(payload, dict):
        payload = {}
    tier = payload.get("tier", "automatic")
    decision = payload.get("decision", "preview")
    if tier not in {"automatic", "manual"}:
        raise CommandError("payload.tier must be automatic or manual")
    if decision not in {"preview", "apply"}:
        raise CommandError("payload.decision must be preview or apply")
    if decision == "apply" and tier == "manual" and payload.get("user_confirmed") is not True:
        raise CommandError("The manual tier needs the user's confirmation, not a job's")


def _validate_verify(command: dict[str, Any]) -> None:
    """Type the full-verification request: at most which pins, and nothing else.

    The request narrows the pass to named manifest paths; an absent or empty
    request verifies everything this store registers. No place, no digest and no
    verdict travels on the wire -- the engine reads the location document itself,
    so a command cannot smuggle a proof in beside the request for one.
    """
    payload = command.get("payload")
    if payload is None:
        return
    if not isinstance(payload, dict):
        raise CommandError("Full verification payload must be a mapping")
    pins = payload.get("pins")
    if pins is None:
        return
    if not isinstance(pins, (list, tuple)) or any(not isinstance(name, str) or not name for name in pins):
        raise CommandError("payload.pins must be a list of manifest paths")


def _validate_runner(command: dict[str, Any], action: str) -> None:
    """Type the runner payload: which workers this action covers, nothing else.

    A runner action states the transaction it owns -- the workers it provisions
    -- and that is the whole policy: no acceptance, no place, no notice verdict
    travels on the wire. A payload that carries an older build's keys (an
    acceptance, a place, who declared it) is typed here and ignored downstream,
    so reviving an old command cannot bring back an older decision.
    """
    payload = command.get("payload")
    if not isinstance(payload, dict):
        raise CommandError("Runner action requires a payload")
    profiles = payload.get("profiles")
    if not isinstance(profiles, (list, tuple)):
        raise CommandError("payload.profiles must be a list of worker profiles")
    if any(not isinstance(name, str) for name in profiles):
        raise CommandError("payload.profiles must be strings")
    if action in {"runtime_install", "runtime_repair", "runtime_update"} and not profiles:
        raise CommandError("Runner provisioning requires at least one worker profile")


def _validate_inference(command: dict[str, Any], action: str) -> None:
    inputs = command.get("inputs")
    settings = command.get("settings")
    output_directory = command.get("output_directory")
    if not isinstance(inputs, dict) or not isinstance(settings, dict):
        raise CommandError("Inference requires inputs and settings")
    if not isinstance(output_directory, str) or not Path(output_directory).is_absolute():
        raise CommandError("output_directory must be absolute")
    required = {"front"} if action == "generate" else {"mesh", "front"}
    allowed = {"front", "left", "right", "back"} | ({"mesh"} if action != "generate" else set())
    if set(inputs) - allowed:
        raise CommandError("Unsupported input field")
    for name in required:
        if not inputs.get(name):
            raise CommandError(f"Missing required input: {name}")
    for name, raw_path in inputs.items():
        if raw_path is None:
            continue
        if not isinstance(raw_path, str):
            raise CommandError(f"Invalid input path: {name}")
        path = Path(raw_path)
        suffixes = MESH_SUFFIXES if name == "mesh" else IMAGE_SUFFIXES
        if not path.is_absolute() or not path.is_file() or path.suffix.lower() not in suffixes:
            raise CommandError(f"Invalid input file: {name}")
    if settings.get("quality") not in {"fast", "high", "ultra"}:
        raise CommandError("quality must be fast, high, or ultra")
    faces = settings.get("faces")
    seed = settings.get("seed")
    # The face value stays the budget the job record has always carried; the
    # backends consume no face budget and it promises no topology (T-074).
    if not isinstance(faces, int) or isinstance(faces, bool) or not 2_000 <= faces <= 1_000_000:
        raise CommandError("faces must be between 2000 and 1000000")
    # T-074: the requested minimum was 1,000 VERTICES, not 2,000 faces, and a
    # face count is not a vertex count. The vertex target is optional: absent or
    # 0 keeps the mesh as sampled, anything positive names the vertex count the
    # engine decimates toward and then reports the counts it actually reached.
    vertex_target = settings.get("vertex_target", 0)
    if (
        not isinstance(vertex_target, int)
        or isinstance(vertex_target, bool)
        or not (vertex_target == 0 or 1_000 <= vertex_target <= 1_000_000)
    ):
        raise CommandError("vertex_target must be 0 (as sampled) or between 1000 and 1000000")
    if not isinstance(seed, int) or isinstance(seed, bool) or not 0 <= seed <= 2_147_483_647:
        raise CommandError("seed must be between 0 and 2147483647")
    if not isinstance(settings.get("texture"), bool):
        raise CommandError("texture must be boolean")
    if settings.get("texture_size") not in {1024, 2048, 4096}:
        raise CommandError("texture_size must be 1024, 2048, or 4096")
    # The workflow the user wants travels as names, never as paths or bytes: the
    # engine re-derives what it needs from the registry, and a disabled
    # background-removal component means every supplied view must already carry
    # a matte -- a policy the preprocessing half enforces, typed here so a
    # hand-written command cannot skip it.
    if "auto_remove_background" in command:
        if not isinstance(command["auto_remove_background"], bool):
            raise CommandError("auto_remove_background must be boolean")
    if "workflow" in command:
        value = command["workflow"]
        if not isinstance(value, (list, tuple)) or any(not isinstance(name, str) for name in value):
            raise CommandError("workflow must be a list of component names")
        # The list is recorded verbatim into the job's durable row, so it stays
        # bounded here: a component id is a name from the registry, never a path,
        # and a hand-written command cannot grow the record behind the panel.
        if len(value) > 8 or any(len(name) > 64 for name in value):
            raise CommandError("workflow must be at most eight component names")
    if "geometry_component" in command and not isinstance(command["geometry_component"], str):
        raise CommandError("geometry_component must name one component")
    # Which Blender document this job's result is meant for. The import side may
    # receive a result only while that document is the one open, so the identity
    # travels with the request rather than being guessed from a path. Optional
    # because a command an older build wrote names no document -- and a row that
    # names no document is never an authorized destination, so its result stays
    # recoverable through the explicit Import action rather than being inserted.
    if "destination" in command:
        _validate_destination(command["destination"])


def _validate_destination(value: Any) -> None:
    """Type a recorded destination: a document, not a path alone."""
    if not isinstance(value, dict):
        raise CommandError("destination must be a mapping")
    token = value.get("token")
    if not isinstance(token, str) or not JOB_ID_PATTERN.fullmatch(token):
        raise CommandError("destination.token must be an identity")
    for name in ("project_path", "scene"):
        entry = value.get(name)
        if entry is None:
            continue
        if not isinstance(entry, str) or len(entry) > 1024:
            raise CommandError(f"destination.{name} must be a bounded string")
    # An unsaved document honestly names no path; the token and Blender's own
    # session identity are what still separate two windows over one file.
    for name in ("session_uid", "pid"):
        entry = value.get(name)
        if entry is None:
            continue
        if isinstance(entry, bool) or not isinstance(entry, int) or entry < 0:
            raise CommandError(f"destination.{name} must be a non-negative integer")
    saved = value.get("saved")
    if saved is not None and not isinstance(saved, bool):
        raise CommandError("destination.saved must be boolean")


def _validate_component(command: dict[str, Any]) -> None:
    """Type a component removal: which component, the desired plan, and consent.

    Nothing here decides whether the removal is safe — the engine re-derives the
    plan from `enabled` and refuses an artifact an enabled component or a live
    job still needs. This only says the request names one real component, states
    the whole desired set (so a missing name cannot read as "remove everything
    else's dependency"), and carries the user's own confirmation.
    """
    payload = command.get("payload")
    if not isinstance(payload, dict):
        raise CommandError("Component removal requires a payload")
    component_id = payload.get("component_id")
    if not isinstance(component_id, str):
        raise CommandError("payload.component_id must name one component")
    enabled = payload.get("enabled")
    if not isinstance(enabled, (list, tuple)) or any(not isinstance(name, str) for name in enabled):
        raise CommandError("payload.enabled must be a list of component names")
    if component_id in set(enabled):
        raise CommandError("An enabled component cannot be removed; uncheck it first")
    if payload.get("user_confirmed") is not True:
        raise CommandError("Component removal needs the user's confirmation")


def _validate_transport(command: dict[str, Any]) -> None:
    """Type the closing of one job's transport directory, and nothing wider."""
    payload = command.get("payload")
    if not isinstance(payload, dict):
        raise CommandError("Transport action requires a payload")
    job_id = payload.get("job_id")
    if not isinstance(job_id, str) or not JOB_ID_PATTERN.fullmatch(job_id):
        raise CommandError("payload.job_id must be a job id")
    directory = payload.get("directory")
    if not isinstance(directory, str) or not Path(directory).is_absolute():
        raise CommandError("payload.directory must be absolute")
    if payload.get("decision") not in {"clean", "keep"}:
        raise CommandError("payload.decision must be clean or keep")
    # What the Blender side decided about the import, so the job's durable record
    # can say the same. A row that says `imported` is never offered automatically
    # a second time, even when `keep` left its directory in place.
    import_state = payload.get("import_state")
    if import_state is not None and import_state not in {"imported", "failed"}:
        raise CommandError("payload.import_state must be imported or failed")
    detail = payload.get("detail")
    if detail is not None and (not isinstance(detail, str) or len(detail) > 256):
        raise CommandError("payload.detail must be a bounded string")
