"""SculptR-owned storage accounting and conservative cleanup.

Two questions the panel used to answer with one number. "How much does SculptR
hold?" and "how full is the volume?" are different facts: the models folder is
user-configured, and a volume can be shared with everything else on the disk, so
a tree size read as "used of the disk" tells the reader nothing about what this
add-on owns. This module separates the two, and separates the bytes SculptR can
prove it owns from the bytes it cannot.

Ownership is derived, never assumed:

* `<models root>/.sculptr/**` is SculptR's control tree by construction.
* `<store>/<model_id>.partial/**` is one transfer's payload store, where `<store>`
  is the models root for the model channels or the runner root for provisioning.
* anything else is SculptR's only while its path matches a pinned manifest entry
  — the catalog's for the model channels, the transfer records' for whatever was
  downloaded since. Everything else is the user's: it is counted separately,
  never cleaned, never removed.

Bytes are counted once per (device, inode). uv hardlinks package archives out of
its cache into the environments, so two paths can name one body, and counting
both would claim the same bytes twice. `os.stat` supplies that key because a
Windows directory-entry cache reports no inode at all.

Nothing here deletes a file. `plan_cleanup` names candidates with a reason and a
tier; the caller applies them under the engine lock, and the automatic tier stays
deliberately narrow: only bytes conclusive on all four counts — owned,
unreferenced, inactive, disposable.
"""

from __future__ import annotations

import os
import platform
import re
import time
from pathlib import Path, PurePosixPath
from typing import Any, Iterable, Mapping, Sequence

from ..catalog import CATALOG
from ..runtime import RUNNER_MODEL_ID, runner_root, journal_entries, venv_base_home
from ..runtime_manifest import PROFILES as RUNNER_PROFILES, platform_key
from ..transfers import partial_path, pinned_from_catalog

CONTROL_DIRECTORY = ".sculptr"
PARTIAL_SUFFIX = ".partial"
PART_SUFFIX = ".part"
STAGED_SUFFIX = ".staged"
UNPACKED_SUFFIX = ".unpacked"
QUARANTINED = re.compile(r"\.part\.unverified-(?P<epoch>\d+)$")

# A file touched this recently may belong to a writer mid-chunk; no plan names
# it, whatever else the evidence says.
ACTIVE_WRITE_WINDOW_SECONDS = 15 * 60.0
# Abandoned staging is disposable only once it has aged past any plausible
# transfer in flight. Age never protects the other kinds: a resumable `.part`
# or a live transfer's `.staged` copy stays on disk whatever its age.
ABANDONED_MIN_AGE_SECONDS = 6 * 3600.0
# uv's reusable package archives: a later install can rebuild them from the same
# pinned manifest, so they belong to the manual tier, never the automatic one.
CACHE_STALE_SECONDS = 24 * 3600.0

CATEGORIES = (
    "model_weights",
    "runner_environments",
    "runner_artifacts",
    "package_cache",
    "resumable_partials",
    "staged_payloads",
    "abandoned_partials",
    "extracted_staging",
    "journals",
    "logs",
    "outputs",
    "control_state",
    "foreign",
)
OWNED_CATEGORIES = tuple(name for name in CATEGORIES if name != "foreign")

CONTROL_CATEGORY_BY_NAME = {
    "downloads": "journals",
    "jobs": "journals",
    "logs": "logs",
    "outputs": "outputs",
    "cache": "package_cache",
    "installs": "control_state",
    "session": "control_state",
}
RUNNER_CATEGORY_BY_NAME = {
    "envs": "runner_environments",
    "cache": "package_cache",
    "wheels": "runner_artifacts",
    "adapters": "runner_artifacts",
    "python": "runner_artifacts",
    "uv": "runner_artifacts",
}

# A transfer whose bytes are still reachable: the user asked for it, or the
# engine parked it mid-transfer. Both keep their saved bytes as resumable data,
# and deleting those would restart a multi-gigabyte checkpoint from zero.
INACTIVE_STATES = frozenset({"installed", "failed", "discarded"})


def transfer_inactive(record: Mapping[str, Any]) -> bool:
    """True when this transfer owes no payload bytes to any store any more.

    A completed transfer needs nothing further: its `.part` and quarantined
    copies are history, and the intent's own `requested` flag stays set for a
    model that is installed, so the state decides. A paused or parked transfer
    is the opposite — its saved part is exactly what Resume continues from — and
    a discarded one owes nothing, whether the engine or the intent wrote it.
    """
    state = str(record.get("state") or "")
    if state in INACTIVE_STATES:
        return True
    return record.get("intent_request") == "discarded"


