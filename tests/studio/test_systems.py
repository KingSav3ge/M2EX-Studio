"""The window's layout: one tab per system, parts nested inside, the Paint
tab's own tabs, and pages of buttons that follow their menu items."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from fixtures import make_mod  # noqa: E402
from test_signed_heights import add_hgt  # noqa: E402
from twit.studio.ui.systems import ActionPage  # noqa: E402
from twit.studio.ui.window import MainWindow  # noqa: E402

app = QApplication.instance() or QApplication([])
NOMOD = Qt.KeyboardModifier.NoModifier

# the Studio's own systems, then the built-in Forge plugin's, then the plugin list
SYSTEMS = ["paint", "provinces", "campaign", "check", "generate", "maptools", "mod", "run", "history",
           "forge", "plugins"]
PARTS = {
    "provinces": ["list", "manage"],
    "campaign": ["settings", "objects", "characters", "factions"],
    "generate": ["map", "world"],
    "mod": ["data", "import", "interface", "files"],
    "history": ["saves", "steps"],
    "forge": ["inbox", "board", "factions", "validation", "changesets", "handoff"],
}


class Systems(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_mod(Path(self.tmp.name) / "mod")
        self.settings = Path(self.tmp.name) / "config" / "settings.json"
        self.win = self.open()

    def open(self):
        win = MainWindow(self.settings)
        win.resize(1400, 900)
        win.show()
        win.open_mod(str(self.root))
        win.runner.wait()
        app.processEvents()
        return win

    def tearDown(self):
        if self.win.doc:
            self.win.doc.mark_saved()
        self.win.close()
        self.tmp.cleanup()

    def test_each_system_has_its_own_tab_and_parts_nest(self):
        S = self.win.systems
        self.assertEqual(S.keys, SYSTEMS)
        self.assertEqual(S.part_keys, PARTS)
        for path in S.paths():
            with self.subTest(path):
                self.assertTrue(S.show(path))
                self.assertEqual(S.place() if "/" in path or path not in PARTS else S.place().split("/")[0],
                                 path)
                self.assertIs(S.current_page(), S.pages[path] if "/" in path or path not in PARTS
                              else S.current_page())
        self.assertFalse(S.show("nowhere"))
        self.assertFalse(S.show("campaign/nowhere"))

    def test_existing_panels_live_in_their_system(self):
        w, S = self.win, self.win.systems
        self.assertIs(S.pages["campaign/objects"], w.objects_panel)
        self.assertIs(S.pages["campaign/characters"], w.characters_panel)
        self.assertIs(S.pages["provinces/list"], w.provinces)
        self.assertIs(S.pages["check"], w.problems)
        self.assertIs(S.pages["history/saves"], w.history)
        self.assertIs(S.pages["paint"].widget(), w.paint_panel)

    def test_check_map_goes_to_the_check_tab(self):
        self.win.systems.show("history/saves")
        self.win.check_map()
        self.win.runner.wait()
        app.processEvents()
        self.assertEqual(self.win.systems.place(), "check")

    def test_last_place_comes_back(self):
        self.win.systems.show("campaign/characters")
        self.win.doc.mark_saved()
        self.win.close()
        self.win = self.open()
        self.assertEqual(self.win.systems.place(), "campaign/characters")

    def test_button_pages_follow_their_menu_items(self):
        w = self.win
        page = w.systems.pages["maptools"]
        self.assertIsInstance(page, ActionPage)
        b = page.buttons["Resize the map"]
        self.assertTrue(b.isEnabled())
        w.act_resize.setEnabled(False)
        self.assertFalse(b.isEnabled())
        w.act_resize.setEnabled(True)
        fired = []
        w.act_bundle.triggered.disconnect()
        w.act_bundle.triggered.connect(lambda: fired.append(1))
        page.buttons["Export the map as a bundle (zip)"].click()
        self.assertEqual(fired, [1])

    def test_signed_map_says_why_buttons_are_off(self):
        self.win.doc.mark_saved()
        self.win.close()
        add_hgt(self.root)
        self.win = self.open()
        page = self.win.systems.pages["maptools"]
        self.assertFalse(page.buttons["Resize the map"].isEnabled())
        notes = [w.text() for w in page.findChildren(type(page.layout().itemAt(0).widget()))]
        self.assertTrue(any("signed heights" in n for n in notes))
        gen = self.win.systems.pages["generate/map"]
        self.assertFalse(gen.buttons["Adjust heights"].isEnabled())
        self.assertTrue(gen.buttons["Ground types from heights"].isEnabled())

    def test_undo_steps_tab_lists_the_session(self):
        w = self.win
        p = w.paint_panel
        p.active.setChecked(True)
        p.set_target("heights")
        p.height_action.setCurrentIndex(p.height_action.findData("raise"))
        p.set_tool("brush")
        p.tool.press(4.5, 10.5, NOMOD)
        p.tool.release(4.5, 10.5, NOMOD)
        app.processEvents()
        tree = w.undo_list.tree
        self.assertEqual(tree.topLevelItemCount(), 1)
        self.assertIn("heights", tree.topLevelItem(0).text(0))
        w.undo_list.undo_btn.click()
        self.assertTrue(tree.topLevelItem(0).text(0).startswith("(undone)"))
        self.assertTrue(w.undo_list.redo_btn.isEnabled())

    def test_paint_tab_parts_pick_what_the_brush_does(self):
        p = self.win.paint_panel
        p.show_section("heights")
        self.assertEqual(p.code, "heights")
        p.show_section("layers")
        self.assertNotEqual(p.code, "heights")
        p.set_target("ground_types")
        p.show_section("heights")
        p.show_section("layers")
        self.assertEqual(p.code, "ground_types")          # back to the layer it was on
        p.show_section("copy")
        self.assertEqual(p.tool.name, "select")
        p.set_tool("brush")
        self.assertEqual(p.section, "layers")
        p.set_target("heights")
        self.assertEqual(p.section, "heights")
        p.set_tool("paste")
        self.assertEqual(p.section, "copy")
        p.show_section("heights")
        self.assertEqual(p.tool.name, "brush")


if __name__ == "__main__":
    unittest.main()
