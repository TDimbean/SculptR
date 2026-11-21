"""Health honesty: a check verifies what THIS profile promised, nothing else.

Two claims used to survive provisioning. The support probe asked a fixed
four-module question (numpy/PIL/trimesh/huggingface_hub) for every profile, so
the hi3d stack demanded a hub it never pinned -- a failure no repair can answer
-- and a profile could be called ready with pinned wheels that never landed.
The second false advertisement sat in ``inference_runner.BACKEND_MODULES``:
``repaint_texture`` resolved to the geometry module, which reads images and
writes meshes, so an action with no texture code behind it looked operational.

Everything here is hermetic: the probe children are canned at their stdout, the
adapter trees are stubs, and no uv, network or GPU runs.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch
from unittest.mock import patch

from sculptr import runtime_manifest
from sculptr.engine import inference_runner, sculptr_hunyuan_backend
from sculptr.engine.runtime_setup import (
    STATE_FILE,
    RunnerInstaller,
    _SPCONV_CODE,
    _adapter_probe_code,
    _dependency_probe_code,
    _dependency_shortfall,
    _probe_environment,
)

ADAPTER_CALL_MARK = "importlib.import_module"
DEPENDENCY_CALL_MARK = "metadata.distribution"


def _run_probe_code(code: str, distributions: dict[str, str]) -> dict:
    """Execute one generated probe with a stubbed ``importlib.metadata``.

    The real lookup would read the distributions THIS test interpreter sits in,
    which says nothing about the pinned environment, so the stub answers exactly
    the (name -> version) pairs the case wants and raises ``PackageNotFoundError``
    otherwise -- the same contract the child's own metadata lookup has, under the
    name ``importlib.metadata`` actually exports (an older stub spelled it
    ``PackageNotFound``, which is what hid the probe code's own typo).
    """

    class _PackageNotFoundError(Exception):
        pass

    class _Distribution:
        def __init__(self, version: str):
            self.version = version

    def distribution(name: str):
        if name not in distributions:
            raise _PackageNotFoundError(name)
        return _Distribution(distributions[name])

    stub = types.SimpleNamespace(
        metadata=types.SimpleNamespace(
            distribution=distribution, PackageNotFoundError=_PackageNotFoundError
        )
    )

    printed: list[str] = []
    real_json = __import__("json")

    def fake_import(name, *args, **kwargs):
        if name == "importlib":
            return stub
        if name == "json":
            return real_json
        raise ModuleNotFoundError(f"the probe asks for nothing beyond {name}")

    builtins = {
        "__import__": fake_import,
        "print": printed.append,
        "str": str,
        "type": type,
        "getattr": getattr,
        "len": len,
    }
    exec(code, {"__builtins__": builtins})
    payload: dict = {}
    for line in printed:
        if line.startswith("{") and line.endswith("}"):
            payload = json.loads(line)
    return payload


class DeclaredPins(unittest.TestCase):
    def _pins_in(self, code: str) -> list[str]:
        """Distribution names one generated probe actually carries."""
        literal = code.split("pins = ", 1)[1].split("\n", 1)[0]
        return [name for name, _ in json.loads(literal)]

    def test_hi3d_no_longer_demands_an_unpinned_hub(self):
        code = _dependency_probe_code("hi3d")
        self.assertEqual(self._pins_in(code), ["numpy", "pillow", "trimesh"])
        self.assertNotIn("huggingface_hub", code)

    def test_hunyuan_probe_carries_every_pin_it_declares(self):
        code = _dependency_probe_code("hunyuan")
        declared = [pin.split("==")[0] for pin in runtime_manifest.PROFILES["hunyuan"]["pypi_pins"]]
        self.assertEqual(self._pins_in(code), declared)
        for name in ("transformers", "pymeshlab", "safetensors"):
            self.assertIn(name, code)

    def test_a_pin_without_a_version_is_refused_not_approximated(self):
        with patch.dict(runtime_manifest.PROFILES, {"hunyuan": {"pypi_pins": ("numpy",)}}):
            with self.assertRaises(ValueError):
                _dependency_probe_code("hunyuan")

    def test_generated_probes_are_valid_python(self):
        for profile in ("hunyuan", "hi3d"):
            compile(_dependency_probe_code(profile), "<probe>", "exec")
        compile(_adapter_probe_code("hy3dshape.pipelines"), "<probe>", "exec")

    def test_absent_and_drifted_pins_are_named(self):
        code = _dependency_probe_code("hunyuan")
        payload = _run_probe_code(code, {"numpy": "1.26.4", "pillow": "11.1.0"})
        deficits, notes = _dependency_shortfall(payload)
        # Counted against what the manifest declares now, not a number frozen here:
        # a re-pinned profile (scikit-image joined the hunyuan pins on 2026-11-21)
        # must not turn a name-the-shortfall rule into a stale arithmetic claim.
        declared = len(runtime_manifest.PROFILES["hunyuan"]["pypi_pins"])
        self.assertEqual(len(deficits), declared - 1)
        self.assertIn("pillow pinned 11.0.0, this environment carries 11.1.0", deficits)
        self.assertIn("trimesh pinned 4.5.3, absent from this environment", deficits)
        self.assertNotIn("numpy pinned 1.26.4", " ".join(deficits))

    def test_optional_miss_is_reported_but_never_fakes_a_missing_pin(self):
        payload = _run_probe_code(_dependency_probe_code("hi3d"), {
            "numpy": "1.26.4",
            "pillow": "11.0.0",
            "trimesh": "4.5.3",
        })
        deficits, notes = _dependency_shortfall(payload)
        self.assertEqual(deficits, ())
        name, _, version = runtime_manifest.PROFILES["hi3d"]["optional_pypi_pins"][0].partition("==")
        self.assertEqual(notes, (f"{name} pinned {version}, not installed",))


class ProbeChildTruth(unittest.TestCase):
    """The report is built from what the child said, and a silent child is a failure."""

    def _install(self):
        return RunnerInstaller("root", None, None)

    def test_dependency_deficits_fail_by_name(self):
        payload = {
            "pins": [["numpy", "1.26.4"], ["pillow", "11.0.0"]],
            "optional": [],
            "present": {"numpy": None, "pillow": "11.0.0"},
        }
        installer = self._install()
        with patch("sculptr.engine.runtime_setup._spawn", return_value=(0, json.dumps(payload), "")):
            report = installer._probe(Path("."), "", "dependency")
        self.assertFalse(report["ok"])
        self.assertIn("numpy pinned 1.26.4, absent from this environment", report["detail"])

    def test_a_drifted_pin_is_reported_as_a_drift_not_a_miss(self):
        payload = {
            "pins": [["pillow", "11.0.0"]],
            "optional": [],
            "present": {"pillow": "11.1.0"},
        }
        installer = self._install()
        with patch("sculptr.engine.runtime_setup._spawn", return_value=(0, json.dumps(payload), "")):
            report = installer._probe(Path("."), "", "dependency")
        self.assertFalse(report["ok"])
        self.assertIn("this environment carries 11.1.0", report["detail"])

    def test_a_probe_asked_with_nothing_to_verify_can_pass(self):
        payload = {"pins": [], "optional": [], "present": {}}
        installer = self._install()
        with patch("sculptr.engine.runtime_setup._spawn", return_value=(0, json.dumps(payload), "")):
            report = installer._probe(Path("."), "", "dependency")
        self.assertFalse(report["ok"])
        self.assertIn("no pinned distributions to verify", report["detail"])

    def test_a_child_that_prints_nothing_is_never_a_pass(self):
        installer = self._install()
        with patch("sculptr.engine.runtime_setup._spawn", return_value=(0, "", "")):
            report = installer._probe(Path("."), _dependency_probe_code("hi3d"), "dependency")
        self.assertFalse(report["ok"])
        self.assertIn("no output", report["detail"])

    def test_an_adapter_that_does_not_import_fails_by_package_name(self):
        payload = {"package": "hy3dshape.pipelines", "import_error": "ImportError: transformers"}
        installer = self._install()
        with patch("sculptr.engine.runtime_setup._spawn", return_value=(0, json.dumps(payload), "")):
            report = installer._probe(Path("."), "", "adapter")
        self.assertFalse(report["ok"])
        self.assertIn("hy3dshape.pipelines does not import", report["detail"])

    def test_an_imported_adapter_reports_the_file_it_resolved(self):
        payload = {"package": "hy3dshape.pipelines", "file": "env/site-packages/hy3dshape/pipelines.py"}
        installer = self._install()
        with patch("sculptr.engine.runtime_setup._spawn", return_value=(0, json.dumps(payload), "")):
            report = installer._probe(Path("."), "", "adapter")
        self.assertTrue(report["ok"])
        self.assertIn("site-packages", report["detail"])

    def test_a_check_with_no_probe_fails_instead_of_reusing_another(self):
        installer = self._install()
        broken = dict(runtime_manifest.PROFILES["hunyuan"], health_checks=("python", "torch", "cuda", "hub"))

        def canned(interpreter, code, kind, cross=None):
            return {"ok": True, "detail": "canned", "payload": {}}

        with patch.dict(runtime_manifest.PROFILES, {"hunyuan": broken}):
            with patch.object(RunnerInstaller, "_probe", side_effect=canned):
                outcome = installer._health(
                    lambda *args, **kwargs: None,
                    {},
                    ("hunyuan",),
                    {"hunyuan": {"python": "x", "directory": "x"}},
                )
        self.assertIn("hub", outcome["hunyuan"]["failed"])
        self.assertIn("has no probe", outcome["hunyuan"]["checks"]["hub"]["detail"])


class HealthWiring(unittest.TestCase):
    def _install(self):
        return RunnerInstaller("root", None, None)

    def _environments(self, profiles: tuple[str, ...]) -> dict:
        return {profile: {"python": "x", "directory": "x"} for profile in profiles}

    def test_both_geometry_packages_are_import_proved(self):
        record: list[str] = []

        def canned(instance, interpreter, code, kind, cross=None):
            record.append(code)
            return {"ok": True, "detail": "canned"}

        with patch.object(RunnerInstaller, "_probe", new=canned):
            self._install()._health(
                lambda *args, **kwargs: None,
                {},
                ("hunyuan",),
                self._environments(("hunyuan",)),
            )
        adapter_calls = [entry for entry in record if ADAPTER_CALL_MARK in entry]
        self.assertEqual(len(adapter_calls), 2)
        self.assertIn("hy3dshape.pipelines", "".join(adapter_calls))
        self.assertIn("hy3dgen.shapegen", "".join(adapter_calls))

    def test_transferred_code_without_a_verified_contract_claims_nothing(self):
        record: list[str] = []

        def canned(instance, interpreter, code, kind, cross=None):
            record.append(code)
            return {"ok": True, "detail": "canned"}

        with patch.object(RunnerInstaller, "_probe", new=canned):
            self._install()._health(
                lambda *args, **kwargs: None,
                {},
                ("hi3d",),
                self._environments(("hi3d",)),
            )
        self.assertEqual([entry for entry in record if ADAPTER_CALL_MARK in entry], [])

    def test_a_failed_adapter_import_makes_the_profile_unhealthy(self):
        def canned(instance, interpreter, code, kind, cross=None):
            if "hy3dshape" in code:
                return {"ok": False, "detail": "adapter package hy3dshape.pipelines does not import"}
            return {"ok": True, "detail": "canned"}

        with patch.object(RunnerInstaller, "_probe", new=canned):
            outcome = self._install()._health(
                lambda *args, **kwargs: None,
                {},
                ("hunyuan",),
                self._environments(("hunyuan",)),
            )
        self.assertFalse(outcome["hunyuan"]["healthy"])
        self.assertIn("adapter:hunyuan3d-2.1", outcome["hunyuan"]["failed"])

    def test_dependency_question_is_asked_once_per_profile(self):
        record: list[str] = []

        def canned(instance, interpreter, code, kind, cross=None):
            record.append(code)
            return {"ok": True, "detail": "canned"}

        with patch.object(RunnerInstaller, "_probe", new=canned):
            self._install()._health(
                lambda *args, **kwargs: None,
                {},
                ("hunyuan", "hi3d"),
                self._environments(("hunyuan", "hi3d")),
            )
        asked = [entry for entry in record if DEPENDENCY_CALL_MARK in entry]
        self.assertEqual(len(asked), 2)
        self.assertEqual(len({entry for entry in asked}), 2)

    def test_each_profile_is_asked_about_its_own_declared_set(self):
        asked: list[str] = []

        def canned(instance, interpreter, code, kind, cross=None):
            asked.append(code)
            return {"ok": True, "detail": "canned"}

        with patch.object(RunnerInstaller, "_probe", new=canned):
            self._install()._health(
                lambda *args, **kwargs: None,
                {},
                ("hunyuan", "hi3d"),
                self._environments(("hunyuan", "hi3d")),
            )
        dependency = [code for code in asked if DEPENDENCY_CALL_MARK in code]
        self.assertEqual(len(dependency), 2)
        hi3d = [code for code in dependency if "transformers" not in code]
        self.assertEqual(len(hi3d), 1)
        self.assertNotIn("huggingface_hub", hi3d[0])
        hunyuan = [code for code in dependency if "transformers" in code]
        self.assertEqual(len(hunyuan), 1)
        self.assertIn('"transformers", "4.48.0"', hunyuan[0])


class CapabilityTable(unittest.TestCase):
    def test_only_implemented_actions_are_advertised(self):
        self.assertEqual(set(inference_runner.BACKEND_MODULES), {"generate"})
        self.assertNotIn("repaint_texture", inference_runner.BACKEND_MODULES)
        self.assertNotIn("enhance_detail", inference_runner.BACKEND_MODULES)

    def test_the_geometry_module_declares_geometry_only(self):
        self.assertEqual(set(sculptr_hunyuan_backend.CAPABILITIES), {"generate"})

    def _drive(self, action: str, declared, environment_ok: bool = False) -> tuple[int, dict]:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(str(temporary))
            request = root / "request.json"
            state = root / "state.json"
            request.write_text(
                json.dumps({"action": action, "job_id": "j", "output_directory": str(root)}),
                encoding="utf-8",
            )
            module = types.ModuleType("sculptr_hunyuan_backend")
            module.run_action = (
                lambda payload, progress: (_ for _ in ()).throw(RuntimeError("the run itself failed"))
            )
            if declared is not None:
                module.CAPABILITIES = declared
            real_check = inference_runner._environment_check
            if environment_ok:
                # The environment refusal has its own coverage in
                # tests/test_runner_worker_environment.py; here the case is about
                # the capability layer, so the launcher question is canned as
                # already answered and the stub module is what the run reaches.
                inference_runner._environment_check = lambda env: {"executable": "stub-launcher"}
            sys.modules[module.__name__] = module
            try:
                code = inference_runner.run(request, state, None)
                report = json.loads(state.read_text(encoding="utf-8"))
            finally:
                inference_runner._environment_check = real_check
                sys.modules.pop("sculptr_hunyuan_backend", None)
            return code, report

    def test_repaint_texture_cannot_reach_the_geometry_module(self):
        code, report = self._drive("repaint_texture", {"generate"})
        self.assertEqual(code, 2)
        self.assertEqual(report["error_code"], "backend_capability_refused")
        self.assertEqual(report["phase"], "capability")
        self.assertIn("repaint_texture", report["message"])
        self.assertIn("generate", report["message"])

    def test_enhance_detail_is_refused_by_name_not_by_import_mystery(self):
        code, report = self._drive("enhance_detail", {"generate"})
        self.assertEqual(code, 2)
        self.assertEqual(report["error_code"], "backend_capability_refused")
        self.assertIn("has no implementing backend", report["message"])

    def test_an_unmapped_action_is_refused_before_the_environment_is_built(self):
        # No launcher, no environment: the capability question is answerable
        # before the environment question, so an unimplemented capability is
        # refused by name instead of reading as a broken install.
        code, report = self._drive("repaint_texture", None)
        self.assertEqual(code, 2)
        self.assertEqual(report["error_code"], "backend_capability_refused")
        self.assertNotEqual(report["error_code"], "backend_unavailable")

    def test_a_module_that_declares_nothing_cannot_answer_for_an_action(self):
        code, report = self._drive("generate", None, environment_ok=True)
        self.assertEqual(code, 2)
        self.assertEqual(report["error_code"], "backend_capability_refused")
        self.assertIn("declares no capabilities", report["message"])

    def test_generate_is_still_routed_so_the_guard_is_not_a_gate(self):
        code, report = self._drive("generate", {"generate"}, environment_ok=True)
        self.assertEqual(code, 1)
        self.assertEqual(report["error_code"], "backend_failed")
        self.assertIn("the run itself failed", report["message"])


class RecheckedHealth(unittest.TestCase):
    """A persisted record is re-proved without crashing, whatever it names."""

    def test_a_record_that_names_an_interpreter_is_reproved_not_assumed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(str(temporary))
            installer = RunnerInstaller(str(root), None, None)
            installer.root.mkdir(parents=True, exist_ok=True)
            (installer.root / STATE_FILE).write_text(
                json.dumps(
                    {
                        "schema": 1,
                        "profiles": {
                            "hunyuan": {
                                "python": sys.executable,
                                "directory": "",
                                "healthy": True,
                                "failed": (),
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )
            outcome = installer.health(("hunyuan",))
        self.assertFalse(outcome["hunyuan"]["healthy"])
        self.assertIn("environment", outcome["hunyuan"]["failed"])

    def test_the_recheck_carries_the_environment_directory_it_needs(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(str(temporary))
            installer = RunnerInstaller(str(root), None, None)
            installer.root.mkdir(parents=True, exist_ok=True)
            (installer.root / STATE_FILE).write_text(
                json.dumps(
                    {
                        "schema": 1,
                        "profiles": {
                            "hunyuan": {
                                "python": sys.executable,
                                "directory": str(root),
                                "healthy": True,
                                "failed": (),
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )
            outcome = installer.health(("hunyuan",))
        self.assertFalse(outcome["hunyuan"]["healthy"])
        self.assertIn("environment", outcome["hunyuan"]["failed"])


class ProbeChildEnvironment(unittest.TestCase):
    """What a probe child starts under, and the shape of the code it runs.

    The spconv chain reached `ccimport` -> `Path.home()` and pymeshlab rewrote
    `os.environ['PATH']` at import; both needs are measured, so one case here runs
    the host interpreter as a REAL child process under the same environment -- no
    uv, no network, no GPU, but the startup itself is not canned.
    """

    def test_a_probe_child_carries_the_path_a_pinned_wheel_needs(self):
        environment = _probe_environment()
        self.assertIn("PATH", environment)
        self.assertNotIn("PYTHONPATH", {key.upper() for key in environment})
        self.assertNotIn("PYTHONHOME", {key.upper() for key in environment})
        self.assertNotIn("VIRTUAL_ENV", {key.upper() for key in environment})
        probe = subprocess.run(
            [
                sys.executable,
                "-c",
                "import os; print(len(os.environ['PATH']) > 0, "
                "'PYTHONPATH' in os.environ, 'VIRTUAL_ENV' in os.environ)",
            ],
            env=environment,
            capture_output=True,
            text=True,
        )
        self.assertEqual(probe.returncode, 0)
        path_present, python_path, virtual_env = probe.stdout.split()
        self.assertEqual(path_present, "True")
        self.assertEqual(python_path, "False")
        self.assertEqual(virtual_env, "False")

    def test_the_spconv_probe_asks_the_public_namespace_on_cuda(self):
        self.assertIn("import spconv.pytorch as spconv", _SPCONV_CODE)
        for symbol in ("SparseConvTensor", "SubMConv3d", "SparseConv3d", "SparseInverseConv3d"):
            self.assertIn(symbol, _SPCONV_CODE)
        self.assertIn('device="cuda"', _SPCONV_CODE)
        self.assertNotIn("\nimport spconv\n", f"\n{_SPCONV_CODE}")


if __name__ == "__main__":
    unittest.main()
