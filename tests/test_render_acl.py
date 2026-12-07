import unittest
from pathlib import Path
from unittest.mock import patch

from multiseat_arch import render_acl


class RenderACLTests(unittest.TestCase):
    @patch("multiseat_arch.render_acl._identity", return_value=[1, 2, 3])
    @patch("multiseat_arch.render_acl._acl", return_value={"user:1000": "rw-"})
    @patch("multiseat_arch.render_acl._command")
    def test_remove_only_our_grant(self, command, acl, identity):
        render_acl._restore_record({"node": "/dev/dri/renderD128", "uid": 1000,
                                    "identity": [1, 2, 3], "old": None})
        command.assert_called_once_with("/usr/bin/setfacl", "-n", "-x", "u:1000",
                                        "--", "/dev/dri/renderD128")

    @patch("multiseat_arch.render_acl._identity", return_value=[1, 2, 3])
    @patch("multiseat_arch.render_acl._acl", return_value={"user:1000": "r--"})
    @patch("multiseat_arch.render_acl._command")
    def test_external_acl_change_is_preserved(self, command, acl, identity):
        render_acl._restore_record({"node": "/dev/dri/renderD128", "uid": 1000,
                                    "identity": [1, 2, 3], "old": None})
        command.assert_not_called()

    def test_primary_node_is_rejected(self):
        with self.assertRaises(ValueError):
            render_acl._identity(Path("/dev/dri/card0"))
