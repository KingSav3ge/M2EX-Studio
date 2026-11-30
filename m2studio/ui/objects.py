"""The Objects tab: resources, forts and watchtowers from descr_strat.txt."""
from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from ..edit import objects as O
from ..edit.mapdoc import MapDoc, StudioError


class ObjectsPanel(QWidget):
    """Lists objects; puts the canvas into place/move mode for the next click."""
    jump = Signal(int, int)
    chosen = Signal(object)
    message = Signal(str)
    mode_changed = Signal(str)          # "", "place" or "move"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.doc: Optional[MapDoc] = None
        self.mode = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        row = QHBoxLayout()
        self.show_kind = QComboBox()
        self.show_kind.addItem("Everything", "")
        for k in O.KINDS:
            self.show_kind.addItem(k.capitalize() + "s", k)
        self.show_kind.currentIndexChanged.connect(self.refresh)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find a type...")
        self.find.textChanged.connect(self.refresh)
        row.addWidget(self.show_kind)
        row.addWidget(self.find, 1)
        lay.addLayout(row)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Object", "Type", "Game x, y", "Line"])
        self.tree.setRootIsDecorated(False)
        self.tree.itemDoubleClicked.connect(self._go)
        self.tree.currentItemChanged.connect(self._selected)
        self.tree.header().setSectionResizeMode(1, QHeaderView.Stretch)
        lay.addWidget(self.tree, 1)
        self.count = QLabel("")
        lay.addWidget(self.count)

        form = QFormLayout()
        self.kind = QComboBox()
        for k in O.KINDS:
            self.kind.addItem(k.capitalize(), k)
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self.type = QComboBox()
        self.type.setEditable(True)
        self.culture = QLineEdit()
        self.culture.setPlaceholderText("e.g. northern_european (forts only)")
        form.addRow("New", self.kind)
        form.addRow("Type", self.type)
        form.addRow("Culture", self.culture)
        lay.addLayout(form)
        row = QHBoxLayout()
        self.place_btn = QPushButton("Place on the map")
        self.place_btn.setCheckable(True)
        self.place_btn.toggled.connect(lambda on: self._set_mode("place" if on else ""))
        self.move_btn = QPushButton("Move selected")
        self.move_btn.setCheckable(True)
        self.move_btn.toggled.connect(lambda on: self._set_mode("move" if on else ""))
        self.del_btn = QPushButton("Delete selected")
        self.del_btn.clicked.connect(self._delete)
        row.addWidget(self.place_btn)
        row.addWidget(self.move_btn)
        row.addWidget(self.del_btn)
        lay.addLayout(row)
        self.scatter_btn = QPushButton("Scatter resources...")
        lay.addWidget(self.scatter_btn)
        self.hint = QLabel("")
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)

    def set_doc(self, doc: Optional[MapDoc]) -> None:
        self.doc = doc
        self._set_mode("")
        self._kind_changed()
        self.refresh()

    def _kind_changed(self, *_):
        k = self.kind.currentData()
        self.type.clear()
        if self.doc:
            if k == "resource":
                self.type.addItems(O.resource_types(self.doc))
            elif k == "fort":
                self.type.addItems(O.fort_types(self.doc))
        self.type.setEnabled(k != "watchtower")
        self.culture.setEnabled(k == "fort")

    def refresh(self, *_):
        with QSignalBlocker(self.tree):
            self._refresh()

    def _refresh(self):
        self.tree.clear()
        if not self.doc or not self.doc.strat:
            self.count.setText("This campaign has no descr_strat.txt." if self.doc else "")
            return
        want = self.show_kind.currentData()
        text = self.find.text().strip().lower()
        n = 0
        for o in self.doc.strat.objects:
            if want and o.kind != want:
                continue
            if text and text not in o.type.lower():
                continue
            it = QTreeWidgetItem([o.kind, o.type, f"{o.x}, {o.y}", str(o.line + 1)])
            it.setData(0, Qt.UserRole, o.line)
            self.tree.addTopLevelItem(it)
            n += 1
        self.count.setText(f"{n} of {len(self.doc.strat.objects)} objects")

    def selected(self):
        it = self.tree.currentItem()
        if it is None or not self.doc or not self.doc.strat:
            return None
        line = it.data(0, Qt.UserRole)
        return next((o for o in self.doc.strat.objects if o.line == line), None)

    def _selected(self, *_):
        item = self.selected()
        if item is not None:
            self.chosen.emit(item)

    def _go(self, it, _c):
        o = self.selected()
        if o:
            self.jump.emit(*self.doc.image_xy(o.x, o.y))

    def _set_mode(self, mode: str) -> None:
        if mode == "move" and self.selected() is None:
            self.hint.setText("Select an object in the list first.")
            mode = ""
        self.mode = mode
        for b, m in ((self.place_btn, "place"), (self.move_btn, "move")):
            b.blockSignals(True)
            b.setChecked(self.mode == m)
            b.blockSignals(False)
        self.hint.setText({"place": "Click a land tile to place it (painting must be off).",
                           "move": "Click the tile to move it to."}.get(mode, ""))
        self.mode_changed.emit(self.mode)

    def map_click(self, x: int, y: int) -> bool:
        """The window passes map clicks here first; True if used."""
        if not self.mode or not self.doc:
            return False
        try:
            if self.mode == "place":
                k = self.kind.currentData()
                culture = self.culture.text().strip()
                msg = O.add(self.doc, k, x, y, self.type.currentText().strip() if k != "watchtower" else "",
                            f"culture {culture}" if k == "fort" and culture else "")
            else:
                msg = O.move(self.doc, self.selected(), x, y)
                self._set_mode("")
        except StudioError as exc:
            msg = str(exc)
        self.refresh()
        self.message.emit(msg)
        return True

    def _delete(self) -> None:
        o = self.selected()
        if o is None:
            QMessageBox.information(self, "Delete", "Select an object in the list first.")
            return
        try:
            self.message.emit(O.delete(self.doc, o))
        except StudioError as exc:
            QMessageBox.warning(self, "Delete", str(exc))
        self.refresh()


