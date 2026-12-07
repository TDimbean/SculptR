"""Guards for the standalone Hunyuan geometry backend, both upstream implementations.

The upstream packages, torch and Pillow are stubbed so the contract is exercised
without wheels or a GPU: what is pinned here matches the VERIFIED upstream shapes
(pipelines.py / utils.py / examples/shape_gen.py as fetched 2026-11-20 at the two
pinned revisions) -- from_pretrained(model_path, subfolder=, variant=,
use_safetensors=), sampling kwargs, and mesh.export(path).

GEOMETRY_CONTRACT is the test's copy of the backend's own identity table, and
GeometryContract asserts the two agree, so a re-pin upstream shows up here as a
refusal to run rather than as a silent change of assumptions.
"""

import ast
import sys
import tempfile
import types
import unittest
from pathlib import Path

BACKEND_NAME = "sculptr_hunyuan_backend"

# Per catalog identity: the upstream package the worker imports, the pinned
# checkpoint pair, the weight file that loader reads next to config.yaml at the
# pinned revision, and the revision the code is provisioned from. These mirror
# sculptr/catalog.py's download pins and runtime_manifest.ADAPTERS.
GEOMETRY_CONTRACT = {
    "hunyuan": {
        "package": "hy3dshape.pipelines",
        "dit": "hunyuan3d-dit-v2-1",
        "vae": "hunyuan3d-vae-v2-1",
        "weights": "model.fp16.ckpt",
        "use_safetensors": False,
        "revision": "82920d643c0dc2f7bfd7255f45f62d386edfe60c",
    },
    "hunyuan_mv": {
        "package": "hy3dgen.shapegen",
        "dit": "hunyuan3d-dit-v2-mv",
        "vae": "hunyuan3d-vae-v2-0",
        "weights": "model.fp16.safetensors",
        "use_safetensors": True,
        "revision": "f8db63096c8282cb27354314d896feba5ba6ff8a",
    },
}
ADAPTER_PACKAGES = {
    "hunyuan": ("hy3dshape", "hy3dshape.pipelines"),
    "hunyuan_mv": ("hy3dgen", "hy3dgen.shapegen"),
}


def _load_backend() -> object:
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "sculptr" / "engine"))
    try:
        return __import__(BACKEND_NAME)
    finally:
        sys.path.pop(0)


class MeshStub:
    def __init__(self) -> None:
        self.exported_to = None

    def export(self, path):
        Path(path).write_bytes(b"glTF")
        self.exported_to = path


class PipelineStub:
    """Mirrors the verified Hunyuan3DDiTFlowMatchingPipeline call shapes."""

    def __init__(self, recorded) -> None:
        self.recorded = recorded

    def __call__(self, image=None, **kwargs):
        self.recorded["call"] = {"image": image, **kwargs}
        self.mesh = MeshStub()
        return [self.mesh]


def _install_adapter_stub(model_id: str = "hunyuan_mv") -> dict:
    """Register the package tree that identity would import, upstream's own defaults.

    The defaults on from_pretrained are upstream's per revision (2.0 reads
    safetensors, 2.1 reads the ckpt), so a backend that forgot to carry the
    identity's value lands on the wrong file format instead of passing.
    """
    recorded: dict = {}
    spec = GEOMETRY_CONTRACT[model_id]
    package_name = spec["package"]
    parent_name, _, _ = package_name.partition(".")
    package = types.ModuleType(parent_name)
    package.__path__ = []
    leaf = types.ModuleType(package_name)
    safetensors_default = spec["use_safetensors"]
    subfolder_default = spec["dit"]

    class PipelineClass(PipelineStub):
        @staticmethod
        def from_pretrained(
            model_path,
            device="cuda",
            dtype=None,
            use_safetensors=safetensors_default,
            variant="fp16",
            subfolder=subfolder_default,
            **kwargs,
        ):
            recorded["load"] = {
                "model_path": model_path,
                "subfolder": subfolder,
                "variant": variant,
                "use_safetensors": use_safetensors,
                "device": device,
            }
            return PipelineClass(recorded)

    leaf.Hunyuan3DDiTFlowMatchingPipeline = PipelineClass
    sys.modules[parent_name] = package
    sys.modules[package_name] = leaf
    torch_stub = types.ModuleType("torch")
    torch_stub.manual_seed = lambda seed: f"generator<{seed}>"
    sys.modules["torch"] = torch_stub
    return recorded


