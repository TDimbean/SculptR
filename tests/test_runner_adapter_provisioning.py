"""Adapter code becomes importable inside the environment, not beside it.

An unpacked archive is a payload on disk, not importable Python: the worker
resolves packages through the environment it was launched from, and the
isolation health check refuses any search path that reaches a tree outside it.
So the pinned geometry code has to be COPIED out of the verified unpacked
archive and into that environment's own site-packages -- which is also what
removes the need for upstream's own sys.path insert.

Everything here is hermetic: the unpacked trees are built from the member
contract the manifest states for each pinned revision, so the tests exercise
the install rules, not a download. Network, uv and a GPU stay out.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from sculptr import catalog, runtime, runtime_manifest
from sculptr.engine import sculptr_hunyuan_backend
from sculptr.engine.runtime_setup import (
    RuntimeSetupError,
    RunnerInstaller,
    _OS_LOCATION_KEYS,
    _child_environment,
)
from sculptr.runtime import journal_entries
from sculptr.transfers import IntentJournal, TransferStateJournal

HUNYUAN_STACK = "stack-cpython-3.10-cu124-torch-2.5.1"


def _installer(models_root: str):
    return RunnerInstaller(
        models_root,
        IntentJournal(models_root),
        TransferStateJournal(models_root),
        session_id="s-1",
    )


def _runner_root(models_root: str) -> Path:
    return Path(models_root) / ".sculptr" / "runner"


def _unpacked(models_root: str, local_path: str) -> Path:
    """The payload directory provisioning unpacks a source archive into."""
    return Path(str(_runner_root(models_root) / local_path) + ".unpacked")


def _build_tree(base: Path, members) -> None:
    """Materialize the member contract upstream's own __init__.py states."""
    for member in members:
        target = base / member
        if member.endswith(".py"):
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("# pinned upstream member\n", encoding="utf-8")
        else:
            target.mkdir(parents=True, exist_ok=True)
            (target / "__init__.py").write_text("# package\n", encoding="utf-8")


def _manifest(platform: str) -> list[dict]:
    """The production entry shape, built by the same builder UI and engine use."""
    return [entry for entry in journal_entries(platform, ("hunyuan",))]


def _site_dir(env_dir: Path) -> Path:
    """Where this platform's venv keeps importable code -- the layout `_site_of` obeys.

    `<env>/site-packages` is not a layout a real environment has: a Windows venv
    keeps its packages under `Lib/site-packages` and a POSIX venv under
    `lib/pythonX.Y/site-packages`, so a fake tree built at the plain name would
    prove only that the copy rule ran, not that the environment can import.
    """
    if os.name == "nt":
        return env_dir / "Lib" / "site-packages"
    return env_dir / "lib" / "python3.10" / "site-packages"


