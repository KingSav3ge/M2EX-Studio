"""Dialogs for the Generate menu. Each returns a function that computes a
:class:`GenResult` (run off the window's thread), or None if cancelled."""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QPushButton, QRadioButton, QSpinBox,
                               QVBoxLayout, QWidget)

from ..edit import generate as G
from ..edit.mapdoc import MapDoc
from ..game import vocab
from .painting import swatch


class _Base(QDialog):
    def __init__(self, parent, title: str, intro: str):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.lay = QVBoxLayout(self)
        lab = QLabel(intro + "<br><br>The result shows on the map at once as one undo step; "
                     "Review and save keeps it.")
        lab.setWordWrap(True)
        self.lay.addWidget(lab)

    def finish(self) -> None:
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Generate")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        self.lay.addWidget(bb)


class GroundDialog(_Base):
    def __init__(self, parent, doc: MapDoc):
        super().__init__(parent, "Ground types from heights",
                         "Each land corner of map_ground_types.tga gets the ground type of its "
                         "height band. Bands go up to the grey given; the last must reach 255.")
        grid = QGridLayout()
        grid.addWidget(QLabel("<b>Ground type</b>"), 0, 0)
        grid.addWidget(QLabel("<b>up to height</b>"), 0, 1)
        self.rows = []
        land_types = [s for s in vocab.GROUND_TYPES if s.code not in vocab.WATER_GROUND]
        for i, (code, top) in enumerate(G.GROUND_BANDS):
            cb = QComboBox()
            for s in land_types:
                cb.addItem(swatch(s.rgb), s.label, s.code)
            cb.setCurrentIndex(cb.findData(code))
            sp = QSpinBox()
            sp.setRange(1, 255)
            sp.setValue(top)
            grid.addWidget(cb, i + 1, 0)
            grid.addWidget(sp, i + 1, 1)
            self.rows.append((cb, sp))
        self.lay.addLayout(grid)
        self.keep = QCheckBox("Keep forests, swamps, wilderness and impassable land as they are")
        self.keep.setChecked(True)
        self.lay.addWidget(self.keep)
        self.sea = QCheckBox("Also type the sea by distance from land")
        row = QHBoxLayout()
        row.addWidget(self.sea)
        self.shallow = QSpinBox()
        self.shallow.setRange(1, 50)
        self.shallow.setValue(3)
        self.deep = QSpinBox()
        self.deep.setRange(2, 200)
        self.deep.setValue(12)
        row.addWidget(QLabel("shallow to"))
        row.addWidget(self.shallow)
        row.addWidget(QLabel("tiles, deep to"))
        row.addWidget(self.deep)
        row.addStretch(1)
        self.lay.addLayout(row)
        self.finish()
        self.doc = doc

    def job(self) -> Callable:
        bands = [(cb.currentData(), sp.value()) for cb, sp in self.rows]
        keep = G.KEEPABLE if self.keep.isChecked() else ()
        sea, sh, dp = self.sea.isChecked(), self.shallow.value(), self.deep.value()
        doc = self.doc
        return lambda: G.ground_from_heights(doc, bands, keep, sea, sh, dp)


class ClimatesDialog(_Base):
    def __init__(self, parent, doc: MapDoc):
        super().__init__(parent, "Climates from ground types",
                         "Every corner of map_climates.tga with a given ground type gets the "
                         "climate chosen for it. The choices start from names in this mod's "
                         "descr_climates.txt; '(leave)' keeps what is there.")
        self.doc = doc
        clims = [c for c in doc.climates if c.rgb]
        sug = G.suggest_climates(doc)
        form = QFormLayout()
        self.rows = {}
        for s in vocab.GROUND_TYPES:
            if s.code in vocab.WATER_GROUND:
                continue
            cb = QComboBox()
            cb.addItem("(leave)", "")
            for c in clims:
                cb.addItem(swatch(c.rgb), c.label, c.code)
            i = cb.findData(sug.get(s.code, ""))
            cb.setCurrentIndex(max(0, i))
            form.addRow(s.label, cb)
            self.rows[s.code] = cb
        self.lay.addLayout(form)
        row = QHBoxLayout()
        self.fill_on = QCheckBox("Instead, set every corner (sea too) to")
        self.fill = QComboBox()
        for c in clims:
            self.fill.addItem(swatch(c.rgb), c.label, c.code)
        row.addWidget(self.fill_on)
        row.addWidget(self.fill)
        row.addStretch(1)
        self.lay.addLayout(row)
        self.finish()

    def job(self) -> Callable:
        mapping = {g: cb.currentData() for g, cb in self.rows.items()}
        fill = self.fill.currentData() if self.fill_on.isChecked() else ""
        doc = self.doc
        return lambda: G.climates_from_ground(doc, mapping, fill)


