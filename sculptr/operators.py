from pathlib import Path
import os
import shutil
import uuid
from typing import Any, Mapping

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

from .bridge import get_client
from .bridge import initialize as initialize_engine
from .bridge import settings_from_context
from .catalog import geometry_model_id, get_model
from .ownership import authorized, belonging, describe
from .properties import get_models_directory, get_preferences
from .runtime_manifest import PROFILES as RUNNER_PROFILES
from .ui import arm_discard, clear_discard, discard_armed, set_engine_notice
from .workflow import GEOMETRY_COMPONENTS, component_ids, stage_selection
from .ui_helpers import (
    IMAGE_VIEWS,
    IMAGE_SLOTS,
    VIEW_WORD,
    IN_PROGRESS_STATUSES,
    blocking_label,
    find_model_state,
    find_transfer,
    format_bytes,
    iter_jobs,
    normalize_status,
    read_field,
    result_path,
    saved_bytes_label,
    transfer_busy,
    transfer_for_model,
    transfer_progress,
    validate_image_path,
)


# The slot items ARE the canonical identity in `ui_helpers.IMAGE_VIEWS`: one
# label per view, the engine's own order, and a description that says what the
# button does to that view. A picker whose label disagrees with the tile above
# it is the confusion this panel must not have.
IMAGE_SLOT_ITEMS = tuple(
    (
        slot,
        word,
        f"The {word} view input"
        + (" — the required single-image input" if slot == "main" else " — an optional four-view input"),
    )
    for slot, _view, word in IMAGE_VIEWS
)


def _slot_property(slot):
    return "main_image" if slot == "main" else f"{slot}_image"


def _submit(context, action, payload):
    return str(get_client(context).submit(action, payload))


def _settings_payload(settings):
    return {
        "quality": settings.quality,
        "faces": settings.faces,
        # T-074: the live topology control is a VERTEX target (0 = as sampled).
        # getattr keeps a settings object that predates the property (old saved
        # scenes, test doubles) answering the pre-control behaviour instead of
        # raising mid-draw.
        "vertex_target": (
            int(getattr(settings, "vertex_target", 0) or 0)
            if getattr(settings, "reduce_mesh", False)
            else 0
        ),
        "texture": settings.use_texture,
        "texture_size": int(settings.texture_size),
        "seed": settings.seed,
    }


def _image_inputs(settings, mesh=None):
    inputs = {
        "front": settings.main_image or None,
        "left": settings.left_image or None,
        "right": settings.right_image or None,
        "back": settings.back_image or None,
    }
    if mesh is not None:
        inputs["mesh"] = str(mesh)
    return inputs


def _output_directory(context):
    """Per-job transport directory: the result lives here until Blender imports it.

    The directory is named before the job exists because the job's own completed
    record has to name this directory for `transport_finalize` to be allowed to
    empty it -- ownership is proven from the record, not from a name. The older
    `.sculptr/outputs` root stays readable on the engine side so a result an older
    build left behind can still be imported, but nothing new is written there,
    which is what stops that folder becoming a permanent accumulation of every
    generation attempt.
    """
    return get_models_directory(context) / ".sculptr" / "transport" / uuid.uuid4().hex


def _workflow_enabled(settings) -> tuple[str, ...]:
    """The scene's checkboxes as component names."""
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


def _stages_for_job(settings, *, multiview: bool) -> tuple[tuple[str, ...], str]:
    """The stage set ONE generation job will run, and why it cannot run.

    Two things decide it, and both are stated here rather than inferred later:
    the checkboxes say what the user wants, and the images the request carries
    say which geometry mode the job can feed (extra views are the four-view
    route, a lone main image is the single-image route). The job's record then
    names that one mode, so the five rows, the payload's `geometry_component`
    and its catalog identity answer for the same mode instead of three claims
    that can disagree. Checking both geometry modes is not a preference to
    resolve in silence: one request carries one view set and one geometry
    worker, so the job runs neither and says why.
    """
    checked = _workflow_enabled(settings)
    geometry = "shape_mv" if multiview else "shape_single"
    wanted, why_not = stage_selection(checked)
    if not wanted:
        return (), why_not
    # The request's images, not the checkboxes, decide which geometry worker can
    # be fed, so the stage set the job will record takes that one mode; the
    # configuration is then the one the same rule checks on both sides -- the set,
    # the mode and the catalog identity are recorded as one claim.
    rest = tuple(name for name in wanted if name not in GEOMETRY_COMPONENTS)
    stages = component_ids((*rest, geometry))
    _recorded, why_not = stage_selection(
        stages,
        geometry_component=geometry,
        model_id=geometry_model_id(multiview),
    )
    if why_not:
        return (), why_not
    return stages, ""


def _blocking_notice(context) -> tuple[str, ...]:
    """Every operation that still holds the models folder, in the reader's words."""
    try:
        blockers = get_client(context).blocking_work()
    except Exception:
        return ()
    if not blockers:
        return ()
    return (f"Held by: {blocking_label({'blocking_work': blockers}, limit=120)}.",)


def _bridge_error_message(error: BaseException) -> str:
    return str(error).strip() or error.__class__.__name__


def _report_bridge_error(operator, error: BaseException, prefix: str = "") -> str:
    """Turn a bridge refusal into panel text and a report, never a traceback."""
    message = _bridge_error_message(error)
    if prefix:
        message = f"{prefix}: {message}"
    set_engine_notice(message)
    operator.report({"ERROR"}, message)
    return message


_RECOVERY_NOTICES = {
    "engine_not_confirmed_dead": (
        "Recovery deferred: the previous engine is still alive or its state cannot be "
        "verified, so no second engine was started and nothing was killed."
    ),
    "restart_backoff": (
        "Recovery deferred: the engine died repeatedly, so the restart waits "
        "{retry_in_seconds}s instead of crash-looping. Saved bytes are untouched."
    ),
    "start_failed": "The engine could not start: {message}",
}


def _recovery_notice(result: Mapping[str, Any]) -> str:
    """User-facing explanation of a `recover()` result, including why it waited."""
    if read_field(result, "started"):
        pid = read_field(result, "engine_pid", "")
        return f"Engine running (pid {pid})"
    reason = str(read_field(result, "reason", "unknown"))
    template = _RECOVERY_NOTICES.get(reason, "Recovery deferred ({reason}).")
    return template.format(
        retry_in_seconds=read_field(result, "retry_in_seconds", "a few seconds"),
        message=read_field(result, "message", "unknown error"),
    )


def _safe_recover(client, *, reason: str) -> dict[str, Any]:
    """`recover` raises when the root is unknown; report instead of escaping."""
    try:
        return dict(client.recover(reason=reason))
    except Exception as error:
        return {"started": False, "reason": "start_failed", "message": _bridge_error_message(error)}


def _transfer_context(context, required: str = "") -> tuple[Any, dict[str, Any]]:
    """(client, transfer record) for a panel-supplied transfer id; record may be empty."""
    client = get_client(context)
    if not required:
        return client, {}
    try:
        record = find_transfer(client.snapshot() or {}, required)
    except Exception:
        record = {}
    return client, record


def _model_is_downloading(context, model_id: str) -> bool:
    """True when this model already has a live job or a resumable transfer."""
    try:
        snapshot = get_client(context).snapshot() or {}
    except Exception:
        return False
    if normalize_status(find_model_state(snapshot, model_id).get("status")) in IN_PROGRESS_STATUSES:
        return True
    return transfer_busy(transfer_for_model(snapshot, model_id))


def bootstrap_engine() -> None:
    """Bind and start the engine once at enable time, off the draw loop.

    Never raises into Blender and never blocks: an unset models folder or an
    engine that cannot boot becomes panel text. The journals stay readable
    either way, so the panel still lists saved bytes and offers Start Engine.
    """
    try:
        if settings_from_context(bpy.context) is None:
            set_engine_notice("Set the models folder in the Folder panel, then press Start Engine.")
            return
        client = initialize_engine(bpy.context)
        snapshot = client.snapshot() or {}
    except Exception as error:
        set_engine_notice(f"The engine is not running yet: {_bridge_error_message(error)}")
        return
    if read_field(snapshot, "engine_alive"):
        set_engine_notice(f"Engine running (pid {read_field(snapshot, 'engine_pid', '')})")
        return
    set_engine_notice(_recovery_notice(_safe_recover(client, reason="initialize")))


def _make_selectable(obj) -> bool:
    """Put one object into the selection through the supported API, or report it stayed out.

    Selection is per-object state in Blender, and an object the reader cannot see
    or grab is not a finished import; the read-back is the proof, not the call.
    """
    if getattr(obj, "hide_select", False):
        obj.hide_select = False
    try:
        obj.select_set(True)
    except Exception:
        return False
    try:
        return bool(obj.select_get())
    except Exception:
        return False


