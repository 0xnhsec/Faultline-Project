import time
import unittest

from faultline_lab import hostguard
from faultline_lab.manifests import get_challenge
from faultline_lab.session import cleanup, doctor, monitor
from tests.helpers import LabTestCase


class TestSession(LabTestCase):
    def test_cleanup_idempotent_and_records_history(self):
        ch, sess = self.start("NET-002")
        self.assertIsNotNone(self.store.load())  # persisted before fault (§13.3)
        info1 = cleanup(ch, self.lab, self.runner, self.paths, self.store, sess, result="stopped")
        self.assertIsNone(self.store.load())
        self.assertEqual(self.runner.netns, {})  # namespaces gone
        # second cleanup must be a safe no-op
        info2 = cleanup(ch, self.lab, self.runner, self.paths, self.store, sess, result="stopped")
        rows = self.store.history()
        self.assertEqual(len(rows), 1)  # history not duplicated
        self.assertEqual(rows[0]["result"], "stopped")
        self.assertEqual(info2["host_changed"], [])

    def test_new_attempt_starts_clean(self):
        ch, sess = self.start("NET-002")
        cleanup(ch, self.lab, self.runner, self.paths, self.store, sess, result="timeout")
        ch2, sess2 = self.start("NET-002")
        # fault re-injected on the fresh baseline
        from faultline_lab.validators import validate
        self.assertFalse(validate(ch2, self.lab, None).solved)
        cleanup(ch2, self.lab, self.runner, self.paths, self.store, sess2, result="stopped")

    def test_second_active_session_rejected(self):
        ch, sess = self.start("NET-001")
        with self.assertRaises(Exception):
            self.start("NET-001")
        cleanup(ch, self.lab, self.runner, self.paths, self.store, sess, result="stopped")

    def test_monitor_solves_when_player_fixes(self):
        ch, sess = self.start("NET-002")
        ticks = {"n": 0}

        def on_tick(s, verdict, now):
            ticks["n"] += 1
            if ticks["n"] == 2:
                self.runner.priv("link_set", "fl-victim", "eth0", "up")

        m = monitor(ch, self.lab, sess, self.store, None, poll_interval=0,
                    sleep=lambda *_: None, on_tick=on_tick, max_polls=10)
        self.assertTrue(m.verdict.solved)
        cleanup(ch, self.lab, self.runner, self.paths, self.store, sess, result="solved")

    def test_doctor_detects_stale_session(self):
        ch, sess = self.start("NET-001")
        sess.controller_pid = 999999  # dead pid
        self.store.save(sess)
        problems = doctor(self.paths, self.runner)
        self.assertTrue(any("stale" in p for p in problems), problems)
        cleanup(ch, self.lab, self.runner, self.paths, self.store, sess, result="stopped")


class TestHostguard(unittest.TestCase):
    def test_diff_detects_change(self):
        before = {"link": "a", "addr": "b", "route": "c"}
        after = {"link": "a", "addr": "b2", "route": "c"}
        changed = hostguard.diff(before, after)
        self.assertTrue(any("b2" in c for c in changed))

    def test_diff_empty_when_unchanged(self):
        snap = {"link": "a", "addr": "b", "route": "c"}
        self.assertEqual(hostguard.diff(snap, dict(snap)), [])


if __name__ == "__main__":
    unittest.main()
