import os
from pathlib import Path
import tempfile
import unittest

from twex.edit import strat as es
from twex.edit.strat import CampaignSettings, CharacterSpec, StratFile
from twex.formats.strat import parse_strat
from twex.formats.text import TextDoc

from . import fixtures

CAMP = "data/world/maps/campaign/imperial_campaign/descr_strat.txt"


def changed(before: bytes, sf: StratFile):
    """(lines removed, lines added) between the file as it was and as it is now."""
    old, new = before.decode("latin-1").split("\r\n"), sf.doc.encode().decode("latin-1").split("\r\n")
    gone = [l for l in old if l not in new]
    came = [l for l in new if l not in old]
    return gone, came


class EditStrat(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.m2_path = fixtures.make_m2ex_mod(Path(self.tmp.name) / "m2") / CAMP
        self.rex_path = fixtures.make_rex_mod(Path(self.tmp.name) / "rex") / CAMP
        self.m2_raw, self.rex_raw = self.m2_path.read_bytes(), self.rex_path.read_bytes()
        self.m2, self.rex = StratFile.read(self.m2_path), StratFile.read(self.rex_path)

    def tearDown(self):
        self.tmp.cleanup()

    def still_reads(self, sf):
        self.assertEqual(parse_strat(sf.doc.text).problems, [])
        self.assertEqual(es.lint(sf.doc, sf.game), [])

    def test_reading_changes_nothing_and_knows_the_game(self):
        self.assertEqual((self.m2.game, self.rex.game), ("m2ex", "rex"))
        self.assertEqual(self.m2.doc.encode(), self.m2_raw)
        self.assertEqual(self.rex.doc.encode(), self.rex_raw)
        self.assertEqual(self.m2.faction_names(), ["england", "france", "slave"])
        self.assertEqual(self.rex.owner("Beta_Province"), "gauls")
        self.assertEqual([c.name for c in self.rex.characters()], ["Flavius Julius", "Brennus", "Rebel One"])
        self.assertEqual((self.m2.problems, self.rex.problems), ([], []))
        self.assertEqual(StratFile(TextDoc.decode(b"campaign x\r\n"), "rex").game, "rex")
        with self.assertRaises(ValueError):
            StratFile(TextDoc.decode(b""), "shogun")

    def test_rex_diplomacy_ends_the_last_faction(self):
        last = self.rex.factions[-1]
        self.assertFalse(any("core_attitudes" in l for l in self.rex.doc.lines[last.start:last.stop]))
        self.assertTrue(self.rex.doc.lines[self.rex.diplomacy_line].startswith("core_attitudes"))

    def test_one_value_changes_one_line(self):
        for sf, raw, region in ((self.m2, self.m2_raw, "Alpha_Province"), (self.rex, self.rex_raw, "Beta_Province")):
            sf.set_settlement_field(region, "population", "9999")
            gone, came = changed(raw, sf)
            self.assertEqual((len(gone), came), (1, ["\tpopulation 9999"]))
            self.still_reads(sf)
        CampaignSettings(self.m2).set_faction_field("france", "denari", "12345")
        self.assertEqual(parse_strat(self.m2.doc.text).faction("france").denari, 12345)
        CampaignSettings(self.rex).set_value("start_date", "-280 winter")
        self.assertEqual(parse_strat(self.rex.doc.text).start_year, -280)

    def test_settlements_move_come_and_go(self):
        for sf, new_owner in ((self.m2, "england"), (self.rex, "romans_julii")):
            sf.set_owner("Gamma_Province", new_owner)
            self.assertEqual(sf.owner("Gamma_Province"), new_owner)
            sf.remove_settlement("Delta_Province")
            self.assertIsNone(sf.settlement("Delta_Province"))
            sf.add_settlement(new_owner, "Delta_Province", level="town", population=800)
            self.assertEqual((sf.owner("Delta_Province"), sf.settlement("Delta_Province").level), (new_owner, "town"))
            with self.assertRaises(ValueError):
                sf.add_settlement(new_owner, "Delta_Province")
            self.still_reads(sf)
            self.assertEqual(sum(len(f.settlements) for f in parse_strat(sf.doc.text).factions), 4)

    def test_m2ex_diplomacy(self):
        cs = CampaignSettings(self.m2)
        cs.set_relation("england", "france", "at_war_with")
        cs.set_standing("france", "england", -0.5)
        self.assertEqual(cs.relations()[("england", "france")], "at_war_with")
        self.assertEqual(cs.standings()[("france", "england")], -0.5)
        self.assertIn("faction_relationships\tengland,\tat_war_with\tslave, france", self.m2.doc.lines)
        self.assertEqual(parse_strat(self.m2.doc.text).relations[("england", "france")], "war")
        cs.set_relation("england", "france", None)
        self.assertNotIn(("england", "france"), cs.relations())
        self.still_reads(self.m2)
        with self.assertRaises(ValueError):
            cs.set_number("relationship", "england", "france", 600)
        self.assertEqual(cs.numbers(), {})

    def test_rex_diplomacy_is_numbers(self):
        cs = CampaignSettings(self.rex)
        self.assertEqual(cs.numbers(), {("romans_julii", "slave"): 600.0, ("romans_julii", "gauls"): 600.0,
                                        ("gauls", "slave"): 600.0})
        self.assertEqual(cs.numbers("core_attitude")[("romans_julii", "gauls")], 400.0)
        self.assertEqual(cs.relations(), {})
        for call in (lambda: cs.set_relation("romans_julii", "gauls", "allied_to"),
                     lambda: cs.set_standing("romans_julii", "gauls", 0.5)):
            with self.assertRaises(ValueError):
                call()
        self.assertEqual(self.rex.doc.encode(), self.rex_raw, "a refused edit changes nothing")

        cs.set_number("relationship", "romans_julii", "gauls", 200)          # peace
        gone, came = changed(self.rex_raw, self.rex)
        self.assertEqual(came, ["faction_relationships\tromans_julii,\t600\tslave",
                                "faction_relationships\tromans_julii,\t200\tgauls"])
        self.assertEqual(len(gone), 1)
        self.assertNotIn(("gauls", "romans_julii"), parse_strat(self.rex.doc.text).relations)
        cs.set_number("relationship", "gauls", "romans_julii", 600)          # joins the gauls' 600 line
        self.assertIn("faction_relationships\tgauls,\t600\tslave, romans_julii", self.rex.doc.lines)
        cs.set_number("core_attitude", "gauls", "romans_julii", -10)
        self.assertEqual(cs.numbers("core_attitude")[("gauls", "romans_julii")], -10.0)
        first = min(i for i, l in enumerate(self.rex.doc.lines) if l.startswith("faction_relationships"))
        self.assertLess(self.rex.doc.lines.index("core_attitudes\tgauls,\t-10\tromans_julii"), first,
                        "core_attitudes lines stay together, before the relationships")
        cs.set_number("core_attitude", "gauls", "romans_julii", None)
        self.assertNotIn(("gauls", "romans_julii"), cs.numbers("core_attitude"))
        self.still_reads(self.rex)

    def test_cost_multipliers_go_where_the_engines_read_them(self):
        m2, rex = CampaignSettings(self.m2), CampaignSettings(self.rex)
        m2.set_value("building_cost_multiplier", "2.0")        # after the multiplier already there
        lines = self.m2.doc.lines
        self.assertEqual(lines.index("building_cost_multiplier\t2.0"),
                         1 + next(i for i, l in enumerate(lines) if l.startswith("unit_upkeep_multiplier")))
        rex.set_value("unit_upkeep_multiplier", "1.25")
        lines = self.rex.doc.lines
        self.assertEqual(lines.index("unit_upkeep_multiplier\t1.25"),
                         1 + next(i for i, l in enumerate(lines) if l.startswith("unit_cost_multiplier")))
        self.assertEqual(parse_strat(self.rex.doc.text).multipliers,
                         {"unit_cost_multiplier": 1.5, "unit_upkeep_multiplier": 1.25})
        bare = StratFile(TextDoc.decode(b"campaign x\r\nstart_date 1 summer\r\nend_date 9 summer\r\n"
                                        b"timescale 2.00\r\nbrigand_spawn_value 10\r\n"), "m2ex")
        CampaignSettings(bare).set_value("unit_cost_multiplier", "1.5")
        self.assertEqual(bare.doc.lines[3:5], ["timescale 2.00", "unit_cost_multiplier\t1.5"])
        bare = StratFile(TextDoc.decode(b"campaign x\r\nstart_date 1 summer\r\nend_date 9 summer\r\n"
                                        b"brigand_spawn_value 10\r\n"), "rex")
        CampaignSettings(bare).set_value("unit_cost_multiplier", "1.5")
        self.assertEqual(bare.doc.lines[2:4], ["end_date 9 summer", "unit_cost_multiplier\t1.5"])
        self.still_reads(self.m2)
        self.still_reads(self.rex)

    def test_characters_keep_their_shape(self):
        for sf in (self.m2, self.rex):
            for ch in sf.characters():
                spec = es.character_spec(sf, ch)
                self.assertEqual(" ".join(spec.lines()[0].split()), " ".join(sf.doc.lines[ch.line].split()))
        flavius = self.rex.characters()[0]
        spec = es.character_spec(self.rex, flavius)
        self.assertEqual((spec.gender, spec.blank_before_x, spec.role, spec.age), ("", True, "leader", 47))
        spec.age = 50
        spec.units.append(("peasant", 0, 0, 0))
        es.replace_character(self.rex, flavius, spec)
        self.assertIn("character\tFlavius Julius, named character, leader, age 50, , x 2, y 4", self.rex.doc.lines)
        self.assertEqual(len(parse_strat(self.rex.doc.text).faction("romans_julii").characters[0].units), 4)
        self.rex.move_character(self.rex.characters()[1], 7, 5)
        self.assertEqual((self.rex.characters()[1].x, self.rex.characters()[1].y), (7, 5))
        es.add_character(self.m2, "france", CharacterSpec("Louis", "general", x=5, y=4,
                                                          units=[("Peasants", 0, 0, 0)]))
        self.assertIn("Louis", [c.name for c in self.m2.faction("france").characters])
        es.remove_character(self.m2, next(c for c in self.m2.characters() if c.name == "Louis"))
        self.assertNotIn("Louis", [c.name for c in self.m2.characters()])
        self.still_reads(self.m2)
        self.still_reads(self.rex)

    def test_sub_faction_characters(self):
        text = (b"faction slave, balanced smith\r\ndenari 1\r\n"
                b"character\tsub_faction gauls, Brennus, general, age 20, , x 3, y 4\r\narmy\r\n"
                b"unit\t\tpeasant\t\texp 0 armour 0 weapon_lvl 0\r\n")
        sf = StratFile(TextDoc.decode(text), "rex")
        ch = sf.characters()[0]
        self.assertEqual((ch.name, ch.kind), ("Brennus", "general"))
        spec = es.character_spec(sf, ch)
        self.assertEqual((spec.sub_faction, spec.name, spec.kind), ("gauls", "Brennus", "general"))
        es.replace_character(sf, ch, spec)
        self.assertEqual(sf.doc.lines[2], "character\tsub_faction gauls, Brennus, general, age 20, , x 3, y 4")

    def test_factions_come_and_go(self):
        es.add_faction(self.m2, "scotland")
        block = self.m2.doc.lines[self.m2.faction("scotland").start:][:4]
        self.assertEqual(block, ["faction\tscotland, balanced smith", "ai_label default", "denari\t10000",
                                 "denari_kings_purse\t0"])
        self.assertIn("scotland", self.m2.lists["playable"])
        es.add_faction(self.rex, "britons", ai="balanced caesar", roster="unlockable")
        start = self.rex.faction("britons").start
        self.assertEqual(self.rex.doc.lines[start:start + 2], ["faction\tbritons, balanced caesar", "denari\t10000"])
        self.assertFalse(any("ai_label" in l or "kings_purse" in l for l in self.rex.doc.lines))
        self.assertLess(self.rex.faction("britons").stop, self.rex.diplomacy_line + 1)

        done = es.remove_faction(self.rex, "gauls", heir="romans_julii")
        self.assertEqual(self.rex.owner("Beta_Province"), "romans_julii")
        self.assertTrue(done)
        # the settlement it passed on still names its creator; nothing else names the faction
        self.assertEqual([l.strip() for l in self.rex.doc.lines if "gauls" in l], ["faction_creator gauls"])
        es.remove_faction(self.m2, "france")
        self.assertIsNone(self.m2.settlement("Beta_Province"))
        self.assertFalse(any("france" in l for l in self.m2.doc.lines))
        self.still_reads(self.m2)
        self.still_reads(self.rex)

    def test_lint_knows_the_game(self):
        self.assertEqual((es.lint(self.m2.doc, "m2ex"), es.lint(self.rex.doc, "rex")), ([], []))
        as_m2 = es.lint(self.rex.doc, "m2ex")
        self.assertTrue(as_m2 and all("empty field" in why for _, why in as_m2))
        doc = TextDoc.decode(b"settlement castle\r\n{\r\n}\r\nunit\t\tPeasants\t\texp 1 armor 0 weapon_lvl 0\r\n"
                             b"factoin x, y\r\n")
        self.assertEqual(len(es.lint(doc, "m2ex")), 2)
        self.assertEqual(len(es.lint(doc, "rex")), 3)

    def test_lint_takes_the_lines_of_the_expansions(self):
        # every one of these is in the engines' own Barbarian Invasion or Alexander campaign
        doc = TextDoc.decode(b"campaign\t\tbarbarian_invasion\r\noptions bi\r\nshow_date_as_turns_remaining\r\n"
                             b"fort \t6 54 culture barbarian\r\nfort 6 54 fort_a culture barbarian\r\nfort 6 54\r\n"
                             b"faction\tgauls, balanced smith\r\nai_do_not_attack_faction macedon\r\n"
                             b"siege_equipment \tsap_point 10\r\nregion Alpha_Province\r\nroad_level 0\r\n")
        self.assertEqual(es.lint(doc, "rex"), [])
        bad = TextDoc.decode(b"fort 6 54 fort_a barbarian culture\r\nroad_levle 0\r\n")
        self.assertEqual(len(es.lint(bad, "rex")), 2)

    def test_real_rex_file(self):
        ref = os.environ.get("TWEX_REFERENCE")
        path = Path(ref) / "hellenic_league" / CAMP if ref else None
        if not path or not path.is_file():
            self.skipTest("set TWEX_REFERENCE to a folder holding the unpacked hellenic_league example")
        raw = path.read_bytes()
        sf = StratFile(TextDoc.decode(raw))
        self.assertEqual((sf.game, len(sf.factions), len(sf.settlements()), len(sf.characters())), ("rex", 21, 96, 177))
        self.assertEqual((sf.problems, es.lint(sf.doc, "rex")), ([], []))
        for ch in sf.characters():
            line = " ".join(es.strip_comment(sf.doc.lines[ch.line]).split())
            self.assertEqual(" ".join(es.character_spec(sf, ch).lines()[0].split()), line)
        cs = CampaignSettings(sf)
        self.assertEqual(cs.numbers()[("romans_julii", "slave")], 600.0)
        cs.set_number("relationship", "romans_julii", "macedon", 600)
        sf.set_settlement_field("Etruria", "population", "4100")
        gone, came = changed(raw, sf)
        self.assertEqual((len(gone), len(came)), (1, 2))
        self.assertEqual(parse_strat(sf.doc.text).problems, [])
        self.assertEqual(path.read_bytes(), raw)


class VassalRelations(unittest.TestCase):
    def test_client_and_protectorate_lines_are_read(self):
        from twex.edit import strat as es
        doc = TextDoc.decode(b"faction_relationships\tbohemia, client_of\tholy_roman_empire\r\n"
                             b"faction_relationships\tcyprus, protectorate_of\tbyzantium\r\n")
        self.assertEqual(es.lint(doc, "m2ex"), [])
        sf = es.StratFile(doc, "m2ex")
        self.assertEqual(sf.problems, [])
        diplo = es.CampaignSettings(sf)._index()[3]
        self.assertEqual([(d.kind, d.faction, d.targets) for d in diplo],
                         [("client_of", "bohemia", ["holy_roman_empire"]),
                          ("protectorate_of", "cyprus", ["byzantium"])])


if __name__ == "__main__":
    unittest.main()
