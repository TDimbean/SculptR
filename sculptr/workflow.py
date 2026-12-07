"""One declarative graph from the five workflow components to what they require.

The brief that asked for a modular tool also named the defect this module exists
to stop: an "overly unified runner installation model" that downloads components
the user may not need, and a UI that shows downloaded files as if they were
usable functionality. Both come from one structural mistake — a consumer asking
the store what is on disk instead of stating what IT needs. This module is the
declaration; the authorities it reads stay the only sources of fact:

* ``sculptr/catalog.py`` CATALOG — the pinned model identities and their files;
* ``sculptr/runtime_manifest.py`` PROFILES/ARTIFACTS — the pinned environments,
  wheels, source archives and adapters;
* ``sculptr/runtime.py`` — environment identity (``stack-<py>-<cuda>-torch-<v>``)
  and the pinned artifact plan per profile, already deduplicated by
  ``artifact_identity``;
* ``sculptr/readiness.py`` — artifact truth against this build's install
  attestation, and which worker profiles are healthy.

Four concepts stay separate because the panel must be able to say one without
the others:

* **enabled** — the user's desired workflow (a checkbox, and nothing else);
* **installed** — bytes this build's install markers attest are on disk;
* **verified** — present at the length/digest this build's pins name;
* **ready** — enabled AND verified AND its worker environment reports healthy
  AND this build has an implementation that can run it.

Toggling a checkbox changes only `enabled`. Nothing here downloads, deletes, or
rebuilds anything: the user presses Download, Update, or Clean Up explicitly.

`capability` is declared once per component against what this build actually
implements (`engine/inference_runner.py` BACKEND_MODULES plus the daemon's own
preprocessing worker). A component whose weights are installed but whose action
``inference_runner.py`` refuses by name is ``not_implemented``, never ``ready`` —
that is the difference between "the files are here" and "the tool can do it",
and collapsing them is what made the old panel offer Enhance/Repaint buttons
that could only ever fail.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from .catalog import CATALOG
from .runtime_manifest import PROFILES as RUNNER_PROFILES, artifact_identity
from .runtime import (
    environment_groups,
    environment_name,
    journal_entries,
    plan as profile_plan,
)
from .readiness import pinned_local_paths, runner_health, stage_readiness, worker_profiles
from .readiness import model_artifacts

CONTROL_MARKER = "component"

# The workflow components, in the order the Models tab draws them. Every field
# names an authority rather than restating it: `models` are catalog identities,
# `profiles` are runtime-manifest worker profiles, and a component with no
# pinned identity states that it has none.
COMPONENTS: tuple[dict[str, Any], ...] = (
    {
        "component_id": "background",
        "label": "Background Removal",
        "models": ("feynobg",),
        # Declared here rather than read back: PROFILES["segment"]["models"]
        # already names feynobg, and `profile_bindings` proves the two agree.
        "profiles": ("segment",),
        "extra_profiles": (),
        "mode": "input",
        "capability": "implemented",
        "capability_detail": (
            "runs as its own isolated worker (engine/segmenter_runner.py) inside "
            "the segment environment; its GPU memory is released before geometry starts"
        ),
        "hardware_note": "",
    },
    {
        "component_id": "shape_single",
        "label": "Single-Image Geometry",
        "models": ("hunyuan",),
        "profiles": ("hunyuan",),
        "extra_profiles": (),
        "mode": "geometry",
        "capability": "implemented",
        "capability_detail": (
            "Hunyuan3D 2.1 hy3dshape.pipelines at the pinned revision 82920d64, "
            "with the v2-1 DiT/VAE pair"
        ),
        "hardware_note": "",
    },
    {
        "component_id": "shape_mv",
        "label": "Four-View Geometry",
        "models": ("hunyuan_mv",),
        "profiles": ("hunyuan",),
        "extra_profiles": (),
        "mode": "geometry",
        "capability": "implemented",
        "capability_detail": (
            "Hunyuan3D 2.0 hy3dgen.shapegen at the pinned revision f8db6309, with the "
            "v2-mv DiT and v2-0 VAE; the view mapping contract is {front,left,right,back} "
            "-> PIL.Image"
        ),
        "hardware_note": (
            "shares the hunyuan environment with Single-Image Geometry: both profiles "
            "pin cpython-3.10 / cu124 / torch-2.5.1, so one venv is built once"
        ),
    },
    {
        "component_id": "texture_paint",
        "label": "Texture Painting",
        "models": ("texture",),
        "profiles": (),
        "extra_profiles": (),
        "mode": "paint",
        "capability": "not_implemented",
        "capability_detail": (
            "this build provisions no PaintPBR runtime (no paint profile and no hy3dpaint "
            "adapter in runtime_manifest.PROFILES) and engine/inference_runner.py refuses "
            "repaint_texture by name, so the installed PaintPBR weights are not usable "
            "functionality in this build"
        ),
        "hardware_note": (
            "the upstream PaintPBR reference recommends 21 GB VRAM for its documented "
            "preset; no lower-memory path is tested here, so this build reports "
            "untested rather than claiming a card fits"
        ),
        "recommended_vram_bytes": 21 * 1024**3,
    },
    {
        "component_id": "enhance_detail",
        "label": "Enhance Detail",
        "models": ("hi3d",),
        "profiles": ("hi3d",),
        # PROFILES["hi3d"]["models"] is empty: the runner provisions the hi3d
        # environment (hi3dgen adapter + its pinned wheel stack) while the
        # weights stay a catalog download, so the component-to-profile binding
        # is the only place that can state it. `profile_bindings` reports the
        # manifest's own view of this rather than hiding the gap.
        "extra_profiles": ("hi3d",),
        "mode": "enhance",
        "capability": "not_implemented",
        "capability_detail": (
            "engine/inference_runner.py refuses enhance_detail by name: BACKEND_MODULES "
            "carries no module for it, so the hi3d environment and the DINOv2/trellis "
            "bytes this store holds cannot answer an Enhance request"
        ),
        "hardware_note": "",
    },
)

COMPONENT_BY_ID: dict[str, dict[str, Any]] = {
    entry["component_id"]: entry for entry in COMPONENTS
}

# The four workflow STAGES the Models tab groups the components into (T-074 P7).
# A stage is the question a reader has -- "can I remove backgrounds?", "can I get
# a mesh?" -- and the components under it are the model identities that answer it.
# Grouping is presentation only: every authority (enabled, installed, verified,
# ready, the plan, the job record) still names COMPONENTS identities, and a stage
# row is never a second readiness opinion. The order is the order the Models tab
# draws; `components` lists the component ids whose bodies the stage card carries.
# Mesh Generation holds BOTH geometry identities because they are alternatives for
# one stage, and one job still refuses to use both at once (`stage_selection`).
STAGES: tuple[dict[str, Any], ...] = (
    {
        "stage_id": "background",
        "label": "Background Removal",
        "components": ("background",),
    },
    {
        "stage_id": "mesh",
        "label": "Mesh Generation",
        "components": ("shape_single", "shape_mv"),
    },
    {
        "stage_id": "enhance",
        "label": "Enhance Detail",
        "components": ("enhance_detail",),
    },
    {
        "stage_id": "texture",
        "label": "Texture Painting",
        "components": ("texture_paint",),
    },
)

STAGE_IDS: tuple[str, ...] = tuple(entry["stage_id"] for entry in STAGES)
STAGE_BY_ID: dict[str, dict[str, Any]] = {entry["stage_id"]: entry for entry in STAGES}
COMPONENT_STAGE: dict[str, str] = {
    component_id: entry["stage_id"] for entry in STAGES for component_id in entry["components"]
}


def stage_components(stage_id: str) -> tuple[str, ...]:
    """The component identities one stage card carries, in registry order."""
    entry = STAGE_BY_ID.get(str(stage_id or ""))
    return tuple(entry["components"]) if entry else ()
GEOMETRY_COMPONENTS = tuple(
    entry["component_id"] for entry in COMPONENTS if entry["mode"] == "geometry"
)
MODEL_COMPONENT: dict[str, str] = {
    model_id: entry["component_id"]
    for entry in COMPONENTS
    for model_id in entry["models"]
}


def component_ids(enabled: Iterable[str]) -> tuple[str, ...]:
    """Canonical component order for an enabled set — an unknown id is refused."""
    wanted = {str(name) for name in enabled}
    unknown = sorted(name for name in wanted if name not in COMPONENT_BY_ID)
    if unknown:
        raise ValueError(f"Unknown workflow component(s): {', '.join(unknown)}")
    return tuple(entry["component_id"] for entry in COMPONENTS if entry["component_id"] in wanted)


def component_profiles(component_id: str) -> tuple[str, ...]:
    """The worker profiles one component requires — declared plus manifest-derived."""
    entry = COMPONENT_BY_ID[component_id]
    names = set(entry["profiles"]) | set(entry["extra_profiles"])
    for model_id in entry["models"]:
        names.update(worker_profiles(model_id))
    return tuple(name for name in RUNNER_PROFILES if name in names)


def profile_bindings() -> dict[str, tuple[str, ...]]:
    """What the runtime manifest itself declares per profile — the cross-check.

    Kept separate from `component_profiles` so a reader can see the two views of
    one binding: the manifest's `models` list and this registry's components. A
    profile the manifest ties to no model (hi3d) is a gap this module states,
    never a silent invention.
    """
    return {
        name: tuple(
            model_id
            for model_id in (info.get("models") or ())
            if model_id in MODEL_COMPONENT
        )
        for name, info in RUNNER_PROFILES.items()
    }


def adapters_for(profiles: Iterable[str]) -> tuple[str, ...]:
    """The adapter code trees these profiles install, in manifest order."""
    wanted = set(profiles)
    ordered: list[str] = []
    for name, info in RUNNER_PROFILES.items():
        if name not in wanted:
            continue
        for adapter in info.get("adapters") or ():
            if adapter not in ordered:
                ordered.append(adapter)
    return tuple(ordered)


def model_pins(model_id: str) -> dict[str, tuple[str | None, str]]:
    """Pinned local paths for one catalog model, offline (the readiness rule)."""
    spec = CATALOG.get(model_id)
    if spec is None:
        return {}
    return pinned_local_paths(spec)


def plan(enabled: Iterable[str], platform: str) -> dict[str, Any]:
    """The union of requirements for an enabled component set, deduplicated.

    `required = union(dependencies(component) for component in S)`, with one
    physical download object standing for every component that needs it: runtime
    artifacts deduplicate by ``runtime_manifest.artifact_identity`` (the rule the
    transfer journal already uses, so shared wheels stage once), model artifacts
    deduplicate by pinned local path (so `LICENSE`/`README.md` shared by several
    catalog models is one object, not one per model), and environments dedup by
    ``runtime.environment_name`` (so Single-Image and Four-View pay one venv).

    Disabled capabilities contribute nothing here: with only Single-Image enabled
    the plan carries no multiview checkpoint, no FeyNoBg payload, no PaintPBR
    weights and no hi3d environment.
    """
    selected = component_ids(enabled)
    models: list[str] = []
    for component_id in selected:
        for model_id in COMPONENT_BY_ID[component_id]["models"]:
            if model_id not in models:
                models.append(model_id)
    profiles: list[str] = []
    for component_id in selected:
        for name in component_profiles(component_id):
            if name not in profiles:
                profiles.append(name)
    ordered_profiles = [name for name in RUNNER_PROFILES if name in profiles]

    runtime_artifacts: list[dict[str, Any]] = []
    seen_identities: set[str] = set()
    for name in ordered_profiles:
        for entry in profile_plan(platform, name):
            identity = artifact_identity(entry)
            if identity in seen_identities:
                continue
            seen_identities.add(identity)
            runtime_artifacts.append(
                {
                    "artifact_id": entry["artifact_id"],
                    "kind": entry.get("kind", ""),
                    "local_path": entry["target"],
                    "size": int(entry["size"])
                    if isinstance(entry.get("size"), int)
                    and not isinstance(entry.get("size"), bool)
                    and entry.get("size") is not None
                    and entry["size"] >= 0
                    else None,
                    "sha256": entry.get("sha256"),
                    "profiles": tuple(entry.get("profiles") or ()),
                    "optional": bool(entry.get("optional")),
                    "consumers": tuple(
                        component_id
                        for component_id in selected
                        if set(component_profiles(component_id)) & set(entry.get("profiles") or ())
                    ),
                }
            )

    model_paths: dict[str, dict[str, Any]] = {}
    for model_id in models:
        component_id = MODEL_COMPONENT.get(model_id, "")
        for local_path, (digest, repository) in sorted(model_pins(model_id).items()):
            record = model_paths.get(local_path)
            consumers = {component_id} if component_id else set()
            if record:
                record["digest"] = record["digest"] or digest
                record["repository"] = record["repository"] or repository
                record["consumers"] = tuple(sorted(set(record["consumers"]) | consumers))
                continue
            model_paths[local_path] = {
                "path": local_path,
                "digest": digest,
                "repository": repository,
                "shared": False,
                "consumers": tuple(sorted(consumers)),
            }
    # A path more than one catalog model names is one documentation object; the
    # store keeps one file under that name, so no per-model attestation applies.
    path_owners: dict[str, int] = {}
    for model_id in models:
        for local_path in model_pins(model_id):
            path_owners[local_path] = path_owners.get(local_path, 0) + 1
    for local_path, record in model_paths.items():
        record["shared"] = path_owners.get(local_path, 0) > 1

    runtime_bytes = 0
    runtime_unknown = 0
    for entry in runtime_artifacts:
        if entry["size"] is None:
            runtime_unknown += 1
        else:
            runtime_bytes += entry["size"]

    return {
        "components": selected,
        "models": tuple(models),
        "profiles": tuple(ordered_profiles),
        "environments": environment_groups(ordered_profiles) if ordered_profiles else {},
        "adapters": adapters_for(ordered_profiles),
        "runtime_artifacts": tuple(runtime_artifacts),
        "model_paths": model_paths,
        "runtime_bytes": runtime_bytes,
        "runtime_unknown_sizes": runtime_unknown,
        # Model payload bytes are never invented offline: the catalog pins a
        # digest, not a length, so the live store (install markers) answers with
        # `component_state.bytes_on_disk`, and a plan states no total for a
        # payload whose size the source never announced.
        "model_bytes_announced": False,
        "geometry_enabled": tuple(name for name in selected if name in GEOMETRY_COMPONENTS),
    }


def plan_is_valid(enabled: Iterable[str]) -> tuple[bool, str]:
    """(ok, why) for a desired workflow — the one rule the panel may state.

    At least one geometry mode must be enabled for new geometry generation.
    Texture Painting and Enhance Detail could in principle act on an existing
    Blender mesh, but this build refuses both actions, so enabling one alone
    still leaves nothing that can run and says so.
    """
    selected = component_ids(enabled)
    if not selected:
        return False, "no component is enabled, so nothing in the workflow can run"
    geometry = tuple(name for name in selected if name in GEOMETRY_COMPONENTS)
    if not geometry:
        return False, "a geometry mode (Single-Image or Four-View) must be enabled to generate new geometry"
    return True, ""


class StageCombinationRefused(ValueError):
    """One job's stage configuration cannot run, or its own claims disagree.

    The engine records it as a structured failure code (`stages_impossible`), so
    the reader who queued the job gets the reason from the job record rather than
    from a message that has to be re-derived downstream.
    """


def stage_selection(
    enabled: Iterable[str],
    *,
    geometry_component: str = "",
    model_id: str = "",
) -> tuple[tuple[str, ...], str]:
    """(stages, why_not) for ONE generation job's checked components.

    Kept apart from `plan_is_valid` and `plan` because they answer different
    questions. Two geometry components may both sit in a provisioning plan --
    downloading both checkpoints is one transaction and nothing about the store
    objects to choosing one -- but a single job carries one view set and one
    geometry worker, so it cannot run both modes at once.

    The request also names the geometry mode it fed (`geometry_component`, chosen
    by how many views it carries) and the model id that mode resolved to
    (`model_id`). Those are one claim about one stage, so a set that contradicts
    either answers `why_not` rather than running the mode a reader would not find
    in the row -- the job record then cannot say one mode in `workflow`, another
    in `geometry_component` and a third behind `model_id`.
    """
    selected = component_ids(enabled)
    geometry = tuple(name for name in selected if name in GEOMETRY_COMPONENTS)
    if len(geometry) > 1:
        return (), "geometry runs in one mode per job: check Single-Image Geometry or Four-View Geometry, not both"
    if geometry_component:
        mode = str(geometry_component)
        if geometry and geometry[0] != mode:
            return (), f"the job's stages name {geometry[0]} while the request fed {mode}"
    if model_id:
        named = MODEL_COMPONENT.get(str(model_id), "")
        if named in GEOMETRY_COMPONENTS and geometry and named != geometry[0]:
            return (), f"the model named for the job ({model_id}) runs {named}, not the {geometry[0]} the stages name"
    return selected, ""


def component_requirements(component_id: str) -> dict[str, Any]:
    """What one workflow stage asks for — stated here, decided elsewhere.

    The dependency registry is the only source of requirements: which model
    identities implement the stage, which worker profiles they need (declared
    pins plus what the runtime manifest derives), and what this build knows about
    the capability. It states no verdict about the store — readiness belongs to
    `readiness.stage_readiness`, the one evaluator every consumer reads.
    """
    entry = COMPONENT_BY_ID[component_id]
    return {
        "component_id": component_id,
        "label": entry["label"],
        "mode": entry["mode"],
        "capability": entry["capability"],
        "capability_detail": entry["capability_detail"],
        "hardware_note": entry.get("hardware_note", ""),
        "recommended_vram_bytes": entry.get("recommended_vram_bytes"),
        "models": tuple(entry["models"]),
        "profiles": component_profiles(component_id),
        "announced_bytes": {model_id: announced_bytes(model_id) for model_id in entry["models"]},
    }


def component_state(models_root, component_id: str, platform: str = "", *, truths: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """One component's four concepts, answered by the one readiness evaluator.

    The registry supplies the requirements and `readiness.stage_readiness` decides
    them: `installed`/`verified` come from this build's install attestation against
    the current pins (never "a directory exists"), `environments` from the
    provisioned runner health, and `ready` additionally demands that this build
    implements the capability. A manifest stated only as a glob (PaintPBR offline)
    answers `None` (undetermined), which keeps the card from claiming either
    verdict. `platform` is kept for the callers that state a hardware note; the
    readiness answer itself does not depend on it.

    `truths` hands over the per-model artifact truths a caller already evaluated
    for the reading it is rendering, so one snapshot walks the store once and every
    stage row in it agrees with the model rows beside it. Nothing is cached here.
    """
    return stage_readiness(models_root, component_requirements(component_id), truths=truths)


def stage_registry(models_root, platform: str = "", *, truths: Mapping[str, Any] | None = None) -> tuple[dict[str, Any], ...]:
    """Every workflow stage, in registry order, with the one readiness answer.

    The generic registry surface for anything that organizes models by the stage
    they implement: the Models page, the bridge snapshot and the task queue all
    read these rows rather than walking the store or deciding readiness again.

    The artifact truths are evaluated ONCE for the whole reading and shared by all
    the stage rows, so a page rendered from these rows cannot show a model as
    installed on one card and its stage as uninstalled on the next. A caller that
    already evaluated them for its snapshot passes them in; nothing here caches,
    so the next refresh re-evaluates the bytes as they are now.
    """
    shared = truths if truths is not None else model_artifacts(models_root)
    return tuple(
        stage_readiness(models_root, component_requirements(entry["component_id"]), truths=shared)
        for entry in COMPONENTS
    )


def environment_states(models_root, profiles: Iterable[str]) -> dict[str, dict[str, Any]]:
    """Environment identity and health for a profile set — one read of the state.

    Keyed by the derived environment name, so two profiles that pin the same
    stack (the hunyuan geometry worker plus its multiview sibling) answer ONE
    environment rather than two rows claiming the same venv twice.
    """
    health = runner_health(models_root)
    recorded = health.get("profiles") or {}
    states: dict[str, dict[str, Any]] = {}
    for env_name, group in environment_groups(profiles).items():
        states[env_name] = {
            "environment": env_name,
            "profiles": group,
            "healthy": all(bool(recorded.get(name)) for name in group),
            "runner_version": str(health.get("runner_version") or ""),
        }
    return states


def announced_bytes(model_id: str) -> float:
    """The size a catalog source announces for a model, as bytes, or 0.0.

    ``display_size`` is a human sentence ("8.03 GB"), so the number it carries is
    approximate by construction: it is only ever summed for a payload that is NOT
    on disk, and the card says "announced" rather than showing it as an exact
    count. Exact bytes for what is already installed come from disk.
    """
    spec = CATALOG.get(model_id)
    if spec is None:
        return 0.0
    text = str(getattr(spec, "display_size", "") or "").strip()
    number, _, unit = text.partition(" ")
    try:
        value = float(number)
    except ValueError:
        return 0.0
    scale = {"B": 1, "KB": 1024, "MB": 1024**2, "GB": 1024**3, "TB": 1024**4}.get(unit.upper())
    return value * scale if scale else 0.0


def aggregate(models_root, enabled: Iterable[str], platform: str, *, truths: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """One aggregate answer for the whole desired workflow — the Runtime/Engine card.

    The card used to answer per model, which is what made a user read four cards
    to learn that generation could not run. This reads every component once and
    states four things that stay distinct: what the desired plan still needs
    (exact runtime bytes the manifest pins, plus the sizes its sources announce
    for payloads not on disk), what is ready now, what this build cannot run at
    all, and what is on disk but belongs to no enabled component (only a request
    to review, never an automatic removal).
    """
    desired = plan(enabled, platform)
    states = {cid: component_state(models_root, cid, platform, truths=truths) for cid in desired["components"]}
    environments = environment_states(models_root, desired["profiles"])
    needs_work = tuple(cid for cid in desired["components"] if not states[cid]["ready"])
    cannot_run = tuple(cid for cid in desired["components"] if not states[cid]["implemented"])
    can_install = tuple(cid for cid in needs_work if cid not in cannot_run)
    environments_missing = tuple(name for name, info in sorted(environments.items()) if not info["healthy"])
    unverified = tuple(
        cid for cid, state in states.items() if state["installed"] is False or state["installed"] is None
    )
    # Exact bytes are only ever claimed for the pinned runtime payload; a model
    # payload's size comes from the source's own sentence, so it is summed
    # separately and labelled as announced.
    runtime_needed = desired["runtime_bytes"] if environments_missing else 0
    announced = sum(
        announced_bytes(model_id)
        for cid in can_install
        for model_id in COMPONENT_BY_ID[cid]["models"]
        if states[cid]["installed"] is not True
    )
    valid, why = plan_is_valid(enabled)
    others = {
        cid: component_state(models_root, cid, platform, truths=truths)
        for cid in (entry["component_id"] for entry in COMPONENTS)
        if cid not in states
    }
    unused = tuple(cid for cid, state in others.items() if state["bytes_on_disk"] > 0)
    return {
        "platform": platform,
        "valid": valid,
        "valid_reason": why,
        "components": desired["components"],
        "states": states,
        "environments": environments,
        "all_ready": bool(desired["components"]) and valid and not needs_work,
        "needs_work": needs_work,
        "can_install": can_install,
        "cannot_run": cannot_run,
        "unverified": unverified,
        "environments_missing": environments_missing,
        "runtime_bytes": runtime_needed,
        "runtime_exact": bool(environments_missing) and desired["runtime_unknown_sizes"] == 0,
        "announced_bytes": announced,
        "unused_components": unused,
        "unused_bytes": sum(int(others[cid]["bytes_on_disk"]) for cid in unused),
        "adapters": desired["adapters"],
        "blockers": tuple(
            blocker for cid in needs_work for blocker in states[cid]["blockers"]
        ),
    }
