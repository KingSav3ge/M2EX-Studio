"""Engine facts (twit.ex.facts) and limits (twit.ex.limits), and the checks built on them.

The engine source is private, so the scanner is tested on a small made-up tree written here: two
project files, a shared file with #ifdef RTW blocks, each game's own trigger and command files and a
local registration macro of the kind the real source uses.
"""
from pathlib import Path
import json
import shutil
import subprocess
import tempfile
import unittest

from twit import actions
from twit.ex import facts, limits

from . import fixtures_full as ff

VCX = '<Project>\n{}\n</Project>\n'


def _proj(files):
    return VCX.format("\n".join(f'  <ClCompile Include="{f}" />' for f in files))


SHARED = r'''
TOKEN LOG_CMD::s_token("log", LOG_CMD::create);
DEFINE_COMMAND_DOCUMENTATION_DEMON(LOG_CMD,
/*Identifier*/ "log",
/*Parameters*/ "level, text",
/*Description*/ "write to the log",
/*Sample use*/ "log always hello",
/*Implemented*/ "Yes",
/*Author*/ "Guy")
#ifdef RTW
TOKEN SENATE_CMD::s_token("senate_only", SENATE_CMD::create);
static const char* f = "data/descr_senate_ex.txt";
#else
TOKEN CRUSADE_CMD::s_token("crusade_only", CRUSADE_CMD::create);
#endif
#ifndef RTW
CONDITION_TOKEN POPE::s_token("IsPope", POPE::create);
#endif
static const char* g = "descr_ex.txt";
'''

M2_TRIGGERS = r'''
DEFINE_EVENT_DOCUMENTATION_DEMON(ET_A, "FactionTurnStart", "A faction starts its turn", "faction", "Guy")
DEFINE_TRIGGER_DATA(ET_A, "FactionTurnStart")
CONDITION_TOKEN TN::s_token("I_TurnNumber", TN::create);
DEFINE_CONDITION_DOCUMENTATION_DEMON(TN, "I_TurnNumber", "", "logic token, turn number", "I_TurnNumber > 5",
    "The turn number", "Either", "Yes", "Guy")
'''

RTW_TRIGGERS = r'''
DEFINE_TRIGGER_DATA(ET_A, "FactionTurnStart")
#define DEFINE_STUB_EVENT(CLASS, NAME, DESC, EXPORTS) \
class CLASS : public EVENT_TRIGGER { }; \
DEFINE_EVENT_DOCUMENTATION_DEMON(CLASS, NAME, DESC " [stub]", EXPORTS, "x") \
DEFINE_TRIGGER_DATA(CLASS, NAME)

DEFINE_STUB_EVENT(ET_B, "AdvisorOpened", "The advisor opened", "")
#define MATH_COMMAND(ClassName, token_str, op, doc_desc, doc_sample) \
DEFINE_COMMAND_DOCUMENTATION_DEMON(ClassName, token_str, "counter, value", doc_desc, doc_sample, "Yes", "") \
TOKEN ClassName::s_token(token_str, ClassName::create);
MATH_COMMAND(SUB, "sub_counter", a - b,
             "subtract from a counter", "sub_counter gold 3")
CONDITION_TOKEN TN::s_token("I_TurnNumber", TN::create);
'''


def make_tree(root: Path) -> Path:
    (root / "src/game").mkdir(parents=True)
    (root / "src/game_rtw").mkdir(parents=True)
    (root / "src/game/shared.cpp").write_text(SHARED)
    (root / "src/game/campaign_triggers.cpp").write_text(M2_TRIGGERS)
    (root / "src/game_rtw/campaign_triggers.cpp").write_text(RTW_TRIGGERS)
    (root / "medieval2.vcxproj").write_text(_proj([r"src\game\shared.cpp", r"src\game\campaign_triggers.cpp"]))
    (root / "romans.vcxproj").write_text(_proj([r"src\game\shared.cpp", r"src\game_rtw\campaign_triggers.cpp"]))
    return root


