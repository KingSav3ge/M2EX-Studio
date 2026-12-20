"""Mod > Interface...: the mod's interface - its pictures, the sprite sheets
its buttons and panels are cut from, each faction's look, the game's text,
and what shows on screen."""
from __future__ import annotations

import io
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFileDialog, QFormLayout, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QScrollArea,
                               QSlider, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget,
                               QTextBrowser, QVBoxLayout, QWidget)

from ..edit import describe, factionlook, hudlayout, sprites, uiassets, uiscreen, uitext
from ..edit.mapdoc import MapDoc, StudioError
from ..game.moddata import ModData
from .create import pixmap

IMAGES = "Pictures (*.png *.tga *.jpg *.jpeg *.bmp *.dds)"


def to_pixmap(im, size: int = 0) -> QPixmap:
    im = im.convert("RGBA")
    if size and max(im.size) > size:
        im = im.copy()
        im.thumbnail((size, size))
    raw = im.tobytes("raw", "RGBA")
    return QPixmap.fromImage(QImage(raw, im.width, im.height, 4 * im.width, QImage.Format_RGBA8888).copy())


class RecolourDialog(QDialog):
    """Hue, saturation, brightness and a tint, with a live preview."""

    def __init__(self, parent, image):
        super().__init__(parent)
        self.setWindowTitle("Recolour")
        self.image = image.convert("RGBA")
        lay = QVBoxLayout(self)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumHeight(220)
        lay.addWidget(self.preview)
        f = QFormLayout()
        self.hue = QSlider(Qt.Horizontal)
        self.hue.setRange(-180, 180)
        self.sat = QDoubleSpinBox()
        self.sat.setRange(0, 3)
        self.sat.setSingleStep(0.1)
        self.sat.setValue(1)
        self.bri = QDoubleSpinBox()
        self.bri.setRange(0, 3)
        self.bri.setSingleStep(0.1)
        self.bri.setValue(1)
        self.tint_btn = QPushButton("Choose...")
        self.tint = None
        self.strength = QSlider(Qt.Horizontal)
        self.strength.setRange(0, 100)
        f.addRow("Hue (degrees)", self.hue)
        f.addRow("Saturation", self.sat)
        f.addRow("Brightness", self.bri)
        f.addRow("Tint colour", self.tint_btn)
        f.addRow("Tint strength", self.strength)
        lay.addLayout(f)
        for w in (self.hue, self.strength):
            w.valueChanged.connect(self._update)
        for w in (self.sat, self.bri):
            w.valueChanged.connect(self._update)
        self.tint_btn.clicked.connect(self._pick)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._update()

    def _pick(self) -> None:
        c = QColorDialog.getColor(parent=self)
        if c.isValid():
            self.tint = (c.red(), c.green(), c.blue())
            self.tint_btn.setStyleSheet(f"background: {c.name()}")
            if not self.strength.value():
                self.strength.setValue(40)
            self._update()

    def ops(self) -> dict:
        return dict(hue=float(self.hue.value()), saturation=self.sat.value(), brightness=self.bri.value(),
                    tint=self.tint, strength=self.strength.value() / 100.0)

    def _update(self, *_a) -> None:
        im = uiassets.recolour(self.image, **self.ops())
        k = max(1, min(3, 200 // max(im.size)))
        self.preview.setPixmap(to_pixmap(im.resize((im.width * k, im.height * k)), 400))


def fit_mode(parent) -> Optional[str]:
    from PySide6.QtWidgets import QInputDialog
    modes = {"Fit inside (keep its shape)": "fit", "Fill (crop the overflow)": "fill", "Stretch": "stretch"}
    got, ok = QInputDialog.getItem(parent, "Your picture", "How should it fit?", list(modes), 0, False)
    return modes[got] if ok else None


class InterfaceDialog(QDialog):
    def __init__(self, window, doc: MapDoc):
        super().__init__(window)
        self.window_, self.doc = window, doc
        self.md = ModData(doc.mod.data)
        self.setWindowTitle("Interface")
        self.resize(1400, 880)
        lay = QVBoxLayout(self)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)
        self._pictures_tab()
        self._sprites_tab()
        self._hud_tab()
        self._factions_tab()
        self._text_tab()
        self._screen_tab()
        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.rejected.connect(self.close)
        lay.addWidget(close)

    # -- saving --------------------------------------------------------------
    def review(self, plan, title: str, notes=(), then=None) -> None:
        if plan.empty():
            QMessageBox.information(self, title, "Nothing has changed.")
            return

        def done(_entry):
            self.md = ModData(self.doc.mod.data)
            if then:
                then()
        self.window_.review_plan(plan, list(notes), [], title, on_done=done)

    def _try(self, fn, *a, **kw):
        try:
            return fn(*a, **kw)
        except StudioError as exc:
            QMessageBox.warning(self, "Interface", str(exc))
            return None

    # -- pictures ------------------------------------------------------------
    def _pictures_tab(self) -> None:
        w = QWidget()
        lay = QHBoxLayout(w)
        left = QVBoxLayout()
        self.p_cat = QComboBox()
        self.cats = uiassets.categories()
        self.p_cat.addItems([c.label for c in self.cats])
        self.p_cat.currentIndexChanged.connect(self._fill_pictures)
        left.addWidget(self.p_cat)
        self.p_help = QLabel("")
        self.p_help.setWordWrap(True)
        left.addWidget(self.p_help)
        self.p_find = QLineEdit()
        self.p_find.setPlaceholderText("Find...")
        self.p_find.textChanged.connect(self._filter_pictures)
        left.addWidget(self.p_find)
        self.p_list = QListWidget()
        self.p_list.currentItemChanged.connect(self._show_picture)
        left.addWidget(self.p_list, 1)
        lay.addLayout(left, 2)
        right = QVBoxLayout()
        self.p_view = QLabel("")
        self.p_view.setAlignment(Qt.AlignCenter)
        self.p_view.setMinimumSize(420, 380)
        right.addWidget(self.p_view, 1)
        self.p_info = QTextBrowser()
        self.p_info.setMaximumHeight(150)
        right.addWidget(self.p_info)
        row = QGridLayout()
        for i, (label, fn) in enumerate((("Replace with my picture...", self.replace_picture),
                                         ("Recolour...", self.recolour_picture),
                                         ("Copy the game's into the mod", self.copy_picture),
                                         ("Back to the game's", self.revert_picture),
                                         ("Save a copy as PNG...", self.export_picture))):
            b = QPushButton(label)
            b.clicked.connect(fn)
            row.addWidget(b, i // 3, i % 3)
        right.addLayout(row)
        lay.addLayout(right, 3)
        self.tabs.addTab(w, "Pictures")
        self._pictures: List = []
        self._fill_pictures()

    def _fill_pictures(self, *_a) -> None:
        cat = self.cats[self.p_cat.currentIndex()]
        self.p_help.setText(cat.help)
        self._pictures = uiassets.pictures(self.md, cat)
        self._filter_pictures()

    def _filter_pictures(self, *_a) -> None:
        want = self.p_find.text().strip().lower()
        self.p_list.clear()
        n = 0
        for rel, where in self._pictures:
            if want and want not in rel:
                continue
            it = QListWidgetItem(f"{rel}   [{where}]")
            it.setData(Qt.UserRole, rel)
            if where == "mod":
                it.setForeground(QColor(20, 90, 160))
            self.p_list.addItem(it)
            n += 1
            if n >= 4000:
                self.p_list.addItem("... more: type to narrow the list")
                break

    def _picture(self) -> Optional[str]:
        it = self.p_list.currentItem()
        return it.data(Qt.UserRole) if it is not None else None

    def _show_picture(self, *_a) -> None:
        rel = self._picture()
        self.p_view.clear()
        if not rel:
            return
        data = self.md.read_any(rel)
        where = self.md.where(rel) or ""
        lines = []
        try:
            im = uiassets.load_image(data)
            k = max(1, min(4, 360 // max(im.size)))
            self.p_view.setPixmap(to_pixmap(im.resize((im.width * k, im.height * k)) if k > 1 else im, 700))
            lines.append(f"{im.size[0]} x {im.size[1]}, {im.mode}, {len(data):,} bytes")
        except Exception:
            self.p_view.setText("(can't be shown)")
        d = describe.picture(self.md, rel, where)
        self.p_info.setHtml(d.html() + "<br>" + "<br>".join(lines) +
                            ("<br><i>The mod's own copy.</i>" if where == "mod" else
                             "<br><i>The game's own; changing it puts a copy in the mod.</i>"))

    def replace_picture(self) -> None:
        rel = self._picture()
        if not rel:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Your picture", "", IMAGES)
        if not path:
            return
        mode = fit_mode(self)
        if mode:
            plan = self._try(uiassets.plan_replace, self.doc, rel, Path(path).read_bytes(), mode)
            if plan:
                self.review(plan, "Replace a picture", then=self._refresh_pictures)

    def recolour_picture(self) -> None:
        rel = self._picture()
        if not rel:
            return
        data = self.md.read_any(rel)
        dlg = RecolourDialog(self, uiassets.load_image(data))
        if dlg.exec():
            plan = self._try(uiassets.plan_recolour, self.doc, rel, **dlg.ops())
            if plan:
                self.review(plan, "Recolour a picture", then=self._refresh_pictures)

    def copy_picture(self) -> None:
        rel = self._picture()
        if rel:
            plan = self._try(uiassets.plan_copy_in, self.doc, [rel])
            if plan:
                self.review(plan, "Copy into the mod", then=self._refresh_pictures)

    def revert_picture(self) -> None:
        rel = self._picture()
        if rel:
            plan = self._try(uiassets.plan_revert, self.doc, rel)
            if plan:
                self.review(plan, "Back to the game's picture", then=self._refresh_pictures)

    def export_picture(self) -> None:
        rel = self._picture()
        if not rel:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save as PNG", Path(rel).name.split(".")[0] + ".png",
                                              "PNG (*.png)")
        if path:
            uiassets.load_image(self.md.read_any(rel)).save(path, format="PNG")

    def _refresh_pictures(self) -> None:
        keep = self._picture()
        self._fill_pictures()
        for i in range(self.p_list.count()):
            if self.p_list.item(i).data(Qt.UserRole) == keep:
                self.p_list.setCurrentRow(i)
                break

    # -- sprites -------------------------------------------------------------
    def _sprites_tab(self) -> None:
        w = QWidget()
        lay = QHBoxLayout(w)
        left = QVBoxLayout()
        top = QFormLayout()
        self.s_file = QComboBox()
        self.s_file.addItems([f for f in sprites.SD_FILES if self.md.where(f)])
        top.addRow("Definitions", self.s_file)
        self.s_culture = QComboBox()
        self.s_culture.addItems(self.md.names_of("cultures") or ["southern_european"])
        top.addRow("Culture's look", self.s_culture)
        left.addLayout(top)
        self.s_find = QLineEdit()
        self.s_find.setPlaceholderText("Find a sprite (END_TURN, FACTION_LOGO_...)")
        left.addWidget(self.s_find)
        self.s_list = QListWidget()
        left.addWidget(self.s_list, 1)
        lay.addLayout(left, 2)
        right = QVBoxLayout()
        self.s_page = QLabel("")
        self.s_page.setAlignment(Qt.AlignCenter)
        sc = QScrollArea()
        sc.setWidget(self.s_page)
        sc.setWidgetResizable(True)
        sc.setMinimumHeight(420)
        right.addWidget(sc, 3)
        mid = QHBoxLayout()
        self.s_piece = QLabel("")
        self.s_piece.setFixedSize(220, 200)
        self.s_piece.setAlignment(Qt.AlignCenter)
        mid.addWidget(self.s_piece)
        box = QFormLayout()
        self.s_rect = [QSpinBox() for _ in range(4)]
        for label, sb in zip(("x", "y", "width", "height"), self.s_rect):
            sb.setRange(0, 8192)
            box.addRow(label, sb)
        apply_ = QPushButton("Move / resize on the page")
        apply_.clicked.connect(self.apply_rect)
        box.addRow(apply_)
        self.s_info = QLabel("")
        self.s_info.setWordWrap(True)
        box.addRow(self.s_info)
        mid.addLayout(box, 1)
        right.addLayout(mid)
        row = QHBoxLayout()
        self.s_all = QCheckBox("Every culture's page")
        rep = QPushButton("Replace with my picture...")
        rep.clicked.connect(self.replace_sprite)
        rec = QPushButton("Recolour...")
        rec.clicked.connect(self.recolour_sprite)
        row.addWidget(self.s_all)
        row.addWidget(rep)
        row.addWidget(rec)
        right.addLayout(row)
        note = QLabel("Where each piece appears on screen is fixed by the game's engine; changing a sprite "
                      "changes what is drawn there. Moving or resizing changes which part of the page it is cut "
                      "from.")
        note.setWordWrap(True)
        right.addWidget(note)
        lay.addLayout(right, 3)
        self.tabs.addTab(w, "Interface sprites")
        self.sd = None
        self.s_file.currentIndexChanged.connect(self._load_sd)
        self.s_culture.currentIndexChanged.connect(lambda *_: self._show_sprite())
        self.s_find.textChanged.connect(self._fill_sprites)
        self.s_list.currentItemChanged.connect(lambda *_: self._show_sprite())
        self._load_sd()

    def _load_sd(self, *_a) -> None:
        f = self.s_file.currentText()
        self.sd = self._try(sprites.SpriteDefs.read, self.md, f) if f else None
        self._fill_sprites()

    def _fill_sprites(self, *_a) -> None:
        self.s_list.clear()
        if self.sd is None:
            self.s_list.addItem("No sprite definitions (ui/*.sd.xml) in the mod or the game.")
            return
        want = self.s_find.text().strip().lower()
        for sp in self.sd.sprites():
            if want and want not in sp.name.lower():
                continue
            it = QListWidgetItem(f"{sp.name}   ({sp.page.file})")
            it.setData(Qt.UserRole, sp.name)
            self.s_list.addItem(it)

    def _sprite(self):
        it = self.s_list.currentItem()
        return self.sd.find(it.data(Qt.UserRole)) if it is not None and it.data(Qt.UserRole) and self.sd else None

    def select_sprite(self, sd_file: str, name: str) -> None:
        self.s_find.blockSignals(True)
        i = self.s_file.findText(sd_file)
        if i >= 0:
            self.s_file.setCurrentIndex(i)
        self.s_find.setText(name)
        self.s_find.blockSignals(False)
        self._fill_sprites()
        for k in range(self.s_list.count()):
            if self.s_list.item(k).data(Qt.UserRole) == name:
                self.s_list.setCurrentRow(k)
        self.tabs.setCurrentIndex(1)

    def _show_sprite(self) -> None:
        sp = self._sprite()
        self.s_page.clear()
        self.s_piece.clear()
        if sp is None:
            return
        culture = self.s_culture.currentText()
        rel = sprites.page_path(self.md, sp.page.file, culture)
        for sb, v in zip(self.s_rect, (sp.x, sp.y, sp.w, sp.h)):
            sb.setValue(v)
        if rel is None:
            self.s_info.setText(f"The page {sp.page.file} isn't in the mod or the game for {culture}.")
            return
        self.s_info.setText(f"{sp.name}: {sp.w} x {sp.h} at {sp.x}, {sp.y} on {rel} "
                            f"[{self.md.where(rel)}]")
        try:
            page = uiassets.load_image(self.md.read_any(rel)).convert("RGBA")
        except StudioError as exc:
            self.s_info.setText(str(exc))
            return
        pm = to_pixmap(page)
        p = QPainter(pm)
        p.setPen(QPen(QColor(255, 0, 255), 2))
        p.drawRect(QRect(sp.x, sp.y, sp.w, sp.h))
        p.end()
        self.s_page.setPixmap(pm)
        piece = page.crop((sp.x, sp.y, sp.x + sp.w, sp.y + sp.h))
        k = max(1, min(4, 190 // max(piece.size)))
        self.s_piece.setPixmap(to_pixmap(piece.resize((piece.width * k, piece.height * k)), 200))

    def apply_rect(self) -> None:
        sp = self._sprite()
        if sp is None:
            return
        try:
            self.sd.set_rect(sp.name, *(sb.value() for sb in self.s_rect))
        except StudioError as exc:
            QMessageBox.warning(self, "Sprite", str(exc))
            return
        self.review(sprites.plan_definitions(self.doc, self.sd), "Move a sprite", then=self._load_sd)

    def replace_sprite(self) -> None:
        sp = self._sprite()
        if sp is None:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Your picture", "", IMAGES)
        if not path:
            return
        mode = fit_mode(self)
        if mode:
            plan = self._try(sprites.plan_sprite_picture, self.doc, self.sd, sp.name, self.s_culture.currentText(),
                             image_bytes=Path(path).read_bytes(), mode=mode, all_cultures=self.s_all.isChecked())
            if plan:
                self.review(plan, "Replace a sprite", then=self._show_sprite)

    def recolour_sprite(self) -> None:
        sp = self._sprite()
        if sp is None:
            return
        rel = sprites.page_path(self.md, sp.page.file, self.s_culture.currentText())
        if rel is None:
            return
        dlg = RecolourDialog(self, sprites.crop(self.md, rel, sp))
        if dlg.exec():
            plan = self._try(sprites.plan_sprite_picture, self.doc, self.sd, sp.name, self.s_culture.currentText(),
                             all_cultures=self.s_all.isChecked(), **dlg.ops())
            if plan:
                self.review(plan, "Recolour a sprite", then=self._show_sprite)

    # -- the campaign HUD ----------------------------------------------------
    def _hud_tab(self) -> None:
        w = QWidget()
        lay = QHBoxLayout(w)
        left = QVBoxLayout()
        top = QHBoxLayout()
        self.h_culture = QComboBox()
        self.h_culture.addItems(self.md.names_of("cultures") or ["southern_european"])
        self.h_faction = QComboBox()
        info = self.md.faction_info()
        self.h_faction.addItems([f for f in info if not f.endswith("_shadow")])
        self.h_screen = QComboBox()
        for label, size in (("1024 x 768 (the layout)", (1024, 768)), ("1280 x 1024", (1280, 1024)),
                            ("1600 x 900", (1600, 900)), ("1920 x 1080", (1920, 1080)),
                            ("2560 x 1440", (2560, 1440))):
            self.h_screen.addItem(label, size)
        for lab, wd in (("Culture", self.h_culture), ("Faction", self.h_faction), ("Screen", self.h_screen)):
            top.addWidget(QLabel(lab))
            top.addWidget(wd, 1)
        left.addLayout(top)
        self.h_view = HudView(self)
        left.addWidget(self.h_view, 1)
        self.h_hover = QLabel("Point at a piece to see what it is; click to pick it.")
        left.addWidget(self.h_hover)
        lay.addLayout(left, 3)
        right = QVBoxLayout()
        self.h_info = QTextBrowser()
        right.addWidget(self.h_info, 1)
        for label, fn in (("Replace its picture...", self._hud_replace), ("Recolour...", self._hud_recolour),
                          ("Its place and size on its sheet...", self._hud_on_sheet)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            right.addWidget(b)
        hl = QFormLayout()
        self.h_height = QSpinBox()
        self.h_height.setRange(40, 760)
        hl.addRow("Left panel's height (moves the whole HUD)", self.h_height)
        right.addLayout(hl)
        b = QPushButton("Use this height")
        b.clicked.connect(self._hud_height)
        right.addWidget(b)
        b = QPushButton("Save the HUD as PNG...")
        b.clicked.connect(self._hud_png)
        right.addWidget(b)
        note = QLabel("The HUD as the game draws it: laid out on 1024 x 768 and stretched to the screen. The "
                      "buttons' places are the engine's; the panels' widths, the left panel's height (which "
                      "sets where the whole HUD starts) and every picture are the mod's. Places from the "
                      "RTW-M2TW Campaign Editor, which took them from the M2EX engine.")
        note.setWordWrap(True)
        right.addWidget(note)
        lay.addLayout(right, 1)
        self.tabs.addTab(w, "Campaign HUD")
        self.h_pieces: List = []
        self.h_pick = None
        for wd in (self.h_culture, self.h_faction, self.h_screen):
            wd.currentIndexChanged.connect(lambda *_: self._hud_draw())
        self._hud_draw()

    def _hud_logo(self) -> Optional[str]:
        f = self.h_faction.currentText()
        if getattr(self, "fl", None) is not None and f in self.fl.factions():
            return self.fl.look(f).values.get("logo_index")
        return None

    def _hud_draw(self) -> None:
        cdir = self.doc.mod.campaign_dir(self.doc.campaign) if getattr(self.doc, "campaign", "") else None
        try:
            im, self.h_pieces = hudlayout.compose(self.md, self.h_culture.currentText(), self._hud_logo(),
                                                  self.h_screen.currentData(), cdir,
                                                  self.h_pick.name if self.h_pick else None)
        except Exception as exc:
            self.h_view.setText(f"The HUD can't be drawn: {exc}")
            return
        self.h_image = im
        self.h_view.set_image(to_pixmap(im), self.h_screen.currentData())
        miss = hudlayout.missing(self.md)
        left = next((p for p in self.h_pieces if p.name == "left panel"), None)
        if left is not None:
            self.h_height.blockSignals(True)
            self.h_height.setValue(left.box[3])
            self.h_height.blockSignals(False)
        if miss:
            self.h_hover.setText("Not in this mod's sheets: " + ", ".join(miss[:6]))

    def hud_hover(self, x: float, y: float) -> None:
        p = hudlayout.piece_at(self.h_pieces, x, y)
        self.h_hover.setText(f"{p.name}" + (f" - {p.sprite}" if p.sprite else "") if p else
                             f"({int(x)}, {int(y)}) on 1024 x 768")

    def hud_click(self, x: float, y: float) -> None:
        self.h_pick = hudlayout.piece_at(self.h_pieces, x, y)
        p = self.h_pick
        if p is None:
            self.h_info.setPlainText("")
        else:
            lines = [f"<b>{p.name}</b>", f"On screen (1024 x 768): {p.box[2]} x {p.box[3]} at {p.box[0]}, "
                                         f"{p.box[1]}"]
            if p.sprite:
                sd = self._try(sprites.SpriteDefs.read, self.md, hudlayout.SHEETS[p.sheet])
                sp = sd.find(p.sprite) if sd else None
                if sp is not None:
                    lines += [f"Sprite {sp.name} in {hudlayout.SHEETS[p.sheet]}",
                              f"Cut from {sp.page.file}: {sp.w} x {sp.h} at {sp.x}, {sp.y}"]
                    if p.kind == "sprite" and (sp.w, sp.h) != p.box[2:]:
                        lines.append("The game stretches it to its place's size.")
            else:
                lines.append("Drawn by the game itself (not a sprite).")
            self.h_info.setHtml("<br>".join(lines))
        self._hud_draw()

    def _hud_sprite(self):
        p = self.h_pick
        if p is None or not p.sprite:
            QMessageBox.information(self, "Campaign HUD", "Pick a piece that is a sprite first.")
            return None, None
        sd = self._try(sprites.SpriteDefs.read, self.md, hudlayout.SHEETS[p.sheet])
        return sd, p.sprite

    def _hud_replace(self) -> None:
        sd, name = self._hud_sprite()
        if sd is None:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Your picture", "", IMAGES)
        if not path:
            return
        mode = fit_mode(self)
        if mode:
            plan = self._try(sprites.plan_sprite_picture, self.doc, sd, name, self.h_culture.currentText(),
                             image_bytes=Path(path).read_bytes(), mode=mode)
            if plan:
                self.review(plan, "Replace a HUD piece", then=self._hud_draw)

    def _hud_recolour(self) -> None:
        sd, name = self._hud_sprite()
        if sd is None:
            return
        sp = sd.find(name)
        rel = sprites.page_path(self.md, sp.page.file, self.h_culture.currentText())
        if rel is None:
            return
        dlg = RecolourDialog(self, sprites.crop(self.md, rel, sp))
        if dlg.exec():
            plan = self._try(sprites.plan_sprite_picture, self.doc, sd, name, self.h_culture.currentText(),
                             **dlg.ops())
            if plan:
                self.review(plan, "Recolour a HUD piece", then=self._hud_draw)

    def _hud_on_sheet(self) -> None:
        sd, name = self._hud_sprite()
        if sd is not None:
            self.s_culture.setCurrentText(self.h_culture.currentText())
            self.select_sprite(sd.rel, name)

    def _hud_height(self) -> None:
        sd = self._try(sprites.SpriteDefs.read, self.md, hudlayout.SHEETS["strategy"])
        sp = sd.find("STRAT_HUD_LEFT") if sd else None
        if sp is None:
            QMessageBox.warning(self, "Campaign HUD", "No STRAT_HUD_LEFT sprite in ui/strategy.sd.xml.")
            return
        h = self.h_height.value()
        if h == sp.h:
            return
        if QMessageBox.question(self, "Campaign HUD",
                                f"Make STRAT_HUD_LEFT {h} high instead of {sp.h}? It is then cut from "
                                f"{sp.page.file} at {sp.x}, {sp.y}, {sp.w} x {h} - draw that part of the page to "
                                f"match (Interface sprites), and the whole HUD starts at {768 - h} instead of "
                                f"{768 - sp.h}.") != QMessageBox.Yes:
            return
        if self._try(sd.set_rect, sp.name, sp.x, sp.y, sp.w, h) is None and sd.find(sp.name).h == h:
            self.review(sprites.plan_definitions(self.doc, sd), "HUD height", then=self._hud_draw)

    def _hud_png(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save the HUD", "campaign_hud.png", "PNG (*.png)")
        if path and getattr(self, "h_image", None) is not None:
            self.h_image.save(path, format="PNG")

    # -- factions ------------------------------------------------------------
    def _factions_tab(self) -> None:
        w = QWidget()
        lay = QHBoxLayout(w)
        try:
            self.fl = factionlook.FactionLooks(self.doc)
        except StudioError as exc:
            lay.addWidget(QLabel(str(exc)))
            self.tabs.addTab(w, "Faction looks")
            self.fl = None
            return
        self.f_list = QListWidget()
        self.f_list.addItems(self.fl.factions())
        self.f_list.setMaximumWidth(260)
        lay.addWidget(self.f_list)
        right = QVBoxLayout()
        f = QFormLayout()
        self.f_colours = {}
        for which in ("primary", "secondary"):
            b = QPushButton("")
            b.setMinimumWidth(160)
            b.clicked.connect(lambda _=False, wh=which: self._pick_colour(wh))
            self.f_colours[which] = b
            f.addRow(f"{which.title()} colour", b)
        self.f_fields = {}
        for key in ("loading_logo", "symbol", "rebel_symbol", "standard_index", "logo_index", "small_logo_index"):
            e = QLineEdit()
            e.editingFinished.connect(lambda k=key: self._set_field(k))
            self.f_fields[key] = e
            f.addRow(key, e)
        right.addLayout(f)
        self.f_pics = QGridLayout()
        right.addLayout(self.f_pics)
        right.addStretch(1)
        save = QPushButton("Review and save the faction looks...")
        save.clicked.connect(lambda: self.review(self.fl.plan(), "Faction looks", then=self.fl.saved))
        right.addWidget(save)
        lay.addLayout(right, 1)
        self.f_list.currentItemChanged.connect(lambda *_: self._show_faction())
        self.tabs.addTab(w, "Faction looks")
        if self.f_list.count():
            self.f_list.setCurrentRow(0)

    def _faction(self) -> Optional[str]:
        it = self.f_list.currentItem() if self.fl else None
        return it.text() if it is not None else None

    def _show_faction(self) -> None:
        name = self._faction()
        if not name:
            return
        look = self.fl.look(name)
        for which, rgb in (("primary", look.primary), ("secondary", look.secondary)):
            b = self.f_colours[which]
            if rgb:
                c = QColor(*rgb)
                b.setText(f"{rgb[0]}, {rgb[1]}, {rgb[2]}")
                b.setStyleSheet(f"background: {c.name()}; color: {'black' if c.lightness() > 128 else 'white'}")
            else:
                b.setText("(none)")
                b.setStyleSheet("")
        for k, e in self.f_fields.items():
            e.blockSignals(True)
            e.setText(look.values.get(k, ""))
            e.blockSignals(False)
        while self.f_pics.count():
            wd = self.f_pics.takeAt(0).widget()
            if wd is not None:
                wd.hide()
                wd.setParent(None)
                wd.deleteLater()
        col = 0
        for label, rel in look.picture_paths().items():
            self._faction_picture(col, label, pixmap(self.md.read_any(rel), 140), rel,
                                  lambda r=rel: self._goto_picture(r))
            col += 1
        for label, sd_file, sprite in factionlook.logo_sprites(self.md, look):
            pm, where = None, sd_file
            for f in sprites.SD_FILES:
                try:
                    sd = sprites.SpriteDefs.read(self.md, f)
                except StudioError:
                    continue
                sp = sd.find(sprite)
                if sp is not None:
                    rel = sprites.page_path(self.md, sp.page.file, look.culture or "southern_european")
                    if rel:
                        piece = sprites.crop(self.md, rel, sp)
                        pm = to_pixmap(piece.resize((piece.width * 2, piece.height * 2)), 140)
                    where = f
                    break
            self._faction_picture(col, f"{label}: {sprite}", pm, where,
                                  lambda f=where, s=sprite: self.select_sprite(f, s))
            col += 1

    def _faction_picture(self, col: int, label: str, pm: Optional[QPixmap], rel: str, go) -> None:
        lab = QLabel(label)
        lab.setWordWrap(True)
        pic = QLabel("(none found)" if pm is None else "")
        pic.setFixedSize(150, 150)
        pic.setAlignment(Qt.AlignCenter)
        if pm is not None:
            pic.setPixmap(pm)
        b = QPushButton("Change...")
        b.setToolTip(rel)
        b.clicked.connect(go)
        self.f_pics.addWidget(lab, 0, col)
        self.f_pics.addWidget(pic, 1, col)
        self.f_pics.addWidget(b, 2, col)

    def _goto_picture(self, rel: str) -> None:
        cat = next((i for i, c in enumerate(self.cats) if c.key == "symbols"), 0)
        self.p_cat.setCurrentIndex(cat)
        self.p_find.setText(rel.rsplit("/", 1)[-1].lower())
        for i in range(self.p_list.count()):
            if self.p_list.item(i).data(Qt.UserRole) == rel.lower():
                self.p_list.setCurrentRow(i)
        self.tabs.setCurrentIndex(0)

    def _pick_colour(self, which: str) -> None:
        name = self._faction()
        if not name:
            return
        look = self.fl.look(name)
        cur = getattr(look, which) or (255, 255, 255)
        c = QColorDialog.getColor(QColor(*cur), self, f"{name}'s {which} colour")
        if c.isValid():
            self._try(self.fl.set_colour, name, which, (c.red(), c.green(), c.blue()))
            self._show_faction()

    def _set_field(self, key: str) -> None:
        name = self._faction()
        if not name:
            return
        v = self.f_fields[key].text().strip()
        if v and v != self.fl.look(name).values.get(key, ""):
            self._try(self.fl.set, name, key, v)
            self._show_faction()

    # -- text ----------------------------------------------------------------
    def _text_tab(self) -> None:
        w = QWidget()
        lay = QVBoxLayout(w)
        row = QHBoxLayout()
        self.t_file = QComboBox()
        self.t_files = uitext.text_files(self.md)
        for name, where in self.t_files:
            self.t_file.addItem(f"{name}   [{where}]", name)
        i = self.t_file.findData("menu_english.txt")
        if i >= 0:
            self.t_file.setCurrentIndex(i)
        self.t_find = QLineEdit()
        self.t_find.setPlaceholderText("Find a key or text...")
        row.addWidget(QLabel("File"))
        row.addWidget(self.t_file, 2)
        row.addWidget(self.t_find, 2)
        lay.addLayout(row)
        self.t_table = QTableWidget(0, 2)
        self.t_table.setHorizontalHeaderLabels(["Key", "Text"])
        self.t_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.t_table.verticalHeader().hide()
        self.t_table.itemChanged.connect(self._text_edited)
        lay.addWidget(self.t_table, 1)
        row = QHBoxLayout()
        self.t_key = QLineEdit()
        self.t_key.setPlaceholderText("new key")
        add = QPushButton("Add")
        add.clicked.connect(self._text_add)
        dele = QPushButton("Delete the selected key")
        dele.clicked.connect(self._text_delete)
        self.t_status = QLabel("")
        save = QPushButton("Review and save this file...")
        save.clicked.connect(self._text_save)
        for x in (self.t_key, add, dele, self.t_status):
            row.addWidget(x)
        row.addStretch(1)
        row.addWidget(save)
        lay.addLayout(row)
        self.tabs.addTab(w, "Text")
        self.tf = None
        self._t_busy = False
        self.t_file.currentIndexChanged.connect(self._text_load)
        self.t_find.textChanged.connect(self._text_fill)
        self._text_load()

    def _text_load(self, *_a) -> None:
        if self.tf is not None and self.tf.unsaved():
            if QMessageBox.question(self, "Text", f"Drop the unsaved changes to {self.tf.name}?") != QMessageBox.Yes:
                return
        name = self.t_file.currentData()
        self.tf = self._try(uitext.TextFile, self.doc, name) if name else None
        self._text_fill()

    def _text_fill(self, *_a) -> None:
        self._t_busy = True
        self.t_table.setRowCount(0)
        if self.tf is not None:
            rows = self.tf.entries(self.t_find.text().strip())[:5000]
            self.t_table.setRowCount(len(rows))
            for r, (k, v) in enumerate(rows):
                ki = QTableWidgetItem(k)
                ki.setFlags(ki.flags() & ~Qt.ItemIsEditable)
                self.t_table.setItem(r, 0, ki)
                self.t_table.setItem(r, 1, QTableWidgetItem(v))
            self.t_table.resizeColumnToContents(0)
            self.t_status.setText(("Unsaved changes. " if self.tf.unsaved() else "") +
                                  ("(the game's file: saving puts a copy in the mod)" if self.tf._orig is None else ""))
        self._t_busy = False

    def _text_edited(self, item) -> None:
        if self._t_busy or item.column() != 1 or self.tf is None:
            return
        self._try(self.tf.set, self.t_table.item(item.row(), 0).text(), item.text())
        self.t_status.setText("Unsaved changes.")

    def _text_add(self) -> None:
        k = self.t_key.text().strip()
        if k and self.tf is not None and self._try(self.tf.set, k, "") is None:
            self.t_find.setText(k)
            self._text_fill()

    def _text_delete(self) -> None:
        r = self.t_table.currentRow()
        if r >= 0 and self.tf is not None:
            self._try(self.tf.delete, self.t_table.item(r, 0).text())
            self._text_fill()

    def _text_save(self) -> None:
        if self.tf is not None:
            tf = self.tf

            def then():
                tf.saved()
                self.t_files = uitext.text_files(self.md)
                self._text_fill()
            self.review(tf.plan(), f"Save {tf.name}", then=then)

    # -- on screen -----------------------------------------------------------
    def _screen_tab(self) -> None:
        w = QWidget()
        lay = QVBoxLayout(w)
        intro = QLabel(
            "Where each part of the interface sits on screen is fixed by the game's engine (M2EX too: its "
            "documentation has no layout file). A mod can change what is drawn there (Interface sprites), "
            "switch campaign interface elements off, and - in M2EX - choose the interface style.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        split = QSplitter(Qt.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.addWidget(QLabel(f"Campaign interface elements switched off by the campaign script "
                            f"({self.doc.campaign or 'no campaign'}):"))
        self.e_find = QLineEdit()
        self.e_find.setPlaceholderText("Find...")
        ll.addWidget(self.e_find)
        self.e_list = QListWidget()
        off = set(uiscreen.switched_off(self.doc))
        for e in uiscreen.campaign_elements():
            it = QListWidgetItem(e)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if e in off else Qt.Unchecked)
            self.e_list.addItem(it)
        self.e_find.textChanged.connect(
            lambda t: [self.e_list.item(i).setHidden(t.lower() not in self.e_list.item(i).text())
                       for i in range(self.e_list.count())])
        ll.addWidget(self.e_list, 1)
        b = QPushButton("Review and save to campaign_script.txt...")
        b.clicked.connect(self._save_elements)
        ll.addWidget(b)
        split.addWidget(left)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.addWidget(QLabel("<b>M2EX interface style</b>"))
        default, enabled, where, on = uiscreen.interface_style(self.md)
        self.i_style = QComboBox()
        self.i_style.addItems(["classic", "hd"])
        if default:
            self.i_style.setCurrentText(default)
        self.i_enabled = QCheckBox("Players may change it in Extended Settings")
        self.i_enabled.setChecked(bool(enabled) if enabled is not None else True)
        f = QFormLayout()
        f.addRow("Players start with", self.i_style)
        f.addRow(self.i_enabled)
        rl.addLayout(f)
        state = ((f"descr_toggles_ex.txt: {'the mod' if where == 'mod' else 'the game'}'s. " if where else
                  "No descr_toggles_ex.txt in the mod or the game (M2EX ships one). ")
                 + ("" if on else "descr_caps_ex.txt doesn't set enable_file_toggles true, so the game uses "
                                  "classic until it does."))
        lab = QLabel(state)
        lab.setWordWrap(True)
        rl.addWidget(lab)
        b2 = QPushButton("Review and save the interface style...")
        b2.clicked.connect(self._save_style)
        b2.setEnabled(bool(where))
        rl.addWidget(b2)
        rl.addStretch(1)
        split.addWidget(right)
        lay.addWidget(split, 1)
        self.tabs.addTab(w, "On screen")

    def _save_elements(self) -> None:
        chosen = [self.e_list.item(i).text() for i in range(self.e_list.count())
                  if self.e_list.item(i).checkState() == Qt.Checked]
        plan = self._try(uiscreen.plan_switch_off, self.doc, chosen)
        if plan:
            self.review(plan, "Interface elements")

    def _save_style(self) -> None:
        plan = self._try(uiscreen.plan_interface_style, self.doc, self.i_style.currentText(),
                         self.i_enabled.isChecked())
        if plan:
            self.review(plan, "Interface style")

    def closeEvent(self, ev) -> None:
        dirty = [n for n, x in (("the faction looks", getattr(self, "fl", None)), ("the text", self.tf))
                 if x is not None and x.unsaved()]
        if dirty and QMessageBox.question(self, "Close", f"Close without saving {' and '.join(dirty)}?") \
                != QMessageBox.Yes:
            ev.ignore()
            return
        super().closeEvent(ev)

    def reject(self) -> None:
        self.close()


class HudView(QLabel):
    """The composed HUD, scaled to fit; tells the dialog what's under the mouse."""

    def __init__(self, dialog):
        super().__init__("")
        self.dialog = dialog
        self.setMouseTracking(True)
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(640, 480)
        self._pm = None
        self._screen = (1024, 768)

    def set_image(self, pm: QPixmap, screen) -> None:
        self._pm, self._screen = pm, screen
        self._fit()

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self._fit()

    def _fit(self) -> None:
        if self._pm is not None:
            self.setPixmap(self._pm.scaled(self.width(), self.height(), Qt.KeepAspectRatio,
                                           Qt.SmoothTransformation))

    def _layout_point(self, pos):
        pm = self.pixmap()
        if pm is None or pm.isNull():
            return None
        ox = (self.width() - pm.width()) / 2
        oy = (self.height() - pm.height()) / 2
        fx, fy = (pos.x() - ox) / pm.width(), (pos.y() - oy) / pm.height()
        if not (0 <= fx < 1 and 0 <= fy < 1):
            return None
        return fx * 1024, fy * 768

    def mouseMoveEvent(self, ev) -> None:
        pt = self._layout_point(ev.position())
        if pt:
            self.dialog.hud_hover(*pt)

    def mousePressEvent(self, ev) -> None:
        pt = self._layout_point(ev.position())
        if pt:
            self.dialog.hud_click(*pt)
