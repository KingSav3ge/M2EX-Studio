"""The campaign editors: family trees, campaign rules, data forms and settlements in bulk."""
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import tempfile
import unittest

from twex import actions
from twex.campaign import family, formschema, rules
from twex.cli import main
from twex.mcp.server import TOOLS

from . import fixtures, fixtures_full as ff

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

MOUNT = ("; mounts \xe9\r\n\r\ntype\t\t\t\tgrey horse\r\nclass\t\t\t\thorse\r\nmodel\t\t\t\tMount_Grey\r\nradius\t\t\t\t1.4\t\t; long\r\n"
         "x_radius\t\t\t0.5\r\ny_offset\t\t\t0\r\nheight\t\t\t\t2.7\r\nmass\t\t\t\t4.5\r\nbanner_height\t\t0\r\nbouyancy_offset\t\t1.8\r\n"
         "root_node_height\t1.34\r\nrider_offset\t\t0.0, 0.32, 0.55\r\nshiny_coat\t\t\tyes\t; from another tool\r\n\r\n"
         "type\t\t\t\telephant\r\nclass\t\t\t\telephant\r\nmodel\t\t\t\tMount_Elephant\r\nradius\t\t\t\t3\r\nheight\t\t\t\t3\r\n"
         "mass\t\t\t\t40\r\nbanner_height\t\t1\r\nbouyancy_offset\t\t3\r\nroot_node_height\t2.8\r\nattack_delay\t\t1\r\n"
         "dead_radius\t\t\t2.5\r\ntusk_z\t\t\t\t3.0\r\ntusk_radius\t\t\t2.0\r\nriders\t\t\t\t2\r\nrider_offset\t\t0.05, 1.35, 1.37\r\n"
         "rider_offset\t\t0.0, 1.22, 0.4\r\n")
CAMPAIGN = "data/world/maps/campaign/imperial_campaign/"
# form -> (file, text, an entry, one change, the line it makes)
FORMS = {
    "mercenaries": (CAMPAIGN + "descr_mercenaries.txt",
                    "pool North\r\n\tregions London_Province\r\n\tunit Peasants,\t\texp 0 cost 200 replenish 0.36 - 1.0 max 1 "
                    "initial 1 events { new_era }\t; cheap\r\n", "North",
                    {"op": "set", "key": "unit", "part": "cost", "value": 250},
                    "\tunit Peasants,\t\texp 0 cost 250 replenish 0.36 - 1.0 max 1 initial 1 events { new_era }\t; cheap"),
    "rebels": ("data/descr_rebel_factions.txt",
               "rebel_type\t\tBrigands\r\ncategory\t\tbrigands\r\nchance\t\t\t1\r\ndescription\t\tBrigands\r\nunit\t\t\tPeasants\r\n",
               "Brigands", {"op": "set", "key": "unit", "part": "exp", "value": 2}, "unit\t\t\tPeasants, exp 2"),
    "events": (CAMPAIGN + "descr_events.txt", "event\thistoric\tnew_era\r\ndate\t20 24\r\n", "new_era",
               {"op": "set", "key": "date", "part": "until", "value": 30}, "date\t20 30"),
    "religions": ("data/descr_religions.txt",
                  "religions\r\n{\r\n\tcatholic\r\n}\r\n\r\nreligion catholic\r\n{\r\n\tpip_path ui/pip_catholic.tga\r\n}\r\n",
                  "religion catholic", {"op": "set", "key": "pip_path", "value": "ui/new.tga"}, "\tpip_path ui/new.tga"),
    "cultures": ("data/descr_cultures.txt",
                 "symbol\ta.CAS\r\n\r\nculture\t\tnorthern\r\nrebel_standard_index\t0\r\n{\r\ntown\r\n{\r\n\tnormal\t\ta.CAS,\t\tlevel_1\r\n"
                 "}\r\n}\r\nfort_cost\t\t500\r\nspy\tspy.tga spy_info.tga spy.tga 200 1 0\r\n"
                 "assassin\ta.tga b.tga a.tga 200 1 0\r\ndiplomat\ta.tga b.tga a.tga 200 1 0\r\nadmiral\ta.tga b.tga a.tga 200 1 0\r\n",
                 "northern", {"op": "set", "key": "town/normal", "part": "ground", "value": "level_2"},
                 "\tnormal\t\ta.CAS,\t\tlevel_2"),
    "mounts": ("data/descr_mount.txt", MOUNT, "elephant",
               {"op": "set", "key": "rider_offset", "index": 2, "part": "y (up)", "value": "1.30"},
               "rider_offset\t\t0.0, 1.30, 0.4"),
    "resources": ("data/descr_sm_resources.txt",
                  "mine\tmine.CAS\r\n\r\ntype\t\t\tgold\r\ntrade_value\t\t10\r\nitem\t\t\tgold.CAS\r\nicon\t\t\tgold.tga\r\nhas_mine\r\n", "gold",
                  {"op": "set", "key": "trade_value", "value": 12}, "trade_value\t\t12"),
    "names": ("data/descr_names.txt", NAMES, "france", {"op": "add_line", "key": "characters", "value": "Louis"},
              "\t\tLouis"),
    "guilds": ("data/export_descr_guilds.txt",
               "Guild masons\r\n    building guild_masons\r\n    levels  100 250 500\r\n\r\nTrigger 0010_x\r\n    WhenToTest CharacterTurnEnd\r\n",
               "masons", {"op": "set", "key": "levels", "part": "master", "value": 300}, "    levels  100 300 500"),
    "disasters": (CAMPAIGN + "descr_disasters.txt",
                  "event\t\tflood\r\nfrequency\t10\r\nwinter\t\tfalse\r\nsummer\t\ttrue\r\nmin_scale\t2\r\nmax_scale\t5\r\n", "flood",
                  {"op": "add_line", "key": "climate", "value": "swamp"}, "climate\t\tswamp"),
}