def _transport_images_still_needed(scene, transport: Path) -> list[str]:
    """Images whose pixels this scene still reads from a file inside `transport`.

    The glTF importer keeps a texture inside the container it wrote, so an image
    that already owns its pixels (`is_embedded`) survives the container's removal,
    while one that resolves to a file under this job's transport directory would
    lose its data. An image whose attributes this build does not expose counts as
    still needed: the safe direction is keeping bytes the scene may read, never
    guessing they are unused.
    """
    wanted = Path(transport).resolve()
    needed: list[str] = []
    for obj in (getattr(scene, "objects", ()) or ()):
        for slot in getattr(obj, "material_slots", ()) or ():
            graph = getattr(getattr(slot, "material", None), "graph", None)
            for node in (getattr(graph, "nodes", ()) or ()):
                image = getattr(node, "image", None)
                if image is None:
                    continue
                if getattr(image, "is_embedded", None) is True:
                    continue
                raw = str(getattr(image, "filepath", "") or "")
                if not raw:
                    continue
                try:
                    resolved = Path(bpy.path.abspath(raw)).expanduser().resolve()
                except (OSError, ValueError):
                    needed.append(image.name)
                    continue
                if resolved.parent == wanted:
                    needed.append(image.name)
    return needed


IMPORT_MARKER = "sculptr_job"


def _imported_objects(scene, job_id: str) -> tuple[str, ...]:
    """Which objects in THIS scene name the job that produced them.

    The marker is a custom property on every object the import created, so the
    answer survives a save, survives the loss of the scene's pointer, and needs
    no journal to be believed: an interrupted recovery that never acknowledged
    the import still leaves the mesh standing here, and the next timer must not
    add a second copy of it. A job id that names no object never matches.
    """
    if not job_id:
        return ()
    found = []
    for obj in getattr(scene, "objects", ()) or ():
        try:
            if job_id == str(obj[IMPORT_MARKER]):
                found.append(obj.name)
        except (KeyError, TypeError, IndexError):
            continue
    return tuple(found)


def _import_glb(context, path: Path, job_id: str = "") -> tuple[bool, str]:
    """Import on Blender's MAIN THREAD and verify the datablocks landed.

    Every caller of this is Blender-side code that runs where the scene may be
    edited: a panel button's `execute`, or a `bpy.app.timers` callback, which the
    application runs only while the main thread is free. Nothing here belongs in
    the engine's process, which has no scene to import into. The verification is
    what lets the transport directory be emptied afterwards: "the job completed"
    is not the same fact as "this scene owns the mesh", and a generation whose
    import failed keeps its result on disk for Retry Import.
    """
    scene = getattr(context, "scene", None) or bpy.context.scene
    already = _imported_objects(scene, job_id)
    if already:
        # The job's result is already standing in this scene under its own marker,
        # so this is a missed acknowledgement rather than a missing import: adding
        # the mesh again would put two copies of one generation here, and the
        # answer says which objects to look at.
        return False, f"already imported into this scene as {', '.join(already)}; nothing added a second time"
    before = {obj.name for obj in scene.objects}
    try:
        outcome = bpy.ops.import_scene.gltf(filepath=str(path))
    except Exception as error:
        return False, f"{error.__class__.__name__}: {error}"
    if not (isinstance(outcome, (set, frozenset)) and "FINISHED" in outcome):
        return False, "Blender did not finish the import"
    added = [obj for obj in scene.objects if obj.name not in before]
    meshes = [obj for obj in added if obj.type == "MESH"]
    if not meshes:
        return False, "the import added no mesh datablock to this scene"
    if not any(len(obj.data.vertices) for obj in meshes):
        return False, "every imported mesh datablock holds no vertices"
    # What draws an object is the scene's own view layers: an object linked into
    # the scene but absent from them stays invisible, so the link is verified
    # where it is drawn rather than assumed from whatever context the callback
    # happens to run in.
    layers = tuple(getattr(scene, "view_layers", ()) or ())
    if not layers:
        return False, "this scene owns no view layer, so nothing would draw the import"
    for obj in meshes:
        absent = [layer.name for layer in layers if obj.name not in layer.objects]
        if absent:
            return False, f"the imported mesh {obj.name} is absent from view layer(s) {', '.join(absent)}"
    try:
        bpy.context.view_layer.update()
    except Exception as error:
        return False, f"the scene did not evaluate the imported objects ({error.__class__.__name__}: {error})"
    for obj in added:
        obj.hide_viewport = False
        obj.hide_render = False
    unselectable = [obj.name for obj in meshes if not _make_selectable(obj)]
    # Hierarchy, materials and geometry travel as the importer's own result; the
    # counts below are the evidence the reader's row reports, never a claim that
    # anything was rebuilt here. The user's project is not saved.
    vertices = sum(len(obj.data.vertices) for obj in meshes)
    materials = sum(len(obj.data.materials) for obj in meshes)
    parents = sum(1 for obj in added if obj.parent is not None)
    detail = f"{len(meshes)} mesh(es) with {vertices} vertices, {materials} material(s), {parents} linked to a parent"
    if unselectable:
        detail = f"{detail}; not selectable: {', '.join(unselectable)}"
    if job_id:
        # The job id is written onto what the importer created, so "is this
        # generation already in this scene?" is answerable from the scene itself,
        # without a journal, a session or a pointer that a crash may have eaten.
        marked = 0
        for obj in added:
            try:
                obj[IMPORT_MARKER] = job_id
                marked += 1
            except (TypeError, ValueError):
                continue
        if marked:
            detail = f"{detail}; {marked} object(s) marked as job {job_id}"
    return True, detail


def _finalize_transport(context, path: Path, detail: str = "") -> None:
    """Ask the engine to empty this job's transport directory, once verified.

    The engine decides; Blender only names the job and the directory it just
    verified, and the engine refuses unless the job's own completed record owns
    that directory. A failed or unfinished generation keeps its directory, so a
    retry reads the same result rather than regenerating it.
    """
    settings = getattr(context.scene, "sculptr", None)
    if settings is None:
        return
    job_id = str(getattr(settings, "generation_job_id", "") or "")
    directory = str(getattr(settings, "transport_directory", "") or "")
    if not job_id or not directory or Path(directory).resolve() != Path(path).parent.resolve():
        # A result the user saved or imported from somewhere else owns no
        # transport directory here; nothing is deleted on a guess.
        return
    # Blender's own evidence rule on top of the engine's ownership rule: a scene
    # whose images still resolve to a file inside this directory is not done with
    # that directory, so the request says `keep` and the bytes stay.
    scene = getattr(context, "scene", None) or bpy.context.scene
    needed = _transport_images_still_needed(scene, Path(path).parent)
    if needed:
        set_engine_notice(
            f"Import kept the job's folder: {len(needed)} image(s) still read from it "
            f"({', '.join(needed)[:80]})"
        )
    try:
        _submit(
            context,
            "transport_finalize",
            {
                "job_id": job_id,
                "directory": directory,
                "decision": "keep" if needed else "clean",
                "models_directory": str(get_models_directory(context)),
                # The verdict the Blender side reached, so the engine's durable
                # record says the same thing the panel said: this job's result
                # was received. A row that says `imported` is never offered
                # automatically a second time, whatever kept its directory.
                "import_state": "imported",
                "detail": detail[:120],
            },
        )
    except Exception:
        # The import already happened; a bridge that refused the clean-up leaves
        # the directory in place, which is the safe direction.
        return


def _models_root_of(path: Path) -> Path | None:
    """The models root a produced file belongs to, by its `.sculptr` marker."""
    for parent in path.parents:
        if (parent / ".sculptr").is_dir():
            return parent
    return None


def _recoverable_result(jobs: Mapping) -> tuple[float, Path, str] | None:
    """The newest completed generation THIS document may receive, still on disk.

    Two facts decide it, and both are durable records rather than a scene pointer:

    * the row names a destination -- the document token, project path and scene
      name written when the job was queued -- that `ownership.authorized` accepts
      for the document open now. A row from an older build names no destination,
      and an unknown scene is never an authorized destination: its result stays
      recoverable through the Results rows, it is never inserted automatically;
    * the row does not already say `import_state="imported"`, which the engine
      records once an import verified and the clean-up request was accepted. That
      is what keeps "return to Project A" from adding the mesh a second time,
      even when the job's transport directory was kept because the scene's images
      still read from it.

    The result still sitting in a job-owned transport directory remains the
    evidence that no clean-up claimed it. Shared by the import timer and Retry
    Import; both act only for the document they run in.
    """
    candidates = []
    for row in jobs.values():
        if str(row.get("action") or "") != "generate" or str(row.get("status") or "") != "completed":
            continue
        if str(row.get("import_state") or "") == "imported":
            continue
        if not authorized(row.get("destination")):
            continue
        produced = Path(result_path(row)).expanduser()
        root = _models_root_of(produced)
        if produced.is_file() and root is not None and (root / ".sculptr" / "transport").resolve() in produced.parent.parents:
            candidates.append((float(row.get("updated_at") or 0.0), produced, str(row.get("job_id") or "")))
    return max(candidates) if candidates else None