class Preprocessor(unittest.TestCase):
    def test_blocks_for_each_game(self):
        text = "a\n#ifdef RTW\nrome\n#else\nmedieval\n#endif\n#ifndef RTW\nm2\n#endif\n#if FOO\nboth\n#endif\n"
        rex, m2 = facts.for_game(text, "rex"), facts.for_game(text, "m2ex")
        self.assertIn("rome", rex)
        self.assertNotIn("medieval", rex)
        self.assertNotIn("m2", rex.split())
        self.assertIn("medieval", m2)
        self.assertNotIn("rome", m2)
        self.assertIn("both", rex)
        self.assertIn("both", m2)
        self.assertEqual(len(rex.split("\n")), len(text.splitlines()))     # line numbers kept

    def test_elif_defined(self):
        text = "#ifdef M2TW\nm\n#elif defined(RTW)\nr\n#endif\n"
        self.assertEqual(facts.for_game(text, "rex").split(), ["r"])
        self.assertEqual(facts.for_game(text, "m2ex").split(), ["m"])


class Scan(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.addCleanup(self._t.cleanup)
        self.root = make_tree(Path(self._t.name) / "engine")

    def test_names_follow_the_project_files(self):
        v = facts.scan_vocab(self.root)
        m2, rex = v["m2ex"], v["rex"]
        self.assertIn("log", m2["commands"])
        self.assertIn("log", rex["commands"])
        self.assertIn("crusade_only", m2["commands"])
        self.assertNotIn("crusade_only", rex["commands"])
        self.assertIn("senate_only", rex["commands"])
        self.assertNotIn("senate_only", m2["commands"])
        self.assertIn("IsPope", m2["conditions"])
        self.assertNotIn("IsPope", rex["conditions"])
        self.assertIn("descr_senate_ex.txt", rex["files"])
        self.assertNotIn("descr_senate_ex.txt", m2["files"])
        self.assertIn("descr_ex.txt", m2["files"])

    def test_documentation_is_read(self):
        v = facts.scan_vocab(self.root)
        log = v["m2ex"]["commands"]["log"]
        self.assertEqual(log["params"], "level, text")
        self.assertEqual(log["sample"], "log always hello")
        self.assertTrue(log["implemented"])
        ev = v["m2ex"]["events"]["FactionTurnStart"]
        self.assertEqual(ev["exports"], ["faction"])
        tn = v["m2ex"]["conditions"]["I_TurnNumber"]
        self.assertEqual(tn["where"], "either")
        self.assertEqual(tn["params"], "logic token, turn number")

    def test_local_macros_register_names(self):
        v = facts.scan_vocab(self.root)["rex"]
        self.assertTrue(v["events"]["AdvisorOpened"]["stub"])
        self.assertEqual(v["events"]["AdvisorOpened"]["doc"], "The advisor opened")
        self.assertEqual(v["commands"]["sub_counter"]["doc"], "subtract from a counter")
        self.assertNotIn("CLASS", v["events"])
        self.assertNotIn("token_str", v["commands"])

    def test_without_project_files_the_folders_decide(self):
        (self.root / "romans.vcxproj").unlink()
        v = facts.scan_vocab(self.root)
        self.assertIn("FactionTurnStart", v["rex"]["events"])
        self.assertIn("AdvisorOpened", v["rex"]["events"])
        self.assertNotIn("log", v["rex"]["commands"])        # src/game counts as M2EX only then

    def test_build_diff(self):
        tip = {"m2ex": {"events": {"A", "B"}, "switches": {"descr_ex.txt:x"}, "api": {"game.f"}}}
        old = {"m2ex": {"events": {"A", "C"}, "switches": set(), "api": set()}}
        d = facts.build_diff(tip, old, ["m2ex"])
        self.assertEqual(d["lacks"]["m2ex"]["events"], ["B"])
        self.assertEqual(d["dropped_since"]["m2ex"]["events"], ["C"])
        self.assertIn("api", d["lacks"]["m2ex"]["_not_compared"])

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_builds_from_git_history(self):
        def git(*a):
            subprocess.run(["git", "-C", str(self.root), *a], check=True, capture_output=True)
        git("init", "-q")
        git("-c", "user.email=t@t", "-c", "user.name=t", "add", "-A")
        git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "old")
        old = subprocess.run(["git", "-C", str(self.root), "rev-parse", "HEAD"], capture_output=True,
                             text=True).stdout.strip()
        p = self.root / "src/game/campaign_triggers.cpp"
        p.write_text(p.read_text() + '\nDEFINE_TRIGGER_DATA(ET_N, "NewEvent")\n')
        git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qam", "new")
        got = facts.scan_builds(self.root, [{"commit": old[:9], "label": "old", "games": ["m2ex"]}])
        self.assertEqual(got[0]["lacks"]["m2ex"]["events"], ["NewEvent"])
        self.assertEqual(got[0]["full_commit"], old)

    def test_rescan_saves_where_load_reads(self):
        dest = Path(self._t.name) / "facts.json"
        out = facts.rescan(str(self.root), builds=False, do_save=True, dest=dest)
        self.assertEqual(out["saved"], str(dest))
        data = json.loads(dest.read_text())
        self.assertEqual(data["format"], facts.FORMAT)
        self.assertIn("log", data["games"]["rex"]["commands"])


