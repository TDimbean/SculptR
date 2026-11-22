"""Coverage for the one path that carried a worker's state into the job record.

On the live store this path raised: ``_forward_runtime_state`` passed a
``percent`` that ``JobStateWriter.update`` has no parameter for, so a worker
failure recorded as ``engine_error`` and the worker's own message -- the
failure the milestone exists to report -- never reached any record. Nothing in
the suite had ever built a ``JobStateWriter``, which is why that defect was
live-only. Percent here is whatever the byte counts imply, never a forwarded
guess: an inference pass moves no bytes and keeps its progress in phase and
message.
"""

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

    def test_terminal_write_is_persisted(self) -> None:
        # A terminal state must be on disk, not only returned: the client reads
        # it back after the engine stops.
        writer, journal = self._writer()
        writer.update("failed", "backend", "Backend failed", error_code="backend_failed")
        persisted = (journal.states_directory / "fwd-case.json").is_file()
        self.assertTrue(persisted, "terminal state must reach the session's state file")


if __name__ == "__main__":
    unittest.main()
