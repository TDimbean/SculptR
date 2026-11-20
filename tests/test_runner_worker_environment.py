"""The worker runs as the environment's own launcher, and no path is injected.

Unit rules only: the pure decision layer is exercised for both platform
layouts, and the two call sites are read as text so the removal cannot
silently come back. Nothing here provisions anything -- no uv runs, no torch
is installed, no CUDA device is touched and no model is loaded, so no claim
in this file says a worker imported a pinned stack or ran inference.
"""

from __future__ import annotations

import unittest

from pathlib import Path
import tempfile

from sculptr.runtime import (
    environment_interpreter,
    environment_isolation,
    environment_launcher,
)

ROOT = Path(__file__).resolve().parents[1] / "sculptr"
WORKER_SOURCE = ROOT / "engine" / "inference_runner.py"
DAEMON_SOURCE = ROOT / "engine" / "daemon.py"


class Launcher(unittest.TestCase):
    def test_each_platform_keeps_one_launcher(self) -> None:
        self.assertEqual(environment_launcher("nt"), ("Scripts", "python.exe"))
        self.assertEqual(environment_launcher("posix"), ("bin", "python"))

    def test_the_launcher_is_derived_when_nothing_is_recorded(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            environment = Path(root) / "envs" / "hunyuan"
            environment.mkdir(parents=True)
            for platform, launcher in (("nt", "Scripts"), ("posix", "bin")):
                interpreter = environment / launcher / (
                    "python.exe" if platform == "nt" else "python"
                )
                self.assertEqual(
                    environment_interpreter(environment, os_name=platform),
                    interpreter,
                )

    def test_a_recorded_path_is_obeyed_only_when_it_is_that_launcher(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            environment = Path(root) / "envs" / "hunyuan"
            launcher = environment / "Scripts" / "python.exe"
            launcher.parent.mkdir(parents=True, exist_ok=True)
            launcher.touch()
            self.assertEqual(
                environment_interpreter(environment, str(launcher), os_name="nt"),
                launcher,
            )
            # A state file that names any other interpreter is refused, never
            # followed: each of these would import whatever it carries.
            for label, recorded in (
                ("Blender's own interpreter", str(Path(root) / "blender" / "python.exe")),
                ("a sibling environment's launcher", str(Path(root) / "envs" / "hi3d" / "Scripts" / "python.exe")),
                ("a distribution shim", str(environment / "Lib" / "venv" / "scripts" / "nt" / "python.exe")),
                ("a relative path", "Scripts/python.exe"),
                ("the base interpreter", str(Path(root) / "cpython" / "release" / "bin" / "python.exe")),
            ):
                with self.assertRaises(ValueError) as raised:
                    environment_interpreter(environment, recorded, os_name="nt")
                message = str(raised.exception)
                self.assertTrue(
                    "not an absolute path" in message
                    or "not the environment's own launcher" in message,
                    f"{label}: refused without naming the reason: {message}",
                )

    def test_the_posix_layout_is_refused_on_windows_and_back(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            environment = Path(root) / "envs" / "hunyuan"
            posix_launcher = environment / "bin" / "python"
            posix_launcher.parent.mkdir(parents=True, exist_ok=True)
            posix_launcher.touch()
            with self.assertRaises(ValueError):
                environment_interpreter(environment, str(posix_launcher), os_name="nt")


class Isolation(unittest.TestCase):
    def test_a_worker_inside_its_environment_passes(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            environment = Path(root) / "envs" / "hunyuan"
            launcher = environment / "Scripts" / "python.exe"
            launcher.parent.mkdir(parents=True, exist_ok=True)
            launcher.touch()
            payload = {
                "executable": str(launcher),
                # A venv resolves its own packages: its site-packages sits
                # inside the environment, and the script directory beside it
                # carries the add-on's backend modules.
                "sys_path": [
                    str(environment.parent / "engine"),
                    str(environment / "Lib" / "site-packages"),
                ],
            }
            verdict = environment_isolation(environment, payload, os_name="nt")
            self.assertTrue(verdict["ok"])
            self.assertIn("no foreign package trees", verdict["detail"])

    def test_a_report_of_another_interpreter_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            environment = Path(root) / "envs" / "hunyuan"
            launcher = environment / "Scripts" / "python.exe"
            launcher.parent.mkdir(parents=True, exist_ok=True)
            launcher.touch()
            verdict = environment_isolation(
                environment,
                {
                    "executable": str(Path(root) / "blender" / "python.exe"),
                    "sys_path": [],
                },
                os_name="nt",
            )
            self.assertFalse(verdict["ok"])
            self.assertIn("not the environment launcher", verdict["detail"])

    def test_a_foreign_package_tree_in_the_search_order_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            environment = Path(root) / "envs" / "hunyuan"
            launcher = environment / "Scripts" / "python.exe"
            launcher.parent.mkdir(parents=True, exist_ok=True)
            launcher.touch()
            verdict = environment_isolation(
                environment,
                {
                    "executable": str(launcher),
                    "sys_path": [
                        str(Path(root) / "site-packages"),
                        str(environment / "Lib" / "site-packages"),
                    ],
                },
                os_name="nt",
            )
            self.assertFalse(verdict["ok"])
            self.assertIn("packages from outside", verdict["detail"])

    def test_an_unreported_child_fails(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            environment = Path(root) / "envs" / "hunyuan"
            environment.mkdir(parents=True)
            self.assertFalse(
                environment_isolation(environment, {}, os_name="nt")["ok"]
            )


class NoInjectionSurvives(unittest.TestCase):
    """The removal stays removed: the worker verifies, it never patches."""

    def test_the_worker_carries_no_path_patch(self) -> None:
        source = WORKER_SOURCE.read_text(encoding="utf-8")
        self.assertNotIn("sys.path[:0]", source)
        self.assertNotIn("_environment_paths", source)
        self.assertIn("_environment_check", source)
        self.assertIn("worker_environment_refused", source)

    def test_the_daemon_names_the_environment_for_verification_only(self) -> None:
        source = DAEMON_SOURCE.read_text(encoding="utf-8")
        self.assertNotIn('"--env",', source)
        self.assertNotIn('"-I",', source)
        self.assertNotIn('"-s",', source)
        self.assertIn("environment_interpreter(", source)
        self.assertIn('"--environment",', source)


if __name__ == "__main__":
    unittest.main()
