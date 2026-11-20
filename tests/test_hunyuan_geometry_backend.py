"""Guards for the standalone Hunyuan3D 2.0 geometry backend.

The upstream ``hy3dgen`` package, torch, and Pillow are stubbed so the
contract is exercised without wheels or GPU: what is pinned here matches
the VERIFIED upstream shapes (pipelines.py / utils.py / examples/shape_gen.py
as fetched 2026-11-20) -- from_pretrained(model_path, subfolder=, variant=,
use_safetensors=), sampling kwargs, and ``mesh.export(path)``.
"""

import ast
import sys
import tempfile
import types
import unittest
from pathlib import Path

BACKEND_NAME = "sculptr_hunyuan_backend"
UPSTREAM_PACKAGE = "hy3dgen.shapegen"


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


def _install_adapter_stub(backend) -> dict:
    recorded: dict = {}
    package = types.ModuleType("hy3dgen")
    package.__path__ = []
    shapegen = types.ModuleType(UPSTREAM_PACKAGE)

    class PipelineClass(PipelineStub):
        @staticmethod
        def from_pretrained(model_path, device="cuda", dtype=None, use_safetensors=True,
                            variant="fp16", subfolder="", **kwargs):
            recorded["load"] = {
                "model_path": model_path,
                "subfolder": subfolder,
                "variant": variant,
                "use_safetensors": use_safetensors,
                "device": device,
            }
            return PipelineClass(recorded)

    shapegen.Hunyuan3DDiTFlowMatchingPipeline = PipelineClass
    sys.modules["hy3dgen"] = package
    sys.modules[UPSTREAM_PACKAGE] = shapegen
    torch_stub = types.ModuleType("torch")
    torch_stub.manual_seed = lambda seed: f"generator<{seed}>"
    sys.modules["torch"] = torch_stub
    return recorded


def _uninstall_adapter_stub() -> None:
    for name in ("hy3dgen", UPSTREAM_PACKAGE, "torch", "PIL"):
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
    def _make_root(self, names, complete=True):
        root = Path(tempfile.mkdtemp())
        for name in names:
            checkpoint = root / name
            checkpoint.mkdir(parents=True, exist_ok=True)
            if complete:
                (checkpoint / "config.yaml").write_text("a: 1", encoding="utf-8")
                (checkpoint / "model.fp16.safetensors").write_bytes(b"x")
        return root

    def test_v2_0_pair_resolves(self) -> None:
        backend = _load_backend()
        root = self._make_root(["hunyuan3d-dit-v2-mv", "hunyuan3d-vae-v2-0"])
        dit_name, dit_dir, vae_dir = backend._find_checkpoints(root)
        self.assertEqual(dit_name, "hunyuan3d-dit-v2-mv")
        self.assertEqual([dit_dir.name, vae_dir.name], ["hunyuan3d-dit-v2-mv", "hunyuan3d-vae-v2-0"])

    def test_half_installed_checkpoint_refused(self) -> None:
        # config.yaml but no model.fp16.safetensors: smart_load_model would
        # hit FileNotFoundError mid-load; refuse at the gate naming the file.
        backend = _load_backend()
        root = self._make_root(["hunyuan3d-dit-v2-mv", "hunyuan3d-vae-v2-0"], complete=False)
        with self.assertRaises(backend.GeometryBackendUnavailable) as error:
            backend._find_checkpoints(root)
        self.assertIn("model.fp16.safetensors", error.exception.args[0])

    def test_cross_pair_never_runs(self) -> None:
        backend = _load_backend()
        root = self._make_root(["hunyuan3d-dit-v2-mv", "hunyuan3d-vae-v2-1"])
        with self.assertRaises(backend.GeometryBackendUnavailable):
            backend._find_checkpoints(root)

    def test_uninstalled_refused(self) -> None:
        backend = _load_backend()
        try:
            backend._find_checkpoints(Path(tempfile.mkdtemp()))
            self.fail("no checkpoints must be refused")
        except backend.GeometryBackendUnavailable as error:
            self.assertIn("nothing", error.args[0])


class RunCase(unittest.TestCase):
    def _root(self, names=("hunyuan3d-dit-v2-mv", "hunyuan3d-vae-v2-0")) -> Path:
        return ResolveCase._make_root(self, list(names))

    def _request(self, root: Path, output: Path, views: dict, settings: dict) -> dict:
        return {
            "action": "generate",
            "job_id": "job-42",
            "model_directory": str(root),
            "output_directory": str(output),
            "inputs": views,
            "settings": settings,
        }

    def test_generate_writes_glb_with_verified_calls(self) -> None:
        backend = _load_backend()
        root = self._root()
        image = root / "front.png"
        image.write_bytes(b"\x89PNG")
        output = Path(tempfile.mkdtemp())
        seen: list[tuple[str, int]] = []

        def progress(phase, percent, message):
            seen.append((phase, percent))

        recorded = _install_adapter_stub(backend)
        _install_pil_stub("RGBA")
        try:
            result = backend.run_action(
                self._request(root, output, {"front": str(image)}, {"steps": 30}), progress
            )
        finally:
            _uninstall_adapter_stub()
        self.assertEqual(result.name, "job-42.glb")
        self.assertTrue(result.resolve().is_relative_to(output.resolve()))
        self.assertEqual(
            [p for p in seen],
            [("locating", 2), ("loading", 20), ("denoise", 85), ("export", 95)],
        )
        self.assertEqual(
            recorded["load"],
            {
                "model_path": str(root.resolve()),
                "subfolder": "hunyuan3d-dit-v2-mv",
                "variant": "fp16",
                "use_safetensors": True,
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

    def test_rgb_front_without_alpha_refused(self) -> None:
        backend = _load_backend()
        root = self._root()
        image = root / "flat.jpg"
        image.write_bytes(b"\xff\xd8")
        with self.assertRaises(backend.GeometryBackendUnavailable) as error:
            _install_adapter_stub(backend)
            _install_pil_stub("RGB")
            try:
                backend.run_action(
                    self._request(root, Path(tempfile.mkdtemp()), {"front": str(image)}, {}),
                    lambda *three: None,
                )
            finally:
                _uninstall_adapter_stub()
        self.assertIn("no alpha channel", error.exception.args[0])

    def test_missing_view_file_refused(self) -> None:
        backend = _load_backend()
        root = self._root()
        missing = root / "absent.png"
        with self.assertRaises(backend.GeometryBackendUnavailable) as error:
            backend.run_action(
                self._request(root, Path(tempfile.mkdtemp()), {"front": str(missing)}, {}),
                lambda *three: None,
            )
        self.assertIn("not a file on disk", error.exception.args[0])

    def test_adapter_absent_is_plain_refusal(self) -> None:
        backend = _load_backend()
        root = self._root()
        image = root / "front.png"
        image.write_bytes(b"\x89PNG")
        _install_pil_stub("RGBA")
        try:
            with self.assertRaises(backend.GeometryBackendUnavailable) as error:
                backend.run_action(
                    self._request(root, Path(tempfile.mkdtemp()), {"front": str(image)}, {}),
                    lambda *three: None,
                )
        finally:
            _uninstall_adapter_stub()
        self.assertIn("adapter_unavailable", error.exception.args[0])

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
        # The adapter package must be the verified upstream one, not the
        # guessed "hunyuan3d_dit" from increment 1.
        self.assertIn('UPSTREAM_PACKAGE = "hy3dgen.shapegen"', source)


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
