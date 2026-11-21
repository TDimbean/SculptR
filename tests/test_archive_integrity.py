"""An archive that cannot be read to its end installs nothing, credits nothing, and says why.

The live runner proved this fault on 2026-11-21: a git archive route publishes no
byte length of its own, so a pinned length can be short of the real body, the
transfer stops at that count, and extraction happily expands the whole first part
of the truncated gzip before it refuses at the last member. That leaves a partial
tree beside a journal entry that reads `installed`, and the `EOFError` it raises
reaches the daemon as an unexpected crash; every resume re-credits the entry and
re-extracts the same truncated payload forever.

The transport here is canned on purpose: it hands back the payload bytes the case
asks for, because what is under test is what provisioning makes of them -- the
credit, the unpack, the durable record -- not the fetch itself. Where a real
transport would have refused an undigested payload, the case pins `sha256=None`
and says so, which is the pre-fix state of a git archive route. Network, uv and a
GPU stay out.
"""

from __future__ import annotations

import hashlib
import io
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sculptr import runtime_manifest
from sculptr.engine.runtime_setup import (
    RUNNER_MODEL_ID,
    RuntimeSetupError,
    RunnerInstaller,
    _assert_archive_readable,
    _extract_tar,
)
from sculptr.engine.hub import ResumeUnsupported, TransferPaused
from sculptr.transfers import (
    IntentJournal,
    TransferStateJournal,
    partial_path,
    staged_path,
    transfer_id,
)


