"""The faction editor: a new faction from a template, and changes to an
existing one (its name, look, campaign description and victory conditions)."""
from __future__ import annotations

from typing import List, Optional, Tuple

from PySide6.QtWidgets import (QColorDialog, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox, QTabWidget,
                               QVBoxLayout, QWidget)

from ..edit import factions as F
from ..edit.mapdoc import MapDoc, StudioError
from ..game.moddata import ModData


class ColourButton(QPushButton):
    def __init__(self, parent=None):
        super().__init__("unchanged", parent)
        self.rgb: Optional[Tuple[int, int, int]] = None
        self.clicked.connect(self._pick)

    def set_rgb(self, rgb) -> None:
        self.rgb = tuple(rgb) if rgb else None
        if self.rgb:
            self.setText("%d, %d, %d" % self.rgb)
            self.setStyleSheet("background: rgb(%d,%d,%d)" % self.rgb)
        else:
            self.setText("unchanged")
            self.setStyleSheet("")

    def _pick(self) -> None:
        from PySide6.QtGui import QColor
        c = QColorDialog.getColor(QColor(*self.rgb) if self.rgb else QColor(128, 128, 128), self)
        if c.isValid():
            self.set_rgb((c.red(), c.green(), c.blue()))


def _combo(items: List[str], blank: str = "", editable: bool = False) -> QComboBox:
    c = QComboBox()
    c.setEditable(editable)
    if blank:
        c.addItem(blank, "")
    for x in items:
        c.addItem(x, x)
    return c


def _val(c: QComboBox) -> str:
    if c.isEditable():
        return c.currentText().strip()
    return c.currentData() or ""


