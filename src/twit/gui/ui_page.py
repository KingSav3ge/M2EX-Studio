"""The Interface page's widgets: Rome's sprite sheets (.sd.xml) and menu
layouts (.lnt), shown and edited in a table, with a picture.

For a sprite sheet the picture is the selected sprite, cut from its page's
.tga. For a menu layout it is the page's pieces as boxes on the layout's
grid, the selected one filled; the boxes move as the numbers change.
Nothing is written here: the window previews the edits through
twit.actions and saves them the usual way.

Built on Warrior_Queen's REX/M2EX UI editor (see formats/uifiles.py).
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QComboBox, QLabel, QSizePolicy, QTableWidget, QTableWidgetItem, QWidget

GEOM = ("x", "y", "w", "h")


def find_page_picture(sheet: Path, page_file: str) -> Optional[Path]:
    """A sprite page's .tga: beside the sheet, then up to three folders above it."""
    name = Path(page_file.replace("\\", "/")).name
    here = sheet.parent
    for folder in [here] + list(here.parents)[:3]:
        for cand in (folder / page_file.replace("\\", "/"), folder / name):
            if cand.is_file():
                return cand
        if folder.is_dir():
            low = name.lower()
            for p in folder.iterdir():
                if p.name.lower() == low and p.is_file():
                    return p
    return None


