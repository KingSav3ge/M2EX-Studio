"""Renaming a faction, its emblem, joining regions, the radar maps and effects text (twex.campaign).

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
"""
from pathlib import Path
import tempfile
import unittest

from twex import actions
from twex.campaign import effects, merge, renames
from twex.campaign.requires import can_have
from twex.formats.text import TextDoc, read_text

try:
    import numpy  # noqa: F401
    from PIL import Image
except ImportError:
    Image = None

CAMP = "data/world/maps/campaign/imperial_campaign/"
FILES = {
    "data/descr_sm_factions.txt": """faction milan, spawned_on_event
culture southern_european
loading_logo loading_screen/symbols/symbol128_milan.tga
logo_index FACTION_LOGO_MILAN
primary_colour red 10, green 200, blue 30
faction new_milan, shadowing milan ; milan stays here
culture southern_european
primary_colour red 200, green 0, blue 0
faction slave
culture southern_european
""",
    "data/descr_names.txt": "faction: milan\n\tcharacters\n\t\tmilan\nfaction: new_milan\n",
    "data/export_descr_unit.txt": "type milan Archers\nownership milan, new_milan, all\nera 0 milan\n",
    "data/export_descr_buildings.txt": "recruit_pool \"milan Archers\" 1 0.5 4 0 requires factions { milan, new_milan, }\n",
    "data/export_descr_character_traits.txt": """Trait Brave
    Characters family
    Level Brave_1
        Description Brave_1_desc
        EffectsDescription Brave_1_effects_desc
        Threshold 1
        Effect Command 2
        Effect Law -1
        Effect Combat_V_Faction_Milan 1
    Level Brave_2
        Description Brave_2_desc
        EffectsDescription Brave_2_effects_desc
        Threshold 2
        Effect TaxCollection 10
Trigger t1
    WhenToTest PostBattle
    Condition FactionType milan
          and I_NumberOfSettlements milan > 1
          and SettlementName milan
    Affects Brave 1 Chance 100
""",
    "data/text/expanded.txt": "{MILAN}Milan\r\n{EMT_MILAN_CAPITAL}Capital of Milan\r\n{NEW_MILAN}New Milan\r\n",
    "data/text/names.txt": "{MILAN}Milan the man\r\n",
    "data/text/export_VnVs.txt": "{Brave_1_effects_desc}\r\n{Brave_2_effects_desc}old words\r\n",
    CAMP + "campaign_script.txt": """script
monitor_event FactionTurnStart FactionType milan
    set_event_counter milan 1
end_monitor
""",
    CAMP + "descr_win_conditions.txt": "milan\nhold_regions Milan_Province Other_Province\noutlive new_milan\n",
    "script/modules/m.nut": 'local a = "milan"\nlocal t = {\n    milan = 1\n}\nlocal p = "ui/milan.tga"\n',
    "data/descr_x.xml": '<a target_faction="milan"><n>milan</n></a>\n',
    "data/ui/units/milan/#archers.tga": "x",
    "data/ui/units/new_milan/#archers.tga": "y",
    "data/ui/captain banners/captain_card_milan_rebel.tga": "z",
    "data/loading_screen/symbols/symbol128_milan.tga": "path",
}
STRAT = """campaign imperial_campaign
playable
    milan
    new_milan
end
unlockable
end
nonplayable
    slave
end
start_date 1080 summer
end_date 1530 winter
faction milan, balanced smith
ai_label default
denari 1000
settlement
{
    level town
    region Milan_Province
    year_founded 0
    population 800
    plan_set default_set
    faction_creator milan
}
faction new_milan, balanced smith
ai_label default
denari 1000
settlement
{
    level town
    region Other_Province
    year_founded 0
    population 800
    plan_set default_set
    faction_creator milan
}
faction slave, balanced smith
denari 0
faction_standings milan, 0.5 new_milan
"""
REGIONS = """Milan_Province
    Milan
    milan
    Rebels
    10 20 30
    none
    5
    5
    religions { catholic 100 }
Other_Province
    Other
    new_milan
    Rebels
    40 50 60
    none
    5
    5
    religions { catholic 100 }
"""


def make(root: Path) -> Path:
    for rel, text in {**FILES, CAMP + "descr_strat.txt": STRAT, "data/world/maps/base/descr_regions.txt": REGIONS}.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if rel.startswith("data/text/"):
            p.write_bytes(b"\xff\xfe" + text.encode("utf-16-le"))
        else:
            p.write_bytes(text.replace("\n", "\r\n").encode("latin-1"))
    db = root / "data/unit_models/battle_models.modeldb"
    db.parent.mkdir(parents=True)
    db.write_bytes(b"22 serialization::archive 3 0 0 0 0 1 0 0\n5 milan 14 milan/tex.text 9 new_milan\n")
    return root


def picture(size, colour):
    return Image.new("RGBA", size, colour)


def tree(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*"))
            if p.is_file() and ".twex" not in p.parts}


