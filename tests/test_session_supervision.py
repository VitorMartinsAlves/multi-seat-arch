import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from multiseat_arch import display_manager_session_v2 as session
from multiseat_arch.gpu_access import configure_kwin_gpu


class SessionSupervisionTests(unittest.TestCase):
    def test_known_gpu_denial_is_not_silently_accepted(self):
        with patch("multiseat_arch.gpu_access.render_nodes", return_value=[Path("/dev/dri/renderD128")]):
            with patch("multiseat_arch.gpu_access.report_render_access", return_value=False):
                with self.assertRaises(RuntimeError):
                    configure_kwin_gpu({}, "card0", required=True)
                configure_kwin_gpu({}, "card0", required=False)

    def test_termination_signals_entire_private_group(self):
        with tempfile.TemporaryDirectory() as tmp:
            ready = Path(tmp) / "ready"
            stopped = Path(tmp) / "stopped"
            code = (
                "import signal,sys,time,pathlib\n"
                "def stop(*args):\n"
                " pathlib.Path(sys.argv[2]).touch(); raise SystemExit(0)\n"
                "signal.signal(signal.SIGTERM, stop)\n"
                "pathlib.Path(sys.argv[1]).touch()\n"
                "time.sleep(60)\n"
            )
            proc = subprocess.Popen([sys.executable, "-c", code, str(ready), str(stopped)],
                                    start_new_session=True)
            try:
                deadline = time.monotonic() + 5
                while not ready.exists() and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertTrue(ready.exists())
                session._terminate_group(proc)
                self.assertTrue(stopped.exists())
                self.assertEqual(proc.returncode, 0)
            finally:
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