def recoverable_results(jobs: Mapping) -> tuple[Mapping[str, Any], ...]:
    """Every result still on disk, each labelled with the project it belongs to.

    This is the honest view the Results rows draw: a generation from another
    project is listed, never imported on its behalf. `belongs` is the reader's
    word for what ownership decided — `this project` (the live document this
    session minted), `same file, confirm` (the same saved file and scene, opened
    in a runtime this module has not minted: the user confirms the import),
    `another project`, or `older build` for a row an older build wrote, whose
    scene is unknowable. Nothing here acts; the label exists so a person can
    choose, and only the automatic path consults `authorized`.
    """
    listed = []
    for row in jobs.values():
        if str(row.get("action") or "") != "generate":
            continue
        produced = Path(result_path(row)).expanduser()
        if not produced.is_file():
            continue
        recorded = row.get("destination") if isinstance(row.get("destination"), Mapping) else {}
        listed.append(
            {
                "job_id": str(row.get("job_id") or ""),
                "path": str(produced),
                "updated_at": float(row.get("updated_at") or 0.0),
                "status": str(row.get("status") or ""),
                "imported": str(row.get("import_state") or "") == "imported",
                "belongs": belonging(recorded),
                "project_path": str(recorded.get("project_path") or ""),
                "scene": str(recorded.get("scene") or ""),
            }
        )
    return tuple(sorted(listed, key=lambda entry: -entry["updated_at"]))


def _auto_import_poll() -> float:
    """Import a finished generation when the main thread is free.

    Registered as a `bpy.app.timers` callback: the application calls those only
    while the main thread is free, which is the one place a scene edit is legal.
    The state is read back from the job archive rather than trusted from a scene
    pointer, so a session that died mid-import recovers on the next start.
    """
    settings = getattr(getattr(bpy.context, "scene", None), "sculptr", None)
    if settings is None:
        return 1.0
    if str(getattr(settings, "import_state", "") or "") not in {"", "pending"}:
        # Already imported, importing, or a failure the reader has a Retry Import
        # button for: nothing here repeats an import.
        return 1.0
    job_id = str(getattr(settings, "generation_job_id", "") or "")
    try:
        # One read of the job registry serves both paths: the settled job this
        # session owns, and (when no scene pointer survived) the archive walk that
        # recovers a result no import has claimed.
        jobs = (get_client(bpy.context).snapshot(None) or {}).get("jobs") or {}
    except Exception:
        return 1.0
    if not job_id:
        # The session that closed before importing leaves no scene pointer behind,
        # and a document that opened after another project was closed has no
        # pointer either: the recovery read answers ONLY for a job that names
        # this document as its destination. A result from a different project
        # stays in the Results rows -- it is never inserted here just because it
        # is the newest GLB in the store.
        recovered = _recoverable_result(jobs)
        if recovered is None:
            return 1.0
        _updated, produced, recovered_id = recovered
        settings.generation_job_id = recovered_id
        settings.transport_directory = str(produced.parent)
        settings.result_glb = str(produced)
        settings.import_state = "pending"
        return 1.0
    job = jobs.get(job_id) or {}
    if job and not authorized(job.get("destination")):
        # A scene pointer that names a job queued for a different document (a
        # reopened or duplicated .blend) is detached here: nothing from that
        # document is imported into this one automatically, and the next poll
        # takes the gated recovery path.
        settings.generation_job_id = ""
        settings.transport_directory = ""
        settings.result_glb = ""
        settings.import_state = ""
        return 1.0
    if str(job.get("status") or "") != "completed":
        return 1.0
    result = Path(result_path(job)).expanduser()
    if not result.is_file():
        settings.import_state = "recovering"
        return 1.0
    settings.result_glb = str(result)
    settings.import_state = "importing"
    scene = getattr(bpy.context, "scene", None)
    already = _imported_objects(scene, job_id)
    if already:
        # The mesh is standing in this scene under this job's marker, so the
        # import already happened even if the acknowledgement never landed (an
        # interrupted recovery). The record is repaired, not repeated: the scene
        # says completed, and the same verified verdict is sent once more so the
        # journal can stop calling this result unreceived.
        settings.import_state = "completed"
        settings.import_detail = f"already imported into this scene as {', '.join(already)}; nothing added a second time"
        set_engine_notice(f"Auto-import: {settings.import_detail}")
        _finalize_transport(bpy.context, result, settings.import_detail)
        return 1.0
    imported, detail = _import_glb(bpy.context, result, job_id)
    settings.import_state = "completed" if imported else "failed"
    settings.import_detail = detail
    set_engine_notice(f"Auto-import: {detail}" if imported else f"Auto-import failed: {detail}")
    if imported:
        _finalize_transport(bpy.context, result, detail)
    return 1.0


class SCULPTR_OT_choose_image(bpy.types.Operator):
    bl_idname = "sculptr.choose_image"
    bl_label = "Choose Image"
    # The picker belongs to one view only. It deliberately does not touch the
    # drop destination: picking a file for Back must not decide where the next
    # dragged image lands.
    bl_description = "Choose the file that becomes this view's input, replacing any file that view holds"

    filepath: StringProperty(subtype="FILE_PATH", options={"SKIP_SAVE"})
    filter_glob: StringProperty(default="*.png;*.jpg;*.jpeg;*.webp", options={"HIDDEN"})
    slot: EnumProperty(items=IMAGE_SLOT_ITEMS, default="main", options={"SKIP_SAVE"})

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        valid, message = validate_image_path(self.filepath)
        if not valid:
            self.report({"ERROR"}, message)
            return {"CANCELLED"}
        settings = context.scene.sculptr
        setattr(settings, _slot_property(self.slot), str(Path(self.filepath).resolve()))
        return {"FINISHED"}


class SCULPTR_OT_clear_image(bpy.types.Operator):
    bl_idname = "sculptr.clear_image"
    bl_label = "Clear Image"
    # Only the tile's own Clear empties that one view; nothing else can lose a
    # file because this button was pressed.
    bl_description = "Empty this view only; the other views keep their files"

    slot: EnumProperty(items=IMAGE_SLOT_ITEMS, default="main", options={"SKIP_SAVE"})

    def execute(self, context):
        setattr(context.scene.sculptr, _slot_property(self.slot), "")
        return {"FINISHED"}


class SCULPTR_OT_drop_image(bpy.types.Operator):
    bl_idname = "sculptr.drop_image"
    bl_label = "Use Image in SculptR"
    # Blender 5.2 gives a drop no coordinates and no owning panel element:
    # `poll_drop` sees only the area type, so no preview tile can be the target.
    # The destination is therefore a stated, visible selection the user sets
    # before dropping, and this handler honours only that -- it never picks a
    # slot for the file and never reports a slot the user did not ask for.
    bl_description = (
        "Put the dropped image into the view the sidebar names as the selected "
        "destination, replacing the file that view holds; the destination never "
        "moves by itself"
    )

    filepath: StringProperty(subtype="FILE_PATH", options={"SKIP_SAVE"})

    def execute(self, context):
        valid, message = validate_image_path(self.filepath)
        if not valid:
            self.report({"ERROR"}, message)
            return {"CANCELLED"}
        settings = context.scene.sculptr
        slot = settings.last_image_slot if settings.last_image_slot in IMAGE_SLOTS else "main"
        if str(getattr(settings, "image_mode", "single")) != "four":
            # T-074 P8: Single Image reads the Front view alone, so a destination
            # left over from a Four-View session cannot silently fill a view this
            # run never reads. The clamp happens at the drop, the one place a
            # hidden slot could still receive bytes.
            slot = "main"
        property_name = _slot_property(slot)
        previous = getattr(settings, property_name)
        setattr(settings, property_name, str(Path(self.filepath).resolve()))
        word = VIEW_WORD[slot]
        self.report(
            {"INFO"},
            f"Destination {word} ← {Path(self.filepath).name}"
            + (
                f" (replaced {Path(previous).name}); set the destination again for another image"
                if previous
                else ""
            ),
        )
        return {"FINISHED"}


class SCULPTR_OT_set_drop_view(bpy.types.Operator):
    bl_idname = "sculptr.set_drop_view"
    bl_label = "Set Drop Destination"
    # The selection the drop handler reads. One button per view, drawn as its own
    # row under the tiles, so the affordance and the effect are the same words.
    bl_description = (
        "Select the view that an image dropped onto the 3D viewport will fill; "
        "the drop replaces that view's file and stays selected until changed. "
        "Blender cannot tell which tile a drop happened over, so this selection "
        "is the destination"
    )

    slot: EnumProperty(items=IMAGE_SLOT_ITEMS, default="main", options={"SKIP_SAVE"})

    def execute(self, context):
        context.scene.sculptr.last_image_slot = (
            self.slot if self.slot in IMAGE_SLOTS else "main"
        )
        return {"FINISHED"}


class SCULPTR_OT_select_image_mode(bpy.types.Operator):
    bl_idname = "sculptr.select_image_mode"
    bl_label = "Select Geometry Input Mode"
    # The one decision the Generate tab and the engine share: how many views this
    # generation reads. The tab greys the modes this store cannot run and states
    # why, so a press only ever moves between options the reader can see.
    bl_description = (
        "Choose how many views this generation reads: Single Image sends the "
        "Front view alone and Four Views sends Front, Left, Back and Right. "
        "The view files already chosen stay where they are"
    )

    mode: EnumProperty(
        items=(
            ("single", "Single Image", "Generate from the Front view alone"),
            ("four", "Four Views", "Generate from the Front, Left, Back and Right views"),
        ),
        default="single",
        options={"SKIP_SAVE"},
    )

    def execute(self, context):
        context.scene.sculptr.image_mode = self.mode
        return {"FINISHED"}


