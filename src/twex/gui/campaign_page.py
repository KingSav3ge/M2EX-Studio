"""The "Campaign editors" page of the window: family trees, campaign rules, data forms, settlements in bulk.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX; no code, text, layout or art of RMCE is used.

It reaches the same functions as `twex family`, `twex rules` ... and the MCP tools (twex.campaign.api through
twex.actions). Results pane, preview and save are the main window's own; this mixin only adds the page. The
tables hold what the file says: change a cell, preview, save.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QLineEdit, QTableWidget, QTableWidgetItem, QTabWidget, QWidget)

from .. import actions
from ..campaign import family as fam, rules

RULE_COLS = ("Section", "Setting", "Value now", "New value", "Default", "Range", "What it does")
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


class CampaignPages:
    """Mixed into MainWindow."""

    def _ced_tab(self) -> QWidget:
        tabs = QTabWidget()
        tabs.addTab(self._ced_family(), "Family trees")
        tabs.addTab(self._ced_rules(), "Campaign rules")
        self.ced_tabs = tabs
        return tabs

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
