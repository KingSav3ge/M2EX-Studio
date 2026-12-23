"""The window, driven the way a person would use it (offscreen)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

import numpy as np  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

from fixtures import A_RGB, B_RGB, make_mod  # noqa: E402
from twit.studio.edit import save  # noqa: E402
from twit.studio.game import vocab  # noqa: E402
from twit.studio.ui.render import Renderer  # noqa: E402
from twit.studio.ui.window import MainWindow  # noqa: E402

app = QApplication.instance() or QApplication([])
NOMOD = Qt.KeyboardModifier.NoModifier


class WindowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_mod(Path(self.tmp.name))
        self.win = MainWindow(Path(self.tmp.name) / "config" / "settings.json")
        self.win.resize(1300, 800)
        self.win.show()
        self.win.open_mod(str(self.root))
        self.win.runner.wait()
        app.processEvents()
        self.doc = self.win.doc
        self.panel = self.win.paint_panel
        self.tool = self.panel.tool
        self.panel.active.setChecked(True)

    def tearDown(self):
        self.win.doc.listeners.clear()
        self.win.doc.mark_saved()          # skip the unsaved-changes question
        self.win.close()
        self.tmp.cleanup()

    def drag(self, *pts):
        (x, y), rest = pts[0], pts[1:]
        self.tool.press(x + 0.5, y + 0.5, NOMOD)
        for px, py in rest:
            self.tool.move(px + 0.5, py + 0.5, True, NOMOD)
        lx, ly = pts[-1]
        self.tool.release(lx + 0.5, ly + 0.5, NOMOD)

    def click(self, x, y):
        self.tool.press(x + 0.5, y + 0.5, NOMOD)
        self.tool.release(x + 0.5, y + 0.5, NOMOD)

    def assert_canvas_true(self):
        """What is on screen equals a fresh render of the document."""
        r = self.win.renderer
        fresh = Renderer(self.doc)
        fresh.view, fresh.selected = r.view, r.selected
        fresh.show_borders, fresh.show_coast, fresh.show_rivers = r.show_borders, r.show_coast, r.show_rivers
        fresh.full()
        self.assertTrue(np.array_equal(fresh.base, r.base), "base view out of date")
        self.assertTrue(np.array_equal(fresh.over, r.over), "overlay out of date")

    # -----------------------------------------------------------------
    def test_fix_everything_button(self):
        from twit.studio.edit import paint
        paint._write(self.doc, "regions", np.array([5]), np.array([20]), vocab.SETTLEMENT_RGB)
        before = len(self.doc.undo_steps)
        self.assertTrue(self.win.problems.fix_all_btn.isVisibleTo(self.win.problems))
        self.win.fix_everything(ask=False)
        self.win.runner.wait()
        app.processEvents()
        self.assertEqual(len(self.doc.undo_steps), before + 1)
        self.assertNotEqual(int(self.doc.keys[20, 5]), vocab.SETTLEMENT_KEY)
        self.assertIn("No problems", self.win.statusBar().currentMessage())     # Check map ran again after

    def test_opens(self):
        self.assertEqual((self.doc.width, self.doc.height), (32, 24))
        self.assertIs(self.win.canvas.renderer, self.win.renderer)
        self.assertEqual(self.win.provinces.list.count(), 2)
        self.win.canvas.grab()                      # paints without error

    def test_brush_drag_is_one_step_and_canvas_follows(self):
        self.panel.set_target("regions")
        self.panel.select_value("B_Province")
        self.panel.set_tool("brush")
        self.panel.size.setValue(3)
        self.panel.enclose.setChecked(False)
        self.drag((2, 6), (4, 6), (8, 6), (12, 6))
        self.assertEqual(self.doc.region_at(6, 6).name, "B_Province")
        self.assertEqual(len(self.doc.undo_steps), 1)
        self.assert_canvas_true()
        self.win.undo()
        self.assertEqual(self.doc.region_at(6, 6).name, "A_Province")
        self.assert_canvas_true()

    def test_brush_ring_fills_its_inside(self):
        self.panel.set_target("regions")
        self.panel.select_value("B_Province")
        self.panel.set_tool("pencil")
        self.panel.enclose.setChecked(True)
        self.drag((2, 4), (10, 4), (10, 12), (2, 12), (2, 5))     # ends 1 tile from the start
        self.assertEqual(self.doc.region_at(6, 8).name, "B_Province")
        self.assertEqual(len(self.doc.undo_steps), 1)
        self.assert_canvas_true()

    def test_shapes_bucket_and_water(self):
        self.panel.set_target("ground_types")
        self.panel.select_value("hills")
        self.panel.set_tool("rect")
        self.drag((1, 1), (5, 4))
        self.assertEqual(self.doc.colour_at("ground_types", 4, 4), vocab.GROUND["hills"].rgb)
        self.panel.set_tool("polygon")
        for p in ((20, 2), (26, 2), (23, 8)):
            self.click(*p)
        self.tool.close_polygon()
        self.assertEqual(self.doc.colour_at("ground_types", 23, 4), vocab.GROUND["hills"].rgb)
        self.panel.select_value("swamp")
        self.panel.set_tool("bucket")
        self.click(2, 2)
        self.assertEqual(self.doc.colour_at("ground_types", 5, 1), vocab.GROUND["swamp"].rgb)
        self.assertEqual(self.doc.colour_at("ground_types", 9, 9), vocab.GROUND["fertility_medium"].rgb)
        self.panel.set_tool("water")
        self.panel.size.setValue(1)
        self.drag((12, 10), (13, 10))
        self.assertTrue(self.doc.water[10, 12])
        self.win.set_view("political")
        self.assert_canvas_true()
        self.assertEqual(len(self.doc.undo_steps), 4)

    def test_height_brush(self):
        self.panel.set_target("heights")
        i = self.panel.height_action.findData("raise")
        self.panel.height_action.setCurrentIndex(i)
        self.panel.height_strength.setValue(10)
        self.panel.set_tool("brush")
        self.panel.size.setValue(1)
        self.drag((4, 10), (5, 10), (4, 10))                     # back over (4,10): raised once
        self.assertEqual(self.doc.colour_at("heights", 4, 10), (80, 80, 80))
        self.win.set_view("heights")
        self.assert_canvas_true()

    def test_markers_copy_paste_and_pick(self):
        self.win.select_province("A_Province")
        self.panel.set_tool("settlement")
        self.click(6, 6)
        self.assertEqual(self.doc.marker_of("A_Province", "settlement"), (6, 6))
        self.assert_canvas_true()
        self.panel.set_tool("select")
        self.drag((0, 12), (10, 20))
        self.panel._copy()
        self.assertEqual(self.panel.clip.size, (11, 9))
        self.assertEqual(self.tool.name, "paste")
        self.click(18, 0)
        self.assertEqual(self.doc.region_at(20, 1).name, "B_Province")   # regions not copied
        self.panel.set_target("regions")
        self.tool.press(20.5, 4.5, Qt.KeyboardModifier.AltModifier)
        self.assertEqual(self.panel.value(), "B_Province")

    def test_inspector_edits_and_save_and_undo_save(self):
        self.win.select_province("B_Province")
        ins = self.win.inspector
        self.assertEqual(ins.shown.text(), "Bland")
        ins.farming.setValue(7)
        ins.shown.setText("Bee Land")
        ins.level.setCurrentText("town")
        ins._apply()
        self.assertEqual(self.doc.regions_file.get("B_Province").farming, 7)
        self.assertEqual(self.doc.label("B_Province"), "Bee Land")
        self.assertEqual(self.doc.strat.settlement("B_Province").level, "town")
        self.assertEqual(len(self.doc.undo_steps), 1)
        before = {p: p.read_bytes() for p in self.root.rglob("*.txt")}
        # review dialog accepted
        orig_exec = QDialog.exec
        QDialog.exec = lambda self_: QDialog.Accepted
        try:
            self.win.review_and_save()
            self.win.runner.wait()
            app.processEvents()
            self.win.runner.wait()
        finally:
            QDialog.exec = orig_exec
        self.assertFalse(self.doc.unsaved())
        hist = save.history(self.root)
        self.assertEqual(len(hist), 1)
        self.assertEqual(self.win.history.tree.topLevelItemCount(), 1)
        orig_q = QMessageBox.question
        QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
        try:
            self.win.undo_save(hist[0]["id"])
            self.win.runner.wait()
            app.processEvents()
            self.win.runner.wait()
        finally:
            QMessageBox.question = orig_q
        after = {p: p.read_bytes() for p in self.root.rglob("*.txt") if ".twex" not in p.parts}
        self.assertEqual(after, before)
        self.assertEqual(self.win.doc.regions_file.get("B_Province").farming, 4)

    def test_new_province_dialog(self):
        from twit.studio.ui import window as wmod
        orig = wmod.NewProvinceDialog.exec

        def fake_exec(dlg):
            dlg.key.setText("C_Province")
            return QDialog.Accepted

        wmod.NewProvinceDialog.exec = fake_exec
        try:
            self.win.new_province()
        finally:
            wmod.NewProvinceDialog.exec = orig
        self.assertIsNotNone(self.doc.regions_file.get("C_Province"))
        self.assertEqual(self.panel.value(), "C_Province")
        self.assertEqual(self.win.provinces.list.count(), 3)
        self.panel.set_tool("brush")
        self.panel.size.setValue(3)
        self.drag((5, 18), (8, 18))                               # over the sea: becomes land
        self.assertEqual(self.doc.region_at(6, 18).name, "C_Province")
        self.assertFalse(self.doc.water[18, 6])
        self.assert_canvas_true()

    def test_escape_and_keys(self):
        self.panel.set_tool("polygon")
        self.click(1, 1)
        self.assertTrue(self.tool.cancel())
        size = self.panel.size.value()
        self.panel.change_size(2)
        self.assertEqual(self.panel.size.value(), size + 2)
        for view in ("regions", "features", "fog", "political"):
            self.win.set_view(view)
            self.win.canvas.grab()
        self.win.act_coast.setChecked(True)
        self.win.act_rivers.setChecked(True)
        self.win._overlays()
        self.assert_canvas_true()


if __name__ == "__main__":
    unittest.main()
