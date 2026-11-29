"""Mod > Create...: a new unit, building, ancillary or trait, or a variant
of an existing one for chosen factions, cultures or religions, built from
the models, looks and pictures the mod and the game already have."""
from __future__ import annotations

import io
from typing import List, Optional, Sequence, Tuple

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QComboBox, QCompleter, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
                               QStackedWidget, QTabWidget, QVBoxLayout, QWidget)

from ..edit import create
from ..edit.dataedit import DataSession
from ..edit.mapdoc import MapDoc, StudioError
from ..game.moddata import ModData

NONE = "(none)"
EVENTS = ["CharacterTurnEnd", "CharacterTurnStart", "PostBattle", "CharacterComesOfAge", "AgentCreated",
          "GovernorBuildingCompleted", "CharacterMarriesPrincess", "BecomesFactionLeader", "OccupySettlement",
          "GeneralCaptureSettlement", "SackSettlement", "ExterminatePopulation"]
CHARACTERS = ["family", "general", "spy", "assassin", "diplomat", "admiral", "merchant", "priest", "princess",
              "heretic", "witch", "inquisitor", "all"]


def searchable(items: Sequence[str], first: Optional[str] = None) -> QComboBox:
    box = QComboBox()
    box.setEditable(True)
    box.setInsertPolicy(QComboBox.NoInsert)
    if first:
        box.addItem(first)
    box.addItems(list(items))
    comp = QCompleter(list(items))
    comp.setCaseSensitivity(Qt.CaseInsensitive)
    comp.setFilterMode(Qt.MatchContains)
    box.setCompleter(comp)
    return box


def chosen(box: QComboBox, first: Optional[str] = None) -> Optional[str]:
    t = box.currentText().strip()
    return None if not t or t == first else t


def pixmap(data: Optional[bytes], size: int = 160) -> Optional[QPixmap]:
    if not data:
        return None
    pm = _pixmap(data, size)
    if pm is None:
        # a .texture is a DDS behind a short header of its own
        at = data.find(b"DDS ", 0, 512)
        if at > 0:
            pm = _pixmap(data[at:], size)
    return pm


def _pixmap(data: bytes, size: int) -> Optional[QPixmap]:
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as im:
            im = im.convert("RGBA")
            im.thumbnail((size, size))
            k = min(size // max(im.width, 1), size // max(im.height, 1), 3)
            if k >= 2:                                   # small pictures (cards are 48 x 64) shown bigger
                im = im.resize((im.width * k, im.height * k), Image.NEAREST)
            raw = im.tobytes("raw", "RGBA")
            q = QImage(raw, im.width, im.height, 4 * im.width, QImage.Format_RGBA8888).copy()
        return QPixmap.fromImage(q)
    except Exception:
        return None


class DetailsPane(QWidget):
    """What's selected: a picture and a few lines about it."""

    def __init__(self, md: ModData, parent=None, picture_size: int = 200):
        super().__init__(parent)
        from PySide6.QtWidgets import QTextBrowser
        self.md = md
        self.size = picture_size
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        head = QLabel("What's selected")
        head.setStyleSheet("font-weight: bold")
        lay.addWidget(head)
        self.picture = QLabel("")
        self.picture.setFixedHeight(picture_size + 10)
        self.picture.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.picture)
        self.text = QTextBrowser()
        lay.addWidget(self.text, 1)
        self.show_text("Click something to see what it is.")

    def show_text(self, text: str) -> None:
        self.picture.clear()
        self.text.setPlainText(text)

    def show(self, d) -> None:            # noqa: A003 - a Description, not QWidget.show
        if d is None:
            return
        self.text.setHtml(d.html())
        self.picture.clear()
        if d.picture:
            pm = pixmap(self.md.read_any(d.picture), self.size)
            if pm is not None:
                self.picture.setPixmap(pm)
            else:
                self.picture.setText("(picture not found or can't be shown)")

    def safe(self, fn, *args) -> None:
        try:
            self.show(fn(*args))
        except Exception as exc:          # a description that trips over odd data shouldn't stop the window
            self.show_text(f"Couldn't describe it: {exc}")