class Forms(Base):
    def setUp(self):
        super().setUp()
        for rel, text, *_ in FORMS.values():
            for root in (self.m2, self.rex):
                (root / rel).write_bytes(text.encode("latin-1"))

    def edit(self, form, *ops, root=None, save=True):
        return actions.forms_edit(root or self.m2, form, list(ops), do_save=save)

    def codes(self, form, root=None):
        return [(x["code"].split(".")[1], x["line"]) for x in actions.forms_show(root or self.m2, form)["findings"]]

    def test_every_form_changes_one_line_and_undoes(self):
        self.assertEqual(set(FORMS), set(formschema.FORMS))
        for form, (rel, text, entry, op, want) in FORMS.items():
            for root in (self.m2, self.rex):
                if root is self.rex and formschema.FORMS[form].games == ("m2ex",):
                    with self.assertRaisesRegex(ValueError, "Rome"):
                        self.edit(form, {**op, "entry": entry}, root=root)
                    continue
                with self.subTest(form=form, root=root.name):
                    before = (root / rel).read_bytes().decode("latin-1").split("\r\n")
                    rep = self.edit(form, {**op, "entry": entry}, root=root)
                    now = (root / rel).read_bytes().decode("latin-1").split("\r\n")
                    self.assertIn(want, now)
                    self.assertEqual(len([x for x in now if x not in before]), 1)
                    self.assertLessEqual(len(now) - len(before), 1)
                    actions.undo(root, rep["history_entry"])
                    self.assertEqual((root / rel).read_bytes(), text.encode("latin-1"))

    def test_unknown_lines_are_kept_and_shown(self):
        rep = actions.forms_show(self.m2, "mounts", "grey horse")
        ln = next(x for x in rep["lines"] if x["key"] == "shiny_coat")
        self.assertFalse(ln["known"])
        self.assertIn("kept as it is", ln["help"])
        self.assertEqual(rep["kept"], [ln["line"]])
        self.edit("mounts", {"op": "set", "entry": "grey horse", "key": "mass", "value": 5},
                  {"op": "add_line", "entry": "grey horse", "key": "water_trail_effect", "value": "trail"},
                  {"op": "add_line", "entry": "grey horse", "key": "clamp_riders"})
        got = (self.m2 / "data/descr_mount.txt").read_bytes().decode("latin-1")
        self.assertIn("shiny_coat\t\t\tyes\t; from another tool\r\n", got)
        self.assertRegex(got, "bouyancy_offset\t\t1.8\r\nwater_trail_effect\t+trail\r\nclamp_riders\r\nroot_node_height")

    def test_values_outside_the_lists_stay(self):
        odd = {"mounts": ("class\t\t\t\thorse", "class\t\t\t\tZH_Naval", "grey horse", "class", ("mass", 5)),
               "rebels": ("category\t\tbrigands", "category\t\tZH_Naval", "Brigands", "category", ("chance", 5)),
               "guilds": ("building guild_masons", "building ZH_Naval", "masons", "building", ("levels", "1 2 3"))}
        for form, (old, new, entry, key, (other, v)) in odd.items():
            path = self.m2 / FORMS[form][0]
            ff.edit(path, old, new) if form != "mounts" else path.write_bytes(
                path.read_bytes().replace(old.encode(), new.encode()))
            shown = {x["key"]: x["value"] for x in actions.forms_show(self.m2, form, entry)["lines"]}
            self.assertEqual(shown[key], "ZH_Naval")
            self.edit(form, {"op": "set", "entry": entry, "key": other, "value": v})
            self.assertIn(new.encode(), path.read_bytes())

    def test_lists_come_from_the_mod(self):
        with open(self.m2 / "data/export_descr_unit.txt", "ab") as f:
            f.write(b"\r\ntype ZH Marines\r\nownership slave\r\n")
        got = actions.forms_show(self.m2, "mercenaries", "North", lists=True)["lists"]
        self.assertIn("ZH Marines", got["units"])
        self.assertEqual(set(got["regions"]), {f"{n}_Province" for n in fixtures.COLOURS})
        self.assertEqual(actions.forms_show(self.m2, "cultures", "northern", lists=True)["lists"]["cultures"],
                         ["northern"])

    def test_a_missing_text_file_is_said_once(self):
        path = self.m2 / FORMS["rebels"][0]
        path.write_bytes(b"".join(FORMS["rebels"][1].replace("Brigands", f"Band{n}").encode() + b"\r\n"
                                  for n in range(5)))
        got = [x["code"] for x in actions.forms_show(self.m2, "rebels")["findings"]]
        self.assertEqual(got.count("rebels.not_checked"), 1)
        self.assertNotIn("rebels.no_rebel_text", got)
        self.assertEqual([c for c, _n in self.codes("names")], ["not_checked"])

    def test_riders_must_match_their_seats(self):
        seat = {"op": "add_line", "entry": "elephant", "key": "rider_offset", "value": "0.0, 1.2, 0.1"}
        with self.assertRaisesRegex(ValueError, "2 riders but 3"):
            self.edit("mounts", seat)
        self.edit("mounts", seat, {"op": "set", "entry": "elephant", "key": "riders", "value": 3})
        self.assertEqual(self.codes("mounts"), [("unknown_line", 15)])

    def test_mercenary_parts_come_and_go(self):
        at = {"op": "set", "entry": "North", "key": "unit", "part": "armour"}
        self.edit("mercenaries", {**at, "value": 1}, {**at, "part": "events", "value": None})
        want = "\tunit Peasants,\t\texp 0 armour 1 cost 200 replenish 0.36 - 1.0 max 1 initial 1\t; cheap"
        self.assertIn(want, self.lines(self.m2, FORMS["mercenaries"][0]))
        with self.assertRaisesRegex(ValueError, "exactly one religion"):
            self.edit("mercenaries", {**at, "part": "crusading", "value": True})
        with self.assertRaisesRegex(ValueError, "not a unit"):
            self.edit("mercenaries", {**at, "part": "name", "value": "Elves"})
        with self.assertRaisesRegex(ValueError, "not read by this game"):
            self.edit("mercenaries", {**at, "part": "start_year", "value": 3}, root=self.rex)

    def test_new_copy_rename_delete(self):
        self.edit("mounts", {"op": "new", "name": "white horse", "copy_of": "grey horse"},
                  {"op": "set", "entry": "white horse", "key": "model", "value": "Mount_White"})
        self.assertEqual(actions.forms_show(self.m2, "mounts")["entries"], ["grey horse", "elephant", "white horse"])
        self.edit("mounts", {"op": "rename", "entry": "white horse", "name": "pale horse"})
        self.edit("mounts", {"op": "delete", "entry": "pale horse"})
        self.assertEqual((self.m2 / "data/descr_mount.txt").read_bytes().rstrip(), MOUNT.encode("latin-1").rstrip())
        self.edit("religions", {"op": "new", "name": "norse", "values": {"pip_path": "ui/n.tga"}})
        self.assertEqual(self.codes("religions"), [])
        self.edit("religions", {"op": "delete", "entry": "norse"})
        self.assertNotIn("norse", "\n".join(self.lines(self.m2, "data/descr_religions.txt")))

    def test_an_entry_in_use_stays(self):
        with open(self.m2 / "data/export_descr_unit.txt", "ab") as f:
            f.write(b"\r\ntype Knights\r\nmount grey horse\r\n")
        self.assertEqual(len(actions.forms_show(self.m2, "mounts", "grey horse")["used_by"]), 1)
        for op in ({"op": "delete"}, {"op": "rename", "name": "x"}):
            with self.assertRaisesRegex(ValueError, "still used in .*export_descr_unit.txt"):
                self.edit("mounts", {**op, "entry": "grey horse"})

    def test_refusals(self):
        for form, op, why in (
                ("mounts", {"op": "set", "entry": "elephant", "key": "mass", "value": "big"}, "not a number"),
                ("mounts", {"op": "add_line", "entry": "elephant", "key": "wings", "value": 2}, "not a line of"),
                ("mounts", {"op": "remove_line", "entry": "elephant", "key": "height"}, "no height line"),
                ("mounts", {"op": "set", "entry": "elephant", "key": "mass", "value": "3 ; x"}, "can't have a ;"),
                ("rebels", {"op": "set", "entry": "Brigands", "key": "category", "value": "elves"}, "is one of"),
                ("events", {"op": "new", "name": "party big"}, "no kind of event"),
                ("guilds", {"op": "delete", "entry": "bakers"}, "no 'bakers'"),
                ("mounts", {"op": "text", "entry": "elephant", "text": "type\tbear"}, "keep the entry's name")):
            with self.assertRaisesRegex(ValueError, why):
                self.edit(form, op)

    def test_command_and_tool(self):
        self.assertEqual(len(self.js("forms", "show", self.m2)[1]["forms"]), 10)
        self.assertEqual(len(self.js("forms", "show", self.rex)[1]["forms"]), 8)
        self.assertEqual(self.js("forms", "show", self.m2, "guilds", "masons")[1]["lines"][1]["parts"]["master"], "250")
        op = {"op": "set", "entry": "masons", "key": "levels", "value": "1 2 3"}
        self.assertFalse(self.js("forms", "edit", self.m2, "guilds", json.dumps(op))[1]["saved"])
        self.assertTrue(TOOLS["twex_forms_edit"][2]({"mod": str(self.m2), "form": "guilds", "ops": [op],
                                                     "save": True})["saved"])

