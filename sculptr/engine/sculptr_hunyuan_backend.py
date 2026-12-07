"""Standalone Hunyuan geometry backend -- real inference path, two upstream implementations.

The worker launcher (``sculptr/engine/inference_runner.py``) resolves this
module through the worker script's own directory, so the module may import
stdlib, and at call time the provisioned environment's pinned packages only.

Two upstream geometry implementations are carried, one per Hunyuan generation,
each pinned to one immutable git revision. The catalog model identity that
travels in the generate command (``request["model_id"]``) selects which one
runs -- nothing is guessed from what happens to be installed on disk:

* Hunyuan3D 2.0, catalog ``hunyuan_mv``: ``hy3dgen.shapegen.Hunyuan3DDiTFlowMatchingPipeline``
  from Tencent-Hunyuan/Hunyuan3D-2 at f8db63096c8282cb27354314d896feba5ba6ff8a.
* Hunyuan3D 2.1, catalog ``hunyuan``: ``hy3dshape.pipelines.Hunyuan3DDiTFlowMatchingPipeline``
  from Tencent-Hunyuan/Hunyuan3D-2.1 at 82920d643c0dc2f7bfd7255f45f62d386edfe60c.

Call shapes verified against upstream source at those two revisions (2026-11-20):

* 2.0 ``hy3dgen/shapegen/pipelines.py``: ``from_pretrained(cls, model_path, device='cuda',
  dtype=torch.float16, use_safetensors=True, variant='fp16', subfolder='hunyuan3d-dit-v2-0',
  **kwargs)``; ``Hunyuan3DDiTFlowMatchingPipeline.__call__`` takes image / num_inference_steps
  / guidance_scale / octree_resolution / num_chunks / generator / enable_pbar / output_type
  (no ``mask``) and returns a list of ``trimesh.Trimesh``.
* 2.0 multiview ``image`` argument (verified at f8db6309 against the installed adapter, 2026-11-26):
  ``pipelines.py`` declares ``image: Union[str, List[str], Image.Image, dict, List[dict]]`` and
  ``prepare_image`` wraps a non-list argument as ``[image]`` before calling the checkpoint's own
  processor; the pinned ``hunyuan3d-dit-v2-mv/config.yaml`` names
  ``hy3dgen.shapegen.preprocessors.MVImageProcessorV2`` (size 512), whose ``__call__(image_dict)``
  iterates ``image_dict.items()`` and looks each key up in ``view2idx`` = front 0, left 1, back 2,
  right 3 (docstring: "front, front clockwise 90, back, front clockwise 270"), then sorts by that
  index -- so one multi-view set is ONE ``{view_tag: PIL.Image}`` mapping, and a plain list of
  images hands an ``Image`` to ``.items()`` ("'Image' object has no attribute 'items'").
  ``examples/shape_gen_multiview.py`` passes the mapping directly. The conditioner
  (``models/conditioner.py``) asserts ``num_views == len(view_idx)``, so any subset of those four
  tags is legal; view tags are the adapter's own names, which are the panel's front/left/right/back.
* 2.1 ``hy3dshape/hy3dshape/pipelines.py``: the same class name, and its ``__call__`` carries
  that same kwarg set plus ``mask``; ``from_pretrained`` is inherited from the base
  ``Hunyuan3DDiTPipeline`` with ``use_safetensors=False, variant='fp16',
  subfolder='hunyuan3d-dit-v2-1'``. 2.1's package lives at ``hy3dshape/hy3dshape`` inside the
  repository -- the directory above it has no ``__init__.py``, so the repo-root ``hy3dshape`` is
  a namespace directory, not an importable package. Provisioning copies the INNER directory into
  the environment's own site-packages under the name ``hy3dshape``, which is what makes
  ``import hy3dshape.pipelines`` work without upstream's ``sys.path`` dance.
* Both ``smart_load_model`` implementations (2.0 ``shapegen/utils.py``, 2.1
  ``hy3dshape/utils/utils.py``) are the same rule:
  ``expanduser(join(HY3DGEN_MODELS or '~/.cache/hy3dgen', model_path, subfolder))``, then
  ``config.yaml`` plus ``model<variant>.<extension>`` with ``extension`` taken from
  ``use_safetensors``. An ABSOLUTE ``model_path`` wins that join (os.path.join drops
  everything left of an absolute component), so the backend passes the model root and the
  pinned checkpoint directory name -- no environment variable and no ``sys.path`` insert.

Checkpoint compatibility is pinned against those revisions, not assumed: the catalog
(sculptr/catalog.py) downloads ``hunyuan3d-dit-v2-1/config.yaml`` + ``model.fp16.ckpt`` and
``hunyuan3d-vae-v2-1/model.fp16.ckpt`` for the 2.1 pin -- 2.1's loader reads exactly those two
files with ``use_safetensors=False`` -- while the 2.0 pins are
``hunyuan3d-dit-v2-mv/model.fp16.safetensors`` + ``hunyuan3d-vae-v2-0/model.fp16.safetensors``,
which 2.0 reads with ``use_safetensors=True``. Weight files are therefore named per identity
(``weights`` below), never one extension for both generations. The VAE directory pin stays a
pairing invariant: both pipelines embed the VAE through ``vae.``-prefixed keys inside the DiT
file, and a DiT whose pinned VAE partner is absent stays refused -- a mismatched pair silently
corrupts the mesh, which is why the catalog role wording names its matching VAE.

Both packages' ``__init__.py`` files are identical in shape and eagerly relative-import
``.pipelines``, ``.postprocessors`` and ``.preprocessors``; ``pipelines.py`` in both pulls numpy,
torch, trimesh, yaml, Pillow, diffusers and tqdm at import time, reaches ``.models.autoencoders``
and ``.utils``, and the model registries reach ``models/conditioner.py``, which imports
torchvision and the transformers CLIP/DINOv2 encoders at module top. So numpy, trimesh, pymeshlab,
pyyaml, safetensors, diffusers, tqdm, Pillow and transformers all belong in the provisioned
environment as pins (sculptr/runtime_manifest.py PROFILES["hunyuan"]["pypi_pins"]), never a
``sys.path`` insert.

Dependency finding recorded while reconciling the pins (for the health pass): upstream 2.0's
setup.py at the pinned revision declares ``transformers>=4.48.0``, while upstream 2.1's
requirements.txt at its pinned revision ships the tested pin ``transformers==4.46.0``. One
environment cannot carry two builds of one distribution, so the runner pins the higher floor,
which is the only declared requirement of the two; 2.1's exact pin is an upstream tested
version, and it imports the same CLIP/DINOv2/AutoModel encoders 2.0 imports at that floor.
Whether 2.1 runs clean at the floor is proven at import time by the health probe, not assumed
here.

ComfyUI's native Hunyuan3D 2.0 support is a REFERENCE ONLY: Comfy-Org/Hunyuan-3D-2.0 repackages
the SAME checkpoints the catalog pins (hunyuan3d-dit-v2-mv / v2-mv-turbo / v2 as single
.safetensors files). No comfy module may ever be imported -- that would carry an unpinned torch.
Keep this identity note; do not "wire" ComfyUI in.
"""

