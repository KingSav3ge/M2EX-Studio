"""The window on a signed-height map, driven the way a person would use it."""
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
from PySide6.QtWidgets import QApplication  # noqa: E402

from fixtures import make_mod  # noqa: E402
from test_signed_heights import add_hgt, image_heights  # noqa: E402
from twit.studio.edit import save  # noqa: E402
from twit.studio.ui.render import Renderer  # noqa: E402
from twit.studio.ui.window import MainWindow  # noqa: E402

app = QApplication.instance() or QApplication([])
NOMOD = Qt.KeyboardModifier.NoModifier


class SignedWindow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_mod(Path(self.tmp.name))
        self.hgt = add_hgt(self.root)
        self.tga = self.root / "data/world/maps/base/map_heights.tga"
        self.tga_bytes = self.tga.read_bytes()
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
        self.win.doc.mark_saved()
        self.win.close()
        self.tmp.cleanup()

    def drag(self, *pts):
        (x, y), rest = pts[0], pts[1:]
        self.tool.press(x + 0.5, y + 0.5, NOMOD)
        for px, py in rest:
            self.tool.move(px + 0.5, py + 0.5, True, NOMOD)
        lx, ly = pts[-1]
        self.tool.release(lx + 0.5, ly + 0.5, NOMOD)

    def test_controls_switch_to_signed(self):
        p = self.panel
        self.assertTrue(self.doc.signed_mode)
        self.assertIn("signed", p.target.itemText(p.target.findData("heights")))
        self.assertFalse(p.tool_buttons["water"].isEnabled())
        self.assertFalse(p.tool_buttons["land"].isEnabled())
        self.assertFalse(p.land_under.isEnabled())
        p.set_target("heights")
        self.assertTrue(p._height_form.isRowVisible(p.signed_value))
        self.assertFalse(p._height_form.isRowVisible(p.height_value))
        self.assertFalse(self.win.act_resize.isEnabled())
        self.assertTrue(all(not a.isEnabled() for a in self.win.legacy_height_actions))

    def test_brush_stroke_hover_view_undo_and_save(self):
        p, d = self.panel, self.doc
        p.set_target("heights")
        p.height_action.setCurrentIndex(p.height_action.findData("raise"))
        p.signed_amount.setValue(1.25)
        p.set_tool("brush")
        p.size.setValue(1)
        before = d.signed.samples.copy()
        self.drag((8, 6), (9, 6), (8, 6))                  # back over (8,6): raised once
        self.assertAlmostEqual(d.signed_at(8, 6), float(image_heights()[13, 17]) + 1.25, places=4)
        self.assertAlmostEqual(d.signed_at(9, 6), float(image_heights()[13, 19]) + 1.25, places=4)
        self.assertEqual(len(d.undo_steps), 1)
        # the screen shows the signed samples
        self.win.set_view("heights")
        r = self.win.renderer
        fresh = Renderer(d)
        fresh.view = r.view
        fresh.show_borders, fresh.show_coast, fresh.show_rivers = r.show_borders, r.show_coast, r.show_rivers
        fresh.full()
        self.assertTrue(np.array_equal(fresh.base, r.base))
        self.assertIn("map_heights.hgt", self.win.canvas.signed_badge_text())
        self.win.canvas.grab()
        # the readout keeps sign and fraction
        self.win._hover(8, 6)
        self.assertIn(f"signed height {d.signed_at(8, 6):.3f}", self.win.status_tile.text())
        self.win._hover(2, 23)
        self.assertIn("(water)", self.win.status_tile.text())
        self.assertIn("signed height -", self.win.status_tile.text())
        # pick, undo, redo
        self.tool.name = "pick"
        self.tool._pick(8, 6)
        self.assertAlmostEqual(p.signed_value.value(), round(d.signed_at(8, 6), 3), places=3)
        self.win.undo()
        self.assertTrue(np.array_equal(d.signed.samples, before))
        self.win.redo()
        # save through the same path the Review dialog uses
        plan = save.plan(d, "raise")
        entry = save.apply_checked(d, plan)
        self.win._saved(entry, d)
        self.assertTrue(entry["signed_check"]["ok"], entry["signed_check"])
        self.assertEqual(self.tga.read_bytes(), self.tga_bytes)
        self.assertEqual(self.hgt.read_bytes(), d.signed.encode())
        self.assertFalse(d.unsaved())


if __name__ == "__main__":
    unittest.main()