class AdjustDialog(_Base):
    def __init__(self, parent, doc: MapDoc):
        super().__init__(parent, "Adjust heights",
                         "Changes the height of land only; water corners never move, so the "
                         "coastline stays where it is.")
        self.doc = doc
        form = QFormLayout()
        self.bright = QSpinBox()
        self.bright.setRange(-100, 100)
        self.contrast = QSpinBox()
        self.contrast.setRange(-100, 100)
        self.gamma = QDoubleSpinBox()
        self.gamma.setRange(0.1, 3.0)
        self.gamma.setSingleStep(0.05)
        self.gamma.setValue(1.0)
        self.equalize = QCheckBox("Spread the land's heights evenly first (equalize)")
        self.low = QSpinBox()
        self.low.setRange(1, 254)
        self.low.setValue(1)
        self.high = QSpinBox()
        self.high.setRange(2, 255)
        self.high.setValue(255)
        form.addRow("Brightness", self.bright)
        form.addRow("Contrast", self.contrast)
        form.addRow("Gamma (above 1 lifts the lowlands)", self.gamma)
        form.addRow(self.equalize)
        form.addRow("Lowest land height", self.low)
        form.addRow("Highest land height", self.high)
        self.lay.addLayout(form)
        self.finish()

    def job(self) -> Callable:
        a = (self.bright.value(), self.contrast.value(), self.gamma.value(),
             self.equalize.isChecked(), self.low.value(), self.high.value())
        doc = self.doc
        return lambda: G.adjust_heights(doc, *a)


