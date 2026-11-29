"""The Paint tab and the tool that turns mouse gestures into strokes.

The tab keeps what every stroke shares at the top (painting on/off, the
tools, the brush) and splits the rest into its own tabs: Layers (what colour
goes on which layer), Heights (the height brushes) and Copy and paste.
Picking a tab picks what the brush does, and the other way round.

Every gesture - a drag, a shape, a click - is one undo step. Province and
river checks run once when the gesture ends, never in the middle of a drag.
"""
from __future__ import annotations

import math
from typing import Callable, Dict, List, Optional, Set, Tuple

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QBrush, QPolygonF
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox,
                               QFormLayout,
                               QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QPushButton,
                               QSizePolicy, QSpinBox, QTabWidget, QToolButton, QVBoxLayout, QWidget)

from ..edit import paint, shapes
from ..edit.mapdoc import MapDoc, StudioError
from ..game import vocab
from ..game.terrain import LAYER, PAINTABLE

TOOLS = (
    ("brush", "Brush", "B"), ("pencil", "Pencil", "N"), ("line", "Line", "L"),
    ("outline", "Freehand shape", "F"), ("polygon", "Polygon", "G"),
    ("rect", "Rectangle", "R"), ("ellipse", "Ellipse", "E"), ("bucket", "Bucket", "K"),
    ("water", "Make sea", "W"), ("land", "Make land", "D"), ("pick", "Pick colour", "I"),
    ("settlement", "Move settlement", "S"), ("port", "Move port", "P"),
    ("select", "Select area", "M"), ("paste", "Paste", "V"),
)
DRAG_TOOLS = ("brush", "pencil", "water", "land")
SHAPE_TOOLS = ("line", "outline", "polygon", "rect", "ellipse")
HEIGHT_ACTIONS = (("set", "Set to height"), ("raise", "Raise"), ("lower", "Lower"),
                  ("smooth", "Smooth"), ("flatten", "Flatten (to where you start)"),
                  ("noise", "Roughen"))
DEFAULT_STRENGTH = {"raise": 4, "lower": 4, "smooth": 50, "noise": 6, "set": 0, "flatten": 0}
#: signed heights are game units, so the steps are bigger than grey levels
DEFAULT_SIGNED_STRENGTH = {"raise": 10.0, "lower": 10.0, "smooth": 50.0, "noise": 15.0,
                           "set": 0.0, "flatten": 0.0}
#: tools that write the legacy heights TGA, switched off on a signed-height map
LEGACY_HEIGHT_TOOLS = ("water", "land")
OVER = (("all", "Everything"), ("empty", "Sea and unowned tiles only"),
        ("same", "Only the colour where the stroke starts"))
#: layers where closing a shape fills it by default
ENCLOSE_ON = ("regions", "ground_types", "climates")
#: the Paint tab's own tabs: (key, label)
SECTIONS = (("layers", "Layers"), ("heights", "Heights"), ("copy", "Copy and paste"))
COPY_TOOLS = ("select", "paste")


def swatch(rgb, size=14) -> QIcon:
    pm = QPixmap(size, size)
    pm.fill(QColor(*rgb))
    return QIcon(pm)


