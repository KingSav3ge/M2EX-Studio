"""The data editors: units, buildings, traits and ancillaries.

One window per file. The list on the left is the file's entries; on the
right, the chosen entry as lines (key, value, comment) with what each line
means and a box per value, as its whole text, as the text it shows in game,
and - for units - its owners, or - for buildings - its levels and what each
recruits. The checks under it run on every change. Nothing is written until
Review and save; Undo and Redo work on everything done in the window.
"""
from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QCompleter, QDialog, QGridLayout,
                               QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton, QSplitter,
                               QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from ..edit.dataedit import KINDS, DataSession, Pool
from ..edit.dataschema import fields_for, parts_of
from ..edit.mapdoc import MapDoc, StudioError


class DataEditor(QDialog):
    def __init__(self, window, doc: MapDoc, kind: str):
        super().__init__(window)
        self.window_, self.doc = window, doc
        self.s = DataSession(doc, kind)
        self.kind = kind
        self.current: Optional[str] = None
        self._busy = False
        self.setWindowTitle(f"{KINDS[kind].label} - {KINDS[kind].file}")
        self.resize(1440, 860)

        root = QVBoxLayout(self)
        split = QSplitter(Qt.Horizontal)
        root.addWidget(split, 1)

        # -- the entries
        left = QWidget()
        ll = QVBoxLayout(left)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Find...")
        self.filter.textChanged.connect(self._fill_list)
        ll.addWidget(self.filter)
        self.show_kind = None
        if kind in ("traits", "ancillaries"):
            self.show_kind = QComboBox()
            self.show_kind.addItems(["Everything", KINDS[kind].heads[0] + "s", "Triggers"])
            self.show_kind.currentIndexChanged.connect(self._fill_list)
            ll.addWidget(self.show_kind)
        self.list = QListWidget()
        self.list.currentItemChanged.connect(self._picked)
        ll.addWidget(self.list, 1)
        row = QHBoxLayout()
        for label, fn in (("New...", self.new), ("Duplicate...", self.duplicate), ("Rename...", self.rename),
                          ("Delete", self.delete)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            row.addWidget(b)
        ll.addLayout(row)
        split.addWidget(left)

        # -- the entry
        self.tabs = QTabWidget()
        split.addWidget(self.tabs)
        from .create import DetailsPane
        self.details = DetailsPane(self.s.md, picture_size=170)
        split.addWidget(self.details)
        split.setSizes([280, 760, 320])
        self._lines_tab()
        self._text_tab()
        self._strings_tab()
        if kind == "units":
            self._owners_tab()
        if kind == "buildings":
            self._levels_tab()
        self._uses_tab()

        self.problems = QListWidget()
        self.problems.setMaximumHeight(120)
        root.addWidget(QLabel("Checks on this entry:"))
        root.addWidget(self.problems)

        bottom = QHBoxLayout()
        self.undo_btn = QPushButton("Undo")
        self.undo_btn.clicked.connect(self.undo)
        self.redo_btn = QPushButton("Redo")
        self.redo_btn.clicked.connect(self.redo)
        self.status = QLabel("")
        save = QPushButton("Review and save...")
        save.clicked.connect(self.save)
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        for w in (self.undo_btn, self.redo_btn):
            bottom.addWidget(w)
        bottom.addWidget(self.status, 1)
        bottom.addWidget(save)
        bottom.addWidget(close)
        root.addLayout(bottom)
        self._fill_list()

    # -- building the tabs -------------------------------------------------
    def _lines_tab(self) -> None:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Line", "Value", "Comment"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.itemChanged.connect(self._cell_edited)
        self.table.currentCellChanged.connect(lambda r, *_: self._show_field(r))
        self.table.verticalHeader().hide()
        vsplit = QSplitter(Qt.Vertical)
        vsplit.addWidget(self.table)
        lower = QWidget()
        lay2 = QVBoxLayout(lower)
        lay2.setContentsMargins(0, 0, 0, 0)
        vsplit.addWidget(lower)
        vsplit.setSizes([520, 260])
        lay.addWidget(vsplit, 1)
        lay = lay2
        row = QHBoxLayout()
        self.add_key = QComboBox()
        self.add_key.setEditable(True)
        add = QPushButton("Add line")
        add.clicked.connect(self.add_line)
        rem = QPushButton("Remove line")
        rem.clicked.connect(self.remove_line)
        row.addWidget(QLabel("New line:"))
        row.addWidget(self.add_key, 1)
        row.addWidget(add)
        row.addWidget(rem)
        lay.addLayout(row)
        self.help = QLabel("")
        self.help.setWordWrap(True)
        lay.addWidget(self.help)
        self.parts_box = QWidget()
        self.parts_form = QGridLayout(self.parts_box)
        self.parts_form.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.parts_box)
        lay.addStretch(1)
        self.parts_edits: List[QLineEdit] = []
        self.parts_apply = QPushButton("Use these values")
        self.parts_apply.clicked.connect(self._apply_parts)
        lay.addWidget(self.parts_apply)
        self.parts_apply.hide()
        self.tabs.addTab(w, "Lines")

    def _text_tab(self) -> None:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.text = QPlainTextEdit()
        self.text.setLineWrapMode(QPlainTextEdit.NoWrap)
        f = self.text.font()
        f.setFamily("Consolas")
        self.text.setFont(f)
        lay.addWidget(self.text, 1)
        b = QPushButton("Use this text")
        b.clicked.connect(self._apply_text)
        lay.addWidget(b)
        self.tabs.addTab(w, "Text")

    def _strings_tab(self) -> None:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel(f"What it shows in game ({KINDS[self.kind].strings}). Edit a text and press Enter; "
                             "a key with no text yet is added."))
        self.strings = QTableWidget(0, 2)
        self.strings.setHorizontalHeaderLabels(["Key", "Text"])
        self.strings.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.strings.itemChanged.connect(self._string_edited)
        self.strings.verticalHeader().hide()
        lay.addWidget(self.strings, 1)
        if self.kind in ("traits", "ancillaries"):
            self.effects_btn = QPushButton("Write the effects text from its effects")
            self.effects_btn.setToolTip('Command 2 and Law -1 give "+2 Command, -1 Law". Undo takes it back.')
            self.effects_btn.clicked.connect(self.write_effects)
            lay.addWidget(self.effects_btn)
        self.tabs.addTab(w, "In game")

    def _owners_tab(self) -> None:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("The factions and cultures that can have it (its ownership line)."))
        self.owners = QListWidget()
        md = self.s.md
        for name in ["all"] + md.names_of("factions") + md.names_of("cultures"):
            it = QListWidgetItem(name)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked)
            self.owners.addItem(it)
        lay.addWidget(self.owners, 1)
        b = QPushButton("Use these owners")
        b.clicked.connect(self._apply_owners)
        lay.addWidget(b)
        self.tabs.addTab(w, "Owners")

    def _levels_tab(self) -> None:
        w = QWidget()
        lay = QHBoxLayout(w)
        self.levels = QListWidget()
        self.levels.currentItemChanged.connect(lambda *_: self._fill_pools())
        self.levels.currentItemChanged.connect(lambda it, *_: self._describe_level(it))
        self.levels.setMaximumWidth(260)
        lay.addWidget(self.levels)
        right = QVBoxLayout()
        right.addWidget(QLabel("What this level recruits. Edit a cell and press Enter."))
        self.pools = QTableWidget(0, 6)
        self.pools.setHorizontalHeaderLabels(["Unit", "Start", "Per turn", "Most", "Experience", "Requires"])
        self.pools.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        self.pools.itemChanged.connect(self._pool_edited)
        self.pools.currentCellChanged.connect(
            lambda r, *_: self._describe_unit(self.pools.item(r, 0).text()) if r >= 0 and self.pools.item(r, 0) else None)
        self.pools.verticalHeader().hide()
        find = QHBoxLayout()
        self.pool_find, self.pool_faction, self.pool_count = QLineEdit(), QComboBox(), QLabel("")
        self.pool_find.setPlaceholderText("Show only units with this in the name")
        self.pool_find.setClearButtonEnabled(True)
        self.pool_faction.addItem("Any faction", "")
        for f in self.s.md.names_of("factions"):
            self.pool_faction.addItem(f, f)
        self.pool_faction.setToolTip("Only what this faction could recruit, going by the line's factions { }. "
                                     "Other conditions are not judged.")
        self.pool_find.textChanged.connect(self.filter_pools)
        self.pool_faction.currentIndexChanged.connect(self.filter_pools)
        find.addWidget(self.pool_find, 1)
        find.addWidget(self.pool_faction)
        find.addWidget(self.pool_count)
        right.addLayout(find)
        right.addWidget(self.pools, 1)
        row = QHBoxLayout()
        self.pool_unit = QComboBox()
        self.pool_unit.setEditable(True)
        units = self.s.md.names_of("units")
        self.pool_unit.addItems(units)
        comp = QCompleter(units)
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        comp.setFilterMode(Qt.MatchContains)
        self.pool_unit.setCompleter(comp)
        self.pool_unit.currentTextChanged.connect(self._describe_unit)
        add = QPushButton("Recruit it here")
        add.clicked.connect(self.add_pool)
        rem = QPushButton("Stop recruiting the selected unit")
        rem.clicked.connect(self.remove_pool)
        row.addWidget(self.pool_unit, 1)
        row.addWidget(add)
        row.addWidget(rem)
        right.addLayout(row)
        lay.addLayout(right, 1)
        self.tabs.addTab(w, "Levels and recruitment")

    def _uses_tab(self) -> None:
        w = QWidget()
        lay = QVBoxLayout(w)
        b = QPushButton("Find where this entry's name is used")
        b.clicked.connect(self._find_uses)
        lay.addWidget(b)
        self.uses = QListWidget()
        lay.addWidget(self.uses, 1)
        lay.addWidget(QLabel("Renaming changes only the entry itself; other files that use the old name "
                             "keep it - this list shows where."))
        self.tabs.addTab(w, "Used in")

    # -- the list ----------------------------------------------------------
    def _fill_list(self, *_args) -> None:
        want = self.filter.text().strip().lower()
        kind = self.show_kind.currentIndex() if self.show_kind is not None else 0
        keep = self.current
        self.list.blockSignals(True)
        self.list.clear()
        pick = None
        for n in self.s.names():
            word = self.s.label(n)[0]
            if kind == 1 and word == "Trigger" or kind == 2 and word != "Trigger":
                continue
            if want and want not in n.lower():
                continue
            it = QListWidgetItem(n)
            self.list.addItem(it)
            if n == keep:
                pick = it
        self.list.blockSignals(False)
        if pick is not None:
            self.list.setCurrentItem(pick)
        elif self.list.count():
            self.list.setCurrentRow(0)
        else:
            self.current = None
            self._show()
        self._update_buttons()

    def _picked(self, item, _prev=None) -> None:
        self.current = item.text() if item is not None else None
        self._show()

    def select(self, name: str) -> None:
        self.current = name
        self.filter.blockSignals(True)
        self.filter.clear()
        self.filter.blockSignals(False)
        self._fill_list()

    # -- showing an entry --------------------------------------------------
    def _show(self) -> None:
        self._busy = True
        try:
            name = self.current
            self.table.setRowCount(0)
            self.strings.setRowCount(0)
            self.text.setPlainText("")
            self.problems.clear()
            self.uses.clear()
            if name is None or self.s.blocks.get(name) is None:
                return
            fields = fields_for(self.s, name)
            lines = self.s.lines(name)
            self.table.setRowCount(len(lines))
            for r, ln in enumerate(lines):
                k = QTableWidgetItem(ln.key)
                k.setData(Qt.UserRole, ln.at)
                f = fields.get(ln.key)
                if f is not None:
                    k.setToolTip(f.help)
                self.table.setItem(r, 0, k)
                self.table.setItem(r, 1, QTableWidgetItem(ln.value))
                c = QTableWidgetItem(ln.comment)
                self.table.setItem(r, 2, c)
            self.table.resizeColumnToContents(0)
            self.add_key.clear()
            self.add_key.addItems(list(fields))
            self.text.setPlainText(self.s.block_text(name))
            keys = self.s.string_keys(name)[0]
            self.strings.setRowCount(len(keys))
            for r, key in enumerate(keys):
                it = QTableWidgetItem(key)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                self.strings.setItem(r, 0, it)
                v = self.s.string(key)
                cell = QTableWidgetItem("" if v is None else v)
                if v is None:
                    cell.setBackground(QColor(255, 225, 225))
                    cell.setToolTip("Not in the text table yet.")
                self.strings.setItem(r, 1, cell)
            self.strings.resizeColumnToContents(0)
            if self.kind == "units":
                owners = {o.lower() for v in self.s.values(name, "ownership") for o in parts_of(v)}
                for i in range(self.owners.count()):
                    it = self.owners.item(i)
                    it.setCheckState(Qt.Checked if it.text().lower() in owners else Qt.Unchecked)
            if self.kind == "buildings":
                keep = self.levels.currentItem().text() if self.levels.currentItem() else None
                self.levels.blockSignals(True)
                self.levels.clear()
                for lv in self.s.levels(name):
                    self.levels.addItem(f"{lv.name}")
                self.levels.blockSignals(False)
                items = self.levels.findItems(keep, Qt.MatchExactly) if keep else []
                if items:
                    self.levels.setCurrentItem(items[0])
                elif self.levels.count():
                    self.levels.setCurrentRow(0)
                self._fill_pools()
            self._check()
        finally:
            self._busy = False
        self._show_field(self.table.currentRow())
        self._describe_entry()

    # -- what's selected ---------------------------------------------------
    def _other(self, kind: str) -> Optional[DataSession]:
        if kind == self.kind:
            return self.s
        cache = self.__dict__.setdefault("_others", {})
        if kind not in cache:
            try:
                cache[kind] = DataSession(self.doc, kind)
            except StudioError:
                cache[kind] = None
        return cache[kind]

    def _describe_entry(self) -> None:
        from ..edit import describe as D
        if self.current is None or self.s.blocks.get(self.current) is None:
            return
        md = self.s.md
        if self.kind == "units":
            self.details.safe(D.unit, md, self.s, self.current)
        elif self.kind == "buildings":
            self.details.safe(D.building, md, self.s, self.current)
        else:
            self.details.safe(D.character, md, self.s, self.current)

    def _describe_line(self, key: str, value: str) -> bool:
        """Show what a line's value names, if it names something."""
        from ..edit import describe as D
        md = self.s.md
        first = value.split(",")[0].strip()
        word = value.split()[0] if value.split() else ""
        if key in ("soldier", "officer") and first:
            self.details.safe(D.model, md, first)
        elif key == "armour_ug_models" and first:
            self.details.safe(D.model, md, first)
        elif key == "Affects" and word and self._other("traits") is not None:
            self.details.safe(D.character, md, self._other("traits"), f"Trait {word}")
        elif key == "AcquireAncillary" and word and self._other("ancillaries") is not None:
            self.details.safe(D.character, md, self._other("ancillaries"), f"Ancillary {word}")
        elif key == "Image" and word:
            self.details.safe(D.picture, md, f"ui/ancillaries/{word}", md.where(f"ui/ancillaries/{word}") or "")
        elif key == "AntiTraits" and first:
            self.details.safe(D.character, md, self.s, f"Trait {first}")
        elif key == "ExcludedAncillaries" and first:
            self.details.safe(D.character, md, self.s, f"Ancillary {first}")
        else:
            return False
        return True

    def _describe_unit(self, name: str) -> None:
        from ..edit import describe as D
        us = self._other("units")
        if us is not None and name and us.blocks.get(name) is not None:
            self.details.safe(D.unit, self.s.md, us, name)

    def _check(self) -> None:
        self.problems.clear()
        if self.current is None:
            return
        try:
            found = self.s.problems(self.current)
        except Exception as exc:                 # a check that trips over odd text shouldn't stop editing
            found = [f"Note: a check couldn't finish ({exc})."]
        if not found:
            it = QListWidgetItem("No problems found.")
            it.setForeground(QColor(30, 120, 30))
            self.problems.addItem(it)
        for p in found:
            it = QListWidgetItem(p)
            it.setForeground(QColor(110, 110, 110) if p.startswith("Note:") else QColor(170, 20, 20))
            self.problems.addItem(it)

    def _show_field(self, row: int) -> None:
        while self.parts_form.count():
            w = self.parts_form.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self.parts_edits = []
        self.parts_apply.hide()
        self.help.setText("")
        if self.current is None or row < 0 or self.table.item(row, 0) is None:
            return
        key = self.table.item(row, 0).text()
        if not self._busy:
            val = self.table.item(row, 1).text() if self.table.item(row, 1) else ""
            if not self._describe_line(key, val):
                self._describe_entry()
        f = fields_for(self.s, self.current).get(key)
        if f is None:
            self.help.setText(f"{key}: not a line the Studio knows; it's kept as it is.")
            return
        self.help.setText(f"<b>{key}</b>: {f.help}" + (f" One of: {', '.join(f.choices)}." if f.choices else ""))
        if not f.parts:
            return
        vals = parts_of(self.table.item(row, 1).text())
        labels = list(f.parts)
        if key.startswith("stat_") and len(vals) == 12 and len(labels) >= 12:
            labels = labels[:9] + ["shot set", "min. delay (ms)", "skeleton compensation"]
        n = max(len(vals), min(f.counts) if f.counts else len(vals))
        for i in range(n):
            e = QLineEdit(vals[i] if i < len(vals) else "")
            r, c = divmod(i, 2)
            self.parts_form.addWidget(QLabel(labels[i] if i < len(labels) and labels[i] else f"value {i + 1}"),
                                      r, c * 2)
            self.parts_form.addWidget(e, r, c * 2 + 1)
            self.parts_edits.append(e)
        self.parts_apply.setProperty("row", row)
        self.parts_apply.show()

    def _describe_level(self, it) -> None:
        from ..edit import describe as D
        if it is not None and self.current is not None and not self._busy:
            self.details.safe(D.level, self.s.md, self.s, self.current, it.text())

    def _fill_pools(self) -> None:
        if self.kind != "buildings":
            return
        self._busy, was = True, self._busy
        try:
            self.pools.setRowCount(0)
            it = self.levels.currentItem()
            if self.current is None or it is None:
                return
            pools = self.s.pools(self.current, it.text())
            self.pools.setRowCount(len(pools))
            for r, p in enumerate(pools):
                for c, v in enumerate((p.unit, p.initial, p.per_turn, p.maximum, p.experience, p.requires)):
                    cell = QTableWidgetItem(v)
                    cell.setData(Qt.UserRole, p.at)
                    self.pools.setItem(r, c, cell)
            self.pools.resizeColumnToContents(0)
            self.filter_pools()
        finally:
            self._busy = was

    # -- edits -------------------------------------------------------------
    def _do(self, fn, *args, keep_tab: bool = True):
        try:
            out = fn(*args)
        except StudioError as exc:
            QMessageBox.warning(self, self.windowTitle(), str(exc))
            self._show()
            return None
        self._after()
        return out

    def _after(self, refill: bool = False) -> None:
        if refill or self.s.blocks.get(self.current or "") is None:
            self._fill_list()
        else:
            self._show()
        self._update_buttons()

    def _update_buttons(self) -> None:
        self.undo_btn.setEnabled(self.s.can_undo())
        self.redo_btn.setEnabled(self.s.can_redo())
        self.status.setText("Unsaved changes." if self.s.unsaved() else "")

    def _cell_edited(self, item) -> None:
        if self._busy or self.current is None or item.column() == 2:
            return
        row = item.row()
        at = self.table.item(row, 0).data(Qt.UserRole)
        key = self.table.item(row, 0).text().strip()
        value = self.table.item(row, 1).text().strip() if self.table.item(row, 1) else ""
        if not key:
            QMessageBox.warning(self, self.windowTitle(), "A line needs a key; use Remove line to drop it.")
            self._show()
            return
        self._do(self.s.set_value, self.current, at, value, key)

    def _apply_parts(self) -> None:
        row = self.parts_apply.property("row")
        if row is None or self.current is None:
            return
        at = self.table.item(row, 0).data(Qt.UserRole)
        vals = [e.text().strip() for e in self.parts_edits]
        while vals and not vals[-1]:
            vals.pop()
        self._do(self.s.set_value, self.current, at, ", ".join(vals))
        self.table.setCurrentCell(row, 1)

    def add_line(self) -> None:
        key = self.add_key.currentText().strip()
        if not key or self.current is None:
            return
        row = self.table.currentRow()
        after = self.table.item(row, 0).data(Qt.UserRole) if row >= 0 and self.table.item(row, 0) else None
        if self._do(self.s.add_line, self.current, key, "", after) is not None:
            self.tabs.setCurrentIndex(0)

    def remove_line(self) -> None:
        row = self.table.currentRow()
        if row < 0 or self.current is None:
            return
        self._do(self.s.remove_line, self.current, self.table.item(row, 0).data(Qt.UserRole))

    def _apply_text(self) -> None:
        if self.current is None:
            return
        new = self._do(self.s.set_block_text, self.current, self.text.toPlainText())
        if new is not None and new != self.current:
            self.select(new)

    def _string_edited(self, item) -> None:
        if self._busy or item.column() != 1:
            return
        key = self.strings.item(item.row(), 0).text()
        self._do(self.s.set_string, key, item.text())

    def _apply_owners(self) -> None:
        if self.current is None:
            return
        chosen = [self.owners.item(i).text() for i in range(self.owners.count())
                  if self.owners.item(i).checkState() == Qt.Checked]
        if not chosen:
            QMessageBox.warning(self, "Owners", "Pick at least one owner.")
            return
        own = [ln for ln in self.s.lines(self.current) if ln.key == "ownership"]
        if own:
            self._do(self.s.set_value, self.current, own[0].at, ", ".join(chosen))
        else:
            at = self._do(self.s.add_line, self.current, "ownership", ", ".join(chosen))
            if at is None:
                return

    def filter_pools(self, *_a) -> None:
        """Hide the recruit lines that don't fit the two filters; the file isn't touched."""
        from ...campaign.requires import can_have
        word, faction = self.pool_find.text().strip().lower(), self.pool_faction.currentData()
        if faction and not hasattr(self, "_culture_of"):
            from ...formats.moddata import parse_edb_grammar
            self._culture_of = self.s.md.faction_info()
            self._aliases = parse_edb_grammar("\n".join(self.s.text.lines)).alias_requires
        n, shown = self.pools.rowCount(), 0
        for r in range(n):
            unit, needs = self.pools.item(r, 0), self.pools.item(r, 5)
            ok = word in (unit.text().lower() if unit else "")
            if ok and faction and needs is not None:
                ok = can_have(needs.text(), faction, self._culture_of.get(faction, ("", ""))[0], self._aliases)
            self.pools.setRowHidden(r, not ok)
            shown += ok
        self.pool_count.setText(f"{shown} of {n}" if word or faction else "")

    def write_effects(self) -> None:
        if self.current is None:
            return
        got = self._do(self.s.write_effects, self.current)
        if got == []:
            self.status.setText("The effects text already fits its effects.")

    def _pool_edited(self, item) -> None:
        if self._busy or self.current is None:
            return
        r = item.row()
        vals = [self.pools.item(r, c).text().strip() if self.pools.item(r, c) else "" for c in range(6)]
        at = self.pools.item(r, 0).data(Qt.UserRole)
        self._do(self.s.set_pool, self.current, Pool(at, *vals))

    def add_pool(self) -> None:
        it = self.levels.currentItem() if self.kind == "buildings" else None
        unit = self.pool_unit.currentText().strip()
        if self.current is None or it is None or not unit:
            return
        self._do(self.s.add_pool, self.current, it.text(), Pool(0, unit, "1", "0.5", "4", "0", ""))

    def remove_pool(self) -> None:
        r = self.pools.currentRow()
        if self.current is None or r < 0:
            return
        vals = [self.pools.item(r, c).text() for c in range(6)]
        self._do(self.s.remove_pool, self.current, Pool(self.pools.item(r, 0).data(Qt.UserRole), *vals))

    def _find_uses(self) -> None:
        self.uses.clear()
        if self.current is None:
            return
        found = self.s.uses(self.current)
        if not found:
            self.uses.addItem("Not used anywhere else in the mod's data files.")
        for rel, line, text in found:
            self.uses.addItem(f"{rel}:{line}   {text}")

    # -- whole entries -----------------------------------------------------
    def _ask(self, title: str, prompt: str, text: str = "") -> Optional[str]:
        got, ok = QInputDialog.getText(self, title, prompt, text=text)
        return got.strip() if ok and got.strip() else None

    def new(self) -> None:
        word = None
        if self.kind in ("traits", "ancillaries"):
            choices = [KINDS[self.kind].heads[0], "Trigger"]
            word, ok = QInputDialog.getItem(self, "New", "What kind?", choices, 0, False)
            if not ok:
                return
        name = self._ask("New", "Its name:")
        if name:
            new = self._do(self.s.new_entry, name, word)
            if new:
                self.select(new)

    def duplicate(self) -> None:
        if self.current is None:
            return
        name = self._ask("Duplicate", f"A copy of {self.current}, called:", self.s.short(self.current) + "_2")
        if name:
            new = self._do(self.s.duplicate, self.current, name)
            if new:
                self.select(new)

    def rename(self) -> None:
        if self.current is None:
            return
        name = self._ask("Rename", f"New name for {self.current}:", self.s.short(self.current))
        if name and name != self.s.short(self.current):
            new = self._do(self.s.rename, self.current, name)
            if new:
                self.select(new)
                self.tabs.setCurrentIndex(self.tabs.count() - 1)
                self._find_uses_of_old(name)

    def _find_uses_of_old(self, _new: str) -> None:
        self.uses.clear()
        self.uses.addItem("Press the button above to see where the old name is still used.")

    def delete(self) -> None:
        if self.current is None:
            return
        if QMessageBox.question(self, "Delete", f"Delete {self.current}? (Undo brings it back.)") \
                != QMessageBox.Yes:
            return
        row = self.list.currentRow()
        self._do(self.s.delete, self.current)
        self.current = None
        self._fill_list()
        if self.list.count():
            self.list.setCurrentRow(min(row, self.list.count() - 1))

    # -- undo and saving ---------------------------------------------------
    def undo(self) -> None:
        if self.s.undo():
            self._after(refill=True)

    def redo(self) -> None:
        if self.s.redo():
            self._after(refill=True)

    def save(self) -> None:
        plan = self.s.plan()
        if plan.empty():
            QMessageBox.information(self, "Save", "Nothing has changed.")
            return
        notes = []
        if self.current:
            bad = [p for p in self.s.problems(self.current) if not p.startswith("Note:")]
            if bad:
                notes.append(f"{self.current} still has {len(bad)} problem(s); see the checks.")
        self.window_.review_plan(plan, (), notes, f"Save {KINDS[self.kind].label.lower()}",
                                 on_done=lambda _entry: (self.s.saved(), self._update_buttons()))

    def reject(self) -> None:          # Esc: the same question as closing
        self.close()

    def closeEvent(self, ev) -> None:
        if self.s.unsaved():
            r = QMessageBox.question(self, "Close", "Close without saving these changes?",
                                     QMessageBox.Yes | QMessageBox.No)
            if r != QMessageBox.Yes:
                ev.ignore()
                return
        super().closeEvent(ev)
