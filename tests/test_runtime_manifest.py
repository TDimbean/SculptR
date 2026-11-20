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
            values = estimate(platform, True)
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
        blocked = estimate("nt-x86_64", False)
        self.assertTrue(blocked["blocked_profiles"])


class NoticeGate(unittest.TestCase):
    def test_gate_refuses_until_the_notice_is_accepted(self) -> None:
        rule = "tencent-hunyuan-community"
        unaccepted = license_gate(rule, False)
        self.assertFalse(unaccepted["allowed"])
        self.assertEqual(unaccepted["reason"], "acknowledgement_required")
        self.assertIn("accept", unaccepted["message"])
        self.assertTrue(license_gate(rule, True)["allowed"])

    def test_permissive_code_license_never_grants_weight_rights(self) -> None:
        # The rule covers adapter CODE only; weights are registered separately
        # and no rule here can make them fetchable. What this proves is that
        # even a permissive notice still needs the user's own acceptance.
        hi3d_rule = PROFILES["hi3d"]["license_rule"]
        self.assertEqual(hi3d_rule, "mit")
        unaccepted = license_gate(hi3d_rule, False)
        self.assertFalse(unaccepted["allowed"])
        self.assertEqual(unaccepted["reason"], "acknowledgement_required")
        self.assertTrue(license_gate(hi3d_rule, True)["allowed"])

    def test_one_acceptance_opens_every_eligible_profile(self) -> None:
        # One installation box: the same acceptance opens every worker whose
        # rule exists, so the card never offers a per-worker licensing choice.
        eligible = eligible_profiles("nt-x86_64", True)
        self.assertIn("hi3d", eligible)
        self.assertIn("hunyuan", eligible)
        self.assertTrue(all(info["gate"]["allowed"] for info in eligible.values()))

    def test_platform_key_matches_manifest_keys(self) -> None:
        self.assertEqual(platform_key("nt", "AMD64"), "nt-x86_64")
        self.assertEqual(platform_key("posix", "x86_64"), "posix-x86_64")


if __name__ == "__main__":
    unittest.main()
