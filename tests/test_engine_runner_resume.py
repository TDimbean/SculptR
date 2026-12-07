"""Runner recovery: the sweep hands a runner transfer back to provisioning.

Two facts drive this module, both read off the live machine. Runner provisioning
opens a durable transfer under the pseudo-model id `runner`, which the model
catalog cannot resolve -- resuming it through `download_model` answered
"Unknown model: runner" and the sweep re-enqueued that attempt every 30 seconds,
forever. And a resume that leaves the journal exactly where it was is not
progress, so it must not be replayed without limit.

The engine is exercised, not paraphrased: `EngineDaemon` is built over a scratch
models root and its sweep runs, with `_spawn` captured instead of started --
starting provisioning would fetch pinned artifacts and run `uv`, which this
sandbox blocks. The captured request still passes the engine's own wire
protocol, so "the runner channel is entered correctly" is proven at the wire,
and `tests/test_runtime_progress.py` covers the provisioning layer's half:
partials credited, offsets resumed, installed artifacts not re-fetched.
"""

from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

import sculptr.engine.daemon as daemon_module
from sculptr.engine.daemon import RESUME_STALL_ATTEMPTS, EngineDaemon
from sculptr.engine.hub import HubClient
from sculptr.engine.protocol import validate_command
from sculptr.runtime import RUNNER_MODEL_ID, journal_entries
from sculptr.transfers import (
    ACTIVE,
    PAUSED_STATE,
    RETRYING,
    IntentJournal,
    TransferStateJournal,
    new_attempt_id,
    transfer_id,
)

MODEL_ID = "some-model"
# The fixture must describe what the CURRENT manifest pins, because a record whose
# identity the manifest no longer derives is history (superseded), not resumable.
# Deriving it here keeps the invariant under test -- "an interrupted runner
# install resumes through provisioning" -- true for whatever profiles exist.
from sculptr.runtime_manifest import PROFILES as RUNNER_PROFILES

PROFILE_NAMES = tuple(RUNNER_PROFILES)


def pinned():
    return [dict(entry) for entry in journal_entries("nt-x86_64", PROFILE_NAMES)]


class Sweeper:
    """One engine, one sweep. `_spawn` is captured, and a finished job's claim is
    released, so the same engine can sweep again without standing up a download."""

    def __init__(self, models: Path, session: Path, nonce: str) -> None:
        self.daemon = EngineDaemon(
            session,
            models,
            nonce,
            hub=HubClient("http://127.0.0.1:1"),
        )
        self.commands: list[dict] = []
        self.daemon._spawn = self._capture
        self.daemon._online_available = lambda: True

    def _capture(self, command: dict) -> None:
        # The engine would reject a malformed request on its own wire; do the
        # same here, so a sweep that builds a bad command fails this test.
        validate_command(dict(command), self.daemon.nonce)
        self.commands.append(dict(command))

    def sweep(self) -> int:
        self.daemon._resume_transfers()
        self.daemon._active_models.clear()
        return len(self.commands)


def write_interrupted_runner_install(models: Path) -> str:
    """A runner transfer that died mid-transfer, then lost its engine."""
    entries = pinned()
    identifier = transfer_id(RUNNER_MODEL_ID, entries)
    IntentJournal(str(models)).request_pinned(RUNNER_MODEL_ID, entries)
    states = TransferStateJournal(str(models))
    record = states.begin(
        {"transfer_id": identifier, "model_id": RUNNER_MODEL_ID},
        entries,
        attempt_id=new_attempt_id(),
        session_id="engine-1",
        state=ACTIVE,
    )
    # Two artifacts hold bytes: one part-way, one whole. Provisioning resumes
    # from those offsets and credits the whole one without fetching it again.
    record = states.checkpoint(record, record["manifest"][0]["local_path"], 1_000)
    states.checkpoint(record, record["manifest"][1]["local_path"], 2_000)
    states.finish(states.load(identifier), PAUSED_STATE, phase="interrupted", message="engine went away")
    return identifier