class PaintPanel(QWidget):
    """The controls. The window gives it a document; it gives the canvas a
    :class:`PaintTool`."""
    #: (message, result or None) after each stroke
    stroked = Signal(str, object)
    painting_toggled = Signal(bool)
    new_province_wanted = Signal()
    save_wanted = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.doc: Optional[MapDoc] = None
        self.selected_region: Optional[str] = None
        self.clip: Optional[paint.Clip] = None
        self.strength: Dict[str, int] = dict(DEFAULT_STRENGTH)
        self.signed_strength: Dict[str, float] = dict(DEFAULT_SIGNED_STRENGTH)
        self.tool = PaintTool(self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)

        self.active = QPushButton("Paint on the map")
        self.active.setCheckable(True)
        self.active.toggled.connect(self.painting_toggled)
        lay.addWidget(self.active)

        form = QFormLayout()
        self.target = QComboBox()
        self.target.currentIndexChanged.connect(self._target_changed)
        form.addRow("Layer", self.target)
        self._syncing = False
        self._last_layer = "regions"

        grid = QGridLayout()
        self.tools = QButtonGroup(self)
        self.tools.setExclusive(True)
        self.tool_buttons: Dict[str, QToolButton] = {}
        for i, (code, label, key) in enumerate(TOOLS):
            b = QToolButton()
            b.setText(label)
            b.setToolTip(f"{label}  ({key})")
            b.setCheckable(True)
            b.setToolButtonStyle(Qt.ToolButtonTextOnly)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            self.tools.addButton(b)
            self.tool_buttons[code] = b
            b.clicked.connect(lambda _=False, c=code: self.set_tool(c))
            grid.addWidget(b, i // 3, i % 3)
        lay.addLayout(grid)

        brush = QHBoxLayout()
        brush.addWidget(QLabel("Size"))
        self.size = QSpinBox()
        self.size.setRange(1, shapes.BRUSH_MAX)
        self.size.setSingleStep(2)
        self.size.setValue(5)
        self.size.setToolTip("Brush width in tiles ( [ and ] change it )")
        brush.addWidget(self.size)
        self.shape = QComboBox()
        self.shape.addItems(["Round", "Square"])
        brush.addWidget(self.shape)
        self.outline_only = QCheckBox("Outline only")
        brush.addWidget(self.outline_only)
        brush.addStretch(1)
        lay.addLayout(brush)

        # colours
        self.colour_box = QGroupBox("Colour")
        cl = QVBoxLayout(self.colour_box)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Find...")
        self.filter.textChanged.connect(self._filter_colours)
        cl.addWidget(self.filter)
        self.colours = QListWidget()
        self.colours.setMinimumHeight(150)
        # long names are shortened in the middle (the whole name is the tooltip), never scrolled
        # sideways, so the colour swatch always shows
        self.colours.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.colours.setTextElideMode(Qt.ElideMiddle)
        self.colours.setUniformItemSizes(True)
        self.colours.currentItemChanged.connect(self._colour_changed)
        cl.addWidget(self.colours)
        self.value_label = QLabel("")
        cl.addWidget(self.value_label)
        row = QHBoxLayout()
        self.new_btn = QPushButton("New province...")
        self.new_btn.clicked.connect(self.new_province_wanted)
        self.recolour_btn = QPushButton("Recolour province...")
        self.recolour_btn.clicked.connect(self._recolour)
        row.addWidget(self.new_btn)
        row.addWidget(self.recolour_btn)
        cl.addLayout(row)


        # heights
        self.height_box = QGroupBox("Heights")
        hf = QFormLayout(self.height_box)
        self.height_action = QComboBox()
        for code, label in HEIGHT_ACTIONS:
            self.height_action.addItem(label, code)
        self.height_action.currentIndexChanged.connect(self._height_action_changed)
        hf.addRow("Brush does", self.height_action)
        self.height_value = QSpinBox()
        self.height_value.setRange(1, 255)
        self.height_value.setValue(70)
        self.height_value.setToolTip("Land height, grey 1-255. Alt+click land to pick one up.")
        hf.addRow("Height", self.height_value)
        self.height_strength = QSpinBox()
        self.height_strength.setRange(1, 100)
        self.height_strength.valueChanged.connect(self._strength_changed)
        hf.addRow("Strength", self.height_strength)
        # signed heights (map_heights.hgt): game units, signed and fractional
        self.signed_value = QDoubleSpinBox()
        self.signed_value.setDecimals(3)
        self.signed_value.setRange(paint.SIGNED_LAND_FLOOR, 1e6)
        self.signed_value.setValue(100.0)
        self.signed_value.setToolTip("Land height in game units (map_heights.hgt). "
                                     "Alt+click land to pick one up.")
        hf.addRow("Signed height", self.signed_value)
        self.signed_amount = QDoubleSpinBox()
        self.signed_amount.setDecimals(3)
        self.signed_amount.setRange(0.001, 10000.0)
        self.signed_amount.valueChanged.connect(self._signed_strength_changed)
        self.signed_amount.setToolTip("Game units (smooth: percent)")
        hf.addRow("Amount", self.signed_amount)
        self.signed_note = QLabel("Signed heights (map_heights.hgt). The brushes move inland land "
                                  "only: coast, rivers, crossings and settlement or port tiles are "
                                  "left alone, and map_heights.tga is not written.")
        self.signed_note.setWordWrap(True)
        hf.addRow(self.signed_note)
        self._height_form = hf

        # options
        opts = QGroupBox("Options")
        of = QFormLayout(opts)
        self.over = QComboBox()
        for code, label in OVER:
            self.over.addItem(label, code)
        of.addRow("Paint over", self.over)
        self.enclose = QCheckBox("Fill what the stroke encloses")
        self.gap = QSpinBox()
        self.gap.setRange(0, 50)
        self.gap.setValue(3)
        self.gap.setToolTip("A freehand stroke ending this close to where it began is joined up")
        er = QHBoxLayout()
        er.addWidget(self.enclose)
        er.addWidget(QLabel("close gaps up to"))
        er.addWidget(self.gap)
        er.addStretch(1)
        of.addRow(er)
        self.land_under = QCheckBox("Make land where a province is painted over sea")
        self.land_under.setChecked(True)
        of.addRow(self.land_under)
        self.checks = QCheckBox("Check provinces and rivers after each stroke")
        self.checks.setChecked(True)
        of.addRow(self.checks)
        self.options_box = opts

        # copy and paste
        self.copy_box = QGroupBox("Copy and paste")
        cb = QVBoxLayout(self.copy_box)
        self.copy_layers: Dict[str, QCheckBox] = {}
        g2 = QGridLayout()
        for i, code in enumerate(paint.COPY_LAYERS):
            c = QCheckBox(LAYER[code].label)
            c.setChecked(code not in ("regions", "fog"))
            self.copy_layers[code] = c
            g2.addWidget(c, i // 2, i % 2)
        cb.addLayout(g2)
        r2 = QHBoxLayout()
        self.copy_btn = QPushButton("Copy selection")
        self.copy_btn.clicked.connect(self._copy)
        self.flip_h = QPushButton("Flip left-right")
        self.flip_h.clicked.connect(lambda: self._flip(True))
        self.flip_v = QPushButton("Flip top-bottom")
        self.flip_v.clicked.connect(lambda: self._flip(False))
        r2.addWidget(self.copy_btn)
        r2.addWidget(self.flip_h)
        r2.addWidget(self.flip_v)
        cb.addLayout(r2)
        self.keep_sea = QCheckBox("Where the copy is sea, leave the map as it is")
        self.keep_sea.setChecked(True)
        cb.addWidget(self.keep_sea)
        self.clip_label = QLabel("Nothing copied yet.")
        cb.addWidget(self.clip_label)

        # the Paint tab's own tabs
        self.sections = QTabWidget()
        self.sections.setDocumentMode(True)
        self.section_pages: Dict[str, QWidget] = {}
        pages = {
            "layers": (form, self.colour_box, self.options_box),
            "heights": (self.height_box,),
            "copy": (QLabel("Use Select area to drag a box on the map, tick the layers to take, "
                            "Copy, then Paste where its top-left tile goes."), self.copy_box),
        }
        for key, label in SECTIONS:
            page = QWidget()
            pl = QVBoxLayout(page)
            pl.setContentsMargins(0, 6, 0, 0)
            for w in pages[key]:
                if isinstance(w, QFormLayout):
                    pl.addLayout(w)
                else:
                    if isinstance(w, QLabel):
                        w.setWordWrap(True)
                    pl.addWidget(w, 3 if w is self.colour_box else 0)
            if key != "layers":
                pl.addStretch(1)
            self.section_pages[key] = page
            self.sections.addTab(page, label)
        self.sections.currentChanged.connect(self._section_changed)
        lay.addWidget(self.sections, 3)

        row = QHBoxLayout()
        self.undo_btn = QPushButton("Undo stroke")
        self.redo_btn = QPushButton("Redo stroke")
        self.save_btn = QPushButton("Review and save...")
        self.save_btn.clicked.connect(self.save_wanted)
        row.addWidget(self.undo_btn)
        row.addWidget(self.redo_btn)
        row.addWidget(self.save_btn)
        lay.addLayout(row)

        lay.addStretch(1)                  # takes the colour list's room when it is hidden
        self.set_tool("brush")
        self._height_action_changed()

    # -- document ------------------------------------------------------
    def set_doc(self, doc: Optional[MapDoc]) -> None:
        self.doc = doc
        self.tool.doc = doc
        self.target.blockSignals(True)
        self.target.clear()
        if doc:
            for code in PAINTABLE:
                ok = doc.usable(code)
                if code == "heights" and doc.signed_mode:
                    ok = doc.signed_usable()
                if ok:
                    label = LAYER[code].label + (" (signed)" if code == "heights" and doc.signed_mode else "")
                    self.target.addItem(label, code)
        self.target.blockSignals(False)
        self._apply_signed_mode()
        self._target_changed()
        self._update_clip_label()

    @property
    def signed(self) -> bool:
        return bool(self.doc is not None and self.doc.signed_mode)

    def _apply_signed_mode(self) -> None:
        """On a signed-height map, the tools that write map_heights.tga are
        off and the height controls take game units."""
        signed = self.signed
        for code in LEGACY_HEIGHT_TOOLS:
            b = self.tool_buttons.get(code)
            if b is not None:
                b.setEnabled(not signed)
                b.setToolTip(b.toolTip().split("  [")[0] +
                             ("  [off: this map uses signed heights, map_heights.hgt]" if signed else ""))
        if signed and self.tool.name in LEGACY_HEIGHT_TOOLS:
            self.set_tool("brush")
        self.land_under.setEnabled(not signed)
        if signed:
            self.land_under.setChecked(False)
        hf = self._height_form
        for w in (self.height_value, self.height_strength):
            hf.setRowVisible(w, not signed)
        for w in (self.signed_value, self.signed_amount, self.signed_note):
            hf.setRowVisible(w, signed)
        if signed and self.doc is not None:
            top = float(self.doc.terrain.max_land_height or 0.0)
            self.signed_value.setMaximum(top if top > paint.SIGNED_LAND_FLOOR else 1e6)
        self._height_action_changed()

    @property
    def code(self) -> str:
        return self.target.currentData() or "regions"

    def set_target(self, code: str) -> None:
        i = self.target.findData(code)
        if i >= 0:
            self.target.setCurrentIndex(i)

    # -- the Paint tab's own tabs ----------------------------------------
    @property
    def section(self) -> str:
        return SECTIONS[max(0, self.sections.currentIndex())][0]

    def show_section(self, key: str) -> None:
        i = [k for k, _ in SECTIONS].index(key)
        if self.sections.currentIndex() != i:
            self.sections.setCurrentIndex(i)

    def _section_changed(self, _i: int) -> None:
        """Picking a tab picks what the brush does."""
        if self._syncing:
            return
        self._syncing = True
        try:
            key = self.section
            if key == "heights":
                if self.code != "heights":
                    self._last_layer = self.code
                    self.set_target("heights")
                if self.tool.name in COPY_TOOLS:
                    self.set_tool("brush")
            elif key == "layers":
                if self.code == "heights":
                    self.set_target(self._last_layer if self.target.findData(self._last_layer) >= 0
                                    else (self.target.itemData(0) or "regions"))
                if self.tool.name in COPY_TOOLS:
                    self.set_tool("brush")
            elif self.tool.name not in COPY_TOOLS:
                self.set_tool("paste" if self.clip is not None else "select")
        finally:
            self._syncing = False

    def _sync_section(self) -> None:
        """The other way: the layer or tool picked shows its tab."""
        if self._syncing:
            return
        self._syncing = True
        try:
            if self.tool.name in COPY_TOOLS:
                self.show_section("copy")
            elif self.code == "heights":
                self.show_section("heights")
            else:
                self.show_section("layers")
        finally:
            self._syncing = False

    def _target_changed(self) -> None:
        code = self.code
        self.sections.setTabEnabled(1, self.target.findData("heights") >= 0)
        self._sync_section()
        self.new_btn.setVisible(code == "regions")
        self.recolour_btn.setVisible(code == "regions")
        self.filter.setVisible(code == "regions")
        self.enclose.setChecked(code in ENCLOSE_ON)
        self.refresh_colours()

    def refresh_colours(self, keep: Optional[str] = None) -> None:
        keep = keep or self.value()
        self.colours.blockSignals(True)
        self.colours.clear()
        if self.doc and self.code != "heights":
            for value, label, rgb in paint.palette(self.doc, self.code):
                it = QListWidgetItem(swatch(rgb), label if label == value else f"{label}   ({value})")
                it.setData(Qt.UserRole, value)
                it.setToolTip(f"{it.text()}\nRGB {rgb[0]} {rgb[1]} {rgb[2]}")
                self.colours.addItem(it)
        self.colours.blockSignals(False)
        self._filter_colours(self.filter.text())
        if keep and not self.select_value(keep) and self.colours.count():
            self.colours.setCurrentRow(0)
        elif not keep and self.colours.count():
            self.colours.setCurrentRow(0)
        self._colour_changed()

    def select_value(self, value: str) -> bool:
        for i in range(self.colours.count()):
            if self.colours.item(i).data(Qt.UserRole) == value:
                self.colours.setCurrentRow(i)
                return True
        return False

    def _filter_colours(self, text: str) -> None:
        t = text.strip().lower()
        for i in range(self.colours.count()):
            it = self.colours.item(i)
            it.setHidden(bool(t) and t not in it.text().lower())

    def value(self) -> Optional[str]:
        it = self.colours.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _colour_changed(self, *_):
        v = self.value()
        if not v or not self.doc:
            self.value_label.setText("")
            return
        try:
            rgb = paint.colour_for(self.doc, self.code, v)
            self.value_label.setText("Paints %d %d %d" % rgb)
        except StudioError as exc:
            self.value_label.setText(str(exc))

    def rgb(self) -> Tuple[int, int, int]:
        v = self.value()
        if not v:
            raise StudioError("Pick a colour to paint with first.")
        return paint.colour_for(self.doc, self.code, v)

    # -- tools ---------------------------------------------------------
    def set_tool(self, code: str) -> None:
        self.tool.cancel()
        self.tool.name = code
        b = self.tool_buttons.get(code)
        if b and not b.isChecked():
            b.setChecked(True)
        if hasattr(self, "sections"):
            self._sync_section()
        self.tool.refresh_canvas()

    def _height_action_changed(self) -> None:
        a = self.height_action.currentData()
        self.height_value.setEnabled(a == "set")
        self.height_strength.setEnabled(a in ("raise", "lower", "smooth", "noise"))
        self.height_strength.blockSignals(True)
        self.height_strength.setValue(max(1, self.strength.get(a, 4)))
        self.height_strength.blockSignals(False)
        self.signed_value.setEnabled(a == "set")
        self.signed_amount.setEnabled(a in ("raise", "lower", "smooth", "noise"))
        self.signed_amount.blockSignals(True)
        self.signed_amount.setValue(max(0.001, self.signed_strength.get(a, 10.0)))
        self.signed_amount.blockSignals(False)

    def _strength_changed(self, v: int) -> None:
        self.strength[self.height_action.currentData()] = v

    def _signed_strength_changed(self, v: float) -> None:
        self.signed_strength[self.height_action.currentData()] = float(v)

    def change_size(self, step: int) -> None:
        self.size.setValue(max(1, min(shapes.BRUSH_MAX, self.size.value() + step)))
        self.tool.refresh_canvas()

    # -- province colour ---------------------------------------------------
    def _recolour(self) -> None:
        if not self.doc:
            return
        name = self.selected_region or (self.value() if self.code == "regions" else None)
        if not name or name == "@sea" or name not in self.doc.region_named:
            QMessageBox.information(self, "Recolour province", "Select a province first.")
            return
        start = QColor(*paint.free_colour(self.doc))
        c = QColorDialog.getColor(start, self, f"New colour for {self.doc.label(name)}")
        if not c.isValid():
            return
        try:
            res = paint.recolour(self.doc, name, (c.red(), c.green(), c.blue()))
        except StudioError as exc:
            QMessageBox.warning(self, "Recolour province", str(exc))
            return
        self.refresh_colours(keep=name)
        self.stroked.emit(f"Recoloured {self.doc.label(name)}: {res.summary()}", res)

    # -- copy and paste ----------------------------------------------------
    def _copy(self) -> None:
        box = self.tool.select_box
        if not self.doc or box is None:
            QMessageBox.information(self, "Copy", "Drag a rectangle on the map with Select area first.")
            return
        layers = [c for c, b in self.copy_layers.items() if b.isChecked()]
        try:
            self.clip = paint.copy_area(self.doc, box, layers)
        except StudioError as exc:
            QMessageBox.warning(self, "Copy", str(exc))
            return
        self._update_clip_label()
        self.set_tool("paste")

    def _flip(self, horizontal: bool) -> None:
        if self.clip:
            self.clip = self.clip.flipped(horizontal)
            self._update_clip_label()
            self.tool.refresh_canvas()

    def _update_clip_label(self) -> None:
        if not self.clip:
            self.clip_label.setText("Nothing copied yet.")
        else:
            w, h = self.clip.size
            names = ", ".join(LAYER[c].label.lower() for c in self.clip.wanted)
            self.clip_label.setText(f"Copied {w} x {h} tiles: {names}.")


class PaintTool:
    """Gestures on the canvas. Inactive (returns False from press) when the
    panel's Paint button is off, so a click selects a province instead."""

    def __init__(self, panel: PaintPanel):
        self.panel = panel
        self.doc: Optional[MapDoc] = None
        self.canvas = None
        self.name = "brush"
        self.hover: Optional[Tuple[int, int]] = None
        self.points: List[Tuple[int, int]] = []
        self.start: Optional[Tuple[int, int]] = None
        self.select_box: Optional[Tuple[int, int, int, int]] = None
        self._g: Optional[dict] = None                 # the gesture in progress

    # -- helpers -------------------------------------------------------
    @property
    def on(self) -> bool:
        return self.panel.active.isChecked() and self.doc is not None

    def refresh_canvas(self) -> None:
        if self.canvas is not None:
            self.canvas.update()

    def cancel(self) -> bool:
        """Esc: drop an unfinished shape. True if there was one."""
        had = bool(self.points) or self._g is not None or self.start is not None
        if self._g is not None and self.doc is not None and self.doc.in_gesture:
            self.doc.abort()
        self._g = None
        self.points = []
        self.start = None
        self.refresh_canvas()
        return had

    def _tile(self, tx: float, ty: float) -> Tuple[int, int]:
        return int(math.floor(tx)), int(math.floor(ty))

    def _report(self, label: str, res: Optional[paint.Result]) -> None:
        self.panel.stroked.emit(f"{label}: {res.summary()}" if res else label, res)

    def _fail(self, exc: Exception) -> None:
        self.panel.stroked.emit(str(exc), None)

    # -- the operation a stroke performs -------------------------------
    def _label(self) -> str:
        p = self.panel
        if self.name == "water":
            return "make sea"
        if self.name == "land":
            return "make land"
        if p.code == "heights":
            return f"{p.height_action.currentData()} heights ({self.name})"
        v = p.value() or ""
        what = self.doc.label(v) if p.code == "regions" and v != "@sea" else (
            "sea" if v == "@sea" else v)
        return f"{self.name} {LAYER[p.code].label.lower()}: {what}"

    def _over(self, xs, ys, code: str):
        mode = self.panel.over.currentData()
        if mode == "all" or not len(xs):
            return xs, ys
        cur = self.doc.tile_keys(code)[ys, xs]
        if mode == "empty":
            keep = ~np.isin(cur, list(self.doc.region_of_key)) if code == "regions" else \
                self.doc.water[ys, xs] | ~np.isin(self.doc.keys[ys, xs], list(self.doc.region_of_key))
        else:
            s = self._g["seed"] if self._g else None
            if s is None:
                return xs, ys
            keep = cur == self.doc.tile_keys(code)[s[1], s[0]]
        return xs[keep], ys[keep]

    def _apply(self, xs: np.ndarray, ys: np.ndarray) -> None:
        """One piece of the current gesture."""
        d, p, g = self.doc, self.panel, self._g
        if not len(xs):
            return
        g["all"].append((xs, ys))
        if self.name in LEGACY_HEIGHT_TOOLS and d.signed_mode:
            raise StudioError("Make sea and Make land write map_heights.tga; this map uses "
                              "signed heights (map_heights.hgt), so they are off.")
        if self.name == "water":
            xs, ys = self._over(xs, ys, "regions")
            self._note_regions(xs, ys)
            g["res"].add(paint.water(d, (xs, ys), check=False))
            return
        if self.name == "land":
            g["res"].add(paint.make_land(d, (xs, ys)))
            return
        code = p.code
        if code == "heights":
            seen = g.setdefault("seen", np.zeros((d.height, d.width), dtype=bool))
            fresh = ~seen[ys, xs]
            xs, ys = xs[fresh], ys[fresh]
            seen[ys, xs] = True
            act = p.height_action.currentData()
            if d.signed_mode:
                level = p.signed_value.value() if act == "set" else g.get("level")
                g["res"].add(paint.signed_heights(d, (xs, ys), act, p.signed_strength.get(act, 10.0),
                                                  level=level))
                return
            level = p.height_value.value() if act == "set" else g.get("level")
            g["res"].add(paint.heights(d, (xs, ys), act, p.strength.get(act, 4), level=level))
            return
        xs, ys = self._over(xs, ys, code)
        if not len(xs):
            return
        key = vocab.pack(g["rgb"])
        before = d.tile_keys(code)[ys, xs]
        if code == "regions":
            self._note_regions(xs, ys)
            if p.land_under.isChecked() and p.value() != "@sea" and not d.signed_mode:
                wet = d.water[ys, xs]
                if wet.any():
                    g["res"].add(paint.make_land(d, (xs[wet], ys[wet])))
        r = paint.fill(d, code, (xs, ys), g["rgb"], check=False)
        g["res"].add(r)
        changed = before != key
        g["painted"].append((xs[changed], ys[changed]))

    def _note_regions(self, xs, ys) -> None:
        g = self._g
        if not len(xs):
            return
        g["keys"] |= set(np.unique(self.doc.keys[ys, xs]).tolist())
        for k, v in paint.markers_near(self.doc, xs, ys).items():
            g["markers"].setdefault(k, v)

    def _begin(self, x: int, y: int) -> bool:
        p, d = self.panel, self.doc
        g = {"seed": (x, y) if d.on_map(x, y) else None, "all": [], "painted": [],
             "keys": set(), "markers": {}, "res": paint.Result(), "last": (x, y)}
        if self.name not in ("water", "land") and p.code != "heights":
            try:
                g["rgb"] = p.rgb()
            except StudioError as exc:
                self._fail(exc)
                return False
        if p.code == "heights" and p.height_action.currentData() == "flatten" \
                and self.name not in ("water", "land"):
            if d.signed_mode:
                lv = paint.signed_height_at(d, x, y)
                g["level"] = lv if lv is not None and lv > 0 and not d.water[y, x] else None
            else:
                g["level"] = paint.height_at(d, x, y) if d.on_map(x, y) else None
            if g["level"] is None:
                self._fail(StudioError("Start a flatten stroke on land: it flattens to the height there."))
                return False
        self._g = g
        d.begin(self._label())
        return True

    def _finish(self, enclose: bool = True) -> None:
        d, p, g = self.doc, self.panel, self._g
        if g is None:
            return
        res = g["res"]
        try:
            code = p.code
            colour_stroke = self.name not in ("water", "land") and code != "heights"
            if (enclose and colour_stroke and p.enclose.isChecked()
                    and self.name in ("brush", "pencil", "line") and g["all"]):
                xs = np.concatenate([a for a, _ in g["all"]])
                ys = np.concatenate([b for _, b in g["all"]])
                if self.name != "line" and p.gap.value() and len(self.points) > 2:
                    (sx, sy), (ex, ey) = self.points[0], self.points[-1]
                    if 0 < math.hypot(ex - sx, ey - sy) <= p.gap.value():
                        jx, jy = self._stroke_tiles([(ex, ey), (sx, sy)])
                        self._apply(jx, jy)
                        xs, ys = np.concatenate([xs, jx]), np.concatenate([ys, jy])
                painted = (np.concatenate([a for a, _ in g["painted"]]) if g["painted"] else xs[:0],
                           np.concatenate([b for _, b in g["painted"]]) if g["painted"] else ys[:0])
                inside, note = paint.enclosed(d, code, vocab.pack(g["rgb"]), (xs, ys), painted=painted)
                if note:
                    res.notes.append(note)
                if len(inside[0]):
                    self._apply(*inside)
                    res.notes.append(f"filled {len(inside[0]):,} enclosed tile(s)")
            st = d.end()
        except Exception as exc:
            d.abort()
            self._g = None
            self._fail(exc)
            return
        self._g = None
        if p.checks.isChecked() and st is not None:
            if g["keys"] or (self.name == "water") or (p.code == "regions"):
                keys = set(g["keys"])
                if "rgb" in g and p.code == "regions":
                    keys.add(vocab.pack(g["rgb"]))
                res.warnings += paint.province_warnings(d, keys, g["markers"])
            if p.code == "features" and self.name not in ("water", "land") and g["all"]:
                xs = np.concatenate([a for a, _ in g["all"]])
                ys = np.concatenate([b for _, b in g["all"]])
                res.warnings += paint.river_warnings(d, (xs, ys))
        self._report(st.label if st else self._label(), res)

    def _stroke_tiles(self, pts) -> Tuple[np.ndarray, np.ndarray]:
        p, d = self.panel, self.doc
        size = 1 if self.name == "pencil" else p.size.value()
        return shapes.brush(pts, size, p.shape.currentIndex() == 0, d.width, d.height)

    def _shape_tiles(self, a, b) -> Tuple[np.ndarray, np.ndarray]:
        p, d = self.panel, self.doc
        outline = p.size.value() if p.outline_only.isChecked() else 0
        if self.name == "line":
            return self._stroke_tiles([a, b])
        if self.name == "rect":
            return shapes.rect(a, b, d.width, d.height, outline)
        if self.name == "ellipse":
            return shapes.ellipse(a, b, d.width, d.height, outline)
        return shapes.polygon(self.points, d.width, d.height, outline)

    # -- canvas events ---------------------------------------------------
    def press(self, tx: float, ty: float, mods) -> bool:
        if not self.on:
            return False
        x, y = self._tile(tx, ty)
        d, p = self.doc, self.panel
        if mods & Qt.AltModifier or self.name == "pick":
            self._pick(x, y)
            return True
        try:
            if self.name in DRAG_TOOLS:
                if self._begin(x, y):
                    self.points = [(x, y)]
                    self._apply(*self._stroke_tiles([(x, y)]))
                    self.refresh_canvas()
            elif self.name in ("line", "rect", "ellipse", "outline"):
                self.start = (x, y)
                self.points = [(x, y)]
            elif self.name == "polygon":
                self.points.append((x, y))
                self.refresh_canvas()
            elif self.name == "bucket":
                if d.on_map(x, y):
                    keys = d.keys if p.code == "regions" else d.tile_keys(p.code)
                    tiles = shapes.bucket(keys, x, y)
                    if self._begin(x, y):
                        self._apply(*tiles)
                        self._finish(enclose=False)
            elif self.name in ("settlement", "port"):
                region = p.selected_region
                if not region:
                    raise StudioError("Select a province first (click it with painting off, "
                                      "or pick it in the Provinces list).")
                res = paint.place_marker(d, region, self.name, x, y)
                self._report(f"{self.name} of {d.label(region)}", res)
            elif self.name == "select":
                self.start = (x, y)
                self.select_box = (x, y, x, y)
            elif self.name == "paste":
                if p.clip is None:
                    raise StudioError("Copy an area first: Select area, drag, then Copy selection.")
                layers = [c for c in p.clip.wanted if p.copy_layers[c].isChecked()] or p.clip.wanted
                res = paint.paste_area(d, p.clip, x, y, layers, p.keep_sea.isChecked())
                self._report("paste", res)
        except StudioError as exc:
            self._fail(exc)
        return True

    def move(self, tx: float, ty: float, held: bool, mods) -> None:
        if self.doc is None:
            return
        x, y = self._tile(tx, ty)
        old = self.hover
        self.hover = (x, y)
        if not self.on:
            return
        if held and self._g is not None and self.name in DRAG_TOOLS:
            last = self.points[-1]
            if (x, y) != last:
                self.points.append((x, y))
                try:
                    self._apply(*self._stroke_tiles([last, (x, y)]))
                except StudioError as exc:
                    self.doc.abort()
                    self._g = None
                    self._fail(exc)
        elif held and self.name == "outline" and self.start is not None:
            if (x, y) != self.points[-1]:
                self.points.append((x, y))
        elif held and self.name == "select" and self.start is not None:
            self.select_box = (*self.start, x, y)
        if old != self.hover:
            self.refresh_canvas()

    def release(self, tx: float, ty: float, mods) -> None:
        if not self.on:
            return
        x, y = self._tile(tx, ty)
        try:
            if self.name in DRAG_TOOLS and self._g is not None:
                self._finish()
                self.points = []
            elif self.name in ("line", "rect", "ellipse") and self.start is not None:
                tiles = self._shape_tiles(self.start, (x, y))
                if self._begin(*self.start):
                    self.points = [self.start, (x, y)]
                    self._apply(*tiles)
                    self._finish(enclose=self.name == "line")
                self.start = None
                self.points = []
            elif self.name == "outline" and self.start is not None:
                if len(self.points) >= 3:
                    tiles = shapes.polygon(self.points, self.doc.width, self.doc.height,
                                           self.panel.size.value() if self.panel.outline_only.isChecked() else 0)
                    if self._begin(*self.start):
                        self._apply(*tiles)
                        self._finish(enclose=False)
                self.start = None
                self.points = []
            elif self.name == "select" and self.start is not None:
                x0, y0 = self.start
                self.select_box = (min(x0, x), min(y0, y), max(x0, x), max(y0, y))
                self.start = None
                self.panel.stroked.emit("Selected %d x %d tiles; press Copy selection."
                                        % (self.select_box[2] - self.select_box[0] + 1,
                                           self.select_box[3] - self.select_box[1] + 1), None)
        except StudioError as exc:
            self._fail(exc)
        self.refresh_canvas()

    def double(self, tx: float, ty: float) -> None:
        if self.on and self.name == "polygon":
            self.close_polygon()

    def close_polygon(self) -> None:
        pts = list(dict.fromkeys(self.points))
        self.points = []
        if len(pts) < 3 or self.doc is None:
            self.refresh_canvas()
            return
        self.points = pts
        tiles = self._shape_tiles(None, None)
        if self._begin(*pts[0]):
            self._apply(*tiles)
            self._finish(enclose=False)
        self.points = []
        self.refresh_canvas()

    def leave(self) -> None:
        self.hover = None
        self.refresh_canvas()

    def _pick(self, x: int, y: int) -> None:
        d, p = self.doc, self.panel
        if not d.on_map(x, y):
            return
        if p.code == "heights" and d.signed_mode:
            h = paint.signed_height_at(d, x, y)
            if h is None or h <= 0 or d.water[y, x]:
                self._fail(StudioError(f"{x},{y} is water; heights are picked from land."))
                return
            p.signed_value.setValue(h)
            p.height_action.setCurrentIndex(p.height_action.findData("set"))
            self.panel.stroked.emit(f"Signed height {h:.3f} picked up.", None)
            return
        if p.code == "heights":
            h = paint.height_at(d, x, y)
            if h is None:
                self._fail(StudioError(f"{x},{y} is water; heights are picked from land."))
                return
            p.height_value.setValue(h)
            i = p.height_action.findData("set")
            p.height_action.setCurrentIndex(i)
            self.panel.stroked.emit(f"Height {h} picked up.", None)
            return
        if p.code == "regions":
            r = d.region_at(x, y)
            value = r.name if r else ("@sea" if int(d.keys[y, x]) == d.sea_key() else None)
        else:
            rgb = d.colour_at(p.code, x, y)
            value = next((v for v, _, c in paint.palette(d, p.code) if tuple(c) == tuple(rgb)),
                         "#%06x" % vocab.pack(rgb))
        if value and (p.select_value(value) or (p.refresh_colours(keep=value) or p.select_value(value))):
            self.panel.stroked.emit(f"Picked {p.colours.currentItem().text()}.", None)
        else:
            self.panel.stroked.emit("That colour isn't one this layer can be painted with.", None)
        if self.name == "pick":
            p.set_tool("brush")

    # -- drawing previews ---------------------------------------------------
    def paint_preview(self, qp: QPainter, canvas) -> None:
        self.canvas = canvas
        if self.select_box and self.name in ("select", "paste"):
            x0, y0, x1, y1 = self.select_box
            a, b = canvas.to_screen(min(x0, x1), min(y0, y1)), canvas.to_screen(max(x0, x1) + 1, max(y0, y1) + 1)
            qp.setPen(QPen(QColor(255, 255, 255), 1, Qt.DashLine))
            qp.setBrush(Qt.NoBrush)
            qp.drawRect(QRectF(a, b))
        if not self.on or self.hover is None:
            return
        hx, hy = self.hover
        qp.setBrush(Qt.NoBrush)
        pen = QPen(QColor(255, 255, 255, 220), 1)
        qp.setPen(pen)
        if self.name in ("brush", "water", "land", "line") or (self.name == "pencil"):
            size = 1 if self.name == "pencil" else self.panel.size.value()
            r = size // 2
            a = canvas.to_screen(hx - r, hy - r)
            b = canvas.to_screen(hx + r + 1, hy + r + 1)
            if self.panel.shape.currentIndex() == 0 and size > 1:
                qp.drawEllipse(QRectF(a, b))
            else:
                qp.drawRect(QRectF(a, b))
        if self.name in ("line", "rect", "ellipse") and self.start is not None:
            a = canvas.to_screen(self.start[0] + 0.5, self.start[1] + 0.5)
            b = canvas.to_screen(hx + 0.5, hy + 0.5)
            if self.name == "line":
                qp.drawLine(a, b)
            elif self.name == "rect":
                qp.drawRect(QRectF(a, b).normalized())
            else:
                qp.drawEllipse(QRectF(a, b).normalized())
        if self.name in ("outline", "polygon") and self.points:
            pts = [canvas.to_screen(x + 0.5, y + 0.5) for x, y in self.points]
            if self.name == "polygon":
                pts.append(canvas.to_screen(hx + 0.5, hy + 0.5))
            qp.drawPolyline(QPolygonF(pts))
        if self.name == "paste" and self.panel.clip is not None:
            w, h = self.panel.clip.size
            a, b = canvas.to_screen(hx, hy), canvas.to_screen(hx + w, hy + h)
            qp.setPen(QPen(QColor(255, 220, 120), 1, Qt.DashLine))
            qp.drawRect(QRectF(a, b))
        if self.name in ("settlement", "port"):
            c = canvas.to_screen(hx + 0.5, hy + 0.5)
            qp.drawEllipse(c, 6, 6)
