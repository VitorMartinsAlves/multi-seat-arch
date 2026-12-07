import unittest
from multiseat_arch.presentation_profile import apply_profile


class PresentationProfileTests(unittest.TestCase):
    def test_auto_is_symmetric_on_shared_card_and_native_on_other_card(self):
        policy = {"mode":"auto", "trace":False, "card_counts":{"card0":2,"card1":1}}
        a, b, c = {}, {"KWIN_DRM_NO_DIRECT_SCANOUT":"0"}, {}
        apply_profile(a, "card0", policy=policy)
        apply_profile(b, "card0", policy=policy)
        apply_profile(c, "card1", policy=policy)
        self.assertEqual(a,b)
        self.assertEqual(a["KWIN_DRM_NO_DIRECT_SCANOUT"],"1")
        self.assertNotIn("KWIN_DRM_NO_DIRECT_SCANOUT",c)

    def test_native_clears_stale_tuning_and_priority_is_opt_in(self):
        env = {"MSA_KWIN_NORMAL_PRIORITY":"1","KWIN_DRM_NO_DIRECT_SCANOUT":"1"}
        apply_profile(env,"card0",policy={"mode":"native","trace":False})
        self.assertNotIn("MSA_KWIN_NORMAL_PRIORITY",env)
        apply_profile(env,"card0",policy={"mode":"normal-priority","trace":False})
        self.assertEqual(env["MSA_KWIN_NORMAL_PRIORITY"],"1")

    def test_native_normal_priority_is_independent_of_scanout(self):
        env = {"KWIN_DRM_NO_DIRECT_SCANOUT": "1"}
        apply_profile(env, "card0", policy={"mode": "native-normal-priority", "trace": False})
        self.assertNotIn("KWIN_DRM_NO_DIRECT_SCANOUT", env)
        self.assertEqual(env["MSA_KWIN_NORMAL_PRIORITY"], "1")
