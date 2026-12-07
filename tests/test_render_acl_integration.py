"""Real DAC/ACL exercise; intentionally uses a regular file, not a fake GPU."""
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from multiseat_arch import render_acl


@unittest.skipUnless(os.environ.get("MSA_TEST_REAL_ACL") == "1" and os.geteuid() == 0,
                     "runs with two disposable accounts in the Arch CI job")
class RealRenderACLTests(unittest.TestCase):
    def test_two_users_can_open_and_logout_is_independent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            root.chmod(0o755)
            target = root / "renderD128"
            target.touch()
            target.chmod(0o660)
            state = root / "state"
            identity = [1, 2, 3]
            with (
                patch.object(render_acl, "STATE", state),
                patch.object(render_acl, "NODE_RE", re.compile(re.escape(str(target)))),
                patch.object(render_acl, "_identity", return_value=identity),
                patch.object(render_acl, "render_nodes", return_value=[target]),
            ):
                self.assertFalse(render_acl._can_read_write("msa-ci-a", target))
                self.assertFalse(render_acl._can_read_write("msa-ci-b", target))
                for user, seat in (("msa-ci-a", "seat-card1-HDMI-A-1"),
                                   ("msa-ci-b", "seat-card1-eDP-1")):
                    env = {"PAM_SERVICE": "atrium", "PAM_USER": user, "XDG_SEAT": seat,
                           "PAM_TYPE": "open_session"}
                    with patch.dict(os.environ, env, clear=True):
                        self.assertEqual(render_acl.main([]), 0)
                        self.assertEqual(render_acl.main([]), 0)
                    self.assertTrue(render_acl._can_read_write(user, target))
                self.assertTrue(render_acl._can_read_write("msa-ci-a", target))
                self.assertTrue(render_acl._can_read_write("msa-ci-b", target))
                render_acl.release("msa-ci-a", "seat-card1-HDMI-A-1")
                self.assertFalse(render_acl._can_read_write("msa-ci-a", target))
                self.assertTrue(render_acl._can_read_write("msa-ci-b", target))
                render_acl.cleanup_all()
                self.assertFalse(render_acl._can_read_write("msa-ci-b", target))
                self.assertNotIn("user:19998", render_acl._acl(target))
                self.assertNotIn("user:19999", render_acl._acl(target))
