"""Guards for the standalone Hunyuan3D 2.0 geometry backend.

The upstream pipeline runs here through a stub module, so the cases exercise
the backend's own contract -- checkpoint pairing, refusals, bounded settings,
progress shape, and the rule that ComfyUI stays a reference and is never
imported -- without torch, CUDA, or a 2.5 GB wheel.
"""

import ast
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_NAME = "sculptr_hunyuan_backend"
UPSTREAM_NAME = "hunyuan3d_dit"


def _load_backend() -> object:
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "sculptr" / "engine"))
    try:
        return __import__(BACKEND_NAME)
    finally:
        sys.path.pop(0)


class AdapterStub:
    """Stand-in for the pinned hunyuan3d_dit package."""

    def __init__(self) -> None:
        self.kwargs = None
        self.exported_to = None

    def __call__(self, image=None, num_images_per_prompt=1, **params):
        self.kwargs = {"image": image, "params": params}
        return ["mesh"]

    def export_mesh(self, mesh, path):
        Path(path).write_bytes(b"glTF")
        self.exported_to = path


class StubPackage:
    def __init__(self) -> None:
        self.pipeline = None

    def install(self) -> "AdapterStub":
        self.pipeline = AdapterStub()
        return self.pipeline


def _stub_into_sys_modules(backend) -> StubPackage:
    package = StubPackage()
    module = type("m", (), {})()
    module.Hunyuan3DDiTFlowMatchingPipeline = _fake_pipeline_class(package)
    sys.modules[UPSTREAM_NAME] = module
    return package


def _fake_pipeline_class(package: StubPackage):
    class Pipeline:
        @staticmethod
        def from_pretrained(base_model=None, unet=None, vae=None):
            package.base_model = base_model
            package.vae = vae
            return package.install()

    return Pipeline


class ResolveCase(unittest.TestCase):
    def _make_root(self, names, with_config=True):
        root = Path(tempfile.mkdtemp())
        for name in names:
            checkpoint = root / name
            checkpoint.mkdir(parents=True, exist_ok=True)
            if with_config:
                (checkpoint / "config.yaml").write_text("a: 1", encoding="utf-8")
        return root

    def test_v2_0_pair_resolves(self) -> None:
        backend = _load_backend()
        root = self._make_root(["hunyuan3d-dit-v2-mv", "hunyuan3d-vae-v2-0"])
        name, pair = backend._find_checkpoints(root)
        self.assertEqual(name, "hunyuan3d-dit-v2-mv")
        self.assertEqual(
            [p.name for p in pair], ["hunyuan3d-dit-v2-mv", "hunyuan3d-vae-v2-0"]
        )

    def test_v2_1_pair_resolves(self) -> None:
        backend = _load_backend()
        root = self._make_root(["hunyuan3d-dit-v2-1", "hunyuan3d-vae-v2-1"])
        name, pair = backend._find_checkpoints(root)
        self.assertEqual(name, "hunyuan3d-dit-v2-1")
        self.assertEqual([p.name for p in pair], ["hunyuan3d-dit-v2-1", "hunyuan3d-vae-v2-1"])

    def test_diwithout_pinned_vae_refused(self) -> None:
        backend = _load_backend()
        root = self._make_root(["hunyuan3d-dit-v2-mv"])
        with self.assertRaises(backend.GeometryBackendUnavailable) as error:
            backend._find_checkpoints(root)
        self.assertIn("hunyuan3d-dit-v2-mv", error.exception.args[0])

    def test_cross_pair_never_runs(self) -> None:
        # A v2-mv DiT must NOT run against the v2-1 VAE, even when the only
        # VAE on disk belongs to the other pinned model.
        backend = _load_backend()
        root = self._make_root(["hunyuan3d-dit-v2-mv", "hunyuan3d-vae-v2-1"])
        with self.assertRaises(backend.GeometryBackendUnavailable):
            backend._find_checkpoints(root)

    def test_uninstalled_model_refused(self) -> None:
        backend = _load_backend()
        root = Path(tempfile.mkdtemp())
        try:
            backend._find_checkpoints(root)
            self.fail("a models root with no checkpoints must be refused")
        except backend.GeometryBackendUnavailable as error:
            self.assertIn("nothing", error.args[0])


