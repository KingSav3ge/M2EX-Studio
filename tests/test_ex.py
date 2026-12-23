"""What M2EX and REX added (twit/ex): the engine catalogue, switch files, the new unit lines, REX's
senates, event counters and pools, and the current script API. On files written here; DLVA's live
mod is read too when TWIT_DLVA_MOD names its folder (the one with data inside)."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from twit import actions, cli
from twit.ex import counters, scan, scriptapi, senate, switches, units
from twit.formats.text import TextDoc
from twit.mcp import server
from . import fixtures_full as ff

KNIGHT = """type             Mailed Knights
dictionary       Mailed_Knights      ; Mailed Knights
category         cavalry
class            heavy
voice_type       Heavy
soldier          Mailed_Knights, 32, 0, 1
officer          captain_a
mount            heavy horse
attributes       sea_faring, hardy, can_withdraw, knight
formation        1.6, 3.4, 3, 6, 3, square
stat_health      1, 0
stat_pri         10, 11, no, 0, 0, melee, melee_blade, piercing, spear, 25, 1.5
stat_pri_attr    no
stat_sec         0, 0, no, 0, 0, no, melee_simple, blunt, none, 25, 1
stat_sec_attr    no
stat_pri_armour  7, 16, 5, metal
stat_sec_armour  0, 0, flesh
stat_heat        5
stat_ground      0, -3, -8, 2
stat_mental      14, disciplined, trained
stat_charge_dist 45
stat_fire_delay  0
stat_food        60, 300
stat_cost        1, 2370, 356, 120, 95, 790, 4, 170
armour_ug_levels 0, 1, 2
armour_ug_models Mailed_Knights, Mailed_Knights_ug1, Mailed_Knights_ug2
ownership        england, france
recruit_priority_offset    10

type             Spearmen
dictionary       Spearmen
category         infantry
class            spearmen
voice_type       Light
soldier          spearmen, 60, 0, 1
attributes       sea_faring, very_hardy, start_skirmishing, hide_forrest
formation        1, 1, 2, 2, 4, square
stat_health      1, 0
stat_pri         5, 2, no, 0, 0, melee, melee_simple, piercing, spear, 25, 1
stat_pri_attr    no
stat_sec         0, 0, no, 0, 0, no, melee_simple, blunt, none, 25, 1
stat_sec_attr    no
stat_pri_armour  3, 4, 0, metal
stat_sec_armour  0, 0, flesh
stat_heat        1
stat_ground      0, 0, 0, 0
spacing_factor   0.5
stat_mental      5, normal, untrained
stat_charge_dist 30
stat_fire_delay  0
stat_food        60, 300
stat_cost        1, 400, 150, 30, 40, 400, 4, 100
ownership        england
"""

SENATE = """; a test senate file
settings
{
    eagle_chance            50
    demand_suicide          maybe
    probability_of_random_mission 3
}

senate roman_senate
{
    superfactions           romans_senate
    superfaction_mode       sometimes
    offices
    {
        office Quaestor
        {
            rank            10
            quantity        1
            duration        8
        }
        office Tribune
        {
            slot            tribune
            rank            10
            requires_tenure Legate
            requires_event  tribunes_return
        }
    }
    unit_rewards
    {
        triarii
        {
            roman triarii
        }
    }
    reward_pools
    {
        r1  minor_reward  free_bread
        p1  senate_displeasure
    }
}
"""

API = """class Campaign {
    // integer (read-only) - The turn.
    turnNumber = null,
}

::game <- {
    // Read an event counter.
    // @param name : string
    // @return integer
    function eventCounter(name) {}
    // @param name : string
    // @param value : integer
    function setEventCounter(name, value) {}
}

// Event registration.
::events <- {
    // Registers a handler.
    function on(name, handler) {}
    // Event: Engine trigger event.
    // FactionTurnStart
    // Event: Engine trigger event.
    // SettlementTurnEnd
}
"""

LUA = """---@meta

