"""Project ownership: which Blender document a generation belongs to.

A generated result has exactly one scene it may enter, and "the newest completed
generation in the store" is not that scene. Everything this module states exists
to keep one rule true: an import may execute automatically only while the
destination it was recorded for is still the document the user is looking at.

* The identity is never a file path alone. An unsaved document has no path, Save
  As moves one, and two windows or two Blender processes hold two documents that
  share a path. So the identity is the document token this module mints, plus
  what Blender itself states: `scene.session_uid` (Blender's own per-session
  document id) and the process id.
* Project load is observed, not guessed. Blender's own file-load lifecycle
  handlers -- `bpy.app.handlers.load_pre`/`load_post` around a project open, and
  `save_pre`/`save_post` around a save -- are registered once with the add-on
  (`bl_librarypanel_type` belongs to the image drop handler, not to the document;
  these collections are the document's lifecycle). `load_pre` is where the
  previous document's scene state dies, `load_post` is where the new document's
  token is born.
* Clearing is not cancelling. Opening another project invalidates the scene
  pointers that named THIS document's job -- and nothing else. The engine's
  inference job keeps running; it belongs to the store, not to a window.
* Nothing here touches scene data from another thread. Handlers and the import
  timer both run on Blender's main thread, which is the only place a scene edit
  is legal (see `sculptr/__init__.py::_auto_import`).
"""

import os
import uuid
from typing import Any, Mapping

import bpy

from .persistence import apply_persisted_settings
from .properties import SCENE_OWNED_PROPERTIES

# Why the document changed last, for the reader's sentence in the panel.
REASON_STARTUP = "startup"
REASON_LOAD = "project-load"
REASON_APPEND = "blend-append"
REASON_SAVE = "save"

_STATE: dict[str, Any] = {"token": "", "reason": ""}


def describe() -> dict[str, Any]:
    """The document this scene belongs to, as Blender states it now.

    `token` is this module's per-document identity: minted at enable and minted
    again when a project replaces the document. `session_uid` and `pid` are
    Blender's own answers, kept beside it so a record can be traced back to the
    Blender runtime that made it. `project_path` is `bpy.data.filepath`, empty
    while the document has never been saved; `saved` says the same, in words the
    panel can use.
    """
    scene = getattr(bpy.context, "scene", None)
    data = getattr(bpy, "data", None)
    return {
        "token": str(_STATE.get("token") or ""),
        "session_uid": int(getattr(scene, "session_uid", 0) or 0),
        "pid": os.getpid(),
        "project_path": str(getattr(data, "filepath", "") or ""),
        "scene": str(getattr(scene, "name", "") or ""),
        "saved": bool(getattr(data, "is_saved", False)),
    }


def begin(reason: str) -> None:
    """A document is starting: mint its identity and drop the last document's state."""
    _STATE["token"] = uuid.uuid4().hex
    _STATE["reason"] = reason
    invalidate_scene_state()
    # A fresh document inherits SculptR's durable configuration -- never the last
    # document's inputs, which were just cleared.
    apply_persisted_settings()


def note_saved() -> None:
    """A save moved the document's path (Save As); its identity stays."""
    _STATE["reason"] = REASON_SAVE


def invalidate_scene_state() -> None:
    """Clear scene-specific state, so nothing from the previous document answers.

    These are the pointers that named THIS document's job, import, and inputs.
    None of them cancels a job: an inference job that was still running belongs
    to the store and keeps running; only the scene's claim about it dies, and the
    panel reads the store again from here.
    """
    settings = getattr(getattr(bpy.context, "scene", None), "sculptr", None)
    if settings is None:
        return
    for name in SCENE_OWNED_PROPERTIES:
        try:
            setattr(settings, name, "")
        except (TypeError, AttributeError):
            continue


