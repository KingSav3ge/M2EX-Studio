"""Rome Remastered data: Feral's JSON-like files, the JSON descr_sm_factions.txt, the RR unit lines,
the RR strat model lines, and the catalogue of RR's own files.

The files here are written for these tests in the forms Feral's guides and example mods show
(github.com/FeralInteractive/romeremastered); none is copied from the game."""
from pathlib import Path
import tempfile
import unittest

from twit import actions, rr
from twit.ai import cai
from twit.anim import strat as st
from twit.ex import units as ex_units
from twit.formats import feraljson as fj
from twit.formats import moddata
from twit.formats.text import TextDoc
from twit.mod import Mod
from twit.sim import data as sim_data
from tests import fixtures_full as ff

RR_FACTIONS = """;; Rome Remastered's faction file
"factions":
[
	"romans_julii":
	{
		;;name and description
		"string":      "ROMANS_JULII",
		"description": "ROMANS_JULII_DESCR",
		"culture":   "northern",
		"ethnicity": "caucasian",
		"tags": [ "fgroup_romans", "fgroup_temple_jupiter", ],
		"logos":
		{
			"loading screen icon": "data/ui/faction_icons/julii.tga",
			"standard index":       0,
			"rebel standard index": 25,
			"logo index":       0,
			"rebel logo index": 25,
			"strat symbol model":       "data/models_strat/symbol_julii.CAS",
			"strat rebel symbol model": "data/models_strat/symbol_slaves.CAS",
		},
		"colours": { "primary": [ 150, 50, 50, ], "secondary": [ 255, 255, 255, ], },
		"available in custom battles": true,
		"prefer naval invasions": false,
		"default religion": "roman",
		"allow reproduction": true,
	},
	"gauls":
	{
		"culture":   "barbarian",
		"tags": [ ],
		"horde":
		{
			"horde units": [ "warband swordsmen", "warband swordsmen", ],
			"min horde units": 10,
			"max horde units": 20,
			"min named characters": 2,
			"horde unit disband per settlement": [ 40, 70, 100, ],
		},
		"logos":
		{
			"loading screen icon": "data/ui/faction_icons/gauls.tga",
			"standard index":       1,
			"strat symbol model":       "data/models_strat/symbol_gauls.CAS",
			"strat rebel symbol model": "data/models_strat/symbol_slaves.CAS",
		},
		"prefer naval invasions": true,
	},
	"slave":
	{
		"culture":   "barbarian",
		"logos":
		{
			"loading screen icon": "data/ui/faction_icons/slave.tga",
			"standard index":       2,
			"strat symbol model":       "data/models_strat/symbol_slaves.CAS",
			"strat rebel symbol model": "data/models_strat/symbol_slaves.CAS",
		},
	},
],
"""

RR_CAMPAIGNS = """;; the campaign list
"campaign list":
[
	{
		"menu": "UI_FERAL_LP_CAMPAIGN",
		"title": "UI_FERAL_CAMPAIGN",
		"folder": "imperial_campaign",
		"features": { "loyalty": false, "religion": false, "rebel merchants": true, },
	},
],
"""


class FeralJson(unittest.TestCase):
    def test_comments_trailing_commas_and_bare_members(self):
        d = fj.loads('; a comment\n"a": 1,\n"b": { "c": [ 1, 2, ], "d": "x;y", }, // another\n"e": true,\n')
        self.assertEqual(d["a"], 1)
        self.assertEqual(d["b"]["c"], [1, 2])
        self.assertEqual(d["b"]["d"], "x;y")          # a ; inside a string is text, not a comment
        self.assertIs(d["e"], True)
        self.assertEqual(d.lines["e"], 4)

    def test_members_in_a_list(self):
        d = fj.loads('"factions": [ "huns": { "culture": "hun" }, "goths": {}, ]')
        self.assertEqual(list(d["factions"]), ["huns", "goths"])
        self.assertEqual(d["factions"]["huns"]["culture"], "hun")

    def test_a_plain_object_and_floats(self):
        d = fj.loads('{ "order_income_bonus_multiplier": 0.0025, "torches_max_sun_angle": 265.95 }')
        self.assertAlmostEqual(d["order_income_bonus_multiplier"], 0.0025)

    def test_errors_name_the_line(self):
        with self.assertRaises(fj.FeralJsonError) as e:
            fj.loads('"a":\n{\n  "b": 1\n')
        self.assertEqual(e.exception.line, 2)

    def test_looks_like(self):
        self.assertTrue(fj.looks_like(RR_FACTIONS))
        self.assertFalse(fj.looks_like("; old style\nfaction romans_julii\nculture roman\n"))


