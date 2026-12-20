"""Campaign operations and new mods, for both games."""
from pathlib import Path
import tempfile
import unittest

from twex import actions
from twex.mod import ModError

from . import fixtures_full as ff

STRAT = "data/world/maps/campaign/imperial_campaign/descr_strat.txt"


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.m2 = ff.make_m2ex_mod(self.tmp / "m2")
        self.rex = ff.make_rex_mod(self.tmp / "rex")


class Ops(Base):
    def test_dry_run_then_save_changes_only_its_lines(self):
        strat = self.m2 / STRAT
        before = strat.read_bytes()
        ops = [{"op": "faction_field", "faction": "england", "key": "denari", "value": 20000},
               {"op": "set_owner", "region": "Gamma_Province", "faction": "france"},
               {"op": "set_value", "key": "start_date", "value": "1180 summer"}]
        dry = actions.strat_edit(self.m2, ops)
        self.assertFalse(dry["saved"])
        self.assertEqual(len(dry["done"]), 3)
        self.assertEqual(strat.read_bytes(), before)
        done = actions.strat_edit(self.m2, ops, do_save=True)
        self.assertTrue(done["saved"])
        after = strat.read_bytes()
        self.assertIn(b"denari\t20000", after)
        self.assertIn(b"start_date\t1180 summer", after)
        self.assertNotIn(b"\n\n", after.replace(b"\r\n", b""))          # line ends kept
        self.assertTrue(after.startswith(b"; test campaign\r\n"))         # comments kept
        summary = actions.check(self.m2)
        self.assertEqual(summary["counts"]["fatal"], 0, summary["findings"])
        from twex.inspect import campaign_summary
        got = campaign_summary(actions.open_mod(self.m2))
        france = [f for f in got["factions"] if f["faction"] == "france"][0]
        self.assertEqual(france["settlements"], ["Beta_Province", "Gamma_Province"])
        actions.undo(self.m2, done["history_entry"])
        self.assertEqual(strat.read_bytes(), before)

    def test_rex_numbers_and_rosters(self):
        ops = [{"op": "number", "kind": "relationship", "faction": "gauls", "target": "slave", "value": 200},
               {"op": "set_roster", "roster": "playable", "factions": ["romans_julii", "gauls"]},
               {"op": "set_roster", "roster": "unlockable", "factions": []},
               {"op": "settlement_field", "region": "Beta_Province", "key": "population", "value": 4100}]
        done = actions.strat_edit(self.rex, ops, do_save=True)
        self.assertEqual(done["game"], "rex")
        text = (self.rex / STRAT).read_bytes().decode("cp1252")
        self.assertIn("population 4100", text)
        self.assertIn("playable\r\n\tromans_julii\r\n\tgauls\r\nend", text)
        rep = actions.check(self.rex)
        self.assertEqual((rep["counts"]["fatal"], rep["counts"]["error"]), (0, 0), rep["findings"])

    def test_bad_operations_plan_nothing(self):
        before = (self.m2 / STRAT).read_bytes()
        for ops in ([{"op": "fly"}], [{"op": "set_owner", "region": "Nowhere", "faction": "france"}],
                    [{"op": "set_owner", "region": "Gamma_Province", "faction": "milan"}],
                    [{"op": "faction_field", "faction": "england"}], ["set_value"],
                    [{"op": "move_character", "name": "Nobody", "x": 1, "y": 1}]):
            with self.assertRaises(ValueError, msg=str(ops)):
                actions.strat_edit(self.m2, ops, do_save=True)
        self.assertEqual((self.m2 / STRAT).read_bytes(), before)
        self.assertEqual(actions.history(self.m2)["entries"], [])

    def test_characters(self):
        done = actions.strat_edit(self.m2, [{"op": "move_character", "name": "William", "faction": "england", "x": 3, "y": 5},
                                            {"op": "remove_character", "name": "Henri"}], do_save=True)
        text = (self.m2 / STRAT).read_bytes().decode("cp1252")
        self.assertIn("x 3, y 5", text)
        self.assertNotIn("Henri", text)
        self.assertNotIn("Cog", text)
        self.assertEqual(len(done["done"]), 2)

    def test_adopt_copies_the_base_campaign_into_the_mod(self):
        child = self.tmp / "child"
        (child / "data").mkdir(parents=True)
        base_strat = (self.rex / STRAT).read_bytes()
        op = [{"op": "faction_field", "faction": "gauls", "key": "denari", "value": 9000}]
        with self.assertRaises(ModError):
            actions.strat_edit(child, op, base_data=self.rex, game="rex", do_save=True)
        done = actions.strat_edit(child, op, base_data=self.rex, game="rex", adopt=True, do_save=True)
        self.assertEqual(done["file"], STRAT)
        self.assertIn(b"denari\t9000", (child / STRAT).read_bytes())
        self.assertEqual((self.rex / STRAT).read_bytes(), base_strat)

    def test_ops_listed_with_examples(self):
        got = actions.strat_ops()
        self.assertIn("add_faction", got["operations"])
        self.assertEqual(len(got["examples"]), len(got["operations"]))