class Routing(unittest.TestCase):
    def test_an_interrupted_runner_install_resumes_through_provisioning(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            models = Path(root) / "models"
            models.mkdir()
            write_interrupted_runner_install(models)
            swept = Sweeper(models, Path(root) / "session-a", "nonce-a")
            self.assertEqual(swept.sweep(), 1)
            command = swept.commands[0]
            self.assertEqual(command["action"], "runtime_install")
            self.assertEqual(command["model_id"], RUNNER_MODEL_ID)
            self.assertEqual(command["payload"]["profiles"], list(PROFILE_NAMES))

    def test_a_runner_resume_never_asks_the_catalog_for_a_model(self) -> None:
        # The live signature of the old bug: `download_model` on `runner`, which
        # the catalog answered with "Unknown model". Prove the lookup is not on
        # the path a runner resume takes.
        looked_up: list[str] = []
        real_get_model = daemon_module.get_model
        daemon_module.get_model = lambda model_id: looked_up.append(model_id) or {}
        try:
            with tempfile.TemporaryDirectory() as root:
                models = Path(root) / "models"
                models.mkdir()
                write_interrupted_runner_install(models)
                swept = Sweeper(models, Path(root) / "session-a", "nonce-a")
                swept.sweep()
                self.assertEqual(looked_up, [])
                self.assertEqual(swept.commands[0]["action"], "runtime_install")
        finally:
            EngineDaemon.get_model = real_get_model

    def test_the_resume_carries_the_transfer_that_owns_the_saved_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            models = Path(root) / "models"
            models.mkdir()
            identifier = write_interrupted_runner_install(models)
            states = TransferStateJournal(str(models))
            before = states.load(identifier)
            swept = Sweeper(models, Path(root) / "session-a", "nonce-a")
            swept.sweep()
            self.assertEqual(swept.commands[0]["transfer_id"], identifier)
            self.assertEqual(
                swept.commands[0]["transfer_id"],
                transfer_id(RUNNER_MODEL_ID, pinned()),
                "provisioning re-opens this record, it cannot start a second copy",
            )
            after = states.load(identifier)
            self.assertEqual(after["completed_bytes"], before["completed_bytes"])
            for path, entry in before["files"].items():
                self.assertGreaterEqual(int(after["files"][path]["offset"]), int(entry["offset"]))
            self.assertEqual(after["manifest"], before["manifest"], "the pinned manifest survives")

    def test_a_second_engine_resumes_the_same_runner_transfer(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            models = Path(root) / "models"
            models.mkdir()
            identifier = write_interrupted_runner_install(models)
            first = Sweeper(models, Path(root) / "session-a", "nonce-a")
            first.sweep()
            second = Sweeper(models, Path(root) / "session-b", "nonce-b")
            self.assertEqual(second.sweep(), 1)
            self.assertEqual(second.commands[0]["transfer_id"], identifier)
            self.assertEqual(second.commands[0]["action"], "runtime_install")
            self.assertNotEqual(second.commands[0]["job_id"], first.commands[0]["job_id"])
            # A resumed transaction must not restart from zero: the bytes the
            # dead engine had committed stay credited in the durable record, and
            # a fresh sweep has no right to overwrite them.
            resumed = TransferStateJournal(str(models)).load(identifier)
            offsets = {
                str(name): int(entry.get("offset") or 0)
                for name, entry in resumed["files"].items()
            }
            self.assertGreaterEqual(sum(offsets.values()), 3_000, msg="committed bytes were reset")
            payload = second.commands[0].get("payload", {})
            self.assertEqual(
                set(str(key) for key in payload),
                {"profiles"},
                msg="the resume asked for more than the worker set -- a fresh byte payload would restart the transfer",
            )

    def test_a_model_transfer_still_resumes_through_the_download_channel(self) -> None:
        entries = pinned()
        with tempfile.TemporaryDirectory() as root:
            models = Path(root) / "models"
            models.mkdir()
            intent = IntentJournal(str(models)).request_pinned(
                MODEL_ID,
                entries,
                authorization={"license_required": False, "license_authorized": True},
            )
            identifier = intent["transfer_id"]
            states = TransferStateJournal(str(models))
            record = states.begin(
                {"transfer_id": identifier, "model_id": MODEL_ID},
                entries,
                attempt_id=new_attempt_id(),
                session_id="engine-1",
                state=ACTIVE,
            )
            record = states.checkpoint(record, record["manifest"][2]["local_path"], 1_500)
            states.finish(states.load(identifier), PAUSED_STATE, phase="interrupted", message="engine went away")
            swept = Sweeper(models, Path(root) / "session-a", "nonce-a")
            swept.sweep()
            self.assertEqual(len(swept.commands), 1)
            command = swept.commands[0]
            self.assertEqual(command["action"], "download_model")
            self.assertEqual(command["model_id"], MODEL_ID)
            self.assertNotIn("payload", command)

    def test_a_manifest_without_profile_names_still_provisions_the_pinned_workers(self) -> None:
        # An older build wrote manifests without the profile names an entry
        # belongs to: the resume falls back to the pinned set the Runner card
        # owns, so provisioning never receives an empty worker list.
        entries = pinned()
        for entry in entries:
            entry["profiles"] = ()
        identifier = transfer_id(RUNNER_MODEL_ID, entries)
        with tempfile.TemporaryDirectory() as root:
            models = Path(root) / "models"
            models.mkdir()
            IntentJournal(str(models)).request_pinned(RUNNER_MODEL_ID, entries)
            states = TransferStateJournal(str(models))
            record = states.begin(
                {"transfer_id": identifier, "model_id": RUNNER_MODEL_ID},
                entries,
                attempt_id=new_attempt_id(),
                session_id="engine-1",
                state=ACTIVE,
            )
            states.finish(record, PAUSED_STATE, phase="interrupted", message="engine went away")
            swept = Sweeper(models, Path(root) / "session-a", "nonce-a")
            swept.sweep()
            self.assertEqual(swept.commands[0]["payload"]["profiles"], list(PROFILE_NAMES))


class Idempotency(unittest.TestCase):
    def test_repeated_recovery_requests_carry_one_transaction(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            models = Path(root) / "models"
            models.mkdir()
            identifier = write_interrupted_runner_install(models)
            commands = []
            for engine in range(3):
                swept = Sweeper(models, Path(root) / f"session-{engine}", f"nonce-{engine}")
                swept.sweep()
                commands.extend(swept.commands)
            self.assertEqual(len(commands), 3)
            self.assertEqual({command["transfer_id"] for command in commands}, {identifier})
            self.assertEqual(
                {tuple(command["payload"]["profiles"]) for command in commands},
                {PROFILE_NAMES},
            )
            intents = IntentJournal(str(models)).iter()
            self.assertEqual(
                len([intent for intent in intents if intent.get("model_id") == RUNNER_MODEL_ID]),
                1,
            )
            states = TransferStateJournal(str(models))
            self.assertEqual(len(states.load(identifier)["files"]), len(pinned()))
            self.assertGreaterEqual(states.load(identifier)["completed_bytes"], 3_000)

    def test_the_recovered_record_keeps_the_backoff_a_previous_attempt_opened(self) -> None:
        # Provisioning re-opens a transfer through `begin`; that pass must not
        # hand a repeatedly-stalling transfer a fresh attempt budget.
        with tempfile.TemporaryDirectory() as root:
            models = Path(root) / "models"
            models.mkdir()
            identifier = write_interrupted_runner_install(models)
            swept = Sweeper(models, Path(root) / "session-a", "nonce-a")
            for _sweep in range(4):
                swept.sweep()
            states = TransferStateJournal(str(models))
            stalled = states.load(identifier)
            self.assertEqual(stalled["retry"]["resume_stalls"], RESUME_STALL_ATTEMPTS)
            reopened = states.begin(
                {"transfer_id": identifier, "model_id": RUNNER_MODEL_ID},
                pinned(),
                attempt_id=new_attempt_id(),
                session_id="engine-2",
                state=ACTIVE,
            )
            self.assertEqual(reopened["retry"]["resume_stalls"], RESUME_STALL_ATTEMPTS)
            self.assertEqual(reopened["retry"]["resume_progress"], stalled["retry"]["resume_progress"])
            self.assertEqual(reopened["retry"]["next_attempt_at"], stalled["retry"]["next_attempt_at"])
            self.assertEqual(reopened["completed_bytes"], stalled["completed_bytes"])


class BoundedRecovery(unittest.TestCase):
    def test_a_resume_that_changes_nothing_is_attempted_a_bounded_number_of_times(self) -> None:
        # One engine, one unchanged transfer, eight sweeps: the sweep gets its
        # attempt budget, then the transfer opens its own wait and every later
        # sweep honours it. The live log showed a new attempt every 30 seconds
        # with the same "Unknown model" answer; that queue cannot return.
        with tempfile.TemporaryDirectory() as root:
            models = Path(root) / "models"
            models.mkdir()
            identifier = write_interrupted_runner_install(models)
            swept = Sweeper(models, Path(root) / "session-a", "nonce-a")
            for _sweep in range(8):
                swept.sweep()
            self.assertEqual(len(swept.commands), RESUME_STALL_ATTEMPTS)
            record = TransferStateJournal(str(models)).load(identifier)
            self.assertEqual(record["state"], RETRYING)
            self.assertEqual(record["error_code"], "resume_stalled")
            self.assertIn("Press Retry", record["message"], "the wait names what the reader can press")
            self.assertGreater(record["retry"]["next_attempt_at"], time.time())
            self.assertEqual(record["retry"]["resume_stalls"], RESUME_STALL_ATTEMPTS)
            self.assertEqual(record["completed_bytes"], 3_000, "the wait costs the transfer no bytes")

    def test_the_wait_survives_a_restart_and_grows_when_it_is_answered(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            models = Path(root) / "models"
            models.mkdir()
            identifier = write_interrupted_runner_install(models)
            states = TransferStateJournal(str(models))
            first = Sweeper(models, Path(root) / "session-a", "nonce-a")
            for _sweep in range(4):
                first.sweep()
            stalled = states.load(identifier)
            first_window = float(stalled["retry"]["next_attempt_at"]) - time.time()
            self.assertGreater(first_window, 0)
            # A restart is a fresh engine reading the same durable journal.
            second = Sweeper(models, Path(root) / "session-b", "nonce-b")
            self.assertEqual(second.sweep(), 0, "the restarted engine honours the open wait")
            self.assertEqual(states.load(identifier)["retry"]["resume_stalls"], RESUME_STALL_ATTEMPTS)
            # Mark the window as elapsed, sweep again: the answer must be a wider
            # wait, so a transfer that never moves cannot pace itself forever.
            elapsed = states.load(identifier)
            states.update(elapsed, retry={**elapsed["retry"], "next_attempt_at": time.time() - 1})
            third = Sweeper(models, Path(root) / "session-c", "nonce-c")
            self.assertEqual(third.sweep(), 0, "a stall past its budget waits again, it does not retry")
            grown = states.load(identifier)
            second_window = float(grown["retry"]["next_attempt_at"]) - time.time()
            self.assertGreater(second_window, first_window, "the wait grows instead of repeating")
            self.assertEqual(grown["retry"]["resume_stalls"], RESUME_STALL_ATTEMPTS + 1)
            self.assertEqual(grown["completed_bytes"], 3_000, "bytes stay put through the waits")

    def test_progress_clears_the_stall_budget(self) -> None:
        # Bytes moving is progress: the same transfer gets a full budget again,
        # and a stalled flag cannot survive a resumed transfer.
        with tempfile.TemporaryDirectory() as root:
            models = Path(root) / "models"
            models.mkdir()
            identifier = write_interrupted_runner_install(models)
            states = TransferStateJournal(str(models))
            swept = Sweeper(models, Path(root) / "session-a", "nonce-a")
            for _sweep in range(4):
                swept.sweep()
            stalled = states.load(identifier)
            self.assertEqual(stalled["retry"]["resume_stalls"], RESUME_STALL_ATTEMPTS)
            entry = stalled["manifest"][0]
            states.checkpoint(stalled, entry["local_path"], int(entry["size"]))
            moved = states.load(identifier)
            self.assertGreater(moved["completed_bytes"], stalled["completed_bytes"], "bytes moved")
            # Close the wait, then sweep: the transfer resumes with a real
            # request and the budget restarts, because the journal moved.
            states.update(moved, retry={**moved["retry"], "next_attempt_at": time.time() - 1})
            resumed = Sweeper(models, Path(root) / "session-b", "nonce-b")
            self.assertEqual(resumed.sweep(), 1)
            self.assertEqual(resumed.commands[0]["action"], "runtime_install")
            after = states.load(identifier)
            self.assertEqual(after["retry"]["resume_stalls"], 0, "bytes moved: the budget restarts")
            self.assertEqual(len(after["files"]), len(pinned()), "no artifact store was dropped")


if __name__ == "__main__":
    unittest.main()
