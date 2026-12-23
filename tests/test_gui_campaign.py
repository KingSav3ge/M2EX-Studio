"""The window's Campaign editors page. Skipped without Qt."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QMessageBox
    HAVE = True
except ImportError:
    HAVE = False

from . import fixtures_full as ff

STRAT = "data/world/maps/campaign/imperial_campaign/descr_strat.txt"


@unittest.skipUnless(HAVE, "PySide6 isn't installed")
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from twex.gui.window import MainWindow
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        for k, v in (("TWEX_SETTINGS", self.tmp / "s.ini"), ("TWEX_CONFIG", self.tmp / "config")):
            os.environ[k] = str(v)
            self.addCleanup(os.environ.pop, k, None)
        self.root = ff.make_m2ex_mod(self.tmp / "mod")
        self.win = MainWindow(str(self.root), background=False)
        self.addCleanup(self.win.close)

    def row(self, table, text, col=0):
        return next(i for i in range(table.rowCount()) if table.item(i, col).text() == text)

    def save(self):
        self.assertTrue(self.win.save_btn.isEnabled(), self.win.out.toPlainText())
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            self.win.save_btn.click()

    def test_family(self):
        w = self.win
        w.do_families()
        self.assertEqual(w.fam_faction.itemText(0), "england")
        w.do_family_show()
        t = w.fam_table
        t.item(self.row(t, "Matilda"), 2).setText("29")
        t.item(self.row(t, "Matilda"), 6).setText("William")
        w.do_family_edit()
        self.assertNotIn(b"relative", (self.root / STRAT).read_bytes())
        self.save()
        self.assertIn(b"relative \tWilliam, \tMatilda, \tend", (self.root / STRAT).read_bytes())

    def test_rules(self):
        w = self.win
        db = self.root / "data" / "descr_campaign_db.xml"
        db.write_bytes(b'<root>\n\t<family_tree>\n\t\t<max_age uint="100"/>\n\t</family_tree>\n</root>\n')
        w.rules_section.setCurrentIndex(w.rules_section.findData("family_tree"))
        w.do_rules_show()
        t = w.rules_table
        i = self.row(t, "max_age", 1)
        self.assertEqual(t.item(i, 2).text(), "100")
        t.item(i, 3).setText("90")
        w.do_rules_set()
        self.save()
        self.assertIn(b'uint="90"', db.read_bytes())

    def test_forms(self):
        w = self.win
        path = self.root / "data" / "descr_sm_resources.txt"
        path.write_bytes(b"mine\tm.CAS\n\ntype\tgold\ntrade_value\t10\nitem\tg.CAS\nicon\tg.tga\nodd\tline\n")
        w.dform_kind.setCurrentIndex(w.dform_kind.findData("resources"))
        w.do_form_entries()
        w.dform_entry.setCurrentText("gold")
        w.do_form_show()
        t = w.dform_table
        t.item(self.row(t, "trade_value"), 1).setText("12")
        self.assertIn("kept as it is", t.item(self.row(t, "odd"), 2).text())
        w.dform_key.setCurrentText("has_mine")
        w.do_form_edit()
        self.save()
        self.assertEqual(path.read_bytes(), b"mine\tm.CAS\n\ntype\tgold\ntrade_value\t12\nitem\tg.CAS\nicon\tg.tga\n"
                                            b"has_mine\nodd\tline\n")

    def test_a_list_keeps_a_value_it_lacks(self):
        w = self.win
        (self.root / "data" / "descr_rebel_factions.txt").write_bytes(
            b"rebel_type\tBand\ncategory\tZH_Naval\nchance\t1\ndescription\tBand\nunit\tPeasants\n")
        w.dform_kind.setCurrentIndex(w.dform_kind.findData("rebels"))
        w.dform_entry.setCurrentText("Band")
        w.do_form_show()
        t = w.dform_table
        at = t.model().index(self.row(t, "category"), 1)
        pick = t.itemDelegateForColumn(1)
        box = pick.createEditor(t, None, at)
        pick.setEditorData(box, at)
        self.assertEqual((box.currentText(), box.itemText(0)), ("ZH_Naval", "brigands"))
        pick.setModelData(box, t.model(), at)
        with self.assertRaisesRegex(ValueError, "Nothing was changed"):
            w.dform_ops()

    def test_settlements(self):
        w = self.win
        w.do_settlements()
        self.assertEqual(w.set_table.rowCount(), 4)
        w.set_faction.clear()
        w.set_faction.setCurrentText("england")
        w.do_settlements()
        self.assertEqual(w.set_faction.currentText(), "england")
        self.assertEqual(w.set_table.rowCount(), 1)
        w.set_do.setCurrentIndex(w.set_do.findData("add_units"))
        w.set_name.setText("Peasants")
        w.set_count.setValue(2)
        before = (self.root / STRAT).read_bytes().count(b"Peasants")
        w.do_settlements_edit()
        self.save()
        self.assertEqual((self.root / STRAT).read_bytes().count(b"Peasants"), before + 2)

    def test_rename_faction(self):
        w = self.win
        w.do_ced_names()
        self.assertGreater(w.fac_old.count(), 1)
        w.fac_old.setCurrentText("england")
        w.fac_new.setText("angevins")
        w.do_faction_rename()
        self.save()
        self.assertIn(b"angevins", (self.root / STRAT).read_bytes())

    def test_steps_that_find_nothing_say_so(self):
        w = self.win
        for do in (w.do_faction_emblem, w.do_regions_merge, w.do_effects_text):
            do()
            self.assertFalse(w.save_btn.isEnabled())
            self.assertTrue(w.out.toPlainText().strip())

    def test_campaigns(self):
        w = self.win
        w.do_campaigns()
        self.assertEqual(w.cam_from.currentText(), "imperial_campaign")
        w.cam_name.setText("early")
        w.cam_title.setText("Early")
        w.do_campaign_new()
        self.save()
        self.assertTrue((self.root / STRAT.replace("imperial_campaign", "custom/early")).is_file())
        w.cam_from.setCurrentText("custom/early")
        w.do_campaign_text_show()
        self.assertEqual(w.cam_title.text(), "Early")
        w.cam_text.setPlainText("One\nTwo")
        w.cam_faction.setCurrentText("england")
        w.do_campaign_text()
        self.save()
        w.cam_name.setText("later")
        w.do_campaign_rename()
        self.save()
        for do in (w.do_portraits, w.do_earth_fit, w.do_earth_picture):       # nothing filled in: said, not raised
            do()
            self.assertTrue(w.out.toPlainText().strip())

    def test_unit_models(self):
        try:
            import numpy as np                      # noqa: F401
        except ImportError:
            self.skipTest("NumPy isn't installed")
        w = self.win
        for do in (w.do_model_show, w.do_model_cards, w.do_model_mix, w.do_model_png):     # nothing chosen: said, not raised
            do()
            self.assertTrue(w.out.toPlainText().strip())
        from tests import test_campaign_models as cm
        t = cm.Models("test_show")
        t.setUp()
        self.addCleanup(t.doCleanups)
        w.mod.setText(str(t.root))
        w.do_model_names()
        self.assertEqual([w.mdl_what.itemText(i) for i in range(w.mdl_what.count())], ["Red Men", "Boat", "blue", "red"])
        w.mdl_what.setCurrentText("Red Men")
        w.do_model_show()
        self.assertEqual(w.mdl_faction.currentText(), "milan")
        self.assertIsNotNone(w.mdl_view.image)
        self.assertEqual([w.mdl_parts.item(r, 0).text() for r in range(4)], ["Body", "Head", "shield0", ""])
        w.mdl_parts.cellWidget(1, 1).setCurrentIndex(3)
        self.assertEqual(w._mdl_how()["picks"], {"Head": "2"})
        w.do_model_cards()
        self.save()
        self.assertTrue((t.root / "data/ui/units/milan/#Red_Men.tga").is_file())
        w.mdl_parts.item(1, 2).setText("blue")
        w.mdl_parts.item(2, 3).setCheckState(Qt.Checked)
        self.assertEqual(w.mix_parts(), ({"blue": ["Head"]}, ["shield0"]))
        w.mix_name.setText("both")
        w.do_model_mix()
        self.assertIn("ot proven", w.out.toPlainText())
        self.save()
        self.assertTrue((t.root / "data/unit_models/_Units/both/both_lod0.mesh").is_file())

    def test_map_in_3d(self):
        try:
            from tests import test_campaign_map3d as t3
        except ImportError:
            t3 = None
        if t3 is None or t3.np is None:
            self.skipTest("NumPy isn't installed")
        from PySide6.QtCore import QEvent, QPointF
        from PySide6.QtGui import QMouseEvent
        w = self.win
        for do in (w.do_map3d_picture, w.do_place_set, w.do_place_clear, w.do_place_bridge):      # nothing chosen: said, not raised
            do()
            self.assertTrue(w.out.toPlainText().strip())
        t = t3.Map3d("test_place")
        t.setUp()
        self.addCleanup(t.doCleanups)
        w.mod.setText(str(t.root))
        w.m3_at.setText("Atown")
        w.do_map3d_show()
        v = w.m3_view
        self.assertIsNotNone(v.image, w.out.toPlainText())
        self.assertEqual((v.view.x, v.view.y), (3, 20))
        v.view.span = 12
        v.resize(480, 480)
        self.assertEqual((v.width(), v.height()), (480, 480))

        def mouse(kind, x, y, button=Qt.LeftButton):
            getattr(v, {"down": "mousePressEvent", "to": "mouseMoveEvent", "up": "mouseReleaseEvent"}[kind])(QMouseEvent(
                {"down": QEvent.MouseButtonPress, "to": QEvent.MouseMove, "up": QEvent.MouseButtonRelease}[kind],
                QPointF(x, y), QPointF(x, y), button if kind != "to" else Qt.NoButton, Qt.NoButton if kind == "up" else button, Qt.NoModifier))
        mouse("down", 240, 236)
        mouse("up", 240, 236)
        self.assertEqual(w.pl_place.text(), "settlement:3,20")
        mouse("down", 200, 100)
        mouse("to", 120, 100)
        mouse("up", 120, 100)
        self.assertAlmostEqual(v.view.x, 5, 2)                      # 80 of 480 pixels of 12 tiles, to the east
        self.assertEqual(w.pl_place.text(), "settlement:3,20")
        mouse("down", 100, 100, Qt.RightButton)
        mouse("to", 150, 100, Qt.RightButton)
        mouse("up", 150, 100, Qt.RightButton)
        self.assertEqual(v.view.yaw, 20)
        w.pl_model.setText(str(t.disk / "big tower.cas"))
        w.pl_size.setValue(0.5)
        w.do_place_set()
        self.assertIn(("settlement", 3, 20), v.world.own)               # on the map before it is saved
        self.save()
        self.assertTrue((t.root / "script/modules/twex_places.nut").is_file())
        w.do_places_show()
        self.assertIn("settlement_a_province", w.out.toPlainText())
        w.do_place_clear()
        self.save()
        self.assertFalse((t.root / "script/modules/twex_places.nut").exists())
        w.do_place_bridge()
        self.save()
        self.assertTrue((t.root / "data/terrain/aerial_map/bridges/bridge_dirt.cas").is_file())
        w.m3_png.setText(str(t.tmp / "map.png"))
        w.do_map3d_picture()
        self.assertTrue((t.tmp / "map.png").is_file(), w.out.toPlainText())


if __name__ == "__main__":
    unittest.main()
