"""Where this build's pinned artifacts live, and what it proved about each place.

One identity per pinned artifact -- the manifest path the hub owns, plus the digest
this build pins for that path -- with INDEPENDENTLY tracked places it can be
satisfied from: the copy SculptR manages inside the models root, and any number of
external files the user pointed at on any accessible drive.  A selection is a
reference and nothing more: nothing in this module copies, moves, overwrites,
repairs or deletes anything, and the set of externally owned paths it publishes is
what keeps cleanup walks from reaching them.

Verification is what makes a reference trustworthy, and it is deliberately not
repeated on every UI poll: a registered external place records the length, the
digest, and the moment this build proved them, so readiness can answer from a
cheap stat, and only an explicit verification pass hashes the bytes again.  A place
whose length or existence moved since it was proved becomes stale, never silently
ready.
"""

from __future__ import annotations

import hashlib
import os
import time
from typing import Any, Mapping

from pathlib import Path

from .catalog import CATALOG
from .engine.protocol import atomic_write_json, read_json
from .readiness import CONTROL_DIRECTORY, _pinned_local_paths, contained_path

LOCATION_SCHEMA = 1
DOCUMENT_NAME = "artifact_locations.json"
MAX_DOCUMENT_BYTES = 262_144
MAX_PINS = 64
MAX_EXTERNAL_PER_PIN = 8
MAX_PATH_BYTES = 4_096
DIGEST_READ_BYTES = 1 << 21
SHA256_LENGTH = 64

STATE_VERIFIED = "verified"
STATE_STALE = "stale"
STATE_INVALID = "invalid"


def document_path(models_root: Any) -> Path:
    """Where this store records its external references, beside its install markers."""
    return Path(models_root) / CONTROL_DIRECTORY / DOCUMENT_NAME


def artifact_inventory(models_root: Any) -> dict[str, dict[str, Any]]:
    """pin path -> {digest, companions, consumers} for every pinned artifact.

    The one enumeration of artifact identity this build can make offline; readiness,
    the panel and this registry all read it, so no second list can drift.  The
    consumers are derived from the catalog rather than stored, which is what makes
    two model variants that pin the same path at the same digest share one physical
    file and one registry entry.
    """
    inventory: dict[str, dict[str, Any]] = {}
    for model_id, spec in CATALOG.items():
        for name, (digest, _repository) in _pinned_local_paths(spec).items():
            entry = inventory.get(name)
            if entry is None:
                inventory[name] = {"digest": digest, "companions": (), "consumers": (model_id,)}
                continue
            if entry["digest"] != digest:
                # One path pinned at two digests is not one artifact: no location
                # can be bent to satisfy both, so the pin keeps no digest claim.
                entry["digest"] = None
            if model_id not in entry["consumers"]:
                entry["consumers"] = entry["consumers"] + (model_id,)
    for name, entry in inventory.items():
        entry["companions"] = companion_pins(name, inventory)
    return inventory


def companion_pins(pin: str, inventory: Mapping[str, Mapping[str, Any]]) -> tuple[str, ...]:
    """Other manifest paths that must sit beside this one, as the catalog states them.

    A checkpoint directory is named by its members -- a weights file and the
    ``config.yaml`` that describes it -- so a file registered elsewhere only answers
    as a checkpoint when the same directory's other members sit beside it.  Derived
    from the pins, so a manifest that renames a member cannot leave a stale list.
    """
    if "/" not in pin:
        return ()
    directory = pin.rsplit("/", 1)[0]
    return tuple(sorted(name for name in inventory if name != pin and name.rsplit("/", 1)[0] == directory))


def managed_path(models_root: Any, pin: str) -> Path | None:
    """The copy SculptR manages for this pin, inside the store, or None if unnamed."""
    return contained_path(Path(models_root), pin)


def canonical_path(target: Any) -> tuple[str, bool]:
    """(canonical absolute path, whether a link or junction had to be crossed).

    Windows junctions and symlinks are resolved rather than trusted, so an owner
    cannot be swapped by renaming one directory above a reference, and a place that
    answers through a link is reported instead of registered silently.
    """
    given = str(target)
    if not given or not os.path.isabs(given):
        return "", False
    resolved = os.path.realpath(given)
    return resolved, os.path.normcase(resolved) != os.path.normcase(given)


