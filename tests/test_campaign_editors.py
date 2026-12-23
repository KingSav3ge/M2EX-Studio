"""The campaign editors: family trees, campaign rules, data forms and settlements in bulk."""
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import tempfile
import unittest

from twex import actions
from twex.campaign import family, rules
from twex.cli import main
from twex.mcp.server import TOOLS

from . import fixtures_full as ff

STRAT = "data/world/maps/campaign/imperial_campaign/descr_strat.txt"
NAMES = ("faction: england\r\n\r\n\tcharacters\r\n\t\tWilliam\r\n\t\tEdward\r\n\t\tHenry\r\n\r\n\tsurnames\r\n\t\tBeauclerc\r\n"
         "\r\n\twomen\r\n\t\tMatilda\r\n\t\tAlys\r\n\r\nfaction: france\r\n\tcharacters\r\n\t\tPhilip\r\n\twomen\r\n\t\tAdela\r\n")


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.m2 = ff.make_m2ex_mod(self.tmp / "m2")
        self.rex = ff.make_rex_mod(self.tmp / "rex")

    def js(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main([str(a) for a in args])
        return code, json.loads(out.getvalue() or err.getvalue())

    def lines(self, root, rel):
        return (root / rel).read_bytes().decode("cp1252").split("\r\n")

    def changed(self, root, rel, before):
        """(lines taken out, lines put in) since before."""
        import difflib
        d = list(difflib.ndiff(before, self.lines(root, rel)))
        return [x[2:] for x in d if x[0] == "-"], [x[2:] for x in d if x[0] == "+"]


class Family(Base):
    def setUp(self):
        super().setUp()
        (self.m2 / "data" / "descr_names.txt").write_bytes(NAMES.encode())

    def edit(self, ops, faction="england", root=None, save=True):
        return actions.family_edit(root or self.m2, faction, ops, do_save=save)

    def test_marries_adds_children_and_touches_only_those_lines(self):
        before = self.lines(self.m2, STRAT)
        rep = self.edit([{"op": "set_age", "person": "Matilda", "age": 28},
                         {"op": "marry", "husband": "William", "wife": "Matilda"},
                         {"op": "add_person", "name": "Alys", "sex": "female", "age": 3, "father": "William"},
                         {"op": "add_person", "name": "Edward", "sex": "male", "age": 9, "father": "William"}])
        self.assertTrue(rep["saved"])
        gone, new = self.changed(self.m2, STRAT, before)
        self.assertEqual(gone, ["character_record\t\tMatilda, \tfemale, age 43, alive, never_a_leader"])
        self.assertIn("character_record\t\tMatilda, \tfemale, age 28, alive, never_a_leader", new)
        self.assertIn("relative \tWilliam, \tMatilda, \tEdward, \tAlys, \tend", new)          # eldest first
        self.assertIn("character_record\t\tEdward, \tmale, age 9, alive, never_a_leader", new)
        self.assertEqual(rep["findings"], [])
        actions.undo(self.m2, rep["history_entry"])
        self.assertEqual(self.lines(self.m2, STRAT), before)

    def test_removals_leave_no_dangling_names(self):
        self.edit([{"op": "marry", "husband": "William", "wife": "Matilda"},
                   {"op": "add_person", "name": "Alys", "sex": "female", "age": 3, "father": "William"}])
        rep = self.edit([{"op": "rename", "person": "Alys", "name": "Adela"}, {"op": "remove_person",
                                                                            "person": "Matilda"}])
        text = "\n".join(self.lines(self.m2, STRAT))
        self.assertNotIn("Alys", text)
        self.assertNotIn("Matilda", text)
        self.assertIn("relative \tWilliam, \tnone, \tAdela, \tend", text)
        self.assertEqual(rep["findings"], [])
        self.edit([{"op": "remove_person", "person": "Adela"}])
        self.assertNotIn("relative", "\n".join(self.lines(self.m2, STRAT)))       # nobody left to relate

    def test_role_and_portrait(self):
        self.edit([{"op": "set_portrait", "person": "William", "portrait": "will"}])
        rep = actions.family_show(self.m2, "england")
        self.assertIn("family.no_portrait", [x["code"] for x in rep["findings"]])
        self.assertIn("y 4, portrait will", "\n".join(self.lines(self.m2, STRAT)))
        self.edit([{"op": "set_portrait", "person": "William", "portrait": None}])
        self.edit([{"op": "set_role", "person": "William", "role": "heir"}])
        self.assertIn("character\tWilliam, named character, male, heir, age 30, x 2, y 4", self.lines(self.m2, STRAT))

    def test_refusals(self):
        kids = [{"op": "add_person", "name": f"Kid{n}", "sex": "female", "age": 9 - n, "father": "William"}
                for n in range(5)]
        for ops, why in (([{"op": "marry", "husband": "Matilda", "wife": "William"}], "is a woman"),
                         ([{"op": "add_child", "father": "William", "child": "Matilda"}], "at least 12 years"),
                         ([{"op": "add_person", "name": "Henry", "sex": "male", "age": 30}], "named character"),
                         ([{"op": "add_child", "father": "William", "child": "Nobody"}], "nobody called"),
                         ([{"op": "set_age", "person": "William", "age": 8}], "new problems"),
                         ([{"op": "set_age", "person": "William", "age": "old"}], "whole number"),
                         ([{"op": "dance"}], "op is one of"), (kids, "the most is 4")):
            with self.assertRaisesRegex(ValueError, why):
                self.edit(ops)

    def test_a_mods_own_limits_count(self):
        (self.m2 / "data" / "descr_campaign_db.xml").write_text(
            '<root><family_tree><max_number_of_children uint="5"/><age_of_manhood uint="14"/></family_tree></root>')
        rep = self.edit([{"op": "add_person", "name": f"Alys Kid{n}", "sex": "female", "age": 9 - n,
                          "father": "William"} for n in range(5)])
        self.assertTrue(rep["saved"])
        self.assertEqual(actions.family_show(self.m2)["limits"]["manhood"], 14)

    def test_finds_what_the_game_drops(self):
        ff.edit(self.m2 / STRAT, "character_record\t\tMatilda, \tfemale, age 43, alive, never_a_leader\r\n",
                "character_record\t\tMatilda, \tfemale, age 43, alive, never_a_leader\r\n"
                "character_record\t\tAlys, \tfemale, age 2, alive, never_a_leader\r\n"
                "character_record\t\tEdward, \tmale, age 5, alive, never_a_leader\r\n"
                "character_record\t\tHenry, \tmale, age 25, alive, never_a_leader\r\n"
                "relative\tWilliam, none, Alys, Edward, Ghost, end\r\n")
        codes = {x["code"] for x in actions.family_show(self.m2, "england")["findings"]}
        self.assertEqual(codes, {"family.unattached", "family.child_order", "family.unknown_name",
                                 "family.man_off_map"})
        self.edit([{"op": "sort_children", "father": "William"}])
        self.assertIn("relative\tWilliam, none, Edward, Alys, Ghost, end", self.lines(self.m2, STRAT))

    def test_rex(self):
        rep = self.edit([{"op": "add_child", "father": "Flavius Julius", "child": "Amulius Julius"},
                         {"op": "add_person", "name": "Julia", "sex": "female", "age": 30, "husband": "Flavius Julius"},
                         {"op": "set_role", "person": "Flavius Julius", "role": "leader"},
                         {"op": "set_age", "person": "Flavius Julius", "age": 50}], "romans_julii", self.rex)
        ls = self.lines(self.rex, STRAT)
        self.assertIn("character\tFlavius Julius, named character, leader, age 50, , x 2, y 4", ls)
        self.assertIn("relative \tFlavius Julius, \tJulia, \tAmulius Julius, \tend", ls)
        self.assertIn("character_record\t\tJulia, \tfemale, command 0, influence 0, management 0, subterfuge 0, "
                      "age 30, alive, never_a_leader", ls)
        self.assertEqual(rep["findings"], [])

    def test_command_and_tool(self):
        ops = [{"op": "set_age", "person": "Matilda", "age": 29}]
        code, rep = self.js("family", "edit", self.m2, "england", json.dumps(ops))
        self.assertEqual((code, rep["saved"]), (0, False))
        self.assertEqual(self.js("family", "show", self.m2)[1]["factions"][0]["leader"], "William")
        rep = TOOLS["twex_family_edit"][2]({"mod": str(self.m2), "faction": "england", "ops": ops, "save": True})
        self.assertTrue(rep["saved"])

    def test_a_table_turns_into_operations(self):
        self.edit([{"op": "set_age", "person": "Matilda", "age": 29},
                   {"op": "marry", "husband": "William", "wife": "Matilda"},
                   {"op": "add_person", "name": "Alys", "sex": "female", "age": 3, "father": "William"}])
        people = actions.family_show(self.m2, "england")["people"]
        rows = [{"was": p["name"], "name": p["name"], "sex": p["sex"], "age": str(p["age"]), "life": "alive",
                 "role": p["role"], "father": p["father"], "spouse": p["spouse"], "portrait": "",
                 "remove": False} for p in people]
        self.assertEqual(family.ops_for(people, rows), [])
        by = {r["name"]: r for r in rows}
        by["Matilda"].update(remove=True)
        by["William"].update(name="Henry", spouse="Adela", age="35")
        by["Alys"].update(age="4")
        rows.append({"was": "", "name": "Adela", "sex": "female", "age": "30", "life": "alive", "role": "",
                     "father": "", "spouse": "", "portrait": "", "remove": False})
        self.edit(family.ops_for(people, rows))
        self.assertEqual([(p["name"], p["age"], p["father"], p["spouse"]) for p in
                          actions.family_show(self.m2, "england")["people"]],
                         [("Henry", 35, None, "Adela"), ("Alys", 4, "Henry", None), ("Adela", 30, None, "Henry")])


RULES = ('<?xml version="1.0"?>\r\n<root>\r\n\t<family_tree>\r\n\t\t<max_age uint="100"/>  <!-- CA\'s note \xe9 -->\r\n'
         '\t\t<old_age float="55"/>\r\n\t\t<speed uint="1"/>\r\n\t</family_tree>\r\n\t<ai>\r\n'
         '\t\t<merchant_min_survival_acquire int="50"/>\r\n\t\t<str_limit_weak float="3"/>\r\n\t</ai>\r\n</root>\r\n')


class Rules(Base):
    def setUp(self):
        super().setUp()
        self.db = self.m2 / "data" / "descr_campaign_db.xml"
        self.db.write_bytes(RULES.encode("latin-1"))

    def test_every_setting_is_described(self):
        for s in rules.catalogue():
            self.assertTrue(s["help"], s["name"])
            if s["name"] != "standard_soldier_limit":                 # its default can't be written: left out only
                self.assertEqual(rules.parse(s, rules._show(s, s["default"])), s["default"])

    def test_values_defaults_and_what_does_nothing(self):
        rep = actions.rules_show(self.m2)
        got = {s["name"]: (s["value"], s["from"]) for s in rep["settings"]}
        self.assertEqual(got["max_age"], (100, "file"))
        self.assertEqual(got["old_age"], (60, "no uint= on the line"))
        self.assertEqual(got["merchant_min_survival_acquire"], (75, "not in the file"))
        self.assertEqual([(x["code"], x["line"]) for x in rep["findings"]],
                         [("rules.wrong_type", 5), ("rules.not_read", 6), ("rules.wrong_section", 9),
                          ("rules.out_of_range", 10)])
        only = actions.rules_show(self.m2, "crusades", "jihad")["settings"]
        self.assertEqual({s["section"] for s in only}, {"crusades"})

    def test_sets_only_the_value(self):
        rep = actions.rules_set(self.m2, [{"section": "family_tree", "name": "max_age", "value": 90},
                                          {"section": "family_tree", "name": "old_age", "value": "50"},
                                          {"section": "family_tree", "name": "age_of_manhood", "value": None},
                                          {"section": "misc", "name": "allow_enemy_forts", "value": False}],
                                do_save=True)
        self.assertTrue(rep["saved"])
        want = (RULES.replace('max_age uint="100"', 'max_age uint="90"').replace('old_age float="55"', 'old_age uint="50"')
                .replace('<speed uint="1"/>\r\n', '<speed uint="1"/>\r\n\t\t<age_of_manhood uint="16"/>\r\n')
                .replace("</root>", '\t<misc>\r\n\t\t<allow_enemy_forts bool="false"/>\r\n\t</misc>\r\n</root>'))
        self.assertEqual(self.db.read_bytes().decode("latin-1"), want)
        actions.undo(self.m2, rep["history_entry"])
        self.assertEqual(self.db.read_bytes(), RULES.encode("latin-1"))

    def test_refusals(self):
        for sec, name, v, why in (("family_tree", "max_age", "old", "whole number"), ("ai", "str_limit_weak", 2, "0.99"),
                                  ("ai", "merchant_min_survival_acquire", 5, "belongs in crusades"),
                                  ("family_tree", "max_age_before_death", 60, "max_age or more"),
                                  ("settlement", "can_build_forts", "yes", "true or false"),
                                  ("settlement", "fort_fortification_level", "9", "one of")):
            with self.assertRaisesRegex(ValueError, why):
                actions.rules_set(self.m2, [{"section": sec, "name": name, "value": v}])
        with self.assertRaisesRegex(ValueError, "descr_ex.txt"):
            actions.rules_show(self.rex)

    def test_command_and_tool(self):
        code, rep = self.js("rules", "set", self.m2, "family_tree.max_age=95")
        self.assertEqual((code, rep["changes"]), (0, ["family_tree/max_age: 100 -> 95"]))
        self.assertEqual(self.js("rules", "show", self.m2, "--section", "hordes")[0], 0)
        self.assertEqual(self.js("rules", "set", self.m2, "max_age")[0], 2)
        TOOLS["twex_rules_set"][2]({"mod": str(self.m2), "save": True, "values": [
            {"section": "family_tree", "name": "max_age", "value": 80}]})
        self.assertIn(b'max_age uint="80"', self.db.read_bytes())


if __name__ == "__main__":
    unittest.main()