def _stat(path: Path) -> os.stat_result:
    """Full stat for the ownership key; a dir-entry cache on Windows has no inode."""
    return os.stat(str(path))


def _identity(st: os.stat_result) -> tuple[int, int] | None:
    """(device, inode) when the filesystem reports a usable one, else None."""
    if st.st_ino and st.st_dev is not None and st.st_nlink:
        return (st.st_dev, st.st_ino)
    return None


def pinned_final_paths(models_root: Any, records: Iterable[Mapping[Any, Any]]) -> frozenset[str]:
    """Every relative path a pinned manifest claims, for ownership of finals."""
    paths: set[str] = set()
    for spec in CATALOG.values():
        for repository in pinned_from_catalog(spec):
            for rule in repository.get("files") or ():
                path = str(rule.get("path") or "")
                if path:
                    paths.add(path)
    for record in records:
        for path in (record.get("files") or {}):
            if path:
                paths.add(str(path))
        for entry in record.get("manifest") or ():
            path = str(entry.get("path") or entry.get("local_path") or "")
            if path:
                paths.add(path)
    return frozenset(paths)


def _stores(models_root: Any) -> tuple[tuple[Path, str], ...]:
    """Payload stores, each with the model id its staging directory carries.

    The models root holds one store per model channel; the runner root holds
    provisioning's, whose manifest paths are relative to the runner root.
    """
    root = Path(str(models_root))
    return ((root, ""), (runner_root(root), RUNNER_MODEL_ID))


def _relative(path: Path, root: Path) -> PurePosixPath:
    return PurePosixPath(str(path.relative_to(root)).replace("\\", "/"))


def _unpacked_archive(path: Path, store: Path) -> Path | None:
    """The pinned archive an extracted tree was unpacked from, when it is on disk.

    Extraction writes `<archive>.unpacked/` beside the archive itself, so the
    tree is a copy of something the manifest still pins. Absent the archive, the
    tree is the only copy of those bytes and nothing here may claim them.
    """
    try:
        relative = path.relative_to(store)
    except ValueError:
        return None
    parts = list(relative.parts)
    for index, part in enumerate(parts):
        if not part.endswith(UNPACKED_SUFFIX):
            continue
        parts[index] = part[: -len(UNPACKED_SUFFIX)]
        archive = store / PurePosixPath("/".join(parts[: index + 1]))
        return archive if archive.is_file() else None
    return None


def _referenced_payloads(store: Path, model_id: str, records: Sequence[Mapping[Any, Any]]) -> set[Path]:
    """The `.part` paths these transfers still own.

    A record commits an offset per manifest path, and the payload for that path
    is `partial_path(store, model_id, path)`. A quarantined copy is deliberately
    NOT included: those bytes were proven wrong and moved aside, so the transfer
    never reads them again — what protects them is the store's own liveness, not
    a reference. A path no record names is unreferenced by construction, not
    merely old.
    """
    owned: set[Path] = set()
    for record in records:
        for local_path in (record.get("files") or {}):
            try:
                owned.add(partial_path(store, model_id, str(local_path)))
            except ValueError:
                # A manifest path a transfer cannot name owns no payload here.
                continue
    return owned


def current_pins(root: Path, model_id: str) -> dict[str, tuple[str | None, int | None]] | None:
    """What this build pins for this model: payload path → (digest, size), or None.

    The two spellings of one manifest — the catalog's pinned files for a model
    channel, the runner plan's journal entries for provisioning — are reduced to
    the facts a record can be checked against. None means this build cannot state
    the manifest (an unknown model, an unpinable platform), and a record is then
    left at whatever its own state says rather than judged from thin air.
    """
    if model_id == RUNNER_MODEL_ID:
        try:
            entries = journal_entries(platform_key(os.name, platform.machine()), RUNNER_PROFILES)
        except (KeyError, ValueError):
            return None
        if not entries:
            return None
        return {
            str(entry.get("local_path") or ""): (
                str(entry["sha256"]) if entry.get("sha256") else None,
                int(entry["size"]) if isinstance(entry.get("size"), int) else None,
            )
            for entry in entries
            if entry.get("local_path")
        }
    spec = CATALOG.get(model_id)
    if spec is None:
        return None
    try:
        repositories = pinned_from_catalog(spec)
    except ValueError:
        return None
    pins: dict[str, tuple[str | None, int | None]] = {}
    for repository in repositories:
        for rule in repository.get("files") or ():
            path = str(rule.get("path") or "")
            if path:
                pins[path] = (str(rule["sha256"]) if rule.get("sha256") else None, None)
    return pins or None