from __future__ import annotations

import importlib
from pathlib import Path

from typing import Callable, Mapping

PIPELINE_CLASS = "Hunyuan3DDiTFlowMatchingPipeline"
PIPELINE_VARIANT = "fp16"
REQUIRED_CHECKPOINT_FILE = "config.yaml"
# The shape the pinned processor accepts as ``image``, claimed by each identity.
CONTRACT_SINGLE_IMAGE = "single_image"
CONTRACT_VIEW_MAPPING = "view_mapping"

# What this module can actually do, stated where the launcher can read it. The
# launcher refuses an action that is not declared here, so a mapping elsewhere
# cannot make a geometry module answer for a capability it never implemented:
# ``repaint_texture`` used to resolve to this module, which reads images and
# writes a mesh and has no texture, paint or background-removal code at all
# (upstream keeps those in hy3dgen/texgen and hy3dpaint, not provisioned here).
CAPABILITIES: frozenset[str] = frozenset({"generate"})

HUNYUAN_2_0_ADAPTER = "hunyuan3d-2"
HUNYUAN_2_1_ADAPTER = "hunyuan3d-2.1"

# Catalog model_id -> the geometry implementation upstream ships for that generation.
# The repository/revision strings mirror runtime_manifest.ADAPTERS, which is what
# provisions the code; they are carried here because the worker runs outside the
# package and must still be able to name the revision it expects. ``weights`` is
# the file the pinned loader reads next to config.yaml at that revision.
GEOMETRY_BY_MODEL: dict[str, dict[str, object]] = {
    "hunyuan": {
        "adapter": HUNYUAN_2_1_ADAPTER,
        "repository": "Tencent-Hunyuan/Hunyuan3D-2.1",
        "revision": "82920d643c0dc2f7bfd7255f45f62d386edfe60c",
        "package": "hy3dshape.pipelines",
        "dit": "hunyuan3d-dit-v2-1",
        "vae": "hunyuan3d-vae-v2-1",
        "weights": "model.fp16.ckpt",
        "use_safetensors": False,
        # What the pinned processor accepts as ``image`` (verified against the
        # adapter source at the pinned revision, and against the checkpoint's
        # own config.yaml, which names the processor class):
        #   "single_image" -- one PIL image, or a list for a batch.
        #   "view_mapping" -- ONE {view_tag: PIL image} mapping; the pinned
        #   MVImageProcessorV2 iterates image_dict.items() over view2idx
        #   (front 0, left 1, back 2, right 3) and sorts by that index.
        "image_contract": CONTRACT_SINGLE_IMAGE,
    },
    "hunyuan_mv": {
        "adapter": HUNYUAN_2_0_ADAPTER,
        "repository": "Tencent-Hunyuan/Hunyuan3D-2",
        "revision": "f8db63096c8282cb27354314d896feba5ba6ff8a",
        "package": "hy3dgen.shapegen",
        "dit": "hunyuan3d-dit-v2-mv",
        "vae": "hunyuan3d-vae-v2-0",
        "weights": "model.fp16.safetensors",
        "use_safetensors": True,
        "image_contract": CONTRACT_VIEW_MAPPING,
    },
}

