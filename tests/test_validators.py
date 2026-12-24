import unittest
from pathlib import Path

from faultline_lab.validators import validate
from tests.helpers import LabTestCase


class TestNET001(LabTestCase):
    def test_discovery_answer(self):
        ch, sess = self.start("NET-001")
        merged = Path(self.tmp) / "merged"
        merged.mkdir(parents=True, exist_ok=True)
        v = validate(ch, self.lab, merged)
        self.assertFalse(v.solved)  # no answer file yet
        (merged / "answer.txt").write_text("eth0 198.51.100.10 192.0.2.99\n")
        v = validate(ch, self.lab, merged)
        self.assertFalse(v.solved)  # wrong peer IP
        (merged / "answer.txt").write_text("eth0 198.51.100.10 198.51.100.20\n")
        v = validate(ch, self.lab, merged)
        self.assertTrue(v.solved, v.detail)
        self.stop(ch, sess)


class TestNET002(LabTestCase):
    def test_link_down_then_repaired(self):
        ch, sess = self.start("NET-002")
        # fault injected: link down -> unsolved even though ping data present
        v = validate(ch, self.lab, None)
        self.assertFalse(v.solved)
        # player repair
        res = self.runner.priv("link_set", "fl-victim", "eth0", "up")
        self.assertEqual(res.rc, 0)
        v = validate(ch, self.lab, None)
        self.assertTrue(v.solved, v.detail)
        self.stop(ch, sess, result="solved")


class TestNET003(LabTestCase):
    def test_addr_missing_then_configured(self):
        ch, sess = self.start("NET-003")
        v = validate(ch, self.lab, None)
        self.assertFalse(v.solved)
        # wrong subnet does not solve it
        self.runner.priv("addr_add", "fl-victim", "eth0", "10.0.0.5/24")
        v = validate(ch, self.lab, None)
        self.assertFalse(v.solved)
        self.runner.priv("addr_flush", "fl-victim", "eth0")
        self.runner.priv("addr_add", "fl-victim", "eth0", "198.51.100.10/24")
        v = validate(ch, self.lab, None)
        self.assertTrue(v.solved, v.detail)
        self.stop(ch, sess, result="solved")


if __name__ == "__main__":
    unittest.main()
