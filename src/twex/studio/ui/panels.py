"""The browser tabs (Provinces, Problems, History) and the province
inspector."""
from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QComboBox, QFormLayout, QHeaderView, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QPushButton,
                               QSpinBox, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
                               QTextEdit)

from ..edit import linediff, paint
from ..edit.mapdoc import MapDoc, StudioError
from .painting import swatch

LEVELS = ("village", "town", "large_town", "city", "large_city", "huge_city")


class ProvincesPanel(QWidget):
    chosen = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find a province, settlement or owner...")
        self.find.textChanged.connect(self._filter)
        lay.addWidget(self.find)
        self.list = QListWidget()
        self.list.itemActivated.connect(self._pick)
        self.list.itemClicked.connect(self._pick)
        self.list.currentItemChanged.connect(lambda item, _old: self._pick(item))
        lay.addWidget(self.list, 1)
        self.count = QLabel("")
        lay.addWidget(self.count)
        self.doc: Optional[MapDoc] = None

    def set_doc(self, doc: Optional[MapDoc]) -> None:
        self.doc = doc
        self.refresh()

    def refresh(self) -> None:
        with QSignalBlocker(self.list):
            self._refresh()

    def _refresh(self) -> None:
        self.list.clear()
        if not self.doc:
            self.count.setText("")
            return
        for r in self.doc.provinces():
            owner = self.doc.owner(r.name) or "-"
            text = f"{self.doc.label(r.name)}  -  {self.doc.label(r.settlement)}  ({owner})"
            it = QListWidgetItem(swatch(r.rgb), text)
            it.setData(Qt.UserRole, r.name)
            it.setToolTip(f"{r.name} / {r.settlement}, colour {r.rgb[0]} {r.rgb[1]} {r.rgb[2]}")
            self.list.addItem(it)
        self._filter(self.find.text())

    def _filter(self, text: str) -> None:
        t = text.strip().lower()
        shown = 0
        for i in range(self.list.count()):
            it = self.list.item(i)
            hide = bool(t) and t not in it.text().lower() and t not in it.data(Qt.UserRole).lower()
            it.setHidden(hide)
            shown += not hide
        self.count.setText(f"{shown} of {self.list.count()} provinces")

    def select(self, name: Optional[str]) -> None:
        for i in range(self.list.count()):
            it = self.list.item(i)
            if it.data(Qt.UserRole) == name:
                if it.isHidden():
                    self.find.clear()
                self.list.blockSignals(True)
                self.list.setCurrentItem(it)
                self.list.scrollToItem(it)
                self.list.blockSignals(False)
                return
        self.list.blockSignals(True)
        self.list.clearSelection()
        self.list.setCurrentRow(-1)
        self.list.blockSignals(False)

    def _pick(self, it: QListWidgetItem) -> None:
        if it is not None:
            self.chosen.emit(it.data(Qt.UserRole))


