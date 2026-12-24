import os
import tempfile
import unittest
from pathlib import Path

from faultline_lab.lab import Lab
from faultline_lab.manifests import get_challenge
from faultline_lab.paths import Paths
from faultline_lab.runner import FakeRunner
from faultline_lab.session import SessionStore, cleanup, setup_session


class LabTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="faultline-test-")
        self._prev = os.environ.get("FAULTLINE_STATE")
        os.environ["FAULTLINE_STATE"] = self.tmp
        self.paths = Paths.discover()
        self.runner = FakeRunner()
        self.lab = Lab(self.runner, self.paths)
        self.store = SessionStore(self.paths)

    def tearDown(self):
        if self._prev is None:
            os.environ.pop("FAULTLINE_STATE", None)
        else:
            os.environ["FAULTLINE_STATE"] = self._prev

    def start(self, cid: str):
        ch = get_challenge(cid)
        sess = setup_session(ch, self.lab, self.runner, self.paths, self.store,
                             allow_no_rootfs=True)
        return ch, sess

    def stop(self, ch, sess, result="stopped"):
        return cleanup(ch, self.lab, self.runner, self.paths, self.store, sess, result=result)
