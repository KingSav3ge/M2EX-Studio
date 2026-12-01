"""The Characters tab: each faction's characters in descr_strat.txt, and
adding or removing factions from the campaign."""
from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QHeaderView, QInputDialog, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from ..edit.mapdoc import MapDoc, StudioError
from ..game import strat as S
from ..game.moddata import ModData


class CharacterDialog(QDialog):
    def __init__(self, parent, doc: MapDoc, spec: S.CharacterSpec, title: str):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.doc = doc
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(spec.name)
        self.kind = QComboBox()
        self.kind.setEditable(True)
        self.kind.addItems(S.CHARACTER_KINDS)
        self.kind.setCurrentText(spec.kind)
        self.gender = QComboBox()
        self.gender.addItems(["male", "female"])
        self.gender.setCurrentText(spec.gender)
        self.role = QComboBox()
        self.role.addItem("(none)", "")
        self.role.addItem("faction leader", "leader")
        self.role.addItem("heir", "heir")
        self.role.setCurrentIndex(max(0, self.role.findData(spec.role)))
        self.age = QSpinBox()
        self.age.setRange(0, 150)
        self.age.setValue(spec.age)
        self.gx, self.gy = QSpinBox(), QSpinBox()
        for sp, v in ((self.gx, spec.x), (self.gy, spec.y)):
            sp.setRange(0, 32767)
            sp.setValue(v)
        pos = QHBoxLayout()
        pos.addWidget(QLabel("x"))
        pos.addWidget(self.gx)
        pos.addWidget(QLabel("y"))
        pos.addWidget(self.gy)
        self.extras = QLineEdit(", ".join(spec.extras))
        self.extras.setToolTip("Other fields of the character line: portrait, battle_model, hero_ability, label ...")
        self.traits = QLineEdit(", ".join(f"{t} {l}" for t, l in spec.traits))
        self.traits.setToolTip("Trait level, Trait level, ...")
        self.ancs = QLineEdit(", ".join(spec.ancillaries))
        form.addRow("Name", self.name)
        form.addRow("Type", self.kind)
        form.addRow("Gender", self.gender)
        form.addRow("Role", self.role)
        form.addRow("Age", self.age)
        form.addRow("Position (game)", pos)
        form.addRow("Other fields", self.extras)
        form.addRow("Traits", self.traits)
        form.addRow("Ancillaries", self.ancs)
        lay.addLayout(form)
        lay.addWidget(QLabel("Army"))
        md = ModData(doc.mod.data)
        self.unit_names = md.names_of("units")
        self.army = QTableWidget(0, 4)
        self.army.setHorizontalHeaderLabels(["Unit", "Experience", "Armour", "Weapons"])
        self.army.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for u in spec.units:
            self._add_row(*u)
        lay.addWidget(self.army, 1)
        row = QHBoxLayout()
        add = QPushButton("Add unit")
        add.clicked.connect(lambda: self._add_row(self.unit_names[0] if self.unit_names else "", 0, 0, 0))
        rem = QPushButton("Remove unit")
        rem.clicked.connect(lambda: self.army.removeRow(self.army.currentRow()) if self.army.currentRow() >= 0 else None)
        row.addWidget(add)
        row.addWidget(rem)
        row.addStretch(1)
        lay.addLayout(row)
        self.kept = spec.kept
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.resize(640, 640)

    def _add_row(self, unit: str, e: int, a: int, w: int) -> None:
        r = self.army.rowCount()
        self.army.insertRow(r)
        cb = QComboBox()
        cb.setEditable(True)
        cb.addItems(self.unit_names)
        cb.setCurrentText(unit)
        self.army.setCellWidget(r, 0, cb)
        for c, v, hi in ((1, e, 9), (2, a, 3), (3, w, 3)):
            sp = QSpinBox()
            sp.setRange(0, hi)
            sp.setValue(v)
            self.army.setCellWidget(r, c, sp)

    def spec(self) -> S.CharacterSpec:
        name = self.name.text().strip()
        if not name or "," in name:
            raise StudioError("A character needs a name without commas.")
        traits = []
        for part in self.traits.text().split(","):
            w = part.split()
            if w:
                lvl = int(w[1]) if len(w) > 1 and w[1].lstrip("-").isdigit() else 1
                traits.append((w[0], lvl))
        units = []
        for r in range(self.army.rowCount()):
            u = self.army.cellWidget(r, 0).currentText().strip()
            if u:
                units.append((u, self.army.cellWidget(r, 1).value(), self.army.cellWidget(r, 2).value(),
                              self.army.cellWidget(r, 3).value()))
        return S.CharacterSpec(name, self.kind.currentText().strip(), self.gender.currentText(),
                               self.role.currentData(), self.age.value(), self.gx.value(), self.gy.value(),
                               [x.strip() for x in self.extras.text().split(",") if x.strip()],
                               traits, [a.strip() for a in self.ancs.text().split(",") if a.strip()],
                               units, list(self.kept))