def _archive(members: dict[str, str]) -> bytes:
    """A real tar.gz, built by the same container the installer reads."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as bundle:
        for name, text in sorted(members.items()):
            payload = text.encode("utf-8")
            info = tarfile.TarInfo(name)
            info.size = len(payload)
            bundle.addfile(info, io.BytesIO(payload))
    return buffer.getvalue()


def _truncated(archive: bytes) -> bytes:
    """The first part of that container: a valid prefix, no end-of-stream marker."""
    return archive[: len(archive) // 2]


def _entry(**changes) -> dict:
    """One pinned source-archive entry in the shape the manifest builder emits."""
    entry = {
        "artifact_id": "canned-source",
        "kind": "source_archive",
        "url": "https://codeload.github.com/canned/repo/tar.gz/" + "c" * 40,
        "sha256": None,
        "size": None,
        "revision": "c" * 40,
        "target": "adapters/canned",
        "profiles": ("hi3d",),
        "depends_on": (),
        "license": "mit",
        "source": "",
        "optional": False,
        "verified": False,
        "verified_on": "",
        "note": "",
        "local_path": "adapters/canned",
    }
    entry.update(changes)
    return entry


class ContainerReading(unittest.TestCase):
    def test_a_truncated_container_writes_no_tree(self) -> None:
        with tempfile.TemporaryDirectory() as room:
            payload = Path(room) / "artifact.tar.gz"
            payload.write_bytes(_truncated(_archive({"pkg/a.py": "print(1)\n"})))
            destination = Path(room) / "artifact.tar.gz.unpacked"
            with self.assertRaises(RuntimeSetupError) as failure:
                _extract_tar(payload, destination)
            self.assertEqual(failure.exception.code, "archive_corrupt")
            self.assertIn("cannot be read", failure.exception.message)
            self.assertFalse((destination / "pkg" / "a.py").exists())
            # Half a tree is what an installed adapter used to look like; here
            # there is not even a directory to read as one.
            self.assertFalse(destination.exists())

    def test_the_probe_names_both_faults_it_can_find(self) -> None:
        with tempfile.TemporaryDirectory() as room:
            payload = Path(room) / "artifact.tar.gz"
            payload.write_bytes(_truncated(_archive({"pkg/a.py": "print(1)\n"})))
            reason = _assert_archive_readable(payload, 4096)
            self.assertIn("the payload holds", reason)
            self.assertIn("against a pinned", reason)
            self.assertIn("cannot be read to its end", reason)

    def test_a_whole_container_of_a_wrong_pin_is_still_refused(self) -> None:
        whole = _archive({"pkg/a.py": "print(1)\n"})
        with tempfile.TemporaryDirectory() as room:
            payload = Path(room) / "artifact.tar.gz"
            payload.write_bytes(whole)
            reason = _assert_archive_readable(payload, len(whole) + 1024)
            self.assertIn("the payload holds", reason)
            self.assertIn("against a pinned", reason)
            # The stream itself is fine: only the pin disagrees, and that is a
            # different repair from re-fetching a cut transfer.
            self.assertNotIn("cannot be read to its end", reason)

    def test_a_whole_container_of_its_own_pin_is_extracted(self) -> None:
        whole = _archive({"pkg/a.py": "print(1)\n", "pkg/b/c.py": "print(2)\n"})
        with tempfile.TemporaryDirectory() as room:
            payload = Path(room) / "artifact.tar.gz"
            payload.write_bytes(whole)
            self.assertIsNone(_assert_archive_readable(payload, len(whole)))
            destination = Path(room) / "artifact.tar.gz.unpacked"
            _extract_tar(payload, destination)
            for member in ("pkg/a.py", "pkg/b/c.py"):
                self.assertTrue((destination / member).is_file())


class ProvisioningCredit(unittest.TestCase):
    """Canned transport, real provisioning: the credit is what the test reads."""

    def _transport(self, payloads: dict[str, bytes], events: list):
        class CannedTransport:
            def __init__(self, hosts=None, log=None):
                self.log = log

            def announce_size(self, remote) -> None:
                # A git archive route sends no Content-Length; the canned case
                # pins one, so this half is never consulted.
                return None

            def download(self, directory, model_id, remote, hooks, controller, **_rest):
                target = staged_path(directory, model_id, remote.local_path)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(payloads[remote.local_path])
                events.append(("transport", remote.local_path))

        return CannedTransport

    def _run(self, room: str, entry: dict, payload: bytes, events: list) -> tuple[dict, str | None]:
        entries = [_entry()]
        entries[0].update(entry)
        transport = self._transport({entries[0]["local_path"]: payload}, events)
        code: str | None = None
        installer = RunnerInstaller(
            room, IntentJournal(room), TransferStateJournal(room), session_id="s-1"
        )
        installer._log_event = lambda kind, **fields: events.append((kind, fields.get("artifact")))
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
                code = error.code
        return installer.states.load(transfer_id(RUNNER_MODEL_ID, entries)), code

    def _flags(self, record: dict, local_path: str) -> dict:
        return record.get("files", {}).get(local_path, {})

    def test_an_unreadable_container_never_leaves_the_artifact_credited(self) -> None:
        archive = _archive({"pkg/a.py": "print(1)\n"})
        cut = _truncated(archive)
        entry = {"size": len(cut), "sha256": None}
        with tempfile.TemporaryDirectory() as room:
            events: list = []
            record, code = self._run(room, entry, cut, events)
            state = self._flags(record, "adapters/canned")
            self.assertEqual(code, "artifact_corrupt")
            self.assertFalse(state["installed"])
            self.assertFalse(state["verified"])
            self.assertEqual(record["state"], "retrying")
            self.assertEqual(record["error_code"], "artifact_corrupt")
            self.assertIn("cannot be read to its end", record["message"])
            runner_root = Path(room) / ".sculptr" / "runner"
            # The bytes survive where they were written: nothing here deletes a
            # transfer the user can still recover or re-fetch.
            self.assertTrue((runner_root / "adapters" / "canned").is_file())
            self.assertEqual(
                (runner_root / "adapters" / "canned").stat().st_size, len(cut)
            )
            self.assertFalse((runner_root / "adapters" / "canned.unpacked").exists())
            self.assertIn("artifact_corrupt", [name for name, _ in events])

    def test_a_digest_match_does_not_stand_in_for_a_whole_container(self) -> None:
        archive = _archive({"pkg/a.py": "print(1)\n"})
        cut = _truncated(archive)
        # A transport that verifies would pass this payload: it matches the length
        # and digest pinned for the bytes the route handed over. Only reading the
        # container to its end shows that the artifact is not the artifact.
        entry = {"size": len(cut), "sha256": hashlib.sha256(cut).hexdigest()}
        with tempfile.TemporaryDirectory() as room:
            events = []
            record, code = self._run(room, entry, cut, events)
            state = self._flags(record, "adapters/canned")
            self.assertEqual(code, "artifact_corrupt")
            self.assertFalse(state["installed"])
            self.assertFalse(state["verified"])
            self.assertEqual(record["state"], "retrying")

    def test_a_whole_payload_of_a_stale_pin_is_refused_before_unpacking(self) -> None:
        archive = _archive({"pkg/a.py": "print(1)\n"})
        entry = {"size": len(archive) + 4096, "sha256": None}
        with tempfile.TemporaryDirectory() as room:
            events = []
            record, code = self._run(room, entry, archive, events)
            state = self._flags(record, "adapters/canned")
            self.assertEqual(code, "artifact_corrupt")
            self.assertIn("the payload holds", record["message"])
            self.assertFalse(state["installed"])
            self.assertFalse(state["verified"])
            self.assertEqual(record["state"], "retrying")
            self.assertFalse(
                (Path(room) / ".sculptr" / "runner" / "adapters" / "canned.unpacked").exists()
            )

    def test_a_payload_the_transport_could_not_verify_is_installed_but_not_verified(self) -> None:
        archive = _archive({"pkg/a.py": "print(1)\n"})
        # The route published no digest, so nothing here can claim the bytes were
        # checked: the entry is complete against its announced length only.
        entry = {"size": len(archive), "sha256": None}
        with tempfile.TemporaryDirectory() as room:
            events = []
            record, code = self._run(room, entry, archive, events)
            state = self._flags(record, "adapters/canned")
            self.assertTrue(state["installed"])
            self.assertFalse(state["verified"])
            # Provisioning stops at the next stage -- the canned manifest carries
            # no uv and no interpreter -- which is what proves the unpack landed.
            self.assertEqual(code, "tool_missing")
            self.assertTrue(
                (
                    Path(room) / ".sculptr" / "runner" / "adapters" / "canned.unpacked" / "pkg" / "a.py"
                ).is_file()
            )

    def test_a_digest_pinned_payload_is_credited_as_verified(self) -> None:
        archive = _archive({"pkg/a.py": "print(1)\n"})
        entry = {"size": len(archive), "sha256": hashlib.sha256(archive).hexdigest()}
        with tempfile.TemporaryDirectory() as room:
            events = []
            record, code = self._run(room, entry, archive, events)
            state = self._flags(record, "adapters/canned")
            self.assertTrue(state["installed"])
            self.assertTrue(state["verified"])
            self.assertEqual(code, "tool_missing")


class ManifestPinning(unittest.TestCase):
    def test_the_measured_length_and_digest_are_the_ones_recorded(self) -> None:
        # Measured by streaming the pinned routes on 2026-11-21 (the Hi3DGen one
        # twice, agreeing both times); recorded here so a re-pin is a deliberate
        # act, and so a length short of the real body cannot come back quietly.
        measured = {
            "hi3dgen-source": (
                41828375,
                "5a5b8e87440fc433ead435874781a270f8fee66da4374309b618471a5e5b4111",
            ),
            "hunyuan3d-2.1-source": (
                154420177,
                "c26df8019841e8715095e680ba72907a515c101a95ad0d4c6ba0553e8b5732b6",
            ),
            "hunyuan3d-2-source": (
                80170129,
                "52b7c9647e457f9b4055e3488e06e675117eae01d6c48b28d8ec1b869a697b2c",
            ),
        }
        for platform in runtime_manifest.PLATFORMS:
            for entry in runtime_manifest.ARTIFACTS[platform]:
                pair = measured.get(entry["artifact_id"])
                if pair is None:
                    continue
                self.assertEqual(entry["size"], pair[0])
                self.assertEqual(entry["sha256"], pair[1])

    def test_an_archive_never_ships_without_something_to_measure(self) -> None:
        # The older refusal was `artifact_without_length`: an artifact with no
        # length cannot be resumed, measured or shown as a percentage, and a
        # git archive route announces nothing, so the manifest has to carry the
        # length itself.
        for platform in runtime_manifest.PLATFORMS:
            for entry in runtime_manifest.ARTIFACTS[platform]:
                measured = bool(entry["sha256"]) or int(entry["size"] or 0) > 0
                self.assertTrue(measured)
                if entry["kind"] == "source_archive":
                    self.assertGreater(int(entry["size"] or 0), 0)
                    self.assertEqual(len(entry["sha256"]), 64)

    def test_a_measured_digest_is_pinned_without_claiming_upstream_published_one(self) -> None:
        windows = {entry["artifact_id"]: entry for entry in runtime_manifest.ARTIFACTS["nt-x86_64"]}
        for platform in runtime_manifest.PLATFORMS:
            for entry in runtime_manifest.ARTIFACTS[platform]:
                if entry["kind"] != "source_archive":
                    continue
                # The value is ours, so the manifest must not claim the host
                # verified it; a mismatch on it is a pin to re-measure.
                self.assertFalse(entry["verified"])
                self.assertIn("2026-11-21", entry["note"])
                # The route is the same one both platforms name, so its measured
                # length and digest agree; only the dependency differs.
                same = windows[entry["artifact_id"]]
                self.assertEqual(entry["size"], same["size"])
                self.assertEqual(entry["sha256"], same["sha256"])
                self.assertEqual(entry["url"], same["url"])


class RouteResume(unittest.TestCase):
    """A route that answers 200 to a range request records the fact and restarts.

    Measured on 2026-11-21 against the pinned revisions: codeload serves a plain
    `200` for a `Range` request, so a saved prefix can never be finished by
    appending. Provisioning owns one durable record -- the identity its own
    manifest derives -- so the refusal has to be recorded there and handed back
    to `download` on the next pass; without that the sweep pauses on the same
    answer forever and these bytes never complete.
    """

    # A truncated prefix is what matters here, not its size: the canned route
    # commits part of the container it builds (a 122-byte tar.gz) and stops.
    PREFIX = 64

    def _pausing(self, whole: bytes, seen: list):
        prefix = self.PREFIX

        class PausingTransport:
            def __init__(self, hosts=None, log=None):
                self.log = log

            def download(self, directory, model_id, remote, hooks, controller, **rest):
                target = partial_path(directory, model_id, remote.local_path)
                target.parent.mkdir(parents=True, exist_ok=True)
                if int(rest["durable_offset"]) == 0:
                    # A first pass that was cut short: what it fsynced is
                    # committed, then the transfer parks as a pause.
                    target.write_bytes(whole[: prefix])
                    hooks.checkpoint(remote.local_path, prefix, None)
                    seen.append(dict(rest))
                    raise TransferPaused("interrupted", "engine stopped mid-file")
                # The next pass asks for the saved prefix and this route answers
                # 200 with the whole body, which cannot be appended to a prefix.
                seen.append(dict(rest))
                raise ResumeUnsupported(
                    f"{remote.remote_path}: server ignored the range request",
                    offset=prefix,
                    local_path=remote.local_path,
                )

        return PausingTransport

    def _completing(self, whole: bytes, seen: list):
        class CompletingTransport:
            def __init__(self, hosts=None, log=None):
                self.log = log

            def download(self, directory, model_id, remote, hooks, controller, **rest):
                seen.append(dict(rest))
                target = staged_path(directory, model_id, remote.local_path)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(whole)

        return CompletingTransport

    def _run_pass(self, room: str, transport, events: list) -> str | None:
        entries = [_entry(size=len(_archive({"pkg/a.py": "print(1)\n" * 900})), sha256=None)]
        installer = RunnerInstaller(room, IntentJournal(room), TransferStateJournal(room), session_id="s-r")
        installer._log_event = lambda kind, **fields: events.append((kind, fields.get("path")))
        code: str | None = None
        with patch("sculptr.engine.runtime_setup.journal_entries", new=lambda platform, names: entries), \
             patch("sculptr.engine.runtime_setup.ArtifactClient", new=transport):
            try:
                installer.provision(
                    {"payload": {"profiles": ("hi3d",)}}, lambda *a, **k: None, lambda: False, lambda: False
                )
            except (RuntimeSetupError, TransferPaused) as error:
                code = getattr(error, "reason", None) or getattr(error, "code", None)
        return code

    def _record(self, room: str) -> dict:
        entries = [_entry(size=len(_archive({"pkg/a.py": "print(1)\n" * 900})), sha256=None)]
        return RunnerInstaller(
            room, IntentJournal(room), TransferStateJournal(room), session_id="s-r"
        ).states.load(transfer_id(RUNNER_MODEL_ID, entries))

    def test_the_refusal_is_recorded_on_the_record_provisioning_owns(self) -> None:
        whole = _archive({"pkg/a.py": "print(1)\n" * 900})
        with tempfile.TemporaryDirectory() as room:
            events: list = []
            seen: list = []
            self.assertEqual(self._run_pass(room, self._pausing(whole, seen), events), "interrupted")
            self.assertEqual(self._run_pass(room, self._pausing(whole, seen), events), "resume_unsupported")
            state = self._record(room).get("files", {}).get("adapters/canned", {})
            # The refusal is a fact about the route, and it is recorded on the one
            # durable record provisioning owns -- the identity its own manifest
            # derives -- never on an older record that names the same path.
            self.assertTrue(state["resume_supported"] is False)
            self.assertEqual(seen[1]["durable_offset"], self.PREFIX)
            self.assertEqual(state["offset"], self.PREFIX)
            self.assertFalse(state.get("installed", False))
            self.assertFalse(state.get("verified", False))
            runner_root = Path(room) / ".sculptr" / "runner"
            # The prefix survives where a transfer keeps an unfinished one: the
            # payload store's `.part` file. Nothing here deletes a transfer the
            # user can still recover or re-fetch, and nothing is promoted early.
            saved = partial_path(runner_root, RUNNER_MODEL_ID, "adapters/canned")
            self.assertTrue(saved.is_file())
            self.assertEqual(saved.stat().st_size, self.PREFIX)
            self.assertFalse((runner_root / "adapters" / "canned").is_file())
            self.assertIn("resume_unsupported_recorded", [name for name, _ in events])

    def test_a_payload_left_by_an_older_pin_is_replaced_and_never_reused(self) -> None:
        whole = _archive({"pkg/a.py": "print(1)\n" * 900})
        digest = hashlib.sha256(whole).hexdigest()
        with tempfile.TemporaryDirectory() as room:
            runner_root = Path(room) / ".sculptr" / "runner"
            final = runner_root / "adapters" / "canned"
            final.parent.mkdir(parents=True, exist_ok=True)
            # What an earlier pass under an older manifest identity left at this
            # very path: bytes for another revision, credited in another record.
            final.write_bytes(whole[:16])
            staged = staged_path(runner_root, RUNNER_MODEL_ID, "adapters/canned")
            staged.parent.mkdir(parents=True, exist_ok=True)
            staged.write_bytes(whole)
            events: list = []
            installer = RunnerInstaller(
                room, IntentJournal(room), TransferStateJournal(room), session_id="s-p"
            )
            installer._log_event = lambda kind, **fields: events.append(kind)
            payload = installer._promote("adapters/canned", size=len(whole), sha256=digest)
            self.assertEqual(str(payload), str(final))
            # The copy this pass verified against the pin is what stands there now.
            self.assertEqual(final.stat().st_size, len(whole))
            self.assertEqual(final.read_bytes(), whole)
            self.assertIn("stale_payload_replaced", events)
        with tempfile.TemporaryDirectory() as room:
            runner_root = Path(room) / ".sculptr" / "runner"
            final = runner_root / "adapters" / "canned"
            final.parent.mkdir(parents=True, exist_ok=True)
            final.write_bytes(whole)
            installer = RunnerInstaller(
                room, IntentJournal(room), TransferStateJournal(room), session_id="s-p"
            )
            events = []
            installer._log_event = lambda kind, **fields: events.append(kind)
            # Bytes that answer to this pass's pin are credited without a copy --
            # the idempotent restart the runner relies on stays intact.
            payload = installer._promote("adapters/canned", size=len(whole), sha256=digest)
            self.assertEqual(str(payload), str(final))
            self.assertEqual(final.read_bytes(), whole)
            self.assertEqual(events, [])

    def test_the_next_pass_hands_that_fact_back_and_completes(self) -> None:
        whole = _archive({"pkg/a.py": "print(1)\n" * 900})
        with tempfile.TemporaryDirectory() as room:
            seen: list = []
            self.assertEqual(self._run_pass(room, self._pausing(whole, seen), []), "interrupted")
            self.assertEqual(self._run_pass(room, self._pausing(whole, seen), []), "resume_unsupported")
            events: list = []
            seen_after: list = []
            code = self._run_pass(room, self._completing(whole, seen_after), events)
            # The recorded refusal travels to `download`, and the prefix it saved
            # is still the offset it was handed: nothing was discarded between
            # the two passes, only the way of continuing changed.
            self.assertIs(seen_after[-1]["resume_supported"], False)
            self.assertEqual(seen_after[-1]["durable_offset"], self.PREFIX)
            self.assertEqual(code, "tool_missing")
            state = self._record(room).get("files", {}).get("adapters/canned", {})
            self.assertTrue(state["installed"])
            self.assertFalse(state["verified"])
            self.assertTrue(
                (
                    Path(room) / ".sculptr" / "runner" / "adapters" / "canned.unpacked" / "pkg" / "a.py"
                ).is_file()
            )


if __name__ == "__main__":
    unittest.main()