COMFYUI_NATIVE_REFERENCE = {
    "docs": "https://docs.comfy.org/tutorials/3d/hunyuan3D-2",
    "hf": "https://huggingface.co/Comfy-Org/Hunyuan-3D-2.0",
    "checkpoints": (
        "hunyuan3d-dit-v2-mv",
        "hunyuan3d-dit-v2-mv-turbo",
        "hunyuan3d-dit-v2",
    ),
}

# Upstream defaults (verified identical on both revisions): 50 steps, guidance 5.0,
# octree 384, 8000 chunks; bounds protect a worker from unbounded octrees.
SETTINGS_BOUNDS = {
    "steps": (1, 150, 50),
    "guidance_scale": (0.1, 20.0, 5.0),
    "octree_resolution": (24, 512, 384),
    "num_chunks": (1, 100000, 8000),
    "seed": (0, 2**31 - 1, 0),
}
SETTINGS_DEVICE_CHOICES = ("cuda", "cpu")
SETTINGS_DEVICE_DEFAULT = "cuda"

VIEW_NAMES = ("front", "left", "right", "back")


class GeometryBackendUnavailable(RuntimeError):
    """A precondition for a real generation is missing; nothing was sampled."""


def _walk_too_deep() -> int:
    return 3


def _geometry_identity(model_id: str) -> dict:
    """Take the pinned implementation for a catalog model identity.

    The identity is explicit in the command, never inferred from which
    checkpoints happen to sit on disk: an installed pin pair for the other
    Hunyuan generation must not decide which upstream pipeline runs, because
    the two generations load their weights differently (safetensors against
    ckpt) and export through different packages.
    """
    record = GEOMETRY_BY_MODEL.get(str(model_id or ""))
    if not record:
        raise GeometryBackendUnavailable(
            "no pinned geometry implementation for catalog model "
            f"{model_id or '(no model_id in the command)'}; "
            f"the generate command must carry one of: {', '.join(sorted(GEOMETRY_BY_MODEL))}"
        )
    return dict(record)