class SCULPTR_FH_image_drop(bpy.types.FileHandler):
    bl_idname = "SCULPTR_FH_image_drop"
    bl_label = "SculptR image drop"
    bl_import_operator = "sculptr.drop_image"
    bl_file_extensions = ".png;.jpg;.jpeg;.webp"

    @classmethod
    def poll_drop(cls, context):
        return bool(context.area and context.area.type == "VIEW_3D")


class SCULPTR_OT_change_models_folder(bpy.types.Operator):
    bl_idname = "sculptr.change_models_folder"
    bl_label = "Change Models Folder"
    bl_description = "Choose where SculptR stores models and runtime state"

    directory: StringProperty(subtype="DIR_PATH", options={"SKIP_SAVE"})

    def invoke(self, context, event):
        self.directory = str(get_models_directory(context))
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        directory = Path(self.directory).expanduser().resolve()
        if not directory.is_dir():
            self.report({"ERROR"}, "Choose an existing folder")
            return {"CANCELLED"}
        client = get_client(context)
        # One authority owns the gate: `blocking_work` names every operation that
        # still holds the models folder, so the refusal can blame the thing that
        # actually holds it -- a paused transfer, a running job -- instead of
        # asserting "a download is running" whatever the store contained, which
        # trapped users facing a folder change with nothing running at all.
        try:
            blockers = client.blocking_work()
        except Exception as error:
            _report_bridge_error(self, error, prefix="Cannot check running downloads")
            return {"CANCELLED"}
        if blockers:
            self.report(
                {"ERROR"},
                f"Models folder is held by: {blocking_label({'blocking_work': blockers}, limit=60)}. "
                "Pause, resume or discard it first.",
            )
            return {"CANCELLED"}
        get_preferences(context).models_directory = str(directory)
        try:
            # The engine follows the new root now: `configure` retires the old
            # session and starts a client bound to the folder just chosen.
            client.configure(directory)
        except Exception as error:
            # The folder is already the user's; the engine can be started later
            # with Start Engine, which reads this same preference.
            message = _report_bridge_error(
                self, error, prefix="Models folder set, but the engine did not start"
            )
            self.report({"WARNING"}, message)
            return {"FINISHED"}
        set_engine_notice("")
        self.report({"INFO"}, f"Models folder set to {directory}; the engine follows it")
        return {"FINISHED"}


class SCULPTR_OT_open_models_folder(bpy.types.Operator):
    bl_idname = "sculptr.open_models_folder"
    bl_label = "Open in Explorer"
    bl_description = "Open the models folder in the system file browser"

    def execute(self, context):
        directory = get_models_directory(context)
        if not directory.is_dir():
            self.report({"ERROR"}, "Models folder does not exist")
            return {"CANCELLED"}
        return bpy.ops.wm.path_open(filepath=str(directory))


class SCULPTR_OT_open_diagnostics(bpy.types.Operator):
    bl_idname = "sculptr.open_diagnostics"
    bl_label = "Open Diagnostics"
    bl_description = "Open the folder with engine logs, bridge logs, and archived job records"

    def execute(self, context):
        try:
            snapshot = get_client(context).snapshot() or {}
            logs = Path(str(read_field(snapshot, "log_path", ""))).parent
            archive = Path(str(read_field(snapshot, "jobs_path", "")))
        except Exception as error:
            _report_bridge_error(self, error, prefix="Diagnostics are unavailable")
            return {"CANCELLED"}
        target = logs if logs.is_dir() else archive
        if not target.is_dir():
            self.report({"ERROR"}, "Diagnostics have not been written yet")
            return {"CANCELLED"}
        return bpy.ops.wm.path_open(filepath=str(target))


class SCULPTR_OT_open_result_folder(bpy.types.Operator):
    bl_idname = "sculptr.open_result_folder"
    bl_label = "Open Output Folder"
    bl_description = "Open the folder that holds this job's generated result"

    def execute(self, context):
        settings = getattr(context.scene, "sculptr", None)
        result = Path(str(getattr(settings, "result_glb", "") or "")).expanduser()
        directory = result.parent if result.is_file() else Path(
            str(getattr(settings, "transport_directory", "") or "")
        ).expanduser()
        if not directory.is_dir():
            # A session that lost its pointers still has the store's transport
            # root, which is where a preserved result waits for Retry Import.
            directory = get_models_directory(context) / ".sculptr" / "transport"
        if not directory.is_dir():
            self.report({"ERROR"}, "No generated result folder exists")
            return {"CANCELLED"}
        return bpy.ops.wm.path_open(filepath=str(directory))


class SCULPTR_OT_model_action(bpy.types.Operator):
    bl_idname = "sculptr.model_action"
    bl_label = "Model Action"
    # Every management button on a card has to say what it does before it is
    # pressed: Blender shows "(undocumented operator)" when an action carries no
    # description, and that tooltip tells the user nothing while the button sits
    # under a model that holds gigabytes. The operator-level sentence names the
    # family; each item names its own action and what it never touches.
    bl_description = (
        "Queue one management operation for this model; it never removes files, "
        "re-downloads bytes another job is already saving, or changes what is pinned"
    )

    action: EnumProperty(
        items=(
            (
                "download",
                "Download",
                "Download the pinned files of this model into the models folder; "
                "an interrupted transfer resumes from its saved bytes",
            ),
            (
                "retry",
                "Retry",
                "Queue the download again for a model whose last attempt failed; "
                "bytes already saved on disk are kept and reused",
            ),
            (
                "check",
                "Check",
                "Read this model's pinned manifest and verify the size and digest "
                "of every file on disk; nothing is downloaded, written or removed",
            ),
        ),
        options={"SKIP_SAVE"},
    )
    model_id: StringProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        try:
            get_model(self.model_id)
            if self.action in {"download", "retry"}:
                if not getattr(bpy.app, "online_access", True):
                    self.report({"ERROR"}, "Enable Online Access in Blender Preferences")
                    return {"CANCELLED"}
                # A second click must not queue a second job for the same model:
                # the first one already owns the saved bytes.
                if _model_is_downloading(context, self.model_id):
                    self.report(
                        {"INFO"},
                        "This model is already downloading; saved bytes resume. Nothing new was queued.",
                    )
                    return {"FINISHED"}
            action = "check_model" if self.action == "check" else "download_model"
            _submit(
                context,
                action,
                {
                    "model_id": self.model_id,
                    "models_directory": str(get_models_directory(context)),
                },
            )
        except Exception as error:
            _report_bridge_error(self, error, prefix="Could not queue this request")
            return {"CANCELLED"}
        return {"FINISHED"}


class SCULPTR_OT_cancel_job(bpy.types.Operator):
    bl_idname = "sculptr.cancel_job"
    bl_label = "Cancel"
    bl_description = "Cancel this job while preserving resumable downloads"

    job_id: StringProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        if not self.job_id:
            self.report({"ERROR"}, "Job is not available yet")
            return {"CANCELLED"}
        try:
            get_client(context).cancel(self.job_id)
        except Exception as error:
            _report_bridge_error(self, error, prefix="Cancel failed")
            return {"CANCELLED"}
        return {"FINISHED"}


def _runner_busy(context) -> bool:
    """True while a runtime_* job is still writing bytes."""
    try:
        snapshot = get_client(context).snapshot() or {}
    except Exception:
        return False
    return any(
        str(job.get("action", "")).startswith("runtime_")
        and normalize_status(job.get("status")) in IN_PROGRESS_STATUSES
        for job in iter_jobs(snapshot)
    )


def _runner_declaration() -> dict[str, Any]:
    """What one runner action covers: the pinned worker profiles it provisions.

    Nothing else belongs on a runner payload. An older build also sent an
    acceptance (and, before that, a place); the payload narrowing in the bridge
    drops those keys and the journals drop them on read, so the card states the
    transaction only -- all pinned profiles in one installation box, because
    per-profile buttons would split one transaction into two.
    """
    return {
        "profiles": list(RUNNER_PROFILES),
    }