class Factions(unittest.TestCase):
    def test_check_reader(self):
        facs = moddata.parse_sm_factions(RR_FACTIONS)
        self.assertEqual([f.name for f in facs], ["romans_julii", "gauls", "slave"])
        j = facs[0]
        self.assertEqual(j.fields["culture"], "northern")
        self.assertEqual(j.fields["symbol"], "data/models_strat/symbol_julii.CAS")
        self.assertEqual(j.fields["standard_index"], "0")
        self.assertEqual(j.fields["tags"], "fgroup_romans fgroup_temple_jupiter")
        self.assertEqual(j.line, 4)

    def test_simulator_reader(self):
        d = sim_data.parse_sm_factions(RR_FACTIONS)
        g = d["gauls"]
        self.assertEqual(g.culture, "barbarian")
        self.assertEqual(g.horde["min_units"], 10)
        self.assertEqual(g.horde["disband_percent_on_settlement_capture"], 40)
        self.assertEqual(g.horde_units, ["warband swordsmen"] * 2)
        self.assertTrue(g.prefers_naval)
        self.assertEqual(d["romans_julii"].religion, "roman")

    def test_faction_order_skips_the_inner_keys(self):
        self.assertEqual(cai.faction_order(RR_FACTIONS), {"romans_julii": 0, "gauls": 1, "slave": 2})


RR_UNIT = """type             roman hastati
dictionary       roman_hastati
category         infantry
class            heavy
voice_type       Heavy_1
voice_indexes    0 1 2
soldier          roman_hastati, 40, 0, 1
attributes       sea_faring, infinite_ammo, general_unit_upgrade "marian_reforms"
stat_health      1, 0
stat_pri         7, 2, pilum, 35, 2, thrown, blade, piercing, spear, 13 ,1
stat_pri_armour  5, 4, 5, metal
stat_mental      6, normal, trained
stat_cost        1, 440, 170, 50, 80, 440
ownership        romans_julii
rebalance_statblock
soldier          roman_hastati, 40, 0, 1
stat_health      1, 0
stat_pri         8, 2, pilum, 35, 2, thrown, blade, piercing, spear, 13 ,1
stat_sec         6, 4, no, 0, 0, melee, simple, piercing, knife, 25 ,1
stat_cost        1, 460, 170, 50, 80, 460
""".replace("\n", "\r\n")


class Units(unittest.TestCase):
    def setUp(self):
        self.us = ex_units.read(TextDoc.new(RR_UNIT.split("\r\n")))

    def test_the_second_stat_block_is_kept_apart(self):
        u = self.us[0]
        self.assertEqual(u.get("stat_pri").value.split(",")[0], "7")
        self.assertEqual([ln.key for ln in u.rebalance][:2], ["soldier", "stat_health"])
        self.assertNotIn('"marian_reforms"', u.attributes)

    def test_rr_reads_its_lines(self):
        f = ex_units.check_units(self.us, "rex", rr=True)
        codes = {x["code"] for x in f}
        self.assertFalse(codes & {"ex.unit_line_unknown", "ex.unit_line_order", "ex.unit_line_rr",
                                  "ex.rebalance_incomplete"}, f)
        self.assertNotIn("infinite_ammo", " ".join(x["message"] for x in f if x["code"] == "ex.attribute_unknown"))

    def test_rex_says_it_stops_there(self):
        f = ex_units.check_units(self.us, "rex")
        rr_lines = [x for x in f if x["code"] == "ex.unit_line_rr"]
        self.assertEqual(len(rr_lines), 2, f)
        self.assertFalse([x for x in f if x["code"] == "ex.unit_line_order"], f)

    def test_reference_readers_read_one_unit(self):
        refs = moddata.parse_unit_refs(RR_UNIT)
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0].missiles, [("pilum", 10)])


RR_STRAT = """ignore_registry
type carthaginian_general
skeleton fs_dagger, fs_swordsman
scale 0.7
pbr_texture spain, data/characters/textures/cg_spain_pbr.tga
model African data/characters/cg_African
model carthage, African data/characters/cg_carthage_African
no_variation model spain, African data/characters/cg_spain_African_no_variation
no_variation model_flexi romans_julii, data/models_strat/cg_nv.cas, max
"""


