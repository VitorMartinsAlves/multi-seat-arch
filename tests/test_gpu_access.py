import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from multiseat_arch.gpu_access import render_nodes, report_render_access


class GPUAccessTests(unittest.TestCase):
    def test_card_selects_only_its_render_node(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("gpu0", "gpu1", "card0", "renderD128", "renderD129"):
                (root / name).mkdir()
            for name, gpu in (("card0", "gpu0"), ("renderD128", "gpu0"), ("renderD129", "gpu1")):
                (root / name / "device").symlink_to(root / gpu)
            self.assertEqual(render_nodes("card0", root, Path("/dev/dri")),
                             [Path("/dev/dri/renderD128")])
            self.assertEqual(render_nodes("../gpu0", root), [])

    @patch("multiseat_arch.gpu_access.os.close")
    @patch("multiseat_arch.gpu_access.os.open", return_value=10)
    @patch("multiseat_arch.gpu_access.render_nodes", return_value=[Path("/dev/dri/renderD128")])
    def test_probe_opens_and_closes_render_node(self, nodes, open_fd, close_fd):
        self.assertTrue(report_render_access("card0"))
        close_fd.assert_called_once_with(10)

    @patch("multiseat_arch.gpu_access.os.open", side_effect=PermissionError("denied"))
    @patch("multiseat_arch.gpu_access.render_nodes", return_value=[Path("/dev/dri/renderD128")])
    def test_denied_is_not_reported_as_accelerated(self, nodes, open_fd):
        self.assertFalse(report_render_access("card0"))

    @patch("multiseat_arch.gpu_access.report_render_access", return_value=True)
    @patch("multiseat_arch.gpu_access.render_nodes", return_value=[Path("/dev/dri/renderD129")])
    def test_kwin_uses_its_render_node_not_inherited_gpu(self, nodes, report):
        from multiseat_arch.gpu_access import configure_kwin_gpu
        env = {"KWIN_RENDER_NODES": "/dev/dri/renderD128"}
        configure_kwin_gpu(env, "card1")
        self.assertEqual(env["KWIN_RENDER_NODES"], "/dev/dri/renderD129")
        report.assert_called_once_with("card1")