--- Event: Engine trigger event.
---@type fun()
onFactionTurnStart = nil

---@class M2TW
local M2TW = {}

--- Count of things.
---@return integer
function M2TW.count() end
"""


def _mod(tmp, game="m2ex"):
    root = Path(tmp) / "mod"
    (ff.make_m2ex_mod if game == "m2ex" else ff.make_rex_mod)(root)
    return root


class Catalogue(unittest.TestCase):
    def test_shipped_catalogue(self):
        cat = scan.load()
        sw = cat["switches"]
        self.assertIn("faction_unlock", sw["descr_caps_ex.txt"])
        self.assertEqual(sw["descr_caps_ex.txt"]["faction_unlock"]["options"], ["all", "locked"])
        self.assertEqual(sw["descr_ex.txt"]["unit_replenish_rate"]["max"], 100)
        self.assertEqual(sw["descr_ex.txt"]["bribe_armies"]["bool_rule"], "only_true_enables")
        self.assertEqual(sw["descr_ex.txt"]["lens_flare"]["games"], ["rex"])
        self.assertEqual(sw["descr_ex.txt"]["cloth_max"]["type"], "retired")
        edu = cat["edu"]["m2ex"]
        self.assertIn("can_dismount", edu["attributes"])
        self.assertIn("hardy", edu["attributes"])
        self.assertLess(edu["line_order"].index("attributes"), edu["line_order"].index("dismount_model"))
        self.assertLess(edu["line_order"].index("dismount_model"), edu["line_order"].index("formation"))
        self.assertEqual(edu["spacing_counts"], {"status_spacing": 8, "fatigue_spacing": 6, "morale_spacing": 7})
        self.assertIn("naval_recruitment_slots", cat["capabilities"]["rex"])
        self.assertIn("pope_approval", cat["capabilities"]["m2ex"])

    def test_scan_a_parser(self):
        cpp = """
