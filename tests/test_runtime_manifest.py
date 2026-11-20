"""Pinned provisioning manifests: plan order, shared-byte identity, honest estimates.

Nothing here touches the network: the manifest carries the digests and lengths
read from the upstream index, so the tests prove the *accounting and gating*
rules, not that a download works.
"""

from __future__ import annotations

import unittest

from sculptr import runtime, runtime_manifest
from sculptr.runtime import (
    DISK_SLACK_MULTIPLIER,
    eligible_profiles,
    estimate,
    journal_entries,
    license_gate,
    plan,
    territory_of,
)
from sculptr.runtime_manifest import ARTIFACTS, PROFILES, artifact_identity, platform_key


class PlanOrder(unittest.TestCase):
    def test_dependencies_come_first(self) -> None:
        for platform in runtime_manifest.PLATFORMS:
            for profile in PROFILES:
                ordered = plan(platform, profile)
                positions = {entry["artifact_id"]: index for index, entry in enumerate(ordered)}
                for entry in ordered:
                    for dependency in entry.get("depends_on") or ():
                        self.assertIn(dependency, positions)
                        self.assertLess(positions[dependency], positions[entry["artifact_id"]])

    def test_unknown_platform_provisions_nothing(self) -> None:
        # No artifacts means the UI shows an unsupported reason, never a partial
        # installer borrowed from another platform.
        self.assertEqual(plan("nt-arm64", "hunyuan"), ())


class SharedBytes(unittest.TestCase):
    def test_shared_artifacts_are_counted_once(self) -> None:
        for platform in runtime_manifest.PLATFORMS:
            entries = journal_entries(platform, ("hunyuan", "hi3d"))
            identities = [artifact_identity({"url": e["url"], "sha256": e.get("sha256"), "revision": e.get("revision")}) for e in entries]
            self.assertEqual(len(identities), len(set(identities)))
            ids = [entry["artifact_id"] for entry in entries]
            self.assertEqual(len(ids), len(set(ids)))

    def test_identity_matches_manifest(self) -> None:
        # The same builder feeds UI and engine, so a repeated click maps to one
        # transfer id rather than two competing installers.
        for platform in runtime_manifest.PLATFORMS:
            wanted = {entry["artifact_id"]: entry for entry in ARTIFACTS[platform]}
            for entry in journal_entries(platform, ("hunyuan", "hi3d")):
                self.assertIn(entry["artifact_id"], wanted)
                source = wanted[entry["artifact_id"]]
                self.assertEqual(entry["url"], source["url"])
                self.assertEqual(entry.get("sha256"), source.get("sha256"))


class Estimates(unittest.TestCase):
    def test_unknown_sizes_never_fake_a_percentage(self) -> None:
        for platform in runtime_manifest.PLATFORMS:
            values = estimate(platform, "united-states", True)
            known = 0
            unknown = 0
            for entry in ARTIFACTS[platform]:
                if not any(name in (entry.get("profiles") or ()) for name in PROFILES):
                    continue
                if entry.get("size") is None:
                    unknown += 1
                else:
                    known += int(entry["size"])
            self.assertEqual(values["network_bytes"], known)
            self.assertEqual(values["disk_bytes"], DISK_SLACK_MULTIPLIER * known)
            self.assertEqual(values["unknown_sizes"], unknown)

    def test_blocked_profile_shows_instead_of_installing(self) -> None:
        blocked = estimate("nt-x86_64", "romanian-region", False)
        self.assertTrue(blocked["blocked_profiles"])


class Territory(unittest.TestCase):
    def test_territory_maps_the_union(self) -> None:
        self.assertEqual(territory_of("romania"), "european-union")
        self.assertEqual(territory_of(""), "")
        self.assertEqual(territory_of("nonsense"), "nonsense")

    def test_gate_refuses_without_anything_being_guessed(self) -> None:
        rule = "tencent-hunyuan-community"
        undeclared = license_gate(rule, "", False)
        self.assertFalse(undeclared["allowed"])
        self.assertEqual(undeclared["reason"], "territory_not_declared")
        excluded = license_gate(rule, "european-union", True)
        self.assertFalse(excluded["allowed"])
        self.assertEqual(excluded["reason"], "territory_excluded")
        unacknowledged = license_gate(rule, "united-states", False)
        self.assertFalse(unacknowledged["allowed"])
        self.assertEqual(unacknowledged["reason"], "acknowledgement_required")
        self.assertTrue(license_gate(rule, "united-states", True)["allowed"])

    def test_permissive_code_license_never_grants_weight_rights(self) -> None:
        # The gate covers adapter CODE only; weights are registered separately
        # and this rule can never make them fetchable. What the gate does prove
        # is that a permissive rule is never territory-blocked, while the user
        # still has to accept the stated terms.
        hi3d_rule = PROFILES["hi3d"]["license_rule"]
        self.assertEqual(hi3d_rule, "mit")
        unacknowledged = license_gate(hi3d_rule, "european-union", False)
        self.assertFalse(unacknowledged["allowed"])
        self.assertEqual(unacknowledged["reason"], "acknowledgement_required")
        self.assertTrue(license_gate(hi3d_rule, "european-union", True)["allowed"])

    def test_territory_blocks_only_the_blocked_profile(self) -> None:
        eligible = eligible_profiles("nt-x86_64", "european-union", True)
        self.assertIn("hi3d", eligible)
        self.assertIn("hunyuan", eligible)
        self.assertTrue(eligible["hi3d"]["gate"]["allowed"])
        self.assertFalse(eligible["hunyuan"]["gate"]["allowed"])
        self.assertEqual(eligible["hunyuan"]["gate"]["reason"], "territory_excluded")

    def test_platform_key_matches_manifest_keys(self) -> None:
        self.assertEqual(platform_key("nt", "AMD64"), "nt-x86_64")
        self.assertEqual(platform_key("posix", "x86_64"), "posix-x86_64")


if __name__ == "__main__":
    unittest.main()