def superseded(record: Mapping[str, Any], models_root: Any) -> bool:
    """True when this record's manifest is not the manifest this build pins.

    Comparison is per payload path, and it is the identity fields that answer: the
    record's own manifest spelling — the intent's pinned list when it has one, the
    state's manifest otherwise, the payload paths the state committed otherwise — is
    checked against what this build pins. A record that names a path nobody pins
    any more, or a different digest or length for a path that is pinned, belongs to
    a manifest that moved on — a re-pinned wheel, a new manifest version. Such a
    transfer cannot advance (its URLs and digests belong to a manifest nobody
    reads), and its bytes are not what the current artifact owns. A record with
    nothing to check is left alone, and a manifest that merely omits a field the
    current pins carry — an older build wrote fewer projection keys — is the same
    transfer, not a stale one, so it stays resumable.
    """
    pins = current_pins(Path(str(models_root)), str(record.get("model_id") or ""))
    if pins is None:
        return False
    spelled = [
        entry
        for entry in list(record.get("pinned") or record.get("manifest") or ())
        if isinstance(entry, Mapping)
    ]
    entries: list[Mapping[str, Any]] = []
    for nested_or_flat in spelled:
        nested = nested_or_flat.get("files")
        if isinstance(nested, (list, tuple)):
            # A model channel spells its manifest as repositories, each owning its
            # payload files; the payloads are what a record can be checked against.
            entries.extend(rule for rule in nested if isinstance(rule, Mapping))
        else:
            entries.append(nested_or_flat)
    if not entries:
        entries = [{"local_path": path} for path in (record.get("files") or {})]
    if not entries:
        return False
    for entry in entries:
        path = str(entry.get("local_path") or entry.get("path") or "")
        if not path:
            continue
        if path not in pins:
            return True
        digest, size = pins[path]
        recorded_digest = entry.get("sha256")
        if digest and recorded_digest and str(digest) != str(recorded_digest):
            return True
        recorded_size = entry.get("size")
        if size is not None and isinstance(recorded_size, int) and size != recorded_size:
            return True
    # The same path set can still hide a manifest that moved on: when the intent
    # that named the digests is already gone, the record's committed aggregate is
    # what remains, and the pinned set states one of its own. Both known and
    # disagreeing means some payload's length changed — one more spelling of the
    # fact the loop above reads, not a different rule.
    sizes = [size for _digest, size in pins.values()]
    recorded_total = record.get("total_bytes")
    if (
        all(size is not None for size in sizes)
        and sum(sizes) > 0
        and isinstance(recorded_total, int)
        and recorded_total > 0
        and recorded_total != sum(sizes)
    ):
        return True
    return False


