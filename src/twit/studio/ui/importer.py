"""Dialogs for importing units and factions from another mod."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QPushButton,
                               QRadioButton, QVBoxLayout, QWidget)

from ..edit import modimport
from ..edit.mapdoc import MapDoc, StudioError
from ..game.moddata import ModData


def pick_mod(parent, start: str = "") -> Optional[str]:
    p = QFileDialog.getExistingDirectory(parent, "The mod to import from (the folder with data inside)", start)
    return p or None


class UnitImportDialog(QDialog):
    def __init__(self, parent, doc: MapDoc, src: str):
        super().__init__(parent)
        self.setWindowTitle(f"Import units from {Path(src).name}")
        self.doc, self.src = doc, src
        lay = QVBoxLayout(self)
        units = modimport.source_units(src)
        lab = QLabel(f"{len(units)} units in that mod. Units this mod already has are skipped. "
                     f"Their battle models, text, unit cards and model files come too.")
        lab.setWordWrap(True)
        lay.addWidget(lab)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find...")
        self.find.textChanged.connect(self._filter)
        lay.addWidget(self.find)
        self.list = QListWidget()
        have = {u.lower() for u in ModData(doc.mod.data).names_of("units")}
        src_owners = set()
        for name, dic, own in units:
            it = QListWidgetItem(f"{name}   ({own})" + ("   - already here" if name.lower() in have else ""))
            it.setData(Qt.UserRole, name)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked)
            if name.lower() in have:
                it.setFlags(it.flags() & ~Qt.ItemIsEnabled)
            self.list.addItem(it)
            src_owners |= {o.strip() for o in own.split(",") if o.strip()}
        lay.addWidget(self.list, 1)
        mine = ModData(doc.mod.data)
        targets = mine.names_of("factions") + mine.names_of("cultures")
        self.keep = QRadioButton("Keep their owners, renaming the other mod's factions:")
        self.replace = QRadioButton("Owned by:")
        self.keep.setChecked(True)
        lay.addWidget(self.keep)
        grid = QGridLayout()
        self.rename: Dict[str, QComboBox] = {}
        unknown = sorted(o for o in src_owners if o.lower() not in {t.lower() for t in targets})
        for i, o in enumerate(unknown):
            cb = QComboBox()
            cb.addItem("(drop)", "")
            for t in targets:
                cb.addItem(t, t)
            grid.addWidget(QLabel(o), i, 0)
            grid.addWidget(cb, i, 1)
            self.rename[o] = cb
        if not unknown:
            grid.addWidget(QLabel("(every owner exists here)"), 0, 0)
        lay.addLayout(grid)
        row = QHBoxLayout()
        row.addWidget(self.replace)
        self.owners = QLineEdit()
        self.owners.setPlaceholderText("factions or cultures, comma separated")
        row.addWidget(self.owners, 1)
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Plan the import")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.resize(640, 640)

    def _filter(self, t: str) -> None:
        t = t.strip().lower()
        for i in range(self.list.count()):
            it = self.list.item(i)
            it.setHidden(bool(t) and t not in it.text().lower())

    def chosen(self) -> List[str]:
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())
                if self.list.item(i).checkState() == Qt.Checked]

    def job(self):
        names = self.chosen()
        if not names:
            return None
        doc, src = self.doc, self.src
        if self.replace.isChecked():
            owners = [o.strip() for o in self.owners.text().split(",") if o.strip()]
            return lambda: modimport.plan_units(doc, src, names, owners=owners)
        rename = {o: cb.currentData() for o, cb in self.rename.items() if cb.currentData()}
        return lambda: modimport.plan_units(doc, src, names, rename=rename)


class FactionImportDialog(QDialog):
    def __init__(self, parent, doc: MapDoc, src: str):
        super().__init__(parent)
        self.setWindowTitle(f"Import a faction from {Path(src).name}")
        self.doc, self.src = doc, src
        lay = QVBoxLayout(self)
        lab = QLabel("Copies the faction's definition, character names, text, the files it names "
                     "and its sound accent, and raises max_factions if needed. Then add it to a "
                     "campaign on the Factions tab.")
        lab.setWordWrap(True)
        lay.addWidget(lab)
        form = QFormLayout()
        self.faction = QComboBox()
        self.faction.addItems(modimport.source_factions(src))
        self.new_id = QLineEdit()
        self.new_id.setPlaceholderText("(same name)")
        form.addRow("Faction", self.faction)
        form.addRow("Name it here", self.new_id)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Plan the import")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def job(self):
        doc, src, fac, new = self.doc, self.src, self.faction.currentText(), self.new_id.text().strip()
        return lambda: modimport.plan_faction(doc, src, fac, new)


class CardFoldersDialog(QDialog):
    """Mod > Unit card folders: give each faction without a card folder the
    pictures from a folder chosen for it."""

    def __init__(self, parent, doc):
        super().__init__(parent)
        from ..game import cards
        from ..game.moddata import ModData
        self.setWindowTitle("Unit card folders")
        self.doc = doc
        lay = QVBoxLayout(self)
        lab = QLabel("The game looks for a unit's card in ui/units/<faction> and its info picture in "
                     "ui/unit_info/<faction>. These factions own units but have no folder. Pick the folder "
                     "to copy from (the suggestion holds most of the faction's pictures); only the "
                     "pictures of units the faction owns are copied, and nothing is overwritten.")
        lab.setWordWrap(True)
        lay.addWidget(lab)
        md = ModData(doc.mod.data)
        found, orphans = cards.survey(md)
        self.rows = []
        grid = QGridLayout()
        for c, h in enumerate(("Faction", "Units", "Cards from", "Info pictures from")):
            grid.addWidget(QLabel(f"<b>{h}</b>"), 0, c)
        r = 1
        bases = {kind: (md.data / base).is_dir() for base, _, kind in cards.KINDS}
        for fc in found:
            if all(fc.folder.get(kind) is not None or not bases[kind] for kind in bases):
                continue
            grid.addWidget(QLabel(fc.faction), r, 0)
            grid.addWidget(QLabel(str(len(fc.units))), r, 1)
            combos = {}
            for col, (base, _, kind) in enumerate(cards.KINDS, start=2):
                if fc.folder.get(kind) is not None or not bases[kind]:
                    grid.addWidget(QLabel("(has a folder)" if bases[kind] else "(none in the mod)"), r, col)
                    continue
                cb = QComboBox()
                cb.addItem("(leave)", "")
                sug = fc.suggestion.get(kind)
                folders = sorted(p.name for p in (md.data / base).iterdir() if p.is_dir()) \
                    if (md.data / base).is_dir() else []
                for name in folders:
                    cb.addItem(name + (f"  - has {sug[1]}" if sug and sug[0] == name else ""), name)
                if sug:
                    cb.setCurrentIndex(cb.findData(sug[0]))
                grid.addWidget(cb, r, col)
                combos[kind] = cb
            self.rows.append((fc.faction, combos))
            r += 1
        box = QWidget()
        box.setLayout(grid)
        from PySide6.QtWidgets import QScrollArea
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(box)
        lay.addWidget(sc, 1)
        if not self.rows:
            lay.addWidget(QLabel("Every faction that owns units has both folders."))
        self.fill = QCheckBox("Fill pictures the chosen folder lacks from mercs or any other folder")
        lay.addWidget(self.fill)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Plan the copies")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.resize(720, 560)

    def pairs(self):
        out = {"card": {}, "info picture": {}}
        for fac, combos in self.rows:
            for kind, cb in combos.items():
                if cb.currentData():
                    out[kind][fac] = cb.currentData()
        return out
