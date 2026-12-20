"""0.8.1: the simulator reads each faction's campaign AI label (twex.sim.cai_bridge)."""
import unittest

from twex.ai import presets
from twex.ai.cai_eval import Orders
from twex.sim import cai_bridge


class CaiBridgeTest(unittest.TestCase):
    def test_balanced_preset_is_the_reference(self):
        f = cai_bridge.factors(cai_bridge.shares(presets.build_label("x", "balanced")))
        self.assertAlmostEqual(f["war_chance"], 1.0, places=2)
        self.assertAlmostEqual(f["attack_ratio"], 1.0, places=2)

    def test_temperaments_order(self):
        exp = cai_bridge.factors(cai_bridge.shares(presets.build_label("e", "expansionist")))
        dfn = cai_bridge.factors(cai_bridge.shares(presets.build_label("d", "defensive")))
        self.assertGreater(exp["war_chance"], dfn["war_chance"])
        self.assertLessEqual(exp["war_ratio"], dfn["war_ratio"])
        self.assertGreaterEqual(dfn["peace"], exp["peace"])

    def test_religion_preference(self):
        rels = ["catholic", "orthodox", "islam"]
        lab = presets.build_label("z", "zealot", {"hostile_religions": ["islam"], "zeal": 1.0})
        pref = cai_bridge.religion_preference(lab, rels, Orders(religions={r: i for i, r in enumerate(rels)}))
        self.assertGreater(pref.get("islam", 1.0), pref.get("catholic", 1.0))
        self.assertEqual(cai_bridge.religion_preference(presets.build_label("b", "balanced"), rels), {})


class PartsTest(unittest.TestCase):
    """0.8.2: cai_scale is off by default, and --with switches it on."""

    def test_cai_scale_off_by_default(self):
        from twex.sim.config import SimConfig
        parts = SimConfig().parts
        self.assertTrue(parts["cai"])
        self.assertFalse(parts["cai_scale"])

    def test_with_and_without(self):
        import argparse
        from twex.cli import _with_parts
        cfg = _with_parts({}, argparse.Namespace(without="cai", with_parts="cai_scale"))
        self.assertEqual(cfg["parts"], {"cai": False, "cai_scale": True})
        self.assertEqual(_with_parts({"x": 1}, argparse.Namespace(without=None, with_parts=None)), {"x": 1})


if __name__ == "__main__":
    unittest.main()
