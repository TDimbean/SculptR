"""One authority for what a generation request may do next.

Four questions used to be answered by three different things, and the panel paid
for the disagreement. "Are the bytes on disk?", "is this model a verified
installation?", "is the worker environment healthy?", and "what did the last
download job do?" are separate facts, and only the fourth one is history. The
Generate button used to read the fourth: an archived or live job state of the
model identity — carrying the job vocabulary (`running`, `completed`, `failed`)
— decided whether the model counted as installed, so a running generation made
the panel say "Install Hunyuan to generate this way" over 8 GB of verified
weights, while the daemon's own path generated a GLB from that same store.

This module answers all four once, from durable evidence, and every consumer —
the Blender UI, the bridge snapshot, the engine before it dispatches, and the
worker's request — reads that answer rather than recomputing it.

The verification rule for "verified installation" is deliberately not "a
directory exists". A pinned payload artifact counts only when all of
these hold:

* the current catalog pins name its local path;
* the file is there, is a regular file and not a symlink;
* its length equals the length this build's install marker attests;
* the marker attests it, and the digest the marker carries agrees with the
  digest this build pins (a repinned manifest is therefore a different
  installation, not this one).

Store-root documentation entries (`LICENSE`, `NOTICE`, `README.md`, `Notice.txt`)
are pinned by more than one catalog model under one name — the live store shows
Hunyuan 2.1's LICENSE at 17,915 bytes over Hunyuan3D-2mv's attested 17,828 — so
a shared name cannot carry one model's attestation in either direction: it is
reported for presence and nothing more, and its absence never stands in for a
missing artifact, because those bytes belong to whichever model wrote the file.
Nothing here deletes, writes or re-downloads a byte.
"""

from __future__ import annotations

import json
from pathlib import Path, PurePosixPath
from typing import Any, Mapping

from .catalog import CATALOG
from .runtime import read_state as runner_read_state
from .runtime import environment_name
from .runtime_manifest import PROFILES as RUNNER_PROFILES
from .transfers import pinned_from_catalog

CONTROL_DIRECTORY = ".sculptr"
INSTALL_MARKERS = "installs"

# The stages readiness can stop at, in the order they are asked. Each names a
# different kind of prerequisite so no caller can mistake one for another.
STAGE_VERIFIED = "verified"
STAGE_MISSING = "missing_artifact"
STAGE_UNATTESTED = "unattested_artifact"
STAGE_CORRUPTED = "corrupted_artifact"
STAGE_SUPERSEDED = "superseded_manifest"
STAGE_UNKNOWN = "unknown_manifest"
STAGE_RUNNER_UNHEALTHY = "runner_unhealthy"
STAGE_RUNNER_MISSING = "runner_environment_missing"
# An artifact this build answers from OUTSIDE the store (a place the user registered
# and this build verified) that stopped being provable. Distinct from every pin
# stage above: none of those say the file is elsewhere, and only this one can offer
# Relocate or Use Managed Copy as the way forward.
STAGE_EXTERNAL_STALE = "external_location_stale"


class ModelArtifactsMissing(RuntimeError):
    """A generation request found an artifact this build cannot prove installed.

    Kept distinct from every runner error on purpose: a missing checkpoint and an
    unhealthy environment are different things a reader can act on, and the panel
    words and the job's error code must not collapse them.
    """

    def __init__(self, stage: str, detail: str, *, artifact: str = "") -> None:
        super().__init__(detail)
        self.stage = stage
        self.detail = detail
        self.artifact = artifact


def _pinned_local_paths(spec: Any) -> dict[str, tuple[str | None, str]]:
    """local path -> (pinned digest, repository) for one catalog model, offline.

    The local path rule is the hub's own (`target_prefix` before the repository
    path), restated here so the answer needs no network round trip: readiness is
    consulted on every UI poll.
    """
    local: dict[str, tuple[str | None, str]] = {}
    for repository in pinned_from_catalog(spec):
        prefix = str(repository.get("target_prefix") or "").strip("/")
        for rule in repository.get("files") or ():
            path = str(rule.get("path") or "")
            if not path:
                continue
            relative = PurePosixPath(path)
            name = relative.as_posix() if not prefix else f"{prefix}/{relative.as_posix()}"
            local[name] = (
                str(rule["sha256"]) if rule.get("sha256") else None,
                str(repository.get("repo_id") or ""),
            )
    return local


