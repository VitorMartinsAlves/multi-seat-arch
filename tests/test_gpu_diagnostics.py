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

    def test_gpu_memory_units_and_thread_queue_delay(self):
        from multiseat_arch.gpu_diagnostics import _thread_delta
        data = parse_fdinfo("drm-driver: amdgpu\ndrm-memory-vram: 256 MiB\ndrm-shared-vram: 512 KiB")
        self.assertEqual(data["memory_bytes"]["drm-memory-vram"], 256 * 1024**2)
        self.assertEqual(data["memory_bytes"]["drm-shared-vram"], 512 * 1024)
        old = {"start_ticks": 1, "runtime_ns": 0, "runqueue_wait_ns": 0,
               "scheduler": 0, "nice": 0, "affinity": [0, 1]}
        new = {**old, "runtime_ns": 500000000, "runqueue_wait_ns": 250000000}
        stats = _thread_delta({"1": old, "2": old}, {"1": new, "2": {**new, "start_ticks": 2}}, 1)
        self.assertEqual(stats["matched_threads"], 1)
        self.assertEqual(stats["cpu_cores_used"], .5)
        self.assertEqual(stats["runqueue_wait_ms"], 250)

    def test_live_sample_single_window_and_distinct_users(self):
        from unittest.mock import patch
        from multiseat_arch.gpu_diagnostics import compare_live
        sample = {"boot_id": "boot", "monotonic_start": 5, "monotonic_end": 10,
                  "elapsed_seconds": 5, "processes": [{"pid": 10, "uid": 1000}, {"pid": 20, "uid": 1001}]}
        with patch("multiseat_arch.gpu_diagnostics.sample_processes", return_value=sample) as sampler:
            report = compare_live([10], [20], 5)
            sampler.assert_called_once_with([10, 20], 5)
            self.assertEqual(report["sample_overlap_seconds"], 5)
        with self.assertRaises(ValueError):
            compare_live([10], [10])

    def test_different_nonempty_cpu_quotas_flagged(self):
        def report(uid, limit):
            return {"uid": uid, "seat": str(uid), "game_sample": {"processes": [
                {"pid": uid, "cgroup": [{"cpu.max": limit}]}]}}
        self.assertIn("Sampled game cgroup CPU quotas differ",
                      compare_reports(report(1000, "100000 100000"), report(1001, "200000 100000"))["warnings"])
