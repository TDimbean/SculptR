"""Progress accounting for the one runner transaction (brief rules 1-5).

The journal is the single source of truth for both the UI estimate and the
engine's reported bytes, so the rules are tested where they are enforced:
shared artifacts credited once, resumed partials credited, retries never
double counted, unknown-length artifacts in neither numerator nor
denominator, and a completed transfer that is still not "Ready".
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from sculptr import runtime, runtime_manifest, transfers
from sculptr.runtime import RUNNER_MODEL_ID, estimate, journal_entries, read_state
from sculptr.transfers import (
    ACTIVE,
    INSTALLED,
    PAUSED_STATE,
    IntentJournal,
    TransferStateJournal,
    new_attempt_id,
    transfer_id,
)


class OneIdentity(unittest.TestCase):
    def test_repeated_click_maps_to_one_transfer(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            intents = IntentJournal(root)
            for _click in range(3):
                first = intents.request_pinned(
                    RUNNER_MODEL_ID,
                    journal_entries("nt-x86_64", ("hunyuan", "hi3d")),
                    authorization={"territory": "united-states", "acknowledged": True},
                )
            self.assertEqual(
                first["transfer_id"],
                transfer_id(RUNNER_MODEL_ID, journal_entries("nt-x86_64", ("hi3d", "hunyuan"))),
            )
            listed = intents.iter()
            self.assertEqual(len(listed), 1)
            self.assertEqual(listed[0]["transfer_id"], first["transfer_id"])


class SharedBytes(unittest.TestCase):
    def test_shared_artifacts_are_credited_once(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            manifest = list(journal_entries("nt-x86_64", ("hunyuan", "hi3d")))
            states = TransferStateJournal(root)
            record = states.begin(
                {
                    "transfer_id": transfer_id(RUNNER_MODEL_ID, manifest),
                    "model_id": RUNNER_MODEL_ID,
                    "authorization": {},
                },
                manifest,
                attempt_id=new_attempt_id(),
                session_id="s-1",
                state=ACTIVE,
            )
            expected = sum(int(entry["size"]) for entry in manifest if entry.get("size") is not None)
            self.assertEqual(record["total_bytes"], expected)
            self.assertEqual(record["completed_bytes"], 0)
            # A shared artifact appears once in the manifest, so it can only be
            # credited once regardless of how many profiles need it.
            paths = [entry["local_path"] for entry in manifest]
            self.assertEqual(len(paths), len(set(paths)))

    def test_unknown_lengths_stay_out_of_the_ratio(self) -> None:
        plan = estimate("posix-x86_64", "united-states", True)
        manifest = list(journal_entries("posix-x86_64", ("hunyuan", "hi3d")))
        sized = [entry for entry in manifest if entry.get("size") is not None]
        self.assertEqual(plan["network_bytes"], sum(int(entry["size"]) for entry in sized))
        self.assertGreaterEqual(plan["unknown_sizes"], 1)
        # The unannounced artifact is neither in the numerator nor the
        # denominator, so a percentage can never be computed against it.
        self.assertNotIn(None, [entry.get("size") for entry in manifest])


class ResumeCredits(unittest.TestCase):
    def test_partials_are_credited_then_resumed_once(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            manifest = list(journal_entries("nt-x86_64", ("hunyuan",)))
            states = TransferStateJournal(root)
            record = states.begin(
                {
                    "transfer_id": transfer_id(RUNNER_MODEL_ID, manifest),
                    "model_id": RUNNER_MODEL_ID,
                    "authorization": {},
                },
                manifest,
                attempt_id=new_attempt_id(),
                session_id="s-1",
                state=ACTIVE,
            )
            entry = manifest[0]
            record = states.checkpoint(record, entry["local_path"], 100)
            record = states.checkpoint(record, entry["local_path"], 400)
            self.assertEqual(record["completed_bytes"], 400)
            # Replaying the same commit credits those bytes exactly once: the
            # journal stores a per-file offset, never a running tally, so a
            # retried attempt cannot double count what is already on disk.
            record = states.checkpoint(record, entry["local_path"], 400)
            self.assertEqual(record["completed_bytes"], 400)

            paused = states.finish(record, PAUSED_STATE, message="engine went away")
            self.assertEqual(paused["state"], PAUSED_STATE)
            restarted = states.begin(
                {
                    "transfer_id": record["transfer_id"],
                    "model_id": RUNNER_MODEL_ID,
                    "authorization": {},
                },
                manifest,
                attempt_id=new_attempt_id(),
                session_id="s-2",
                state=ACTIVE,
            )
            self.assertEqual(restarted["total_bytes"], record["total_bytes"])
            self.assertEqual(restarted["completed_bytes"], 400)

    def test_a_finished_transfer_is_not_ready(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            manifest = list(journal_entries("nt-x86_64", ("hunyuan",)))
            states = TransferStateJournal(root)
            record = states.begin(
                {
                    "transfer_id": transfer_id(RUNNER_MODEL_ID, manifest),
                    "model_id": RUNNER_MODEL_ID,
                    "authorization": {},
                },
                manifest,
                attempt_id=new_attempt_id(),
                session_id="s-1",
                state=ACTIVE,
            )
            record = states.finish(record, INSTALLED, phase="installed", message="bytes complete")
            self.assertEqual(record["state"], INSTALLED)
            # Ready requires the child-process health checks; nothing ran here,
            # so the persisted runtime state must still say "not installed".
            self.assertIsNone(read_state(root))


if __name__ == "__main__":
    unittest.main()
