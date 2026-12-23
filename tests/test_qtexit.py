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

SLOW_END = """
import gc, time
from PySide6.QtWidgets import QApplication, QWidget
from twex import qtexit
from twex.studio.ui import runner
app = QApplication([])
was = runner._Worker.run
runner._Worker.run = lambda self: (was(self), time.sleep(0.3))       # the result is out, the thread not yet ended
win = QWidget()
r = runner.Runner(win)
got = []
def done(k):
    got.append(k)
    gc.collect()                # this freed the thread
for k in range(3):
    r.run("job", lambda k=k: k, done)
    r.wait()
print(got, "held", bool(qtexit._threads))
"""


@unittest.skipUnless(HAVE, "PySide6 isn't installed")
class Exit(unittest.TestCase):
    def run_code(self, code):
        with tempfile.TemporaryDirectory() as t:
            env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "TWEX_SETTINGS": os.path.join(t, "s.ini"),
                   "TWEX_CONFIG": t, "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
            return subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=90)

    def test_no_window_outlives_the_application(self):
        r = self.run_code(CODE)
        self.assertEqual((r.returncode, r.stdout.split()), (0, ["made", "2", "left", "0"]), r.stderr)

    def test_a_job_may_report_before_its_thread_ends(self):
        r = self.run_code(SLOW_END)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "[0, 1, 2] held True"), r.stderr)


if __name__ == "__main__":
    unittest.main()
