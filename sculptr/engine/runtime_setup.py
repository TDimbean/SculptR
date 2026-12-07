"""Provision the pinned runner runtime: one parent transaction, ordered child tasks.

Two rules dominate this module, and both exist because the alternative was
observed to fail in the field:

* Progress is credited from bytes this process committed to disk, never scraped
  from the text a child tool prints. A uv/torch terminal progress bar redraws,
  wraps and reuses lines; parsing it produced plausible-but-false percentages.
  So every payload is transferred here through the engine's own resumable
  transport (which reports byte offsets), and local wheels/archives are then
  installed from disk.
* The runtime is only announced as usable after health checks ran in a child
  process. A wheel that downloaded and unpacked can still be ABI-incompatible
  with the interpreter and torch build it sits next to; "installed" therefore
  means "extracted", and "ready" means "health checks passed".

Artifacts are shared across worker profiles by verified identity: the same
pinned URL+digest counts its bytes once, so a plan that lists CPython for two
profiles credits ~40 MB once, not twice.

Environments are shared the same way, by pinned stack rather than by worker:
workers that pin the same CPython line, CUDA line and torch build run in ONE
venv that is created, installed and credited a single time, and a worker whose
pins disagree keeps its own environment, because one venv cannot hold two
builds of the same package and uv must never pick one for a worker that needs
the other.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import signal
import shutil
import subprocess
import tarfile
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, MutableMapping

from ..runtime import (
    RUNNER_DIRECTORY,
    RUNNER_MODEL_ID,
    STATE_FILE,
    eligible_profiles,
    environment_groups,
    environment_isolation,
    journal_entries,
    license_notice,
    pinned_build_conflicts,
    plan,
    read_state,
    runner_root,
)
from ..runtime_manifest import (
    ADAPTERS,
    ARTIFACTS,
    PROFILES,
    RUNNER_VERSION,
    artifact_identity,
    platform_key,
)
from ..transfers import (
    ACTIVE,
    INSTALLED,
    PAUSED_STATE,
    QUEUED,
    RETRYING,
    VERIFYING,
    IntentJournal,
    TransferStateJournal,
    has_trustworthy_digest,
    manifest_fingerprint,
    new_attempt_id,
    partial_path,
    staged_path,
    transfer_id,
)
from .hub import (
    CheckpointError,
    DiskError,
    DownloadHooks,
    HubClient,
    HubError,
    IntegrityError,
    NETWORK_ERRORS,
    PermanentHTTPError,
    RetryController,
    ResumeUnsupported,
    TransferPaused,
    ConnectionInterrupted,
    _close_quietly,
    _declared_length,
)
from ..diagnostics import DiagnosticsLog, redact
from .protocol import CancelledError, atomic_write_json, contained_path
from .system import ResourceSampler

# Windows keeps GUI-subsystem handles off child consoles; nothing here may tie a
# child's lifetime to the Blender process.
CREATE_NO_WINDOW = 0x08000000
RUNTIME_SUBPROCESS_TIMEOUT = 120.0
# A private interpreter must not read a user's site configuration, an inherited
# virtual environment, or a stray PYTHONPATH: that is the difference between a
# runner that uses the pinned torch build and one that silently does not.
_CHILD_ENV_BASE = {
    "PYTHONIOENCODING": "utf-8",
    "PYTHONHOME": "",
    "PYTHONNOUSERSITE": "1",
    "PYTHONWARNINGS": "ignore",
    "PIP_NO_CACHE_DIR": "1",
}

# Windows names two things every ordinary process gets and that a pinned child
# still needs. First, where its system libraries live (`SystemRoot`, `WINDIR`):
# a pinned CPython build draws its startup entropy through a provider DLL
# resolved from them, and without them the interpreter dies before printing a
# single byte -- `Fatal Python error: _Py_HashRandomization_Init: failed to get
# random numbers to initialize Python` -- which reaches the engine as uv
# refusing to inspect the interpreter this pass just installed. Second, the
# user's own home (`USERPROFILE`, or `HOME` elsewhere): a wheel that keeps its
# global config under `Path.home()` raises `RuntimeError: Could not determine
# home directory` at import, which is what killed the spconv chain through
# ccimport. Carrying these names two locations, not the user's shell: PATH,
# PYTHONPATH and VIRTUAL_ENV stay out, so a torch build that is not the pinned
# one still cannot be resolved.
_OS_LOCATION_KEYS = ("systemroot", "windir", "userprofile", "home")


def _host_of(url: str) -> str:
    """The host a pinned URL answers on, for the pinned-host refusal below."""
    tail = url.split("://", 1)[-1]
    return tail.split("/", 1)[0].split("?", 1)[0]


# A pinned GitHub release answers on its asset CDN after one documented hop.
# Listing the CDN explicitly keeps the trust list finite: the digest still
# verifies the bytes, but an unexpected host stays refused.
_TRUSTED_RELEASE_CDNS = ("release-assets.githubusercontent.com", "objects.githubusercontent.com")


def _pinned_hosts(url: str) -> tuple[str, ...]:
    """Hosts a pinned URL may answer on: its own host plus the release CDN."""
    hosts = [_host_of(url)]
    if hosts[0] in ("github.com", "codeload.github.com", "raw.githubusercontent.com"):
        hosts += [cdn for cdn in _TRUSTED_RELEASE_CDNS if cdn not in hosts]
    return tuple(hosts)


class RuntimeSetupError(RuntimeError):
    """Provisioning stopped for a reason the user can act on."""

    def __init__(self, code: str, message: str, *, artifact: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.artifact = artifact


@dataclass(frozen=True)
class _ArtifactRemote:
    """A pinned absolute URL, shaped like a manifest entry so the transport fits."""

    url: str
    local_path: str
    size: int
    revision: str
    remote_path: str
    sha256: str | None = None
    git_sha1: str | None = None
    repo_id: str = "pinned-artifact"


class ArtifactClient(HubClient):
    """Reuse of the resumable transport for pinned absolute URLs.

    `HubClient.download` owns the range bookkeeping, the checkpoint/fsync
    discipline, disk guards, quarantine of an unverifiable prefix and the atomic
    promotion; only URL construction differs for a pinned artifact, so exactly
    that one method is overridden and every rule above is inherited, not
    reimplemented.
    """

    def __init__(self, hosts: Iterable[str], *, log: DiagnosticsLog | None = None,
                 socket_timeout: float = 90.0) -> None:
        super().__init__(
            endpoint="https://pinned-artifact.invalid",
            socket_timeout=socket_timeout,
            log=log,
        )
        self._hosts = frozenset(hosts)

    def _connect(self, remote, offset: int, etag: str | None, hooks, controller):
        headers = {"Accept-Encoding": "identity"}
        if offset > 0:
            headers["Range"] = f"bytes={offset}-"
            if etag and not etag.startswith("W/"):
                headers["If-Range"] = etag
        request = urllib.request.Request(str(remote.url), headers=headers)
        try:
            response = self._open(request, what=remote.remote_path)
        except urllib.error.HTTPError as error:
            return self._http_failure(error, remote, offset, hooks, controller)
        except NETWORK_ERRORS as error:
            return self._network_failure(error, remote, offset, hooks, controller)
        # urllib follows redirects inside open(); the bytes it hands back are
        # only the pinned artifact when the final answer stayed on a pinned
        # host, so a hop elsewhere is refused instead of being installed.
        answered = _host_of(getattr(response, "geturl", lambda: "")())
        if answered and answered not in self._hosts:
            self.log_event("host_refused", path=remote.local_path, host=answered)
            _close_quietly(response)
            raise RuntimeSetupError(
                "host_refused",
                f"{remote.local_path}: the pinned URL answered on {answered}, "
                "which is not a host this manifest trusts",
                artifact=remote.local_path,
            )
        status = response.status if hasattr(response, "status") else response.code
        if status in (200, 206):
            encoding = (response.headers.get("Content-Encoding") or "").strip().lower()
            if encoding and encoding != "identity":
                self.log_event("encoding_rejected", path=remote.local_path, encoding=encoding)
                _close_quietly(response)
                self._wait(
                    None, remote, offset, hooks, controller, "encoding_unsupported",
                    f"Content-Encoding {encoding}",
                )
                return None
            return response
        if status == 416:
            return self._unsatisfiable(response, remote, offset, hooks, controller)
        return self._unexpected_status(response, remote, offset, hooks, controller)

    def announce_size(self, remote) -> int | None:
        """Ask the pinned host for a Content-Length before crediting any bytes.

        A size the manifest never pinned cannot contribute to a denominator, and
        inventing one would misreport progress; an unannounced transfer is
        reported separately by the caller instead.
        """
        request = urllib.request.Request(str(remote.url), headers={"Accept-Encoding": "identity"},
                                         method="HEAD")
        try:
            with self._open(request, what=f"size of {remote.remote_path}", timeout=30.0) as response:
                return _declared_length(response.headers)
        except (NETWORK_ERRORS, urllib.error.HTTPError):  # type: ignore[name-defined]
            return None


def _child_environment(**extra: str) -> dict[str, str]:
    """A minimal environment for a child tool.

    Nothing from the user's shell is inherited: an inherited PATH, PYTHONPATH or
    VIRTUAL_ENV would let the child resolve a torch build that is not the pinned
    one, which is exactly the failure the brief forbids. The exception is the
    pair of locations the OS itself names -- its system libraries and the user's
    home -- copied under the OS's own spelling, which is what a pinned
    interpreter needs to start and a pinned wheel needs to import.
    """
    environment = {key: value for key, value in _CHILD_ENV_BASE.items() if value}
    for key, value in os.environ.items():
        if key.lower() in _OS_LOCATION_KEYS and value:
            environment[key] = value
    environment.update({key: value for key, value in extra.items() if value})
    return environment


def _probe_environment() -> dict[str, str]:
    """The environment a health-probe child runs under.

    Same isolation as `_child_environment` -- PYTHONHOME, PYTHONPATH and VIRTUAL_ENV
    stay out, so a child can never resolve a search order that is not the pinned
    environment's -- plus the one variable that a pinned wheel's import needs and
    that no interpreter lookup depends on: PATH, which here carries the OS's value
    while the interpreter itself is named by absolute path. Measured 2026-11-21 with
    pymeshlab in the built hunyuan environment: `pymeshlab/__init__.py` line 9
    rewrites `os.environ['PATH']` and raises `KeyError: 'PATH'` when the variable is
    absent, and the pinned adapter code imports it eagerly
    (`hy3dshape/__init__.py` line 16 -> `postprocessors.py` line 20 `import pymeshlab`,
    same in `hy3dgen/shapegen`), so both adapter import checks died before a line of
    our own code ran. A probe child resolves no tool of ours; install steps keep the
    stricter `_child_environment`, where uv is named by absolute path and proved to
    work without PATH.
    """
    environment = _child_environment()
    for key, value in os.environ.items():
        if key.lower() == "path" and value:
            environment["PATH"] = value
            break
    return environment


def _spawn(argv, *, cwd: Path, env: dict[str, str], timeout: float = RUNTIME_SUBPROCESS_TIMEOUT):
    """Run one child tool to completion, capturing its result.

    The child starts without a console handle on Windows and in its own session
    on POSIX, so closing or losing Blender cannot end the run; a timeout kills
    the process group instead of leaving an orphan behind.
    """
    popen = subprocess.Popen(
        [str(item) for item in argv],
        cwd=str(cwd),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        **({"creationflags": CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}),
    )
    try:
        out, err = popen.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            if os.name == "nt":
                popen.kill()
            else:
                os.killpg(os.getpgid(popen.pid), signal.SIGKILL)
        except (ProcessLookupError, OSError):
            pass
        popen.wait(timeout=5.0)
        raise
    return popen.returncode, out or "", err or ""


def _member_name(name: str) -> str | None:
    """Refuse an archive member that would write outside its directory."""
    cleaned = name.replace("\\", "/")
    if cleaned.startswith("/") or any(part == ".." for part in cleaned.split("/")):
        return None
    return cleaned


def _assert_archive_readable(archive: Path, expected_bytes: int | None = None) -> str | None:
    """Read the whole pinned container before anything is written, and say what is wrong.

    Extraction is destructive and one-sided: the first half of a truncated gzip
    expands happily and the refusal only appears at the last member, which leaves
    a partial tree that looks like an installed adapter and an `EOFError` that
    reaches the daemon as an unexpected crash. This pass keeps a container the
    route announced shorter than its body -- a wrong pinned length, which is what
    a git archive route is most likely to get, since it publishes no byte length
    of its own -- from looking like a completed artifact, and it keeps the cause
    in one string the job state and the log can both show. The return is that
    cause, or None when the container reads to its end.
    """
    reasons = []
    if expected_bytes is not None and archive.stat().st_size != expected_bytes:
        reasons.append(
            f"the payload holds {archive.stat().st_size} bytes against a pinned {expected_bytes}"
        )

    def _probe(name: str) -> None:
        # The probe reads the compressed stream through to its end. A gzip member
        # header that is missing at the point where the stream stops is the only
        # honest description of a container that was cut short.
        with tarfile.open(name, "r:*") as bundle:
            for _member in bundle:
                pass

    try:
        _probe(str(archive))
    except Exception as error:
        message = str(error).strip() or type(error).__name__
        reasons.append(f"the container cannot be read to its end: {message}")
    return "; ".join(reasons) or None


def _payload_matches_pin(path: Path, size: int | None, sha256: str | None) -> bool:
    """Say whether the bytes already at `path` are the bytes this pass pinned.

    A file sitting at a manifest path is not proof of anything on its own: an
    earlier pass under an older manifest identity installed a payload for a
    different revision at the very same path, and reusing that file would carry
    unverified bytes into an install that claims the pinned revision. The cheap
    length gate comes first, and only a digest this pass was told to expect can
    settle the claim -- which is paid for when a re-fetch already happened, not
    on every pass, because an artifact the journal credits is never re-fetched.
    """
    if size is not None and path.stat().st_size != size:
        return False
    if sha256 is None:
        return True
    running = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            running.update(block)
    return running.hexdigest() == sha256


def _extract_zip(archive: Path, destination: Path) -> Path:
    """Unpack an archive under the runner root, refusing traversal and truncation."""
    try:
        with zipfile.ZipFile(archive) as bundle:
            for info in bundle.infolist():
                # A zip entry keeps its unix mode in the upper external_attr bits.
                # A symlink there is refused because extraction would follow it and
                # could write outside the destination; traversal names are refused
                # by the same check.
                mode = info.external_attr >> 16
                if _member_name(info.filename) is None or (mode and (mode & 0o170000) == 0o120000):
                    raise RuntimeSetupError(
                        "archive_unsafe",
                        f"{archive.name}: member {info.filename} would write outside its directory",
                        artifact=str(archive),
                    )
            broken = bundle.testzip()
            if broken is not None:
                # A member whose payload disagrees with its own CRC record: the
                # transfer proved the bytes of the whole file, so this names
                # corruption that no digest could have caught.
                raise RuntimeSetupError(
                    "archive_corrupt",
                    f"{archive.name}: member {broken} fails its own CRC record",
                    artifact=str(archive),
                )
            # Only now, and only once the container proved whole: a refusal above
            # must not leave an empty tree that a later pass could read as an
            # installed adapter.
            destination.mkdir(parents=True, exist_ok=True)
            bundle.extractall(destination)
    except (OSError, EOFError, zipfile.BadZipFile) as error:
        raise RuntimeSetupError(
            "archive_corrupt",
            f"{archive.name}: the container cannot be read: {str(error).strip() or 'no detail'}",
            artifact=str(archive),
        ) from error
    return destination


def _extract_tar(archive: Path, destination: Path) -> Path:
    """Unpack a tar archive under the runner root, refusing traversal and truncation."""
    try:
        with tarfile.open(archive, "r:*") as bundle:
            members = []
            # Iterating the archive rather than collecting a member list reads the
            # compressed stream to its end before a single byte is written: a
            # container that stops early fails here, with nothing extracted,
            # instead of half-filling the destination and then crashing mid-pass.
            for member in bundle:
                if _member_name(member.name) is None or not (
                    member.isreg() or member.isdir() or member.issym()
                ):
                    raise RuntimeSetupError(
                        "archive_unsafe",
                        f"{archive.name}: member {member.name} is not a plain file or directory",
                        artifact=str(archive),
                    )
                members.append(member)
            # Iterating rather than collecting `getmembers()` reads the stream
            # while validating, so a container that stops early fails here with
            # nothing written rather than after half a tree exists.
            destination.mkdir(parents=True, exist_ok=True)
            try:
                bundle.extractall(destination, members=members, filter="tar")
            except TypeError:
                # An interpreter without the extract filter still gets the same
                # protection: every member name was validated above.
                bundle.extractall(destination, members=members)
    except (OSError, EOFError, tarfile.TarError) as error:
        raise RuntimeSetupError(
            "archive_corrupt",
            f"{archive.name}: the container cannot be read: {str(error).strip() or 'no detail'}",
            artifact=str(archive),
        ) from error
    return destination


def _locate(base: Path, names: tuple[str, ...]) -> Path | None:
    """Find the real executable inside an unpacked archive tree.

    A python-build-standalone tree ships more than one interpreter-shaped file:
    `Lib/venv/scripts/nt/python.exe` is only a launcher shim used when seeding a
    venv, and running it would give the runner a different interpreter than the
    pinned one. Candidates inside `venv`/`scripts` are therefore never chosen,
    and a candidate under the archive's `install`/`bin` directory is preferred.
    """
    wanted = frozenset(name.lower() for name in names)
    found = [
        candidate
        for candidate in sorted(base.rglob("*"))
        if candidate.name.lower() in wanted and candidate.is_file() and not candidate.is_symlink()
    ]
    real = [
        candidate
        for candidate in found
        if not any(part.lower() in ("venv", "scripts") for part in candidate.parts)
    ]
    preferred = [
        candidate
        for candidate in real or found
        if any(part.lower() in ("install", "bin") for part in candidate.parts)
    ]
    if preferred:
        return preferred[0]
    return real[0] if real else (found[0] if found else None)


_TORCH_CODE = """
import json
import sys
import torch