class PictureDialog(_Base):
    def __init__(self, parent, doc: MapDoc):
        super().__init__(parent, "Land and heights from a picture",
                         "The picture (PNG, JPG, BMP, TGA) is stretched over the whole map and "
                         "its brightness becomes land height.")
        self.doc = doc
        row = QHBoxLayout()
        self.path = QLineEdit()
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._browse)
        row.addWidget(self.path, 1)
        row.addWidget(browse)
        self.lay.addLayout(row)
        self.keep = QRadioButton("Keep the current coastline (heights of land only)")
        self.decide = QRadioButton("The picture decides land and sea (heights and ground types)")
        self.keep.setChecked(True)
        self.lay.addWidget(self.keep)
        self.lay.addWidget(self.decide)
        form = QFormLayout()
        self.sea_auto = QCheckBox("Sea is the picture's commonest colour")
        self.sea_auto.setChecked(True)
        self.sea_btn = QPushButton("Pick the sea colour...")
        self.sea_btn.clicked.connect(self._pick)
        self.sea_rgb = (0, 0, 255)
        self.tol = QSpinBox()
        self.tol.setRange(0, 255)
        self.tol.setValue(40)
        sr = QHBoxLayout()
        sr.addWidget(self.sea_auto)
        sr.addWidget(self.sea_btn)
        form.addRow(sr)
        form.addRow("Sea colour tolerance", self.tol)
        self.method = QComboBox()
        for label, code in (("the sea colour (above)", "colour"),
                            ("automatic (the two sides of the commonest colour)", "auto"),
                            ("the colour round the picture's edge is sea (tolerance above)", "border"),
                            ("brightness: at or above the threshold is land", "brightness"),
                            ("a land mask picture (white land, black sea)", "mask")):
            self.method.addItem(label, code)
        form.addRow("Tell land from sea by", self.method)
        mrow = QHBoxLayout()
        self.mask = QLineEdit()
        self.mask.setPlaceholderText("mask picture (for the mask way)")
        mb = QPushButton("Browse...")
        mb.clicked.connect(self._browse_mask)
        mrow.addWidget(self.mask)
        mrow.addWidget(mb)
        form.addRow("Land mask", mrow)
        self.threshold = QSpinBox()
        self.threshold.setRange(0, 255)
        self.threshold.setValue(128)
        form.addRow("Brightness / mask threshold", self.threshold)
        self.swap = QCheckBox("Swap land and sea after telling them apart")
        form.addRow(self.swap)
        self.cleanup = QSpinBox()
        self.cleanup.setRange(0, 6)
        self.cleanup.setValue(1)
        form.addRow("Coast smoothing passes", self.cleanup)
        self.islands = QSpinBox()
        self.islands.setRange(0, 10000)
        self.islands.setValue(0)
        self.islands.setSuffix(" tiles")
        form.addRow("Drop islands smaller than", self.islands)
        self.low = QSpinBox()
        self.low.setRange(1, 254)
        self.low.setValue(1)
        self.high = QSpinBox()
        self.high.setRange(2, 255)
        self.high.setValue(255)
        self.invert = QCheckBox("Dark is high")
        form.addRow("Lowest land height", self.low)
        form.addRow("Highest land height", self.high)
        form.addRow(self.invert)
        self.lay.addLayout(form)
        self.finish()

    def _browse(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Picture", self.path.text(),
                                           "Pictures (*.png *.jpg *.jpeg *.bmp *.tga *.tif *.tiff)")
        if p:
            self.path.setText(p)

    def _browse_mask(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Land mask", self.mask.text() or self.path.text(),
                                           "Pictures (*.png *.jpg *.jpeg *.bmp *.tga *.tif *.tiff)")
        if p:
            self.mask.setText(p)
            self.method.setCurrentIndex(self.method.findData("mask"))

    def _pick(self) -> None:
        c = QColorDialog.getColor(QColor(*self.sea_rgb), self, "Sea colour in the picture")
        if c.isValid():
            self.sea_rgb = (c.red(), c.green(), c.blue())
            self.sea_auto.setChecked(False)
            self.sea_btn.setIcon(swatch(self.sea_rgb))

    def job(self) -> Optional[Callable]:
        path = self.path.text().strip()
        if not path:
            return None
        keep = self.keep.isChecked()
        sea = None if self.sea_auto.isChecked() else self.sea_rgb
        a = (self.low.value(), self.high.value(), self.invert.isChecked(), sea, self.tol.value())
        kw = dict(land_method=self.method.currentData(), threshold=self.threshold.value(),
                  mask_path=Path(self.mask.text()) if self.mask.text().strip() else None,
                  invert_land=self.swap.isChecked(), cleanup=self.cleanup.value(), min_island=self.islands.value())
        doc = self.doc
        return lambda: G.heights_from_picture(doc, Path(path), keep, a[0], a[1], a[2], a[3], a[4], **kw)


