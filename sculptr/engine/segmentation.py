"""Automatic background removal for one or more generation input views.

The user supplies either ONE image (the front view) or MULTIPLE views
(front / left / right / back). SculptR must prepare whichever views are present
before handing them to the selected Hunyuan/Hi3D geometry worker, without making
the user open an external editor. This module is the ORCHESTRATION half only; the
pure foreground/matte inference lives in the segmenter worker (engine/segmenter_runner.py),
so the pinned nobg/PyTorch dependencies never reach Blender's Python or clash
with the geometry environment.

The decision table the user asked for, one row per view:

    RGB / no alpha channel            -> remove the background
    RGBA but every pixel opaque       -> remove (an alpha CHANNEL is not a matte)
    RGBA with a meaningful matte      -> preserve transparency, bypass by default
    already transparent + reprocess   -> only when an explicit override is set
    multiple views                    -> each judged INDEPENDENTLY, identity kept
    empty / corrupt / unsupported     -> fail HERE, before the backend runs
    empty / near-total mask           -> refuse, never pass a useless cut-out

Two facts the table must not blur: a view is keyed by its NAME and order, so a
processed view never drifts into the wrong slot; and "has an alpha channel" and
"has meaningful alpha CONTENT" are different questions, asked separately.

Nothing here mutates, crops, resizes or re-centres an original: multiview 3D
reconstruction depends on consistent projections. Output dimensions equal input
dimensions, the alpha matte is resized back to the original size, and the
original bytes on disk are never touched — a processed view is a NEW file in the
job-owned workspace.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Mapping

SEGMENT_VIEW_NAMES = ("front", "left", "right", "back")

# A pixel below this alpha counts as background. Documented so the reader can
# change the policy without guessing where the number lives.
ALPHA_TRANSPARENT_THRESHOLD = 128
# A channel whose transparent fraction is at or below this reads as "fully opaque":
# an alpha CHANNEL with no meaningful CONTENT is not a matte.
ALPHA_OPAQUE_MAX_FRACTION = 1e-4
# A mask that keeps (or removes) essentially everything is a segmentation failure:
# passing it would hand the geometry worker an empty subject or the whole frame.
MASK_MIN_KEEP_FRACTION = 0.01
MASK_MAX_KEEP_FRACTION = 0.99


class SegmentInputError(Exception):
    """One input view is empty, corrupt or unsupported — refuse at preprocessing."""
    code = "segment_input_invalid"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class SegmenterUnavailable(Exception):
    """The segmenter weights are not installed yet — a one-time download action.

    Not a Python mystery: the reader gets the exact thing to press. This is
    raised BEFORE any costly inference, never mid-run.
    """
    code = "segmenter_not_installed"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class SegmentResultUnusable(Exception):
    """The produced mask is empty or near-total — refuse, never pass it on."""
    code = "segment_mask_unusable"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _alpha_stats(image) -> dict:
    """Channel presence and transparent-pixel fraction, kept apart.

    Returns {"has_channel": bool, "transparent_fraction": float}. Never claims a
    matte from a channel alone.
    """
    has_channel = "A" in image.getbands() or "M" in image.getbands()
    if not has_channel:
        return {"has_channel": False, "transparent_fraction": 0.0}
    band = "A" if "A" in image.getbands() else "M"
    # Pillow's single-band accessor: it hands back a one-band image whose extrema
    # and histogram are the alpha values, with no full-RGB copy in memory.
    alphas = image.getchannel(band)
    extrema = alphas.getextrema()
    if extrema is None:
        return {"has_channel": True, "transparent_fraction": 0.0}
    low, high = extrema
    if low >= ALPHA_TRANSPARENT_THRESHOLD:
        # Every pixel opaque without opening a single alpha value.
        return {"has_channel": True, "transparent_fraction": 0.0}
    if high < ALPHA_TRANSPARENT_THRESHOLD:
        # Every pixel already background: nothing to detect, treat as meaningful.
        return {"has_channel": True, "transparent_fraction": 1.0}
    # Mixed alpha: count the transparent pixels exactly once.
    histogram = alphas.histogram()
    total = image.width * image.height
    transparent = sum(histogram[:ALPHA_TRANSPARENT_THRESHOLD])
    return {
        "has_channel": True,
        "transparent_fraction": (transparent / total) if total else 0.0,
    }


def _classify(stats: dict) -> str:
    """missing / opaque -> remove; meaningful -> bypass."""
    if not stats["has_channel"]:
        return "missing"
    if stats["transparent_fraction"] <= ALPHA_OPAQUE_MAX_FRACTION:
        return "opaque"
    return "meaningful"


def _validate_mask(image, view: str) -> None:
    """Refuse an empty or near-total cut-out before it is written or passed on."""
    stats = _alpha_stats(image)
    keep_fraction = 1.0 - stats["transparent_fraction"]
    if keep_fraction < MASK_MIN_KEEP_FRACTION:
        raise SegmentResultUnusable(
            f"background removal found essentially nothing to keep in the {view} view; "
            "refusing to pass an empty cut-out to generation"
        )
    if keep_fraction > MASK_MAX_KEEP_FRACTION:
        raise SegmentResultUnusable(
            f"background removal kept essentially the whole {view} frame; refusing to "
            "pass an unsegmented image to generation"
        )


def _write_png_atomic(image, destination: Path) -> None:
    """Write an RGBA PNG via a temp file then os.replace, so a partial is never read."""
    temp = destination.with_name(destination.name + ".part")
    image.save(temp, format="PNG")
    try:
        os.replace(temp, destination)
    except OSError:
        temp.unlink(missing_ok=True)
        raise


def prepare_views(
    inputs: Mapping[str, object],
    workspace: Path,
    *,
    segmenter=None,
    auto_remove: bool = True,
    force_reprocess: bool = False,
    progress=None,
) -> dict:
    """Prepare whichever views are present; return processed paths + metadata.

    `segmenter(path) -> PIL RGBA image` is the injected pure-inference adapter
    (the segmenter worker's output). With no adapter and a view that needs work,
    a SegmenterUnavailable carrying the one-time download action is raised —
    BEFORE any inference. Originals are only ever READ. `progress(name, index,
    total)` is called once per view so the panel can name the phase without the
    adapter owning any UI.

    Returns {"inputs": {name: processed_path, ...}, "views": {name: {...}}}; the
    processed "inputs" map keeps the original view NAMES and ORDER so the backend
    request is rebuilt with the exact same slots.
    """
    if not isinstance(inputs, Mapping):
        raise SegmentInputError("the generate command carried no input image mapping")

    processed: dict[str, str] = {}
    views: dict[str, dict] = {}

    present = [name for name in SEGMENT_VIEW_NAMES if inputs.get(name)]
    total = len(present)

    for index, name in enumerate(present, start=1):
        raw = inputs.get(name)
        path = Path(str(raw))
        if not path.is_file():
            raise SegmentInputError(f"input view {name} is not a file on disk: {path}")

        from PIL import Image  # opened per view, closed; not held

        try:
            opened = Image.open(path)
        except (OSError, EOFError) as error:
            raise SegmentInputError(
                f"input view {name} cannot be decoded: {error}"
            ) from error
        try:
            opened.load()
            if "A" in opened.getbands() or "M" in opened.getbands():
                stats = _alpha_stats(opened.convert("RGBA"))
            else:
                stats = _alpha_stats(opened)
            category = _classify(stats)
            size = opened.size
        finally:
            opened.close()

        if progress is not None:
            progress(name, index, total)

        bypass = category == "meaningful" and not force_reprocess
        if bypass:
            processed[name] = str(path)
            views[name] = {
                "source": str(path),
                "processed": str(path),
                "alpha": category,
                "removed": False,
                "size": list(size),
                "input_bytes": path.stat().st_size,
            }
            continue

        if not auto_remove:
            raise SegmentInputError(
                f"input view {name} has no usable background to keep and auto-removal "
                "is off; supply a transparent background or turn auto-removal on"
            )
        if segmenter is None:
            raise SegmenterUnavailable(
                f"the {name} view needs its background removed and the FeyNobg checkpoint "
                "(~1 GB) is not in this model store yet; provision it once with the runner, "
                "after which generation stays fully offline"
            )

        result = segmenter(str(path))
        _validate_mask(result, name)
        out = workspace / f"{name}.png"
        _write_png_atomic(result, out)
        processed[name] = str(out)
        views[name] = {
            "source": str(path),
            "processed": str(out),
            "alpha": category,
            "removed": True,
            "size": list(size),
            "input_bytes": path.stat().st_size,
        }

    if not processed:
        raise SegmentInputError("the generate command carried no input image")
    return {"inputs": processed, "views": views}