def pinned_local_paths(spec: Any) -> dict[str, tuple[str | None, str]]:
    """Public name for the same projection — the registry reads it, not the private rule.

    Additive: `_pinned_local_paths` stays the single implementation, so the
    readiness contract, its path rule, and every existing consumer are unchanged.
    """
    return _pinned_local_paths(spec)


def _contained(models_root: Path, local_path: str) -> Path | None:
    """The absolute file a manifest entry owns, only while it stays inside the store."""
    relative = PurePosixPath(local_path)
    if not relative or relative.is_absolute() or ".." in relative.parts:
        return None
    return models_root.joinpath(*relative.parts)


def contained_path(models_root: Path, local_path: str) -> Path | None:
    """Public name for the containment rule — the registry reads it, not the private rule."""
    return _contained(models_root, local_path)


def _marker_document(models_root: Path, model_id: str) -> dict[str, Any]:
    """This build's install attestation for a model, or an empty document.

    The marker is written last, after every pinned payload verified byte-exact
    against its pin, so its presence is the record that the verification happened;
    its per-file entries are the lengths and digests that verification proved.
    """
    path = models_root / CONTROL_DIRECTORY / INSTALL_MARKERS / f"{model_id}.json"
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(document, dict):
        return {}
    files = document.get("files")
    if not isinstance(files, list):
        return {}
    attested: dict[str, tuple[str | None, str | None, str | None]] = {}
    for entry in files:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("path") or "")
        if not name:
            continue
        size = entry.get("size")
        attested[name] = (
            str(entry["sha256"]) if entry.get("sha256") else None,
            int(size) if isinstance(size, int) and not isinstance(size, bool) else None,
            str(entry["git_sha1"]) if entry.get("git_sha1") else None,
        )
    return {"model_id": str(document.get("model_id") or ""), "files": attested}


def _shared_entries(pins_per_model: Mapping[str, Mapping[str, Any]]) -> frozenset[str]:
    """Pinned local paths more than one catalog model names — shared documentation.

    Derived from the catalog rather than from a list of names: a path two models
    pin cannot carry either model's attestation, because the store keeps one file
    under that name.
    """
    seen: dict[str, int] = {}
    for pins in pins_per_model.values():
        for name in pins:
            seen[name] = seen.get(name, 0) + 1
    return frozenset(name for name, count in seen.items() if count > 1)


def _external_selections(models_root: Path, locations: Mapping[str, Any] | None, model_id: str) -> dict[str, dict[str, Any]]:
    """The pins this store answers from OUTSIDE it, for one model, with what was proved.

    Takes the artifact-location document as read once for the snapshot (the bare map
    of pins is accepted too). A place another model registered but THIS model no
    longer consumes is left out, so forgetting one model's reference cannot make
    another model's artifact disappear -- nor make this model claim a place it never
    registered. A place selected that is the store's own file is left out, so one pin
    can never carry two claims about the same bytes.
    """
    if not locations:
        return {}
    entries = locations.get("locations") if isinstance(locations, dict) else None
    if entries is None:
        entries = locations
    chosen: dict[str, dict[str, Any]] = {}
    for pin, entry in (entries or {}).items():
        if not isinstance(entry, dict) or str(entry.get("selected") or "") != "external":
            continue
        places = [place for place in (entry.get("external") or ()) if isinstance(place, dict) and place.get("path")]
        if not places:
            continue
        mine = [place for place in places if not place.get("consumers") or model_id in tuple(place["consumers"])]
        if not mine:
            continue
        pick = str(entry.get("chosen") or "")
        if pick:
            preferred = [
                candidate
                for candidate in mine
                if str(candidate["path"]).casefold() == pick.casefold()
            ]
            if not preferred:
                # The chosen place is not one this model may read, so this model has
                # no external answer for the pin: another model's place must not
                # become this model's answer just because it was registered too.
                continue
            mine = preferred
        place = next((candidate for candidate in mine if str(candidate.get("state") or "") == "verified"), mine[0])
        managed = _contained(models_root, str(pin))
        if managed is not None and str(managed) == str(place["path"]):
            # The place selected IS the store's own file: the managed answer is the
            # answer, so one pin cannot carry two claims about the same bytes.
            continue
        chosen[str(pin)] = {
            "path": str(place["path"]),
            "state": str(place.get("state") or "invalid"),
            "size": place.get("size"),
        }
    return chosen


