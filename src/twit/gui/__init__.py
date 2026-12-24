"""The window: the same functions as the CLI and the MCP server (twit.actions), for people.

It needs PySide6 (pip install "twit-studio[gui]"); nothing else in twit does.
"""
from __future__ import annotations

from pathlib import Path
import sys
from typing import Optional


def _own_taskbar_button() -> None:
    """Run from Python, TWIT would sit under Python's icon in the taskbar. TWIT.exe has its own icon and doesn't need this."""
    if sys.platform != "win32" or getattr(sys, "frozen", False):
        return
    import ctypes
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("TDEMarchStudios.TWIT")
    except (AttributeError, OSError):
        pass


def main(mod: Optional[str] = None) -> int:
    try:
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print('The window needs PySide6: pip install "twit-studio[gui]" (or pip install PySide6). '
              "Everything it does is also in the command line: twit --help", file=sys.stderr)
        return 2
    from .window import MainWindow
    _own_taskbar_button()                                   # before the first window
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("twit.ico"))))
    win = MainWindow(mod)
    win.show()
    return app.exec()