class ProblemsPanel(QWidget):
    """Check map results grouped by rule, and warnings from strokes.
    Double-click a finding to go to its tile."""
    jump = Signal(int, int)
    check_wanted = Signal()
    fix_wanted = Signal(str)
    fix_all_wanted = Signal()

    SEV_COLOUR = {"fatal": QColor(230, 90, 80), "warn": QColor(230, 170, 60),
                  "note": QColor(140, 160, 190)}

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        self.summary = QLabel("Check map looks over the whole map and campaign file.")
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Problem", "Where"])
        self.tree.itemDoubleClicked.connect(self._go)
        self.tree.currentItemChanged.connect(self._selected)
        lay.addWidget(self.tree, 1)
        self.fix_note = QLabel("")
        self.fix_note.setWordWrap(True)
        lay.addWidget(self.fix_note)
        row = QHBoxLayout()
        self.check_btn = QPushButton("Check map")
        self.check_btn.clicked.connect(self.check_wanted)
        self.fix_btn = QPushButton("Fix these...")
        self.fix_btn.setEnabled(False)
        self.fix_btn.clicked.connect(self._fix)
        self.fix_all_btn = QPushButton("Fix everything...")
        self.fix_all_btn.setToolTip("Every automatic fix that has something to do, as one undo step.")
        self.fix_all_btn.clicked.connect(self.fix_all_wanted.emit)
        self.clear_btn = QPushButton("Clear stroke warnings")
        self.clear_btn.clicked.connect(self._clear_strokes)
        row.addWidget(self.check_btn)
        row.addWidget(self.fix_btn)
        row.addWidget(self.fix_all_btn)
        row.addStretch(1)
        row.addWidget(self.clear_btn)
        lay.addLayout(row)
        self.strokes = QTreeWidgetItem(["After strokes", ""])
        self.tree.addTopLevelItem(self.strokes)
        self.strokes.setHidden(True)
        hdr = self.tree.header()
        hdr.setStretchLastSection(False)
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self._fix_code = ""

    def _item(self, parent, message, tile, file="", line=0, sev="warn") -> QTreeWidgetItem:
        where = f"{tile[0]},{tile[1]}" if tile else (f"{file.split('/')[-1]}:{line}" if line else
                                                     file.split("/")[-1])
        it = QTreeWidgetItem(parent, [message, where])
        it.setToolTip(0, message + (f"\n{file}" + (f" line {line}" if line else "") if file else ""))
        it.setForeground(0, self.SEV_COLOUR.get(sev, QColor(200, 200, 200)))
        it.setData(0, Qt.UserRole, tile)
        it.setData(1, Qt.UserRole, (file, line))
        return it

    def add(self, label: str, warnings: List[paint.Warning]) -> None:
        self.strokes.setHidden(False)
        for w in reversed(warnings):
            it = self._item(None, w.message, w.tile)
            it.setToolTip(0, f"After: {label}\n{w.message}")
            self.strokes.insertChild(0, it)
        self.strokes.setText(0, f"After strokes ({self.strokes.childCount()})")
        self.strokes.setExpanded(True)
        self.tree.resizeColumnToContents(1)

    def _clear_strokes(self) -> None:
        self.strokes.takeChildren()
        self.strokes.setHidden(True)

    def show_report(self, report, rules_mod, fixes_mod, doc) -> None:
        # remove old rule groups, keep the stroke group
        for i in range(self.tree.topLevelItemCount() - 1, -1, -1):
            it = self.tree.topLevelItem(i)
            if it is not self.strokes:
                self.tree.takeTopLevelItem(i)
        groups = {}
        for f in report.findings:
            groups.setdefault(f.rule, []).append(f)
        order = {"fatal": 0, "warn": 1, "note": 2}
        for code, items in sorted(groups.items(), key=lambda kv: (min(order[f.severity] for f in kv[1]), kv[0])):
            info = rules_mod.rule_info(code)
            sev = min((f.severity for f in items), key=lambda s: order[s])
            top = QTreeWidgetItem([f"{info.label if info else code}  ({len(items)})", sev])
            top.setForeground(0, self.SEV_COLOUR[sev])
            fix = info.fix if info else ""
            top.setData(0, Qt.UserRole + 1, fix)
            for f in items:
                self._item(top, f.message, f.tile, f.file, f.line, f.severity)
            self.tree.addTopLevelItem(top)
            top.setExpanded(sev == "fatal" and len(items) <= 30)
        for code, err in report.failed.items():
            QTreeWidgetItem(self.tree, [f"The {code} check itself failed: {err}", ""])
        took = sum(report.seconds.values())
        self.summary.setText(f"<b>{report.summary()}</b> - checked in {took:.1f}s. "
                             f"Fatal problems crash the game or lose things; double-click to go there.")
        self.tree.resizeColumnToContents(1)

    def count(self) -> int:
        return self.strokes.childCount()

    def _selected(self, it, _old) -> None:
        while it is not None and it.parent() is not None:
            it = it.parent()
        code = it.data(0, Qt.UserRole + 1) if it is not None else ""
        self._fix_code = code or ""
        self.fix_btn.setEnabled(bool(code))
        if code:
            from ..check.fixes import FIXES
            self.fix_note.setText(f"Fix: {FIXES[code].explain}")
        else:
            self.fix_note.setText("")

    def _fix(self) -> None:
        if self._fix_code:
            self.fix_wanted.emit(self._fix_code)

    def _go(self, it: QTreeWidgetItem, _col: int) -> None:
        t = it.data(0, Qt.UserRole)
        if t:
            self.jump.emit(int(t[0]), int(t[1]))
            return
        where = it.data(1, Qt.UserRole)
        if where and where[0]:
            file, line = where
            QMessageBox.information(self, "Where", f"{file}" + (f", line {line}" if line else ""))


