import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

from multiseat_arch.graphics_health import (
    compositor_renderer, process_identity, require_same_process, verify_renderer,
)


class GraphicsHealthTests(unittest.TestCase):
    def test_actual_software_and_missing_renderer_are_distinct(self):
        self.assertFalse(compositor_renderer("OpenGL renderer string: llvmpipe (LLVM 20)\n")["hardware"])
        self.assertFalse(compositor_renderer("Compositing Type: QPainter\n")["hardware"])
        self.assertFalse(compositor_renderer("Compositing is not active\n")["hardware"])
        self.assertTrue(compositor_renderer("OpenGL renderer string: AMD Radeon RX 6600\n")["hardware"])
        self.assertIsNone(compositor_renderer("no relevant info")["hardware"])

    def test_current_process_identity_and_reused_pid(self):
        identity = process_identity(os.getpid())
        self.assertIsNotNone(identity)
        require_same_process(identity)
        with self.assertRaises(RuntimeError):
            require_same_process((identity[0], identity[1]+1))

    def test_dbus_renderer_only_from_expected_owner(self):
        with patch("multiseat_arch.graphics_health.shutil.which", side_effect=lambda n: n):
            with patch("multiseat_arch.graphics_health.subprocess.run", side_effect=[
                Mock(returncode=0, stdout="u 42\n"),
                Mock(returncode=0, stdout="OpenGL renderer string: llvmpipe\n"),
                Mock(returncode=0, stdout="u 42\n"),
            ]):
                self.assertFalse(verify_renderer(42, {})["hardware"])
            with patch("multiseat_arch.graphics_health.subprocess.run",
                       return_value=Mock(returncode=0, stdout="u 41\n")):
                with self.assertRaises(RuntimeError):
                    verify_renderer(42, {})

    def test_missing_tools_is_not_a_hardware_pass(self):
        with patch("multiseat_arch.graphics_health.shutil.which", return_value=None):
            self.assertIsNone(verify_renderer(42, {})["hardware"])
