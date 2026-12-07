import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from multiseat_arch import display_manager_session_v2 as session


class WrapperOutputTests(unittest.TestCase):
    def test_ignores_unrelated_new_socket(self):
        proc = Mock(pid=42)
        proc.poll.return_value = None
        with (patch.object(session, "_kwin_child_args",
                           return_value=["kwin_wayland", "--socket", "wayland-3"]),
              patch.object(session.base, "_socket_fingerprint", return_value=(4, 5)),
              patch.object(session.base, "_connectable", return_value=True) as connect):
            self.assertEqual(session._wait_wrapper_socket(Path("/run/user/1000"), {}, proc), "wayland-3")
            connect.assert_called_once_with(Path("/run/user/1000/wayland-3"))

    def test_actual_proc_cmdline_is_nul_separated(self):
        with (patch.object(session, "_proc_parent_map", return_value={43: 42}),
              patch.object(Path, "read_bytes",
                           return_value=b"/usr/bin/kwin_wayland\x00--socket\x00wayland-3\x00")):
            self.assertEqual(session._kwin_child_args(42)[-1], "wayland-3")

    def test_wrong_monitor_refused(self):
        data = "interface: 'wl_output', version: 4, name: 9\n\tname: 'DP-1'\n"
        session._verify_output(data, "DP-1")
        with self.assertRaises(RuntimeError):
            session._verify_output(data, "HDMI-A-1")

    def test_no_output_is_rejected(self):
        with self.assertRaises(RuntimeError):
            session._verify_output("interface: 'wl_compositor', version: 6, name: 1\n", "DP-1")
