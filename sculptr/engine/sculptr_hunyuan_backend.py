"""Standalone Hunyuan3D 2.0 geometry backend -- real inference path.

The worker launcher (``sculptr/engine/inference_runner.py``) resolves this
module through the worker script's own directory, so the module may import
stdlib, and at call time the provisioned environment's pinned packages
only. The adapter used here is the pinned upstream Hunyuan3D-2 package
``hy3dgen`` (runtime_manifest.ADAPTERS "hunyuan3d-2"); the call shapes
below were verified against upstream source on 2026-11-20:

* ``hy3dgen/shapegen/pipelines.py``: ``Hunyuan3DDiTFlowMatchingPipeline``
  with ``from_pretrained(model_path, device=, dtype=, use_safetensors=,
  variant=, subfolder=)`` -- NO ``vae=`` kwarg and NO ``export_mesh``;
  sampling returns trimesh meshes, export is ``mesh.export(path)``.
* ``hy3dgen/shapegen/utils.py``: ``smart_load_model`` joins
  ``[HY3DGEN_MODELS base, model_path, subfolder]`` and reads
  ``config.yaml`` + ``model.<variant>.safetensors``. An ABSOLUTE
  ``model_path`` wins that join (os.path.join drops the base), so the
  backend passes the model root and the pinned checkpoint directory name.
* ``examples/shape_gen.py``: image -> PIL RGBA -> pipeline call with
  num_inference_steps/octree_resolution/num_chunks/generator ->
  ``mesh.export('demo.glb')``.

Checkpoint compatibility (verified from the pins in sculptr/catalog.py):
the catalog downloads exactly the layout smart_load_model reads --
``<model root>/hunyuan3d-dit-v2-mv/config.yaml`` +
``model.fp16.safetensors`` (same for v2-1). The VAE directory pin
(``hunyuan3d-vae-v2-0/1``) matches the ComfyUI-native repackaging
identity; default loading embeds the VAE from the DiT file's ``vae.``
prefixed keys -- whether every pinned DiT file really carries them is an
objective-5 question, and a missing ``vae`` section fails upstream the
same way it fails here (honest, no fallback).

ComfyUI's native Hunyuan3D 2.0 support is a REFERENCE ONLY: Comfy-Org/
Hunyuan-3D-2.0 repackages the SAME checkpoints the catalog pins
(hunyuan3d-dit-v2-mv / v2-mv-turbo / v2 as single .safetensors files).
No comfy module may ever be imported -- that would carry an unpinned
torch. Do not "wire" ComfyUI in; keep this identity note.

Dependencies the geometry needs beyond torch (verified from upstream's
import graph on 2026-11-20, not from a requirements file): shapegen/__init__.py
imports pipelines (pyyaml, tqdm, diffusers), postprocessors (pymeshlab at module
top) and preprocessors eagerly, the model registries reach models/conditioner.py
which imports transformers (CLIP/DINOv2 image encoders) and torchvision at module
top, and the weights load through diffusers' safetensors reader. So numpy,
trimesh, pymeshlab, pyyaml, safetensors, diffusers, tqdm, Pillow and
transformers all belong in the provisioned environment as pins -- runtime_manifest
PROFILES["hunyuan"]["pypi_pins"] carries them -- never a sys.path insert.
"""

from __future__ import annotations

import importlib
from pathlib import Path

from typing import Callable, Mapping

UPSTREAM_PACKAGE = "hy3dgen.shapegen"
PIPELINE_CLASS = "Hunyuan3DDiTFlowMatchingPipeline"
PIPELINE_VARIANT = "fp16"

COMFYUI_NATIVE_REFERENCE = {
    "docs": "https://docs.comfy.org/tutorials/3d/hunyuan3D-2",
    "hf": "https://huggingface.co/Comfy-Org/Hunyuan-3D-2.0",
    "checkpoints": (
        "hunyuan3d-dit-v2-mv",
        "hunyuan3d-dit-v2-mv-turbo",
        "hunyuan3d-dit-v2",
    ),
}

# Catalog pairing invariant: each DiT pin names its matching VAE pin.
DIT_TO_VAE = {
    "hunyuan3d-dit-v2-1": "hunyuan3d-vae-v2-1",
    "hunyuan3d-dit-v2-mv": "hunyuan3d-vae-v2-0",
}
REQUIRED_CHECKPOINT_FILE = "config.yaml"
CKPT_EXTENSION = "model.fp16.safetensors"

# Upstream defaults (verified): 50 steps, guidance 5.0, octree 384, 8000
# chunks; bounds protect a worker from unbounded octrees.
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


