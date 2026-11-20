"""Standalone Hunyuan3D 2.0 geometry backend.

The worker launcher (``sculptr/engine/inference_runner.py``) looks this module
up by name through the worker script's own directory, so what it can reach is
exactly this file plus the provisioned environment's pinned wheels -- never
Blender, and never a ComfyUI install.

Geometry runs on the adapter the manifest pins (``runtime_manifest.ADAPTERS``:
"hunyuan3d-2" -> Tencent-Hunyuan/Hunyuan3D-2 @ f8db6309..., and the
"hunyuan3d-2.1" line for the v2-1 checkpoints). The pipeline module is looked
up by name at call time, so a missing adapter code tree is a plain refusal
("adapter_unavailable") and never a silent partial generation.

ComfyUI's native Hunyuan3D 2.0 path is a REFERENCE ONLY: the table below
records that ComfyUI's own nodes load the same checkpoints this repo's
catalog pins -- it is never imported, because importing a comfy module
would pull whatever torch the host carries instead of the pinned cu124
wheel. Do not "wire" ComfyUI in; keep this identity note and the pinned
upstream path.

Checkpoint pairing mirrors the catalog pins:
  hunyuan      -> hunyuan3d-dit-v2-1  + hunyuan3d-vae-v2-1
  hunyuan_mv   -> hunyuan3d-dit-v2-mv + hunyuan3d-vae-v2-0
Hub installs each file under the model root at its include path verbatim
(``hub._RemoteFile.local_path`` mirrors the manifest), so the pair
directories are found by name, not by a hand-made layout guess.
"""

from __future__ import annotations

import importlib
from pathlib import Path

from typing import Callable, Mapping

UPSTREAM_PACKAGE = "hunyuan3d_dit"
PIPELINE_CLASS = "Hunyuan3DDiTFlowMatchingPipeline"

COMFYUI_NATIVE_REFERENCE = {
    "docs": "https://docs.comfy.org/tutorials/3d/hunyuan3D-2",
    "repackaged": "Comfy-Org/hunyuan3D_2.0_repackaged",
    "checkpoints": ("hunyuan3d-dit-v2-mv", "hunyuan3d-vae-v2-0"),
}

DIT_TO_VAE = {
    "hunyuan3d-dit-v2-1": "hunyuan3d-vae-v2-1",
    "hunyuan3d-dit-v2-mv": "hunyuan3d-vae-v2-0",
}

REQUIRED_CHECKPOINT_FILE = "config.yaml"

# Bounded so a hand-written command can never ask for an unbounded octree.
SETTINGS_BOUNDS = {
    "steps": (1, 100, 30),
    "guidance_scale": (0.1, 20.0, 5.0),
    "octree_resolution": (24, 512, 256),
    "seed": (0, 2**31 - 1, 0),
}
SETTINGS_FLAGS = ("low_vram_grad",)

VIEW_NAMES = ("front", "left", "right", "back")


class GeometryBackendUnavailable(RuntimeError):
    """A precondition for a real generation is missing; nothing was loaded."""


def _walk_too_deep() -> int:
    return 3


def _find_checkpoints(model_directory: Path) -> tuple[str, tuple[Path, Path]]:
    """Locate a complete (DiT, VAE) checkpoint pair under the model root.

    Walks at most ``_walk_too_deep()`` levels; a pair is complete only when
    both directories carry their ``config.yaml`` on disk. A DiT whose pinned
    VAE partner is absent is refused by name -- running the DiT against a
    mismatched VAE is exactly the silent-corruption case the catalog's
    "matching VAE" wording warns about.
    """
    found: dict[str, Path] = {}
    root = Path(model_directory).resolve()
    for depth_hit in _scan_names(root, set(DIT_TO_VAE) | set(DIT_TO_VAE.values())):
        found[depth_hit[0]] = depth_hit[1]
    for dit_name, dit_dir in sorted(found.items()):
        if dit_name not in DIT_TO_VAE:
            continue
        vae_name = DIT_TO_VAE[dit_name]
        vae_dir = found.get(vae_name)
        if (
            vae_dir is not None
            and (dit_dir / REQUIRED_CHECKPOINT_FILE).is_file()
            and (vae_dir / REQUIRED_CHECKPOINT_FILE).is_file()
        ):
            return dit_name, (dit_dir, vae_dir)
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


def _clamp_settings(settings: Mapping[str, object]) -> dict[str, float | bool]:
    """Keep the knobs a worker may set inside the manifest's bounds.

    Unknown keys are dropped, not forwarded: the upstream pipeline's keyword
    set is its own, and letting arbitrary keys through turns a settings
    rename into a TypeError buried inside a long-running denoise.
    """
    params: dict[str, float | bool] = {}
    for name, (low, high, default) in SETTINGS_BOUNDS.items():
        raw = settings.get(name, default)
        try:
            value = type(default)(raw)
        except (TypeError, ValueError):
            continue
        params[name] = min(max(value, low), high)
    for name in SETTINGS_FLAGS:
        params[name] = bool(settings.get(name, False))
    return params


def _collect_views(inputs: Mapping[str, object]) -> list[Path]:
    views = []
    for name in VIEW_NAMES:
        raw = inputs.get(name)
        if not raw:
            continue
        path = Path(str(raw))
        if not path.is_file():
            raise GeometryBackendUnavailable(
                f"input view {name} is not a file on disk: {path}"
            )
        views.append(path)
    if not views:
        raise GeometryBackendUnavailable("the generate command carried no input image")
    return views


def run_action(request: dict, progress: Callable[[str, int, str], None]) -> Path:
    """Generate geometry for one ``generate``/``repaint_texture`` request.

    Returns the GLB path inside the request's output directory; the launcher
    verifies the file, its suffix, and that it did not escape the directory
    before marking the job complete.
    """
    progress("locating", 2, "Resolving pinned Hunyuan geometry checkpoints")
    dit_name, (dit_dir, vae_dir) = _find_checkpoints(Path(request["model_directory"]))
    views = _collect_views(request.get("inputs") or {})
    params = _clamp_settings(request.get("settings") or {})
    progress(
        "loading",
        20,
        f"Adapter {UPSTREAM_PACKAGE}: weights {dit_name} at {dit_dir}, pinned VAE at {vae_dir}",
    )
    try:
        module = importlib.import_module(UPSTREAM_PACKAGE)
        pipeline_class = getattr(module, PIPELINE_CLASS)
    except ImportError as error:
        raise GeometryBackendUnavailable(
            f"adapter_unavailable: the pinned Hunyuan3D adapter package is not in this "
            f"environment ({error}); provision the runner with the adapter code"
        ) from error
    pipeline = pipeline_class.from_pretrained(str(dit_dir), vae=str(vae_dir))
    image = views[0] if len(views) == 1 else views
    mesh = pipeline(image=image, num_images_per_prompt=1, **params)[0]
    progress("denoise", 85, "Geometry sampled; exporting the mesh")
    output_name = f"{request['job_id']}.glb"
    output_path = Path(request["output_directory"]) / output_name
    output_path.parent.mkdir(parents=True, exist_ok=True)
    pipeline.export_mesh(mesh, str(output_path))
    if not output_path.is_file():
        raise GeometryBackendUnavailable(f"{UPSTREAM_PACKAGE}.export_mesh wrote no {output_path}")
    return output_path