class FactionsDialog(QDialog):
    def __init__(self, window, doc: MapDoc):
        super().__init__(window)
        self.host, self.doc = window, doc
        self.setWindowTitle("Factions")
        md = ModData(doc.mod.data)
        self.factions = [f for f in md.names_of("factions")]
        if not self.factions:
            raise StudioError("This mod has no descr_sm_factions.txt of its own.")
        self.cultures = md.names_of("cultures")
        self.religions = sorted(md.religions())
        self.regions = sorted(s.region for s in doc.strat.settlements()) if doc.strat else []
        tabs = QTabWidget()
        tabs.addTab(self._new_tab(), "New faction")
        tabs.addTab(self._edit_tab(), "Edit a faction")
        tabs.addTab(self._import_tab(), "From another mod")
        lay = QVBoxLayout(self)
        lay.addWidget(tabs)
        self.resize(720, 720)

    # -- new ------------------------------------------------------------------
    def _new_tab(self) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        self.n_template = _combo([f for f in self.factions if f != "slave"])
        self.n_template.addItem("nothing (a bare faction: give it a culture and religion)", "")
        self.n_template.currentIndexChanged.connect(self._template_changed)
        form.addRow("Start from (template)", self.n_template)
        self.n_name = QLineEdit()
        self.n_name.setPlaceholderText("one lower-case word, e.g. brittany")
        form.addRow("Internal name", self.n_name)
        self.n_display = QLineEdit()
        self.n_full = QLineEdit()
        self.n_display.setPlaceholderText("Brittany")
        self.n_full.setPlaceholderText("Duchy of Brittany")
        form.addRow("Name", self.n_display)
        form.addRow("Full name", self.n_full)
        self.n_culture = _combo(self.cultures, "the template's")
        self.n_religion = _combo(self.religions, "the template's")
        form.addRow("Culture", self.n_culture)
        form.addRow("Religion", self.n_religion)
        row = QHBoxLayout()
        self.n_primary, self.n_secondary = ColourButton(), ColourButton()
        row.addWidget(QLabel("primary"))
        row.addWidget(self.n_primary)
        row.addWidget(QLabel("secondary"))
        row.addWidget(self.n_secondary)
        form.addRow("Colours", row)
        self.n_ai = QLineEdit()
        self.n_ai.setPlaceholderText("the template's (e.g. balanced smith)")
        form.addRow("AI personality", self.n_ai)
        self.n_denari = QSpinBox()
        self.n_denari.setRange(-1, 10_000_000)
        self.n_denari.setSpecialValueText("the template's")
        self.n_denari.setValue(-1)
        self.n_denari.setSingleStep(1000)
        form.addRow("Denari", self.n_denari)
        self.n_roster = QComboBox()
        for label, v in (("playable", "playable"), ("unlockable", "unlockable"), ("nonplayable", "nonplayable"),
                         ("in no list", "")):
            self.n_roster.addItem(label, v)
        form.addRow("Campaign list", self.n_roster)
        self.n_capital = _combo(self.regions, "none (add settlements later)")
        form.addRow("Capital (taken from its owner)", self.n_capital)
        self.n_leader, self.n_heir = self._person(form, "Leader", 40), self._person(form, "Heir", 20)
        self.n_diplo = QComboBox()
        self.n_diplo.addItem("neutral with everyone", "neutral")
        self.n_diplo.addItem("as the template's", "template")
        form.addRow("Diplomacy", self.n_diplo)
        self.n_title = QLineEdit()
        self.n_title.setPlaceholderText("the template's, with the names swapped")
        self.n_descr = QPlainTextEdit()
        self.n_descr.setPlaceholderText("the template's, with the names swapped")
        self.n_descr.setMaximumHeight(90)
        form.addRow("Campaign screen title", self.n_title)
        form.addRow("Campaign screen description", self.n_descr)
        self.n_ltitle, self.n_htitle = QLineEdit(), QLineEdit()
        self.n_ltitle.setPlaceholderText("the template's, names swapped (e.g. Duke of Brittany)")
        self.n_htitle.setPlaceholderText("the template's, names swapped")
        form.addRow("Leader's title", self.n_ltitle)
        form.addRow("Heir's title", self.n_htitle)
        self.n_hold = QLineEdit()
        self.n_hold.setPlaceholderText("regions, space between; empty: its capital")
        form.addRow("Victory: hold", self.n_hold)
        self.n_take, self.n_short = QSpinBox(), QSpinBox()
        for s in (self.n_take, self.n_short):
            s.setRange(-1, 999)
            s.setSpecialValueText("the template's")
            s.setValue(-1)
        form.addRow("Victory: take regions (long)", self.n_take)
        form.addRow("Victory: take regions (short)", self.n_short)
        note = QLabel("The new faction gets a copy of the template's names, units, buildings, models, cards, "
                      "voices, banners, triggers and text, so it plays like the template until you change it. "
                      "You see every file before it is written.")
        note.setWordWrap(True)
        form.addRow(note)
        b = QPushButton("Make the faction...")
        b.clicked.connect(self._make)
        form.addRow(b)
        self._template_changed()
        return w

    def _person(self, form, label, age):
        row = QHBoxLayout()
        first, sur = _combo([], editable=True), _combo([], editable=True)
        a = QSpinBox()
        a.setRange(0, 99)
        a.setValue(age)
        row.addWidget(first, 2)
        row.addWidget(sur, 2)
        row.addWidget(QLabel("age"))
        row.addWidget(a)
        form.addRow(label, row)
        return first, sur, a

    def _template_changed(self) -> None:
        t = _val(self.n_template)
        first, sur = F.name_lists(self.doc, t) if t else ([], [])
        for c, items in ((self.n_leader[0], first), (self.n_leader[1], [""] + sur),
                         (self.n_heir[0], first), (self.n_heir[1], [""] + sur)):
            keep = c.currentText()
            c.clear()
            c.addItems(items)
            if keep:
                c.setCurrentText(keep)
        if len(first) > 1:
            self.n_heir[0].setCurrentIndex(1)

    def _spec(self) -> F.NewFaction:
        def person(p):
            return (p[0].currentText().strip(), p[1].currentText().strip(), p[2].value())
        return F.NewFaction(
            name=self.n_name.text().strip(), template=_val(self.n_template), display=self.n_display.text().strip(),
            full=self.n_full.text().strip(), culture=_val(self.n_culture), religion=_val(self.n_religion),
            primary=self.n_primary.rgb, secondary=self.n_secondary.rgb, ai=self.n_ai.text().strip(),
            denari=None if self.n_denari.value() < 0 else self.n_denari.value(), roster=self.n_roster.currentData(),
            capital=_val(self.n_capital), leader=person(self.n_leader), heir=person(self.n_heir),
            diplomacy=self.n_diplo.currentData(), title=self.n_title.text().strip(),
            description=self.n_descr.toPlainText().strip(), hold=self.n_hold.text().split(),
            take=None if self.n_take.value() < 0 else self.n_take.value(),
            short_take=None if self.n_short.value() < 0 else self.n_short.value(),
            leader_title=self.n_ltitle.text().strip(), heir_title=self.n_htitle.text().strip())

    def _make(self) -> None:
        if self.doc.unsaved():
            QMessageBox.information(self, "New faction", "Save the open changes first (File > Review and save): "
                                    "the new faction's campaign part is written together with its other files, "
                                    "and the mod is opened again afterwards.")
            return
        spec = self._spec()
        try:
            r = F.plan_new_faction(self.doc, spec)
        except StudioError as exc:
            QMessageBox.warning(self, "New faction", str(exc))
            return
        self.host.review_plan(r.plan, r.notes, r.warnings, f"New faction: {spec.name}", reopen=True,
                              on_done=lambda _e: self.close())

    def _import_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lab = QLabel("Bring a faction over from another mod: its descr_sm_factions entry, names, units with "
                     "their models, textures and cards, voices and text (the same as Mod > Import a faction).")
        lab.setWordWrap(True)
        lay.addWidget(lab)
        b = QPushButton("Choose the mod and the faction...")
        b.clicked.connect(lambda: getattr(self.host, "import_faction", lambda: None)())
        lay.addWidget(b)
        lay.addStretch(1)
        return w

    # -- edit -----------------------------------------------------------------
    def _edit_tab(self) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)
        self.e_list = QListWidget()
        self.e_list.addItems(self.factions)
        self.e_list.currentTextChanged.connect(self._load)
        lay.addWidget(self.e_list, 1)
        right = QWidget()
        form = QFormLayout(right)
        lay.addWidget(right, 3)
        self.e_display = QLineEdit()
        self.e_display.setPlaceholderText("Name - Full name")
        form.addRow("Name (expanded.txt)", self.e_display)
        self.e_culture = _combo(self.cultures, "unchanged")
        self.e_religion = _combo(self.religions, "unchanged")
        form.addRow("Culture", self.e_culture)
        form.addRow("Religion", self.e_religion)
        row = QHBoxLayout()
        self.e_primary, self.e_secondary = ColourButton(), ColourButton()
        row.addWidget(self.e_primary)
        row.addWidget(self.e_secondary)
        form.addRow("Colours", row)
        self.e_title = QLineEdit()
        self.e_descr = QPlainTextEdit()
        self.e_descr.setMaximumHeight(120)
        form.addRow("Campaign screen title", self.e_title)
        form.addRow("Campaign screen description", self.e_descr)
        self.e_hold, self.e_short_hold = QLineEdit(), QLineEdit()
        self.e_take, self.e_short_take = QSpinBox(), QSpinBox()
        for s in (self.e_take, self.e_short_take):
            s.setRange(0, 999)
        form.addRow("Victory: hold (long)", self.e_hold)
        form.addRow("Victory: take regions (long)", self.e_take)
        form.addRow("Victory: hold (short)", self.e_short_hold)
        form.addRow("Victory: take regions (short)", self.e_short_take)
        self.e_ai, self.e_label = QLineEdit(), QLineEdit()
        self.e_denari = QSpinBox()
        self.e_denari.setRange(-1, 10_000_000)
        self.e_denari.setSpecialValueText("not in this campaign")
        self.e_denari.setSingleStep(1000)
        form.addRow("AI personality (this campaign)", self.e_ai)
        form.addRow("AI label (this campaign)", self.e_label)
        form.addRow("Denari (this campaign)", self.e_denari)
        b2 = QPushButton("Apply to the campaign (unsaved until Review and save)")
        b2.clicked.connect(self._apply_campaign)
        form.addRow(b2)
        self.e_towns = QLabel()
        self.e_towns.setWordWrap(True)
        form.addRow("Holds at the start", self.e_towns)
        b = QPushButton("Save the changes...")
        b.clicked.connect(self._save_edit)
        form.addRow(b)
        self._info: Optional[F.FactionInfo] = None
        if self.factions:
            self.e_list.setCurrentRow(0)
        return w

    def _load(self, name: str) -> None:
        if not name:
            return
        try:
            fi = F.info(self.doc, name)
        except StudioError as exc:
            QMessageBox.warning(self, "Factions", str(exc))
            return
        self._info = fi
        self.e_display.setText(fi.display)
        self.e_culture.setCurrentIndex(max(0, self.e_culture.findData(fi.culture)))
        self.e_religion.setCurrentIndex(max(0, self.e_religion.findData(fi.religion)))
        self.e_primary.set_rgb(fi.primary)
        self.e_secondary.set_rgb(fi.secondary)
        self.e_title.setText(fi.title)
        self.e_descr.setPlainText(fi.description)
        self.e_hold.setText(" ".join(fi.hold))
        self.e_short_hold.setText(" ".join(fi.short_hold))
        self.e_take.setValue(fi.take or 0)
        self.e_short_take.setValue(fi.short_take or 0)
        self.e_towns.setText(", ".join(fi.towns) or "nothing")
        cf = self._campaign_fields(name)
        self.e_ai.setText(cf.get("ai", ""))
        self.e_label.setText(cf.get("ai_label", ""))
        try:
            self.e_denari.setValue(int(float(cf.get("denari", "-1") or -1)))
        except ValueError:
            self.e_denari.setValue(-1)
        for w in (self.e_ai, self.e_label, self.e_denari):
            w.setEnabled(bool(cf))

    def _campaign_fields(self, name: str) -> dict:
        from ..game import strat as S
        if self.doc.strat is None or self.doc.strat.faction(name) is None:
            return {}
        return S.CampaignSettings(self.doc.strat).faction_fields(name)

    def _apply_campaign(self) -> None:
        from ..game import strat as S
        fi = self._info
        if fi is None or not self._campaign_fields(fi.name):
            return
        old = self._campaign_fields(fi.name)
        ai, label, den = self.e_ai.text().strip(), self.e_label.text().strip(), self.e_denari.value()
        try:
            with self.doc.step(f"campaign settings of {fi.name}"):
                with self.doc.edit_text("strat"):
                    cs = S.CampaignSettings(self.doc.strat)
                    if ai and ai != old.get("ai"):
                        cs.set_faction_field(fi.name, "ai", ai)
                    if label and label != old.get("ai_label"):
                        cs.set_faction_field(fi.name, "ai_label", label)
                    if den >= 0 and str(den) != old.get("denari"):
                        cs.set_faction_field(fi.name, "denari", str(den))
        except (StudioError, KeyError, ValueError) as exc:
            QMessageBox.warning(self, "Factions", str(exc))

    def _save_edit(self) -> None:
        fi = self._info
        if fi is None:
            return

        def changed(new, old):
            return None if new == old else new
        hold, sh = self.e_hold.text().split(), self.e_short_hold.text().split()
        try:
            r = F.plan_edit_faction(
                self.doc, fi.name, display=changed(self.e_display.text().strip(), fi.display),
                title=changed(self.e_title.text().strip(), fi.title),
                description=changed(self.e_descr.toPlainText().strip(), fi.description),
                culture=changed(_val(self.e_culture), fi.culture) or None,
                religion=changed(_val(self.e_religion), fi.religion) or None,
                primary=changed(self.e_primary.rgb, fi.primary), secondary=changed(self.e_secondary.rgb, fi.secondary),
                hold=changed(hold, fi.hold), take=changed(self.e_take.value(), fi.take or 0),
                short_hold=changed(sh, fi.short_hold), short_take=changed(self.e_short_take.value(), fi.short_take or 0))
        except StudioError as exc:
            QMessageBox.warning(self, "Edit a faction", str(exc))
            return
        self.host.review_plan(r.plan, r.notes, r.warnings, f"Edit faction: {fi.name}",
                                on_done=lambda _e: self._load(fi.name))
