"""The Forge's system on the Studio rail: Inbox, Board, Factions,
Validation, Changesets and Handoff."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QFileSystemWatcher, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QPlainTextEdit, QPushButton, QSpinBox, QSplitter,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from ...edit.mapdoc import StudioError
from . import handoff, inbox, mapchange, native, snapshot
from .workspace import (AREAS, CHECKS, OUTCOMES, PRIORITIES, STATUSES, ForgeError, Validation, WorkItem,
                        Workspace)

FAILURES = (ForgeError, StudioError, OSError, ValueError)


def _label(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setWordWrap(True)
    return lab


def _tree(headers) -> QTreeWidget:
    t = QTreeWidget()
    t.setHeaderLabels(headers)
    t.setRootIsDecorated(False)
    t.setAlternatingRowColors(True)
    t.setUniformRowHeights(True)
    return t


class ForgePlugin:
    def __init__(self, ctx):
        self.ctx = ctx
        dd = ctx.data_dir
        try:
            self.ws = Workspace.open(None if dd is None else dd / "workspace.json")
        except ForgeError as exc:
            # keep the bad file for the user to look at; start an empty one in memory
            ctx.message(str(exc), 15000)
            self.ws = Workspace(path=None)
        self.inbox_dir = None if dd is None else inbox.folder(dd)
        self.board = BoardPage(self)
        self.factions = FactionsPage(self)
        self.validation = ValidationPage(self)
        self.changesets = ChangesetsPage(self)
        self.handoff = HandoffPage(self)
        self.inbox = InboxPage(self)
        ctx.add_system("forge", "Forge", tip="DLVA Forge: what Codex sends from the Forge, the work board, "
                                             "factions, validation, changesets and handoffs (plugin)")
        ctx.add_part("forge", "inbox", "Inbox", self.inbox)
        ctx.add_part("forge", "board", "Board", self.board)
        ctx.add_part("forge", "factions", "Factions", self.factions)
        ctx.add_part("forge", "validation", "Validation", self.validation)
        ctx.add_part("forge", "changesets", "Changesets", self.changesets)
        ctx.add_part("forge", "handoff", "Handoff", self.handoff)
        ctx.on_selection(self._selection)
        ctx.on_doc(self._doc)
        self.inbox.refresh()

    def _doc(self, _doc) -> None:
        self._selection(self.ctx.selection())
        self.inbox.refresh()

    def fail(self, exc: Exception) -> None:
        self.ctx.error(str(exc))

    def changed(self) -> None:
        self.inbox.show_received()
        self.board.refresh()
        self.validation.refresh()
        self.factions.refresh()

    def _selection(self, info) -> None:
        self.board.selection_changed(info)
        self.factions.selection_changed(info)


# ---------------------------------------------------------------------------
class BoardPage(QWidget):
    def __init__(self, forge: ForgePlugin):
        super().__init__()
        self.forge = forge
        self.loaded: Optional[WorkItem] = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        self.where = _label("")
        lay.addWidget(self.where)
        top = QHBoxLayout()
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find an item")
        self.area = QComboBox()
        self.status = QComboBox()
        self.status.addItem("Open", "open")
        self.status.addItem("All", "")
        for s in STATUSES:
            self.status.addItem(s, s)
        imp = QPushButton("Import snapshot...")
        imp.setToolTip("Bring in a hosted Forge snapshot (handoffs/forge/snapshot.json). It is read only "
                       "and dated; your changes here are kept.")
        imp.clicked.connect(self.import_snapshot)
        top.addWidget(self.find, 1)
        top.addWidget(self.area)
        top.addWidget(self.status)
        top.addWidget(imp)
        lay.addLayout(top)
        split = QSplitter(Qt.Vertical)
        self.tree = _tree(["Item", "Area", "Status", "Priority", "Rev", "From"])
        self.tree.currentItemChanged.connect(self._picked)
        split.addWidget(self.tree)
        form_w = QWidget()
        form = QFormLayout(form_w)
        form.setContentsMargins(0, 4, 0, 0)
        self.f_id = QLineEdit()
        self.f_title = QLineEdit()
        self.f_area = QComboBox()
        self.f_area.setEditable(True)
        self.f_area.addItems(AREAS)
        self.f_status = QComboBox()
        self.f_status.addItems(STATUSES)
        self.f_priority = QComboBox()
        self.f_priority.addItems(PRIORITIES)
        self.f_baseline = QLineEdit()
        self.f_baseline.setPlaceholderText("40-character source commit (optional)")
        self.f_notes = QPlainTextEdit()
        self.f_notes.setMaximumHeight(90)
        self.f_sel = QListWidget()
        self.f_sel.setMaximumHeight(70)
        form.addRow("Id", self.f_id)
        form.addRow("Title", self.f_title)
        form.addRow("Area", self.f_area)
        form.addRow("Status", self.f_status)
        form.addRow("Priority", self.f_priority)
        form.addRow("Baseline", self.f_baseline)
        form.addRow("Notes", self.f_notes)
        form.addRow("Selections", self.f_sel)
        btns = QHBoxLayout()
        self.b_new = QPushButton("New")
        self.b_new.clicked.connect(lambda: self.load(None))
        self.b_attach = QPushButton("Attach selection")
        self.b_attach.setToolTip("Keep the Studio's current selection with this item.")
        self.b_attach.clicked.connect(self.attach)
        self.b_detach = QPushButton("Remove")
        self.b_detach.clicked.connect(self.detach)
        self.b_save = QPushButton("Save item")
        self.b_save.clicked.connect(self.save)
        for b in (self.b_new, self.b_attach, self.b_detach, self.b_save):
            btns.addWidget(b)
        form.addRow(btns)
        split.addWidget(form_w)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        lay.addWidget(split, 1)
        self.find.textChanged.connect(self.refresh)
        self.area.currentIndexChanged.connect(self.refresh)
        self.status.currentIndexChanged.connect(self.refresh)
        self.selections: list = []
        self.load(None)
        self.refresh()

    def refresh(self) -> None:
        ws = self.forge.ws
        snap = ws.snapshot.get("exported_at_utc")
        self.where.setText(
            (f"Hosted Forge snapshot exported {snap} (dated and advisory; not the live board). "
             if snap else "No hosted Forge snapshot imported; the board holds only items made here. ")
            + (f"Saved in {ws.path}." if ws.path else "Not saved to disk (no settings folder)."))
        areas = sorted({i.area for i in ws.items.values()} | set(AREAS))
        cur = self.area.currentData()
        self.area.blockSignals(True)
        self.area.clear()
        self.area.addItem("All areas", "")
        for a in areas:
            self.area.addItem(a, a)
        self.area.setCurrentIndex(max(0, self.area.findData(cur)))
        self.area.blockSignals(False)
        keep = self.loaded.id if self.loaded else None
        self.tree.blockSignals(True)
        self.tree.clear()
        for it in ws.query(self.find.text(), self.area.currentData() or "", self.status.currentData() or ""):
            row = QTreeWidgetItem([it.title and f"{it.id} - {it.title}" or it.id, it.area, it.status,
                                   it.priority, str(it.revision),
                                   "here" if it.source == "studio" else "snapshot"])
            row.setData(0, Qt.UserRole, it.id)
            self.tree.addTopLevelItem(row)
            if it.id == keep:
                self.tree.setCurrentItem(row)
        for c in range(1, 6):
            self.tree.resizeColumnToContents(c)
        self.tree.resizeColumnToContents(0)
        self.tree.setColumnWidth(0, min(self.tree.columnWidth(0), 240))
        self.tree.blockSignals(False)

    def _picked(self, cur, _prev) -> None:
        if cur is not None:
            self.load(self.forge.ws.items.get(cur.data(0, Qt.UserRole)))

    def load(self, it: Optional[WorkItem]) -> None:
        self.loaded = it
        self.f_id.setReadOnly(it is not None)
        self.f_id.setText(it.id if it else "")
        self.f_title.setText(it.title if it else "")
        self.f_area.setCurrentText(it.area if it else AREAS[0])
        self.f_status.setCurrentText(it.status if it else "Backlog")
        self.f_priority.setCurrentText(it.priority if it else "Normal")
        self.f_baseline.setText(it.baseline if it else "")
        self.f_notes.setPlainText(it.notes if it else "")
        self.selections = [dict(s) for s in it.selections] if it else []
        self._show_selections()
        self.b_save.setText("Save item" if it else "Add item")

    def _show_selections(self) -> None:
        self.f_sel.clear()
        for s in self.selections:
            sel = s.get("selection", {})
            self.f_sel.addItem(f"{sel.get('title', '?')}  ({s.get('mod', '?')}, {s.get('campaign', '')})")

    def selection_changed(self, info) -> None:
        self.b_attach.setEnabled(info is not None)

    def attach(self) -> None:
        c = self.forge.ctx.selection_context()
        if c is None:
            return
        if c not in self.selections:
            self.selections.append(c)
        self._show_selections()

    def detach(self) -> None:
        row = self.f_sel.currentRow()
        if 0 <= row < len(self.selections):
            self.selections.pop(row)
            self._show_selections()

    def save(self) -> None:
        old = self.loaded
        it = WorkItem(id=self.f_id.text().strip(), area=self.f_area.currentText().strip(),
                      status=self.f_status.currentText(), priority=self.f_priority.currentText(),
                      title=self.f_title.text().strip(), notes=self.f_notes.toPlainText().strip(),
                      baseline=self.f_baseline.text().strip(), selections=list(self.selections))
        try:
            saved = self.forge.ws.save_item(it, old.revision if old else None)
        except ForgeError as exc:
            self.forge.fail(exc)
            return
        self.loaded = saved
        self.forge.changed()
        self.load(saved)
        self.forge.ctx.message(f"Saved {saved.id} (revision {saved.revision}).")

    def import_snapshot(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Hosted Forge snapshot", "", "Forge snapshot (*.json)")
        if path:
            self.import_file(Path(path))

    def import_file(self, path: Path) -> Optional[dict]:
        try:
            got = snapshot.merge(self.forge.ws, snapshot.read(path), path.name)
        except FAILURES as exc:
            self.forge.fail(exc)
            return None
        self.forge.changed()
        kept = f"; kept {len(got['kept'])} item(s) changed here" if got["kept"] else ""
        self.forge.ctx.message(f"Snapshot: {got['added']} new item(s), {got['updated']} updated, "
                               f"{got['factions']} factions{kept}.", 12000)
        return got


# ---------------------------------------------------------------------------
class FactionsPage(QWidget):
    def __init__(self, forge: ForgePlugin):
        super().__init__()
        self.forge = forge
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.addWidget(_label("The faction registry's search index from the last hosted Forge snapshot. Years "
                             "are approximate. Research detail, sources and cautions are in the repository's "
                             "historical-registry; take native names and keys from the mod, not from here."))
        top = QHBoxLayout()
        self.find = QLineEdit()
        self.find.setPlaceholderText("Name or DLVA id (accents ignored)")
        self.region = QComboBox()
        self.year = QSpinBox()
        self.year.setRange(0, 2000)
        self.year.setSpecialValueText("Any year")
        self.owner = QPushButton("Selected owner")
        self.owner.setToolTip("Search for the faction holding the selected province.")
        self.owner.clicked.connect(self.use_owner)
        top.addWidget(self.find, 1)
        top.addWidget(self.region)
        top.addWidget(self.year)
        top.addWidget(self.owner)
        lay.addLayout(top)
        self.tree = _tree(["Id", "Name", "Region", "Kind", "Years", "Review"])
        lay.addWidget(self.tree, 1)
        self.count = QLabel()
        lay.addWidget(self.count)
        self.find.textChanged.connect(self.refresh)
        self.region.currentIndexChanged.connect(self.refresh)
        self.year.valueChanged.connect(self.refresh)
        self._owner: Optional[str] = None
        self.owner.setEnabled(False)
        self.refresh()

    def refresh(self) -> None:
        ws = self.forge.ws
        regions = sorted({r.get("region") or "" for r in ws.registry} - {""})
        cur = self.region.currentData()
        self.region.blockSignals(True)
        self.region.clear()
        self.region.addItem("All regions", "")
        for r in regions:
            self.region.addItem(r, r)
        self.region.setCurrentIndex(max(0, self.region.findData(cur)))
        self.region.blockSignals(False)
        found = ws.search_factions(self.find.text(), self.region.currentData() or "",
                                   self.year.value() or None)
        self.tree.clear()
        for r in found:
            years = f"{r.get('start_year', '?')}-{r.get('end_year', '?')}"
            self.tree.addTopLevelItem(QTreeWidgetItem([r.get("id", ""), r.get("name", ""), r.get("region", ""),
                                                       r.get("classification", ""), years,
                                                       r.get("review_status", "")]))
        self.tree.resizeColumnToContents(0)
        self.tree.resizeColumnToContents(1)
        total = len(ws.registry)
        self.count.setText(f"{len(found)} of {total} factions" if total else
                           "No registry yet: import a hosted Forge snapshot on the Board tab.")

    def selection_changed(self, info) -> None:
        doc = self.forge.ctx.doc
        self._owner = doc.owner(info.province) if doc is not None and info and info.province else None
        self.owner.setEnabled(bool(self._owner))
        self.owner.setToolTip(f"Search for {self._owner}" if self._owner else
                              "Select a province held by a faction first.")

    def use_owner(self) -> None:
        if self._owner:
            self.find.setText(self._owner.replace("_", " "))


# ---------------------------------------------------------------------------
class ValidationPage(QWidget):
    def __init__(self, forge: ForgePlugin):
        super().__init__()
        self.forge = forge
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.addWidget(_label("Results of tests someone ran, each on the exact commit tested. Recording a result "
                             "runs nothing, and a pass in one check says nothing about the others: an editor "
                             "check is not a compiled map, and a compiled map is not a campaign start."))
        self.tree = _tree(["Id", "Check", "Outcome", "Commit", "Item", "Evidence", "From"])
        lay.addWidget(self.tree, 1)
        form = QFormLayout()
        self.check = QComboBox()
        self.check.addItems(CHECKS)
        self.outcome = QComboBox()
        self.outcome.addItems(OUTCOMES)
        self.baseline = QLineEdit()
        self.baseline.setPlaceholderText("40-character commit that was tested")
        self.item = QComboBox()
        self.evidence = QLineEdit()
        self.evidence.setPlaceholderText("validation/... file, log or screenshot")
        self.notes = QLineEdit()
        form.addRow("Check", self.check)
        form.addRow("Outcome", self.outcome)
        form.addRow("Commit", self.baseline)
        form.addRow("Work item", self.item)
        form.addRow("Evidence", self.evidence)
        form.addRow("Notes", self.notes)
        lay.addLayout(form)
        rec = QPushButton("Record result")
        rec.clicked.connect(self.record)
        lay.addWidget(rec)
        self.refresh()

    def refresh(self) -> None:
        ws = self.forge.ws
        self.tree.clear()
        for v in reversed(ws.validations):
            self.tree.addTopLevelItem(QTreeWidgetItem([v.id, v.check, v.outcome, v.baseline[:12], v.item,
                                                       v.evidence, "here" if v.source == "studio" else "snapshot"]))
        cur = self.item.currentData()
        self.item.clear()
        self.item.addItem("(none)", "")
        for it in sorted(ws.items.values(), key=lambda i: i.id):
            if it.status != "Done":
                self.item.addItem(it.id, it.id)
        self.item.setCurrentIndex(max(0, self.item.findData(cur)))

    def record(self) -> None:
        v = Validation(id="", check=self.check.currentText(), outcome=self.outcome.currentText(),
                       evidence=self.evidence.text().strip(), baseline=self.baseline.text().strip(),
                       item=self.item.currentData() or "", notes=self.notes.text().strip())
        try:
            self.forge.ws.record(v)
        except ForgeError as exc:
            self.forge.fail(exc)
            return
        self.evidence.clear()
        self.notes.clear()
        self.forge.changed()
        self.forge.ctx.message(f"Recorded {v.id}: {v.check} {v.outcome}.")


# ---------------------------------------------------------------------------
class ChangesetsPage(QWidget):
    def __init__(self, forge: ForgePlugin):
        super().__init__()
        self.forge = forge
        self.pending = None                   # ("map", PixelPlan) or ("native", NativeChange)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.addWidget(_label(
            "<b>From the hosted Forge.</b> Open a native-file changeset (unit soldiers, health, morale, costs; "
            "campaign dates and treasuries) or a region-map changeset. It is checked as the Forge checks it and "
            "against the open mod's files; a map changeset becomes one undo step, a native one is written "
            "through the reviewed save (backup, History, undo a save)."))
        row = QHBoxLayout()
        op = QPushButton("Open a Forge changeset...")
        op.clicked.connect(self.open_dialog)
        self.apply_btn = QPushButton("Apply")
        self.apply_btn.clicked.connect(self.apply)
        self.rollback_btn = QPushButton("Roll back")
        self.rollback_btn.setToolTip("Put the native file back to the changeset's original, when the mod "
                                     "holds exactly the changeset's edited file.")
        self.rollback_btn.clicked.connect(lambda: self.apply(rollback=True))
        row.addWidget(op)
        row.addWidget(self.apply_btn)
        row.addWidget(self.rollback_btn)
        lay.addLayout(row)
        self.review = QPlainTextEdit()
        self.review.setReadOnly(True)
        lay.addWidget(self.review, 1)
        lay.addWidget(_label(
            "<b>To the hosted Forge.</b> Region pixels painted here and not yet saved, as a Forge map changeset "
            "(at most 1,000 pixels; the Forge's protections apply)."))
        ex = QFormLayout()
        self.baseline = QLineEdit()
        self.baseline.setPlaceholderText("40-character commit the map comes from")
        self.engine = QComboBox()
        self.engine.addItems(["M2EX", "M2TW"])
        ex.addRow("Source commit", self.baseline)
        ex.addRow("Engine", self.engine)
        lay.addLayout(ex)
        exb = QPushButton("Export painted region pixels...")
        exb.clicked.connect(self.export_dialog)
        lay.addWidget(exb)
        self._buttons()

    def _buttons(self) -> None:
        kind = self.pending[0] if self.pending else None
        self.apply_btn.setEnabled(kind is not None)
        self.rollback_btn.setEnabled(kind == "native")

    def open_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Forge changeset", "", "Forge changeset (*.json)")
        if path:
            self.open_file(Path(path))

    def open_file(self, path: Path) -> bool:
        self.pending = None
        try:
            if path.stat().st_size > 64 * 1024 * 1024:
                raise ForgeError("That file is over 64 MiB; it isn't a Forge changeset.")
            change = json.loads(path.read_text(encoding="utf-8"))
            schema = change.get("schema") if isinstance(change, dict) else None
            if schema == native.SCHEMA:
                self.pending = ("native", native.validate(change))
            elif schema == mapchange.SCHEMA:
                doc = self.forge.ctx.doc
                if doc is None:
                    raise ForgeError("Open the mod the map changeset is for first.")
                self.pending = ("map", mapchange.check_import(doc, change))
            else:
                raise ForgeError(f"{path.name} is not a Forge changeset ({native.SCHEMA} or {mapchange.SCHEMA}).")
        except FAILURES as exc:
            self.review.setPlainText(f"Refused: {exc}")
            self._buttons()
            return False
        self.review.setPlainText(self._describe())
        self._buttons()
        return True

    def _describe(self) -> str:
        kind, c = self.pending
        if kind == "native":
            lines = [f"Native-file changeset for {c.path} ({c.engine}), comparison commit {c.baseline} "
                     f"(given by the Forge user; not verified here).", ""]
            lines += [f"  {label}: {a} -> {b}" for label, a, b in c.fields] or ["  (no field changes)"]
            lines += ["", "Lines:"] + [f"  {n}: {a.strip()}  ->  {b.strip()}" for n, a, b in c.diff]
            return "\n".join(lines)
        lines = [f"Region-map changeset ({c.engine}), comparison commit {c.baseline} (given by the Forge "
                 f"user; not verified here). {len(c.idx)} pixel(s):", ""]
        lines += [f"  ({x}, {y}) {a} -> {b}" for x, y, a, b in c.rows[:300]]
        if len(c.rows) > 300:
            lines.append(f"  ... and {len(c.rows) - 300} more")
        return "\n".join(lines)

    def apply(self, rollback: bool = False) -> bool:
        if not self.pending:
            return False
        kind, c = self.pending
        ctx = self.forge.ctx
        try:
            if kind == "map":
                doc = ctx.doc
                if doc is None:
                    raise ForgeError("Open the mod first.")
                n = mapchange.apply_import(doc, c)
                ctx.message(f"Forge map changeset: {n} pixel(s) changed as one undo step. Review and save "
                            f"to write them.", 12000)
            else:
                doc = ctx.doc
                if doc is None:
                    raise ForgeError("Open the mod the changeset is for first.")
                target = doc.mod.root / c.path
                native.check_target(c, target.read_bytes() if target.is_file() else None, rollback)
                data = c.before if rollback else c.after
                what = "rolled back" if rollback else "applied"
                ctx.save_files(f"Forge changeset {what}: {Path(c.path).name}",
                               [(c.path, data, f"Forge native changeset {what}")])
                ctx.message(f"Forge changeset {what} to {c.path}; it can be undone in History.", 12000)
        except FAILURES as exc:
            self.forge.fail(exc)
            return False
        self.pending = None
        self.review.appendPlainText("\nDone." if kind == "map" else "\nWritten.")
        self._buttons()
        return True

    def export_dialog(self) -> None:
        doc = self.forge.ctx.doc
        if doc is None:
            self.forge.fail(ForgeError("Open a mod first."))
            return
        try:
            change = mapchange.export(doc, self.baseline.text().strip(), self.engine.currentText())
        except FAILURES as exc:
            self.forge.fail(exc)
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save the Forge map changeset",
                                              "map-changeset.json", "Forge changeset (*.json)")
        if path:
            Path(path).write_text(json.dumps(change, indent=1) + "\n", encoding="utf-8")
            self.forge.ctx.message(f"Exported {len(change['edits'])} pixel(s) as a Forge map changeset.")


# ---------------------------------------------------------------------------
class HandoffPage(QWidget):
    def __init__(self, forge: ForgePlugin):
        super().__init__()
        self.forge = forge
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.addWidget(_label("The handoff entry for the repository's coordination record and the short summary "
                             "for Ian to carry. Work items and results made here that the hosted Forge doesn't "
                             "have yet are listed for Codex to record. Nothing is sent anywhere."))
        form = QFormLayout()
        self.agent = QComboBox()
        self.agent.addItems(["Claude", "Codex", "Ian"])
        self.to = QComboBox()
        self.to.addItems(["Codex", "Claude", "Ian"])
        self.area = QLineEdit()
        self.status = QComboBox()
        self.status.addItems(handoff.STATUSES)
        self.status.setCurrentText("released-partial")
        self.baseline = QLineEdit()
        self.branch = QLineEdit()
        self.head = QLineEdit()
        self.changed_txt = QPlainTextEdit()
        self.changed_txt.setPlaceholderText("One changed file per line, with what changed")
        self.changed_txt.setMaximumHeight(70)
        self.checks = QPlainTextEdit()
        self.checks.setPlaceholderText("One check per line: command -> outcome, on the stated commit")
        self.checks.setMaximumHeight(60)
        self.not_verified = QLineEdit()
        self.issues = QLineEdit()
        self.next_step = QLineEdit()
        for label, w in (("From", self.agent), ("To", self.to), ("Area", self.area), ("Status", self.status),
                         ("Baseline", self.baseline), ("Branch", self.branch), ("Head", self.head),
                         ("Changed", self.changed_txt), ("Checks run", self.checks),
                         ("Not verified", self.not_verified), ("Open issues", self.issues),
                         ("Next step", self.next_step)):
            form.addRow(label, w)
        lay.addLayout(form)
        row = QHBoxLayout()
        gen = QPushButton("Write the handoff")
        gen.clicked.connect(self.generate)
        self.copy_a = QPushButton("Copy entry")
        self.copy_a.clicked.connect(lambda: QApplication.clipboard().setText(self.out_a.toPlainText()))
        self.copy_b = QPushButton("Copy summary")
        self.copy_b.clicked.connect(lambda: QApplication.clipboard().setText(self.out_b.toPlainText()))
        for b in (gen, self.copy_a, self.copy_b):
            row.addWidget(b)
        lay.addLayout(row)
        self.out_a = QPlainTextEdit()
        self.out_a.setReadOnly(True)
        self.out_b = QPlainTextEdit()
        self.out_b.setReadOnly(True)
        self.out_b.setMaximumHeight(140)
        lay.addWidget(self.out_a, 2)
        lay.addWidget(self.out_b, 1)

    def value(self) -> handoff.Handoff:
        lines = lambda w: [s.strip() for s in w.toPlainText().splitlines() if s.strip()]   # noqa: E731
        return handoff.Handoff(agent=self.agent.currentText(), to=self.to.currentText(),
                               area=self.area.text().strip(), status=self.status.currentText(),
                               baseline=self.baseline.text().strip(), branch=self.branch.text().strip(),
                               head=self.head.text().strip(), changed=lines(self.changed_txt),
                               checks=lines(self.checks), not_verified=self.not_verified.text().strip(),
                               open_issues=self.issues.text().strip(), next_step=self.next_step.text().strip())

    def generate(self) -> None:
        h = self.value()
        self.out_a.setPlainText(handoff.record(h, self.forge.ws))
        self.out_b.setPlainText(handoff.summary(h, self.forge.ws))


# ---------------------------------------------------------------------------
class InboxPage(QWidget):
    """What Codex sends from the Forge: packages of work items, results,
    changesets and handoffs, bare changesets and snapshots, dropped into the
    inbox folder. Records come in as they arrive; changesets wait here for
    Apply, which runs them through the Studio's checks, undo and save."""

    def __init__(self, forge: ForgePlugin):
        super().__init__()
        self.forge = forge
        self.items = {}                         # file name -> Incoming
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.addWidget(_label(
            "Work Codex does through the Forge arrives here. Work items, validation results and handoffs "
            "come straight in; map and native-file changesets are checked as the Forge checks them and "
            "against the open mod, then applied through the Studio's undo and save. Codex writes into the "
            "folder below (integration/README.md has the format); it can also save changesets itself with "
            "<b>run.py --forge-inbox MOD --apply</b>."))
        row = QHBoxLayout()
        self.where = QLabel()
        self.where.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.where.setWordWrap(True)
        opn = QPushButton("Open folder")
        opn.clicked.connect(self.open_folder)
        row.addWidget(self.where, 1)
        row.addWidget(opn)
        lay.addLayout(row)
        self.auto = QCheckBox("Take work items, results, handoffs and snapshots in as they arrive")
        self.auto.setChecked(bool(forge.ctx.settings.get("inbox_auto_records", True)))
        self.auto.toggled.connect(self._auto_toggled)
        lay.addWidget(self.auto)
        split = QSplitter(Qt.Vertical)
        self.tree = _tree(["File", "From", "What", "State"])
        self.tree.currentItemChanged.connect(lambda *_: self._review())
        split.addWidget(self.tree)
        self.review = QPlainTextEdit()
        self.review.setReadOnly(True)
        split.addWidget(self.review)
        self.received = _tree(["Received", "From", "Note"])
        self.received.currentItemChanged.connect(self._show_handoff)
        split.addWidget(self.received)
        lay.addWidget(split, 1)
        btns = QHBoxLayout()
        self.apply_btn = QPushButton("Apply")
        self.apply_btn.setToolTip("Check the selected file's changesets against the open mod and apply "
                                  "them; take its records in.")
        self.apply_btn.clicked.connect(self.apply_selected)
        self.refuse_btn = QPushButton("Refuse")
        self.refuse_btn.setToolTip("Move the selected file to inbox/refused without applying it.")
        self.refuse_btn.clicked.connect(self.refuse_selected)
        again = QPushButton("Look again")
        again.clicked.connect(self.refresh)
        for b in (self.apply_btn, self.refuse_btn, again):
            btns.addWidget(b)
        lay.addLayout(btns)
        self.watcher = QFileSystemWatcher(self)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(400)             # let Codex finish writing before reading
        self.timer.timeout.connect(self.refresh)
        self.watcher.directoryChanged.connect(lambda _p: self.timer.start())
        d = forge.inbox_dir
        if d is not None:
            d.mkdir(parents=True, exist_ok=True)
            self.watcher.addPath(str(d))
            self.where.setText(f"Inbox: {d}")
        else:
            self.where.setText("No inbox: the Studio is running without a settings folder.")
        self.show_received()

    def _auto_toggled(self, on: bool) -> None:
        self.forge.ctx.settings["inbox_auto_records"] = on
        if on:
            self.refresh()

    def open_folder(self) -> None:
        if self.forge.inbox_dir is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.forge.inbox_dir)))

    def refresh(self) -> None:
        d = self.forge.inbox_dir
        files = inbox.pending(d) if d is not None else []
        took = False
        self.items = {}
        for path in files:
            inc = inbox.read(path)
            if self.auto.isChecked() and not inc.problem and inc.kind != "unknown" and not inc.changesets:
                got = inbox.take_records(self.forge.ws, inc)
                inbox.file_away(inc, True, {"records": inbox._counts(got)})
                self.forge.ctx.message(f"Forge inbox: {inc.describe()}", 10000)
                took = True
                continue
            self.items[path.name] = inc
        keep = self.tree.currentItem().text(0) if self.tree.currentItem() else None
        self.tree.blockSignals(True)
        self.tree.clear()
        for name, inc in self.items.items():
            state = ("refused: " + inc.problem if inc.problem else
                     "waiting for Apply" if inc.changesets else "records: taken in when you apply")
            row = QTreeWidgetItem([name, inc.sender or inc.kind, inc.describe().split(": ", 1)[-1], state])
            self.tree.addTopLevelItem(row)
            if name == keep:
                self.tree.setCurrentItem(row)
        if self.tree.currentItem() is None and self.tree.topLevelItemCount():
            self.tree.setCurrentItem(self.tree.topLevelItem(0))
        self.tree.resizeColumnToContents(0)
        self.tree.blockSignals(False)
        S = self.forge.ctx.window.systems
        if "forge/inbox" in S.labels:
            S.set_label("forge/inbox", f"Inbox ({len(self.items)})" if self.items else "Inbox")
        if took:
            self.forge.changed()
        self._review()

    def current(self):
        it = self.tree.currentItem()
        return self.items.get(it.text(0)) if it else None

    def _review(self) -> None:
        inc = self.current()
        self.apply_btn.setEnabled(inc is not None and not inc.problem)
        self.refuse_btn.setEnabled(inc is not None)
        if inc is None:
            self.review.setPlainText("Nothing waiting in the Forge inbox.")
            return
        lines = [inc.describe()]
        if inc.note:
            lines.append("Note: " + inc.note)
        doc = self.forge.ctx.doc
        for i, change in enumerate(inc.changesets, 1):
            if doc is None:
                lines.append(f"Changeset {i}: open the mod it is for to check it.")
                continue
            try:
                c = inbox.check_changeset(change, doc.mod.root, doc.campaign, self._doc_for(change))
                lines.append(f"Changeset {i} ok: {c.summary}")
            except FAILURES as exc:
                lines.append(f"Changeset {i} would be refused: {exc}")
        if inc.handoff:
            lines += ["", "Handoff:", inc.handoff]
        self.review.setPlainText("\n".join(lines))

    def _doc_for(self, change):
        """The open document, for a map changeset on its map."""
        doc = self.forge.ctx.doc
        if doc is None or not isinstance(change, dict) or change.get("schema") != mapchange.SCHEMA:
            return None
        if change.get("folder") != doc.mod.rel(doc.map_dir):
            raise ForgeError(f"The changeset is for {change.get('folder')}; the open map is "
                             f"{doc.mod.rel(doc.map_dir)}. Switch campaign first.")
        return doc

    def apply_selected(self) -> bool:
        inc = self.current()
        ctx = self.forge.ctx
        if inc is None or inc.problem:
            return False
        doc = ctx.doc
        try:
            if inc.changesets and doc is None:
                raise ForgeError("Open the mod these changesets are for first.")
            checked = [inbox.check_changeset(c, doc.mod.root, doc.campaign, self._doc_for(c))
                       for c in inc.changesets]
            if any(c.kind == "native" for c in checked) and doc.unsaved():
                raise ForgeError("Save or undo the open mod's changes first, so the two can't overwrite "
                                 "each other.")
        except FAILURES as exc:
            self.forge.fail(exc)
            return False
        got = inbox.take_records(self.forge.ws, inc)
        saved, applied = [], 0
        who = inc.sender or "the Forge"
        try:
            natives = [c for c in checked if c.kind == "native"]
            if natives:
                e = ctx.save_files(f"Forge inbox from {who}: " +
                                   ", ".join(Path(c.plan.path).name for c in natives),
                                   [(c.plan.path, c.plan.after, "Forge native changeset from the inbox")
                                    for c in natives])
                saved.append(e["id"])
                doc = ctx.doc
            maps = [c for c in checked if c.kind == "map"]
            if maps and natives:
                ctx.window.runner.wait()             # the reopen after the native save
                doc = ctx.doc
                maps = [inbox.check_changeset(c.change, doc.mod.root, doc.campaign, self._doc_for(c.change))
                        for c in maps]
            for c in maps:
                applied += mapchange.apply_import(doc, c.plan)
        except FAILURES as exc:
            self.forge.fail(exc)
            inbox.file_away(inc, False, {"reason": str(exc), "saved": saved, "records": inbox._counts(got)})
            self.forge.changed()
            self.refresh()
            return False
        receipt = {"records": inbox._counts(got), "saved": saved}
        if applied:
            receipt["map"] = f"{applied} region pixel(s) applied to the open map as an undo step; not saved yet"
        inbox.file_away(inc, True, receipt)
        msg = f"Forge inbox: took {inc.path.name}"
        if applied:
            msg += f"; {applied} region pixel(s) on the map as one undo step: review and save to write them"
        if saved:
            msg += "; native file(s) saved (undo in History)"
        ctx.message(msg + ".", 15000)
        self.forge.changed()
        self.refresh()
        return True

    def refuse_selected(self) -> None:
        inc = self.current()
        if inc is not None:
            inbox.file_away(inc, False, {"reason": "refused in the Studio"})
            self.refresh()

    def show_received(self) -> None:
        self.received.clear()
        for r in reversed(self.forge.ws.received):
            it = QTreeWidgetItem([r.get("received_utc", ""), r.get("from", ""),
                                  r.get("note", "") or r.get("file", "")])
            it.setData(0, Qt.UserRole, r.get("handoff", ""))
            self.received.addTopLevelItem(it)

    def _show_handoff(self, cur, _prev) -> None:
        if cur is not None and cur.data(0, Qt.UserRole):
            self.review.setPlainText("Handoff received:\n\n" + cur.data(0, Qt.UserRole))
