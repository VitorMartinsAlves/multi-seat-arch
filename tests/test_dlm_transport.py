import ctypes
import errno
import os
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path


@unittest.skipUnless(os.environ.get("MSA_TEST_DLM_TRANSPORT") == "1",
                     "requires compiled pinned libdlmclient")
class DLMTransportTests(unittest.TestCase):
    def test_stalled_peer_times_out_and_does_not_kill_client(self):
        lib = ctypes.CDLL("libdlmclient.so", use_errno=True)
        lib.dlm_get_lease.argtypes = [ctypes.c_char_p]
        lib.dlm_get_lease.restype = ctypes.c_void_p
        with tempfile.TemporaryDirectory() as tmp:
            previous = os.environ.get("DLM_RUNTIME_PATH")
            os.environ["DLM_RUNTIME_PATH"] = tmp
            with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as server:
                server.bind(str(Path(tmp) / "test"))
                server.listen(1)
                finished = threading.Event()

                def peer():
                    with server.accept()[0] as connection:
                        connection.recv(128)
                        finished.wait(5)

                thread = threading.Thread(target=peer, daemon=True)
                thread.start()
                try:
                    start = time.monotonic()
                    self.assertIsNone(lib.dlm_get_lease(b"test"))
                    self.assertLess(time.monotonic() - start, 4)
                    self.assertIn(ctypes.get_errno(), (errno.EAGAIN, errno.EWOULDBLOCK))
                finally:
                    finished.set()
                    thread.join(6)
                    if previous is None:
                        os.environ.pop("DLM_RUNTIME_PATH", None)
                    else:
                        os.environ["DLM_RUNTIME_PATH"] = previous
