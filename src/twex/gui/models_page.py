"""Unit models in the window: a 3D view to turn and zoom, unit cards from it, and new models from parts.

A tab of the Campaign editors page; it reaches the same functions as `twex models` and twex_models_*.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
"""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLineEdit, QTableWidgetItem, QVBoxLayout, QWidget)

from .. import actions

PART_COLS = ("Part", "Shown", "Take it from another model", "Leave out")
HANDS = (("Main weapon in hand", "primary"), ("Second weapon in hand", "secondary"), ("No weapons", "none"))


class ModelView(QWidget):
    """Shows picture(width, height, camera, sharp) as an RGBA array. Drag turns it, the wheel zooms, a drag with the
    right button moves it, a double click puts it back."""
    failed = Signal(str)
    empty = "Choose a unit or model and press Show it"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(380, 480)
        self.setToolTip("Drag to turn, wheel to zoom, right button to move, double click to start again")
        self.setFocusPolicy(Qt.ClickFocus)
        self.make, self.image, self._at = None, None, None
        self.rest = QTimer(self)
        self.rest.setSingleShot(True)
        self.rest.setInterval(180)
        self.rest.timeout.connect(lambda: self.redraw(True))
        self.home()

    def home(self) -> None:
        self.yaw, self.pitch, self.zoom, self.x, self.y = -25.0, 8.0, 1.0, 0.0, 0.0

    def show_model(self, make, again: bool = False) -> None:
        self.make = make
        if not again:
            self.home()
        self.redraw(True)

    def show_picture(self, rgba) -> None:
        self.make = None
        self._set(rgba)

    def _set(self, a) -> None:
        import numpy as np
        a = np.ascontiguousarray(a)
        self.image = QImage(a.data, a.shape[1], a.shape[0], a.shape[1] * 4, QImage.Format_RGBA8888).copy()
        self.update()

    def redraw(self, sharp: bool) -> None:
        if self.make is None:
            return
        try:
            self._set(self.make(max(self.width(), 16), max(self.height(), 16), self, sharp))
        except Exception as e:
            self.make = None
            self.failed.emit(str(e))

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(72, 82, 78))
        if self.image is None:
            p.setPen(QColor(220, 220, 210))
            p.drawText(self.rect(), Qt.AlignCenter, self.empty)
            return
        if self.make is not None and self.image.size() == self.size():
            p.drawImage(0, 0, self.image)
            return
        im = self.image.scaled(self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation) if (
            self.image.width() > self.width() or self.image.height() > self.height()) else self.image
        p.drawImage((self.width() - im.width()) // 2, (self.height() - im.height()) // 2, im)

    def resizeEvent(self, _e):
        self.rest.start()

    def mousePressEvent(self, e):
        self._at = e.position()

    def mouseReleaseEvent(self, _e):
        self._at = None

    def mouseMoveEvent(self, e):
        if self._at is None:
            return
        d, self._at = e.position() - self._at, e.position()
        if e.buttons() & Qt.RightButton:
            self.x += d.x() / max(self.width(), 1)
            self.y += d.y() / max(self.height(), 1)
        else:
            self.yaw = (self.yaw + d.x() * 0.6 + 180) % 360 - 180
            self.pitch = max(-89.0, min(89.0, self.pitch + d.y() * 0.4))
        self._soon()

    def wheelEvent(self, e):
        self.zoom = max(0.2, min(30.0, self.zoom * (1.2 if e.angleDelta().y() > 0 else 1 / 1.2)))
        self._soon()
        e.accept()

    def mouseDoubleClickEvent(self, _e):
        self.home()
        self.redraw(True)

    def _soon(self) -> None:
        self.redraw(False)
        self.rest.start()


class ModelPages:
    """Mixed into CampaignPages."""

    def _ced_models(self) -> QWidget:
        from .campaign_page import _names_box, _table
        from .window import _box, _note, _row, _scroll, PathField
        self.mdl_what, self.mdl_faction, self.mdl_pose = _names_box(), _names_box(), _names_box()
        self.mdl_what.lineEdit().setPlaceholderText("unit or battle model")
        self.mdl_faction.lineEdit().setPlaceholderText("its first owner")
        self.mdl_pose.lineEdit().setPlaceholderText("ready to fight")
        self.mdl_hands = QComboBox()
        for text, key in HANDS:
            self.mdl_hands.addItem(text, key)
        self.mdl_mount = QCheckBox("On its mount")
        self.mdl_mount.setChecked(True)
        self.mdl_ship = QLineEdit()
        self.mdl_ship.setPlaceholderText("the faction's own; or a name in descr_model_strat.txt, or a .cas")
        self.mdl_png = PathField("save", "a picture to write", "PNG (*.png)")
        self.mdl_view = ModelView()
        self.mdl_view.failed.connect(lambda t: self.show_result(t))
        self.mdl_parts = _table(PART_COLS, 260)
        self._mdl_lib = self._mdl_worn = None
        self.crd_all, self.crd_over = QCheckBox("Every unit of the faction"), QCheckBox("Also those that are there")
        self.crd_cards, self.crd_info = QCheckBox("Unit cards"), QCheckBox("Info pictures")
        self.crd_cards.setChecked(True)
        self.crd_info.setChecked(True)
        self.crd_back = PathField("file", "background of the info pictures", "Pictures (*.png *.tga *.jpg *.dds *.texture)")
        self.mix_name, self.mix_like, self.mix_all = QLineEdit(), _names_box(), QCheckBox("For every faction it has")
        self.mix_name.setPlaceholderText("new model's name: letters, digits, _")
        self.mix_like.lineEdit().setPlaceholderText("as the model shown")
        self.mix_all.setToolTip("Off: only for the faction above. Each different set of textures makes a file of 3 to 11 MB.")
        self.mix_ms3d = PathField("file", "a Milkshape file with the game's bones", "Milkshape 3D (*.ms3d)")
        self.mix_skin = PathField("file", "its picture, when it isn't beside it", "Pictures (*.texture *.dds *.tga *.png)")
        self.spr_all, self.spr_missing = QCheckBox("For every faction"), QCheckBox("All models that lack theirs")
        self.spr_all.setChecked(True)
        self.mdl_hands.currentIndexChanged.connect(lambda _i: self.mdl_redraw())
        self.mdl_mount.toggled.connect(lambda _on: self.mdl_redraw())
        self.mdl_pose.activated.connect(lambda _i: self.mdl_redraw())
        side = _scroll(
            _box("The model",
                 _note("Units and models from the mod and the game, in the faction's own textures. Drag the picture to turn "
                       "it, use the wheel to zoom."),
                 _row(self._button("Fill the lists", self.do_model_names), "Unit or model", self.mdl_what),
                 _row("Faction", self.mdl_faction, self._button("Show it", self.do_model_show)),
                 _row(self.mdl_hands, "Pose", self.mdl_pose),
                 _row(self.mdl_mount),
                 _row("A ship's look", self.mdl_ship, stretch=False),
                 _row(self.mdl_png, self._button("Save the picture", self.do_model_png), stretch=False)),
            _box("Unit cards from models",
                 _note("Drawn as the model is turned now, for each owner or for the faction above. Pictures that are there "
                       "stay, unless you tick the box."),
                 _row(self.crd_cards, self.crd_info),
                 _row(self.crd_all, self.crd_over),
                 _row("Background", self.crd_back, stretch=False),
                 _row(self._button("Preview the cards", self.do_model_cards))),
            _box("Sprites: the unit from far away",
                 _note("Medieval II only. A battle shows a flat picture of a man who is far off. TWEX draws these from the "
                       "unit or model above, for its faction or for all, and points the list of battle models at them. Not "
                       "seen in a battle yet."),
                 _row(self.spr_all, self.spr_missing),
                 _row(self._button("Preview the sprites", self.do_model_sprites))),
            _box("A new model from parts",
                 _note("Medieval II only. Give another model's name beside a part to take it from there, or tick Leave out. "
                       "The last row adds a part this model lacks. It gets its own sprites for far away. The result "
                       "is not proven in the game, so look at it in a battle."),
                 self.mdl_parts,
                 _row("Milkshape", self.mix_ms3d, self._button("Use its parts", self.do_mix_ms3d), stretch=False),
                 _row("Its picture", self.mix_skin, stretch=False),
                 _row("Name", self.mix_name, "Fights like", self.mix_like, stretch=False),
                 _row(self.mix_all),
                 _row(self._button("Preview the new model", self.do_model_mix))))
        w = QWidget()
        lay = QHBoxLayout(w)
        left = QVBoxLayout()
        left.addWidget(self.mdl_view)
        lay.addLayout(left, 5)
        lay.addWidget(side, 6)
        return w

    # -- the model shown ----------------------------------------------------------------------
    def do_model_names(self):
        def build():
            a = self._ced_args()

            def f():
                from ..campaign import models as mo
                lib = mo.library(**a)
                try:
                    us = [u.name for u in mo.units(lib.m).values()]
                except ValueError:
                    us = []
                ms = sorted(w.name for w in lib.worn().values() if w.lods)
                return {"units": us, "models": ms, "factions": mo.factions(lib.m)[0]}
            return f

        def fill(data):
            for box, names in ((self.mdl_what, data["units"] + data["models"]), (self.mdl_faction, data["factions"]),
                               (self.mix_like, data["models"])):
                now = box.currentText()
                box.clear()
                box.addItems(names)
                box.setCurrentText(now)
            self.show_result({"units": len(data["units"]), "battle_models": len(data["models"]), "factions": len(data["factions"])})
        return self.act(build, fill)

    def do_model_show(self):
        def build():
            a, what = self._ced_args(), self.mdl_what.currentText().strip()
            f = self.mdl_faction.currentText().strip()
            if not what:
                raise ValueError("Choose a unit or a battle model.")

            def work():
                from ..campaign import models as mo
                lib = mo.library(**a)
                w, u = mo.look_up(lib, what)
                fac = f or (u.owners[0] if u and u.owners else next(iter(w.figure), ""))
                parts = mo.unit_parts(lib, w, u, fac, u.mount if u else "", self.mdl_ship.text().strip())
                self._mdl_new = (lib, w, u, fac, parts)
                sk = lib.skeletons.get(w.stands[0][1]) if w.stands else None
                ml = lib.mesh(w.lods[0][0]) if w.lods else None
                return {"model": w.name, "unit": u.name if u else None, "faction": fac, "mount": u.mount if u else None,
                        "engine": u.engine if u else None,
                        "parts": mo.v3.groups(ml.meshes[0]) if hasattr(ml, "meshes") else {},
                        "poses": sorted(e.word for e in sk.slots) if sk else [], "triangles": sum(len(p.tris) for p in parts),
                        "notes": lib.notes}
            return work

        def fill(data):
            self._mdl_lib, self._mdl_worn, self._mdl_unit, self._mdl_fac, _p = self._mdl_new
            self.mdl_faction.setCurrentText(self._mdl_fac)
            pose = self.mdl_pose.currentText()
            self.mdl_pose.clear()
            self.mdl_pose.addItems([""] + data["poses"])
            self.mdl_pose.setCurrentText(pose if pose in data["poses"] else "")
            self._mdl_fill(data["parts"])
            self.mdl_redraw(False)
        return self.act(build, fill)

    def _mdl_fill(self, parts) -> None:
        from .campaign_page import _cell, _tick
        t = self.mdl_parts
        t.setRowCount(0)
        for g, vs in list(parts.items()) + [("", [])]:
            r = t.rowCount()
            t.insertRow(r)
            t.setItem(r, 0, _cell(g, not g, "" if g else "a part this model lacks, such as shield0"))
            if g:
                box = QComboBox()
                box.addItem("as in the game", None)
                box.addItem("hidden", "none")
                for k, v in enumerate(vs):
                    box.addItem(v, str(k + 1))
                box.currentIndexChanged.connect(lambda _i: self.mdl_redraw())
                t.setCellWidget(r, 1, box)
            else:
                t.setItem(r, 1, _cell("", False))
            t.setItem(r, 2, QTableWidgetItem(""))
            t.setItem(r, 3, _tick(usable=bool(g)))
        t.resizeColumnsToContents()
        t.setColumnWidth(2, max(t.columnWidth(2), 210))

    def _mdl_how(self) -> dict:
        picks = {}
        for r in range(self.mdl_parts.rowCount()):
            box = self.mdl_parts.cellWidget(r, 1)
            if box is not None and box.currentData() is not None:
                picks[self.mdl_parts.item(r, 0).text()] = box.currentData()
        return {"picks": picks, "weapons": self.mdl_hands.currentData(), "slot": self.mdl_pose.currentText().strip()}

    def mdl_redraw(self, again: bool = True) -> None:
        """The model shown, with the choices as they are now."""
        if self._mdl_lib is None:
            return
        from ..campaign import models as mo
        u = self._mdl_unit
        try:
            parts = mo.unit_parts(self._mdl_lib, self._mdl_worn, u, self._mdl_fac,
                                  u.mount if u and self.mdl_mount.isChecked() else "", self.mdl_ship.text().strip(), **self._mdl_how())
        except (ValueError, OSError) as e:
            self.show_result(str(e))
            return
        self.mdl_view.show_model(self._mdl_maker(mo, parts), again)

    @staticmethod
    def _mdl_maker(mo, parts):
        def make(w, h, v, sharp):
            return mo.v3.draw(parts, w, h, mo.v3.Camera(v.yaw, v.pitch, v.zoom, v.x, v.y), 2 if sharp else 1)
        return make

    def do_model_png(self):
        def build():
            if self._mdl_lib is None or not self.mdl_png.text():
                raise ValueError("Show a model and give the picture to write.")
            v, how, u = self.mdl_view, self._mdl_how(), self._mdl_unit
            a = dict(what=u.name if u else self._mdl_worn.name, faction=self._mdl_fac, out=self.mdl_png.text(), picks=how["picks"],
                     weapons=how["weapons"], pose=how["slot"], mount=None if self.mdl_mount.isChecked() else "none", yaw=v.yaw,
                     pitch=v.pitch, zoom=v.zoom, width=v.width() * 2, height=v.height() * 2, ship=self.mdl_ship.text().strip(), **self._ced_args())
            return lambda: actions.models_show(**a)
        return self.act(build)

    # -- cards and new models -------------------------------------------------------------------
    def do_model_cards(self):
        def build():
            kinds = [k for k, b in (("card", self.crd_cards), ("info", self.crd_info)) if b.isChecked()]
            f, what = self.mdl_faction.currentText().strip() or None, self.mdl_what.currentText().strip()
            if not kinds:
                raise ValueError("Tick unit cards, info pictures or both.")
            if self.crd_all.isChecked() and not f or not self.crd_all.isChecked() and not what:
                raise ValueError("Choose the unit, or a faction for all of its units.")
            v = self.mdl_view
            pitch = v.pitch if v.pitch != 8.0 else 4.0
            return self._both(actions.models_cards, units_=None if self.crd_all.isChecked() else [what], faction=f, kinds=kinds,
                              overwrite=self.crd_over.isChecked(), background=self.crd_back.text() or None, yaw=v.yaw,
                              pitch=pitch, weapons=self.mdl_hands.currentData(), ship=self.mdl_ship.text().strip(), **self._ced_args())
        return self.act(build)

    def do_model_sprites(self):
        """Draws the sprites and shows the first one's movements in the picture."""
        def build():
            what, f = self.mdl_what.currentText().strip(), self.mdl_faction.currentText().strip()
            lost = self.spr_missing.isChecked()
            if not lost and not what:
                raise ValueError("Choose a unit or a battle model, or tick the ones that lack theirs.")
            if not self.spr_all.isChecked() and not f:
                raise ValueError("Choose the faction, or tick For every faction.")
            return self._both(actions.models_sprites, what=[] if lost else [what], missing=lost,
                              factions=None if self.spr_all.isChecked() else [f], **self._ced_args())
        return self.act(build)

    def _mix_row(self, part: str, source: str) -> None:
        from .campaign_page import _cell, _tick
        t = self.mdl_parts
        r = max(t.rowCount() - 1, 0)
        t.insertRow(r)
        for c, it in enumerate((_cell(part, True), _cell("", False), QTableWidgetItem(source), _tick(usable=False))):
            t.setItem(r, c, it)

    def do_mix_ms3d(self):
        """Puts the .ms3d in the table: beside the parts of the same name, and in new rows for the others."""
        def build():
            f = self.mix_ms3d.text()
            if self._mdl_lib is None or not f:
                raise ValueError("Show the model to start from, then choose the .ms3d file.")

            def work():
                from ..campaign import mixparts
                return {"file": f, "parts": mixparts.parts_of(self._mdl_lib, f, self._mdl_worn.name),
                        "next": "Take the file out beside a part you don't want from it."}
            return work

        def fill(data):
            t, left = self.mdl_parts, {g.lower(): g for g in data["parts"]}
            for r in range(t.rowCount()):
                if left.pop(t.item(r, 0).text().strip().lower(), None):
                    t.item(r, 2).setText(data["file"])
            for g in left.values():
                self._mix_row(g, data["file"])
        return self.act(build, fill)

    def mix_parts(self):
        """({model: [parts]}, [parts to leave out]) from the table"""
        take, drop, t = {}, [], self.mdl_parts
        for r in range(t.rowCount()):
            g, other = t.item(r, 0).text().strip(), t.item(r, 2).text().strip()
            if g and other:
                take.setdefault(other, []).append(g)
            elif g and t.item(r, 3).checkState() == Qt.Checked:
                drop.append(g)
        return take, drop

    def do_model_mix(self):
        def build():
            if self._mdl_lib is None:
                raise ValueError("Show the model to start from first.")
            take, drop = self.mix_parts()
            a = dict(name=self.mix_name.text().strip(), base=self._mdl_worn.name, take=take, drop=drop,
                     factions_=None if self.mix_all.isChecked() else [self._mdl_fac],
                     weapons_from=self.mix_like.currentText().strip(), skin=self.mix_skin.text(), **self._ced_args())

            def preview():
                from ..campaign import mixparts, models as mo
                lib = mo.library(**self._ced_args_of(a))
                _f, new, _facts, _w, _own = mo.mixed(lib, a["name"], a["base"], take, a["factions_"], a["weapons_from"], drop,
                                                          skin=a["skin"])
                self._mdl_mixed = (mo, lib.parts(mixparts.worn(new), new.textures[0].faction))
                return actions.models_mix(do_save=False, **a)
            return preview, lambda: actions.models_mix(do_save=True, **a)

        def fill(_data):
            mo, parts = self._mdl_mixed
            self.mdl_view.show_model(self._mdl_maker(mo, parts), True)
        return self.act(build, fill)

    @staticmethod
    def _ced_args_of(a) -> dict:
        return {k: a[k] for k in ("mod", "base_data", "game") if k in a}