def _uninstall_adapter_stub() -> None:
    for name in (
        "hy3dgen",
        "hy3dgen.shapegen",
        "hy3dshape",
        "hy3dshape.pipelines",
        "torch",
        "PIL",
        "PIL.Image",
    ):
        sys.modules.pop(name, None)


class _FakePIL:
    """Context-manageable stand-in so alpha handling is pinned hermetically."""

    def __init__(self, mode: str = "RGBA") -> None:
        self.mode = mode

    def convert(self, mode):
        return self

    def close(self) -> None:
        """Real Pillow images expose Image.close(); the backend closes each view."""

    def __enter__(self):
        return self


def _install_pil_stub(mode: str = "RGBA") -> None:
    pil = types.ModuleType("PIL")
    image_mod = types.ModuleType("PIL.Image")

    def open_file(path):
        return _FakePIL(mode)

    image_mod.open = open_file
    pil.Image = image_mod
    sys.modules["PIL"] = pil
    sys.modules["PIL.Image"] = image_mod


class ResolveCase(unittest.TestCase):
    def _make_root(self, names, weights="model.fp16.safetensors", complete=True):
        root = Path(tempfile.mkdtemp())
        for name in names:
            checkpoint = root / name
            checkpoint.mkdir(parents=True, exist_ok=True)
            if complete:
                (checkpoint / "config.yaml").write_text("a: 1", encoding="utf-8")
                (checkpoint / weights).write_bytes(b"x")
        return root

    def test_2_1_pair_resolves(self) -> None:
        backend = _load_backend()
        spec = GEOMETRY_CONTRACT["hunyuan"]
        root = self._make_root([spec["dit"], spec["vae"]], weights=spec["weights"])
        dit_dir, vae_dir = backend._find_checkpoints(root, backend.GEOMETRY_BY_MODEL["hunyuan"])
        self.assertEqual([dit_dir.name, vae_dir.name], [spec["dit"], spec["vae"]])

    def test_2_0_pair_resolves(self) -> None:
        backend = _load_backend()
        spec = GEOMETRY_CONTRACT["hunyuan_mv"]
        root = self._make_root([spec["dit"], spec["vae"]], weights=spec["weights"])
        dit_dir, vae_dir = backend._find_checkpoints(
            root, backend.GEOMETRY_BY_MODEL["hunyuan_mv"]
        )
        self.assertEqual([dit_dir.name, vae_dir.name], [spec["dit"], spec["vae"]])

    def test_half_installed_refused_names_every_missing_member(self) -> None:
        # Neither member landed: blaming only config.yaml would hide that the
        # weights never arrived.
        backend = _load_backend()
        spec = GEOMETRY_CONTRACT["hunyuan"]
        root = self._make_root([spec["dit"], spec["vae"]], complete=False)
        with self.assertRaises(backend.GeometryBackendUnavailable) as error:
            backend._find_checkpoints(root, backend.GEOMETRY_BY_MODEL["hunyuan"])
        message = error.exception.args[0]
        self.assertIn("config.yaml", message)
        self.assertIn("model.fp16.ckpt", message)

    def test_config_without_weights_names_only_the_weights(self) -> None:
        backend = _load_backend()
        spec = GEOMETRY_CONTRACT["hunyuan_mv"]
        root = self._make_root([spec["dit"], spec["vae"]], weights=spec["weights"])
        (root / spec["dit"] / spec["weights"]).unlink()
        with self.assertRaises(backend.GeometryBackendUnavailable) as error:
            backend._find_checkpoints(root, backend.GEOMETRY_BY_MODEL["hunyuan_mv"])
        message = error.exception.args[0]
        self.assertIn("model.fp16.safetensors missing", message)
        self.assertNotIn("config.yaml missing", message)

    def test_2_1_weights_must_be_the_ckpt_not_a_safetensors(self) -> None:
        # The catalog's v2-1 pin is a .fp16.ckpt, which 2.1's loader reads with
        # use_safetensors=False; a gate that demanded one extension for both
        # generations would refuse this complete pair.
        backend = _load_backend()
        spec = GEOMETRY_CONTRACT["hunyuan"]
        root = self._make_root([spec["dit"], spec["vae"]], weights="model.fp16.safetensors")
        with self.assertRaises(backend.GeometryBackendUnavailable) as error:
            backend._find_checkpoints(root, backend.GEOMETRY_BY_MODEL["hunyuan"])
        message = error.exception.args[0]
        self.assertIn("model.fp16.ckpt", message)
        self.assertNotIn("model.fp16.safetensors", message)

    def test_cross_generation_pair_never_runs(self) -> None:
        backend = _load_backend()
        root = self._make_root(
            ["hunyuan3d-dit-v2-mv", "hunyuan3d-vae-v2-1"],
            weights="model.fp16.safetensors",
        )
        with self.assertRaises(backend.GeometryBackendUnavailable) as error:
            backend._find_checkpoints(root, backend.GEOMETRY_BY_MODEL["hunyuan"])
        self.assertIn("hunyuan3d-dit-v2-1", error.exception.args[0])

    def test_identity_is_never_inferred_from_disk(self) -> None:
        # A complete pair for the other generation is on disk; the command named
        # this one, so it stays refused rather than silently running 2.0 code.
        backend = _load_backend()
        spec = GEOMETRY_CONTRACT["hunyuan_mv"]
        root = self._make_root([spec["dit"], spec["vae"]], weights=spec["weights"])
        with self.assertRaises(backend.GeometryBackendUnavailable) as error:
            backend._find_checkpoints(root, backend.GEOMETRY_BY_MODEL["hunyuan"])
        message = error.exception.args[0]
        self.assertIn("hunyuan3d-dit-v2-1 missing", message)
        self.assertIn("other Hunyuan generation", message)

    def test_nothing_installed_refused(self) -> None:
        backend = _load_backend()
        with self.assertRaises(backend.GeometryBackendUnavailable) as error:
            backend._find_checkpoints(
                Path(tempfile.mkdtemp()), backend.GEOMETRY_BY_MODEL["hunyuan"]
            )
        self.assertIn("seen: nothing", error.exception.args[0])

    def test_staging_copy_never_selected(self) -> None:
        # A transfer in flight leaves <model_id>.partial holding final member
        # names with truncated bytes. That shadow must not outrank the pair the
        # store already installed, or the pipeline trains on unproved weights.
        backend = _load_backend()
        spec = GEOMETRY_CONTRACT["hunyuan"]
        root = self._make_root([spec["dit"], spec["vae"]], weights=spec["weights"])
        for name in (spec["dit"], spec["vae"]):
            checkpoint = root / "hunyuan.partial" / name
            checkpoint.mkdir(parents=True)
            (checkpoint / "config.yaml").write_text("a: 1", encoding="utf-8")
            (checkpoint / spec["weights"]).write_bytes(b"truncated")
        dit_dir, vae_dir = backend._find_checkpoints(
            root, backend.GEOMETRY_BY_MODEL["hunyuan"]
        )
        self.assertTrue(dit_dir.samefile(root / spec["dit"]))
        self.assertTrue(vae_dir.samefile(root / spec["vae"]))

    def test_only_a_staging_copy_is_refused_as_absent(self) -> None:
        backend = _load_backend()
        spec = GEOMETRY_CONTRACT["hunyuan"]
        root = Path(tempfile.mkdtemp())
        for name in (spec["dit"], spec["vae"]):
            checkpoint = root / "hunyuan.partial" / name
            checkpoint.mkdir(parents=True)
            (checkpoint / "config.yaml").write_text("a: 1", encoding="utf-8")
            (checkpoint / spec["weights"]).write_bytes(b"truncated")
        with self.assertRaises(backend.GeometryBackendUnavailable) as error:
            backend._find_checkpoints(root, backend.GEOMETRY_BY_MODEL["hunyuan"])
        self.assertIn(f"{spec['dit']} missing", error.exception.args[0])

    def test_unknown_identity_refused(self) -> None:
        backend = _load_backend()
        for model_id in ("hunyuan_texture", ""):
            try:
                backend._geometry_identity(model_id)
                self.fail(f"identity {model_id or '(empty)'} must be refused")
            except backend.GeometryBackendUnavailable as error:
                self.assertIn("no pinned geometry implementation", error.args[0])
                self.assertIn("hunyuan, hunyuan_mv", error.args[0])

    def test_generate_without_identity_refused(self) -> None:
        backend = _load_backend()
        request = {
            "action": "generate",
            "job_id": "job-1",
            "model_directory": str(Path(tempfile.mkdtemp())),
            "output_directory": str(Path(tempfile.mkdtemp())),
            "inputs": {},
            "settings": {},
        }
        with self.assertRaises(backend.GeometryBackendUnavailable) as error:
            backend.run_action(request, lambda *three: None)
        self.assertIn("no model_id in the command", error.exception.args[0])

    def test_progress_shape_matches_the_runner_contract(self) -> None:
        backend = _load_backend()
        spec = GEOMETRY_CONTRACT["hunyuan"]
        root = self._make_root([spec["dit"], spec["vae"]], weights=spec["weights"])
        seen = []
        with self.assertRaises(backend.GeometryBackendUnavailable):
            backend.run_action(
                {
                    "action": "generate",
                    "job_id": "job-1",
                    "model_directory": str(root),
                    "output_directory": str(Path(tempfile.mkdtemp())),
                    "model_id": "hunyuan",
                    "inputs": {},
                    "settings": {},
                },
                lambda phase, percent, note: seen.append((phase, percent)),
            )
        self.assertEqual(seen, [("locating", 2)])


