"""Staged bytes are only credited when their identity can be established.

A transfer that was interrupted after it finished one file leaves a COMPLETE
staged copy behind. The old rule credited it on a size match alone, which is
safe only while one pinned set owns that path: a later transfer whose manifest
moved (a re-pinned revision, an added profile) can name the same path with the
same size and mean different bytes -- an orphaned transfer's bytes silently
become a new transfer's credit, and a wheel that never downloaded counts as
installed. Identity is proven the way a final file proves it, through
``_final_matches``: the digest the pin carries, verified against the bytes on
disk. Where no digest is pinned -- a git source archive publishes none -- no
complete staged copy may be credited and the payload is transferred again.

Hermetic: no network, no runner install. Only the staged file on disk and what
the pin claims about it are involved.
"""

from __future__ import annotations

import hashlib
import tempfile
import types
import unittest
from pathlib import Path

from sculptr.engine.hub import (
    CancelledError,
    DownloadHooks,
    HubClient,
    RemoteFile,
    RetryController,
    staged_path,
)

SIZE = 4096
MATCHING = b"a" * SIZE
FOREIGN = b"z" * SIZE
DIGEST = hashlib.sha256(MATCHING).hexdigest()


class CreditedOnlyWithIdentity(unittest.TestCase):
    """One staged file on disk, three questions about whether it may be credited."""

    def _client(self, events: list[tuple[str, dict]]) -> HubClient:
        def log(kind, **fields):
            events.append((kind, fields))

        return HubClient(log=types.SimpleNamespace(event=log))

    def _hooks(self) -> DownloadHooks:
        # Cancellation stops the transfer before any socket opens: the decision
        # under test happens before the fetch, so the suite needs no network.
        return DownloadHooks(
            progress=lambda count: None,
            # The real shape: the journal's checkpoint writer takes the path, the
            # offset it commits, and the etag that tied those bytes to a revision.
            checkpoint=lambda *_args: None,
            paused=lambda: False,
            state=lambda **kwargs: None,
            cancelled=lambda: True,
        )

    def _remote(self, local_path: str, sha256: str | None) -> RemoteFile:
        return RemoteFile(
            repo_id="pinned/wheels",
            revision="f" * 40,
            remote_path="artifact.bin",
            local_path=local_path,
            size=SIZE,
            sha256=sha256,
        )

    def _staged(self, root: Path, local_path: str, data: bytes) -> Path:
        path = staged_path(root, "runner", local_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def _transfer(self, root: Path, events, local_path: str, sha256: str | None) -> list[str]:
        try:
            self._client(events).download(
                root,
                "runner",
                self._remote(local_path, sha256),
                self._hooks(),
                RetryController(),
            )
        except CancelledError:
            # The transfer stopped at its guard, which is the point of these
            # cases: what was decided about the staged bytes, before any fetch.
            pass
        return [kind for kind, _ in events]

    def test_the_bytes_the_pin_names_are_credited_without_a_fetch(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(str(temporary))
            events: list[tuple[str, dict]] = []
            self._staged(root, "wheels/numpy.bin", MATCHING)
            kinds = self._transfer(root, events, "wheels/numpy.bin", DIGEST)
            self.assertIn("stage_reuse", kinds)

    def test_an_orphan_of_the_same_size_is_never_credited(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(str(temporary))
            events: list[tuple[str, dict]] = []
            # Same pinned path, same pinned size, another artifact's bytes: the
            # size match alone used to call this a completed file of THIS
            # transfer. Nothing here proves otherwise, so nothing credits it.
            self._staged(root, "adapters/payload.bin", FOREIGN)
            kinds = self._transfer(root, events, "adapters/payload.bin", DIGEST)
            self.assertIn("staged_identity_unproven", kinds)
            self.assertNotIn("stage_reuse", kinds)

    def test_an_archive_that_publishes_no_digest_is_never_credited(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(str(temporary))
            events: list[tuple[str, dict]] = []
            # A git source archive carries no content digest, so a staged copy
            # of the announced length says nothing about which revision it is.
            self._staged(root, "adapters/hunyuan3d-2.bin", FOREIGN)
            kinds = self._transfer(root, events, "adapters/hunyuan3d-2.bin", None)
            self.assertIn("staged_identity_unproven", kinds)
            self.assertNotIn("stage_reuse", kinds)

    def test_the_bytes_on_disk_are_left_alone_by_the_refusal(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(str(temporary))
            staged = self._staged(root, "adapters/hunyuan3d-2.bin", FOREIGN)
            events: list[tuple[str, dict]] = []
            kinds = self._transfer(root, events, "adapters/hunyuan3d-2.bin", None)
            self.assertIn("staged_identity_unproven", kinds)
            # Existing download data stays: the refusal re-transfers, it never
            # deletes what an interrupted transfer already committed.
            self.assertTrue(staged.is_file())


if __name__ == "__main__":
    unittest.main()
