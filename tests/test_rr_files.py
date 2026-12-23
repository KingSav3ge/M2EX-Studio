"""Rome Remastered's toggles/, feral_descr_* files and JSON descr_sm_resources.txt (twit.formats.rrfiles)."""
import unittest

from twit import actions
from twit.formats import feraljson, rrfiles

from .test_check import Base


def codes(findings):
    return [f["code"] for f in findings]


class Toggles(unittest.TestCase):
    def test_states(self):
        text = ("// comment\nunit balancing\nenabled :: 1\ndefault :: 1\n"
                "campain\nenabled :: 2\n")
        got = rrfiles.check_toggle_states(text)
        self.assertIn("rr.toggle_unknown", codes(got))
        self.assertIn("campaign", next(f["message"] for f in got if f["code"] == "rr.toggle_unknown"))
        self.assertIn("rr.toggle_value", codes(got))

    def test_feature_file(self):
        got = rrfiles.check_toggle_file("merchants :: 1\nembargo 0\nimproved ai :: 1\ntrade_anywhere :: x\n", "trade")
        self.assertEqual(codes(got), ["rr.toggle_feature_unknown", "rr.toggle_value"])
        self.assertIn("ai improvements.txt", got[0]["message"])


class Movement(unittest.TestCase):
    def test_example_and_mistakes(self):
        ok = ("character_types\nagents spy, assassin, diplomat, merchant\n"
              "multiplier\t0.75\ncategory\tsiege\nmultiplier\t1.4\ntype\t\tagents\n")
        self.assertEqual(rrfiles.check_movement(ok), [])
        bad = "multiplier 1.4\ntype spy\nmultiplier -1\ncategory seige\n"
        got = codes(rrfiles.check_movement(bad))
        self.assertIn("rr.movement_value", got)
        self.assertIn("rr.movement_name", got)
        self.assertIn("rr.movement_order", got)       # a unit multiplier after a character one


GRASS_TEX = """texture data/feral_textures/t1
{
	sprite a
	{
		height 0.7
		width 0.7
		top_position 0.5
		u0 0.0
		v0 0.3
		u1 0.3
		v1 0.3
		u2 0.1
		v2 1.7
		colour_hue 0.1
		colour_sat 0.8
		colour_val 0.5
	}
	sprite b
	{
		height 0.7
	}
}
"""

GRASS_USE = """climate temperate_grassland_fertile
{
	summer
	{
		texture data/feral_textures/t1
		ground_type grass_short
		{
			scale 1.1
			sprite a 250
			sprite c 10
		}
		ground_type lawn
		{
			scale 0
		}
	}
	autumn
	{
	}
}
"""


class Grass(unittest.TestCase):
    def test_textures_and_usage(self):
        tex, found = rrfiles.read_grass_textures(GRASS_TEX)
        self.assertEqual(tex, {"data/feral_textures/t1": {"a", "b"}})
        self.assertEqual(sorted(codes(found)), ["rr.grass_sprite_field", "rr.grass_value"])   # b's fields; v2 1.7
        got = codes(rrfiles.check_grass_usage(GRASS_USE, tex))
        self.assertEqual(got.count("rr.grass_sprite_unknown"), 1)      # c
        self.assertEqual(got.count("rr.grass_name"), 2)                # lawn, autumn
        self.assertIn("rr.grass_value", got)                           # scale 0

    def test_more_than_32_sprites(self):
        text = "texture t\n{\n" + "".join(f"\tsprite s{i}\n\t{{\n\t}}\n" for i in range(33)) + "}\n"
        self.assertIn("rr.grass_sprites_max", codes(rrfiles.read_grass_textures(text)[1]))


class Tonemap(unittest.TestCase):
    def test_groups_and_entries(self):
        text = ("climate_types\nvibrant default, semi_arid\nred sandy_desert, rockydesert\n"
                "daytime_types\nday sunrise, midday\n"
                "name campaign_summer.tga\nmap campaign\nseason summer\ndaytime day\n"
                "name b.tga\nclimate vibrant, purple\nweather calm, drizzle\n")
        got = rrfiles.check_tonemap(text)
        msgs = " ".join(f["message"] for f in got)
        self.assertEqual(codes(got).count("rr.tonemap_name"), 3, got)   # rockydesert, purple, drizzle
        self.assertIn("rocky_desert", msgs)


class Reputations(unittest.TestCase):
    def test_pairs(self):
        text = ("circumstance time\nvalue 5\nrebel_type army\nvalue 0\ntype castle\nvalue -40\n"
                "circumstance long_term_alliance\nincome_multiplier 1\ncap x\n")
        got = codes(rrfiles.check_reputations(text))
        self.assertIn("rr.reputation_line", got)       # castle
        self.assertEqual(got.count("rr.reputation_value"), 2)   # cap x; long_term_alliance has no value


AI = """building_priority Balanced
population_growth_bonus 80
law_bonus 48
military_priority smith
mass 64
cavalry_heavy 64
diplomatic_priority default
openness 50
aggressiveness 100
dogmatism 10
stability 120
personality balanced_smith
building_priority Balanced
military_priority smith
diplomatic_priority default
personality odd
building_priority Trader
military_priority smith
"""