class UndoStepsPanel(QWidget):
    """This session's undo steps, newest first, and what redo would bring back."""

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addWidget(QLabel("What Undo takes back, newest first. Nothing here is saved until "
                             "Review and save."))
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Step"])
        self.tree.setRootIsDecorated(False)
        lay.addWidget(self.tree, 1)
        row = QHBoxLayout()
        self.undo_btn = QPushButton("Undo")
        self.redo_btn = QPushButton("Redo")
        row.addStretch(1)
        row.addWidget(self.undo_btn)
        row.addWidget(self.redo_btn)
        lay.addLayout(row)

    def show_steps(self, doc) -> None:
        self.tree.clear()
        if doc is None:
            self.undo_btn.setEnabled(False)
            self.redo_btn.setEnabled(False)
            return
        undo, redo = doc.history_labels()
        for label in reversed(redo):
            it = QTreeWidgetItem([f"(undone) {label}"])
            it.setForeground(0, self.palette().mid())
            self.tree.addTopLevelItem(it)
        for label in reversed(undo):
            self.tree.addTopLevelItem(QTreeWidgetItem([label]))
        self.undo_btn.setEnabled(bool(undo))
        self.redo_btn.setEnabled(bool(redo))


class HistoryPanel(QWidget):
    undo_wanted = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addWidget(QLabel("Saves made with M2EX Studio in this mod, newest first."))
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Save", "When", "Files"])
        self.tree.setRootIsDecorated(True)
        lay.addWidget(self.tree, 1)
        row = QHBoxLayout()
        self.undo_btn = QPushButton("Undo selected save...")
        self.undo_btn.clicked.connect(self._undo)
        row.addStretch(1)
        row.addWidget(self.undo_btn)
        lay.addLayout(row)

    def show_entries(self, entries: List[dict]) -> None:
        self.tree.clear()
        for e in entries:
            it = QTreeWidgetItem([f"{e['number']}. {e['label']}", e.get("time", ""), str(len(e["files"]))])
            it.setData(0, Qt.UserRole, e["id"])
            for f in e["files"]:
                QTreeWidgetItem(it, [f"{f['action']}  {f['rel']}", "", f.get("why", "")])
            self.tree.addTopLevelItem(it)
        self.tree.resizeColumnToContents(0)

    def _undo(self) -> None:
        it = self.tree.currentItem()
        while it is not None and it.parent() is not None:
            it = it.parent()
        if it is None:
            QMessageBox.information(self, "Undo a save", "Select a save in the list first.")
            return
        self.undo_wanted.emit(it.data(0, Qt.UserRole))


