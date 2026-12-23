"""The simulator's 0.6 parts: the files they read and what each part does."""
import copy
import json
import os
from pathlib import Path
import tempfile
import time
import unittest

from twit.formats.strat import parse_strat
from twit.formats.text import read_text
from twit.mod import Mod
from twit.sim import SimConfig, Simulation, build_world, run_batch, simulate
from twit.sim import data as D
from twit.sim.engine import apply_overrides

from . import fixtures, fixtures_sim
from .test_sim import tree_hash


def sim_for(mod, seed=0, cfg=None, overrides=None):
    w = build_world(mod, cfg=cfg)
    apply_overrides(w, overrides)
    s = Simulation(w, cfg, seed)
    s.setup()
    return w, s


class ReaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = fixtures_sim.make_m2ex_sim_mod(Path(cls.tmp.name) / "m2")
        cls.data = cls.root / "data"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_sm_factions(self):
        info = D.parse_sm_factions(read_text(self.data / "descr_sm_factions.txt"))
        self.assertEqual(info["england"].religion, "catholic")
        self.assertTrue(info["england"].prefers_naval)
        self.assertEqual(info["papal_states"].special, "papal_faction")
        self.assertEqual(info["mongols"].attributes, {"spawned_on_event": ""})
        self.assertEqual(info["barons"].attributes, {"shadowing": "england"})
        self.assertEqual(info["mongols"].horde["min_units"], 4)
        self.assertEqual(info["mongols"].horde_units, ["Peasants"])

    def test_religions_and_db(self):
        self.assertEqual(D.parse_religions(read_text(self.data / "descr_religions.txt")),
                         ["catholic", "orthodox", "pagan", "heretic"])
        self.assertEqual(D.parse_region_religions("religions { catholic 30 orthodox 10 }"),
                         {"catholic": 0.75, "orthodox": 0.25})
        db = D.parse_campaign_db(read_text(self.data / "descr_campaign_db.xml"))
        self.assertEqual(db["family_tree.max_age"], 80)
        self.assertEqual(db["religion.owner_conversion_default_rate"], 0.03)
        self.assertEqual(D.parse_campaign_db("not xml"), {})

    def test_traits(self):
        traits = D.parse_traits(read_text(self.data / "export_descr_character_traits.txt"))
        self.assertEqual(traits["goodcommander"].effects(0), {})
        self.assertEqual(traits["goodcommander"].effects(1), {"command": 2})
        self.assertEqual(traits["goodcommander"].effects(5), {"command": 4, "loyalty": 1})
        self.assertNotIn("t1", traits)          # triggers are not traits
        self.assertEqual(D.parse_character_traits("GoodCommander 3 , BattleDread 1"),
                         {"goodcommander": 3, "battledread": 1})

    def test_buildings(self):
        chains = D.parse_buildings(read_text(self.data / "export_descr_buildings.txt"))
        core = chains["core_building"]
        self.assertEqual([(lv.name, lv.kind, lv.cost, lv.turns, lv.settlement_min) for lv in core.levels],
                         [("wooden_pallisade", "city", 800, 2, "village"), ("wooden_wall", "city", 1600, 3, "town")])
        recruits = [c for c in core.levels[0].caps if c.key == "recruit"]
        self.assertEqual(recruits[0].target, "Peasants")
        self.assertEqual(recruits[0].pool, (1.0, 0.5, 3.0))
        agents = [(c.target, c.requires) for c in core.levels[0].caps if c.key == "agent"]
        self.assertEqual(agents[1], ("diplomat", ""))
        self.assertIn("england", agents[0][1])
        self.assertEqual(chains["temple_catholic"].levels[1].caps[-1].key, "pope_approval")
        ok, read = D.requirement_holds("factions { england, }", "england", "northern_european", set(), {}, set())
        self.assertEqual((ok, read), (True, True))
        ok, read = D.requirement_holds("factions { northern_european, }", "france", "northern_european", set(), {}, set())
        self.assertTrue(ok)
        ok, read = D.requirement_holds("factions { england, } and event_counter holy_war 1", "england", "", set(), {}, set())
        self.assertEqual((ok, read), (False, False))
        ok, _ = D.requirement_holds("hidden_resource rome and not region_religion catholic 50", "x", "", {"rome"},
                                    {"catholic": 0.4}, set())
        self.assertTrue(ok)

    def test_mercenaries_missions_caps(self):
        pools = D.parse_mercenaries(read_text(self.data / "world/maps/campaign/imperial_campaign/descr_mercenaries.txt"))
        self.assertEqual(len(pools), 1)
        self.assertEqual(len(pools[0].regions), 4)
        knights = pools[0].units[1]
        self.assertEqual((knights.unit, knights.cost, knights.max, knights.end_year, knights.religions),
                         ("Feudal Knights", 900, 1, 1200, ["catholic"]))
        self.assertEqual(pools[0].units[2].events, ["gunpowder_discovered"])
        self.assertEqual(D.parse_mission_money(read_text(self.data / "descr_missions.txt")), [2500])
        caps = D.parse_caps(read_text(self.data / "descr_caps_ex.txt"))
        self.assertTrue(D.truthy(caps["outside_family_succession"]))

    def test_script(self):
        sc = D.parse_campaign_script(read_text(self.data / "world/maps/campaign/imperial_campaign/campaign_script.txt"))
        self.assertEqual([(a.kind, a.faction) for a in sc.start], [("personality", "france")])
        self.assertEqual(len(sc.monitors), 2)
        money, spawn = sc.monitors
        self.assertEqual((money.faction, money.turn_op, money.turn, money.once), ("england", "=", 2, True))
        self.assertEqual((money.actions[0].kind, money.actions[0].faction, money.actions[0].amount),
                         ("money", "england", 7777))
        act = spawn.actions[0]
        self.assertEqual((act.kind, act.faction, act.x, act.y, len(act.units)), ("spawn_army", "mongols", 14, 4, 4))
        self.assertEqual(sc.player_only, 2)
        odd = D.parse_campaign_script("monitor_event FactionTurnStart FactionType england\n and I_CompareCounter x = 1\n"
                                      " add_money 5\nend_monitor\n")
        self.assertEqual((len(odd.monitors), odd.not_understood), (0, 1))

    def test_strat_additions(self):
        c = parse_strat(read_text(self.data / "world/maps/campaign/imperial_campaign/descr_strat.txt"))
        eng = c.faction("england")
        self.assertEqual([(r.name, r.alive) for r in eng.records],
                         [("Matilda", True), ("Henry", True), ("Old Godwin", False)])
        self.assertEqual(eng.relatives, [["William", "Matilda", "Robert", "Henry"]])
        self.assertEqual([(f.x, f.y, f.kind, f.faction) for f in c.forts], [(7, 3, "wooden_fort", "france")])
        self.assertEqual(c.faction("france").characters[3].kind, "priest")
        c2 = parse_strat("faction a, x y\nfaction b, x y\nfaction_relationships a, protectorate_of b\n")
        self.assertEqual(c2.vassals, {"a": "b"})
        self.assertEqual(c2.relations[("a", "b")], "allied")


class WorldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.m2 = Mod(fixtures_sim.make_m2ex_sim_mod(Path(cls.tmp.name) / "m2"))
        cls.rex = Mod(fixtures_sim.make_rex_sim_mod(Path(cls.tmp.name) / "rex"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_world_parts(self):
        w = build_world(self.m2)
        self.assertEqual(w.parts["senate"], "off: Medieval II has no senate")
        self.assertTrue(all(v == "on" for k, v in w.parts.items() if k not in ("senate", "cai", "cai_scale")))
        self.assertEqual(w.parts["cai_scale"], "off")                                  # off by default
        self.assertTrue(w.parts["cai"].startswith("off: no descr_campaign_ai_db_ex.xml"))   # the fixture has none
        chars = {c.name: c for c in w.characters.values()}
        self.assertNotIn("Old Godwin", chars)                     # dead records stay dead
        self.assertEqual((chars["William"].role, chars["William"].kind), ("leader", "family"))
        self.assertEqual(chars["William"].attrs, {"command": 4, "loyalty": 1, "management": 2})
        self.assertEqual(chars["Matilda"].spouse, chars["William"].id)
        self.assertEqual(chars["Henry"].father, chars["William"].id)
        self.assertIsNone(chars["Henry"].region)                    # a child, at court
        self.assertEqual(chars["Ralph"].kind, "spy")
        self.assertEqual(chars["Ranulf"].region, "Alpha_Province")
        self.assertEqual(w.regions["Delta_Province"].religions, {"catholic": 0.1, "orthodox": 0.9})
        self.assertEqual(w.regions["Beta_Province"].fort, "france")
        self.assertEqual(w.regions["Alpha_Province"].named, {"core_building": 0})
        self.assertEqual(w.pope, "papal_states")
        self.assertEqual((w.factions["england"].papal, w.factions["france"].papal), (0.7, 0.3))
        self.assertEqual([(f.faction, len(f.ships)) for f in w.fleets], [("france", 1)])
        self.assertIn("Beta_Province", w.regions["Alpha_Province"].sea_neighbours)
        self.assertEqual(w.mission_reward, 2500)

    def test_parts_switched_off(self):
        cfg = SimConfig.from_dict({"parts": {k: False for k in SimConfig().parts}})
        w = build_world(self.m2, cfg=cfg)
        self.assertTrue(all(v.startswith("off") for v in w.parts.values()))
        res = simulate(self.m2, turns=20, seed=1, cfg=cfg)
        old = {"recruit", "battle", "conquest", "upgrade", "war", "peace", "eliminated", "disband"}
        self.assertLessEqual(set(res["event_counts"]), old)
        with self.assertRaises(ValueError):
            SimConfig.from_dict({"parts": {"dragons": True}})

    def test_same_seed_same_campaign(self):
        for mod in (self.m2, self.rex):
            one = simulate(mod, turns=40, seed=5, timeline=True)
            two = simulate(mod, turns=40, seed=5, timeline=True)
            self.assertEqual(json.dumps(one), json.dumps(two))

    def test_mod_is_not_touched(self):
        before = tree_hash(self.m2.root)
        simulate(self.m2, turns=30, seed=2)
        run_batch(self.m2, runs=3, turns=15)
        self.assertEqual(tree_hash(self.m2.root), before)

    def test_holds_together(self):
        for mod in (self.m2, self.rex):
            for seed in range(10):
                w = build_world(mod)
                s = Simulation(w, seed=seed)
                s.run(50)
                for r in w.regions.values():
                    self.assertIn(r.owner, w.factions)
                    self.assertIn(r.name, s.owners[r.owner])
                    for name, stack in r.forces.items():
                        self.assertTrue(stack)
                    for name, lst in r.chars.items():
                        for c in lst:
                            self.assertTrue(c.alive)
                            self.assertEqual(c.region, r.name)
                    if r.religions:
                        self.assertAlmostEqual(sum(r.religions.values()), 1.0, places=6)
                for f in w.factions.values():
                    if not f.alive:
                        self.assertEqual(s.owned(f.name), [])
                        self.assertEqual([c for c in s.members(f.name) if c.region], [])
                    elif f.has_family and f.name != w.rebels and s.owned(f.name):
                        roles = [c.role for c in s.members(f.name)]
                        self.assertEqual(roles.count("leader"), 1, (f.name, seed))


class PartTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.m2 = Mod(fixtures_sim.make_m2ex_sim_mod(Path(cls.tmp.name) / "m2"))
        cls.rex = Mod(fixtures_sim.make_rex_sim_mod(Path(cls.tmp.name) / "rex"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_script_runs_its_safe_part(self):
        res = simulate(self.m2, turns=6, seed=1)
        script = [e for e in res["events"] if e["type"] == "script"]
        self.assertEqual(script[0]["value"], "aggressive napoleon")
        money = [e for e in script if e["action"] == "money"]
        self.assertEqual([(e["turn"], e["faction"], e["amount"]) for e in money], [(3, "england", 7777)])
        self.assertTrue(any(e["type"] == "emerged" and e["faction"] == "mongols" for e in res["events"]))
        self.assertTrue(any("campaign script: 2 monitors" in a for a in res["assumptions"]))

    def test_family_succession(self):
        w, s = sim_for(self.m2)
        eng = w.factions["england"]
        william = next(c for c in s.members("england") if c.name == "William")
        robert = next(c for c in s.members("england") if c.name == "Robert")
        s.kill(william, "test")
        self.assertEqual(robert.role, "leader")
        heir = [c for c in s.members("england") if c.role == "heir"]
        self.assertEqual([c.name for c in heir], ["Henry"])
        # the whole family dies: with outside_family_succession on, a general takes the crown
        for c in [c for c in s.members("england") if c.family]:
            s.kill(c, "test")
        self.assertTrue(eng.alive)
        ranulf = next(c for c in s.members("england") if c.name == "Ranulf")
        self.assertEqual((ranulf.role, ranulf.kind), ("leader", "family"))
        self.assertTrue(any(e["type"] == "new_house" for e in s.events))

    def test_family_dies_out_without_the_switch(self):
        w, s = sim_for(self.m2)
        w.caps.pop("outside_family_succession")
        for c in [c for c in s.members("france") if c.family]:
            s.kill(c, "test")
        self.assertFalse(w.factions["france"].alive)
        self.assertEqual(w.factions["france"].gone, "no family left")
        self.assertEqual(w.regions["Beta_Province"].owner, "slave")

    def test_family_grows(self):
        cfg = SimConfig.from_dict({"war_chance": 0.0})
        res = run_batch(self.m2, runs=4, turns=40, cfg=cfg)
        per = res["events_per_run"]
        self.assertGreater(per.get("birth", 0), 0)
        self.assertGreater(per.get("marriage", 0), 0)

    def test_emergence_on_revolt(self):
        w, s = sim_for(self.m2)
        s.revolt(w.regions["Alpha_Province"], w.factions["england"])
        self.assertEqual(w.regions["Alpha_Province"].owner, "barons")
        self.assertTrue(w.factions["barons"].alive)
        self.assertEqual(w.relation("barons", "england"), "war")
        self.assertTrue(w.regions["Alpha_Province"].forces["barons"])
        # England kept its characters: they went to court with no settlement left to flee to
        self.assertFalse(any(c.region == "Alpha_Province" for c in s.members("england")))

    def test_unrest_and_conversion(self):
        w, s = sim_for(self.m2, overrides={"regions": {"Delta_Province": {"owner": "england"}}})
        s.owners = {}
        for r in w.regions.values():
            s.owners.setdefault(r.owner, set()).add(r.name)
        d = w.regions["Delta_Province"]
        s.order_turn(w.factions["england"])
        self.assertLess(d.order, w.regions["Alpha_Province"].order)    # orthodox people under a Catholic king
        before = d.religions["catholic"]
        for _ in range(5):
            s.order_turn(w.factions["england"])
        self.assertGreater(d.religions["catholic"], before)

    def test_excommunication_and_crusade(self):
        cfg = SimConfig.from_dict({"crusade_chance": 1.0})
        w, s = sim_for(self.m2, cfg=cfg, overrides={"factions": {"france": {"papal_standing": 0.05}}})
        s.turn = 3
        s.pope_turn()
        self.assertTrue(w.factions["france"].excommunicated)
        self.assertTrue(any(e["type"] == "excommunicated" and e["faction"] == "france" for e in s.events))
        self.assertTrue(s.crusade)
        self.assertIn("england", s.crusade["joined"])
        target = w.regions[s.crusade["region"]]
        self.assertTrue(target.owner == "slave" or w.factions[target.owner].excommunicated)
        # attacking a Catholic in good standing, the Pope's lands included, costs standing; rebels don't count
        before = w.factions["england"].papal
        s.papal_battle("england", "slave", True)
        self.assertEqual(before, w.factions["england"].papal)
        s.papal_battle("england", "papal_states", True)
        self.assertAlmostEqual(w.factions["england"].papal, before - s.cfg.papal_war_penalty - s.cfg.papal_capture_penalty)

    def test_buildings_and_pools(self):
        w, s = sim_for(self.m2)
        eng, alpha = w.factions["england"], w.regions["Alpha_Province"]
        roster = s.building_roster(eng, alpha)
        self.assertEqual([u for u, *_ in roster], ["Cog", "Feudal Knights", "Peasants"])
        s.refill_pools(eng, alpha, roster)
        self.assertEqual(alpha.pools["Peasants"], 1.0)
        s.refill_pools(eng, alpha, roster)
        self.assertEqual(alpha.pools["Peasants"], 1.5)
        self.assertEqual(s.cap_sum(alpha, eng, "law_bonus"), 1.0)
        self.assertTrue(s.req_unread)          # the event_counter line can't be tested
        res = simulate(self.m2, turns=20, seed=2)
        self.assertGreater(res["event_counts"].get("built", 0), 0)
        self.assertTrue(any("building requirements" in a for a in res["assumptions"]))

    def test_mercenaries(self):
        cfg = SimConfig.from_dict({"merc_reserve": 0})
        w, s = sim_for(self.m2, cfg=cfg, overrides={"factions": {"england": {"money": 50000}},
                                                     "relations": [["england", "france", "war"]]})
        eng = w.factions["england"]
        eng.income = 10000
        s.hire(eng)
        hired = [u for u in s.faction_units("england") if u.merc]
        self.assertTrue(hired)
        self.assertNotIn("Sergeant Spearmen", [u.type for u in hired])   # needs an event the model doesn't know
        # the debt patch is on: a faction in debt whose income can't pay its army disbands three units at most,
        # mercenaries first, and keeps the last two in a settlement
        eng.money, eng.kings_purse = -100000, 0
        w.unit_upkeep_mult = 50.0
        units = len(s.faction_units("england"))
        s.economy(eng)
        left = s.faction_units("england")
        self.assertEqual(len(left), max(2, units - 3))
        self.assertFalse([u for u in left if u.merc])
        w.caps.pop("ai_disband_when_broke")          # without it the old rule: the dearest go until upkeep fits
        eng.money = -100000
        s.economy(eng)
        self.assertLessEqual(len(s.faction_units("england")), 2)

    def test_fleets(self):
        w, s = sim_for(self.m2)
        s.reset_navies()
        sea = w.fleets[0].sea
        self.assertTrue(s.can_cross("france", sea))
        self.assertFalse(s.can_cross("england", sea))
        # England gets a bigger fleet and a war: the French fleet can't carry an army past it any more
        from twit.sim.world import Fleet
        cog = w.fleets[0].ships[0]
        w.fleets.append(Fleet(id=999, faction="england", sea=sea, ships=[copy.copy(cog) for _ in range(3)]))
        w.relations[("england", "france")] = "war"
        s.reset_navies()
        self.assertFalse(s.can_cross("france", sea))
        cfg = SimConfig.from_dict({"naval_battle_chance": 1.0})
        s.cfg = cfg
        s.naval_round()
        self.assertTrue(any(e["type"] == "sea_battle" for e in s.events))

    def test_agents(self):
        w, s = sim_for(self.m2, overrides={"relations": [["england", "france", "war"]]})
        eng, fra = w.factions["england"], w.factions["france"]
        for _ in range(10):
            s.spied = set()
            s.agents_turn(eng)
        self.assertTrue(any(e["type"] in ("assassination", "death") for e in s.events) or s.spied or
                        not any(c.kind == "spy" for c in s.members("england")))
        before = fra.money
        merchant = s.new_char(fra, "Marco", "merchant", "male", 30.0, "Beta_Province", {"trade": 2})
        s.agents_turn(fra)
        self.assertGreater(fra.money, before - 1)
        self.assertGreater(s.merchant_money["france"], 0)
        self.assertTrue(merchant.alive)
        fra.money = 50000
        agents = len([c for c in s.members("france") if c.kind not in ("family", "general")])
        s.train_agents(fra)          # descr_campaign_db.xml lets a faction train one agent a turn
        self.assertEqual(len([c for c in s.members("france") if c.kind not in ("family", "general")]), agents + 1)

    def test_diplomacy_offers(self):
        res = run_batch(self.m2, runs=6, turns=40, seed=10)
        kinds = set(res["events_per_run"])
        self.assertTrue(kinds & {"trade_rights", "alliance", "peace_offer", "vassal"})

    def test_vassal_annex(self):
        cfg = SimConfig.from_dict({"vassal_annex_turns": 2})
        w, s = sim_for(self.m2, cfg=cfg)
        w.vassals["france"] = "england"
        w.relations[("england", "france")] = "allied"
        fra = w.factions["france"]
        fra.income = 1000
        for t in range(3):
            s.turn = t
            s.offers(fra)
        self.assertFalse(fra.alive)
        self.assertEqual(w.regions["Beta_Province"].owner, "england")

    def test_horde_and_senate_rex(self):
        res = simulate(self.rex, turns=3, seed=4)
        first = [e for e in res["events"] if e["type"] in ("horde", "horde_settles")]
        self.assertEqual(first[0]["type"], "horde")
        self.assertEqual(first[0]["faction"], "gauls")
        self.assertIn("senate", res["parts"])
        cfg = SimConfig.from_dict({"civil_war_regions": 1, "civil_war_share": 0.4})
        w, s = sim_for(self.rex, cfg=cfg)
        s.senate_turn()
        self.assertTrue(w.factions["romans_julii"].civil_war)
        self.assertEqual(w.relation("romans_julii", "romans_senate"), "war")
        w2, s2 = sim_for(self.rex)
        self.assertTrue(s2.senate_keeps_peace("romans_julii", "romans_senate"))

    def test_results_carry_the_parts(self):
        res = simulate(self.m2, turns=10, seed=1)
        self.assertIn("parts", res)
        row = next(r for r in res["ranking"] if r["faction"] == "england")
        for k in ("family", "agents", "ships", "own_religion", "order", "papal_standing"):
            self.assertIn(k, row)
        b = run_batch(self.m2, runs=3, turns=10)
        self.assertIn("family_mean", next(r for r in b["factions"] if r["faction"] == "england"))

    def test_command_line(self):
        import contextlib
        import io
        from twit.cli import main
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["--text", "sim", "run", str(self.m2.root), "--turns", "5", "--without", "fleets,family"])
        self.assertEqual(code, 0)
        text = out.getvalue()
        self.assertIn("fleets (switched off)", text)
        self.assertIn("family", text.split("Not modelled in this run")[1])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["sim", "batch", str(self.m2.root), "--turns", "5", "--runs", "2", "--without", "pope"])
        self.assertEqual(json.loads(out.getvalue())["parts"]["pope"], "off")

    def test_old_fixtures_still_run(self):
        with tempfile.TemporaryDirectory() as d:
            for make in (fixtures.make_m2ex_mod, fixtures.make_rex_mod):
                res = simulate(Mod(make(Path(d) / make.__name__)), turns=20, seed=1)
                self.assertGreater(res["turns_run"], 0)


class RealModTests(unittest.TestCase):
    def test_dlva(self):
        """Ian's Deus Lo Vult: Ascendance, when TWIT_DLVA names its live-mod folder and
        TWIT_DLVA_BASE a folder holding data/world/maps/base/map_regions.tga."""
        mod_dir, base = os.environ.get("TWIT_DLVA"), os.environ.get("TWIT_DLVA_BASE")
        if not mod_dir or not base:
            self.skipTest("set TWIT_DLVA and TWIT_DLVA_BASE to run against Deus Lo Vult: Ascendance")
        mod = Mod(mod_dir, base_data=base)
        t = time.time()
        res = simulate(mod, turns=20, seed=1, events=False)
        self.assertLess(time.time() - t, 120)
        self.assertTrue(all(v.startswith("on") for k, v in res["parts"].items() if k != "senate"))
        for kind in ("birth", "built", "revolt", "ship", "mercenaries", "trade_rights", "script"):
            self.assertGreater(res["event_counts"].get(kind, 0), 0, kind)


if __name__ == "__main__":
    unittest.main()