class SCULPTR_OT_runtime_action(bpy.types.Operator):
    bl_idname = "sculptr.runtime_action"
    bl_label = "Runner Action"
    bl_description = (
        "Queue one runner provisioning action: one installation box and its "
        "controls; provisioning needs no statement from you first"
    )

    action: EnumProperty(
        items=(
            ("install", "Install", "Download and install the 3D runner"),
            ("cancel", "Cancel", "Cancel the running runner job"),
            ("resume", "Resume", "Continue the interrupted runner job"),
            ("repair", "Repair", "Provision again for unhealthy profiles"),
            ("update", "Update", "Upgrade the runner to the pinned manifest"),
            ("uninstall", "Uninstall", "Remove the installed runner environments"),
            ("status", "Status", "Refresh the runner status"),
            ("health", "Health", "Re-check the installed runner environments"),
        ),
        options={"SKIP_SAVE"},
    )
    # Filled by the card for Cancel; falls back to the last submitted runner
    # job so a keyboard or script caller never has to track ids itself.
    job_id: StringProperty(default="", options={"SKIP_SAVE"})

    def execute(self, context):
        settings = context.scene.sculptr
        if self.action == "cancel":
            # Cancel is not a provisioning payload: the engine cancels a job
            # by id through its own channel, and the runner protocol
            # deliberately has no "runtime_cancel" an arbitrary payload could
            # smuggle next to the workers this action covers.
            job_id = self.job_id or str(getattr(settings, "runner_job_id", ""))
            if not job_id:
                self.report({"ERROR"}, "No runner job is available to cancel")
                return {"CANCELLED"}
            try:
                get_client(context).cancel(job_id)
            except Exception as error:
                _report_bridge_error(self, error, prefix="Cancel failed")
                return {"CANCELLED"}
            return {"FINISHED"}
        if self.action in {"install", "resume"} and _runner_busy(context):
            # Same reason as the model card: the running job already owns the
            # bytes, and a second provisioning job would race the first.
            self.report({"INFO"}, "The runner is already provisioning; saved bytes continue. Nothing new was queued.")
            return {"FINISHED"}
        # Resume has no wire action of its own: provisioning is idempotent and
        # install reopens the same intent journal, so Resume re-issues install
        # and the durable saved bytes continue instead of restarting.
        wire_action = "runtime_install" if self.action in {"install", "resume"} else f"runtime_{self.action}"
        payload = {
            **_runner_declaration(),
            "models_directory": str(get_models_directory(context)),
        }
        try:
            settings.runner_job_id = _submit(context, wire_action, payload)
        except Exception as error:
            _report_bridge_error(self, error, prefix="Could not queue the runner request")
            return {"CANCELLED"}
        return {"FINISHED"}


class SCULPTR_OT_initialize_engine(bpy.types.Operator):
    bl_idname = "sculptr.initialize_engine"
    bl_label = "Start Engine"
    bl_description = (
        "Bind the download engine to the models folder and start it, or recover it "
        "if it died. Saved bytes resume from where they stopped"
    )

    def execute(self, context):
        try:
            client = initialize_engine(context)
        except Exception as error:
            _report_bridge_error(self, error, prefix="The engine cannot start")
            return {"CANCELLED"}
        if read_field(client.snapshot() or {}, "engine_alive"):
            notice = f"Engine running (pid {read_field(client.snapshot() or {}, 'engine_pid', '')})"
            set_engine_notice(notice)
            self.report({"INFO"}, notice)
            return {"FINISHED"}
        notice = _recovery_notice(_safe_recover(client, reason="initialize"))
        set_engine_notice(notice)
        if notice.startswith("Engine running"):
            self.report({"INFO"}, notice)
            return {"FINISHED"}
        self.report({"WARNING"}, notice)
        return {"CANCELLED"}


class SCULPTR_OT_recover_engine(bpy.types.Operator):
    bl_idname = "sculptr.recover_engine"
    bl_label = "Recover Engine"
    bl_description = (
        "Restart the engine after a crash, reboot, or lost network. Interrupted "
        "downloads continue from their verified saved bytes"
    )

    def execute(self, context):
        try:
            client = get_client(context)
        except Exception as error:
            _report_bridge_error(self, error, prefix="Recovery is unavailable")
            return {"CANCELLED"}
        notice = _recovery_notice(_safe_recover(client, reason="user_recovery"))
        set_engine_notice(notice)
        if notice.startswith("Engine running"):
            self.report({"INFO"}, notice)
            return {"FINISHED"}
        self.report({"WARNING"}, notice)
        return {"CANCELLED"}


class SCULPTR_OT_stop_engine(bpy.types.Operator):
    bl_idname = "sculptr.stop_engine"
    bl_label = "Stop Engine"
    bl_description = (
        "Stop the worker now and keep every committed byte; transfers resume "
        "from their saved bytes and no worker is left running"
    )

    def execute(self, context):
        try:
            client = get_client(context)
        except Exception as error:
            _report_bridge_error(self, error, prefix="The engine cannot be stopped")
            return {"CANCELLED"}
        # Said before the teardown: the work after this line blocks for a bounded
        # budget, and the reader must see what is happening while it blocks rather
        # than meet a frozen interface that says nothing about the engine.
        set_engine_notice("Stopping the engine — saved bytes stay resumable.")
        self.report({"INFO"}, "Stopping the engine; saved bytes stay resumable.")
        client.stop(reason="user_stop")
        snapshot = {}
        try:
            snapshot = client.snapshot() or {}
        except Exception:
            pass
        if read_field(snapshot, "engine_alive", False):
            self.report({"WARNING"}, "The engine is still answering; press Stop again or open Diagnostics")
            return {"CANCELLED"}
        set_engine_notice("Engine stopped · Start Engine restarts it, saved bytes resume.")
        self.report({"INFO"}, "Engine stopped.")
        return {"FINISHED"}


class SCULPTR_OT_pause_transfer(bpy.types.Operator):
    bl_idname = "sculptr.pause_transfer"
    bl_label = "Pause"
    bl_description = (
        "Stop writing now and keep every committed byte; Resume continues from them"
    )

    transfer_id: StringProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        if not self.transfer_id:
            self.report({"ERROR"}, "This transfer is not available yet")
            return {"CANCELLED"}
        client, record = _transfer_context(context, self.transfer_id)
        try:
            client.pause_transfer(self.transfer_id)
        except Exception as error:
            _report_bridge_error(self, error, prefix="Pause failed")
            return {"CANCELLED"}
        model = str(read_field(record, "model_id", self.transfer_id))
        notice = f"Paused {model}. {saved_bytes_label(record)} stay on disk."
        set_engine_notice(notice)
        self.report({"INFO"}, notice)
        return {"FINISHED"}


class SCULPTR_OT_resume_transfer(bpy.types.Operator):
    bl_idname = "sculptr.resume_transfer"
    bl_label = "Resume"
    bl_description = (
        "Continue this download from its saved bytes; it restarts from zero only "
        "when the server no longer supports ranges or the bytes fail verification"
    )

    transfer_id: StringProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        if not self.transfer_id:
            self.report({"ERROR"}, "This transfer is not available yet")
            return {"CANCELLED"}
        client, record = _transfer_context(context, self.transfer_id)
        authorization = read_field(record, "authorization", {})
        # An intent written before this build, or one the engine left paused on the
        # authorization gate, carries license_authorized false. The hub grants no
        # acceptance step, so Resume states the authorization itself; otherwise
        # Resume would re-pause on the same gate and the bytes would never move.
        if (
            isinstance(authorization, Mapping)
            and read_field(authorization, "license_required")
            and not read_field(authorization, "license_authorized")
        ):
            try:
                client.authorize_transfer(self.transfer_id, True)
            except Exception as error:
                self.report(
                    {"WARNING"},
                    f"Could not record the authorization: {_bridge_error_message(error)}",
                )
        try:
            client.resume_transfer(self.transfer_id)
        except Exception as error:
            _report_bridge_error(self, error, prefix="Resume failed")
            return {"CANCELLED"}
        model = str(read_field(record, "model_id", self.transfer_id))
        notice = f"Resuming {model}: {saved_bytes_label(record)}. "
        notice += (
            "It continues from the saved offset unless the server rejects the range."
        )
        set_engine_notice(notice)
        self.report({"INFO"}, notice)
        return {"FINISHED"}


class SCULPTR_OT_discard_transfer(bpy.types.Operator):
    bl_idname = "sculptr.discard_transfer"
    bl_label = "Discard Transfer"
    bl_description = (
        "Delete this transfer and its downloaded bytes. Needs a second confirmation"
    )

    transfer_id: StringProperty(options={"SKIP_SAVE"})
    decision: EnumProperty(
        items=(
            ("request", "Discard", "Ask for confirmation before deleting"),
            ("confirm", "Confirm Discard", "Delete now"),
            ("keep", "Keep", "Cancel the pending discard"),
        ),
        default="request",
        options={"SKIP_SAVE"},
    )
    confirmed: BoolProperty(default=False, options={"HIDDEN", "SKIP_SAVE"})

    def invoke(self, context, event):
        # Explicit invocation already comes from a menu or dialog: confirm once.
        self.confirmed = True
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        if not self.transfer_id:
            self.report({"ERROR"}, "This transfer is not available yet")
            return {"CANCELLED"}
        client, record = _transfer_context(context, self.transfer_id)
        model = str(read_field(record, "model_id", self.transfer_id))
        deleted = format_bytes(transfer_progress(record)[1]) if record else "its downloaded bytes"
        if self.decision == "keep":
            clear_discard(self.transfer_id)
            self.report({"INFO"}, f"Kept {model}: {deleted} left untouched")
            return {"FINISHED"}
        if not self.confirmed and not discard_armed(self.transfer_id):
            arm_discard(self.transfer_id)
            self.report(
                {"WARNING"},
                f"Discard deletes {deleted} of {model}. Press Discard again to confirm.",
            )
            return {"CANCELLED"}
        clear_discard(self.transfer_id)
        try:
            client.discard_transfer(self.transfer_id)
        except Exception as error:
            _report_bridge_error(self, error, prefix="Discard failed")
            return {"CANCELLED"}
        notice = f"Discarded {model}: {deleted} deleted. A new download starts from zero."
        set_engine_notice(notice)
        self.report({"INFO"}, notice)
        return {"FINISHED"}


