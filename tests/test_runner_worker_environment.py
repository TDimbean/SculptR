"""Behaviour, not assumption: what the launcher flags actually do in a real venv.

A temporary virtual environment (stdlib `venv`, no pip, no PyTorch, no CUDA)
carries a package that exists ONLY inside it, and the worker script directory
carries a module that exists ONLY next to the script. Every case below starts a
real child process and reads what it reports, so each rule below is an
observation, not a belief about flags.

Observed on the host CPython (recorded in .handoff/memory.md, 2026-11-20):

* the environment's own launcher resolves its own site-packages with no help --
  the env-only package imports under `-u`, under `-E -u`, and even under the
  old `-I -s -u`, so prefixing `sys.path` was never required for that half;
* disabling site INITIALIZATION (`-S`) is what hides the environment: the env-
  only package fails to import and the reported `prefix` collapses onto
  `base_prefix`;
* `-I` drops the SCRIPT DIRECTORY, so the module next to the worker script stops
  importing -- a script-based worker cannot run isolated, which is the wound the
  old code worked around;
* the host interpreter, a sibling environment, and an injected `PYTHONPATH`
  package tree each fail to import or report an identity that is not this
  environment, and all three are refused.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import venv as _venv

from sculptr.runtime import environment_isolation, environment_interpreter

PROBE_CODE = """
import json, sys, sysconfig

result = {
    "executable": sys.executable,
    "prefix": sys.prefix,
    "base_prefix": sys.base_prefix,
    "purelib": sysconfig.get_paths().get("purelib"),
    "path": [entry for entry in sys.path if entry],
}
for name in ("env_only_probe", "sibling_probe"):
    try:
        module = __import__(name)
        result[name] = getattr(module, "BUILD", "no BUILD attribute")
    except ImportError:
        result[name] = "IMPORT-FAILED"