def scan(
    models_root: Any,
    records: Iterable[Mapping[Any, Any]] | None = None,
    *,
    now: float | None = None,
) -> dict[str, Any]:
    """One walk of the models root: every category, bytes once per inode.

    `records` are the merged transfer journals — see `transfers.merged_records`.
    With none, every partial byte lands in the conservative `resumable_partials`
    category and no candidate is proposed: accounting stays honest when the
    evidence is missing, and cleanup simply finds nothing to remove.
    """
    root = Path(str(models_root))
    merged = [record for record in (records or ()) if isinstance(record, Mapping)]
    when = now if now is not None else time.time()
    finals = pinned_final_paths(root, merged)
    by_model: dict[str, list[Mapping[Any, Any]]] = {}
    for record in merged:
        by_model.setdefault(str(record.get("model_id") or ""), []).append(record)

    # Per (store, model id): are all its transfers finished, and which payload
    # paths do they still own? Both answers gate cleanup; neither is a guess.
    facts: dict[tuple[str, str], tuple[bool, set[Path]]] = {}
    for store, _store_label in _stores(root):
        if not store.is_dir():
            continue
        for model_id, mine in by_model.items():
            if model_id == RUNNER_MODEL_ID and store != runner_root(root):
                continue
            if model_id != RUNNER_MODEL_ID and store == runner_root(root):
                continue
            owing = [record for record in mine if not superseded(record, root)]
            facts[(str(store), model_id)] = (
                bool(owing) and all(transfer_inactive(record) for record in owing),
                _referenced_payloads(store, model_id, owing),
            )

    counted = {name: 0 for name in CATEGORIES}
    file_counts = {name: 0 for name in CATEGORIES}
    seen: dict[tuple[int, int], int] = {}
    shared_bytes = 0
    shared_paths = 0
    naive_bytes = 0
    candidates: list[dict[str, Any]] = []
    payload_stores: set[str] = set()

    def classify(path: Path) -> tuple[str, Path | None, str]:
        """(category, payload store, model id) for one file under the root."""
        relative = _relative(path, root)
        parts = relative.parts
        if not parts:
            return ("foreign", None, "")
        if parts[0] == CONTROL_DIRECTORY:
            inner = parts[1] if len(parts) > 1 else ""
            if inner == "runner":
                third = parts[2] if len(parts) > 2 else ""
                store = runner_root(root)
                if third.endswith(PARTIAL_SUFFIX):
                    return (_partial_category(path.name), store, RUNNER_MODEL_ID)
                if any(part.endswith(UNPACKED_SUFFIX) for part in parts):
                    return ("extracted_staging", store, RUNNER_MODEL_ID)
                return (RUNNER_CATEGORY_BY_NAME.get(third, "control_state"), None, "")
            return (CONTROL_CATEGORY_BY_NAME.get(inner, "control_state"), None, "")
        if parts[0].endswith(PARTIAL_SUFFIX):
            model_id = parts[0][: -len(PARTIAL_SUFFIX)]
            return (_partial_category(path.name), root, model_id)
        if str(relative) in finals:
            return ("model_weights", None, "")
        return ("foreign", None, "")

    def _partial_category(name: str) -> str:
        if name.endswith(PART_SUFFIX) or QUARANTINED.search(name):
            return "abandoned_partials"
        if name.endswith(STAGED_SUFFIX):
            return "staged_payloads"
        return "extracted_staging"

    def propose(
        path: Path,
        st: os.stat_result,
        category: str,
        store: Path | None,
        model_id: str,
    ) -> dict[str, Any]:
        if store is None:
            return {}
        if when - st.st_mtime < ACTIVE_WRITE_WINDOW_SECONDS:
            return {}
        age = when - st.st_mtime
        inactive, payloads = facts.get((str(store), model_id), (True, set()))
        referenced = path in payloads
        if category == "abandoned_partials":
            if referenced or not inactive or age < ABANDONED_MIN_AGE_SECONDS or st.st_nlink > 1:
                return {}
            quarantined = bool(QUARANTINED.search(path.name))
            return {
                "path": str(path),
                "bytes": st.st_size,
                "reason": (
                    "quarantined bytes of a transfer that is complete or gone"
                    if quarantined
                    else "saved part of a transfer that finished or was discarded"
                ),
                "tier": "automatic",
            }
        if category == "staged_payloads":
            if not inactive or age < ABANDONED_MIN_AGE_SECONDS:
                return {}
            if not _duplicate_of_installed_final(path, root, finals):
                return {}
            return {
                "path": str(path),
                "bytes": st.st_size,
                "reason": "verified copy that duplicates an installed artifact of the same size",
                "tier": "manual",
            }
        if category == "extracted_staging":
            # `_unpacked_archive` answers only with a pinned archive this build
            # can point at on disk; absent that file the tree is the only copy of
            # those bytes and nothing here may claim them. The check runs for
            # every store: a non-runner store used to answer with the same words
            # without ever having looked, which is the claim a cleanup report
            # cannot support.
            archive = _unpacked_archive(path, store)
            if archive is None:
                return {}
            if store != runner_root(root) and not inactive:
                return {}
            if age < ABANDONED_MIN_AGE_SECONDS:
                return {}
            return {
                "path": str(path),
                "bytes": st.st_size,
                "reason": f"staging copy whose archive {archive.name} is on disk beside it",
                "tier": "manual",
            }
        return {}

    def _duplicate_of_installed_final(path: Path, base_root: Path, finals: frozenset[str]) -> bool:
        """True when an installed final of the same name and size carries it.

        Size equality is the whole claim, and it is stated as such: no digest is
        re-read here, which is why such a candidate is never automatic.
        """
        name = path.name
        if not name.endswith(STAGED_SUFFIX):
            return False
        name = name[: -len(STAGED_SUFFIX)]
        for local in finals:
            relative = PurePosixPath(local)
            if relative.name != name:
                continue
            for final_root in (base_root, runner_root(base_root)):
                try:
                    if (final_root / relative).stat().st_size == path.stat().st_size:
                        return True
                except OSError:
                    continue
        return False

    external = _external_roots(models_root)
    for path in _walk_files(root, external):
        category, store, model_id = classify(path)
        try:
            st = _stat(path)
        except OSError:
            continue
        naive_bytes += st.st_size
        file_counts[category] += 1
        key = _identity(st)
        if key is not None:
            if key in seen:
                # One inode, credited once: the wheel cache hardlinks into the
                # worker environments, and a second path to the same bytes is not
                # more bytes on the disk. Its file count still counts, and it is
                # never a cleanup candidate either — removing one path of a pair
                # keeps the bytes, so promising to free them would be a lie.
                shared_bytes += st.st_size
                shared_paths += 1
                continue
            seen[key] = st.st_size
        counted[category] += st.st_size
        if store is not None:
            payload_stores.add(str(store))
            plan = propose(path, st, category, store, model_id)
            if plan:
                candidates.append(plan)
        elif category == "package_cache" and when - st.st_mtime >= CACHE_STALE_SECONDS:
            candidates.append(
                {
                    "path": str(path),
                    "bytes": st.st_size,
                    "reason": "uv package cache entry, rebuildable from the pinned manifest",
                    "tier": "manual",
                }
            )

    owned = sum(counted[name] for name in OWNED_CATEGORIES)
    automatic = [c for c in candidates if str(c.get("tier")) == "automatic"]
    return {
        "path": str(root),
        "scanned_at": when,
        "bytes": counted,
        "files": file_counts,
        "total_bytes": naive_bytes,
        "deduped_bytes": naive_bytes - shared_bytes,
        "sculptr_bytes": owned,
        "foreign_bytes": counted["foreign"],
        "shared_bytes": shared_bytes,
        "shared_paths": shared_paths,
        "payload_stores": sorted(payload_stores),
        "automatic_bytes": sum(int(c["bytes"]) for c in automatic),
        "automatic_files": len(automatic),
        "candidates": candidates,
    }