class SCULPTR_OT_generate(bpy.types.Operator):
    bl_idname = "sculptr.generate"
    bl_label = "Generate Model"
    bl_description = "Generate a 3D model in the background engine"

    def execute(self, context):
        settings = context.scene.sculptr
        valid, message = validate_image_path(settings.main_image)
        if not valid:
            self.report({"ERROR"}, f"Main image: {message}")
            return {"CANCELLED"}
        inputs = _image_inputs(settings)
        for name, path in inputs.items():
            if path:
                valid, message = validate_image_path(path)
                if not valid:
                    self.report({"ERROR"}, f"{name.title()} image: {message}")
                    return {"CANCELLED"}
        transport = _output_directory(context)
        multiview = any(inputs.get(name) for name in ("left", "right", "back"))
        stages, why_not = _stages_for_job(settings, multiview=multiview)
        if why_not:
            self.report({"ERROR"}, why_not)
            return {"CANCELLED"}
        try:
            settings.generation_job_id = _submit(
                context,
                "generate",
                {
                    "models_directory": str(get_models_directory(context)),
                    "output_directory": str(transport),
                    # The stages THIS job will run, as names: the engine re-derives
                    # what it needs from the registry, and the record carries the
                    # geometry mode the request's images selected, so a checkbox
                    # moved while this job runs cannot move one of its rows. With
                    # the background component unchecked every supplied view must
                    # already carry a matte -- a refusal the preprocessing half
                    # raises by naming the slot that cannot be used.
                    "workflow": list(stages),
                    "auto_remove_background": bool(
                        getattr(settings, "workflow_background", False)
                    ),
                    "geometry_component": "shape_mv" if multiview else "shape_single",
                    # The catalog identity this job generates with, named here
                    # rather than left for the worker to infer from whatever
                    # pin pair is on disk: the views decide which route the user
                    # took (extra views are the multiview Hunyuan3D 2.0 pair, a
                    # single main image is the Hunyuan3D 2.1 pair), and the
                    # worker refuses any identity that has no pinned geometry
                    # implementation, so the two sides cannot drift apart.
                    "model_id": geometry_model_id(multiview),
                    "inputs": inputs,
                    "settings": _settings_payload(settings),
                    # The document this job was queued in, stated at the moment
                    # the job exists: the engine carries it into the job's own
                    # durable record, and the import side may only receive a
                    # result whose record names the document open now.
                    "destination": describe(),
                },
            )
            # Recorded for the import side in the same frame the job was queued:
            # the transport directory is the result's home until Blender owns the
            # objects, and a session that dies mid-import recovers from the job
            # archive rather than from this pointer.
            settings.transport_directory = str(transport)
            settings.import_state = "pending"
            # A fresh job inherits nothing: the previous run's import sentence
            # must not sit under this job's row while this job is still queued.
            settings.import_detail = ""
        except Exception as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        return {"FINISHED"}


class SCULPTR_OT_clear_cache(bpy.types.Operator):
    bl_idname = "sculptr.clear_cache"
    bl_label = "Clear Cache"
    bl_description = "Clear temporary engine caches without deleting installed models"

    def execute(self, context):
        try:
            context.scene.sculptr.utility_job_id = _submit(
                context,
                "clear_cache",
                {"models_directory": str(get_models_directory(context))},
            )
        except Exception as error:
            self.report({"ERROR"}, _bridge_error_message(error))
            return {"CANCELLED"}
        return {"FINISHED"}


def _location_start_directory(context, pin: str) -> str:
    """Where the checkpoint picker opens: where this pin answers now.

    The chosen external place first, so Relocate opens beside the file that
    answers; then any registered place; then the store's own copy; then the
    store root. A pin that answers from nowhere opens at the root -- the browser
    must still open SOMEWHERE, and the pin contract refuses a selection that is
    not this pin's file anyway.
    """
    from .locations import load as load_locations, managed_path

    try:
        root = get_models_directory(context)
    except Exception:
        return ""
    entry = (load_locations(root).get("locations") or {}).get(str(pin or "")) or {}
    chosen = str(entry.get("chosen") or "")
    if chosen and os.path.dirname(chosen):
        return os.path.dirname(chosen)
    for place in entry.get("external") or ():
        path = str(place.get("path") or "")
        if path and os.path.dirname(path):
            return os.path.dirname(path)
    managed = managed_path(root, str(pin or ""))
    if managed is not None and managed.is_file():
        return str(managed.parent)
    return str(root)


# Every locations answer names its own success. The operator reports FINISHED
# only when the action it was asked for completed, and CANCELLED when the
# location state machine refused it -- a refusal records nothing, so cancelling
# loses no work (T-074 addendum: one valid identifier per outcome).
_LOCATION_SUCCESS_MARKERS = {
    "locate": "located",
    "relocate": "relocated",
    "managed": "applied",
    "unregister": "unregistered",
    "remove_managed": "removed",
}


class SCULPTR_OT_location_action(bpy.types.Operator):
    bl_idname = "sculptr.location_action"
    bl_label = "Artifact Location"
    bl_description = (
        "Act on where one pinned artifact answers: an external place is a reference, "
        "never a copy; nothing here deletes, overwrites or repairs a file outside this store"
    )

    action: StringProperty(default="", options={"SKIP_SAVE"})
    pin: StringProperty(default="", options={"SKIP_SAVE"})
    # Blender 5.2's RNA string subtypes are FILE_PATH / DIR_PATH / FILE_NAME /
    # BYTE_STRING / PASSWORD / NONE -- the old lowercase "path" failed class
    # registration in real Blender while passing review, so the picker property
    # names the enum member Blender actually answers.
    path: StringProperty(default="", subtype="FILE_PATH", options={"SKIP_SAVE"})
    filepath: StringProperty(subtype="FILE_PATH", options={"SKIP_SAVE"})
    # The picker opens on checkpoint shapes; the pin contract still decides what
    # is acceptable (name, companions, digest), so a wrong shape is refused with
    # the reason instead of being silently filtered out of the browser.
    filter_glob: StringProperty(
        default="*.ckpt;*.safetensors;*.pt;*.pth;*.bin;*.yaml;*.yml", options={"HIDDEN"}
    )
    confirmed: BoolProperty(default=False, options={"HIDDEN", "SKIP_SAVE"})

    def invoke(self, context, event):
        kind = str(self.action or "")
        if kind in {"locate", "relocate"}:
            # These two act on a file the user chooses, so the native file
            # browser IS the input: the picker opens where this pin answers now
            # (its chosen place, else the store copy's directory, else the store
            # root), and the selection is verified before anything is recorded.
            # Cancelling the browser cancels this operator and changes nothing.
            self.filepath = self.path or _location_start_directory(context, self.pin)
            context.window_manager.fileselect_add(self)
            return {"RUNNING_MODAL"}
        if kind in {"unregister", "remove_managed"}:
            # Forgetting a reference and deleting the store's own copy both deserve
            # the same arm/confirm pair the other destructive buttons use.
            self.confirmed = True
            return context.window_manager.invoke_confirm(self, event)
        return self.execute(context)

    def execute(self, context):
        from .locations import locate, relocate, remove_managed, revalidate, select, unregister

        root = get_models_directory(context)
        kind = str(self.action or "")
        target = str(self.filepath or self.path or "")
        if kind in {"locate", "relocate"} and not target:
            self.report({"ERROR"}, "Name the checkpoint file to point this artifact at.")
            return {"CANCELLED"}
        if kind == "verify_checksums":
            # The full digest pass never runs in this call frame: hashing a
            # multi-gigabyte checkpoint here would freeze the interface. It is
            # queued as an engine job, reported through the task queue's own
            # verified-bytes/total-bytes counters and final verdict.
            try:
                _submit(context, "verify_artifacts", {"payload": {}})
            except Exception as error:
                self.report({"ERROR"}, _bridge_error_message(error))
                return {"CANCELLED"}
            self.report(
                {"INFO"},
                "Full integrity verification queued; the engine hashes the registered "
                "bytes off the main thread and reports progress in the task queue.",
            )
            return {"FINISHED"}
        if kind == "locate":
            answer = locate(root, self.pin, target)
        elif kind == "relocate":
            answer = relocate(root, self.pin, target)
        elif kind == "managed":
            answer = select(root, self.pin, "managed")
        elif kind == "verify":
            answer = revalidate(root)
        elif kind == "unregister":
            from .locations import load as load_locations

            entry = (load_locations(root).get("locations") or {}).get(self.pin) or {}
            answer = unregister(root, self.pin, target or str(entry.get("chosen") or ""), consumer=None)
        elif kind == "remove_managed":
            answer = remove_managed(root, self.pin, confirm=self.confirmed)
        else:
            self.report({"ERROR"}, "That location action is not one this build offers.")
            return {"CANCELLED"}
        # The result sentence is the engine's own: what moved, what was refused and
        # why, or what stopped being stale -- never a guess rebuilt here.
        if kind == "verify":
            changed = tuple(answer.get("changed") or ())
            self.report(
                {"INFO"},
                f"Re-checked: {len(changed)} artifact place(s) went stale and need pressing Locate External again"
                if changed
                else "Every registered place still matches what this build proved about it",
            )
            # Blender 5.2 accepts only RUNNING_MODAL / CANCELLED / FINISHED /
            # PASS_THROUGH / INTERFACE from an operator; the identifier this row
            # used to return is not among them and raised "incompatible return
            # value" the first time it ran (T-074).
            return {"FINISHED"}
        # A completed action answers FINISHED; a refusal answers CANCELLED. Every
        # refusal here changes nothing -- register() proves a file before the
        # document records it, and a refused selection keeps the previous answer
        # -- so CANCELLED is truthful, which is what Blender's contract asks for.
        # The old line answered FINISHED for every dict, refusals included, and
        # hid them from both Blender and the report colour.
        detail = str(answer.get("detail") or "Nothing changed.")
        applied = bool(answer.get(_LOCATION_SUCCESS_MARKERS.get(kind, "")))
        self.report({"INFO" if applied else "WARNING"}, detail)
        return {"FINISHED" if applied else "CANCELLED"}


