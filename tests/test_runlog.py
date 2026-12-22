"""The run log and twex stats, the MCP server outliving a bug, and the false alarms found on AWiTW and DLVA."""
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from twex import actions, readable, runlog
from twex.cli import main
from twex.formats import modeldb
from twex.mcp import server
from twex.mod import Mod

from . import fixtures_full as ff

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HAVE_QT = importlib.util.find_spec("PySide6") is not None
STRAT = "data/world/maps/campaign/imperial_campaign/descr_strat.txt"


def cli(*args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main([str(a) for a in args])
    return code, out.getvalue() or err.getvalue()


def tool(name, **args):
    with redirect_stderr(io.StringIO()):
        r = server.handle({"id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}})["result"]
    return r["isError"], json.loads(r["content"][0]["text"])


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        env = mock.patch.dict(os.environ, {"TWEX_CONFIG": str(self.tmp / "cfg"), "TWEX_RUN_LOG": "1"})
        env.start()
        self.addCleanup(env.stop)
        self.mod = ff.make_m2ex_mod(self.tmp / "m2")

    def lines(self):
        p = runlog.folder() / "runs.jsonl"
        return [json.loads(x) for x in p.read_text("utf-8").splitlines()] if p.is_file() else []


class Runs(Base):
    def test_every_way_in_is_recorded_with_its_outcome(self):
        cli("games")
        ff.edit(self.mod / STRAT, "unit\t\tCog", "unit\t\tGalleon")
        self.assertEqual(cli("check", self.mod)[0], 1)
        self.assertTrue(tool("twex_check", mod=str(self.tmp / "nowhere"))[0])
        with mock.patch.dict(server.TOOLS, {"twex_broken": ("", server._schema({}, ()), lambda a: [][3])}):
            tool("twex_broken")
        got = [(r["via"], r["tool"], r["outcome"]) for r in self.lines()]
        self.assertEqual(got, [("cli", "games", "ok"), ("cli", "check", "problems"), ("mcp", "check", "refused"),
                               ("mcp", "broken", "crashed")])
        self.assertEqual(self.lines()[1]["findings"]["fatal"], 1)
        self.assertIn("IndexError", self.lines()[3]["error"])
        s = actions.stats()
        self.assertEqual(s["outcomes"], {"ok": 1, "problems": 1, "refused": 1, "crashed": 1})
        self.assertEqual([f["tool"] for f in s["failures"]], ["broken", "check"])
        self.assertEqual(s["tools"][0]["tool"], "broken")          # crashes first

    def test_subcommands_are_named_like_their_mcp_tool(self):
        cli("script", "events", "Turn", "--game", "rex")
        self.assertEqual(self.lines()[0]["tool"], "script_events")

    def test_off_and_stats_itself_write_nothing(self):
        cli("stats")
        tool("twex_stats")
        self.assertEqual(self.lines(), [])
        with mock.patch.dict(os.environ, {"TWEX_RUN_LOG": "0"}):
            cli("check", self.mod)
            self.assertFalse(actions.stats()["recording"])
        self.assertFalse(runlog.folder().exists())

    def test_library_calls_write_nothing(self):
        actions.check(self.mod)
        self.assertFalse(runlog.folder().exists())

    def test_a_log_that_cannot_be_written_stops_nothing(self):
        (self.tmp / "cfg").write_text("a file where the folder should be")
        self.assertEqual(cli("check", self.mod)[0], 0)

    def test_a_cut_line_is_skipped_and_a_big_log_rolls_over(self):
        cli("games")
        path = runlog.folder() / "runs.jsonl"
        with open(path, "a", encoding="utf-8") as f:
            f.write('{"time": "20')
        self.assertEqual(actions.stats()["runs"], 1)
        with mock.patch.object(runlog, "MAX_BYTES", 10):
            cli("games")
        self.assertTrue((runlog.folder() / "runs.1.jsonl").is_file())
        self.assertEqual(actions.stats()["runs"], 2)

    def test_days_and_mod(self):
        cli("check", self.mod)
        cli("games")
        self.assertEqual(actions.stats(mod=self.mod)["runs"], 1)
        old = dict(self.lines()[0], time="2020-01-01T00:00:00+00:00")
        (runlog.folder() / "runs.jsonl").write_text(json.dumps(old) + "\n", "utf-8")
        self.assertEqual((actions.stats()["runs"], actions.stats(days=0)["runs"]), (0, 1))
        self.assertEqual(cli("stats", "--days", "-1")[0], 2)


class Issues(Base):
    def last(self):
        return actions.stats()["mods"][0]

    def test_new_solved_and_back(self):
        cli("check", self.mod)
        self.assertTrue(self.last()["since_the_check_before"]["first_check"])
        ff.edit(self.mod / STRAT, "unit\t\tCog", "unit\t\tGalleon")
        cli("check", self.mod)
        m = self.last()
        self.assertEqual((m["open"]["fatal"], m["since_the_check_before"]["new"]), (1, 1))
        self.assertIn("Galleon", m["worst_open"][0]["message"])
        ff.edit(self.mod / STRAT, "unit\t\tGalleon", "unit\t\tCog")
        cli("check", self.mod, "--only", "factions")            # only some rules: solves nothing
        self.assertEqual(self.last()["open"]["fatal"], 1)
        cli("check", self.mod)
        m = self.last()
        self.assertEqual((m["open"]["fatal"], m["since_the_check_before"]["solved"], m["solved_in_all"]), (0, 1, 1))
        self.assertIn("Galleon", m["last_solved"][0]["message"])
        ff.edit(self.mod / STRAT, "unit\t\tCog", "unit\t\tGalleon")
        cli("triage", self.mod)                                 # a triage checks too
        self.assertEqual(self.last()["since_the_check_before"]["back"], 1)
        text = readable.render(actions.stats())
        self.assertIn("1 back", text)
        self.assertIn("strat.unit_unknown", text)

    def test_a_new_twex_does_not_count_as_solving(self):
        ff.edit(self.mod / STRAT, "unit\t\tCog", "unit\t\tGalleon")
        cli("check", self.mod)
        ff.edit(self.mod / STRAT, "unit\t\tGalleon", "unit\t\tCog")
        with mock.patch.object(runlog, "__version__", "9.9"):
            cli("check", self.mod)
        ch = self.last()["since_the_check_before"]
        self.assertEqual((ch["solved"], ch["cleared_by_twex"]), (0, 1))

    def test_a_broken_rule_solves_nothing(self):
        ff.edit(self.mod / STRAT, "unit\t\tCog", "unit\t\tGalleon")
        cli("check", self.mod)
        rep = actions.check(self.mod, limit=0)
        with runlog.recorded("cli", "check"):
            runlog.note_check({**rep, "findings": [], "rules_failed": ["_strat_units: boom"]})
        self.assertEqual(self.last()["open"]["fatal"], 1)


class Server(Base):
    def test_a_bug_in_one_tool_leaves_the_server_running(self):
        asked = [{"id": 1, "method": "tools/call", "params": {"name": "twex_broken"}},
                 {"id": 2, "method": "ping"}]
        out = io.StringIO()
        with mock.patch.dict(server.TOOLS, {"twex_broken": ("", server._schema({}, ()), lambda a: [][3])}), \
                redirect_stderr(io.StringIO()):
            server.serve(io.StringIO("\n".join(map(json.dumps, asked))), out)
        first, second = map(json.loads, out.getvalue().splitlines())
        self.assertTrue(first["result"]["isError"])
        self.assertIn("IndexError", first["result"]["content"][0]["text"])
        self.assertEqual((second["id"], second["result"]), (2, {}))


@unittest.skipUnless(HAVE_QT, "PySide6 isn't installed")
class Window(Base):
    def test_the_window_records_and_shows_runs(self):
        from PySide6.QtWidgets import QApplication
        from twex.gui.window import MainWindow
        app = QApplication.instance() or QApplication([])
        with mock.patch.dict(os.environ, {"TWEX_SETTINGS": str(self.tmp / "s.ini")}):
            win = MainWindow(str(self.mod), background=False)
            self.addCleanup(win.close)
            win.do_check()
            win.do_stats()
            text = win.out.toPlainText()
            app.processEvents()
        self.assertEqual([(r["via"], r["tool"]) for r in self.lines()], [("window", "check")])
        self.assertIn("1 runs", text)
        self.assertIn("Issues in", text)


class FalseAlarms(Base):
    def codes(self, base=None):
        return [f["code"] for f in actions.check(self.mod, base, limit=0)["findings"]]

    def test_the_games_own_caps_file_is_not_the_mods(self):
        base = self.tmp / "game"
        (base / "data").mkdir(parents=True)
        (base / "data" / "descr_caps_ex.txt").write_text("model_battle_source text\r\n")
        (base / "data" / "descr_model_battle.txt").write_text("type other_model\r\n")
        self.assertIsNone(Mod(self.mod, base).find("descr_caps_ex.txt"))
        self.assertIsNotNone(Mod(self.mod, base).find("descr_model_battle.txt"))
        self.assertNotIn("units.model_unknown", self.codes(base))
        self.assertIsNotNone(Mod(base).find("descr_caps_ex.txt"))      # the game itself
        (self.mod / "data" / "descr_caps_ex.txt").write_text("model_battle_source text\r\n")
        self.assertIn("units.model_unknown", self.codes(base))         # the mod's own word still counts

    def test_a_parent_mods_caps_file_is_read(self):
        parent = self.tmp / "g" / "mods" / "parent"
        (parent / "data").mkdir(parents=True)
        (parent / "data" / "descr_caps_ex.txt").write_text("ui_panels on\r\n")
        child = parent / "child"
        (child / "data").mkdir(parents=True)
        self.assertIsNotNone(Mod(child).find("descr_caps_ex.txt"))
        self.assertIsNotNone(Mod(self.mod, parent).find("descr_caps_ex.txt"))

    def test_a_comma_after_a_mercenarys_name(self):
        p = self.mod / "data/world/maps/campaign/imperial_campaign/descr_mercenaries.txt"
        p.write_text("pool Test\r\n\tunit Cog,\t\texp 0 cost 200 replenish 0.36 - 1.0 max 1 initial 1\r\n")
        self.assertNotIn("mercs.unit_unknown", self.codes())
        p.write_text("pool Test\r\n\tunit Kog,\t\texp 0 cost 200 replenish 0.36 - 1.0 max 1 initial 1\r\n")
        self.assertIn("mercs.unit_unknown", self.codes())

    def test_a_short_wasteland_record_names_nobody(self):
        p = self.mod / "data/world/maps/base/descr_regions.txt"
        with open(p, "ab") as f:
            f.write(b"\r\nWasteland\r\n\twasteland\r\n\t122 201 141\r\n")
        got = self.codes()
        self.assertNotIn("regions.creator_unknown", got)
        self.assertNotIn("regions.rebels_unknown", got)

    def test_a_length_that_counts_a_trailing_space(self):
        head = "22 serialization::archive 3 0 0 0 0 1 0 0 \n"
        sc = modeldb.scan(head + "6 spain  \n6 france \n")
        self.assertEqual((sc.bad, [b.text for b in sc.trailing]), ([], ["spain"]))
        sc = modeldb.scan(head + "6 spain \n7 france 2 \n")
        self.assertEqual(([b.text for b in sc.bad], sc.trailing), (["spain", "france"], []))

    def test_a_byte_order_mark_before_the_battle_ai(self):
        from twex.ai import bai
        body = b'<?xml version="1.0"?>\r\n<config><gta><assault-dist>20</assault-dist></gta></config>\r\n'
        p = self.tmp / "config_ai_battle.xml"
        p.write_bytes(b"\xef\xbb\xbf" + body)
        marked = bai.read(p)
        p.write_bytes(body)
        self.assertEqual(list(marked.leaves), list(bai.read(p).leaves))
        p.write_bytes(b"stray" + body)
        with self.assertRaises(Exception):
            bai.read(p)


if __name__ == "__main__":
    unittest.main()
