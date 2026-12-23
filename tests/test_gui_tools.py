"""Every tool in the window, without a screen. Skipped when PySide6 isn't installed."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

from twex import actions, cli
from . import fixtures_full as ff
from .test_archive import write_pak
from .test_engine import fake_package, fake_source

STRAT = "data/world/maps/campaign/imperial_campaign/descr_strat.txt"

# every command of the command line, and the window method that reaches it
CLI_TO_WINDOW = {
    "family show": "do_family_show", "family edit": "do_family_edit", "rules show": "do_rules_show",
    "rules set": "do_rules_set", "forms show": "do_form_show", "forms edit": "do_form_edit",
    "faction rename": "do_faction_rename", "faction emblem": "do_faction_emblem", "regions merge": "do_regions_merge",
    "radar draw": "do_radar_draw", "effects write": "do_effects_text",
    "campaigns list": "do_campaigns", "campaigns new": "do_campaign_new", "campaigns rename": "do_campaign_rename",
    "campaigns text": "do_campaign_text", "portraits list": "do_portraits", "earth fit": "do_earth_fit",
    "earth picture": "do_earth_picture", "models show": "do_model_show", "models cards": "do_model_cards",
    "models mix": "do_model_mix", "models sprites": "do_model_sprites", "mapsize": "do_map_resize", "places map": "do_map3d_picture", "places show": "do_places_show",
    "places set": "do_place_set", "places clear": "do_place_clear", "places bridge": "do_place_bridge",
    "settlements show": "do_settlements", "settlements edit": "do_settlements_edit",
    "anim overview": "do_anim_overview", "anim types": "do_anim_types", "anim type": "do_anim_type",
    "anim find": "do_anim_find", "anim slots": "do_anim_slots", "anim names": "do_anim_slots",
    "anim cas": "do_anim_cas", "anim pose": "do_anim_cas", "anim compare": "do_anim_compare",
    "anim cas-edit": "_an_edit_ops", "anim edit": "do_anim_edit", "anim fix-options": "do_anim_fix_options",
    "anim pack": "do_anim_pack_list", "anim pack-skeleton": "do_anim_pack_type", "anim unpack": "do_anim_unpack",
    "anim pack-build": "do_anim_pack_build", "anim script": "do_anim_script",
    "anim models": "do_anim_models", "anim model": "do_anim_model", "anim model-pose": "do_anim_model",
    "anim strat": "do_anim_strat", "anim strat-model": "do_anim_strat_model",
    "anim skelpack-build": "do_anim_skelpack_build", "anim skelpack-verify": "do_anim_skelpack_verify",
    "anim skelpack-read": "do_anim_skelpack_read", "anim blender-export": "do_anim_blender_export",
    "anim blender-import": "do_anim_blender_import", "anim blender-addon": "do_anim_blender_addon",
    "about": "about", "games": "_engine_tab", "detect": "do_detect", "campaign": "do_summary",
    "check": "do_check", "fix": "do_fix_ticked", "triage": "do_triage", "mod-diff": "do_mod_diff", "last-good": "do_last_good", "play": "do_play", "log": "do_log",
    "archive list": "do_archive_list", "archive extract": "do_extract", "agents list": "_ai_tab",
    "agents install": "do_agents_install", "agents plugin": "do_agents_plugin", "port-report": "do_port_report", "history": "refresh_history",
    "undo": "do_undo", "copy": "do_copy", "new mod": "do_new_mod", "strat ops": "op_examples",
    "strat edit": "do_edit", "script events": "do_vocab", "script conditions": "do_vocab",
    "script commands": "do_vocab",
    "script compare": "_script_tab", "script api": "do_api_search", "script api-diff": "do_api_diff",
    "script profiles": "_script_tab", "script convert": "do_convert", "script new": "do_new_script",
    "script check": "do_script_check", "engine doctor": "_engine_tab", "engine source": "do_source_check",
    "engine plan": "do_engine_plan", "engine status": "do_engine_status", "engine install": "do_install",
    "sim run": "do_sim", "sim batch": "do_sim", "sim diff": "do_sim_diff", "sim config": "fill_sim_defaults",
    "sim baseline": "do_sim_baseline", "sim baseline-compare": "do_sim_baseline_compare",
    "mcp": "do_mcp_tools", "game-watch": "do_play", "gui": "__init__", "map": "show_map", "archive build": "do_archive_build",
    "archive strings": "do_strings", "test-load": "do_load_test", "ui sprites": "do_ui_read", "ui sd-to-xml": "do_ui_sd_to_xml",
    "ui set-sprites": "do_ui_preview", "ui layout": "do_ui_read", "ui set-layout": "do_ui_preview",
    "engine build": "do_engine_build",
    "ai overview": "do_ai_overview", "ai label": "do_ai_overview", "ai explain": "do_ai_explain",
    "ai survey": "do_ai_survey", "ai compare": "do_ai_compare", "ai presets": "do_ai_presets", "ai new": "do_ai_new",
    "ai globals": "do_ai_globals", "ai edit": "do_ai_edit", "ai build": "do_ai_build", "ai assign": "do_ai_assign",
    "ai copy": "do_ai_copy", "ai remove": "do_ai_remove", "ai import-retail": "do_ai_import_retail",
    "ai profile-export": "do_ai_profile_export", "ai profile-import": "do_ai_profile_import",
    "ai bai-settings": "do_bai_settings", "ai bai": "do_bai_show", "ai bai-set": "do_bai_set",
    "ai bai-profile-export": "do_bai_profile_export", "ai bai-profile-apply": "do_bai_profile_apply",
    "ai formations": "do_formations", "ai formations-edit": "do_formations_edit", "ai descr-ex": "do_descr_ex",
    "ex catalogue": "_ex_tab", "ex switches": "do_ex_switches", "ex switch-set": "do_ex_switch_set",
    "ex switch-new": "do_ex_switch_new", "ex units": "do_ex_units", "ex units-edit": "do_ex_units_ops",
    "ex senate": "do_ex_senate", "ex senate-edit": "do_ex_senate_edit", "ex counters": "do_ex_counters",
    "ex pools": "do_ex_pools", "ex api-sync": "do_ex_api_sync", "ex api": "do_ex_api",
    "ex api-events": "do_ex_api_events", "ex script-check": "do_ex_script_check",
    "ex eop": "do_ex_eop", "ex eop-convert": "do_ex_eop_convert",
    "ex facts": "do_ex_facts", "ex builds": "do_ex_builds", "ex facts-scan": "do_ex_facts_scan",
    "ex build-check": "do_ex_build_check", "ex limits": "do_ex_limits",
    "archive strings-build": "do_strings_build", "script templates": "do_templates",
    "script template": "do_template", "script settings": "do_template_settings", "testpack kit": "do_testpack_kit", "script template-add": "do_template_add", "script lint": "do_script_lint",
    "testpack new": "do_testpack_new", "testpack check": "do_testpack_check", "testpack list": "do_testpack_list",
    "testpack install": "do_testpack_install", "testpack report": "do_testpack_report", "features": "do_feature_scan",
    "engine mod-catalog": "do_engine_mod_catalog", "engine mod-validate": "do_engine_mod_validate",
    "engine mod-render": "do_engine_mod_render", "engine mod-apply": "do_engine_mod_apply",
    "engine edit-data": "do_engine_edit_data", "engine trigger-add": "do_engine_trigger_add",
    "engine add": "do_engine_add", "engine branches": "do_engine_branches",
    "engine branch-repo": "do_engine_branch_repo", "engine branch-new": "do_engine_branch_new",
    "engine branch-checkout": "do_engine_branch_checkout", "engine remote-build": "do_engine_remote_build",
    "engine vm-check": "do_engine_vm_check",
}
CLI_TO_WINDOW.update({
    "sound overview": "do_sound_overview", "sound events": "do_sound_events", "sound event": "do_sound_event",
    "sound find": "do_sound_find", "sound voicelines": "do_sound_voicelines", "sound pack": "do_sound_pack_list",
    "sound unpack": "do_sound_unpack", "sound pack-build": "do_sound_pack_build",
    "texture change": "do_texture_change", "sound trim": "do_sound_trim", "battles maps": "do_battle_maps",
    "iwte status": "do_iwte_find", "iwte view": "do_iwte_view", "iwte open": "do_iwte_open", "iwte works": "do_iwte_works",
    "iwte bring": "do_iwte_bring",
    "texture info": "do_texture_info", "texture to-texture": "do_texture_to_texture",
    "texture to-dds": "do_texture_to_dds", "texture scan": "do_texture_scan",
    "lang overview": "do_lang_overview", "lang compare": "do_lang_compare", "lang export": "do_lang_export",
    "lang import": "do_lang_import",
    "battles list": "do_battles_list", "battles categories": "do_battles_categories",
    "battles categories-edit": "do_battles_categories_edit",
    "saves info": "do_saves_info", "saves list": "do_saves_list",
    "saves tool": "do_saves_tool", "saves show": "do_saves_show", "saves compare": "do_saves_compare", "saves edit": "do_saves_edit",
    "saves antitraits": "do_saves_antitraits", "saves viewer": "do_saves_viewer",
    "release manifest": "do_release_manifest", "release diff": "do_release_diff",
    "release hotfix": "do_release_hotfix", "release package": "do_release_package",
    "release verify": "do_release_verify",
    "cfg read": "do_cfg_read", "cfg options": "do_cfg_options", "cfg set": "do_cfg_set",
    "cfg presets": "do_cfg_presets", "cfg preset": "do_cfg_preset", "cfg new": "do_cfg_new",
    "cfg catalogue": "do_cfg_catalogue", "crash-dump": "do_crash_dump", "stats": "do_stats",
    "files catalogue": "do_files_catalogue", "files mod": "do_files_mod", "files refs": "do_files_refs",
    "files rescan": "do_files_rescan",
    "tools list": "do_tools_list", "tools run": "do_tools_run", "tools converters": "do_tools_converters",
})


def cli_commands():
    p = cli.build_parser()
    sub = next(a for a in p._actions if a.dest == "cmd")
    out = []
    for name, q in sub.choices.items():
        inner = [a for a in q._actions if getattr(a, "choices", None) and a.dest.endswith("_cmd")]
        out += [f"{name} {s}" for s in inner[0].choices] if inner else [name]
    return out


class Coverage(unittest.TestCase):
    def test_every_command_has_a_place_in_the_window(self):
        missing = [c for c in cli_commands() if c not in CLI_TO_WINDOW]
        self.assertEqual(missing, [], "a command the window doesn't reach yet")

    @unittest.skipUnless(HAVE_QT, "PySide6 isn't installed")
    def test_the_window_has_each_method(self):
        from twex.gui import window
        for cmd, name in CLI_TO_WINDOW.items():
            self.assertTrue(hasattr(window.MainWindow, name) or hasattr(window, name) or name == "about", cmd)


@unittest.skipUnless(HAVE_QT, "PySide6 isn't installed")
class Tools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from twex.gui.window import MainWindow
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        os.environ["TWEX_SETTINGS"] = str(self.tmp / "settings.ini")
        self.addCleanup(os.environ.pop, "TWEX_SETTINGS", None)
        self.game_dir = self.tmp / "game"
        self.mod = ff.make_m2ex_mod(self.game_dir / "mods" / "mymod")
        (self.game_dir / "M2EX.exe").write_bytes(b"MZ")
        self.win = MainWindow(str(self.mod), background=False)
        self.addCleanup(self.win.close)

    def text(self) -> str:
        return self.win.out.toPlainText()

    def test_results_are_readable_and_raw_on_request(self):
        rep = self.win.do_summary()
        self.assertIn("factions", rep)
        self.assertNotIn('"factions"', self.text())
        self.assertIn("settlements", self.text())
        self.win.raw.setChecked(True)
        self.assertEqual(json.loads(self.text())["campaign"], rep["campaign"])
        self.win.raw.setChecked(False)
        out = self.tmp / "r.json"
        self.win.write_report(str(out))
        self.assertEqual(json.loads(out.read_text())["campaign"], rep["campaign"])

    def test_mod_tab(self):
        self.assertEqual(self.win.do_detect()["game"], "m2ex")
        how = self.win.do_play(start=False)
        self.assertFalse(how["started"])
        self.assertIn("M2EX.exe", how["command"][0])
        with mock.patch("twex.crashlog.start_watcher") as watcher:      # it starts the game and keeps the logs
            self.assertTrue(self.win.do_play()["started"])
            watcher.assert_called_once()
        self.win.copy_dest.setText(str(self.tmp / "copy"))
        self.win.do_copy(ask=False)
        self.assertTrue((self.tmp / "copy" / STRAT).is_file())
        self.win.new_parent.setText(str(self.game_dir / "mods"))
        self.win.new_name.setText("fresh")
        plan = self.win.do_new_mod()
        self.assertFalse(plan["saved"])
        self.assertFalse((self.game_dir / "mods" / "fresh").exists())
        self.assertTrue(self.win.save_btn.isEnabled())
        saved = self.win.run(self.win._pending)
        self.assertTrue(saved["saved"])
        self.assertTrue((self.game_dir / "mods" / "fresh" / "fresh.cfg").is_file())

    def test_check_ticks_the_fixes_and_previews_them(self):
        ff.edit(self.mod / STRAT, "unit\t\tCog", "unit\t\tGalleon")
        self.win.groups["strat"].setChecked(False)
        rep = self.win.do_check()
        self.assertNotIn("strat.unit_unknown", [f["code"] for f in rep["findings"]])
        self.win.groups["strat"].setChecked(True)
        rep = self.win.do_check()
        self.assertEqual(rep["counts"]["fatal"], 1)
        self.assertIn("1 fatal", self.text())
        for g in self.win.groups.values():
            g.setChecked(False)
        self.assertIsNone(self.win.do_check())
        self.assertIn("Tick at least one", self.text())
        for i in range(self.win.fix_list.count()):
            self.win.fix_list.item(i).setCheckState(Qt.Unchecked)
        self.assertIsNone(self.win.do_fix_ticked())
        self.win.fix_list.item(0).setCheckState(Qt.Checked)
        self.assertIn("plan", self.win.do_fix_ticked())

    def test_triage_and_log(self):
        log = self.game_dir / "system.log.txt"
        log.write_text("00:00:01.000 [system.io] [error] missing file data/x.txt\n", encoding="utf-8")
        self.win.triage_log.setText(str(log))
        tri = self.win.do_triage()
        self.assertIn("do_first", tri)
        self.assertIn("Do first:", self.text())
        self.win.log_file.setText(str(log))
        rep = self.win.do_log()
        self.assertEqual(rep["log"], str(log))

    def test_campaign_builder_adds_operations_and_previews(self):
        self.win.do_summary()
        self.win.op_pick.setCurrentText("faction_field")
        f = self.win.op_fields
        f["faction"].setCurrentText("england")
        f["key"].setText("denari")
        f["value"].setText("777")
        self.win.add_op()
        ops = json.loads(self.win.ops.toPlainText())
        self.assertEqual(ops, [{"op": "faction_field", "faction": "england", "key": "denari", "value": 777}])
        self.win.op_pick.setCurrentText("set_flag")
        self.win.op_fields["flag"].setText("night_battles_enabled")
        self.win.add_op()
        self.assertEqual(len(json.loads(self.win.ops.toPlainText())), 2)
        self.win.op_pick.setCurrentText("set_roster")
        self.win.op_fields["roster"].setText("playable")
        self.win.op_fields["factions"].setText("england, france")
        self.assertEqual(self.win.current_op()["factions"], ["england", "france"])
        self.win.op_pick.setCurrentText("set_value")
        self.win.op_fields["key"].setText("start_date")
        self.win.op_fields["value"].setText("1180 summer")
        self.assertEqual(self.win.current_op()["value"], "1180 summer")
        self.win.ops.setPlainText(json.dumps([ops[0]]))
        plan = self.win.do_edit()
        self.assertFalse(plan["saved"])
        self.assertTrue(self.win.save_btn.isEnabled())

    def test_simulation_options(self):
        self.win.turns.setValue(4)
        self.win.runs.setValue(2)
        self.win.fill_sim_defaults()
        self.assertIn("{", self.win.sim_config.toPlainText())
        self.win.timeline.setChecked(True)
        run = self.win.do_sim(False)
        self.assertEqual(run["kind"], "campaign_simulation")
        self.win.overrides.setPlainText("not json")
        self.assertIsNone(self.win.do_sim_diff())
        self.assertIn("What-if isn't valid JSON", self.text())
        self.win.overrides.setPlainText(json.dumps({"factions": {"england": {"money": 50000}}}))
        diff = self.win.do_sim_diff()
        self.assertEqual(diff["kind"], "campaign_simulation_diff")

    def test_scripting(self):
        self.win.query.setText("Turn")
        self.assertIn("items", self.win.do_vocab("events"))
        self.assertIn("match", self.text())
        self.win.query.setText("money")
        self.assertIsInstance(self.win.do_api_search(), dict)
        self.assertIsInstance(self.win.do_api_diff(), dict)
        self.assertIn("files", self.win.do_script_check())
        src = self.tmp / "campaign_script.txt"
        src.write_text("script\nmonitor_event FactionTurnStart FactionIsLocal\n    console_command add_money 100\n"
                       "end_monitor\nend_script\n", encoding="utf-8")
        self.win.conv_src.setText(str(src))
        self.win.conv_game.setCurrentText("m2ex defaults")
        shown = self.win.do_convert("show")
        self.assertIn("output", shown)
        target = self.tmp / "out" / "converted.nut"
        self.assertIn("written", self.win.do_convert("file", out=str(target)))
        self.assertTrue(target.is_file())
        self.assertIsNone(self.win.do_convert("file", out=str(self.mod / "x.nut")))
        self.assertIn("inside the mod", self.text())
        plan = self.win.do_convert("mod")
        self.assertFalse(plan["saved"])
        self.win.script_kind.setCurrentText("plugin")
        self.win.script_name.setText("hello")
        self.assertFalse(self.win.do_new_script()["saved"])

    def test_archives(self):
        arc = self.tmp / "data.pak"
        write_pak(arc, {"data/text/a.txt": b"alpha", "data/world/b.txt": b"beta"})
        self.win.arc_file.setText(str(arc))
        listed = self.win.do_archive_list()
        self.assertEqual(listed["files"], 2)
        self.assertIn("data/text/a.txt", self.text())
        self.win.add_archives([str(arc)])
        dest = self.tmp / "unpacked"
        self.win.arc_dest.setText(str(dest))
        plan = self.win.do_extract()
        self.assertFalse(plan["saved"])
        self.assertFalse(dest.exists() and any(dest.iterdir()))
        self.assertTrue(self.win.save_btn.isEnabled())
        self.assertTrue(self.win.run(self.win._pending)["saved"])
        self.assertEqual((dest / "data/text/a.txt").read_bytes(), b"alpha")

    def test_engine(self):
        src = fake_source(self.tmp / "src")
        self.win.source.setText(str(src))
        self.assertTrue(self.win.do_source_check()["ok"])
        self.win.plan_game.setCurrentText("rex")
        self.assertIsInstance(self.win.do_engine_plan(), dict)
        pkg = fake_package(self.tmp / "pkg", "M2EX.exe")
        self.win.package.setText(str(pkg))
        self.win.game_dir.setText(str(self.game_dir))
        (self.game_dir / "data").mkdir()
        self.assertIsInstance(self.win.do_engine_status(), dict)
        plan = self.win.do_install()
        self.assertFalse(plan["saved"])

    def test_agents_and_mcp(self):
        from twex.gui.window import mcp_command, mcp_setup_text
        self.assertEqual(len(self.win.ticked_agents()), 33)
        self.assertEqual(self.win.ticked_agents()[0], "twex-modder")
        self.win.agent_table.item(1, 0).setCheckState(Qt.Unchecked)
        project = self.tmp / "repo"
        project.mkdir()
        self.win.agent_project.setText(str(project))
        plan = self.win.do_agents_install()
        self.assertEqual(len(plan["agents"]), 32)
        self.assertFalse((project / ".claude").exists())
        self.win.plugin_folder.setText(str(self.tmp / "plugin"))
        self.assertFalse(self.win.do_agents_plugin()["saved"])
        self.assertFalse((self.tmp / "plugin").exists())
        self.assertEqual(mcp_command()[-1], "mcp")
        self.assertIn("claude mcp add twex", mcp_setup_text())
        self.assertGreater(len(self.win.do_mcp_tools()["tools"]), 30)

    def test_history_of_another_folder_and_undo(self):
        project = self.tmp / "repo"
        project.mkdir()
        actions.agents_install(project, ["twex-validator"], do_save=True)
        self.win.hist_folder.setText(str(project))
        self.assertEqual(self.win.history.rowCount(), 1)
        self.win.history.selectRow(0)
        self.win.do_undo(ask=False)
        self.assertFalse((project / ".claude/agents/twex-validator.md").exists())

    def test_settings_remember_the_mod(self):
        from twex.gui.window import MainWindow
        self.win.base.setText(str(self.game_dir))
        self.win.close()
        again = MainWindow(background=False)
        self.addCleanup(again.close)
        self.assertEqual(again.mod.text(), str(self.mod))
        self.assertEqual(again.base.text(), str(self.game_dir))
        self.assertIn(str(self.mod), again._recent())

    def test_background_jobs_keep_the_window_free(self):
        from PySide6.QtCore import QEventLoop, QTimer
        self.win.background = True
        self.win.do_detect()
        self.assertFalse(self.win.tabs.isEnabled())
        loop = QEventLoop()
        self.win._bridge.done.connect(lambda *_: QTimer.singleShot(0, loop.quit))
        QTimer.singleShot(10000, loop.quit)
        loop.exec()
        self.assertTrue(self.win.tabs.isEnabled())
        self.assertIn("m2ex", self.text())


class Play(unittest.TestCase):
    def test_play_without_a_game_folder_says_why(self):
        with tempfile.TemporaryDirectory() as t:
            mod = ff.make_m2ex_mod(Path(t) / "loose")
            how = actions.play(mod)
            self.assertIsNone(how["command"])
            self.assertTrue(how["problems"])
            with self.assertRaises(ValueError):
                actions.play(mod, start=True)

    def test_play_on_the_command_line(self):
        import contextlib
        import io
        with tempfile.TemporaryDirectory() as t:
            game = Path(t) / "game"
            mod = ff.make_m2ex_mod(game / "mods" / "m")
            (game / "M2EX.exe").write_bytes(b"MZ")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(cli.main(["play", str(mod)]), 0)
            self.assertFalse(json.loads(buf.getvalue())["started"])


if __name__ == "__main__":
    unittest.main()
