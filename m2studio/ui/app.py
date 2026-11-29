"""Starting the window."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import List, Optional

from .. import APP_NAME


def main(argv: Optional[List[str]] = None, config_dir: Optional[Path] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    from PySide6.QtWidgets import QApplication
    from .window import MainWindow
    app = QApplication.instance() or QApplication([sys.argv[0]])
    app.setApplicationName(APP_NAME)
    settings = (config_dir / "settings.json") if config_dir else None
    win = MainWindow(settings)
    win.show()
    mod = next((a for a in argv if not a.startswith("-")), None)
    if mod:
        win.open_mod(mod)
    elif win.settings.get("recent") and Path(win.settings["recent"][0]).is_dir() and "--fresh" not in argv:
        win.open_mod(win.settings["recent"][0])
    return app.exec()