class CharactersPanel(QWidget):
    jump = Signal(int, int)
    chosen = Signal(object)
    message = Signal(str)
    mode_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.doc: Optional[MapDoc] = None
        self.mode = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        row = QHBoxLayout()
        self.faction = QComboBox()
        self.faction.currentIndexChanged.connect(self.refresh_list)
        row.addWidget(QLabel("Faction"))
        row.addWidget(self.faction, 1)
        lay.addLayout(row)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Character", "Type", "Game x, y", "Units"])
        self.tree.setRootIsDecorated(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.itemDoubleClicked.connect(self._go)
        self.tree.currentItemChanged.connect(self._selected)
        lay.addWidget(self.tree, 1)
        r1 = QHBoxLayout()
        for text, fn in (("Add...", self._add), ("Edit...", self._edit), ("Delete", self._delete)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            r1.addWidget(b)
        self.move_btn = QPushButton("Move on the map")
        self.move_btn.setCheckable(True)
        self.move_btn.toggled.connect(lambda on: self._set_mode("move" if on else ""))
        r1.addWidget(self.move_btn)
        lay.addLayout(r1)
        r2 = QHBoxLayout()
        b = QPushButton("Add a faction to the campaign...")
        b.clicked.connect(self._add_faction)
        r2.addWidget(b)
        b = QPushButton("Remove this faction...")
        b.clicked.connect(self._remove_faction)
        r2.addWidget(b)
        lay.addLayout(r2)
        self.hint = QLabel("")
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)

    # -- showing ---------------------------------------------------------
    def set_doc(self, doc: Optional[MapDoc]) -> None:
        self.doc = doc
        self._set_mode("")
        self.refresh()

    def refresh(self) -> None:
        keep = self.faction.currentText()
        self.faction.blockSignals(True)
        self.faction.clear()
        if self.doc and self.doc.strat:
            names = self.doc.strat.faction_names()
            self.faction.addItems(names)
            if keep in names:
                self.faction.setCurrentText(keep)
        self.faction.blockSignals(False)
        self.setEnabled(bool(self.doc and self.doc.strat))
        self.refresh_list()

    def refresh_list(self, *_):
        with QSignalBlocker(self.tree):
            self._refresh_list()

    def _refresh_list(self):
        self.tree.clear()
        f = self.doc.strat.faction(self.faction.currentText()) if self.doc and self.doc.strat else None
        if f is None:
            return
        for c in f.characters:
            it = QTreeWidgetItem([c.name, c.kind, f"{c.x}, {c.y}", str(c.units)])
            it.setData(0, Qt.UserRole, c.line)
            self.tree.addTopLevelItem(it)

    def selected(self) -> Optional[S.Character]:
        it = self.tree.currentItem()
        if it is None or not self.doc or not self.doc.strat:
            return None
        line = it.data(0, Qt.UserRole)
        return next((c for c in self.doc.strat.characters() if c.line == line), None)

    def _selected(self, *_):
        item = self.selected()
        if item is not None:
            self.chosen.emit(item)

    def _go(self, *_):
        c = self.selected()
        if c:
            self.jump.emit(*self.doc.image_xy(c.x, c.y))

    # -- editing -----------------------------------------------------------
    def _edit_strat(self, label: str, fn) -> bool:
        try:
            with self.doc.step(label):
                with self.doc.edit_text("strat"):
                    fn(self.doc.strat)
        except (StudioError, KeyError, ValueError) as exc:
            QMessageBox.warning(self, "Characters", str(exc))
            return False
        self.message.emit(f"{label} (not saved yet).")
        self.refresh()
        return True

    def _check_spot(self, spec: S.CharacterSpec) -> bool:
        x, y = self.doc.image_xy(spec.x, spec.y)
        if not self.doc.on_map(x, y):
            QMessageBox.warning(self, "Characters", f"{spec.x},{spec.y} is off the map.")
            return False
        if self.doc.water[y, x] and spec.kind != "admiral":
            return QMessageBox.question(self, "Characters", f"{spec.x},{spec.y} is water; only admirals "
                                        f"stand at sea. Put {spec.name} there anyway?") == QMessageBox.Yes
        return True

    def _add(self) -> None:
        fac = self.faction.currentText()
        if not fac:
            return
        own = [s for s in self.doc.strat.faction(fac).settlements]
        x, y = 0, 0
        if own:
            p = self.doc.marker_of(own[0].region, "settlement")
            if p:
                x, y = self.doc.game_xy(*p)
        dlg = CharacterDialog(self, self.doc, S.CharacterSpec("New", x=x, y=y), f"New character for {fac}")
        while dlg.exec() == QDialog.Accepted:
            try:
                spec = dlg.spec()
            except StudioError as exc:
                QMessageBox.warning(self, "Characters", str(exc))
                continue
            if self._check_spot(spec):
                self._edit_strat(f"add {spec.name}", lambda st: S.add_character(st, fac, spec))
            break

    def _edit(self) -> None:
        c = self.selected()
        if c is None:
            QMessageBox.information(self, "Characters", "Select a character first.")
            return
        dlg = CharacterDialog(self, self.doc, S.character_spec(self.doc.strat, c), f"Edit {c.name}")
        while dlg.exec() == QDialog.Accepted:
            try:
                spec = dlg.spec()
            except StudioError as exc:
                QMessageBox.warning(self, "Characters", str(exc))
                continue
            if self._check_spot(spec):
                line = c.line
                self._edit_strat(f"edit {spec.name}", lambda st: S.replace_character(
                    st, next(x for x in st.characters() if x.line == line), spec))
            break

    def _delete(self) -> None:
        c = self.selected()
        if c is None:
            return
        if QMessageBox.question(self, "Characters", f"Delete {c.name} and their army?") != QMessageBox.Yes:
            return
        line = c.line
        self._edit_strat(f"delete {c.name}", lambda st: S.remove_character(
            st, next(x for x in st.characters() if x.line == line)))

    def _set_mode(self, mode: str) -> None:
        if mode and self.selected() is None:
            self.hint.setText("Select a character first.")
            mode = ""
        self.mode = mode
        self.move_btn.blockSignals(True)
        self.move_btn.setChecked(bool(mode))
        self.move_btn.blockSignals(False)
        self.hint.setText("Click where the character should stand (painting must be off)." if mode else "")
        self.mode_changed.emit(mode)

    def map_click(self, x: int, y: int) -> bool:
        if self.mode != "move" or not self.doc:
            return False
        c = self.selected()
        self._set_mode("")
        if c is None:
            return True
        gx, gy = self.doc.game_xy(x, y)
        if self.doc.water[y, x] and c.kind != "admiral":
            self.message.emit(f"{x},{y} is water; only admirals stand at sea.")
            return True
        line = c.line
        self._edit_strat(f"move {c.name}", lambda st: st.move_character(
            next(ch for ch in st.characters() if ch.line == line), gx, gy))
        return True

    # -- factions ------------------------------------------------------------
    def _add_faction(self) -> None:
        have = set(self.doc.strat.faction_names())
        defined = [f for f in ModData(self.doc.mod.data).names_of("factions") if f not in have]
        if defined:
            name, ok = QInputDialog.getItem(self, "Add a faction", "Faction (from descr_sm_factions.txt)",
                                            defined, 0, True)
        else:
            name, ok = QInputDialog.getText(self, "Add a faction", "Faction name")
        name = name.strip()
        if not ok or not name:
            return
        if self._edit_strat(f"add faction {name}", lambda st: S.add_faction(st, name)):
            self.faction.setCurrentText(name)
            self.message.emit(f"{name} added to the campaign with no settlements or characters yet: "
                              f"give it provinces in the Province panel and characters here.")

    def _remove_faction(self) -> None:
        fac = self.faction.currentText()
        if not fac:
            return
        others = [f for f in self.doc.strat.faction_names() if f != fac]
        choices = ["(remove its settlements too)"] + others
        heir, ok = QInputDialog.getItem(self, f"Remove {fac}",
                                        f"{fac} leaves the campaign with its characters and diplomacy. "
                                        f"Who gets its settlements?", choices, 0, False)
        if not ok:
            return
        heir = None if heir.startswith("(") else heir
        done: List[str] = []
        if self._edit_strat(f"remove faction {fac}", lambda st: done.extend(S.remove_faction(st, fac, heir))):
            self.message.emit(f"{fac} removed: " + "; ".join(done))