def _require_checkpoint_files(directory: Path, name: str, weights: str) -> None:
    """Name EVERY missing member, so a half-installed pin says what to fix.

    smart_load_model on both revisions builds ``ckpt_name = f'model{variant}.{extension}'``
    next to ``config.yaml`` and reaches both in one pass; blaming only the first absent
    member would point at config.yaml when the weights are the file that never landed.
    The weights name comes from the identity, because the 2.1 pins carry a ``.ckpt``
    and the 2.0 pins carry a ``.safetensors``.
    """
    missing = [
        required
        for required in (REQUIRED_CHECKPOINT_FILE, weights)
        if not (directory / required).is_file()
    ]
    if not missing:
        return
    raise GeometryBackendUnavailable(
        f"pinned checkpoint {name} is incomplete on disk: "
        + "; ".join(f"{directory / required} missing" for required in missing)
    )


def _members_present(directory: Path, weights: str) -> bool:
    """True when a candidate directory carries both members the pin names."""
    return all(
        (directory / required).is_file()
        for required in (REQUIRED_CHECKPOINT_FILE, weights)
    )


def _staging_shadows(root: Path, candidate: Path) -> bool:
    """Transfer staging areas are ``<models root>/<model_id>.partial``.

    Their members carry final names and truncated bytes mid-flight, so a
    checkpoint read from one would run the pipeline on unproved weights.
    Candidates below a staging directory are not considered at all.
    """
    try:
        steps = candidate.relative_to(root).parts[:-1]
    except ValueError:
        steps = candidate.parts[:-1]
    return any(step.endswith(".partial") for step in steps)


def _find_checkpoints(model_directory: Path, record: Mapping[str, str]) -> tuple[Path, Path]:
    """Locate the pin pair this catalog identity was downloaded as.

    The pair is named by the identity, not scanned for: a DiT whose pinned VAE
    partner is absent stays refused -- running a DiT against a mismatched VAE
    silently corrupts the mesh (the catalog's "matching VAE" role wording is
    that invariant). A half-installed transfer is refused here, naming the
    file, instead of dying as an upstream FileNotFoundError mid-load.
    """
    root = Path(model_directory).resolve()
    expected = (str(record["dit"]), str(record["vae"]))
    found: dict[str, list[Path]] = {}
    for name, path in _scan_names(root, set(expected)):
        if _staging_shadows(root, path):
            continue
        found.setdefault(name, []).append(path)
    absent = [name for name in expected if name not in found]
    if absent:
        seen = ", ".join(sorted(found)) or "nothing"
        raise GeometryBackendUnavailable(
            f"the pinned checkpoints for {record['adapter']} are not installed as a pair "
            "under the models root: "
            + "; ".join(f"{name} missing" for name in absent)
            + f" (seen: {seen}; a checkpoint pin for the other Hunyuan generation is not "
            "a substitute -- "
            f"download {record['dit']} with {record['vae']} first)"
        )
    weights = str(record["weights"])
    directories: dict[str, Path] = {}
    for name in expected:
        candidates = found[name]
        complete = [candidate for candidate in candidates if _members_present(candidate, weights)]
        if not complete:
            # A half-installed pin stays refused whichever copy the store left
            # around, and the message still names every absent member.
            _require_checkpoint_files(candidates[0], name, weights)
        directories[name] = complete[0] if complete else candidates[0]
    return directories[expected[0]], directories[expected[1]]


