import tempfile
import tomllib
import unittest
from pathlib import Path
from multiseat_arch.lease_config import lease_configs, write_configs


class LeaseConfigTests(unittest.TestCase):
    def test_only_configured_connectors_on_each_card(self):
        data = lease_configs(["card1-eDP-1", "card1-HDMI-A-1", "card2-DP-1"])
        self.assertEqual(tomllib.loads(data["card1"])["lease"], [
            {"name": "card1-HDMI-A-1", "connectors": ["HDMI-A-1"]},
            {"name": "card1-eDP-1", "connectors": ["eDP-1"]},
        ])
        self.assertEqual(len(tomllib.loads(data["card2"])["lease"]), 1)

    def test_refuses_duplicate_or_invalid_connector(self):
        for values in (["card1-DP-1", "card1-DP-1"], ["../card1-DP-1"]):
            with self.assertRaises(ValueError):
                lease_configs(values)

    def test_writes_private_atomic_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = write_configs(["card0-DP-1"], Path(tmp) / "leases")
            self.assertEqual(result["card0"].stat().st_mode & 0o777, 0o600)
