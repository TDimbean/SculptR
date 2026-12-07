"""SculptR's own durable configuration, kept outside every Blender project.

Three questions are constantly confused today because they live in one place --
the scene property group, which dies with the document:

* what the user has *installed and enabled* (the Models tab's answer);
* what the *last job* used (Quality, Face Count, Texture Resolution, Seed, the
  input mode, and soon the per-job stage choices);
* what a *fresh project* should start with.

The first two live here, in one versioned document under Blender's own user
configuration directory -- `bpy.utils.user_resource("CONFIG", path="sculptr")`,
which the installed build resolves beside `datafiles`, the root SculptR already
owns. Add-on preferences were the other candidate and were rejected: a Blender
preference is saved with the user's preferences, and Blender saves preferences
only when the user saves them, so persisting a setting through preferences
would mean either asking the user to save or silently rewriting their
preference file on every edit. This module writes neither the `.blend` file nor
any preference; it writes one small JSON document of its own.

Writes are atomic (the engine's own `atomic_write_json`: a temp file in the same
directory, fsync, then `os.replace`) and debounced: an edit lands within the
next poll, a redraw that changed nothing writes no bytes, and Blender quitting
flushes whatever was pending, so an edit is never lost because the timer never
ran again.
"""

import os
import time
from pathlib import Path
from typing import Any, Mapping

import bpy

from .engine.protocol import atomic_write_json, read_json

SETTINGS_SCHEMA = 1
SETTINGS_DOCUMENT_NAME = "settings.json"
# How far apart two writes of the same document may be. An edit is recorded at
# once into memory and lands on disk on the next poll that is past this window;
# nothing a user can see depends on the interval, and a redraw loop that changes
# no setting spends no bytes.
SETTINGS_WRITE_INTERVAL = 1.0
SETTINGS_MAXIMUM_BYTES = 65_536

# The declared defaults, one table, so the scene group, a persisted document and
# a fresh install cannot hold three different ideas of what an unset value is.
# The names ARE the scene property names: the same words the panel draws, the
# generate payload sends, and a later stage choice will add to.
GENERATION_DEFAULTS: dict[str, Any] = {
    "image_mode": "single",
    "image_arrangement": "grid",
    "preview_scale": 4,
    "quality": "high",
    "faces": 100_000,
    "vertex_target": 0,
    "use_texture": True,
    "texture_size": "2048",
    "seed": 0,
    "workflow_background": True,
    "workflow_shape_single": True,
    "workflow_shape_mv": False,
    "workflow_texture_paint": False,
    "workflow_enhance_detail": False,
}
# The workflow capabilities, in the order the Models tab draws them, as the names
# the engine's registry already uses (workflow.COMPONENTS).
CAPABILITY_NAMES = (
    "background",
    "shape_single",
    "shape_mv",
    "texture_paint",
    "enhance_detail",
)
CAPABILITY_PROPERTIES = {
    "background": "workflow_background",
    "shape_single": "workflow_shape_single",
    "shape_mv": "workflow_shape_mv",
    "texture_paint": "workflow_texture_paint",
    "enhance_detail": "workflow_enhance_detail",
}


def settings_root() -> str:
    """Blender's own user configuration directory for this add-on."""
    return bpy.utils.user_resource("CONFIG", path="sculptr")


def document_path() -> Path:
    """Where this add-on's durable settings document lives."""
    return Path(settings_root()) / SETTINGS_DOCUMENT_NAME


def _global(document: Mapping, capabilities: tuple[str, ...] | None) -> dict[str, Any]:
    """The global scope: what is enabled, and the defaults a fresh project starts with.

    `capabilities=None` means "read what the document already says": merging a
    document on load must not answer the capability question with an empty set.
    """
    previous = document.get("global") if isinstance(document.get("global"), Mapping) else {}
    stored = previous.get("capabilities_enabled")
    if capabilities is None:
        capabilities = tuple(name for name in stored if name in CAPABILITY_NAMES) if isinstance(stored, (list, tuple)) else ()
    defaults = previous.get("generation_defaults") if isinstance(previous.get("generation_defaults"), Mapping) else {}
    return {
        "capabilities_enabled": list(capabilities),
        "generation_defaults": dict(GENERATION_DEFAULTS, **_clean(defaults)),
    }


def _clean(values: Any) -> dict[str, Any]:
    """Keep only the declared names, and only scalars JSON can carry.

    A document from an older or newer build contributes its known scalars and
    nothing else: an unknown key is dropped rather than trusted, and a value that
    is not a bool/int/str cannot name a setting.
    """
    if not isinstance(values, Mapping):
        return {}
    kept: dict[str, Any] = {}
    for name, default in GENERATION_DEFAULTS.items():
        value = values.get(name, default)
        if isinstance(default, bool):
            if isinstance(value, bool):
                kept[name] = value
        elif isinstance(default, int):
            # A bool is an int in Python; a flag cannot name a face count.
            if isinstance(value, int) and not isinstance(value, bool):
                kept[name] = value
        else:
            if isinstance(value, str):
                kept[name] = value
    return kept


_DOCUMENT_CACHE: dict[str, Any] = {}
_LOADED = False
_FINGERPRINT: tuple[Any, ...] | None = None
_LAST_WRITE = 0.0
_PENDING: dict[str, Any] | None = None


