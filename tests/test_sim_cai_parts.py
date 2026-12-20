"""0.8.2: the simulator's two readings of the campaign AI (parts cai and cai_scale) and baselines."""
import tempfile
import unittest
from pathlib import Path

from twex.ai import cai, presets
from twex.mod import Mod
from twex.sim import SimConfig, build_world, simulate
from twex.sim import baseline as bl

from . import fixtures_sim


def _ai_file(data: Path, preset: str = "expansionist") -> None:
    src = '<?xml version="1.0" encoding="utf-8"?>\r\n<root>\r\n</root>\r\n'
    db = cai.read_text(src)
    text = cai.put_label(db, presets.build_label("default", preset))
    (data / "descr_campaign_ai_db_ex.xml").write_bytes(cai.encode(text))


class CaiPartsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = fixtures_sim.make_m2ex_sim_mod(Path(cls.tmp.name) / "m2")
        _ai_file(cls.root / "data")
        cls.mod = Mod(cls.root)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_cai_on_and_scale_waits(self):
        w = build_world(self.mod, cfg=SimConfig.from_dict({"parts": {"cai_scale": True}}))
        self.assertEqual(w.parts["cai"], "on")
        self.assertTrue(w.parts["cai_scale"].startswith("off: the part cai decides"))
        self.assertIn("england", w.labels)

    def test_scale_alone(self):
        w = build_world(self.mod, cfg=SimConfig.from_dict({"parts": {"cai": False, "cai_scale": True}}))
        self.assertTrue(w.parts["cai"].startswith("off"))
        self.assertEqual(w.parts["cai_scale"], "on")
        self.assertTrue(w.factions["england"].cai)

    def test_each_part_runs(self):
        for parts in ({}, {"cai": False, "cai_scale": True}, {"cai": False}):
            res = simulate(self.mod, turns=8, seed=3, cfg=SimConfig.from_dict({"parts": parts}))
            self.assertIn("ranking", res)

    def test_baseline_shape(self):
        b = bl.baseline(self.mod, runs=3, turns=6, seed=1, checkpoints=[3, 6], label="t")
        self.assertEqual(b["format"], "twex.sim-baseline/1")
        self.assertEqual(b["seeds"], [1, 3])
        s = b["factions"]["england"]
        self.assertIn("regions@6", s)
        self.assertLessEqual(s["regions@6"]["p25"], s["regions@6"]["p75"])
        same = bl.baseline(self.mod, runs=3, turns=6, seed=1, checkpoints=[3, 6], label="t")
        self.assertEqual(same["factions"], b["factions"])               # seeded: the same numbers again
        self.assertIn("faction", bl.sheet_csv(b).splitlines()[0])
        self.assertIn("factions", bl.compare(b, same))


if __name__ == "__main__":
    unittest.main()