class RunCase(unittest.TestCase):
    def _root_with_checkpoints(self) -> Path:
        root = Path(tempfile.mkdtemp())
        for name in ("hunyuan3d-dit-v2-mv", "hunyuan3d-vae-v2-0"):
            checkpoint = root / name
            checkpoint.mkdir(parents=True, exist_ok=True)
            (checkpoint / "config.yaml").write_text("a: 1", encoding="utf-8")
        return root

    def _request(self, root: Path, output: Path, views: dict[str, str], settings: dict) -> dict:
        return {
            "action": "generate",
            "job_id": "job-42",
            "model_directory": str(root),
            "output_directory": str(output),
            "inputs": views,
            "settings": settings,
        }

    def test_generate_writes_glb_in_output(self) -> None:
        backend = _load_backend()
        root = self._root_with_checkpoints()
        image = root / "front.png"
        image.write_bytes(b"\x89PNG")
        output = Path(tempfile.mkdtemp())
        seen: list[tuple[str, int]] = []

        def progress(phase, percent, message):
            seen.append((phase, percent))

        package = _stub_into_sys_modules(backend)
        try:
            result = backend.run_action(
                self._request(root, output, {"front": str(image)}, {}), progress
            )
        finally:
            sys.modules.pop(UPSTREAM_NAME, None)
        self.assertEqual(result.name, "job-42.glb")
        self.assertTrue(result.resolve().is_relative_to(output.resolve()))
        self.assertEqual([p for p in seen], [("locating", 2), ("loading", 20), ("denoise", 85)])
        self.assertEqual(str(package.pipeline.kwargs["image"]), str(image))
        self.assertEqual(package.base_model, str(root / "hunyuan3d-dit-v2-mv"))
        self.assertEqual(package.vae, str(root / "hunyuan3d-vae-v2-0"))
        self.assertEqual(package.pipeline.exported_to, str(result))

    def test_missing_front_image_refused(self) -> None:
        backend = _load_backend()
        root = self._root_with_checkpoints()
        output = Path(tempfile.mkdtemp())
        missing = root / "absent.png"
        with self.assertRaises(backend.GeometryBackendUnavailable) as error:
            backend.run_action(
                self._request(root, output, {"front": str(missing)}, {}),
                lambda *three: None,
            )
        self.assertIn("not a file on disk", error.exception.args[0])

    def test_settings_clamped_and_unknowns_dropped(self) -> None:
        backend = _load_backend()
        params = backend._clamp_settings(
            {
                "steps": 5000,
                "guidance_scale": "5.5",
                "octree_resolution": "200",
                "seed": None,
                "prompt": "ignore me",
                "low_vram_grad": "yes",
            }
        )
        self.assertEqual(params["steps"], 100)
        self.assertEqual(params["guidance_scale"], 5.5)
        self.assertEqual(params["octree_resolution"], 200)
        self.assertNotIn("prompt", params)
        self.assertIs(params["low_vram_grad"], True)

    def test_adapter_missing_is_plain_refusal(self) -> None:
        backend = _load_backend()
        root = self._root_with_checkpoints()
        image = root / "front.png"
        image.write_bytes(b"\x89PNG")
        output = Path(tempfile.mkdtemp())
        self.assertNotIn(UPSTREAM_NAME, sys.modules)
        with self.assertRaises(backend.GeometryBackendUnavailable) as error:
            backend.run_action(
                self._request(root, output, {"front": str(image)}, {}),
                lambda *three: None,
            )
        self.assertIn("adapter_unavailable", error.exception.args[0])


class ComfyGuard(unittest.TestCase):
    def test_comfyui_reference_present_but_never_imported(self) -> None:
        root = Path(__file__).resolve().parents[1]
        source = (root / "sculptr" / "engine" / f"{BACKEND_NAME}.py").read_text(encoding="utf-8")
        self.assertIn("docs.comfy.org", source)
        self.assertIn("Comfy-Org/hunyuan3D_2.0_repackaged", source)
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
