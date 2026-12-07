import unittest
from multiseat_arch.model import Config
from multiseat_arch import runtime_patch


class PlasmaOnlyTests(unittest.TestCase):
    def test_default_is_kwin(self):
        self.assertEqual(Config().compositor, "/usr/local/bin/kwin-wayland-msa")

    def test_service_keeps_user_namespaces(self):
        self.assertIn("RestrictNamespaces=no", runtime_patch._seat_service_properties())
