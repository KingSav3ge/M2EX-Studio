"""The Campaign tab: descr_strat.txt's settings, faction lists, each
faction's purse and AI, and diplomacy. Each Apply is one undo step."""
from __future__ import annotations

from typing import Dict, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from ..edit.mapdoc import MapDoc, StudioError
from ..game.strat import FLAGS, ROSTERS, CampaignSettings

SEASONS = ("summer", "winter")
ROSTER_LABEL = {"playable": "Playable", "unlockable": "Unlockable", "nonplayable": "Not playable",
                "": "(not listed)"}
FLAG_LABEL = {
    "marian_reforms_disabled": "Marian reforms disabled",
    "marian_reforms_activated": "Marian reforms already happened",
    "rebelling_characters_active": "Characters can rebel",
    "gladiator_uprising_disabled": "No gladiator uprising",
    "night_battles_enabled": "Night battles",
    "show_date_as_turns": "Show the date as turns",
}


def _date_parts(text: str):
    w = text.split()
    year = int(w[0]) if w and w[0].lstrip("-").isdigit() else 1080
    season = w[1] if len(w) > 1 and w[1] in SEASONS else "summer"
    return year, season


class CampaignPanel(QWidget):
    message = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.doc: Optional[MapDoc] = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        self.none = QLabel("")
        lay.addWidget(self.none)

        g = QGroupBox("Settings")
        f = QFormLayout(g)
        self.start_year, self.start_season = QSpinBox(), QComboBox()
        self.end_year, self.end_season = QSpinBox(), QComboBox()
        for sp, cb in ((self.start_year, self.start_season), (self.end_year, self.end_season)):
            sp.setRange(-9999, 99999)
            cb.addItems(SEASONS)
        r1, r2 = QHBoxLayout(), QHBoxLayout()
        r1.addWidget(self.start_year)
        r1.addWidget(self.start_season)
        r2.addWidget(self.end_year)
        r2.addWidget(self.end_season)
        f.addRow("Starts", r1)
        f.addRow("Ends", r2)
        self.timescale = QDoubleSpinBox()
        self.timescale.setRange(0.01, 100)
        self.timescale.setDecimals(2)
        self.timescale.setSingleStep(0.25)
        f.addRow("Years per turn", self.timescale)
        self.brigands, self.pirates, self.forts = QSpinBox(), QSpinBox(), QSpinBox()
        for sp in (self.brigands, self.pirates, self.forts):
            sp.setRange(-1, 100000)
            sp.setSpecialValueText("not set (the game's default)")   # -1: the line isn't in the file
        f.addRow("Brigand spawn value", self.brigands)
        f.addRow("Pirate spawn value", self.pirates)
        f.addRow("Free upkeep forts", self.forts)
        self.flag_boxes: Dict[str, QCheckBox] = {}
        self.rome_flags = QCheckBox("Show Rome: Total War's campaign switches")
        self.rome_flags.setToolTip("Marian reforms, gladiator uprisings and the like are Rome: Total War's; "
                                   "they're shown only when this file already uses them, or when ticked here.")
        self.rome_flags.toggled.connect(lambda *_: self._show_flags())
        f.addRow(self.rome_flags)
        for fl in FLAGS:
            cb = QCheckBox(FLAG_LABEL[fl])
            self.flag_boxes[fl] = cb
            f.addRow(cb)
        b = QPushButton("Apply settings")
        b.clicked.connect(self._apply_settings)
        f.addRow(b)
        lay.addWidget(g)

        g = QGroupBox("Factions")
        v = QVBoxLayout(g)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Faction", "Listed as"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setMinimumHeight(160)
        v.addWidget(self.table)
        b = QPushButton("Apply faction lists")
        b.clicked.connect(self._apply_rosters)
        v.addWidget(b)
        lay.addWidget(g)

        g = QGroupBox("One faction")
        f = QFormLayout(g)
        self.faction = QComboBox()
        self.faction.currentIndexChanged.connect(self._show_faction)
        f.addRow("Faction", self.faction)
        self.ai = QLineEdit()
        self.ai.setToolTip("Economic and military AI, e.g. 'balanced smith' or 'trader caesar'")
        self.ai_label = QLineEdit()
        self.denari, self.purse = QSpinBox(), QSpinBox()
        for sp in (self.denari, self.purse):
            sp.setRange(-10_000_000, 100_000_000)
            sp.setSingleStep(1000)
        f.addRow("AI", self.ai)
        f.addRow("AI label", self.ai_label)
        f.addRow("Treasury", self.denari)
        f.addRow("King's purse", self.purse)
        b = QPushButton("Apply faction")
        b.clicked.connect(self._apply_faction)
        f.addRow(b)
        self.diplo = QTableWidget(0, 3)
        self.diplo.setHorizontalHeaderLabels(["Towards", "Standing", "Relation"])
        self.diplo.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.diplo.verticalHeader().setVisible(False)
        self.diplo.setMinimumHeight(200)
        f.addRow(self.diplo)
        self.both = QCheckBox("Set the same the other way round")
        self.both.setChecked(True)
        f.addRow(self.both)
        b = QPushButton("Apply diplomacy")
        b.clicked.connect(self._apply_diplomacy)
        f.addRow(b)
        lay.addWidget(g)
        lay.addStretch(1)

    # -- showing ---------------------------------------------------------
    def set_doc(self, doc: Optional[MapDoc]) -> None:
        self.doc = doc
        self.refresh()

    @property
    def cs(self) -> Optional[CampaignSettings]:
        return CampaignSettings(self.doc.strat) if self.doc and self.doc.strat else None

    def refresh(self) -> None:
        cs = self.cs
        self.none.setText("" if cs else "This campaign has no descr_strat.txt.")
        self.setEnabled(cs is not None)
        if cs is None:
            return
        v = cs.values()
        for key, sp, cb in (("start_date", self.start_year, self.start_season),
                            ("end_date", self.end_year, self.end_season)):
            y, s = _date_parts(v.get(key, ""))
            sp.setValue(y)
            cb.setCurrentText(s)
        try:
            self.timescale.setValue(float(v.get("timescale", "2")))
        except ValueError:
            pass
        for key, sp in (("brigand_spawn_value", self.brigands), ("pirate_spawn_value", self.pirates),
                        ("free_upkeep_forts", self.forts)):
            try:
                sp.setValue(int(float(v[key])) if key in v else -1)
            except ValueError:
                sp.setValue(-1)
        self._flags_on = {fl for fl, on in cs.flags().items() if on}
        for fl, on in cs.flags().items():
            self.flag_boxes[fl].setChecked(on)
        self._show_flags()
        rosters = cs.rosters()
        where = {f: r for r in ROSTERS for f in rosters[r]}
        names = self.doc.strat.faction_names()
        everyone = names + [f for f in where if f not in names]
        self.table.setRowCount(len(everyone))
        for i, f in enumerate(everyone):
            self.table.setItem(i, 0, QTableWidgetItem(f))
            cb = QComboBox()
            for r in ROSTERS + ("",):
                cb.addItem(ROSTER_LABEL[r], r)
            cb.setCurrentIndex(cb.findData(where.get(f, "")))
            self.table.setCellWidget(i, 1, cb)
        keep = self.faction.currentText()
        self.faction.blockSignals(True)
        self.faction.clear()
        self.faction.addItems(names)
        if keep in names:
            self.faction.setCurrentText(keep)
        self.faction.blockSignals(False)
        self._show_faction()

    def _show_faction(self, *_):
        cs = self.cs
        name = self.faction.currentText()
        if cs is None or not name:
            return
        ff = cs.faction_fields(name)
        self.ai.setText(ff.get("ai", ""))
        self.ai_label.setText(ff.get("ai_label", ""))
        for key, sp in (("denari", self.denari), ("denari_kings_purse", self.purse)):
            try:
                sp.setValue(int(float(ff.get(key, "0"))))
            except ValueError:
                sp.setValue(0)
        st, rel = cs.standings(), cs.relations()
        others = [f for f in self.doc.strat.faction_names() if f != name]
        self.diplo.setRowCount(len(others))
        for i, o in enumerate(others):
            self.diplo.setItem(i, 0, QTableWidgetItem(o))
            sp = QDoubleSpinBox()
            sp.setRange(-1.01, 1.0)
            sp.setDecimals(2)
            sp.setSingleStep(0.1)
            sp.setSpecialValueText("not set")    # -1.01 means "not set"
            sp.setValue(st.get((name, o), -1.01))
            self.diplo.setCellWidget(i, 1, sp)
            cb = QComboBox()
            cb.addItem("neutral", "")
            cb.addItem("at war", "at_war_with")
            cb.addItem("allied", "allied_to")
            cb.setCurrentIndex(cb.findData(rel.get((name, o), "")))
            self.diplo.setCellWidget(i, 2, cb)

    # -- applying --------------------------------------------------------
    def _run(self, label: str, fn) -> None:
        try:
            with self.doc.step(label):
                with self.doc.edit_text("strat"):
                    fn(self.cs)
        except (StudioError, KeyError, ValueError) as exc:
            QMessageBox.warning(self, "Campaign", str(exc))
            return
        self.message.emit(f"{label} (not saved yet).")
        self.refresh()

    def _show_flags(self) -> None:
        on = getattr(self, "_flags_on", set())
        for fl, cb in self.flag_boxes.items():
            cb.setVisible(self.rome_flags.isChecked() or fl in on)
        self.rome_flags.setVisible(not all(fl in on for fl in self.flag_boxes))

    def _apply_settings(self) -> None:
        def go(cs: CampaignSettings):
            v = cs.values()
            want = {"start_date": f"{self.start_year.value()} {self.start_season.currentText()}",
                    "end_date": f"{self.end_year.value()} {self.end_season.currentText()}",
                    "timescale": f"{self.timescale.value():.2f}",
                    "brigand_spawn_value": str(self.brigands.value()),
                    "pirate_spawn_value": str(self.pirates.value()),
                    "free_upkeep_forts": str(self.forts.value())}
            want = {k: val for k, val in want.items() if val != "-1"}     # not set: left out
            for k, val in want.items():
                same = v.get(k, "").split() == val.split()
                if k == "timescale" and k in v:
                    try:
                        same = abs(float(v[k]) - float(val)) < 1e-9
                    except ValueError:
                        same = False
                if not same and (k in v or val not in ("0", "0.00")):
                    cs.set_value(k, val)
            have = cs.flags()
            for fl, box in self.flag_boxes.items():
                if box.isChecked() != have[fl]:
                    cs.set_flag(fl, box.isChecked())
        self._run("campaign settings", go)

    def _apply_rosters(self) -> None:
        def go(cs: CampaignSettings):
            want = {r: [] for r in ROSTERS}
            for i in range(self.table.rowCount()):
                r = self.table.cellWidget(i, 1).currentData()
                if r:
                    want[r].append(self.table.item(i, 0).text())
            have = cs.rosters()
            for r in ROSTERS:
                if want[r] != have[r]:
                    cs.set_roster(r, want[r])
        self._run("faction lists", go)

    def _apply_faction(self) -> None:
        name = self.faction.currentText()

        def go(cs: CampaignSettings):
            ff = cs.faction_fields(name)
            for key, val in (("ai", self.ai.text().strip()), ("ai_label", self.ai_label.text().strip()),
                             ("denari", str(self.denari.value())),
                             ("denari_kings_purse", str(self.purse.value()))):
                if val and ff.get(key, "") != val:
                    cs.set_faction_field(name, key, val)
        self._run(f"faction {name}", go)

    def _apply_diplomacy(self) -> None:
        name = self.faction.currentText()
        both = self.both.isChecked()

        def go(cs: CampaignSettings):
            st, rel = cs.standings(), cs.relations()
            for i in range(self.diplo.rowCount()):
                o = self.diplo.item(i, 0).text()
                v = self.diplo.cellWidget(i, 1).value()
                v = None if v < -1.0 else round(v, 2)
                r = self.diplo.cellWidget(i, 2).currentData() or None
                old = st.get((name, o))
                standing_changed = (old is None) != (v is None) or (
                    old is not None and v is not None and abs(old - v) > 1e-9)
                relation_changed = rel.get((name, o)) != r
                # only rows you changed; "both ways" copies those changes to the reverse
                pairs = [(name, o)] + ([(o, name)] if both else [])
                for a, b in pairs:
                    if standing_changed:
                        cs.set_standing(a, b, v)
                    if relation_changed:
                        cs.set_relation(a, b, r)
        self._run(f"diplomacy of {name}", go)