def _external_roots(models_root: Any) -> frozenset[str]:
    """Places outside this store the user registered, normalized for comparison."""
    from ..locations import external_paths

    return external_paths(models_root)


def _externally_owned(path: Any, external: frozenset[str]) -> bool:
    """True when a walk or a candidate answers from bytes that are not SculptR's.

    Registered external places are off-limits to removal whatever way a walk reached
    them, and a path that only exists by crossing a link or junction is not the store's
    bytes either, so it is left for the owner rather than reclaimed here.
    """
    if not external:
        return False
    real = os.path.normcase(os.path.realpath(str(path)))
    return any(real == place or real.startswith(place + os.sep) for place in external)


def _walk_files(root: Path, external: frozenset[str] = ()) -> Iterable[Path]:
    """Depth-first file walk, symlinks never followed and external places never entered."""
    stack = [root]
    while stack:
        try:
            entries = list(os.scandir(stack.pop()))
        except OSError:
            continue
        for entry in entries:
            try:
                if entry.is_dir(follow_symlinks=False):
                    directory = Path(entry.path)
                    if external and _externally_owned(directory, external):
                        # A junction inside the store can point at bytes the user
                        # owns; entering it would make cleanup able to reach them.
                        continue
                    stack.append(directory)
                elif entry.is_file(follow_symlinks=False):
                    yield Path(entry.path)
            except OSError:
                continue


def _directory_names(root: Path) -> list[str]:
    try:
        return [entry.name for entry in os.scandir(root)]
    except OSError:
        return []


