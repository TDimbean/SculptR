from __future__ import annotations

from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import PurePosixPath


HUNYUAN_LICENSE_URL = "https://huggingface.co/tencent/Hunyuan3D-2.1/blob/main/LICENSE"
HUNYUAN_V2_LICENSE_URL = "https://huggingface.co/tencent/Hunyuan3D-2/blob/main/LICENSE"
HUNYUAN_LICENSE_NOTICE = (
    "This extension is only a hub for you to download and launch the models. "
    "License for their use can only be granted by Tencent. Review the license "
    "pages before downloading; the hub does not modify them or grant rights."
)


@dataclass(frozen=True)
class FileRule:
    path: str
    sha256: str | None = None


@dataclass(frozen=True)
class RepositorySpec:
    repo_id: str
    revision: str
    target_prefix: str = ""
    include: tuple[str, ...] = ("*",)
    exclude: tuple[str, ...] = ()
    files: tuple[FileRule, ...] = ()
    discard_duplicate_bins: bool = False

    def accepts(self, path: str, available_paths: frozenset[str]) -> bool:
        normalized = PurePosixPath(path).as_posix()
        if normalized.startswith("/") or ".." in PurePosixPath(normalized).parts:
            return False
        if not any(fnmatchcase(normalized, pattern) for pattern in self.include):
            return False
        if any(fnmatchcase(normalized, pattern) for pattern in self.exclude):
            return False
        if self.discard_duplicate_bins and normalized.endswith(".bin"):
            if PurePosixPath(normalized).name != "pytorch_model.bin":
                safe_name = normalized.removesuffix(".bin") + ".safetensors"
                if safe_name in available_paths:
                    return False
        return True


@dataclass(frozen=True)
class ModelSpec:
    model_id: str
    name: str
    display_size: str
    role: str
    repositories: tuple[RepositorySpec, ...]
    restricted: bool = False
    license_url: str | None = None
    license_notice: str | None = None
    dependencies: tuple[str, ...] = ()


# The two checkpoints are stored in XET, so their git blob hash describes the
# LFS pointer text and can say nothing about the bytes served. What is pinned is
# the SHA-256 of the content at this exact revision, measured from the CDN on
# 2026-11-18: a disagreement is then settled from metadata, before 8 GB is moved,
# instead of after a payload has already been written and quarantined.
HUNYUAN_FILES = (
    FileRule("hunyuan3d-dit-v2-1/config.yaml"),
    FileRule(
        "hunyuan3d-dit-v2-1/model.fp16.ckpt",
        "6b519fc7242f78e9b5f47ea4d55668fe3d944a2d27332f4ca68d29a6ff603f5e",
    ),
    FileRule("hunyuan3d-vae-v2-1/config.yaml"),
    FileRule(
        "hunyuan3d-vae-v2-1/model.fp16.ckpt",
        "5cbe97f25e6e7abd4bccc80ab07524ec0c86d24118486a9ba49bb5dfb070288a",
    ),
    FileRule("LICENSE"),
    FileRule("Notice.txt"),
    FileRule("README.md"),
)


# The segmenter checkpoint, pinned at one commit rather than at the moving main
# branch. Unlike the geometry checkpoints this one is stored as a plain LFS file,
# so its pointer publishes the content SHA-256 and size of `model.safetensors`
# at this exact revision; both are read from the pinned revision's metadata on
# 2026-11-25 and enforced at transfer time like every other pin. The small
# non-LFS files (config.json, preprocessor_config.json, README.md) carry only a
# git blob hash, which the hub verifies through that field instead. They land
# under `feynobg/` rather than loose at the store root because the loader reads
# that directory as one unit: config.json, model.safetensors and
# preprocessor_config.json belong together.
FEYNOBG_FILES = (
    FileRule("config.json"),
    FileRule(
        "model.safetensors",
        "7ee181389acf07c6dcf3d72caba2d169224caacdde8bb837ecf7aa3e22e0c3aa",
    ),
    FileRule("preprocessor_config.json"),
    FileRule("README.md"),
)