class AiPersonality(unittest.TestCase):
    def test_profiles_and_personalities(self):
        profiles, persons, found = rrfiles.read_ai_personality(AI)
        self.assertEqual(profiles["building_priority"], {"balanced"})
        self.assertEqual(set(persons), {"balanced_smith", "odd"})
        got = codes(found)
        self.assertIn("rr.ai_personality_field", got)          # aggressiveness (the game spells it aggresiveness)
        self.assertIn("rr.ai_personality_order", got)          # dogmatism after openness
        self.assertIn("rr.ai_personality_value", got)          # stability 120
        self.assertIn("rr.ai_personality_unknown", got)        # Trader isn't defined
        self.assertIn("rr.ai_personality_line", got)           # odd has no diplomatic_priority


RESOURCES = """;; resources
"gold":
{
	"subtype": "mineable",
	"tier": 5,
	"trade value": 15,
	"tags": [ "precious_minerals", ],
	"mine model": "data/models_strat/resource_mine.CAS",
},
"sparta":
{
	"subtype": "secret",
	"mine model": "x.cas",
},
"""


class Resources(unittest.TestCase):
    def test_json_form(self):
        names, tags, found = rrfiles.read_resources_json(feraljson.loads(RESOURCES))
        self.assertEqual(set(names), {"gold", "sparta"})
        self.assertEqual(tags, {"precious_minerals": {"gold"}})
        self.assertEqual(sorted(codes(found)), ["rr.resource_subtype", "rr.resource_value"])


class InCheck(Base):
    def test_rr_data(self):
        d = self.rex / "data"
        (d / "descr_campaigns.txt").write_text('"campaign list": [ { "menu": "M", "title": "T", '
                                                '"folder": "imperial_campaign", }, ],\n')
        (d / "feral_descr_reputations_and_relations.txt").write_text("circumstance time\n")
        (d / "toggles/classic").mkdir(parents=True)
        (d / "toggles/classic/trade.txt").write_text("merchants :: 1\nmerchant :: 0\n")
        rep = actions.check(self.rex, only=["files"])
        got = {f["code"] for f in rep["findings"]}
        self.assertIn("rr.reputation_value", got)
        self.assertIn("rr.toggle_feature_unknown", got)
        self.assertIn("rr.toggle_pair", got)


if __name__ == "__main__":
    unittest.main()


class StratResources(Base):
    def test_json_resources_are_names(self):
        d = self.rex / "data"
        (d / "descr_campaigns.txt").write_text('"campaign list": [ { "menu": "M", "title": "T", '
                                                '"folder": "imperial_campaign", }, ],\n')
        (d / "descr_sm_resources.txt").write_text(RESOURCES)
        strat = d / "world/maps/campaign/imperial_campaign/descr_strat.txt"
        strat.write_bytes(strat.read_bytes() + b"\r\nresource\tgold,\t10, 10\r\nresource\tsilk,\t11, 11\r\n")
        msgs = [f["message"] for f in actions.check(self.rex, only=["refs"])["findings"]
                if f["code"] == "strat.resource_unknown"]
        self.assertEqual(msgs, ["Resource silk isn't in descr_sm_resources.txt."])


EDB_TRAPS = """building chain_a
{
	levels a0 a1 a2 a3
	{
		a0 requires factions { all, }
		{
			construction 0
			cost 100
			upgrades
			{
				a1
				a0
				zz
			}
		}
		a1
		{
			construction 0
			upgrades
			{
			}
		}
		a2
		{
			construction 2
		}
		a3
		{
			construction 1
		}
	}
}
"""


class EdbLevels(Base):
    def test_parse(self):
        from twit.formats import moddata
        ch = moddata.parse_edb_levels(EDB_TRAPS)[0]
        self.assertEqual(ch.levels, ["a0", "a1", "a2", "a3"])
        self.assertEqual([t for t, _ in ch.defined["a0"].upgrades], ["a1", "a0", "zz"])
        self.assertEqual(ch.defined["a1"].construction, 0)

    def test_traps(self):
        p = self.m2 / "data/export_descr_buildings.txt"
        p.write_bytes(p.read_bytes() + b"\r\n" + EDB_TRAPS.replace("\n", "\r\n").encode())
        got = {}
        for f in actions.check(self.m2, only=["buildings"])["findings"]:
            got.setdefault(f["code"], []).append(f["message"])
        self.assertEqual(len(got["buildings.level_unreachable"]), 2, got)      # a2, a3
        self.assertEqual(len(got["buildings.construction_zero"]), 1)           # a1
        self.assertIn("buildings.construction_zero_root", got)                  # a0
        self.assertIn("buildings.upgrade_backwards", got)                       # a0 -> a0
        self.assertIn("buildings.upgrade_unknown", got)                         # zz


class VoiceSets(unittest.TestCase):
    def test_unit_audio_sets_count(self):
        from twit.sound import descr
        text = ('local audio = require("game.unitAudio");\naudio.defineSet("archers", ["a.wav"]);\n'
                'campaignVoice.defineSet("old", ["b.wav"])\n')
        self.assertEqual(descr.SET_RE.findall(text), ["archers", "old"])
