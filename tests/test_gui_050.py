"""0.5.0's window: the page rail, readable results, the Map page with the map
editor in it, the Interface page, and the new buttons. Skipped without Qt."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtWidgets import QApplication, QMessageBox
    import importlib.util
    HAVE = all(importlib.util.find_spec(m) for m in ("numpy", "PIL"))
except ImportError:
    HAVE = False

from tests.test_050 import LNT, SHEET


@unittest.skipUnless(HAVE, "PySide6, numpy or Pillow isn't installed")
class Window(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from tests.studio.fixtures import make_mod
        from twex.gui.window import MainWindow
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        for k, v in (("TWEX_SETTINGS", self.tmp / "s.ini"), ("TWEX_CONFIG", self.tmp / "config")):
            os.environ[k] = str(v)
            self.addCleanup(os.environ.pop, k, None)
        self.root = make_mod(self.tmp / "mod")
        self.win = MainWindow(str(self.root), background=False)
        self.addCleanup(self._close)

    def _close(self):
        ed = self.win.map_page.editor
        if ed is not None and ed.doc is not None:
            ed.doc.mark_saved() if hasattr(ed.doc, "mark_saved") else None
        self.win.close()

    def wait_map(self):
        ed = self.win.map_page.editor
        ed.runner.wait()
        self.app.processEvents()

    def test_pages_have_titles_and_the_rail(self):
        names = [self.win.tabs.tabText(i) for i in range(self.win.tabs.count())]
        self.assertEqual(names[:2], ["Mod", "Map"])
        self.assertEqual(names[-1], "About")
        self.assertIn("Interface", names)
        self.assertGreaterEqual(self.win.font().pointSizeF(), 10.5)

    def test_results_are_formatted(self):
        self.win.do_check()
        html = self.win.out.toHtml()
        self.assertIn("font-weight", html)
        self.assertIn("fatal", self.win.out.toPlainText())

    def test_map_page_opens_the_top_rows_mod_and_hides_results(self):
        self.win.resize(1400, 900)
        self.win.show()
        self.win.show_map()
        self.app.processEvents()
        self.assertIsNotNone(self.win.map_page.editor)
        self.wait_map()
        doc = self.win.map_page.editor.doc
        self.assertIsNotNone(doc)
        self.assertEqual(Path(doc.mod.root).resolve(), self.root.resolve())
        self.assertFalse(self.win.results.isVisible())
        self.win.tabs.setCurrentIndex(0)
        self.assertTrue(self.win.results.isVisible())

    def test_closing_with_unsaved_map_edits_asks(self):
        from twex.studio.edit import paint
        import numpy as np
        self.win.show()
        self.win.show_map()
        self.app.processEvents()
        self.wait_map()
        doc = self.win.map_page.editor.doc
        with doc.step("test paint"):
            doc.put("regions", np.array([5 * doc.width + 5]), np.array([[30, 100, 50]], np.uint8))
        self.assertTrue(self.win.map_page.unsaved())
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.Cancel) as q:
            self.assertFalse(self.win.close())
            q.assert_called()
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
            self.assertTrue(self.win.close())
        del paint

    def test_interface_page_edits_a_layout(self):
        menu = self.root / "data" / "menu"
        menu.mkdir(parents=True)
        lnt = menu / "main.lnt"
        lnt.write_bytes(LNT.encode("latin-1"))
        self.win.ui_file.setText(str(lnt))
        self.win.do_ui_read()
        self.assertEqual(self.win.ui_table.rowCount(), 2)
        self.win.ui_table.item(1, 3).setText("100")            # button#2's y
        self.assertEqual(self.win.ui.edits(), [{"piece": "button#2", "y": 100}])
        self.win.do_ui_preview()
        self.assertTrue(self.win.save_btn.isEnabled())
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            self.win.save_btn.click()
        self.assertIn(b"<y>100</y>", lnt.read_bytes())
        self.assertEqual(self.win.ui_table.item(1, 3).text(), "100")          # read again after the save

    def test_interface_page_shows_a_sprite(self):
        from PIL import Image
        ui = self.root / "data" / "ui" / "roman" / "interface"
        ui.mkdir(parents=True)
        (ui / "strat3.sd.xml").write_bytes(SHEET.encode())
        Image.new("RGBA", (64, 64), (200, 0, 0, 255)).save(ui / "strat3.tga")
        self.win.ui_file.setText(str(ui / "strat3.sd.xml"))
        self.win.do_ui_read()
        self.win.ui_table.selectRow(0)
        self.assertFalse(self.win.ui_picture.pixmap().isNull())

    def test_load_test_and_build_buttons_show_plans(self):
        game = self.tmp / "game"
        game.mkdir()
        (game / "M2EX.exe").write_bytes(b"MZ")
        self.win.lt_game_dir.setText(str(game))
        self.win.lt_runner.setText("wine")
        got = self.win.do_load_test(run=False)
        self.assertEqual(got["cases"][0]["case"], "menu")
        src = self.tmp / "src"
        src.mkdir()
        self.win.source.setText(str(src))
        self.win.plan_method.setCurrentIndex(1)
        got = self.win.do_engine_plan()
        self.assertEqual(got["method"], "msbuild")

    def test_archive_build_preview_and_save(self):
        from twex.formats.archive import Archive
        files = self.tmp / "files"
        files.mkdir()
        (files / "a.txt").write_bytes(b"a")
        self.win.build_folder.setText(str(files))
        self.win.build_out.setText(str(self.tmp / "out" / "x.pack"))
        self.win.do_archive_build()
        self.assertTrue(self.win.save_btn.isEnabled())
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            self.win.save_btn.click()
        self.assertEqual(Archive(self.tmp / "out" / "x.pack").read("a.txt"), b"a")


if __name__ == "__main__":
    unittest.main()