class LatitudeDialog(_Base):
    def __init__(self, parent, doc: MapDoc):
        super().__init__(parent, "Climates by latitude",
                         "Land corners get the climate of their latitude band (north or south of the equator "
                         "alike), from the map's bottom latitude to its top one; sea is left as it is. The "
                         "bands start from this mod's climate names.")
        self.doc = doc
        clims = [c for c in doc.climates if c.rgb]
        form = QFormLayout()
        self.lo, self.hi = QDoubleSpinBox(), QDoubleSpinBox()
        for sb, v in ((self.lo, doc.terrain.latitude_min), (self.hi, doc.terrain.latitude_max)):
            sb.setRange(-90, 90)
            sb.setDecimals(1)
            sb.setValue(v)
            sb.setSuffix(" degrees")
        form.addRow("Bottom of the map", self.lo)
        form.addRow("Top of the map", self.hi)
        sug = G.suggest_latitude_bands(doc)
        self.rows = []
        for i in range(7):
            row = QHBoxLayout()
            top = QDoubleSpinBox()
            top.setRange(0, 90)
            top.setSuffix(" degrees")
            cb = QComboBox()
            cb.addItem("(not used)", "")
            for c in clims:
                cb.addItem(swatch(c.rgb), c.label, c.code)
            if i < len(sug):
                top.setValue(sug[i][0])
                cb.setCurrentIndex(max(0, cb.findData(sug[i][1])))
            row.addWidget(QLabel("up to"))
            row.addWidget(top)
            row.addWidget(cb, 1)
            form.addRow(f"Band {i + 1}", row)
            self.rows.append((top, cb))
        self.mount = QComboBox()
        self.mount.addItem("(as their latitude)", "")
        for c in clims:
            self.mount.addItem(swatch(c.rgb), c.label, c.code)
        form.addRow("Mountains", self.mount)
        self.lay.addLayout(form)
        self.finish()

    def job(self) -> Optional[Callable]:
        doc = self.doc
        bands = [(t.value(), cb.currentData()) for t, cb in self.rows if cb.currentData()]
        lo, hi, mt = self.lo.value(), self.hi.value(), self.mount.currentData()
        return lambda: G.climates_by_latitude(doc, bands, lo, hi, mt)


class ScaleDialog(_Base):
    def __init__(self, parent, doc: MapDoc):
        super().__init__(parent, "Scale land heights",
                         "Every land height times a percentage: the relief keeps its shape, the sea "
                         "and the coastline are untouched (land never goes below 1).")
        form = QFormLayout()
        self.pct = QDoubleSpinBox()
        self.pct.setRange(1, 400)
        self.pct.setValue(50)
        self.pct.setSuffix(" %")
        form.addRow("Scale to", self.pct)
        self.lay.addLayout(form)
        self.finish()
        self.doc = doc

    def job(self) -> Optional[Callable]:
        doc, pct = self.doc, self.pct.value()
        return lambda: G.scale_land_heights(doc, pct)


class RiversDialog(_Base):
    def __init__(self, parent, doc: MapDoc):
        super().__init__(parent, "Rivers from the heights",
                         "Rivers where water gathers running downhill to the sea: each land tile drains "
                         "to its lowest side neighbour, and tiles enough land drains through become "
                         "river. Every river is one tile wide, joined side to side, with a source at the "
                         "top of each branch, no loops, and clear of settlements, ports and other "
                         "features.")
        form = QFormLayout()
        self.drain = QSpinBox()
        self.drain.setRange(0, 100000)
        self.drain.setValue(0)
        self.drain.setSpecialValueText("automatic (about 1 in 1000 of the land)")
        self.drain.setSuffix(" tiles")
        form.addRow("A tile is river when at least this much drains through it", self.drain)
        self.length = QSpinBox()
        self.length.setRange(1, 1000)
        self.length.setValue(6)
        self.length.setSuffix(" tiles")
        form.addRow("Shortest river", self.length)
        self.most = QSpinBox()
        self.most.setRange(0, 5000)
        self.most.setSpecialValueText("no limit")
        form.addRow("At most this many rivers (the biggest first)", self.most)
        self.replace = QCheckBox("Take the map's present rivers away first")
        form.addRow(self.replace)
        self.lay.addLayout(form)
        self.finish()
        self.doc = doc

    def job(self) -> Optional[Callable]:
        doc = self.doc
        a = (self.drain.value(), self.length.value(), self.replace.isChecked(), self.most.value())
        return lambda: G.rivers_from_heights(doc, a[0], a[1], a[2], a[3])


DIALOGS = {
    "latitude": (LatitudeDialog, "climates"),
    "scale": (ScaleDialog, "heights"),
    "rivers": (RiversDialog, "features"),
    "ground": (GroundDialog, "ground_types"),
    "climates": (ClimatesDialog, "climates"),
    "adjust": (AdjustDialog, "heights"),
    "picture": (PictureDialog, "heights"),
}


# ---------------------------------------------------------------------------
# the real world

from ..edit import realworld as RW  # noqa: E402


