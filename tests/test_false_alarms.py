"""What stock files and engine-side facts taught the checks not to report (1.3.2)."""
import tempfile
import unittest
from pathlib import Path

from twex import actions
from twex.anim import skeleton as sk, strat
from twex.ex import scan, scriptapi, switches
from twex.formats import mapscan, moddata
from twex.formats.tga import Image, read_tga, write_tga
from twex.script import nutcheck
from . import fixtures
from .test_anim_more import _doc

BASE = "data/world/maps/base/"
CAMP = "data/world/maps/campaign/imperial_campaign/"


class Tmp(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = Path(t.name)

    def codes(self, mod, only=None):
        return {f["code"] for f in actions.check(mod, only=only)["findings"]}


class Water(Tmp):
    def paint(self, mod, colour, port=None):
        p = mod / BASE / "map_regions.tga"
        img = read_tga(p)
        rgb = bytearray(img.rgb)
        for i in range(0, len(rgb), 3):
            if tuple(rgb[i:i + 3]) == mapscan.SEA:
                rgb[i:i + 3] = bytes(colour)
        if port:
            i = (port[1] * img.width + port[0]) * 3
            rgb[i:i + 3] = b"\xff\xff\xff"
        write_tga(p, Image(img.width, img.height, bytes(rgb)))

    def test_the_colours(self):
        for c in ((41, 140, 233), (41, 140, 236), (41, 141, 243), (41, 141, 0)):
            self.assertTrue(mapscan.is_sea(c), c)
        for c in ((41, 139, 233), (41, 142, 233), (40, 140, 233), (0, 0, 0), (255, 255, 255)):
            self.assertFalse(mapscan.is_sea(c), c)

    def test_other_blues_and_lakes_are_water(self):
        mod = fixtures.make_m2ex_mod(self.tmp / "m")
        self.paint(mod, (41, 141, 243), port=(2, 5))
        got = self.codes(mod)
        self.assertNotIn("map.colour_unknown", got)
        self.assertNotIn("map.port_dry", got)

    def test_a_real_stray_is_still_found(self):
        mod = fixtures.make_m2ex_mod(self.tmp / "m")
        self.paint(mod, (41, 150, 233), port=(2, 5))
        got = self.codes(mod)
        self.assertIn("map.colour_unknown", got)
        self.assertIn("map.port_dry", got)


class Campaign(Tmp):
    def test_commas_between_mercenary_regions(self):
        mod = fixtures.make_m2ex_mod(self.tmp / "m")
        text = (mod / BASE / "descr_regions.txt").read_text()
        names = [x.strip() for x in text.splitlines() if x.strip() and not x[0].isspace() and x[0] != ";"][:2]
        self.assertEqual(len(names), 2)
        p = mod / CAMP / "descr_mercenaries.txt"
        p.write_text(f"pool Test\r\n\tregions {names[0]}, {names[1]}\r\n")
        self.assertNotIn("mercs.region_unknown", self.codes(mod))
        p.write_text(f"pool Test\r\n\tregions {names[0]}, Nowhere_Land\r\n")
        self.assertIn("mercs.region_unknown", self.codes(mod))

    def test_block_data_is_not_a_command(self):
        text = ("script\nmonitor_event X TrueCondition\n\tadd_events\n\t\tevent\tcounter\tx\n\t\tdate\t2\n"
                "\t\tmovie\ta.bik\n\tend_add_events\n\tspawn_army\n\t\tfaction mongols\n\t\tunit\tA\texp 1\n\tend\n"
                "\tset_faction_banner\n\t\tfaction a\n\t\tbanner b\n\tend_set_faction_banner\n"
                "\tmade_up 1\nend_monitor\nend_script\n")
        self.assertEqual([w for w, _n in moddata.parse_script_commands(text)], ["add_events", "spawn_army", "set_faction_banner", "made_up"])

    def test_an_unclosed_block_ends_with_its_monitor(self):
        text = "monitor_event X Y\nspawn_army\nfaction a\nend_monitor\nmade_up 1\n"
        self.assertEqual([w for w, _n in moddata.parse_script_commands(text)], ["spawn_army", "made_up"])


class RomeCharacters(unittest.TestCase):
    TEXT = ("type rome_strat\n" + "".join(f"anim\t{w}\tdata/animations/t/{w}.cas\n" for w in
                                         ("stand", "stand_to_walk", "walk", "walk_to_stand")))

    def test_romes_own_clip_names(self):
        types = {t.name: t for t in sk.parse(_doc(self.TEXT), "rex").types}
        t = types["rome_strat"]
        rome = {r["slot"]: r for r in strat.slot_table(t, types, True)}
        self.assertEqual([s for s, r in rome.items() if r["needed"] and not r["cas"]], [])
        self.assertNotIn("default", rome)
        m2 = [r["slot"] for r in strat.slot_table(t, types) if r["needed"] and not r["cas"]]
        self.assertIn("default", m2)


class Switches(unittest.TestCase):
    CAPS = "descr_caps_ex.txt"

    def test_ui_panels_takes_on_and_off(self):
        for game in ("m2ex", "rex"):
            for word in ("on", "off", "true", "false"):
                got = {f["code"] for f in switches.check_text(self.CAPS, f"ui_panels {word}\n", game)}
                self.assertEqual(got, {"ex.switch_newer"}, (game, word))
            self.assertIn("ex.switch_value",
                          {f["code"] for f in switches.check_text(self.CAPS, "ui_panels yes\n", game)})

    def test_other_switches_still_refuse_on(self):
        got = {f["code"] for f in switches.check_text("descr_ex.txt", "bribe_armies on\n", "m2ex")}
        self.assertIn("ex.switch_value", got)

    def test_the_scan(self):
        text = '''
void groups_load() {
    DESCR_PARSER parser(COMMAND_LINE::setup_path_make("descr_other.txt"));
    while (!parser.eof()) {
        if (parser.word_is("other_word")) {
            parser.next_word();
        }
        parser.next_line();
    }
}
static bool parse_tiers(DESCR_PARSER& parser) {
    if (parser.word_is("tier_line")) {
        parser.next_word();
        s_tiers.emplace_back(parser.get_int(), 1);
        parser.next_line();
        return true;
    }
    return false;
}
void parse() {
    DESCR_PARSER parser(COMMAND_LINE::setup_path_make("descr_caps_ex.txt"));
    while (!parser.eof()) {
        if (parser.word_is("made_switch")) {
            parser.next_word();
            g_made = parser.word_is("on") || parser.word_is("true");
        }
        parser.next_line();
    }
}
'''
        keys = scan.scan_parser(text, {})
        self.assertNotIn("other_word", keys)
        self.assertEqual(keys["made_switch"]["on_words"], ["on", "true"])
        self.assertTrue(keys["tier_line"].get("repeats"))
        self.assertFalse({"true", "false"} & set(keys))


class Fallbacks(Tmp):
    def test_guarded_ranges(self):
        code = "try { a() } catch (e) {}\nforeach (f in [@() b()]) { try { f() } catch (e) {} }\nc()\n"
        tries, probes = nutcheck.guarded(code)
        self.assertTrue(nutcheck.inside(code.index("a()"), tries))
        self.assertTrue(nutcheck.inside(code.index("b()"), probes))
        self.assertFalse(nutcheck.inside(code.index("c()"), tries + probes))

    def test_pitfalls_skip_a_caught_way(self):
        ok = 'function r(f) {\n try { return ::campaign.religionName(f) } catch (e) {}\n return null\n}\n'
        self.assertNotIn("pitfalls.campaign", {f["check"] for f in nutcheck.pitfalls(ok)})
        bad = 'function r(f) {\n return ::campaign.religionName(f)\n}\n'
        self.assertIn("pitfalls.campaign", {f["check"] for f in nutcheck.pitfalls(bad)})

    def test_find_in_a_plain_try_is_still_shown(self):
        # .find on a string throws every time, so a try around it hides a bug rather than offering another way
        bad = 'function r(s) {\n try { return s.find("x") } catch (e) {}\n return null\n}\n'
        self.assertIn("pitfalls.find", {f["check"] for f in nutcheck.pitfalls(bad)})

    def test_names_registered_in_the_source(self):
        sq = self.tmp / "src/game/scripting/sq"
        sq.mkdir(parents=True)
        (sq / "SqGame.cpp").write_text(
            'constexpr const char* kBoth = "both";\n#ifndef RTW\nconstexpr const char* kM = "mOnly";\n#else\n'
            'constexpr const char* kR = "rOnly";\n#endif\n#ifdef RTW\nconstexpr const char* kS = "rToo";\n#endif\n')
        got = scriptapi.source_names(self.tmp)
        self.assertEqual(got["m2ex"], ["both", "mOnly"])
        self.assertEqual(got["rex"], ["both", "rOnly", "rToo"])


if __name__ == "__main__":
    unittest.main()