class InstallRules(unittest.TestCase):
    def _prepare(self, models_root: str, platform: str) -> Path:
        env_dir = _runner_root(models_root) / "envs" / HUNYUAN_STACK
        _site_dir(env_dir).mkdir(parents=True, exist_ok=True)
        for entry in _manifest(platform):
            if entry.get("kind") != "source_archive":
                continue
            adapter = runtime_manifest.ADAPTERS[entry["artifact_id"].removesuffix("-source")]
            _build_tree(_unpacked(models_root, entry["local_path"]), adapter["members"])
        return env_dir

    def test_both_geometry_packages_land_in_the_environment(self) -> None:
        with tempfile.TemporaryDirectory() as models_root:
            platform = "nt-x86_64"
            installer = _installer(models_root)
            env_dir = self._prepare(models_root, platform)
            events: list[tuple[str, str]] = []
            installer._log_event = lambda kind, **fields: events.append(
                (kind, str(fields.get("adapter", "")))
            )
            installer._install_adapters(
                lambda *three: None,
                {"record": {"manifest": _manifest(platform)}},
                ("hunyuan",),
                env_dir,
            )
            site = _site_dir(env_dir)
            # 2.1's package is the INNER directory of the repository, installed
            # under the plain importable name; the outer namespace directory
            # stays out, so nothing is nested that would need a sys.path fix.
            self.assertTrue((site / "hy3dshape" / "pipelines.py").is_file())
            self.assertFalse((site / "hy3dshape" / "hy3dshape").is_dir())
            # 2.0's shape code plus the parent package's own __init__.py; the
            # texture/paste code and the onnxruntime background route stay out.
            self.assertTrue((site / "hy3dgen" / "shapegen" / "pipelines.py").is_file())
            self.assertTrue((site / "hy3dgen" / "__init__.py").is_file())
            for absent in ("texgen", "text2image.py", "rembg.py"):
                self.assertFalse((site / "hy3dgen" / absent).exists())
            for code in runtime_manifest.PROFILES["hunyuan"]["adapters"]:
                self.assertTrue((site / f".sculptr-adapter-{code}").is_file())
            self.assertEqual(
                sorted(events),
                [
                    ("adapter_code_installed", code)
                    for code in sorted(runtime_manifest.PROFILES["hunyuan"]["adapters"])
                ],
            )

    def test_a_tree_wrapped_in_its_repository_directory_is_installed_from_there(self) -> None:
        # Measured on the real pinned routes: a codeload tarball wraps the whole
        # repository in one directory named `<repo>-<revision>/`, which the member
        # contract does not name and cannot, since the name carries the revision.
        # Refusing at the contract level was the real fault; the install has to
        # read the members where they sit, at either level.
        with tempfile.TemporaryDirectory() as models_root:
            platform = "nt-x86_64"
            installer = _installer(models_root)
            env_dir = _runner_root(models_root) / "envs" / HUNYUAN_STACK
            _site_dir(env_dir).mkdir(parents=True, exist_ok=True)
            entries = _manifest(platform)
            for entry in entries:
                if entry.get("kind") != "source_archive":
                    continue
                adapter = runtime_manifest.ADAPTERS[entry["artifact_id"].removesuffix("-source")]
                wrap = f"{entry['artifact_id'].rsplit('-', 1)[0]}-{entry['revision'][:12]}"
                _build_tree(_unpacked(models_root, entry["local_path"]) / wrap, adapter["members"])
            installer._install_adapters(
                lambda *three: None, {"record": {"manifest": entries}}, ("hunyuan",), env_dir
            )
            site = _site_dir(env_dir)
            self.assertTrue((site / "hy3dshape" / "pipelines.py").is_file())
            self.assertTrue((site / "hy3dgen" / "shapegen" / "pipelines.py").is_file())
            for code in runtime_manifest.PROFILES["hunyuan"]["adapters"]:
                self.assertTrue((site / f".sculptr-adapter-{code}").is_file())

    def test_second_pass_never_rewrites_the_environment(self) -> None:
        with tempfile.TemporaryDirectory() as models_root:
            platform = "nt-x86_64"
            installer = _installer(models_root)
            env_dir = self._prepare(models_root, platform)
            holder = {"record": {"manifest": _manifest(platform)}}
            installer._install_adapters(lambda *three: None, holder, ("hunyuan",), env_dir)
            site = _site_dir(env_dir)
            installed = site / "hy3dshape" / "pipelines.py"
            first = installed.read_text(encoding="utf-8")
            # A later repair pass finds the marker and leaves the environment
            # alone: changing the unpacked tree afterwards must not be copied
            # back over what the first pass installed.
            source = next(
                _unpacked(models_root, entry["local_path"])
                for entry in _manifest(platform)
                if entry["kind"] == "source_archive" and entry["artifact_id"].endswith("2.1-source")
            )
            (source / "hy3dshape" / "hy3dshape" / "pipelines.py").write_text(
                "# replaced afterwards\n", encoding="utf-8"
            )
            installer._install_adapters(lambda *three: None, holder, ("hunyuan",), env_dir)
            self.assertEqual(installed.read_text(encoding="utf-8"), first)

    def test_a_tree_that_lost_a_member_is_refused_by_name(self) -> None:
        # The member list is what upstream's own __init__.py relative-imports at
        # the pinned revision: without this gate the worker would get a package
        # whose import fails, reported as an inference mystery.
        with tempfile.TemporaryDirectory() as models_root:
            platform = "posix-x86_64"
            installer = _installer(models_root)
            env_dir = self._prepare(models_root, platform)
            entry = next(
                item
                for item in _manifest(platform)
                if item["artifact_id"] == "hunyuan3d-2.1-source"
            )
            (
                _unpacked(models_root, entry["local_path"])
                / "hy3dshape"
                / "hy3dshape"
                / "pipelines.py"
            ).unlink()
            with self.assertRaises(RuntimeSetupError) as error:
                installer._install_adapters(
                    lambda *three: None,
                    {"record": {"manifest": _manifest(platform)}},
                    ("hunyuan",),
                    env_dir,
                )
            self.assertEqual(error.exception.code, "adapter_tree_incomplete")
            self.assertIn("hy3dshape/hy3dshape/pipelines.py", error.exception.message)
            self.assertEqual(error.exception.artifact, "hunyuan3d-2.1")

    def test_code_without_a_pinned_contract_stays_unpacked_only(self) -> None:
        # Nothing verified names which directory of Hi3DGen the enhance worker
        # imports, so no import path is invented; the archive stays where the
        # manifest put it and the environment gains nothing.
        with tempfile.TemporaryDirectory() as models_root:
            platform = "nt-x86_64"
            installer = _installer(models_root)
            env_dir = _runner_root(models_root) / "envs" / "stack-hi3d"
            _site_dir(env_dir).mkdir(parents=True, exist_ok=True)
            entries = [entry for entry in journal_entries(platform, ("hi3d",))]
            events: list[str] = []
            installer._log_event = lambda kind, **fields: events.append(
                f"{kind}:{fields.get('adapter', '')}"
            )
            installer._install_adapters(
                lambda *three: None,
                {"record": {"manifest": entries}},
                ("hi3d",),
                env_dir,
            )
            self.assertEqual(events, ["adapter_unpack_only:hi3dgen"])
            self.assertEqual(sorted(_site_dir(env_dir).iterdir()), [])

    def test_adapter_never_transferred_is_refused_actionably(self) -> None:
        with tempfile.TemporaryDirectory() as models_root:
            platform = "nt-x86_64"
            installer = _installer(models_root)
            env_dir = _runner_root(models_root) / "envs" / HUNYUAN_STACK
            _site_dir(env_dir).mkdir(parents=True, exist_ok=True)
            entries = tuple(
                entry for entry in _manifest(platform) if entry["kind"] != "source_archive"
            )
            with self.assertRaises(RuntimeSetupError) as error:
                installer._install_adapters(
                    lambda *three: None,
                    {"record": {"manifest": entries}},
                    ("hunyuan",),
                    env_dir,
                )
            self.assertEqual(error.exception.code, "adapter_not_provisioned")
            self.assertIn("Repair", error.exception.message)