class Shipped(unittest.TestCase):
    """The facts TWIT ships, read from the real engine source."""

    def test_counts_and_builds(self):
        d = facts.load()
        self.assertEqual(d["format"], facts.FORMAT)
        for g in ("m2ex", "rex"):
            self.assertGreater(len(d["games"][g]["events"]), 150)
            self.assertGreater(len(d["games"][g]["commands"]), 200)
        self.assertEqual([b["commit"] for b in d["builds"]], [b["commit"] for b in facts.KNOWN_BUILDS])
        self.assertTrue(d["games"]["rex"]["events"]["AdvisorOpened"]["stub"])
        self.assertNotIn("AdvisorOpened", d["games"]["m2ex"]["events"])

    def test_lookup_and_find_build(self):
        got = facts.lookup("console_command", kind="commands")
        self.assertEqual({r["game"] for r in got["results"]}, {"m2ex", "rex"})
        self.assertIsNotNone(facts.find_build("7c1e582c8abc"))
        self.assertIsNone(facts.find_build("deadbeef"))
        rep = facts.builds_report("7c1e582c8")
        self.assertIn("descr_senate_ex.txt", rep["build"]["lacks"]["rex"]["files"])


class Limits(unittest.TestCase):
    def test_report(self):
        got = actions.ex_limits("army", "rex")
        ids = [r["id"] for r in got["limits"]]
        self.assertIn("army_size_campaign", ids)
        self.assertNotIn("m2ex", got["limits"][0])
        self.assertEqual(limits.army_cap(), 20)
        self.assertEqual(limits.army_cap(True), 40)

    def test_verify_reads_a_checkout(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            (root / "src/game").mkdir(parents=True)
            (root / "src/game/army_mode.h").write_text("static constexpr card32 CLASSIC_CAP = 20;\n"
                                                        "static constexpr card32 LARGE_CAP = 40;\n")
            got = limits.verify(root)
            self.assertEqual(got["army_size_campaign"]["both"], "20")
            self.assertEqual(got["army_size_large"]["both"], "40")
            self.assertIsNone(got["climates"]["m2ex"])


CAMP = "data/world/maps/campaign/imperial_campaign"


class Checks(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.addCleanup(self._t.cleanup)
        self.tmp = Path(self._t.name)

    def codes(self, mod, only):
        out = {}
        for f in actions.check(mod, only=only)["findings"]:
            out.setdefault(f["code"], []).append(f)
        return out

    def test_unknown_campaign_script_command(self):
        m2 = ff.make_m2ex_mod(self.tmp / "m2")
        (m2 / CAMP / "campaign_script.txt").write_text(
            "script\ndeclare_counter x\nmonitor_event FactionTurnStart TrueCondition\n    set_counter x 1\n"
            "    made_up_command 3\n    and_not_a_command\nend_monitor\nwait 1\nend_script\n")
        got = self.codes(m2, ["script"])
        msgs = [f["message"] for f in got.get("script.command_unknown", [])]
        self.assertTrue(any(m.startswith("made_up_command") for m in msgs), msgs)
        self.assertFalse(any(m.startswith(("set_counter", "declare_counter", "wait")) for m in msgs), msgs)

    def test_rex_stub_event(self):
        rex = ff.make_rex_mod(self.tmp / "rex")
        (rex / CAMP / "campaign_script.txt").write_text(
            "script\nmonitor_event AdvisorOpened TrueCondition\n    terminate_monitor\nend_monitor\nend_script\n")
        got = self.codes(rex, ["script"])
        self.assertIn("script.event_never_fires", got)
        self.assertNotIn("script.event_unknown", got)

    def test_army_size(self):
        m2 = ff.make_m2ex_mod(self.tmp / "m2")
        strat = m2 / CAMP / "descr_strat.txt"
        text = strat.read_bytes().decode("cp1252")
        unit = "unit\t\tPeasants\t\t\t\texp 1 armour 0 weapon_lvl 0\r\n"
        i = text.index(unit)
        strat.write_bytes((text[:i] + unit * 25 + text[i:]).encode("cp1252"))
        got = self.codes(m2, ["strat"])
        self.assertIn("strat.army_over_classic_cap", got)
        self.assertNotIn("strat.army_over_cap", got)
        strat.write_bytes((text[:i] + unit * 45 + text[i:]).encode("cp1252"))
        got = self.codes(m2, ["strat"])
        self.assertEqual(got["strat.army_over_cap"][0]["severity"], "error")


class BuildCheck(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.addCleanup(self._t.cleanup)
        self.tmp = Path(self._t.name)

    def test_named_build(self):
        rex = ff.make_rex_mod(self.tmp / "rex")
        (rex / "data/descr_ex.txt").write_text("siege_surrender true\nmax_factions 40\n")
        (rex / "data/descr_senate_ex.txt").write_text("; senate\n")
        (rex / CAMP / "campaign_script.txt").write_text(
            "script\nmonitor_event AdvisorOpened TrueCondition\nend_monitor\nend_script\n")
        sdir = rex / "script/modules"
        sdir.mkdir(parents=True)
        b = facts.find_build("078b01a2c")
        missing_api = next(n for n in b["lacks"]["rex"]["api"] if n[:1].islower() and n.count(".") == 1)
        (sdir / "m.nut").write_text(f"::{missing_api}(1)\n")
        got = actions.ex_build_check(str(rex), game="rex", build="078b01a2c")
        self.assertTrue(got["known"])
        codes = {f["code"] for f in got["findings"]}
        self.assertTrue({"build.switch_unknown", "build.file_unread", "build.script_name_unknown",
                         "build.api_missing"} <= codes, codes)
        msgs = " ".join(f["message"] for f in got["findings"])
        self.assertIn("siege_surrender", msgs)
        self.assertNotIn("max_factions", msgs)

    def test_unknown_build_and_exe(self):
        rex = ff.make_rex_mod(self.tmp / "rex")
        got = actions.ex_build_check(str(rex), game="rex", build="deadbeef1")
        self.assertFalse(got["known"])
        game = self.tmp / "game"
        game.mkdir()
        (game / "REX.exe").write_bytes(b"MZ....development x64 7c1e582c8\x00 Dec  4 2026")
        got = actions.ex_build_check(str(rex), game="rex", game_folder=str(game))
        self.assertEqual(got["build"], "7c1e582c8")
        self.assertEqual(got["found_in"], str(game))

    def test_check_group_reads_the_installed_exe(self):
        game = self.tmp / "game"
        rex = ff.make_rex_mod(game / "mods" / "mymod")
        (game / "REX.exe").write_bytes(b"MZ....development x64 7c1e582c8\x00")
        (rex / "data/descr_senate_ex.txt").write_text("; senate\n")
        got = actions.check(rex, only=["build"])
        self.assertIn("build.file_unread", {f["code"] for f in got["findings"]})


if __name__ == "__main__":
    unittest.main()
