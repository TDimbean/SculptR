"""The persisted runner state is the contract the UI reads back.

Everything here runs without Blender and without a GPU: it checks the durable
state file itself (atomic write, refusal to trust a corrupt file, a models root
with spaces and non-ASCII names), and the two state transitions the brief calls
out: an environment that went missing reports unhealthy, and a failed upgrade
never buries an environment that is still working.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from sculptr import runtime
from sculptr.runtime import STATE_FILE, read_state, runner_root
from sculptr.runtime_manifest import PROFILES, RUNNER_VERSION
from sculptr.transfers import IntentJournal, TransferStateJournal
from sculptr.engine.runtime_setup import RunnerInstaller


def _installer(models_root: str):
    return RunnerInstaller(
        models_root,
        IntentJournal(models_root),
        TransferStateJournal(models_root),
        session_id="s-1",
    )


def _environment(profile: str, models_root: str) -> dict:
    name = PROFILES[profile]["env"]
    directory = Path(models_root) / ".sculptr" / "runner" / "envs" / name
    return {
        "env": name,
        "directory": str(directory),
        "python": str(directory / "bin" / "python"),
        "uv": str(Path(models_root) / ".sculptr" / "runner" / "bin" / "uv"),
        "base_python": str(Path(models_root) / ".sculptr" / "runner" / "python" / "python"),
    }


class StateRoundTrip(unittest.TestCase):
    def test_the_state_file_is_written_atomically(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            installer = _installer(root)
            installer._persist(
                ("hunyuan",),
                {"hunyuan": _environment("hunyuan", root)},
                {"hunyuan": {"healthy": True, "failed": (), "torch": "2.5.1+cu124",
                             "cuda": "12.4", "cuda_available": True, "device": "cuda"}},
            )
            path = runner_root(root) / STATE_FILE
            self.assertTrue(path.is_file())
            state = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(state["runner_version"], RUNNER_VERSION)
            self.assertEqual(state["schema"], 1)
            self.assertFalse(state["weights_downloaded"])
            self.assertTrue(state["profiles"]["hunyuan"]["healthy"])
            # A half-written file must never be observable: no staging leftovers.
            self.assertEqual(
                [entry.name for entry in (runner_root(root)).iterdir() if entry.suffix == ".tmp"],
                [],
            )
            self.assertEqual(read_state(root), state)

    def test_spaces_and_non_ascii_roots_round_trip(self) -> None:
        with tempfile.TemporaryDirectory(suffix=" — Ünï") as root:
            installer = _installer(root)
            installer._persist(
                ("hi3d",),
                {"hi3d": _environment("hi3d", root)},
                {"hi3d": {"healthy": True, "failed": (), "torch": "2.4.0+cu124",
                          "cuda": "12.4", "cuda_available": True, "device": "cuda"}},
            )
            state = read_state(root)
            self.assertEqual(state["runner_version"], RUNNER_VERSION)
            self.assertTrue(state["profiles"]["hi3d"]["healthy"])
            self.assertIn("hi3d", state["profiles"])

    def test_a_corrupt_state_file_is_not_trusted(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            path = runner_root(root) / STATE_FILE
            path.parent.mkdir(parents=True, exist_ok=True)
            for payload in ("{ not json at all", '{"schema": 1, "profiles": {'):
                path.write_text(payload, encoding="utf-8")
                self.assertIsNone(read_state(root))

    def test_a_missing_environment_reports_instead_of_living_on(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            installer = _installer(root)
            installer._persist(
                ("hunyuan",),
                {"hunyuan": _environment("hunyuan", root)},
                {"hunyuan": {"healthy": True, "failed": (), "torch": "2.5.1+cu124",
                             "cuda": "12.4", "cuda_available": True, "device": "cuda"}},
            )
            outcome = installer.health(("hunyuan",))
            self.assertFalse(outcome["hunyuan"]["healthy"])
            self.assertIn("environment", outcome["hunyuan"]["failed"])
            self.assertEqual(outcome["hunyuan"].get("detail"), "environment missing")
            self.assertFalse(read_state(root)["profiles"]["hunyuan"]["healthy"])

    def test_a_failed_upgrade_keeps_the_healthy_environment(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            installer = _installer(root)
            installer._persist(
                ("hunyuan",),
                {"hunyuan": _environment("hunyuan", root)},
                {"hunyuan": {"healthy": True, "failed": (), "torch": "2.5.1+cu124",
                             "cuda": "12.4", "cuda_available": True, "device": "cuda"}},
            )
            installer._persist(
                ("hi3d",),
                {"hi3d": _environment("hi3d", root)},
                {"hi3d": {"healthy": False, "failed": ("spconv",)}},
            )
            state = read_state(root)
            self.assertTrue(state["profiles"]["hunyuan"]["healthy"])
            self.assertFalse(state["profiles"]["hi3d"]["healthy"])


if __name__ == "__main__":
    unittest.main()
