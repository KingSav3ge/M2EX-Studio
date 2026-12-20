import os
from pathlib import Path
import struct
import tempfile
import unittest

from twex.formats.strat import parse_strat
from twex.formats.tga import Image, TgaError, read_tga, write_tga
from twex.formats.text import read_text
from twex.formats.units import parse_units
from twex.mod import Mod, ModError

from . import fixtures


class TgaTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_plain_round_trip(self):
        img = Image(3, 2, bytes(range(18)))
        write_tga(self.dir / "a.tga", img)
        back = read_tga(self.dir / "a.tga")
        self.assertEqual((back.width, back.height, back.rgb), (3, 2, img.rgb))
        self.assertEqual(back.pixel(1, 1), bytes([12, 13, 14]))

    def test_run_length_bottom_up_with_alpha(self):
        # 2 x 2, 32 bit, bottom row first: a run of two blue pixels, then red and green raw
        head = struct.pack("<BBBHHBHHHHBB", 0, 0, 10, 0, 0, 0, 0, 0, 2, 2, 32, 8)
        body = bytes([0x81, 255, 0, 0, 255]) + bytes([0x01, 0, 0, 255, 255, 0, 255, 0, 255])
        (self.dir / "b.tga").write_bytes(head + body)
        img = read_tga(self.dir / "b.tga")
        self.assertEqual(img.rgb, bytes([255, 0, 0, 0, 255, 0]) + bytes([0, 0, 255, 0, 0, 255]))

    def test_rejects_other_kinds(self):
        (self.dir / "c.tga").write_bytes(struct.pack("<BBBHHBHHHHBB", 0, 1, 1, 0, 2, 24, 0, 0, 1, 1, 8, 0) + b"\0" * 8)
        with self.assertRaises(TgaError):
            read_tga(self.dir / "c.tga")


