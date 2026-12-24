import unittest

from faultline_lab.paths import path_under, validate_iface, validate_name
from faultline_lab.errors import SafetyError
from faultline_lab.priv import priv_main
import tempfile
from pathlib import Path


class TestPrivValidation(unittest.TestCase):
    """Invalid privileged requests must be rejected before any exec (§13.2)."""

    def test_unknown_op(self):
        self.assertEqual(priv_main(["exec", "rm", "-rf", "/"]), 2)

    def test_arity(self):
        self.assertEqual(priv_main(["netns_add"]), 2)

    def test_shell_metachars_in_netns_rejected(self):
        self.assertNotEqual(priv_main(["netns_add", "x;rm -rf /"]), 0)

    def test_bad_cidr_rejected(self):
        self.assertNotEqual(
            priv_main(["addr_add", "fl-victim", "eth0", "999.999.0.1/24;id"]), 0)

    def test_bad_iface_rejected(self):
        self.assertNotEqual(priv_main(["link_set", "fl-victim", "eth0;id", "up"]), 0)

    def test_rm_session_outside_state_rejected(self):
        self.assertNotEqual(priv_main(["rm_session", "/etc"]), 0)
        self.assertNotEqual(priv_main(["rm_session", "/"]), 0)


class TestPaths(unittest.TestCase):
    def test_path_escape_rejected(self):
        root = Path(tempfile.mkdtemp())
        with self.assertRaises(SafetyError):
            path_under(root / ".." / "evil", root)
        with self.assertRaises(SafetyError):
            path_under(Path("/etc/passwd"), root)

    def test_name_validation(self):
        self.assertEqual(validate_name("fl-victim"), "fl-victim")
        with self.assertRaises(SafetyError):
            validate_name("../evil")
        with self.assertRaises(SafetyError):
            validate_iface("a" * 16)


if __name__ == "__main__":
    unittest.main()
