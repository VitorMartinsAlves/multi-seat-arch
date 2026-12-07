import subprocess
import tempfile
import unittest
from pathlib import Path


class DLMOwnershipTests(unittest.TestCase):
    def test_patch_guards_owner_and_requires_all_leases(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "drm-lease-manager/main.c"
            source.parent.mkdir()
            source.write_text(
                "\tint num_configs = parse_config(config_file, &lease_configs);\n"
                "\tassert(count_ids > 0);\n"
                "\t\t\t\tls_disconnect_client(ls, req.client);\n"
                "\t\t\t\tlm_lease_revoke(lm, req.lease_handle);\n"
                "\t\t\t}\n"
                "\t\tcase LS_REQ_RELEASE_LEASE:\n"
                "\t\tcase LS_REQ_CLIENT_DISCONNECT:\n"
                "\t\t\tls_disconnect_client(ls, req.client);\n"
                "\t\t\treq.lease_handle->user_data = NULL;\n"
            )
            script = Path(__file__).resolve().parents[1] / "scripts/patch-dlm-ownership.py"
            for _ in range(2):
                subprocess.run(["python", str(script), str(root)], check=True)
            text = source.read_text()
            self.assertEqual(text.count("MULTI_SEAT_ARCH_LEASE_OWNER"), 1)
            self.assertIn("req.lease_handle->user_data != req.client", text)
            self.assertIn("count_ids != num_configs", text)
