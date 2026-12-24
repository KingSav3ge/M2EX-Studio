"""TWIT's icon: whole at every size, and used by the programs, Setup and the window (1.3.8)."""
import importlib.util
import os
from pathlib import Path
import struct
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
ICON = ROOT / "src/twit/gui/twit.ico"


class Icon(unittest.TestCase):
    def test_every_size_is_there(self):
        d = ICON.read_bytes()
        zero, kind, n = struct.unpack("<3H", d[:6])
        self.assertEqual((zero, kind), (0, 1))
        sizes = []
        for i in range(n):
            w, h, _c, _r, _planes, bits, size, at = struct.unpack("<4B2H2I", d[6 + 16 * i:22 + 16 * i])
            png = d[at:at + size]
            self.assertEqual((len(png), png[:8], bits, w), (size, b"\x89PNG\r\n\x1a\n", 32, h))
            self.assertEqual(struct.unpack(">2I", png[16:24]), (w or 256, h or 256))
            sizes.append(w or 256)
        self.assertEqual(sizes, [16, 20, 24, 28, 32, 36, 40, 48, 56, 64, 72, 80, 96, 128, 256])

    def test_the_build_uses_it(self):
        self.assertEqual((ROOT / "packaging/twit.spec").read_text("utf-8").count("icon=ICON"), 2)
        self.assertEqual((ROOT / "packaging/twit.nsi").read_text("utf-8").count("src\\twit\\gui\\twit.ico"), 2)
        self.assertIn('"gui/twit.ico"', (ROOT / "pyproject.toml").read_text("utf-8"))

    @unittest.skipUnless(importlib.util.find_spec("PySide6"), "PySide6 isn't installed")
    def test_the_window_has_it(self):
        from PySide6.QtWidgets import QApplication
        from twit import gui
        app = QApplication.instance() or QApplication([])
        with mock.patch("twit.gui.window.MainWindow"), mock.patch.object(QApplication, "exec", return_value=0):
            self.assertEqual(gui.main(), 0)
        self.assertFalse(app.windowIcon().isNull())
