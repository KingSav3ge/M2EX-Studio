"""The "Campaign editors" page of the window: family trees, campaign rules, data forms, settlements in bulk.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX; no code, text, layout or art of RMCE is used.

It reaches the same functions as `twex family`, `twex rules` ... and the MCP tools (twex.campaign.api through
twex.actions). Results pane, preview and save are the main window's own; this mixin only adds the page. The
tables hold what the file says: change a cell, preview, save.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QInputDialog, QLineEdit, QPlainTextEdit, QSpinBox, QStyledItemDelegate, QTableWidget,
                               QTableWidgetItem, QTabWidget, QWidget)

from .. import actions
from ..campaign import family as fam, formschema, rules, settlements as sett
from .map3d_page import Map3dPages
from .models_page import ModelPages

RULE_COLS = ("Section", "Setting", "Value now", "New value", "Default", "Range", "What it does")
PICK = Qt.UserRole + 1
FORM_COLS = ("Line", "Value", "What it means", "Remove")
PLACE_COLS = ("Change", "Region", "Owner", "Level", "Kind", "People", "Buildings", "Garrison", "Who is there")
FAMILY_COLS = ("Name", "Sex", "Age", "Life", "Role", "Father", "Husband or wife", "Portrait", "Where", "Remove")


def _cell(text, edit: bool = True, tip: str = "") -> QTableWidgetItem:
    it = QTableWidgetItem("" if text is None else str(text))
    if not edit:
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    if tip:
        it.setToolTip(tip)
    return it


def _tick(on: bool = False, usable: bool = True) -> QTableWidgetItem:
    it = QTableWidgetItem("")
    it.setFlags((Qt.ItemIsUserCheckable | Qt.ItemIsEnabled) if usable else Qt.NoItemFlags)
    if usable:
        it.setCheckState(Qt.Checked if on else Qt.Unchecked)
    return it


def _table(cols, height: int = 320) -> QTableWidget:
    t = QTableWidget(0, len(cols))
    t.setHorizontalHeaderLabels(list(cols))
    t.horizontalHeader().setStretchLastSection(True)
    t.setMinimumHeight(height)
    return t


def _names_box() -> QComboBox:
    b = QComboBox()
    b.setEditable(True)
    b.setMinimumWidth(180)
    return b


class _Pick(QStyledItemDelegate):
    """A list to pick from in cells that name something in the mod. What the file says stays in the box, also when it
    isn't in the list."""

    def createEditor(self, parent, option, index):
        names = index.data(PICK)
        if not names:
            return super().createEditor(parent, option, index)
        box = QComboBox(parent)
        box.setEditable(True)
        box.addItems(names)
        return box

    def setEditorData(self, editor, index):
        if isinstance(editor, QComboBox):
            editor.setCurrentText(index.data(Qt.EditRole))
        else:
            super().setEditorData(editor, index)

    def setModelData(self, editor, model, index):
        if isinstance(editor, QComboBox):
            model.setData(index, editor.currentText(), Qt.EditRole)
        else:
            super().setModelData(editor, model, index)