result = {}
result["python"] = sys.version.split()[0]
result["torch"] = torch.__version__
result["cuda_available"] = bool(torch.cuda.is_available())
if result["cuda_available"]:
    result["cuda"] = torch.version.cuda
    result["device"] = torch.cuda.get_device_name(0)
    left = torch.full((4096,), 2.0, device="cuda", dtype=torch.float32)
    right = torch.arange(4096, device="cuda", dtype=torch.float32)
    result["kernel_sum"] = float((left * right).sum().item())
    result["allocated_bytes"] = int(torch.cuda.memory_allocated())
    torch.cuda.empty_cache()
print(json.dumps(result))
"""

_ISOLATION_CODE = """
import json
import sys

# What the child says about ITSELF: the interpreter that ran it, and the search
# order it used, plus the two prefixes that identify a virtual environment
# (prefix is this environment, and prefix differs from base_prefix). All four are
# read against the environment directory by runtime.environment_isolation, so a
# wheel stack reachable only through a foreign tree, a base interpreter, or a
# sibling environment still fails here.
print(json.dumps({
    "executable": sys.executable,
    "prefix": sys.prefix,
    "base_prefix": sys.base_prefix,
    "path": [entry for entry in sys.path if entry],
}))
"""

# The public 2.x API lives in the `spconv.pytorch` namespace, and 2.3.7 renamed the
# feature buffer from `feats` to `features`. `import spconv` alone answers the top-level
# package (AlgoHint, ConvAlgo, core_cc, pytorch, …) and has no SparseConvTensor; measured
# with spconv_cu124 2.3.7 in the built hi3d environment, whose wheel owns
# spconv/core_cc.cp310-win_amd64.pyd, so the compiled core is present -- what failed before
# was the probe's namespace, not the wheel. This probe now runs a real CUDA convolution
# through both directions and reports the shapes the kernels answered. Measured pairing in
# 2.3.7: SparseInverseConv3d pairs with SparseConv3d (`inverse conv can only be used with
# standard conv and pool ops` on a SubMConv3d output), so the inverse leg runs on the
# standard conv and SubMConv3d is proven forward-only here.
_SPCONV_CODE = """
import json
import torch
import spconv.pytorch as spconv
from spconv.__version__ import __version__

