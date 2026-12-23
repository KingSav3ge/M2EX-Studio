import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from twit.mod import Mod, ModError
from twit.sim import SimConfig, Simulation, build_world, run_batch, simulate
from twit.sim.engine import apply_overrides

from . import fixtures


def tree_hash(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        h.update(str(p.relative_to(root)).encode())
        if p.is_file():
            h.update(p.read_bytes())
    return h.hexdigest()


class SimTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.m2 = Mod(fixtures.make_m2ex_mod(Path(cls.tmp.name) / "m2"))
        cls.rex = Mod(fixtures.make_rex_mod(Path(cls.tmp.name) / "rex"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_world_from_m2ex_mod(self):
        w = build_world(self.m2)
        self.assertEqual(w.game.id, "m2ex")
        self.assertEqual(w.years_per_turn, 2.0)
        a, b, g, d = (w.regions[n + "_Province"] for n in fixtures.COLOURS)
        self.assertEqual(a.neighbours, {"Beta_Province"})
        self.assertEqual(b.neighbours, {"Alpha_Province", "Gamma_Province"})
        self.assertEqual(d.neighbours, {"Gamma_Province"})
        self.assertEqual((a.owner, a.level, a.population, a.farm_level, a.resources), ("england", 2, 3000, 4, 2))
        self.assertTrue(b.castle)
        self.assertEqual([u.type for u in a.forces["england"]], ["Feudal Knights", "Peasants", "Peasants"])
        self.assertEqual(a.forces["england"][0].soldiers, 40)
        # the admiral's ship is not an army
        self.assertEqual([u.type for u in b.forces["france"]], ["Sergeant Spearmen", "Peasants"])
        self.assertEqual(len(g.forces["slave"]), 1)
        self.assertEqual(w.relation("england", "slave"), "war")
        self.assertEqual(w.relation("england", "france"), "neutral")
        self.assertEqual([u.type for u in w.rosters["england"]], ["Peasants", "Feudal Knights"])
        self.assertTrue(any("campaign script" in s for s in w.assumptions))

    def test_world_from_rex_mod(self):
        w = build_world(self.rex)
        self.assertEqual((w.game.id, w.years_per_turn, w.unit_cost_mult), ("rex", 0.5, 1.5))
        self.assertEqual(w.relation("gauls", "romans_julii"), "war")
        self.assertEqual(w.start_year, -270)

    def test_dates(self):
        rex = Simulation(build_world(self.rex))
        self.assertEqual([(rex.date(t)["year"], rex.date(t)["season"]) for t in range(4)],
                         [(-270, "summer"), (-270, "winter"), (-269, "summer"), (-269, "winter")])
        m2 = Simulation(build_world(self.m2))
        self.assertEqual([m2.date(t)["year"] for t in range(3)], [1080, 1082, 1084])

    def test_same_seed_same_campaign(self):
        for mod in (self.m2, self.rex):
            one = simulate(mod, turns=40, seed=7, timeline=True)
            two = simulate(mod, turns=40, seed=7, timeline=True)
            self.assertEqual(json.dumps(one), json.dumps(two))
            others = [json.dumps(simulate(mod, turns=40, seed=s)["events"]) for s in (8, 9, 10)]
            self.assertTrue(any(o != json.dumps(one["events"]) for o in others))

    def test_campaign_holds_together(self):
        for mod in (self.m2, self.rex):
            for seed in range(12):
                world = build_world(mod)
                names = set(world.regions)
                sim = Simulation(world, seed=seed)
                sim.run(60)
                self.assertEqual(set(world.regions), names)
                for r in world.regions.values():
                    self.assertIn(r.owner, world.factions)
                    self.assertGreaterEqual(r.population, 100)
                    for name, stack in r.forces.items():
                        self.assertTrue(stack, "empty stacks are removed")
                        for u in stack:
                            self.assertGreater(u.soldiers, 0)
                            self.assertLessEqual(u.soldiers, u.full)
                for f in world.factions.values():
                    if not f.alive:
                        self.assertEqual(world.owned(f.name), [])
                        self.assertEqual(sim.faction_units(f.name), [])
                for e in sim.events:
                    if e["type"] == "conquest":
                        self.assertNotEqual(e["faction"], e["taken_from"])

    def test_something_happens(self):
        res = simulate(self.rex, turns=60, seed=1)
        self.assertGreater(res["event_counts"].get("battle", 0), 0)
        self.assertGreater(res["event_counts"].get("recruit", 0), 0)
        self.assertEqual(res["kind"], "campaign_simulation")
        self.assertIn("not", res["fidelity"])
        self.assertEqual(res["start_date"], {"turn": 1, "year": -270, "season": "summer"})
        self.assertEqual({r["faction"] for r in res["ranking"]}, {"romans_julii", "gauls"})

    def test_mod_is_not_touched(self):
        before = tree_hash(self.m2.root)
        simulate(self.m2, turns=30, seed=3)
        run_batch(self.m2, runs=3, turns=20)
        self.assertEqual(tree_hash(self.m2.root), before)

    def test_end_date_stops_the_run(self):
        res = simulate(self.m2, turns=1000, seed=0, cfg=SimConfig(stop_when_one_left=False))
        self.assertEqual(res["stopped"], "end date")
        self.assertLessEqual(res["end_date"]["year"], 1530)

    def test_overrides_change_the_start_only_in_memory(self):
        w = build_world(self.m2)
        apply_overrides(w, {"factions": {"france": {"money": 1, "ai_military": "Genghis"}},
                            "regions": {"Gamma_Province": {"owner": "france", "population": 5000}},
                            "relations": [["england", "france", "war"]]})
        self.assertEqual((w.factions["france"].money, w.factions["france"].ai_military), (1, "genghis"))
        self.assertEqual(w.regions["Gamma_Province"].owner, "france")
        self.assertNotIn("slave", w.regions["Gamma_Province"].forces)
        self.assertEqual(w.relation("france", "england"), "war")
        for bad in ({"factions": {"nobody": {"money": 1}}}, {"regions": {"Alpha_Province": {"colour": 1}}},
                    {"relations": [["england", "france", "friends"]]}, {"armies": {}}):
            with self.assertRaises(ValueError):
                apply_overrides(build_world(self.m2), bad)

    def test_stronger_start_does_better(self):
        war = [["england", "france", "war"]]
        base = run_batch(self.m2, runs=30, turns=40, overrides={"relations": war})
        rich = run_batch(self.m2, runs=30, turns=40, overrides={
            "factions": {"france": {"money": 60000, "kings_purse": 8000}}, "relations": war})

        def france(res):
            return next(r for r in res["factions"] if r["faction"] == "france")
        self.assertGreater(france(rich)["regions_mean"], france(base)["regions_mean"])

    def test_batch(self):
        res = run_batch(self.rex, runs=8, turns=30, seed=100)
        self.assertEqual((res["runs"], res["first_seed"]), (8, 100))
        self.assertEqual(sum(res["stopped"].values()), 8)
        for row in res["factions"]:
            self.assertTrue(0 <= row["survival_rate"] <= 1)
            self.assertTrue(row["regions_min"] <= row["regions_mean"] <= row["regions_max"])
        self.assertAlmostEqual(sum(r["lead_rate"] for r in res["factions"]), 1.0, places=2)
        self.assertEqual(json.dumps(res), json.dumps(run_batch(self.rex, runs=8, turns=30, seed=100)))

    def test_config(self):
        cfg = SimConfig.from_dict({"war_chance": 0.5, "attack_ratio": {"smith": 0.9}})
        self.assertEqual((cfg.war_chance, cfg.attack_ratio["smith"], cfg.attack_ratio["default"]), (0.5, 0.9, 1.3))
        with self.assertRaises(ValueError):
            SimConfig.from_dict({"warchance": 1})
        self.assertEqual(SimConfig.from_dict(SimConfig().to_dict()).to_dict(), SimConfig().to_dict())

    def test_without_a_map(self):
        with tempfile.TemporaryDirectory() as d:
            root = fixtures.make_rex_mod(Path(d) / "m")
            (root / "data/world/maps/base/map_regions.tga").unlink()
            mod = Mod(root)
            with self.assertRaises(ModError):
                simulate(mod, turns=5)
            res = simulate(mod, turns=5, adjacency="complete")
            self.assertTrue(any("every region is treated as next to every other" in s for s in res["assumptions"]))
            res = simulate(mod, turns=5, links=[["Alpha_Province", "Beta_Province"]])
            self.assertTrue(any("supplied by the caller" in s for s in res["assumptions"]))

    def test_real_rex_example(self):
        ref = os.environ.get("TWIT_REFERENCE")
        path = Path(ref) / "hellenic_league" if ref else None
        if not path or not (path / "data").is_dir():
            self.skipTest("set TWIT_REFERENCE to a folder holding the unpacked hellenic_league example")
        res = simulate(Mod(path), turns=40, seed=1, adjacency="complete")
        self.assertEqual(res["game"], "rex")
        self.assertEqual(len(res["ranking"]), 20)
        self.assertGreater(res["event_counts"]["battle"], 0)


if __name__ == "__main__":
    unittest.main()
