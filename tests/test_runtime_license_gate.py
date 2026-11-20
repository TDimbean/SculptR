"""The notice gate refuses provisioning the user has not accepted; nothing here bypasses it.

The runner carries upstream notices rather than a policy of its own: a
restricted rule blocks until the user accepts the notice named beside it, and
the test drives both layers - the shared decision and the engine's own refusal
- so no caller, and no spelling trick, can turn an unaccepted worker into an
installed one. Nothing here looks a place up: the gate takes one boolean, so
there is no place argument left to spoof, and no notice text is restated from
the upstream source that carries it.
"""

from __future__ import annotations

import tempfile
import unittest

from sculptr import runtime
from sculptr.engine.runtime_setup import RuntimeGateError
from sculptr.runtime import eligible_profiles, license_gate
from sculptr.runtime_manifest import LICENSES, PROFILES
from sculptr.transfers import IntentJournal, TransferStateJournal


class NoticeGate(unittest.TestCase):
    def test_the_gate_takes_one_boolean_and_nothing_else(self) -> None:
        # The decision is a boolean: a place cannot be spelled, guessed or
        # defaulted into it, because there is no argument that takes one.
        rule = PROFILES["hunyuan"]["license_rule"]
        self.assertFalse(license_gate(rule, False)["allowed"])
        self.assertEqual(license_gate(rule, False)["reason"], "acknowledgement_required")
        self.assertTrue(license_gate(rule, True)["allowed"])

    def test_every_rule_needs_its_own_acceptance(self) -> None:
        for profile in PROFILES:
            rule = PROFILES[profile]["license_rule"]
            if rule not in LICENSES:
                continue
            self.assertFalse(license_gate(rule, False)["allowed"])
            self.assertEqual(license_gate(rule, False)["reason"], "acknowledgement_required")
            self.assertTrue(license_gate(rule, True)["allowed"])

    def test_the_notice_travels_with_the_refusal(self) -> None:
        rule = PROFILES["hunyuan"]["license_rule"]
        gate = license_gate(rule, False)
        self.assertEqual(gate["license"], LICENSES[rule]["name"])
        self.assertEqual(gate["license_url"], LICENSES[rule]["url"])

    def test_the_gate_is_per_worker_not_per_package(self) -> None:
        unaccepted = eligible_profiles("nt-x86_64", False)
        for profile in PROFILES:
            if PROFILES[profile]["license_rule"] in LICENSES:
                self.assertFalse(unaccepted[profile]["gate"]["allowed"])
                self.assertIn("accept", unaccepted[profile]["gate"]["message"])
        accepted = eligible_profiles("nt-x86_64", True)
        for profile in PROFILES:
            self.assertTrue(accepted[profile]["gate"]["allowed"])


class EngineRefusal(unittest.TestCase):
    def _install(self, root: str, profiles: tuple[str, ...], acknowledged: bool):
        installer = self._installer(root)
        return installer.provision(
            {
                "action": "runtime_install",
                "job_id": "job-1",
                "payload": {
                    "profiles": list(profiles),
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

    def test_the_engine_refuses_an_unaccepted_worker(self) -> None:
        # Only the unaccepted request is driven here: an accepted one would go
        # on to fetch bytes, which no test suite should ever start.
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(RuntimeGateError) as raised:
                self._install(root, ("hunyuan",), False)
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