class LayoutView(QWidget):
    """A menu page's pieces as boxes on the layout grid."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(320, 240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.width_, self.height_ = 1024, 768
        self.boxes: List[dict] = []
        self.selected: Optional[str] = None

    def set_boxes(self, width: int, height: int, boxes: List[dict], selected: Optional[str]) -> None:
        self.width_, self.height_, self.boxes, self.selected = width or 1024, height or 768, boxes, selected
        self.update()

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        scale = min((self.width() - 8) / self.width_, (self.height() - 8) / self.height_)
        ox = (self.width() - self.width_ * scale) / 2
        oy = (self.height() - self.height_ * scale) / 2
        pal = self.palette()
        p.fillRect(QRectF(ox, oy, self.width_ * scale, self.height_ * scale), pal.base())
        p.setPen(QPen(pal.mid().color(), 1))
        p.drawRect(QRectF(ox, oy, self.width_ * scale, self.height_ * scale))
        for b in self.boxes:
            if None in (b.get("x"), b.get("y"), b.get("w"), b.get("h")):
                continue
            r = QRectF(ox + b["x"] * scale, oy + b["y"] * scale, b["w"] * scale, b["h"] * scale)
            sel = b.get("key") == self.selected
            colour = pal.highlight().color()
            fill = QColor(colour)
            fill.setAlpha(150 if sel else 40)
            p.fillRect(r, fill)
            p.setPen(QPen(colour, 2 if sel else 1))
            p.drawRect(r)
            if r.width() > 40 and r.height() > 12:
                p.setPen(pal.text().color())
                p.drawText(r.adjusted(3, 1, -3, -1), Qt.AlignLeft | Qt.AlignVCenter, b.get("key", ""))
        p.end()


class UiEditor(QWidget):
    """The table and picture for one open file. `kind` is 'sprites' or 'layout'."""

    selection_changed = Signal()

    def __init__(self, table: QTableWidget, picture: QLabel, layout_view: LayoutView, page_pick: QComboBox):
        super().__init__()
        self.table, self.picture, self.view, self.page_pick = table, picture, layout_view, page_pick
        self.kind = ""
        self.path: Optional[Path] = None
        self.data: dict = {}
        self.original: Dict[str, dict] = {}
        table.itemSelectionChanged.connect(self._selected)
        table.itemChanged.connect(lambda _i: self._selected())
        page_pick.currentIndexChanged.connect(lambda _i: self._fill())

    def load(self, path: str, data: dict) -> None:
        self.path = Path(path)
        self.data = data
        self.kind = "sprites" if "sprites" in data else "layout"
        rows = data["sprites"] if self.kind == "sprites" else data["pieces"]
        key = "name" if self.kind == "sprites" else "key"
        self.original = {r[key]: {k: r.get(k) for k in GEOM} for r in rows}
        self.page_pick.blockSignals(True)
        self.page_pick.clear()
        self.page_pick.addItem("Every page", None)
        if self.kind == "sprites":
            for pg in data["pages"]:
                self.page_pick.addItem(f"{pg['file']}  ({pg['w']} x {pg['h']})", pg["index"])
        else:
            for name in data["pages"]:
                self.page_pick.addItem(name, name)
        self.page_pick.blockSignals(False)
        self.view.setVisible(self.kind == "layout")
        self.picture.setVisible(self.kind == "sprites")
        self._fill()

    def _rows(self) -> List[dict]:
        want = self.page_pick.currentData()
        if self.kind == "sprites":
            return [s for s in self.data["sprites"] if want is None or s["page"] == want]
        return [p for p in self.data["pieces"] if want is None or p["page"] == want]

    def _fill(self) -> None:
        t = self.table
        t.blockSignals(True)
        t.setRowCount(0)
        if self.kind == "sprites":
            heads = ["Sprite", "Page", "x", "y", "w", "h"]
        else:
            heads = ["Piece", "Page", "x", "y", "width", "height"]
        t.setColumnCount(len(heads))
        t.setHorizontalHeaderLabels(heads)
        for r in self._rows():
            i = t.rowCount()
            t.insertRow(i)
            name = r["name"] if self.kind == "sprites" else r["key"]
            first = QTableWidgetItem(name)
            first.setFlags(first.flags() & ~Qt.ItemIsEditable)
            page = QTableWidgetItem(r.get("page_file", "") if self.kind == "sprites" else r["page"])
            page.setFlags(page.flags() & ~Qt.ItemIsEditable)
            t.setItem(i, 0, first)
            t.setItem(i, 1, page)
            for c, k in enumerate(GEOM, start=2):
                v = r.get(k)
                t.setItem(i, c, QTableWidgetItem("" if v is None else str(v)))
        t.resizeColumnsToContents()
        t.blockSignals(False)
        self._selected()

    def current(self) -> Dict[str, dict]:
        """What the table says now, for the rows shown: name -> x, y, w, h."""
        out = {}
        for i in range(self.table.rowCount()):
            name = self.table.item(i, 0).text()
            vals = {}
            for c, k in enumerate(GEOM, start=2):
                text = self.table.item(i, c).text().strip()
                vals[k] = int(text) if text.lstrip("-").isdigit() else None
            out[name] = vals
        return out

    def edits(self) -> List[dict]:
        """Each changed row as an edit for twit.actions (only the numbers that changed)."""
        out = []
        for name, vals in self.current().items():
            old = self.original.get(name, {})
            diff = {k: v for k, v in vals.items() if v is not None and v != old.get(k)}
            bad = [k for k, v in vals.items() if v is None and old.get(k) is not None]
            if bad:
                raise ValueError(f"{name}: {', '.join(bad)} must be a whole number")
            if diff:
                out.append({("name" if self.kind == "sprites" else "piece"): name, **diff})
        return out

    def _selected(self) -> None:
        row = self.table.currentRow()
        name = self.table.item(row, 0).text() if 0 <= row < self.table.rowCount() else None
        if self.kind == "layout":
            cur = self.current()
            boxes = [{"key": k, **v} for k, v in cur.items()]
            self.view.set_boxes(self.data.get("width", 1024), self.data.get("height", 768), boxes, name)
        elif self.kind == "sprites":
            self._show_sprite(name)
        self.selection_changed.emit()

    def _show_sprite(self, name: Optional[str]) -> None:
        self.picture.setPixmap(QPixmap())
        if not name or self.path is None:
            self.picture.setText("Select a sprite to see it.")
            return
        s = next((x for x in self.data["sprites"] if x["name"] == name), None)
        vals = self.current().get(name, {})
        if s is None or None in vals.values():
            return
        pic = find_page_picture(self.path, s["page_file"])
        if pic is None:
            self.picture.setText(f"{s['page_file']} isn't beside the sheet, so the sprite can't be shown.")
            return
        try:
            from ..formats.uifiles import tga_crop_rgba
            w, h, raw = tga_crop_rgba(pic, (vals["x"], vals["y"], vals["w"], vals["h"]))
        except Exception as e:                       # a picture Pillow can't read: say so, don't stop the window
            self.picture.setText(f"{pic.name} couldn't be read: {e}")
            return
        if w <= 0 or h <= 0:
            self.picture.setText("The sprite has no size.")
            return
        img = QImage(raw, w, h, 4 * w, QImage.Format_RGBA8888).copy()
        pm = QPixmap.fromImage(img)
        if pm.width() < 256 and pm.height() < 256:
            factor = max(1, min(256 // max(1, pm.width()), 256 // max(1, pm.height())))
            pm = pm.scaled(pm.width() * factor, pm.height() * factor, Qt.KeepAspectRatio, Qt.FastTransformation)
        self.picture.setPixmap(pm)