class ManifestShape(unittest.TestCase):
    def test_both_archives_are_pinned_on_every_platform(self) -> None:
        for platform in runtime_manifest.PLATFORMS:
            pinned = runtime_manifest.ARTIFACTS[platform]
            interpreters = {entry["artifact_id"] for entry in pinned if entry["kind"] == "python"}
            codes = runtime_manifest.PROFILES["hunyuan"]["adapters"]
            entries = [
                entry
                for entry in pinned
                if entry["kind"] == "source_archive" and entry["profiles"] == ("hunyuan",)
            ]
            self.assertEqual(
                sorted(entry["artifact_id"] for entry in entries),
                sorted(f"{code}-source" for code in codes),
            )
            for entry in entries:
                code = entry["artifact_id"].removesuffix("-source")
                self.assertEqual(entry["revision"], runtime_manifest.ADAPTERS[code]["revision"])
                self.assertTrue(set(entry["depends_on"]) <= interpreters)
                self.assertEqual(entry["license"], runtime_manifest.ADAPTERS[code]["license_rule"])
                # A git archive route publishes no digest and no byte length, so
                # both are ours: measured by streaming the pinned route on 2026-11-21
                # and pinned so the transfer can be measured at all (the older
                # refusal was `artifact_without_length`) and so a resume cannot
                # re-extract bytes that no longer match what the route serves.
                # `verified` stays False because upstream published neither value.
                self.assertIsInstance(entry["sha256"], str)
                self.assertEqual(len(entry["sha256"]), 64)
                self.assertGreater(entry["size"], 0)
                self.assertFalse(entry["verified"])

    def test_the_shared_builder_carries_them_once(self) -> None:
        for platform in runtime_manifest.PLATFORMS:
            entries = journal_entries(platform, ("hunyuan", "hi3d"))
            archives = [entry for entry in entries if entry["kind"] == "source_archive"]
            self.assertEqual(len(archives), len(set(entry["artifact_id"] for entry in archives)))
            for entry in archives:
                self.assertIn("revision", entry)
                self.assertIn("local_path", entry)

    def test_the_pinned_stack_never_carries_an_application_dependency(self) -> None:
        # Upstream 2.1's requirements.txt also lists the demo's server stack and
        # heavy extras; provisioning must not follow it there, because those
        # wheels do not belong to a geometry worker and one of them (bpy) would
        # collide with Blender itself.
        banned = {
            "gradio",
            "fastapi",
            "uvicorn",
            "rembg",
            "onnxruntime",
            "bpy",
            "open3d",
            "deepspeed",
            "cupy",
            "pytorch-lightning",
            "basicsr",
            "realesrgan",
            "xatlas",
            "hy3dpaint",
        }
        for profile in runtime_manifest.PROFILES:
            names = [
                pin.split("==")[0]
                for key in ("pypi_pins", "optional_pypi_pins")
                for pin in runtime_manifest.PROFILES[profile].get(key, ())
            ]
            self.assertFalse(sorted(banned & set(names)))
            # One environment cannot hold two builds of one distribution, so a
            # manifest that names a distribution twice is a conflict, not a pin.
            self.assertEqual(len(names), len(set(names)))

    def test_transformers_floor_is_the_only_declaration_kept(self) -> None:
        pins = [
            pin
            for pin in runtime_manifest.PROFILES["hunyuan"]["pypi_pins"]
            if pin.startswith("transformers")
        ]
        self.assertEqual(len(pins), 1)
        self.assertEqual(pins[0], "transformers==4.48.0")
        # The stack keeps the declared floor of 2.0's setup.py at the pinned
        # revision, not 2.1's tested-but-unrequired 4.46.0.
        self.assertNotIn("4.46", " ".join(pins))


