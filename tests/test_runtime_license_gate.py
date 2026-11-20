"""The licensing gate refuses this deployment; nothing here bypasses it.

Romania sits inside the European Union, and the Tencent Hunyuan community
agreements exclude the EU, the United Kingdom and South Korea. The test drives
both layers - the shared decision table and the engine's own refusal - so no
caller, and no spelling trick, can turn a blocked worker into an installed one.
"""

from __future__ import annotations

import tempfile
import unittest

from sculptr import runtime
from sculptr.engine.runtime_setup import RuntimeGateError
from sculptr.runtime import eligible_profiles, license_gate, territory_of
from sculptr.runtime_manifest import PROFILES
from sculptr.transfers import IntentJournal, TransferStateJournal


class TerritoryMap(unittest.TestCase):
    def test_romanian_declaration_lands_in_the_union(self) -> None:
        self.assertEqual(territory_of("Romania"), "european-union")
        self.assertEqual(territory_of("ROMANIA"), "european-union")
        self.assertEqual(territory_of(""), "")
        self.assertEqual(territory_of("not-declared"), "")
        # An unstated country is never guessed on the user's behalf.
        self.assertEqual(territory_of("nowhere-at-all"), "nowhere-at-all")


class NoBypass(unittest.TestCase):
    def test_no_spelling_or_flag_opens_the_restricted_rule(self) -> None:
        rule = PROFILES["hunyuan"]["license_rule"]
        for declared in (
            "romania",
            "Romania",
            "european-union",
            "european union",
            "EU",
            "european-union ",
            "eu",
            "nowhere-at-all",
        ):
            for acknowledged in (False, True):
                gate = license_gate(rule, declared, acknowledged)
                self.assertFalse(gate["allowed"])
                self.assertIn(
                    gate["reason"],
                    ("territory_not_declared", "territory_excluded", "territory_unrecognized"),
                )

    def test_permissive_rule_still_needs_the_declaration(self) -> None:
        rule = PROFILES["hi3d"]["license_rule"]
        self.assertFalse(license_gate(rule, "", True)["allowed"])
        self.assertTrue(license_gate(rule, "european-union", True)["allowed"])
        self.assertFalse(license_gate(rule, "european-union", False)["allowed"])

    def test_the_gate_is_per_worker_not_per_package(self) -> None:
        eligible = eligible_profiles("nt-x86_64", "romania", True)
        self.assertFalse(eligible["hunyuan"]["gate"]["allowed"])
        self.assertEqual(eligible["hunyuan"]["gate"]["reason"], "territory_excluded")
        self.assertTrue(eligible["hi3d"]["gate"]["allowed"])


class EngineRefusal(unittest.TestCase):
    def _install(self, root: str, profiles: tuple[str, ...], territory: str, acknowledged: bool):
        installer = self._installer(root)
        return installer.provision(
            {
                "action": "runtime_install",
                "job_id": "job-1",
                "payload": {
                    "profiles": list(profiles),
                    "territory": territory,
                    "acknowledged": acknowledged,
                    "models_directory": root,
                },
            },
            lambda *args, **kwargs: None,
            lambda: False,
            lambda: False,
        )

    def _installer(self, root: str):
        from sculptr.engine.runtime_setup import RunnerInstaller

        return RunnerInstaller(
            root,
            IntentJournal(root),
            TransferStateJournal(root),
            session_id="s-1",
        )

    def test_the_engine_refuses_the_restricted_worker(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            for territory in ("romania", "european-union", "european union", ""):
                for acknowledged in (False, True):
                    with self.assertRaises(RuntimeGateError) as raised:
                        self._install(root, ("hunyuan",), territory, acknowledged)
                    error = raised.exception
                    code = getattr(raised.exception, "code", "")
                    self.assertIn(code, ("license_gate", "nothing_eligible"))
            # Nothing was provisioned: no state file exists for a refused request.
            from sculptr.runtime import read_state

            self.assertIsNone(read_state(root))

    def test_adapter_code_is_never_a_downloaded_artifact(self) -> None:
        from sculptr.runtime import journal_entries
        from sculptr.runtime_manifest import ADAPTERS

        provisioned = {entry["artifact_id"] for entry in journal_entries("nt-x86_64", ("hunyuan", "hi3d"))}
        self.assertTrue(all(name not in provisioned for name in ADAPTERS))
        self.assertTrue(any(entry["kind"] == "source_archive" for entry in journal_entries("nt-x86_64", ("hi3d",))))


if __name__ == "__main__":
    unittest.main()
