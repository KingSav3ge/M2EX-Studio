"""A script's settings as fields (twex.script.settings): read, change only the values, add a template with them.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
"""
from pathlib import Path
import tempfile
import unittest

from twex import actions
from twex.script import settings as st, templates

NUT = '''// my_script.nut
// By nobody
local MOD = "MY_MOD"
local STEPS = 2   // how often, 0 = never
local seen = { x = 1 }
local CFG = {
    // what a town costs
    price = -800,
    share = 5.0, open = true
    name = "a \\"b\\" // no comment"      // shown to the player
    none = null
    rates = { war = 1, "at sea" : 0x10 },
    list = ["slave", 'x' == 1 ? 1 : 2],
    years = [1080, 1200]
    worked = 2 * 3,
    f = function(a, b = {}) { return { price = 1 } }
    function g() { local CFG = { price = 9 } }
    rows = [{ price = 5 }]
}
function h() { local LOST = 4 }
'''.replace("\n", "\r\n")


class Settings(unittest.TestCase):
    def test_read(self):
        got = {f.key: (f.kind, f.value, f.about) for f in st.read(NUT)}
        self.assertEqual(got, {
            "MOD": ("text", "MY_MOD", ""), "STEPS": ("number", 2, "how often, 0 = never"),
            "CFG.price": ("number", -800, "what a town costs"), "CFG.share": ("number", 5.0, ""), "CFG.open": ("yes/no", True, ""),
            "CFG.name": ("text", 'a "b" // no comment', "shown to the player"), "CFG.none": ("nothing", None, ""),
            "CFG.rates.war": ("number", 1, ""), "CFG.rates.at sea": ("number", 16, ""), "CFG.years": ("list", [1080, 1200], "")})

    def test_change_only_the_values(self):
        new, said = st.change(NUT, {"CFG.price": "-900", "name": 'say "hi"\\', "CFG.share": 4, "CFG.none": "my_mod", "CFG.years": "[1, 2.5]",
                                    "CFG.open": "no", "STEPS": 2, "CFG.rates.at sea": 3})
        self.assertEqual(len(said), 7)
        want = NUT
        for a, b in (("-800", "-900"), ('"a \\"b\\" // no comment"', '"say \\"hi\\"\\\\"'), ("5.0", "4.0"), ("null", '"my_mod"'),
                     ("[1080, 1200]", "[1, 2.5]"), ("true", "false"), ("0x10", "3")):
            want = want.replace(a, b, 1)
        self.assertEqual(new, want)
        for bad, words in (({"CFG.price": "cheap"}, "is a number"), ({"CFG.open": 3}, "is a yes/no"), ({"cost": 1}, "no setting cost"),
                           ({"CFG.price": "1; system()"}, "is a number")):
            with self.assertRaisesRegex(ValueError, words):
                st.change(NUT, bad)

    def test_every_shipped_template_reads_and_stays_the_same(self):
        with_fields = 0
        for g in templates.SETS:
            for v in templates.catalogue(g).values():
                text = (templates.ROOT / (v["shared_file"] or v["file"])).read_text(encoding="utf-8")
                rows = st.read(text)
                with_fields += bool(rows)
                self.assertEqual(st.change(text, {f.key: f.value for f in rows}), (text, []), v["name"])
        self.assertGreater(with_fields, 90)

    def test_add_with_settings_then_change_and_undo(self):
        with tempfile.TemporaryDirectory() as t:
            r = actions.script_settings(t, "faction_revival")
            self.assertIn("shipped", r["from"])
            self.assertIn({"setting": "CFG.price", "value": 8000, "kind": "number", "about": ""}, r["settings"])
            with self.assertRaisesRegex(ValueError, "add the template first"):
                actions.script_settings(t, "faction_revival", {"price": 1})
            r = actions.script_template_add(t, ["faction_revival"], settings={"faction_revival": {"price": "7000"}}, do_save=True)
            self.assertEqual(r["settings"], {"faction_revival": ["CFG.price: 8000 becomes 7000"]})
            f = Path(t) / "script/m2ex/faction_revival.nut"
            was = f.read_bytes()
            self.assertIn(b"price = 7000", was)
            r = actions.script_settings(t, "faction_revival", {"purse": 1})
            self.assertFalse(r["saved"])
            self.assertEqual(f.read_bytes(), was)
            r = actions.script_settings(t, "script/m2ex/faction_revival.nut", {"purse": 1}, do_save=True)
            self.assertEqual(f.read_bytes(), was.replace(b"purse = 5000", b"purse = 1", 1))
            self.assertTrue(actions.script_lint(f)["ok"])
            actions.undo(t, r["history_entry"])
            self.assertEqual(f.read_bytes(), was)
            with self.assertRaisesRegex(ValueError, "isn't among"):
                actions.script_template_add(t, ["faction_revival"], settings={"ai_navy": {"PREFIX": "x"}})


if __name__ == "__main__":
    unittest.main()
