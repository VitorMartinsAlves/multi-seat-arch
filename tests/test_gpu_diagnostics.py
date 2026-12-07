import unittest
from multiseat_arch.gpu_diagnostics import parse_fdinfo, engine_deltas, renderer_summary, compare_reports


class GPUDiagnosticsTests(unittest.TestCase):
    def test_fdinfo_extracts_real_driver_and_engine_ns(self):
        item = parse_fdinfo("drm-driver: i915\ndrm-pdev: 0000:00:02.0\ndrm-client-id: 12\ndrm-engine-render: 1500000000 ns\n")
        self.assertEqual(item["engine_ns"], {"render": 1500000000})
        self.assertEqual(item["driver"], "i915")
        self.assertEqual(parse_fdinfo("pos: 0"), {})

    def test_counter_delta_not_fps_and_counter_reset_ignored(self):
        a = {"driver": "i915", "pci": "0000:00:02.0", "node": "/dev/dri/renderD128",
             "client": "12", "engine_ns": {"render": 1000000000, "copy": 500}}
        b = {**a, "engine_ns": {"render": 2000000000, "copy": 100}}
        self.assertEqual(engine_deltas([a], [b], 2)[0]["engine_busy_percent"], {"render": 50.0})

    def test_report_flags_software_without_claiming_fps(self):
        a = {"uid": 1000, "seat": "seat-card1-DP-1", "card": "card1",
             "render_nodes": {"/dev/dri/renderD128": True},
             "glxinfo": {"output": "direct rendering: Yes\nOpenGL renderer string: Mesa Intel UHD\n"}}
        b = {**a, "uid": 1001, "seat": "seat-card1-eDP-1",
             "glxinfo": {"output": "direct rendering: Yes\nOpenGL renderer string: llvmpipe (LLVM)\n"}}
        result = compare_reports(a, b)
        self.assertTrue(any("software" in w for w in result["warnings"]))
        self.assertIn("not measured", result["fps_balance"])
        self.assertIsNone(renderer_summary({})["glx_software"])

    def test_compare_flags_actual_process_gpu_and_cpu_affinity(self):
        a = {"uid": 1000, "seat": "seat-a", "card": "card1",
             "game_sample": {"processes": [{"pid": 10, "cpu_affinity": [0, 1],
                            "drm_clients": [{"pci": "0000:00:02.0", "node": "/dev/dri/renderD128"}]}]}}
        b = {"uid": 1001, "seat": "seat-b", "card": "card1",
             "game_sample": {"processes": [{"pid": 20, "cpu_affinity": [0],
                            "drm_clients": [{"pci": "0000:01:00.0", "node": "/dev/dri/renderD129"}]}]}}
        warnings = compare_reports(a, b)["warnings"]
        self.assertIn("Actual game processes use different DRM devices", warnings)
        self.assertIn("Sampled game CPU affinities differ", warnings)
