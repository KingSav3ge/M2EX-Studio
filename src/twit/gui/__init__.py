"""The window: the same functions as the CLI and the MCP server (twit.actions), for people.

It needs PySide6 (pip install "twit-studio[gui]"); nothing else in twit does.
"""
from __future__ import annotations

import sys
from typing import Optional


def main(mod: Optional[str] = None) -> int:
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print('The window needs PySide6: pip install "twit-studio[gui]" (or pip install PySide6). '
              "Everything it does is also in the command line: twit --help", file=sys.stderr)
        return 2
    from .window import MainWindow
    app = QApplication.instance() or QApplication(sys.argv[:1])
    win = MainWindow(mod)
    win.show()
    return app.exec()
