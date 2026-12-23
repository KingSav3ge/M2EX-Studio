"""TWIT's script converter (twit.script.s2s): campaign text scripts to Squirrel for M2EX and REX.

Set TWIT_QUIRREL to a Quirrel runner (built from the engine's external/quirrel, 4.41.0: it compiles and
runs each file given, in order, in one VM) to compile the output and run it against a stand-in for
::game and ::events (tests/data/s2s). Without it the structural tests still run.
"""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from twit import actions
from twit.script import s2s
from . import fixtures_full as ff

DATA = Path(__file__).resolve().parent / "data" / "s2s"

SCRIPT = """script
declare_counter paid
set_counter paid 0
monitor_event FactionTurnStart FactionType england
    and not I_CompareCounter paid > 1
    and FactionIsLocal
    console_command add_money england, 250
    inc_counter paid 1
    if I_TurnNumber > 3
        set_event_counter england_rich 1
        terminate_monitor
    end_if
end_monitor
monitor_event CharacterTurnStart Trait GoodCommander >= 2
    and IsFactionLeader
    historic_event big_leader
end_monitor
for_each settlement in world
    if SettlementName London
        add_hidden_resource local gold
    end_if
end_for
while I_TurnNumber < 2
end_while
set_counter paid 0
monitor_event NoSuchEvent
    console_command add_money 1
end_monitor
wait_monitors
end_script
"""

DRIVE = """
local eng = ::H.factions[0]; local fra = ::H.factions[1]
local rec = { isLeader = true, faction = eng, function traitLevel(n) { return n == "GoodCommander" ? 3 : 0 } }
::fire("FactionTurnStart", { faction = fra })
::fire("CharacterTurnStart", { characterRecord = rec, character = null })
::fire("campaignTick")
::H.turn = 2
::fire("campaignTick")
::fire("FactionTurnStart", { faction = eng })
::fire("FactionTurnStart", { faction = eng })
::H.turn = 4
::fire("FactionTurnStart", { faction = eng })
::fire("FactionTurnStart", { faction = eng })
::fire("FactionTurnStart", { faction = eng })
local p = ::persistent.s2s_campaign_script
::print("paid=" + p.counters.paid + "\\n")
::print("step=" + p.step + "\\n")
::print("console=" + ";".join(::H.console) + "\\n")
::print("cmds=" + ";".join(::H.cmds) + "\\n")
::print("ended=" + ";".join(p.ended.keys()) + "\\n")
"""


