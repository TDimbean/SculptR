"""Runner plan, upstream notices and status views shared by the UI and the engine.

This module owns no transport and no subprocess: it decides *what* may be
provisioned (the pinned manifest for the platform) and reports *what is
there* (the state the engine persisted). Upstream notices are attribution the
reader can look at; they authorize, gate, or block nothing. Provisioning itself
lives in ``sculptr/engine/runtime_setup.py`` so nothing heavy ever runs on
Blender's main thread.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

import json
import os
import re
from pathlib import Path

from .runtime_manifest import ARTIFACTS, LICENSES, PROFILES, RUNNER_VERSION, artifact_identity

RUNNER_DIRECTORY = "runner"
# The journal treats one provisioning transaction as a "model" so it can reuse
# the durable intent/state machinery; the name is shared with the engine, which
# imports it rather than repeating the literal.
RUNNER_MODEL_ID = "runner"
STATE_FILE = "state.json"
# Staging holds one copy of every payload next to its promoted target, so the
# disk estimate is the pinned byte total doubled, rounded up per artifact.
DISK_SLACK_MULTIPLIER = 2
# A manifest that was never checksum-pinned cannot promise a byte total; the
# installer reports those transfers separately instead of inventing a size.
UNKNOWN_SIZE_NOTE = "size not announced by the source; transferred bytes are reported separately"


def runner_root(models_root):
    """User-writable runtime root, kept outside the add-on package directory.

    The models directory arrives as text from the UI and as a path from the
    engine, so both are accepted here; a space or a non-ASCII name changes
    nothing.
    """
    return Path(str(models_root)) / ".sculptr" / RUNNER_DIRECTORY


def _license_rule(key: str) -> dict:
    return LICENSES.get(key, {})


def license_notice(rule_key: str) -> dict:
    """Attribution for one upstream notice: names, links, and the note.

    A notice states a fact about whose artifacts a pinned plan fetches; it
    decides nothing. Provisioning never waits on an acceptance, no action here
    is gated by a notice, and the text the License panel and the model cards
    already carry is what the reader sees. Upstream access controls (a gated
    repository, an authentication wall, a source that went away) belong to the
    source that serves the bytes and come back as ordinary, actionable download
    errors where the bytes are fetched.
    """
    rule = _license_rule(rule_key)
    if not rule:
        return {"license": rule_key, "license_url": None, "code_url": None, "note": ""}
    return {
        "license": rule.get("name", rule_key),
        "license_url": rule.get("url"),
        "code_url": rule.get("code_url"),
        "note": rule.get("note", ""),
    }


def venv_base_home(environment) -> Path | None:
    """The base Python build an environment was created from, per its own pyvenv.cfg.

    `home =` in `<environment>/pyvenv.cfg` names the build the environment's
    launcher resolves its standard library and DLLs through; it is read here
    verbatim so a caller can ask whether the bytes the environment depends on
    still exist, without re-deriving the rule the venv builder used.
    """
    cfg = Path(str(environment)) / "pyvenv.cfg"
    try:
        text = cfg.read_text(encoding="utf-8")
    except OSError:
        return None
    for line in text.splitlines():
        if line.strip().startswith("home") and "=" in line:
            value = line.split("=", 1)[1].strip()
            return Path(value) if value else None
    return None


def venv_base_missing(environment) -> Path | None:
    """The base home an environment cannot resolve, when its recorded home is gone.

    A virtual environment's launcher is only as alive as the build it was created
    from: a uv redirector whose `home` no longer exists answers with a short
    message and a non-zero exit (measured: 103 on Windows) before it can import
    anything -- so the question a caller must ask before launching a worker is not
    whether the launcher FILE exists (the redirector always does) but whether the
    build it points at is still on disk. Returns the missing home, or None when the
    environment resolves normally (including when no pyvenv.cfg exists, which is a
    different failure the launcher itself reports).
    """
    home = venv_base_home(environment)
    if home is None:
        return None
    directory, launcher = environment_launcher(os.name)
    if (home / directory / launcher).is_file():
        return None
    # uv records `home` as the build root itself (the directory carrying the
    # interpreter), so both spellings are accepted: a root that holds its own
    # launcher resolves, and a root that holds none cannot.
    if (home / launcher).is_file():
        return None
    return home


def environment_launcher(os_name: str) -> tuple[str, str]:
    """Where an environment keeps its own launcher, per platform."""
    return ("Scripts", "python.exe") if os_name == "nt" else ("bin", "python")


def environment_interpreter(environment, recorded: str = "", *, os_name: str | None = None) -> Path:
    """The interpreter that belongs to one provisioned environment, or refuse.

    A uv venv is reachable only through its own launcher: Windows keeps it at
    ``<environment>/Scripts/python.exe``, POSIX at ``<environment>/bin/python``.
    That launcher is what makes the environment's packages importable at all, so
    it -- and not a path handed to some other interpreter -- is the worker's
    entry point. A path read back from the persisted state is honoured ONLY when
    it is exactly that launcher: a state file naming Blender's own interpreter, a
    system python, a sibling environment, or a distribution shim (a python-build-
    standalone tree ships ``Lib/venv/scripts/nt/python.exe``, a seeding shim that
    knows no environment) is refused rather than obeyed, because running there
    would import whatever that interpreter happens to carry.
    """
    name = os_name or os.name
    directory, launcher = environment_launcher(name)
    expected = Path(str(environment)) / directory / launcher
    if not recorded:
        return expected
    candidate = Path(str(recorded))
    if not candidate.is_absolute():
        raise ValueError("the recorded interpreter is not an absolute path")
    if candidate.resolve() != expected.resolve():
        raise ValueError(
            "the recorded interpreter is not the environment's own launcher "
            f"{expected}"
        )
    return candidate


def environment_isolation(environment, payload, *, os_name: str | None = None) -> dict:
    """Whether a worker's own report proves it ran inside one environment.

    ``payload`` carries what the child printed about itself: ``executable``,
    ``prefix``, ``base_prefix`` and ``path``. The rules are what a real virtual
    environment does, observed against a temporary venv in
    ``tests/test_runner_worker_environment.py`` and not inferred from the flag
    documentation (lowercase ``-s`` only disables a user-level tree, and a
    virtual environment's own ``site-packages`` stay reachable with or without
    it, so no flag rule belongs here):

    * the child must have STARTED as this environment's launcher. That launcher
      may be a copy or a symlink of the base build -- that is how an
      environment is built -- so either spelling of the same file is accepted,
      and an interpreter that never was this launcher is not;
    * ``prefix`` must be this environment and must differ from
      ``base_prefix``. That pair is how a virtual environment identifies itself,
      and it is what a sibling environment, the base interpreter, and a site
      initialization that was switched off each fail. Import success alone
      proves nothing: a sibling resolves its own packages perfectly;
    * no package tree outside the environment may sit in the search order, which
      is what an injected ``PYTHONPATH`` or a host interpreter puts there.
    """
    root = Path(str(environment)).resolve()
    directory, launcher = environment_launcher(os_name or os.name)
    expected = root / directory / launcher
    problems: list[str] = []
    reported = Path(str(payload.get("executable") or ""))
    if not reported or not (
        reported == expected or reported.resolve() == expected.resolve()
    ):
        problems.append(
            f"ran on {reported or 'nothing reported'}, not the environment launcher {expected}"
        )
    prefix = Path(str(payload.get("prefix") or ""))
    if not prefix or prefix.resolve() != root:
        problems.append(
            f"the interpreter's own prefix is {prefix or 'not reported'}, not this environment {root}"
        )
    base = Path(str(payload.get("base_prefix") or ""))
    if prefix and base and prefix.resolve() == base.resolve():
        problems.append("prefix equals base_prefix: the base interpreter, not a virtual environment")
    foreign: list[str] = []
    for entry in payload.get("path") or ():
        candidate = Path(str(entry))
        if candidate.name != "site-packages":
            continue
        resolved = candidate.resolve()
        if resolved and not resolved.is_relative_to(root):
            foreign.append(str(candidate))
    if foreign:
        problems.append(f"import path carries packages from outside: {', '.join(foreign[:3])}")
    return {
        "ok": not problems,
        "detail": "; ".join(problems)
        if problems
        else f"launcher {expected}, prefix {root}, no foreign package trees",
    }


# A wheel file name is ``<distribution>-<version>-<abi tags>.whl``, so the
# distribution is everything before the first hyphen that opens a version:
# ``torch-2.5.1+cu124-cp310-cp310-win_amd64.whl`` -> ``torch``, and
# ``spconv_cu124-2.3.7-cp310-...`` -> ``spconv_cu124`` (the CUDA line is part
# of that distribution's own name, spelled with an underscore).
_WHEEL_DISTRIBUTION = re.compile(r"([A-Za-z][A-Za-z0-9_.]*?)-(?=\d)")


def environment_name(profile: str) -> str:
    """Name the environment a worker profile runs in, from the stack it pins.

    The name is derived and never hand-written, because an environment IS the
    stack it carries: two profiles that pin the same CPython line, the same
    CUDA line and the same torch build land in the same venv -- so that venv,
    its wheels, its PyPI pins and its uv cache are built and installed once
    instead of once per worker -- and two profiles that pin different builds
    cannot land in one venv at all. Today that keeps Hi3DGen apart on
    evidence, not on a hunch: it pins torch 2.4.0+cu124 while the Hunyuan
    workers pin 2.5.1+cu124, and its ``spconv_cu124`` 2.3.7 and xformers
    wheels are compiled against that older ABI (the health probe cross-check
    refuses them against another torch build), so one shared environment would
    force uv to pick one torch build for a worker that needs the other. A
    re-pin of any of these three values names a fresh environment rather than
    mutating one a running worker is already using.
    """
    info = PROFILES[profile]
    return f"stack-{info['python']}-{info['cuda']}-torch-{str(info['torch']).split('+', 1)[0]}"


def environment_groups(profiles: Iterable[str]) -> dict[str, tuple[str, ...]]:
    """Group the profiles that share ONE environment, keyed by environment name.

    Canonical profile order, so a panel redraw or a reconnect that submits the
    same selection in another order builds the same groups in the same order.
    """
    wanted = {str(name) for name in profiles}
    unknown = tuple(name for name in wanted if name not in PROFILES)
    if unknown:
        raise ValueError(f"No pinned worker profile(s): {', '.join(sorted(unknown))}")
    ordered = tuple(name for name in PROFILES if name in wanted)
    grouped: dict[str, list[str]] = {}
    for name in ordered:
        grouped.setdefault(environment_name(name), []).append(name)
    return {name: tuple(group) for name, group in grouped.items()}


def pinned_build_conflicts(entries: Iterable[Mapping[str, Any]]) -> tuple[str, ...]:
    """Report pinned wheels that would put two builds of one distribution in one environment.

    This is a manifest contradiction, not a condition the user can act on from
    a card: two profiles that declare the same stack cannot also pin two
    versions of the same wheel. The report names the distribution and both
    builds so the pin can be re-pinned or the workers split apart, and the
    installer asks for it BEFORE uv runs, so no environment is left half-built.
    """
    builds: dict[str, set[str]] = {}
    for entry in entries:
        target = str(entry.get("local_path") or entry.get("target") or "")
        match = _WHEEL_DISTRIBUTION.match(Path(target).name)
        if not match:
            continue
        builds.setdefault(match.group(1), set()).add(
            str(entry.get("revision") or entry.get("size") or target)
        )
    return tuple(
        f"{name}: {', '.join(sorted(values))}"
        for name, values in builds.items()
        if len(values) > 1
    )


def plan(platform: str, profile: str) -> tuple[dict[str, Any], ...]:
    """Return the artifacts one profile needs, in dependency order.

    Ordering is a topological pass over ``depends_on`` so a wheel is never
    staged before the interpreter that runs it. Artifacts already listed for
    another profile are shared objects: their identity is identical, so the
    transfer journal credits their bytes once.
    """
    artifacts = ARTIFACTS.get(platform, ())
    wanted = tuple(item for item in artifacts if profile in item["profiles"])
    by_id = {item["artifact_id"]: item for item in wanted}
    ordered: list[dict[str, Any]] = []
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(entry_id: str) -> None:
        if entry_id in visited:
            return
        if entry_id in visiting:
            raise ValueError(f"Circular dependency in manifest for {platform}/{profile}")
        visiting.add(entry_id)
        for dependency in by_id[entry_id].get("depends_on", ()):
            if dependency in by_id:
                visit(dependency)
        visiting.discard(entry_id)
        visited.add(entry_id)
        ordered.append(by_id[entry_id])

    for entry_id in by_id:
        visit(entry_id)
    return tuple(ordered)


def journal_entries(platform: str, profiles: Iterable[str]) -> tuple[dict[str, Any], ...]:
    """The pinned transfer identity for these profiles, deduplicated by artifact.

    The UI writes this into the intent journal and the engine reads it back to
    open the same logical transfer, so both sides must build it identically; the
    single place that builds it is here.
    """
    seen: set[str] = set()
    selected: list[dict[str, Any]] = []
    # Canonical profile order: a panel redraw or a reconnect may submit the same
    # selection in another order, and that must open the same durable job, not a
    # second one.
    wanted = {str(name) for name in profiles}
    ordered = tuple(name for name in PROFILES if name in wanted) + tuple(
        sorted(name for name in wanted if name not in PROFILES)
    )
    for profile in ordered:
        for entry in plan(platform, profile):
            identity = artifact_identity(entry)
            if identity in seen:
                continue
            seen.add(identity)
            selected.append(
                {
                    "local_path": entry["target"],
                    "size": int(entry.get("size") or 0),
                    "sha256": entry.get("sha256"),
                    "url": entry["url"],
                    "artifact_id": entry["artifact_id"],
                    "kind": entry["kind"],
                    "profiles": tuple(entry.get("profiles") or ()),
                    "revision": entry.get("revision"),
                    "license": entry.get("license"),
                }
            )
    return tuple(selected)


def eligible_profiles(platform: str) -> dict:
    """Which worker profiles this platform has a pinned plan for.

    Eligibility is a manifest question only: is there a pinned plan for this
    platform. Nothing about a profile waits on a statement from the user, and
    nothing here asks anything about a place. `notice` is the attribution that
    travels with the profile's artifacts -- informational, never a verdict.
    """
    result: dict[str, dict] = {}
    for name, profile in PROFILES.items():
        available = bool(platform and platform in ARTIFACTS)
        result[name] = {
            "name": profile["name"],
            "platform_available": available,
            "notice": license_notice(profile["license_rule"]),
            "memory_note": profile.get("memory_note", ""),
        }
    return result


def estimate(platform: str) -> dict:
    """Network and disk estimate for the one install action, in bytes.

    Only artifacts that are both eligible and size-pinned contribute to the
    network total; unannounced sizes are counted separately so the figure the
    UI shows is never an invented one.
    """
    network = 0
    unknown = 0
    count = 0
    seen: set[str] = set()
    for profile in PROFILES:
        for entry in plan(platform, profile):
            identity = artifact_identity(entry)
            if identity in seen:
                continue
            seen.add(identity)
            count += 1
            size = entry.get("size")
            if isinstance(size, int) and size >= 0:
                network += size
            else:
                unknown += 1
    return {
        "artifacts": count,
        "network_bytes": network,
        "unknown_sizes": unknown,
        "disk_bytes": network * DISK_SLACK_MULTIPLIER,
    }


def read_state(models_root):
    """The provisioning state the engine persisted, or None when never started."""
    path = runner_root(Path(str(models_root))) / STATE_FILE
    try:
        with path.open("r", encoding="utf-8") as handle:
            payload = json.loads(handle.read())
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def artifact_plan(platform: str, profiles: Iterable[str]) -> tuple[dict[str, Any], ...]:
    """The pinned artifacts in install order, with the text a reader can use.

    Install order matters and is not cosmetic: `plan` sequences each worker's
    dependencies first, so "artifact 2 of 4" means the same thing to the reader
    that the engine's own sequence means. Deliberately NOT `journal_entries`:
    that projection is the transfer identity, and identity keys are exactly what
    a description must never be — a description is not part of what a transfer
    *is*, and adding one there would move every durable id already on disk.
    """
    seen: set[str] = set()
    ordered: list[dict[str, Any]] = []
    for entry in _planned(platform, profiles):
        identity = artifact_identity(entry)
        if identity in seen:
            continue
        seen.add(identity)
        ordered.append(
            {
                "ordinal": len(ordered) + 1,
                "artifact_id": entry["artifact_id"],
                "kind": entry["kind"],
                "local_path": entry["target"],
                "size": int(entry.get("size") or 0),
                "profiles": tuple(entry.get("profiles") or ()),
                "label": entry.get("label", ""),
                "purpose": entry.get("purpose", ""),
            }
        )
    return tuple(ordered)


def _planned(platform: str, profiles: Iterable[str]) -> tuple[dict[str, Any], ...]:
    """Every pinned artifact for these profiles, in dependency order."""
    wanted = {str(name) for name in profiles}
    ordered_profiles = tuple(name for name in PROFILES if name in wanted) + tuple(
        sorted(name for name in wanted if name not in PROFILES)
    )
    collected: list[dict[str, Any]] = []
    for profile in ordered_profiles:
        collected.extend(plan(platform, profile))
    return tuple(collected)


def status(models_root) -> dict:
    """Aggregate runner status for the single Runner card in the UI."""
    state = read_state(models_root)
    profiles = eligible_profiles((state or {}).get("platform", ""))
    recorded = (state or {}).get("profiles") or {}
    ready = tuple(name for name, info in recorded.items() if info.get("healthy"))
    environments_present = any(
        Path(str(info.get("python") or "")).is_file() for info in recorded.values()
    )
    return {
        "version": RUNNER_VERSION,
        # The writer stamps the finish date now; a state written before it did still
        # says what it can: a version plus an interpreter that exists on disk is an
        # installed environment, and the card must not offer to download one.
        "installed": bool(
            state
            and (
                state.get("installed_at")
                or (state.get("runner_version") and environments_present)
            )
        ),
        "ready_profiles": ready,
        "profiles": profiles,
        "state": state or {},
    }


__all__ = [
    "RUNNER_DIRECTORY",
    "STATE_FILE",
    "runner_root",
    "license_notice",
    "environment_launcher",
    "environment_interpreter",
    "environment_isolation",
    "environment_name",
    "environment_groups",
    "pinned_build_conflicts",
    "plan",
    "eligible_profiles",
    "estimate",
    "read_state",
    "status",
    "artifact_plan",
]