class IdentityAgreement(unittest.TestCase):
    def test_catalog_pins_are_the_files_that_identity_reads(self) -> None:
        # Checkpoint compatibility stated against the pinned revisions: the
        # catalog downloads exactly the pair the identity's loader resolves,
        # under the weight file name that loader builds at that revision.
        for model_id, record in sculptr_hunyuan_backend.GEOMETRY_BY_MODEL.items():
            spec = catalog.get_model(model_id)
            pinned = {rule.path for repo in spec.repositories for rule in repo.files}
            for part in ("dit", "vae"):
                directory = record[part]
                self.assertIn(f"{directory}/config.yaml", pinned)
                self.assertIn(f"{directory}/{record['weights']}", pinned)
            other = (
                "model.fp16.safetensors"
                if record["weights"].endswith(".ckpt")
                else "model.fp16.ckpt"
            )
            for part in ("dit", "vae"):
                self.assertNotIn(
                    f"{record[part]}/{other}",
                    pinned,
                    f"{model_id} must not pin the weight file the other generation reads",
                )

    def test_backend_and_manifest_name_the_same_pinned_code(self) -> None:
        for model_id, record in sculptr_hunyuan_backend.GEOMETRY_BY_MODEL.items():
            adapter = runtime_manifest.ADAPTERS[record["adapter"]]
            self.assertEqual(adapter["revision"], record["revision"])
            self.assertEqual(adapter["import_package"], record["package"])
            self.assertEqual(
                adapter["license_rule"],
                runtime_manifest.PROFILES["hunyuan"]["license_rule"],
            )
            self.assertIn(record["adapter"], runtime_manifest.PROFILES["hunyuan"]["adapters"])
        self.assertEqual(
            sorted(sculptr_hunyuan_backend.GEOMETRY_BY_MODEL),
            sorted(runtime_manifest.PROFILES["hunyuan"]["models"]),
        )

    def test_the_ui_rule_names_the_identity_the_worker_loads(self) -> None:
        from sculptr.catalog import geometry_model_id

        self.assertEqual(geometry_model_id(False), "hunyuan")
        self.assertEqual(geometry_model_id(True), "hunyuan_mv")
        for model_id in ("hunyuan", "hunyuan_mv"):
            self.assertIn(model_id, sculptr_hunyuan_backend.GEOMETRY_BY_MODEL)


class ChildEnvironment(unittest.TestCase):
    """What the pinned tools actually need in the environment the policy hands them."""

    def test_the_shell_stays_out_of_the_environment_handed_to_a_child(self) -> None:
        environment = _child_environment(UV_CACHE_DIR="cache")
        lowered = {key.lower() for key in environment}
        # An inherited PATH, PYTHONPATH or VIRTUAL_ENV would let the child resolve
        # a torch build that is not the pinned one, which the brief forbids.
        for forbidden in ("path", "pythonpath", "virtual_env", "pythonhome"):
            self.assertNotIn(forbidden, lowered)
        self.assertIn("uv_cache_dir", lowered)

    def test_a_child_survives_the_environment_the_policy_hands_it(self) -> None:
        # Measured on 2026-11-21 against the pinned CPython 3.10.21 and the engine's
        # own child environment: without the variables the OS uses to name where
        # its system libraries live, the interpreter dies before writing any
        # output -- `Fatal Python error: _Py_HashRandomization_Init: failed to get
        # random numbers to initialize Python` -- because its startup entropy comes
        # from a provider DLL resolved through them, and uv then reports the
        # interpreter it just installed as uninspectable. Without the user's home
        # the very next thing a pinned wheel does fails: ccimport, inside the
        # spconv chain, raises `RuntimeError: Could not determine home directory`
        # at `Path.home()`. The host interpreter here stands in for the pinned
        # one: same startup, same home rule.
        probe = subprocess.run(
            [
                sys.executable,
                "-c",
                "import os, pathlib; "
                "print(len(os.urandom(8)), len(str(pathlib.Path.home())))",
            ],
            env=_child_environment(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(probe.returncode, 0)
        entropy, home = probe.stdout.split()
        self.assertEqual(entropy, "8")
        self.assertNotEqual(home, "0")
        carried = {key.lower() for key in _child_environment()}
        for key in _OS_LOCATION_KEYS:
            if any(name.lower() == key and value for name, value in os.environ.items()):
                self.assertIn(key, carried)


if __name__ == "__main__":
    unittest.main()
