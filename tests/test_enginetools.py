"""The rules taken from the engine team's data tools: line ends, lighting, grass, REX's HD terrain, positional
strings files, binary sprite sheets and the crash report's symbols line."""
import struct
import tempfile
import unittest
from pathlib import Path

from twit import actions, gamelog
from twit.check import enginetools as et
from twit.formats import spritebin
from twit.formats import strings as st

from . import fixtures_full as ff


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.m2 = ff.make_m2ex_mod(self.tmp / "m2")
        self.rex = ff.make_rex_mod(self.tmp / "rex")

    def found(self, mod, code, **kw):
        return [f for f in actions.check(mod, **kw)["findings"] if f["code"] == code]


class LineEnds(Base):
    def test_lone_lf(self):
        self.assertEqual(et.lone_lf(b"a\r\nb\r\n"), (0, 0))
        self.assertEqual(et.lone_lf(b"a\r\nb\nc\nd"), (2, 2))
        self.assertEqual(et.lone_lf("a\nb".encode("utf-16")), (0, 0))
        self.assertEqual(et.to_crlf(b"a\nb\r\nc\n"), b"a\r\nb\r\nc\r\n")

    def test_found_and_fixed(self):
        p = self.m2 / "data" / "descr_cultures.txt"
        p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n", 2))
        got = self.found(self.m2, "files.bare_lf")
        self.assertEqual(len(got), 1)
        self.assertEqual((got[0]["severity"], got[0]["line"], got[0]["fix"]), ("error", 1, "files.to_crlf"))
        dry = actions.fix(self.m2, ["files.to_crlf"])
        self.assertIn("data/descr_cultures.txt", str(dry))
        self.assertEqual(et.lone_lf(p.read_bytes())[0], 2)          # a dry run writes nothing
        actions.fix(self.m2, ["files.to_crlf"], do_save=True)
        self.assertEqual(et.lone_lf(p.read_bytes())[0], 0)
        self.assertEqual(self.found(self.m2, "files.bare_lf"), [])

    def test_strings_files_are_left_alone(self):
        (self.m2 / "data" / "text" / "descr_x.txt").write_bytes("{a}b\n".encode("utf-16"))
        self.assertEqual(self.found(self.m2, "files.bare_lf"), [])


EFFECT = """effect torch
{
    type light
    {
        keyframe_colour_linear
        {
            0.0,  3.1, 2.0, 0.9
            0.5   210 140 60
        }
    }
}
effect lamp
{
    type light
    {
        keyframe_colour
        {
            0.0   255 200 100
        }
    }
    type particle
    {
        keyframe_colour
        {
            0.0   255 255 255
        }
    }
}
"""


class Lighting(Base):
    def test_light_blocks(self):
        blocks = et.light_blocks(EFFECT)
        self.assertEqual(len(blocks), 2)
        self.assertEqual([r[0] for r in blocks[0]["keys"]["keyframe_colour_linear"]], [7, 8])
        self.assertEqual(list(blocks[1]["keys"]), ["keyframe_colour"])
        self.assertEqual(len(blocks[1]["keys"]["keyframe_colour"]), 1)      # the particle block isn't a light's

    def test_findings(self):
        (self.m2 / "data" / "descr_torch_fire.txt").write_bytes(EFFECT.replace("\n", "\r\n").encode())
        hot = self.found(self.m2, "lighting.linear_bytes")
        self.assertEqual([(f["line"], f["severity"]) for f in hot], [(8, "warning")])
        old = self.found(self.m2, "lighting.old_light_keys")
        self.assertEqual(len(old), 1)
        self.assertIn("descr_torch_fire.txt (1)", old[0]["message"])

    def test_envs(self):
        gl = self.m2 / "data" / "globallighting" / "summer"
        gl.mkdir(parents=True)
        (gl / "midday_clear.txt").write_bytes(b"main_diffuse 0.9 0.85 0.8 1\r\nexposure 0.9\r\n")
        (gl / "night_clear.txt").write_bytes(b"main_diffuse 0.1 0.1 0.2 1\r\nexposure 1\r\n")
        got = self.found(self.m2, "lighting.old_envs")
        self.assertEqual(len(got), 1)
        self.assertIn("summer/midday_clear.txt (0.9)", got[0]["message"])
        self.assertNotIn("night", got[0]["message"])
        (gl / "midday_clear.txt").write_bytes(b"main_diffuse 0.85 0.84 0.82 1\r\nexposure 1\r\n")
        self.assertEqual(self.found(self.m2, "lighting.old_envs"), [])


