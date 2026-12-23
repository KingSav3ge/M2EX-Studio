"""Mod > Interface... > Campaign HUD: how the campaign map's bottom panel looks
with the mod's own sprites. A viewer: it changes nothing. The layout is worked
out in :mod:`twit.studio.edit.campaign_hud`."""
from __future__ import annotations

import html
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton,
                               QSizePolicy, QTextBrowser, QVBoxLayout, QWidget)

from ..edit import campaign_hud as hud, uiscreen
from ..edit.mapdoc import MapDoc, StudioError
from ..game.moddata import ModData


class HudPicture(QWidget):
    """The picture scaled to fit, with the pieces under the mouse and clicked
    outlined. Signals carry a piece, or None."""
    hovered = Signal(object)
    clicked = Signal(object)

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.setMinimumSize(480, 270)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.pixmap = QPixmap()
        self.layout_: Optional[hud.HudLayout] = None
        self.over = self.chosen = None
        self.near = False               # show only the panel, larger

    def show_hud(self, layout: Optional[hud.HudLayout], pixmap: QPixmap) -> None:
        self.layout_, self.pixmap = layout, pixmap
        self.over = self.chosen = None
        self.update()

    def source(self) -> QRectF:
        """The part of the picture that is shown."""
        full = QRectF(self.pixmap.rect())
        if self.near and self.layout_:
            x0, y0, x1, y1 = self.layout_.on_screen(self.layout_.panel)
            return QRectF(x0, y0, x1 - x0, y1 - y0).intersected(full)
        return full

    def target(self) -> QRectF:
        src = self.source()
        if src.isEmpty():
            return QRectF()
        k = min(self.width() / src.width(), self.height() / src.height())
        w, h = src.width() * k, src.height() * k
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def piece_at(self, pos: QPointF):
        src, dst = self.source(), self.target()
        if self.layout_ is None or dst.isEmpty() or not dst.contains(pos):
            return None
        k = src.width() / dst.width()
        return self.layout_.at(src.x() + (pos.x() - dst.x()) * k, src.y() + (pos.y() - dst.y()) * k)

    def paintEvent(self, _ev) -> None:
        src, dst = self.source(), self.target()
        if dst.isEmpty():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawPixmap(dst, self.pixmap, src)
        k = dst.width() / src.width()
        for piece, colour in ((self.over, QColor(255, 255, 255)), (self.chosen, QColor(255, 210, 0))):
            if piece is not None:
                x0, y0, x1, y1 = self.layout_.on_screen(piece.box)
                p.setPen(QPen(colour, 2))
                p.drawRect(QRectF(dst.x() + (x0 - src.x()) * k, dst.y() + (y0 - src.y()) * k,
                                  (x1 - x0) * k, (y1 - y0) * k))

    def mouseMoveEvent(self, ev) -> None:
        self._over(self.piece_at(ev.position()))

    def leaveEvent(self, _ev) -> None:
        self._over(None)

    def _over(self, piece) -> None:
        if piece is not self.over:
            self.over = piece
            self.hovered.emit(piece)
            self.update()

    def mousePressEvent(self, ev) -> None:
        if ev.button() == Qt.LeftButton:
            self.chosen = self.piece_at(ev.position())
            self.clicked.emit(self.chosen)
            self.update()


