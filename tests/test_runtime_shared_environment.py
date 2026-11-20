"""Compatible workers share ONE environment; conflicting pins never merge.

Two rules are pinned here, both decided from the pins and never from a name
someone wrote:

* an environment is named by the stack it carries, so workers that agree on
  CPython, CUDA line and torch build collapse into one environment -- built,
  installed and credited once -- while workers that disagree stay apart. Today
  the pins keep Hunyuan (torch 2.5.1+cu124) and Hi3DGen (torch 2.4.0+cu124,
  whose spconv/xformers wheels are compiled against that older ABI) apart: the
  health probe refuses those wheels against another torch build, so a shared
  venv would have to carry one build for a worker that needs the other;
* removal follows the directory, so an environment several workers share is
  deleted once, named for every worker it carries, and a directory that is not
  a runner-owned environment is never touched.

Everything here runs without Blender, without uv and without a GPU: the
uninstall case works against real directories on disk.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from sculptr import runtime
from sculptr.runtime import environment_groups, environment_name, pinned_build_conflicts, read_state
from sculptr.runtime_manifest import ARTIFACTS, PROFILES
from sculptr.transfers import IntentJournal, TransferStateJournal
from sculptr.engine.runtime_setup import RunnerInstaller

HUNYUAN_STACK = "stack-cpython-3.10-cu124-torch-2.5.1"
HI3D_STACK = "stack-cpython-3.10-cu124-torch-2.4.0"


def _installer(models_root: str):
    return RunnerInstaller(
        models_root,
        IntentJournal(models_root),
        TransferStateJournal(models_root),
        session_id="s-1",
    )


def _environment(profile: str, models_root: str, stack: str) -> dict:
    directory = Path(models_root) / ".sculptr" / "runner" / "envs" / stack
    return {
        "env": stack,
        "directory": str(directory),
        "python": str(directory / "Scripts" / "python.exe"),
        "uv": str(Path(models_root) / ".sculptr" / "runner" / "bin" / "uv"),
        "base_python": str(Path(models_root) / ".sculptr" / "runner" / "python" / "python"),
    }


class StackIdentity(unittest.TestCase):
    def test_an_environment_is_named_by_its_stack(self) -> None:
        self.assertEqual(environment_name("hunyuan"), HUNYUAN_STACK)
        self.assertEqual(environment_name("hi3d"), HI3D_STACK)
        # The name carries the pins that decide the environment, so it survives
        # a re-pin of an unrelated field and moves when a pin moves.
        self.assertIn(PROFILES["hunyuan"]["cuda"], HUNYUAN_STACK)
        self.assertIn(str(PROFILES["hunyuan"]["torch"]).split("+", 1)[0], HUNYUAN_STACK)

    def test_compatible_pins_collapse_into_one_environment(self) -> None:
        # A worker that pins the Hunyuan stack exactly is compatible by the
        # declared pins, so it must land in the same environment -- proved
        # against the grouping rule, without adding a production profile.
        clone = {
            "name": "Compatible geometry worker (fixture)",
            "python": PROFILES["hunyuan"]["python"],
            "cuda": PROFILES["hunyuan"]["cuda"],
            "torch": PROFILES["hunyuan"]["torch"],
            "adapters": PROFILES["hunyuan"]["adapters"],
            "license_rule": PROFILES["hunyuan"]["license_rule"],
            "pypi_pins": PROFILES["hunyuan"]["pypi_pins"],
            "optional_pypi_pins": PROFILES["hunyuan"]["optional_pypi_pins"],
            "health_checks": PROFILES["hunyuan"]["health_checks"],
            "models": (),
            "memory_note": "fixture",
        }
        original = dict(PROFILES)
        try:
            PROFILES["fixture-compatible"] = clone
            groups = environment_groups(("hunyuan", "fixture-compatible", "hi3d"))
        finally:
            PROFILES.clear()
            PROFILES.update(original)
        self.assertEqual(sorted(groups), [HI3D_STACK, HUNYUAN_STACK])
        self.assertEqual(groups[HUNYUAN_STACK], ("hunyuan", "fixture-compatible"))
        self.assertEqual(groups[HI3D_STACK], ("hi3d",))

    def test_conflicting_pins_never_merge(self) -> None:
        groups = environment_groups(("hunyuan", "hi3d"))
        self.assertEqual(len(groups), 2)
        self.assertEqual(groups, {HUNYUAN_STACK: ("hunyuan",), HI3D_STACK: ("hi3d",)})

    def test_a_manifest_that_asks_for_two_builds_of_one_package_is_reported(self) -> None:
        one = {
            "local_path": "wheels/hi3d/torchvision-0.19.0+cu124-cp310-cp310-win_amd64.whl",
            "revision": "0.19.0+cu124",
        }
        other = {
            "local_path": "wheels/hunyuan/torchvision-0.20.1+cu124-cp310-cp310-win_amd64.whl",
            "revision": "0.20.1+cu124",
        }
        conflicts = pinned_build_conflicts((one, other))
        self.assertEqual(len(conflicts), 1)
        self.assertIn("torchvision", conflicts[0])
        self.assertIn("0.19.0+cu124", conflicts[0])
        self.assertIn("0.20.1+cu124", conflicts[0])

    def test_the_pinned_stacks_are_clean_and_a_forbidden_merge_is_reported(self) -> None:
        # Each pinned stack carries one build per distribution, so the
        # installer's refusal never fires for it; the merge the pins forbid --
        # both workers in one venv -- is exactly what it does report, naming
        # the distributions that cannot coexist.
        for platform in ARTIFACTS:
            for profiles in (("hunyuan",), ("hi3d",)):
                wheels = tuple(
                    entry
                    for entry in runtime.journal_entries(platform, profiles)
                    if entry["kind"] == "wheel"
                )
                self.assertEqual(pinned_build_conflicts(wheels), ())
            merged = tuple(
                entry
                for entry in runtime.journal_entries(platform, ("hunyuan", "hi3d"))
                if entry["kind"] == "wheel"
            )
            conflicts = pinned_build_conflicts(merged)
            self.assertEqual(len(conflicts), 2)
            self.assertIn("torch:", conflicts[0])
            self.assertIn("torchvision:", conflicts[1])


class SharedEnvironmentRemoval(unittest.TestCase):
    def test_one_shared_environment_is_removed_once_for_two_workers(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            installer = _installer(root)
            stack = HUNYUAN_STACK
            shared = {
                "hunyuan": _environment("hunyuan", root, stack),
                "hi3d": _environment("hi3d", root, stack),
            }
            # Both workers run on one stack, so both entries carry one directory.
            installer._persist(
                ("hunyuan", "hi3d"),
                shared,
                {
                    "hunyuan": {"healthy": True, "failed": (), "torch": "2.5.1+cu124"},
                    "hi3d": {"healthy": True, "failed": (), "torch": "2.5.1+cu124"},
                },
            )
            state = read_state(root)
            self.assertEqual(
                state["profiles"]["hunyuan"]["directory"],
                state["profiles"]["hi3d"]["directory"],
            )
            self.assertEqual(
                state["profiles"]["hunyuan"]["python"],
                state["profiles"]["hi3d"]["python"],
            )
            directory = Path(shared["hunyuan"]["directory"])
            directory.mkdir(parents=True)
            (directory / "Scripts").mkdir()
            (directory / "Scripts" / "python.exe").write_bytes(b"launcher")
            notices: list[str] = []
            outcome = installer.uninstall(
                lambda status, phase, message, **counts: notices.append(message),
                lambda: False,
            )
            self.assertFalse(directory.exists())
            self.assertEqual(len(notices), 1)
            self.assertIn("Hunyuan3D geometry worker", notices[0])
            self.assertIn("Hi3DGen detail-enhancement worker", notices[0])
            self.assertEqual(sorted(outcome["removed"]), ["hi3d", "hunyuan"])
            state = read_state(root)
            self.assertFalse(state["profiles"]["hunyuan"]["healthy"])
            self.assertFalse(state["profiles"]["hi3d"]["healthy"])

    def test_a_directory_that_is_not_an_environment_is_never_touched(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            installer = _installer(root)
            foreign = Path(root) / "models-keep"
            foreign.mkdir()
            (foreign / "checkpoint.bin").write_bytes(b"weights")
            installer._persist(
                ("hunyuan",),
                {"hunyuan": {"env": "somewhere-else", "directory": str(foreign),
                             "python": str(foreign / "python")}},
                {"hunyuan": {"healthy": True, "failed": ()}},
            )
            installer.uninstall(lambda *args, **counts: None, lambda: False)
            self.assertTrue(foreign.exists())
            self.assertTrue((foreign / "checkpoint.bin").is_file())
            self.assertEqual(read_state(root)["profiles"]["hunyuan"]["env"], "somewhere-else")

    def test_weights_and_caches_stay_when_an_environment_goes(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            installer = _installer(root)
            stack = HI3D_STACK
            installer._persist(
                ("hi3d",),
                {"hi3d": _environment("hi3d", root, stack)},
                {"hi3d": {"healthy": True, "failed": ()}},
            )
            directory = Path(stack)
            (installer.root / "envs" / stack).mkdir(parents=True)
            (installer.root / "cache").mkdir()
            (installer.root / "cache" / "wheels").write_bytes(b"cache")
            payload = Path(root) / "hi3d" / "checkpoint.bin"
            payload.parent.mkdir()
            payload.write_bytes(b"weights")
            installer.uninstall(lambda *args, **counts: None, lambda: False)
            self.assertFalse((installer.root / "envs" / stack).exists())
            self.assertTrue(payload.is_file())
            self.assertTrue((installer.root / "cache" / "wheels").is_file())


if __name__ == "__main__":
    unittest.main()