class BoxDialog(QDialog):
    def __init__(self, parent, doc: MapDoc, size=None, start=None):
        super().__init__(parent)
        self.setWindowTitle("Real-world box")
        self.doc = doc
        self.size = size or (doc.width, doc.height)
        lay = QVBoxLayout(self)
        box, where = (start, "the new map's form") if start is not None else RW.load_box(doc)
        lab = QLabel("Where on Earth the map lies, in degrees. Longitude runs evenly across the "
                     "map and latitude follows the Mercator projection (like web maps). Saved "
                     "inside the mod, in .m2ex-studio/realworld.json."
                     + (f"<br>Now: from {where}." if where else "<br>No box yet."))
        lab.setWordWrap(True)
        lay.addWidget(lab)
        form = QFormLayout()
        self.spins = {}
        for k, lo, hi, v in (("north", -85, 85, 60), ("south", -85, 85, 30),
                             ("west", -180, 180, -15), ("east", -180, 180, 45)):
            sp = QDoubleSpinBox()
            sp.setRange(lo, hi)
            sp.setDecimals(4)
            sp.setValue(getattr(box, k) if box else v)
            sp.valueChanged.connect(self._shape)
            form.addRow(k.capitalize(), sp)
            self.spins[k] = sp
        self.rotation = QDoubleSpinBox()
        self.rotation.setRange(-180, 180)
        self.rotation.setDecimals(2)
        self.rotation.setSuffix(" degrees")
        self.rotation.setToolTip("Turns the map about the box's centre; positive is clockwise on screen")
        self.rotation.setValue(box.rotation if box else 0.0)
        self.rotation.valueChanged.connect(self._shape)
        form.addRow("Rotation", self.rotation)
        self.shape = QLabel("")
        self.shape.setWordWrap(True)
        form.addRow(self.shape)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._shape()

    def box(self) -> RW.Box:
        return RW.Box(*(self.spins[k].value() for k in ("north", "south", "west", "east")),
                      self.rotation.value())

    def _shape(self, *_):
        b = self.box()
        bad = b.problems()
        if bad:
            self.shape.setText("; ".join(bad))
            return
        ew, ns = RW.Projection(b, *self.size).km_per_tile()
        ratio = ew / ns if ns else 0
        warn = "" if 0.8 <= ratio <= 1.25 else (
            "<br><b>Tiles would be stretched</b> - widen or narrow the box to make them square.")
        self.shape.setText(f"A tile is about {ew:.1f} km wide and {ns:.1f} km tall in the middle of "
                           f"the box.{warn}")


class RealHeightsDialog(_Base):
    def __init__(self, parent, doc: MapDoc, box: RW.Box):
        super().__init__(parent, "Heights from the real world",
                         f"Real ground heights under the box (north {box.north:g}, south {box.south:g}, "
                         f"west {box.west:g}, east {box.east:g}) from the Terrarium elevation tiles. "
                         f"This needs the internet; tiles are kept so a second run is offline.")
        self.doc, self.box = doc, box
        self.land_only = QRadioButton("Land only: keep the map's coastline")
        self.whole = QRadioButton("The whole map: the real coastline replaces the map's")
        self.land_only.setChecked(True)
        self.lay.addWidget(self.land_only)
        self.lay.addWidget(self.whole)
        self.true = QRadioButton(f"True to scale (white is max_land_height, "
                                 f"{doc.terrain.max_land_height:,.0f} m)")
        self.stretch = QRadioButton("Stretched so the highest ground is white")
        self.true.setChecked(True)
        self.lay.addWidget(self.true)
        self.lay.addWidget(self.stretch)
        self.finish()

    def job(self, cache: Path) -> Callable:
        doc, box, whole, stretch = self.doc, self.box, self.whole.isChecked(), self.stretch.isChecked()
        fetch = RW.http_fetch(cache)
        return lambda: RW.heights_from_real(doc, box, fetch, whole, stretch)