def authorized(destination: Mapping | None) -> bool:
    """May an import recorded for `destination` run AUTOMATICALLY right now?

    Automatic means the timer acting on the user's behalf, so the bar is the
    CURRENT LIVE runtime rather than a record that reads alike: this module's
    document token, and Blender's own `session_uid` and the process id still
    answering the same numbers. A saved project path plus a scene name is
    deliberately NOT enough here -- reopening a file, a Save As, another window
    or another Blender process is a new runtime, and that result stays
    preserved for the explicit Import action the user presses in the document
    they mean. This is what makes "generate in Project A, open Project B"
    impossible to answer with A's mesh, and what covers PID reuse.

    A record naming no token came from an older build: its scene is unknown, so
    it is never automatically inserted anywhere; it stays recoverable through
    the explicit Import action instead.
    """
    if not isinstance(destination, Mapping):
        return False
    recorded_token = str(destination.get("token") or "")
    if not recorded_token:
        return False
    current = describe()
    if recorded_token != current["token"]:
        # A different document, or the same file reopened in a new runtime: the
        # automatic import must not run here. `recovery_matches` still labels it
        # and the explicit Import action can still receive it.
        return False
    # Token equality already means "this module minted it in this document", but
    # the two runtime facts are checked beside it: a record is believed only
    # while the live Blender runtime it names is still the one running, which is
    # what a PID alone could never prove (a reused number would read as alive).
    for name in ("session_uid", "pid"):
        recorded = destination.get(name)
        if recorded is None:
            continue
        if isinstance(recorded, bool) or not isinstance(recorded, int):
            return False
        if int(recorded) != current[name]:
            return False
    return True


def recovery_matches(destination: Mapping | None) -> bool:
    """Does this record name the project the current document opened?

    The weaker question the RESULTS rows and the explicit Import answer, never
    the automatic one: the same saved file and the same scene name, in a runtime
    this module has not minted. It labels a result so the reader confirms the
    import themselves; nothing acts on this answer alone.
    """
    if not isinstance(destination, Mapping):
        return False
    recorded_path = str(destination.get("project_path") or "")
    if not recorded_path:
        return False
    current = describe()
    return bool(
        recorded_path == current["project_path"]
        and str(destination.get("scene") or "") == current["scene"]
    )


def belonging(destination: Mapping | None) -> str:
    """The reader's word for a record, so a Results row can be confirmed."""
    if not isinstance(destination, Mapping) or not str(destination.get("token") or ""):
        return "older build"
    if authorized(destination):
        return "this project"
    if recovery_matches(destination):
        return "same file, confirm"
    return "another project"


# -- Blender's file-load lifecycle -------------------------------------------
# Handlers receive (context, scene); the arguments are Blender's, not read here.


def _load_pre(*_args) -> None:
    """A project is coming in: the previous document's claim dies before it lands."""
    invalidate_scene_state()


def _load_post(*_args) -> None:
    """The new document exists: mint its identity and seed its configuration."""
    begin(REASON_LOAD)


def _blend_import_post(*_args) -> None:
    """A .blend was appended into this document: same document, new geometry."""
    _STATE["reason"] = REASON_APPEND


def _save_post(*_args) -> None:
    """The document was written to disk: its path may have moved (Save As)."""
    note_saved()


# The lifecycle hooks this add-on owns, each with its handler. `load_pre`/`load_post`
# bracket a project open; `blend_import_post` fires for an append into the open
# document; `save_post` fires after the document was written.
HANDLER_COLLECTIONS = ("load_pre", "load_post", "blend_import_post", "save_post")


def start() -> None:
    """Own the lifecycle handlers and mint the identity of the first document."""
    for name, handler in _handler_pairs():
        handlers = getattr(getattr(bpy, "app", None).handlers, name, None)
        if handlers is None or any(entry is handler for entry in handlers):
            continue
        handlers.append(handler)
    begin(REASON_STARTUP)


def stop() -> None:
    """Leave no handlers behind when the add-on is disabled."""
    for name, handler in _handler_pairs():
        collection = getattr(getattr(bpy, "app", None), "handlers", None)
        handlers = getattr(collection, name, None)
        if handlers is None:
            continue
        for _ in [entry for entry in list(handlers) if entry is handler]:
            handlers.remove(handler)


def _handler_pairs() -> tuple[tuple[str, Any], ...]:
    return (
        ("load_pre", _load_pre),
        ("load_post", _load_post),
        ("blend_import_post", _blend_import_post),
        ("save_post", _save_post),
    )
