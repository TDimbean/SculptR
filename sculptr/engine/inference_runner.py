from __future__ import annotations

import argparse
import importlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Callable


# Only actions this build implements, and only the module that implements them.
# Two entries used to sit here that had no implementation behind them:
# ``repaint_texture`` resolved to the geometry module, which reads images and
# writes a mesh -- no texture, paint or background-removal code exists here, so
# the old mapping advertised a capability that could only ever produce a mesh --
# and ``enhance_detail`` named a module that is not in this build at all, so it
# failed as an import mystery. An action with no entry is refused below, by name,
# with the actions that DO exist; a module's own ``CAPABILITIES`` is the second
# guard, so no mapping can claim a module can serve an action it never wrote.
BACKEND_MODULES = {
    "generate": "sculptr_hunyuan_backend",
}


class BackendCapabilityUnsupported(RuntimeError):
    """The requested action has no implementing backend in this build."""


def _atomic_write(path: Path, value: object) -> None:
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    path.parent.mkdir(parents=True, exist_ok=True)
    with temporary.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, separators=(",", ":"))
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def _write_state(state_path: Path, status: str, phase: str, percent: int, message: str, **extra) -> None:
    value = {
        "schema": 1,
        "status": status,
        "phase": phase,
        "percent": max(0, min(100, int(percent))),
        "message": message,
        "updated_at": time.time(),
        **extra,
    }
    _atomic_write(state_path, value)


class WorkerEnvironmentMismatch(RuntimeError):
    """The worker is not running inside the environment it was told to use."""


def _environment_check(env: Path | None) -> dict:
    """Report whether this process really is the environment's own interpreter.

    The three facts below are what the behaviour test in
    ``tests/test_runner_worker_environment.py`` shows a real virtual environment
    reports, mirrored from ``runtime.environment_isolation`` so the child and the
    installer agree on one rule:

    * the process started as this environment's launcher (a copy or a symlink of
      the base build is that launcher, which is how an environment is built);
    * ``prefix`` is this environment and differs from ``base_prefix``, which is
      how a virtual environment identifies itself -- import success alone proves
      nothing, because a sibling environment resolves its own packages;
    * no ``site-packages`` tree outside the environment sits in the search order.

    Nothing here touches ``sys.path``, and no launcher flag is assumed to do
    anything: the environment resolves itself through its launcher.
    """
    if env is None:
        raise WorkerEnvironmentMismatch(
            "the worker was started without naming its environment"
        )
    root = Path(str(env)).resolve()
    scripts = "Scripts" if os.name == "nt" else "bin"
    launcher = "python.exe" if os.name == "nt" else "python"
    expected = root / scripts / launcher
    reported = Path(str(sys.executable or ""))
    if not reported or not (
        reported == expected or reported.resolve() == expected.resolve()
    ):
        raise WorkerEnvironmentMismatch(
            f"this worker runs on {reported or 'nothing reported'}, not the environment launcher {expected}"
        )
    prefix = Path(str(sys.prefix or ""))
    if not prefix or prefix.resolve() != root:
        raise WorkerEnvironmentMismatch(
            f"this worker's environment prefix is {prefix or 'not reported'}, not {root}"
        )
    base = Path(str(sys.base_prefix or ""))
    if prefix.resolve() == base.resolve():
        raise WorkerEnvironmentMismatch(
            "prefix equals base_prefix: this worker runs on the base interpreter,"
            " not a virtual environment"
        )
    foreign = [
        str(Path(entry))
        for entry in sys.path
        if Path(str(entry)).name == "site-packages"
        and Path(str(entry)).resolve()
        and not Path(str(entry)).resolve().is_relative_to(root)
    ]
    if foreign:
        raise WorkerEnvironmentMismatch(
            f"the import path carries packages from outside the environment: {', '.join(foreign[:3])}"
        )
    return {"executable": str(reported), "environment": str(root), "prefix": str(prefix)}


def run(request_path: Path, state_path: Path, env: Path | None = None) -> int:
    try:
        request = json.loads(request_path.read_text(encoding="utf-8"))
        action = request["action"]
        module_name = BACKEND_MODULES.get(action)
        if module_name is None:
            # Refused by name, naming what this build does implement: an action
            # with no backend must not fall through to a KeyError that reads as
            # a crash, and it must not be routed to a module that merely happens
            # to share the profile.
            raise BackendCapabilityUnsupported(
                f"this build implements {', '.join(sorted(BACKEND_MODULES))}; "
                f"{action} has no implementing backend"
            )
        self_check = _environment_check(env)
        module = importlib.import_module(module_name)
        capabilities = getattr(module, "CAPABILITIES", None)
        if capabilities is None:
            # A backend that declares no capabilities is not allowed to answer
            # for an action: the claim comes from the code that implements it.
            raise BackendCapabilityUnsupported(
                f"{module_name} declares no capabilities, so it cannot be "
                f"claimed to implement {action}"
            )
        if action not in capabilities:
            raise BackendCapabilityUnsupported(
                f"{module_name} declares {', '.join(sorted(capabilities)) or 'none'}; "
                f"{action} is not one of them"
            )
        run_action = getattr(module, "run_action")
        if not callable(run_action):
            raise TypeError(f"{module_name}.run_action is not callable")
    except WorkerEnvironmentMismatch as error:
        # Refused before any model is loaded: the interpreter is not this
        # environment's, so nothing here is pinned and nothing here is safe to
        # run. Repairing the runner is the only way out of this state.
        _write_state(
            state_path,
            "failed",
            "environment",
            0,
            f"Worker refused: {error}",
            error_code="worker_environment_refused",
        )
        return 2
    except BackendCapabilityUnsupported as error:
        # Refused before any model is loaded: the capability does not exist in
        # this build, so no repair can make it one, and the message says what IS
        # implemented instead of leaving an import mystery.
        _write_state(
            state_path,
            "failed",
            "capability",
            0,
            f"Capability refused: {error}",
            error_code="backend_capability_refused",
        )
        return 2
    except (OSError, ValueError, KeyError, AttributeError, TypeError, ImportError) as error:
        _write_state(
            state_path,
            "failed",
            "backend",
            0,
            f"Backend unavailable: {error}",
            error_code="backend_unavailable",
        )
        return 2

    def progress(phase: str, percent: int, message: str) -> None:
        _write_state(state_path, "running", phase, percent, message)

    progress("starting", 1, f"Environment check: {self_check['executable']}")
    try:
        output = run_action(request, progress)
        output_path = Path(output)
        expected_root = Path(request["output_directory"]).resolve()
        if not output_path.is_file() or output_path.suffix.lower() != ".glb":
            raise RuntimeError("Backend did not produce a GLB file")
        if not output_path.resolve().is_relative_to(expected_root):
            raise RuntimeError("Backend output escaped output directory")
        _write_state(state_path, "completed", "complete", 100, "Completed", output=str(output_path))
        return 0
    except Exception as error:
        _write_state(
            state_path,
            "failed",
            "backend",
            0,
            f"Backend failed: {error}",
            error_code="backend_failed",
        )
        return 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--request", required=True, type=Path)
    parser.add_argument("--state", required=True, type=Path)
    # Required: the environment this worker claims to run inside. The worker
    # verifies it against its own launcher and refuses the run if it is not
    # that environment -- the argument never extends the import path.
    parser.add_argument("--environment", required=True, type=Path)
    arguments = parser.parse_args()
    return run(arguments.request, arguments.state, arguments.environment)


if __name__ == "__main__":
    raise SystemExit(main())
