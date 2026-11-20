"""The durable records an older build wrote are migrated on disk, not only pruned.

An older build stored a place and an acceptance in the records it owned: the
intent and transfer-state journals, the job archives and their session copies,
the command payloads it queued, the runtime install records, and the
diagnostics logs. Nothing reads those keys now, so they are dropped where a
record is read; that keeps a control from coming back, but the file on disk
still promises an authority nothing interprets. `scrub_persisted_authority`
rewrites the records themselves, under the engine lock, atomically, and reports
only how many keys left -- never what they held, and never a value it looked up
or inferred.

Nothing here needs the network, an engine or a second Blender session: the
journals, archives, logs and artifacts are built on disk and driven directly.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sculptr.process import EngineLock
from sculptr.transfers import (
    DEPRECATED_AUTHORITY_KEYS,
    SCHEMA,
    JournalError,
    IntentJournal,
    TransferStateJournal,
    scrub_persisted_authority,
    intent_path,
    state_path,
)

IDENTIFIER = "t-" + "ab" * 16
CLEAN_ID = "t-" + "cd" * 16
TRANSFER_KEYS = frozenset(DEPRECATED_AUTHORITY_KEYS)
# The values an older build wrote into those keys. They are invented here, never
# looked up: a migration must not be able to name a place it found.
LEGACY_VALUES = ("united-states", "eu-west-1", "declared-by-user")


def _legacy_authorization() -> dict:
    """The authority block an older build persisted, plus what is still read."""
    return {
        "territory": "united-states",
        "region": "eu-west-1",
        "country": "us",
        "acknowledged": True,
        "declared_by": "declared-by-user",
        "license_required": True,
        "license_authorized": True,
        "notice": "The file is unavailable for legal reasons. Review the model's license.",
    }


def _write_json(path: Path, record) -> None:
    """Seed a record the way an older build left it: plain, one JSON document."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8")


def _seed(models: Path) -> None:
    """Write every record kind an older build owned, and the kinds it left clean."""
    authorization = _legacy_authorization()
    pinned = [
        {
            "repo_id": "huggingface/Hunyuan3D-2",
            "revision": "main",
            "target_prefix": "",
            "include": ["*"],
            "exclude": [],
            "files": [{"path": "model.fp16.safetensors", "sha256": "e" * 64}],
        }
    ]
    _write_json(
        intent_path(models, IDENTIFIER),
        {
            "schema": SCHEMA,
            "transfer_id": IDENTIFIER,
            "model_id": "runner",
            "request": "requested",
            "pinned": pinned,
            "authorization": dict(authorization),
        },
    )
    _write_json(
        state_path(models, IDENTIFIER),
        {
            "schema": SCHEMA,
            "transfer_id": IDENTIFIER,
            "model_id": "runner",
            "state": "active",
            "attempt": "a1700000000-9f8e7d6c",
            "attempt_id": "a1700000000-9f8e7d6c",
            "completed_bytes": 2596950983,
            "total_bytes": 5263473541,
            "files": {
                "model.fp16.safetensors": {
                    "offset": 2596950983,
                    "size": 5263473541,
                    "sha256": "e" * 64,
                    "etag": 'W/"7f4a"',
                    "state": "partial",
                }
            },
            "checkpoints": [{"at": 2596950983, "written": 1700000000.0}],
            "resume_progress": {"signature": "1700000000.0|2596950983", "stalls": 1},
            "authorization": dict(authorization),
        },
    )
    # A record with nothing to remove: the migration must not rewrite it.
    _write_json(
        intent_path(models, CLEAN_ID),
        {
            "schema": SCHEMA,
            "transfer_id": CLEAN_ID,
            "model_id": "clean",
            "request": "requested",
            "authorization": {"license_authorized": True},
        },
    )
    # Recovery archives: the engine's job archive, and the same job in a session.
    _write_json(
        models / ".sculptr" / "jobs" / "job-1.json",
        {
            "job_id": "job-1",
            "status": "partial",
            "policy": dict(authorization),
            "progress": {"bytes": 2596950983, "files": 1},
        },
    )
    session = models / ".sculptr" / "session" / "1f2e3d4c"
    _write_json(
        session / "states" / "job-1.json",
        {"job_id": "job-1", "state": "running", "declared_by": "declared-by-user"},
    )
    _write_json(
        session / "commands" / "cmd-1.json",
        {
            "action": "runtime_install",
            "job_id": "job-1",
            "payload": {"profiles": ["hunyuan"], "acknowledged": True, "territory": "united-states"},
        },
    )
    _write_json(session / "client-heartbeat.json", {"pid": 4321, "at": 1700000000.0})
    # A runtime install record and a diagnostics log, one JSON object a line.
    _write_json(
        models / ".sculptr" / "installs" / "runner.json",
        {"model_id": "runner", "declared_by": "declared-by-user", "installed": ["weights.bin"]},
    )
    log = models / ".sculptr" / "logs" / "engine.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(
        json.dumps(
            {"at": "2026-11-15T10:00:00", "kind": "engine_start", "fields": {"territory": "united-states"}}
        )
        + "\n"
        + PROSE_LINE
        + "\n"
        + json.dumps({"at": "2026-11-15T10:01:00", "kind": "engine_exit", "fields": {}})
        + "\n",
        encoding="utf-8",
    )
    # Not a document: an interrupted writer, and a binary the tree also holds.
    broken = models / ".sculptr" / "jobs" / "broken.json"
    broken.parent.mkdir(parents=True, exist_ok=True)
    broken.write_text("{ not json\n", encoding="utf-8")
    binary = models / ".sculptr" / "installs" / "notes.bin"
    binary.parent.mkdir(parents=True, exist_ok=True)
    binary.write_bytes(b"\x00\x01\x02not a document\xfe")
    # A downloaded artifact: outside the record tree, and never a document.
    artifact = models / "runner.partial" / "model.fp16.safetensors.part"
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_bytes(b"half a world of bytes")


