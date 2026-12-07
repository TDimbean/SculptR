"""Five always-present generation stages, answered from durable job state.

The old panel drew one job card whose `phase` and `message` came from whatever
the engine was last doing, so a job that had finished background removal and
entered diffusion still read "Preparing image 4 of 4" for the whole next three
minutes: the reader watched a stale sentence instead of progress. The fix is
structural, not cosmetic — one job row cannot answer four questions. This module
splits the engine's own phase vocabulary into stable rows, names the backend
each row is configured to run on, and says nothing about a stage the engine said
nothing about.

Every fact here comes from a durable record, never from a drawing layer:

* the job state the engine writes (`sculptr/engine/protocol.py` make_state fields:
  `status`, `phase`, `message`, `percent`, `completed_bytes`, `total_bytes`);
* the worker counters the two isolated workers publish alongside it
  (`segmenter_runner.py` per-image progress, `sculptr_hunyuan_backend.py`
  milestones), forwarded by `EngineDaemon._forward_preprocess_state`;
* the Blender-side import record, which the engine cannot know (import runs on
  Blender's main thread, so DONE advances only after objects are verified).

What is NOT done here, deliberately: a stage that exposes no real fractional
counter keeps `factor` None — an indeterminate activity state with elapsed time
shown separately by the panel. Turning wall-clock time into a percentage is
exactly the fabrication this module exists to prevent.
"""

from __future__ import annotations

from typing import Any, Mapping

from .workflow import COMPONENT_BY_ID, GEOMETRY_COMPONENTS  # the same five components, one authority

# The engine's own phase words, grouped by the stage they belong to. Keys are
# what `engine/daemon.py`, `engine/segmenter_runner.py`, and
# `engine/sculptr_hunyuan_backend.py` actually write; anything unlisted falls
# back by the job's action, so a new phase reads as activity in the right row
# rather than as nothing at all.
PREPROCESS_PHASES = frozenset(
    {"preprocess", "preparing", "worker", "checkpoint", "environment", "segment", "segmenting"}
)
GEOMETRY_PHASES = frozenset({"starting", "locating", "loading", "sampling", "denoise", "export", "geometry", "backend"})
PAINT_PHASES = frozenset({"paint", "painting", "uv", "unwrap", "bake", "material"})
FINALIZE_PHASES = frozenset({"finalize", "import", "complete", "completed", "done", "scene"})
ENHANCE_PHASES = frozenset({"enhance", "enhancing", "remesh", "refine", "subdivide"})
# The two enhancement actions name their own stage whatever phase the worker
# writes: an enhancement of a mesh is not a generation, and its `loading` phase
# must not read as Mesh Generation on the row the reader is watching.
ACTION_STAGES = {"enhance_detail": "enhance", "repaint_texture": "paint"}

# Engine phases that carry a real fraction (the worker computed it), as opposed
# to milestone percentages that only say where the run stands.
REAL_FRACTION_PHASES = PREPROCESS_PHASES
# Stages that mean the geometry run has moved past input preparation.
LATER_STAGES = frozenset({"shape", "paint", "finalize"})

STATUSES = ("waiting", "active", "indeterminate", "done", "skipped", "failed", "cancelled", "unknown")
UNKNOWN_DETAIL = (
    "this build's job record names no stage selection, so nothing here says the stage ran or was skipped"
)

STAGE_TITLES = (
    ("clean", "Input Cleanup"),
    ("shape", "Mesh Generation"),
    ("enhance", "Enhance Detail"),
    ("paint", "Texture Painting"),
    ("finalize", "Import into Blender"),
)

# The runtime each row is configured to run on, in the words the reader uses to
# ask for that work. The keys are the workflow registry's component ids, so a row
# cannot claim a backend the registry does not select for it.
BACKEND_NAMES = {
    "background": "FeyNoBg",
    "enhance_detail": "Hi3DGen",
    "texture_paint": "PaintPBR",
    "finalize": "Blender glTF importer",
}
# What a waiting row waits for: "Waiting" alone answers nothing.
WAITING_DETAIL = {
    "clean": "waiting for the images",
    "shape": "waiting for the mesh",
    "enhance": "waiting for a mesh to enhance",
    "paint": "waiting for the mesh",
    "finalize": "waiting for the mesh",
}
UNIMPLEMENTED_DETAIL = (
    "this build has no runtime for it, so the stage cannot run — the weights stay installed"
)


def stage_keys() -> tuple[str, ...]:
    return tuple(key for key, _title in STAGE_TITLES)


def stage_title(key: str) -> str:
    for stage_key, title in STAGE_TITLES:
        if stage_key == key:
            return title
    raise ValueError(f"Unknown generation stage: {key}")