class TargetPicker(QWidget):
    """Who it's for: everyone, or ticked factions, cultures or religions."""

    def __init__(self, md: ModData, parent=None):
        super().__init__(parent)
        self.md = md
        info = md.faction_info()
        self.options = {
            "everyone": [],
            "factions": [f for f in info if f != "slave"] + (["slave"] if "slave" in info else []),
            "cultures": md.names_of("cultures") or sorted({c for c, _ in info.values() if c}),
            "religions": sorted({r for _, r in info.values() if r}),
        }
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.kind = QComboBox()
        self.kind.addItems(["Everyone", "Factions", "Cultures", "Religions"])
        self.kind.currentIndexChanged.connect(self._fill)
        lay.addWidget(self.kind)
        self.list = QListWidget()
        self.list.setMaximumHeight(170)
        lay.addWidget(self.list)
        self.hint = QLabel("")
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)
        self.list.itemChanged.connect(lambda *_: self._hint())
        self._fill()

    def _fill(self, *_a) -> None:
        kind = create.KINDS[self.kind.currentIndex()]
        self.list.blockSignals(True)
        self.list.clear()
        for n in self.options[kind]:
            it = QListWidgetItem(n)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked)
            self.list.addItem(it)
        self.list.blockSignals(False)
        self.list.setVisible(kind != "everyone")
        self._hint()

    def target(self) -> create.Target:
        kind = create.KINDS[self.kind.currentIndex()]
        names = [self.list.item(i).text() for i in range(self.list.count())
                 if self.list.item(i).checkState() == Qt.Checked]
        return create.Target(kind, names)

    def _hint(self) -> None:
        t = self.target()
        if t.kind == "everyone":
            self.hint.setText("Owned by all; cards go in the mercs folders.")
            return
        try:
            _o, facs, cults = create.resolve(self.md, t)
            self.hint.setText(f"Factions: {', '.join(facs) or '-'}.  Cultures: {', '.join(cults) or '-'}.")
        except StudioError as exc:
            self.hint.setText(str(exc))


class AssetPicker(QWidget):
    """A list of pictures (or other assets) to choose from, with a preview."""

    def __init__(self, md: ModData, items: List[Tuple[str, str]], none_label: str = NONE, preview: bool = True,
                 parent=None):
        super().__init__(parent)
        self.md = md
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        left = QVBoxLayout()
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(f"Find among {len(items):,}...")
        self.filter.textChanged.connect(self._fill)
        left.addWidget(self.filter)
        self.list = QListWidget()
        left.addWidget(self.list, 1)
        lay.addLayout(left, 1)
        self.preview = QLabel("")
        self.preview.setFixedSize(170, 170)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setVisible(preview)
        lay.addWidget(self.preview)
        self.items = items
        self.where = dict(items)
        self.none_label = none_label
        self.on_pick = None                     # called with (path, where) when one is picked
        self.list.currentItemChanged.connect(self._show)
        self._fill()

    def _fill(self, *_a) -> None:
        want = self.filter.text().strip().lower()
        self.list.clear()
        self.list.addItem(QListWidgetItem(self.none_label))
        shown = 0
        for rel, where in self.items:
            if want and want not in rel.lower():
                continue
            it = QListWidgetItem(f"{rel}   [{where}]")
            it.setData(Qt.UserRole, rel)
            self.list.addItem(it)
            shown += 1
            if shown >= 3000:
                self.list.addItem(QListWidgetItem("... more: type to narrow the list"))
                break
        self.list.setCurrentRow(0)

    def _show(self, item, _prev=None) -> None:
        rel = item.data(Qt.UserRole) if item is not None else None
        if rel and self.on_pick is not None:
            self.on_pick(rel, self.where.get(rel, ""))
        if not self.preview.isVisible() or not rel:
            self.preview.clear()
            return
        pm = pixmap(self.md.read_any(rel))
        if pm is None:
            self.preview.setText("(no preview)")
        else:
            self.preview.setPixmap(pm)

    def value(self) -> Optional[str]:
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it is not None else None

    def select(self, rel: str) -> None:
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.UserRole) == rel:
                self.list.setCurrentRow(i)
                return


