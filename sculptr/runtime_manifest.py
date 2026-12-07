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

The three ``source_archive`` artifacts are the exception, and they were re-read
on 2026-11-21 after provisioning proved their old pins unusable: a git archive
route answers with no ``Content-Length`` at all, so its length cannot be
announced and its digest is not published. Both were obtained by streaming the
pinned commit route -- hi3dgen twice, with the same byte count and the same
digest both times -- and the measured values are enforced at transfer time like
every other pin. They stay ``verified=False`` because the number came from our
own fetch and not from upstream: a digest mismatch on one of them means the
route's bytes changed, i.e. the pin must be re-measured, not that one download
damaged a file.
"""

from __future__ import annotations

from typing import Any

MANIFEST_VERSION = 1
PIN_VERIFIED_ON = "2026-11-19"

# Upstream notices attached to what the runner fetches. ``applies_to`` keeps
# code rules apart from weight rules, because a permissive code license never
# grants rights over weights. Nothing here decides a region, looks anyone up,
# or duplicates the model cards: a restricted rule asks the user to accept the
# notice named right next to it, and the upstream's own access controls --
# gated repositories, authentication, a source that went away -- stay with the
# source that serves them and come back as ordinary download errors where the
# bytes are fetched.
LICENSES: dict[str, dict[str, Any]] = {
    "tencent-hunyuan-community": {
        "name": "Tencent Hunyuan 3D Community License Agreement",
        "url": "https://huggingface.co/tencent/Hunyuan3D-2.1/blob/main/LICENSE",
        "code_url": "https://raw.githubusercontent.com/Tencent-Hunyuan/Hunyuan3D-2.1/main/LICENSE",
        "applies_to": ("code", "weights"),
        "note": (
            "The agreement grants no rights outside its own terms, so the terms "
            "must be accepted before this worker is provisioned. Weight downloads "
            "stay a separate control on the model cards."
        ),
    },
    "apache-2.0": {
        "name": "Apache License 2.0",
        "url": "https://huggingface.co/feyninc/FeyNobg",
        "applies_to": ("code", "weights"),
        "note": (
            "The checkpoint card at the pinned revision declares license apache-2.0, "
            "which covers the weights and the nobg code that reads them; the hub "
            "relates that declaration and grants nothing of its own."
        ),
    },
    "mit": {
        "name": "MIT License",
        "url": "https://github.com/bytedance/Hi3DGen/blob/main/LICENSE",
        "applies_to": ("code",),
        "note": (
            "MIT covers the adapter code only. Model weights published separately "
            "carry their own access rules and remain a separate download control."
        ),
    },
}

PLATFORMS: tuple[str, ...] = ("nt-x86_64", "posix-x86_64")


# Plain-language text for one artifact, so the Runner card can say what it is
# downloading, why the worker needs it, and which workers it serves. Keyed by the
# first token of `artifact_id`, which is the family: it is the part of the id that
# survives a platform or revision change, so one sentence covers both platforms.
ARTIFACT_LABELS = {
    "uv": "uv package manager",
    "cpython": "Python interpreter",
    "hi3dgen": "Hi3DGen adapter code",
    "hunyuan3d": "Hunyuan3D adapter code",
    "torch": "PyTorch",
    "torchvision": "torchvision",
    "torchaudio": "torchaudio",
    "spconv": "spconv",
    "xformers": "xformers",
}
ARTIFACT_PURPOSE = {
    "uv": "builds each worker environment from the pinned wheel set; pinned so a repair resolves these same bytes rather than whatever the package index serves now",
    "cpython": "the interpreter every worker runs on; a standalone build so the environment does not depend on whichever Python the host happens to ship",
    "hi3dgen": "the module the hi3d worker imports at run time; vendored as a pinned archive because it is published as a repository, not as an installable wheel",
    "hunyuan3d": "the module the hunyuan worker imports at run time; vendored as a pinned archive because it is published as a repository, not as an installable wheel",
    "torch": "the tensor library and CUDA kernels a worker calls; the largest artifact here, and most of what an install moves",
    "torchvision": "the image operators a pipeline calls; pinned with its torch build so a repair cannot mix versions mid-run",
    "torchaudio": "the audio operators a pipeline calls; pinned with its torch build so a repair cannot mix versions mid-run",
    "spconv": "the sparse convolution kernels the Hi3DGen decoder needs",
    "xformers": "the memory-efficient attention the Hi3DGen model runs on",
}


def _artifact_family(artifact_id: str) -> str:
    """The family token an artifact id begins with."""
    return str(artifact_id).split("-", 1)[0]


def _artifact_text(artifact_id: str, revision: str) -> tuple[str, str]:
    """(label, purpose) for one artifact, or a stated unknown when unplanned.

    An artifact this table never heard of still needs a sentence: the card cannot
    draw nothing, and inventing a purpose for an unknown package would be a lie.
    The id itself is the honest answer, and it reads as such.
    """
    family = _artifact_family(artifact_id)
    name = ARTIFACT_LABELS.get(family, "")
    if not name:
        return (str(artifact_id), "no description is pinned for this artifact id")
    label = f"{name} {revision}".strip()
    return (label, ARTIFACT_PURPOSE.get(family, "required by the worker environment this plan builds"))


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
    verified_on: str = PIN_VERIFIED_ON,
    note: str = "",
) -> dict[str, Any]:
    """Build one manifest entry with the keys the installer and tests expect.

    ``verified`` answers only whether the upstream host published the digest: an
    artifact whose digest WE measured by streaming its pinned route is honest as
    ``verified=False`` with a real digest pinned, because a mismatch on it means
    the route changed rather than that a fetch damaged a file. ``verified_on``
    carries the date a value was read, so a pin re-measured later than the rest
    does not inherit the older date.
    """
    label, purpose = _artifact_text(artifact_id, revision)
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
        "verified_on": verified_on,
        "note": note,
        # Reader-facing text. Deliberately outside `journal_entries`, which
        # projects the identity keys: a description is not part of the transfer
        # identity, and putting one there would change every durable id on disk.
        "label": label,
        "purpose": purpose,
    }


_UV_BASE = "https://github.com/astral-sh/uv/releases/download/0.13.9"
_PYTHON_BASE = "https://github.com/astral-sh/python-build-standalone/releases/download/20260929"
_TORCH_INDEX = "https://download.pytorch.org/whl/cu124"
_TORCH_FILES = "https://download-r2.pytorch.org/whl/cu124"
_TORCH_INDEX_CU126 = "https://download.pytorch.org/whl/cu126"
_TORCH_FILES_CU126 = "https://download-r2.pytorch.org/whl/cu126"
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
            profiles=("hunyuan", "hi3d", "segment"),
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
            profiles=("hunyuan", "hi3d", "segment"),
            depends_on=("uv-win-x64",),
            license="mit",
            source="python-build-standalone release 20260929 SHA256SUMS",
            note="CPython 3.10.21 patch release; interpreter used by absolute path only.",
        ),
        _artifact(
            artifact_id="hi3dgen-source",
            kind="source_archive",
            url="https://codeload.github.com/bytedance/Hi3DGen/tar.gz/2b12d057e82bdeb751edfe7fab82632f7df2c7ba",
            sha256="5a5b8e87440fc433ead435874781a270f8fee66da4374309b618471a5e5b4111",
            size=41828375,
            revision="2b12d057e82bdeb751edfe7fab82632f7df2c7ba",
            target="adapters/hi3dgen",
            profiles=("hi3d",),
            depends_on=("cpython-3.10-win",),
            license="mit",
            source="GitHub commits API for bytedance/Hi3DGen",
            verified=False,
            note=(
                "Pinned to a commit revision; the route publishes no digest and no "
                "byte length, so both values above were measured by streaming this "
                "pinned commit route twice on 2026-11-21 and agreeing both times. "
                "They are our observation, not an upstream publication -- that is why "
                "`verified` stays False -- so a digest mismatch means the route's "
                "bytes changed and the pin needs re-measuring, not that one download "
                "damaged a file. The unpacked tree is still checked against the member "
                "contract in ADAPTERS, and a container that cannot be read to its end "
                "is refused before any tree is written."
            ),
        ),
        _artifact(
            artifact_id="hunyuan3d-2.1-source",
            kind="source_archive",
            url="https://codeload.github.com/Tencent-Hunyuan/Hunyuan3D-2.1/tar.gz/82920d643c0dc2f7bfd7255f45f62d386edfe60c",
            sha256="c26df8019841e8715095e680ba72907a515c101a95ad0d4c6ba0553e8b5732b6",
            size=154420177,
            revision="82920d643c0dc2f7bfd7255f45f62d386edfe60c",
            target="adapters/hunyuan3d-2.1",
            profiles=("hunyuan",),
            depends_on=("cpython-3.10-win",),
            license="tencent-hunyuan-community",
            source="GitHub commits API for Tencent-Hunyuan/Hunyuan3D-2.1",
            verified=False,
            note=(
                "The 2.1 geometry package (hy3dshape) pinned to a commit revision. The "
                "route publishes no digest and no byte length, so the length and digest "
                "above were measured by streaming it on 2026-11-21 and are enforced at "
                "transfer time: a mismatch means the route changed, which is a pin to "
                "re-measure, not a download that damaged a file. The unpacked tree is "
                "checked against the member contract in ADAPTERS before any code is "
                "installed, and a container that cannot be read to its end is refused "
                "without writing a partial tree. The old pin carried no length at all, "
                "which is why this artifact used to refuse with `artifact_without_length`."
            ),
        ),
        _artifact(
            artifact_id="hunyuan3d-2-source",
            kind="source_archive",
            url="https://codeload.github.com/Tencent-Hunyuan/Hunyuan3D-2/tar.gz/f8db63096c8282cb27354314d896feba5ba6ff8a",
            sha256="52b7c9647e457f9b4055e3488e06e675117eae01d6c48b28d8ec1b869a697b2c",
            size=80170129,
            revision="f8db63096c8282cb27354314d896feba5ba6ff8a",
            target="adapters/hunyuan3d-2",
            profiles=("hunyuan",),
            depends_on=("cpython-3.10-win",),
            license="tencent-hunyuan-community",
            source="GitHub commits API for Tencent-Hunyuan/Hunyuan3D-2",
            verified=False,
            note=(
                "The 2.0 geometry package (hy3dgen.shapegen) pinned to a commit revision, "
                "for the hunyuan_mv catalog identity. The route publishes no digest and no "
                "byte length, so the length and the digest above are our own measurement "
                "from streaming this pinned route on 2026-11-21, enforced at transfer time "
                "like the 2.1 archive's. The unpacked tree is checked against the member "
                "contract in ADAPTERS, and a container that cannot be read to its end is "
                "refused without writing a partial tree."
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
            note=(
                "Hi3DGen pins torch 2.4.0, so this stack gets its own environment: "
                "the Hunyuan workers pin 2.5.1+cu124 and one venv cannot carry "
                "both builds. Nothing is upgraded in place for another worker."
            ),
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
            artifact_id="torch-2.8.0-cu126-win",
            kind="wheel",
            url=f"{_TORCH_FILES_CU126}/torch-2.8.0%2Bcu126-cp310-cp310-win_amd64.whl",
            sha256="3b43acaa40ac87495d858bb1dbe574aaaff4e60e9da6221825ece694fd1d2b80",
            size=2915462477,
            revision="2.8.0+cu126",
            target="wheels/segment/torch-2.8.0+cu126-cp310-cp310-win_amd64.whl",
            profiles=("segment",),
            depends_on=("cpython-3.10-win",),
            license="mit",
            source=f"{_TORCH_INDEX_CU126}/torch index #sha256 and Content-Length",
            note=(
                "The pinned FeyNoBg checkpoint stores its backbone in the modern "
                "Swin key layout (bb.swin.encoder...q_proj / mlp.fc1), which only "
                "transformers >= 5.9 publishes; every such release imports torch "
                "symbols (DTensor, torch.float8_e8m0fnu, distributed.device_mesh) "
                "that torch 2.4.0 does not have, so the segment worker needs its own "
                "torch build. Measured 2026-11-25: torch 2.8.0 + torchvision 0.23.0 "
                "+ transformers 5.20.2 loads all 930 checkpoint tensors strictly "
                "(overlap 930/930) and yields a real matte; torch 2.4.0 + "
                "transformers 5.5.0 matched only 405."
            ),
        ),
        _artifact(
            artifact_id="torchvision-0.23.0-cu126-win",
            kind="wheel",
            url=f"{_TORCH_FILES_CU126}/torchvision-0.23.0%2Bcu126-cp310-cp310-win_amd64.whl",
            sha256="089d3fbeabf273a7f138c7fa2486289313ec57b002a4856f47eba52dace35e96",
            size=6227571,
            revision="0.23.0+cu126",
            target="wheels/segment/torchvision-0.23.0+cu126-cp310-cp310-win_amd64.whl",
            profiles=("segment",),
            depends_on=("torch-2.8.0-cu126-win",),
            license="mit",
            source=f"{_TORCH_INDEX_CU126}/torchvision index #sha256 and Content-Length",
            note="nobg/birefnet/modeling_birefnet.py needs torchvision.ops.deform_conv2d.",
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
            profiles=("hunyuan", "hi3d", "segment"),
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
            profiles=("hunyuan", "hi3d", "segment"),
            depends_on=("uv-linux-x64",),
            license="mit",
            source="python-build-standalone release 20260929 SHA256SUMS",
        ),
        _artifact(
            artifact_id="hi3dgen-source",
            kind="source_archive",
            url="https://codeload.github.com/bytedance/Hi3DGen/tar.gz/2b12d057e82bdeb751edfe7fab82632f7df2c7ba",
            sha256="5a5b8e87440fc433ead435874781a270f8fee66da4374309b618471a5e5b4111",
            size=41828375,
            revision="2b12d057e82bdeb751edfe7fab82632f7df2c7ba",
            target="adapters/hi3dgen",
            profiles=("hi3d",),
            depends_on=("cpython-3.10-linux",),
            license="mit",
            source="GitHub commits API for bytedance/Hi3DGen",
            verified=False,
            note=(
                "Pinned to a commit revision; the route publishes no digest and no "
                "byte length, so both values above were measured by streaming this "
                "pinned commit route twice on 2026-11-21 and agreeing both times. "
                "They are our observation, not an upstream publication -- that is why "
                "`verified` stays False -- so a digest mismatch means the route's "
                "bytes changed and the pin needs re-measuring, not that one download "
                "damaged a file. The unpacked tree is still checked against the member "
                "contract in ADAPTERS, and a container that cannot be read to its end "
                "is refused before any tree is written. The route is the same one the "
                "Windows manifest carries, so the length and digest agree across "
                "platforms; only the dependency differs."
            ),
        ),
        _artifact(
            artifact_id="hunyuan3d-2.1-source",
            kind="source_archive",
            url="https://codeload.github.com/Tencent-Hunyuan/Hunyuan3D-2.1/tar.gz/82920d643c0dc2f7bfd7255f45f62d386edfe60c",
            sha256="c26df8019841e8715095e680ba72907a515c101a95ad0d4c6ba0553e8b5732b6",
            size=154420177,
            revision="82920d643c0dc2f7bfd7255f45f62d386edfe60c",
            target="adapters/hunyuan3d-2.1",
            profiles=("hunyuan",),
            depends_on=("cpython-3.10-linux",),
            license="tencent-hunyuan-community",
            source="GitHub commits API for Tencent-Hunyuan/Hunyuan3D-2.1",
            verified=False,
            note=(
                "The 2.1 geometry package (hy3dshape) pinned to a commit revision. The "
                "route publishes no digest and no byte length, so the length and digest "
                "above were measured by streaming it on 2026-11-21 and are enforced at "
                "transfer time: a mismatch means the route changed, which is a pin to "
                "re-measure, not a download that damaged a file. The unpacked tree is "
                "checked against the member contract in ADAPTERS before any code is "
                "installed, and a container that cannot be read to its end is refused "
                "without writing a partial tree. The old pin carried no length at all, "
                "which is why this artifact used to refuse with `artifact_without_length`."
            ),
        ),
        _artifact(
            artifact_id="hunyuan3d-2-source",
            kind="source_archive",
            url="https://codeload.github.com/Tencent-Hunyuan/Hunyuan3D-2/tar.gz/f8db63096c8282cb27354314d896feba5ba6ff8a",
            sha256="52b7c9647e457f9b4055e3488e06e675117eae01d6c48b28d8ec1b869a697b2c",
            size=80170129,
            revision="f8db63096c8282cb27354314d896feba5ba6ff8a",
            target="adapters/hunyuan3d-2",
            profiles=("hunyuan",),
            depends_on=("cpython-3.10-linux",),
            license="tencent-hunyuan-community",
            source="GitHub commits API for Tencent-Hunyuan/Hunyuan3D-2",
            verified=False,
            note=(
                "The 2.0 geometry package (hy3dgen.shapegen) pinned to a commit revision, "
                "for the hunyuan_mv catalog identity. The route publishes no digest and no "
                "byte length, so the length and the digest above are our own measurement "
                "from streaming this pinned route on 2026-11-21, enforced at transfer time "
                "like the 2.1 archive's. The unpacked tree is checked against the member "
                "contract in ADAPTERS, and a container that cannot be read to its end is "
                "refused before any tree is written."
            ),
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

# Worker environments are named by the stack they carry, not by the worker:
# ``runtime.environment_name`` derives the name from the three pins below, so
# two workers that agree on CPython, CUDA line and torch build share ONE venv
# and build, install and credit that stack once, while a worker whose pins
# differ lands in its own. Nothing here hand-writes an environment name, so
# two workers can never be pointed at one venv that cannot hold both stacks.
# Today the pins split the workers apart on evidence: Hi3DGen needs torch
# 2.4.0+cu124 and its ``spconv_cu124`` 2.3.7 / xformers wheels are compiled
# against that ABI, while the Hunyuan workers pin 2.5.1+cu124, and one venv
# cannot carry two builds of torch.
PROFILES: dict[str, dict[str, Any]] = {
    "hunyuan": {
        "name": "Hunyuan3D geometry worker",
        "python": "cpython-3.10",
        "torch": "2.5.1+cu124",
        "cuda": "cu124",
        # Both geometry packages are provisioned, and one installation box still
        # holds them: the catalog carries one geometry model per Hunyuan
        # generation -- ``hunyuan`` pins the v2-1 weights, which only the 2.1
        # ``hy3dshape`` package can read, and ``hunyuan_mv`` pins the v2-mv
        # weights, which only the 2.0 ``hy3dgen.shapegen`` package can read --
        # and the generate command names the catalog identity that decides
        # which one runs. Neither code tree substitutes for the other: the two
        # generations resolve their weight files differently (safetensors
        # against ckpt), so both trees are carried inside the same pinned
        # environment rather than splitting the workers over two stacks.
        "adapters": ("hunyuan3d-2.1", "hunyuan3d-2"),
        "license_rule": "tencent-hunyuan-community",
        # What the geometry worker needs is taken from upstream's import graph,
        # verified on 2026-11-20, not from a requirements file: ``import
        # hy3dgen.shapegen`` runs shapegen/__init__.py, which imports pipelines
        # (pyyaml, tqdm, diffusers), postprocessors (pymeshlab at module top) and
        # preprocessors, and the model registries reach models/conditioner.py,
        # which imports transformers (the CLIP/DINOv2 image encoders) and
        # torchvision at module top. The weights themselves load through
        # diffusers' safetensors reader, so safetensors is pinned rather than
        # left to pip's transitive resolution. Versions follow upstream 2.1's
        # requirements.txt, the pins cut against this same torch 2.5.1+cu124.
        # transformers is the one pin the two generations disagree about, and
        # the disagreement is real at BOTH pinned revisions, not just on a
        # moving main branch: 2.0's setup.py at f8db6309 declares
        # ``transformers>=4.48.0`` while 2.1's requirements.txt at 82920d6 ships
        # the tested pin ``transformers==4.46.0``. A declared floor and an exact
        # tested pin are different kinds of constraint, so the stack takes the
        # floor -- it is the only requirement either revision states -- and the
        # health pass proves the 2.1 import path against it rather than trusting
        # that 2.1 was ever run there. 2.0's requirements.txt states no version
        # at all for transformers and declares no Pillow line even though
        # pipelines.py does ``from PIL import Image``, which is why Pillow stays
        # pinned from the verified import graph instead of from that file.
        # einops, opencv-python, omegaconf and pygltflib are named by the
        # upstream requirements list but not by the verified eager import path
        # (they serve the demo/preprocess and glb-reading routes), so they are
        # optional: a missing one must not stall provisioning of a worker that
        # never reaches that route.
        "pypi_pins": (
            "numpy==1.26.4",
            "pillow==11.0.0",
            "trimesh==4.5.3",
            "huggingface_hub==0.25.2",
            "diffusers==0.30.0",
            "safetensors==0.4.4",
            "pyyaml==6.0.2",
            "tqdm==4.66.5",
            "transformers==4.48.0",
            "pymeshlab==2022.2.post3",
            # Measured 2026-11-21: the pinned adapter code needs both of these at
            # import time -- `from skimage import measure` at
            # hy3dshape/models/autoencoders/surface_extractors.py:19 (and the same
            # line in hy3dgen/shapegen), and `hy3dshape/__init__.py:16` ->
            # `postprocessors.py:20 import pymeshlab`, whose own __init__ rewrites
            # os.environ['PATH']. Without scikit-image the adapter import checks
            # answered ModuleNotFoundError: No module named 'skimage'; with it
            # pinned, uv resolved 0.25.2 for cp310 (plus its own transitive wheels:
            # imageio 2.38.0, lazy_loader 0.6, scipy 1.15.3, tifffile 2025.5.10)
            # and both geometry packages imported in the built environment.
            "scikit-image==0.25.2",
            # Measured 2026-11-22 on the first live 2.1 shape run: the worker
            # reached the checkpoint and refused with ModuleNotFoundError: No
            # module named 'timm'. hy3dshape/models/denoisers/moe_layers.py:19
            # does `from timm.models.vision_transformer import PatchEmbed,
            # Attention, Mlp`, and that module is only reached when the DiT
            # denoiser is CONSTRUCTED -- the 11-21 import-graph pass imported
            # the package tree and never built a denoiser, which is why a pin
            # set that imported cleanly still could not run. Upstream's
            # hy3dshape/requirements.txt at 82920d6 names no timm line at all,
            # so no upstream version exists to copy: PyPI's 1.0.31 is pinned,
            # the newest release there and the one uv resolves for cp310
            # (requires_python >=3.10 matches this environment's cpython-3.10).
            "timm==1.0.31",
        ),
        "optional_pypi_pins": (
            # Measured 2026-11-21: the index offers no nvidia-ml-py 12.560.0 at all
            # (uv: `No solution found … because there is no version of nvidia-ml-py
            # ==12.560.0`), so the pin was stale, not the environment: it names a
            # published release now and still installs -- uv resolved and installed
            # 13.615.71 in the cp310 hi3d environment (pynvml.py present). Optional
            # by design: a missing monitor binding is a detail, never a readiness
            # blocker, and the health pass reports it separately from the pins.
            "nvidia-ml-py==13.615.71",
            "einops==0.8.0",
            "opencv-python==4.10.0.84",
            "omegaconf==2.3.0",
            "pygltflib==1.16.3",
        ),
        # "dependencies" is verified against THIS profile's own declared pins, not
        # against a fixed module list: the old fixed list demanded numpy/PIL/
        # trimesh/huggingface_hub for every profile, so it asked for a hub this
        # stack never promised and never proved the ten pins below landed at all.
        # The adapter importability of both geometry packages is checked
        # separately, from the ADAPTERS contract, because the pins alone do not
        # prove the pinned code imports -- see T-047g in .handoff/todos.md.
        "health_checks": ("python", "torch", "cuda", "dependencies"),
        "models": ("hunyuan", "hunyuan_mv"),
        "memory_note": (
            "Geometry stage measured by upstream near 10 GB VRAM; the paint/PBR stage "
            "is not provisioned here because 16 GB VRAM laptops cannot guarantee it."
        ),
    },
    "hi3d": {
        "name": "Hi3DGen detail-enhancement worker",
        "python": "cpython-3.10",
        "torch": "2.4.0+cu124",
        "cuda": "cu124",
        "adapters": ("hi3dgen",),
        "license_rule": "mit",
        "pypi_pins": ("numpy==1.26.4", "pillow==11.0.0", "trimesh==4.5.3"),
        "optional_pypi_pins": ("nvidia-ml-py==13.615.71",),
        # The old list carried a "hub" check, and this profile pins no
        # huggingface_hub at all: that check was a claim about a dependency nobody
        # here promised, and it kept failing for a reason no repair can answer.
        # "dependencies" verifies the three pins this profile does declare; the
        # hi3dgen archive stays unpack-only, so no importability is claimed for it
        # (it has no verified install contract in ADAPTERS) -- the capability layer
        # in engine/inference_runner.py is what refuses the enhance action.
        "health_checks": ("python", "torch", "cuda", "spconv", "xformers", "dependencies"),
        "models": (),
        "memory_note": "Upstream targets a single dense inference pass; low-memory modes are used only where upstream provides them.",
    },
    "segment": {
        "name": "FeyNoBg background-removal worker",
        # Measured 2026-11-25 on this machine, not reasoned from metadata: the pinned
        # FeyNoBg checkpoint carries 930 tensors in the MODERN Swin layout
        # (`bb.swin.encoder.layers.N...attention.{q,k,v,o}_proj`, `mlp.fc1/fc2`) and
        # declares `nobg_version: "0.2.0"`. nobg 0.3.2 with transformers 5.5.0 builds
        # the 4.x backbone naming instead (`bb.encoder...self.query`, `intermediate.dense`):
        # only 405/930 keys matched, the encoder stayed randomly initialized and the
        # matte came out fully transparent. transformers 5.9.0-5.20.2 are the releases
        # that publish the modern naming AND still install on cp310 (5.21+ needs
        # requires_python >=3.11), but they import torch symbols torch 2.4.0 lacks, so
        # this worker gets its own torch build -- see the cu126 wheel artifacts.
        # Verified combination: torch 2.8.0 + torchvision 0.23.0 + transformers 5.20.2
        # -> strict load (overlap 930/930, nothing missing or extra) and a real matte.
        # nobg's own floor (`transformers[torch]>=5.4`) is satisfied by 5.20.2.
        # This environment is deliberately separate from both other workers: Hunyuan
        # pins transformers 4.48.0 and Hi3DGen pins torch 2.4.0, and neither can carry
        # this stack. Nothing is upgraded in place for another worker.
        "python": "cpython-3.10",
        "torch": "2.8.0+cu126",
        "cuda": "cu126",
        "adapters": (),
        # nobg ships as an installable wheel, so there is no vendored source tree and no
        # import contract to copy into site-packages: the wheel IS the code, and its
        # importability is proven by the "dependencies" health probe below.
        "license_rule": "apache-2.0",
        # Each pin is a floor the published metadata states, cut against cp310 and
        # cross-checked by the load test above. transformers==5.20.2 is the newest
        # cp310-compatible release with the modern Swin naming; its own floors are
        # huggingface-hub<3.0,>=1.31.0 (1.22.0 fails them), tokenizers<0.24.0,>=0.23.1
        # (0.23.2; 0.23.0 is not published) and safetensors>=0.8.0. regex==2025.11.3
        # answers regex>=2025.10.22. numpy/pillow/pyyaml/tqdm repeat the versions
        # already proven on this interpreter. loadimg==0.5.0 and nobg==0.3.2 are the
        # pair the pinned checkpoint card states; requests==2.34.2 is what loadimg
        # imports at its own module top, which uv does not pull in transitively.
        "pypi_pins": (
            "numpy==1.26.4",
            "pillow==11.0.0",
            "pyyaml==6.0.2",
            "safetensors==0.8.0",
            "tqdm==4.66.5",
            "huggingface_hub==1.31.0",
            "tokenizers==0.23.2",
            "regex==2025.11.3",
            "requests==2.34.2",
            "transformers==5.20.2",
            "loadimg==0.5.0",
            "nobg==0.3.2",
        ),
        "optional_pypi_pins": ("nvidia-ml-py==13.615.71",),
        "health_checks": ("python", "torch", "cuda", "dependencies"),
        "models": ("feynobg",),
        "memory_note": (
            "One BiRefNet pass per view at the checkpoint's own 1024x1024 preprocessing "
            "size, batch_size 1; the worker exits so its allocations are reclaimed before "
            "any geometry worker starts."
        ),
    },
}

# Adapter code availability. Weights are never part of provisioning: they stay
# under the existing per-model checkpoint controls.
#
# Each entry carries the contract the installer uses to turn the unpacked
# archive into importable code inside the pinned environment, stated against
# the pinned revision rather than a moving main branch:
#
# * ``import_package`` is what the geometry backend imports;
# * ``install`` pairs a source inside the unpacked tree with the destination
#   under the environment's own ``site-packages``, so the pinned code resolves
#   through the environment and no ``sys.path`` insert is needed;
# * ``members`` names what must exist in that tree at that revision (the
#   eager-import contract upstream's own ``__init__.py`` states). A tree that
#   misses one is refused by name: provisioning would otherwise hand a worker
#   a package that cannot import and call the failure an inference mystery.
#
# Only geometry code is copied. For 2.0 that means ``hy3dgen/shapegen`` plus the
# parent package's own ``__init__.py``, and deliberately NOT ``hy3dgen/texgen``,
# ``hy3dgen/rembg.py`` or ``hy3dgen/text2image.py`` -- texture generation and the
# onnxruntime background-removal route are not this worker's dependencies, and
# upstream's empty ``hy3dgen/__init__.py`` at the pinned revision proves they
# never load implicitly. For 2.1 the inner ``hy3dshape/hy3dshape`` directory is
# the whole geometry package; the paint/pipeline code lives apart from it in
# ``hy3dpaint``, which is not provisioned.
ADAPTERS: dict[str, dict[str, Any]] = {
    "hunyuan3d-2": {
        "repository": "Tencent-Hunyuan/Hunyuan3D-2",
        "revision": "f8db63096c8282cb27354314d896feba5ba6ff8a",
        "license_rule": "tencent-hunyuan-community",
        "source_archive": "https://github.com/Tencent-Hunyuan/Hunyuan3D-2/archive/f8db63096c8282cb27354314d896feba5ba6ff8a.tar.gz",
        "import_package": "hy3dgen.shapegen",
        "install": (
            ("hy3dgen/__init__.py", "hy3dgen/__init__.py"),
            ("hy3dgen/shapegen", "hy3dgen/shapegen"),
        ),
        "members": (
            "hy3dgen/__init__.py",
            "hy3dgen/shapegen/__init__.py",
            "hy3dgen/shapegen/pipelines.py",
            "hy3dgen/shapegen/postprocessors.py",
            "hy3dgen/shapegen/preprocessors.py",
            "hy3dgen/shapegen/utils.py",
            "hy3dgen/shapegen/models",
        ),
    },
    "hunyuan3d-2.1": {
        "repository": "Tencent-Hunyuan/Hunyuan3D-2.1",
        "revision": "82920d643c0dc2f7bfd7255f45f62d386edfe60c",
        "license_rule": "tencent-hunyuan-community",
        "source_archive": "https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1/archive/82920d643c0dc2f7bfd7255f45f62d386edfe60c.tar.gz",
        "import_package": "hy3dshape.pipelines",
        # 2.1's package is the INNER directory: the repository holds it as
        # ``hy3dshape/hy3dshape``, and the directory above it has no __init__.py
        # at this revision, so the outer name is a namespace directory, not an
        # importable package. Copying the inner one under the plain name is what
        # makes ``import hy3dshape.pipelines`` resolve without upstream's
        # sys.path insert.
        "install": (("hy3dshape/hy3dshape", "hy3dshape"),),
        "members": (
            "hy3dshape/hy3dshape/__init__.py",
            "hy3dshape/hy3dshape/pipelines.py",
            "hy3dshape/hy3dshape/postprocessors.py",
            "hy3dshape/hy3dshape/preprocessors.py",
            "hy3dshape/hy3dshape/models",
            "hy3dshape/hy3dshape/utils",
        ),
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