class CampaignPages(ModelPages, Map3dPages):
    """Mixed into MainWindow."""

    def _ced_tab(self) -> QWidget:
        tabs = QTabWidget()
        tabs.addTab(self._ced_family(), "Family trees")
        tabs.addTab(self._ced_rules(), "Campaign rules")
        tabs.addTab(self._ced_forms(), "Data forms")
        tabs.addTab(self._ced_settlements(), "Settlements")
        tabs.addTab(self._ced_tools(), "Factions, regions, radar")
        tabs.addTab(self._ced_more(), "Campaigns, cards, real map")
        tabs.addTab(self._ced_models(), "Unit models")
        tabs.addTab(self._ced_map3d(), "Map in 3D")
        self.ced_tabs = tabs
        return tabs

    # -- whole-mod steps -----------------------------------------------------------------------
    def _ced_tools(self) -> QWidget:
        from .window import _box, _note, _row, _scroll, PathField
        self.fac_old, self.fac_new, self.fac_keys = _names_box(), QLineEdit(), QCheckBox("Also names used as table keys in scripts")
        self.fac_old.lineEdit().setPlaceholderText("faction, as in descr_sm_factions.txt")
        self.fac_new.setPlaceholderText("new name: small letters, digits, _")
        self.fac_keys.setToolTip("In .nut and .lua scripts, england = { ... } as well as \"england\"")
        self.emb_faction = _names_box()
        self.emb_faction.lineEdit().setPlaceholderText("faction")
        self.emb_picture = PathField("file", "a PNG or TGA", "Pictures (*.png *.tga)")
        self.emb_whole = QCheckBox("Fill each menu picture")
        self.emb_whole.setToolTip("Off: the emblem goes only where the old one is in each picture")
        self.mrg_region, self.mrg_into, self.mrg_port = _names_box(), _names_box(), QCheckBox("Keep its port if the other has none")
        self.mrg_region.lineEdit().setPlaceholderText("region that goes")
        self.mrg_into.lineEdit().setPlaceholderText("neighbour that gets its land")
        self.mrg_port.setChecked(True)
        self.rad_width, self.rad_borders = QSpinBox(), QCheckBox("Region borders")
        self.rad_width.setRange(0, 4096)
        self.rad_width.setSpecialValueText("as it is now")
        self.rad_borders.setChecked(True)
        self.eff_kind, self.eff_name, self.eff_over = QComboBox(), QLineEdit(), QCheckBox("Also texts that are there already")
        self.eff_kind.addItem("Traits", "traits")
        self.eff_kind.addItem("Ancillaries", "ancillaries")
        self.eff_name.setPlaceholderText("all of them, or one name")
        self.siz_sides = {}
        for side in ("north", "south", "west", "east"):
            self.siz_sides[side] = QSpinBox()
            self.siz_sides[side].setRange(-4000, 8000)
        self.siz_times = QDoubleSpinBox()
        self.siz_times.setRange(1, 8)
        self.siz_times.setSingleStep(0.5)
        self.siz_times.setMinimumWidth(110)
        return _scroll(
            _row(self._button("Fill the lists from the mod", self.do_ced_names), "Every step below is previewed first."),
            _box("Rename a faction everywhere",
                 _note("Changes the faction's internal name in data files, texts, battle models and scripts, and moves the "
                       "pictures the game finds by that name. Places that only have the same word stay as they are and are "
                       "listed in the results. The name players read doesn't change. Saved campaigns from before won't load."),
                 _row("Faction", self.fac_old, "New name", self.fac_new, self.fac_keys, stretch=False),
                 _row(self._button("Preview the new name", self.do_faction_rename))),
            _box("One emblem for all of a faction's pictures",
                 _note("Give one picture, best square and see-through around the emblem. It goes into the menu buttons and "
                       "symbols, the battle and loading symbols, the map banner and the interface logos."),
                 _row("Faction", self.emb_faction, "Picture", self.emb_picture, self.emb_whole, stretch=False),
                 _row(self._button("Preview the emblem", self.do_faction_emblem))),
            _box("Join two regions",
                 _note("The first region's land goes to its neighbour. Its settlement, names and places in lists go. Script "
                       "lines that still name it are listed for you to change."),
                 _row("Region", self.mrg_region, "Joins", self.mrg_into, self.mrg_port, stretch=False),
                 _row(self._button("Preview the merge", self.do_regions_merge))),
            _box("Size of the whole map",
                 _note("Adds tiles of open sea at the sides (below 0 takes tiles away), or puts the same land on more tiles. "
                       "Every map layer and every coordinate in the campaigns, events, scripts and battles moves with it. "
                       "Squirrel and Lua lines that may hold coordinates are listed for you to change. Save games won't fit."),
                 _row("North", self.siz_sides["north"], "South", self.siz_sides["south"], "West", self.siz_sides["west"],
                      "East", self.siz_sides["east"]),
                 _row("Or as many times as fine", self.siz_times, self._button("Preview the new size", self.do_map_resize))),
            _box("Radar maps",
                 _note("Draws radar_map1.tga and radar_map2.tga from map_regions.tga, each region in its owner's first colour "
                       "at the start of the campaign."),
                 _row("Width", self.rad_width, self.rad_borders, self._button("Preview the radar maps", self.do_radar_draw))),
            _box("Effects text of traits and ancillaries",
                 _note("Writes the words players read from the Effect lines: Command 2 and Law -1 give \"+2 Command, "
                       "-1 Law\". The trait and ancillary forms have a button for one entry."),
                 _row("For", self.eff_kind, self.eff_name, self.eff_over,
                      self._button("Preview the texts", self.do_effects_text), stretch=False)))

    def _ced_args(self) -> dict:
        a = self.args()
        a.pop("campaign", None)
        return a

    def _both(self, fn, *given, **a):
        return lambda: fn(*given, do_save=False, **a), lambda: fn(*given, do_save=True, **a)

    def do_ced_names(self):
        def build():
            a = self.args()

            def f():
                from ..campaign.api import _factions, _open
                m, _g = _open(a["mod"], a.get("base_data"), a.get("game"), a.get("campaign"))
                return {"factions": [f.name for f in _factions(m)[2]],
                        "regions": sorted(r.name for r in m.regions(a.get("campaign") or m.default_campaign()))}
            return f

        def fill(data):
            for box, key in ((self.fac_old, "factions"), (self.emb_faction, "factions"), (self.mrg_region, "regions"),
                             (self.mrg_into, "regions")):
                now = box.currentText()
                box.clear()
                box.addItems(data[key])
                box.setCurrentText(now)
        return self.act(build, fill)

    def do_faction_rename(self):
        return self.act(lambda: self._both(actions.faction_rename, old=self.fac_old.currentText().strip(),
                                           new=self.fac_new.text().strip(), script_keys=self.fac_keys.isChecked(),
                                           **self._ced_args()))

    def do_faction_emblem(self):
        return self.act(lambda: self._both(actions.faction_emblem, faction=self.emb_faction.currentText().strip(),
                                           picture=self.emb_picture.text(), whole=self.emb_whole.isChecked(),
                                           **self._ced_args()))

    def do_regions_merge(self):
        def build():
            a = self.args()
            return self._both(actions.regions_merge, mod=a["mod"], region=self.mrg_region.currentText().strip(),
                              into=self.mrg_into.currentText().strip(), keep_port=self.mrg_port.isChecked(),
                              campaign=a.get("campaign"))
        return self.act(build)

    def do_map_resize(self):
        def build():
            a = self.args()
            return self._both(actions.map_resize, mod=a["mod"], campaign=a.get("campaign"),
                              times=self.siz_times.value() if self.siz_times.value() > 1 else None,
                              **{k: b.value() for k, b in self.siz_sides.items()})
        return self.act(build)

    def do_radar_draw(self):
        return self.act(lambda: self._both(actions.radar_draw, width=self.rad_width.value() or None,
                                           borders=self.rad_borders.isChecked(), **self.args()))

    def do_effects_text(self):
        return self.act(lambda: self._both(actions.effects_text, kind=self.eff_kind.currentData(),
                                           name=self.eff_name.text().strip() or None, overwrite=self.eff_over.isChecked(),
                                           **self._ced_args()))

    # -- several campaigns, unit card list, the real map -----------------------------------------
    def _ced_more(self) -> QWidget:
        from .window import _box, _note, _row, _scroll, PathField
        self.cam_from, self.cam_name, self.cam_title = _names_box(), QLineEdit(), QLineEdit()
        self.cam_from.lineEdit().setPlaceholderText("campaign, such as imperial_campaign")
        self.cam_name.setPlaceholderText("new folder name: letters, digits, _")
        self.cam_title.setPlaceholderText("what the menu calls it")
        self.cam_script = QCheckBox("With its campaign script")
        self.cam_script.setChecked(True)
        self.cam_faction, self.cam_text = _names_box(), QPlainTextEdit()
        self.cam_faction.lineEdit().setPlaceholderText("the campaign itself, or a faction")
        self.cam_text.setPlaceholderText("description")
        self.cam_text.setFixedHeight(90)
        self.por_faction, self.por_out = _names_box(), PathField("save", "inputfile.txt to write", "Text (*.txt)")
        self.por_faction.lineEdit().setPlaceholderText("all factions")
        self.geo_towns = QPlainTextEdit()
        self.geo_towns.setPlaceholderText("London=51.51,-0.13\nRome=41.90,12.50\nCairo=30.04,31.24")
        self.geo_towns.setFixedHeight(90)
        self.geo_picture = PathField("file", "a map picture", "Pictures (*.png *.jpg *.jpeg *.bmp *.tga *.tif *.tiff)")
        self.geo_out = PathField("save", "the new picture", "PNG (*.png)")
        self.geo_plain = QCheckBox("Evenly spaced latitudes")
        self.geo_plain.setToolTip("Off: Mercator, as web maps are")
        self.geo_sides = {}
        for side, most, now in (("north", 85, 60), ("south", 85, 30), ("west", 180, -15), ("east", 180, 45)):
            b = self.geo_sides[side] = QDoubleSpinBox()
            b.setRange(-most, most)
            b.setDecimals(4)
            b.setValue(now)
        return _scroll(
            _box("Campaigns",
                 _note("The menu lists the campaigns in data/world/maps/campaign/custom. A new one is copied from another and "
                       "uses the same map until you give it one of its own."),
                 _row(self._button("Show the campaigns", self.do_campaigns), "Campaign", self.cam_from),
                 _row("Name", self.cam_name, "Title", self.cam_title, self.cam_script, stretch=False),
                 _row(self._button("Preview a copy", self.do_campaign_new),
                      self._button("Preview the new name", self.do_campaign_rename))),
            _box("What the menu says",
                 _row("Of", self.cam_faction, self._button("Show it", self.do_campaign_text_show)),
                 self.cam_text,
                 _row(self._button("Preview the title and description", self.do_campaign_text))),
            _box("Unit list for the unit card scene",
                 _note("Writes inputfile.txt for Feral Interactive's Medieval II unit card scene for Blender: a line per unit "
                       "and faction with its model and textures."),
                 _row("Faction", self.por_faction, "File", self.por_out, stretch=False),
                 _row(self._button("Make the list", self.do_portraits))),
            _box("The real map",
                 _note("Give two or more towns with latitude and longitude, one a line, to find where the map lies on Earth. "
                       "Then a map picture with known corners can be redrawn to lie over it, bent to pass through those towns. The Map page's Tracing picture "
                       "shows it. Nothing is downloaded."),
                 self.geo_towns,
                 _row(self._button("Preview the place on Earth", self.do_earth_fit)),
                 _row("Picture", self.geo_picture, self.geo_plain, stretch=False),
                 _row("North", self.geo_sides["north"], "South", self.geo_sides["south"], "West", self.geo_sides["west"],
                      "East", self.geo_sides["east"]),
                 _row("Write to", self.geo_out, self._button("Make the picture", self.do_earth_picture), stretch=False)))

    def do_campaigns(self):
        def fill(data):
            now = self.cam_from.currentText()
            self.cam_from.clear()
            self.cam_from.addItems([c["campaign"] for c in data["campaigns"]])
            self.cam_from.setCurrentText(now or "imperial_campaign")
        return self.act(lambda: (lambda a=self._ced_args(): actions.campaigns_list(**a)), fill)

    def do_campaign_new(self):
        return self.act(lambda: self._both(actions.campaigns_new, name=self.cam_name.text().strip(),
                                           source=self.cam_from.currentText().strip() or None,
                                           title=self.cam_title.text().strip(), script=self.cam_script.isChecked(),
                                           **self._ced_args()))

    def do_campaign_rename(self):
        return self.act(lambda: self._both(actions.campaigns_rename, campaign=self.cam_from.currentText().strip(),
                                           name=self.cam_name.text().strip(), title=self.cam_title.text().strip(),
                                           **self._ced_args()))

    def _cam_of(self) -> dict:
        return {**self._ced_args(), "campaign": self.cam_from.currentText().strip() or None,
                "faction": self.cam_faction.currentText().strip() or None}

    def do_campaign_text_show(self):
        def fill(data):
            self.cam_title.setText(data["now"].get("title") or "")
            self.cam_text.setPlainText((data["now"].get("description") or "").replace("\\n", "\n"))
        return self.act(lambda: (lambda a=self._cam_of(): actions.campaigns_text(**a)), fill)

    def do_campaign_text(self):
        return self.act(lambda: self._both(actions.campaigns_text, title=self.cam_title.text().strip() or None,
                                           description=self.cam_text.toPlainText().strip() or None, **self._cam_of()))

    def do_portraits(self):
        return self.act(lambda: (lambda a=self._ced_args(), f=self.por_faction.currentText().strip() or None,
                                 out=self.por_out.text() or None: actions.portraits_list(faction=f, out=out, **a)))

    def _geo_args(self) -> dict:
        a = self.args()
        return {"mod": a["mod"], "campaign": a.get("campaign")}

    def do_earth_fit(self):
        return self.act(lambda: self._both(actions.earth_fit, towns=[
            t.strip() for t in self.geo_towns.toPlainText().splitlines() if t.strip()], **self._geo_args()))

    def do_earth_picture(self):
        def build():
            if not self.geo_picture.text() or not self.geo_out.text():
                raise ValueError("Give the map picture and the file to write.")
            a = {**self._geo_args(), "picture": self.geo_picture.text(), "out": self.geo_out.text(),
                 "plain": self.geo_plain.isChecked(), "lines": False, "towns": [
                     t.strip() for t in self.geo_towns.toPlainText().splitlines() if t.strip()], **{k: b.value() for k, b in self.geo_sides.items()}}
            return lambda: actions.earth_picture(**a)
        return self.act(build)

    # -- family trees --------------------------------------------------------------------
    def _ced_family(self) -> QWidget:
        from .window import _box, _note, _row, _scroll
        self.fam_faction = _names_box()
        self.fam_faction.lineEdit().setPlaceholderText("faction, as in descr_strat.txt")
        self.fam_people = []
        self.fam_table = _table(FAMILY_COLS)
        box = _box("Family trees",
                   _note("Wives, children, heirs, ages and portraits, from the character, character_record and "
                         "relative lines of descr_strat.txt. Show every family lists what the game would drop. For one "
                         "family, change its cells and preview: Father and Husband or wife take a name from the Name "
                         "column (empty for none), Role is leader, heir or past_leader, Life is alive or dead 5 (years "
                         "ago). People on the map are added and removed on the Map page."),
                   _row("Faction", self.fam_faction, self._button("Show this family", self.do_family_show),
                        self._button("Show every family", self.do_families), stretch=False),
                   self.fam_table,
                   _row(self._button("Add a person", self.fam_add_row, "A wife, a child or someone dead"),
                        self._button("Preview the changes", self.do_family_edit)))
        return _scroll(box)

    def do_families(self):
        def build():
            a = self.args()
            return lambda: actions.family_show(**a)

        def fill(data):
            now = self.fam_faction.currentText()
            self.fam_faction.clear()
            self.fam_faction.addItems([f["faction"] for f in data["factions"]])
            if now:
                self.fam_faction.setCurrentText(now)
        return self.act(build, fill)

    def do_family_show(self):
        def build():
            a, f = self.args(), self.fam_faction.currentText().strip()
            if not f:
                raise ValueError("Name the faction first; Show every family fills in the list.")
            return lambda: actions.family_show(faction=f, **a)
        return self.act(build, self._fam_fill)

    def _fam_fill(self, data) -> None:
        self.fam_people = data["people"]
        self.fam_shown = data["faction"]
        t = self.fam_table
        t.setRowCount(0)
        for p in self.fam_people:
            life = "alive" if p["alive"] else " ".join(["dead"] + ([str(p["dead_for"])] if "dead_for" in p else []))
            where = p.get("kind") if p["on_map"] else "off the map"
            self._fam_row([p["name"], _cell(p["sex"], False), p["age"], _cell(life, not p["on_map"]), p["role"],
                           p["father"], p["spouse"], _cell(p.get("portrait", ""), p["on_map"]),
                           _cell(where, False), _tick(usable=not p["on_map"])], p["name"])
        t.resizeColumnsToContents()

    def _fam_row(self, cells, was: str) -> None:
        t = self.fam_table
        i = t.rowCount()
        t.insertRow(i)
        for j, c in enumerate(cells):
            t.setItem(i, j, c if isinstance(c, QTableWidgetItem) else _cell(c))
        t.item(i, 0).setData(Qt.UserRole, was)

    def fam_add_row(self) -> None:
        self._fam_row(["", "female", "", "alive", "", "", "", _cell("", False), _cell("new", False), _tick()], "")
        self.fam_table.setCurrentCell(self.fam_table.rowCount() - 1, 0)

    def fam_rows(self) -> list:
        t, out = self.fam_table, []
        for i in range(t.rowCount()):
            v = [t.item(i, j).text() if t.item(i, j) else "" for j in range(9)]
            out.append({"was": t.item(i, 0).data(Qt.UserRole) or "", "name": v[0], "sex": v[1].strip(), "age": v[2],
                        "life": v[3], "role": v[4], "father": v[5], "spouse": v[6], "portrait": v[7],
                        "remove": t.item(i, 9).checkState() == Qt.Checked})
        return out

    def do_family_edit(self):
        def build():
            a = self.args()
            if not self.fam_people:
                raise ValueError("Show a family first.")
            ops, f = fam.ops_for(self.fam_people, self.fam_rows()), self.fam_shown
            if not ops:
                raise ValueError("Nothing was changed in the table.")
            return (lambda: actions.family_edit(faction=f, ops=ops, do_save=False, **a),
                    lambda: actions.family_edit(faction=f, ops=ops, do_save=True, **a))
        return self.act(build)

    # -- campaign rules ------------------------------------------------------------------
    def _ced_rules(self) -> QWidget:
        from .window import _box, _note, _row, _scroll
        self.rules_section = QComboBox()
        self.rules_section.addItem("every section", "")
        for s in dict.fromkeys(x["section"] for x in rules.catalogue()):
            self.rules_section.addItem(s, s)
        self.rules_find = QLineEdit()
        self.rules_find.setPlaceholderText("word in a name or explanation, such as heretic")
        self.rules_table = _table(RULE_COLS, 420)
        self.rules_table.setWordWrap(True)
        return _scroll(_box(
            "Campaign rules",
            _note("Every setting of M2EX's descr_campaign_db.xml, with what it does. Type in New value and preview; "
                  "\"default\" puts the engine's own value. Unknown means nobody has worked it out. The results also "
                  "list lines the engine passes over: the wrong section, the wrong type, a value out of range."),
            _row("Section", self.rules_section, "Find", self.rules_find,
                 self._button("Show the rules", self.do_rules_show), stretch=False),
            self.rules_table, _row(self._button("Preview the changes", self.do_rules_set))))

    def do_rules_show(self):
        def build():
            a = self.args(campaign=False)
            s, f = self.rules_section.currentData() or None, self.rules_find.text().strip() or None
            return lambda: actions.rules_show(section=s, find=f, **a)
        return self.act(build, self._rules_fill)

    def _rules_fill(self, data) -> None:
        t = self.rules_table
        t.setRowCount(len(data["settings"]))
        for i, s in enumerate(data["settings"]):
            def text(v):
                return str(v).lower() if isinstance(v, bool) else str(v)
            tip = "" if s["from"] == "file" else f"The engine's default: {s['from']}."
            for j, v in enumerate((s["section"], s["name"], text(s["value"]), "", text(s["default"]), s["range"],
                                   s["help"])):
                t.setItem(i, j, _cell(v, j == 3, tip if j == 2 else s["help"]))
        for j in range(6):
            t.resizeColumnToContents(j)
        t.setColumnWidth(3, max(90, t.columnWidth(3)))

    def do_rules_set(self):
        def build():
            a, t = self.args(campaign=False), self.rules_table
            vals = [{"section": t.item(i, 0).text(), "name": t.item(i, 1).text(),
                     "value": None if v == "default" else v}
                    for i in range(t.rowCount()) for v in [t.item(i, 3).text().strip()] if v]
            if not vals:
                raise ValueError("Type at least one new value first.")
            return (lambda: actions.rules_set(values=vals, do_save=False, **a),
                    lambda: actions.rules_set(values=vals, do_save=True, **a))
        return self.act(build)

    # -- data forms ----------------------------------------------------------------------
    def _ced_forms(self) -> QWidget:
        from .window import _box, _note, _row, _scroll
        self.dform_kind = QComboBox()
        for f in formschema.FORMS.values():
            self.dform_kind.addItem(f.label, f.key)
        self.dform_entry = _names_box()
        self.dform_entry.setMinimumWidth(260)
        self.dform_kind.currentIndexChanged.connect(self._form_reset)
        self.dform_table = _table(FORM_COLS, 420)
        self.dform_table.setItemDelegateForColumn(1, _Pick(self.dform_table))
        self.dform_key = _names_box()
        self.dform_value = QLineEdit()
        self.dform_value.setPlaceholderText("its value")
        self.dform_shown = None
        return _scroll(_box(
            "Data forms",
            _note("One form for each data file. Show the entries, choose one and show it: each line comes with its "
                  "meaning, and lines with several values also show them one by one. Change cells in Value and preview. "
                  "A grey line is one TWEX doesn't know; it is kept as it is. An entry that other files still name "
                  "can't be removed or renamed."),
            _row("Form", self.dform_kind, self._button("Show the entries", self.do_form_entries), "Entry",
                 self.dform_entry, self._button("Show this entry", self.do_form_show), stretch=False),
            self.dform_table,
            _row("Add a line", self.dform_key, self.dform_value,
                 self._button("Preview the changes", self.do_form_edit, "The cells you changed, the ticked lines out, "
                              "and the line to add"), stretch=False),
            _row(self._button("New entry like this one...", self.do_form_copy),
                 self._button("Rename...", self.do_form_rename), self._button("Remove this entry", self.do_form_delete))))

    def _form_reset(self) -> None:
        self.dform_entry.clear()
        self.dform_key.clear()
        self.dform_table.setRowCount(0)
        self.dform_shown = None

    def do_form_entries(self):
        def build():
            a, k = self.args(), self.dform_kind.currentData()
            return lambda: actions.forms_show(kind=k, **a)

        def fill(data):
            now = self.dform_entry.currentText()
            self.dform_entry.clear()
            self.dform_entry.addItems(data["entries"])
            if now in data["entries"]:
                self.dform_entry.setCurrentText(now)
        return self.act(build, fill)

    def do_form_show(self):
        def build():
            a, k, e = self.args(), self.dform_kind.currentData(), self.dform_entry.currentText().strip()
            if not e:
                raise ValueError("Choose an entry first; Show the entries fills in the list.")
            return lambda: actions.forms_show(kind=k, entry=e, lists=True, **a)
        return self.act(build, self._form_fill)

    def _form_fill(self, data) -> None:
        self.dform_shown = data["entry"]
        t = self.dform_table
        t.setRowCount(0)

        def add(ref, label, value, about, known, tick, pick=None):
            i = t.rowCount()
            t.insertRow(i)
            for j, c in enumerate((_cell(label, False), _cell(value, known), _cell(about, False, about),
                                   _tick(usable=known and tick))):
                if not known:
                    c.setForeground(Qt.gray)
                t.setItem(i, j, c)
            t.item(i, 0).setData(Qt.UserRole, ref)
            t.item(i, 1).setData(Qt.UserRole, value)
            t.item(i, 1).setData(PICK, pick)
        for ln in data["lines"]:
            many = sum(x["key"] == ln["key"] for x in data["lines"]) > 1
            names = data["lists"].get(ln["pick"])
            label = f"{ln['key']} {ln['index']}" if many else ln["key"]
            add((ln["key"], ln["index"], None), label, ln["value"], ln["help"], ln["known"], True,
                None if "parts" in ln else names)
            for part, v in ln.get("parts", {}).items():
                add((ln["key"], ln["index"], part), f"      {part}", v, "", ln["known"], False,
                    names if part == "name" else None)
        for j in (0, 1):
            t.resizeColumnToContents(j)
        t.setColumnWidth(1, min(360, max(160, t.columnWidth(1))))
        t.setColumnWidth(2, 420)
        self.dform_key.clear()
        for x in data["can_add"]:
            self.dform_key.addItem(x["key"])
            self.dform_key.setItemData(self.dform_key.count() - 1, x["help"], Qt.ToolTipRole)
        self.dform_key.setCurrentText("")
        self.dform_value.clear()

    def dform_ops(self) -> list:
        t, e = self.dform_table, self.dform_shown
        if not e:
            raise ValueError("Show an entry first.")
        whole, parts, out = [], [], []
        for i in range(t.rowCount()):
            key, index, part = t.item(i, 0).data(Qt.UserRole)
            if part is None and t.item(i, 3).checkState() == Qt.Checked:
                out.append((key, index))
            elif t.item(i, 1).text().strip() != t.item(i, 1).data(Qt.UserRole):
                op = {"op": "set", "entry": e, "key": key, "index": index, "value": t.item(i, 1).text().strip()}
                (whole if part is None else parts).append(op if part is None else {**op, "part": part})
        both = [w["key"] for w in whole if any((p["key"], p["index"]) == (w["key"], w["index"]) for p in parts)]
        if both:
            raise ValueError(f"{both[0]}: change the whole line or its values, not both at once.")
        for p in parts:
            if not p["value"]:
                p["value"] = None
        ops = whole + parts + [{"op": "remove_line", "entry": e, "key": k, "index": n} for k, n in reversed(out)]
        if self.dform_key.currentText().strip():
            ops.append({"op": "add_line", "entry": e, "key": self.dform_key.currentText().strip(),
                        "value": self.dform_value.text().strip()})
        if not ops:
            raise ValueError("Nothing was changed in the table.")
        return ops

    def _form_do(self, make):
        def build():
            a, k, ops = self.args(), self.dform_kind.currentData(), make()
            return (lambda: actions.forms_edit(kind=k, ops=ops, do_save=False, **a),
                    lambda: actions.forms_edit(kind=k, ops=ops, do_save=True, **a))
        return self.act(build)

    def do_form_edit(self):
        return self._form_do(self.dform_ops)

    def _form_ask(self, title: str) -> str:
        if not self.dform_shown:
            return ""
        name, ok = QInputDialog.getText(self, title, "Its name:", text=self.dform_shown.split("#")[0])
        return name.strip() if ok else ""

    def do_form_copy(self):
        name = self._form_ask("New entry")
        if name:
            return self._form_do(lambda: [{"op": "new", "name": name, "copy_of": self.dform_shown}])

    def do_form_rename(self):
        name = self._form_ask("Rename")
        if name:
            return self._form_do(lambda: [{"op": "rename", "entry": self.dform_shown, "name": name}])

    def do_form_delete(self):
        def make():
            if not self.dform_shown:
                raise ValueError("Show an entry first.")
            return [{"op": "delete", "entry": self.dform_shown}]
        return self._form_do(make)

    # -- settlements in bulk ---------------------------------------------------------------
    def _ced_settlements(self) -> QWidget:
        from .window import _box, _note, _row, _scroll
        self.set_faction, self.set_level, self.set_kind = _names_box(), QComboBox(), QComboBox()
        self.set_region, self.set_has, self.set_without = QLineEdit(), QLineEdit(), QLineEdit()
        for b, first, rest in ((self.set_level, "any level", sett.LEVELS), (self.set_kind, "city or castle",
                                                                           ("city", "castle"))):
            b.addItem(first, "")
            for x in rest:
                b.addItem(x, x)
        self.set_faction.lineEdit().setPlaceholderText("any owner")
        self.set_region.setPlaceholderText("any region; several with commas")
        self.set_has.setPlaceholderText("such as barracks")
        self.set_without.setPlaceholderText("such as port")
        self.set_table = _table(PLACE_COLS)
        self.set_do = QComboBox()
        for text, op in (("Add or raise a building", "building"), ("Take a building out", "remove_building"),
                         ("Add units", "add_units"), ("Take units out", "remove_units")):
            self.set_do.addItem(text, op)
        self.set_name, self.set_to = QLineEdit(), QLineEdit()
        self.set_name.setPlaceholderText("building or unit, as in the mod's files")
        self.set_to.setPlaceholderText("building's level, such as port")
        self.set_count, self.set_exp = QSpinBox(), QSpinBox()
        self.set_count.setRange(1, 40)
        self.set_exp.setRange(0, 9)
        self.set_do.currentIndexChanged.connect(self._set_fields)
        self._set_fields()
        return _scroll(_box(
            "Buildings and garrisons, many settlements at once",
            _note("Pick the settlements, look them over, untick any to leave alone, then say what to do to all of them. "
                  "A settlement that can't take the change (too small, a castle, not that faction's unit, a full army) "
                  "is left alone and named in the results. Units join the army of whoever stands there, or else the "
                  "settlement's own garrison. A building's requires line is checked too; where it depends on play, "
                  "such as an event counter, the building goes in and the results say so."),
            _row("Owner", self.set_faction, "Level", self.set_level, "Kind", self.set_kind, stretch=False),
            _row("Region", self.set_region, "Has", self.set_has, "Lacks", self.set_without,
                 self._button("Show the settlements", self.do_settlements), stretch=False),
            self.set_table,
            _row("Do", self.set_do, self.set_name, "Level", self.set_to, "How many", self.set_count, "Experience",
                 self.set_exp, stretch=False),
            _row(self._button("Preview the changes", self.do_settlements_edit))))

    def _set_fields(self, *_a) -> None:
        op = self.set_do.currentData()
        self.set_to.setEnabled(op == "building")
        self.set_count.setEnabled(op in ("add_units", "remove_units"))
        self.set_exp.setEnabled(op == "add_units")

    def do_settlements(self):
        def build():
            a = self.args()
            where = {"faction": self.set_faction.currentText().strip(), "level": self.set_level.currentData(),
                     "kind": self.set_kind.currentData(),
                     **{k: [x.strip() for x in w.text().split(",") if x.strip()] for k, w in
                        (("region", self.set_region), ("has", self.set_has), ("without", self.set_without))}}
            return lambda: actions.settlements_show(where={k: v for k, v in where.items() if v}, **a)

        def fill(data):
            t = self.set_table
            t.setRowCount(len(data["settlements"]))
            for i, s in enumerate(data["settlements"]):
                army: dict = {}
                for u in s["garrison"]:
                    army[u] = army.get(u, 0) + 1
                t.setItem(i, 0, _tick(True))
                for j, v in enumerate((s["region"], s["faction"], s["level"], s["kind"], s["population"],
                                       ", ".join(s["buildings"].values()),
                                       ", ".join(f"{n} {u}" for u, n in army.items()), ", ".join(s["characters"])), 1):
                    t.setItem(i, j, _cell(v, False, str(v)))
            for j in range(6):
                t.resizeColumnToContents(j)
            t.setColumnWidth(6, 320)
            t.setColumnWidth(7, 260)
            if not self.set_faction.count():
                now = self.set_faction.currentText()
                self.set_faction.addItems([""] + sorted({s["faction"] for s in data["settlements"]}))
                self.set_faction.setCurrentText(now)
        return self.act(build, fill)

    def do_settlements_edit(self):
        def build():
            a, t = self.args(), self.set_table
            regions = [t.item(i, 1).text() for i in range(t.rowCount()) if t.item(i, 0).checkState() == Qt.Checked]
            if not regions:
                raise ValueError("Show the settlements first, and leave at least one ticked.")
            op, name = {"op": self.set_do.currentData()}, self.set_name.text().strip()
            op["building" if "building" in op["op"] else "unit"] = name
            if op["op"] == "building":
                op["level"] = self.set_to.text().strip()
            if op["op"] in ("add_units", "remove_units"):
                op["count"] = self.set_count.value()
            if op["op"] == "add_units":
                op["exp"] = self.set_exp.value()
            where = {"region": regions}
            return (lambda: actions.settlements_edit(where=where, ops=[op], do_save=False, **a),
                    lambda: actions.settlements_edit(where=where, ops=[op], do_save=True, **a))
        return self.act(build)