CATALOG: dict[str, ModelSpec] = {
    "hunyuan": ModelSpec(
        model_id="hunyuan",
        name="Hunyuan",
        display_size="8.03 GB",
        role="Single-view shape generation with the matching Hunyuan v2.1 VAE.",
        restricted=True,
        license_url=HUNYUAN_LICENSE_URL,
        license_notice=HUNYUAN_LICENSE_NOTICE,
        repositories=(
            RepositorySpec(
                repo_id="tencent/Hunyuan3D-2.1",
                revision="0b94677654c57bb9a6b6845cd7b704ccf551d327",
                include=tuple(rule.path for rule in HUNYUAN_FILES),
                files=HUNYUAN_FILES,
            ),
        ),
    ),
    "hunyuan_mv": ModelSpec(
        model_id="hunyuan_mv",
        name="Hunyuan More Views",
        display_size="5.36 GB",
        role="Multiview Hunyuan v2.0 shape generation with its own matching VAE.",
        restricted=True,
        license_url=HUNYUAN_V2_LICENSE_URL,
        license_notice=HUNYUAN_LICENSE_NOTICE,
        repositories=(
            RepositorySpec(
                repo_id="tencent/Hunyuan3D-2mv",
                revision="3a761b539b29fe4ff64714813aa9560fd66f5de0",
                include=(
                    "hunyuan3d-dit-v2-mv/config.yaml",
                    "hunyuan3d-dit-v2-mv/model.fp16.safetensors",
                    "LICENSE",
                    "NOTICE",
                    "README.md",
                ),
                files=(
                    FileRule("hunyuan3d-dit-v2-mv/config.yaml"),
                    FileRule(
                        "hunyuan3d-dit-v2-mv/model.fp16.safetensors",
                        "d36f5881bcdc56726b73e517cd444c13c60732431622da7268145355c8d38e9c",
                    ),
                    FileRule("LICENSE"),
                    FileRule("NOTICE"),
                    FileRule("README.md"),
                ),
            ),
            RepositorySpec(
                repo_id="tencent/Hunyuan3D-2",
                revision="9cd649ba6913f7a852e3286bad86bfa9a2d83dcf",
                include=(
                    "hunyuan3d-vae-v2-0/config.yaml",
                    "hunyuan3d-vae-v2-0/model.fp16.safetensors",
                ),
                files=(
                    FileRule("hunyuan3d-vae-v2-0/config.yaml"),
                    FileRule(
                        "hunyuan3d-vae-v2-0/model.fp16.safetensors",
                        "abbad221083fbde12d7e8afc69243de7cee85abc806368ba2338fc5736be7341",
                    ),
                ),
            ),
        ),
    ),
    "hi3d": ModelSpec(
        model_id="hi3d",
        name="Hi3D for Enhance Detail",
        display_size="6.50 GB",
        role="Replacement geometry generation through the Hi3D normal bridge.",
        repositories=(
            RepositorySpec(
                repo_id="Stable-X/trellis-normal-v0-1",
                revision="fdfac1d",
                target_prefix="trellis-normal-v0-1",
            ),
            RepositorySpec(
                repo_id="Stable-X/yoso-normal-v1-8-1",
                revision="4dd7d000d76febb68254ebe27251c2cb79dc1c2a",
                target_prefix="yoso-normal-v1-8-1",
            ),
            RepositorySpec(
                repo_id="facebook/dinov2-with-registers-large",
                revision="e4c89a4e05589de9b3e188688a303d0f3c04d0f3",
                target_prefix="dinov2-with-registers-large",
                include=("README.md", "config.json", "preprocessor_config.json", "model.safetensors"),
                files=(
                    FileRule("README.md"),
                    FileRule("config.json"),
                    FileRule("preprocessor_config.json"),
                    FileRule(
                        "model.safetensors",
                        "edccedab2c4e164e80833096de89a32a6e8d7365870499a066a61dbc8894b42b",
                    ),
                ),
            ),
        ),
    ),
    "texture": ModelSpec(
        model_id="texture",
        name="Enhance Texture",
        display_size="6.89 GB",
        role="Hunyuan v2.1 PBR mesh texture repainting.",
        restricted=True,
        license_url=HUNYUAN_LICENSE_URL,
        license_notice=HUNYUAN_LICENSE_NOTICE,
        repositories=(
            RepositorySpec(
                repo_id="tencent/Hunyuan3D-2.1",
                revision="0b94677654c57bb9a6b6845cd7b704ccf551d327",
                include=(
                    "hunyuan3d-paintpbr-v2-1/*",
                    "LICENSE",
                    "Notice.txt",
                    "README.md",
                ),
                exclude=("*/training/*", "*/checkpoint-*/*"),
                discard_duplicate_bins=True,
            ),
        ),
    ),
    # The background-removal checkpoint. It is a component of the Models section like
    # every other pinned payload -- one card, one resumable transfer, the same
    # Installed/Not Downloaded/Failed states -- because automatic preprocessing has
    # to install it on the first generation that needs it, and a card is the only
    # place those states can be read from. The license is declared apache-2.0 by the
    # card at the pinned revision, which covers the weights and the nobg code that
    # reads them, so no acceptance gate is asked for (unlike the Hunyuan weights).
    "feynobg": ModelSpec(
        model_id="feynobg",
        name="FeyNoBg Background Removal",
        display_size="1.05 GB",
        role="Removes the background from opaque input images before shape generation.",
        repositories=(
            RepositorySpec(
                repo_id="feyninc/FeyNobg",
                revision="c1fd67fbefe3efeb78fe2a003270fb5350a0bb1c",
                target_prefix="feynobg",
                include=tuple(rule.path for rule in FEYNOBG_FILES),
                files=FEYNOBG_FILES,
            ),
        ),
    ),
}

MODELS = CATALOG


# The catalog identities that carry a geometry implementation, and the rule that
# picks one: the extra views are the multiview route, whose pin pair (hunyuan3d-dit-v2-mv
# + hunyuan3d-vae-v2-0) is the Hunyuan3D 2.0 shape code, while a single main image runs
# the Hunyuan3D 2.1 pair (hunyuan3d-dit-v2-1 + hunyuan3d-vae-v2-1). The identity travels
# in the generate command, and the worker (engine/sculptr_hunyuan_backend.py) reads it
# there and refuses anything else -- the implementation is never guessed from which
# checkpoints happen to be installed, because the two generations resolve their weight
# files differently (safetensors against ckpt) and import different upstream packages.
def geometry_model_id(multiview: bool) -> str:
    return "hunyuan_mv" if multiview else "hunyuan"


def get_model(model_id: str) -> ModelSpec:
    try:
        return CATALOG[model_id]
    except KeyError as error:
        raise ValueError(f"Unknown model: {model_id}") from error
