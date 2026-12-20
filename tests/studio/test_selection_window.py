"""Selection identity reaches a visible details panel through real Qt clicks."""
import os
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from fixtures import make_mod
from test_signed_heights import add_hgt
from twex.studio.edit import paint
from twex.studio.ui.window import MainWindow

app = QApplication.instance() or QApplication([])


class SelectionWindowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_mod(Path(self.tmp.name) / "mod")
        self.win = MainWindow(Path(self.tmp.name) / "settings.json")
        self.win.resize(1500, 950)
        self.win.show()
        self.open(self.root)

    def open(self, root):
        self.win.open_mod(str(root), quiet=True)
        self.win.runner.wait()
        app.processEvents()
        self.doc = self.win.doc

    def tearDown(self):
        self.win.doc.mark_saved()
        self.win.close()
        self.tmp.cleanup()

    def click_map(self, x, y):
        canvas = self.win.canvas
        canvas.centre_on(x + 0.5, y + 0.5, 16)
        app.processEvents()
        pos = canvas.to_screen(x + 0.5, y + 0.5).toPoint()
        QTest.mouseClick(canvas, Qt.LeftButton, pos=pos)
        app.processEvents()

    def click_item(self, tree, item):
        tree.scrollToItem(item)
        app.processEvents()
        rect = tree.visualItemRect(item)
        QTest.mouseClick(tree.viewport(), Qt.LeftButton, pos=rect.center())
        app.processEvents()

    def test_map_click_reveals_hidden_inspector_and_names_ground(self):
        w = self.win
        w.inspector_dock.hide()
        w.set_view("ground_types")
        self.click_map(6, 6)
        self.assertTrue(w.inspector_dock.isVisible())
        self.assertIn("Fertile medium", w.selection.title.text())
        self.assertIn("96 160 64", w.selection.details.text())
        self.assertIn("Game coordinates: 6, 17", w.selection.details.text())
        self.assertEqual(w.renderer.selected, "A_Province")
        self.assertEqual(w.inspector.name, "A_Province")

    def test_settlement_and_port_clicks_use_marker_owner(self):
        for xy, kind, name in (((3, 3), "Settlement", "A_Province"),
                               ((28, 15), "Port", "B_Province")):
            with self.subTest(kind=kind):
                self.click_map(*xy)
                self.assertIn(kind, self.win.selection.title.text())
                self.assertEqual(self.win.inspector.name, name)
                self.assertEqual(self.win.renderer.selected, name)

    def test_sea_click_clears_previous_province_selection(self):
        self.click_map(6, 6)
        self.click_map(6, 20)
        w = self.win
        self.assertEqual(w.selection.title.text(), "Sea")
        self.assertIsNone(w.renderer.selected)
        self.assertIsNone(w.inspector.name)
        self.assertEqual(w.provinces.list.selectedItems(), [])
        self.assertFalse(w.inspector.isVisible())

    def test_province_keyboard_selection_shows_details(self):
        w = self.win
        w.systems.show("provinces/list")
        w.provinces.list.setFocus()
        w.provinces.list.setCurrentRow(0)
        QTest.keyClick(w.provinces.list, Qt.Key_Down)
        self.assertEqual(w.inspector.name, "B_Province")
        self.assertIn("Bland", w.selection.title.text())

    def test_map_click_reveals_province_hidden_by_list_filter(self):
        self.win.provinces.find.setText("Bland")
        self.click_map(6, 6)
        self.assertEqual(self.win.provinces.find.text(), "")
        self.assertEqual(self.win.provinces.list.currentItem().data(Qt.UserRole), "A_Province")

    def test_single_object_click_and_character_click_show_their_identity(self):
        w = self.win
        w.systems.show("campaign/objects")
        self.click_item(w.objects_panel.tree, w.objects_panel.tree.topLevelItem(0))
        self.assertIn("Resource: gold", w.selection.title.text())
        self.assertIn("Map tile: 5, 3", w.selection.details.text())
        w.systems.show("campaign/characters")
        self.click_item(w.characters_panel.tree, w.characters_panel.tree.topLevelItem(0))
        self.assertIn("Character: Bob", w.selection.title.text())
        self.assertIn("Peasants", w.selection.details.text())
        self.assertIn("Faction: slave", w.selection.details.text())

    def test_map_resource_and_character_are_named(self):
        self.click_map(5, 3)
        self.assertIn("Resource: gold", self.win.selection.title.text())
        self.click_map(4, 3)
        self.assertIn("Character: Bob", self.win.selection.title.text())

    def test_new_selection_scrolls_details_back_into_view(self):
        self.click_map(6, 6)
        scroll = self.win.inspector_scroll.verticalScrollBar()
        scroll.setValue(scroll.maximum())
        self.click_map(20, 6)
        self.assertEqual(scroll.value(), 0)
        self.assertIn("Bland", self.win.selection.title.text())

    def test_selected_tile_follows_view_changes_and_height_undo(self):
        self.click_map(6, 6)
        self.win.set_view("heights")
        self.assertIn("70 / 255", self.win.selection.title.text())
        with self.doc.step("raise"):
            paint.heights(self.doc, ([6], [6]), "raise", amount=5)
        self.assertIn("75 / 255", self.win.selection.title.text())
        self.win.undo()
        self.assertIn("70 / 255", self.win.selection.title.text())

    def test_signed_map_click_reports_hgt_value(self):
        add_hgt(self.root)
        self.open(self.root)
        self.win.set_view("heights")
        self.click_map(8, 6)
        self.assertIn("Signed height", self.win.selection.title.text())
        self.assertIn(f"{self.doc.signed_at(8, 6):.3f}", self.win.selection.details.text())
        self.assertIn("map_heights.hgt", self.win.selection.details.text())

    def test_reopening_resets_selection(self):
        self.click_map(6, 6)
        other = make_mod(Path(self.tmp.name) / "another")
        self.open(other)
        self.assertEqual(self.win.selection.title.text(), "Nothing selected")
        self.assertIsNone(self.win.inspector.name)

    def test_deleted_object_does_not_leave_stale_details(self):
        tree = self.win.objects_panel.tree
        tree.setCurrentItem(tree.topLevelItem(0))
        self.assertIn("gold", self.win.selection.title.text())
        with self.doc.step("delete resource"):
            with self.doc.edit_text("strat"):
                self.doc.strat.remove_object(self.doc.strat.objects[0])
        self.assertEqual(self.win.selection.title.text(), "Nothing selected")

    def test_selection_is_read_only_and_does_not_change_saved_files(self):
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.click_map(6, 6)
        self.click_map(28, 15)
        self.click_map(4, 3)
        self.assertFalse(self.doc.unsaved())
        self.assertFalse(self.doc.undo_steps)
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})

    def test_copy_and_export_context_are_explicit_and_do_not_edit_the_mod(self):
        panel = self.win.selection
        self.assertFalse(panel.copy_btn.isEnabled())
        self.assertFalse(panel.export_btn.isEnabled())
        self.click_map(6, 6)
        panel.copy_btn.click()
        copied = json.loads(app.clipboard().text())
        self.assertEqual(copied["selection"]["province"], "A_Province")
        dest = Path(self.tmp.name) / "selected.json"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(dest), "JSON files (*.json)")):
            panel.export_btn.click()
        self.assertEqual(json.loads(dest.read_text(encoding="utf-8")), copied)
        self.assertFalse(self.doc.unsaved())
        self.assertFalse(self.doc.undo_steps)


if __name__ == "__main__":
    unittest.main()