def artifact_truth(models_root: Path | str, model_id: str, *, shared: frozenset[str] | None = None, locations: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """The one answer for "is this model a verified installation on disk?".

    Returns `installed`, the `stage` it stopped at, the offending `path`, a
    sentence the reader can act on, and the artifact inventory it checked.

    `locations` is this store's artifact-location document for the current snapshot:
    the places OUTSIDE the store the user registered and this build verified, keyed by
    the manifest path each one answers. Handing the whole document in -- read once per
    snapshot, the way the shared pin names and the snapshot's artifact truths are
    already handed around -- is what keeps one pinned artifact able to answer from the
    managed copy or from an external reference without a second answer being computed
    anywhere. A place that stopped being provable stops the model at
    `external_location_stale` with the exact file named; it is never quietly treated as
    installed, and nothing here copies, repairs or deletes a thing outside the store.
    """
    root = Path(models_root)
    spec = CATALOG.get(model_id)
    if spec is None:
        return {
            "model_id": model_id,
            "installed": None,
            "stage": STAGE_UNKNOWN,
            "path": "",
            "detail": f"{model_id} is not a catalog model, so nothing pins its artifacts",
            "artifacts": (),
            "bytes": 0,
        }
    pins = _pinned_local_paths(spec)
    if not pins:
        # A manifest this build states only as a glob (an include pattern with no
        # enumerated files) cannot be settled offline: its file set lives in the
        # pinned revision's metadata. The answer is "undetermined", never "installed"
        # and never "missing", so no consumer can turn thin air into a refusal.
        return {
            "model_id": model_id,
            "installed": None,
            "stage": STAGE_UNKNOWN,
            "path": "",
            "detail": "this build states no enumerated files for this model, so offline verification cannot answer",
            "artifacts": (),
            "bytes": 0,
        }
    marker = _marker_document(root, model_id)
    attested = marker.get("files") or {}
    shared_entries = shared if shared is not None else _shared_entries(
        {name: _pinned_local_paths(entry) for name, entry in CATALOG.items()}
    )
    external = _external_selections(root, locations, model_id)
    artifacts: list[dict[str, Any]] = []
    missing: list[str] = []
    unattested: list[str] = []
    corrupted: list[str] = []
    superseded: list[str] = []
    external_stale: list[str] = []
    total = 0
    for name, (digest, repository) in sorted(pins.items()):
        place = external.get(name)
        if place is not None:
            # This pin answers from somewhere the user named rather than from the
            # store. The proof is the length registered when this build verified that
            # place plus the digest recorded then; re-hashing a multi-gigabyte
            # checkpoint on every poll is not what this answer is for, and a length
            # that moved since the proof says so rather than passing quietly.
            entry = {
                "path": name,
                "repository": repository,
                "shared": name in shared_entries,
                "source": "external",
                "place": str(place.get("path") or ""),
            }
            disk: Path | None = None
            if entry["place"]:
                candidate = Path(entry["place"])
                if candidate.is_file() and not candidate.is_symlink():
                    disk = candidate
            size = disk.stat().st_size if disk is not None else None
            entry["size"] = size
            if disk is not None and (place.get("size") is None or size == place.get("size")):
                entry["state"] = "verified"
                total += size
            elif disk is not None:
                entry["state"] = "changed_external"
                entry["attested_size"] = place.get("size")
                external_stale.append(name)
            else:
                entry["state"] = "absent_external"
                entry["attested_size"] = place.get("size")
                external_stale.append(name)
            artifacts.append(entry)
            continue
        path = _contained(root, name)
        entry = {"path": name, "repository": repository, "shared": name in shared_entries, "source": "managed"}
        if path is None or not path.is_file() or path.is_symlink():
            entry.update(
                {
                    "state": "absent_shared" if name in shared_entries else "missing",
                    "size": None,
                }
            )
            artifacts.append(entry)
            # A shared name belongs to whichever model wrote it, so its absence
            # says nothing about THIS model's artifacts; a model-specific name is
            # required and blocks.
            if name not in shared_entries:
                missing.append(name)
            continue
        size = path.stat().st_size
        entry["size"] = size
        marker_entry = attested.get(name)
        if name in shared_entries:
            # Presence only: the name is shared, so whichever model wrote it owns
            # these bytes and no per-model attestation can be claimed for it.
            entry["state"] = "present_shared"
            artifacts.append(entry)
            total += size
            continue
        if marker_entry is None:
            entry["state"] = "unattested"
            unattested.append(name)
        elif marker_entry[1] != size:
            entry.update({"state": "corrupted", "attested_size": marker_entry[1]})
            corrupted.append(name)
        elif digest and marker_entry[0] and digest.lower() != marker_entry[0].lower():
            entry.update({"state": "superseded", "attested_digest": marker_entry[0]})
            superseded.append(name)
        else:
            entry["state"] = "verified"
            total += size
        artifacts.append(entry)
    if external_stale:
        # An external place that can no longer be proved is the first thing to say,
        # because it is the only one whose remedy the reader can choose among three.
        stage, offenders = STAGE_EXTERNAL_STALE, external_stale
        detail = (
            f"{model_id} answers {external_stale[0]} from a place outside the store that this build "
            "can no longer prove; press Verify on this model's card to prove it again, press Use "
            "Managed Copy to answer from the store instead, or Relocate it to where it lives now"
        )
    elif missing:
        stage, offenders = STAGE_MISSING, missing
        detail = f"{model_id} is missing a pinned artifact: {missing[0]}"
    elif superseded:
        stage, offenders = STAGE_SUPERSEDED, superseded
        detail = (
            f"{superseded[0]} on disk was verified against a different digest than this build "
            f"pins; press Check on this model's card to fetch the pinned revision"
        )
    elif corrupted:
        stage, offenders = STAGE_CORRUPTED, corrupted
        detail = f"{model_id}'s artifact at {corrupted[0]} is not the length its install attests"
    elif unattested:
        stage, offenders = STAGE_UNATTESTED, unattested
        detail = (
            f"{unattested[0]} is on disk but was never verified against its pin; "
            "press Check on this model's card to verify it"
        )
    else:
        stage, offenders = STAGE_VERIFIED, []
        detail = "every pinned artifact is present at the length this build verified"
    return {
        "model_id": model_id,
        "installed": stage == STAGE_VERIFIED,
        "stage": stage,
        "path": offenders[0] if offenders else "",
        "detail": detail,
        "artifacts": tuple(artifacts),
        "bytes": total,
    }


def model_artifacts(models_root: Path | str, *, locations: Mapping[str, Any] | None = None) -> dict[str, dict[str, Any]]:
    """Artifact truth for every catalog model, with the shared names worked out once.

    The location document is read once here when a caller did not hand it in, so one
    rendering of the store carries one reading of where the artifacts live, the same
    way it carries one reading of the shared pin names.
    """
    root = Path(models_root)
    pins_per_model = {name: _pinned_local_paths(spec) for name, spec in CATALOG.items()}
    shared = _shared_entries(pins_per_model)
    if locations is None:
        # Read lazily: the location registry reads this module's pin rules, and a
        # cycle at import time would only be avoided by duplicating one of them.
        from .locations import load as load_locations

        locations = load_locations(root)
    return {model_id: artifact_truth(root, model_id, shared=shared, locations=locations) for model_id in CATALOG}


def runner_health(models_root: Path | str) -> dict[str, Any]:
    """The durable runner state, read once — no second health computation.

    Provisioning owns the health checks themselves; this only reports which
    profiles that pass already stated they own, so the panel can name a runner
    problem instead of calling it a missing model.
    """
    state = runner_read_state(Path(models_root)) or {}
    recorded = state.get("profiles") or {}
    pairs: dict[str, Mapping[str, Any]] = {}
    if isinstance(recorded, dict):
        pairs = {name: entry for name, entry in recorded.items() if isinstance(entry, Mapping)}
    elif isinstance(recorded, list):
        pairs = {
            str(entry.get("profile") or ""): entry for entry in recorded if isinstance(entry, Mapping)
        }
    return {
        "runner_version": str(state.get("runner_version") or ""),
        "profiles": {name: bool((entry or {}).get("healthy")) for name, entry in pairs.items()},
    }


def worker_profiles(model_id: str) -> tuple[str, ...]:
    """The worker profiles whose pinned contract names this model — the workflow pair.

    The runtime manifest already states which model identities each profile
    serves; readiness reads that declaration rather than restating it, so a new
    workflow needs no new rule here.
    """
    return tuple(
        name
        for name, plan in RUNNER_PROFILES.items()
        if model_id in (plan.get("models") or ())
    )


def generation_readiness(models_root: Path | str, model_id: str, *, locations: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Generation readiness: this workflow's artifacts plus a compatible worker.

    Deterministic and cheap — no network, no hashing of multi-gigabyte weights,
    no job state. It answers the readiness question only: `ready` plus the exact
    stage that blocks and the component named for it.
    """
    truth = artifact_truth(models_root, model_id, locations=locations)
    profiles = worker_profiles(model_id)
    health = runner_health(models_root)
    if truth["installed"] is None:
        # Offline verification cannot answer for this manifest, so readiness
        # refuses to answer too: saying nothing is the honest state, and whoever
        # can reach the pinned revision's metadata decides.
        return {
            "ready": None,
            "stage": STAGE_UNKNOWN,
            "path": "",
            "detail": truth["detail"],
            "model": truth,
            "profiles": profiles,
            "runner": health,
        }
    if not truth["installed"]:
        return {
            "ready": False,
            "stage": truth["stage"],
            "path": truth["path"],
            "detail": truth["detail"],
            "model": truth,
            "profiles": profiles,
            "runner": health,
        }
    if not profiles:
        return {
            "ready": False,
            "stage": STAGE_UNKNOWN,
            "path": "",
            "detail": "no worker profile declares this model, so nothing here can generate with it",
            "model": truth,
            "profiles": profiles,
            "runner": health,
        }
    healthy = tuple(name for name in profiles if health["profiles"].get(name))
    if not healthy:
        if any(name in health["profiles"] for name in profiles):
            return {
                "ready": False,
                "stage": STAGE_RUNNER_UNHEALTHY,
                "path": ", ".join(profiles),
                "detail": (
                    f"the worker for this model failed its health checks ({', '.join(profiles)}); "
                    "press Repair on the Runner card — the model's own artifacts are verified"
                ),
                "model": truth,
                "profiles": profiles,
                "runner": health,
            }
        return {
            "ready": False,
            "stage": STAGE_RUNNER_MISSING,
            "path": ", ".join(profiles),
            "detail": (
                f"no provisioned worker environment for this model ({', '.join(profiles)}); "
                "install the runner — the model's own artifacts are verified"
            ),
            "model": truth,
            "profiles": profiles,
            "runner": health,
        }
    return {
        "ready": True,
        "stage": STAGE_VERIFIED,
        "path": "",
        "detail": "",
        "model": truth,
        "profiles": healthy,
        "runner": health,
    }


def readiness_for_store(models_root: Path | str) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Artifact truth and readiness for every catalog model, in one call.

    The bridge asks once per poll window and hands both halves to the panel, so
    the panel never computes either of them itself.
    """
    truths = model_artifacts(models_root)
    return truths, {model_id: generation_readiness(models_root, model_id) for model_id in truths}


def stage_readiness(models_root: Path | str, requirements: Mapping[str, Any], *, truths: Mapping[str, Any] | None = None, locations: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """The ONE readiness answer for one workflow stage — the registry supplies the ask.

    `requirements` comes from the dependency registry (`workflow.COMPONENTS` and
    its derived profiles): which model identities implement the stage, which
    worker profiles they need, whether this build implements the capability, and
    the sizes the catalog announces for the payloads. Nothing here reads the
    registry -- the registry states requirements, this module decides readiness,
    so a stage is `ready` only when the artifacts the current pins name are
    attested, a provisioned healthy environment exists for every profile the
    stage needs, and this build implements the capability. A manifest stated only
    as a glob answers `None` (undetermined) rather than either verdict, which is
    why `verified` stays tri-state; the blockers name what a reader can act on.

    This is the only readiness decision for a stage anywhere: a card, the bridge
    snapshot and the engine all read this answer rather than recomputing one, so
    no consumer can claim a stage runs because a directory exists.

    `truths` is the same decision made once for a whole reading of the store — the
    shared per-model artifact truths a caller already evaluated for its snapshot.
    Passing them changes nothing about the decision; it only stops the same files
    from being walked again while one reading is rendered. Nothing here caches: a
    caller that hands over truths from an older reading is the caller's own
    decision, and the next reading re-evaluates from the bytes as they are now.
    """
    models = tuple(str(name) for name in requirements.get("models") or ())
    profiles = tuple(str(name) for name in requirements.get("profiles") or ())
    shared = truths if truths is not None else {}
    if locations is None and any(shared.get(model_id) is None for model_id in models):
        # Only a model the snapshot did not already answer needs the location
        # document, and it is read once for the whole stage, never once per pin.
        from .locations import load as load_locations

        locations = load_locations(models_root)
    truths = {
        model_id: dict(shared[model_id]) if shared.get(model_id) is not None
        else artifact_truth(models_root, model_id, locations=locations)
        for model_id in models
    }
    health = runner_health(models_root)
    recorded = health.get("profiles") or {}
    environments = {
        environment_name(name): {"profile": name, "healthy": bool(recorded.get(name))}
        for name in profiles
    }
    verified = (
        None
        if any(truth["installed"] is None for truth in truths.values())
        else all(truth["installed"] is True for truth in truths.values())
    )
    environments_ok = all(info["healthy"] for info in environments.values()) if environments else True
    implemented = str(requirements.get("capability") or "") == "implemented"
    ready = bool(verified) and environments_ok and implemented
    blockers: list[str] = []
    for model_id, truth in sorted(truths.items()):
        if truth["installed"] is not True and truth["installed"] is None:
            blockers.append(f"{model_id} cannot be verified offline (manifest stated as a glob)")
        elif truth["installed"] is False:
            blockers.append(str(truth["detail"]))
    for name, info in sorted(environments.items()):
        if not info["healthy"]:
            blockers.append(f"worker {info['profile']} ({name}) has no healthy provisioned environment")
    if not implemented:
        blockers.append(str(requirements.get("capability_detail") or "this build does not implement the stage"))
    on_disk = sum(int(truth.get("bytes") or 0) for truth in truths.values())
    announced = requirements.get("announced_bytes") or {}
    return {
        "component_id": str(requirements.get("component_id") or ""),
        "label": str(requirements.get("label") or ""),
        "mode": str(requirements.get("mode") or ""),
        "capability": str(requirements.get("capability") or ""),
        "capability_detail": str(requirements.get("capability_detail") or ""),
        "hardware_note": str(requirements.get("hardware_note") or ""),
        "recommended_vram_bytes": requirements.get("recommended_vram_bytes"),
        "models": truths,
        "environments": environments,
        "installed": verified,
        "verified": verified,
        "ready": ready,
        "implemented": implemented,
        "bytes_on_disk": on_disk,
        "announced_bytes": sum(float(announced.get(model_id, 0.0)) for model_id in models),
        "blockers": tuple(blockers),
    }