result = {"spconv": __version__, "torch": torch.__version__}
if torch.cuda.is_available():
    features = torch.randn(16, 8, dtype=torch.float32, device="cuda")
    indices = torch.tensor(
        [[0, x, y, z] for x in range(4) for y in range(4) for z in range(4)][:16],
        dtype=torch.int32,
        device="cuda",
    )
    tensor = spconv.SparseConvTensor(features, indices, [8, 8, 8], 1)
    subm = spconv.SubMConv3d(8, 16, 3, indice_key="subm").cuda()
    result["tensor_built"] = True
    result["subm_shape"] = list(subm(tensor).features.shape)
    tensor = spconv.SparseConvTensor(features, indices, [8, 8, 8], 1)
    conv = spconv.SparseConv3d(8, 16, 3, indice_key="pair").cuda()
    out = conv(tensor)
    inverse = spconv.SparseInverseConv3d(16, 8, 3, indice_key="pair").cuda()
    result["conv_shape"] = list(out.features.shape)
    result["inverse_shape"] = list(inverse(out).features.shape)
    result["dense_shape"] = list(out.dense().shape)
    result["dense_sum"] = float(out.dense().sum())
print(json.dumps(result))
"""

_XFORMERS_CODE = """
import json
import torch
import xformers
from xformers.ops import memory_efficient_attention

result = {"xformers": getattr(xformers, "__version__", "unknown"), "torch": torch.__version__}
# The question the stack can answer: attention on the device the pinned ops
# support, in the layout they accept. Asked for float32 CPU tensors with a head
# width of 4, xformers 0.0.27 answers with its own refusal --
# `NotImplementedError: No operator found for memory_efficient_attention_forward
# … device=cpu (supported: {'cuda'})` -- which is a statement about the request,
# not about this build; the worker runs on CUDA, so CUDA + half precision with a
# head width of 64 is what proves the backend is usable here.
device = "cuda" if torch.cuda.is_available() else "cpu"
precision = torch.float16 if device == "cuda" else torch.float32
query = torch.randn(1, 8, 4, 64, dtype=precision, device=device)
result["device"] = device
result["attention_shape"] = list(memory_efficient_attention(query, query, query).shape)
print(json.dumps(result))
"""

# What the support probe used to ask is a fixed four-module list, and that list
# was wrong in both directions: it demanded ``huggingface_hub`` from a stack that
# never pinned one (a claim about a dependency nobody promised), and it never
# looked at the pins the profile actually declares, so a profile could be called
# ready with a pinned wheel that never landed. The question this profile can
# answer honestly is the one its own manifest states: is every distribution this
# profile pins present in THIS environment, at the pinned version?
# ``importlib.metadata`` reads the wheel metadata the installer itself wrote, so
# no import name is guessed -- PyYAML installs as ``yaml``, opencv-python as
# ``cv2``, and a guessed name would fail on a stack that is perfectly healthy.
_DEPENDENCY_CODE = """
import json
from importlib import metadata

pins = __PINS__
optional = __OPTIONAL__

present = {}
for name in [entry[0] for entry in pins] + [entry[0] for entry in optional]:
    try:
        present[name] = metadata.distribution(name).version
    except metadata.PackageNotFoundError:
        present[name] = None
print(json.dumps({"pins": pins, "optional": optional, "present": present}))
"""

# An adapter is code, not a distribution: nothing in the pins proves that the
# pinned repository can be imported inside the environment. That import is also
# the only real proof of the dependency floor the two generations disagree about
# (2.0 declares transformers>=4.48.0 while 2.1 was only ever tested at 4.46.0):
# importing ``hy3dshape.pipelines`` runs the package's own __init__ graph, so an
# incompatibility shows up here instead of as an inference mystery. The child,
# not this process, does the import -- importing the stack inside Blender would
# be a different ABI and was observed to crash the app.
_ADAPTER_CODE = """
import importlib
import json

package = __PACKAGE__

try:
    module = importlib.import_module(package)
except (ImportError, ModuleNotFoundError) as error:
    print(json.dumps({"package": package, "import_error": f"{type(error).__name__}: {error}"}))
else:
    print(json.dumps({"package": package, "file": str(getattr(module, "__file__", ""))}))
"""


def _pinned_distributions(profile: str, key: str) -> tuple[tuple[str, str], ...]:
    """The distributions one profile declares, as (name, pinned version).

    A pin without an exact version cannot be verified by presence alone, so it
    is refused rather than approximated: the health pass reports what the
    manifest promised, and an unversioned promise has nothing to compare to.
    """
    declared: list[tuple[str, str]] = []
    for entry in PROFILES[profile].get(key, ()):
        name, separator, version = str(entry).partition("==")
        if not separator:
            raise ValueError(
                f"profile {profile} declares {name} without a pinned version; "
                "the health pass can only verify a pin that names one"
            )
        declared.append((name, version))
    return tuple(declared)


def _dependency_probe_code(profile: str) -> str:
    """The support probe, generated for ONE profile from its own declared pins."""
    return _DEPENDENCY_CODE.replace(
        "__PINS__", json.dumps(_pinned_distributions(profile, "pypi_pins"), sort_keys=True)
    ).replace(
        "__OPTIONAL__", json.dumps(_pinned_distributions(profile, "optional_pypi_pins"), sort_keys=True)
    )


def _adapter_probe_code(package: str) -> str:
    return _ADAPTER_CODE.replace("__PACKAGE__", json.dumps(package))


def _dependency_shortfall(payload: dict) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Compare one dependency probe against what that probe was asked to verify.

    Returns (deficits, notes): a deficit makes the check fail, a note only tells
    the reader that an optional pin did not land -- provisioning already logs an
    optional miss as ``optional_dependency_skipped``, so a worker that never
    reaches that route stays usable.
    """
    present = payload.get("present") or {}
    deficits: list[str] = []
    for name, version in payload.get("pins") or ():
        found = present.get(name)
        if not found:
            deficits.append(f"{name} pinned {version}, absent from this environment")
        elif found != version:
            deficits.append(f"{name} pinned {version}, this environment carries {found}")
    notes = [
        f"{name} pinned {version}, not installed"
        for name, version in payload.get("optional") or ()
        if not present.get(name)
    ]
    return tuple(deficits), tuple(notes)