def _require_checkpoint_files(directory: Path, name: str) -> None:
    """Name EVERY missing member, so a half-installed pin says what to fix.

    smart_load_model (hy3dgen/shapegen/utils.py, fetched 2026-11-20) builds
    ``ckpt_name = f'model{variant}.{extension}'`` next to ``config.yaml`` and
    reaches both in one pass; blaming only the first absent member would point
    at config.yaml when the weights are the file that never landed.
    """
    missing = [
        required
        for required in (REQUIRED_CHECKPOINT_FILE, CKPT_EXTENSION)
        if not (directory / required).is_file()
    ]
    if not missing:
        return
    raise GeometryBackendUnavailable(
        f"pinned checkpoint {name} is incomplete on disk: "
        + "; ".join(f"{directory / required} missing" for required in missing)
    )


def _find_checkpoints(model_directory: Path) -> tuple[str, Path, Path]:
    """Locate a complete (DiT, VAE) pin pair under the model root.

    smart_load_model reads config.yaml + model.fp16.safetensors; requiring
    both here turns a half-installed transfer into an instant refusal
    instead of an upstream FileNotFoundError mid-load. A DiT whose pinned
    VAE partner is absent stays refused -- running DiT against a
    mismatched VAE silently corrupts the mesh (catalog's "matching VAE"
    role wording is the invariant).
    """
    found: dict[str, Path] = {}
    root = Path(model_directory).resolve()
    for name, directory in _scan_names(root, set(DIT_TO_VAE) | set(DIT_TO_VAE.values())):
        found[name] = directory
    for dit_name, dit_dir in sorted(found.items()):
        vae_name = DIT_TO_VAE.get(dit_name)
        vae_dir = found.get(vae_name) if vae_name else None
        if vae_dir is None:
            continue
        _require_checkpoint_files(dit_dir, dit_name)
        _require_checkpoint_files(vae_dir, vae_name)
        return dit_name, dit_dir, vae_dir
    present = sorted(found)
    raise GeometryBackendUnavailable(
        "Hunyuan geometry checkpoints are not installed as a pinned pair under the models root "
        f"(seen: {', '.join(present) if present else 'nothing'}). "
        "Download the Hunyuan model first."
    )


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
    """PIL images in the shape the verified upstream example hands over.

    Every named view is resolved on disk BEFORE Pillow is imported: a missing
    view must be a refusal the user can act on even in an environment where
    Pillow is not importable yet, and importing it first would turn a plain
    input mistake into an adapter failure.

    An RGB input without alpha is refused, not auto-cleaned: upstream's
    auto-fix is ``hy3dgen.rembg`` (onnxruntime, a dependency this backend
    deliberately does not carry). The user supplies a transparent RGBA,
    or a later increment pins rembg explicitly. Upstream opens without a
    with-statement (examples/shape_gen.py: ``Image.open(path).convert("RGBA")``)
    and leaves the handle to the refcount; a worker can be long-lived, so the
    handle is closed here instead.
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
                f"input view {name} has no alpha channel and hy3dgen.rembg is not a "
                "carried dependency; supply a transparent background"
            )
        images.append(image)
    return images


def run_action(request: dict, progress: Callable[[str, int, str], None]) -> Path:
    progress("locating", 2, "Resolving pinned Hunyuan geometry checkpoints")
    dit_name, dit_dir, vae_dir = _find_checkpoints(Path(request["model_directory"]))
    images = _prepare_images(request.get("inputs") or {})
    params = _clamp_settings(request.get("settings") or {})
    progress(
        "loading",
        20,
        f"hy3dgen pipeline: subfolder {dit_name} at {dit_dir} (VAE pin {vae_dir} present)",
    )
    try:
        module = importlib.import_module(UPSTREAM_PACKAGE)
        pipeline_class = getattr(module, PIPELINE_CLASS)
    except ImportError as error:
        raise GeometryBackendUnavailable(
            f"adapter_unavailable: the pinned Hunyuan3D-2 package is not in this "
            f"environment ({error}); provision the runner with the adapter code"
        ) from error
    # smart_load_model joins [HY3DGEN_MODELS, model_path, subfolder]: an
    # absolute model root wins the join, so no env var and no sys.path
    # trick is needed -- the pinned weights resolve through upstream's own
    # loader.
    pipeline = pipeline_class.from_pretrained(
        str(Path(request["model_directory"]).resolve()),
        subfolder=dit_name,
        variant=PIPELINE_VARIANT,
        use_safetensors=True,
        device=params["device"],
    )
    try:
        import torch

        generator = torch.manual_seed(params["seed"]) if "seed" in params else None
    except ImportError as error:
        raise GeometryBackendUnavailable(f"torch is not importable in this environment: {error}")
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
