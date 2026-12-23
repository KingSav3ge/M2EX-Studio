"""The window's 0.9 pages: script templates, test packs, and engine edits.

They reach the same functions as `twex script templates|template|template-add|lint`,
`twex testpack ...`, `twex features` and `twex engine mod-*|add|edit-data|trigger-add|branch*|
remote-build|vm-check`, and the matching MCP tools (all through twex.actions). Results pane,
preview and save are the main window's own; this mixin only adds the pages.

  * Script templates: KingSav3ge's M2EX Script Templates in a table (search, what each needs),
    one template's settings and source, add them with what they need to a game folder, and the
    three Squirrel checkers on a file or folder.
  * Test packs: start one in the testing hub's format, check, list (and which the installed
    build can run), install into a mod with undo, fill in the report; the feature scan.
  * Engine edits: event drafts (validate, render, put into a mod), additions to an engine branch
    (conditions, EDB conditions, script commands, Squirrel bindings, native events), data edits
    and trait or ancillary triggers, the branch repository, and building on a Windows machine
    over SSH.

Written for this project.
"""
from __future__ import annotations

import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QLineEdit, QPlainTextEdit, QTableWidget, QTableWidgetItem,
                               QTabWidget, QWidget)

from .. import actions

EVENT_EXAMPLE = {"name": "FactionGoldenAge", "port": "m2ex", "kind": "native", "trigger_source": "state",
                 "context": "faction", "conditions": ["FactionIsLocal"],
                 "actions": [{"action": "set_event_counter", "counter": "faction_golden_age", "value": 1}]}
ADD_EXAMPLES = {
    "condition": {"name": "ModTestCharacterPresent", "port": "both", "context": "character",
                  "requirements": "character_record", "expression": "et.character_record() != null",
                  "description": "True when the event carries a character.", "sample": "ModTestCharacterPresent"},
    "edb-condition": {"name": "mod_test_is_capital", "port": "both",
                      "expression": "context.get_settlement().is_this_the_capital()", "description": "Is the capital"},
    "script-command": {"name": "mod_test_noop", "port": "both", "file": "script_campaign.cpp",
                       "description": "Does nothing yet", "sample": "mod_test_noop"},
    "squirrel-api": {"name": "modTestApi", "port": "both", "target": "game", "returns": "bool",
                     "params": [{"name": "value", "type": "int", "description": "Input value."}],
                     "body": "return value > 0;", "description": "Test binding.",
                     "returns_description": "True for a positive value."},
    "event": {"name": "FactionGoldenAgeNative", "port": "both", "kind": "native", "trigger_source": "native_hook",
              "hook": "faction_turn_start", "conditions": ["FactionIsLocal"],
              "actions": [{"action": "set_event_counter", "counter": "faction_golden_age", "value": 1}]},
}
TRIGGER_EXAMPLE = {"name": "MOD_Trait_Trigger", "target": "trait", "when_to_test": "CharacterTurnStart",
                   "conditions": [{"condition": "IsGeneral"}],
                   "effects": [{"trait": "GoodCommander", "points": 1, "chance": 20}]}
EDIT_EXAMPLE = {"operations": [{"op": "replace", "target": "edb", "old": "cost 100", "new": "cost 150"}]}


def _json_box(example) -> QPlainTextEdit:
    box = QPlainTextEdit()
    box.setPlainText(json.dumps(example, indent=2))
    box.setMinimumHeight(140)
    return box


def _read_json(box: QPlainTextEdit, what: str):
    try:
        return json.loads(box.toPlainText())
    except json.JSONDecodeError as e:
        raise ValueError(f"The {what} isn't valid JSON: {e}")


