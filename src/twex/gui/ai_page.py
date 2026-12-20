"""The Campaign AI and Battle AI pages of the window.

They reach the same functions as `twex ai ...` and the twex_ai_* MCP tools
(twex.ai.api through twex.actions). Building blocks, results pane, preview
and save are the main window's own; this mixin only adds the pages.

Campaign AI: see every label and who uses it, test what a label decides in a
situation you set up, survey or compare labels and presets, build a label from
a preset (with per-faction rules) and give it to factions, change labels and
globals, and export or import profiles to share between mods.

Battle AI: what each config_ai_battle.xml setting ends up as, set values or a
preset, fill M2EX's extra difficulty levels, the formations and which factions
may use each, BAI profiles, and the descr_ex.txt AI settings.
"""
from __future__ import annotations

import json
from typing import Optional

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QLineEdit, QPlainTextEdit,
                               QSpinBox, QTableWidget, QTableWidgetItem, QWidget)

from .. import actions
from ..ai import presets, schema


def _json(text: str, what: str, default=None):
    t = text.strip()
    if not t:
        return default
    try:
        return json.loads(t)
    except json.JSONDecodeError as e:
        raise ValueError(f"{what}: not valid JSON ({e})")


def _csv(text: str):
    return [x.strip() for x in text.split(",") if x.strip()] or None


def _spec(text: str) -> dict:
    """What 'compare with' names: a label, preset:NAME, profile:FILE or mod:FOLDER:LABEL."""
    t = text.strip()
    if t.startswith("preset:"):
        return {"preset": t[7:]}
    if t.startswith("profile:"):
        return {"profile": t[8:]}
    if t.startswith("mod:"):
        folder, _, label = t[4:].rpartition(":")
        return {"mod": folder, "label": label}
    return {"label": t}