def _scan_names(root: Path, names: set[str]) -> list[tuple[str, Path]]:
    hits: list[tuple[str, Path]] = []
    queue = [(root, 0)]
    while queue:
        directory, depth = queue.pop()
        try:
            entries = list(directory.iterdir())
        except OSError:
            continue
        for entry in entries:
            if not entry.is_dir() or entry.is_symlink():
                continue
            if entry.name in names:
                hits.append((entry.name, entry.resolve()))
            if depth + 1 < _walk_too_deep():
                queue.append((entry.resolve(), depth + 1))
    return hits


def _clamp_settings(settings: Mapping[str, object]) -> dict:
    params = {}
    for name, (low, high, default) in SETTINGS_BOUNDS.items():
        # A key the caller carried as None means "use upstream's default", not
        # "drop the kwarg": dropping guidance_scale left the pipeline on
        # whatever it defaults to, which is not what the panel offered.
        raw = settings[name] if name in settings and settings[name] is not None else default
        try:
            value = type(default)(raw)
        except (TypeError, ValueError):
            continue
        params[name] = min(max(value, low), high)
    device = str(settings.get("device", SETTINGS_DEVICE_DEFAULT))
    if device not in SETTINGS_DEVICE_CHOICES:
        device = SETTINGS_DEVICE_DEFAULT
    params["device"] = device
    return params


def _prepare_images(inputs: Mapping[str, object], contract: str) -> object:
    """One value in the shape the processor pinned for THIS identity accepts.

    Every named view is resolved on disk BEFORE Pillow is imported: a missing
    view must be a refusal the user can act on even in an environment where
    Pillow is not importable yet, and importing it first would turn a plain
    input mistake into an adapter failure.

    The shape is not guessed from what the request happens to carry. The
    checkpoint's own config.yaml names the processor class (2.1
    ``hy3dshape.preprocessors.ImageProcessorV2`` -- one image, or a list for a
    batch; 2.0 mv ``hy3dgen.shapegen.preprocessors.MVImageProcessorV2`` -- ONE
    ``{view_tag: PIL image}`` mapping, whose ``__call__`` iterates
    ``image_dict.items()`` and looks every key up in ``view2idx`` = front 0,
    left 1, back 2, right 3). Handing that processor a plain list puts an
    ``Image`` where it asks for ``.items()`` -- the "'Image' object has no
    attribute 'items'" crash. A subset of the four tags is legal (the
    conditioner asserts only ``num_views == len(view_idx)``), and the tag order
    is irrelevant because the processor sorts by that index, so the view
    assignment a user chose stays attached to the view, not to a list slot.

    An RGB input without alpha is refused, not auto-cleaned: upstream's
    auto-fix is its own rembg module (2.0 ``hy3dgen.rembg.py``, 2.1
    ``hy3dshape/rembg.py``), which needs onnxruntime -- a dependency neither
    geometry worker carries. The user supplies a transparent RGBA, or a later
    increment pins rembg explicitly. Upstream opens without a with-statement
    (examples/shape_gen.py: ``Image.open(path).convert("RGBA")``) and leaves
    the handle to the refcount; a worker can be long-lived, so the handle is
    closed here instead.

    Nothing is resized, re-cropped, mirrored or rotated here: the pinned
    processor does its own border/letterbox work at its pinned ``size`` (512 on
    both revisions), and pre-scaling here would fight that rule and could
    silently distort the user's render. What is handed over keeps each view's
    original pixel dimensions.
    """
    paths: list[tuple[str, Path]] = []
    for name in VIEW_NAMES:
        raw = inputs.get(name)
        if not raw:
            continue
        path = Path(str(raw))
        if not path.is_file():
            raise GeometryBackendUnavailable(
                f"input view {name} is not a file on disk: {path}"
            )
        paths.append((name, path))
    if not paths:
        raise GeometryBackendUnavailable("the generate command carried no input image")
    from PIL import Image

    views: list[tuple[str, Image.Image]] = []
    for name, path in paths:
        opened = Image.open(path)
        try:
            mode = opened.mode
            image = opened.convert("RGBA")
        finally:
            opened.close()
        if "A" not in mode:
            raise GeometryBackendUnavailable(
                f"input view {name} has no alpha channel and upstream's background removal "
                "(rembg, onnxruntime) is not a carried dependency; supply a transparent background"
            )
        views.append((name, image))
    if contract == CONTRACT_VIEW_MAPPING:
        return {name: image for name, image in views}
    if contract == CONTRACT_SINGLE_IMAGE:
        images = [image for _, image in views]
        return images[0] if len(images) == 1 else images
    raise GeometryBackendUnavailable(
        f"the pinned identity names no image contract this build knows: {contract}"
    )