class BuildPages:
    """Mixed into MainWindow."""

    # -- script templates ------------------------------------------------------------------
    def _templates_tab(self) -> QWidget:
        from .window import PathField, _box, _note, _row, _scroll
        self.tpl_query = QLineEdit()
        self.tpl_query.setPlaceholderText("part of a name or what it does, such as faith")
        self.tpl_table = QTableWidget(0, 3)
        self.tpl_table.setHorizontalHeaderLabels(["Template", "Needs", "What it does"])
        self.tpl_table.horizontalHeader().setStretchLastSection(True)
        self.tpl_table.setMinimumHeight(260)
        self.tpl_table.itemSelectionChanged.connect(self._tpl_selected)
        self.tpl_source = QCheckBox("With its source")
        self.tpl_game = QComboBox()
        self.tpl_game.addItem("M2EX (Medieval II)", "m2ex")
        self.tpl_game.addItem("REX (Rome)", "rex")
        self.tpl_game.setToolTip("Each engine has its own set, written for it")
        look = _box("KingSav3ge's script templates",
                    _note("Squirrel modules by KingSav3ge / Ian Cameron (MIT licence), from Deus Lo Vult: "
                          "Ascendance, in two sets: 67 for M2EX and 61 for REX. AI, realm and economy, faith or "
                          "culture, characters, names, world and victory, UI. Pick one to see its settings and what "
                          "it needs."),
                    _row("Set", self.tpl_game, stretch=False),
                    _row("Search", self.tpl_query, self._button("List", self.do_templates),
                         self._button("Show the one picked", self.do_template), self.tpl_source, stretch=False),
                    self.tpl_table)
        self.tpl_folder = PathField("dir", "The game folder: the game loads script/modules from there, under every mod")
        self.tpl_names = QLineEdit()
        self.tpl_names.setPlaceholderText("template names, comma separated (picking rows fills this)")
        self.tpl_optional = QCheckBox("Also the ones they can use but don't need")
        add = _box("Add templates to a game",
                   _note("Adds the templates of the set picked above, and every template they need, to "
                         "FOLDER/script/m2ex or FOLDER/script/rex, with the loader (script/modules/00_compat.nut) "
                         "that picks the set and the panel kit's renderer when it is needed. Then fill in each "
                         "one's data table, give them your own prefix, and set MOD in 00_compat.nut."),
                   _row("Folder", self.tpl_folder, stretch=False),
                   _row("Templates", self.tpl_names, self.tpl_optional,
                        self._button("Preview adding them", self.do_template_add), stretch=False))
        self.tset_table = QTableWidget(0, 3)
        self.tset_table.setHorizontalHeaderLabels(["Setting", "Value", "What the script says about it"])
        self.tset_table.horizontalHeader().setStretchLastSection(True)
        self.tset_table.setMinimumHeight(240)
        self.tset_says = _note("")
        self._tset = None
        fill = _box("A template's settings",
                    _note("The settings at the top of the first template named above: from the copy in the folder, or as it is "
                          "shipped. Change the values, then add the template with them, or change the copy that is there. "
                          "Lists are written [1, 2]. Longer data tables stay in the file."),
                    _row(self._button("Show its settings", self.do_template_settings),
                         self._button("Preview changing the copy in the folder", self.do_template_settings_save)),
                    self.tset_says, self.tset_table)
        self.lint_path = PathField("dir", "A .nut file or a folder of them (such as GAME/script/modules)")
        self.lint_strict = QCheckBox("Strict names")
        self.lint_only = QComboBox()
        self.lint_only.addItems(["all three", "pitfalls", "lint", "freevars"])
        lint = _box("Check Squirrel scripts",
                    _note("The templates' three checkers: pitfalls (what stops M2EX scripts compiling or working), "
                          "brackets and strings, and names never declared. They point at lines to look at."),
                    _row("Scripts", self.lint_path, stretch=False),
                    _row("Checks", self.lint_only, self.lint_strict, self._button("Check", self.do_script_lint),
                         stretch=False))
        return _scroll(look, add, fill, lint)

    def _tpl_fill(self, data) -> None:
        if not isinstance(data, dict) or "templates" not in data:
            return
        self.tpl_table.setRowCount(0)
        for r in data["templates"]:
            i = self.tpl_table.rowCount()
            self.tpl_table.insertRow(i)
            for j, v in enumerate((r["name"], ", ".join(r["needs"]), r["about"])):
                it = QTableWidgetItem(v)
                it.setToolTip(r["about"])
                self.tpl_table.setItem(i, j, it)
        self.tpl_table.resizeColumnToContents(0)

    def _tpl_selected(self) -> None:
        rows = sorted({i.row() for i in self.tpl_table.selectedItems()})
        names = [self.tpl_table.item(r, 0).text() for r in rows if self.tpl_table.item(r, 0)]
        if names:
            self.tpl_names.setText(", ".join(names))

    def do_templates(self):
        def build():
            q, g = self.tpl_query.text().strip(), self.tpl_game.currentData()
            return lambda: actions.script_templates(q, g)
        return self.act(build, self._tpl_fill)

    def do_template(self):
        def build():
            names = [x.strip() for x in self.tpl_names.text().split(",") if x.strip()] or \
                [self.tpl_query.text().strip()]
            if not names or not names[0]:
                raise ValueError("Pick a template in the table, or type its name in Search.")
            src, g = self.tpl_source.isChecked(), self.tpl_game.currentData()
            return lambda: actions.script_template(names[0], src, g)
        return self.act(build)

    def do_template_add(self):
        def build():
            folder = self.tpl_folder.text()
            names = [x.strip() for x in self.tpl_names.text().split(",") if x.strip()]
            if not folder or not names:
                raise ValueError("Choose the game folder and at least one template.")
            opt, g = self.tpl_optional.isChecked(), self.tpl_game.currentData()
            new = self.changed_settings()
            filled = {self._tset[0]: new} if new and self._tset[0] in names and self._tset[1] == g else None
            return (lambda: actions.script_template_add(folder, names, opt, False, g, filled),
                    lambda: actions.script_template_add(folder, names, opt, True, g, filled))
        return self.act(build)

    # -- a template's settings ------------------------------------------------------------------
    def do_template_settings(self):
        def build():
            names = [x.strip() for x in self.tpl_names.text().split(",") if x.strip()]
            if not names:
                raise ValueError("Pick a template in the table first.")
            name, folder, g = names[0], self.tpl_folder.text(), self.tpl_game.currentData()
            self._tset_asked = (name, g)
            return lambda: actions.script_settings(folder, name, game=g)

        def fill(data):
            from ..script.settings import write
            self._tset = (*self._tset_asked, {})
            self.tset_says.setText("The script says: " + data["says"] if data["says"] else data["note"])
            self.tset_table.setRowCount(0)
            for r in data["settings"]:
                i = self.tset_table.rowCount()
                self.tset_table.insertRow(i)
                text = r["value"] if r["kind"] == "text" else write(r["kind"], r["value"])
                self._tset[2][r["setting"]] = text
                for j, v in enumerate((r["setting"], text, r["about"])):
                    it = QTableWidgetItem(v)
                    it.setToolTip(r["about"] or r["kind"])
                    if j != 1:
                        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                    self.tset_table.setItem(i, j, it)
            self.tset_table.resizeColumnToContents(0)
            self.tset_table.setColumnWidth(1, 220)
        return self.act(build, fill)

    def changed_settings(self) -> dict:
        """{setting: the text typed} for the rows that differ from what was shown"""
        out = {}
        for r in range(self.tset_table.rowCount() if self._tset else 0):
            key, new = self.tset_table.item(r, 0).text(), self.tset_table.item(r, 1).text()
            if new != self._tset[2][key]:
                out[key] = new
        return out

    def do_template_settings_save(self):
        def build():
            new = self.changed_settings()
            if not new:
                raise ValueError("Show a template's settings and change a value first.")
            name, g, folder = self._tset[0], self._tset[1], self.tpl_folder.text()
            if not folder:
                raise ValueError("Choose the game folder.")
            return (lambda: actions.script_settings(folder, name, new, False, g),
                    lambda: actions.script_settings(folder, name, new, True, g))
        return self.act(build)

    def do_script_lint(self):
        def build():
            path = self.lint_path.text()
            if not path:
                raise ValueError("Choose a .nut file or a folder of them.")
            only = self.lint_only.currentText()
            checks = None if only == "all three" else [only]
            strict = self.lint_strict.isChecked()
            return lambda: actions.script_lint(path, checks, strict)
        return self.act(build)

    # -- test packs and the feature scan -----------------------------------------------------------
    def _testpack_tab(self) -> QWidget:
        from .window import PathField, _box, _note, _row, _scroll
        self.tp_folder = PathField("dir", "Where your test packs live (each in its own folder with a pack.json)")
        self.tp_id = QLineEdit()
        self.tp_id.setPlaceholderText("such as m2ex-dismount-basics")
        self.tp_engine = QComboBox()
        self.tp_engine.addItems(["m2ex", "rex"])
        self.tp_install = QComboBox()
        self.tp_install.addItems(["overlay", "modfolder"])
        self.tp_features = QLineEdit()
        self.tp_features.setPlaceholderText("build features it needs, comma separated, such as message_prompt")
        new = _box("Test packs (the REX/M2EX testing hub's format)",
                   _note("A pack tries one engine feature: pack.json with its tests, and either an overlay (files "
                         "copied into a mod) or a whole small mod. Packs must not carry the commercial game's "
                         "files."),
                   _row("Packs folder", self.tp_folder, stretch=False),
                   _row("New pack", self.tp_id, self.tp_engine, self.tp_install, stretch=False),
                   _row("Needs", self.tp_features, self._button("Preview the new pack", self.do_testpack_new),
                        stretch=False))
        self.tp_pack = PathField("dir", "One pack's folder")
        self.tp_dest = PathField("dir", "The mod to install an overlay into (or the new folder for a mod pack)")
        self.tp_game = PathField("dir", "Optional: the game folder with REX.exe or M2EX.exe")
        self.tp_result = QComboBox()
        self.tp_result.addItems(["", "PASS", "FAIL", "PARTIAL", "BLOCKED"])
        use = _box("Use a pack",
                   _row("Pack", self.tp_pack, self._button("Check it", self.do_testpack_check), stretch=False),
                   _row("Game", self.tp_game, self._button("Which packs can it run", self.do_testpack_list),
                        stretch=False),
                   _row("Into", self.tp_dest, self._button("Preview installing", self.do_testpack_install),
                        stretch=False),
                   _row("Result", self.tp_result, self._button("Fill in the report", self.do_testpack_report),
                        stretch=False))
        self.fs_mod = PathField("dir", "A mod folder")
        self.fs_used = QCheckBox("Only what it uses")
        self.fs_used.setChecked(True)
        scan = _box("Feature scan",
                    _note("Which catalogued REX/M2EX features a mod names in its scripts and files (the testing "
                          "hub's scanner): commands, conditions, events and engine files. It finds where a feature "
                          "is named, not whether it works."),
                    _row("Mod", self.fs_mod, self.fs_used, self._button("Scan", self.do_feature_scan),
                         stretch=False))
        self.kit_folder = PathField("dir", "Where to make them, one folder each")
        self.kit_which = QComboBox()
        self.kit_which.addItem("all six", None)
        for k, t in (("mixed-model", "a battle model mixed from two"), ("own-place-model", "a settlement with its own model"),
                     ("renamed-faction", "a renamed faction"), ("joined-regions", "two regions joined"),
                     ("copied-campaign", "a copied campaign"), ("larger-map", "a larger map")):
            self.kit_which.addItem(t, k)
        kit = _box("Test mods for TWEX's own changes",
                   _note("Some changes can only be proven in the game. This makes a small mod for each, from the files of the game "
                         "folder (Base data above), with a list of what to look for. TWEX doesn't put them in the game or start "
                         "it: copy a folder into the game's mods folder when you want to try it."),
                   _row("Into", self.kit_folder, stretch=False),
                   _row("Which", self.kit_which, self._button("Preview the test mods", self.do_testpack_kit)))
        return _scroll(kit, new, use, scan)

    def do_testpack_kit(self):
        def build():
            folder, base, which = self.kit_folder.text(), self.base.text().strip(), self.kit_which.currentData()
            if not folder or not base:
                raise ValueError("Choose the folder to make them in, and the game folder as Base data at the top.")
            w = [which] if which else None
            return (lambda: actions.testpack_kit(folder, base, w, None, False), lambda: actions.testpack_kit(folder, base, w, None, True))
        return self.act(build)

    def do_testpack_new(self):
        def build():
            folder, pid = self.tp_folder.text(), self.tp_id.text().strip()
            if not folder or not pid:
                raise ValueError("Choose the packs folder and type the new pack's id.")
            eng, inst = self.tp_engine.currentText(), self.tp_install.currentText()
            feats = [x.strip() for x in self.tp_features.text().split(",") if x.strip()]
            return (lambda: actions.testpack_new(folder, pid, eng, inst, feats, None, "", False),
                    lambda: actions.testpack_new(folder, pid, eng, inst, feats, None, "", True))
        return self.act(build)

    def do_testpack_check(self):
        def build():
            pack = self.tp_pack.text()
            if not pack:
                raise ValueError("Choose a pack's folder.")
            return lambda: actions.testpack_check(pack)
        return self.act(build)

    def do_testpack_list(self):
        def build():
            folder = self.tp_folder.text() or self.tp_pack.text()
            if not folder:
                raise ValueError("Choose the packs folder.")
            game = self.tp_game.text() or None
            return lambda: actions.testpack_list(folder, game)
        return self.act(build)

    def do_testpack_install(self):
        def build():
            pack, dest = self.tp_pack.text(), self.tp_dest.text()
            if not pack or not dest:
                raise ValueError("Choose the pack and where it goes.")
            return (lambda: actions.testpack_install(pack, dest, False),
                    lambda: actions.testpack_install(pack, dest, True))
        return self.act(build)

    def do_testpack_report(self):
        def build():
            pack = self.tp_pack.text()
            if not pack:
                raise ValueError("Choose a pack's folder.")
            game, result = self.tp_game.text() or None, self.tp_result.currentText()
            return lambda: actions.testpack_report(pack, game, result)
        return self.act(build)

    def do_feature_scan(self):
        def build():
            mod = self.fs_mod.text() or self.mod.text().strip()
            if not mod:
                raise ValueError("Choose a mod folder.")
            used = self.fs_used.isChecked()
            return lambda: actions.feature_scan(mod, None, used)
        return self.act(build)

    # -- engine edits ----------------------------------------------------------------------------
    def _engine_edits_tab(self) -> QWidget:
        tabs = QTabWidget()
        tabs.addTab(self._ee_events(), "Events for a mod")
        tabs.addTab(self._ee_additions(), "Additions to the engine")
        tabs.addTab(self._ee_data(), "Data edits and triggers")
        tabs.addTab(self._ee_branches(), "Branches and remote builds")
        self.ee_tabs = tabs
        return tabs

    def _ee_events(self) -> QWidget:
        from .window import PathField, _box, _note, _row, _scroll
        self.ee_draft = _json_box(EVENT_EXAMPLE)
        self.ee_format = QComboBox()
        self.ee_format.addItems(["campaign", "squirrel", "lua"])
        self.ee_port = QComboBox()
        self.ee_port.addItems(["m2ex", "rex", "both"])
        self.ee_mod = PathField("dir", "The mod to put it in")
        self.ee_campaign = QLineEdit("imperial_campaign")
        self.ee_cat = QComboBox()
        self.ee_cat.addItems(["hooks", "actions", "events", "conditions"])
        self.ee_search = QLineEdit()
        self.ee_search.setPlaceholderText("search")
        box = _box("An event as a draft (the M2TW Build Tool's modding)",
                   _note("Write the event as JSON: its name, kind (native or derived), when it fires, its "
                         "conditions and actions. Check it against both games, see the campaign script, Squirrel or "
                         "Lua it makes, then put it into a mod. A native_hook event needs an engine build: use "
                         "Additions to the engine."),
                   _row("Look up", self.ee_cat, self.ee_search, self._button("List", self.do_engine_mod_catalog),
                        stretch=False),
                   self.ee_draft,
                   _row("Output", self.ee_format, "Game", self.ee_port,
                        self._button("Check", self.do_engine_mod_validate),
                        self._button("Show the output", self.do_engine_mod_render), stretch=False),
                   _row("Mod", self.ee_mod, "Campaign", self.ee_campaign,
                        self._button("Preview putting it in", self.do_engine_mod_apply), stretch=False))
        return _scroll(box)

    def _ee_additions(self) -> QWidget:
        from .window import PathField, _box, _note, _row, _scroll
        self.ea_kind = QComboBox()
        self.ea_kind.addItems(list(ADD_EXAMPLES))
        self.ea_kind.currentTextChanged.connect(
            lambda k: self.ea_draft.setPlainText(json.dumps(ADD_EXAMPLES.get(k, {}), indent=2)))
        self.ea_draft = _json_box(ADD_EXAMPLES["condition"])
        self.ea_repo = PathField("dir", "The bare branch repository (Branches and remote builds makes one)")
        self.ea_branch = QLineEdit()
        self.ea_branch.setPlaceholderText("the branch to commit to")
        box = _box("Add to the engine source",
                   _note("A new condition (also for traits and ancillaries), EDB condition, campaign-script command, "
                         "Squirrel binding, or native event, written into both games' source by the M2TW Build "
                         "Tool's generators. Preview shows the code; Save commits it to the branch (never pushed). "
                         "Then build the branch on Windows."),
                   _row("Kind", self.ea_kind, stretch=False), self.ea_draft,
                   _row("Repository", self.ea_repo, stretch=False),
                   _row("Branch", self.ea_branch, self._button("Preview the addition", self.do_engine_add),
                        stretch=False))
        return _scroll(box)

    def _ee_data(self) -> QWidget:
        from .window import PathField, _box, _note, _row, _scroll
        self.ed_mod = PathField("dir", "The mod")
        self.ed_patch = _json_box(EDIT_EXAMPLE)
        edits = _box("Data edits",
                     _note("Exact, reviewable edits: replace, insert_before, insert_after, append, ensure_line, "
                           "create, replace_bytes. Targets edb, edu, descr_strat, campaign_script, or a path. "
                           "Every edit is checked before anything is planned."),
                     _row("Mod", self.ed_mod, stretch=False), self.ed_patch,
                     _row(self._button("Preview the edits", self.do_engine_edit_data)))
        self.et_draft = _json_box(TRIGGER_EXAMPLE)
        self.et_port = QComboBox()
        self.et_port.addItems(["m2ex", "rex", "both"])
        trig = _box("Trait or ancillary trigger",
                    _note("Appends a trigger after the definitions in the mod's traits or ancillaries file, checked "
                          "against the game's events and conditions."),
                    self.et_draft,
                    _row("Game", self.et_port, self._button("Preview the trigger", self.do_engine_trigger_add)))
        return _scroll(edits, trig)

    def _ee_branches(self) -> QWidget:
        from .window import PathField, _box, _note, _row, _scroll
        self.eb_repo = PathField("dir", "The bare branch repository, or an engine checkout")
        self.eb_source = QLineEdit()
        self.eb_source.setPlaceholderText("an engine checkout or its URL, to make the branch repository from")
        self.eb_name = QLineEdit()
        self.eb_name.setPlaceholderText("new branch name")
        self.eb_from = QLineEdit("origin/2022")
        self.eb_dest = PathField("dir", "An empty folder to check the branch out into")
        br = _box("Branches",
                  _note("The Build Tool keeps engine work on branches in a bare repository. Each button shows the "
                        "git commands; Run carries them out. Nothing is pushed."),
                  _row("Repository", self.eb_repo, self._button("Show", self.do_engine_branches), stretch=False),
                  _row("Make it from", self.eb_source, self._button("Plan", self.do_engine_branch_repo),
                       stretch=False),
                  _row("New branch", self.eb_name, "from", self.eb_from,
                       self._button("Plan", self.do_engine_branch_new), stretch=False),
                  _row("Check out into", self.eb_dest, self._button("Plan", self.do_engine_branch_checkout),
                       stretch=False))
        self.er_source = PathField("dir", "The engine checkout the branch comes from")
        self.er_host = QLineEdit()
        self.er_host.setPlaceholderText("user@windows-machine, or a Host from your ssh config")
        self.er_config = QComboBox()
        self.er_config.addItems(["Release", "Debug", "Retail", "Fast", "Bench"])
        self.er_game = QComboBox()
        self.er_game.addItems(["all", "m2ex", "rex"])
        self.er_branch = QLineEdit()
        self.er_branch.setPlaceholderText("branch (default: the checkout's)")
        self.eb_run = QCheckBox("Run it (not only the plan)")
        remote = _box("Build on a Windows machine over SSH",
                      _note("As the Build Tool's VM pipeline: bundle the branch, copy it over, build with build.py "
                            "and Visual Studio there, copy REX.7z and M2EX.7z back and hash them. TWEX never makes "
                            "or starts a virtual machine."),
                      _row("Source", self.er_source, stretch=False),
                      _row("Machine", self.er_host, "Branch", self.er_branch, stretch=False),
                      _row("Configuration", self.er_config, "Game", self.er_game, self.eb_run,
                           self._button("Plan the build", self.do_engine_remote_build),
                           self._button("What this computer has", self.do_engine_vm_check), stretch=False))
        return _scroll(br, remote)

    def _ports(self, combo: QComboBox):
        return combo.currentText()

    def do_engine_mod_catalog(self):
        def build():
            kind, port, q = self.ee_cat.currentText(), self.ee_port.currentText(), self.ee_search.text().strip()
            port = "m2ex" if port == "both" else port
            return lambda: actions.engine_mod_catalog(kind, port, q, "", 60)
        return self.act(build)

    def do_engine_mod_validate(self):
        def build():
            d = _read_json(self.ee_draft, "draft")
            port, fmt = self.ee_port.currentText(), self.ee_format.currentText()
            return lambda: actions.engine_mod_validate(d, port, fmt)
        return self.act(build)

    def do_engine_mod_render(self):
        def build():
            d = _read_json(self.ee_draft, "draft")
            port, fmt = self.ee_port.currentText(), self.ee_format.currentText()
            if port == "both":
                raise ValueError("Output is for one game: choose m2ex or rex.")
            return lambda: actions.engine_mod_render(d, fmt, port)
        return self.act(build)

    def do_engine_mod_apply(self):
        def build():
            d = _read_json(self.ee_draft, "draft")
            mod, port, fmt = self.ee_mod.text(), self.ee_port.currentText(), self.ee_format.currentText()
            camp = self.ee_campaign.text().strip() or "imperial_campaign"
            if not mod:
                raise ValueError("Choose the mod.")
            if port == "both":
                raise ValueError("A mod is for one game: choose m2ex or rex.")
            return (lambda: actions.engine_mod_apply(d, mod, fmt, port, camp, False),
                    lambda: actions.engine_mod_apply(d, mod, fmt, port, camp, True))
        return self.act(build)

    def do_engine_add(self):
        def build():
            d = _read_json(self.ea_draft, "draft")
            kind, repo, branch = self.ea_kind.currentText(), self.ea_repo.text() or None, self.ea_branch.text().strip()
            preview = lambda: actions.engine_mod_add(kind, d, repo, branch, None, False, "", False)  # noqa: E731
            if repo and branch:
                return preview, lambda: actions.engine_mod_add(kind, d, repo, branch, None, False, "", True)
            return preview
        return self.act(build)

    def do_engine_edit_data(self):
        def build():
            mod, patch = self.ed_mod.text(), _read_json(self.ed_patch, "edits")
            if not mod:
                raise ValueError("Choose the mod.")
            return (lambda: actions.engine_mod_edit_data(mod, patch, "imperial_campaign", False),
                    lambda: actions.engine_mod_edit_data(mod, patch, "imperial_campaign", True))
        return self.act(build)

    def do_engine_trigger_add(self):
        def build():
            mod, d, port = self.ed_mod.text(), _read_json(self.et_draft, "trigger"), self.et_port.currentText()
            if not mod:
                raise ValueError("Choose the mod (above, under Data edits).")
            return (lambda: actions.engine_mod_trigger(d, mod, port, False, False, False),
                    lambda: actions.engine_mod_trigger(d, mod, port, False, False, True))
        return self.act(build)

    def do_engine_branches(self):
        def build():
            repo = self.eb_repo.text()
            if not repo:
                raise ValueError("Choose the repository.")
            return lambda: actions.engine_branches(repo)
        return self.act(build)

    def do_engine_branch_repo(self):
        def build():
            repo, src, run = self.eb_repo.text(), self.eb_source.text().strip(), self.eb_run.isChecked()
            if not repo or not src:
                raise ValueError("Choose where the repository goes and what it is made from.")
            return lambda: actions.engine_branch_repo(repo, src, run)
        return self.act(build)

    def do_engine_branch_new(self):
        def build():
            repo, name, start = self.eb_repo.text(), self.eb_name.text().strip(), self.eb_from.text().strip()
            if not repo or not name:
                raise ValueError("Choose the repository and type the branch's name.")
            run = self.eb_run.isChecked()
            return lambda: actions.engine_branch_new(repo, name, start or "origin/2022", run)
        return self.act(build)

    def do_engine_branch_checkout(self):
        def build():
            repo, name, dest = self.eb_repo.text(), self.eb_name.text().strip(), self.eb_dest.text()
            if not repo or not name or not dest:
                raise ValueError("Choose the repository, the branch (New branch box) and the folder.")
            run = self.eb_run.isChecked()
            return lambda: actions.engine_branch_checkout(repo, name, dest, run)
        return self.act(build)

    def do_engine_remote_build(self):
        def build():
            src, host = self.er_source.text(), self.er_host.text().strip()
            if not src or not host:
                raise ValueError("Choose the engine checkout and the Windows machine.")
            branch, cfg, game, run = (self.er_branch.text().strip(), self.er_config.currentText(),
                                      self.er_game.currentText(), self.eb_run.isChecked())
            method = "build.py" if cfg in ("Release", "Debug", "Retail") else "msbuild"
            return lambda: actions.engine_remote_build(src, host, branch, cfg, game, "C:/twex-build", None, None,
                                                       method, run)
        return self.act(build)

    def do_engine_vm_check(self):
        return self.act(lambda: actions.engine_vm_check)
