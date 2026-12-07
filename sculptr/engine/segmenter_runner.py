"""Isolated background-removal worker: the segmenter's own process and GPU.

Run by EngineDaemon._preprocess_views inside a provisioned runner environment,
NOT in Blender's Python. It is SCRIPT-based and sits beside the geometry backend,
so `segmentation` imports as a sibling. It loads the pinned segmenter checkpoint
lazily — only once a view actually needs work — removes the background from each
view that needs it, and EXITS so the torch/nobg allocations are reclaimed before
the geometry worker starts (the two models never sit on the card together).

It is the pure-inference adapter only: an input path becomes an RGBA cut-out at
the ORIGINAL resolution. The orchestration — which views need work, an alpha
CHANNEL versus a matte, mask sanity, atomic writes, the job-owned workspace —
lives in engine/segmentation.py so the two halves stay separable and testable.

Progress and outcome travel to the daemon through the state file, the same shape
inference_runner writes. The processed view paths are echoed back in ``inputs`` so
the daemon can rebuild the backend request with the exact same view slots.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import importlib

from segmentation import (  # sibling script import (the script dir is on sys.path)
    SegmentInputError,
    SegmentResultUnusable,
    SegmenterUnavailable,
    prepare_views,
)

# The catalog identity whose pinned payload this worker loads; the daemon passes
# the same identity, so the checkpoint it provisions and the checkpoint this
# worker reads are one thing, never two names for one payload.
CHECKPOINT_MODEL_ID = "feynobg"


class _Worker:
    def __init__(self, state_path: Path):
        self.state_path = state_path

    def _atomic(self, value: dict) -> None:
        temporary = self.state_path.with_name(f".{self.state_path.name}.{os.getpid()}.tmp")
        with temporary.open("w", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream, separators=(",", ":"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, self.state_path)

    def write(self, status: str, phase: str, message: str, percent: int, **extra) -> None:
        self._atomic(
            {
                "schema": 1,
                "status": status,
                "phase": phase,
                "percent": max(0, min(100, int(percent))),
                "message": message,
                "updated_at": time.time(),
                **extra,
            }
        )


def _lazy_segmenter(models_root: Path, checkpoint: Path):
    """``path -> RGBA cut-out``, loading the pinned checkpoint on the FIRST call only.

    The checkpoint is the persistent reusable payload the download manager installs
    at ``<models_root>/feynobg`` (``config.json`` + ``model.safetensors`` +
    ``preprocessor_config.json`` at the pinned revision). It is loaded from that
    DIRECTORY, never from a repository id: an id would resolve through the Hub
    client and pull bytes down at generation time, which is exactly what this
    worker must never do. Absent the payload this raises SegmenterUnavailable
    before any inference, and the daemon provisions it and retries.

    ``BiRefNet.process`` is the published one-call pipeline (preprocess -> forward
    -> alpha matting -> composite) and returns a PIL RGBA image at the size of the
    image it was handed, so the cut-out keeps the source dimensions; ``batch_size=1``
    keeps the peak memory of one BiRefNet pass flat regardless of the view count.
    """
    holder: dict[str, object] = {}

    def _process(path: str):
        if "process" not in holder:
            if not checkpoint.is_dir():
                raise SegmenterUnavailable(
                    f"the FeyNobg background checkpoint (~1 GB) is not installed at "
                    f"{checkpoint}; it is provisioned once and reused by every later job"
                )
            try:
                from nobg import BiRefNet

                model = BiRefNet.from_pretrained(str(checkpoint))
            except Exception as error:
                raise SegmenterUnavailable(
                    f"the installed FeyNobg checkpoint could not be loaded for this "
                    f"runner ({type(error).__name__}: {error}); press Repair on the "
                    f"background-removal component before generating again"
                ) from error
            model.eval()
            import torch

            if torch.cuda.is_available():
                model.to(torch.device("cuda"))
            holder["model"] = model
            holder["process"] = model.process
        # One loaded model per job whatever the view count; each call returns the
        # RGBA cut-out for that one view.
        return holder["process"](path, return_type="cutout", batch_size=1)

    return _process


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--request", required=True)
    parser.add_argument("--state", required=True)
    parser.add_argument("--environment", required=True)
    args = parser.parse_args()

    state = _Worker(Path(args.state))
    request = json.loads(Path(args.request).read_text(encoding="utf-8"))
    workspace = Path(str(request.get("workspace") or ""))
    # The workspace is this worker's own output directory: the daemon creates it
    # today, but a worker that refuses to create its own output dies with a bare
    # traceback after the model is loaded and the inference is done, which is the
    # most expensive moment to lose the result. Creating it here is idempotent.
    try:
        workspace.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        state.write(
            "failed",
            "preprocess",
            f"the job workspace {workspace} could not be created ({error})",
            0,
            error_code="workspace_unwritable",
        )
        return 1
    inputs = request.get("inputs") or {}
    auto_remove = bool(request.get("auto_remove_background", True))

    models_root = Path(str(request.get("model_directory") or ""))
    # The payload directory the catalog pins (models/<model_id> with the
    # repository's target_prefix); the request may name it explicitly, and the
    # catalog identity is the default so the two sides cannot drift apart.
    checkpoint = Path(str(request.get("segment_checkpoint") or "")) or (models_root / CHECKPOINT_MODEL_ID)
    segmenter = _lazy_segmenter(models_root, checkpoint)

    # The views whose work is finished, in the order this worker ran them: the
    # sidebar attributes `Prepared` to a named view from this list alone.
    finished: list[str] = []
    previous: list[str] = []

    def _progress(name, index, total):
        # The counters travel beside the sentence: the panel's bar reads these,
        # so "Removing background · 2/4 images" is the worker's own count and not
        # a redraw-timed guess. `index` is the view being worked on, so the
        # number of views already finished is one less.
        if previous:
            finished.append(previous[0])
        previous[:] = [name]
        state.write(
            "running",
            "preprocess",
            f"Preparing image {index} of {total} · Removing background",
            int(100 * (index - 1) / total),
            images_completed=index - 1,
            images_total=total,
            views_done=list(finished),
        )

    started = time.time()
    try:
        prepared = prepare_views(
            inputs,
            workspace,
            segmenter=segmenter,
            auto_remove=auto_remove,
            progress=_progress,
        )
    except (SegmentInputError, SegmentResultUnusable, SegmenterUnavailable) as error:
        state.write(
            "failed",
            "preprocess",
            str(getattr(error, "message", error)),
            0,
            error_code=getattr(error, "code", "preprocessing_failed"),
        )
        return 1
    except Exception as error:  # noqa: BLE001 - the last line of reporting
        # An uncaught failure must still answer through the state file: leaving
        # the last "running" write on disk makes the daemon quote a progress
        # sentence as the cause of a crash (measured: a missing workspace turned
        # an OSError into "Preparing image 1 of 1" as the job's failure message).
        # The exception's own words are the real cause, so they travel verbatim.
        state.write(
            "failed",
            "preprocess",
            f"the background-removal worker crashed ({type(error).__name__}: {error})",
            0,
            error_code="segmenter_worker_crash",
        )
        return 1

    removed = sum(1 for meta in prepared["views"].values() if meta.get("removed"))
    preserved = sum(1 for meta in prepared["views"].values() if not meta.get("removed"))
    measured: dict[str, object] = {}
    if removed:
        # What the GPU actually held for this job, and how long the passes took:
        # the worker is the process that ran them, so its own peak counter is the
        # number for the real inference, and the geometry worker that follows
        # starts from a card this process already released.
        try:
            import torch

            measured["device"] = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu"
            measured["peak_memory_bytes"] = (
                torch.cuda.max_memory_allocated() if torch.cuda.is_available() else 0
            )
        except Exception:
            # A missing counter must not fail a generation that already has its cut-outs.
            pass
        measured["inference_seconds"] = round(time.time() - started, 1)
    if removed == 0:
        # Nothing needed work: originals stay untouched, the daemon keeps its map.
        state.write(
            "completed",
            "preprocess",
            f"Every view already had a usable matte ({preserved} views); originals untouched",
            100,
            inputs=None,
            removed=0,
            preserved=preserved,
            images_total=len(prepared["views"]),
            images_completed=len(prepared["views"]),
            views_done=list(prepared["views"]),
        )
        return 0
    state.write(
        "completed",
        "preprocess",
        f"Backgrounds prepared: {removed} removed, {preserved} preserved",
        100,
        inputs=prepared["inputs"],
        removed=removed,
        preserved=preserved,
        images_total=len(prepared["views"]),
        # Every view this pass covered is finished here, so the worker's own
        # per-image counter closes at the same number its sentence reports: a
        # row that reads `Prepared` beside `0/1 images` is two claims about one
        # stage disagreeing, which is what this counter exists to prevent.
        images_completed=len(prepared["views"]),
        views_done=list(prepared["views"]),
        **measured,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