class NewMod(Base):
    def test_m2ex_mod(self):
        mods = self.tmp / "mods"
        mods.mkdir()
        dry = actions.new_mod(mods, "my_mod", "m2ex")
        self.assertFalse(dry["saved"])
        self.assertFalse((mods / "my_mod").exists())
        done = actions.new_mod(mods, "my_mod", "m2ex", script="hello", do_save=True)
        root = mods / "my_mod"
        self.assertIn(b"mod = mods/my_mod\r\n", (root / "my_mod.cfg").read_bytes())
        self.assertIn(b"@mods\\my_mod\\my_mod.cfg", (root / "my_mod.bat").read_bytes())
        self.assertTrue((root / "script/modules/hello.nut").is_file())
        self.assertIn("M2EX.exe", done["launch"])
        self.assertEqual(actions.open_mod(root).detect_game()["game"] or "m2ex", "m2ex")
        with self.assertRaises(ValueError):
            actions.new_mod(mods, "my_mod", "m2ex", do_save=True)

    def test_rex_mod_from_a_campaign_checks_clean_against_its_base(self):
        done = actions.new_mod(self.tmp, "gaul_wars", "rex", base_data=self.rex, from_campaign="imperial_campaign",
                               script="gw", script_kind="plugin", do_save=True)
        root = self.tmp / "gaul_wars"
        self.assertEqual(done["launch"], "REX.exe -mod:gaul_wars")
        self.assertFalse((root / "gaul_wars.cfg").exists())
        self.assertEqual((root / STRAT).read_bytes(), (self.rex / STRAT).read_bytes())
        self.assertTrue((root / "script/manifest.nut").is_file())
        rep = actions.check(root, base_data=self.rex)
        self.assertEqual(rep["game"], "rex")
        self.assertEqual((rep["counts"]["fatal"], rep["counts"]["error"]), (0, 0), rep["findings"])
        edited = actions.strat_edit(root, [{"op": "faction_field", "faction": "gauls", "key": "denari", "value": 1}],
                                    base_data=self.rex, do_save=True)
        self.assertTrue(edited["saved"])

    def test_refusals(self):
        for name in ("has space", "", "../up", "a/b"):
            with self.assertRaises(ValueError):
                actions.new_mod(self.tmp, name, "rex")
        with self.assertRaises(ValueError):
            actions.new_mod(self.tmp, "x", "rex", from_campaign="imperial_campaign")
        with self.assertRaises(ModError):
            actions.new_mod(self.tmp, "x", "rex", base_data=self.rex, from_campaign="nope")
        with self.assertRaises(ValueError):
            actions.new_mod(self.tmp, "x", "shogun")


if __name__ == "__main__":
    unittest.main()
