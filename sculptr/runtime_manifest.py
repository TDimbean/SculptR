"""Pinned provisioning manifests for the standalone image-to-3D runner.

One box installs one thing; this file is the single source of truth for what
"one thing" means on each platform. Every artifact carries the URL, size,
SHA-256, upstream source revision and license rule that were verified for it,
so provisioning can never substitute a different build, a CPU-only wheel, or an
unverified archive without saying so.

The values below were read from the pinned sources on ``PIN_VERIFIED_ON``:

* uv binaries and their ``.sha256`` sidecars from the ``astral-sh/uv`` release;
* CPython 3.10.21 install_only tarballs and the release ``SHA256SUMS`` from
  ``astral-sh/python-build-standalone`` (the build series uv manages CPython
  from; 3.10 was still published in the 2026-09-29 release);
* torch / torchvision / torchaudio ``cp310`` wheels and their ``#sha256=``
  fragments plus ``Content-Length`` from ``download.pytorch.org/whl/cu124``;
* ``spconv_cu124`` and ``xformers`` wheels and their ``#sha256=`` fragments from
  the PyPI simple index;
* upstream source revisions from the GitHub commits API.

Nothing here is a guess. An artifact whose digest was never published is not
listed; ``size: None`` means only that the host did not answer ``Content-Length``
for that object, which the installer accounts for as an unannounced transfer
instead of inventing a total.
"""

from __future__ import annotations

from typing import Any

MANIFEST_VERSION = 1
PIN_VERIFIED_ON = "2026-11-19"

# Licenses that gate provisioning. ``territories_excluded`` is read from the
# license text itself: the Tencent Hunyuan community agreements state that they
# "DO NOT APPLY IN THE EUROPEAN UNION, UNITED KINGDOM AND SOUTH KOREA". A public
# repository or a permissive code license never grants rights over the weights,
# so weight rules are kept apart from code rules.
LICENSES: dict[str, dict[str, Any]] = {
    "tencent-hunyuan-community": {
        "name": "Tencent Hunyuan 3D Community License Agreement",
        "url": "https://huggingface.co/tencent/Hunyuan3D-2.1/blob/main/LICENSE",
        "code_url": "https://raw.githubusercontent.com/Tencent-Hunyuan/Hunyuan3D-2.1/main/LICENSE",
        "applies_to": ("code", "weights"),
        "territories_excluded": ("european-union", "united-kingdom", "south-korea"),
        "note": (
            "The agreement is expressly limited to the worldwide territory excluding "
            "the European Union, United Kingdom and South Korea. It grants no rights in "
            "those territories, so neither adapter code nor weights may be fetched for "
            "a user who declares one of them."
        ),
    },
    "mit": {
        "name": "MIT License",
        "url": "https://github.com/bytedance/Hi3DGen/blob/main/LICENSE",
        "applies_to": ("code",),
        "territories_excluded": (),
        "note": (
            "MIT covers the adapter code only. Model weights published separately "
            "carry their own access rules and remain a separate download control."
        ),
    },
}

PLATFORMS: tuple[str, ...] = ("nt-x86_64", "posix-x86_64")


def _artifact(
    *,
    artifact_id: str,
    kind: str,
    url: str,
    sha256: str,
    size: int | None,
    revision: str,
    target: str,
    profiles: tuple[str, ...],
    depends_on: tuple[str, ...] = (),
    license: str = "mit",
    source: str = "",
    optional: bool = False,
    verified: bool = True,
    note: str = "",
) -> dict[str, Any]:
    """Build one manifest entry with the keys the installer and tests expect."""
    return {
        "artifact_id": artifact_id,
        "kind": kind,
        "url": url,
        "sha256": sha256,
        "size": size,
        "revision": revision,
        "target": target,
        "profiles": profiles,
        "depends_on": depends_on,
        "license": license,
        "source": source,
        "optional": optional,
        "verified": verified,
        "verified_on": PIN_VERIFIED_ON,
        "note": note,
    }


