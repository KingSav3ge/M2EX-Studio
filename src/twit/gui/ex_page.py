"""The "Engine additions" page of the window: what M2EX and REX added.

It reaches the same functions as `twit ex ...` and the twit_ex_* MCP tools
(twit.ex.api through twit.actions). Results pane, preview and save are the
main window's own; this mixin only adds the page.

  * Switches: descr_caps_ex.txt and descr_ex.txt as a table - every key the
    engine reads, what it takes, the mod's value and what the engine makes
    of it. Type new values in the "New value" column (empty to switch a key
    off), preview, save.
  * Units: the M2EX/REX lines a mod uses, one unit in full, and forms for
    crowd spacing, dismounting, field replenishment and soldiers blocks.
  * Senates (REX): every senate with its offices, rewards and findings;
    changes as operations.
  * Counters and pools: event counters set and read, recruitment pools.
  * Script API: search the current Squirrel and Lua API of either game,
    list events, check the mod's scripts, copy the API from an engine
    checkout.

Written for this project.
"""
from __future__ import annotations

import json

from PySide6.QtWidgets import (QComboBox, QFormLayout, QLineEdit, QPlainTextEdit, QTableWidget, QTableWidgetItem,
                               QTabWidget, QWidget)

from .. import actions

SWITCH_FILES = ["descr_caps_ex.txt", "descr_ex.txt"]