print(json.dumps(result))
"""

ENV_ONLY_BUILD = "env-only"
SIBLING_BUILD = "next to the script"

ROOT: Path | None = None
FIXTURE: dict[str, Path] = {}


def _launcher_parts(os_name: str) -> tuple[str, str]:
    from sculptr.runtime import environment_launcher

    return environment_launcher("nt" if os_name == "nt" else "posix")


def _build_environment(label: str) -> tuple[Path, Path, Path]:
    """Create a real venv that owns one package: (root, launcher, site-packages)."""
    environment = ROOT / label
    _venv.create(str(environment), clear=True)
    directory, name = _launcher_parts(os.name)
    launcher = environment / directory / name
    if not launcher.is_file():
        raise AssertionError(f"the created venv has no launcher at {launcher}")
    discovered = subprocess.run(
        [str(launcher), "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])"],
        capture_output=True,
        text=True,
        check=True,
    )
    site_packages = Path(discovered.stdout.strip())
    package = site_packages / "env_only_probe"
    package.mkdir(parents=True, exist_ok=True)
    (package / "__init__.py").write_text(f'BUILD = "{ENV_ONLY_BUILD}"\n', encoding="utf-8")
    return environment, launcher, site_packages


def setUpModule() -> None:
    global ROOT
    ROOT = Path(tempfile.mkdtemp(prefix="sculptr-worker-environment-"))
    primary, primary_launcher, _ = _build_environment("hunyuan")
    sibling, sibling_launcher, sibling_site = _build_environment("hi3d")
    scripts = ROOT / "engine"
    scripts.mkdir(parents=True, exist_ok=True)
    (scripts / "worker_probe.py").write_text(PROBE_CODE, encoding="utf-8")
    (scripts / "sibling_probe.py").write_text(f'BUILD = "{SIBLING_BUILD}"\n', encoding="utf-8")
    FIXTURE.update(
        {
            "environment": primary,
            "launcher": primary_launcher,
            "sibling": sibling,
            "sibling_launcher": sibling_launcher,
            "sibling_site": sibling_site,
            "script": scripts / "worker_probe.py",
        }
    )


def cleanUpModule() -> None:
    if ROOT is not None:
        shutil.rmtree(ROOT, ignore_errors=True)


def _start(argv, env=None) -> dict:
    done = subprocess.run(
        [str(item) for item in argv],
        capture_output=True,
        text=True,
        env=env,
    )
    lines = [line for line in done.stdout.splitlines() if line.strip().startswith("{")]
    if not lines:
        raise AssertionError(
            f"the child reported nothing: exit {done.returncode}, stderr {done.stderr[:200]}"
        )
    return json.loads(lines[-1])


class LauncherShape(unittest.TestCase):
    def test_each_platform_keeps_exactly_one_launcher(self) -> None:
        from sculptr.runtime import environment_launcher

        self.assertEqual(environment_launcher("nt"), ("Scripts", "python.exe"))
        self.assertEqual(environment_launcher("posix"), ("bin", "python"))

    def test_a_recorded_path_is_obeyed_only_when_it_is_that_launcher(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            environment = Path(root) / "envs" / "hunyuan"
            launcher = environment / "Scripts" / "python.exe"
            launcher.parent.mkdir(parents=True, exist_ok=True)
            launcher.touch()
            self.assertEqual(
                environment_interpreter(environment, str(launcher), os_name="nt"), launcher
            )
            for label, recorded in (
                ("Blender's own interpreter", str(Path(root) / "blender" / "python.exe")),
                ("a sibling environment", str(Path(root) / "envs" / "hi3d" / "Scripts" / "python.exe")),
                ("a distribution shim", str(environment / "Lib" / "venv" / "scripts" / "nt" / "python.exe")),
                ("a relative path", "Scripts/python.exe"),
            ):
                with self.assertRaises(ValueError) as raised:
                    environment_interpreter(environment, recorded, os_name="nt")
                reason = str(raised.exception)
                self.assertTrue(
                    "not an absolute path" in reason
                    or "own launcher" in reason,
                    f"{label} refused without naming the reason: {reason}",
                )


class OwnEnvironment(unittest.TestCase):
    def test_the_environment_launcher_resolves_its_own_package(self) -> None:
        payload = _start([FIXTURE["launcher"], "-u", FIXTURE["script"]])
        self.assertEqual(payload["env_only_probe"], ENV_ONLY_BUILD)
        self.assertEqual(payload["sibling_probe"], SIBLING_BUILD)
        self.assertEqual(Path(payload["prefix"]).resolve(), FIXTURE["environment"].resolve())
        self.assertNotEqual(Path(payload["prefix"]).resolve(), Path(payload["base_prefix"]).resolve())
        self.assertEqual(Path(payload["executable"]).resolve(), FIXTURE["launcher"].resolve())
        self.assertTrue(environment_isolation(FIXTURE["environment"], payload)["ok"])

    def test_site_initialization_off_blinds_the_environment(self) -> None:
        payload = _start([FIXTURE["launcher"], "-S", "-u", FIXTURE["script"]])
        self.assertEqual(payload["env_only_probe"], "IMPORT-FAILED")
        self.assertEqual(Path(payload["prefix"]).resolve(), Path(payload["base_prefix"]).resolve())
        verdict = environment_isolation(FIXTURE["environment"], payload)
        self.assertFalse(verdict["ok"])
        self.assertIn("base interpreter", verdict["detail"])

    def test_the_isolated_flag_drops_the_script_directory(self) -> None:
        # Observed correction: -I/-s do NOT hide the environment's own packages
        # (the env-only package still imports). What -I removes is the SCRIPT
        # DIRECTORY, and the runner's backend modules live beside the worker
        # script -- so a script-based worker cannot be run isolated.
        payload = _start([FIXTURE["launcher"], "-I", "-u", FIXTURE["script"]])
        self.assertEqual(payload["env_only_probe"], ENV_ONLY_BUILD)
        self.assertEqual(payload["sibling_probe"], "IMPORT-FAILED")

    def test_the_host_interpreter_cannot_see_the_environment_package(self) -> None:
        payload = _start([sys.executable, "-u", FIXTURE["script"]])
        self.assertEqual(payload["env_only_probe"], "IMPORT-FAILED")
        self.assertEqual(Path(payload["prefix"]).resolve(), Path(payload["base_prefix"]).resolve())
        verdict = environment_isolation(FIXTURE["environment"], payload)
        self.assertFalse(verdict["ok"])
        self.assertIn("not the environment launcher", verdict["detail"])

    def test_a_sibling_environment_is_refused_as_foreign(self) -> None:
        payload = _start([FIXTURE["sibling_launcher"], "-u", FIXTURE["script"]])
        # Its own package resolves, so import success alone proves nothing: the
        # identity is what decides, and a sibling's prefix is not this one.
        self.assertEqual(payload["env_only_probe"], ENV_ONLY_BUILD)
        self.assertNotEqual(Path(payload["prefix"]).resolve(), FIXTURE["environment"].resolve())
        verdict = environment_isolation(FIXTURE["environment"], payload)
        self.assertFalse(verdict["ok"])
        self.assertIn("prefix is", verdict["detail"])

    def test_an_injected_package_tree_is_refused(self) -> None:
        # The only shape by which a foreign tree could reach a worker through the
        # launcher: PYTHONPATH. The engine's allowlist never passes it, and this
        # proves the verdict also refuses it when something else does.
        payload = _start([FIXTURE["launcher"], "-u", FIXTURE["script"]], env={"PYTHONPATH": str(FIXTURE["sibling_site"])})
        self.assertIn(str(FIXTURE["sibling_site"]), payload["path"])
        verdict = environment_isolation(FIXTURE["environment"], payload)
        self.assertFalse(verdict["ok"])
        self.assertIn("packages from outside", verdict["detail"])


if __name__ == "__main__":
    unittest.main()