class KoppenDialog(_Base):
    def __init__(self, parent, doc: MapDoc, box: RW.Box, last_file: str, last_map: dict):
        super().__init__(parent, "Climates from the Koppen-Geiger map",
                         "Each land corner gets the climate chosen for the Koppen-Geiger zone "
                         "under it. Use a GeoTIFF from the Beck et al. download (koppen_geiger_0p1.tif "
                         "or _0p5.tif; the 1 km file is too large). No internet needed.")
        self.doc, self.box = doc, box
        row = QHBoxLayout()
        self.path = QLineEdit(last_file)
        b = QPushButton("Browse...")
        b.clicked.connect(self._browse)
        row.addWidget(self.path, 1)
        row.addWidget(b)
        self.lay.addLayout(row)
        clims = [c for c in doc.climates if c.rgb]
        sug = RW.suggest_koppen(doc)
        sug.update({k: v for k, v in (last_map or {}).items() if any(c.code == v for c in clims) or v == ""})
        grid = QGridLayout()
        self.rows = {}
        for i, (num, code, label) in enumerate(RW.KOPPEN):
            cb = QComboBox()
            cb.addItem("(leave)", "")
            for c in clims:
                cb.addItem(swatch(c.rgb), c.label, c.code)
            cb.setCurrentIndex(max(0, cb.findData(sug.get(code, ""))))
            grid.addWidget(QLabel(f"{code}  {label}"), i % 15, (i // 15) * 2)
            grid.addWidget(cb, i % 15, (i // 15) * 2 + 1)
            self.rows[code] = cb
        self.lay.addLayout(grid)
        self.finish()

    def _browse(self):
        p, _ = QFileDialog.getOpenFileName(self, "Koppen-Geiger map", self.path.text(), "GeoTIFF (*.tif *.tiff)")
        if p:
            self.path.setText(p)

    def mapping(self) -> dict:
        return {code: cb.currentData() for code, cb in self.rows.items()}

    def job(self) -> Optional[Callable]:
        path = self.path.text().strip()
        if not path:
            return None
        doc, box, mp = self.doc, self.box, self.mapping()
        return lambda: RW.koppen_climates(doc, box, Path(path), mp)


class OsmDialog(_Base):
    def __init__(self, parent, doc: MapDoc, box: RW.Box):
        super().__init__(parent, "Features from OpenStreetMap",
                         "Asks OpenStreetMap (the Overpass service; internet needed, answers are "
                         "kept) for what lies under the real-world box and draws it on land. Rivers "
                         "follow the engine's rules: cardinal steps, one source upstream, ending at the "
                         "sea or where they join another river, cut at settlements.")
        self.doc, self.box = doc, box
        row = QHBoxLayout()
        self.rivers = QCheckBox("Rivers")
        self.rivers.setChecked(True)
        self.detail = QComboBox()
        self.detail.addItem("major rivers only", "major")
        self.detail.addItem("rivers and canals", "medium")
        self.detail.addItem("rivers, canals and streams", "all")
        self.detail.setCurrentIndex(1)
        row.addWidget(self.rivers)
        row.addWidget(self.detail)
        row.addStretch(1)
        self.lay.addLayout(row)
        self.clear = QCheckBox("Remove the map's existing rivers first")
        self.cliffs = QCheckBox("Cliffs")
        self.volcanoes = QCheckBox("Volcanoes")
        self.forests = QCheckBox("Forests (ground types)")
        self.wetlands = QCheckBox("Wetlands as swamp (ground types)")
        for w in (self.clear, self.cliffs, self.volcanoes, self.forests, self.wetlands):
            self.lay.addWidget(w)
        self.finish()

    def job(self, cache: Path):
        from ..edit import osm
        what = [k for k, b in (("rivers", self.rivers), ("cliffs", self.cliffs), ("volcanoes", self.volcanoes),
                               ("forests", self.forests), ("wetlands", self.wetlands)) if b.isChecked()]
        if not what:
            return None
        doc, box, detail, clear = self.doc, self.box, self.detail.currentData(), self.clear.isChecked()
        ask = osm.overpass_asker(cache)
        return lambda: osm.features_from_osm(doc, box, ask, what, detail, clear)