class RunCase(unittest.TestCase):
    def _root(self, model_id: str) -> Path:
        spec = GEOMETRY_CONTRACT[model_id]
        return ResolveCase._make_root(
            self, [spec["dit"], spec["vae"]], weights=spec["weights"]
        )

    def _request(self, model_id, root, output, views, settings):
        return {
            "action": "generate",
            "job_id": "job-42",
            "model_id": model_id,
            "model_directory": str(root),
            "output_directory": str(output),
            "inputs": views,
            "settings": settings,
        }

    def _run(self, backend, model_id: str, root: Path, output: Path, settings: dict) -> tuple:
        """One run through the stubbed adapter, returning the recorded call."""
        image = root / "front.png"
        image.write_bytes(b"\x89PNG")
        seen: list[tuple[str, int]] = []

        def progress(phase, percent, message):
            seen.append((phase, percent))

        recorded = _install_adapter_stub(model_id)
        _install_pil_stub("RGBA")
        try:
            result = backend.run_action(
                self._request(model_id, root, output, {"front": str(image)}, settings),
                progress,
            )
        finally:
            _uninstall_adapter_stub()
        return result, seen, recorded

    def test_generate_2_1_writes_glb_with_verified_calls(self) -> None:
        backend = _load_backend()
        root = self._root("hunyuan")
        result, seen, recorded = self._run(
            backend, "hunyuan", root, Path(tempfile.mkdtemp()), {"steps": 30}
        )
        spec = GEOMETRY_CONTRACT["hunyuan"]
        self.assertEqual(result.name, "job-42.glb")
        self.assertTrue(result.resolve().is_relative_to(result.parent.resolve()))
        self.assertEqual(
            [phase for phase in seen],
            # The sequence the backend reports, in full. `sampling` is an added
            # report the panel needs to name the diffusion stretch (the four
            # existing reports said nothing between loading and denoise); the
            # inference arguments below stay pinned exactly.
            [("locating", 2), ("loading", 20), ("sampling", 30), ("denoise", 85), ("export", 95)],
        )
        self.assertEqual(
            recorded["load"],
            {
                "model_path": str(root.resolve()),
                "subfolder": spec["dit"],
                "variant": "fp16",
                "use_safetensors": spec["use_safetensors"],
                "device": "cuda",
            },
        )
        call = recorded["call"]
        self.assertNotIsInstance(call["image"], str)
        self.assertEqual(call["image"].mode, "RGBA")
        self.assertEqual(call["num_inference_steps"], 30)
        self.assertEqual(call["guidance_scale"], 5.0)
        self.assertEqual(call["octree_resolution"], 384)
        self.assertEqual(call["num_chunks"], 8000)
        self.assertIs(call["enable_pbar"], False)
        self.assertEqual(call["output_type"], "trimesh")

    def test_generate_2_0_writes_glb_with_verified_calls(self) -> None:
        backend = _load_backend()
        root = self._root("hunyuan_mv")
        result, seen, recorded = self._run(
            backend, "hunyuan_mv", root, Path(tempfile.mkdtemp()), {"steps": 30}
        )
        spec = GEOMETRY_CONTRACT["hunyuan_mv"]
        self.assertEqual(result.name, "job-42.glb")
        self.assertEqual(
            [phase for phase in seen],
            [("locating", 2), ("loading", 20), ("sampling", 30), ("denoise", 85), ("export", 95)],
        )
        self.assertEqual(
            recorded["load"],
            {
                "model_path": str(root.resolve()),
                "subfolder": spec["dit"],
                "variant": "fp16",
                "use_safetensors": spec["use_safetensors"],
                "device": "cuda",
            },
        )

    def test_one_call_shape_drives_both_generations(self) -> None:
        # The same kwarg set has to be what reaches both upstream __call__s: the
        # shared preprocessing/settings/export path is what makes the two
        # implementations one worker, so a divergence here is a real fork.
        backend = _load_backend()
        calls = {}
        for model_id in ("hunyuan", "hunyuan_mv"):
            _root = self._root(model_id)
            _result, _seen, recorded = self._run(
                backend, model_id, _root, Path(tempfile.mkdtemp()), {"steps": 24}
            )
            calls[model_id] = recorded["call"]
        self.assertEqual(sorted(calls["hunyuan"]), sorted(calls["hunyuan_mv"]))
        for model_id in ("hunyuan", "hunyuan_mv"):
            call = calls[model_id]
            self.assertEqual(call["num_inference_steps"], 24)
            self.assertEqual(call["guidance_scale"], 5.0)
            self.assertEqual(call["octree_resolution"], 384)
            self.assertEqual(call["num_chunks"], 8000)
            self.assertIs(call["enable_pbar"], False)
            self.assertEqual(call["output_type"], "trimesh")

    def test_rgb_view_without_alpha_refused(self) -> None:
        backend = _load_backend()
        root = self._root("hunyuan_mv")
        image = root / "flat.jpg"
        image.write_bytes(b"\xff\xd8")
        with self.assertRaises(backend.GeometryBackendUnavailable) as error:
            _install_adapter_stub("hunyuan_mv")
            _install_pil_stub("RGB")
            try:
                backend.run_action(
                    self._request(
                        "hunyuan_mv", root, Path(tempfile.mkdtemp()), {"front": str(image)}, {}
                    ),
                    lambda *three: None,
                )
            finally:
                _uninstall_adapter_stub()
        self.assertIn("no alpha channel", error.exception.args[0])

    def test_missing_view_file_refused(self) -> None:
        backend = _load_backend()
        root = self._root("hunyuan")
        missing = root / "absent.png"
        with self.assertRaises(backend.GeometryBackendUnavailable) as error:
            backend.run_action(
                self._request(
                    "hunyuan", root, Path(tempfile.mkdtemp()), {"front": str(missing)}, {}
                ),
                lambda *three: None,
            )
        self.assertIn("not a file on disk", error.exception.args[0])

    def test_adapter_absent_is_plain_refusal(self) -> None:
        backend = _load_backend()
        root = self._root("hunyuan")
        image = root / "front.png"
        image.write_bytes(b"\x89PNG")
        _install_pil_stub("RGBA")
        try:
            with self.assertRaises(backend.GeometryBackendUnavailable) as error:
                backend.run_action(
                    self._request(
                        "hunyuan", root, Path(tempfile.mkdtemp()), {"front": str(image)}, {}
                    ),
                    lambda *three: None,
                )
        finally:
            _uninstall_adapter_stub()
        message = error.exception.args[0]
        self.assertIn("adapter_unavailable", message)
        self.assertIn("hy3dshape", message)

    def test_settings_clamped_device_replaced(self) -> None:
        backend = _load_backend()
        params = backend._clamp_settings(
            {
                "steps": 5000,
                "octree_resolution": "5000",
                "num_chunks": "12",
                "guidance_scale": None,
                "device": "mps",
                "prompt": "ignore me",
            }
        )
        self.assertEqual(params["steps"], 150)
        self.assertEqual(params["octree_resolution"], 512)
        self.assertEqual(params["num_chunks"], 12)
        self.assertEqual(params["guidance_scale"], 5.0)
        self.assertEqual(params["device"], "cuda")
        self.assertNotIn("prompt", params)