class StratModels(unittest.TestCase):
    def test_rr_model_lines(self):
        sf = st.parse(TextDoc.new(RR_STRAT.splitlines()), rr=True)
        m = sf.models[0]
        self.assertEqual(m.issues, [])
        got = [(f.kind, f.faction, f.name, f.path, f.no_variation) for f in m.models]
        self.assertEqual(got, [
            ("model", "", "African", "data/characters/cg_African", False),
            ("model", "carthage", "African", "data/characters/cg_carthage_African", False),
            ("model", "spain", "African", "data/characters/cg_spain_African_no_variation", True),
            ("model_flexi", "romans_julii", "Default", "data/models_strat/cg_nv.cas", True)])
        files = st.cas_files(m, lambda p: None)
        self.assertEqual(files[0]["file"], "characters/cg_African_lod0.cas")

    def test_rome_still_needs_indiv_range(self):
        sf = st.parse(TextDoc.new(RR_STRAT.splitlines()))
        self.assertIn("strat.no_indiv_range", [i["code"] for i in sf.models[0].issues])

    def test_rex_is_told_about_rr_lines(self):
        sf = st.parse(TextDoc.new(RR_STRAT.splitlines()))
        self.assertEqual([i["line"] for i in sf.issues if i["code"] == "strat.rr_line"], [5, 8, 9])
        self.assertFalse([f for f in sf.models[0].models if f.no_variation])


class Mods(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = ff.make_rex_mod(Path(self._tmp.name) / "rr")

    def _make_rr(self):
        d = self.root / "data"
        (d / "descr_sm_factions.txt").write_text(RR_FACTIONS.replace("\n", "\r\n"), encoding="cp1252")
        (d / "descr_campaigns.txt").write_text(RR_CAMPAIGNS, encoding="cp1252", newline="\r\n")
        (d / "data_controlled_features.json").write_text('{ "opaque_black_fow": false, }', encoding="cp1252")
        ff.edit(d / "export_descr_unit.txt", "class            heavy\r\n",
                "class            heavy\r\nvoice_type       Heavy_1\r\nvoice_indexes    0 1 2\r\n")

    def test_plain_rome_is_not_rr(self):
        self.assertEqual(rr.signals(Mod(self.root)), [])
        self.assertFalse(Mod(self.root).detect_game()["rome_remastered"])

    def test_detect(self):
        self._make_rr()
        d = Mod(self.root).detect_game()
        self.assertEqual(d["game"], "rex")
        self.assertTrue(d["rome_remastered"])
        self.assertIn("Rome Remastered: descr_sm_factions.txt is JSON", d["reasons"])

    def test_check_reads_the_rr_files(self):
        before = {f["code"] for f in actions.check(self.root, game="rex", limit=0)["findings"]}
        self._make_rr()
        rep = actions.check(self.root, game="rex", limit=0)
        after = {f["code"] for f in rep["findings"]}
        for code in ("factions.none", "factions.rr_unreadable", "strat.faction_unknown", "strat.roster_unknown",
                     "regions.creator_unknown", "ex.unit_line_unknown", "ex.unit_line_rr",
                     "factions.field_missing"):
            self.assertNotIn(code, after, [f for f in rep["findings"] if f["code"] == code])
        self.assertLessEqual(after - before, {"factions.asset_missing"}, rep["findings"])

    def test_a_broken_json_file_says_where(self):
        self._make_rr()
        p = self.root / "data" / "descr_sm_factions.txt"
        p.write_text(RR_FACTIONS.replace('"culture":   "barbarian",\n\t\t"tags"', '"culture"   "barbarian",\n\t\t"tags"', 1))
        rep = actions.check(self.root, game="rex", only=["factions"], limit=0)
        f = [x for x in rep["findings"] if x["code"] == "factions.rr_unreadable"]
        self.assertEqual(len(f), 1, rep["findings"])
        self.assertTrue(f[0].get("line"))

    def test_scripts_in_rr_data_read_as_rr(self):
        camp = self.root / "data" / "world" / "maps" / "campaign" / "imperial_campaign"
        script = camp / "campaign_script.txt"
        script.write_text("script\nconsole_command toggle_fow\nend_script\n", encoding="cp1252")
        self.assertFalse(rr.script_in_rr(script))
        self.assertEqual(actions.script_convert_file(script, game="rex")["from"], "rtw-text")
        self._make_rr()
        self.assertTrue(rr.script_in_rr(script))
        self.assertEqual(actions.script_convert_file(script, game="rex")["from"], "rr-text")

    def test_files(self):
        cat = actions.files_catalogue("rr", "data_controlled")
        self.assertEqual([r["file"] for r in cat["files"]],
                         ["data_controlled_features.json", "data_controlled_variables.json"])
        self.assertTrue(all("rr" in r["games"] for r in cat["files"]))
        self.assertIn("rr", [r for r in actions.files_catalogue("rr", "descr_strat.txt")["files"]][0]["games"])
        self._make_rr()
        fm = actions.files_mod(self.root)
        self.assertTrue(fm["rome_remastered"])
        names = {o["file"] for o in fm["overrides"]}
        self.assertTrue({"descr_campaigns.txt", "data_controlled_features.json"} <= names, fm)
        self.assertFalse([u for u in fm["not_read_by_the_engine"] if u["file"] == "descr_campaigns.txt"])


if __name__ == "__main__":
    unittest.main()