class ExPages:
    """Mixed into MainWindow."""

    def _ex_tab(self) -> QWidget:
        from .window import PathField
        self.ex_engine = PathField("dir", "Optional: an engine checkout (read instead of TWIT's catalogue)")
        tabs = QTabWidget()
        tabs.addTab(self._ex_switches(), "Switches")
        tabs.addTab(self._ex_units(), "Units")
        tabs.addTab(self._ex_senate(), "Senates (REX)")
        tabs.addTab(self._ex_counters(), "Counters and pools")
        tabs.addTab(self._ex_api(), "Script API")
        self.ex_tabs = tabs
        return tabs

    def _ex_args(self, campaign: bool = False) -> dict:
        a = self.args(campaign)
        a["engine_source"] = self.ex_engine.text() or None
        return a

    # -- switches ------------------------------------------------------------------------
    def _ex_switches(self) -> QWidget:
        from .window import _box, _note, _row, _scroll
        self.ex_file = QComboBox()
        self.ex_file.addItems(SWITCH_FILES)
        self.ex_group = QComboBox()
        self.ex_group.addItem("(all)")
        from ..ex import switches
        self.ex_group.addItems(list(switches.GROUPS) + ["Other"])
        self.ex_match = QLineEdit()
        self.ex_match.setPlaceholderText("part of a key")
        self.ex_table = QTableWidget(0, 6)
        self.ex_table.setHorizontalHeaderLabels(["Key", "Takes", "Mod sets", "Engine uses", "Engine ships",
                                                 "New value"])
        self.ex_table.horizontalHeader().setStretchLastSection(True)
        self.ex_table.setMinimumHeight(300)
        look = _box("Engine switches",
                    _note("The M2EX and REX engines read descr_caps_ex.txt and descr_ex.txt line by line and skip "
                          "what they don't understand without a word in the game: a misspelt key, 'yes' where "
                          "only 'true' counts, a number out of range. This table shows what the engine actually "
                          "ends up with. Type a value in New value (leave it empty to switch a key off), then "
                          "Preview the change."),
                    _row("Engine source", self.ex_engine, stretch=False),
                    _row("File", self.ex_file, "Group", self.ex_group, "Key", self.ex_match,
                         self._button("Show", self.do_ex_switches),
                         self._button("Start this file", self.do_ex_switch_new,
                                      "A new file with every key, commented out"), stretch=False),
                    self.ex_table,
                    _row(self._button("Preview the new values", self.do_ex_switch_set)))
        return _scroll(look)

    def _ex_fill_switches(self, data) -> None:
        if not isinstance(data, dict):
            return
        rows = data.get("settings") or []
        self.ex_table.setRowCount(0)
        for r in rows:
            i = self.ex_table.rowCount()
            self.ex_table.insertRow(i)
            vals = [r["key"], r.get("takes", ""), r.get("mod_sets", "") or (
                f"({r['commented_out']} off)" if r.get("commented_out") else ""),
                r.get("engine_uses", "") if r.get("mod_sets") else "", str(r.get("engine_ships") or "")]
            for j, v in enumerate(vals):
                it = QTableWidgetItem(str(v))
                it.setFlags(it.flags() & ~it.flags().__class__.ItemIsEditable)
                if r.get("why") and j == 3:
                    it.setToolTip(r["why"])
                if r.get("about"):
                    it.setToolTip(r["about"])
                self.ex_table.setItem(i, j, it)
            self.ex_table.setItem(i, 5, QTableWidgetItem(""))
        self.ex_table.resizeColumnsToContents()

    def do_ex_switches(self):
        def build():
            a = self._ex_args()
            g = self.ex_group.currentText()
            f, m = self.ex_file.currentText(), self.ex_match.text().strip()
            return lambda: actions.ex_switches(file=f, group=None if g == "(all)" else g, match=m, **a)
        return self.act(build, self._ex_fill_switches)

    def _ex_new_values(self) -> dict:
        out = {}
        for i in range(self.ex_table.rowCount()):
            new = self.ex_table.item(i, 5)
            if new is None:
                continue
            t = new.text()
            if t == "":
                continue
            key = self.ex_table.item(i, 0).text()
            out[key] = None if t.strip().lower() in ("off", "-", "none") else t.strip()
        return out

    def do_ex_switch_set(self):
        def build():
            a = self._ex_args()
            vals = self._ex_new_values()
            if not vals:
                raise ValueError("Type a value in the New value column first (off, none or - switches a key off).")
            f = self.ex_file.currentText()
            return (lambda: actions.ex_switch_set(values=vals, file=f, do_save=False, **a),
                    lambda: actions.ex_switch_set(values=vals, file=f, do_save=True, **a))
        return self.act(build)

    def do_ex_switch_new(self):
        def build():
            a, f = self._ex_args(), self.ex_file.currentText()
            return (lambda: actions.ex_switch_new(file=f, do_save=False, **a),
                    lambda: actions.ex_switch_new(file=f, do_save=True, **a))
        return self.act(build)

    # -- units ---------------------------------------------------------------------------
    def _ex_units(self) -> QWidget:
        from .window import _box, _note, _row, _scroll
        self.exu_unit = QLineEdit()
        self.exu_unit.setPlaceholderText("unit type, as in export_descr_unit.txt")
        self.exu_feature = QLineEdit()
        self.exu_feature.setPlaceholderText("dismount_model, spacing_factor, soldiers, can_dismount ...")
        look = _box("What the mod uses",
                    _note("M2EX and REX added lines to export_descr_unit.txt: dismounting (Medieval II), crowd "
                          "spacing, several models per unit (a soldiers block), field replenishment, new "
                          "attributes, higher limits. The engine reads a unit's lines in a fixed order, so a line "
                          "in the wrong place is not read; the findings say where."),
                    _row("Unit", self.exu_unit, "Feature", self.exu_feature,
                         self._button("Show", self.do_ex_units), stretch=False))
        self.exu_sf = QLineEdit()
        self.exu_sf.setPlaceholderText("base spacing (vanilla 1.25)")
        self.exu_status = QLineEdit()
        self.exu_status.setPlaceholderText("8 numbers, or empty")
        self.exu_fatigue = QLineEdit()
        self.exu_fatigue.setPlaceholderText("6 numbers, or empty")
        self.exu_morale = QLineEdit()
        self.exu_morale.setPlaceholderText("7 numbers, or empty")
        sp = QFormLayout()
        sp.addRow("spacing_factor", self.exu_sf)
        sp.addRow("status_spacing", self.exu_status)
        sp.addRow("fatigue_spacing", self.exu_fatigue)
        sp.addRow("morale_spacing", self.exu_morale)
        spacing = _box("Crowd spacing", _note("Lower spreads the men less in melee. Empty boxes are left as they "
                                              "are."), sp, _row(self._button("Preview", self.do_ex_spacing)))
        self.exu_dmodel = QLineEdit()
        self.exu_dmodel.setPlaceholderText("battle model of the men on foot")
        self.exu_das = QLineEdit()
        self.exu_das.setPlaceholderText("optional: an infantry unit whose weapons they use on foot")
        self.exu_dattack = QLineEdit()
        self.exu_dattack.setPlaceholderText("attack, charge  e.g. 10, 4")
        self.exu_darmour = QLineEdit()
        self.exu_darmour.setPlaceholderText("armour, defence, shield  e.g. 7, 5, 4")
        dm = QFormLayout()
        dm.addRow("dismount_model", self.exu_dmodel)
        dm.addRow("dismount_as", self.exu_das)
        dm.addRow("dismount_attack", self.exu_dattack)
        dm.addRow("dismount_armour", self.exu_darmour)
        dismount = _box("Dismounting (Medieval II)",
                        _note("Marks the unit can_dismount (a mod's cavalry dismounts only when marked) and adds the "
                              "lines you fill in."), dm, _row(self._button("Preview", self.do_ex_dismount)))
        self.exu_rate = QLineEdit()
        self.exu_rate.setPlaceholderText("0-100, percent of full strength a turn (0 = never)")
        self.exu_models = QLineEdit()
        self.exu_models.setPlaceholderText("models for the default pool, comma separated")
        more = _box("Replenishment and soldier variety",
                    _row("replenish_rate", self.exu_rate, self._button("Preview", self.do_ex_replenish)),
                    _row("soldiers block", self.exu_models, self._button("Preview", self.do_ex_soldiers)),
                    _note("A soldiers block replaces the soldier line (and armour_ug lines): each man gets one of "
                          "the models; the soldier line's model stays the skeleton."))
        self.exu_ops = QPlainTextEdit()
        self.exu_ops.setPlaceholderText('Any operations as JSON, e.g. [{"op": "set", "unit": "Mailed Knights", '
                                        '"key": "replenish_rate", "value": 5}]')
        self.exu_ops.setMaximumHeight(90)
        raw = _box("Operations", self.exu_ops, _row(self._button("Preview", self.do_ex_units_ops)))
        return _scroll(look, spacing, dismount, more, raw)

    def do_ex_units(self):
        def build():
            a = self._ex_args()
            u, f = self.exu_unit.text().strip() or None, self.exu_feature.text().strip() or None
            return lambda: actions.ex_units(unit=u, feature=f, **a)
        return self.act(build)

    def _ex_units_edit(self, ops):
        def build():
            a = self._ex_args()
            if not ops:
                raise ValueError("Nothing to change: fill in a box first.")
            return (lambda: actions.ex_units_edit(ops=ops, do_save=False, **a),
                    lambda: actions.ex_units_edit(ops=ops, do_save=True, **a))
        return self.act(build)

    def _unit_name(self) -> str:
        u = self.exu_unit.text().strip()
        if not u:
            raise ValueError("Name the unit first.")
        return u

    @staticmethod
    def _nums(text: str):
        t = text.replace(",", " ").split()
        return [float(x) for x in t]

    def do_ex_spacing(self):
        try:
            op = {"op": "spacing", "unit": self._unit_name()}
            if self.exu_sf.text().strip():
                op["spacing_factor"] = float(self.exu_sf.text())
            for k, box in (("status_spacing", self.exu_status), ("fatigue_spacing", self.exu_fatigue),
                           ("morale_spacing", self.exu_morale)):
                if box.text().strip():
                    op[k] = self._nums(box.text())
        except ValueError as e:
            from .window import problem_text
            self.show_result(problem_text(e))
            return None
        return self._ex_units_edit([op] if len(op) > 2 else [])

    def do_ex_dismount(self):
        try:
            op = {"op": "dismount", "unit": self._unit_name()}
            if self.exu_dmodel.text().strip():
                op["model"] = self.exu_dmodel.text().strip()
            if self.exu_das.text().strip():
                op["as"] = self.exu_das.text().strip()
            if self.exu_dattack.text().strip():
                op["attack"] = [int(x) for x in self._nums(self.exu_dattack.text())]
            if self.exu_darmour.text().strip():
                op["armour"] = [int(x) for x in self._nums(self.exu_darmour.text())]
        except ValueError as e:
            from .window import problem_text
            self.show_result(problem_text(e))
            return None
        return self._ex_units_edit([op])

    def do_ex_replenish(self):
        try:
            op = {"op": "replenish", "unit": self._unit_name(), "rate": float(self.exu_rate.text())}
        except ValueError as e:
            from .window import problem_text
            self.show_result(problem_text(e))
            return None
        return self._ex_units_edit([op])

    def do_ex_soldiers(self):
        try:
            models = [x.strip() for x in self.exu_models.text().split(",") if x.strip()]
            op = {"op": "soldiers", "unit": self._unit_name()}
            if models:
                op["default"] = models
        except ValueError as e:
            from .window import problem_text
            self.show_result(problem_text(e))
            return None
        return self._ex_units_edit([op])

    def do_ex_units_ops(self):
        try:
            t = self.exu_ops.toPlainText().strip()
            ops = json.loads(t) if t else []
            ops = ops if isinstance(ops, list) else [ops]
        except json.JSONDecodeError as e:
            from .window import problem_text
            self.show_result(problem_text(ValueError(f"Operations: not valid JSON ({e})")))
            return None
        return self._ex_units_edit(ops)

    # -- senate --------------------------------------------------------------------------
    def _ex_senate(self) -> QWidget:
        from .window import _box, _note, _row, _scroll
        self.exs_ops = QPlainTextEdit()
        self.exs_ops.setPlaceholderText(
            '[{"op": "add_senate", "name": "hellenic_senate", "copy_of": "roman_senate", "superfactions": '
            '["macedon"]},\n {"op": "set", "path": ["senate hellenic_senate"], "key": "superfaction_mode", '
            '"value": "active"},\n {"op": "add_block", "path": ["senate hellenic_senate", "offices"], "head": '
            '"office Strategos", "lines": {"slot": "consul", "rank": 70, "quantity": 2, "duration": 4}}]')
        self.exs_ops.setMinimumHeight(140)
        box = _box("Senates (REX: descr_senate_ex.txt)",
                   _note("REX lets every superfaction run its own senate, with its own offices, elections, rewards "
                         "and wording. Show lists each senate and what is wrong; changes are operations on a block "
                         "named by its path (see docs/EX.md)."),
                   _row(self._button("Show the senates", self.do_ex_senate)),
                   self.exs_ops,
                   _row(self._button("Preview the operations", self.do_ex_senate_edit)))
        return _scroll(box)

    def do_ex_senate(self):
        def build():
            a = self.args(True)
            return lambda: actions.ex_senate(**a)
        return self.act(build)

    def do_ex_senate_edit(self):
        def build():
            a = self.args(True)
            t = self.exs_ops.toPlainText().strip()
            ops = json.loads(t) if t else []
            ops = ops if isinstance(ops, list) else [ops]
            if not ops:
                raise ValueError("Write at least one operation.")
            return (lambda: actions.ex_senate_edit(ops=ops, do_save=False, **a),
                    lambda: actions.ex_senate_edit(ops=ops, do_save=True, **a))
        return self.act(build)

    # -- counters and pools --------------------------------------------------------------
    def _ex_counters(self) -> QWidget:
        from .window import _box, _note, _row, _scroll
        self.exc_match = QLineEdit()
        self.exc_match.setPlaceholderText("part of a counter name")
        self.exp_unit = QLineEdit()
        self.exp_unit.setPlaceholderText("a unit, or empty for all")
        c = _box("Event counters",
                 _note("Where the campaign script, descr_strat, scripts, buildings, units and senates set and read "
                       "each event counter. One that is read and never set keeps what waits on it from ever "
                       "happening."),
                 _row("Name", self.exc_match, self._button("Show", self.do_ex_counters), stretch=False))
        p = _box("Recruitment pools",
                 _note("recruit_pool lines in export_descr_buildings.txt (both games), and capabilities only the "
                       "other game reads."),
                 _row("Unit", self.exp_unit, self._button("Show", self.do_ex_pools), stretch=False))
        return _scroll(c, p)

    def do_ex_counters(self):
        def build():
            a, m = self.args(True), self.exc_match.text().strip()
            return lambda: actions.ex_counters(match=m, **a)
        return self.act(build)

    def do_ex_pools(self):
        def build():
            a, u = self._ex_args(), self.exp_unit.text().strip() or None
            return lambda: actions.ex_pools(unit=u, **a)
        return self.act(build)

    # -- script API ----------------------------------------------------------------------
    def _ex_api(self) -> QWidget:
        from .window import _box, _note, _row, _scroll
        self.exa_query = QLineEdit()
        self.exa_query.setPlaceholderText("a name or word, e.g. eventCounter, dismount, recruit")
        self.exa_game = QComboBox()
        self.exa_game.addItems(["m2ex", "rex"])
        self.exa_lang = QComboBox()
        self.exa_lang.addItems(["both", "squirrel", "lua"])
        s = _box("The current script API",
                 _note("Each engine build writes its own API: api.d.nut for Squirrel and eop.lua for Lua, per game. "
                       "Copy them once from an engine checkout (Engine source above, then Copy the API), and run it "
                       "again after each engine update."),
                 _row("Search", self.exa_query, "Game", self.exa_game, "Language", self.exa_lang,
                      self._button("Search", self.do_ex_api), stretch=False),
                 _row(self._button("Events", self.do_ex_api_events),
                      self._button("Check the mod's scripts", self.do_ex_script_check),
                      self._button("Copy the API from the engine source", self.do_ex_api_sync)))
        e = _box("EOP (M2TWEOP) mods",
                 _note("An EOP mod runs its Lua plugin from eopData/eopScripts. Check it against this engine's EOP "
                       "layer, or turn it into a draft Squirrel module for the game chosen above (M2EX and REX get "
                       "their own copy). The draft goes into the mod as script/modules/eop_<name>.nut."),
                 _row(self._button("Check the EOP mod", self.do_ex_eop),
                      self._button("Convert its Lua to Squirrel", self.do_ex_eop_convert)))
        self.exb_build = QLineEdit()
        self.exb_build.setPlaceholderText("a build commit, or empty for the exe in the game folder")
        b = _box("Engine builds and limits",
                 _note("Campaign-script events, conditions and commands per game, read from the engine source (the "
                       "search above's word and game). Builds: what each engine build the team runs lacks next to "
                       "the newest source, and what this mod uses that one build doesn't know."),
                 _row(self._button("Script names", self.do_ex_facts), self._button("Builds", self.do_ex_builds),
                      self._button("Limits", self.do_ex_limits),
                      self._button("Read from the engine source", self.do_ex_facts_scan)),
                 _row("Build", self.exb_build, self._button("Check the mod against it", self.do_ex_build_check),
                      stretch=False))
        return _scroll(s, e, b)

    def do_ex_facts(self):
        def build():
            q, g, es = self.exa_query.text().strip(), self.exa_game.currentText(), self.ex_engine.text() or None
            return lambda: actions.ex_facts(q, g, "", 60, es)
        return self.act(build)

    def do_ex_builds(self):
        def build():
            b = self.exb_build.text().strip()
            return lambda: actions.ex_builds(b)
        return self.act(build)

    def do_ex_limits(self):
        def build():
            q, g = self.exa_query.text().strip(), self.exa_game.currentText()
            return lambda: actions.ex_limits(q, g)
        return self.act(build)

    def do_ex_facts_scan(self):
        def build():
            es = self.ex_engine.text()
            if not es:
                raise ValueError("Choose the engine checkout in Engine source (Switches tab) first.")
            return (lambda: actions.ex_facts_scan(es, True, False), lambda: actions.ex_facts_scan(es, True, True))
        return self.act(build)

    def do_ex_build_check(self):
        def build():
            a = self.args(True)
            b = self.exb_build.text().strip()
            return lambda: actions.ex_build_check(a["mod"], a.get("base_data"), a.get("game"), b, "",
                                                  a.get("campaign"))
        return self.act(build)

    def do_ex_eop(self):
        def build():
            a = self._ex_args()
            g = a.get("game") or self.exa_game.currentText()
            a["game"] = g
            return lambda: actions.ex_eop(**a)
        return self.act(build)

    def do_ex_eop_convert(self):
        def build():
            a = self._ex_args()
            g, es = self.exa_game.currentText(), a.get("engine_source")
            return (lambda: actions.ex_eop_convert(a["mod"], g, None, a["mod"], es, False),
                    lambda: actions.ex_eop_convert(a["mod"], g, None, a["mod"], es, True))
        return self.act(build)

    def do_ex_api(self):
        def build():
            q, g, lang = self.exa_query.text().strip(), self.exa_game.currentText(), self.exa_lang.currentText()
            es = self.ex_engine.text() or None
            return lambda: actions.ex_api(q, g, lang, 40, es)
        return self.act(build)

    def do_ex_api_events(self):
        def build():
            g = self.exa_game.currentText()
            lang = "lua" if self.exa_lang.currentText() == "lua" else "squirrel"
            m, es = self.exa_query.text().strip(), self.ex_engine.text() or None
            return lambda: actions.ex_api_events(g, lang, m, es)
        return self.act(build)

    def do_ex_script_check(self):
        def build():
            a = self._ex_args()
            return lambda: actions.ex_script_check(**a)
        return self.act(build)

    def do_ex_api_sync(self):
        def build():
            es = self.ex_engine.text()
            if not es:
                raise ValueError("Choose the engine checkout in Engine source (Switches tab) first.")
            return (lambda: actions.ex_api_sync(es, False), lambda: actions.ex_api_sync(es, True))
        return self.act(build)
