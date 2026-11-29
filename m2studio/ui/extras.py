"""Things drawn over the map that aren't map layers: the campaign's
objects from descr_strat.txt, and a picture to trace over."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QBrush

from ..edit.mapdoc import MapDoc

COLOURS = {"resource": QColor(120, 230, 120), "fort": QColor(220, 120, 60),
           "watchtower": QColor(200, 200, 255), "landmark": QColor(255, 120, 255),
           "character": QColor(255, 80, 80)}


class ObjectsLayer:
    """Resources, forts, watchtowers and characters at their tiles."""

    def __init__(self, canvas):
        self.canvas = canvas
        self.on = False

    def __call__(self, p: QPainter) -> None:
        c = self.canvas
        d: Optional[MapDoc] = c.doc
        if not self.on or d is None or d.strat is None or c.zoom < 1.5:
            return
        x0, y0 = c.ox, c.oy
        x1, y1 = c.ox + c.width() / c.zoom, c.oy + c.height() / c.zoom
        s = max(3.0, min(10.0, c.zoom * 0.6))
        items = [(o.kind, o.x, o.y) for o in d.strat.objects] + \
                [("character", ch.x, ch.y) for ch in d.strat.characters()]
        p.setPen(QPen(QColor(0, 0, 0), 1))
        for kind, gx, gy in items:
            x, y = d.image_xy(gx, gy)
            if not (x0 - 1 <= x <= x1 and y0 - 1 <= y <= y1):
                continue
            centre = c.to_screen(x + 0.5, y + 0.5)
            p.setBrush(QBrush(COLOURS.get(kind, QColor(255, 255, 255))))
            if kind == "character":
                p.drawEllipse(centre, s / 2, s / 2)
            else:
                p.drawRect(QRectF(centre.x() - s / 2, centre.y() - s / 2, s, s))


class TracingLayer:
    """A picture stretched over the map, half see-through."""

    def __init__(self, canvas):
        self.canvas = canvas
        self.image: Optional[QImage] = None
        self._buf = None
        self.opacity = 0.5
        self.path: Optional[Path] = None

    def load(self, path: Path, width: int, height: int) -> None:
        with Image.open(path) as im:
            rgba = im.convert("RGBA").resize((width, height), Image.Resampling.BILINEAR)
        a = np.asarray(rgba, dtype=np.uint8)
        self._buf = np.ascontiguousarray(a[..., [2, 1, 0, 3]])     # BGRA = ARGB32 little-endian
        self.image = QImage(self._buf.data, width, height, width * 4, QImage.Format_ARGB32)
        self.path = Path(path)

    def clear(self) -> None:
        self.image = None
        self._buf = None
        self.path = None

    def __call__(self, p: QPainter) -> None:
        c = self.canvas
        if self.image is None or c.doc is None:
            return
        a = c.to_screen(0, 0)
        b = c.to_screen(c.doc.width, c.doc.height)
        p.setOpacity(self.opacity)
        p.drawImage(QRectF(a, b), self.image)
        p.setOpacity(1.0)