def load() -> dict[str, Any]:
    """Read the document once per Blender session; a broken one reads as defaults."""
    global _DOCUMENT_CACHE, _LOADED
    if _LOADED:
        return _DOCUMENT_CACHE
    _LOADED = True
    try:
        raw = read_json(document_path(), maximum_bytes=SETTINGS_MAXIMUM_BYTES)
    except (FileNotFoundError, OSError, ValueError):
        # JSONDecodeError is a ValueError; a truncated or unreadable document is
        # one answer either way -- the declared defaults, and no crash.
        raw = {}
    _DOCUMENT_CACHE = _merge(raw)
    return _DOCUMENT_CACHE


def _merge(raw: Mapping) -> dict[str, Any]:
    global_scope = _global(raw, None)
    last_used = _clean(raw.get("last_used") if isinstance(raw.get("last_used"), Mapping) else {})
    # A fresh document seeds from the global defaults, then the last edit wins:
    # "I changed Quality and never generated" must still hold in the next project,
    # while the global defaults stay a separate answer a later control can set.
    return {
        "schema": SETTINGS_SCHEMA,
        "global": global_scope,
        "last_used": dict(global_scope["generation_defaults"], **last_used),
    }


def apply_persisted_settings(settings: Any = None, *, reload: bool = False) -> int:
    """Seed a document's settings from the durable document. Returns what applied."""
    global _LOADED
    if reload:
        _LOADED = False
    document = load()
    target = settings if settings is not None else getattr(getattr(bpy.context, "scene", None), "sculptr", None)
    if target is None:
        return 0
    applied = 0
    for name, value in document["last_used"].items():
        try:
            setattr(target, name, value)
        except (TypeError, AttributeError):
            # Blender's own property validation answers for the vocabulary: a name
            # this build has no property for, or a value its enum rejects, is
            # dropped here rather than guessed at by a table this module repeats.
            continue
        applied += 1
    _remember(target)
    return applied


def _remember(settings: Any) -> None:
    """Record what the scene now holds, so the next poll writes only a change."""
    global _FINGERPRINT, _PENDING
    values = fingerprint(settings)
    if values is None:
        return
    _FINGERPRINT = values
    _PENDING = None


def fingerprint(settings: Any) -> tuple[Any, ...] | None:
    """The settings as they are now, in one comparable tuple; None if unreadable."""
    if settings is None:
        return None
    values = []
    for name, default in GENERATION_DEFAULTS.items():
        value = getattr(settings, name, default)
        if isinstance(value, bool) or isinstance(value, int) or isinstance(value, str):
            values.append(value)
        else:
            return None
    return tuple(values)


def document_of(settings: Any) -> dict[str, Any]:
    """Build the durable document from the scene's current settings."""
    previous = load()
    fingerprint_values = fingerprint(settings)
    if fingerprint_values is None:
        return previous
    names = tuple(GENERATION_DEFAULTS)
    current = dict(zip(names, fingerprint_values))
    capabilities = tuple(
        name for name in CAPABILITY_NAMES if bool(current[CAPABILITY_PROPERTIES[name]])
    )
    return {
        "schema": SETTINGS_SCHEMA,
        "global": _global(previous, capabilities),
        "last_used": current,
    }


def note_settings(settings: Any, *, force: bool = False) -> bool:
    """Record the scene's settings, writing only what changed and only when due.

    Returns whether bytes were written. The check is a fingerprint, so a redraw
    that changed nothing costs nothing; the write is debounced so a poll loop
    cannot rewrite the file every half second.
    """
    global _FINGERPRINT, _LAST_WRITE, _PENDING
    values = fingerprint(settings)
    if values is None:
        return False
    if values == _FINGERPRINT:
        return False
    _FINGERPRINT = values
    _PENDING = document_of(settings)
    if not force and (time.monotonic() - _LAST_WRITE) < SETTINGS_WRITE_INTERVAL:
        return False
    return _write_pending()


def _write_pending() -> bool:
    global _PENDING, _LAST_WRITE, _DOCUMENT_CACHE
    if _PENDING is None:
        return False
    document = _PENDING
    _PENDING = None
    try:
        atomic_write_json(document_path(), document)
    except OSError:
        # The setting is still recorded in memory, and the next poll retries; a
        # configuration directory this build cannot write is never a crash and
        # never a silent loss -- the reader sees the retry in the log.
        return False
    # What was written is now what this session believes, so a later read in the
    # same session answers with the durable state rather than with the seed.
    _DOCUMENT_CACHE = document
    _LAST_WRITE = time.monotonic()
    return True


def flush() -> None:
    """Write anything pending now: Blender quitting must not lose the last edit."""
    if _PENDING is not None:
        _write_pending()


# -- Blender's own lifecycle hooks -------------------------------------------


def _exit_pre(*_args) -> None:
    """Blender is leaving: land the last recorded edit before it goes."""
    flush()


def start() -> None:
    """Own the exit hook. Seeding happens in `ownership`, which owns the document."""
    handlers = getattr(getattr(bpy, "app", None).handlers, "exit_pre", None)
    if handlers is not None and not any(entry is _exit_pre for entry in handlers):
        handlers.append(_exit_pre)


def stop() -> None:
    handlers = getattr(getattr(bpy, "app", None).handlers, "exit_pre", None)
    if handlers is None:
        return
    for entry in [candidate for candidate in list(handlers) if candidate is _exit_pre]:
        handlers.remove(entry)
