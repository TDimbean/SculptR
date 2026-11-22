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


def _prepare_images(inputs: Mapping[str, object]) -> list:
    """PIL images in the shape the verified upstream examples hand over.

    Every named view is resolved on disk BEFORE Pillow is imported: a missing
    view must be a refusal the user can act on even in an environment where
    Pillow is not importable yet, and importing it first would turn a plain
    input mistake into an adapter failure.

    An RGB input without alpha is refused, not auto-cleaned: upstream's
    auto-fix is its own rembg module (2.0 ``hy3dgen.rembg.py``, 2.1
    ``hy3dshape/rembg.py``), which needs onnxruntime -- a dependency neither
    geometry worker carries. The user supplies a transparent RGBA, or a later
    increment pins rembg explicitly. Upstream opens without a with-statement
    (examples/shape_gen.py: ``Image.open(path).convert("RGBA")``) and leaves
    the handle to the refcount; a worker can be long-lived, so the handle is
    closed here instead.

    Both implementations take one image, or a list of views, so the same
    preprocessing feeds both.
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

    images = []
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
        images.append(image)
    return images


def run_action(request: dict, progress: Callable[[str, int, str], None]) -> Path:
    progress("locating", 2, "Resolving the pinned geometry identity for this catalog model")
    record = _geometry_identity(request.get("model_id"))
    model_root = Path(request["model_directory"]).resolve()
    dit_dir, vae_dir = _find_checkpoints(model_root, record)
    images = _prepare_images(request.get("inputs") or {})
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
    # signatures, so one call shape drives both generations.
    sampled = pipeline(
        image=images[0] if len(images) == 1 else images,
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
    output_path = Path(request["output_directory"]) / f"{request['job_id']}.glb"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    mesh.export(str(output_path))
    if not output_path.is_file():
        raise GeometryBackendUnavailable(f"mesh.export wrote no {output_path}")
    progress("export", 95, f"GLB written: {output_path.name}")
    return output_path
