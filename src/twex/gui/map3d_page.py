"""The campaign map in 3D in the window, and models of their own for single places and bridges.

A tab of the Campaign editors page; it reaches the same functions as `twex places` and their MCP tools.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from .. import actions
from .models_page import ModelView

COLOURS = (("The land", "land"), ("Regions", "regions"), ("Owners at the start", "owners"))
PLACES = (("Settlements", "settlement"), ("Ports", "port"), ("Forts", "fort"), ("Watchtowers", "watchtower"), ("Resources", "resource"))
EXTRAS = (("Mountains", "mountains"), ("Trees", "trees"), ("Roads", "roads"), ("Characters", "characters"))
CAS = "Campaign map models (*.cas)"


class MapView(ModelView):
    """The map from above. Drag moves it, a drag with the right button turns and tilts it, the wheel goes nearer, a click
    picks a place."""
    clicked = Signal(float, float)
    empty = "Press Show the map"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setToolTip("Drag to move, right button to turn and tilt, wheel to go nearer, click a place to choose it")
        self.world = None
        self._from = None

    def home(self) -> None:
        self.yaw, self.pitch, self.zoom, self.x, self.y = 0.0, 48.0, 1.0, 0.0, 0.0      # the tab keeps where it looks

    def look(self, world, view) -> None:
        self.world, self.view = world, view
        self.make = lambda w, h, _v, sharp: self._m3().draw(self.world, self.view, w, h, 1 if sharp else 0)
        self.redraw(True)

    @staticmethod
    def _m3():
        from ..campaign import map3d
        return map3d

    def mousePressEvent(self, e):
        super().mousePressEvent(e)
        self._from = e.position()

    def mouseReleaseEvent(self, e):
        still = self._from is not None and (e.position() - self._from).manhattanLength() < 5
        super().mouseReleaseEvent(e)
        self._from = None
        if still and self.world is not None and e.button() == Qt.LeftButton:
            self.clicked.emit(e.position().x(), e.position().y())

    def mouseMoveEvent(self, e):
        if self._at is None or self.world is None:
            return
        d = e.position() - self._at
        if self._from is not None and (e.position() - self._from).manhattanLength() < 5:
            return
        self._at, v = e.position(), self.view
        if e.buttons() & Qt.RightButton:
            v.yaw = (v.yaw + d.x() * 0.4 + 180) % 360 - 180
            v.pitch = max(20.0, min(89.0, v.pitch + d.y() * 0.3))
        else:
            self.move_by(d)
        self._soon()

    def move_by(self, d: QPointF) -> None:
        v, one = self.view, self.view.span / max(self.width(), 1)
        east, north = self._m3().under(v, -d.x() * one, d.y() * one)
        v.x = max(0.0, min(self.world.w - 1.0, v.x + east))
        v.y = max(0.0, min(self.world.h - 1.0, v.y + north))

    def wheelEvent(self, e):
        if self.world is not None:
            f = 1 / 1.25 if e.angleDelta().y() > 0 else 1.25
            self.view.span = max(4.0, min(1.2 * max(self.world.w, self.world.h), self.view.span * f))
            self._soon()
        e.accept()

    def mouseDoubleClickEvent(self, _e):
        if self.world is not None:
            self.view.yaw, self.view.pitch = 0.0, 48.0
            self.redraw(True)

    def pick(self, x: float, y: float):
        return self._m3().at_picture(self.world, self.view, self.width(), self.height(), x, y)

    def tile(self, x: float, y: float):
        one = self.view.span / max(self.width(), 1)
        e, n = self._m3().under(self.view, (x - self.width() / 2) * one, (self.height() / 2 - y) * one)
        return int(self.view.x + 0.5 + e), int(self.view.y + 0.5 + n)


class Map3dPages:
    """Mixed into CampaignPages."""

    def _ced_map3d(self) -> QWidget:
        from .window import _box, _note, _row, _scroll, PathField

        def number(low, high, value, step=0.1, end=""):
            b = QDoubleSpinBox()
            b.setRange(low, high)
            b.setValue(value)
            b.setSingleStep(step)
            b.setSuffix(end)
            return b
        self.m3_view = MapView()
        self.m3_view.failed.connect(lambda t: self.show_result(t))
        self.m3_view.clicked.connect(self.m3_clicked)
        self.m3_at = QLineEdit()
        self.m3_at.setPlaceholderText("settlement or region, port:NAME, or x,y")
        self.m3_at.returnPressed.connect(self.do_map3d_show)
        self.m3_colours = QComboBox()
        for t, k in COLOURS:
            self.m3_colours.addItem(t, k)
        self.m3_relief = number(0, 20, 1, 0.5, "x")
        self.m3_borders, self.m3_rivers = QCheckBox("Borders"), QCheckBox("Rivers")
        self.m3_kinds = {}
        for t, k in PLACES:
            self.m3_kinds[k] = QCheckBox(t)
        self.m3_extras = {k: QCheckBox(t) for t, k in EXTRAS}
        self.m3_season = QComboBox()
        self.m3_season.addItem("Summer", "summer")
        self.m3_season.addItem("Winter", "winter")
        self.m3_season.currentIndexChanged.connect(lambda _i: self.m3_changed())
        for b in (self.m3_borders, self.m3_rivers, *self.m3_kinds.values(), *self.m3_extras.values()):
            b.setChecked(True)
            b.toggled.connect(lambda _on: self.m3_changed())
        self.m3_colours.currentIndexChanged.connect(lambda _i: self.m3_changed())
        self.m3_relief.valueChanged.connect(lambda _v: self.m3_changed())
        self.m3_png = PathField("save", "a picture to write", "PNG (*.png)")
        self.pl_place, self.pl_name = QLineEdit(), QLineEdit()
        self.pl_place.setPlaceholderText("click it on the map, or a name, port:NAME, x,y")
        self.pl_name.setPlaceholderText("the copy's name (made from the place)")
        self.pl_model = PathField("file", "a .cas file, or data/models_strat/...", CAS)
        self.pl_second = PathField("file", "the game's own", CAS)
        self.pl_picture = PathField("file", "its own pictures", "Pictures (*.png *.tga *.jpg *.dds *.texture)")
        self.pl_how = QComboBox()
        self.pl_how.addItem("Instead of the game's model", False)
        self.pl_how.addItem("Over the game's model", True)
        self.pl_size, self.pl_turn, self.pl_lift = number(0.05, 20, 1), number(-360, 360, 0, 15, "°"), number(-5, 5, 0, 0.05)
        self.br_kind = QComboBox()
        for t, k in (("Dirt road", "dirt"), ("Paved road", "stone"), ("Highway", "highway")):
            self.br_kind.addItem(t, k)
        side = _scroll(
            _box("The map",
                 _note("The ground, rivers and borders from the map's files, with the models of what stands there. The game "
                       "works out itself where each tree, rock and road goes, so those are like the game's, not the same. "
                       "From far away places are pins."),
                 _row("Look at", self.m3_at, self._button("Show the map", self.do_map3d_show), stretch=False),
                 _row(self.m3_colours, self.m3_season, "Heights", self.m3_relief),
                 _row(self.m3_borders, self.m3_rivers, self.m3_extras["roads"]),
                 _row(*[self.m3_extras[k] for k in ("mountains", "trees", "characters")]),
                 _row(*list(self.m3_kinds.values())[:3]),
                 _row(*list(self.m3_kinds.values())[3:]),
                 _row(self.m3_png, self._button("Save the picture", self.do_map3d_picture), stretch=False)),
            _box("A model for one place",
                 _note("Click a place on the map. Its own model comes from a script that TWEX writes into the mod and the game "
                       "runs when the map opens, so it needs M2EX or REX. For empty ground, write scenery:x,y. Not proven in "
                       "the game yet: look at the place there."),
                 _row("Place", self.pl_place, stretch=False),
                 _row("Model", self.pl_model, stretch=False),
                 _row("Walls or dock", self.pl_second, stretch=False),
                 _row(self.pl_how),
                 _row("Size", self.pl_size, "Turn", self.pl_turn, "Up", self.pl_lift),
                 _row("Picture", self.pl_picture, stretch=False),
                 _row("Name", self.pl_name, stretch=False),
                 _row(self._button("Preview it", self.do_place_set), self._button("The game's model back", self.do_place_clear),
                      self._button("List them", self.do_places_show))),
            _box("Bridges",
                 _note("The game has one bridge model for each kind of road, for the whole map. This uses the model, size, turn, "
                       "height and picture given above."),
                 _row("For", self.br_kind, self._button("Preview the bridge", self.do_place_bridge))))
        w = QWidget()
        lay = QHBoxLayout(w)
        left = QVBoxLayout()
        left.addWidget(self.m3_view)
        lay.addLayout(left, 6)
        lay.addWidget(side, 5)
        return w

    # -- the map --------------------------------------------------------------------------------
    def _m3_how(self) -> dict:
        return {"colours": self.m3_colours.currentData(), "relief": self.m3_relief.value(), "borders": self.m3_borders.isChecked(),
                "rivers": self.m3_rivers.isChecked(), "kinds": tuple(k for k, b in self.m3_kinds.items() if b.isChecked()),
                "season": self.m3_season.currentData(), "extras": tuple(k for k, b in self.m3_extras.items() if b.isChecked())}

    def m3_changed(self) -> None:
        v = self.m3_view
        if v.world is not None:
            for k, x in self._m3_how().items():
                setattr(v.view, k, x)
            v.redraw(True)

    def do_map3d_show(self):
        def build():
            a, at, how = self.args(), self.m3_at.text().strip(), self._m3_how()
            old = self.m3_view.view if self.m3_view.world is not None else None

            def work():
                from ..campaign import map3d, places
                m, g, _lib, world = places._world(a["mod"], a.get("base_data"), a.get("game"), a.get("campaign"))
                rs = places.rows(m, g)
                places.dress(world, rs)
                v = places.view_at(world, at, old.span if old else 40, **how)
                if old:
                    v.yaw, v.pitch = old.yaw, old.pitch
                    if not at:
                        v.x, v.y = min(old.x, world.w - 1), min(old.y, world.h - 1)
                self._m3_new = (world, v, rs)
                ps = world.places()
                return {"campaign": world.doc.campaign, "map": f"{world.w} x {world.h} tiles",
                        **{t.lower(): sum(p.kind == k for p in ps) for t, k in PLACES}, "own_models": len(rs),
                        "findings": places.findings(world.lib, world, rs), "notes": world.notes[:20]}
            return work

        def fill(_data):
            world, v, self._m3_rows = self._m3_new
            self.m3_view.look(world, v)
        return self.act(build, fill)

    def m3_clicked(self, x: float, y: float) -> None:
        p = self.m3_view.pick(x, y)
        if p is None:
            self.pl_place.setText("scenery:%d,%d" % self.m3_view.tile(x, y))
            self.show_result({"tile": "%d, %d" % self.m3_view.tile(x, y), "place": "empty ground"})
            return
        self.pl_place.setText(f"{p.kind}:{p.x},{p.y}")
        own = self.m3_view.world.own.get((p.kind, p.x, p.y))
        self.show_result({"place": p.town or p.name or p.kind, "kind": p.kind, "region": p.name, "owner": p.owner,
                          "tile": f"{p.x}, {p.y}", "game's models": list(p.models), "its own": list(own or [])})

    def do_map3d_picture(self):
        def build():
            v = self.m3_view
            if v.world is None or not self.m3_png.text():
                raise ValueError("Show the map and give the picture to write.")
            w = v.view
            a = dict(out=self.m3_png.text(), at=f"{int(w.x)},{int(w.y)}", span=w.span, yaw=w.yaw, pitch=w.pitch,
                     width=min(v.width() * 2, 4096), height=min(v.height() * 2, 4096), **{**self._m3_how(), "kinds": list(w.kinds), "extras": list(w.extras)})
            args = self.args()
            return lambda: actions.map3d_picture(args.pop("mod"), **a, **args)
        return self.act(build)

    # -- models of their own ----------------------------------------------------------------------
    def _pl_shape(self) -> dict:
        return {"size": self.pl_size.value(), "turn": self.pl_turn.value(), "lift": self.pl_lift.value(),
                "picture": self.pl_picture.text() or None}

    def do_place_set(self):
        def build():
            place, model = self.pl_place.text().strip(), self.pl_model.text().strip()
            if not place or not model:
                raise ValueError("Choose the place on the map and give the model for it.")
            return self._both(actions.places_set, place=place, model=model, second=self.pl_second.text().strip() or None,
                              also=bool(self.pl_how.currentData()), name=self.pl_name.text().strip(), **self._pl_shape(), **self.args())

        def fill(data):
            self._m3_try(data)
        return self.act(build, fill)

    def _m3_try(self, data) -> None:
        """The planned model on the map, before it is saved."""
        world = self.m3_view.world
        if world is None or not isinstance(data, dict) or "place" not in data:
            return
        from ..campaign import models as mo, places
        x, y = data["place"]["tile"]
        kind, shape = data["place"]["kind"], self._pl_shape()
        try:
            src = places.source(world.lib, self.pl_model.text())
            part = mo.cas_model(world.lib, src, places.changed(world.lib, src, shape["size"], shape["turn"], shape["lift"]))
            if shape["picture"]:
                part.pictures = [mo.v3.picture(shape["picture"])] * len(part.pictures)
            world._parts[data["model"]] = part
            if data["second"] and self.pl_second.text().strip():
                src = places.source(world.lib, self.pl_second.text())
                world._parts[data["second"]] = mo.cas_model(
                    world.lib, src, places.changed(world.lib, src, shape["size"], shape["turn"], shape["lift"]))
        except (ValueError, OSError) as e:
            self.show_result(str(e))
            return
        keep = [r for r in self._m3_rows if (r.kind, r.x, r.y, r.how) != (kind, x, y, data["how"])]
        places.dress(world, keep + [places.Row(kind, "", x, y, data["how"], data["model"], data["second"], f"{world.w}x{world.h}")])
        self.m3_view.view.x, self.m3_view.view.y = float(x), float(y)
        self.m3_view.redraw(True)

    def do_place_clear(self):
        def build():
            place = self.pl_place.text().strip()
            if not place:
                raise ValueError("Choose the place on the map.")
            return self._both(actions.places_clear, place=place, **self.args())
        return self.act(build)

    def do_places_show(self):
        def build():
            a = self.args()
            return lambda: actions.places_show(own=True, **a)
        return self.act(build)

    def do_place_bridge(self):
        def build():
            model = self.pl_model.text().strip()
            if not model:
                raise ValueError("Give the model for the bridge.")
            return self._both(actions.places_bridge, kind=self.br_kind.currentData(), model=model, **self._pl_shape(), **self._ced_args())
        return self.act(build)