PROSE_LINE = "Traceback (most recent frame) -- a line that is not a document"


def _documents(models: Path) -> dict[str, object]:
    """Every record under `.sculptr` as parsed content; a lock or sidecar is not one."""
    found: dict[str, object] = {}
    for path in sorted((models / ".sculptr").rglob("*")):
        if not path.is_file() or not _is_document(path):
            continue
        text = path.read_text(encoding="utf-8")
        if path.name.endswith(".json"):
            try:
                found[str(path)] = json.loads(text)
            except ValueError:
                found[str(path)] = text
        else:
            lines = []
            for line in text.splitlines():
                try:
                    lines.append(json.loads(line))
                except ValueError:
                    lines.append(line)
            found[str(path)] = lines
    return found


def _is_document(path: Path) -> bool:
    return path.name.endswith(".json") or path.name.endswith(".log")


def _snapshots(models: Path) -> dict[str, tuple[int, int, bytes]]:
    """Bytes and stamps of every file the migration may or may not rewrite."""
    seen: dict[str, tuple[int, int, bytes]] = {}
    for root in (models / ".sculptr", models / "runner.partial"):
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            # The engine lock and its sidecar belong to the lock, not to the records.
            if path.name.endswith(".lock") or path.name.endswith(".pid"):
                continue
            stat = path.stat()
            seen[str(path)] = (stat.st_size, stat.st_mtime_ns, path.read_bytes())
    return seen


def _keys(value) -> set[str]:
    """Every mapping key inside a record, at any depth, log lines included."""
    if isinstance(value, dict):
        found = set(value)
        for item in value.values():
            found |= _keys(item)
        return found
    if isinstance(value, list):
        found = set()
        for item in value:
            found |= _keys(item)
        return found
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except ValueError:
            return set()
        return _keys(parsed)
    return set()


def _seed_legacy_count(documents: dict[str, object]) -> tuple[int, int]:
    """How many records carry a deprecated key, and how many keys in total.

    A seeded record holds each deprecated name at most once, so the names a
    document carries are also the keys that will be removed from it.
    """
    files = 0
    keys = 0
    for document in documents.values():
        found = len(_keys(document) & TRANSFER_KEYS)
        if found:
            files += 1
            keys += found
    return files, keys