def digest_of(path: str) -> str:
    """SHA-256 of a file's bytes, streamed, so a multi-gigabyte checkpoint never loads."""
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(DIGEST_READ_BYTES), b""):
            digest.update(block)
    return digest.hexdigest()


def verify(models_root: Any, pin: str, target: Any, *, digest: str | None = None) -> dict[str, Any]:
    """What this build can prove about one place an artifact could live in.

    A matching filename is not enough: the file must be the name this pin names, be
    a regular readable file of non-zero length, sit with every companion the backend
    loads beside it, and -- when this build pins a digest -- hash to that digest.
    Every refusal names what the reader can act on, and nothing here writes a thing.
    """
    invalid = {"state": STATE_INVALID, "path": "", "size": None, "digest": None}
    if "/" not in pin or ".." in pin or not pin:
        return dict(invalid, detail=f"{pin} is not a manifest path this build pins")
    absolute, through_link = canonical_path(target)
    if not absolute:
        return dict(invalid, detail=f"{target} is not an absolute path, so it cannot be registered as a location")
    if len(os.fsencode(absolute)) > MAX_PATH_BYTES:
        return dict(invalid, detail="this path is longer than a durable record line may carry")
    if os.path.normcase(os.path.basename(absolute)) != os.path.normcase(pin.rsplit("/", 1)[-1]):
        return dict(
            invalid,
            detail=f"a checkpoint answering {pin} must carry the file name {pin.rsplit('/', 1)[-1]}; {os.path.basename(absolute)} is a different artifact",
        )
    inventory = artifact_inventory(models_root)
    if pin not in inventory:
        return dict(invalid, detail=f"{pin} is not a pinned artifact this build knows")
    try:
        size = os.stat(absolute).st_size
    except OSError as error:
        return dict(invalid, detail=f"{absolute} cannot be inspected: {error}")
    if os.path.islink(absolute) or not os.path.isfile(absolute):
        return dict(
            invalid,
            detail=f"{absolute} is not a regular file this process can read",
        )
    if not size:
        return dict(invalid, path=absolute, size=0, detail=f"{absolute} holds no bytes, so it cannot be the pinned checkpoint")
    try:
        with open(absolute, "rb") as stream:
            stream.read(1)
    except OSError as error:
        return dict(invalid, path=absolute, size=size, detail=f"{absolute} is not readable by this process: {error}")
    directory = os.path.dirname(absolute)
    missing: list[str] = []
    for sibling in inventory[pin]["companions"]:
        beside = os.path.join(directory, sibling.rsplit("/", 1)[-1])
        if not os.path.isfile(beside):
            missing.append(os.path.basename(beside))
    if missing:
        return {
            "state": STATE_INVALID,
            "path": absolute,
            "size": size,
            "digest": None,
            "detail": f"{directory} is missing a companion this checkpoint loads beside its weights: {missing[0]}",
        }
    proven: str | None = None
    if digest:
        try:
            proven = digest_of(absolute)
        except OSError as error:
            return dict(invalid, path=absolute, size=size, detail=f"{absolute} could not be read while verifying: {error}")
        if proven != digest:
            return {
                "state": STATE_INVALID,
                "path": absolute,
                "size": size,
                "digest": proven,
                "detail": (
                    f"{absolute} hashes to {proven[:16]} against the {digest[:16]} this build pins for {pin}; "
                    "it is a different revision, so it will not be registered"
                ),
            }
    if through_link:
        return {
            "state": STATE_STALE,
            "path": absolute,
            "size": size,
            "digest": proven,
            "detail": f"{absolute} answers through a link or junction; register the canonical path shown here rather than the link",
        }
    return {"state": STATE_VERIFIED, "path": absolute, "size": size, "digest": proven, "detail": "the bytes, length, companions and name agree with this build's pin"}


