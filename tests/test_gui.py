"""The window, without a screen. Skipped when PySide6 isn't installed."""
import json
import os
from pathlib import Path
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtWidgets import QApplication
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

from . import fixtures_full as ff

STRAT = "data/world/maps/campaign/imperial_campaign/descr_strat.txt"


@unittest.skipUnless(HAVE_QT, "PySide6 isn't installed")
class Window(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from twit.gui.window import MainWindow
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        os.environ["TWIT_SETTINGS"] = str(Path(self._tmp.name) / "settings.ini")
        self.addCleanup(os.environ.pop, "TWIT_SETTINGS", None)
        self.mod = ff.make_m2ex_mod(Path(self._tmp.name) / "m2")
        self.win = MainWindow(str(self.mod), background=False)
        self.addCleanup(self.win.close)

    def test_about_names_both_authors(self):
        from twit.gui.window import about_html
        text = self.win.about.toPlainText()
        for needle in ("M2EX Studio", "KingSav3ge / Ian Cameron of T!DEMarch Studios", "M2TW Build Tool", "Warrior_Queen"):
            self.assertIn(needle, text)
            self.assertIn(needle, about_html())
        self.assertIn("Warrior_Queen", self.win.statusBar().currentMessage())
        self.assertEqual(self.win.tabs.tabText(self.win.tabs.count() - 1), "About")

    def test_check_fills_the_table(self):
        ff.edit(self.mod / STRAT, "unit\t\tCog", "unit\t\tGalleon")
        rep = self.win.do_check()
        self.assertEqual(rep["counts"]["fatal"], 1)
        codes = [self.win.findings.item(r, 1).text() for r in range(self.win.findings.rowCount())]
        self.assertIn("strat.unit_unknown", codes)
        self.assertIn("1 fatal", self.win.out.toPlainText())

    def test_baseline_marks_old_findings_and_shows_what_changed(self):
        import shutil
        good = Path(self._tmp.name) / "good"
        shutil.copytree(self.mod, good)
        ff.edit(good / STRAT, "unit\t\tCog", "unit\t\tGalleon")          # the known-good copy has this fatal too
        ff.edit(self.mod / STRAT, "unit\t\tCog", "unit\t\tGalleon")
        ff.edit(self.mod / STRAT, "denari\t8000", "denari\t9000")
        self.win.baseline.setText(str(good))
        rep = self.win.do_check()
        self.assertEqual(rep["baseline"]["new"]["fatal"], 0)
        whats = [self.win.findings.item(r, 4).text() for r in range(self.win.findings.rowCount())]
        self.assertTrue(any("(baseline has it too)" in w for w in whats))
        diff = self.win.do_mod_diff()
        self.assertEqual(diff["kind"], "mod_diff")
        self.assertIn("denari: 8000 -> 9000", self.win.out.toPlainText())

    def test_a_plan_shows_its_changed_lines(self):
        self.win.ops.setPlainText(json.dumps({"op": "faction_field", "faction": "england", "key": "denari", "value": 5}))
        self.win.do_edit()
        text = self.win.out.toPlainText()
        self.assertIn("@ line", text)
        self.assertIn("- denari", text)
        self.assertIn("+ denari", text)

    def test_an_edit_is_previewed_then_saved_then_undone(self):
        strat = self.mod / STRAT
        before = strat.read_bytes()
        self.assertFalse(self.win.save_btn.isEnabled())
        self.win.ops.setPlainText(json.dumps({"op": "faction_field", "faction": "england", "key": "denari", "value": 5}))
        plan = self.win.do_edit()
        self.assertFalse(plan["saved"])
        self.assertEqual(strat.read_bytes(), before)
        self.assertTrue(self.win.save_btn.isEnabled())
        self.assertIn("Save this plan (with a backup)", self.win.out.toPlainText())    # not the CLI's "with save"
        self.assertNotIn("Run it again with save", self.win.out.toPlainText())
        saved = self.win.run(self.win._pending)            # what the Save button does after the question
        self.assertTrue(saved["saved"])
        self.assertIn(b"denari\t5\r\n", strat.read_bytes())
        self.assertFalse(self.win.save_btn.isEnabled())
        self.win.refresh_history()
        self.assertEqual(self.win.history.rowCount(), 1)
        self.win.history.selectRow(0)
        self.win.do_undo(ask=False)
        self.assertEqual(strat.read_bytes(), before)

    def test_problems_are_shown_not_raised(self):
        self.win.mod.setText("")
        self.assertIsNone(self.win.do_check())
        self.assertIn("Name the mod folder", self.win.out.toPlainText())
        self.win.mod.setText(str(self.mod))
        self.win.ops.setPlainText("{bad json")
        self.assertIsNone(self.win.do_edit())
        self.assertFalse(self.win.save_btn.isEnabled())

    def test_simulation_parts(self):
        self.assertEqual(set(self.win.sim_parts), {"family", "agents", "diplomacy", "religion", "unrest", "pope",
                                                   "senate", "missions", "buildings", "mercenaries", "fleets",
                                                   "hordes", "emergence", "forts", "script", "cai", "cai_scale"})
        self.win.turns.setValue(5)
        res = self.win.do_sim(False)
        self.assertEqual(res["parts"]["fleets"], "on")
        self.win.sim_parts["fleets"].setChecked(False)
        self.win.sim_parts["family"].setChecked(False)
        res = self.win.do_sim(False)
        self.assertEqual((res["parts"]["fleets"], res["parts"]["family"]), ("off", "off"))
        self.assertIn("Not modelled in this run", self.win.out.toPlainText())

    def test_simulation_and_scripting(self):
        self.win.turns.setValue(5)
        self.win.runs.setValue(2)
        self.assertEqual(self.win.do_sim(False)["kind"], "campaign_simulation")
        self.assertEqual(self.win.do_sim(True)["runs"], 2)
        self.assertIsNone(self.win.do_sim_diff())
        self.assertIn("Compare with", self.win.out.toPlainText())
        copy = Path(self._tmp.name) / "copy"
        from twit import actions
        actions.copy_mod(self.mod, copy)
        self.win.against.setText(str(copy))
        self.assertEqual(self.win.do_sim_diff()["factions_moved"], 0)
        self.assertEqual(self.win.do_port_report()["to"], "rex")
        self.win.script_name.setText("hello")
        self.assertFalse(self.win.do_new_script()["saved"])
        self.assertFalse((self.mod / "script").exists())


if __name__ == "__main__":
    unittest.main()
