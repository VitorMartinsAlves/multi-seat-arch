import tempfile
import unittest
from pathlib import Path
from multiseat_arch.performance_benchmark import benchmark, mango_frames, summarize_kwin


class BenchmarkTests(unittest.TestCase):
    def test_200_vs_15_is_rejected_in_both_launch_orders(self):
        data = {"solo_a": [5.0]*200, "solo_b": [5.0]*200,
                "first_a": [5.0]*200, "first_b": [1000/15]*200,
                "reverse_a": [1000/15]*200, "reverse_b": [5.0]*200}
        result = benchmark(data)
        self.assertFalse(result["passes_thresholds"])
        self.assertAlmostEqual(result["simultaneous_cases"]["first"]["normalized_balance"], .075)

    def test_balanced_slowdown_passes_but_freeze_fails(self):
        data = {"solo_a": [5.0]*200, "solo_b": [10.0]*200,
                "first_a": [10.0]*200, "first_b": [20.0]*200,
                "reverse_a": [10.0]*200, "reverse_b": [20.0]*200}
        self.assertTrue(benchmark(data)["passes_thresholds"])
        data["first_b"][-1] = 500.0
        self.assertFalse(benchmark(data)["passes_thresholds"])

    def test_real_csv_layout_and_presentation_gap(self):
        with tempfile.TemporaryDirectory() as tmp:
            mango = Path(tmp)/"game.csv"
            mango.write_text("os,cpu,gpu\nLinux,Intel,AMD\nfps,frametime,elapsed\n"+"100,10,1\n"*100)
            self.assertEqual(len(mango_frames(mango)),100)
            trace = Path(tmp)/"kwin.csv"
            trace.write_text("target pageflip timestamp,pageflip timestamp\n10000000,10000000\n20000000,20000000\n30000000,520000000\n")
            self.assertEqual(summarize_kwin(trace)["gaps_250ms"],1)

    def test_capture_rejects_duplicate_and_short_logs(self):
        from multiseat_arch.performance_benchmark import read_benchmark_files
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "capture.csv"
            p.write_text("fps,frametime,elapsed\n" + "".join(f"100,10,{i*10000000}\n" for i in range(200)))
            with self.assertRaisesRegex(ValueError, "capture too short"):
                read_benchmark_files({"solo_a": p})
            with self.assertRaisesRegex(ValueError, "repeated"):
                read_benchmark_files({"solo_a": p,"solo_b": p}, min_seconds=1)

    def test_gap_detected_even_if_app_frametime_stale(self):
        from multiseat_arch.performance_benchmark import read_benchmark_files, attach_capture_evidence
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "capture.csv"
            p.write_text("fps,frametime,elapsed\n" + "".join(
                f"100,10,{i*10000000+(500000000 if i >= 200 else 0)}\n" for i in range(500)))
            _, evidence = read_benchmark_files({"first_b": p}, min_seconds=1)
            data = {k: [10.0]*200 for k in ("solo_a","solo_b","first_a","first_b","reverse_a","reverse_b")}
            result = attach_capture_evidence(benchmark(data), evidence)
            self.assertFalse(result["passes_thresholds"])

    def test_equal_but_unacceptable_slowdown_is_not_success(self):
        data = {"solo_a": [5.0]*200, "solo_b": [5.0]*200,
                "first_a": [25.0]*200, "first_b": [25.0]*200,
                "reverse_a": [25.0]*200, "reverse_b": [25.0]*200}
        result = benchmark(data)
        self.assertFalse(result["passes_thresholds"])
        self.assertEqual(result["simultaneous_cases"]["first"]["normalized_balance"], 1)
        self.assertTrue(benchmark(data, min_solo_fraction=.15)["passes_thresholds"])
