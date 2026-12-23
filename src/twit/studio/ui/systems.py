"""The window's left side: one tab per system, down a rail, and a row of
tabs inside a system that has parts (Campaign: Settings, Objects,
Characters, Factions...).

A place is named by a path, ``"campaign/objects"``; ``show`` goes there and
``place`` says where the person is, so the window can come back to it next
time. Systems that work in their own window (the unit editor, the
generators...) get a page of buttons bound to the same QActions as the
menus, so a button is enabled exactly when its menu item is.
"""
from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
                               QScrollArea, QSizePolicy, QStackedWidget, QTabWidget, QVBoxLayout,
                               QWidget)


def scrolled(widget: QWidget) -> QScrollArea:
    s = QScrollArea()
    s.setWidget(widget)
    s.setWidgetResizable(True)
    s.setFrameShape(QFrame.NoFrame)
    return s


class ActionPage(QWidget):
    """A system that opens its own window: a sentence on what it is for and a
    button per action, each with a line saying what it does."""

    def __init__(self, intro: str, items: Sequence[Tuple[QAction, str]], parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        if intro:
            head = QLabel(intro)
            head.setWordWrap(True)
            lay.addWidget(head)
        self.buttons: Dict[str, QPushButton] = {}
        for action, what in items:
            b = QPushButton(action.text().replace("&", "").rstrip("."))
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.clicked.connect(action.trigger)
            note = QLabel(what)
            note.setWordWrap(True)
            note.setStyleSheet("margin-left: 4px; margin-bottom: 8px;")
            lay.addWidget(b)
            lay.addWidget(note)
            self.buttons[b.text()] = b
            self._follow(action, b, note)
        lay.addStretch(1)

    @staticmethod
    def _follow(action: QAction, button: QPushButton, note: QLabel) -> None:
        base = note.text()

        def sync() -> None:
            button.setEnabled(action.isEnabled())
            tip = action.toolTip()
            button.setToolTip(tip)
            # an action switched off for a reason says it (e.g. signed heights)
            extra = tip.split(" - off: ", 1)[1] if " - off: " in tip else ""
            note.setText(base + (f"  (Off: {extra}.)" if extra and not action.isEnabled() else ""))
        action.changed.connect(sync)
        sync()


class SystemTabs(QWidget):
    """A rail of systems on the left and the chosen system's page; a system
    with parts shows them as tabs."""
    #: the new place, "system" or "system/part"
    moved = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.rail = QListWidget()
        self.rail.setObjectName("systems")
        self.rail.setFixedWidth(112)
        self.rail.setUniformItemSizes(True)
        self.rail.setSpacing(1)
        self.rail.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.rail.setStyleSheet("QListWidget#systems { border: none; } "
                                "QListWidget#systems::item { padding: 7px 6px; }")
        self.stack = QStackedWidget()
        lay.addWidget(self.rail)
        lay.addWidget(self.stack, 1)
        self.keys: List[str] = []
        self.labels: Dict[str, str] = {}
        self.parts: Dict[str, QTabWidget] = {}
        self.part_keys: Dict[str, List[str]] = {}
        self.pages: Dict[str, QWidget] = {}
        self.rail.currentRowChanged.connect(self._row_changed)

    # -- building -----------------------------------------------------------
    def add_system(self, key: str, label: str, widget: Optional[QWidget] = None,
                   tip: str = "") -> None:
        """A system; with no ``widget`` it holds parts, added with
        :meth:`add_part`."""
        if widget is None:
            widget = QTabWidget()
            widget.setDocumentMode(True)
            widget.setUsesScrollButtons(True)
            widget.currentChanged.connect(lambda _i, k=key: self.moved.emit(self.place()))
            self.parts[key] = widget
            self.part_keys[key] = []
        self.keys.append(key)
        self.labels[key] = label
        self.pages[key] = widget
        item = QListWidgetItem(label)
        item.setToolTip(tip or label)
        self.rail.addItem(item)
        self.stack.addWidget(widget)
        if self.rail.currentRow() < 0:
            self.rail.setCurrentRow(0)

    def add_part(self, system: str, key: str, label: str, widget: QWidget) -> None:
        self.parts[system].addTab(widget, label)
        self.part_keys[system].append(key)
        self.pages[f"{system}/{key}"] = widget
        self.labels[f"{system}/{key}"] = label

    # -- moving -------------------------------------------------------------
    def _row_changed(self, row: int) -> None:
        if 0 <= row < len(self.keys):
            self.stack.setCurrentIndex(row)
            self.moved.emit(self.place())

    def show(self, path: str) -> bool:
        """Go to ``"system"`` or ``"system/part"``. False if there's no such place."""
        system, _, part = path.partition("/")
        if system not in self.keys:
            return False
        if part:
            keys = self.part_keys.get(system, [])
            if part not in keys:
                return False
            self.parts[system].setCurrentIndex(keys.index(part))
        self.rail.setCurrentRow(self.keys.index(system))
        return True

    def show_widget(self, widget: QWidget) -> bool:
        for path, w in self.pages.items():
            if w is widget:
                return self.show(path)
        return False

    def place(self) -> str:
        row = self.rail.currentRow()
        if not 0 <= row < len(self.keys):
            return ""
        system = self.keys[row]
        tabs = self.parts.get(system)
        if tabs is None or tabs.currentIndex() < 0:
            return system
        return f"{system}/{self.part_keys[system][tabs.currentIndex()]}"

    def current_page(self) -> Optional[QWidget]:
        p = self.place()
        system = p.split("/", 1)[0]
        return self.pages.get(p) if "/" in p else self.pages.get(system)

    def set_label(self, path: str, text: str) -> None:
        system, _, part = path.partition("/")
        if part:
            i = self.part_keys[system].index(part)
            self.parts[system].setTabText(i, text)
        else:
            self.rail.item(self.keys.index(system)).setText(text)
        self.labels[path] = text

    def paths(self) -> Iterable[str]:
        for k in self.keys:
            yield k
            for part in self.part_keys.get(k, []):
                yield f"{k}/{part}"