def plan_cleanup(
    models_root: Any,
    records: Iterable[Mapping[Any, Any]] | None = None,
    *,
    now: float | None = None,
    live_transfer_ids: Iterable[str] = (),
    provisioning_running: bool = False,
    tier: str = "automatic",
) -> dict[str, Any]:
    """The removable bytes, with why — a plan only, it removes nothing.

    `live_transfer_ids` names transfers an engine job is writing now -- by their
    transfer id or by the model id a caller knows from the job -- and
    `provisioning_running` says a runner install holds its lock. Either protects
    that store's payload files whatever the journals claim, because the bytes are
    being moved at this moment. `tier` "automatic" keeps only the conclusive
    removals; "manual" adds the rebuildable and duplicate-artifact kinds, which
    the caller must show the user before anything acts on it.
    """
    report = scan(models_root, records, now=now)
    live = {str(identifier) for identifier in live_transfer_ids}
    # A store is addressed by the model its payload belongs to, while a caller
    # that holds a job knows the transfer id. Both spellings name the same store,
    # so both are honoured -- mapping one to the other comes from the records
    # themselves, never from a guess, and an id that matches nothing blocks
    # nothing.
    live = live | {
        str(record.get("model_id") or "")
        for record in (records or ())
        if isinstance(record, Mapping) and str(record.get("transfer_id") or "") in live
    }
    blocked = _blocked_stores(models_root, live, provisioning_running)
    # The worker environments' own bases are under work for as long as any
    # environment points at them, whether or not a transfer owns them: blocking
    # them here keeps the plan honest instead of the deletion that followed.
    protected = _venv_base_roots(models_root)
    external = _external_roots(models_root)
    wanted = {"automatic"} if tier == "automatic" else {"automatic", "manual"}
    candidates = [
        candidate
        for candidate in report["candidates"]
        if candidate.get("tier") in wanted
        and not _path_inside(candidate["path"], blocked)
        and not _path_inside(candidate["path"], protected)
        and not _externally_owned(candidate["path"], external)
    ]
    return {
        "path": report["path"],
        "scanned_at": report["scanned_at"],
        "bytes": report["bytes"],
        "files": report["files"],
        "sculptr_bytes": report["sculptr_bytes"],
        "foreign_bytes": report["foreign_bytes"],
        "shared_bytes": report["shared_bytes"],
        "shared_paths": report["shared_paths"],
        "candidates": candidates,
        "reclaimable_bytes": sum(int(candidate["bytes"]) for candidate in candidates),
        "reclaimable_files": len(candidates),
        "payload_stores": report["payload_stores"],
    }


def _venv_base_roots(models_root: Any) -> set[str]:
    """The base Python builds the provisioned environments resolve through.

    An extracted build is redundant staging only while no environment points at
    it: every provisioned venv records its base in its `pyvenv.cfg` `home =`, and
    its launcher is a redirector that exits before importing anything once that
    home is gone (measured on this store: exit 103, no worker output, no state
    file). The `extracted_staging` rule answers with the archive beside the tree
    without asking who resolves through it, which is what let a cleanup pass
    delete the live base of all three worker environments at once -- so the
    recorded homes are collected here and blocked like any store under work.
    The protection dies with the venv: remove the environment and its cfg goes
    with it, and the tree becomes reclaimable again on the next plan.
    """
    roots: set[str] = set()
    envs = runner_root(Path(str(models_root))) / "envs"
    try:
        entries = list(envs.iterdir())
    except OSError:
        return roots
    for entry in entries:
        try:
            if not entry.is_dir(follow_symlinks=False):
                continue
        except OSError:
            continue
        home = venv_base_home(entry)
        if home is not None:
            roots.add(str(home))
    return roots


def _blocked_stores(models_root: Any, live_transfer_ids: set[str], provisioning_running: bool) -> set[str]:
    """Stores whose payload bytes a live process owns right now."""
    root = Path(str(models_root))
    blocked: set[str] = set()
    for store, label in _stores(root):
        if label == RUNNER_MODEL_ID:
            # Provisioning writes anywhere under the runner root — an install in
            # flight owns every payload there, environments, cache and extraction
            # included — so one blocked store covers them all.
            if provisioning_running or RUNNER_MODEL_ID in live_transfer_ids:
                blocked.add(str(store))
            continue
        for entry_name in _directory_names(store):
            if not entry_name.endswith(PARTIAL_SUFFIX):
                continue
            model_id = entry_name[: -len(PARTIAL_SUFFIX)]
            if model_id in live_transfer_ids:
                blocked.add(str(store / entry_name))
    return blocked