def stage_of(phase: str, status: str = "", action: str = "") -> str:
    """Which stage row a job state belongs to, by the engine's own words.

    Shared with the engine: `JobStateWriter` stamps a stage's start with this same
    rule, so the elapsed activity a row shows is measured from the moment that
    stage's first write happened rather than from a redraw the panel guesses at.
    An enhancement or a repaint names its own row first: its worker reuses the
    geometry worker's phase words (`loading`, `starting`), and answering with the
    geometry row would move an enhancement onto the generation reader's bar.
    An unrecognised phase answers "" for a finished job (nothing to attribute)
    and the action's most likely row for a running one.
    """
    if action in ACTION_STAGES:
        return ACTION_STAGES[action]
    if phase in PREPROCESS_PHASES:
        return "clean"
    if phase in ENHANCE_PHASES:
        return "enhance"
    if phase in PAINT_PHASES:
        return "paint"
    if phase in FINALIZE_PHASES:
        return "finalize"
    if phase in GEOMETRY_PHASES:
        return "shape"
    if status in {"running", "queued", "waiting"}:
        if action in {"generate"}:
            return "clean"
    return ""


def stage_backend(key: str, geometry: str = "") -> str:
    """The backend a row runs on, read from the workflow registry.

    A geometry row says which of the two geometry components the request selected,
    because the two run different workers; every other row names its component's
    one catalog identity. A component this build does not implement keeps the same
    name -- the name is the configuration, and the row's own state says it cannot
    run -- so a reader sees which weights are behind a disabled stage.
    """
    if key == "shape":
        return {
            "shape_single": "Hunyuan 2.1 (one view)",
            "shape_mv": "Hunyuan 2.1 (four views)",
        }.get(geometry, "no geometry mode selected")
    if key == "finalize":
        return BACKEND_NAMES["finalize"]
    component_id = {"clean": "background", "enhance": "enhance_detail", "paint": "texture_paint"}[key]
    entry = COMPONENT_BY_ID.get(component_id, {})
    if not tuple(entry.get("models") or ()):
        return "no model configured"
    return BACKEND_NAMES.get(component_id, "not named")


class StageView(dict):
    """One row: what this stage is doing, and how much of it is known."""

    def as_line(self) -> str:
        return self["line"]


def _counters(job: Mapping[str, Any]) -> tuple[int, int]:
    """Real per-image counters the segmenter worker published, if any."""
    completed = job.get("images_completed")
    total = job.get("images_total")
    if isinstance(completed, int) and not isinstance(completed, bool):
        if isinstance(total, int) and not isinstance(total, bool) and total > 0:
            return max(0, min(int(completed), int(total))), int(total)
    return 0, 0


def _removed(job: Mapping[str, Any]) -> int:
    """Views the segmenter actually re-matted (its own count, 0 when unstated)."""
    value = job.get("images_removed")
    return int(value) if isinstance(value, int) and not isinstance(value, bool) else 0


def _preserved(job: Mapping[str, Any]) -> int:
    """Views that already carried a usable matte (the segmenter's own count)."""
    value = job.get("images_preserved")
    return int(value) if isinstance(value, int) and not isinstance(value, bool) else 0


def _elapsed(job: Mapping[str, Any]) -> float:
    """Seconds the stage has been in flight, from the engine's own timestamps."""
    started = job.get("stage_started_at")
    updated = job.get("updated_at")
    if isinstance(started, (int, float)) and not isinstance(started, bool):
        if isinstance(updated, (int, float)) and not isinstance(updated, bool):
            return max(0.0, float(updated) - float(started))
    return 0.0


