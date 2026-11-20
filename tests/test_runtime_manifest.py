"""Pinned provisioning manifests: plan order, shared-byte identity, honest estimates.

Nothing here touches the network: the manifest carries the digests and lengths
read from the upstream index, so the tests prove the *accounting* rules, not
that a download works.
"""

from __future__ import annotations

import unittest

from sculptr import runtime, runtime_manifest
from sculptr.runtime import (
    DISK_SLACK_MULTIPLIER,
    eligible_profiles,
    estimate,
    journal_entries,
    license_notice,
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
            values = estimate(platform)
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

    def test_the_estimate_asks_nothing_of_the_user(self) -> None:
        # An older build passed an acceptance here and reported a blocked set the
        # card drew as a reason nothing could install. Both halves are gone: the
        # estimate takes the platform alone and no profile can be blocked.
        with self.assertRaises(TypeError):
            estimate("nt-x86_64", False)
        for platform in runtime_manifest.PLATFORMS:
            self.assertNotIn("blocked_profiles", estimate(platform))


class NoticeText(unittest.TestCase):
    def test_a_notice_names_itself_and_judges_nothing(self) -> None:
        rule = "tencent-hunyuan-community"
        notice = license_notice(rule)
        self.assertEqual(notice["license"], runtime_manifest.LICENSES[rule]["name"])
        self.assertEqual(notice["license_url"], runtime_manifest.LICENSES[rule]["url"])
        for verdict in ("allowed", "reason", "message", "blocked"):
            self.assertNotIn(verdict, notice)

    def test_a_permissive_rule_still_states_itself(self) -> None:
        # The rule covers adapter CODE only; weights are registered separately
        # and no rule here can make them fetchable. The notice is still stated
        # -- attribution travels -- while deciding nothing.
        hi3d_rule = PROFILES["hi3d"]["license_rule"]
        self.assertEqual(hi3d_rule, "mit")
        notice = license_notice(hi3d_rule)
        self.assertEqual(notice["license"], runtime_manifest.LICENSES[hi3d_rule]["name"])
        self.assertNotIn("allowed", notice)

    def test_every_profile_is_offered_without_any_statement(self) -> None:
        # One installation box: every pinned worker is offered on the same click,
        # so the card never offers a per-worker licensing choice.
        eligible = eligible_profiles("nt-x86_64")
        self.assertIn("hi3d", eligible)
        self.assertIn("hunyuan", eligible)
        for info in eligible.values():
            self.assertTrue(info["platform_available"])
            self.assertNotIn("gate", info)

    def test_platform_key_matches_manifest_keys(self) -> None:
        self.assertEqual(platform_key("nt", "AMD64"), "nt-x86_64")
        self.assertEqual(platform_key("posix", "x86_64"), "posix-x86_64")


if __name__ == "__main__":
    unittest.main()