def _require_selected_artifacts(discovered: Mapping[str, Path], selected: Mapping[str, str]) -> None:
    """Refuse a checkpoint that is not the one this build registered for a pin.

    The request may name the exact place each pinned artifact answers from -- that
    is what makes an external checkpoint real rather than a card that says
    installed. Upstream's loader picks by directory NAME inside one root, which is
    how a different directory of the same name could otherwise be loaded silently
    under a job that asked for another, so the directories the loader actually found
    are checked against the registered places, and a mismatch refuses before a single
    weight tensor is loaded.
    """
    by_name = {Path(directory).name: Path(directory).resolve() for directory in discovered.values()}
    for pin, place in selected.items():
        directory, _, name = str(pin).rpartition("/")
        if not directory:
            continue
        found = by_name.get(directory)
        if found is None:
            raise GeometryBackendUnavailable(
                f"artifact_mismatch: the loader found no {directory} checkpoint directory, so the registered "
                f"{place} is not where this model's weights will be read from"
            )
        wanted = Path(str(place)).resolve()
        if str(found) != str(wanted.parent if wanted.name == name else wanted):
            raise GeometryBackendUnavailable(
                f"artifact_mismatch: the loader resolved {directory} at {found} against the registered {wanted}; "
                "a directory of the same name elsewhere is not the checkpoint this build verified"
            )


# Vertex targeting (T-074). The pinned pipelines sample marching cubes at a
# fixed octree resolution and export whatever that sampling produced -- neither
# generation applies any face-count reduction on the trimesh path (verified in
# the pinned adapter sources: hy3dshape/pipelines.py and
# hy3dgen/shapegen/pipelines.py return export_to_trimesh output without
# touching FaceReducer/reduce_face). So the only honest way to answer a vertex
# target is a decimation of the sampled mesh itself. pymeshlab is already a
# pinned dependency of the hy3dshape adapter inside the runner environment,
# so this adds no new backend and no new download.
VERTEX_TARGET_MIN = 1_000
VERTEX_TARGET_MAX = 1_000_000
# Quadric edge collapse lands close to but not always exactly on the requested
# count on degenerate topology; within this fraction of the target counts as
# met, and the job always reports the counts it actually reached.
VERTEX_TARGET_TOLERANCE = 0.10


def _target_vertices(settings: Mapping[str, object]) -> int:
    """The vertex target this request carries, 0 when it asks for none.

    The protocol already refused anything that is neither 0 nor within
    [VERTEX_TARGET_MIN, VERTEX_TARGET_MAX]; a request the daemon built itself
    or an older record that names no target decimates nothing and keeps the
    sampled mesh, which is the behaviour every job had before this control.
    """
    raw = settings.get("vertex_target")
    if isinstance(raw, bool) or not isinstance(raw, int):
        return 0
    return max(0, min(raw, VERTEX_TARGET_MAX))