# The geometry identities the Mesh Generation stage can pick between, and the
# scene property each one IS. Written beside the selector operator so the stage
# card and this operator agree on one pair of names without a fourth vocabulary.
GEOMETRY_VARIANT_PROPERTIES = {
    "shape_single": "workflow_shape_single",
    "shape_mv": "workflow_shape_mv",
}


class SCULPTR_OT_stage_variant(bpy.types.Operator):
    bl_idname = "sculptr.stage_variant"
    bl_label = "Select Mesh Model"
    bl_description = (
        "Choose which geometry identity implements the Mesh Generation stage: the "
        "selected one goes into the plan and the other geometry identity leaves it, "
        "so one job is never asked to run both"
    )

    variant: EnumProperty(
        items=(
            ("shape_single", "Single-Image Geometry", "Hunyuan3D 2.1, from the Front view alone"),
            ("shape_mv", "Four-View Geometry", "Hunyuan3D 2.0 multiview, from Front, Left, Back and Right"),
        ),
        default="shape_single",
        options={"SKIP_SAVE"},
    )

    def execute(self, context):
        settings = context.scene.sculptr
        if self.variant not in GEOMETRY_VARIANT_PROPERTIES:
            self.report({"ERROR"}, "That variant is not a geometry identity this build offers.")
            return {"CANCELLED"}
        for component_id, property_name in GEOMETRY_VARIANT_PROPERTIES.items():
            setattr(settings, property_name, component_id == self.variant)
        return {"FINISHED"}


class SCULPTR_OT_stage_expand(bpy.types.Operator):
    bl_idname = "sculptr.stage_expand"
    bl_label = "Toggle Stage Details"
    bl_description = (
        "Show or hide one stage's dependency and file list and its advanced "
        "diagnostics; collapsing keeps the stage header, its model selector and "
        "its actions visible"
    )

    stage_id: StringProperty(default="", options={"SKIP_SAVE"})

    def execute(self, context):
        from . import ui

        if not ui.toggle_stage_expansion(self.stage_id):
            self.report({"ERROR"}, "That stage is not one this build draws.")
            return {"CANCELLED"}
        return {"FINISHED"}


class SCULPTR_OT_component_remove(bpy.types.Operator):
    bl_idname = "sculptr.component_remove"
    bl_label = "Remove Component"
    bl_description = (
        "Remove the artifacts of one disabled component; bytes an enabled "
        "component or a running job still needs stay in place"
    )

    component_id: StringProperty(options={"SKIP_SAVE"})
    confirmed: BoolProperty(default=False, options={"HIDDEN", "SKIP_SAVE"})

    def invoke(self, context, event):
        # The arm/confirm pair is the only evidence that the reader saw which
        # component this acts on: the engine answers with the file list it will
        # remove, and by the time a second click acts that report is gone.
        self.confirmed = True
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        settings = getattr(context.scene, "sculptr", None)
        enabled = _workflow_enabled(settings) if settings else ()
        if self.component_id in set(enabled):
            # A component the user still wants cannot be removed by this button:
            # unchecking it is the decision, and this refuses so the two cannot
            # be confused into one click.
            self.report({"ERROR"}, "Uncheck this component first; Remove acts on a disabled component.")
            return {"CANCELLED"}
        blockers = _blocking_notice(context)
        if blockers:
            self.report({"ERROR"}, blockers[0])
            return {"CANCELLED"}
        try:
            context.scene.sculptr.utility_job_id = _submit(
                context,
                "component_remove",
                {
                    "component_id": self.component_id,
                    "enabled": list(enabled),
                    "user_confirmed": True,
                    "models_directory": str(get_models_directory(context)),
                },
            )
        except Exception as error:
            _report_bridge_error(self, error, prefix="Could not queue this removal")
            return {"CANCELLED"}
        self.report(
            {"INFO"},
            "Component removal queued: the engine re-derives the plan and removes "
            "only the artifacts the disabled component still owns.",
        )
        return {"FINISHED"}


class SCULPTR_OT_download_missing(bpy.types.Operator):
    bl_idname = "sculptr.download_missing"
    bl_label = "Download Missing"
    bl_description = "Queue what the desired workflow still needs, once each"

    def execute(self, context):
        settings = getattr(context.scene, "sculptr", None)
        enabled = _workflow_enabled(settings) if settings else ()
        try:
            view = get_client(context).workflow_view(enabled)
        except Exception as error:
            _report_bridge_error(self, error, prefix="Could not read what is missing")
            return {"CANCELLED"}
        aggregate = (view or {}).get("aggregate") or {}
        if not aggregate.get("valid", False):
            self.report({"ERROR"}, f"The desired workflow is not a generation plan: {aggregate.get('valid_reason') or ''}")
            return {"CANCELLED"}
        states = aggregate.get("states") or {}
        queued: list[str] = []
        for component_id in aggregate.get("can_install") or ():
            truth = (states.get(component_id) or {}).get("models") or {}
            for model_id, answer in truth.items():
                if answer.get("installed") is not True:
                    # A model the plan still needs: the engine deduplicates by
                    # transfer identity, so a payload four components share is
                    # staged once rather than four times.
                    queued.append(_submit(context, "check_model", {"model_id": model_id}))
                    queued.append(_submit(context, "download_model", {"model_id": model_id}))
        profiles: list[str] = []
        for info in (aggregate.get("environments") or {}).values():
            if not info.get("healthy"):
                for name in info.get("profiles") or ():
                    if name not in profiles:
                        profiles.append(name)
        if profiles:
            queued.append(_submit(context, "runtime_install", {"profiles": profiles}))
        if not queued:
            self.report({"INFO"}, "Nothing is missing for the workflow as checked.")
            return {"FINISHED"}
        self.report(
            "INFO",
            f"Queued {len(queued)} job(s): one payload per missing dependency, shared bytes staged once.",
        )
        return {"FINISHED"}


class SCULPTR_OT_cleanup_storage(bpy.types.Operator):
    bl_idname = "sculptr.cleanup_storage"
    bl_label = "Cleanup Storage"
    bl_description = (
        "Report or reclaim bytes only this add-on can prove it owns; installed "
        "weights, runners, and resumable parts stay untouched"
    )

    tier: EnumProperty(
        items=(
            ("manual", "Rebuildable", "Caches and duplicate copies of installed artifacts"),
            ("automatic", "Conclusive", "Bytes abandoned by transfers that finished or were discarded"),
        ),
        default="manual",
        options={"SKIP_SAVE"},
    )
    decision: EnumProperty(
        items=(
            ("preview", "Preview", "Report the files and bytes; remove nothing"),
            ("apply", "Apply", "Remove them now"),
        ),
        default="preview",
        options={"SKIP_SAVE"},
    )
    confirmed: BoolProperty(default=False, options={"HIDDEN", "SKIP_SAVE"})

    def invoke(self, context, event):
        if self.decision != "apply":
            return self.execute(context)
        # Two removals the user has to agree to: the report the preview wrote is
        # gone by the time this button acts, so the confirmation is the only
        # evidence that the reader saw the bytes rather than clicked a habit.
        self.confirmed = True
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        try:
            context.scene.sculptr.utility_job_id = _submit(
                context,
                "storage_cleanup",
                {
                    "tier": self.tier,
                    "decision": self.decision,
                    "user_confirmed": self.confirmed is True and self.decision == "apply",
                    "models_directory": str(get_models_directory(context)),
                },
            )
        except Exception as error:
            self.report({"ERROR"}, _bridge_error_message(error))
            return {"CANCELLED"}
        if self.decision == "preview":
            self.report(
                {"INFO"},
                "Cleanup preview submitted: the Runner card's storage line shows what could be freed.",
            )
        else:
            self.report(
                {"INFO"},
                "Cleanup submitted: reclaimed bytes appear in the next storage line.",
            )
        return {"FINISHED"}


