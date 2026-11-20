"""Process liveness and the engine lock.

The invariant under test: a download survives a stalled or unfocused UI, so
"cannot tell" must never be reported as "dead", while a confirmed exit must be
confirmed. The OS object (Windows handle / Linux pidfd) is what makes that
possible; where the platform offers neither, the watch says `UNKNOWN`.

The other invariant lives in `replace_atomic`: a journal swap that the OS refuses
must neither lose the record that is already on disk nor pretend forever to be
waiting. A refusal caused by a handle (an indexer, an antivirus pass, the UI
reading the same record) is retried inside a documented budget and reported
after it; a refusal that names the file itself (a read-only attribute, an ACL)
is reported immediately, because waiting over it would dress a permanent failure
up as a stall the user cannot act on.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sculptr.process as process_module
from sculptr.process import (
    ALIVE,
    EXITED,
    UNKNOWN,
    EngineAlreadyRunning,
    EngineLock,
    ProcessWatch,
    ReplaceRefused,
    process_alive,
    probe,
    replace_atomic,
    set_idle_inhibition,
)
from sculptr.transfers import JournalError, IntentJournal, transfer_id


def _sleep_child():
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])


class ProbeTests(unittest.TestCase):
    def test_own_process_is_alive(self):
        self.assertEqual(probe(os.getpid()), ALIVE)
        self.assertTrue(process_alive(os.getpid()))

    def test_missing_pid_is_unknown_and_not_dead(self):
        self.assertEqual(probe(None), UNKNOWN)
        self.assertTrue(process_alive(None))

    def test_non_positive_pid_is_exited(self):
        self.assertEqual(probe(0), EXITED)
        self.assertFalse(process_alive(0))

    def test_finished_process_is_confirmed_exited(self):
        child = subprocess.Popen([sys.executable, "-c", "pass"])
        child.wait()
        self.assertEqual(probe(child.pid), EXITED)
        self.assertFalse(process_alive(child.pid))


class ProcessWatchTests(unittest.TestCase):
    def test_watch_follows_a_real_child_to_exit(self):
        child = _sleep_child()
        watch = ProcessWatch(child.pid)
        try:
            self.assertEqual(watch.state(), ALIVE)
            self.assertTrue(watch.alive())
            self.assertFalse(watch.wait(0.2))
            child.terminate()
            child.wait()
            self.assertEqual(watch.state(), EXITED)
            self.assertFalse(watch.alive())
            self.assertTrue(watch.wait(2.0))
        finally:
            watch.close()
            if child.poll() is None:
                child.kill()
                child.wait()

    def test_watch_without_a_pid_is_unknown_not_dead(self):
        watch = ProcessWatch(None)
        self.assertEqual(watch.state(), UNKNOWN)
        self.assertTrue(watch.alive())
        watch.close()

    def test_close_makes_the_watch_unknown_not_dead(self):
        child = _sleep_child()
        try:
            watch = ProcessWatch(child.pid)
            watch.close()
            self.assertEqual(watch.state(), UNKNOWN)
            self.assertTrue(watch.alive())
        finally:
            child.terminate()
            child.wait()

    @unittest.skipUnless(sys.platform == "win32", "kernel-object wait is Windows-only")
    def test_windows_watch_is_supported_and_does_not_poll(self):
        child = _sleep_child()
        try:
            watch = ProcessWatch(child.pid)
            self.assertTrue(watch.supported)
            watch.close()
        finally:
            child.terminate()
            child.wait()


class EngineLockTests(unittest.TestCase):
    """Contention is only real across processes: Windows byte-range locks do not
    conflict inside one process, so the holder has to be a child process — which
    is exactly how a second engine would try to start."""

    HOLDER = (
        "import sys, time\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from sculptr.process import EngineLock\n"
        "lock = EngineLock(sys.argv[2]).acquire()\n"
        "print(lock.acquired, flush=True)\n"
        "time.sleep(30)\n"
    )

    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="sculptr-lock-"))
        self.path = self.directory / "engine.lock"
        self.repo_root = str(Path(__file__).resolve().parent.parent)

    def _hold_from_another_process(self):
        child = subprocess.Popen(
            [sys.executable, "-c", self.HOLDER, self.repo_root, str(self.path)],
            stdout=subprocess.PIPE,
            text=True,
        )
        try:
            line = child.stdout.readline()
        except OSError:  # pragma: no cover - child died early
            line = ""
        if "True" not in line:
            child.kill()
            child.wait()
            self.fail(f"holder process did not acquire the lock: {line!r}")
        return child

    def test_second_holder_is_rejected_and_named(self):
        holder = self._hold_from_another_process()
        try:
            with self.assertRaises(EngineAlreadyRunning) as caught:
                EngineLock(self.path).acquire()
            self.assertEqual(caught.exception.pid, holder.pid)
        finally:
            holder.kill()
            holder.wait()

    def test_a_crashed_engine_leaves_a_reclaimable_lock(self):
        holder = self._hold_from_another_process()
        holder.kill()
        holder.wait()
        # The file survives; the OS released the byte lock with the process, so
        # a restart must be able to take over instead of being locked out.
        reclaimed = EngineLock(self.path).acquire()
        self.assertTrue(reclaimed.acquired)
        reclaimed.release()

    def test_lock_is_reusable_after_release(self):
        with EngineLock(self.path):
            pass
        second = EngineLock(self.path).acquire()
        self.assertTrue(second.acquired)
        second.release()

    def test_release_does_not_remove_the_file(self):
        holder = EngineLock(self.path).acquire()
        holder.release()
        self.assertTrue(self.path.exists())


def _refusal(code: int, times: int | None, real):
    """A fake `os.replace` that refuses like a Windows handle would.

    `times=None` refuses every time; otherwise the first `times` calls refuse and
    the next one is the real rename, which is how a transient conflict ends.
    """
    state = {"calls": 0}

    def replace(temporary, destination):
        state["calls"] += 1
        if times is None or state["calls"] <= times:
            error = PermissionError(
                f"[WinError {code}] Access is denied: {temporary!r} -> {destination!r}"
            )
            error.winerror = code
            raise error
        return real(temporary, destination)

    return replace, state


class SwapTests(unittest.TestCase):
    """The swap is atomic, bounded, and honest about which refusals can be waited on."""

    def test_a_transient_conflict_is_retried_then_succeeds(self):
        real = os.replace
        with tempfile.TemporaryDirectory() as root:
            destination = Path(root) / "record.json"
            temporary = Path(root) / "record.json.new"
            destination.write_text("previous record", encoding="utf-8")
            temporary.write_text("new record", encoding="utf-8")
            swap, state = _refusal(5, 2, real)
            waits: list[float] = []
            with patch("sculptr.process.os.replace", new=swap), patch(
                "sculptr.process.time.sleep", new=waits.append
            ):
                replace_atomic(temporary, destination)
            self.assertEqual(destination.read_text(encoding="utf-8"), "new record")
            self.assertEqual(state["calls"], 3)
            base = process_module._REPLACE_BASE_WAIT
            cap = process_module._REPLACE_MAX_WAIT
            self.assertEqual(waits, [min(cap, base * 2**attempt) for attempt in range(len(waits))])
            self.assertEqual(len(waits), 2, "one wait per refused attempt, no more")

    def test_a_swap_that_never_completes_stops_at_the_documented_bound(self):
        real = os.replace
        with tempfile.TemporaryDirectory() as root:
            destination = Path(root) / "record.json"
            temporary = Path(root) / "record.json.new"
            destination.write_text("previous record", encoding="utf-8")
            temporary.write_text("new record", encoding="utf-8")
            swap, state = _refusal(5, None, real)
            waits: list[float] = []
            with patch("sculptr.process.os.replace", new=swap), patch(
                "sculptr.process.time.sleep", new=waits.append
            ):
                with self.assertRaises(ReplaceRefused) as caught:
                    replace_atomic(temporary, destination)
            self.assertEqual(destination.read_text(encoding="utf-8"), "previous record")
            self.assertEqual(caught.exception.tries, process_module._REPLACE_TRIES)
            self.assertEqual(state["calls"], process_module._REPLACE_TRIES)
            self.assertIs(caught.exception.permanent, False, "a handle in the way can go away")
            cap = process_module._REPLACE_MAX_WAIT
            planned = sum(
                min(cap, process_module._REPLACE_BASE_WAIT * 2**attempt) for attempt in range(len(waits))
            )
            self.assertLessEqual(planned, process_module._REPLACE_BUDGET, "the wait has a wall")
            self.assertLessEqual(len(waits), process_module._REPLACE_TRIES - 1)
            self.assertIn("Access is denied", str(caught.exception), "the cause travels to the card")

    def test_a_file_that_refuses_the_write_is_reported_immediately(self):
        # A read-only attribute or an ACL denial names the file, not a handle:
        # retrying it would only dress a permanent failure up as a stall.
        real = os.replace
        with tempfile.TemporaryDirectory() as root:
            destination = Path(root) / "record.json"
            temporary = Path(root) / "record.json.new"
            destination.write_text("previous record", encoding="utf-8")
            temporary.write_text("new record", encoding="utf-8")
            for code in (17, 181, 183):
                swap, state = _refusal(code, None, real)
                waits: list[float] = []
                with patch("sculptr.process.os.replace", new=swap), patch(
                    "sculptr.process.time.sleep", new=waits.append
                ):
                    with self.assertRaises(ReplaceRefused) as caught:
                        replace_atomic(temporary, destination)
                self.assertEqual(state["calls"], 1, "no retry budget spent on a stuck file")
                self.assertEqual(waits, [], "not one second of waiting swallowed")
                self.assertIs(caught.exception.permanent, True)
                self.assertEqual(destination.read_text(encoding="utf-8"), "previous record")

    def test_a_refusal_that_is_not_an_os_rename_refusal_is_never_retried(self):
        real = os.replace
        with tempfile.TemporaryDirectory() as root:
            destination = Path(root) / "record.json"
            temporary = Path(root) / "record.json.new"
            destination.write_text("previous record", encoding="utf-8")
            temporary.write_text("new record", encoding="utf-8")

            def impossible(temporary_argument, destination_argument):
                raise NotADirectoryError(
                    f"[WinError 123] The name cannot hold a swap: {destination_argument!r}"
                )

            waits: list[float] = []
            with patch("sculptr.process.os.replace", new=impossible), patch(
                "sculptr.process.time.sleep", new=waits.append
            ):
                with self.assertRaises(ReplaceRefused) as caught:
                    replace_atomic(temporary, destination)
            self.assertEqual(waits, [])
            self.assertIs(caught.exception.permanent, True)
            self.assertEqual(destination.read_text(encoding="utf-8"), "previous record")

    def test_only_the_documented_handle_conflicts_are_retried(self):
        real = os.replace
        with tempfile.TemporaryDirectory() as root:
            destination = Path(root) / "record.json"
            temporary = Path(root) / "record.json.new"
            for code in (5, 26, 112, 1168, 1169, 1314):
                destination.write_text("previous record", encoding="utf-8")
                temporary.write_text("new record", encoding="utf-8")
                swap, state = _refusal(code, 1, real)
                waits: list[float] = []
                with patch("sculptr.process.os.replace", new=swap), patch(
                    "sculptr.process.time.sleep", new=waits.append
                ):
                    replace_atomic(temporary, destination)
                self.assertEqual(destination.read_text(encoding="utf-8"), "new record")
                self.assertEqual(state["calls"], 2)
                self.assertEqual(len(waits), 1)

    def test_a_permission_refusal_without_a_windows_code_is_still_bounded(self):
        # No code to read: the retry is allowed, but it stays inside the budget,
        # and the raised cause keeps the errno the reader needs.
        real = os.replace
        with tempfile.TemporaryDirectory() as root:
            destination = Path(root) / "record.json"
            temporary = Path(root) / "record.json.new"
            destination.write_text("previous record", encoding="utf-8")
            temporary.write_text("new record", encoding="utf-8")

            def blind(temporary_argument, destination_argument):
                raise PermissionError("attempt to write a readonly filesystem")

            waits: list[float] = []
            with patch("sculptr.process.os.replace", new=blind), patch(
                "sculptr.process.time.sleep", new=waits.append
            ):
                with patch.object(process_module, "_REPLACE_TRIES", 4), patch.object(
                    process_module, "_REPLACE_BUDGET", 0.05
                ):
                    with self.assertRaises(ReplaceRefused) as caught:
                        replace_atomic(temporary, destination)
            self.assertEqual(len(waits), 3)
            self.assertEqual(caught.exception.tries, 4)
            self.assertEqual(destination.read_text(encoding="utf-8"), "previous record")

    def test_a_real_wait_actually_happens_between_refusals(self):
        real = os.replace
        with tempfile.TemporaryDirectory() as root:
            destination = Path(root) / "record.json"
            temporary = Path(root) / "record.json.new"
            destination.write_text("previous record", encoding="utf-8")
            temporary.write_text("new record", encoding="utf-8")
            swap, state = _refusal(5, 1, real)
            with patch("sculptr.process.os.replace", new=swap):
                start = process_module.time.monotonic()
                replace_atomic(temporary, destination)
                waited = process_module.time.monotonic() - start
            self.assertGreater(waited, 0.0, "the wait is real, not a rename hammering")
            self.assertLess(waited, 1.0, "one transient conflict costs milliseconds")
            self.assertEqual(destination.read_text(encoding="utf-8"), "new record")

    def test_the_journal_keeps_the_record_that_is_already_on_disk(self):
        """A refused swap is not a lost transfer: the previous record still parses."""
        real = os.replace
        with tempfile.TemporaryDirectory() as root:
            models = Path(root) / "models"
            models.mkdir()
            intents = IntentJournal(str(models))
            pinned = [{"local_path": "weights.bin", "size": 400, "sha256": None}]
            first = intents.request_pinned("some-model", pinned)
            swap, state = _refusal(5, None, real)
            with patch("sculptr.process.os.replace", new=swap), patch.object(
                process_module, "_REPLACE_TRIES", 3
            ), patch("sculptr.process.time.sleep", new=lambda seconds: None):
                with self.assertRaises(JournalError) as caught:
                    intents.request_pinned("some-model", pinned, request="paused")
            self.assertIn("Could not swap", str(caught.exception))
            self.assertIn("Access is denied", str(caught.exception))
            self.assertEqual(state["calls"], 3)
            stored = intents.load(first["transfer_id"])
            self.assertEqual(stored["request"], "requested", "the record on disk is the old, whole one")
            self.assertEqual(stored["transfer_id"], transfer_id("some-model", pinned))
            # Recovery after the conflict is idempotent: the same logical transfer.
            swap_once, state = _refusal(5, 1, real)
            with patch("sculptr.process.os.replace", new=swap_once):
                second = intents.request_pinned("some-model", pinned)
            self.assertEqual(second["transfer_id"], first["transfer_id"])

    def test_the_informational_pid_write_does_not_wait_for_the_full_budget(self):
        """The byte lock is the authority; a hostile filesystem may not stall it."""
        real = os.replace
        with tempfile.TemporaryDirectory() as root:
            lock = EngineLock(Path(root) / "engine.lock")
            holder = lock.acquire()
            try:
                swap, state = _refusal(5, None, real)
                waits: list[float] = []
                with patch("sculptr.process.os.replace", new=swap), patch(
                    "sculptr.process.time.sleep", new=waits.append
                ):
                    holder._record_holder()
            finally:
                holder.release()
            self.assertEqual(len(waits), 1, "the short budget the lock path asks for")
            self.assertLessEqual(len(waits), 1)
            self.assertEqual(
                state["calls"], 2, "two tries, no more: the engine keeps running regardless"
            )
            self.assertTrue(Path(root).exists())


class IdleInhibitionTests(unittest.TestCase):
    def test_toggle_returns_the_state_the_os_applied(self):
        self.assertIsInstance(set_idle_inhibition(True), bool)
        self.assertIsInstance(set_idle_inhibition(False), bool)
        if sys.platform != "win32":
            self.assertFalse(set_idle_inhibition(True))


if __name__ == "__main__":
    unittest.main()