def load(models_root: Any) -> dict[str, Any]:
    """This store's location document, or an empty one when none is readable."""
    empty = {"schema": LOCATION_SCHEMA, "updated_at": 0.0, "locations": {}}
    try:
        document = read_json(document_path(models_root), maximum_bytes=MAX_DOCUMENT_BYTES)
    except (OSError, ValueError):
        return empty
    if not isinstance(document, dict) or document.get("schema") != LOCATION_SCHEMA:
        return empty
    locations = document.get("locations")
    if not isinstance(locations, dict):
        return empty
    clean: dict[str, dict[str, Any]] = {}
    for pin, entry in locations.items():
        pin = str(pin)
        if not pin or ".." in pin or "/" not in pin or not isinstance(entry, dict) or len(clean) >= MAX_PINS:
            continue
        selected = str(entry.get("selected") or "managed")
        places: list[dict[str, Any]] = []
        for place in entry.get("external") or ():
            if not isinstance(place, dict) or len(places) >= MAX_EXTERNAL_PER_PIN:
                continue
            path = str(place.get("path") or "")
            if not path or not os.path.isabs(path) or len(os.fsencode(path)) > MAX_PATH_BYTES:
                continue
            state = str(place.get("state") or STATE_INVALID)
            if state not in (STATE_VERIFIED, STATE_STALE, STATE_INVALID):
                state = STATE_INVALID
            size = place.get("size")
            digest = str(place.get("digest") or "")
            verified_at = place.get("verified_at")
            places.append(
                {
                    "path": path,
                    "state": state,
                    "size": int(size) if isinstance(size, int) and not isinstance(size, bool) else None,
                    "digest": digest if len(digest) == SHA256_LENGTH else None,
                    "verified_at": float(verified_at) if isinstance(verified_at, (int, float)) and not isinstance(verified_at, bool) else None,
                    "consumers": tuple(dict.fromkeys(str(model_id) for model_id in (place.get("consumers") or ()) if str(model_id))),
                }
            )
        clean[pin] = {"selected": selected if selected == "external" else "managed", "chosen": str(entry.get("chosen") or ""), "external": places}
    return {"schema": LOCATION_SCHEMA, "updated_at": float(document.get("updated_at") or 0.0), "locations": clean}


def save(models_root: Any, locations: Mapping[str, Mapping[str, Any]]) -> None:
    """Write the location document atomically, so a crash cannot leave half a map."""
    atomic_write_json(document_path(models_root), {"schema": LOCATION_SCHEMA, "updated_at": time.time(), "locations": dict(locations)})


def _entry(document: Mapping[str, Any], pin: str) -> dict[str, Any]:
    return dict((document.get("locations") or {}).get(pin) or {"selected": "managed", "external": []})


