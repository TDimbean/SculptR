"""A transfer credits what it proved, exactly once, and then closes.

The transfer record measures a file by the offset it committed, and `completed_bytes`
is the sum of those offsets. Every reuse path proves bytes without moving any --
a staged copy whose digest already matches the pin (`stage_reuse`), a final file
already installed at its path (`file_reuse`), a manifest that is wholly on disk,
and the runner channel's idempotent start that finds an artifact installed under
its own path -- so each left its file at offset zero. The aggregate then reported
less than `total_bytes` while every artifact verified: the live runner transfer
credited 2 942 941 239 of 5 519 090 195 with 12/12 files verified, sat at
`state=retrying phase=stalled error_code=resume_stalled`, and the resume sweep
re-armed its 900 second backoff over bytes that no longer existed to fetch.

Three rules are under test, and all of them are accounting rules, not transport
rules:

* credit follows the proof: only bytes a pinned digest was checked against earn
  a count, so a staged copy of an announced length with no digest pinned stays
  uncounted and the transport transfers it again;
* credit is idempotent: the value written is the file's pinned length, never a
  tally, so a second, third or tenth pass over the same file changes nothing,
  which is what makes a daemon restart, a retry and a shared interpreter safe;
* completion reads the journal, so a fully credited and verified transfer moves
  to the transfer's own terminal state instead of staying stalled, while a file
  short of its length or short of a digest keeps the record open.

Hermetic: no network, no runner install, no Blender. Only the bytes on disk, the
pins that describe them, and what the journal writes about both.
"""

from __future__ import annotations

import hashlib
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from sculptr.engine.hub import (
    CancelledError,
    DownloadHooks,
    HubClient,
    RemoteFile,
    RetryController,
    download_model,
    staged_path,
)
from sculptr.engine.runtime_setup import (
    RUNNER_MODEL_ID,
    RuntimeSetupError,
    RunnerInstaller,
)
from sculptr.transfers import (
    ACTIVE,
    INSTALLED,
    IntentJournal,
    TransferStateJournal,
    transfer_id,
)

SIZE = 4096
MATCHING = b"a" * SIZE
FOREIGN = b"z" * SIZE
DIGEST = hashlib.sha256(MATCHING).hexdigest()
GIT_SHA1 = hashlib.sha1(b"blob 4096\x00" + MATCHING).hexdigest()


def _wheel_entries() -> list[dict]:
    """Two canned wheels in the shape the manifest builder emits."""
    return [
        {
            "artifact_id": name,
            "kind": "wheel",
            "url": f"https://pypi.org/canned/{name}.whl",
            "sha256": DIGEST,
            "size": SIZE,
            "revision": "f" * 40,
            "profiles": ("hi3d",),
            "license": "mit",
            "local_path": f"wheels/{name}.whl",
        }
        for name in ("one", "two")
    ]


def _installer(room: str) -> RunnerInstaller:
    """An installer over one root, with its own journals over the same records."""
    return RunnerInstaller(
        room, IntentJournal(room), TransferStateJournal(room), session_id="s-canned"
    )


def _canned_transport(payloads: dict[str, bytes], seen: list):
    """A transport that writes the staged copy and says it was asked."""

    class CannedTransport:
        def __init__(self, hosts=None, log=None):
            self.log = log

        def announce_size(self, remote) -> None:
            return None

        def download(self, directory, model_id, remote, hooks, controller, **_rest):
            target = staged_path(directory, model_id, remote.local_path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payloads[remote.local_path])
            seen.append(remote.local_path)

    return CannedTransport


class JournalHooks:
    """Hooks whose checkpoint writes into a real journal, and nothing else."""

    def __init__(self, states: TransferStateJournal, holder: dict) -> None:
        self.holder = holder
        self.states = states
        self.credits: list[tuple[str, int]] = []

    def checkpoint(self, local_path: str, offset: int, etag: str | None) -> None:
        self.credits.append((local_path, int(offset)))
        self.holder["record"] = self.states.checkpoint(
            self.holder["record"], local_path, offset, etag=etag
        )

    def as_hooks(self) -> DownloadHooks:
        # Cancellation is the guard the transfer hits after the decision under
        # test, so no socket is ever needed in these cases.
        return DownloadHooks(
            progress=lambda count: None,
            checkpoint=self.checkpoint,
            paused=lambda: False,
            state=lambda **kwargs: None,
            cancelled=lambda: True,
        )