class InspectorPanel(QWidget):
    """The selected province's record, names and starting settlement.
    Apply makes one undo step; Review and save writes it."""
    applied = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.doc: Optional[MapDoc] = None
        self.name: Optional[str] = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        self.title = QLabel("Click a province on the map (with painting off) or in the list.")
        self.title.setWordWrap(True)
        f = self.title.font()
        f.setBold(True)
        self.title.setFont(f)
        lay.addWidget(self.title)
        form = QFormLayout()
        self.shown = QLineEdit()
        self.settlement_shown = QLineEdit()
        self.creator = QComboBox()
        self.creator.setEditable(True)
        self.rebels = QLineEdit()
        self.legion = QLineEdit()
        self.legion.setPlaceholderText("(none)")
        self.resources = QLineEdit()
        self.triumph = QSpinBox()
        self.triumph.setRange(0, 100)
        self.farming = QSpinBox()
        self.farming.setRange(0, 20)
        self.religions = QLineEdit()
        self.religions.setToolTip("name percent name percent ...")
        self.owner = QComboBox()
        self.level = QComboBox()
        self.level.setEditable(True)
        self.level.addItems(LEVELS)
        self.colour = QLabel("")
        self.markers = QLabel("")
        form.addRow("Province name", self.shown)
        form.addRow("Settlement name", self.settlement_shown)
        form.addRow("Colour", self.colour)
        form.addRow("Starting owner", self.owner)
        form.addRow("Settlement level", self.level)
        form.addRow("Creator faction", self.creator)
        form.addRow("Rebels", self.rebels)
        form.addRow("Legion", self.legion)
        form.addRow("Resources", self.resources)
        form.addRow("Triumph value", self.triumph)
        form.addRow("Farming level", self.farming)
        form.addRow("Religions", self.religions)
        form.addRow("Markers", self.markers)
        lay.addLayout(form)
        row = QHBoxLayout()
        self.apply_btn = QPushButton("Apply changes")
        self.apply_btn.clicked.connect(self._apply)
        self.revert_btn = QPushButton("Revert")
        self.revert_btn.clicked.connect(lambda: self.show_province(self.name))
        row.addStretch(1)
        row.addWidget(self.revert_btn)
        row.addWidget(self.apply_btn)
        lay.addLayout(row)
        lay.addStretch(1)
        self._enable(False)

    def _enable(self, on: bool) -> None:
        for w in (self.shown, self.settlement_shown, self.creator, self.rebels, self.legion,
                  self.resources, self.triumph, self.farming, self.religions, self.owner,
                  self.level, self.apply_btn, self.revert_btn):
            w.setEnabled(on)

    def set_doc(self, doc: Optional[MapDoc]) -> None:
        self.doc = doc
        self.owner.clear()
        self.creator.clear()
        if doc and doc.strat:
            names = doc.strat.faction_names()
            self.owner.addItems(names)
            self.creator.addItems(names)
        self.show_province(None)

    def show_province(self, name: Optional[str]) -> None:
        d = self.doc
        r = d.region_named.get(name) if d and name else None
        self.name = r.name if r else None
        self._enable(r is not None)
        if r is None:
            self.title.setText("Click a province on the map (with painting off) or in the list.")
            for w in (self.shown, self.settlement_shown, self.rebels, self.legion,
                      self.resources, self.religions):
                w.clear()
            self.colour.clear()
            self.markers.clear()
            for cb in (self.owner, self.creator, self.level):
                cb.setCurrentIndex(-1)              # nothing chosen: show nothing
            return
        self.title.setText(f"{d.label(r.name)}   ({r.name})")
        self.shown.setText(d.names.get(r.name) or "")
        self.settlement_shown.setText(d.names.get(r.settlement) or "")
        self.colour.setText("%d %d %d" % r.rgb)
        self.colour.setStyleSheet("QLabel { background: rgb(%d,%d,%d); color: %s; padding: 2px; }"
                                  % (*r.rgb, "white" if sum(r.rgb) < 380 else "black"))
        self.creator.setCurrentText(r.creator)
        self.rebels.setText(r.rebels)
        self.legion.setText(r.legion or "")
        self.resources.setText(", ".join(r.resources))
        self.triumph.setValue(r.triumph)
        self.farming.setValue(r.farming)
        self.religions.setText(" ".join(f"{n} {p}" for n, p in r.religions))
        s = d.strat.settlement(r.name) if d.strat else None
        self.owner.setEnabled(s is not None)
        self.level.setEnabled(s is not None)
        if s:
            self.owner.setCurrentText(s.faction)
            self.level.setCurrentText(s.level)
        sp = d.marker_of(r.name, "settlement")
        pp = d.marker_of(r.name, "port")
        bits = [f"settlement at {sp[0]},{sp[1]}" if sp else "no settlement pixel"]
        if pp:
            bits.append(f"port at {pp[0]},{pp[1]}")
        self.markers.setText("; ".join(bits))

    def _apply(self) -> None:
        d, name = self.doc, self.name
        if not d or not name:
            return
        r = d.region_named[name]
        try:
            rel = []
            words = self.religions.text().split()
            for i in range(0, len(words) - 1, 2):
                rel.append((words[i], int(words[i + 1])))
            if len(words) % 2:
                raise StudioError("Religions are pairs: a religion and its percentage.")
        except ValueError:
            QMessageBox.warning(self, "Province", "Each religion needs a whole-number percentage.")
            return
        except StudioError as exc:
            QMessageBox.warning(self, "Province", str(exc))
            return
        texts = ["regions", "names"] + (["strat"] if d.strat else [])
        try:
            with d.step(f"edit {d.label(name)}"):
                with d.edit_text(*texts):
                    rf = d.regions_file
                    for field, value in (("creator", self.creator.currentText().strip()),
                                         ("rebels", self.rebels.text().strip()),
                                         ("legion", self.legion.text().strip() or None),
                                         ("resources", self.resources.text()),
                                         ("triumph", self.triumph.value()),
                                         ("farming", self.farming.value()),
                                         ("religions", rel)):
                        cur = getattr(rf.get(name), field)
                        if field == "resources":
                            value = [v.strip() for v in value.split(",") if v.strip()]
                        if cur != value:
                            rf.set_field(name, field, value)
                    for key, text in ((name, self.shown.text().strip()),
                                      (r.settlement, self.settlement_shown.text().strip())):
                        if text and text != (d.names.get(key) or ""):
                            d.names.set(key, text)
                    s = d.strat.settlement(name) if d.strat else None
                    if s:
                        if self.owner.currentText() and self.owner.currentText() != s.faction:
                            d.strat.set_owner(name, self.owner.currentText())
                        lvl = self.level.currentText().strip()
                        if lvl and lvl != d.strat.settlement(name).level:
                            d.strat.set_settlement_field(name, "level", lvl)
        except (StudioError, KeyError, ValueError) as exc:
            QMessageBox.warning(self, "Province", str(exc))
            return
        self.show_province(name)
        self.applied.emit(name)


