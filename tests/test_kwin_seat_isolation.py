import subprocess
import tempfile
import unittest
from pathlib import Path


class KWinSeatIsolationTests(unittest.TestCase):
    def test_nested_leases_disabled_and_fd_marked_cloexec(self):
        script = Path(__file__).resolve().parents[1] / "scripts/patch-kwin-seat-isolation.py"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            server = root / "src/wayland_server.cpp"
            server.write_text("    if (auto backend = qobject_cast<DrmBackend *>(kwinApp()->outputBackend())) {\n"
                              "        m_leaseManager = new DrmLeaseManagerV1(backend, m_display, m_display);\n"
                              "    }\n")
            main = root / "src/main_wayland.cpp"
            main.write_text("    QProcessEnvironment environment = QProcessEnvironment::systemEnvironment();\n")
            for _ in range(2):
                subprocess.run(["python", str(script), str(root)], check=True)
            self.assertEqual(server.read_text().count("MULTI_SEAT_ARCH_PRIVATE_KMS"), 1)
            self.assertIn('qEnvironmentVariableIsEmpty("KWIN_DRM_LEASE_FD")', server.read_text())
            self.assertIn("FD_CLOEXEC", main.read_text())
            self.assertIn('environment.remove("KWIN_DRM_LEASE_FD")', main.read_text())