class CreateDialog(QDialog):
    def __init__(self, window, doc: MapDoc):
        super().__init__(window)
        self.window_, self.doc = window, doc
        self.md = ModData(doc.mod.data)
        self.assets = create.Assets(self.md)
        self.setWindowTitle("Create a unit, building, ancillary or trait")
        self.resize(1300, 860)
        lay = QVBoxLayout(self)
        top = QFormLayout()
        self.what = QComboBox()
        self.what.addItems(["Unit", "Building", "Ancillary", "Trait"])
        top.addRow("Create a", self.what)
        self.name = QLineEdit()
        top.addRow("Its name", self.name)
        self.target = TargetPicker(self.md)
        top.addRow("For", self.target)
        lay.addLayout(top)
        self.pages = QStackedWidget()
        from PySide6.QtWidgets import QSplitter
        split = QSplitter(Qt.Horizontal)
        split.addWidget(self.pages)
        self.details = DetailsPane(self.md)
        split.addWidget(self.details)
        split.setSizes([760, 340])
        lay.addWidget(split, 1)
        self._sessions = {}
        for build in (self._unit_page, self._building_page, lambda: self._character_page("ancillaries"),
                      lambda: self._character_page("traits")):
            try:
                self.pages.addWidget(build())
            except StudioError as exc:
                lab = QLabel(str(exc))
                lab.setWordWrap(True)
                self.pages.addWidget(lab)
        self.what.currentIndexChanged.connect(self.pages.setCurrentIndex)
        self.target.list.currentItemChanged.connect(self._target_details)
        self.target.list.itemChanged.connect(self._target_details)
        bb = QDialogButtonBox()
        go = bb.addButton("Plan it and review...", QDialogButtonBox.AcceptRole)
        bb.addButton(QDialogButtonBox.Cancel)
        go.clicked.connect(self.go)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def session(self, kind: str) -> DataSession:
        if kind not in self._sessions:
            self._sessions[kind] = DataSession(self.doc, kind)
        return self._sessions[kind]

    # -- pages -------------------------------------------------------------
    def _unit_page(self) -> QWidget:
        s = self.session("units")
        tabs = QTabWidget()
        w = QWidget()
        outer = QVBoxLayout(w)
        f = QFormLayout()
        outer.addLayout(f)
        outer.addStretch(1)
        self.u_base = searchable(s.names(), "(start from scratch)")
        f.addRow("Copy of", self.u_base)
        self.u_model = searchable(self.assets.models(), "(the copied unit's own)")
        f.addRow("Battle model", self.u_model)
        D = self._describe
        self.u_base.currentTextChanged.connect(
            lambda t: D("unit", t) if s.blocks.get(t) else None)
        self.u_model.currentTextChanged.connect(lambda t: D("model", t) if t and not t.startswith("(") else None)
        self.u_title = QLineEdit()
        self.u_descr = QPlainTextEdit()
        self.u_descr.setMaximumHeight(90)
        self.u_short = QLineEdit()
        f.addRow("Name in game", self.u_title)
        f.addRow("Description", self.u_descr)
        f.addRow("Short description", self.u_short)
        tabs.addTab(w, "Unit")
        sets = [(f"{m} / {fac}", "modeldb") for m, fac in self.assets.texture_sets()]
        look = QWidget()
        ll = QVBoxLayout(look)
        ll.addWidget(QLabel("Give the target's factions a look from any model's texture set: it's added to the "
                            "battle model above, so the men wear it. Pick none to keep the model's own looks."))
        self.u_look = AssetPicker(self.md, sets, "(no new look)", preview=False)
        self.u_look.on_pick = lambda rel, _w: self._describe("look", *rel.split(" / ", 1))
        ll.addWidget(self.u_look, 1)
        tabs.addTab(look, "Look")
        self.u_card = AssetPicker(self.md, self.assets.unit_cards(), "(no card)")
        self.u_card.on_pick = lambda rel, w: self._describe("picture", rel, w)
        tabs.addTab(self.u_card, "Card")
        self.u_info = AssetPicker(self.md, self.assets.info_pictures(), "(no info picture)")
        self.u_info.on_pick = lambda rel, w: self._describe("picture", rel, w)
        tabs.addTab(self.u_info, "Info picture")
        rec = QWidget()
        rl = QVBoxLayout(rec)
        rl.addWidget(QLabel("Tick the building levels that recruit it (for the target only)."))
        self.u_recruit_filter = QLineEdit()
        self.u_recruit_filter.setPlaceholderText("Find...")
        rl.addWidget(self.u_recruit_filter)
        self.u_recruit = QListWidget()
        try:
            bs = self.session("buildings")
            for n in bs.names():
                for lv in bs.level_names(n):
                    it = QListWidgetItem(f"{bs.short(n)} / {lv}")
                    it.setData(Qt.UserRole, (bs.short(n), lv))
                    it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                    it.setCheckState(Qt.Unchecked)
                    self.u_recruit.addItem(it)
        except StudioError as exc:
            rl.addWidget(QLabel(str(exc)))
        self.u_recruit_filter.textChanged.connect(
            lambda t: [self.u_recruit.item(i).setHidden(t.lower() not in self.u_recruit.item(i).text().lower())
                       for i in range(self.u_recruit.count())])
        self.u_recruit.currentItemChanged.connect(
            lambda it, _p=None: self._describe("level", *it.data(Qt.UserRole)) if it is not None else None)
        rl.addWidget(self.u_recruit, 1)
        row = QHBoxLayout()
        self.u_pool = [QLineEdit(v) for v in ("1", "0.5", "4", "0")]
        for label, e in zip(("Start", "Per turn", "Most", "Experience"), self.u_pool):
            row.addWidget(QLabel(label))
            row.addWidget(e)
        rl.addLayout(row)
        tabs.addTab(rec, "Recruitment")
        return tabs

    def _building_page(self) -> QWidget:
        s = self.session("buildings")
        w = QWidget()
        lay = QVBoxLayout(w)
        f = QFormLayout()
        self.b_base = searchable([s.short(n) for n in s.names()], "(start from scratch)")
        f.addRow("Copy of", self.b_base)
        self.b_suffix = QLineEdit()
        self.b_suffix.setPlaceholderText("added to each copied level's name (default: the new name)")
        f.addRow("Level suffix", self.b_suffix)
        lay.addLayout(f)
        lay.addWidget(QLabel("Its picture for every level (and the matching construction picture), or none to "
                             "use the copied building's own pictures:"))
        self.b_picture = AssetPicker(self.md, self.assets.building_pictures(), "(the copied building's own)")
        self.b_picture.on_pick = lambda rel, w: self._describe("picture", rel, w)
        self.b_base.currentTextChanged.connect(
            lambda t: self._describe("building", t) if s.blocks.get(f"building {t}") else None)
        lay.addWidget(self.b_picture, 1)
        return w

    def _character_page(self, kind: str) -> QWidget:
        s = self.session(kind)
        word = "Ancillary" if kind == "ancillaries" else "Trait"
        w = QWidget()
        lay = QVBoxLayout(w)
        f = QFormLayout()
        base = searchable([s.short(n) for n in s.names() if n.startswith(word + " ")], "(start from scratch)")
        f.addRow("Copy of", base)
        base.currentTextChanged.connect(
            lambda t, k=kind, wd=word: self._describe("character", k, f"{wd} {t}")
            if self.session(k).blocks.get(f"{wd} {t}") else None)
        extra = QComboBox()
        extra.setEditable(True)
        if word == "Ancillary":
            extra.addItems(sorted({v for n in s.names() if n.startswith("Ancillary ")
                                   for v in s.values(n, "Type")}) or ["Court"])
            f.addRow("Type", extra)
        else:
            extra.addItems(CHARACTERS)
            f.addRow("Characters", extra)
        effects = QPlainTextEdit()
        effects.setPlaceholderText("One effect per line, e.g.\nCommand 1\nChivalry -1\n(empty: keep the copied ones)")
        effects.setMaximumHeight(80)
        f.addRow("Effects", effects)
        event = QComboBox()
        event.setEditable(True)
        event.addItems(EVENTS)
        f.addRow("Given on", event)
        cond = QLineEdit()
        cond.setPlaceholderText("more conditions, e.g. IsGeneral (the faction test is added for you)")
        f.addRow("Condition", cond)
        chance = QLineEdit("10")
        f.addRow("Chance (%)", chance)
        title, desc, efftext = QLineEdit(), QPlainTextEdit(), QLineEdit()
        desc.setMaximumHeight(70)
        f.addRow("Name in game", title)
        f.addRow("Description", desc)
        f.addRow("Effects line", efftext)
        lay.addLayout(f)
        picture = None
        if word == "Ancillary":
            lay.addWidget(QLabel("Its picture:"))
            picture = AssetPicker(self.md, self.assets.ancillary_pictures(), "(the copied one's own)")
            picture.on_pick = lambda rel, w: self._describe("picture", rel, w)
            lay.addWidget(picture, 1)
        else:
            lay.addStretch(1)
        setattr(self, f"c_{kind}", dict(base=base, extra=extra, effects=effects, event=event, cond=cond,
                                         chance=chance, title=title, desc=desc, efftext=efftext, picture=picture))
        return w

    # -- what's selected ---------------------------------------------------
    def _describe(self, what: str, *args) -> None:
        from ..edit import describe as D
        md = self.md
        if what == "unit":
            self.details.safe(D.unit, md, self.session("units"), *args)
        elif what == "model":
            self.details.safe(D.model, md, *args)
        elif what == "look":
            self.details.safe(D.look, md, *args)
        elif what == "picture":
            self.details.safe(D.picture, md, *args)
        elif what == "level":
            self.details.safe(D.level, md, self.session("buildings"), *args)
        elif what == "building":
            self.details.safe(D.building, md, self.session("buildings"), *args)
        elif what == "character":
            kind, name = args
            self.details.safe(D.character, md, self.session(kind), name)

    def _target_details(self, *_a) -> None:
        it = self.target.list.currentItem()
        if it is None:
            return
        kind = create.KINDS[self.target.kind.currentIndex()]
        info = self.md.faction_info()
        name = it.text()
        from ..edit.describe import Description
        if kind == "factions":
            c, r = info.get(name, ("", ""))
            d = Description(f"Faction {name}", [f"Culture: {c or '-'}", f"Religion: {r or '-'}"])
            units = self.session("units")
            own = [n for n in units.names()
                   if name.lower() in [x.strip().lower() for x in (units.value(n, "ownership") or "").split(",")]]
            d.lines.append(f"Owns {len(own)} unit(s) by name: {', '.join(own[:8])}{'...' if len(own) > 8 else ''}")
        elif kind == "cultures":
            facs = [f for f, (c, _r) in info.items() if c.lower() == name.lower()]
            d = Description(f"Culture {name}", [f"Factions: {', '.join(facs) or '-'}"])
        else:
            facs = [f for f, (_c, r) in info.items() if r.lower() == name.lower()]
            d = Description(f"Religion {name}", [f"Followed by: {', '.join(facs) or '-'}"])
        self.details.show(d)

    # -- planning ----------------------------------------------------------
    def go(self) -> None:
        name = self.name.text().strip()
        if not name:
            QMessageBox.warning(self, self.windowTitle(), "Give it a name.")
            return
        target = self.target.target()
        what = self.what.currentText()
        try:
            if what == "Unit":
                recruit = [self.u_recruit.item(i).data(Qt.UserRole) for i in range(self.u_recruit.count())
                           if self.u_recruit.item(i).checkState() == Qt.Checked]
                look = None
                lv = self.u_look.value()
                if lv:
                    m, fac = lv.split(" / ", 1)
                    look = (m, fac)
                spec = create.UnitSpec(name, target, base=chosen(self.u_base, "(start from scratch)"),
                                       model=chosen(self.u_model, "(the copied unit's own)"), look=look,
                                       card=self.u_card.value(), info=self.u_info.value(), recruit=recruit,
                                       pool=tuple(e.text().strip() or "0" for e in self.u_pool),
                                       title=self.u_title.text().strip(),
                                       description=self.u_descr.toPlainText().strip(),
                                       short=self.u_short.text().strip())
                r = create.plan_unit(self.doc, spec)
            elif what == "Building":
                spec = create.BuildingSpec(name, target, base=chosen(self.b_base, "(start from scratch)"),
                                           suffix=self.b_suffix.text().strip(), picture=self.b_picture.value())
                r = create.plan_building(self.doc, spec)
            else:
                kind = "ancillaries" if what == "Ancillary" else "traits"
                c = getattr(self, f"c_{kind}")
                effects = []
                for ln in c["effects"].toPlainText().splitlines():
                    w = ln.split()
                    if len(w) >= 2:
                        effects.append((w[0], w[1]))
                spec = create.CharacterSpec(
                    kind, name, target, base=chosen(c["base"], "(start from scratch)"),
                    picture=c["picture"].value() if c["picture"] is not None else None,
                    type=c["extra"].currentText().strip() if kind == "ancillaries" else "",
                    characters=c["extra"].currentText().strip() if kind == "traits" else "",
                    effects=effects, event=c["event"].currentText().strip() or "CharacterTurnEnd",
                    condition=c["cond"].text().strip(), chance=c["chance"].text().strip() or "10",
                    title=c["title"].text().strip(), description=c["desc"].toPlainText().strip(),
                    effects_text=c["efftext"].text().strip())
                r = create.plan_character(self.doc, spec)
        except StudioError as exc:
            QMessageBox.warning(self, self.windowTitle(), str(exc))
            return
        self.result = r
        self.accept()
        self.window_.review_plan(r.plan, r.notes, r.warnings, f"Create {r.name}")
