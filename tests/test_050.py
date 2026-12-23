"""What 0.5.0 added: the map editor in TWIT (command line, MCP and shared
history), archives written, compiled text read, Rome's interface files, the
unattended load test and the Build Tool's MSBuild sequence."""
import codecs
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import textwrap
import unittest

from twit import actions, cli
from twit.engine import build as engine_build, loadtest
from twit.formats import packwrite, uifiles
from twit.formats.archive import Archive
from twit.mcp.server import handle

import importlib.util
HAVE_MAP = all(importlib.util.find_spec(m) for m in ("numpy", "PIL"))

FILES = {"data/text/export_units.txt": "¬\r\n{a}A\r\n".encode("utf-16"), "data/world/big.bin": bytes(range(256)) * 700,
         "data/empty.txt": b"", "Data\\World\\Maps\\b.txt": b"abc"}


class Tmp(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        os.environ["TWIT_CONFIG"] = str(self.tmp / "config")
        self.addCleanup(os.environ.pop, "TWIT_CONFIG", None)


class Packs(Tmp):
    def test_every_format_reads_back(self):
        for fmt in packwrite.FORMATS:
            path = self.tmp / f"a.{fmt}"
            path.write_bytes(packwrite.build(FILES, fmt))
            a = Archive(path)
            self.assertEqual(a.names(), sorted(n.replace("\\", "/").lower() for n in FILES), fmt)
            for n, data in FILES.items():
                self.assertEqual(a.read(n), data, (fmt, n))
        self.assertEqual(Archive(self.tmp / "a.pack3").kind, "PACK v3")

    @unittest.skipUnless(HAVE_MAP, "numpy isn't installed")
    def test_v3_reads_in_m2ex_studios_reader_too(self):
        from twit.studio.formats.pack import Pack
        path = self.tmp / "a.pack"
        path.write_bytes(packwrite.pack3(FILES))
        p = Pack(path)
        for n, data in FILES.items():
            self.assertEqual(p.read(n), data, n)

    def test_v3_with_a_compressed_block_in_the_games_layout(self):
        # one file, one block, compressed by hand as an LZO1X literal run with the end marker
        data = b"hello world, hello world"
        comp = bytes([17 + len(data)]) + data + bytes([17, 0, 0])
        name = b"data/hi.txt\0"
        name += b"\0" * (-(16 + len(name)) % 4)
        records = struct.pack("<4I", 24 + 4 + 16 + len(name), 0, len(data), len(comp)) + name
        raw = b"PACK" + struct.pack("<HHIIII", 0, 3, 1, len(records), 1, 0) + struct.pack("<I", len(comp)) + records + comp
        (self.tmp / "c.pack").write_bytes(raw)
        a = Archive(self.tmp / "c.pack")
        self.assertEqual(a.kind, "PACK v3")
        self.assertEqual(a.read("data/hi.txt"), data)

    def test_names_that_climb_out_are_refused(self):
        with self.assertRaises(packwrite.PackWriteError):
            packwrite.pack3({"../evil.txt": b"x"})
        with self.assertRaises(packwrite.PackWriteError):
            packwrite.pak({}, "PAK0")

    def test_build_is_a_dry_run_until_saved_and_undoes(self):
        src = self.tmp / "files"
        (src / "text").mkdir(parents=True)
        (src / "text" / "a.txt").write_bytes(b"one")
        (src / "notes.md").write_bytes(b"skip me")
        out = self.tmp / "mod" / "packs" / "mod_0.pack"
        dry = actions.archive_build(src, out, "pack3", "data", "text/*")
        self.assertFalse(dry["saved"])
        self.assertFalse(out.exists())
        self.assertEqual(dry["files"], 1)
        done = actions.archive_build(src, out, "pack3", "data", "text/*", do_save=True)
        self.assertTrue(done["saved"])
        self.assertEqual(Archive(out).read("data/text/a.txt"), b"one")
        (src / "text" / "a.txt").write_bytes(b"two")
        second = actions.archive_build(src, out, "pack3", "data", "text/*", do_save=True)
        self.assertEqual(Archive(out).read("data/text/a.txt"), b"two")
        actions.undo(out.parent, second["history_entry"])
        self.assertEqual(Archive(out).read("data/text/a.txt"), b"one")

    def test_cli(self):
        src = self.tmp / "f"
        src.mkdir()
        (src / "x.txt").write_bytes(b"x")
        self.assertEqual(cli.main(["archive", "build", str(src), str(self.tmp / "o.pak"), "--format", "pak1",
                                   "--save"]), 0)
        self.assertEqual(Archive(self.tmp / "o.pak").read("x.txt"), b"x")


def strings_bin(entries):
    out = struct.pack("<HHI", 2, 2048, len(entries))
    for tag, value in entries:
        for s in (tag, value):
            out += struct.pack("<H", len(s)) + s.encode("utf-16-le")
    return out


class StringsBin(Tmp):
    def test_read_and_plan_the_text(self):
        f = self.tmp / "menu_english.txt.strings.bin"
        f.write_bytes(strings_bin([("NEW_GAME", "New Game"), ("QUIT", "Quit")]))
        got = actions.strings_bin(f)
        self.assertEqual(got["entries"], 2)
        self.assertEqual(got["first"][0], {"tag": "NEW_GAME", "text": "New Game"})
        out = self.tmp / "mod" / "menu_english.txt"
        plan = actions.strings_bin(f, out)
        self.assertFalse(out.exists())
        self.assertEqual(plan["plan"]["changes"][0]["action"], "create")
        actions.strings_bin(f, out, do_save=True)
        text = out.read_bytes()
        self.assertTrue(text.startswith(codecs.BOM_UTF16_LE))
        self.assertIn("{QUIT}Quit", text.decode("utf-16"))


SHEET = textwrap.dedent("""\
    <?xml version="1.0" encoding="utf-8"?>
    <sprites>
      <!-- a comment the save must keep -->
      <page file="strat3.tga" w="64" h="64">
        <sprite name="end_turn" x="0" y="0" w="16" h="16"/>
        <sprite name="radar"   x='16' y='16' w='60' h='8' />
      </page>
    </sprites>
    """).replace("\n", "\r\n")

LNT = ("<layout_width>800</layout_width>\r\n<layout_height>600</layout_height>\r\n"
       '<lpage name="main">\r\n'
       "<UI piece> button\r\n<identifier>ng</identifier>\r\n<UI text> NEW_GAME\r\n<x>10</x>\r\n<y>20</y>\r\n"
       "<width>100</width>\r\n<height>30</height>\r\n</UI piece>\r\n"
       "<UI piece> button\r\n<x>10</x><y>60</y><width>100</width><height>30</height>\r\n</UI piece>\r\n"
       "</lpage>\r\n<texture> textures/back.tga\r\n<region> back\r\n<left>0</left><top>0</top><right>8</right>"
       "<bottom>8</bottom>\r\n</region>\r\n</texture>\r\n")


class Interface(Tmp):
    def setUp(self):
        super().setUp()
        self.mod = self.tmp / "mod"
        ui = self.mod / "data" / "ui" / "roman" / "interface"
        ui.mkdir(parents=True)
        self.sheet = ui / "strat3.sd.xml"
        self.sheet.write_bytes(SHEET.encode("utf-8"))
        menu = self.mod / "data" / "menu"
        menu.mkdir(parents=True)
        self.lnt = menu / "main.lnt"
        self.lnt.write_bytes(LNT.encode("latin-1"))

    def test_sprites_read_and_off_the_page(self):
        got = actions.ui_sprites(self.sheet)
        self.assertEqual([s["name"] for s in got["sprites"]], ["end_turn", "radar"])
        self.assertEqual(len(got["problems"]), 1)
        self.assertIn("radar", got["problems"][0])

    def test_sprite_edit_changes_only_its_numbers(self):
        before = self.sheet.read_bytes()
        plan = actions.ui_edit_sprites(self.sheet, [{"name": "radar", "w": 40}])
        self.assertFalse(plan["saved"])
        self.assertEqual(self.sheet.read_bytes(), before)
        self.assertEqual(plan["plan"]["changes"][0]["file"], "data/ui/roman/interface/strat3.sd.xml")
        done = actions.ui_edit_sprites(self.sheet, [{"name": "radar", "w": 40}], do_save=True)
        after = self.sheet.read_bytes()
        self.assertEqual(after, before.replace(b"w='60'", b"w='40'"))
        self.assertEqual(actions.ui_sprites(self.sheet)["problems"], [])
        actions.undo(self.mod, done["history_entry"])
        self.assertEqual(self.sheet.read_bytes(), before)
        with self.assertRaises(uifiles.UiFileError):
            actions.ui_edit_sprites(self.sheet, [{"name": "nope", "x": 1}])

    def test_utf16_sheet(self):
        self.sheet.write_bytes(codecs.BOM_UTF16_LE + SHEET.replace("utf-8", "utf-16").encode("utf-16-le"))
        self.assertEqual(len(actions.ui_sprites(self.sheet)["sprites"]), 2)
        data, said = uifiles.edit_sprites(self.sheet, [{"name": "end_turn", "x": 2}])
        self.assertTrue(data.startswith(codecs.BOM_UTF16_LE))
        self.assertIn('name="end_turn" x="2"', data.decode("utf-16"))

    def test_layout_read_edit_and_second_of_a_name(self):
        got = actions.ui_layout(self.lnt)
        self.assertEqual((got["width"], got["height"]), (800, 600))
        self.assertEqual([p["key"] for p in got["pieces"]], ["button", "button#2"])
        self.assertEqual(got["pieces"][0]["text"], "NEW_GAME")
        self.assertEqual(got["textures"][0]["regions"][0]["right"], 8)
        data, said = uifiles.edit_layout(self.lnt, [{"piece": "button#2", "y": 100, "w": 120}])
        self.assertEqual(data, LNT.replace("<y>60</y><width>100</width>", "<y>100</y><width>120</width>").encode())
        self.assertEqual(len(said), 2)
        with self.assertRaises(uifiles.UiFileError):
            uifiles.edit_layout(self.lnt, [{"piece": "button", "colour": 1}])

    def test_cli(self):
        self.assertEqual(cli.main(["ui", "set-layout", str(self.lnt), '{"piece": "button", "x": 5}', "--save"]), 0)
        self.assertIn(b"<x>5</x>", self.lnt.read_bytes())
        self.assertEqual(cli.main(["ui", "sprites", str(self.sheet)]), 1)       # radar is off its page


FAKE_GAME = textwrap.dedent("""\
    import os, sys, time
    mode = os.environ.get("FAKE_MODE", "ok")
    with open("args.txt", "w") as f:
        f.write(" ".join(sys.argv[1:]))
    if mode == "crash":
        sys.exit(3)
    if mode == "hang":
        time.sleep(30)
        sys.exit(0)
    with open("system.log.txt", "w") as f:
        f.write("phase ProcessInit -> DataBuild\\nFrameStats\\n")
        if "--misc.bypass_to_strategy=imperial_campaign" in sys.argv:
            f.write("[core.assert] [error] DATA: ignored\\nphase DataBuild -> CampaignStart\\n")
    time.sleep(30)
    """)


class LoadTest(Tmp):
    def setUp(self):
        super().setUp()
        self.game = self.tmp / "game"
        (self.game / "mods" / "my_mod").mkdir(parents=True)
        (self.game / "M2EX.exe").write_text(FAKE_GAME)
        self.runner = [sys.executable]
        self.addCleanup(os.environ.pop, "FAKE_MODE", None)

    def go(self, cases, **kw):
        return loadtest.load_test(self.game, "m2ex", cases, mod=str(self.game / "mods" / "my_mod"),
                                  runner=self.runner, out_dir=self.tmp / "out", run=True, settle=0.3, grace=0.05,
                                  poll=0.05, **kw)

    def test_plan_starts_nothing(self):
        p = actions.load_test(self.game, "m2ex", ["campaign"], "mods/my_mod", runner=["wine"])
        self.assertNotIn("results", p)
        self.assertEqual(p["cases"][0]["command"][2:], ["--video.windowed", "--features.mod=mods/my_mod",
                                                        "--misc.bypass_to_strategy=imperial_campaign"])
        self.assertFalse((self.game / "args.txt").exists())
        rex = loadtest.engine_args("rex", "battle")
        self.assertEqual(rex, ["-ne", "-nm", "-screen_res:1024,768", "-mod:data", "-battle:custom/Battle_of_Asculum",
                               "-ai"])
        self.assertNotIn("-na", rex)

    def test_menu_and_campaign_pass(self):
        got = self.go(["menu", "campaign"])
        self.assertEqual([r["status"] for r in got["results"]], ["pass", "pass"], got)
        self.assertEqual(got["results"][1]["marker"], "phase DataBuild -> CampaignStart")
        self.assertTrue(Path(got["results"][0]["system_log"]).is_file())

    def test_an_early_exit_fails(self):
        os.environ["FAKE_MODE"] = "crash"
        got = self.go(["menu"])
        self.assertEqual(got["results"][0]["status"], "fail")
        self.assertEqual(got["results"][0]["exit_code"], 3)

    def test_an_old_log_does_not_pass_and_the_game_is_stopped(self):
        (self.game / "system.log.txt").write_text("phase DataBuild -> CampaignStart\n")
        old = (self.game / "system.log.txt").stat().st_mtime_ns
        os.utime(self.game / "system.log.txt", ns=(old - 10**10, old - 10**10))
        os.environ["FAKE_MODE"] = "hang"
        got = self.go(["campaign"], timeout=1.0)
        r = got["results"][0]
        self.assertEqual(r["status"], "fail")
        self.assertIn("no campaign marker", r["detail"])

    def test_a_mod_outside_the_game_is_refused(self):
        with self.assertRaises(loadtest.LoadTestError):
            loadtest.plan(self.game, "m2ex", ["menu"], mod=str(self.tmp / "elsewhere"), runner=["wine"])


class Build(Tmp):
    def test_msbuild_sequence(self):
        src = self.tmp / "src"
        (src / "vcpkg").mkdir(parents=True)
        p = engine_build.plan(src, "all", "Fast", method="msbuild")
        targets = [[a for a in s["run"] if a.startswith("/t:") or a == "/m"] for s in p["steps"]]
        self.assertEqual(targets, [["/t:NvTriStrip"], ["/t:BaseClasses"], ["/m"]] * 2)
        self.assertTrue(all(any(a.startswith("/p:VcpkgInstalledDir=") and a.endswith("\\") for a in s["run"])
                            for s in p["steps"]))
        self.assertIn("Nothing was run", actions.engine_build(src, "m2ex", method="msbuild")["note"])


@unittest.skipUnless(HAVE_MAP, "numpy and Pillow aren't installed")
class MapEditor(Tmp):
    def setUp(self):
        super().setUp()
        from tests.studio.fixtures import make_mod
        self.root = make_mod(self.tmp / "mod")
        self.regions = self.root / "data/world/maps/base/map_regions.tga"

    def test_edit_dry_run_then_save_into_twit_history_and_undo(self):
        from twit.studio import cli as map_cli
        before = self.regions.read_bytes()
        ops = [{"tool": "studio_paint", "layer": "regions", "value": "B_Province", "area": {"rect": [5, 5, 6, 6]}}]
        dry = map_cli.edit(self.root, ops)
        self.assertFalse(dry["saved"])
        self.assertEqual(self.regions.read_bytes(), before)
        self.assertIn("data/world/maps/base/map_regions.tga", [c["file"] for c in dry["plan"]["changes"]])
        done = map_cli.edit(self.root, ops, do_save=True)
        self.assertTrue(done["saved"])
        self.assertNotEqual(self.regions.read_bytes(), before)
        hist = actions.history(self.root)["entries"]
        self.assertEqual(len(hist), 1)
        self.assertTrue((self.root / ".twex/history").is_dir())
        actions.undo(self.root, hist[0]["id"])                    # TWIT's own undo takes a map save back
        self.assertEqual(self.regions.read_bytes(), before)
        with self.assertRaises(ValueError):
            map_cli.edit(self.root, [{"tool": "studio_save"}])

    def test_info_render_and_cli(self):
        from twit.studio import cli as map_cli
        info = map_cli.info(self.root)
        self.assertEqual(info["size"], [32, 24])
        self.assertEqual({p["name"] for p in info["provinces"]}, {"A_Province", "B_Province"})
        out = map_cli.render(self.root, self.tmp / "m.png", "regions", scale=2)
        self.assertEqual((out["width"], out["height"]), (64, 48))
        self.assertEqual(cli.main(["map", "info", str(self.root)]), 0)
        self.assertEqual(cli.main(["map", "tools"]), 0)

    def test_twit_mcp_has_the_map_tools(self):
        def call(name, **args):
            r = handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}})
            return r["result"]
        self.assertFalse(call("studio_open", mod=str(self.root)).get("isError"))
        got = call("studio_list_provinces")
        self.assertEqual(json.loads(got["content"][0]["text"])["total"], 2)
        call("studio_paint", layer="regions", value="B_Province", area={"rect": [5, 5, 6, 6]})
        plan = json.loads(call("studio_plan_save")["content"][0]["text"])
        self.assertTrue(plan["changes"])
        call("studio_open", mod=str(self.root), discard=True)


if __name__ == "__main__":
    unittest.main()