void DESCR_CAPS::parse() {
    while (!parser.eof()) {
        if (parser.word_is("color_mode")) {
            parser.next_word();
            if (parser.word_is("bright")) {
                g_a = 1;
            }
            else if (parser.word_is("dark")) {
                g_a = 2;
            }
            parser.next_line();
        }
        else if (parser.word_is("count_limit")) {
            parser.next_word();
            g_b = CLAMPED(parser.get_int(), 1, 9);
            parser.next_line();
        }
#ifdef RTW
        else if (parser.word_is("rome_only")) {
            parser.next_word();
            g_c = parser.word_is("true");
            parser.next_line();
        }
#endif
        // Retired: the old budget keys keep loading quietly.
        else if (parser.word_is("old_budget")) {
            parser.next_line();
        }
    }
}
"""
        keys = scan.scan_parser(cpp, {})
        self.assertEqual(keys["color_mode"]["options"], ["bright", "dark"])
        self.assertEqual((keys["count_limit"]["min"], keys["count_limit"]["max"]), (1, 9))
        self.assertEqual(keys["rome_only"]["games"], ["rex"])
        self.assertEqual(keys["rome_only"]["type"], "bool")
        self.assertEqual(keys["old_budget"]["type"], "retired")


class Switches(unittest.TestCase):
    CAPS = ("; caps\r\nfaction_unlock earned\r\nbribe_armies true\r\nsea_trade_max_mpp 3\r\n"
            "max_battle_teams 1\r\n; the shroud\r\n;fog_of_war_shroud black\r\n")

    def test_check(self):
        f = switches.check_text("descr_caps_ex.txt", self.CAPS, "m2ex")
        codes = {x["code"] for x in f}
        self.assertIn("ex.switch_value", codes)                  # earned
        self.assertIn("ex.switch_documented_not_read", codes)
        self.assertIn("ex.switch_wrong_file", codes)             # bribe_armies is descr_ex's
        self.assertIn("ex.switch_unknown", codes)                # typo
        self.assertIn("ex.switch_value_changed", codes)          # clamped to 2
        self.assertTrue(any("sea_trade_max_mp" in x["message"] for x in f))
        ex = switches.check_text("descr_ex.txt", "bribe_armies yes\r\nlens_flare true\r\nunit_flash_intensity 80\r\n",
                                 "m2ex")
        msgs = " ".join(x["message"] for x in ex)
        self.assertIn("means false", msgs)
        self.assertIn("read only by REX", msgs)
        self.assertIn("highlight_alpha", msgs)

    def test_effective(self):
        sp = switches.specs("descr_ex.txt", "m2ex")
        self.assertEqual(switches.effective("150", sp["unit_replenish_rate"])[1], "100")
        self.assertEqual(switches.effective("yes", sp["siege_surrender"])[:2], (False, "false"))

    def test_edit_keeps_the_file(self):
        doc = TextDoc.decode(self.CAPS.encode("latin-1"))
        said = switches.set_values(doc, "descr_caps_ex.txt", "m2ex",
                                   {"faction_unlock": "locked", "fog_of_war_shroud": "cloudy",
                                    "building_dismantle": "timed", "max_battle_teams": None})
        t = doc.text
        self.assertIn("faction_unlock locked\r\n", t)
        self.assertIn("fog_of_war_shroud cloudy\r\n", t)       # uncommented in place
        self.assertTrue(t.rstrip().endswith("building_dismantle timed"))
        self.assertIn(";max_battle_teams 1", t)
        self.assertIn("; the shroud", t)
        self.assertEqual(len(said), 4)
        with self.assertRaises(ValueError):
            switches.set_values(doc, "descr_caps_ex.txt", "m2ex", {"faction_unlock": "earned"})
        with self.assertRaises(ValueError):
            switches.set_values(doc, "descr_caps_ex.txt", "m2ex", {"unit_replenish_rate": "5"})

    def test_actions_plan_and_save(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _mod(tmp)
            r = actions.ex_switch_set(str(root), {"siege_surrender": "true", "building_downgrade": "disabled"})
            files = sorted(c["file"] for c in r["plan"]["changes"])
            self.assertEqual(files, ["data/descr_caps_ex.txt", "data/descr_ex.txt"])
            self.assertFalse((root / "data" / "descr_ex.txt").exists())
            r = actions.ex_switch_set(str(root), {"siege_surrender": "true"}, do_save=True)
            self.assertTrue(r["saved"])
            text = (root / "data" / "descr_ex.txt").read_text("latin-1")
            self.assertIn("\nsiege_surrender true", text.replace("\r", ""))
            show = actions.ex_switches(str(root), "descr_ex.txt", set_only=True)
            row = next(x for x in show["settings"] if x["key"] == "siege_surrender")
            self.assertEqual(row["engine_uses"], "true")
            actions.undo(str(root), r["history_entry"])
            self.assertFalse((root / "data" / "descr_ex.txt").exists())


class Units(unittest.TestCase):
    def doc(self):
        return TextDoc.decode(KNIGHT.replace("\n", "\r\n").encode("latin-1"))

    def test_read_and_check(self):
        us = units.read(self.doc())
        self.assertEqual([u.name for u in us], ["Mailed Knights", "Spearmen"])
        f = units.check_units(us, "m2ex", None, {u.name for u in us})
        codes = [x["code"] for x in f]
        self.assertIn("ex.unit_line_order", codes)               # spacing_factor before stat_mental
        typos = [x["message"] for x in f if x["code"] == "ex.attribute_typo"]
        self.assertTrue(any("hide_forrest" in m for m in typos))  # a slip for hide_forest
        # 0.8.1: start_skirmishing is the opposite of start_not_skirmishing, not a slip for it
        self.assertFalse(any("start_skirmishing" in m for m in typos))
        self.assertIn("ex.attribute_unknown", codes)             # knight (the mod's own)
        self.assertNotIn("ex.unit_line_missing", codes)

    def test_edit(self):
        doc = self.doc()
        said = units.apply_ops(doc, [
            {"op": "dismount", "unit": "Mailed Knights", "model": "dismounted_knights", "attack": [10, 4],
             "armour": [7, 5, 4]},
            {"op": "spacing", "unit": "Mailed Knights", "spacing_factor": 0.6},
            {"op": "replenish", "unit": "Mailed Knights", "rate": 5},
            {"op": "soldiers", "unit": "Mailed Knights", "default": ["mk_a", "mk_b"]},
        ], "m2ex")
        self.assertEqual(len(said), 7)
        us = units.read(doc)
        u = us[0]
        self.assertIn("can_dismount", u.attributes)
        self.assertEqual(u.soldiers_block["skeleton"], "Mailed_Knights")
        self.assertEqual(u.soldiers_block["default"], ["mk_a", "mk_b"])
        self.assertEqual(u.soldiers_block["armour"], {1: ["Mailed_Knights_ug1"], 2: ["Mailed_Knights_ug2"]})
        self.assertIsNone(u.get("armour_ug_models"))
        keys = [ln.key for ln in u.lines]
        self.assertLess(keys.index("attributes"), keys.index("dismount_model"))
        self.assertLess(keys.index("dismount_model"), keys.index("formation"))
        self.assertLess(keys.index("stat_mental"), keys.index("spacing_factor"))
        self.assertEqual(keys[-1], "replenish_rate")
        f = units.check_units([u], "m2ex", {"mailed_knights", "mk_a", "mk_b", "mailed_knights_ug1",
                                            "mailed_knights_ug2"}, {"Mailed Knights", "Spearmen"},
                              mounts={"heavy horse": "horse"})
        self.assertEqual([x["code"] for x in f if x["severity"] in ("error", "fatal")],
                         ["ex.dismount_model_unknown"])
        with self.assertRaises(ValueError):
            units.apply_ops(doc, [{"op": "dismount", "unit": "Spearmen", "model": "x"}], "m2ex")
        with self.assertRaises(ValueError):
            units.apply_ops(doc, [{"op": "set", "unit": "Spearmen", "key": "spacing_factr", "value": 1}], "m2ex")

    def test_soldiers_block_rules(self):
        text = KNIGHT.replace("soldier          Mailed_Knights, 32, 0, 1",
                              "soldiers 32, 0, 1\n{\n    default { a b }\n}")
        us = units.read(TextDoc.decode(text.encode("latin-1")))
        codes = {x["code"] for x in units.check_units(us[:1], "m2ex")}
        self.assertIn("ex.soldiers_no_skeleton", codes)
        self.assertIn("ex.soldiers_and_armour_ug", codes)

    def test_actions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _mod(tmp)
            (root / "data" / "export_descr_unit.txt").write_bytes(KNIGHT.replace("\n", "\r\n").encode("latin-1"))
            r = actions.ex_units(str(root), unit="Mailed Knights")
            self.assertEqual(r["unit"]["name"], "Mailed Knights")
            r = actions.ex_units_edit(str(root), [{"op": "replenish", "unit": "Spearmen", "rate": 3}], do_save=True)
            self.assertTrue(r["saved"])
            self.assertIn("replenish_rate", (root / "data" / "export_descr_unit.txt").read_text("latin-1"))


class Senate(unittest.TestCase):
    def test_parse_check_edit(self):
        doc = TextDoc.decode(SENATE.replace("\n", "\r\n").encode("latin-1"))
        root, problems = senate.parse(doc)
        self.assertEqual(problems, [])
        ov = senate.overview(root)
        self.assertEqual(ov["senates"][0]["superfactions"], "romans_senate")
        self.assertEqual([o["name"] for o in ov["senates"][0]["offices"]], ["Quaestor", "Tribune"])
        f = senate.check(root, problems, factions={"romans_senate"}, superfactions={"romans_senate"},
                         units={"roman triarii"}, event_counters=set())
        codes = {x["code"] for x in f}
        for c in ("senate.setting_value", "senate.setting_ignored", "senate.value", "senate.office_slot",
                  "senate.office_tenure", "senate.office_rank_shared", "senate.pool_entry",
                  "senate.event_never_set"):
            self.assertIn(c, codes)
        said = senate.apply_ops(doc, [
            {"op": "set", "path": ["senate roman_senate"], "key": "superfaction_mode", "value": "active"},
            {"op": "add_senate", "name": "hellenic_senate", "copy_of": "roman_senate", "superfactions": ["macedon"]},
            {"op": "remove_block", "path": ["senate hellenic_senate", "offices", "office Tribune"]},
            {"op": "set", "path": ["settings"], "key": "eagle_chance", "value": 40},
        ])
        self.assertEqual(len(said), 5)
        root, problems = senate.parse(doc)
        self.assertEqual(problems, [])
        hel = [s for s in senate.senates(root) if s.name == "hellenic_senate"][0]
        self.assertEqual(hel.first("superfactions").value, "macedon")
        self.assertEqual([o.name for o in hel.first("offices").find("office")], ["Quaestor"])
        self.assertIn("superfaction_mode       active", doc.text)

    def test_braces(self):
        doc = TextDoc.decode(b"senate x\r\n{\r\n  offices\r\n  {\r\n}\r\n")
        _root, problems = senate.parse(doc)
        self.assertTrue(problems)


class CountersAndPools(unittest.TestCase):
    def test_counters(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _mod(tmp)
            camp = root / "data" / "world" / "maps" / "campaign" / "imperial_campaign"
            (camp / "campaign_script.txt").write_text("set_event_counter reforms_done 1\n", encoding="latin-1")
            edb = root / "data" / "export_descr_buildings.txt"
            ff.edit(edb, "requires factions { england, france, }",
                    "requires factions { england, france, } and event_counter reforms_done 1 "
                    "and event_counter never_happens 1")
            (root / "script").mkdir()
            (root / "script" / "a.nut").write_text('::game.setEventCounter("dyn_" + name, 1)\n', encoding="utf-8")
            ff.edit(edb, "and event_counter never_happens 1", "and event_counter never_happens 1 "
                    "and event_counter dyn_france 1")
            r = actions.ex_counters(str(root))
            self.assertEqual(r["never_set"], ["never_happens"])
            self.assertIn("dyn_france", r["probably_set_by_script"])
            res = actions.check(str(root), None, None, "m2ex", ["ex"], 0)
            self.assertIn("ex.counter_never_set", {f["code"] for f in res["findings"]})

    def test_pools(self):
        text = ('building b\n{\n levels a\n {\n  a requires factions { x, }\n  {\n   capability\n   {\n'
                '    recruit_pool "Spearmen" 1 0.5 0 0\n    recruit "Peasants" 0\n    weapon_bladed 1\n'
                '   }\n  }\n }\n}\n')
        es = counters.pools(text)
        self.assertEqual([e["unit"] for e in es], ["Spearmen", "Peasants"])
        codes = {f["code"] for f in counters.check_pools(es, "m2ex")}
        self.assertEqual(codes, {"ex.pool_cap", "ex.pool_rome_line"})
        self.assertEqual([f["code"] for f in counters.check_capabilities(text, "m2ex")], ["ex.capability_other_game"])
        self.assertEqual(counters.check_capabilities(text, "rex"), [])


class ScriptApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.environ.get("TWIT_HOME")
        os.environ["TWIT_HOME"] = str(Path(self.tmp.name) / "home")
        eng = Path(self.tmp.name) / "engine" / "docs" / "scripting" / "generated"
        for sub in ("m2", "rtw"):
            (eng / sub).mkdir(parents=True)
            (eng / sub / "api.d.nut").write_text(API, encoding="utf-8")
            (eng / sub / "eop.lua").write_text(LUA, encoding="utf-8")
        self.engine = str(Path(self.tmp.name) / "engine")

    def tearDown(self):
        if self.old is None:
            os.environ.pop("TWIT_HOME", None)
        else:
            os.environ["TWIT_HOME"] = self.old
        self.tmp.cleanup()

    def test_sync_search_check(self):
        dry = actions.ex_api_sync(self.engine)
        self.assertFalse(dry["saved"])
        self.assertEqual(len(dry["files"]), 4)
        actions.ex_api_sync(self.engine, do_save=True)
        s = actions.ex_api("", "m2ex")
        self.assertEqual(s["squirrel"]["events"], 2)
        self.assertEqual(s["lua"]["events"], 1)
        ev = actions.ex_api_events("rex", "squirrel")
        self.assertEqual(ev["names"], ["FactionTurnStart", "SettlementTurnEnd"])
        hits = actions.ex_api("eventCounter", "m2ex")
        self.assertTrue(hits["squirrel"]["items"])
        nut = ('::events.on("FactionTurnStart", function(e) {})\n::events.on("FactionTurnStartt", function(e) {})\n'
               'local x = "events.on(\\"Nope\\")"\n::game.eventCounterr("a")\n::game.eventCounter("a")\n'
               '::game.myOwn <- 1\n::game.myOwn\n')
        f = scriptapi.check_squirrel(nut, "m2ex")
        self.assertEqual([(x["line"], x["code"]) for x in f], [(2, "script.event_unknown"),
                                                                (4, "script.member_unknown")])
        lua = scriptapi.check_lua("function onFactionTurnStart(e) end\nfunction onFactionTurnStrat(e) end\n", "m2ex")
        self.assertEqual([x["line"] for x in lua], [2])


class Surfaces(unittest.TestCase):
    def test_cli_and_mcp(self):
        p = cli.build_parser()
        a = p.parse_args(["ex", "switches", "x", "--file", "descr_ex.txt"])
        self.assertEqual(a.ex_cmd, "switches")
        for name in ("twit_ex_switches", "twit_ex_switch_set", "twit_ex_units", "twit_ex_units_edit",
                     "twit_ex_senate", "twit_ex_senate_edit", "twit_ex_counters", "twit_ex_pools", "twit_ex_api",
                     "twit_ex_api_events", "twit_ex_api_sync", "twit_ex_script_check", "twit_ex_catalogue",
                     "twit_ex_switch_new"):
            self.assertIn(name, server.TOOLS)
        with tempfile.TemporaryDirectory() as tmp:
            root = _mod(tmp, "rex")
            r = server.TOOLS["twit_ex_switches"][2]({"mod": str(root), "file": "descr_ex.txt"})
            keys = {x["key"] for x in r["settings"]}
            self.assertIn("lens_flare", keys)                    # REX only
            self.assertIn("age_of_manhood", keys)
            r = server.TOOLS["twit_ex_senate_edit"][2]({"mod": str(root), "ops": [
                {"op": "add_senate", "name": "gaul_council", "superfactions": ["gauls"]}]})
            self.assertEqual(r["plan"]["changes"][0]["file"], "data/descr_senate_ex.txt")


@unittest.skipUnless(os.environ.get("TWIT_DLVA_MOD"), "set TWIT_DLVA_MOD to DLVA's live-mod folder")
class Dlva(unittest.TestCase):
    def test_reads_dlva(self):
        mod = os.environ["TWIT_DLVA_MOD"]
        r = actions.ex_units(mod, game="m2ex", limit=0)
        self.assertGreater(r["summary"]["units"], 500)
        self.assertEqual(r["finding_counts"]["error"], 0)
        s = actions.ex_switches(mod, "descr_caps_ex.txt", game="m2ex")
        self.assertEqual([f for f in s["findings"] if f["severity"] == "error"], [])
