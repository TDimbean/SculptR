"""A failed runner job states the fact the engine hit, in one readable row.

The two messages pinned here are the live ones read off the machine's own job
archives: a hub retry that ended on `WinError 5 Access is denied` while renaming
a state journal, and the transfer-resume loop that answers
`Unknown model: runner`. A row has to carry the errno and the artifact, not the
paths (Blender elides the middle of a label, which is where the errno used to
hide), and never a policy-era phrase standing in for either fact.
"""

from __future__ import annotations

import unittest

from sculptr.ui_helpers import FAILURE_MESSAGES, failure_cause, failure_stage

# Row width every drawn row is pinned to; Blender elides anything longer.
MAX_LABEL_CHARS = 70

WIN_ERROR_DETAIL = (
    "Download failed for hunyuan3d-dit-v2-1/model.fp16.ckpt after 6 attempts: "
    "[WinError 5] Access is denied: "
    "'C:\\Users\\r00st\\AppData\\Roaming\\Blender Foundation\\Blender\\5.2\\datafiles"
    "\\sculptr\\models\\.sculptr\\session\\fef18c5b3a5ab053e8fb8da805b59006\\states"
    "\\.63bb0458bb754ae6a13296e46252b700.json.y8ah8op6' -> "
    "'C:\\Users\\r00st\\AppData\\Roaming\\Blender Foundation\\Blender\\5.2\\datafiles"
    "\\sculptr\\models\\.sculptr\\session\\fef18c5b3a5ab053e8fb8da805b59006\\states"
    "\\63bb0458bb754ae6a13296e46252b700.json'"
)
RESUME_LOOP_DETAIL = "Unknown model: runner"


class Causes(unittest.TestCase):
    def test_the_underlying_error_names_the_errno(self) -> None:
        self.assertEqual(failure_cause(WIN_ERROR_DETAIL), "WinError 5: Access is denied")

    def test_no_path_reaches_the_row(self) -> None:
        cause = failure_cause(WIN_ERROR_DETAIL)
        self.assertNotIn(".json", cause)
        self.assertNotIn("\\", cause)
        self.assertNotIn("session", cause)

    def test_a_refusal_that_names_its_own_problem_stays_whole(self) -> None:
        # Splitting "Unknown model: runner" would keep the object and drop the
        # fault, which is the opposite of what a reader needs.
        self.assertEqual(failure_cause(RESUME_LOOP_DETAIL), RESUME_LOOP_DETAIL)

    def test_a_generic_exception_keeps_its_name(self) -> None:
        self.assertEqual(
            failure_cause("TransferPaused: no progress in 120s for a/b.ckpt"),
            "TransferPaused: no progress in 120s for a/b.ckpt",
        )

    def test_an_empty_record_yields_an_empty_cause(self) -> None:
        self.assertEqual(failure_cause(None), "")
        self.assertEqual(failure_cause(""), "")

    def test_a_long_detail_without_an_errno_keeps_its_tail(self) -> None:
        # A retry-wrapped message longer than one row keeps the tail, which is
        # where the fault is; the head is the artifact the stage row already says.
        self.assertEqual(
            failure_cause(
                "Giving up after a long preamble about download slots and shared "
                "environments: retry the transfer"
            ),
            "retry the transfer",
        )


class Stages(unittest.TestCase):
    def test_the_stage_names_the_verb_and_the_artifact(self) -> None:
        self.assertEqual(failure_stage(WIN_ERROR_DETAIL), "Stage: Download of model.fp16.ckpt")

    def test_a_stage_never_carries_a_directory(self) -> None:
        stage = failure_stage("Checkpoint verify failed for root/deep/nested/a/b/c.ckpt")
        self.assertEqual(stage, "Stage: Checkpoint verify of c.ckpt")

    def test_the_phase_words_the_stage_when_the_message_cannot(self) -> None:
        self.assertEqual(failure_stage(RESUME_LOOP_DETAIL, "runtime_setup"), "Stage: runtime setup")

    def test_a_phase_that_adds_nothing_is_dropped(self) -> None:
        # "error" is the generic bucket; drawing it would say more failure.
        self.assertEqual(failure_stage(RESUME_LOOP_DETAIL, "error"), "")
        self.assertEqual(failure_stage("", ""), "")


class RowsFitOneRow(unittest.TestCase):
    def test_every_live_failure_row_fits_one_row(self) -> None:
        rows = (
            failure_cause(WIN_ERROR_DETAIL),
            failure_stage(WIN_ERROR_DETAIL),
            failure_cause(RESUME_LOOP_DETAIL),
            FAILURE_MESSAGES["engine_error"],
        )
        for row in rows:
            self.assertTrue(row)
            self.assertLessEqual(
                len(row),
                MAX_LABEL_CHARS,
                msg=f"a row longer than {MAX_LABEL_CHARS} chars gets elided by Blender",
            )

    def test_the_generic_map_says_technically_and_shortly(self) -> None:
        self.assertEqual(
            FAILURE_MESSAGES["engine_error"],
            "Engine internal error; its log names the stage. Bytes kept.",
        )

    def test_no_failure_row_bargains_with_the_user(self) -> None:
        # No row may put a demand on the reader or promise a policy: the words the
        # removed gate drew are pinned out of the map and out of the read helpers.
        # "accept" alone is not forbidden -- the server refusing a malformed
        # request is ordinary transport wording, not a bargaining row.
        for phrase in ("accept the", "acceptance", "you must", "before you", "until you", "territor", "blocked until", "acknowledg"):
            for detail in (WIN_ERROR_DETAIL, RESUME_LOOP_DETAIL):
                for row in (failure_cause(detail), failure_stage(detail)):
                    self.assertNotIn(phrase, row.lower())
            for row in FAILURE_MESSAGES.values():
                self.assertNotIn(phrase, row.lower())

    def test_no_generic_entry_is_bare(self) -> None:
        # Plain language stays: no entry names an internal reason only. Every entry
        # is a sentence with a subject and a full stop, so a record with no detail
        # still reads as something a user can act on.
        for name, row in FAILURE_MESSAGES.items():
            self.assertGreater(len(row), 20, msg=f"{name} is too terse to act on")
            self.assertTrue(row[0].isupper(), msg=f"{name} is not plain language")
            self.assertEqual(row[-1], ".", msg=f"{name} is not a sentence")


if __name__ == "__main__":
    unittest.main()