class Grass(Base):
    def test_coloured_grass(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow")
        g = self.m2 / "data" / "new_vegetation" / "grass" / "alpine"
        g.mkdir(parents=True)
        green = Image.new("RGBA", (64, 64), (60, 140, 40, 255))
        grey = Image.new("RGBA", (64, 64), (128, 128, 128, 255))
        grey.paste((200, 40, 40, 255), (0, 48, 64, 64))                   # the flower row may be coloured
        green.save(g / "grass_a.tga")
        grey.save(g / "grass_b.tga")
        got = self.found(self.m2, "texture.grass_coloured")
        self.assertEqual([f["file"] for f in got], ["data/new_vegetation/grass/alpine/grass_a.tga"])


GEO = """temperate
{
    season summer
    {
        texture grass  terrain/battlefield_ex/temperate/summer/grass.tga
        texture forest none
    }
}
generation { foo 1 }
arid modifies temperate
{
    season summer { texture sand terrain/battlefield_ex/arid/summer/sand.tga }
}
"""


class Geography(Base):
    def test_parse(self):
        got = et.geography_textures(GEO)
        self.assertEqual([(n, c, s, g) for n, c, s, g, _t in got],
                         [(5, "temperate", "summer", "grass"), (6, "temperate", "summer", "forest"),
                          (12, "arid", "summer", "sand")])

    def test_missing_textures(self):
        (self.rex / "data" / "descr_geography_ex.txt").write_bytes(GEO.replace("\n", "\r\n").encode())
        t = self.rex / "data" / "terrain" / "battlefield_ex" / "temperate" / "summer"
        t.mkdir(parents=True)
        (t / "grass.tga.dds").write_bytes(b"DDS ")
        got = self.found(self.rex, "refs.geography_texture_missing")
        self.assertEqual([f["line"] for f in got], [12])
        self.assertIn("sand.tga", got[0]["message"])


def _bin(n: int) -> bytes:
    return st.write_bin([(f"K{i}", f"v{i}") for i in range(n)], st.ENUMERATED)


class PositionalStrings(Base):
    def test_tables(self):
        self.assertEqual(st.style_for("shortcut.txt.strings.bin", "m2ex"), st.ENUMERATED)
        self.assertEqual(st.style_for("diplomacy.txt.strings.bin", "m2ex"), st.HASHED)
        self.assertEqual(st.style_for("diplomacy.txt.strings.bin", "rex"), st.ENUMERATED)
        self.assertEqual(st.style_for("expanded.txt.strings.bin", "rex"), st.ENUMERATED)

    def test_count_against_the_game(self):
        game = self.tmp / "game"
        (game / "data" / "text").mkdir(parents=True)
        (game / "data" / "text" / "shared.txt.strings.bin").write_bytes(_bin(5))
        (self.m2 / "data" / "text" / "shared.txt.strings.bin").write_bytes(_bin(4))
        got = self.found(self.m2, "text.bin_count", base_data=game)
        self.assertEqual(len(got), 1)
        self.assertIn("4 strings; the game's own has 5", got[0]["message"])
        (self.m2 / "data" / "text" / "shared.txt.strings.bin").write_bytes(_bin(5))
        self.assertEqual(self.found(self.m2, "text.bin_count", base_data=game), [])


class SpriteSheets(Base):
    def sheet(self, kind, version):
        s = spritebin.Sheet(kind, version, name="UI_SHARED" if kind == "rsd" else "")
        s.pages = [spritebin.Page("ui/shared_0.tga", 256, 256), spritebin.Page("ui/shared_1.tga", 128, 128)]
        s.sprites = [spritebin.Sprite("radar", 0, 10, 20, 100, 50, True),
                     spritebin.Sprite("cursor", 1, 0, 0, 32, 32, True, *((True, 3, 4) if version >= 3 else (False, 0, 0))),
                     spritebin.Sprite("bad", 1, 120, 0, 20, 20)]
        return s

    def test_round_trip_every_version(self):
        for kind, version in (("sd", 6), ("rsd", 2), ("rsd", 3), ("rsd", 4), ("rsd", 5)):
            s = self.sheet(kind, version)
            got = spritebin.read(spritebin.build(s), kind)
            self.assertEqual([(p.file, p.w, p.h) for p in got.pages], [(p.file, p.w, p.h) for p in s.pages])
            self.assertEqual(got.sprites, s.sprites, (kind, version))
            self.assertEqual(len(spritebin.problems(got)), 1)            # "bad" goes off its page

    def test_bad_files(self):
        with self.assertRaises(spritebin.SpriteBinError):
            spritebin.read(struct.pack("<3I", 7, 0, 0), "sd")
        with self.assertRaises(spritebin.SpriteBinError):
            spritebin.read(spritebin.build(self.sheet("sd", 6))[:40], "sd")

    def test_to_xml_and_action(self):
        ui = self.m2 / "data" / "ui"
        ui.mkdir()
        src = ui / "shared.sd"
        src.write_bytes(spritebin.build(self.sheet("sd", 6)))
        self.assertEqual(actions.ui_sprites(src)["format"], ".sd version 6")
        dry = actions.ui_sd_to_xml(src)
        self.assertFalse((ui / "shared.sd.xml").exists())
        self.assertEqual(dry["sprites"], 3)
        actions.ui_sd_to_xml(src, do_save=True)
        xml = (ui / "shared.sd.xml").read_text()
        self.assertIn('<sprite_definitions version="7">', xml)
        self.assertIn('name="cursor" x="0" y="0" w="32" h="32" alpha="1" cursor="1" hotspot_x="3" hotspot_y="4"', xml)
        from twit.formats import uifiles
        self.assertEqual(len(uifiles.read_sprites(ui / "shared.sd.xml")["sprites"]), 3)


REPORT = """2026-12-20 10:00
Mod: dlva
Symbols: {symbols}
{extra}Exception: ACCESS_VIOLATION

Stack
  00  0x1234  {fn}  src/x.cpp(10)

"""


class CrashSymbols(unittest.TestCase):
    def summary(self, symbols, fn="CSettlement::tick+1A", extra=""):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "report-x.txt"
            p.write_text(REPORT.format(symbols=symbols, fn=fn, extra=extra))
            c = gamelog.read_crash(p)
            return c, "\n".join(gamelog.crash_summary(c))

    def test_lines(self):
        c, text = self.summary("XDB loaded (git: abcdef1)")
        self.assertEqual((c.symbols, c.symbols_mismatch), ("XDB loaded (git: abcdef1)", False))
        self.assertNotIn(".xdb", text)
        c, text = self.summary("XDB loaded (git: abcdef1)",
                               extra="*** XDB/BUILD MISMATCH - wank stack; update the exe and its .xdb together ***\n")
        self.assertTrue(c.symbols_mismatch)
        self.assertIn("names below are wrong", text)
        _c, text = self.summary("XDB not loaded", fn="0x00401234")
        self.assertIn("no function names", text)
        _c, text = self.summary("XDB not loaded")                        # names from a PDB: nothing to say
        self.assertNotIn("no function names", text)


if __name__ == "__main__":
    unittest.main()