class CampaignHudTab(QWidget):
    """``go_to_sprite(sheet, name)`` shows a sprite on the sprites tab."""

    def __init__(self, doc: MapDoc, go_to_sprite: Callable[[str, str], None]):
        super().__init__()
        self.doc, self.go_to_sprite = doc, go_to_sprite
        self.md = ModData(doc.mod.data)
        self.sheets: Optional[hud.Sheets] = None
        self.hud: Optional[hud.HudLayout] = None
        self.pages: Optional[hud.Pages] = None
        self.image = None
        self._stale = True              # built when first shown

        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        self.faction, self.culture, self.screen_size, self.style_ = (QComboBox() for _ in range(4))
        for label, box in (("Faction", self.faction), ("Culture's look", self.culture),
                           ("Screen", self.screen_size), ("Interface", self.style_)):
            row.addWidget(QLabel(label))
            row.addWidget(box)
        self.selected = QCheckBox("Settlement selected")
        self.selected.setChecked(True)
        self.near = QCheckBox("Panel only")
        row.addWidget(self.selected)
        row.addWidget(self.near)
        row.addStretch(1)
        again = QPushButton("Read again")
        again.setToolTip("Read the sheets and pages from disk again")
        again.clicked.connect(self.reload)
        row.addWidget(again)
        lay.addLayout(row)

        middle = QHBoxLayout()
        self.view = HudPicture()
        middle.addWidget(self.view, 4)
        side = QVBoxLayout()
        self.details = QTextBrowser()
        side.addWidget(self.details, 1)
        self.jump = QPushButton("Show on the sprites tab")
        self.jump.setEnabled(False)
        self.jump.clicked.connect(self._jump)
        side.addWidget(self.jump)
        self.save = QPushButton("Save as PNG...")
        self.save.clicked.connect(self._save)
        side.addWidget(self.save)
        middle.addLayout(side, 1)
        lay.addLayout(middle, 1)
        self.under = QLabel(" ")
        lay.addWidget(self.under)
        self.message = QLabel("")
        self.message.setWordWrap(True)
        lay.addWidget(self.message)

        for w, h in hud.SCREENS:
            self.screen_size.addItem(f"{w} x {h}", (w, h))
        self.screen_size.setCurrentIndex(self.screen_size.findText("1920 x 1080"))
        self.style_.addItem("Classic", hud.CLASSIC)
        self.style_.addItem("Rescaled", hud.RESCALED)
        self.culture.addItems(self.md.names_of("cultures") or ["southern_european"])
        default, _enabled, _where, on = uiscreen.interface_style(self.md)
        if on and (default or "").lower() == hud.RESCALED:
            self.style_.setCurrentIndex(1)

        self.faction.currentIndexChanged.connect(self._faction_chosen)
        for box in (self.culture, self.screen_size, self.style_):
            box.currentIndexChanged.connect(self.redraw)
        self.selected.toggled.connect(self.redraw)
        self.near.toggled.connect(self._near)
        self.view.hovered.connect(lambda p: self.under.setText(p.label if p else " "))
        self.view.clicked.connect(self._show_piece)

    def showEvent(self, ev) -> None:
        super().showEvent(ev)
        if self._stale:
            self.reload()

    # -- reading and drawing -------------------------------------------------
    def reload(self) -> None:
        self._stale = False
        self.md = ModData(self.doc.mod.data)
        self.sheets = hud.Sheets(self.md)
        self.settings = hud.Settings.read(self.md)
        self.radar = hud.Radar.read(self.md, self.doc.campaign)
        self.pages = None
        was = self.faction.currentText()
        self.faction.blockSignals(True)
        self.faction.clear()
        for s in hud.symbols(self.md, self.sheets):
            self.faction.addItem(s.label, s)
        self.faction.setCurrentIndex(max(0, self.faction.findText(was)))
        self.faction.blockSignals(False)
        self._faction_chosen()

    def _faction_chosen(self, *_a) -> None:
        """A faction brings its culture; another can be picked afterwards."""
        s = self.faction.currentData()
        i = self.culture.findText(s.culture) if s and s.culture else -1
        self.culture.blockSignals(True)
        if i >= 0:
            self.culture.setCurrentIndex(i)
        self.culture.blockSignals(False)
        self.redraw()

    def redraw(self, *_a) -> None:
        if self.sheets is None:
            return
        self.hud = self.image = None
        self._show_piece(None)
        said = list(self.sheets.problems)
        if self.sheets.all(hud.STRATEGY) or self.sheets.all(hud.SHARED):
            culture = self.culture.currentText()
            if self.pages is None or self.pages.culture != culture:
                self.pages = hud.Pages(self.md, culture)
            symbol = self.faction.currentData()
            try:
                self.hud = hud.arrange(
                    self.sheets, self.screen_size.currentData(), self.style_.currentData(),
                    symbol.sprite if symbol else "",
                    self.selected.isChecked(), self.settings,
                    (self.doc.width, self.doc.height) if self.radar.background is not None else None)
                self.image, undrawn = hud.compose(self.hud, self.pages, self.radar)
            except (StudioError, OSError, ValueError) as exc:
                self.hud = self.image = None
                said.append(f"The HUD can't be drawn: {exc}")
            else:
                said += self.hud.notes + undrawn
                if self.hud.missing:
                    said.append("Not in the sheets, so left out: " + ", ".join(
                        dict.fromkeys(f"{name} ({label})" for _sheet, name, label in self.hud.missing)) + ".")
        else:
            said.append("There's nothing to draw the HUD from.")
        self.message.setText("\n".join(said) or "Positions are the engine's own, not set in these sheets. "
                                                "Texts are samples and cards are outlined.")
        self.save.setEnabled(self.image is not None)
        self.view.show_hud(self.hud, _pixmap(self.image) if self.image is not None else QPixmap())

    def _near(self, on: bool) -> None:
        self.view.near = on
        self.view.update()

    # -- a piece -------------------------------------------------------------
    def _show_piece(self, piece) -> None:
        self.jump.setEnabled(piece is not None and piece.art is not None)
        if piece is None:
            self.details.setPlainText("Click a piece of the HUD to see where it comes from.")
            return
        self.details.setHtml("".join(f"<p><b>{html.escape(k)}</b><br>{html.escape(v)}</p>"
                                     for k, v in hud.describe(piece, self.hud, self.pages)))

    def _jump(self) -> None:
        piece = self.view.chosen
        if piece is not None and piece.art is not None:
            self.go_to_sprite(piece.art.sheet, piece.art.name)

    # -- saving --------------------------------------------------------------
    def _save(self) -> None:
        if self.image is None:
            return
        name, _ = QFileDialog.getSaveFileName(self, "Save the picture", "campaign_hud.png", "PNG picture (*.png)")
        if name:
            self.save_png(name if name.lower().endswith(".png") else name + ".png")

    def save_png(self, path) -> None:
        try:
            self.image.save(Path(path), format="PNG")
        except OSError as exc:
            QMessageBox.warning(self, "Campaign HUD", f"The picture couldn't be saved: {exc}")


def _pixmap(im) -> QPixmap:
    raw = im.tobytes("raw", "RGBA")
    return QPixmap.fromImage(QImage(raw, im.width, im.height, 4 * im.width, QImage.Format_RGBA8888).copy())