class GeometryContract(unittest.TestCase):
    def test_backend_identity_table_matches_the_pinned_contract(self) -> None:
        table = _load_backend().GEOMETRY_BY_MODEL
        self.assertEqual(sorted(table), sorted(GEOMETRY_CONTRACT))
        for model_id, expected in GEOMETRY_CONTRACT.items():
            found = table[model_id]
            for field, upstream_field in (
                ("package", "package"),
                ("weights", "weights"),
                ("use_safetensors", "use_safetensors"),
                ("revision", "revision"),
            ):
                self.assertEqual(found[upstream_field], expected[field])
            self.assertEqual(
                [found["dit"], found["vae"]],
                [expected["dit"], expected["vae"]],
            )

    def test_both_pinned_upstream_revisions_are_named(self) -> None:
        root = Path(__file__).resolve().parents[1]
        source = (root / "sculptr" / "engine" / f"{BACKEND_NAME}.py").read_text(encoding="utf-8")
        for expected in GEOMETRY_CONTRACT.values():
            self.assertIn(expected["revision"], source)
        # Neither generation is guessed at: the packages that do not exist
        # upstream stay absent from the source.
        for absent in ("hunyuan3d_dit", "hunyuan3dgen"):
            self.assertNotIn(absent, source)


class ComfyGuard(unittest.TestCase):
    def test_comfyui_reference_present_but_never_imported(self) -> None:
        root = Path(__file__).resolve().parents[1]
        source = (root / "sculptr" / "engine" / f"{BACKEND_NAME}.py").read_text(encoding="utf-8")
        self.assertIn("docs.comfy.org", source)
        self.assertIn("Comfy-Org/Hunyuan-3D-2.0", source)
        for statement in ast.walk(ast.parse(source)):
            names: list[str] = []
            if isinstance(statement, ast.Import):
                names = [alias.name for alias in statement.names]
            elif isinstance(statement, ast.ImportFrom) and statement.module:
                names = [statement.module]
            for name in names:
                self.assertFalse(name.split(".")[0].startswith("comfy"), name)


class LauncherMatch(unittest.TestCase):
    def test_backend_name_matches_launcher_module(self) -> None:
        root = Path(__file__).resolve().parents[1]
        runner_source = (root / "sculptr" / "engine" / "inference_runner.py").read_text(
            encoding="utf-8"
        )
        tree = ast.parse(runner_source)
        mapping = None
        for statement in tree.body:
            if isinstance(statement, ast.Assign) and any(
                getattr(target, "id", None) == "BACKEND_MODULES" for target in statement.targets
            ):
                mapping = statement.value
        self.assertIsNotNone(mapping)
        self.assertIn(BACKEND_NAME, {node.value for node in mapping.values})
        self.assertTrue((root / "sculptr" / "engine" / f"{BACKEND_NAME}.py").is_file())


if __name__ == "__main__":
    unittest.main()