class Recorder:
    """A logger that only remembers what it was asked to say."""

    def __init__(self) -> None:
        self.events: list[tuple[str, dict]] = []

    def event(self, kind: str, **fields) -> None:
        self.events.append((kind, fields))


class JournalMigration(unittest.TestCase):
    def setUp(self) -> None:
        self.models = Path(tempfile.mkdtemp(prefix="sculptr-migration-"))
        _seed(self.models)
        self.lock_path = self.models / ".sculptr" / "engine.lock"
        self.before_documents = _documents(self.models)
        self.before_snapshots = _snapshots(self.models)
        self.expected_files, self.expected_keys = _seed_legacy_count(self.before_documents)

    def tearDown(self) -> None:
        shutil.rmtree(self.models, ignore_errors=True)

    def _migrate(self, *, log: Recorder | None = None) -> dict[str, int]:
        lock = EngineLock(self.lock_path).acquire()
        try:
            return scrub_persisted_authority(
                self.models, engine_lock=lock, log=log if log else None
            )
        finally:
            lock.release()

    def test_the_deprecated_keys_are_gone_from_every_record(self) -> None:
        self._migrate()
        after = _documents(self.models)
        offenders = {
            key
            for document in after.values()
            for key in _keys(document)
            if key in TRANSFER_KEYS
        }
        self.assertEqual(offenders, set())

    def test_the_journals_still_load_after_the_migration(self) -> None:
        self._migrate()
        intent = IntentJournal(self.models).load(IDENTIFIER)
        state = TransferStateJournal(self.models).load(IDENTIFIER)
        self.assertTrue(intent and state)
        self.assertEqual(intent["model_id"], "runner")
        self.assertEqual(intent["request"], "requested")
        self.assertEqual(
            sorted(intent["authorization"]),
            ["license_authorized", "license_required", "notice"],
        )
        self.assertEqual(sorted(state["authorization"]), sorted(intent["authorization"]))

    def test_the_access_controls_and_their_notice_survive(self) -> None:
        path = str(intent_path(self.models, IDENTIFIER))
        self._migrate()
        after = _documents(self.models)[path]
        self.assertEqual(after["authorization"]["license_required"], True)
        self.assertEqual(after["authorization"]["license_authorized"], True)
        self.assertEqual(
            after["authorization"]["notice"],
            "The file is unavailable for legal reasons. Review the model's license.",
        )
        self.assertEqual(after["pinned"], self.before_documents[path]["pinned"])

    def test_offsets_checkpoints_and_digests_are_untouched(self) -> None:
        path = str(state_path(self.models, IDENTIFIER))
        before = self.before_documents[path]
        self._migrate()
        after = _documents(self.models)[path]
        for field in (
            "attempt",
            "attempt_id",
            "completed_bytes",
            "total_bytes",
            "state",
            "checkpoints",
            "resume_progress",
        ):
            self.assertEqual(after[field], before[field])
        self.assertEqual(after["files"], before["files"])

    def test_a_recovery_archive_keeps_its_progress(self) -> None:
        archive = str(self.models / ".sculptr" / "jobs" / "job-1.json")
        session = str(
            self.models / ".sculptr" / "session" / "1f2e3d4c" / "states" / "job-1.json"
        )
        self._migrate()
        after = _documents(self.models)
        self.assertEqual(after[archive]["progress"], self.before_documents[archive]["progress"])
        self.assertEqual(after[archive]["job_id"], self.before_documents[archive]["job_id"])
        self.assertEqual(after[session]["state"], self.before_documents[session]["state"])

    def test_a_queued_command_keeps_its_transaction(self) -> None:
        command = str(
            self.models / ".sculptr" / "session" / "1f2e3d4c" / "commands" / "cmd-1.json"
        )
        self._migrate()
        after = _documents(self.models)[command]
        self.assertEqual(after["action"], "runtime_install")
        self.assertEqual(after["job_id"], "job-1")
        self.assertEqual(after["payload"]["profiles"], ["hunyuan"])

    def test_a_record_that_carries_nothing_is_left_untouched(self) -> None:
        clean = str(intent_path(self.models, CLEAN_ID))
        heartbeat = str(
            self.models / ".sculptr" / "session" / "1f2e3d4c" / "client-heartbeat.json"
        )
        self._migrate()
        after = _snapshots(self.models)
        self.assertEqual(self.before_snapshots[clean], after[clean])
        self.assertEqual(self.before_snapshots[heartbeat], after[heartbeat])
        self.assertEqual(set(self.before_snapshots), set(after))

    def test_the_migration_is_idempotent(self) -> None:
        self._migrate()
        middle = _snapshots(self.models)
        again = self._migrate()
        self.assertEqual(again, {"files": 0, "keys": 0})
        self.assertEqual(middle, _snapshots(self.models))

    def test_the_report_names_counts_and_never_a_removed_value(self) -> None:
        recorder = Recorder()
        counts = self._migrate(log=recorder)
        self.assertEqual(recorder.events, [("authority_scrubbed", counts)])
        self.assertEqual(counts["keys"], self.expected_keys)
        self.assertEqual(counts["files"], self.expected_files)
        reported = json.dumps([counts, recorder.events], ensure_ascii=False)
        for value in LEGACY_VALUES:
            self.assertNotIn(value, reported)

    def test_a_removed_value_never_reappears_in_a_record(self) -> None:
        self._migrate()
        text = "".join(
            path.read_text(encoding="utf-8")
            for path in sorted((self.models / ".sculptr").rglob("*"))
            if path.is_file() and _is_document(path)
        )
        for value in LEGACY_VALUES:
            self.assertNotIn(value, text)

    def test_the_migration_never_adds_or_renames_a_key(self) -> None:
        self._migrate()
        after = _documents(self.models)
        self.assertEqual(set(after), set(self.before_documents))
        for path, document in after.items():
            self.assertTrue(_keys(document) <= _keys(self.before_documents[path]))

    def test_a_line_that_is_not_a_document_survives_the_log_migration(self) -> None:
        log = self.models / ".sculptr" / "logs" / "engine.log"
        before = log.read_text(encoding="utf-8").splitlines()
        self._migrate()
        after = log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(before), len(after))
        self.assertIn(PROSE_LINE, after)
        self.assertNotIn("united-states", "".join(after))

    def test_a_record_that_is_not_a_document_is_left_as_it_is(self) -> None:
        broken = self.models / ".sculptr" / "jobs" / "broken.json"
        binary = self.models / ".sculptr" / "installs" / "notes.bin"
        before = (broken.read_bytes(), binary.read_bytes())
        self._migrate()
        self.assertEqual(before, (broken.read_bytes(), binary.read_bytes()))

    def test_an_artifact_is_never_visited(self) -> None:
        artifact = self.models / "runner.partial" / "model.fp16.safetensors.part"
        before = (artifact.stat().st_mtime_ns, artifact.read_bytes())
        self._migrate()
        self.assertEqual(before, (artifact.stat().st_mtime_ns, artifact.read_bytes()))

    def test_the_migration_refuses_to_run_without_a_held_lock(self) -> None:
        with self.assertRaises(ValueError):
            scrub_persisted_authority(
                self.models, engine_lock=EngineLock(self.lock_path), log=None
            )
        self.assertEqual(self.before_documents, _documents(self.models))
        self.assertEqual(self.before_snapshots, _snapshots(self.models))

    def test_a_swap_that_cannot_land_keeps_the_record_that_is_already_there(self) -> None:
        journal = intent_path(self.models, IDENTIFIER)
        before = journal.read_bytes()
        with patch(
            "sculptr.transfers.replace_atomic",
            side_effect=PermissionError("[WinError 5] Access is denied"),
        ):
            with self.assertRaises(JournalError) as caught:
                self._migrate()
        self.assertIn("Cannot persist", str(caught.exception))
        self.assertEqual(journal.read_bytes(), before)
        survivors = {
            key
            for document in _documents(self.models).values()
            for key in _keys(document)
            if key in TRANSFER_KEYS
        }
        self.assertTrue(survivors)


if __name__ == "__main__":
    unittest.main()
