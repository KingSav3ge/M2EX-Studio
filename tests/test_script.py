"""Scripting: the engines' events and conditions, the Squirrel API, the converter, new scripts."""
from pathlib import Path
import tempfile
import unittest

from twit import actions
from twit.games import get_game
from twit.script import api, convert, plugin, vocab

from . import fixtures_full as ff

SCRIPT = """script
declare_counter turns_done
monitor_event FactionTurnStart FactionType england
    and I_TurnNumber > 2
    add_money england 500
    inc_counter turns_done 1
end_monitor
wait_monitors
end_script
"""


class Vocab(unittest.TestCase):
    def test_events_per_game(self):
        m2 = vocab.search("events", "m2ex", limit=0)
        rex = vocab.search("events", "rex", limit=0)
        self.assertGreater(m2["total"], 100)
        self.assertGreater(rex["total"], 100)
        self.assertNotEqual(m2["total"], rex["total"])
        hit = vocab.search("events", "m2ex", "FactionTurnStart")
        self.assertEqual(hit["items"][0]["name"], "FactionTurnStart")
        self.assertTrue(vocab.known_event("rex", "FactionTurnStart"))
        self.assertFalse(vocab.known_event("rex", "NoSuchEventAtAll"))

    def test_compare_lists_what_one_engine_lacks(self):
        got = vocab.compare("events")
        self.assertGreater(got["both"], 50)
        self.assertTrue(got["m2ex_only"])
        self.assertFalse(set(got["m2ex_only"]) & set(got["rex_only"]))
        self.assertGreater(actions.script_vocab("conditions", "rex", "Turn")["matched"], 0)


class Api(unittest.TestCase):
    def test_summary_and_search(self):
        s = api.summary()
        self.assertGreater(s["classes"], 10)
        got = actions.script_api_search("money")
        self.assertGreater(len(got["items"]), 0)
        self.assertTrue(all("money" in (i["name"] + i.get("doc", "") + i.get("owner", "")).lower() for i in got["items"]))

    def test_rex_leaves_out_medieval_only_members(self):
        by_name = {}
        for c in api.load().values():
            if not c.name.startswith("Enum"):
                for m in c.members.values():
                    by_name.setdefault(m.name, []).append(m.m2_only)
        only = sorted(n for n, marks in by_name.items() if all(marks))
        self.assertTrue(only, "the API file marks nothing as Medieval II only")
        name = only[0]
        hits = api.check_script(f"local x = thing.{name}  // .{only[-1]} in a comment\n", "rex")
        self.assertEqual([h["member"] for h in hits], [name])
        self.assertEqual(api.check_script(f"local x = thing.{name}\n", "m2ex"), [])
        shared = sorted(n for n, marks in by_name.items() if not any(marks))[0]
        self.assertEqual(api.check_script(f"local x = thing.{shared}\n", "rex"), [])
        for item in api.search(name, game="rex", limit=0)["items"]:
            self.assertFalse(item.get("m2ex_only") and item["name"] == name)


class ApiFiles(unittest.TestCase):
    A = """/// A thing.
class Thing {
    /// integer (read-only) - How many.
    count = null
    /// What it does.
    /// @return bool
    function go() {}
}
"""

    def test_diff_and_resolve(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp)
            for port, text in (("m2", self.A), ("rtw", self.A.replace("    /// What it does.\n    /// @return bool\n    function go() {}\n", ""))):
                d = src / "docs" / "scripting" / "generated" / port
                d.mkdir(parents=True)
                (d / "api.d.nut").write_text(text)
            got = actions.script_api_diff("m2ex", "rex", engine_source=str(src))
            self.assertEqual(got["only_in_a"]["first_members"], ["Thing.go"])
            self.assertEqual(got["only_in_b"]["members"], 0)
            self.assertFalse(got["same"])
            self.assertTrue(actions.script_api_diff("rex", "rex", engine_source=str(src))["same"])
            self.assertEqual(actions.script_api_search(api_file="rex", engine_source=str(src))["functions"], 0)
            self.assertGreater(actions.script_api_diff("shipped", "m2ex", engine_source=str(src))["only_in_a"]["members"], 100)
            with self.assertRaises(ValueError):
                api.resolve("rex", str(src / "nowhere"))
        self.assertIsNone(api.resolve("shipped"))
        self.assertEqual(api.resolve("/x/api.d.nut"), "/x/api.d.nut")


class Convert(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.src = self.tmp / "campaign_script.txt"
        self.src.write_text(SCRIPT)

    def test_profiles(self):
        ids = {p["id"] for p in convert.profiles()}
        for g in ("m2ex", "rex"):
            s, t = convert.default_profiles(get_game(g))
            self.assertIn(s, ids)
            self.assertIn(t, ids)

    def test_text_to_squirrel(self):
        got = actions.script_convert_file(self.src, game="m2ex")
        self.assertIn("output", got)
        self.assertIn("england", got["output"])
        self.assertGreater(got["lines"], 3)
        out = self.tmp / "out" / "cs.nut"
        got = actions.script_convert_file(self.src, game="m2ex", out=out)
        self.assertEqual(got["written"], str(out.resolve()))
        self.assertTrue(out.read_text().strip())
        with self.assertRaises(ValueError):
            actions.script_convert_file(self.src)

    def test_into_a_mod_is_a_plan_until_saved(self):
        mod = ff.make_m2ex_mod(self.tmp / "m2")
        dry = actions.script_convert_file(self.src, game="m2ex", mod=mod)
        self.assertFalse(dry["saved"])
        self.assertFalse((mod / "script").exists())
        done = actions.script_convert_file(self.src, game="m2ex", mod=mod, do_save=True)
        self.assertTrue((mod / "script/modules/campaign_script.nut").is_file())
        self.assertTrue(all((mod / c["file"]).is_file() for c in done["plan"]["changes"]))


class NewScript(unittest.TestCase):
    def test_module_and_plugin(self):
        with tempfile.TemporaryDirectory() as tmp:
            mod = ff.make_rex_mod(Path(tmp) / "rex")
            self.assertEqual(list(plugin.files("a", get_game("rex"), "module")), ["script/modules/a.nut"])
            done = actions.script_new(mod, "first", do_save=True)
            self.assertTrue(done["saved"])
            with self.assertRaises(ValueError):
                actions.script_new(mod, "first")
            actions.script_new(mod, "second", kind="plugin", do_save=True)
            self.assertIn('entry = "second_main"', (mod / "script/manifest.nut").read_text())
            self.assertTrue((mod / "script/second_main.nut").is_file())
            rep = actions.check(mod, only=["script"])
            self.assertEqual((rep["counts"]["fatal"], rep["counts"]["error"]), (0, 0), rep["findings"])
            self.assertEqual(actions.script_check(mod)["files"], 3)


if __name__ == "__main__":
    unittest.main()
