import copy
import json
import unittest
from pathlib import Path

from faultline_lab.errors import ManifestError
from faultline_lab.manifests import load_challenges, validate_manifest

REPO = Path(__file__).resolve().parent.parent
RAW = json.loads((REPO / "challenges" / "NET-002.json").read_text())


class TestManifests(unittest.TestCase):
    def test_mvp_challenges_load(self):
        chs = load_challenges([REPO / "challenges"])
        self.assertEqual(sorted(chs), ["NET-001", "NET-002", "NET-003"])
        for c in chs.values():
            self.assertEqual(c.victim.name, "victim-01")
            self.assertEqual(c.peer.name, "peer-01")
            self.assertGreater(c.time_limit_seconds, 0)

    def test_missing_required_field_rejected(self):
        raw = copy.deepcopy(RAW)
        del raw["validator"]
        with self.assertRaises(ManifestError):
            validate_manifest(raw)

    def test_unknown_validator_type_rejected(self):
        raw = copy.deepcopy(RAW)
        raw["validator"] = {"type": "shell_history_contains", "node": "victim-01"}
        with self.assertRaises(ManifestError):
            validate_manifest(raw)

    def test_freeform_fault_command_rejected(self):
        # §13.1: manifests must not smuggle host shell commands.
        raw = copy.deepcopy(RAW)
        raw["fault_or_attacker_action"] = {"type": "shell", "command": "rm -rf /"}
        with self.assertRaises(ManifestError):
            validate_manifest(raw)

    def test_fault_scenario_requires_fault_action(self):
        raw = copy.deepcopy(RAW)
        raw["fault_or_attacker_action"] = {"type": "none"}
        with self.assertRaises(ManifestError):
            validate_manifest(raw)

    def test_bad_schema_rejected(self):
        raw = copy.deepcopy(RAW)
        raw["schema"] = 99
        with self.assertRaises(ManifestError):
            validate_manifest(raw)


if __name__ == "__main__":
    unittest.main()
