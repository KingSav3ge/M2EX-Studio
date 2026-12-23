"""Dialogs for the Map menu's whole-map operations."""
from __future__ import annotations

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                               QLabel, QSpinBox, QVBoxLayout)

from ..edit import mapops
from ..edit.mapdoc import MapDoc


class DeleteProvinceDialog(QDialog):
    def __init__(self, parent, doc: MapDoc, name: str):
        super().__init__(parent)
        self.setWindowTitle(f"Delete {doc.label(name)}")
        lay = QVBoxLayout(self)
        near = mapops.neighbours(doc, name)
        owner = doc.owner(name)
        text = (f"<b>{doc.label(name)}</b> ({name}) is removed from descr_regions.txt, the names "
                f"file, the lookup file and every campaign's descr_strat.txt"
                + (f" (where {owner} holds it)" if owner else "") +
                ". Its land goes whole to one neighbour. One undo step; Review and save writes it.")
        lab = QLabel(text)
        lab.setWordWrap(True)
        lay.addWidget(lab)
        form = QFormLayout()
        self.heir = QComboBox()
        for n, edges in near:
            self.heir.addItem(f"{doc.label(n)}  ({edges} shared edges, {doc.owner(n) or '-'})", n)
        form.addRow("Its land goes to", self.heir)
        self.keep_port = QCheckBox("Keep its port for the heir if the heir has none")
        self.keep_port.setChecked(True)
        self.keep_port.setVisible(doc.marker_of(name, "port") is not None)
        form.addRow(self.keep_port)
        lay.addLayout(form)
        mentions = mapops.script_mentions(doc, [name, doc.region_named[name].settlement])
        if mentions:
            m = QLabel(f"{len(mentions)} line(s) of scripts or events name it and will need editing "
                       f"by hand:<br>" + "<br>".join(mentions[:6]) + ("<br>..." if len(mentions) > 6 else ""))
            m.setWordWrap(True)
            lay.addWidget(m)
        self.ok = bool(near)
        if not near:
            lay.addWidget(QLabel("It shares an edge with no other province, so there is no one "
                                 "to give its land to."))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Delete")
        bb.button(QDialogButtonBox.Ok).setEnabled(self.ok)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)


class ResizeDialog(QDialog):
    def __init__(self, parent, doc: MapDoc):
        super().__init__(parent)
        self.setWindowTitle("Resize the map")
        lay = QVBoxLayout(self)
        lab = QLabel(f"The map is {doc.width} x {doc.height} tiles. Add open sea (positive) or "
                     f"take tiles away (negative) on each side, or put the same land on more tiles. Every "
                     f"layer and every coordinate in the campaigns' files moves with the map. The result is saved "
                     f"straight away, after you review it, and History can undo it.")
        lab.setWordWrap(True)
        lay.addWidget(lab)
        form = QFormLayout()
        self.sides = {}
        for side in ("north", "south", "west", "east"):
            sp = QSpinBox()
            sp.setRange(-2000, 4000)
            sp.valueChanged.connect(self._size)
            form.addRow(f"{side.capitalize()} (top)" if side == "north" else
                        f"{side.capitalize()} (bottom)" if side == "south" else
                        f"{side.capitalize()} (left)" if side == "west" else f"{side.capitalize()} (right)", sp)
            self.sides[side] = sp
        self.times = QDoubleSpinBox()
        self.times.setRange(1, 8)
        self.times.setSingleStep(0.5)
        self.times.valueChanged.connect(self._size)
        form.addRow("Or as many times as fine", self.times)
        self.result = QLabel("")
        form.addRow("New size", self.result)
        lay.addLayout(form)
        self.doc = doc
        self._size()
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Plan the resize")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _size(self) -> None:
        v = self.values()
        for sp in self.sides.values():
            sp.setEnabled("factor" not in v)
        if "factor" in v:
            from ..edit.mapsize import Finer
            mv = Finer(self.doc.width, self.doc.height, v["factor"])
            self.result.setText(f"{mv.nw} x {mv.nh} tiles")
            return
        self.result.setText(f"{self.doc.width + v['west'] + v['east']} x "
                            f"{self.doc.height + v['north'] + v['south']} tiles")

    def values(self) -> dict:
        if self.times.value() > 1:
            return {"factor": self.times.value()}
        return {k: sp.value() for k, sp in self.sides.items()}