class Case(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = make(Path(t.name) / "mod")
        self.before = tree(self.root)

    def back(self, res):
        self.assertTrue(res["saved"], res)
        actions.undo(self.root, res["history_entry"])
        self.assertEqual(tree(self.root), self.before)

    def read(self, rel):
        return read_text(self.root / rel)


class Rename(Case):
    def test_everywhere_the_faction_is_meant_and_nowhere_else(self):
        res = actions.faction_rename(self.root, "milan", "lombardy", game="m2ex", do_save=True)
        sm = self.read("data/descr_sm_factions.txt")
        self.assertIn("faction lombardy, spawned_on_event", sm)
        self.assertIn("faction new_milan, shadowing lombardy ; milan stays here", sm)
        self.assertIn("symbol128_milan.tga", sm)                       # a file it names by path keeps its name
        self.assertIn("characters\n\t\tmilan", self.read("data/descr_names.txt").replace("\r", ""))
        edu = self.read("data/export_descr_unit.txt")
        self.assertIn("type milan Archers", edu)
        self.assertIn("ownership lombardy, new_milan, all", edu)
        self.assertIn('"milan Archers" 1 0.5 4 0 requires factions { lombardy, new_milan, }',
                      self.read("data/export_descr_buildings.txt"))
        tr = self.read("data/export_descr_character_traits.txt")
        for want in ("FactionType lombardy", "I_NumberOfSettlements lombardy > 1", "SettlementName milan",
                     "Combat_V_Faction_Lombardy 1"):
            self.assertIn(want, tr)
        ex = self.read("data/text/expanded.txt")
        for want in ("{LOMBARDY}Milan", "{EMT_LOMBARDY_CAPITAL}", "{NEW_MILAN}"):
            self.assertIn(want, ex)
        self.assertIn("{MILAN}", self.read("data/text/names.txt"))
        cs = self.read(CAMP + "campaign_script.txt")
        self.assertIn("FactionType lombardy", cs)
        self.assertIn("set_event_counter milan 1", cs)
        st = self.read(CAMP + "descr_strat.txt")
        for want in ("faction lombardy, balanced", "    lombardy\r\n", "faction_creator lombardy",
                     "faction_standings lombardy, 0.5 new_milan", "region Milan_Province"):
            self.assertIn(want.replace("\r", ""), st.replace("\r", ""))
        self.assertIn("lombardy\n", self.read(CAMP + "descr_win_conditions.txt").replace("\r", ""))
        self.assertIn("    lombardy", self.read("data/world/maps/base/descr_regions.txt").replace("\r", ""))
        self.assertIn('target_faction="lombardy"><n>milan</n>', self.read("data/descr_x.xml"))
        nut = self.read("script/modules/m.nut")
        self.assertIn('local a = "lombardy"', nut)
        self.assertIn("    milan = 1", nut)
        db = (self.root / "data/unit_models/battle_models.modeldb").read_bytes()
        self.assertIn(b"\n8 lombardy 14 milan/tex.text 9 new_milan\n", db)
        self.assertEqual((self.root / "data/ui/units/lombardy/#archers.tga").read_text(), "x")
        self.assertTrue((self.root / "data/ui/captain banners/captain_card_lombardy_rebel.tga").is_file())
        self.assertFalse((self.root / "data/ui/units/milan/#archers.tga").exists())
        self.assertTrue((self.root / "data/ui/units/new_milan/#archers.tga").is_file())
        left = {(x["file"].rsplit("/", 1)[-1], x["line"]) for x in res["left"]}
        self.assertIn(("m.nut", 3), left)
        self.assertIn(("export_descr_unit.txt", 1), left)
        self.back(res)

    def test_script_keys(self):
        actions.faction_rename(self.root, "milan", "lombardy", script_keys=True, game="m2ex", do_save=True)
        self.assertIn("    lombardy = 1", self.read("script/modules/m.nut"))

    def test_there_and_back(self):
        actions.faction_rename(self.root, "milan", "lombardy", game="m2ex", do_save=True)
        actions.faction_rename(self.root, "lombardy", "milan", game="m2ex", do_save=True)
        self.assertEqual(tree(self.root), self.before)

    def test_refusals(self):
        for old, new in (("milan", "new_milan"), ("slave", "x"), ("nobody", "x"), ("milan", "Big Milan"),
                         ("milan", "southern_european")):
            with self.assertRaises(ValueError, msg=(old, new)):
                actions.faction_rename(self.root, old, new, game="m2ex")
        self.assertEqual(tree(self.root), self.before)

    def test_battle_file(self):
        r = renames.Rename("milan", "lombardy", ["milan"], [])
        d = TextDoc.new(["milan", "army milan, 0, attacking", "faction milan", "character milan, x"])
        r.text("data/world/maps/battle/custom/a/descr_battle.txt", d)
        self.assertEqual(d.lines[:3], ["lombardy", "army lombardy, 0, attacking", "faction lombardy"])


class Effects(Case):
    def test_words(self):
        self.assertEqual(effects.describe([("Command", 2), ("Law", -1), ("TroopMorale", 1), ("TaxCollection", -5),
                                           ("Attack", 1), ("Combat_V_Faction_Milan", 1), ("NewThing", 3)],
                                          {"milan": "the Milanese"}),
                         "+2 Command, -1 Law, +1 Troop Morale, -5% Tax Income, +1 Command when attacking, "
                         "+1 Command against the Milanese, +3 New Thing")

    def test_points_and_sums(self):
        self.assertEqual(effects.describe([("MovementPoints", 2), ("Law", 2), ("Loyalty", 1), ("Law", -1), ("Loyalty", -1)]),
                         "+10% Movement Points, +1 Law")

    def test_only_what_is_empty(self):
        res = actions.effects_text(self.root, "traits", game="m2ex", do_save=True)
        t = self.read("data/text/export_VnVs.txt")
        self.assertIn("{Brave_1_effects_desc}+2 Command, -1 Law, +1 Command against Milan", t)
        self.assertIn("{Brave_2_effects_desc}old words", t)
        self.assertEqual(res["count"], 1)
        self.back(res)

    def test_overwrite_one(self):
        res = actions.effects_text(self.root, "traits", "Brave_2", overwrite=True, game="m2ex", do_save=True)
        self.assertIn("{Brave_2_effects_desc}+10% Tax Income", self.read("data/text/export_VnVs.txt"))
        self.assertEqual(res["texts"][0]["was"], "old words")
        self.back(res)
        with self.assertRaises(ValueError):
            actions.effects_text(self.root, "traits", "Nobody", game="m2ex")


class Merge(unittest.TestCase):
    def test_lists(self):
        d = TextDoc.new(["pool a", "\tregions A B ; note", "pool b", "\tregions C"])
        self.assertEqual(merge.change(d, "A", "C", True)[0], 1)
        self.assertEqual(d.lines[1], "\tregions B ; note")
        d = TextDoc.new(["hold_regions A B", "short_campaign hold_regions A C", "take_regions 5"])
        self.assertEqual(merge.change(d, "A", "C", False)[0], 2)
        self.assertEqual(d.lines, ["hold_regions C B", "short_campaign hold_regions C", "take_regions 5"])
        d = TextDoc.new(["pool a", "\tregions A", "pool b", "\tregions C"])
        self.assertIn("line 2", merge.change(d, "A", "C", True)[1])
        self.assertEqual(d.lines[1], "\tregions A")

    def test_can_have(self):
        for text, want in (("requires factions { england, }", True), ("requires factions { france, }", False),
                           ("", True), ("requires factions { northern, } and hidden_resource x", True),
                           ("requires not factions { england, }", False), ("requires building_present wall", True),
                           ("requires factions { france, } or event_counter x 1", True)):
            self.assertEqual(can_have(text, "england", "northern"), want, text)


@unittest.skipIf(Image is None, "needs NumPy and Pillow")
class Pictures(Case):
    def put(self, rel, im):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        im.save(p)

    def test_emblem(self):
        old = picture((59, 59), (0, 0, 0, 0))
        old.paste((9, 9, 9, 255), (10, 10, 50, 50))
        self.put("data/menu/symbols/fe_buttons_48/symbol48_milan.tga", old)
        self.put("data/loading_screen/symbols/symbol128_milan.tga", picture((100, 100), (1, 1, 1, 255)))
        self.before = tree(self.root)
        self.put("../e.png", picture((40, 40), (250, 0, 0, 255)))
        src = self.root / "../e.png"
        res = actions.faction_emblem(self.root, "milan", src, game="m2ex", do_save=True)
        im = Image.open(self.root / "data/menu/symbols/fe_buttons_48/symbol48_milan.tga")
        self.assertEqual((im.size, im.getpixel((30, 30))[:3], im.getpixel((2, 2))[3]), ((59, 59), (250, 0, 0), 0))
        g = Image.open(self.root / "data/menu/symbols/fe_buttons_48/symbol48_milan_grey.tga").getpixel((30, 30))
        self.assertEqual(g[0], g[1])
        with Image.open(self.root / "data/loading_screen/symbols/symbol128_milan.tga") as logo:
            self.assertEqual(logo.size, (100, 100))
        self.assertTrue(any("FACTION_LOGO_MILAN" in x for x in res["left"]))
        self.back(res)

    def test_radar(self):
        px = picture((20, 10), (41, 140, 233, 255)).convert("RGB")
        px.paste((10, 20, 30), (2, 2, 8, 8))
        px.paste((40, 50, 60), (8, 2, 14, 8))
        px.putpixel((4, 4), (0, 0, 0))
        self.put("data/world/maps/base/map_regions.tga", px)
        self.before = tree(self.root)
        res = actions.radar_draw(self.root, borders=False, game="m2ex", do_save=True)
        im = Image.open(self.root / CAMP / "radar_map2.tga").convert("RGB")
        self.assertEqual(im.size, (40, 20))
        self.assertEqual([im.getpixel(p) for p in ((8, 8), (22, 8))], [(10, 200, 30), (200, 0, 0)])
        with Image.open(self.root / CAMP / "radar_map1.tga") as small:
            self.assertEqual(small.size, (20, 10))
        self.assertNotEqual(im.getpixel((0, 0)), (10, 200, 30))
        self.back(res)
        with self.assertRaises(ValueError):
            actions.radar_draw(self.root, width=5, game="m2ex")


if __name__ == "__main__":
    unittest.main()
