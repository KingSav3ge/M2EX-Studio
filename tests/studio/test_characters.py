"""Characters and factions in the campaign, through the strat module and the tab."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from fixtures import add_mod_data, make_mod  # noqa: E402
from twit.studio.check import rules  # noqa: E402
from twit.studio.edit import save  # noqa: E402
from twit.studio.edit.mapdoc import MapDoc  # noqa: E402
from twit.studio.game import strat as S  # noqa: E402


class Characters(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.doc = MapDoc(add_mod_data(make_mod(Path(self.tmp.name))))
        self.st = self.doc.strat

    def tearDown(self):
        self.tmp.cleanup()

    def edit(self, fn):
        with self.doc.step("x"):
            with self.doc.edit_text("strat"):
                fn(self.st)

    def test_spec_round_trip(self):
        c = self.st.characters()[0]
        sp = S.character_spec(self.st, c)
        self.assertEqual((sp.name, sp.kind, sp.age, sp.x, sp.y, sp.units, sp.traits, sp.ancillaries),
                         ("Bob", "general", 30, 4, 20, [("Peasants", 0, 0, 0)], [("GoodCommander", 1)],
                          ["drillmaster"]))
        raw = self.st.doc.encode()
        S.replace_character(self.st, c, sp)
        self.assertEqual(S.character_spec(self.st, self.st.characters()[0]), sp)

    def test_add_edit_remove_character(self):
        self.edit(lambda st: S.add_character(st, "slave", S.CharacterSpec(
            "Alfred", "named character", role="leader", age=40, x=5, y=18,
            traits=[("GoodCommander", 2)], units=[("Knights", 1, 0, 0)])))
        a = [c for c in self.st.characters() if c.name == "Alfred"][0]
        self.assertEqual((a.units, a.traits[0][1:]), (1, ("GoodCommander", 2)))
        self.assertEqual([f for f in rules.run(self.doc).findings if f.rule == "mod.strat_refs"], [])
        sp = S.character_spec(self.st, a)
        sp.units.append(("Peasants", 0, 0, 0))
        self.edit(lambda st: S.replace_character(st, [c for c in st.characters() if c.name == "Alfred"][0], sp))
        self.assertEqual([c for c in self.st.characters() if c.name == "Alfred"][0].units, 2)
        self.edit(lambda st: S.remove_character(st, [c for c in st.characters() if c.name == "Alfred"][0]))
        while self.doc.undo():
            pass
        self.assertTrue(save.plan(self.doc).empty())

    def test_add_and_remove_faction(self):
        self.edit(lambda st: S.add_faction(st, "england", denari=3000))
        self.assertIn("england", S.CampaignSettings(self.st).rosters()["playable"])
        self.edit(lambda st: S.add_character(st, "england", S.CharacterSpec("Harold", x=20, y=18)))
        self.edit(lambda st: st.set_owner("B_Province", "england"))
        self.edit(lambda st: S.CampaignSettings(st).set_relation("slave", "england", "at_war_with"))
        done = []
        self.edit(lambda st: done.extend(S.remove_faction(st, "england", "slave")))
        self.assertIsNone(self.st.faction("england"))
        self.assertEqual(self.st.owner("B_Province"), "slave")
        self.assertNotIn("england", S.CampaignSettings(self.st).rosters()["playable"])
        self.assertEqual(S.CampaignSettings(self.st).relations(), {})

    def test_tab(self):
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from twit.studio.ui.characters import CharactersPanel
        p = CharactersPanel()
        import shiboken6
        self.addCleanup(lambda: (app.processEvents(), shiboken6.delete(p)))        # before the application goes: Qt can crash otherwise
        p.set_doc(self.doc)
        self.assertEqual(p.tree.topLevelItemCount(), 1)
        p.tree.setCurrentItem(p.tree.topLevelItem(0))
        p.move_btn.setChecked(True)
        self.assertTrue(p.map_click(6, 6))
        c = self.st.characters()[0]
        self.assertEqual((c.x, c.y), self.doc.game_xy(6, 6))


if __name__ == "__main__":
    unittest.main()