def _remote(local_path: str, sha256: str | None, git_sha1: str | None = None) -> RemoteFile:
    return RemoteFile(
        repo_id="pinned/wheels",
        revision="f" * 40,
        remote_path="artifact.bin",
        local_path=local_path,
        size=SIZE,
        sha256=sha256,
        git_sha1=git_sha1,
    )


class StageReuseCredit(unittest.TestCase):
    """The hub's own reuse branch, with a journal behind the hooks."""

    def _staged(self, root: Path, local_path: str, data: bytes) -> Path:
        path = staged_path(root, RUNNER_MODEL_ID, local_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def _entries(self, local_path: str, sha256: str | None) -> list[dict]:
        return [{"local_path": local_path, "size": SIZE, "sha256": sha256}]

    def _run(self, root: Path, local_path: str, sha256: str | None, passes: int) -> dict:
        entries = self._entries(local_path, sha256)
        states = TransferStateJournal(root)
        identifier = transfer_id(RUNNER_MODEL_ID, entries)
        holder = {"record": states.begin(
            {"transfer_id": identifier, "model_id": RUNNER_MODEL_ID},
            entries,
            attempt_id="a-canned",
            session_id="s-canned",
            state=ACTIVE,
        )}
        events: list[tuple[str, dict]] = []

        def log(kind, **fields):
            events.append((kind, fields))

        client = HubClient(log=types.SimpleNamespace(event=log))
        hooks = JournalHooks(states, holder)
        for _ in range(passes):
            try:
                client.download(
                    root,
                    RUNNER_MODEL_ID,
                    _remote(local_path, sha256),
                    hooks.as_hooks(),
                    RetryController(),
                )
            except CancelledError:
                # The guard stops the fetch after the reuse decision, which is
                # the whole point: what was credited about bytes already on disk.
                pass
        self.events = [kind for kind, _ in events]
        return holder["record"]

    def test_bytes_the_pin_names_are_credited_without_a_fetch(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(str(temporary))
            self._staged(root, "wheels/numpy.bin", MATCHING)
            record = self._run(root, "wheels/numpy.bin", DIGEST, 1)
            self.assertEqual(self.events, ["stage_reuse"])
            self.assertEqual(record["completed_bytes"], SIZE)
            self.assertEqual(record["total_bytes"], SIZE)
            self.assertEqual(record["files"]["wheels/numpy.bin"]["offset"], SIZE)

    def test_reusing_the_same_copy_thrice_credits_it_once(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(str(temporary))
            self._staged(root, "wheels/numpy.bin", MATCHING)
            record = self._run(root, "wheels/numpy.bin", DIGEST, 3)
            self.assertEqual(self.events, ["stage_reuse"] * 3)
            self.assertEqual(record["completed_bytes"], SIZE)
            self.assertEqual(record["files"]["wheels/numpy.bin"]["offset"], SIZE)

    def test_a_copy_of_the_right_length_with_no_digest_pinned_is_never_credited(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(str(temporary))
            self._staged(root, "adapters/hunyuan3d-2.bin", FOREIGN)
            record = self._run(root, "adapters/hunyuan3d-2.bin", None, 1)
            self.assertIn("staged_identity_unproven", self.events)
            self.assertNotIn("stage_reuse", self.events)
            self.assertEqual(record["completed_bytes"], 0)
            self.assertEqual(record["files"]["adapters/hunyuan3d-2.bin"]["offset"], 0)


class AlreadyInstalledManifest(unittest.TestCase):
    """The model channel: a manifest wholly on disk owes its full length."""

    def test_every_installed_file_is_credited_and_nothing_is_fetched(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(str(temporary))
            files = (
                _remote("wheels/torch.bin", DIGEST),
                _remote("adapters/repo.tar.gz", None, GIT_SHA1),
            )
            # The bytes each pin names, already at its manifest path.
            for remote in files:
                final = root / remote.local_path
                final.parent.mkdir(parents=True, exist_ok=True)
                final.write_bytes(MATCHING)
            entries = [
                {
                    "local_path": remote.local_path,
                    "size": remote.size,
                    "sha256": remote.sha256,
                }
                for remote in files
            ]
            states = TransferStateJournal(root)
            identifier = transfer_id("hunyuan", entries)
            holder = {"record": states.begin(
                {"transfer_id": identifier, "model_id": "hunyuan"},
                entries,
                attempt_id="a-canned",
                session_id="s-canned",
                state=ACTIVE,
            )}
            hooks = JournalHooks(states, holder)
            client = types.SimpleNamespace(
                resolve_model=lambda model: files,
                log_event=lambda **fields: None,
            )
            model = types.SimpleNamespace(model_id="hunyuan", name="Canned Model")
            installed, note = download_model(
                root,
                model,
                client,
                # The verifier's progress hook now also carries the bounded
                # `files=(done, total)` keyword; the stub accepts whatever the
                # verifier reports, the assertions below stay about the bytes.
                lambda *args, **_kwargs: None,
                lambda: False,
                marker_path=root / "install.json",
                hooks=hooks.as_hooks(),
                controller=RetryController(),
                file_states=holder["record"].get("files") or {},
            )
            self.assertTrue(installed)
            self.assertEqual(holder["record"]["completed_bytes"], 2 * SIZE)
            self.assertEqual(holder["record"]["total_bytes"], 2 * SIZE)
            self.assertEqual(sorted(hooks.credits), [
                ("adapters/repo.tar.gz", SIZE),
                ("wheels/torch.bin", SIZE),
            ])


class ProvisioningCompletion(unittest.TestCase):
    """Canned transport, real provisioning: the record is what the test reads."""

    def _entries(self) -> list[dict]:
        return _wheel_entries()

    def _provision(self, room: str, entries: list[dict], seen: list) -> tuple[str | None, dict]:
        payloads = {entry["local_path"]: MATCHING for entry in entries}
        transport = _canned_transport(payloads, seen)
        installer = _installer(room)
        code: str | None = None
        with patch(
            "sculptr.engine.runtime_setup.journal_entries", new=lambda platform, profiles: entries
        ), patch("sculptr.engine.runtime_setup.ArtifactClient", new=transport):
            try:
                installer.provision(
                    {"payload": {"profiles": ("hi3d",)}},
                    lambda *args, **_rest: None,
                    lambda: False,
                    lambda: False,
                )
            except RuntimeSetupError as error:
                # The canned case has no uv or interpreter to build an
                # environment with; the transfer record it wrote is the subject.
                code = error.code
        return code, installer.states.load(transfer_id(RUNNER_MODEL_ID, entries))

    def test_a_fully_verified_transfer_closes_instead_of_stalling(self) -> None:
        with tempfile.TemporaryDirectory() as room:
            seen: list = []
            code, record = self._provision(room, self._entries(), seen)
            self.assertEqual(record["state"], INSTALLED)
            self.assertEqual(record["phase"], "installed")
            self.assertIsNone(record["error_code"])
            self.assertEqual(record["completed_bytes"], record["total_bytes"])
            self.assertEqual(sorted(seen), ["wheels/one.whl", "wheels/two.whl"])
            self.assertIsNotNone(record["finished_at"])

    def test_a_restarted_engine_rereads_the_record_and_counts_it_once(self) -> None:
        with tempfile.TemporaryDirectory() as room:
            entries = self._entries()
            first: list = []
            self._provision(room, entries, first)
            # A new installer over the same root is what a daemon restart builds:
            # the record is loaded, not begun again.
            second: list = []
            _, record = self._provision(room, entries, second)
            self.assertEqual(second, [])
            self.assertEqual(record["state"], INSTALLED)
            self.assertEqual(record["completed_bytes"], record["total_bytes"])

    def _open_record(self, room: str, entries: list[dict], changes: dict) -> dict:
        states = TransferStateJournal(room)
        identifier = transfer_id(RUNNER_MODEL_ID, entries)
        record = states.begin(
            {"transfer_id": identifier, "model_id": RUNNER_MODEL_ID},
            entries,
            attempt_id="a-canned",
            session_id="s-canned",
            state=ACTIVE,
        )
        for entry in entries:
            states.mark_file(record, entry["local_path"], **changes)
            record = states.load(identifier)
        return record

    def _close(self, room: str, record: dict, entries: list[dict]) -> dict:
        installer = _installer(room)
        holder = {"record": record}
        installer._close_transfer(holder, entries)
        return holder["record"]

    def test_a_file_short_of_its_pinned_length_never_closes_the_record(self) -> None:
        with tempfile.TemporaryDirectory() as room:
            entries = self._entries()
            record = self._open_record(room, entries, {"verified": True, "offset": SIZE - 1})
            self.assertEqual(record["completed_bytes"], 2 * (SIZE - 1))
            closed = self._close(room, record, entries)
            self.assertEqual(closed["state"], ACTIVE)

    def test_an_entry_with_no_digest_pinned_never_closes_the_record(self) -> None:
        with tempfile.TemporaryDirectory() as room:
            entries = [dict(entry, sha256=None) for entry in self._entries()]
            record = self._open_record(room, entries, {"offset": SIZE})
            closed = self._close(room, record, entries)
            self.assertEqual(closed["state"], ACTIVE)


def _final(root: str, local_path: str) -> Path:
    """Where a runner artifact lives once its verified copy is promoted."""
    return Path(root) / ".sculptr" / "runner" / local_path


class ReconciledClaim(unittest.TestCase):
    """A stale claim on disk becomes a proven length, or a refusal."""

    def _entries(self) -> list[dict]:
        return _wheel_entries()

    def _seed(self, room: str, data: bytes) -> None:
        """The live shape the defect left behind: claimed verified, counted zero."""
        for entry in self._entries():
            final = _final(room, entry["local_path"])
            final.parent.mkdir(parents=True, exist_ok=True)
            final.write_bytes(data)
        states = TransferStateJournal(room)
        identifier = transfer_id(RUNNER_MODEL_ID, self._entries())
        record = states.begin(
            {"transfer_id": identifier, "model_id": RUNNER_MODEL_ID},
            self._entries(),
            attempt_id="a-canned",
            session_id="s-canned",
            state=ACTIVE,
        )
        for entry in self._entries():
            states.mark_file(record, entry["local_path"], verified=True, installed=True)
            record = states.load(identifier)

    def _pass(self, room: str, installer: RunnerInstaller) -> tuple[str | None, list]:
        entries = self._entries()
        seen: list = []
        payloads = {entry["local_path"]: MATCHING for entry in entries}
        transport = _canned_transport(payloads, seen)
        code: str | None = None
        with patch("sculptr.engine.runtime_setup.journal_entries",
                   new=lambda platform, profiles: entries), \
             patch("sculptr.engine.runtime_setup.ArtifactClient", new=transport):
            try:
                installer.provision(
                    {"payload": {"profiles": ("hi3d",)}},
                    lambda *args, **_rest: None,
                    lambda: False,
                    lambda: False,
                )
            except RuntimeSetupError as error:
                code = error.code
        return code, seen

    def test_a_record_claimed_but_not_counted_is_rewritten_without_a_fetch(self) -> None:
        with tempfile.TemporaryDirectory() as room:
            self._seed(room, MATCHING)
            installer = _installer(room)
            _, fetches = self._pass(room, installer)
            loaded = installer.states.load(transfer_id(RUNNER_MODEL_ID, self._entries()))
            self.assertEqual(fetches, [])
            self.assertEqual(loaded["completed_bytes"], loaded["total_bytes"])
            self.assertEqual(loaded["state"], INSTALLED)
            for entry in self._entries():
                self.assertTrue(_final(room, entry["local_path"]).is_file())

    def test_bytes_that_are_not_the_pin_are_never_credited(self) -> None:
        with tempfile.TemporaryDirectory() as room:
            # Right length, another artifact's bytes at the manifest path: the
            # length says a payload is whole, only the pinned digest says whose,
            # and it disagrees, so promotion refuses and nothing is counted.
            self._seed(room, FOREIGN)
            installer = _installer(room)
            code, _ = self._pass(room, installer)
            loaded = installer.states.load(transfer_id(RUNNER_MODEL_ID, self._entries()))
            self.assertEqual(code, "artifact_not_staged")
            self.assertEqual(loaded["completed_bytes"], 0)
            self.assertNotEqual(loaded["state"], INSTALLED)


if __name__ == "__main__":
    unittest.main()
