"""Runner plan, eligibility and status views shared by the UI and the engine.

This module owns no transport and no subprocess: it decides *what* may be
provisioned (license/territory gate, platform manifest) and reports *what is
there* (the state the engine persisted). Provisioning itself lives in
``sculptr/engine/runtime_setup.py`` so nothing heavy ever runs on Blender's
main thread.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

import json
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


# The license speaks in territories, not countries. A user who declares a
# country must not be read as "some other place": membership is data, and the
# three territories the Hunyuan agreement excludes are enumerated here so a
# declared country resolves to the governed territory instead of slipping past
# the gate. Unknown declarations stay unknown — they are never guessed into
# either bucket.
TERRITORY_MEMBERSHIP = {
    "albania": "european-union",
    "andorra": "european-union",
    "armenia": "european-union",
    "australia": "other",
    "azerbaijan": "european-union",
    "belarus": "european-union",
    "belgium": "european-union",
    "bosnia": "european-union",
    "brazil": "other",
    "bulgaria": "european-union",
    "canada": "other",
    "china": "other",
    "croatia": "european-union",
    "cyprus": "european-union",
    "czechia": "european-union",
    "denmark": "european-union",
    "egypt": "other",
    "estonia": "european-union",
    "e-swatinis": "european-union",
    "finland": "european-union",
    "france": "european-union",
    "georgia": "european-union",
    "germany": "european-union",
    "greece": "european-union",
    "hungary": "european-union",
    "iceland": "european-union",
    "india": "other",
    "ireland": "european-union",
    "israel": "other",
    "italy": "european-union",
    "japan": "other",
    "jordan": "other",
    "kazakhstan": "european-union",
    "kosovo": "european-union",
    "latvia": "european-union",
    "lebanon": "other",
    "liechtenstein": "european-union",
    "lithuania": "european-union",
    "luxembourg": "european-union",
    "malta": "european-union",
    "mexico": "other",
    "monaco": "european-union",
    "montenegro": "european-union",
    "morocco": "other",
    "netherlands": "european-union",
    "new zealand": "other",
    "north macedonia": "european-union",
    "norway": "european-union",
    "pakistan": "other",
    "philippines": "other",
    "poland": "european-union",
    "portugal": "european-union",
    "qatar": "other",
    "republic of macedonia": "european-union",
    "romania": "european-union",
    "russia": "european-union",
    "san marino": "european-union",
    "saudi arabia": "other",
    "serbia": "european-union",
    "singapore": "other",
    "slovakia": "european-union",
    "slovenia": "european-union",
    "south africa": "other",
    "south korea": "south-korea",
    "korea, south": "south-korea",
    "south-africa": "other",
    "korea, north": "other",
    "spain": "european-union",
    "sri lanka": "other",
    "sweden": "european-union",
    "switzerland": "european-union",
    "syria": "other",
    "thailand": "other",
    "turkey": "european-union",
    "turkmenistan": "european-union",
    "ukraine": "european-union",
    "united arab emirates": "other",
    "united kingdom": "united-kingdom",
    "kingdom of great britain": "united-kingdom",
    "great britain": "united-kingdom",
    "england": "united-kingdom",
    "scotland": "united-kingdom",
    "wales": "united-kingdom",
    "united states": "other",
    "united-states": "other",
    "usa": "other",
    "uzbekistan": "other",
    "vatican city": "european-union",
    "viet nam": "other",
}


def territory_of(declared: str) -> str:
    """Normalise the territory the user declared ('' when never declared)."""
    text = str(declared or "").strip().lower()
    if not text:
        return ""
    # A declaration already naming a governed territory stays as it is.
    if text in {"european-union", "united-kingdom", "south-korea", "other", "not-declared"}:
        return "" if text == "not-declared" else text
    return TERRITORY_MEMBERSHIP.get(text, text)


def license_gate(rule_key: str, territory: str, acknowledged: bool) -> dict:
    """Decide whether one license rule permits fetching for this user.

    There is no bypass path here on purpose. An excluded territory (Romania is
    inside the European Union, which the Tencent Hunyuan community agreements
    exclude) blocks the artifact and explains why; an unknown territory blocks
    it too, because authorisation cannot be granted against an unstated
    jurisdiction.
    """
    rule = _license_rule(rule_key)
    excluded = tuple(rule.get("territories_excluded", ()))
    value = territory_of(territory)
    if not value:
        return {
            "allowed": False,
            "reason": "territory_not_declared",
            "message": (
                "This integration is gated. Declare your territory in the Runner settings "
                f"so the license rule {rule.get('name', rule_key)} can be applied to {rule_key}."
            ),
            "license": rule.get("name", rule_key),
            "license_url": rule.get("url"),
        }
    if value in excluded:
        return {
            "allowed": False,
            "reason": "territory_excluded",
            "message": (
                f"The {rule.get('name', rule_key)} does not apply in {value.replace('-', ' ')}; "
                "neither adapter code nor weights may be fetched for this deployment. "
                + rule.get("note", "")
            ).strip(),
            "license": rule.get("name", rule_key),
            "license_url": rule.get("url"),
        }
    if excluded and value not in {"european-union", "united-kingdom", "south-korea", "other"}:
        # An unrecognised spelling cannot grant rights: "european union" with a
        # space is not evidence of a permitted jurisdiction, and treating unknown
        # text as permitted would be a bypass.
        return {
            "allowed": False,
            "reason": "territory_unrecognized",
            "message": (
                f"{value!r} is not one of the jurisdictions this rule can decide "
                "(european-union, united-kingdom, south-korea, other); declare one of them "
                f"before {rule_key} is considered authorised."
            ),
            "license": rule.get("name", rule_key),
            "license_url": rule.get("url"),
        }
    if rule and not acknowledged:
        return {
            "allowed": False,
            "reason": "acknowledgement_required",
            "message": (
                f"Confirm you accept the {rule.get('name', rule_key)} before {rule_key} "
                "adapter code is installed."
            ),
            "license": rule.get("name", rule_key),
            "license_url": rule.get("url"),
        }
    return {"allowed": True, "reason": "", "message": "", "license": rule.get("name", rule_key),
            "license_url": rule.get("url")}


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


def eligible_profiles(platform: str, territory: str, acknowledged: bool) -> dict:
    """Which worker profiles may be provisioned for this user right now."""
    result: dict[str, dict] = {}
    for name, profile in PROFILES.items():
        gate = license_gate(profile["license_rule"], territory, acknowledged)
        available = bool(platform and platform in ARTIFACTS)
        result[name] = {
            "name": profile["name"],
            "platform_available": available,
            "gate": gate,
            "memory_note": profile.get("memory_note", ""),
        }
    return result


def estimate(platform: str, territory: str, acknowledged: bool) -> dict:
    """Network and disk estimate for the one install action, in bytes.

    Only artifacts that are both eligible and size-pinned contribute to the
    network total; unannounced sizes are counted separately so the figure the
    UI shows is never an invented one.
    """
    network = 0
    unknown = 0
    count = 0
    blocked: list[str] = []
    seen: set[str] = set()
    for profile in PROFILES:
        gate = license_gate(PROFILES[profile]["license_rule"], territory, acknowledged)
        if not gate["allowed"]:
            blocked.append(profile)
            continue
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
        "blocked_profiles": tuple(blocked),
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


def status(models_root, territory: str, acknowledged: bool) -> dict:
    """Aggregate runner status for the single Runner card in the UI."""
    state = read_state(models_root)
    profiles = eligible_profiles(
        (state or {}).get("platform", ""), territory, acknowledged
    )
    ready = tuple(name for name, info in (state or {}).get("ready", {}).items()
                  if info.get("healthy"))
    return {
        "version": RUNNER_VERSION,
        "installed": bool(state and state.get("installed_at")),
        "ready_profiles": ready,
        "profiles": profiles,
        "state": state or {},
        "blocked": tuple(name for name, info in profiles.items() if not info["gate"]["allowed"]),
    }


__all__ = [
    "RUNNER_DIRECTORY",
    "STATE_FILE",
    "runner_root",
    "license_gate",
    "plan",
    "eligible_profiles",
    "estimate",
    "read_state",
    "status",
]