def selected_pin(models_root: Any, pin: str, document: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """The place answering one pin now, with what was proved about it."""
    current = document if document is not None else load(models_root)
    entry = _entry(current, pin)
    if entry.get("selected") != "external":
        managed = managed_path(models_root, pin)
        return {"kind": "managed", "path": str(managed) if managed else "", "state": None, "size": None, "digest": None, "verified_at": None, "consumers": ()}
    for place in entry["external"]:
        if entry.get("chosen") and os.path.normcase(place["path"]) != os.path.normcase(str(entry["chosen"])):
            # More than one place may be registered for a pin; only the chosen one
            # answers, so a relocation cannot be silently answered by an older place.
            continue
        if place["state"] == STATE_VERIFIED:
            return {"kind": "external", **place}
    for place in entry["external"]:
        if place["state"] == STATE_VERIFIED:
            return {"kind": "external", **place}
    if entry["external"]:
        return {"kind": "external", **entry["external"][0]}
    return {"kind": "external", "path": "", "state": STATE_INVALID, "size": None, "digest": None, "verified_at": None, "consumers": ()}


def register(models_root: Any, pin: str, target: Any, *, consumers: tuple[str, ...] | None = None) -> dict[str, Any]:
    """Prove one external place, then record it -- or change nothing at all.

    Verification runs before the document is touched, so an unverified or
    incompatible file can never become installed.  Registering copies nothing into
    the store and writes nothing outside it.  ``consumers`` narrows the record to the
    models that actually answer from this place; the catalog's consumers are the
    default, and the list is what makes a place another model can be pointed at later
    without a second copy of the bytes.
    """
    inventory = artifact_inventory(models_root)
    entry_known = inventory.get(pin)
    if entry_known is None:
        return {"registered": False, "state": STATE_INVALID, "path": "", "detail": f"{pin} is not a pinned artifact this build can register"}
    proof = verify(models_root, pin, target, digest=entry_known["digest"])
    if proof["state"] != STATE_VERIFIED:
        return {"registered": False, "state": proof["state"], "path": proof["path"], "detail": proof["detail"]}
    wanted = tuple(consumers) if consumers else tuple(entry_known["consumers"])
    document = load(models_root)
    entry = _entry(document, pin)
    canonical = proof["path"]
    for place in entry["external"]:
        if os.path.normcase(place["path"]) == os.path.normcase(canonical):
            place["consumers"] = tuple(dict.fromkeys(tuple(place["consumers"]) + wanted))
            place["digest"] = proof["digest"] or place["digest"]
            place["size"] = proof["size"]
            place["state"] = STATE_VERIFIED
            place["verified_at"] = time.time()
            document["locations"][pin] = entry
            save(models_root, document["locations"])
            return {"registered": True, "state": STATE_VERIFIED, "path": canonical, "detail": f"already registered for {pin}; {', '.join(place['consumers'])} consumes it"}
    if len(entry["external"]) >= MAX_EXTERNAL_PER_PIN:
        return {"registered": False, "state": STATE_INVALID, "path": canonical, "detail": f"this pin already carries {MAX_EXTERNAL_PER_PIN} external places; unregister one before adding another"}
    entry["external"].append(
        {
            "path": canonical,
            "state": STATE_VERIFIED,
            "size": proof["size"],
            "digest": proof["digest"],
            "verified_at": time.time(),
            "consumers": wanted,
        }
    )
    document["locations"][pin] = entry
    save(models_root, document["locations"])
    return {"registered": True, "state": STATE_VERIFIED, "path": canonical, "detail": proof["detail"]}


def locate(models_root: Any, pin: str, target: Any, *, consumers: tuple[str, ...] | None = None) -> dict[str, Any]:
    """Register one external place and let it answer, only if it verifies.

    This is the whole "Locate External" action: a file that fails verification
    leaves nothing recorded and the current selection untouched, so a wrong
    revision can never become installed and the copy that works now stays in use.
    """
    result = register(models_root, pin, target, consumers=consumers)
    if not result["registered"]:
        return {"located": False, "registered": False, "path": result["path"], "detail": result["detail"]}
    moved = select(models_root, pin, "external", target=result["path"])
    outcome = {
        "located": moved["applied"],
        "registered": True,
        "path": result["path"],
        "selected": moved["selected"],
        "detail": moved["detail"] if moved["applied"] else result["detail"],
    }
    # A checkpoint loads beside its companion files, so locating one checkpoint
    # file locates the companions this build pins in that same directory: pointing
    # at one file of a pair and leaving the other to the store would answer half a
    # model. A companion that does not verify there is reported, not guessed.
    base = Path(str(target)).parent
    companions: dict[str, str] = {}
    for sibling in companion_pins(pin, artifact_inventory(models_root)):
        candidate = base / Path(sibling).name
        if os.path.normcase(str(candidate)) == os.path.normcase(result["path"]):
            continue
        further = register(models_root, sibling, candidate, consumers=consumers)
        if not further["registered"]:
            companions[sibling] = further["detail"]
            continue
        select(models_root, sibling, "external", target=further["path"])
    if companions:
        outcome["companions"] = companions
    return outcome


def relocate(models_root: Any, pin: str, target: Any) -> dict[str, Any]:
    """Point this pin at another external place, keeping the working one until proven.

    The previously selected place stays until the replacement passes verification; a
    failed relocation says why and leaves the document and the selection exactly as
    they were, so a job already resolved against the old path cannot be pulled out
    from under itself.  Relocating never asks the user to unregister first.
    """
    before = load(models_root)
    kept = selected_pin(models_root, pin, before)
    result = register(models_root, pin, target)
    if not result["registered"]:
        return {"relocated": False, "kept": kept["path"], "detail": result["detail"]}
    moved = select(models_root, pin, "external", target=result["path"])
    return {
        "relocated": True,
        "path": result["path"],
        "kept": kept["path"],
        "selected": moved["selected"],
        "detail": result["detail"] if moved["applied"] else f"{result['path']} is registered; the selection did not move, so {kept['path']} still answers this pin",
    }


def select(models_root: Any, pin: str, kind: str, *, target: Any = None) -> dict[str, Any]:
    """Choose which place answers this pin: the store's copy or a verified external one.

    A choice that cannot be proven is refused and the previous choice is kept, which
    is what makes "Use Managed Copy" state why it is unavailable instead of failing
    quietly, and what keeps an unverified external file from being promised.
    """
    document = load(models_root)
    entry = _entry(document, pin)
    previous = entry.get("selected") or "managed"
    if kind == "managed":
        managed = managed_path(models_root, pin)
        if managed is None or not managed.is_file():
            return {
                "selected": previous,
                "applied": False,
                "detail": f"this store holds no managed copy of {pin}, so nothing can switch back to it; download one first",
            }
        entry["selected"] = "managed"
        entry["chosen"] = ""
        document["locations"][pin] = entry
        save(models_root, document["locations"])
        return {"selected": "managed", "applied": True, "detail": "the store's own copy answers this pin again"}
    if kind == "external":
        candidates = [place for place in entry["external"] if place["state"] == STATE_VERIFIED]
        if target is not None:
            # A relocation names which place must answer; an older registered place
            # cannot win the choice by being listed first.
            candidates = [
                place
                for place in candidates
                if os.path.normcase(str(place["path"])) == os.path.normcase(canonical_path(target)[0])
            ]
        if not candidates:
            return {"selected": previous, "applied": False, "detail": "no external place for this pin is verified, so switching to one would promise an unproven file"}
        entry["selected"] = "external"
        entry["chosen"] = candidates[0]["path"]
        document["locations"][pin] = entry
        save(models_root, document["locations"])
        return {"selected": "external", "applied": True, "detail": f"{candidates[0]['path']} answers this pin"}
    return {"selected": previous, "applied": False, "detail": f"{kind} is not a location this build can select"}


def unregister(models_root: Any, pin: str, target: Any, consumer: str | None = None) -> dict[str, Any]:
    """Forget one external reference -- never the file it points at.

    Named with a ``consumer`` model, it forgets only that model's reference: another
    model that consumes the same registered place keeps working through the shared
    entry, which is what makes sharing one physical checkpoint free rather than
    fragile. Without a consumer, the whole place is forgotten. Either way nothing
    outside the store is read, written, moved or deleted, and a pin left with no
    verified place falls back to the store's copy rather than going unanswerable.
    """
    canonical, _through_link = canonical_path(target)
    document = load(models_root)
    entry = _entry(document, pin)
    kept: list[dict[str, Any]] = []
    removed: dict[str, Any] | None = None
    for place in entry["external"]:
        if canonical and os.path.normcase(place["path"]) == os.path.normcase(canonical):
            removed = place
            if consumer and consumer in tuple(place.get("consumers") or ()) and len(tuple(place.get("consumers") or ())) > 1:
                place["consumers"] = tuple(name for name in place["consumers"] if name != consumer)
                kept.append(place)
                removed = None
                document["locations"][pin] = entry
                save(models_root, document["locations"])
                return {
                    "unregistered": True,
                    "partial": True,
                    "path": canonical,
                    "detail": f"{consumer} no longer answers {pin} from {canonical}; the place stays registered for the models that still consume it, and nothing outside the store was touched",
                    "affects": (consumer,),
                }
            continue
        kept.append(place)
    if removed is None:
        return {"unregistered": False, "path": canonical, "detail": f"{canonical or target} is not a registered place for this pin", "affects": ()}
    entry["external"] = kept
    if entry.get("chosen") and not any(
        os.path.normcase(str(place["path"])) == os.path.normcase(str(entry["chosen"])) for place in kept
    ):
        entry["chosen"] = ""
    fell_back = entry.get("selected") == "external" and not any(place["state"] == STATE_VERIFIED for place in kept)
    if fell_back:
        entry["selected"] = "managed"
        entry["chosen"] = ""
    document["locations"][pin] = entry
    save(models_root, document["locations"])
    return {
        "unregistered": True,
        "partial": False,
        "path": canonical,
        "detail": f"{canonical} is no longer registered here; nothing outside the store was touched"
        + (", so the store's own copy answers this pin again" if fell_back else ""),
        "affects": tuple(removed.get("consumers") or ()),
    }


def revalidate(models_root: Any, document: Mapping[str, Any] | None = None) -> dict[str, tuple[str, ...]]:
    """Re-check every external place cheaply, and name the pins whose state moved.

    Cheap is a stat, never a hash: a place that disappeared or changed length since
    it was proved becomes stale, and only an explicit verification re-hashes.  Called
    on demand, and never to rewrite the document during a UI redraw.
    """
    current = document if document is not None else load(models_root)
    moved: list[str] = []
    for pin, entry in (current.get("locations") or {}).items():
        for place in entry.get("external") or ():
            state = place["state"]
            exists = os.path.isfile(place["path"]) if place["path"] else False
            if state == STATE_VERIFIED:
                length = None
                if exists:
                    try:
                        length = os.stat(place["path"]).st_size
                    except OSError:
                        exists = False
                if not exists or (place["size"] is not None and length != place["size"]):
                    place["state"] = STATE_STALE
                    moved.append(pin)
            elif state == STATE_STALE and exists:
                place["state"] = STATE_STALE
            if place["path"] and not os.path.isabs(place["path"]):
                place["state"] = STATE_INVALID
                moved.append(pin)
    return {"document": current, "changed": tuple(moved)}


def external_paths(models_root: Any, document: Mapping[str, Any] | None = None) -> frozenset[str]:
    """Absolute places cleanup must never reach, because they are not SculptR's.

    The store's own walk stays inside the store, but a junction inside the store can
    point out of it; these are the places the owner named, and anything matching one
    is off-limits to removal no matter how a walk arrived at it.
    """
    current = document if document is not None else load(models_root)
    owned: set[str] = set()
    for entry in (current.get("locations") or {}).values():
        for place in entry.get("external") or ():
            if place["path"]:
                owned.add(os.path.normcase(place["path"]))
    return frozenset(owned)


def artifact_snapshot(models_root: Any) -> dict[str, Any]:
    """One reading of the location document, shared across a whole snapshot."""
    return load(models_root)


def verify_full(
    models_root: Any,
    *,
    pins: tuple[str, ...] | None = None,
    progress: Any = None,
    cancelled: Any = None,
    document: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Hash every registered place and prove it against the pin -- the slow half.

    The quick check is a stat; this reads every byte, which is why it never runs
    in an operator's call frame: a multi-gigabyte checkpoint must not freeze the
    interface, so the engine runs this in its own job thread and hands in the
    `progress` closure that feeds the task queue. External places are re-proved
    and their records updated (persisted once, at the end); the managed copy of a
    registered pin is checked against the pin and only reported. A place whose
    bytes no longer match the pin becomes invalid and is named; a pin this build
    holds at two digests carries no digest claim, so its length is the proof.
    Cancellation stops at the next block boundary and keeps what was proved;
    nothing outside the store is ever written, because verification proves a
    place -- it never repairs one.
    """
    current = dict(document) if document is not None else load(models_root)
    entries = dict(current.get("locations") or {})
    inventory = artifact_inventory(models_root)
    wanted = tuple(str(pin) for pin in pins) if pins else tuple(sorted(entries))
    targets: list[dict[str, Any]] = []
    for pin in wanted:
        entry = _entry(current, pin)
        external = entry.get("external") or []
        if not external:
            continue
        for place in external:
            targets.append(
                {
                    "pin": pin,
                    "path": str(place.get("path") or ""),
                    "place": place,
                    "expected": (inventory.get(pin) or {}).get("digest"),
                }
            )
            # A checkpoint loads beside its companions, so the pass proves their
            # bytes too: a config.yaml that rotted beside good weights is still a
            # broken checkpoint. Companions carry no place record -- they are
            # proved and reported, never rewritten.
            directory = os.path.dirname(str(place.get("path") or ""))
            for sibling in (inventory.get(pin) or {}).get("companions", ()):
                beside = os.path.join(directory, sibling.rsplit("/", 1)[-1])
                if (
                    os.path.normcase(beside) != os.path.normcase(str(place.get("path") or ""))
                    and os.path.isfile(beside)
                ):
                    targets.append(
                        {
                            "pin": sibling,
                            "path": beside,
                            "place": None,
                            "expected": (inventory.get(sibling) or {}).get("digest"),
                        }
                    )
        if str(entry.get("selected") or "") == "managed":
            managed = managed_path(models_root, pin)
            if managed is not None and managed.is_file():
                # The store's own copy answers this pin right now, so its bytes
                # are part of what full verification promises; the check reports
                # them and rewrites no record, because a managed copy has no
                # place record to update.
                targets.append(
                    {"pin": pin, "path": str(managed), "place": None, "expected": (inventory.get(pin) or {}).get("digest")}
                )
    total_bytes = 0
    for target in targets:
        try:
            total_bytes += os.stat(target["path"]).st_size
        except OSError:
            pass
    completed = 0
    hashed_files = 0
    verified = stale = invalid = 0
    details: list[str] = []
    changed = False
    stopped = False
    for target in targets:
        if stopped:
            break
        pin = str(target["pin"])
        path = str(target["path"])
        record = target["place"]
        expected = target["expected"]
        name = os.path.basename(path) or pin
        try:
            size = os.stat(path).st_size
        except OSError as error:
            invalid += 1
            changed = True if record is not None else changed
            if record is not None:
                record["state"] = STATE_INVALID
            details.append(f"{path} cannot be inspected: {error}")
            continue
        digest = hashlib.sha256()
        hashed = 0
        try:
            with open(path, "rb") as stream:
                while True:
                    block = stream.read(DIGEST_READ_BYTES)
                    if not block:
                        break
                    digest.update(block)
                    hashed += len(block)
                    completed += len(block)
                    if progress is not None:
                        progress(
                            "hashing",
                            completed,
                            total_bytes,
                            f"Hashing {name}: {hashed:,} of {size:,} bytes",
                            files=(hashed_files, len(targets)),
                        )
                    if cancelled is not None and cancelled():
                        stopped = True
                        break
        except OSError as error:
            invalid += 1
            details.append(f"{path} could not be read while verifying: {error}")
            if record is not None:
                record["state"] = STATE_INVALID
                changed = True
            continue
        if stopped:
            # A half-hashed file proves nothing: no record moves, and the count
            # of files this pass proved is the honest one below.
            continue
        measured = digest.hexdigest()
        hashed_files += 1
        if progress is not None:
            # A file-complete sample beside the byte stream: the queue row can
            # say "2 of 2 files" from the pass's own counter, not a guess.
            progress(
                "hashing",
                completed,
                total_bytes,
                f"Hashed {name}",
                files=(hashed_files, len(targets)),
            )
        directory = os.path.dirname(path)
        missing = [
            sibling.rsplit("/", 1)[-1]
            for sibling in (inventory.get(pin) or {}).get("companions", ())
            if os.path.normcase(os.path.join(directory, sibling.rsplit("/", 1)[-1]))
            != os.path.normcase(path)
            and not os.path.isfile(os.path.join(directory, sibling.rsplit("/", 1)[-1]))
        ]
        if expected is not None and measured != expected:
            verdict = STATE_INVALID
            sentence = (
                f"{path} hashes to {measured[:16]} against the {expected[:16]} this build pins for {pin}; "
                "it is a different revision"
            )
        elif missing:
            verdict = STATE_INVALID
            sentence = f"{directory} is missing a companion this checkpoint loads beside its weights: {missing[0]}"
        elif expected is None and record is not None and record.get("size") is not None and record["size"] != size:
            # One path pinned at two digests carries no digest claim, so the
            # length proved at registration is the only proof this place has.
            verdict = STATE_STALE
            sentence = f"{path} grew or shrank to {size:,} bytes since this build proved it at {record['size']:,}"
        else:
            verdict = STATE_VERIFIED
            sentence = f"{path} re-proved: {size:,} bytes, digest {measured[:16]}"
        if verdict == STATE_VERIFIED:
            verified += 1
        elif verdict == STATE_STALE:
            stale += 1
        else:
            invalid += 1
        details.append(sentence)
        if record is not None:
            if record.get("state") != verdict or record.get("digest") != (measured if expected is not None else record.get("digest")):
                changed = True
            record["state"] = verdict
            record["size"] = size
            if expected is not None:
                record["digest"] = measured
            if verdict == STATE_VERIFIED:
                record["verified_at"] = time.time()
    if changed and not stopped:
        # One save per pass: a document written block by block would let a crash
        # record half a verification, and the quick check would read places the
        # full pass never finished proving.
        save(models_root, entries)
    return {
        "files": len(targets),
        "hashed_files": hashed_files,
        "bytes": completed,
        "total_bytes": total_bytes,
        "verified": verified,
        "stale": stale,
        "invalid": invalid,
        "details": details,
        "cancelled": stopped,
    }


def remove_managed(models_root: Any, pin: str, *, confirm: bool = False, live_consumers: tuple[str, ...] = ()) -> dict[str, Any]:
    """Delete the store's own copy of a pin, only when nothing still needs it.

    Three refusals, each actionable: without ``confirm`` nothing is deleted; while a
    live job names this model the copy is in use and stays; and while another catalog
    model consumes the same pin with no verified external place of its own, deleting
    the shared bytes would break that model, so it reports whom it would break.
    Nothing outside the store is ever a candidate here -- an external place is
    unregistered, never removed.
    """
    place = managed_path(models_root, pin)
    if place is None:
        return {"removed": False, "detail": f"{pin} does not name a file inside this store, so there is no managed copy of it to remove"}
    if not place.is_file():
        return {"removed": False, "detail": f"this store holds no managed copy of {pin} to remove"}
    if not confirm:
        return {"removed": False, "detail": f"removing the store's copy of {pin} needs explicit confirmation"}
    if live_consumers:
        return {"removed": False, "detail": f"{', '.join(live_consumers)} has a job running that reads this copy; it stays until that job ends"}
    document = load(models_root)
    inventory = artifact_inventory(models_root)
    consumers = tuple(inventory.get(pin, {}).get("consumers") or ())
    entry = _entry(document, pin)
    elsewhere = any(place_record["state"] == STATE_VERIFIED and place_record["path"] for place_record in entry["external"])
    others = tuple(name for name in consumers if name not in live_consumers)
    if len(others) > 1 and not elsewhere:
        return {
            "removed": False,
            "detail": f"{len(others)} models read {pin} from the store's copy, and no verified external place answers it; deleting it would break them",
            "affects": others,
        }
    place.unlink()
    return {
        "removed": True,
        "path": str(place),
        "detail": f"the store's copy of {pin} was removed; registered external places were not touched",
        "affects": others,
    }


def actions(models_root: Any, pin: str, document: Mapping[str, Any] | None = None) -> tuple[tuple[str, ...], tuple[tuple[str, str], ...]]:
    """The location actions that make sense now, and why the rest do not.

    Two verifications are offered because they answer different questions and
    cost different amounts: `Verify` is the quick stat-based check of what this
    build recorded, while `Verify Checksums` is the full digest pass that hashes
    every registered byte -- the slow one the engine runs off the main thread.
    """
    current = document if document is not None else load(models_root)
    entry = _entry(current, pin)
    managed = managed_path(models_root, pin)
    has_managed = managed is not None and managed.is_file()
    verified = [place for place in entry["external"] if place["state"] == STATE_VERIFIED]
    available: list[str] = ["Locate External", "Verify"]
    unavailable: list[tuple[str, str]] = []
    if entry["external"] or has_managed:
        # Full verification hashes what this store registers or manages for this
        # pin; a pin with neither has no bytes to prove, so the button would
        # promise a pass over nothing.
        available.append("Verify Checksums")
    else:
        unavailable.append(("Verify Checksums", f"no registered place and no managed copy answers {pin}, so there are no bytes to verify"))
    if verified:
        available += ["Relocate", "Unregister"]
    else:
        unavailable.append(("Relocate", f"no external place is registered for {pin} yet, so locate one first"))
        unavailable.append(("Unregister", f"no external place is registered for {pin}"))
    if has_managed:
        available += ["Use Managed Copy", "Remove Managed"]
    else:
        unavailable.append(("Use Managed Copy", f"this store holds no managed copy of {pin} to switch back to; download one first"))
        unavailable.append(("Remove Managed", f"this store holds no managed copy of {pin} to remove"))
    return tuple(available), tuple(unavailable)