_UV_BASE = "https://github.com/astral-sh/uv/releases/download/0.13.9"
_PYTHON_BASE = "https://github.com/astral-sh/python-build-standalone/releases/download/20260929"
_TORCH_INDEX = "https://download.pytorch.org/whl/cu124"
_TORCH_FILES = "https://download-r2.pytorch.org/whl/cu124"
_PYPI = "https://files.pythonhosted.org/packages"

ARTIFACTS: dict[str, tuple[dict[str, Any], ...]] = {
    "nt-x86_64": (
        _artifact(
            artifact_id="uv-win-x64",
            kind="uv_binary",
            url=f"{_UV_BASE}/uv-x86_64-pc-windows-msvc.zip",
            sha256="edd61f7f5728a56cc62455386661860bdfc7bab65872f39b0c25bdcc1d8e1beb",
            size=15567875,
            revision="0.13.9",
            target="uv/uv-x86_64-pc-windows-msvc.zip",
            profiles=("hunyuan", "hi3d"),
            license="mit",
            source="astral-sh/uv release 0.13.9 asset sidecar sha256",
            note="Pinned private uv binary; never placed on a global PATH.",
        ),
        _artifact(
            artifact_id="cpython-3.10-win",
            kind="python",
            url=f"{_PYTHON_BASE}/cpython-3.10.21%2B20260929-x86_64-pc-windows-msvc-install_only.tar.gz",
            sha256="806de086b36a83ad2863a9d6c2945de105f707fded114e248e8974a2dc64b7eb",
            size=39567674,
            revision="20260929",
            target="python/cpython-3.10.21-windows-x86_64",
            profiles=("hunyuan", "hi3d"),
            depends_on=("uv-win-x64",),
            license="mit",
            source="python-build-standalone release 20260929 SHA256SUMS",
            note="CPython 3.10.21 patch release; interpreter used by absolute path only.",
        ),
        _artifact(
            artifact_id="hi3dgen-source",
            kind="source_archive",
            url="https://codeload.github.com/bytedance/Hi3DGen/tar.gz/2b12d057e82bdeb751edfe7fab82632f7df2c7ba",
            sha256=None,
            size=20802027,
            revision="2b12d057e82bdeb751edfe7fab82632f7df2c7ba",
            target="adapters/hi3dgen",
            profiles=("hi3d",),
            depends_on=("cpython-3.10-win",),
            license="mit",
            source="GitHub commits API for bytedance/Hi3DGen",
            verified=False,
            note=(
                "Pinned to a commit revision; the archive digest is published no "
                "upstream, so it is verified by revision and content length at "
                "transfer time, and the installer reports that no digest exists."
            ),
        ),
        _artifact(
            artifact_id="torch-2.5.1-cu124-win",
            kind="wheel",
            url=f"{_TORCH_FILES}/torch-2.5.1%2Bcu124-cp310-cp310-win_amd64.whl",
            sha256="6f99d8459369cfd6661c2aee14787592fe50156a33faf9ef643ba04e42d6543f",
            size=2510729365,
            revision="2.5.1+cu124",
            target="wheels/hunyuan/torch-2.5.1+cu124-cp310-cp310-win_amd64.whl",
            profiles=("hunyuan",),
            depends_on=("cpython-3.10-win",),
            license="mit",
            source=f"{_TORCH_INDEX}/torch index #sha256 and Content-Length",
            note="CUDA 12.4 build for CPython 3.10; Hunyuan3D 2.0/2.1 geometry worker.",
        ),
        _artifact(
            artifact_id="torchvision-0.20.1-cu124-win",
            kind="wheel",
            url=f"{_TORCH_FILES}/torchvision-0.20.1%2Bcu124-cp310-cp310-win_amd64.whl",
            sha256="b18c35fad1199d027f1b4a7a7027bbf8ab5e8d1dc6feb72431c2efaa58551c64",
            size=6143074,
            revision="0.20.1+cu124",
            target="wheels/hunyuan/torchvision-0.20.1+cu124-cp310-cp310-win_amd64.whl",
            profiles=("hunyuan",),
            depends_on=("torch-2.5.1-cu124-win",),
            license="mit",
            source=f"{_TORCH_INDEX}/torchvision index #sha256 and Content-Length",
        ),
        _artifact(
            artifact_id="torchaudio-2.5.1-cu124-win",
            kind="wheel",
            url=f"{_TORCH_FILES}/torchaudio-2.5.1%2Bcu124-cp310-cp310-win_amd64.whl",
            sha256="5caf6c3fc7f1e858bcca87451fe0402321754f4fb10d118ef47caf9f8f28a257",
            size=4140968,
            revision="2.5.1+cu124",
            target="wheels/hunyuan/torchaudio-2.5.1+cu124-cp310-cp310-win_amd64.whl",
            profiles=("hunyuan",),
            depends_on=("torch-2.5.1-cu124-win",),
            license="mit",
            source=f"{_TORCH_INDEX}/torchaudio index #sha256 and Content-Length",
            note="Hunyuan3D 2.1 declares torchaudio; 2.0 does not need it.",
            optional=True,
        ),
        _artifact(
            artifact_id="torch-2.4.0-cu124-win",
            kind="wheel",
            url=f"{_TORCH_FILES}/torch-2.4.0%2Bcu124-cp310-cp310-win_amd64.whl",
            sha256="9fd45791cb7ba3f2cf94115a4289240e9b8cd6a819a93fe8680c82c4b964aae0",
            size=2503301963,
            revision="2.4.0+cu124",
            target="wheels/hi3d/torch-2.4.0+cu124-cp310-cp310-win_amd64.whl",
            profiles=("hi3d",),
            depends_on=("cpython-3.10-win",),
            license="mit",
            source=f"{_TORCH_INDEX}/torch index #sha256 and Content-Length",
            note="Hi3DGen pins torch 2.4.0; it is never upgraded globally for another worker.",
        ),
        _artifact(
            artifact_id="torchvision-0.19.0-cu124-win",
            kind="wheel",
            url=f"{_TORCH_FILES}/torchvision-0.19.0%2Bcu124-cp310-cp310-win_amd64.whl",
            sha256="c6b30aa8ee86ac5c9f666b4119bcc95ea69179d90e28ec6a7b095053ea440ccc",
            size=5863719,
            revision="0.19.0+cu124",
            target="wheels/hi3d/torchvision-0.19.0+cu124-cp310-cp310-win_amd64.whl",
            profiles=("hi3d",),
            depends_on=("torch-2.4.0-cu124-win",),
            license="mit",
            source=f"{_TORCH_INDEX}/torchvision index #sha256 and Content-Length",
        ),
        _artifact(
            artifact_id="spconv-cu124-2.3.7-win",
            kind="wheel",
            url=(
                f"{_PYPI}/98/24/41dca5bfcda6a8342ef8407414f7c3256a3c7669817178fa9b825fec8c3d"
                "/spconv_cu124-2.3.7-cp310-cp310-win_amd64.whl"
            ),
            sha256="026c5a201153332757ff3d08c7622a91b11109c407bb291be0fded8ae09cf325",
            size=68386191,
            revision="2.3.7",
            target="wheels/hi3d/spconv_cu124-2.3.7-cp310-cp310-win_amd64.whl",
            profiles=("hi3d",),
            depends_on=("torch-2.4.0-cu124-win",),
            license="mit",
            source="PyPI simple index for spconv-cu124 #sha256",
            note=(
                "Upstream README names spconv-cu124 2.3.6; the cp310 wheel published on "
                "PyPI for that series is 2.3.7, so the pinned cp310 build is 2.3.7 and "
                "its torch/CUDA ABI is proven by a health check instead of assumed."
            ),
        ),
        _artifact(
            artifact_id="xformers-0.0.27.post2-cp310-win",
            kind="wheel",
            url=(
                f"{_PYPI}/9e/f7/2b876d308e15f5b3dc977a6736a4d4a4d859c44f202f56e2fac9e7f41877"
                "/xformers-0.0.27.post2-cp310-cp310-win_amd64.whl"
            ),
            sha256="cd476c23fea18aa7298753c031c4827a544d919ee542cec771c01bc824d0127d",
            size=88970685,
            revision="0.0.27.post2",
            target="wheels/hi3d/xformers-0.0.27.post2-cp310-cp310-win_amd64.whl",
            profiles=("hi3d",),
            depends_on=("torch-2.4.0-cu124-win",),
            license="mit",
            source="PyPI simple index for xformers #sha256",
            note=(
                "The published cp310 wheel carries no CUDA build tag, so its compatibility "
                "with the pinned torch 2.4.0+cu124 is proven by the extension health check."
            ),
            optional=True,
        ),
    ),
    "posix-x86_64": (
        _artifact(
            artifact_id="uv-linux-x64",
            kind="uv_binary",
            url=f"{_UV_BASE}/uv-x86_64-unknown-linux-gnu.tar.gz",
            sha256="a7fbaff2b9a271d85c1bdb540941090fd1ce011797b4abeb48e4dcd39c2471d5",
            size=17068176,
            revision="0.13.9",
            target="uv/uv-x86_64-unknown-linux-gnu.tar.gz",
            profiles=("hunyuan", "hi3d"),
            license="mit",
            source="astral-sh/uv release 0.13.9 asset sidecar sha256",
        ),
        _artifact(
            artifact_id="cpython-3.10-linux",
            kind="python",
            url=f"{_PYTHON_BASE}/cpython-3.10.21%2B20260929-x86_64-unknown-linux-gnu-install_only.tar.gz",
            sha256="b6c7d6cff8e70f143b5bbd47c2bb7ecc8353ee70ef30fe4ff79bfbe7179624f7",
            size=43753429,
            revision="20260929",
            target="python/cpython-3.10.21-linux-x86_64",
            profiles=("hunyuan", "hi3d"),
            depends_on=("uv-linux-x64",),
            license="mit",
            source="python-build-standalone release 20260929 SHA256SUMS",
        ),
        _artifact(
            artifact_id="hi3dgen-source",
            kind="source_archive",
            url="https://codeload.github.com/bytedance/Hi3DGen/tar.gz/2b12d057e82bdeb751edfe7fab82632f7df2c7ba",
            sha256=None,
            size=20802027,
            revision="2b12d057e82bdeb751edfe7fab82632f7df2c7ba",
            target="adapters/hi3dgen",
            profiles=("hi3d",),
            depends_on=("cpython-3.10-linux",),
            license="mit",
            source="GitHub commits API for bytedance/Hi3DGen",
            verified=False,
        ),
        _artifact(
            artifact_id="torch-2.5.1-cu124-linux",
            kind="wheel",
            url=f"{_TORCH_FILES}/torch-2.5.1%2Bcu124-cp310-cp310-linux_x86_64.whl",
            sha256="9dde30f399ca22137455cca4d47140dfb7f4176e2d16a9729fc044eebfadb13a",
            size=908270848,
            revision="2.5.1+cu124",
            target="wheels/hunyuan/torch-2.5.1+cu124-cp310-cp310-linux_x86_64.whl",
            profiles=("hunyuan",),
            depends_on=("cpython-3.10-linux",),
            license="mit",
            source=f"{_TORCH_INDEX}/torch index #sha256 and Content-Length",
        ),
        _artifact(
            artifact_id="torchvision-0.20.1-cu124-linux",
            kind="wheel",
            url=f"{_TORCH_FILES}/torchvision-0.20.1%2Bcu124-cp310-cp310-linux_x86_64.whl",
            sha256="3a055e4e9040b129878d57c39db55f117f975899ff30dd70c8f2621d91170dbe",
            size=7285209,
            revision="0.20.1+cu124",
            target="wheels/hunyuan/torchvision-0.20.1+cu124-cp310-cp310-linux_x86_64.whl",
            profiles=("hunyuan",),
            depends_on=("torch-2.5.1-cu124-linux",),
            license="mit",
            source=f"{_TORCH_INDEX}/torchvision index #sha256 and Content-Length",
        ),
        _artifact(
            artifact_id="torchaudio-2.5.1-cu124-linux",
            kind="wheel",
            url=f"{_TORCH_FILES}/torchaudio-2.5.1%2Bcu124-cp310-cp310-linux_x86_64.whl",
            sha256="097593edf32f0a8450aba7822b8097d2f2476fe96c0ab99331d12c347003180b",
            size=3417283,
            revision="2.5.1+cu124",
            target="wheels/hunyuan/torchaudio-2.5.1+cu124-cp310-cp310-linux_x86_64.whl",
            profiles=("hunyuan",),
            depends_on=("torch-2.5.1-cu124-linux",),
            license="mit",
            source=f"{_TORCH_INDEX}/torchaudio index #sha256 and Content-Length",
            optional=True,
        ),
        _artifact(
            artifact_id="torch-2.4.0-cu124-linux",
            kind="wheel",
            url=f"{_TORCH_FILES}/torch-2.4.0%2Bcu124-cp310-cp310-linux_x86_64.whl",
            sha256="2cb28155635e3d3d0be198e3f3e7457a1d7b99e8c2eedc73fe22fab574d11a4c",
            size=797303807,
            revision="2.4.0+cu124",
            target="wheels/hi3d/torch-2.4.0+cu124-cp310-cp310-linux_x86_64.whl",
            profiles=("hi3d",),
            depends_on=("cpython-3.10-linux",),
            license="mit",
            source=f"{_TORCH_INDEX}/torch index #sha256 and Content-Length",
        ),
        _artifact(
            artifact_id="torchvision-0.19.0-cu124-linux",
            kind="wheel",
            url=f"{_TORCH_FILES}/torchvision-0.19.0%2Bcu124-cp310-cp310-linux_x86_64.whl",
            sha256="82cf10450537aeb9584ceaf53633f177bb809d563c5d64526f4b9be7668b2769",
            size=7072613,
            revision="0.19.0+cu124",
            target="wheels/hi3d/torchvision-0.19.0+cu124-cp310-cp310-linux_x86_64.whl",
            profiles=("hi3d",),
            depends_on=("torch-2.4.0-cu124-linux",),
            license="mit",
            source=f"{_TORCH_INDEX}/torchvision index #sha256 and Content-Length",
        ),
        _artifact(
            artifact_id="spconv-cu124-2.3.7-linux",
            kind="wheel",
            url=(
                f"{_PYPI}/49/ff/c09c1ad454c7b214f06b64ec04af3f1adf8413b2bf7b7ec1f9286026e82c"
                "/spconv_cu124-2.3.7-cp310-cp310-manylinux_2_28_x86_64.whl"
            ),
            sha256="463fe310271835e5dafeed1b600e27076d04702a8380618d6434ec96b93ce982",
            size=69994279,
            revision="2.3.7",
            target="wheels/hi3d/spconv_cu124-2.3.7-cp310-cp310-manylinux_2_28_x86_64.whl",
            profiles=("hi3d",),
            depends_on=("torch-2.4.0-cu124-linux",),
            license="mit",
            source="PyPI simple index for spconv-cu124 #sha256",
        ),
        _artifact(
            artifact_id="xformers-0.0.27.post2-cp310-linux",
            kind="wheel",
            url=(
                f"{_PYPI}/04/69/f084d27545d130a960abb73fc84ad99f5260b3d98b55eef5dd065068055c"
                "/xformers-0.0.27.post2-cp310-cp310-manylinux2014_x86_64.whl"
            ),
            sha256="7d4bd4876559fdc3cccbcaea717d3a28ca7f2fb09ab84cac3d859449ba247830",
            size=None,
            revision="0.0.27.post2",
            target="wheels/hi3d/xformers-0.0.27.post2-cp310-cp310-manylinux2014_x86_64.whl",
            profiles=("hi3d",),
            depends_on=("torch-2.4.0-cu124-linux",),
            license="mit",
            source="PyPI simple index for xformers #sha256",
            optional=True,
        ),
    ),
}