class ScatterDialog(QDialog):
    def __init__(self, parent, doc: MapDoc, selected: Optional[str]):
        super().__init__(parent)
        self.setWindowTitle("Scatter resources")
        self.doc = doc
        lay = QVBoxLayout(self)
        lab = QLabel("New resources on random land tiles: not water, impassable, a river or a "
                     "settlement. Set how many of each type; one undo step.")
        lab.setWordWrap(True)
        lay.addWidget(lab)
        types = O.resource_types(doc)
        self.table = QTableWidget(len(types), 2)
        self.table.setHorizontalHeaderLabels(["Resource", "How many"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for i, t in enumerate(types):
            self.table.setItem(i, 0, QTableWidgetItem(t))
            sp = QSpinBox()
            sp.setRange(0, 5000)
            self.table.setCellWidget(i, 1, sp)
        lay.addWidget(self.table, 1)
        form = QFormLayout()
        self.spacing = QSpinBox()
        self.spacing.setRange(1, 200)
        self.spacing.setValue(4)
        self.away = QSpinBox()
        self.away.setRange(0, 50)
        self.away.setValue(2)
        self.only = QCheckBox(f"Only inside {doc.label(selected)}" if selected else "Only inside the selected province")
        self.only.setEnabled(bool(selected))
        self.selected = selected
        self.seed = QSpinBox()
        self.seed.setRange(0, 999999)
        form.addRow("At least this many tiles apart", self.spacing)
        form.addRow("Tiles clear of settlements and ports", self.away)
        form.addRow(self.only)
        form.addRow("Random seed (same seed, same result)", self.seed)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Scatter")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def counts(self) -> dict:
        out = {}
        for i in range(self.table.rowCount()):
            n = self.table.cellWidget(i, 1).value()
            if n:
                out[self.table.item(i, 0).text()] = n
        return out

    def job(self):
        counts = self.counts()
        if not counts:
            return None
        doc, sp, aw = self.doc, self.spacing.value(), self.away.value()
        provs = [self.selected] if self.only.isChecked() and self.selected else []
        seed = self.seed.value()
        return lambda: O.scatter_plan(doc, counts, sp, aw, provs, seed)