class AiPages:
    """Mixed into MainWindow."""

    # -- Campaign AI ------------------------------------------------------------------------
    def _cai_tab(self) -> QWidget:
        from .window import PathField, _box, _note, _row, _scroll
        self.ai_engine = PathField("dir", "Optional: the engine checkout (it ships its own campaign AI file)")
        self.ai_labels = QTableWidget(0, 5)
        self.ai_labels.setHorizontalHeaderLabels(["Label", "Defend", "Invasion", "Used by", "Never reached"])
        self.ai_labels.horizontalHeader().setStretchLastSection(True)
        self.ai_labels.setEditTriggers(QTableWidget.NoEditTriggers)
        self.ai_labels.setSelectionBehavior(QTableWidget.SelectRows)
        self.ai_labels.setMaximumHeight(220)
        self.ai_labels.itemSelectionChanged.connect(self._ai_pick_label)
        look = _box("Labels and personas",
                    _note("M2EX reads its campaign AI from descr_campaign_ai_db_ex.xml: each faction_ai_label is a "
                          "behaviour, and descr_strat gives each faction one, with its building, troop and "
                          "betrayal personas. REX has no such file; its factions follow the personas only."),
                    _row("Engine source", self.ai_engine, stretch=False),
                    _row(self._button("Show the AI overview", self.do_ai_overview),
                         self._button("Show the presets", self.do_ai_presets)),
                    self.ai_labels)
        self.ai_label = QComboBox()
        self.ai_label.setEditable(True)
        self.ai_label.setMinimumWidth(220)
        self.ai_stance = QComboBox()
        self.ai_stance.addItems(list(schema.STANCES))
        self.ai_stance.setCurrentText("Neutral")
        self.ai_diff = QComboBox()
        self.ai_diff.addItems(list(schema.DIFFICULTIES))
        self.ai_diff.setCurrentText("medium")
        self.ai_front, self.ai_mil, self.ai_fs = QDoubleSpinBox(), QDoubleSpinBox(), QDoubleSpinBox()
        for box, lo, hi, v in ((self.ai_front, 0, 50, 1.5), (self.ai_mil, 0, 50, 1.0), (self.ai_fs, -1, 1, 0.0)):
            box.setRange(lo, hi)
            box.setSingleStep(0.1)
            box.setValue(v)
        self.ai_turn = QSpinBox()
        self.ai_turn.setRange(0, 2000)
        self.ai_turn.setValue(30)
        self.ai_neigh = QCheckBox("Neighbour")
        self.ai_neigh.setChecked(True)
        self.ai_human = QCheckBox("Human player")
        self.ai_more = QLineEdit()
        self.ai_more.setPlaceholderText('More fields as JSON, e.g. {"num_enemies": 2, "target_faction": "france"}')
        self.ai_other = QLineEdit()
        self.ai_other.setPlaceholderText("A label, preset:horde, profile:C:\\path.json or mod:C:\\OtherMod:label")
        form = QFormLayout()
        form.addRow("Label", self.ai_label)
        form.addRow("Our stance with them", self.ai_stance)
        form.addRow("Frontier strength (ours ÷ theirs)", self.ai_front)
        form.addRow("Whole army (ours ÷ theirs)", self.ai_mil)
        form.addRow("How much we like them (-1 to 1)", self.ai_fs)
        form.addRow("Turn", self.ai_turn)
        form.addRow("Difficulty", self.ai_diff)
        form.addRow("", self.ai_neigh)
        form.addRow("", self.ai_human)
        form.addRow("More", self.ai_more)
        test = _box("Test what a label decides",
                    _note("Worked out the way the engine does it: the defend list, then the invasion list; the first "
                          "entry that matches stops its list unless it says continue. Nothing is written."),
                    form,
                    _row(self._button("Explain this situation", self.do_ai_explain),
                         self._button("Survey the label", self.do_ai_survey,
                                      "How it behaves across 1,728 situations, by stance")),
                    _row("Compare with", self.ai_other, self._button("Compare", self.do_ai_compare), stretch=False))
        self.ai_preset = QComboBox()
        self.ai_preset.addItems(list(presets.PRESETS))
        self.ai_new_name = QLineEdit()
        self.ai_new_name.setPlaceholderText("The new label's name, such as asc_venice_v2")
        self.ai_aggr, self.ai_caution, self.ai_loyal = QDoubleSpinBox(), QDoubleSpinBox(), QDoubleSpinBox()
        for box in (self.ai_aggr, self.ai_caution, self.ai_loyal):
            box.setRange(-0.01, 1.0)
            box.setSingleStep(0.05)
            box.setSpecialValueText("preset")
            box.setValue(-0.01)
        self.ai_knobs = QLineEdit()
        self.ai_knobs.setPlaceholderText('Other settings as JSON, e.g. {"max_wars": 2, "hostile_religions": ["islam"], '
                                         '"zeal": 0.7}')
        self.ai_rules = QLineEdit()
        self.ai_rules.setPlaceholderText('Per-faction rules, e.g. [{"faction": "france", "stance": "rival"}]')
        self.ai_factions = QLineEdit()
        self.ai_factions.setPlaceholderText("Factions to give it to, comma-separated (optional)")
        self.ai_keep_personas = QCheckBox("Keep the factions' personas (don't use the preset's)")
        self.ai_replace = QCheckBox("Rebuild the label if it exists")
        bform = QFormLayout()
        bform.addRow("Preset", self.ai_preset)
        bform.addRow("Name", self.ai_new_name)
        bform.addRow("Aggression", self.ai_aggr)
        bform.addRow("Caution", self.ai_caution)
        bform.addRow("Loyalty to allies", self.ai_loyal)
        bform.addRow("Other settings", self.ai_knobs)
        bform.addRow("Per-faction rules", self.ai_rules)
        bform.addRow("Give it to", self.ai_factions)
        bform.addRow("", self.ai_keep_personas)
        bform.addRow("", self.ai_replace)
        build = _box("Build a profile from a preset",
                     _note("A preset writes a whole label from a few settings. Change any setting, add rules for "
                           "single factions (rival, prey, friend, ignore), and give it to factions with the preset's "
                           "personas. The numbers are TWEX's starting points: check how they play."),
                     bform, _row(self._button("Preview building it", self.do_ai_build)))
        self.ai_as_factions = QLineEdit()
        self.ai_as_factions.setPlaceholderText("Factions, comma-separated")
        self.ai_build_p, self.ai_troop_p, self.ai_betray_p = QComboBox(), QComboBox(), QComboBox()
        self.ai_build_p.addItems([""] + list(schema.BUILDING_PERSONAS))
        self.ai_troop_p.addItems([""] + list(schema.TROOP_PERSONAS["m2ex"]))
        self.ai_betray_p.addItems([""] + list(schema.BETRAYAL_PERSONAS))
        aform = QFormLayout()
        aform.addRow("Factions", self.ai_as_factions)
        aform.addRow("Label (M2EX)", QLabelProxy(self.ai_label))
        aform.addRow("Building persona", self.ai_build_p)
        aform.addRow("Troop persona", self.ai_troop_p)
        aform.addRow("Betrayal persona", self.ai_betray_p)
        assign = _box("Give factions a label and personas",
                      _note("Changes the factions' lines in descr_strat.txt (only those lines). Leave a persona "
                            "empty to keep the faction's own."),
                      aform, _row(self._button("Preview giving it", self.do_ai_assign)))
        self.ai_ops = QPlainTextEdit()
        self.ai_ops.setPlaceholderText('[{"op": "scale", "field": "invade_priority", "by": 1.25}, '
                                       '{"op": "target", "faction": "france", "stance": "rival"}]')
        self.ai_ops.setMaximumHeight(90)
        self.ai_copy_name = QLineEdit()
        self.ai_copy_name.setPlaceholderText("New name for a copy")
        self.ai_globals = QLineEdit()
        self.ai_globals.setPlaceholderText('{"invade_priority_max": 1200, "use_cheat_overrides": false}')
        self.ai_new_preset = QComboBox()
        self.ai_new_preset.addItems(list(presets.PRESETS))
        edit = _box("Change labels and globals",
                    _note("Operations on the label above: add, remove, move, set, scale, shift, target, rename "
                          "(twex ai edit lists them). The preview shows how its behaviour moved."),
                    self.ai_ops,
                    _row(self._button("Preview the changes", self.do_ai_edit),
                         self._button("Preview removing the label", self.do_ai_remove)),
                    _row("Copy as", self.ai_copy_name, self._button("Preview the copy", self.do_ai_copy),
                         stretch=False),
                    _row("Globals", self.ai_globals, self._button("Preview", self.do_ai_globals), stretch=False),
                    _row("No file yet?", self.ai_new_preset, self._button("Preview a new file", self.do_ai_new),
                         self._button("Use the mod's retail file", self.do_ai_import_retail)))
        self.ai_prof_out = PathField("save", "Where to write the profile (.json)", "AI profile (*.json)")
        self.ai_personas_of = QLineEdit()
        self.ai_personas_of.setPlaceholderText("Take the personas of this faction (optional)")
        self.ai_prof_in = PathField("file", "A CAI profile to bring in", "AI profile (*.json)")
        self.ai_as_name = QLineEdit()
        self.ai_as_name.setPlaceholderText("Label name in this mod (optional)")
        self.ai_remap = QLineEdit()
        self.ai_remap.setPlaceholderText('Faction names to map, e.g. {"hre": "holy_roman_empire"}')
        self.ai_prof_assign = QLineEdit()
        self.ai_prof_assign.setPlaceholderText("Give it to these factions (optional)")
        self.ai_drop = QCheckBox("Leave out decisions about factions this mod lacks")
        pform = QFormLayout()
        pform.addRow("Export to", self.ai_prof_out)
        pform.addRow("Personas of", self.ai_personas_of)
        pform.addRow("", self._button("Preview exporting the label above", self.do_ai_profile_export))
        pform.addRow("Import", self.ai_prof_in)
        pform.addRow("As", self.ai_as_name)
        pform.addRow("Map factions", self.ai_remap)
        pform.addRow("Give to", self.ai_prof_assign)
        pform.addRow("", self.ai_drop)
        pform.addRow("", self._button("Preview importing it", self.do_ai_profile_import))
        prof = _box("Profiles: share between mods",
                    _note("A profile file holds one label and its personas. Keep a library of them, bring them into "
                          "other mods, compare them (Compare with profile:FILE)."), pform)
        return _scroll(look, test, build, assign, edit, prof)

    def _ai_args(self, campaign: bool = False) -> dict:
        a = self.args(campaign)
        a["engine_source"] = self.ai_engine.text() or None
        return a

    def _ai_pick_label(self) -> None:
        r = self.ai_labels.currentRow()
        if r >= 0 and self.ai_labels.item(r, 0):
            self.ai_label.setCurrentText(self.ai_labels.item(r, 0).text())

    def _ai_fill_labels(self, data) -> None:
        if not isinstance(data, dict):
            return
        rows = (data.get("cai") or {}).get("labels") or []
        self.ai_labels.setRowCount(0)
        names = []
        for lb in rows:
            r = self.ai_labels.rowCount()
            self.ai_labels.insertRow(r)
            for c, v in enumerate((lb["name"], lb["defend"], lb["invasion"], ", ".join(lb["used_by"][:6]),
                                   lb["never_reached"] or "")):
                self.ai_labels.setItem(r, c, QTableWidgetItem(str(v)))
            names.append(lb["name"])
        cur = self.ai_label.currentText()
        self.ai_label.clear()
        self.ai_label.addItems(names)
        if cur:
            self.ai_label.setCurrentText(cur)

    def do_ai_overview(self):
        def build():
            a = self._ai_args(True)
            return lambda: actions.ai_overview(**a)
        return self.act(build, self._ai_fill_labels)

    def do_ai_presets(self):
        return self.act(lambda: actions.ai_cai_presets)

    def _situation(self) -> dict:
        s = {"stance": self.ai_stance.currentText(), "frontline_balance": round(self.ai_front.value(), 3),
             "military_balance": round(self.ai_mil.value(), 3), "production_balance": round(self.ai_mil.value(), 3),
             "free_strength_balance": round(self.ai_front.value(), 3), "faction_standing": round(self.ai_fs.value(), 3),
             "turn_number": self.ai_turn.value(), "difficulty": self.ai_diff.currentText(),
             "is_neighbour": self.ai_neigh.isChecked(), "target_human": self.ai_human.isChecked(),
             "num_settlements": 6}
        s.update(_json(self.ai_more.text(), "More fields", {}) or {})
        return s

    def _label_name(self) -> str:
        name = self.ai_label.currentText().strip()
        if not name:
            raise ValueError("Name a label first (Show the AI overview lists them).")
        return name

    def do_ai_explain(self):
        def build():
            a, lab, sit = self._ai_args(), self._label_name(), self._situation()
            return lambda: actions.ai_cai_explain(a["mod"], lab, sit, base_data=a["base_data"], game=a["game"],
                                                  engine_source=a["engine_source"])
        return self.act(build)

    def do_ai_survey(self):
        def build():
            a, lab = self._ai_args(), self._label_name()
            return lambda: actions.ai_cai_survey(a["mod"], lab, base_data=a["base_data"], game=a["game"],
                                                 engine_source=a["engine_source"])
        return self.act(build)

    def do_ai_compare(self):
        def build():
            a, lab, other = self._ai_args(), self._label_name(), self.ai_other.text().strip()
            if not other:
                raise ValueError("Name what to compare with.")
            return lambda: actions.ai_cai_compare(a["mod"], {"label": lab}, _spec(other), base_data=a["base_data"],
                                                  game=a["game"], engine_source=a["engine_source"])
        return self.act(build)

    def do_ai_build(self):
        def build():
            a = self._ai_args(True)
            name = self.ai_new_name.text().strip()
            if not name:
                raise ValueError("Give the new label a name.")
            knobs = dict(_json(self.ai_knobs.text(), "Other settings", {}) or {})
            for key, box in (("aggression", self.ai_aggr), ("caution", self.ai_caution), ("loyalty", self.ai_loyal)):
                if box.value() >= 0:
                    knobs[key] = round(box.value(), 2)
            rules = _json(self.ai_rules.text(), "Per-faction rules")
            kw = dict(preset=self.ai_preset.currentText(), knobs=knobs or None,
                      factions=_csv(self.ai_factions.text()), personas=not self.ai_keep_personas.isChecked(),
                      replace=self.ai_replace.isChecked(), rules=rules, **a)
            return (lambda: actions.ai_cai_build(name=name, do_save=False, **kw),
                    lambda: actions.ai_cai_build(name=name, do_save=True, **kw))
        return self.act(build)

    def do_ai_assign(self):
        def build():
            a = self._ai_args(True)
            factions = _csv(self.ai_as_factions.text())
            if not factions:
                raise ValueError("Name the factions.")
            pers = {k: box.currentText() for k, box in (("building", self.ai_build_p), ("troops", self.ai_troop_p),
                                                         ("betrayal", self.ai_betray_p)) if box.currentText()}
            label = self.ai_label.currentText().strip() or None
            kw = dict(factions=factions, label=label, personas=pers or None, **a)
            return (lambda: actions.ai_assign(do_save=False, **kw), lambda: actions.ai_assign(do_save=True, **kw))
        return self.act(build)

    def do_ai_edit(self):
        def build():
            a, lab = self._ai_args(), self._label_name()
            ops = _json(self.ai_ops.toPlainText(), "Operations", [])
            ops = ops if isinstance(ops, list) else [ops]
            if not ops:
                raise ValueError("Write at least one operation.")
            return (lambda: actions.ai_cai_edit(label=lab, ops=ops, do_save=False, **a),
                    lambda: actions.ai_cai_edit(label=lab, ops=ops, do_save=True, **a))
        return self.act(build)

    def do_ai_copy(self):
        def build():
            a, lab, new = self._ai_args(), self._label_name(), self.ai_copy_name.text().strip()
            if not new:
                raise ValueError("Give the copy a name.")
            return (lambda: actions.ai_cai_copy(label=lab, new_name=new, do_save=False, **a),
                    lambda: actions.ai_cai_copy(label=lab, new_name=new, do_save=True, **a))
        return self.act(build)

    def do_ai_remove(self):
        def build():
            a, lab = self._ai_args(), self._label_name()
            return (lambda: actions.ai_cai_remove(label=lab, do_save=False, **a),
                    lambda: actions.ai_cai_remove(label=lab, do_save=True, **a))
        return self.act(build)

    def do_ai_globals(self):
        def build():
            a = self._ai_args()
            vals = _json(self.ai_globals.text(), "Globals")
            if not vals:
                raise ValueError("Write the globals to set as JSON.")
            return (lambda: actions.ai_cai_globals(values=vals, do_save=False, **a),
                    lambda: actions.ai_cai_globals(values=vals, do_save=True, **a))
        return self.act(build)

    def do_ai_new(self):
        def build():
            a = self.args(False)
            p = self.ai_new_preset.currentText()
            return (lambda: actions.ai_cai_new(preset=p, do_save=False, **a),
                    lambda: actions.ai_cai_new(preset=p, do_save=True, **a))
        return self.act(build)

    def do_ai_import_retail(self):
        def build():
            a = self.args(False)
            return (lambda: actions.ai_cai_import_retail(do_save=False, **a),
                    lambda: actions.ai_cai_import_retail(do_save=True, **a))
        return self.act(build)

    def do_ai_profile_export(self):
        def build():
            a, lab, out = self._ai_args(True), self._label_name(), self.ai_prof_out.text()
            if not out:
                raise ValueError("Choose where to write the profile.")
            of = self.ai_personas_of.text().strip() or None
            return (lambda: actions.ai_profile_export(label=lab, out=out, personas_of=of, do_save=False, **a),
                    lambda: actions.ai_profile_export(label=lab, out=out, personas_of=of, do_save=True, **a))
        return self.act(build)

    def do_ai_profile_import(self):
        def build():
            a, prof = self._ai_args(True), self.ai_prof_in.text()
            if not prof:
                raise ValueError("Choose a profile file.")
            kw = dict(profile=prof, as_name=self.ai_as_name.text().strip() or None,
                      remap=_json(self.ai_remap.text(), "Map factions"), drop_unknown=self.ai_drop.isChecked(),
                      assign=_csv(self.ai_prof_assign.text()), **a)
            return (lambda: actions.ai_profile_import(do_save=False, **kw),
                    lambda: actions.ai_profile_import(do_save=True, **kw))
        return self.act(build)

    # -- Battle AI ---------------------------------------------------------------------------
    def _bai_tab(self) -> QWidget:
        from .window import PathField, _box, _note, _row, _scroll
        self.bai_match = QLineEdit()
        self.bai_match.setPlaceholderText("Only paths containing, e.g. melee-manager")
        self.bai_changed = QCheckBox("Only settings the mod changes")
        show = _box("Battle AI settings (M2EX)",
                    _note("config_ai_battle.xml: the engine reads each setting by path and falls back to its default "
                          "when the path is missing or its value doesn't convert (\"0.5f\", \"true\" where it wants "
                          "1/0, \"15.0\" where it wants a whole number). This shows what it ends up with."),
                    _row("Filter", self.bai_match, self.bai_changed, stretch=False),
                    _row(self._button("Show the settings", self.do_bai_show),
                         self._button("Every setting the engine reads", self.do_bai_settings)))
        self.bai_values = QPlainTextEdit()
        self.bai_values.setPlaceholderText('{"gta/defend-line/formed-percentage": 75, '
                                           '"melee-manager/attack-dist-multiplier": null}')
        self.bai_values.setMaximumHeight(80)
        self.bai_preset = QComboBox()
        self.bai_preset.addItems(list(presets.BAI_PRESETS))
        self.bai_knobs = QLineEdit()
        self.bai_knobs.setPlaceholderText('{"aggression": 0.7, "missile_patience": 0.4}')
        self.bai_from = QComboBox()
        self.bai_from.addItems(list(schema.DIFFICULTIES))
        self.bai_from.setCurrentText("very_hard")
        change = _box("Change settings",
                      _note("null puts a setting back to the engine's default. A preset sets about 60 values from a "
                            "few settings, per difficulty. Filling copies the per-difficulty settings to the levels "
                            "M2EX added (very_easy, fair, extreme, hell) where the file lacks them."),
                      self.bai_values, _row(self._button("Preview these values", self.do_bai_set)),
                      _row("Preset", self.bai_preset, self.bai_knobs, self._button("Preview the preset", self.do_bai_preset),
                           stretch=False),
                      _row("Fill missing difficulties from", self.bai_from,
                           self._button("Preview filling", self.do_bai_fill)))
        self.form_faction = QLineEdit()
        self.form_faction.setPlaceholderText("Only formations this faction can use (optional)")
        self.form_ops = QPlainTextEdit()
        self.form_ops.setPlaceholderText('[{"op": "copy", "formation": "ai_triple_missiles_in_front", '
                                         '"name": "ai_english_line"}, {"op": "factions", "formation": '
                                         '"ai_english_line", "factions": ["england"]}]')
        self.form_ops.setMaximumHeight(80)
        forms = _box("Formations (both games)",
                     _note("descr_formations_ai.txt: the battle lines the AI forms. supported_factions gives a formation "
                           "to some factions only, which is how factions fight differently. A problem in one formation "
                           "stops the engine reading the rest of the file; the list shows which never load."),
                     _row("Faction", self.form_faction, self._button("Show the formations", self.do_formations),
                          stretch=False),
                     self.form_ops, _row(self._button("Preview the formation changes", self.do_formations_edit)))
        self.bai_prof_out = PathField("save", "Where to write the BAI profile (.json)", "AI profile (*.json)")
        self.bai_prof_in = PathField("file", "A BAI profile to apply", "AI profile (*.json)")
        self.bai_with_forms = QCheckBox("Include the formations")
        prof = _box("Battle AI profiles",
                    _row("Export to", self.bai_prof_out, self.bai_with_forms,
                         self._button("Preview exporting", self.do_bai_profile_export), stretch=False),
                    _row("Apply", self.bai_prof_in, self._button("Preview applying", self.do_bai_profile_apply),
                         stretch=False))
        ex = _box("AI settings in descr_ex.txt",
                  _row(self._button("Show them", self.do_descr_ex)))
        return _scroll(show, change, forms, prof, ex)

    def do_bai_show(self):
        def build():
            a = self._ai_args()
            m, ch = self.bai_match.text().strip(), self.bai_changed.isChecked()
            return lambda: actions.ai_bai_show(changed_only=ch, match=m, **a)
        return self.act(build)

    def do_bai_settings(self):
        def build():
            m, es = self.bai_match.text().strip(), self.ai_engine.text() or None
            return lambda: actions.ai_bai_settings(es, m)
        return self.act(build)

    def _bai_set(self, **kw):
        def build():
            a = self._ai_args()
            return (lambda: actions.ai_bai_set(do_save=False, **kw, **a),
                    lambda: actions.ai_bai_set(do_save=True, **kw, **a))
        return self.act(build)

    def do_bai_set(self):
        try:
            vals = _json(self.bai_values.toPlainText(), "Values")
        except ValueError as e:
            from .window import problem_text
            self.show_result(problem_text(e))
            return None
        return self._bai_set(values=vals)

    def do_bai_preset(self):
        try:
            knobs = _json(self.bai_knobs.text(), "Preset settings")
        except ValueError as e:
            from .window import problem_text
            self.show_result(problem_text(e))
            return None
        return self._bai_set(preset=self.bai_preset.currentText(), knobs=knobs)

    def do_bai_fill(self):
        return self._bai_set(fill_difficulties=self.bai_from.currentText())

    def do_formations(self):
        def build():
            a = self.args(False)
            f = self.form_faction.text().strip() or None
            return lambda: actions.ai_formations(faction=f, **a)
        return self.act(build)

    def do_formations_edit(self):
        def build():
            a = self.args(False)
            ops = _json(self.form_ops.toPlainText(), "Operations", [])
            ops = ops if isinstance(ops, list) else [ops]
            if not ops:
                raise ValueError("Write at least one operation.")
            return (lambda: actions.ai_formations_edit(ops=ops, do_save=False, **a),
                    lambda: actions.ai_formations_edit(ops=ops, do_save=True, **a))
        return self.act(build)

    def do_bai_profile_export(self):
        def build():
            a, out, wf = self._ai_args(), self.bai_prof_out.text(), self.bai_with_forms.isChecked()
            if not out:
                raise ValueError("Choose where to write the profile.")
            return (lambda: actions.ai_bai_profile_export(out=out, with_formations=wf, do_save=False, **a),
                    lambda: actions.ai_bai_profile_export(out=out, with_formations=wf, do_save=True, **a))
        return self.act(build)

    def do_bai_profile_apply(self):
        def build():
            a, prof = self._ai_args(), self.bai_prof_in.text()
            if not prof:
                raise ValueError("Choose a profile file.")
            return (lambda: actions.ai_bai_profile_apply(profile=prof, do_save=False, **a),
                    lambda: actions.ai_bai_profile_apply(profile=prof, do_save=True, **a))
        return self.act(build)

    def do_descr_ex(self):
        def build():
            a = self.args(False)
            return lambda: actions.ai_descr_ex(**a)
        return self.act(build)


class QLabelProxy(QWidget):
    """A line that says the label comes from the Label box above."""

    def __init__(self, combo: QComboBox, parent: Optional[QWidget] = None):
        super().__init__(parent)
        from PySide6.QtWidgets import QHBoxLayout, QLabel
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.lab = QLabel()
        lay.addWidget(self.lab)
        combo.currentTextChanged.connect(lambda t: self.lab.setText(t or "(none: personas only)"))
        self.lab.setText(combo.currentText() or "(none: personas only)")