def _mesh_counts(mesh) -> tuple[int, int]:
    """(vertices, faces) of a trimesh mesh, read from its own arrays.

    No import of trimesh here: the caller hands over whatever the pipeline
    returned, and the numbers come from its ``vertices``/``faces`` arrays, so
    a duck-typed mesh answers too and the unit tests never need the library.
    """
    vertices = getattr(getattr(mesh, "vertices", None), "shape", None)
    faces = getattr(getattr(mesh, "faces", None), "shape", None)
    vertex_count = int(vertices[0]) if vertices is not None and len(vertices) else 0
    face_count = int(faces[0]) if faces is not None and len(faces) else 0
    return vertex_count, face_count


def _decimate_to_vertices(mesh, target_vertices: int, *, pymeshlab=None, trimesh_module=None):
    """Quadric edge collapse toward ``target_vertices``; returns the reduced mesh.

    Both libraries are injectable so the tests can prove the call shape without
    the runner environment: ``pymeshlab`` gets one
    ``meshing_decimation_quadric_edge_collapse(targetvertexnum=...)`` pass, the
    round trip goes through a temporary PLY exactly like the adapter's own
    postprocessors do, and a scene answer is joined to one mesh.
    """
    import os
    import tempfile

    if pymeshlab is None:
        import pymeshlab as pymeshlab_module

        pymeshlab = pymeshlab_module
    if trimesh_module is None:
        import trimesh as trimesh_module

    with tempfile.TemporaryDirectory(prefix="sculptr_vertex_target_") as directory:
        source = os.path.join(directory, "sampled.ply")
        reduced_path = os.path.join(directory, "reduced.ply")
        mesh.export(source)
        mesh_set = pymeshlab.MeshSet()
        mesh_set.load_new_mesh(source)
        if int(mesh_set.current_mesh().vertex_number()) <= target_vertices:
            return mesh
        mesh_set.apply_filter(
            "meshing_decimation_quadric_edge_collapse",
            targetvertexnum=int(target_vertices),
        )
        mesh_set.save_current_mesh(reduced_path)
        reduced = trimesh_module.load(reduced_path, process=False)
    if getattr(reduced, "scene", None) is not None and hasattr(reduced, "geometry"):
        reduced = trimesh_module.util.concatenate(list(reduced.geometry.values()))
    return reduced


def _apply_vertex_target(mesh, target_vertices: int, progress: Callable[[str, int, str], None]):
    """Reduce toward the vertex target when one was asked for; always report counts.

    A decimation that cannot run is reported, never hidden: the job keeps the
    sampled mesh and the export sentence carries the counts it really reached,
    so a target this environment could not honour is visible in the job record
    instead of being quietly dropped.
    """
    vertices, faces = _mesh_counts(mesh)
    if target_vertices <= 0:
        return mesh, vertices, faces
    if vertices <= target_vertices:
        progress(
            "export",
            88,
            f"Sampled mesh already meets the {target_vertices}-vertex target: "
            f"{vertices} vertices / {faces} faces",
        )
        return mesh, vertices, faces
    try:
        reduced = _decimate_to_vertices(mesh, target_vertices)
    except Exception as error:  # noqa: BLE001 - reported, never fatal
        progress(
            "export",
            88,
            f"Could not decimate toward {target_vertices} vertices ({error}); "
            f"exporting the sampled mesh at {vertices} vertices / {faces} faces",
        )
        return mesh, vertices, faces
    reduced_vertices, reduced_faces = _mesh_counts(reduced)
    tolerance = max(int(target_vertices * VERTEX_TARGET_TOLERANCE), 1)
    if abs(reduced_vertices - target_vertices) <= tolerance:
        note = "within tolerance of the target"
    else:
        note = (
            f"target {target_vertices} not reachable exactly on this topology; "
            f"nearest achieved {reduced_vertices}"
        )
    progress(
        "export",
        88,
        f"Decimated toward {target_vertices} vertices ({note}): "
        f"{reduced_vertices} vertices / {reduced_faces} faces",
    )
    return reduced, reduced_vertices, reduced_faces