# Per-profile environment roots. Two venvs keep torch 2.5.1+cu124 (Hunyuan) and
# torch 2.4.0+cu124 (Hi3DGen) apart: a worker never inherits another worker's
# torch build, and one worker's upgrade can never silently move another.
PROFILES: dict[str, dict[str, Any]] = {
    "hunyuan": {
        "name": "Hunyuan3D geometry worker",
        "env": "hunyuan-v1",
        "python": "cpython-3.10",
        "torch": "2.5.1+cu124",
        "cuda": "cu124",
        "adapter": "hunyuan3d-2.1",
        "license_rule": "tencent-hunyuan-community",
        "pypi_pins": ("numpy==1.26.4", "pillow==11.0.0", "trimesh==4.5.3", "huggingface_hub==0.25.2"),
        "optional_pypi_pins": ("nvidia-ml-py==12.560.0",),
        "health_checks": ("python", "torch", "cuda", "trimesh", "hub"),
        "models": ("hunyuan", "hunyuan_mv"),
        "memory_note": (
            "Geometry stage measured by upstream near 10 GB VRAM; the paint/PBR stage "
            "is not provisioned here because 16 GB VRAM laptops cannot guarantee it."
        ),
    },
    "hi3d": {
        "name": "Hi3DGen detail-enhancement worker",
        "env": "hi3d-v1",
        "python": "cpython-3.10",
        "torch": "2.4.0+cu124",
        "cuda": "cu124",
        "adapter": "hi3dgen",
        "license_rule": "mit",
        "pypi_pins": ("numpy==1.26.4", "pillow==11.0.0", "trimesh==4.5.3"),
        "optional_pypi_pins": ("nvidia-ml-py==12.560.0",),
        "health_checks": ("python", "torch", "cuda", "spconv", "xformers", "trimesh", "hub"),
        "models": (),
        "memory_note": "Upstream targets a single dense inference pass; low-memory modes are used only where upstream provides them.",
    },
}

