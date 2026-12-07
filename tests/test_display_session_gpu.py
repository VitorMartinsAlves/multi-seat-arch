import os
import unittest
from unittest.mock import patch
from multiseat_arch import plasma_session


class DisplaySessionGPUTests(unittest.TestCase):
    def test_existing_seat_x11_pair_cannot_be_overwritten(self):
        with patch.dict(os.environ, {"WAYLAND_DISPLAY": "wayland-1", "DISPLAY": ":2",
                                    "XAUTHORITY": "/run/user/1001/xauth"}, clear=True):
            with patch.object(plasma_session, "_run") as run:
                plasma_session._import_matching_xwayland_environment()
            run.assert_not_called()
            self.assertEqual(os.environ["DISPLAY"], ":2")

    def test_stale_x11_variables_are_cleared_from_activation(self):
        with patch.dict(os.environ, {"WAYLAND_DISPLAY": "wayland-1"}, clear=True):
            with patch.object(plasma_session.shutil, "which", return_value="/usr/bin/tool"):
                with patch.object(plasma_session, "_run") as run:
                    plasma_session._sync_activation_environment()
            calls = [c.args[0] for c in run.call_args_list]
            self.assertTrue(any("DISPLAY=" in c and "XAUTHORITY=" in c for c in calls))
            self.assertIn(["systemctl", "--user", "unset-environment", "DISPLAY", "XAUTHORITY"], calls)
