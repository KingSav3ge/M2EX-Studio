"""The command line and the MCP server over the whole of twex.actions, and the game-log reader."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from twex import actions
from twex.cli import main
from twex.mcp.server import TOOLS, WRITES, handle

from . import fixtures_full as ff

STRAT = "data/world/maps/campaign/imperial_campaign/descr_strat.txt"
LOG = """12:00:00.100 [system.rpt] [always] development x64 0123abcd4567
12:00:01.000 [system.io] [info] mounted pack data/packs/data_0.pack
12:00:02.000 [script.err] [error] Script Error in data/export_descr_unit.txt, at line 12, column 3
unknown soldier model 'no_such_model'
12:00:02.500 [script.err] [error] Script Error in data/export_descr_unit.txt, at line 12, column 3
unknown soldier model 'no_such_model'
12:00:03.000 [data.missing] [warning] could not find card for unit 'peasant'
"""


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main([str(a) for a in args])
    return code, out.getvalue(), err.getvalue()


def js(*args):
    code, out, err = run(*args)
    return code, json.loads(out or err)


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.m2 = ff.make_m2ex_mod(self.tmp / "m2")
        self.rex = ff.make_rex_mod(self.tmp / "rex")


class Cli(Base):
    def test_check_exit_codes(self):
        code, rep = js("check", self.m2)
        self.assertEqual((code, rep["counts"]["fatal"]), (0, 0))
        ff.edit(self.m2 / STRAT, "unit\t\tCog", "unit\t\tGalleon")
        code, rep = js("check", self.m2)
        self.assertEqual(code, 1)
        self.assertEqual(rep["counts"]["fatal"], 1)
        code, text, _ = run("--text", "check", self.m2)
        self.assertEqual(code, 1)
        self.assertIn("strat.unit_unknown", text)
        self.assertIn("Galleon", text)
        self.assertEqual(js("check", self.m2, "--only", "factions")[0], 0)
        self.assertEqual(js("triage", self.m2)[1]["check"]["counts"]["fatal"], 1)

    def test_fix_history_undo(self):
        strat = self.m2 / STRAT
        ff.edit(strat, "unlockable\r\nend\r\n", "")
        before = strat.read_bytes()
        self.assertIn("strat.add_missing_rosters", js("fix", self.m2, "--list")[1]["fixes"])
        code, dry = js("fix", self.m2, "all")
        self.assertEqual((code, dry["saved"]), (0, False))
        self.assertEqual(strat.read_bytes(), before)
        code, done = js("fix", self.m2, "all", "--save")
        self.assertTrue(done["saved"])
        entry = js("history", self.m2)[1]["entries"][0]["id"]
        self.assertEqual(entry, done["history_entry"])
        self.assertEqual(js("undo", self.m2, entry)[0], 0)
        self.assertEqual(strat.read_bytes(), before)
        self.assertEqual(js("undo", self.m2, "no-such-entry")[0], 1)
        self.assertEqual(js("fix", self.m2, "nope")[0], 2)

    def test_strat_edit_and_new_mod(self):
        ops = json.dumps({"op": "faction_field", "faction": "gauls", "key": "denari", "value": 7777})
        code, dry = js("strat", "edit", self.rex, ops)
        self.assertEqual((code, dry["saved"]), (0, False))
        ops_file = self.tmp / "ops.json"
        ops_file.write_text("[" + ops + "]")
        code, done = js("strat", "edit", self.rex, "@" + str(ops_file), "--save")
        self.assertTrue(done["saved"])
        self.assertIn(b"denari\t7777", (self.rex / STRAT).read_bytes())
        self.assertEqual(js("strat", "edit", self.rex, '[{"op": "fly"}]')[0], 2)
        self.assertEqual(js("strat", "edit", self.rex, "{bad")[0], 2)
        self.assertIn("set_owner", js("strat", "ops")[1]["operations"])

        code, made = js("new", "mod", self.tmp, "fresh", "--game", "rex", "--base-data", self.rex,
                        "--from-campaign", "imperial_campaign", "--script", "hello", "--save")
        self.assertEqual((code, made["saved"]), (0, True))
        self.assertEqual(js("check", self.tmp / "fresh", "--base-data", self.rex)[0], 0)
        code, copied = js("copy", self.tmp / "fresh", self.tmp / "fresh_copy")
        self.assertEqual(code, 0)
        self.assertTrue((self.tmp / "fresh_copy" / "fresh.bat").is_file())

    def test_script_and_engine_commands(self):
        self.assertGreater(js("script", "events", "Turn", "--game", "rex")[1]["matched"], 0)
        self.assertIn("m2ex_only", js("script", "compare")[1])
        self.assertGreater(js("script", "api")[1]["classes"], 10)
        self.assertTrue(js("script", "profiles")[1])
        code, new = js("script", "new", self.m2, "mine", "--save")
        self.assertTrue(new["saved"])
        self.assertEqual(js("script", "check", self.m2)[1]["files"], 1)
        self.assertIn("can_build_here", js("engine", "doctor")[1])
        self.assertEqual(js("engine", "source", self.tmp)[1]["ok"], False)
        self.assertEqual(js("engine", "status", self.tmp)[1]["installs"], [])
        self.assertEqual({g["game"] for g in js("games")[1]["games"]}, {"m2ex", "rex"})

    def test_sim_diff(self):
        code, d = js("sim", "diff", self.m2, "--turns", "15", "--runs", "4",
                     "--overrides", '{"factions": {"france": {"money": 90000}}}')
        self.assertEqual((code, d["kind"], d["runs"]), (0, "campaign_simulation_diff", 4))
        self.assertTrue(any(f["faction"] == "france" for f in d["factions"]))
        self.assertIn("->", run("--text", "sim", "diff", self.m2, "--turns", "5", "--runs", "2",
                                "--overrides", '{"factions": {"france": {"money": 90000}}}')[1])
        copy = self.tmp / "m2_copy"
        actions.copy_mod(self.m2, copy)
        same = actions.sim_diff(self.m2, against=copy, turns=10, runs=3)
        self.assertEqual((same["factions_moved"], same["factions"]), (0, []))
        actions.strat_edit(copy, [{"op": "set_owner", "region": "Gamma_Province", "faction": "france"}], do_save=True)
        moved = actions.sim_diff(self.m2, against=copy, turns=10, runs=3)
        self.assertGreater(moved["factions_moved"], 0)
        self.assertEqual(js("sim", "diff", self.m2)[0], 2)
        self.assertEqual(js("sim", "diff", self.m2, "--against", copy, "--overrides", "{}")[0], 2)

    def test_port_report(self):
        from twex.script import vocab
        only_m2 = vocab.compare("events")["m2ex_only"][0]
        camp = self.m2 / "data/world/maps/campaign/imperial_campaign"
        (camp / "campaign_script.txt").write_text(
            f"script\nmonitor_event {only_m2} TrueCondition\nend_monitor\n"
            "monitor_event FactionTurnStart TrueCondition\nend_monitor\nend_script\n")
        code, rep = js("port-report", self.m2, "--to", "rex")
        self.assertEqual((code, rep["from"], rep["to"]), (0, "m2ex", "rex"))
        self.assertEqual(rep["sections"]["script_events"]["items"], [{"name": only_m2, "uses": 1}])
        lines = {i["name"]: i["uses"] for i in rep["sections"]["campaign_lines"]["items"]}
        self.assertEqual(lines["settlement castle (Rome has no castles)"], 1)
        self.assertEqual(lines["faction_standings"], 1)
        back = actions.port_report(self.rex, "m2ex")
        self.assertIn("superfaction", {i["name"] for i in back["sections"]["campaign_lines"]["items"]})
        self.assertEqual(js("port-report", self.m2, "--to", "m2ex")[0], 2)

    def test_log(self):
        log = self.tmp / "system.log.txt"
        log.write_text(LOG)
        code, rep = js("log", log, "--worst", "warning")
        self.assertEqual(code, 0)
        err = [p for p in rep["problems"] if p["level"] == "error"][0]
        self.assertEqual((err["count"], err["file"], err["line"]), (2, "data/export_descr_unit.txt", 12))
        self.assertEqual(rep["counts"], {"error": 2, "warning": 1})
        self.assertTrue(all("mounted pack" not in p["message"] for p in rep["problems"]))
        self.assertEqual(len(js("log", log, "--worst", "error")[1]["problems"]), 1)
        self.assertIn("export_descr_unit.txt", run("--text", "log", log)[1])
        self.assertEqual(run("log")[0], 2)
        tri = actions.triage(self.rex, log=log)
        self.assertTrue(any("log has errors" in t for t in tri["do_first"]))


class Mcp(Base):
    def call(self, tool, **args):
        reply = handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": args}})
        return reply["result"]["isError"], json.loads(reply["result"]["content"][0]["text"])

    def test_every_tool_is_listed_and_marked(self):
        listed = {t["name"]: t for t in handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]
                  if not t["name"].startswith("studio_")}
        self.assertEqual(list(listed), list(TOOLS))
        self.assertTrue(WRITES <= set(TOOLS))
        for name, t in listed.items():
            self.assertEqual(t["annotations"]["readOnlyHint"], name not in WRITES, name)
            if name in ("twex_engine_build", "twex_load_test", "twex_engine_branch_repo", "twex_engine_branch_new",
                        "twex_engine_branch_checkout", "twex_engine_remote_build", "twex_tools_run", "twex_saves_viewer"):   # these run programs, only with run
                self.assertIn("run", t["inputSchema"]["properties"], name)
            elif name in WRITES and name not in ("twex_undo", "twex_copy_mod"):
                self.assertIn("save", t["inputSchema"]["properties"], name)
        init = handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})["result"]
        for needle in ("Warrior_Queen", "Ian Cameron", "KingSav3ge", "T!DEMarch"):
            self.assertIn(needle, init["instructions"])

    def test_writes_need_save(self):
        mod = str(self.m2)
        strat = self.m2 / STRAT
        ff.edit(strat, "unlockable\r\nend\r\n", "")
        before = strat.read_bytes()
        bad, rep = self.call("twex_check", mod=mod)
        self.assertFalse(bad)
        self.assertEqual(rep["counts"]["fatal"], 1)
        _, dry = self.call("twex_fix", mod=mod, codes=["all"])
        self.assertFalse(dry["saved"])
        self.assertEqual(strat.read_bytes(), before)
        _, done = self.call("twex_fix", mod=mod, codes=["all"], save=True)
        self.assertTrue(done["saved"])
        _, edit = self.call("twex_strat_edit", mod=mod, save=True,
                            ops=[{"op": "faction_field", "faction": "england", "key": "denari", "value": 1}])
        self.assertTrue(edit["saved"])
        _, hist = self.call("twex_history", folder=mod)
        self.assertEqual(len(hist["entries"]), 2)
        for e in hist["entries"]:
            self.assertFalse(self.call("twex_undo", folder=mod, entry=e["id"])[0])
        self.assertEqual(strat.read_bytes(), before)

    def test_the_rest_answer(self):
        mod = str(self.rex)
        self.assertEqual(self.call("twex_triage", mod=mod)[1]["game"], "rex")
        self.assertIn("operations", self.call("twex_strat_ops")[1])
        self.assertGreater(self.call("twex_script_vocab", kind="events", game="rex", query="Turn")[1]["matched"], 0)
        self.assertIn("rex_only", self.call("twex_script_compare")[1])
        self.assertIn("classes", self.call("twex_script_api")[1])
        _, new = self.call("twex_new_mod", parent=str(self.tmp), name="n1", game="m2ex")
        self.assertFalse(new["saved"])
        self.assertFalse((self.tmp / "n1").exists())
        _, sc = self.call("twex_script_new", mod=mod, name="s1", save=True)
        self.assertTrue(sc["saved"])
        self.assertEqual(self.call("twex_script_check", mod=mod)[1]["files"], 1)
        self.assertIn("games", self.call("twex_games")[1])
        self.assertIn("system", self.call("twex_engine_doctor")[1])
        self.assertFalse(self.call("twex_engine_source", source=str(self.tmp))[1]["ok"])
        self.assertEqual(self.call("twex_engine_status", game_dir=str(self.tmp))[1]["installs"], [])
        bad, err = self.call("twex_engine_install", package=str(self.tmp), game_dir=str(self.tmp))
        self.assertTrue(bad)
        self.assertIn("error", err)
        _, cp = self.call("twex_copy_mod", mod=mod, dest=str(self.tmp / "cp"))
        self.assertTrue((self.tmp / "cp" / "data").is_dir())
        log = self.tmp / "system.log.txt"
        log.write_text(LOG)
        self.assertEqual(self.call("twex_log", log=str(log))[1]["counts"]["error"], 2)


if __name__ == "__main__":
    unittest.main()
