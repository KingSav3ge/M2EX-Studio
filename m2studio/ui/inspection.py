"""A persistent, read-only summary of what is selected in the Studio."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QLabel,
                              QMessageBox, QPushButton, QVBoxLayout, QWidget)

from ..edit import inspection


class SelectionPanel(QWidget):
    #: the new SelectionInfo, or None when nothing is selected (plugins listen)
    changed = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.doc = None
        self.info = None
        self.target = None
        self.view = "political"
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 12)
        self.title = QLabel()
        font = self.title.font()
        font.setBold(True)
        self.title.setFont(font)
        self.details = QLabel()
        for label in (self.title, self.details):
            label.setTextFormat(Qt.PlainText)
            label.setWordWrap(True)
            label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            lay.addWidget(label)
        row = QHBoxLayout()
        self.copy_btn = QPushButton("Copy for assistant")
        self.copy_btn.setToolTip("Copy this selection's JSON context to paste into a plugin conversation.")
        self.copy_btn.clicked.connect(self.copy_context)
        self.export_btn = QPushButton("Export selection...")
        self.export_btn.setToolTip("Save the selected item's context as JSON to attach to a plugin conversation.")
        self.export_btn.clicked.connect(self.export_context)
        row.addWidget(self.copy_btn)
        row.addWidget(self.export_btn)
        lay.addLayout(row)
        self.clear()

    def set_doc(self, doc):
        self.doc = doc
        self.clear()

    def clear(self):
        self.target = None
        self._display(None)

    def _display(self, info):
        self.info = info
        self.title.setText(info.title if info else "Nothing selected")
        self.details.setText("\n".join(f"{name}: {value}" for name, value in info.rows) if info else
                             "Click a map tile, province, object or character to inspect it.")
        self.copy_btn.setEnabled(info is not None)
        self.export_btn.setEnabled(info is not None)
        self.changed.emit(info)

    def context_json(self):
        if self.doc is None or self.info is None:
            return ""
        return json.dumps(inspection.context(self.doc, self.info), ensure_ascii=False, indent=2) + "\n"

    def copy_context(self):
        text = self.context_json()
        if text:
            QApplication.clipboard().setText(text)

    def export_context(self):
        text = self.context_json()
        if not text:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export selection context",
                                             "m2ex-selection.json", "JSON files (*.json)")
        if not path:
            return
        try:
            Path(path).write_text(text, encoding="utf-8")
        except OSError as exc:
            QMessageBox.warning(self, "Selection export", str(exc))

    def show_tile(self, x, y, view):
        self.view = view
        self.target = ("tile", (x, y))
        self.refresh()

    def show_province(self, name):
        self.target = ("province", name)
        self.refresh()

    def show_object(self, item):
        self.target = ("object", (item.kind, item.type, item.x, item.y, item.extra))
        self.refresh()

    def show_character(self, item):
        self.target = ("character", (item.faction, item.name, item.kind, item.x, item.y))
        self.refresh()

    def refresh(self, view=None):
        if view is not None:
            self.view = view
        info = None
        d = self.doc
        if d is not None and self.target is not None:
            kind, value = self.target
            if kind == "tile":
                info = inspection.tile(d, *value, self.view)
            elif kind == "province":
                info = inspection.province(d, value)
            elif d.strat is not None:
                if kind == "object":
                    item = next((o for o in d.strat.objects
                                 if (o.kind, o.type, o.x, o.y, o.extra) == value), None)
                    info = inspection.object_info(d, item) if item else None
                else:
                    item = next((c for c in d.strat.characters()
                                 if (c.faction, c.name, c.kind, c.x, c.y) == value), None)
                    info = inspection.character_info(d, item) if item else None
        if info is None:
            self.target = None
        self._display(info)
