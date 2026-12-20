"""Map > New map and campaign: the form."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QPushButton, QSpinBox,
                               QStackedWidget, QVBoxLayout, QWidget)
from PySide6.QtCore import Qt

from ..edit import newmap as N
from ..edit.mapdoc import MapDoc
from ..game.moddata import ModData
from ..game.strat import StratFile


class NewMapDialog(QDialog):
    def __init__(self, parent, doc: MapDoc):
        super().__init__(parent)
        self.setWindowTitle("New map and campaign")
        self.doc = doc
        self.box = None
        lay = QVBoxLayout(self)
        intro = QLabel("Makes a new campaign on a map of its own: every layer, the provinces with their "
                       "settlements and ports, names, owners and leaders. It goes in the new campaign's "
                       "folder, which the game reads before the base map; the base map and the other "
                       "campaigns are not touched. You review every file before anything is written.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        form = QFormLayout()
        self.name = QLineEdit()
        self.name.setPlaceholderText("new_lands (one word: the folder and menu key)")
        form.addRow("Campaign name", self.name)
        self.title = QLineEdit()
        form.addRow("Menu title", self.title)
        self.blurb = QLineEdit()
        form.addRow("Menu blurb", self.blurb)
        self.template = QComboBox()
        self.template.addItems(doc.mod.campaigns())
        self.template.setCurrentText(doc.campaign)
        self.template.setToolTip("Its menu pictures and other files are copied; its factions' starting "
                                 "lines (money, AI) are used")
        self.template.currentTextChanged.connect(self._factions)
        form.addRow("Copy the rest from", self.template)
        size = QHBoxLayout()
        self.w = QSpinBox()
        self.h = QSpinBox()
        for sp, v in ((self.w, min(max(doc.width, 160), 400)), (self.h, min(max(doc.height, 120), 300))):
            sp.setRange(N.MIN_SIDE, N.MAX_SIDE)
            sp.setValue(v)
            size.addWidget(sp)
        size.insertWidget(1, QLabel("x"))
        size.addWidget(QLabel("tiles"))
        size.addStretch(1)
        form.addRow("Size", size)
        self.provinces = QSpinBox()
        self.provinces.setRange(1, N.MAX_PROVINCES)
        self.provinces.setValue(40)
        form.addRow("Provinces", self.provinces)
        self.rivers = QCheckBox("Rivers from the heights (where water gathers running to the sea)")
        form.addRow(self.rivers)
        self.climate = QComboBox()
        self.climate.addItem("By ground type (suggested from the climate names)", "")
        for c in doc.climates:
            if c.rgb:
                self.climate.addItem(c.label, c.code)
        form.addRow("Climate", self.climate)
        lay.addLayout(form)

        land = QGroupBox("The land")
        ll = QVBoxLayout(land)
        self.land = QComboBox()
        self.land.addItem("An island grown from noise", "island")
        self.land.addItem("A picture (its sea colour is sea, brightness is height)", "picture")
        self.land.addItem("The real world under a box (internet needed)", "real")
        ll.addWidget(self.land)
        self.pages = QStackedWidget()
        # island
        pg = QWidget()
        f = QFormLayout(pg)
        self.share = QSpinBox()
        self.share.setRange(5, 90)
        self.share.setValue(45)
        self.share.setSuffix(" % land")
        f.addRow("Island size", self.share)
        row = QHBoxLayout()
        self.seed = QSpinBox()
        self.seed.setRange(1, 999999)
        self.seed.setValue(1)
        another = QPushButton("Another")
        another.clicked.connect(lambda: self.seed.setValue(self.seed.value() % 999999 + 1))
        row.addWidget(self.seed)
        row.addWidget(another)
        row.addStretch(1)
        f.addRow("Seed", row)
        self.pages.addWidget(pg)
        # picture
        pg = QWidget()
        f = QFormLayout(pg)
        row = QHBoxLayout()
        self.picture = QLineEdit()
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._pick_picture)
        row.addWidget(self.picture)
        row.addWidget(browse)
        f.addRow("Picture", row)
        self.tolerance = QSpinBox()
        self.tolerance.setRange(0, 255)
        self.tolerance.setValue(40)
        f.addRow("Sea colour tolerance", self.tolerance)
        self.land_method = QComboBox()
        for label, code in (("the sea colour (the commonest)", "colour"), ("automatic", "auto"),
                            ("the colour round the edge is sea", "border"), ("brightness", "brightness"),
                            ("a land mask picture", "mask")):
            self.land_method.addItem(label, code)
        f.addRow("Tell land from sea by", self.land_method)
        mrow = QHBoxLayout()
        self.mask = QLineEdit()
        self.mask.setPlaceholderText("white land, black sea")
        mb = QPushButton("Browse...")
        mb.clicked.connect(self._pick_mask)
        mrow.addWidget(self.mask)
        mrow.addWidget(mb)
        f.addRow("Land mask", mrow)
        self.threshold = QSpinBox()
        self.threshold.setRange(0, 255)
        self.threshold.setValue(128)
        f.addRow("Brightness / mask threshold", self.threshold)
        self.swap = QCheckBox("Swap land and sea")
        f.addRow(self.swap)
        self.cleanup = QSpinBox()
        self.cleanup.setRange(0, 6)
        self.cleanup.setValue(1)
        f.addRow("Coast smoothing passes", self.cleanup)
        self.islands = QSpinBox()
        self.islands.setRange(0, 10000)
        self.islands.setSuffix(" tiles")
        f.addRow("Drop islands smaller than", self.islands)
        self.pages.addWidget(pg)
        # real world
        pg = QWidget()
        f = QVBoxLayout(pg)
        row = QHBoxLayout()
        self.box_label = QLabel("No box yet.")
        setbox = QPushButton("Set the box...")
        setbox.clicked.connect(self._set_box)
        row.addWidget(self.box_label, 1)
        row.addWidget(setbox)
        f.addLayout(row)
        self.osm = {}
        orow = QHBoxLayout()
        orow.addWidget(QLabel("From OpenStreetMap:"))
        for key, label, on in (("rivers", "rivers", True), ("cliffs", "cliffs", False),
                               ("volcanoes", "volcanoes", False), ("forests", "forests", True),
                               ("wetlands", "wetlands", False)):
            cb = QCheckBox(label)
            cb.setChecked(on)
            self.osm[key] = cb
            orow.addWidget(cb)
        orow.addStretch(1)
        f.addLayout(orow)
        krow = QHBoxLayout()
        self.koppen = QLineEdit()
        self.koppen.setPlaceholderText("optional: a Koppen-Geiger GeoTIFF for the climates")
        kb = QPushButton("Browse...")
        kb.clicked.connect(self._pick_koppen)
        krow.addWidget(self.koppen)
        krow.addWidget(kb)
        f.addLayout(krow)
        self.pages.addWidget(pg)
        self.land.currentIndexChanged.connect(self.pages.setCurrentIndex)
        ll.addWidget(self.pages)
        lay.addWidget(land)

        fg = QGroupBox("Factions (each gets one province and a leader; the rebels hold the rest)")
        fl = QVBoxLayout(fg)
        self.factions = QListWidget()
        self.factions.setMaximumHeight(150)
        fl.addWidget(self.factions)
        lay.addWidget(fg)
        self._factions()

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Make it...")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.resize(640, 720)

    def _factions(self, *_):
        self.factions.clear()
        md = ModData(self.doc.mod.data)
        names = [f for f in md.names_of("factions") if f != "slave"]
        playable = set()
        t = self.template.currentText()
        if t:
            p = self.doc.mod.campaign_dir(t) / "descr_strat.txt"
            if p.is_file():
                sf = StratFile.read(p)
                playable = set(sf.lists.get("playable", []))
                for f in sf.faction_names():
                    if f not in names and f != "slave":
                        names.append(f)
        for f in names:
            it = QListWidgetItem(f)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if f in playable else Qt.Unchecked)
            self.factions.addItem(it)

    def _pick_picture(self):
        p, _ = QFileDialog.getOpenFileName(self, "Picture", "", "Pictures (*.png *.jpg *.jpeg *.bmp *.tga *.tif *.tiff)")
        if p:
            self.picture.setText(p)

    def _pick_koppen(self):
        p, _ = QFileDialog.getOpenFileName(self, "Koppen-Geiger map", "", "GeoTIFF (*.tif *.tiff)")
        if p:
            self.koppen.setText(p)

    def _set_box(self):
        from .generators import BoxDialog
        dlg = BoxDialog(self, self.doc, size=(self.w.value(), self.h.value()), start=self.box)
        if dlg.exec() == QDialog.Accepted:
            b = dlg.box()
            bad = b.problems()
            if bad:
                QMessageBox.warning(self, "Real-world box", "; ".join(bad))
                return
            self.box = b
            self.box_label.setText(f"North {b.north:g}, south {b.south:g}, west {b.west:g}, east {b.east:g}"
                                   + (f", turned {b.rotation:g} degrees" if b.rotation else ""))

    def _pick_mask(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Land mask", self.mask.text() or self.picture.text(),
                                           "Pictures (*.png *.jpg *.jpeg *.bmp *.tga *.tif *.tiff)")
        if p:
            self.mask.setText(p)
            self.land_method.setCurrentIndex(self.land_method.findData("mask"))

    def spec(self, fetch=None, ask=None) -> N.NewMapSpec:
        picked = [self.factions.item(i).text() for i in range(self.factions.count())
                  if self.factions.item(i).checkState() == Qt.Checked]
        land = self.land.currentData()
        return N.NewMapSpec(
            campaign=self.name.text().strip(), width=self.w.value(), height=self.h.value(), land=land,
            share=self.share.value() / 100.0, seed=self.seed.value(),
            picture=Path(self.picture.text()) if self.picture.text().strip() else None,
            tolerance=self.tolerance.value(), land_method=self.land_method.currentData(),
            threshold=self.threshold.value(), mask=Path(self.mask.text()) if self.mask.text().strip() else None,
            invert_land=self.swap.isChecked(), cleanup=self.cleanup.value(), min_island=self.islands.value(),
            rivers=self.rivers.isChecked(), box=self.box, fetch=fetch,
            osm=[k for k, cb in self.osm.items() if cb.isChecked()] if land == "real" else None,
            ask=ask, koppen=Path(self.koppen.text()) if self.koppen.text().strip() else None,
            provinces=self.provinces.value(), factions=picked, template=self.template.currentText(),
            climate=self.climate.currentData(), title=self.title.text().strip(),
            blurb=self.blurb.text().strip())

    def _ok(self):
        problems = N.check_spec(self.doc, self.spec(fetch=object()))
        if problems:
            QMessageBox.warning(self, "New map and campaign", "\n\n".join(problems))
            return
        self.accept()
