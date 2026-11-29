"""The map canvas: draws the renderer's images at any zoom and passes mouse
input, in tile coordinates, to whichever tool is active."""
from __future__ import annotations

import math
from typing import Callable, List, Optional, Tuple

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QColor, QImage, QMouseEvent, QPainter, QPen, QWheelEvent,
                           QBrush, QPolygonF)
from PySide6.QtWidgets import QWidget

from ..edit.mapdoc import MapDoc
from .render import Renderer


class MapCanvas(QWidget):
    #: (x, y) tile under the pointer, or (-1, -1) off the map
    hovered = Signal(int, int)
    #: a left click when no tool wants the mouse
    clicked = Signal(int, int)
    zoomed = Signal(float)

    MIN_ZOOM, MAX_ZOOM = 0.05, 64.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.renderer: Optional[Renderer] = None
        self.doc: Optional[MapDoc] = None
        self.zoom = 1.0                       # screen pixels per tile
        self.ox = 0.0                         # tile at the widget's left edge
        self.oy = 0.0
        self.show_grid = True
        self.show_markers = True
        self.tool = None                      # object with press/move/release/paint_preview
        self._pan: Optional[Tuple[float, float, float, float]] = None
        self._base_img: Optional[QImage] = None
        self._over_img: Optional[QImage] = None
        self.extra_layers: List[Callable[[QPainter], None]] = []

    # -- binding -------------------------------------------------------
    def set_renderer(self, renderer: Optional[Renderer]) -> None:
        self.renderer = renderer
        self.doc = renderer.doc if renderer else None
        self._wrap()
        self.fit()

    def _wrap(self) -> None:
        r = self.renderer
        if r is None:
            self._base_img = self._over_img = None
            return
        h, w = r.base.shape
        # the images share the renderer's memory, so a patch needs no copy
        self._base_img = QImage(r.base.data, w, h, w * 4, QImage.Format_RGB32)
        self._over_img = QImage(r.over.data, w, h, w * 4, QImage.Format_ARGB32)

    # -- coordinates ---------------------------------------------------
    def to_tile(self, px: float, py: float) -> Tuple[float, float]:
        return self.ox + px / self.zoom, self.oy + py / self.zoom

    def to_screen(self, tx: float, ty: float) -> QPointF:
        return QPointF((tx - self.ox) * self.zoom, (ty - self.oy) * self.zoom)

    def tile_rect(self, x0: int, y0: int, x1: int, y1: int) -> QRect:
        a = self.to_screen(x0, y0)
        b = self.to_screen(x1 + 1, y1 + 1)
        return QRect(int(math.floor(a.x())) - 1, int(math.floor(a.y())) - 1,
                     int(math.ceil(b.x() - a.x())) + 3, int(math.ceil(b.y() - a.y())) + 3)

    def fit(self) -> None:
        if not self.doc or self.width() < 2:
            return
        w, h = self.doc.width, self.doc.height
        self.zoom = max(self.MIN_ZOOM, min(self.width() / w, self.height() / h) * 0.98)
        self.ox = (w - self.width() / self.zoom) / 2
        self.oy = (h - self.height() / self.zoom) / 2
        self.zoomed.emit(self.zoom)
        self.update()

    def centre_on(self, tx: float, ty: float, zoom: Optional[float] = None) -> None:
        if zoom:
            self.zoom = max(self.MIN_ZOOM, min(self.MAX_ZOOM, zoom))
        self.ox = tx - self.width() / self.zoom / 2
        self.oy = ty - self.height() / self.zoom / 2
        self.zoomed.emit(self.zoom)
        self.update()

    def zoom_by(self, factor: float, around: Optional[QPointF] = None) -> None:
        around = around or QPointF(self.width() / 2, self.height() / 2)
        tx, ty = self.to_tile(around.x(), around.y())
        self.zoom = max(self.MIN_ZOOM, min(self.MAX_ZOOM, self.zoom * factor))
        self.ox = tx - around.x() / self.zoom
        self.oy = ty - around.y() / self.zoom
        self.zoomed.emit(self.zoom)
        self.update()

    def redraw_tiles(self, box) -> None:
        self.update(self.tile_rect(*box))

    # -- drawing -------------------------------------------------------
    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(24, 26, 30))
        if self._base_img is None or self.doc is None:
            p.setPen(QColor(170, 170, 170))
            p.drawText(self.rect(), Qt.AlignCenter, "Open a mod folder to start  (File > Open mod...)")
            return
        w, h = self.doc.width, self.doc.height
        tx0 = max(0, int(math.floor(self.ox)))
        ty0 = max(0, int(math.floor(self.oy)))
        tx1 = min(w, int(math.ceil(self.ox + self.width() / self.zoom)) + 1)
        ty1 = min(h, int(math.ceil(self.oy + self.height() / self.zoom)) + 1)
        if tx1 > tx0 and ty1 > ty0:
            src = QRectF(tx0, ty0, tx1 - tx0, ty1 - ty0)
            a = self.to_screen(tx0, ty0)
            dst = QRectF(a.x(), a.y(), (tx1 - tx0) * self.zoom, (ty1 - ty0) * self.zoom)
            p.setRenderHint(QPainter.SmoothPixmapTransform, False)
            p.drawImage(dst, self._base_img, src)
            p.drawImage(dst, self._over_img, src)
            if self.show_grid and self.zoom >= 8:
                self._grid(p, tx0, ty0, tx1, ty1)
            if self.show_markers:
                self._markers(p, tx0, ty0, tx1, ty1)
            self._signed_badge(p)
        for fn in self.extra_layers:
            fn(p)
        if self.tool is not None and hasattr(self.tool, "paint_preview"):
            self.tool.paint_preview(p, self)

    def signed_badge_text(self) -> str:
        """What the corner of the heights view says on a signed-height map
        ('' otherwise): which file the colours come from."""
        d, r = self.doc, self.renderer
        if d is None or r is None or r.view != "heights" or not d.signed_mode:
            return ""
        if not d.signed_usable():
            return "Signed heights: " + d.signed.problem
        t = d.terrain
        return (f"Signed heights from map_heights.hgt (north up)  |  sea {t.min_sea_height:g} .. 0, "
                f"land 0 .. {t.max_land_height:g}")

    def _signed_badge(self, p: QPainter) -> None:
        text = self.signed_badge_text()
        if not text:
            return
        fm = p.fontMetrics()
        box = fm.boundingRect(QRect(0, 0, max(200, self.width() - 20), 200), Qt.TextWordWrap, text)
        box.moveTo(10, 10)
        p.fillRect(box.adjusted(-6, -4, 6, 4), QColor(0, 0, 0, 170))
        p.setPen(QColor(235, 235, 235))
        p.drawText(box, Qt.TextWordWrap, text)

    def _grid(self, p: QPainter, tx0, ty0, tx1, ty1) -> None:
        p.setPen(QPen(QColor(0, 0, 0, 50), 1))
        for x in range(tx0, tx1 + 1):
            sx = (x - self.ox) * self.zoom
            p.drawLine(QPointF(sx, 0), QPointF(sx, self.height()))
        for y in range(ty0, ty1 + 1):
            sy = (y - self.oy) * self.zoom
            p.drawLine(QPointF(0, sy), QPointF(self.width(), sy))

    def _markers(self, p: QPainter, tx0, ty0, tx1, ty1) -> None:
        import numpy as np
        from ..game import vocab
        keys = self.doc.keys[ty0:ty1, tx0:tx1]
        size = max(4.0, min(14.0, self.zoom * 0.9))
        p.setRenderHint(QPainter.Antialiasing, True)
        for key, fill in ((vocab.SETTLEMENT_KEY, QColor(250, 210, 60)),
                          (vocab.PORT_KEY, QColor(90, 200, 255))):
            ys, xs = np.nonzero(keys == key)
            if len(xs) > 4000:                 # zoomed far out: too many to draw usefully
                continue
            p.setPen(QPen(QColor(0, 0, 0), 1.2))
            p.setBrush(QBrush(fill))
            for x, y in zip((xs + tx0).tolist(), (ys + ty0).tolist()):
                c = self.to_screen(x + 0.5, y + 0.5)
                if key == vocab.SETTLEMENT_KEY:
                    p.drawEllipse(c, size / 2, size / 2)
                else:
                    s = size / 2
                    p.drawPolygon(QPolygonF([QPointF(c.x(), c.y() - s), QPointF(c.x() + s, c.y()),
                                             QPointF(c.x(), c.y() + s), QPointF(c.x() - s, c.y())]))
        p.setRenderHint(QPainter.Antialiasing, False)

    # -- input ---------------------------------------------------------
    def _tile_of(self, ev) -> Tuple[float, float]:
        pos = ev.position()
        return self.to_tile(pos.x(), pos.y())

    def mousePressEvent(self, ev: QMouseEvent) -> None:
        self.setFocus()
        if ev.button() in (Qt.MiddleButton, Qt.RightButton):
            pos = ev.position()
            self._pan = (pos.x(), pos.y(), self.ox, self.oy)
            self.setCursor(Qt.ClosedHandCursor)
            return
        if ev.button() == Qt.LeftButton and self.doc is not None:
            tx, ty = self._tile_of(ev)
            if self.tool is not None and self.tool.press(tx, ty, ev.modifiers()):
                return
            if 0 <= tx < self.doc.width and 0 <= ty < self.doc.height:
                self.clicked.emit(int(tx), int(ty))

    def mouseMoveEvent(self, ev: QMouseEvent) -> None:
        pos = ev.position()
        if self._pan is not None:
            sx, sy, ox, oy = self._pan
            self.ox = ox - (pos.x() - sx) / self.zoom
            self.oy = oy - (pos.y() - sy) / self.zoom
            self.update()
            return
        if self.doc is None:
            return
        tx, ty = self._tile_of(ev)
        inside = 0 <= tx < self.doc.width and 0 <= ty < self.doc.height
        self.hovered.emit(int(tx) if inside else -1, int(ty) if inside else -1)
        if self.tool is not None:
            self.tool.move(tx, ty, bool(ev.buttons() & Qt.LeftButton), ev.modifiers())

    def mouseReleaseEvent(self, ev: QMouseEvent) -> None:
        if self._pan is not None and ev.button() in (Qt.MiddleButton, Qt.RightButton):
            self._pan = None
            self.unsetCursor()
            return
        if ev.button() == Qt.LeftButton and self.tool is not None and self.doc is not None:
            tx, ty = self._tile_of(ev)
            self.tool.release(tx, ty, ev.modifiers())

    def mouseDoubleClickEvent(self, ev: QMouseEvent) -> None:
        if ev.button() == Qt.LeftButton and self.tool is not None and hasattr(self.tool, "double"):
            tx, ty = self._tile_of(ev)
            self.tool.double(tx, ty)

    def wheelEvent(self, ev: QWheelEvent) -> None:
        steps = ev.angleDelta().y() / 120.0
        if steps:
            self.zoom_by(1.25 ** steps, ev.position())

    def leaveEvent(self, _ev) -> None:
        self.hovered.emit(-1, -1)
        if self.tool is not None and hasattr(self.tool, "leave"):
            self.tool.leave()

    def sizeHint(self) -> QSize:
        # the map is the window's main thing: ask for the room, so the side
        # panels don't take it
        return QSize(900, 700)

    def minimumSizeHint(self) -> QSize:
        return QSize(320, 240)

    def resizeEvent(self, ev) -> None:
        first = ev.oldSize().width() <= 0
        super().resizeEvent(ev)
        if first:
            self.fit()