class Convert(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.src = self.tmp / "campaign_script.txt"
        self.src.write_text(SCRIPT)

    def test_written_for_the_engine_api(self):
        for game in s2s.GAMES:
            out = s2s.convert(self.src, game)["output"]
            self.assertIn('::events.on(ev', out)
            self.assertIn('S.monitor("L4", "FactionTurnStart"', out)
            self.assertIn('S.cond("I_TurnNumber > 3")', out)                  # needs no trigger: the engine
            self.assertIn('(S.fac(e)?.name == "england")', out)              # reads the event: Squirrel
            self.assertIn('S.console("add_money", "england, 250")', out)
            self.assertIn('S.cmd("historic_event", "big_leader")', out)
            self.assertIn('S.cmd("add_hidden_resource", @() S.sname(__e2) + " gold")', out)
            self.assertIn('S.end("L4")', out)
            for bad in ("import(", "M2TWEOP", " and ", "CS."):
                self.assertNotIn(bad, out.split("local function __body")[1])
            self.assertIn(f'game = "{game}"', out)

    def test_each_engine_has_its_own_runtime(self):
        m, r = (s2s.runtime_text(g, "x") for g in s2s.GAMES)
        self.assertIn("M2EX (Medieval II)", m)
        self.assertIn("REX (Rome)", r)

    def test_report(self):
        rep = s2s.convert(self.src, "m2ex")["report"]
        codes = {f["code"] for f in rep["findings"]}
        self.assertIn("event_unknown", codes)
        self.assertEqual(rep["monitors"], 3)
        self.assertGreaterEqual(rep["errors"], 1)
        f = next(f for f in rep["findings"] if f["code"] == "event_unknown")
        self.assertEqual((f["severity"], f["line"]), ("error", 26))

    def test_needs_trigger_is_an_error(self):
        self.src.write_text("script\nmonitor_event FactionTurnStart OnAWarFooting\n    historic_event war\nend_monitor\nend_script\n")
        rep = s2s.convert(self.src, "rex")["report"]
        self.assertEqual([f["code"] for f in rep["findings"] if f["severity"] == "error"], ["needs_trigger"])

    def test_rr_groups_and_hidden_resources(self):
        edb = self.tmp / "edb.txt"
        edb.write_text("hidden_resources judaea\n")
        self.src.write_text("script\nmonitor_event SettlementTurnStart HasResource judaea\n"
                            "    && ( FactionType romans_julii\n    || FactionType egypt )\n"
                            "    add_money 1\nend_monitor\nend_script\n")
        got = s2s.convert(self.src, "rex", "rr-text", edb=str(edb))
        self.assertEqual(got["report"]["hidden_mapped"], 1)
        self.assertIn('(S.hidden(e, "judaea") && ((S.fac(e)?.name == "romans_julii") || '
                      '(S.fac(e)?.name == "egypt")))', got["output"])

    def test_actions_route_squirrel_targets_here(self):
        got = actions.script_convert_file(self.src, game="m2ex")
        self.assertEqual(got["writer"], "twit")
        self.assertIn("S.run(__body)", got["output"])
        old = actions.script_convert_file(self.src, game="m2ex", writer="original")
        self.assertIn("CS.", old["output"])
        mod = ff.make_m2ex_mod(self.tmp / "m2")
        done = actions.script_convert_file(self.src, game="m2ex", mod=mod, do_save=True)
        self.assertTrue((mod / "script/modules/campaign_script.nut").is_file())
        self.assertFalse((mod / "script/campaign_script_compat.nut").exists())
        (mod / "script/modules/00_compat.nut").write_text("// loader\n")
        done = actions.script_convert_file(self.src, game="m2ex", mod=mod, do_save=True)
        self.assertTrue((mod / "script/m2ex/campaign_script.nut").is_file())

    @unittest.skipUnless(os.environ.get("TWIT_QUIRREL"), "set TWIT_QUIRREL to a Quirrel 4.41 runner")
    def test_runs_in_quirrel(self):
        for game in s2s.GAMES:
            nut = self.tmp / f"out_{game}.nut"
            nut.write_text(s2s.convert(self.src, game)["output"])
            drive = self.tmp / "drive.nut"
            drive.write_text(DRIVE)
            run = subprocess.run([os.environ["TWIT_QUIRREL"], str(DATA / "prelude.nut"), str(DATA / "world.nut"),
                                  str(nut), str(drive)], capture_output=True, text=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stderr)
            got = dict(l.split("=", 1) for l in run.stdout.splitlines() if "=" in l)
            # france's turn and the wait for turn 2 don't pay; england is paid at turn 2 (twice:
            # 'paid > 1' stops it), then the turn-4 monitor ends it.
            self.assertEqual(got["console"], "add_money england, 250;add_money england, 250")
            self.assertEqual(got["cmds"], "add_hidden_resource London gold;historic_event big_leader")
            self.assertEqual(got["paid"], "2")
            self.assertEqual(got["ended"], "")
            self.assertEqual(got["step"], "5")


class WithTheEngineChange(unittest.TestCase):
    """A build with the trigger-scope change (::game.evaluateConditionAt and friends)."""

    SRC = ("script\nfor_each settlement in world\n    if SettlementBuildingExists >= barracks\n"
           "        console_command add_money 5\n    end_if\nend_for\nend_script\n")
    AT = """
::game.evaluateConditionAt <- function(line, s) { ::H.cmds.append("at " + s.name + ": " + line); return s.name == "London" }
::game.evaluateConditionFor <- function(line, c) { return false }
::game.runScriptCommandAt <- function(c, a, s) { return true }
::game.runScriptCommandFor <- function(c, a, ch) { return true }
"""
    DRIVE = '::print("cmds=" + ";".join(::H.cmds) + "\\n")\n::print("console=" + ";".join(::H.console) + "\\n")\n'

    @unittest.skipUnless(os.environ.get("TWIT_QUIRREL"), "set TWIT_QUIRREL to a Quirrel 4.41 runner")
    def test_loop_conditions_go_to_the_engine(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = tmp / "loop.txt"
            src.write_text(self.SRC)
            got = s2s.convert(src, "m2ex")
            self.assertEqual([f["code"] for f in got["report"]["findings"]], ["needs_trigger"])
            (tmp / "out.nut").write_text(got["output"])
            (tmp / "at.nut").write_text(self.AT)
            (tmp / "drive.nut").write_text(self.DRIVE)
            run = subprocess.run([os.environ["TWIT_QUIRREL"], str(DATA / "prelude.nut"), str(DATA / "world.nut"),
                                  str(tmp / "at.nut"), str(tmp / "out.nut"), str(tmp / "drive.nut")],
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stderr)
            out = dict(l.split("=", 1) for l in run.stdout.splitlines() if "=" in l)
            self.assertEqual(out["cmds"], "at London: SettlementBuildingExists >= barracks;"
                                          "at Paris: SettlementBuildingExists >= barracks")
            self.assertEqual(out["console"], "add_money 5")


if __name__ == "__main__":
    unittest.main()
