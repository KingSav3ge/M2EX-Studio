"""Windows left open or never freed are taken down before Python ends. Skipped without Qt."""
import os
import subprocess
import sys
import tempfile
import unittest

try:
    import PySide6  # noqa: F401
    HAVE = True
except ImportError:
    HAVE = False

CODE = """
import atexit
atexit.register(lambda: print("left", sum(type(w).__name__ == "MainWindow" for w in QApplication.topLevelWidgets())))
from PySide6.QtWidgets import QApplication
from twex.gui.window import MainWindow
app = QApplication([])
wins = [MainWindow(None, background=False) for _ in range(2)]
wins[0].close()
print("made", len(wins))
"""


@unittest.skipUnless(HAVE, "PySide6 isn't installed")
class Exit(unittest.TestCase):
    def test_no_window_outlives_the_application(self):
        with tempfile.TemporaryDirectory() as t:
            env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "TWEX_SETTINGS": os.path.join(t, "s.ini"),
                   "TWEX_CONFIG": t, "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
            r = subprocess.run([sys.executable, "-c", CODE], env=env, capture_output=True, text=True, timeout=90)
        self.assertEqual((r.returncode, r.stdout.split()), (0, ["made", "2", "left", "0"]), r.stderr)


if __name__ == "__main__":
    unittest.main()
