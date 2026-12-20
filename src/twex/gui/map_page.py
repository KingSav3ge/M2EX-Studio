"""The Map page: M2EX Studio's editor, inside TWEX's window.

The editor is twex.studio (ported from M2EX Studio by KingSav3ge / Ian
Cameron of T!DEMarch Studios). Its own window sits on this page whole: the
map in the middle, the systems down its left (Paint, Provinces, Campaign,
Check, Generate, Map tools, Mod data, Run, History, Forge, Plugins) and the
selected tile's details on its right, with its own menus and toolbar.

It is made the first time the page is shown, because it needs numpy and
Pillow and takes a moment to build. The mod named in TWEX's top row opens
in it (on the top row's campaign) when the page is shown, unless the editor
already has that mod open. Edits stay in the editor's memory until its
Review and save; a save goes into the mod's .twex/history, so TWEX's
History page lists it and can undo it too.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

MISSING = ("The map editor needs numpy and Pillow, which this copy of TWEX doesn't have.\n\n"
           "Double-click TWEX.bat --repair (or run: pip install \"twex-studio[gui]\") and open TWEX again.\n\n"
           "Missing: {err}")


def editor_available() -> Optional[str]:
    """None when the map editor can be made, else why not."""
    import importlib.util
    missing = [m for m in ("numpy", "PIL") if importlib.util.find_spec(m) is None]
    return f"No module named {', '.join(missing)}" if missing else None


class MapPage(QWidget):
    def __init__(self, mod_and_campaign: Callable[[], tuple], parent=None):
        super().__init__(parent)
        self._where = mod_and_campaign            # () -> (mod folder or "", campaign or None)
        self.editor = None                        # twex.studio.ui.window.MainWindow once made
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        bar.setContentsMargins(12, 6, 12, 2)
        self.title = QLabel("Map editor")
        self.title.setObjectName("pageTitle")
        self.where = QLabel("")
        self.open_btn = QPushButton("Open the mod from the top row")
        self.open_btn.clicked.connect(lambda: self.open_top_row(force=True))
        bar.addWidget(self.title)
        bar.addSpacing(16)
        bar.addWidget(self.where, 1)
        bar.addWidget(self.open_btn)
        lay.addLayout(bar)
        self.body = QVBoxLayout()
        lay.addLayout(self.body, 1)
        self.note = QLabel("The map editor opens here: the campaign map in the middle, its tools down the left "
                           "and the selected tile on the right.")
        self.note.setWordWrap(True)
        self.note.setAlignment(Qt.AlignCenter)
        self.body.addWidget(self.note, 1)

    # -- making the editor -----------------------------------------------------
    def ensure(self) -> bool:
        if self.editor is not None:
            return True
        why = editor_available()
        if why:
            self.note.setText(MISSING.format(err=why))
            self.open_btn.setEnabled(False)
            return False
        from ..paths import map_settings, plugins_dir
        from ..studio.ui.window import MainWindow as StudioWindow
        ed = StudioWindow(map_settings(), plugin_dir=plugins_dir())
        ed.setWindowFlags(Qt.Widget)
        self.body.removeWidget(self.note)
        self.note.hide()
        self.body.addWidget(ed, 1)
        ed.show()
        self.editor = ed
        return True

    def showEvent(self, ev) -> None:
        super().showEvent(ev)
        if self.ensure():
            self.open_top_row(force=False)

    def open_top_row(self, force: bool = False) -> None:
        if not self.ensure():
            return
        mod, campaign = self._where()
        if not mod or not Path(mod).is_dir():
            self.where.setText("Pick the mod in the top row, or use the editor's File > Open mod.")
            return
        doc = self.editor.doc
        same = doc is not None and Path(doc.mod.root).resolve() == Path(mod).resolve() \
            and (not campaign or doc.campaign == campaign)
        if same and not force:
            self._say()
            return
        self.editor.open_mod(mod, campaign or None)
        self._say()

    def _say(self) -> None:
        doc = self.editor.doc if self.editor else None
        self.where.setText(f"{doc.mod.root.name}, campaign {doc.campaign or '-'}" if doc else "")

    # -- closing ---------------------------------------------------------------------
    def settle(self) -> bool:
        """True when TWEX may close: the editor has no unsaved work, or the person chose what to do with it."""
        if self.editor is None:
            return True
        if self.editor.runner.busy:
            return False
        ok = self.editor._settle_unsaved("close TWEX")
        if ok:
            self.editor._save_settings()
        return ok

    def unsaved(self) -> bool:
        return bool(self.editor and self.editor.doc is not None and self.editor.doc.unsaved())
