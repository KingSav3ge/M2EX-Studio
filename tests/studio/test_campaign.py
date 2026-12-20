"""Campaign settings, faction lists, faction fields and diplomacy."""
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from fixtures import make_mod  # noqa: E402
from twex.studio.edit import save  # noqa: E402
from twex.studio.edit.mapdoc import MapDoc  # noqa: E402
from twex.studio.game.strat import CampaignSettings  # noqa: E402

EXTRA = (b"faction england, balanced caesar\r\nai_label catholic\r\ndenari 5000\r\n\r\n"
         b"faction_standings\tslave,\t0.50\tengland\r\n"
         b"faction_relationships\tslave,\tat_war_with\tengland\r\n")


class Campaign(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = make_mod(Path(self.tmp.name))
        strat = root / "data/world/maps/campaign/imperial_campaign/descr_strat.txt"
        strat.write_bytes(strat.read_bytes() + EXTRA)
        self.doc = MapDoc(root)
        self.cs = CampaignSettings(self.doc.strat)

    def tearDown(self):
        self.tmp.cleanup()

    def test_read(self):
        cs = self.cs
        self.assertEqual(cs.values()["start_date"], "1180 summer")
        self.assertEqual(cs.rosters()["playable"], ["slave"])
        self.assertEqual(cs.faction_fields("england")["denari"], "5000")
        self.assertEqual(cs.standings()[("slave", "england")], 0.5)
        self.assertEqual(cs.relations()[("slave", "england")], "at_war_with")

    def test_edit_and_undo(self):
        d, cs = self.doc, self.cs
        with d.step("settings"):
            with d.edit_text("strat"):
                cs.set_value("timescale", "1.00")
                cs.set_value("brigand_spawn_value", "300")          # not in the file yet
                cs.set_flag("night_battles_enabled", True)
                cs.set_roster("playable", ["slave", "england"])
                cs.set_faction_field("england", "denari", "9000")
                cs.set_faction_field("england", "ai", "trader smith")
                cs.set_standing("england", "slave", -0.25)
                cs.set_relation("slave", "england", "allied_to")
        self.assertEqual(cs.values()["timescale"], "1.00")
        self.assertEqual(cs.values()["brigand_spawn_value"], "300")
        self.assertTrue(cs.flags()["night_battles_enabled"])
        self.assertEqual(cs.rosters()["playable"], ["slave", "england"])
        self.assertEqual(cs.faction_fields("england")["ai"], "trader smith")
        self.assertEqual(cs.standings()[("england", "slave")], -0.25)
        self.assertEqual(cs.relations()[("slave", "england")], "allied_to")
        self.assertEqual(len(d.strat.factions), 2)
        self.assertEqual(len(d.strat.settlements()), 2)
        d.undo()
        self.assertTrue(save.plan(d).empty())

    def test_shared_lines_are_split_not_lost(self):
        cs = self.cs
        doc = self.doc.strat.doc
        doc.append(["faction_relationships\tengland,\tat_war_with\tslave, france, spain"])
        self.doc.strat.parse()
        cs.set_relation("england", "france", None)
        rel = cs.relations()
        self.assertEqual((rel.get(("england", "slave")), rel.get(("england", "france")),
                          rel.get(("england", "spain"))), ("at_war_with", None, "at_war_with"))


if __name__ == "__main__":
    unittest.main()