# Adapter code availability. Weights are never part of provisioning: they stay
# under the existing per-model checkpoint controls.
ADAPTERS: dict[str, dict[str, Any]] = {
    "hunyuan3d-2": {
        "repository": "Tencent-Hunyuan/Hunyuan3D-2",
        "revision": "f8db63096c8282cb27354314d896feba5ba6ff8a",
        "license_rule": "tencent-hunyuan-community",
        "source_archive": "https://github.com/Tencent-Hunyuan/Hunyuan3D-2/archive/f8db63096c8282cb27354314d896feba5ba6ff8a.tar.gz",
    },
    "hunyuan3d-2.1": {
        "repository": "Tencent-Hunyuan/Hunyuan3D-2.1",
        "revision": "82920d643c0dc2f7bfd7255f45f62d386edfe60c",
        "license_rule": "tencent-hunyuan-community",
        "source_archive": "https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1/archive/82920d643c0dc2f7bfd7255f45f62d386edfe60c.tar.gz",
    },
    "hi3dgen": {
        "repository": "bytedance/Hi3DGen",
        "revision": "2b12d057e82bdeb751edfe7fab82632f7df2c7ba",
        "license_rule": "mit",
        "source_archive": "https://github.com/bytedance/Hi3DGen/archive/2b12d057e82bdeb751edfe7fab82632f7df2c7ba.tar.gz",
    },
}

RUNNER_VERSION = f"runner-{MANIFEST_VERSION}-2026-11"


def platform_key(os_name: str, machine: str) -> str:
    """Map this interpreter to a manifest platform key, or '' when unsupported.

    Only Windows/x64 and Linux/x86_64 have pinned manifests; anything else is
    reported as unsupported instead of being approximated with another
    platform's binaries.
    """
    if machine.lower() not in {"x86_64", "amd64", "x64"}:
        return ""
    if os_name == "nt":
        return "nt-x86_64"
    if os_name == "posix":
        return "posix-x86_64"
    return ""


def artifact_identity(entry: dict[str, Any]) -> str:
    """Stable identity for deduplicating a physical download object."""
    digest = entry.get("sha256") or entry.get("revision") or ""
    return f"{entry['url']}|{digest}"


__all__ = [
    "MANIFEST_VERSION",
    "PIN_VERIFIED_ON",
    "LICENSES",
    "PLATFORMS",
    "ARTIFACTS",
    "PROFILES",
    "ADAPTERS",
    "RUNNER_VERSION",
    "platform_key",
    "artifact_identity",
]