def run_action(request: dict, progress: Callable[[str, int, str], None]) -> Path:
    progress("locating", 2, "Resolving the pinned geometry identity for this catalog model")
    record = _geometry_identity(request.get("model_id"))
    model_root = Path(request["model_directory"]).resolve()
    dit_dir, vae_dir = _find_checkpoints(model_root, record)
    _require_selected_artifacts({"dit": dit_dir, "vae": vae_dir}, request.get("artifact_paths") or {})
    images = _prepare_images(request.get("inputs") or {}, str(record["image_contract"]))
    params = _clamp_settings(request.get("settings") or {})
    progress(
        "loading",
        20,
        f"{record['package']} at {record['repository']}@{record['revision'][:8]}: "
        f"subfolder {Path(dit_dir).name} at {dit_dir} (VAE pin {Path(vae_dir).name} present)",
    )
    try:
        module = importlib.import_module(str(record["package"]))
        pipeline_class = getattr(module, PIPELINE_CLASS)
    except ImportError as error:
        raise GeometryBackendUnavailable(
            f"adapter_unavailable: the pinned {record['adapter']} package is not in this "
            f"environment ({error}); provision the runner with the adapter code"
        ) from error
    # smart_load_model joins [HY3DGEN_MODELS, model_path, subfolder] on both
    # revisions: an absolute model root wins the join, so the pinned weights
    # resolve through upstream's own loader -- no env var and no sys.path trick.
    # use_safetensors travels with the identity, because that is what picks the
    # weight file's extension (safetensors against ckpt) upstream then loads.
    pipeline = pipeline_class.from_pretrained(
        str(model_root),
        subfolder=Path(dit_dir).name,
        variant=PIPELINE_VARIANT,
        use_safetensors=bool(record["use_safetensors"]),
        device=params["device"],
    )
    try:
        import torch

        generator = torch.manual_seed(params["seed"]) if "seed" in params else None
    except ImportError as error:
        raise GeometryBackendUnavailable(f"torch is not importable in this environment: {error}")
    # The sampling kwargs below are the intersection of both verified __call__
    # signatures, so one call shape drives both generations. ``image`` arrives
    # already in the shape the identity's pinned processor wants -- see
    # _prepare_images and the "image_contract" claim beside each identity.
    # One progress report before the sampling loop starts. It changes no
    # inference argument and no call shape: it exists so the panel can say that
    # geometry is being sampled, instead of repeating the last model-loading
    # sentence for the whole three minutes the loop runs. The step count is the
    # engine's own budget; no per-step counter is exposed upstream (`enable_pbar`
    # is off), so the panel keeps this stage indeterminate rather than inventing
    # a percentage from wall-clock time.
    progress("sampling", 30, f"Sampling the geometry with {params['steps']} diffusion steps")
    sampled = pipeline(
        image=images,
        num_inference_steps=params["steps"],
        guidance_scale=params["guidance_scale"],
        octree_resolution=params["octree_resolution"],
        num_chunks=params["num_chunks"],
        generator=generator,
        enable_pbar=False,
        output_type="trimesh",
    )
    progress("denoise", 85, "Geometry sampled; exporting the mesh")
    if not sampled:
        raise GeometryBackendUnavailable("the pipeline returned no mesh")
    mesh = sampled[0]
    # T-074: the mesh size the job asked for is a VERTEX target. The sampled
    # mesh is decimated toward it when one was set, and the export sentence
    # always carries the vertex and face counts actually reached -- a promise
    # about topology this build cannot keep would be a lie in the job record.
    mesh, vertices, faces = _apply_vertex_target(
        mesh, _target_vertices(request.get("settings") or {}), progress
    )
    output_path = Path(request["output_directory"]) / f"{request['job_id']}.glb"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    mesh.export(str(output_path))
    if not output_path.is_file():
        raise GeometryBackendUnavailable(f"mesh.export wrote no {output_path}")
    progress(
        "export",
        95,
        f"GLB written: {output_path.name} ({vertices} vertices / {faces} faces)",
    )
    return output_path