class TextTests(unittest.TestCase):
    def test_encodings(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.txt"
            p.write_bytes(b"\xff\xfe" + "{A}Bé".encode("utf-16-le"))
            self.assertEqual(read_text(p), "{A}Bé")
            p.write_bytes("Orléans".encode("cp1252"))
            self.assertEqual(read_text(p), "Orléans")


class ModFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.m2 = Mod(fixtures.make_m2ex_mod(Path(cls.tmp.name) / "m2"))
        cls.rex = Mod(fixtures.make_rex_mod(Path(cls.tmp.name) / "rex"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_m2ex_strat(self):
        c = self.m2.strat()
        self.assertEqual(c.problems, [])
        self.assertEqual(c.game_guess, "m2ex")
        self.assertEqual((c.start_year, c.start_season, c.timescale), (1080.0, "summer", 2.0))
        self.assertEqual(c.lists["playable"], ["england", "france"])
        self.assertEqual([f.name for f in c.factions], ["england", "france", "slave"])
        eng = c.faction("england")
        self.assertEqual((eng.ai_economic, eng.ai_military, eng.ai_label), ("balanced", "smith", "default"))
        self.assertEqual((eng.denari, eng.kings_purse), (10000, 2500))
        self.assertEqual(eng.settlements[0].region, "Alpha_Province")
        self.assertEqual(eng.settlements[0].buildings, [("core_building", "wooden_pallisade")])
        self.assertTrue(c.faction("france").settlements[0].castle)
        will = eng.characters[0]
        self.assertEqual((will.name, will.kind, will.role, will.age, will.x, will.y),
                         ("William", "named character", "leader", 30, 2, 4))
        self.assertEqual([u.type for u in will.units], ["Feudal Knights", "Peasants", "Peasants"])
        self.assertEqual(will.units[0].exp, 1)
        self.assertEqual(c.relations, {("england", "slave"): "war", ("france", "slave"): "war"})
        self.assertEqual(c.attitudes, [("england", "france", 0.2, "faction_standings")])
        self.assertEqual(c.script, "campaign_script.txt")
        self.assertEqual(c.resources, [("gold", 2, 4)])

    def test_rex_strat(self):
        c = self.rex.strat()
        self.assertEqual(c.problems, [])
        self.assertEqual(c.game_guess, "rex")
        self.assertEqual((c.start_year, c.timescale), (-270.0, None))
        self.assertIn("land_bridge_toggle", c.header)
        self.assertEqual(c.multipliers, {"unit_cost_multiplier": 1.5})
        jul = c.faction("romans_julii")
        self.assertEqual((jul.ai_economic, jul.ai_military, jul.ai_extra, jul.superfaction),
                         ("comfortable", "caesar", "random", "romans_senate"))
        self.assertEqual((jul.characters[0].name, jul.characters[0].age, jul.characters[0].role),
                         ("Flavius Julius", 47, "leader"))
        self.assertEqual(c.relations[("gauls", "romans_julii")], "war")
        self.assertEqual(c.relations[("romans_julii", "slave")], "war")
        self.assertIn(("romans_julii", "gauls", 400.0, "core_attitudes"), c.attitudes)

    def test_strat_reports_what_it_cannot_read(self):
        c = parse_strat("campaign x\nfaction a, balanced smith\ndenari lots\nunit Peasants\n"
                        "faction_relationships a, friends_with b\n")
        self.assertEqual(len(c.problems), 3)
        self.assertTrue(all(p.startswith("line ") for p in c.problems))

    def test_regions_both_layouts(self):
        m2, rex = self.m2.regions(), self.rex.regions()
        self.assertEqual([r.name for r in m2], [n + "_Province" for n in fixtures.COLOURS])
        self.assertEqual([r.name for r in rex], [r.name for r in m2])
        self.assertTrue(all(r.religions for r in m2))
        self.assertTrue(all(r.religions is None for r in rex))
        a = rex[0]
        self.assertEqual((a.settlement, a.creator, a.rebels, a.rgb, a.resources, a.triumph, a.farm_level),
                         ("Alphatown", "slave", "Alpha_Rebels", (90, 40, 30), ["gold", "wine"], 5, 4))

    def test_units(self):
        u = self.m2.units()
        k = u["Feudal Knights"]
        self.assertEqual((k.category, k.soldiers, k.attack, k.charge, k.armour, k.defence, k.shield, k.morale),
                         ("cavalry", 40, 13, 6, 7, 5, 4, 9))
        self.assertEqual((k.turns, k.cost, k.upkeep, k.owners), (1, 590, 250, ["england"]))
        self.assertTrue(u["Cog"].is_ship)
        self.assertEqual(self.rex.units()["roman hastati"].upkeep, 170)
        self.assertEqual(parse_units("soldier x, 5\n"), {})

    def test_detect_game(self):
        self.assertEqual(self.m2.detect_game()["game"], "m2ex")
        self.assertEqual(self.rex.detect_game()["game"], "rex")
        self.assertEqual(self.rex.game().id, "rex")
        self.assertEqual(self.rex.game("m2tw").id, "m2ex")

    def test_base_data_fills_gaps(self):
        with tempfile.TemporaryDirectory() as d:
            camp = Path(d) / "sub" / "data" / "world" / "maps" / "campaign" / "imperial_campaign"
            camp.mkdir(parents=True)
            (camp / "descr_strat.txt").write_bytes((self.rex.data / "world/maps/campaign/imperial_campaign"
                                                    / "descr_strat.txt").read_bytes())
            alone = Mod(Path(d) / "sub")
            self.assertEqual(alone.regions(), [])
            both = Mod(Path(d) / "sub", self.rex.root)
            self.assertEqual(len(both.regions()), 4)
            self.assertIn("roman hastati", both.units())

    def test_not_a_mod(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ModError):
                Mod(Path(d))


class RealRexExample(unittest.TestCase):
    """The REX docs' example mod, when the reference clones are there (TWEX_REFERENCE names the folder)."""

    def test_hellenic_league_strat(self):
        ref = os.environ.get("TWEX_REFERENCE")
        path = Path(ref) / "hellenic_league" if ref else None
        if not path or not (path / "data").is_dir():
            self.skipTest("set TWEX_REFERENCE to a folder holding the unpacked hellenic_league example")
        mod = Mod(path)
        c = mod.strat()
        self.assertEqual(c.problems, [])
        self.assertEqual(c.game_guess, "rex")
        self.assertEqual(len(c.factions), 21)
        self.assertEqual(sum(len(f.settlements) for f in c.factions), 96)
        self.assertEqual(c.faction("romans_julii").superfaction, "romans_senate")
        self.assertEqual(c.relations[("romans_julii", "slave")], "war")


class RealFileShapes(unittest.TestCase):
    """Shapes first met in a large real M2EX mod."""

    def test_regions_with_a_legion_line(self):
        from twex.formats.regions import parse_regions
        text = ("Shetland_Province\n\tlegion: LShetland\n\tLerwick\n\tscotland\n\tScots_Rebels\n\t36 119 52\n"
                "\tatlantic, rcg_1\n\t5\n\t1\n\treligions { catholic 95 heretic 5 }\n\n"
                "Moray_Province\n\tInverness\n\tscotland\n\tScots_Rebels\n\t74 71 127\n\tnone\n\t5\n\t2\n"
                "\treligions { catholic 100 }\n")
        got = parse_regions(text)
        self.assertEqual([(r.name, r.settlement, r.creator, r.rgb, r.farm_level) for r in got],
                         [("Shetland_Province", "Lerwick", "scotland", (36, 119, 52), 1),
                          ("Moray_Province", "Inverness", "scotland", (74, 71, 127), 2)])

    def test_modeldb_names(self):
        from twex.formats.moddata import parse_modeldb_names
        text = ("22 serialization::archive 3 0 0 0 0 1346 0 0 \n10 mount_pony 1.12 0 0 3 0 0 \n"
                "52 unit_models/Mounts/Medium_Horse/mount_pony_lod0.mesh 121 \n7 england \n"
                "14 Mailed_Knights 1 4\n58 unit_models/_Units/EN_Lmail_Hmail/mailed_knights_lod0.mesh 121\n")
        names = parse_modeldb_names(text)
        self.assertIn("mailed_knights", names)
        self.assertIn("mount_pony", names)
        self.assertFalse(any("/" in n for n in names))


if __name__ == "__main__":
    unittest.main()