EDB = b"""
building barracks
{
    levels town_watch town_guard
    {
        town_watch city requires factions { northern, }
        {
            capability
            {
            }
            settlement_min town
        }
        town_guard city requires factions { northern, }
        {
            capability
            {
            }
            settlement_min large_town
        }
    }
}
""".replace(b"\n", b"\r\n")


class Settlements(Base):
    def setUp(self):
        super().setUp()
        for root in (self.m2, self.rex):
            with open(root / "data/export_descr_buildings.txt", "ab") as f:
                f.write(EDB)
            ff.edit(root / STRAT, "x 2, y 4", "x 1, y %d" % (fixtures.H - 3))          # onto the settlement's tile

    def edit(self, where, *ops, root=None, **kw):
        return actions.settlements_edit(root or self.m2, where, list(ops), do_save=True, **kw)

    def show(self, root=None, **where):
        return {s["region"]: s for s in actions.settlements_show(root or self.m2, where)["settlements"]}

    def test_filters(self):
        r = {s["faction"]: k for k, s in self.show().items()}
        self.assertEqual(len(self.show()), 4)
        self.assertEqual(list(self.show(faction="england")), [r["england"]])
        self.assertEqual(list(self.show(kind="castle")), [r["france"]])
        self.assertEqual(len(self.show(level=["village", "town"])), 3)
        self.assertEqual(self.show(faction="england")[r["england"]]["garrison"], ["Feudal Knights", "Peasants", "Peasants"])
        for bad in ({"level": "hamlet"}, {"faction": "elves"}, {"colour": "red"}):
            with self.assertRaises(ValueError):
                self.show(**bad)

    def test_buildings_go_where_they_fit(self):
        before = self.lines(self.m2, STRAT)
        rep = self.edit({"all": True}, {"op": "building", "building": "barracks", "level": "town_watch"})
        self.assertEqual((len(rep["changes"]), len(rep["skipped"])), (1, 3))       # a castle and two villages
        gone, new = self.changed(self.m2, STRAT, before)
        self.assertEqual((gone, sorted(x.strip() for x in new)), ([], ["building", "type barracks town_watch", "{", "}"]))
        self.assertEqual(self.edit({"has": "barracks"}, {"op": "building", "building": "barracks",
                                                         "level": "town_guard"})["skipped"], [])
        with self.assertRaisesRegex(ValueError, "pass lower"):
            self.edit({"has": "barracks"}, {"op": "building", "building": "barracks", "level": "town_watch"})
        self.edit({"has": "barracks"}, {"op": "remove_building", "building": "barracks"})
        self.assertEqual(self.lines(self.m2, STRAT), before)

    def test_requires_line(self):
        from twex.campaign.requires import Facts, meets
        f = Facts("England", "northern", {"timber", "holy"}, {"gold"}, {"catholic": 0.8}, {"market": "fair"},
                  {"market": ["corn_exchange", "market", "fair"]})
        for text, want in (("", True), ("factions { northern, }", True), ("factions { france, eastern, }", False),
                           ("factions { all, } and not hidden_resource holy", False), ("resource gold", True),
                           ("resource wine", False), ("region_religion catholic 80", True),
                           ("region_religion islam 5", False), ("building_present market", True),
                           ("building_present_min_level market market", True),
                           ("building_present_specific_level market market", False),
                           ("building_present port factionwide", None), ("event_counter gunpowder 1", None),
                           ("factions { france, } and event_counter gunpowder 1", False),
                           ("factions { england, } or event_counter gunpowder 1", True),
                           ("event_counter gunpowder 1 or resource wine", None),
                           ("factions { france, } and resource gold or resource gold", False),     # a and (b or c)
                           ("(factions { france, } and resource gold) or resource gold", True),
                           ("not is_player", None), ("rich", True), ("not rich", False), ("resource gold resource", True),
                           ("resource gold and", None)):
            self.assertIs(meets(text, f, {"rich": "resource gold and factions { all, }"})[0], want, text)
        self.assertEqual(meets("factions { all, } and event_counter gunpowder 1", f)[1], "event_counter gunpowder 1")

    def test_buildings_check_their_requires_line(self):
        edb = "data/export_descr_buildings.txt"
        guard = b"town_watch city requires factions { northern, }"
        op = {"op": "building", "building": "barracks", "level": "town_watch"}
        where, old = {"faction": "england"}, (self.m2 / edb).read_bytes()
        self.assertEqual(old.count(guard), 1)
        (self.m2 / edb).write_bytes(old.replace(guard, guard + b" and hidden_resource nowhere"))
        with self.assertRaisesRegex(ValueError, "requires hidden_resource nowhere"):
            self.edit(where, op)
        rep = self.edit(where, {**op, "ignore_requires": True})
        self.assertEqual((len(rep["changes"]), rep["undecided"]), (1, []))
        actions.undo(self.m2, rep["history_entry"])
        (self.m2 / edb).write_bytes(old.replace(guard, guard + b" and event_counter printing 1"))
        rep = self.edit(where, op)
        self.assertEqual([(x["building"], x["depends_on"]) for x in rep["undecided"]],
                         [("barracks town_watch", "event_counter printing 1")])

    def test_garrison_lines_count_everywhere(self):
        from twex.inspect import campaign_summary
        from twex.mod import Mod
        from twex.sim.world import build_world
        before = campaign_summary(Mod(self.m2))
        ff.edit(self.m2 / STRAT, "x 1, y %d" % (fixtures.H - 3), "x 3, y 4")
        self.edit({"faction": "england"}, {"op": "add_units", "unit": "Peasants", "count": 3})
        units = {f["faction"]: f["units"] for f in campaign_summary(Mod(self.m2))["factions"]}
        self.assertEqual(units["england"], {f["faction"]: f["units"] for f in before["factions"]}["england"] + 3)
        w = build_world(Mod(self.m2))
        w = w[0] if isinstance(w, tuple) else w
        mine = next(r for r in w.regions.values() if r.owner == "england")
        self.assertGreaterEqual(sum(u.type == "Peasants" for u in mine.forces["england"]), 3)
        path = self.m2 / STRAT
        path.write_bytes(path.read_bytes().replace(b"garrisoned_army\r\n\tunit\t\tPeasants", b"garrisoned_army\r\n\tunit\t\tElves"))
        said = [x for x in actions.check(self.m2)["findings"] if x["code"] == "strat.unit_unknown"]
        self.assertEqual(len(said), 1)
        self.assertIn("garrison has 'Elves'", said[0]["message"])

    def test_units_join_the_army_there_or_the_garrison(self):
        for root, unit in ((self.m2, "Peasants"), (self.rex, "peasant")):
            before = self.lines(root, STRAT)
            strat = (root / STRAT).read_bytes()
            sizes = {k: len(s["garrison"]) for k, s in self.show(root).items()}
            rep = self.edit({"all": True}, {"op": "add_units", "unit": unit, "count": 2, "exp": 1}, root=root)
            hit = {c.split(":")[0] for c in rep["changes"]}
            self.assertTrue(hit)
            for k, s in self.show(root).items():
                self.assertEqual(len(s["garrison"]), sizes[k] + 2 * (k in hit), k)
            gone, new = self.changed(root, STRAT, before)
            self.assertEqual(gone, [])
            self.assertEqual({x.strip() for x in new}, {f"unit\t\t{unit}\t\texp 1 armour 0 weapon_lvl 0"}
                             | ({"garrisoned_army"} if any("garrison" in c for c in rep["changes"]) else set()))
            actions.undo(root, rep["history_entry"])
            self.assertEqual((root / STRAT).read_bytes(), strat)

    def test_an_empty_settlement_gets_a_garrison_and_loses_it(self):
        ff.edit(self.m2 / STRAT, "x 1, y %d" % (fixtures.H - 3), "x 3, y 4")
        before = self.lines(self.m2, STRAT)
        self.edit({"faction": "england"}, {"op": "add_units", "unit": "Peasants", "count": 3})
        self.assertIn("garrisoned_army", [x.strip() for x in self.lines(self.m2, STRAT)])
        self.assertEqual(len(next(iter(self.show(faction="england").values()))["garrison"]), 3)
        self.edit({"faction": "england"}, {"op": "building", "building": "barracks", "level": "town_watch"},
                  {"op": "remove_building", "building": "barracks"}, {"op": "remove_units"})
        self.assertEqual(self.lines(self.m2, STRAT), before)

    def test_limits_and_refusals(self):
        with self.assertRaisesRegex(ValueError, "would pass 20"):
            self.edit({"faction": "england"}, {"op": "add_units", "unit": "Peasants", "count": 18})
        self.edit({"faction": "england"}, {"op": "add_units", "unit": "Peasants", "count": 18}, army_size=40)
        with self.assertRaisesRegex(ValueError, "can't have"):
            self.edit({"faction": "france"}, {"op": "add_units", "unit": "Feudal Knights"})
        for where, op, why in (({}, {"op": "remove_units"}, "which settlements"),
                               ({"all": True}, {"op": "add_units", "unit": "Elves"}, "no unit"),
                               ({"all": True}, {"op": "add_units", "unit": "Cog"}, "a ship"),
                               ({"all": True}, {"op": "building", "building": "barracks", "level": "x"}, "is one of"),
                               ({"all": True}, {"op": "building", "building": "pub", "level": "x"}, "no building"),
                               ({"all": True}, {"op": "burn"}, "op is one of")):
            with self.assertRaisesRegex(ValueError, why):
                self.edit(where, op)

    def test_command_and_tool(self):
        self.assertEqual(self.js("settlements", "show", self.m2, "--faction", "england")[1]["count"], 1)
        op = {"op": "remove_units", "unit": "Peasants", "count": 1}
        rep = self.js("settlements", "edit", self.m2, "--faction", "england", json.dumps(op))[1]
        self.assertFalse(rep["saved"])
        rep = TOOLS["twex_settlements_edit"][2]({"mod": str(self.m2), "where": {"faction": "england"}, "ops": [op],
                                                 "save": True})
        self.assertEqual(len(rep["changes"]), 1)
        self.assertEqual(next(iter(self.show(faction="england").values()))["garrison"], ["Feudal Knights", "Peasants"])


if __name__ == "__main__":
    unittest.main()