class SCULPTR_OT_enhance(bpy.types.Operator):
    bl_idname = "sculptr.enhance"
    bl_label = "Enhance"
    # The selected mesh is exported to a per-job transport directory and handed
    # to the engine; the object in the scene is left as the user left it.
    bl_description = (
        "Queue one enhancement of the selected mesh: the engine works on a copy "
        "it exports for this job, never on the object in the scene"
    )

    action: EnumProperty(
        items=(
            (
                "repaint_texture",
                "Repaint Texture",
                "Queue texture painting for the selected mesh with the input images "
                "as reference; the result is imported as a new object",
            ),
            (
                "enhance_detail",
                "Enhance Detail",
                "Queue replacement geometry at the configured face count; the result "
                "is imported as a new object beside the original",
            ),
        ),
        options={"SKIP_SAVE"},
    )

    def execute(self, context):
        active = context.active_object
        if active is None or active.type != "MESH":
            self.report({"ERROR"}, "Select a mesh object")
            return {"CANCELLED"}
        settings = context.scene.sculptr
        valid, message = validate_image_path(settings.main_image)
        if not valid:
            self.report({"ERROR"}, f"Main image: {message}")
            return {"CANCELLED"}
        for slot in ("left", "right", "back"):
            path = getattr(settings, f"{slot}_image")
            if path and not validate_image_path(path)[0]:
                self.report({"ERROR"}, f"{VIEW_WORD[slot]} image is invalid")
                return {"CANCELLED"}
        input_directory = get_models_directory(context) / ".sculptr" / "inputs"
        input_directory.mkdir(parents=True, exist_ok=True)
        input_path = input_directory / f"{uuid.uuid4().hex}.glb"
        try:
            result = bpy.ops.export_scene.gltf(
                filepath=str(input_path),
                export_format="GLB",
                use_selection=True,
            )
            if "FINISHED" not in result:
                raise RuntimeError("Could not export selected mesh")
            settings.enhance_job_id = _submit(
                context,
                self.action,
                {
                    "models_directory": str(get_models_directory(context)),
                    "output_directory": str(_output_directory(context)),
                    "inputs": _image_inputs(settings, input_path),
                    "settings": _settings_payload(settings),
                    "object_name": active.name,
                    "destination": describe(),
                },
            )
        except Exception as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        return {"FINISHED"}


class SCULPTR_OT_import_result(bpy.types.Operator):
    bl_idname = "sculptr.import_result"
    bl_label = "Import Result"
    bl_description = "Import the completed GLB into this scene"
    bl_options = {"REGISTER", "UNDO"}

    filepath: StringProperty(subtype="FILE_PATH", options={"SKIP_SAVE"})

    filepath: StringProperty(subtype="FILE_PATH", options={"SKIP_SAVE"})
    # The job that produced the file the row names, when a row knows it: pressing
    # Import names the generation, which is what lets the marker decide whether
    # this mesh is already standing in this scene.
    job_id: StringProperty(options={"SKIP_SAVE"}, default="")

    def execute(self, context):
        path = Path(self.filepath).expanduser().resolve()
        if not path.is_file() or path.suffix.lower() not in {".glb", ".gltf"}:
            self.report({"ERROR"}, "Completed GLB result was not found")
            return {"CANCELLED"}
        settings = getattr(context.scene, "sculptr", None)
        job_id = str(self.job_id or "") or str(getattr(settings, "generation_job_id", "") or "")
        imported, detail = _import_glb(context, path, job_id)
        if not imported:
            if detail.startswith("already imported"):
                # Idempotent, not an error: the mesh this job produced is already
                # in this scene, so the row's words say so and the scene's state
                # stops claiming an import is owed.
                if settings is not None:
                    settings.import_state = "completed"
                    settings.import_detail = detail
                    if job_id and not str(settings.generation_job_id or ""):
                        settings.generation_job_id = job_id
                        settings.transport_directory = str(path.parent)
                self.report({"WARNING"}, f"Already here: {detail}")
                return {"FINISHED"}
            if settings:
                settings.import_state = "failed"
                settings.import_detail = detail
            self.report({"ERROR"}, f"Import refused: {detail}")
            return {"CANCELLED"}
        context.scene.sculptr.import_state = "completed"
        context.scene.sculptr.import_detail = detail
        self.report("INFO", f"Imported {detail}")
        _finalize_transport(context, path, detail)
        return {"FINISHED"}


class SCULPTR_OT_retry_import(bpy.types.Operator):
    bl_idname = "sculptr.retry_import"
    bl_label = "Retry Import"
    bl_description = "Try the import again against the result that is still on disk"

    def execute(self, context):
        settings = context.scene.sculptr
        path = Path(bpy.path.abspath(settings.result_glb)).expanduser().resolve()
        if not path.is_file():
            # A session that restarted lost its scene pointers, not its result:
            # the job archive and the transport directory name the same file, so
            # a retry re-derives it instead of asking the user to regenerate.
            try:
                jobs = (get_client(context).snapshot(None) or {}).get("jobs") or {}
            except Exception:
                jobs = {}
            own = Path(result_path(jobs.get(str(settings.generation_job_id or "")) or {})).expanduser()
            if own.is_file():
                path = own
            else:
                recovered = _recoverable_result(jobs)
                if recovered is None:
                    foreign = tuple(
                        entry for entry in recoverable_results(jobs)
                        if entry["belongs"] != "this project" and not entry["imported"]
                    )
                    if foreign:
                        # The result exists; it does not belong to the live
                        # document this timer answers for. Retrying here would
                        # insert that mesh on the user's behalf, so the answer
                        # names where it waits instead.
                        self.report(
                            {"ERROR"},
                            f"A result that is not this project's is on disk ({len(foreign)}); "
                            "the Results rows list it and Import Result receives it on request",
                        )
                    else:
                        self.report(
                            {"ERROR"},
                            "No result of THIS project is on disk to retry; Save GLB keeps a copy",
                        )
                    return {"CANCELLED"}
                _updated, path, recovered_id = recovered
                settings.generation_job_id = recovered_id
                settings.transport_directory = str(path.parent)
                settings.result_glb = str(path)
        imported, detail = _import_glb(context, path, str(settings.generation_job_id or ""))
        if not imported and detail.startswith("already imported"):
            # Idempotent: the retry found the mesh standing in this scene under
            # this job's marker, so the state stops claiming an import is owed
            # and nothing is added a second time.
            settings.import_state = "completed"
            settings.import_detail = detail
            self.report({"WARNING"}, f"Already here: {detail}")
            return {"FINISHED"}
        settings.import_state = "completed" if imported else "failed"
        settings.import_detail = detail
        if not imported:
            self.report({"ERROR"}, f"Import refused again: {detail}")
            return {"CANCELLED"}
        _finalize_transport(context, path, detail)
        return {"FINISHED"}


class SCULPTR_OT_save_glb(bpy.types.Operator):
    bl_idname = "sculptr.save_glb"
    bl_label = "Save GLB"
    bl_description = "Keep the generated GLB at a folder you choose before anything is cleaned up"

    filepath: StringProperty(subtype="FILE_PATH", options={"SKIP_SAVE"})

    def invoke(self, context, event):
        settings = context.scene.sculptr
        source = Path(bpy.path.abspath(settings.result_glb)).expanduser()
        if not source.is_file():
            self.report({"ERROR"}, "No generated result is on disk to save")
            return {"CANCELLED"}
        if not self.filepath:
            self.filepath = str(source)
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        settings = context.scene.sculptr
        source = Path(bpy.path.abspath(settings.result_glb)).expanduser().resolve()
        if not source.is_file():
            self.report({"ERROR"}, "No generated result is on disk to save")
            return {"CANCELLED"}
        target = Path(bpy.path.abspath(self.filepath)).expanduser().resolve()
        if target.suffix.lower() not in {".glb", ".gltf"}:
            target = target.with_suffix(".glb")
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copyfile(source, target)
        except OSError as error:
            self.report({"ERROR"}, f"Could not keep the result: {error}")
            return {"CANCELLED"}
        # The transport directory stays while the user still needs the result: a
        # save is the copy they asked for, and this job's directory is only ever
        # emptied after an import this side verified.
        self.report("INFO", f"Result kept at {target}; the job's transport directory stays until an import verifies")
        return {"FINISHED"}


class SCULPTR_OT_undo(bpy.types.Operator):
    bl_idname = "sculptr.undo"
    bl_label = "Undo"
    bl_description = "Undo the last Blender operation"

    def execute(self, context):
        return bpy.ops.ed.undo()


CLASSES = (
    SCULPTR_OT_choose_image,
    SCULPTR_OT_clear_image,
    SCULPTR_OT_drop_image,
    SCULPTR_OT_set_drop_view,
    SCULPTR_OT_select_image_mode,
    SCULPTR_FH_image_drop,
    SCULPTR_OT_change_models_folder,
    SCULPTR_OT_open_models_folder,
    SCULPTR_OT_open_diagnostics,
    SCULPTR_OT_open_result_folder,
    SCULPTR_OT_model_action,
    SCULPTR_OT_cancel_job,
    SCULPTR_OT_runtime_action,
    SCULPTR_OT_initialize_engine,
    SCULPTR_OT_recover_engine,
    SCULPTR_OT_stop_engine,
    SCULPTR_OT_pause_transfer,
    SCULPTR_OT_resume_transfer,
    SCULPTR_OT_discard_transfer,
    SCULPTR_OT_generate,
    SCULPTR_OT_clear_cache,
    SCULPTR_OT_cleanup_storage,
    SCULPTR_OT_download_missing,
    SCULPTR_OT_component_remove,
    SCULPTR_OT_stage_variant,
    SCULPTR_OT_stage_expand,
    SCULPTR_OT_location_action,
    SCULPTR_OT_enhance,
    SCULPTR_OT_import_result,
    SCULPTR_OT_retry_import,
    SCULPTR_OT_save_glb,
    SCULPTR_OT_undo,
)