class SaveReview(QWidget):
    """Body of the review dialog: the plan's files."""

    def __init__(self, plan, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(QLabel(f"<b>{plan.summary()}</b> in {plan.root}"))
        tree = QTreeWidget()
        tree.setHeaderLabels(["File", "Change", "Why"])
        tree.setRootIsDecorated(False)
        self.lines = {}
        for c in plan.changes:
            size = f"{c.size / 1024:,.0f} KB" if c.data is not None else ""
            QTreeWidgetItem(tree, [c.rel, f"{c.action} {size}".strip(), c.why])
            self.lines[c.rel] = "\n".join(linediff.text(linediff.of_change(plan.root, c), "")) \
                or "No line changes to show."
        for i in range(3):
            tree.resizeColumnToContents(i)
        lay.addWidget(tree, 1)
        # the exact lines the selected file gains and loses
        self.diff = QTextEdit()
        self.diff.setReadOnly(True)
        self.diff.setLineWrapMode(QTextEdit.NoWrap)
        self.diff.setFontFamily("monospace")
        lay.addWidget(self.diff, 1)
        tree.currentItemChanged.connect(
            lambda item, _old: self.diff.setPlainText(self.lines.get(item.text(0), "") if item else ""))
        self.tree = tree
        if tree.topLevelItemCount():
            tree.setCurrentItem(tree.topLevelItem(0))
        lay.addWidget(QLabel("Every file replaced is copied into the mod's .twex/history "
                             "folder first; the History tab can put it back."))
