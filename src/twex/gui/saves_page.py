"""The Saves page: what is inside a campaign save, two saves compared, and an edited copy, all through the user's own copy of
Med2 Save Parser, a separate program by Myarta / Grommit that TWEX doesn't include. The header check works without it.

Written for TWEX.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QComboBox, QLabel, QLineEdit, QListWidget, QListWidgetItem, QTableWidgetItem, QTabWidget,
                               QVBoxLayout, QWidget)

from .. import actions
from ..savetool import EDITS, PAGE, UNTRIED, VIEWS, edit_line

SAVES = "Campaign saves (*.sav);;All files (*)"
TITLES = {"in_the_mod": "In the mod's files", "at_war": "At war", "not_in_the_mod": "Units the mod doesn't have", "of": "Belongs to"}


def _cell(v) -> str:
    return "" if v is None else "yes" if v is True else "" if v is False else ", ".join(map(str, v)) if isinstance(v, list) else str(v)


class SavePages:
    """Mixed into MorePages."""

    def _saves_tab(self, tabs: QTabWidget) -> QWidget:
        from .campaign_page import _table
        from .window import PathField, _box, _note, _row, _scroll
        self.sv_exe, self.sv_state = PathField("dir", "the folder your copy is in"), _note("")
        self.sv_save = PathField("file", "a .sav; TWEX only reads it", SAVES)
        self.sv_mod = PathField("dir", "only if the save isn't in its mod's saves folder")
        link = QLabel(f'Runs <b>Med2 Save Parser</b> by <b>Myarta / Grommit</b> · <a href="{PAGE}">its releases page</a>')
        link.linkActivated.connect(lambda u: QDesktopServices.openUrl(QUrl(u)))
        # look inside
        self.sv_what, self.sv_faction, self.sv_match = QComboBox(), QLineEdit(), QLineEdit()
        self.sv_what.addItems([v.capitalize() for v in VIEWS])
        self.sv_faction.setPlaceholderText("every faction")
        self.sv_match.setPlaceholderText("only rows with this in them")
        self.sv_notes, self.sv_table = QCheckBox("Small problems too"), _table((), 300)
        self.sv_table.cellDoubleClicked.connect(self._sv_open_place)
        look = _scroll(_box("What is in the save", _row(self.sv_what, self.sv_faction, self.sv_match, self.sv_notes,
                                                       self._button("Show", self.do_saves_show)),
                            self.sv_table, _note("Double-click a row to open the mod's file it comes from."),
                            _row(self._button("Check the mod's traits", self.do_saves_antitraits),
                                 _note("Trait definitions that run into the AntiTraits faults. Uses the mod at the top; twex check "
                                       "looks for them too."))))
        # compare
        self.sv_new, self.sv_all = PathField("file", "the later save", SAVES), QCheckBox("Details for every faction")
        self.sv_changes = _table(("Part", "What changed"), 300)
        compare = _scroll(_box("What happened between two saves", _note("The save at the top is the older one. Both from one campaign."),
                               _row("Newer save", self.sv_new, self.sv_all, self._button("Compare", self.do_saves_compare), stretch=False),
                               self.sv_changes))
        # edit
        self.sv_op, self.sv_args, self.sv_list = QComboBox(), QLineEdit(), QListWidget()
        for k, v in EDITS.items():
            self.sv_op.addItem(k.replace("-", " ").capitalize(), (k, v))
        self.sv_op.currentIndexChanged.connect(self._sv_op_changed)
        self.sv_args.returnPressed.connect(self._sv_add)
        self.sv_list.setFixedHeight(120)
        self.sv_args.setMinimumWidth(420)
        self.sv_match.setMinimumWidth(230)
        self.sv_out, self.sv_diff = PathField("save", "a new .sav, not in a saves folder", SAVES), _table(
            ("Belongs to", "Record", "Field", "Before", "After"), 220)
        edit = _scroll(_box("An edited copy", _note(UNTRIED + " The save at the top stays as it is."),
                            _row(self.sv_op, self.sv_args, self._button("Add", self._sv_add)),
                            self.sv_list,
                            _row(self._button("Remove the chosen one", self._sv_remove), self._button("Clear", self.sv_list.clear)),
                            _row("New save", self.sv_out, stretch=False),
                            _row(self._button("Preview", self.do_saves_edit), _note("Every value that differs from the old save is shown "
                                                                                   "first. Then press Save. All edits are made, or none.")),
                            self.sv_diff))
        for n, (w, t) in enumerate(((look, "Look inside"), (compare, "Compare two"), (edit, "Edit a copy"))):
            tabs.insertTab(n, w, t)
        tabs.setCurrentIndex(0)
        self.sv_tabs = tabs
        self._sv_op_changed()
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(_box("Med2 Save Parser", link,
                           _row("Your copy", self.sv_exe, self._button("Use this one", self.do_saves_tool),
                                self._button("Open its own window", self.do_saves_viewer), stretch=False),
                           self.sv_state, _row("Save", self.sv_save, stretch=False), _row("Its mod", self.sv_mod, stretch=False)))
        lay.addWidget(tabs, 1)
        self._sv_say()
        return w

    def _sv_say(self) -> None:
        s = actions.saves_tool()
        if s["folder"]:
            self.sv_exe.setText(s["folder"])
        self.sv_state.setText("Ready. Medieval II and M2EX saves. Its own window needs the .NET 10 Desktop Runtime." if s["ready"] else
                              f"{s['what']} {s['next']} Header and list work without it.")

    def _sv_path(self) -> str:
        p = self.sv_save.text()
        if not p:
            raise ValueError("Choose a save at the top of the page.")
        return p

    def _sv_op_changed(self, *_a) -> None:
        self.sv_args.setPlaceholderText(self.sv_op.currentData()[1] + '   ("quotes" round names with spaces)')

    def _sv_add(self) -> None:
        try:
            self.sv_list.addItem(QListWidgetItem(edit_line(f"{self.sv_op.currentData()[0]} {self.sv_args.text().strip()}")))
            self.sv_args.clear()
        except ValueError as e:
            self.show_result(str(e))

    def _sv_remove(self) -> None:
        for i in self.sv_list.selectedIndexes():
            self.sv_list.takeItem(i.row())

    def _sv_fill(self, t, rows, cols) -> None:
        t.setRowCount(0)
        t.setRowCount(len(rows))
        for n, r in enumerate(rows):
            for k, c in enumerate(cols):
                it = QTableWidgetItem(_cell(r.get(c)))
                it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                p = r.get("in_the_mod")
                it.setData(Qt.UserRole, (p[0] if isinstance(p, list) and p else p) or "")
                t.setItem(n, k, it)
        t.resizeColumnsToContents()
        for k in range(len(cols)):
            t.setColumnWidth(k, min(t.columnWidth(k), 420))

    def _sv_open_place(self, row: int, _col: int) -> None:
        at = self.sv_table.item(row, 0).data(Qt.UserRole) if self.sv_table.item(row, 0) else ""
        p = Path(getattr(self, "_sv_folder", None) or "") / at.rsplit(":", 1)[0] if at else None
        if p and p.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))
            self.statusBar().showMessage(at, 8000)
        else:
            self.statusBar().showMessage("TWEX didn't find this in the mod's files.", 5000)

    # -- what the buttons do ------------------------------------------------------------------
    def do_saves_tool(self):
        def build():
            p = self.sv_exe.text()
            return lambda: actions.saves_tool(p or "none")
        return self.act(build, lambda _d: self._sv_say())

    def do_saves_viewer(self):
        def build():
            p = self.sv_save.text()
            return lambda: actions.saves_viewer(p or None)
        return self.act(build)

    def do_saves_show(self):
        def build():
            p, what = self._sv_path(), VIEWS[self.sv_what.currentIndex()]
            f, m, mod, notes = self.sv_faction.text().strip(), self.sv_match.text().strip(), self.sv_mod.text(), self.sv_notes.isChecked()
            return lambda: actions.saves_show(p, what, f, m, mod or None, notes, 3000)

        def fill(d):
            cols = list(d["rows"][0]) if d["rows"] else ["Nothing found"]
            self._sv_folder = d["mod_folder"]
            self.sv_table.setColumnCount(len(cols))
            self.sv_table.setHorizontalHeaderLabels([TITLES.get(c, c.replace("_", " ").capitalize()) for c in cols])
            self._sv_fill(self.sv_table, d["rows"], cols)
            self.show_result({k: d[k] for k in ("save", "what", "count", "more", "mod_folder", "warnings") if d[k]})
        return self.act(build, fill)

    def do_saves_compare(self):
        def build():
            a, b, every, mod = self._sv_path(), self.sv_new.text(), self.sv_all.isChecked(), self.sv_mod.text()
            if not b:
                raise ValueError("Choose the newer save.")
            f = self.sv_faction.text().strip()
            return lambda: actions.saves_compare(a, b, f, every, mod or None)

        def fill(d):
            rows = [{"part": k, "what": x.strip()} for k, v in d["changes"].items() for x in v]
            self._sv_fill(self.sv_changes, rows, ("part", "what"))
        return self.act(build, fill)

    def do_saves_edit(self):
        def build():
            p, o, mod = self._sv_path(), self.sv_out.text(), self.sv_mod.text() or None
            lines = [self.sv_list.item(i).text() for i in range(self.sv_list.count())]
            return (lambda: actions.saves_edit(p, lines, o, mod)), (lambda: actions.saves_edit(p, lines, o, mod, True))
        return self.act(build, lambda d: self._sv_fill(self.sv_diff, d["changes"], ("of", "record", "field", "before", "after")))

    def do_saves_antitraits(self):
        def build():
            m = self.args(False)["mod"]
            return lambda: actions.saves_antitraits(m)

        def fill(d):
            cols = ("trait", "line", "kind", "text")
            self._sv_folder = d["mod"]
            self.sv_table.setColumnCount(4)
            self.sv_table.setHorizontalHeaderLabels(["Trait", "Line", "Kind", "What happens"])
            self._sv_fill(self.sv_table, [{**r, "in_the_mod": f"data/export_descr_character_traits.txt:{r['line']}"} for r in d["traits"]], cols)
        return self.act(build, fill)