def stage_view(
    job: Mapping[str, Any] | None,
    *,
    enhance_job: Mapping[str, Any] | None = None,
    import_state: Mapping[str, Any] | None = None,
) -> tuple[StageView, ...]:
    """The five rows for a generation job, always all present.

    `job` is the bridge's normalized job row (or None before the user starts one);
    `enhance_job` is the row of a detail enhancement in flight (an enhancement is
    its own job, so its row answers the Enhance Detail stage and nothing else), and
    `import_state` is the Blender-side record of the import that follows the
    engine's own completion.

    No checkbox is read here. The stages a row answers for come from the job's own
    record -- `workflow`, the stage set the job was queued with, and the
    `geometry_component` the request fed -- because the checkboxes describe what the
    user wants NEXT, not what a job already in flight, already finished, or archived
    since an older build ran. A row whose record names no stage selection answers
    `Unknown`, a different word from the `Skipped` a record that named its stages
    and left this one out can prove.
    """
    # The stage set this job was queued with, and the geometry mode it fed. Both
    # answer only for this record; `None` means the record cannot say, and a row
    # that cannot be attributed is Unknown rather than borrowed from the panel.
    recorded_stages = job.get("workflow") if job else None
    enabled = (
        tuple(str(name) for name in recorded_stages)
        if isinstance(recorded_stages, (list, tuple))
        else None
    )
    geometry = str(job.get("geometry_component") or "") if job else ""
    rows = {}
    status = str(job.get("status") or "") if job else ""
    phase = str(job.get("phase") or "") if job else ""
    message = str(job.get("message") or "") if job else ""
    percent = job.get("percent") if job and isinstance(job.get("percent"), int) and not isinstance(job.get("percent"), bool) else None
    cancelled = status == "cancelled" or phase == "cancelled"
    failed = status == "failed"
    running = status in {"running", "queued", "waiting"}

    def own_stage() -> str:
        return stage_of(phase, status, str(job.get("action") or "") if job else "")

    owner = own_stage()

    def unknown(key: str) -> None:
        """A stage this record cannot attribute: not skipped, not waiting."""
        rows[key].update(state="unknown", status="Unknown", detail=UNKNOWN_DETAIL)

    for key, _title in STAGE_TITLES:
        rows[key] = StageView(
            key=key,
            title=_title,
            backend=stage_backend(key, geometry),
            state="waiting",
            status="Waiting",
            detail=WAITING_DETAIL[key],
            factor=None,
            elapsed=0.0,
        )

    # Row 1 — input validation, background removal, per-image preparation.
    if enabled is not None and "background" not in enabled:
        rows["clean"].update(
            state="skipped",
            status="Skipped",
            detail="Background removal disabled",
        )
    elif owner == "clean" and failed:
        rows["clean"].update(state="failed", status="Failed", detail=message)
    elif owner == "clean":
        images_done, images_total = _counters(job)
        rows["clean"].update(
            state="active" if images_total else "indeterminate",
            status=message.title() if message else "Preparing images",
            detail=(f"{images_done}/{images_total} images" if images_total else ""),
            factor=(images_done / images_total) if images_total else None,
            elapsed=_elapsed(job),
        )
    elif job and _removed(job) == 0 and _preserved(job) > 0:
        # The worker counted every view: nothing needed work, so the stage
        # is skipped by evidence rather than claimed as prepared work.
        rows["clean"].update(
            state="skipped",
            status="Skipped",
            detail=f"Already transparent · {_preserved(job)} views",
        )
    elif job and owner in LATER_STAGES and _removed(job) > 0:
        rows["clean"].update(
            state="done",
            status="Prepared",
            detail=f"{_removed(job)} images",
            factor=1.0,
        )
    elif job and enabled is None:
        # A record that names no stage selection cannot prove this stage ran or
        # was skipped, so it says Unknown rather than borrowing the panel.
        unknown("clean")
    else:
        rows["clean"].update(
            state="waiting",
            status="Waiting",
            detail=WAITING_DETAIL["clean"],
        )

    # Row 2 — the selected geometry engine's own inference progress.
    if owner == "shape" and running:
        # The percent is the engine's own milestone (locating 2, loading 20,
        # sampling 30, sampled 85, export 95) — a named milestone, never a
        # fraction of wall-clock time. `sampling` stays indeterminate: upstream
        # exposes no per-step counter, so the honest reading is elapsed activity.
        seconds = int(_elapsed(job))
        rows["shape"].update(
            state="indeterminate" if phase == "sampling" else "active",
            status=message if message else phase.replace("_", " ").title(),
            detail=f"elapsed {seconds}s" if seconds else "",
            factor=(percent / 100) if percent is not None else None,
            elapsed=_elapsed(job),
        )
    elif job and (status in {"completed", "installed"} or failed or cancelled) and phase in GEOMETRY_PHASES:
        if cancelled:
            rows["shape"].update(state="cancelled", status="Cancelled", detail="")
        elif failed:
            rows["shape"].update(state="failed", status="Failed", detail=message)
        else:
            rows["shape"].update(state="done", status="Mesh ready", detail="")
    elif job and owner in {"paint", "finalize"} and phase not in GEOMETRY_PHASES and status in {"completed", "running", "installed"}:
        rows["shape"].update(state="done", status="Mesh ready", detail="")
    elif job and enabled is None:
        unknown("shape")
    elif enabled is not None and (not geometry or geometry not in enabled):
        rows["shape"].update(
            state="skipped",
            status="Skipped",
            detail="no geometry mode selected for this job",
        )
    elif not job:
        rows["shape"].update(state="waiting", status="Waiting", detail=WAITING_DETAIL["shape"])

    # Row 3 — detail enhancement. An enhancement is its own job on its own worker,
    # so its row answers for itself and nothing else; the engine refuses the action
    # by name in this build (`.engine.inference_runner` carries no Hi3DGen module),
    # which is why an enabled row reads Unavailable with that reason rather than
    # Waiting -- a stage this build cannot run never starts.
    if enhance_job:
        enhance_status = str(enhance_job.get("status") or "")
        enhance_phase = str(enhance_job.get("phase") or "")
        enhance_message = str(enhance_job.get("message") or "")
        if enhance_status == "failed":
            rows["enhance"].update(state="failed", status="Failed", detail=enhance_message)
        elif enhance_status == "cancelled":
            rows["enhance"].update(state="cancelled", status="Cancelled", detail="")
        elif enhance_status in {"running", "queued", "waiting"}:
            seconds = int(_elapsed(enhance_job))
            rows["enhance"].update(
                state="active",
                status=enhance_message if enhance_message else enhance_phase.replace("_", " ").title(),
                detail=f"elapsed {seconds}s" if seconds else WAITING_DETAIL["enhance"],
                elapsed=_elapsed(enhance_job),
            )
        elif enhance_status == "completed":
            rows["enhance"].update(state="done", status="Enhanced", detail="mesh replaced", factor=1.0)
    elif enabled is not None and "enhance_detail" not in enabled:
        rows["enhance"].update(
            state="skipped",
            status="Skipped",
            detail="detail enhancement disabled",
        )
    elif job and enabled is None:
        # A record that names no stages cannot tell whether an enhancement ran or
        # was skipped, and this build's missing runtime says nothing about the build
        # that wrote the record -- so the historical answer is Unknown, and the
        # capability gap is stated only as the secondary note the reader may act on.
        rows["enhance"].update(
            state="unknown",
            status="Unknown",
            detail=UNKNOWN_DETAIL,
            detail_secondary="this build has no Hi3DGen runtime, so this build could not run the stage",
        )
    else:
        rows["enhance"].update(
            state="skipped",
            status="Unavailable",
            detail="this build has no Hi3DGen runtime, so the stage cannot run",
        )

    # Row 4 — texture painting. No implementation exists in this build, so the
    # row stays present and says Unavailable with the reason rather than pretending
    # a stage that PaintPBR weights alone cannot run.
    if enabled is not None and "texture_paint" not in enabled:
        rows["paint"].update(state="skipped", status="Skipped", detail="texture painting disabled")
    elif job and enabled is None:
        rows["paint"].update(
            state="unknown",
            status="Unknown",
            detail=UNKNOWN_DETAIL,
            detail_secondary="this build has no PaintPBR runtime, so this build could not run the stage",
        )
    else:
        rows["paint"].update(
            state="skipped",
            status="Unavailable",
            detail="this build has no PaintPBR runtime, so the stage cannot run",
        )

    # Row 5 — finalization and Blender import. A geometry worker exiting 0 is
    # NOT a finished job: DONE advances only once the imported objects were
    # verified on Blender's main thread.
    imported = str((import_state or {}).get("status") or "")
    if imported == "completed":
        rows["finalize"].update(state="done", status="Completed", detail="Added to scene")
    elif imported == "importing":
        rows["finalize"].update(state="active", status="Importing", detail="Reading the generated mesh into Blender")
    elif imported in {"failed", "recovering"}:
        # The row names the cause the Blender side actually hit -- an importer
        # refusal, a mesh that landed with no vertices -- rather than a generic
        # refusal, and keeps the sentence the reader can act on. The whole text
        # stays in the engine notice and the logs.
        cause = str((import_state or {}).get("detail") or "")
        rows["finalize"].update(
            state="failed",
            status="Import failed",
            detail=f"Recovery available — {cause[:34]} — file preserved" if cause else "Recovery available — the generated file is preserved",
        )
    elif job and status == "completed":
        rows["finalize"].update(state="indeterminate", status="Waiting", detail="mesh ready; Blender import pending")
    elif job and cancelled:
        rows["finalize"].update(state="cancelled", status="Cancelled", detail="")
    elif job and failed:
        rows["finalize"].update(state="waiting", status="Waiting", detail=WAITING_DETAIL["finalize"])
    elif job and running:
        rows["finalize"].update(state="waiting", status="Waiting", detail=WAITING_DETAIL["finalize"])

    out = []
    for key, _title in STAGE_TITLES:
        row = rows[key]
        if row["state"] not in STATUSES:
            raise ValueError(f"stage state {row['state']} is outside the vocabulary")
        # One sentence answers all four questions a reader asks of a row: which
        # stage, which runtime it is configured to run on, what state it is in,
        # and what that state means. A bare `Waiting`/`Skipped`/`Failed` answers
        # none of them, and this line is what any drawing layer shows verbatim.
        line = f"{row['title']} — {row['backend']} — {row['status']}"
        if row["detail"]:
            line = f"{line} · {row['detail']}"
        row["line"] = line
        out.append(row)
    return tuple(out)
