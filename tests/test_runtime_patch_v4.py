import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from multiseat_arch import backend


class RuntimePatchV4Tests(unittest.TestCase):
    def test_seat_units_force_logind_and_do_not_hide_missing_input(self):
        with patch.object(backend, "_run", return_value=Mock(stdout="", returncode=0)) as run:
            backend._systemd_run(
                "msa-seat-seat-a",
                ["labwc"],
                uid=1000,
                env={
                    "WLR_LIBINPUT_NO_DEVICES": "1",
                    "XDG_SEAT": "seat-card1-HDMI-A-1",
                },
            )

        cmd = run.call_args.args[0]
        self.assertIn("--setenv=LIBSEAT_BACKEND=logind", cmd)
        self.assertIn("--setenv=SEATD_VTBOUND=0", cmd)
        self.assertIn("--setenv=XDG_SEAT=seat-card1-HDMI-A-1", cmd)
        self.assertFalse(any(item.startswith("--setenv=WLR_LIBINPUT_NO_DEVICES=") for item in cmd))

    def test_dynamic_login_does_not_grant_legacy_user_input_acls(self):
        from multiseat_arch import runtime_patch_v4
        sync = Mock()
        fake = SimpleNamespace(sync_devices_now=sync, _systemd_run=Mock(),
                               flush_inputs=Mock(), command_exists=Mock(),
                               resolve_device_rules=Mock())
        fake.activate_now = lambda cfg: fake.sync_devices_now(cfg)
        runtime_patch_v4.install(fake)
        with patch.object(runtime_patch_v4.dynamic_login, "enabled", return_value=True):
            fake.activate_now(object())
        sync.assert_called_once()
        fake.command_exists.assert_not_called()
        fake.resolve_device_rules.assert_not_called()

    def test_runtime_patch_no_longer_starts_seatd(self):
        source = __import__("multiseat_arch.runtime_patch_v4", fromlist=["install"])
        self.assertNotIn('systemctl", "start", "seatd.service', open(source.__file__, encoding="utf-8").read())


if __name__ == "__main__":
    unittest.main()