def _path_inside(path: str, blocked: set[str]) -> bool:
    """True when `path` sits under one of the blocked directories."""
    try:
        candidate = Path(path)
    except (OSError, ValueError):
        return True
    for directory in blocked:
        try:
            candidate.relative_to(Path(directory))
        except (ValueError, OSError):
            continue
        return True
    return False


def apply_cleanup(
    plan: Mapping[str, Any],
    log,
    *,
    confirm: bool = True,
    tiers: tuple[str, ...] = ("automatic",),
) -> dict[str, Any]:
    """Remove the candidates whose tier the caller is allowed to act on.

    The tier filter is the caller's, not this function's guess: the automatic tier
    is what the engine may act on at startup, and the manual kinds — rebuildable
    caches and duplicate copies — only when the request carried the user's own
    confirmation, which the protocol checks and the card already showed. A plan
    that promises bytes is applied against that same promise, which is what keeps
    the panel's `could free` sentence and the numbers it later reports about the
    same request from disagreeing. Removal is per file, never per directory: an
    unknown directory is not SculptR's to delete, and a user-configured models
    folder is one of them. A file that cannot be removed is reported and left,
    and a partial removal is still a valid stop — the next plan sees what remains,
    and a pass that found nothing to remove removes nothing, which is what makes
    this idempotent.
    """
    if not confirm:
        return {"removed_files": 0, "removed_bytes": 0, "errors": [], "skipped": True}
    removed_files = 0
    removed_bytes = 0
    errors: list[str] = []
    for candidate in plan.get("candidates") or ():
        if str(candidate.get("tier")) not in tiers:
            continue
        path = Path(str(candidate.get("path") or ""))
        try:
            st = _stat(path)
        except FileNotFoundError:
            # Another pass (a second engine, or a manual click during a startup
            # pass) already took this file. Nothing was lost and nothing is owed
            # a second claim: the bytes are counted once, and an already-gone
            # file is not a failure the user needs to read about.
            log.event("storage_cleanup_race_lost", path=str(path))
            continue
        except OSError as error:
            errors.append(f"{path.name}: {error}")
            continue
        try:
            path.unlink()
        except FileNotFoundError:
            log.event("storage_cleanup_race_lost", path=str(path))
            continue
        except OSError as error:
            errors.append(f"{path.name}: {error}")
            log.event("storage_cleanup_file_failed", path=str(path), error=str(error)[:200], severity="warning")
            continue
        removed_files += 1
        removed_bytes += st.st_size
        log.event(
            "storage_cleanup_file_removed",
            path=str(path),
            bytes=st.st_size,
            reason=str(candidate.get("reason") or ""),
        )
    for directory in plan.get("payload_stores") or ():
        _prune_empty_directories(Path(str(directory)), log)
    if removed_files:
        log.event(
            "storage_cleanup_applied",
            files=removed_files,
            bytes=removed_bytes,
            errors=len(errors),
        )
    return {"removed_files": removed_files, "removed_bytes": removed_bytes, "errors": errors}


def _prune_empty_directories(store: Path, log) -> None:
    """Remove directories inside one payload store that are now empty.

    Only that store's own tree: the store itself stays while it holds anything,
    and the models root is never a candidate for removal. The control directory
    (`CONTROL_DIRECTORY`) is off-limits entirely: it is the runtime's own state,
    and a fresh engine session keeps empty `commands`/`states`/`signals`
    directories. The live store proved what the pruning used to do to them --
    `storage_cleanup_directory_removed` for `.sculptr/session/3fbb6c4c.../states`
    at 2026-11-23 21:52:06 (pid 13000), after which no engine in any later
    session wrote a shutdown acknowledgement again: the engine's state writer had
    no directory to write into, so `Stop Engine` timed out and the child was
    terminated without an exit record, its journals never paused and its
    telemetry never appeared. Emptiness is never a reason to remove a directory
    the runtime owns; only the file candidates above are.
    """
    for path, directories, _files in os.walk(str(store), topdown=False):
        current = Path(path)
        if current == store or CONTROL_DIRECTORY in current.parts:
            continue
        try:
            if os.listdir(path):
                continue
            os.rmdir(path)
            log.event("storage_cleanup_directory_removed", path=path)
        except OSError:
            continue
