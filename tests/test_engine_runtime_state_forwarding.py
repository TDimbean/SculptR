"""Coverage for the one path that carried a worker's state into the job record.

On the live store this path raised: ``_forward_runtime_state`` passed a
``percent`` that ``JobStateWriter.update`` has no parameter for, so a worker
failure recorded as ``engine_error`` and the worker's own message -- the
failure the milestone exists to report -- never reached any record. Nothing in
the suite had ever built a ``JobStateWriter``, which is why that defect was
live-only. Percent here is whatever the byte counts imply, never a forwarded
guess: an inference pass moves no bytes and keeps its progress in phase and
message.

The second live-only defect is the sealing rule (store of 2026-11-29): a job
whose action runs SEVERAL stages in one record -- background, then geometry --
received the background worker's own ``completed`` halfway through, and the
writer read any ``completed`` as the job's end, so the geometry stage's writes
and the write that names the generated file were dropped. The archived record
then said ``completed`` beside a preprocess message with no result, and the
import side, which reads the result from that record, had nothing to import.
A stage's ``completed`` now maps onto the job's progress status; only the write
whose stage is the finalize stage ends the record.
"""

import json
import tempfile
import unittest
from pathlib import Path

from sculptr.engine.daemon import JobStateWriter, StateJournal
from sculptr.diagnostics import DiagnosticsLog


class ForwardCase(unittest.TestCase):
    def _writer(self) -> tuple[JobStateWriter, StateJournal]:
        root = Path(tempfile.mkdtemp())
        journal = StateJournal(root / "states", root / "archive", DiagnosticsLog(root / "engine.log"))
        writer = JobStateWriter(
            {"job_id": "fwd-case", "action": "generate"},
            journal,
            lambda: None,
        )
        return writer, journal

    def test_worker_failure_keeps_its_own_message(self) -> None:
        # The exact shape the live store produced on 2026-11-22.
        writer, _ = self._writer()
        record = writer.update(
            "failed",
            "backend",
            "Backend failed: No module named 'timm'",
            error_code="backend_failed",
        )
        self.assertEqual(record["status"], "failed")
        self.assertEqual(record["error_code"], "backend_failed")
        self.assertIn("timm", record["message"])

    def test_inference_pass_fabricates_no_percentage(self) -> None:
        # An inference pass has no transfer total, so a mid-progress percentage
        # would be invented; the record keeps zero bytes and zero percent while
        # it runs, and reads 100 only because the STATUS says the job is done
        # (protocol.py:106-107), never because a byte ratio was guessed.
        writer, _ = self._writer()
        running = writer.update("running", "loading", "hy3dshape.pipelines loading")
        self.assertEqual(
            [running["completed_bytes"], running["total_bytes"], running["percent"]], [0, 0, 0]
        )
        done = writer.update("completed", "complete", "Completed", output="models/x.glb")
        self.assertEqual([done["completed_bytes"], done["total_bytes"], done["percent"]], [0, 0, 100])
        self.assertEqual(done["output"], "models/x.glb")

    def test_a_stages_completion_closes_nothing_but_the_job_may_still_run(self) -> None:
        # The live store's shape from 2026-11-29: the background worker wrote its
        # own `completed` for the stage it had finished, and the writer sealed the
        # record on that word -- so the geometry stage's writes, including the one
        # that names the generated file, were dropped and the archived job read
        # `completed` while still holding a preprocess message and no result. A
        # stage's completion advances the job's status; only the write whose stage
        # is the finalize stage closes the record.
        writer, _ = self._writer()
        prepared = writer.update(
            "completed",
            "preprocess",
            "Backgrounds prepared: 1 removed, 0 preserved",
            counters={"images_total": 1, "images_completed": 1},
        )
        self.assertEqual(prepared["status"], "running")
        self.assertEqual(prepared["phase"], "preprocess")
        self.assertEqual([prepared["images_total"], prepared["images_completed"]], [1, 1])
        shape = writer.update("completed", "shape", "Mesh generated")
        self.assertEqual(shape["status"], "running")
        self.assertEqual(shape["images_completed"], 1, msg="a later stage silenced the counter it did not touch")
        final = writer.update("completed", "complete", "Completed", output="models/mesh.glb")
        self.assertEqual([final["status"], final["output"]], ["completed", "models/mesh.glb"])

    def test_a_cancellation_mid_job_still_closes_the_record(self) -> None:
        # A stage's `completed` is one word; a stage that reports a cancelled or
        # failed job is the job's own terminal state and must seal the record, or
        # a cancelled generation would keep writing stages after the user let go.
        writer, journal = self._writer()
        writer.update("cancelled", "preprocess", "Cancelled by user")
        again = writer.update("completed", "shape", "Mesh generated")
        self.assertNotEqual(again["status"], "completed", msg="a stage of a cancelled job read as a completed job")
        persisted = json.loads((journal.states_directory / "fwd-case.json").read_text(encoding="utf-8"))
        self.assertEqual(persisted["status"], "cancelled", msg="a later stage overwrote a cancelled job")

    def test_terminal_write_is_persisted(self) -> None:
        # A terminal state must be on disk, not only returned: the client reads
        # it back after the engine stops.
        writer, journal = self._writer()
        writer.update("failed", "backend", "Backend failed", error_code="backend_failed")
        persisted = (journal.states_directory / "fwd-case.json").is_file()
        self.assertTrue(persisted, "terminal state must reach the session's state file")


if __name__ == "__main__":
    unittest.main()