def _site_of(environment: Path) -> Path | None:
    """The site-packages that an environment's own layout names, or None.

    ``<env>/site-packages`` is not a layout any real environment has: a Windows
    venv keeps its importable code under ``Lib/site-packages``, while a
    directory of that same name at the environment root is read by nothing, and
    a POSIX venv keeps it under ``lib/pythonX.Y/site-packages``. Installing to
    the plain name put the pinned adapter code OUTSIDE the search order the
    environment's launcher builds, and the adapter import check then refused a
    stack whose code had in fact been copied. The version-specific directory is
    globbed, never guessed, and the import check stays the real proof.
    """
    windows = environment / "Lib" / "site-packages"
    if windows.is_dir():
        return windows
    for candidate in sorted((environment / "lib").glob("python*/site-packages")):
        if candidate.is_dir():
            return candidate
    return None


class RunnerInstaller:
    """Provision every eligible runner dependency as one parent transaction.

    The child tasks (interpreter, wheels, environments, adapter code, health
    checks) share one durable transfer id, so a duplicate click, a panel redraw
    or a reconnect re-enters the same work instead of starting a second copy: an
    artifact already verified is skipped, a partial keeps its committed bytes,
    and a healthy runtime is never deleted to make a retry easier.
    """

    def __init__(self, models_directory, intents, states, log=None, session_id: str = ""):
        self.models_directory = Path(models_directory)
        self.root = runner_root(self.models_directory)
        self.intents = intents
        self.states = states
        self.log = log
        self.session_id = session_id

    def platform(self) -> str:
        return platform_key(os.name, platform.machine())

    def provision(self, command: Mapping[str, Any], report, cancelled, paused) -> dict:
        """Run the parent transaction to ready, or raise an actionable error.

        `report(status, phase, message, **counts)` is Blender-marshalled by the
        caller; this function never touches a UI object, so it can run to
        completion after Blender closes.
        """
        payload = command.get("payload") or {}
        wanted = tuple(dict.fromkeys(str(name) for name in (payload.get("profiles") or ())))
        unknown = tuple(name for name in wanted if name not in PROFILES)
        if unknown:
            raise RuntimeSetupError(
                "unknown_profile",
                f"Unknown worker profile(s): {', '.join(unknown)}. "
                "Re-open the Runner panel and try the action once more.",
                artifact=", ".join(unknown),
            )
        platform = self.platform()
        if platform not in ARTIFACTS:
            raise RuntimeSetupError(
                "platform_unsupported",
                f"No pinned manifest for {platform}. The runner supports Windows x64 "
                "and Linux x86_64 on NVIDIA; nothing was installed.",
            )
        profiles = wanted
        # Attribution travels, it never decides: the notice named next to each
        # worker is recorded so the log shows whose artifacts these bytes are,
        # and nothing here waits for a statement from the user.
        self._log_event(
            "notices_recorded",
            workers=", ".join(
                f"{name}: {license_notice(PROFILES[name]['license_rule'])['license']}"
                for name in profiles
            ),
        )
        # One shared builder for the transfer identity: the UI writes the same
        # entries into the intent journal, and the id both sides agree on comes
        # from these dicts, so a reconnect re-opens this record instead of
        # starting a second copy of the same bytes.
        entries = journal_entries(platform, profiles)
        identifier = transfer_id(RUNNER_MODEL_ID, entries)
        intent = self.intents.load(identifier)
        # An older build wrote a runner authorization into this journal: a place
        # its decision looked a term up in plus the acceptance that gated it.
        # Nothing reads either, and IntentJournal.load drops those keys when the
        # record is read back, so provisioning states nothing about them.
        record = self.states.load(identifier) or self.states.begin(
            {"transfer_id": identifier, "model_id": RUNNER_MODEL_ID},
            entries,
            attempt_id=new_attempt_id(),
            session_id=self.session_id,
            state=ACTIVE,
        )
        holder = {"record": record}
        hooks = DownloadHooks(
            progress=lambda count: self._report_progress(report, holder, "downloading"),
            checkpoint=self._make_checkpoint(holder),
            paused=lambda: paused() or cancelled(),
            state=self._make_state(report, holder),
            cancelled=cancelled,
        )
        installed: dict[str, str] = {}
        unannounced: list[str] = []
        damaged: list[str] = []
        for entry in entries:
            if cancelled():
                raise CancelledError()
            local_path = entry["local_path"]
            state_of_file = holder["record"].get("files", {}).get(local_path, {})
            if state_of_file.get("installed") or state_of_file.get("verified"):
                # Idempotent start: a completed package is credited, not fetched
                # again. A path that proved bytes without transferring them left
                # its offset at zero, so the count is rewritten here from the pin
                # `_promote` consults: a file that is not the bytes that pin says
                # never reaches the credit below.
                payload = self._promote(
                    local_path, size=entry.get("size"), sha256=entry.get("sha256")
                )
                installed[entry["artifact_id"]] = str(payload)
                self._credit(holder, local_path, int(entry.get("size") or 0), entry.get("sha256"))
                # The unpack is guarded by its own completion marker, so a pass
                # that died mid-extraction gets its tools back instead of being
                # told the artifact is already in place while nothing was ever
                # extracted.
                self._unpack_or_retry(entry, payload, local_path, holder, damaged)
                continue
            remote = _ArtifactRemote(
                url=entry["url"],
                local_path=local_path,
                size=int(entry.get("size") or 0),
                revision=str(entry.get("revision") or ""),
                remote_path=str(entry["url"].rsplit("/", 1)[-1]),
                sha256=entry.get("sha256"),
            )
            if remote.size <= 0:
                announced = ArtifactClient(hosts=_pinned_hosts(entry["url"])).announce_size(remote)
                if announced is None:
                    unannounced.append(entry["artifact_id"])
                    self._log_event(
                        "artifact_without_length",
                        artifact=entry["artifact_id"],
                        note="no pinned or announced byte length; profile stays unavailable",
                    )
                    continue
                remote = _ArtifactRemote(
                    url=entry["url"],
                    local_path=local_path,
                    size=int(announced),
                    revision=str(entry.get("revision") or ""),
                    remote_path=str(entry["url"].rsplit("/", 1)[-1]),
                    sha256=entry.get("sha256"),
                )
            client = ArtifactClient(
                hosts=_pinned_hosts(entry["url"]),
                log=self.log,
            )
            try:
                client.download(
                    self.root,
                    RUNNER_MODEL_ID,
                    remote,
                    hooks,
                    RetryController(),
                    durable_offset=int(state_of_file.get("offset") or 0),
                    etag=state_of_file.get("etag"),
                    total_bytes=int(holder["record"].get("total_bytes") or 0),
                    completed_bytes=int(holder["record"].get("completed_bytes") or 0),
                    retry_allowed=True,
                    # A pause recorded `resume_supported=False` for this path: the server
                    # answered 200 to a range request, so it cannot resume this file. The
                    # model channel already hands that recorded fact to `download`; the
                    # runner channel must hand it too, or every sweep pauses again on the
                    # same answer and these bytes never complete. `download` then rewrites
                    # from byte zero (`_stream` truncates at the offset), keeping the file.
                    resume_supported=bool(state_of_file.get("resume_supported", True)),
                )
            except ResumeUnsupported as error:
                # The refusal is a fact about the route, not about this attempt, so it
                # is recorded on the durable record that the next pass reads. The pause
                # still travels to the job: every fsynced byte stays and the engine
                # resumes when the backoff says the transfer is ready.
                holder["record"] = self.states.mark_file(
                    holder["record"],
                    local_path,
                    resume_supported=False,
                )
                self._log_event(
                    "resume_unsupported_recorded",
                    path=local_path,
                    saved_prefix=int(error.offset),
                    severity="warning",
                    note="server answered 200 to a range request; the next pass "
                    "rewrites this file from byte zero",
                )
                raise
            holder["record"] = self.states.mark_file(
                holder["record"],
                local_path,
                # `verified` is the claim that the bytes were checked against a
                # pinned digest, and only a pinned digest can support it: a payload
                # that matched an announced length is complete, not verified.
                verified=bool(remote.sha256),
                installed=True,
            )
            payload = self._promote(
                local_path,
                size=int(remote.size) if remote.size else None,
                sha256=remote.sha256,
            )
            installed[entry["artifact_id"]] = str(payload)
            # The transport proved these bytes, or proved the copy already in
            # place beside them; either way the file is now whole at its pinned
            # length, so the journal is told so once and the aggregate can reach
            # `total_bytes` without a byte being fetched twice.
            self._credit(holder, local_path, int(remote.size or 0), remote.sha256)
            self._unpack_or_retry(entry, payload, local_path, holder, damaged)
        if unannounced:
            raise RuntimeSetupError(
                "artifact_without_length",
                "These pinned artifacts publish no byte length, so their transfer "
                "cannot be measured or completed: " + ", ".join(unannounced)
                + ". Re-pin the manifest revision against the upstream release.",
                artifact=", ".join(unannounced),
            )
        if damaged:
            raise RuntimeSetupError(
                "artifact_corrupt",
                "These pinned payloads could not be read as complete archives, so no "
                "adapter tree was installed for them: " + ", ".join(damaged) + ". Retry "
                "re-fetches their bytes; if the same length and the same refusal repeat, "
                "the pinned length no longer matches what the route publishes and the "
                "manifest must be re-pinned against it.",
                artifact=", ".join(damaged),
            )
        # Bytes all accounted for close the transfer. A record that stays `retrying`
        # or `stalled` after every artifact verified is read by the next sweep as
        # bytes still to come, and the stall guard re-arms its backoff for a
        # transfer that has nothing left to fetch.
        self._close_transfer(holder, entries)
        environments = self._build_environments(report, holder, profiles)
        health = self._health(report, holder, profiles, environments)
        self._persist(profiles, environments, health)
        return {
            "profiles": profiles,
            "environments": environments,
            "health": health,
            "artifacts": len(entries),
            "credited_bytes": int(holder["record"].get("completed_bytes") or 0),
            "total_bytes": int(holder["record"].get("total_bytes") or 0),
        }

    def _close_transfer(self, holder: MutableMapping[str, Any], entries) -> None:
        """Close the runner transfer once every pinned file is proved complete.

        Completion is read from the journal, never guessed from what the disk
        happens to hold: a file counts when its committed offset reached its
        pinned length AND its bytes were claimed against a pinned digest. Any
        file short of either leaves the record open, so the next pass keeps
        fetching and the stall guard stays honest about bytes that really are
        missing. Closing writes `installed`, the transfer's own terminal state,
        which is what retires it from the resume sweep; the per-profile verdicts
        live in the health report and decide Ready there, because complete bytes
        and a working environment are two separate claims.
        """
        files = holder["record"].get("files") or {}
        if not entries:
            return
        for entry in entries:
            size = int(entry.get("size") or 0)
            values = files.get(entry["local_path"]) or {}
            if size <= 0 or not entry.get("sha256"):
                return
            if not values.get("verified") or int(values.get("offset") or 0) < size:
                return
        holder["record"] = self.states.finish(
            holder["record"],
            INSTALLED,
            phase="installed",
            message="Runner artifacts verified against their pins",
        )
        self._log_event(
            "transfer_closed",
            completed_bytes=int(holder["record"].get("completed_bytes") or 0),
            total_bytes=int(holder["record"].get("total_bytes") or 0),
        )

    def _log_event(self, kind: str, **fields: Any) -> None:
        if self.log is not None:
            self.log.event(kind, **fields)

    def _report_progress(self, report, holder: Mapping[str, Any], phase: str) -> None:
        """Report the journal's aggregate, never a scraped tool percentage.

        The count hub hands over is one file's offset; showing that alone would
        over- or under-state the parent's progress once a shared interpreter or a
        resumed partial is involved, so the numbers come from the durable
        aggregate the journal maintains (sum of committed offsets over sum of
        pinned sizes).
        """
        record = holder["record"]
        report(
            "downloading",
            phase,
            "Transferring runner components",
            completed_bytes=int(record.get("completed_bytes") or 0),
            total_bytes=int(record.get("total_bytes") or 0),
        )

    def _make_checkpoint(self, holder: MutableMapping[str, Any]):
        def checkpoint(local_path: str, offset: int, etag: str | None) -> None:
            holder["record"] = self.states.checkpoint(
                holder["record"], local_path, offset, etag=etag, phase="downloading"
            )

        return checkpoint

    def _credit(self, holder: MutableMapping[str, Any], local_path: str, size: int,
                sha256: str | None) -> None:
        """Count a file this pass proved against a pinned digest, at most once.

        The transfer record measures a file by the offset it committed, and the
        reuse paths -- a staged copy that already matches the pin, a final file
        already installed, a pass that found the artifact in place from an
        earlier identity -- prove bytes without transferring any, so they left
        that offset at zero. The aggregate then reported less than `total_bytes`
        while every artifact verified, and the stall guard read the shortfall as
        bytes still to come: a finished transfer kept retrying. The pinned length
        is the only value written, and only when it raises a lagging offset:
        credit is the sum of per-file offsets, never a running tally, so
        re-proving a file that already sits at its length changes nothing --
        across retries, resumes, and a restarted engine reading the same record.
        An entry with no pinned digest earns no credit here: a matching length
        says a payload is whole, not that its bytes belong to this revision, and
        such an entry stays counted by the bytes its own transfer committed.
        """
        record = holder["record"]
        entry = (record.get("files") or {}).get(local_path) or {}
        if sha256 is None or int(size) <= 0:
            return
        if int(entry.get("offset") or 0) >= int(size):
            return
        holder["record"] = self.states.mark_file(record, local_path, offset=int(size))

    _STATUS_FOR_STATE = {
        ACTIVE: "downloading",
        QUEUED: "queued",
        VERIFYING: "verifying",
        INSTALLED: "installed",
        PAUSED_STATE: "paused",
    }
    _STATE_MESSAGE = {
        ACTIVE: "Transfer running",
        QUEUED: "Queued",
        VERIFYING: "Verifying saved bytes",
        INSTALLED: "Installed",
        PAUSED_STATE: "Paused — Resume continues with the saved bytes",
    }

    def _make_state(self, report, holder: MutableMapping[str, Any]):
        def notice(state: str, code: str | None, message: str, retry_after: float | None) -> None:
            record = dict(holder["record"])
            retry = dict(record.get("retry") or {})
            retry.update(
                {
                    "next_attempt_at": (time.time() + retry_after) if retry_after else None,
                    "last_error_code": code,
                    "last_error": redact(message)[:400] if message else None,
                }
            )
            record["retry"] = retry
            holder["record"] = self.states.update(
                record,
                retry=retry,
                phase=state,
                message=message,
                error_code=code,
            )
            report(
                self._STATUS_FOR_STATE.get(state, "downloading"),
                state,
                message or self._STATE_MESSAGE.get(state, ""),
                completed_bytes=int(holder["record"].get("completed_bytes") or 0),
                total_bytes=int(holder["record"].get("total_bytes") or 0),
                error_code=code,
            )

        return notice

    def _unpack(self, entry: Mapping[str, Any], archive_path: Path) -> None:
        """Expand an archive next to its verified payload, once and idempotently.

        The payload file is kept: it is the pinned artifact the digest was
        proven against, and re-extracting on a retry would mean re-transferring
        bytes the journal already credited.
        """
        if entry["kind"] == "wheel":
            return
        destination = Path(str(archive_path) + ".unpacked")
        # Completion is the marker, not the directory: an interrupted pass can
        # leave a half-extracted tree, and treating that as done would hand the
        # runner a tool that was never unpacked.
        marker = destination / ".sculptr-unpacked"
        if marker.exists():
            return
        reason = _assert_archive_readable(archive_path, int(entry.get("size") or 0) or None)
        if reason:
            raise RuntimeSetupError(
                "archive_corrupt",
                f"{archive_path.name}: {reason}; no tree was written",
                artifact=str(archive_path),
            )
        if archive_path.name.lower().endswith(".zip"):
            _extract_zip(archive_path, destination)
        else:
            _extract_tar(archive_path, destination)
        marker.touch()

    def _unpack_or_retry(
        self, entry: Mapping[str, Any], payload: Path, local_path: str,
        holder: MutableMapping[str, Any], damaged: list[str],
    ) -> None:
        """Unpack, and refuse to leave an unreadable archive credited.

        A container that cannot be read to its end is not a completed artifact:
        it installed no tree, its bytes prove nothing about the tree they would
        produce, and leaving it `installed` would let every resume re-extract the
        same truncated payload forever. So the credit is dropped -- the next
        attempt re-fetches those bytes with the reason this attempt found -- while
        the payload file itself is kept: nothing here destroys a download the
        user could still recover. The refusal is recorded on the durable record
        with the reason, because `the container cannot be read to its end` and
        `the payload is short of its pinned length` need different repairs.
        """
        try:
            self._unpack(entry, payload)
        except RuntimeSetupError as failure:
            if failure.code != "archive_corrupt":
                raise
            damaged.append(entry["artifact_id"])
            holder["record"] = self.states.mark_file(
                holder["record"], local_path, verified=False, installed=False, staged=False
            )
            holder["record"] = self.states.update(
                holder["record"],
                state=RETRYING,
                phase="artifact_corrupt",
                message=redact(failure.message)[:400],
                error_code="artifact_corrupt",
            )
            self._log_event(
                "artifact_corrupt",
                artifact=entry["artifact_id"],
                path=local_path,
                severity="warning",
                note="credit dropped for an unreadable container; payload bytes kept",
            )

    def _promote(self, local_path: str, *, size: int | None = None,
                 sha256: str | None = None) -> Path:
        """Move the verified staged copy onto the manifest's own path.

        `hub.download` stops at `.staged` because a model install promotes a
        whole manifest at once; provisioning consumes one artifact before it
        unpacks it, so that one hop happens here, once and atomically. A re-run
        finds the final file already in place and credits it without a copy --
        but only when those bytes are the bytes this pass was pinned to get. An
        older manifest identity installed a payload for a different revision at
        the same path, and handing that file forward would install bytes no
        digest in this pass ever proved while claiming the pinned revision. When
        the pin says the file in place is not the one this pass verified, the
        verified copy this pass downloaded replaces it, and the replacement is
        logged because it retires bytes a reader could otherwise count on.
        """
        final = contained_path(self.root, local_path)
        staged = staged_path(self.root, RUNNER_MODEL_ID, local_path)
        staged_ready = staged.is_file() and not staged.is_symlink()
        if final.is_file() and not final.is_symlink():
            if _payload_matches_pin(final, size, sha256):
                return final
            if not staged_ready:
                raise RuntimeSetupError(
                    "artifact_not_staged",
                    f"{local_path}: the file in place does not match the pin and no "
                    "verified copy is staged to replace it; press Repair to re-provision it",
                    artifact=local_path,
                )
            self._log_event(
                "stale_payload_replaced",
                path=local_path,
                found_bytes=final.stat().st_size,
                pinned_bytes=size,
                severity="warning",
                note="a payload installed under an older manifest identity held this "
                     "path; the copy verified against the pin this pass replaces it",
            )
        elif not staged_ready:
            raise RuntimeSetupError(
                "artifact_not_staged",
                f"{local_path}: the verified copy is not staged where the transport left it; "
                "press Repair to re-provision it",
                artifact=local_path,
            )
        final.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.replace(str(staged), str(final))
        except OSError as error:
            raise RuntimeSetupError(
                "artifact_promotion_failed",
                f"{local_path}: the verified copy could not be installed: {error}",
                artifact=local_path,
            ) from error
        return final

    def _tools(self, holder: MutableMapping[str, Any]) -> dict[str, Path]:
        """Absolute paths for the private uv binary and the managed interpreter."""
        tools: dict[str, Path] = {}
        for entry in holder["record"].get("manifest") or ():
            kind = entry.get("kind")
            local_path = entry.get("local_path")
            if kind not in ("uv_binary", "python") or not local_path:
                continue
            unpacked = Path(str(contained_path(self.root, local_path)) + ".unpacked")
            if kind == "uv_binary":
                found = _locate(unpacked, ("uv.exe", "uv"))
                if found:
                    tools["uv"] = found
            else:
                found = _locate(unpacked, ("python.exe", "python3.10", "python3", "python"))
                if found and "python" not in tools:
                    tools["python"] = found
        return tools

    def _build_environments(self, report, holder: MutableMapping[str, Any], profiles) -> dict:
        """Build one environment per pinned stack and install its pinned wheels.

        Compatible workers share an environment: the name comes from the stack
        they pin, so profiles that agree are grouped, that venv is created once,
        and uv is asked ONCE for the union of that group's wheels and PyPI pins
        -- the shared interpreter, its packages and its uv cache are built,
        installed and credited a single time. Workers whose pins disagree keep
        their own environment, because one venv cannot hold two builds of the
        same package: today torch 2.5.1+cu124 for the Hunyuan workers and
        torch 2.4.0+cu124 for Hi3DGen land in separate venvs, and uv is never
        asked to choose which of the two the other worker runs on. Nothing is
        added to a PATH: the runner stays reachable only through the absolute
        interpreter paths recorded here.
        """
        tools = self._tools(holder)
        if "uv" not in tools or "python" not in tools:
            missing = "uv" if "uv" not in tools else "the pinned CPython"
            raise RuntimeSetupError(
                "tool_missing",
                f"The private {missing} was not unpacked where the manifest says; "
                "press Repair to re-provision it.",
                artifact=missing,
            )
        uv = tools["uv"]
        base_python = tools["python"]
        cache = self.root / "cache"
        cache.mkdir(parents=True, exist_ok=True)
        env_environment = _child_environment(UV_CACHE_DIR=str(cache))
        manifest = tuple(holder["record"].get("manifest") or ())
        groups = environment_groups(profiles)
        environments: dict[str, dict[str, Any]] = {}
        for name, group in groups.items():
            labels = ", ".join(PROFILES[profile]["name"] for profile in group)
            if len(group) > 1:
                self._log_event(
                    "environments_shared",
                    environment=name,
                    profiles=", ".join(group),
                    note="one pinned stack, one environment, built and installed once",
                )
            env_dir = self.root / "envs" / name
            venv_python = env_dir / ("Scripts" if os.name == "nt" else "bin") / (
                "python.exe" if os.name == "nt" else "python"
            )
            already_there = (env_dir / "pyvenv.cfg").is_file()
            if already_there and venv_python.is_file():
                # Measured against uv on this machine: creating an environment
                # over one that exists exits 2 ("A virtual environment already
                # exists at ..."), so an environment an earlier pass finished is
                # reused rather than rebuilt -- a Resume or a Repair must never
                # delete a stack that works, and its health checks still decide
                # whether that launcher is really this environment's own.
                report("running", "installing", f"Reusing the {labels} environment")
                self._log_event(
                    "environment_reused",
                    environment=name,
                    profiles=", ".join(group),
                    note="an earlier pass built it; the health checks still verify it",
                )
            else:
                # A marked environment whose launcher is gone is half-built: it
                # is cleared and recreated, never trusted, and never left as a
                # directory uv would refuse to write over.
                flags = ("--clear",) if already_there else ()
                report("running", "installing", f"Building the {labels} environment")
                code, out, err = _spawn(
                    [str(uv), "venv", str(env_dir), "--python", str(base_python), *flags],
                    cwd=self.root,
                    env=env_environment,
                    timeout=RUNTIME_SUBPROCESS_TIMEOUT,
                )
                if code != 0:
                    raise RuntimeSetupError(
                        "environment_failed",
                        f"uv could not create the environment {name} for {labels}: "
                        f"{redact(err or out)[:300]}",
                        artifact=name,
                    )
            if not venv_python.is_file():
                raise RuntimeSetupError(
                    "environment_python_missing",
                    f"The environment {name} for {labels} has no interpreter at {venv_python}; "
                    "press Repair to rebuild it.",
                    artifact=name,
                )
            group_wheels = tuple(
                entry
                for entry in manifest
                if entry.get("kind") == "wheel"
                and any(profile in (entry.get("profiles") or ()) for profile in group)
            )
            conflicts = pinned_build_conflicts(group_wheels)
            if conflicts:
                # Checked before uv is asked, so a contradictory manifest cannot
                # leave an environment holding one of two pinned builds.
                raise RuntimeSetupError(
                    "environment_dependency_conflict",
                    f"One environment cannot carry two builds of the same package: "
                    + "; ".join(conflicts)
                    + f". The workers that pin them are {labels}; nothing was installed "
                    f"into {name}. Re-pin the manifest or keep these workers on separate stacks.",
                    artifact=name,
                )
            wheels = tuple(
                dict.fromkeys(
                    str(contained_path(self.root, entry["local_path"])) for entry in group_wheels
                )
            )
            pins = tuple(
                dict.fromkeys(
                    pin for profile in group for pin in PROFILES[profile].get("pypi_pins", ())
                )
            )
            code, out, err = _spawn(
                [str(uv), "pip", "install", "--python", str(venv_python), "--link-mode", "copy",
                 *wheels, *pins],
                cwd=self.root,
                env=env_environment,
                timeout=RUNTIME_SUBPROCESS_TIMEOUT * 4,
            )
            if code != 0:
                raise RuntimeSetupError(
                    "wheel_install_failed",
                    f"uv refused the pinned wheels for {labels} in {name}: {redact(err or out)[:300]}. "
                    "The pinned stack is checked against this interpreter; nothing was "
                    "substituted silently.",
                    artifact=name,
                )
            for optional in dict.fromkeys(
                pin
                for profile in group
                for pin in PROFILES[profile].get("optional_pypi_pins", ())
            ):
                code, out, err = _spawn(
                    [str(uv), "pip", "install", "--python", str(venv_python), optional],
                    cwd=self.root,
                    env=env_environment,
                    timeout=RUNTIME_SUBPROCESS_TIMEOUT,
                )
                if code != 0:
                    self._log_event(
                        "optional_dependency_skipped",
                        profiles=", ".join(group),
                        environment=name,
                        spec=optional,
                        detail=redact(err or out)[:200],
                    )
            self._install_adapters(report, holder, group, env_dir)
            record = {
                "env": name,
                "directory": str(env_dir),
                "python": str(venv_python),
                "uv": str(uv),
                "base_python": str(base_python),
            }
            # Every worker of a shared group reads back the same launcher, so
            # ``daemon._inference`` verifies each one through
            # ``runtime.environment_interpreter`` against that one directory.
            for profile in group:
                environments[profile] = dict(record)
        return environments

    def _member_base(self, unpacked: Path, members: tuple[str, ...]) -> tuple[Path, list[str]]:
        """Where the pinned member paths sit inside an unpacked archive.

        The member contract in ``ADAPTERS`` states paths relative to the
        repository, because that is the level upstream's own relative imports
        mean. A codeload tarball, measured on all three pinned routes on
        2026-11-21, roots its whole tree at one directory named
        ``<repo>-<revision>/`` above that level -- a name the contract cannot
        carry, since it is derived from the revision the manifest pins
        separately. So the base is whichever level holds every pinned member:
        the unpacked root first, then that one directory below it. The return is
        that base plus the members missing at every level tried, so a refusal
        still names what the tree lost.
        """
        wanted = tuple(members)
        if not unpacked.is_dir():
            return unpacked, list(wanted)
        bases = [unpacked]
        bases += [child for child in sorted(unpacked.iterdir()) if child.is_dir()]
        for base in bases:
            if all((base / member).exists() for member in wanted):
                return base, []
        missing = [
            member
            for member in wanted
            if not any((base / member).exists() for base in bases)
        ]
        return unpacked, missing

    def _install_adapters(self, report, holder, group, env_dir) -> None:
        """Install the pinned adapter code into the environment's own site-packages.

        An unpacked archive is not importable: the worker resolves packages
        through the environment it was launched from, and the isolation health
        check refuses a search path that reaches any tree outside it. So the
        pinned geometry code is copied out of the verified unpacked archive and
        into THIS environment, which is also what removes upstream's own
        ``sys.path.insert`` need -- 2.1's geometry package is the inner
        ``hy3dshape/hy3dshape`` directory, installed here under the plain name.

        The copy is stated as a contract per adapter in ``ADAPTERS`` (source
        inside the archive against destination under ``site-packages``), and the
        tree is checked against ``members`` first: those are exactly the files
        upstream's own ``__init__.py`` relative-imports at the pinned revision,
        so a tree that lost one is refused by name here instead of handing the
        worker a package whose import dies mid-inference. Code with no stated
        contract stays unpacked-only -- inventing an import path for it would be
        a guess, and nothing imports it yet.

        Idempotent like the tools around it: the archive payload and its
        ``.unpacked`` tree stay on disk, a completed install carries its own
        marker, and a re-run credits it without touching the environment.
        """
        site = _site_of(Path(env_dir))
        if site is None:
            raise RuntimeSetupError(
                "environment_site_missing",
                f"the environment {Path(env_dir).name} carries no site-packages its own layout "
                f"names (Lib/site-packages on Windows, lib/pythonX.Y/site-packages elsewhere): "
                f"the pinned adapter code has nowhere inside this environment to install.",
                artifact=Path(env_dir).name,
            )
        manifest = tuple(holder["record"].get("manifest") or ())
        codes = tuple(dict.fromkeys(
            code
            for profile in group
            for code in PROFILES[profile].get("adapters", ())
        ))
        for code in codes:
            adapter = ADAPTERS.get(code)
            if adapter is None:
                raise RuntimeSetupError(
                    "adapter_unknown",
                    f"Worker profiles {', '.join(group)} pin adapter code {code}, which names no "
                    f"pinned repository: {', '.join(sorted(ADAPTERS))}. Re-pin the manifest.",
                    artifact=code,
                )
            contract = tuple(adapter.get("install") or ())
            if not contract:
                self._log_event(
                    "adapter_unpack_only",
                    adapter=code,
                    note="no pinned import contract is stated, so nothing is installed",
                )
                continue
            source = None
            for entry in manifest:
                if entry.get("kind") != "source_archive":
                    continue
                if str(entry.get("revision") or "") != adapter["revision"]:
                    continue
                source = entry
                break
            if source is None:
                raise RuntimeSetupError(
                    "adapter_not_provisioned",
                    f"{code}: no source archive at revision {adapter['revision']} was transferred into "
                    f"this runner, so its geometry code cannot be installed; press Repair on the Runner "
                    f"card to re-provision it.",
                    artifact=code,
                )
            unpacked = Path(str(contained_path(self.root, source["local_path"])) + ".unpacked")
            base, absent = self._member_base(unpacked, tuple(adapter.get("members") or ()))
            if absent:
                raise RuntimeSetupError(
                    "adapter_tree_incomplete",
                    f"{code}: the unpacked tree for revision {adapter['revision']} is missing "
                    + "; ".join(absent)
                    + f", so upstream's own eager-import contract for {adapter['import_package']} "
                    "cannot be met at that revision; press Repair to re-provision the adapter code",
                    artifact=code,
                )
            if (site / f".sculptr-adapter-{code}").is_file():
                continue
            report(
                "running",
                "installing",
                f"Installing the {adapter['import_package']} code into the environment",
            )
            for source_name, destination in contract:
                origin = base / source_name
                target = site / destination
                try:
                    if origin.is_dir():
                        shutil.copytree(origin, target, dirs_exist_ok=True)
                    else:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(origin, target)
                except OSError as error:
                    raise RuntimeSetupError(
                        "adapter_install_failed",
                        f"{code}: the pinned {adapter['import_package']} code could not be copied into "
                        f"{site}: {error}; press Repair to rebuild the environment",
                        artifact=code,
                    ) from error
            (site / f".sculptr-adapter-{code}").touch()
            self._log_event(
                "adapter_code_installed",
                adapter=code,
                environment=str(env_dir),
                package=str(adapter["import_package"]),
                revision=str(adapter["revision"]),
                note="installed from the verified unpacked archive into this environment",
            )

    def _health(self, report, holder, profiles, environments) -> dict:
        """Run the child-process health checks that decide whether to claim ready."""
        results: dict[str, dict] = {}
        for profile in profiles:
            interpreter = Path(environments[profile]["python"])
            # The persisted state is allowed to name an interpreter without a
            # directory (an older record, or a half-written one), and this check
            # re-runs against whatever is on disk. Reading the key strictly would
            # turn that record into a crash inside the daemon rather than into an
            # honest failure, which is the difference between a card that says
            # "needs Repair" and an engine that dies at startup.
            directory = str(environments[profile].get("directory") or "")
            checks: dict[str, dict] = {}
            failed: tuple[str, ...] = ()
            # A pinned wheel stack is only usable if the interpreter that runs
            # the worker is THIS environment's own launcher and sees no foreign
            # package tree. That question is decided apart from the wheel
            # checks, because a stack can be perfectly pinned and still be
            # reachable only through another interpreter's packages.
            probe = self._probe(interpreter, _ISOLATION_CODE, "isolation")
            payload = probe.get("payload") or {}
            isolation = (
                environment_isolation(Path(directory), payload)
                if payload and directory
                else {
                    "ok": False,
                    "detail": redact(
                        probe.get("detail")
                        or ("the record names an interpreter but no environment directory"
                            if payload else "the isolation probe printed nothing")
                    ),
                }
            )
            checks["environment"] = isolation
            if not isolation["ok"]:
                failed = failed + ("environment",)
            for name in PROFILES[profile].get("health_checks", ()):
                report("verifying", "verifying", f"Checking {PROFILES[profile]['name']}")
                if name in ("python", "torch", "cuda"):
                    if "torch" not in checks:
                        checks["torch"] = self._probe(interpreter, _TORCH_CODE, "torch")
                    result = checks["torch"]
                    # The envelope says the child ran and what it answered overall;
                    # the versions, the device and the byte counts are the child's
                    # own payload. Reading them off the envelope is what turned a
                    # passing child into a failed profile and left torch at null.
                    reported = checks["torch"].get("payload") or {}
                    if name == "python":
                        result = {
                            "ok": bool(reported.get("python")),
                            "detail": f"interpreter reports {reported.get('python') or 'nothing'}",
                        }
                    elif name == "cuda":
                        result = {
                            "ok": bool(reported.get("cuda_available")),
                            "detail": (
                                f"CUDA {reported.get('cuda')} on {reported.get('device')}, "
                                f"kernel allocated {reported.get('allocated_bytes')} bytes"
                                if reported.get("cuda_available")
                                else "torch reports no usable CUDA device"
                            ),
                        }
                elif name in ("spconv", "xformers"):
                    result = self._probe(
                        interpreter,
                        _SPCONV_CODE if name == "spconv" else _XFORMERS_CODE,
                        name,
                        cross=torch_version((checks.get("torch") or {}).get("payload") or {}),
                    )
                elif name == "dependencies":
                    result = self._probe(
                        interpreter,
                        _dependency_probe_code(profile),
                        "dependency",
                    )
                else:
                    # A check name that nothing implements is a claim with no
                    # evidence behind it. It fails here rather than silently
                    # reusing another profile's probe, which is what let the
                    # old fixed support list answer a question this profile
                    # never asked.
                    result = {
                        "ok": False,
                        "detail": (
                            f"health check {name} has no probe: the manifest claims "
                            "something nothing verifies"
                        ),
                    }
                checks[name] = result
                if not result.get("ok"):
                    failed = failed + (name,)
            for code in PROFILES[profile].get("adapters", ()):
                package = str((ADAPTERS.get(code) or {}).get("import_package") or "")
                if not package:
                    # Transferred code whose import contract was never verified gets
                    # NO adapter check: there is nothing to prove, and inventing an
                    # import path for someone else's package would be a guess.
                    continue
                name = f"adapter:{code}"
                report("verifying", "verifying", f"Checking adapter {code}")
                result = self._probe(interpreter, _adapter_probe_code(package), "adapter")
                checks[name] = result
                if not result.get("ok"):
                    # An adapter that does not import is a hard failure: the worker
                    # would otherwise call the failure an inference mystery, and a
                    # pinned generation whose own package graph cannot import is not
                    # a capability this build may advertise.
                    failed = failed + (name,)
            reported = (checks.get("torch") or {}).get("payload") or {}
            results[profile] = {
                "healthy": not failed,
                "failed": failed,
                "checks": checks,
                "torch": reported.get("torch"),
                "cuda": reported.get("cuda"),
                "cuda_available": reported.get("cuda_available"),
                "device": reported.get("device"),
            }
        return results

    def _probe(self, interpreter: Path, code: str, kind: str, cross: str | None = None) -> dict:
        """Run one check in a child process and report what it actually said.

        The child, not this process, imports the stack: the wheels are built for
        the managed interpreter's ABI, and importing them in Blender's bundled
        Python would be a different ABI and would also put torch inside Blender,
        which the brief forbids and which was observed to crash the app.
        """
        code_value, out, err = _spawn(
            [str(interpreter), "-E", "-u", "-c", code],
            cwd=self.root,
            env=_probe_environment(),
            timeout=RUNTIME_SUBPROCESS_TIMEOUT,
        )
        if code_value != 0 or not out:
            return {
                "ok": False,
                "detail": redact(err or f"child exited {code_value}, no output")[:300],
                "code": code_value,
            }
        payload: dict[str, Any] = {}
        for line in out.splitlines():
            line = line.strip()
            if line.startswith("{") and line.endswith("}"):
                try:
                    payload = json.loads(line)
                except ValueError:
                    payload = {}
        if not payload:
            return {"ok": False, "detail": redact(out)[:300], "code": code_value}
        ok = bool(payload)
        detail = ""
        if kind == "torch":
            ok = bool(payload.get("torch"))
            detail = f"torch {payload.get('torch')}; CUDA {payload.get('cuda') or 'not reported'}"
        elif kind in ("spconv", "xformers"):
            declared = str(payload.get("torch") or "")
            if cross and declared and declared.split("+")[0] != cross.split("+")[0]:
                # A wheel compiled for another torch build is a hard failure, not
                # a warning: it would import and then crash inside a kernel.
                return {
                    "ok": False,
                    "detail": (
                        f"{kind} reports torch {declared} against torch {cross}: "
                        "the pinned wheel and the interpreter stack are ABI-incompatible"
                    ),
                }
            detail = f"{kind} {payload.get(kind)}; torch {declared or cross or 'not reported'}"
        elif kind == "dependency":
            deficits, optional_missing = _dependency_shortfall(payload)
            pins = payload.get("pins") or ()
            ok = bool(pins) and not deficits
            if not pins:
                detail = "the dependency probe was handed no pinned distributions to verify"
            elif ok:
                detail = (
                    f"{len(pins)} pinned distributions present at their pinned versions"
                )
                if optional_missing:
                    detail += f"; optional not installed: {', '.join(optional_missing)}"
            else:
                detail = f"the pins this profile declares are not what it carries: {'; '.join(deficits)}"
        elif kind == "adapter":
            failure = payload.get("import_error")
            ok = failure is None
            detail = (
                f"adapter {payload.get('package')} imports at {payload.get('file') or 'no file reported'}"
                if ok
                else f"adapter package {payload.get('package')} does not import: {failure}"
            )
        return {"ok": ok, "detail": detail, "payload": payload}

    def _persist(self, profiles, environments, health) -> None:
        """Persist the runner state atomically, keeping the previous healthy version."""
        previous = read_state(self.models_directory) or {}
        carried = previous.get("profiles") or {}
        merged: dict[str, dict] = {}
        for profile in profiles:
            # Several workers can name the same environment now that compatible
            # stacks share one venv: each entry keeps its own health, but the
            # env/directory/python triple is identical for workers of one stack,
            # which is what lets ``daemon._inference`` verify each worker against
            # that one launcher for free.
            merged[profile] = {
                "env": environments[profile]["env"],
                "directory": environments[profile]["directory"],
                "python": environments[profile]["python"],
                "healthy": bool(health.get(profile, {}).get("healthy")),
                "failed": health.get(profile, {}).get("failed", ()),
                "torch": health.get(profile, {}).get("torch"),
                "cuda": health.get(profile, {}).get("cuda"),
                "device": health.get(profile, {}).get("device"),
                "cuda_available": health.get(profile, {}).get("cuda_available"),
                "memory_note": PROFILES[profile].get("memory_note"),
                "version": RUNNER_VERSION,
            }
        # A failed upgrade keeps the older healthy environment reachable; nothing
        # here deletes a runtime that is still working.
        for profile, info in carried.items():
            if profile not in merged and info.get("healthy"):
                merged[profile] = dict(info)
        payload = {
            "schema": 1,
            "version": RUNNER_VERSION,
            "runner_version": RUNNER_VERSION,
            "platform": platform_key(os.name, platform.machine()),
            # The card asks whether provisioning finished, and only this writer can
            # answer it: it runs after every pinned artifact closed and the
            # environments were built. A later install keeps the first stamp so the
            # record stays one fact rather than a moving date.
            "installed_at": previous.get("installed_at") or time.time(),
            "profiles": merged,
            "weights_downloaded": False,
            "note": (
                "Provisioning installs the execution environment and pinned adapter code; "
                "model weights stay under the model-specific download controls."
            ),
        }
        atomic_write_json(self.root / STATE_FILE, payload)

    def health(self, profiles: Iterable[str] | None = None) -> dict:
        """Re-run health checks against persisted environments and report the truth."""
        state = read_state(self.models_directory) or {}
        recorded = state.get("profiles") or {}
        wanted = tuple(profiles) if profiles else tuple(recorded)
        results: dict[str, dict] = {}
        changed = False
        for profile in wanted:
            info = dict(recorded.get(profile) or {})
            interpreter = info.get("python")
            if not interpreter or not Path(interpreter).is_file():
                results[profile] = {
                    "healthy": False,
                    "failed": ("environment",),
                    "detail": "environment missing",
                }
                changed = True
                # The persisted claim has to stop saying "healthy" once the
                # interpreter it named is gone; the next start would otherwise
                # be refused by a state that still advertises a working card.
                info.update({"healthy": False, "failed": ("environment",)})
                recorded[profile] = info
                continue
            outcome = self._check(
                (profile,),
                {profile: {"python": interpreter, "directory": info.get("directory") or ""}},
            )
            results[profile] = outcome.get(profile, {"healthy": False})
            if outcome.get(profile, {}).get("healthy") != info.get("healthy"):
                changed = True
                info.update({"healthy": outcome[profile].get("healthy"),
                             "failed": outcome[profile].get("failed", ())})
                recorded[profile] = info
        if changed:
            state["profiles"] = recorded
            atomic_write_json(self.root / STATE_FILE, state)
        return results

    def _check(self, profiles, environments) -> dict:
        """Health checks without UI reporting: the same code path, no progress."""
        return self._health(lambda *args, **kwargs: None, {}, profiles, environments)

    def uninstall(self, report, cancelled) -> dict:
        """Explicit removal of runner-owned environments; weights and caches stay.

        Only environment directories are deleted, and the deletion is driven by
        the directory, not by the worker: an environment that several workers
        share is removed once, named for every worker it carries, and never a
        second time for the next worker that runs on it. A runtime still serving
        a worker that is not being uninstalled is never touched.
        """
        state = read_state(self.models_directory) or {}
        recorded = state.get("profiles") or {}
        # Which workers each environment directory serves, now that compatible
        # stacks share one directory.
        served: dict[str, list[str]] = {}
        for profile, info in recorded.items():
            directory = info.get("directory")
            if directory:
                served.setdefault(str(Path(directory)), []).append(profile)
        removed: list[str] = []
        deleted: set[str] = set()
        for profile, info in recorded.items():
            if cancelled():
                raise CancelledError()
            directory = info.get("directory")
            if directory:
                target = Path(directory)
                key = str(target)
                if target.parent == self.root / "envs":
                    if key not in deleted and target.exists():
                        names = ", ".join(
                            PROFILES.get(worker, {}).get("name", worker)
                            for worker in served.get(key, [profile])
                        )
                        report("running", "uninstalling", f"Removing the {names} environment")
                        shutil.rmtree(target, ignore_errors=True)
                        deleted.add(key)
                    if key in deleted:
                        removed.append(profile)
            info["healthy"] = False
        state["profiles"] = recorded
        state["runner_version"] = None
        # An uninstall is not an install: the card must stop saying installed.
        state["installed_at"] = None
        atomic_write_json(self.root / STATE_FILE, state)
        return {"removed": removed}


def torch_version(record: Mapping[str, Any] | None) -> str | None:
    """The torch build the interpreter health check reported, for ABI cross-checks."""
    if not record:
        return None
    value = record.get("torch")
    return str(value) if value else None
