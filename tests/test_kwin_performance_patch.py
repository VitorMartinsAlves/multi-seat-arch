import subprocess
import tempfile
import unittest
from pathlib import Path


class KWinPerformancePatchTests(unittest.TestCase):
    def test_generated_cpp_contains_real_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            egl = root / "src/opengl/eglcontext.cpp"
            loop = root / "src/core/renderloop.cpp"
            egl.parent.mkdir(parents=True)
            loop.parent.mkdir(parents=True)
            egl.write_text('    const bool haveContextPriority = display->hasExtension(QByteArrayLiteral("EGL_IMG_context_priority"));\n')
            loop.write_text('        m_debugOutput = std::fstream(qPrintable("kwin perf statistics " + output->name() + ".csv"), std::ios::out);\n')
            script = Path(__file__).resolve().parents[1] / "scripts/patch-kwin-performance.py"
            for _ in range(2):
                subprocess.run(["python", str(script), str(root)], check=True)
            for path in (egl, loop):
                content = path.read_text()
                self.assertEqual(content.count("MULTI_SEAT_ARCH_PERFORMANCE_PROFILE"), 1)
                self.assertNotIn(r"\n", content)
            self.assertIn('&& display->hasExtension', egl.read_text())
            self.assertIn("tracePrefix +", loop.read_text())
