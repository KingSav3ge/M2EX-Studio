"""1.1.0's gap work: sounds, textures, languages, battles, saves, releases, settings, crash dumps, the engine's
files and tools, mods built on mods. Every file is written by the tests."""
import codecs
from pathlib import Path
import struct
import tempfile
import unittest
import zipfile

from twit import actions, cli, dump, saves
from twit.mod import Mod
from twit.sound import descr as sdescr, pack as spack
from twit.texture import fmt as tfmt
from twit.lang import strings as lstr
from twit.battles import categories as bcat
from twit.settings import cfg as scfg
from . import fixtures


def dds(w=256, h=256, mips=9, cc=b"DXT5"):
    head = bytearray(128)
    head[0:4] = b"DDS "
    struct.pack_into("<7I", head, 4, 124, 0x1 | 0x2 | 0x4 | 0x1000 | (0x20000 if mips > 1 else 0), h, w, 0, 0, mips)
    struct.pack_into("<II4s", head, 76, 32, 4, cc)
    return bytes(head) + bytes(64)


def wav(n=100):
    fmt = struct.pack("<HHIIHH", 1, 1, 22050, 44100, 2, 16)
    data = bytes(n)
    body = b"WAVE" + b"fmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(data)) + data
    return b"RIFF" + struct.pack("<I", len(body)) + body


def utf16(text):
    return codecs.BOM_UTF16_LE + text.replace("\n", "\r\n").encode("utf-16-le")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.mod = fixtures.make_m2ex_mod(self.root / "mymod")
        self.data = self.mod / "data"

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, rel, data):
        p = self.mod / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data if isinstance(data, bytes) else data.encode("latin-1"))
        return p

    def codes(self, only):
        return [f["code"] for f in actions.check(str(self.mod), only=[only])["findings"]]


class Sounds(Base):
    def test_pack_round_trip_and_route(self):
        idx, dat = spack.build([("data/sounds/SFX/a.wav", wav()), ("data/sounds/SFX/b.wav", wav(10))], "m2ex",
                               ["data/sounds/SFX/b.wav"])
        self.put("data/sounds/SFX.idx", idx)
        self.put("data/sounds/SFX.dat", dat)
        p = spack.read(self.data / "sounds" / "SFX.idx")
        self.assertTrue(p.loads("m2ex"))
        self.assertEqual([s.path for s in p.samples], ["data/sounds/SFX/b.wav", "data/sounds/SFX/a.wav"])
        self.assertEqual((p.samples[0].rate, p.samples[0].bits, p.samples[0].channels, p.samples[0].fmt),
                         (22050, 16, 1, 1))
        self.assertEqual(p.required, 1)
        self.assertEqual(spack.sample_bytes(p, p.samples[1]), wav())
        self.assertFalse(spack.read(self.data / "sounds" / "SFX.idx").loads("rex"))
        out = actions.sound_pack_extract(str(self.data / "sounds" / "SFX.idx"), str(self.root / "out"), do_save=True)
        self.assertTrue(out["saved"])
        self.assertEqual((self.root / "out" / "data/sounds/SFX/a.wav").read_bytes(), wav())

    def test_descr_sounds_samples_includes_and_route(self):
        self.put("data/descr_sounds.txt", "DEFAULT: 3D mindist 1\r\nfolder data/sounds/SFX\r\n"
                 "event click\r\n  a\r\n  missing.wav\r\nend\r\ninclude descr_sounds_more.txt\r\n"
                 "source nowhere.txt\r\n")
        self.put("data/descr_sounds_more.txt", "event music_x\r\n folder data/sounds/music\r\n track.mp3\r\nend\r\n"
                 "bogus_word 3\r\n")
        self.put("data/sounds/SFX/a.wav", wav())
        db = sdescr.read(lambda n: Mod(self.mod).find(n))
        self.assertEqual([s.path for s in db.samples()], ["data/sounds/SFX/a.wav", "data/sounds/SFX/missing.wav",
                                                          "data/sounds/music/track.mp3"])
        codes = {c for c, *_ in db.issues}
        self.assertIn("sound.parser_broken", codes)
        ov = actions.sound_overview(str(self.mod))
        self.assertEqual(ov["route"], "text")
        ev = actions.sound_event(str(self.mod), "click")
        self.assertEqual([x["from"] for x in ev["definitions"][0]["samples"]], ["loose", "MISSING"])
        found = self.codes("sound")
        self.assertIn("sound.sample_missing", found)
        # an events pack with a refused version, and one that is read and hides the text
        head = b"EVT.PACK\0\0\0\0" + struct.pack("<II", 75, 1)
        self.put("data/sounds/events.idx", head)
        self.put("data/sounds/events.dat", head)
        self.assertIn("sound.events_pack_refused", self.codes("sound"))
        head = b"EVT.PACK\0\0\0\0" + struct.pack("<II", 76, 1)
        self.put("data/sounds/events.idx", head)
        self.put("data/sounds/events.dat", head)
        self.assertEqual(actions.sound_overview(str(self.mod))["route"], "pack")
        self.assertIn("sound.text_not_read", self.codes("sound"))

    def test_pack_build_and_voicelines(self):
        self.put("data/sounds/Voice/x/hello.wav", wav())
        r = actions.sound_pack_build(str(self.mod), "Voice", do_save=True)
        self.assertTrue(r["saved"])
        self.assertTrue((self.data / "sounds" / "Voice.idx").is_file())
        self.put("data/unit_campaign_voicelines.txt", "Feudal Knights = knights\r\nNobody = knights\r\nbad line\r\n")
        self.put("data/script/voices.nut", 'campaignVoice.defineSet("knights", ["a"]);\n')
        v = actions.sound_voicelines(str(self.mod))
        self.assertEqual(v["sets_defined"], ["knights"])
        c = self.codes("sound")
        self.assertIn("sound.voiceline_bad", c)
        self.assertIn("sound.voiceline_unit", c)


class Textures(Base):
    def test_wrap_unwrap_and_problems(self):
        d = dds()
        t = tfmt.wrap(d)
        self.assertEqual(len(t), 48 + len(d))
        r = tfmt.read(t)
        self.assertEqual((r.extension, r.picture.width, r.picture.format, r.picture.mipmaps), ("dds", 256, "DXT5", 9))
        self.assertEqual(r.problems, [])
        self.assertEqual(tfmt.unwrap(t), d)
        self.assertTrue(any("multiple of 4" in p for p in tfmt.read(tfmt.wrap(dds(250, 250, 1))).problems))
        self.assertTrue(r.flags & tfmt.BLENDED_ALPHA)
        self.assertTrue(tfmt.read(tfmt.wrap(dds(cc=b"DXT1"))).flags & tfmt.NO_ALPHA)
        with self.assertRaises(tfmt.TextureError):
            tfmt.read(d)

    def test_convert_folder_and_model_check(self):
        self.put("data/unit_models/x/textures/a.dds", dds())
        self.put("data/unit_models/x/textures/b.tga.dds", dds(250, 250, 1))
        r = actions.texture_to_texture(str(self.data / "unit_models"), do_save=True)
        self.assertEqual(r["converted"], 2)
        self.assertTrue((self.data / "unit_models/x/textures/b.texture").is_file())
        back = actions.texture_to_dds(str(self.data / "unit_models/x/textures/a.texture"),
                                      out=str(self.root / "o"), root=str(self.root), do_save=True)
        self.assertTrue(back["saved"])
        self.assertEqual((self.root / "o" / "a.dds").read_bytes(), dds())
        self.put("data/descr_model_battle.txt", "type x\r\ntexture england, unit_models/x/textures/b.texture, "
                 "unit_models/x/textures/c.texture\r\n")
        self.put("data/unit_models/x/textures/c.dds", dds())
        c = self.codes("texture")
        self.assertIn("texture.problem", c)
        self.assertIn("texture.dds_not_texture", c)
        self.assertEqual(actions.texture_scan(str(self.data))["files"], 5)


class Languages(Base):
    def test_compare_export_import(self):
        self.put("data/text/names.txt", utf16("¬ names\n{A}Alpha\n{B}Beta %d\n{C}\n{D}Delta"))
        self.put("data/text/french/names.txt", utf16("{A}Alpha\n{B}Bêta\n{X}extra"))
        f = lstr.parse(self.data / "text/names.txt")
        self.assertEqual([e.key for e in f.entries], ["A", "B", "D"])
        self.assertEqual(f.empty[0][0], "C")
        ov = actions.lang_overview(str(self.mod))
        self.assertEqual(ov["languages"][0]["language"], "french")
        cmp_ = actions.lang_compare(str(self.mod), "french")["files"][0]
        self.assertEqual(cmp_["missing"], ["D"])
        self.assertEqual(cmp_["extra"], ["X"])
        self.assertEqual(cmp_["placeholders_differ"][0]["key"], "B")
        c = self.codes("lang")
        self.assertIn("lang.no_text", c)
        self.assertIn("lang.placeholders", c)
        sheet = self.root / "fr.csv"
        actions.lang_export(str(self.mod), "french", str(sheet), only_missing=True, do_save=True)
        text = sheet.read_text(encoding="utf-8-sig").replace("names.txt,D,Delta,", "names.txt,D,Delta,Delta FR")
        sheet.write_text(text, encoding="utf-8-sig")
        r = actions.lang_import(str(self.mod), "french", str(sheet), do_save=True)
        self.assertEqual(r["added"], 1)
        f2 = lstr.parse(self.data / "text/french/names.txt")
        self.assertEqual(f2.keys()["D"].text, "Delta FR")
        self.assertTrue((self.data / "text/french/names.txt").read_bytes().startswith(codecs.BOM_UTF16_LE))


class Battles(Base):
    CATS = ("first\r\n{\r\n\tlabel L\r\n\tunit Feudal Knights\r\n\tlimit 2\r\n\t{\r\n\t\tunit Nobody\r\n\t}\r\n"
            "\tbattle_setup\r\n\t{\r\n\t\tmax_money 5000 shared_budget\r\n\t}\r\n}\r\n"
            "second thing\r\n{\r\n}\r\n")

    def test_categories_read_check_edit(self):
        cf = bcat.parse(self.CATS)
        self.assertEqual([c.name for c in cf.categories], ["first"])
        self.assertIn("one word", cf.errors[0][1])
        self.put("data/descr_custom_battle_categories.txt", self.CATS.split("second")[0])
        r = actions.battles_categories(str(self.mod))
        self.assertEqual(r["categories"][0]["battle_setup"], {"max_money": "5000 shared_budget"})
        self.assertIn("battles.category_unit", self.codes("battles"))
        e = actions.battles_categories_edit(str(self.mod), [
            {"op": "add_category", "name": "no_knights", "label": "NK", "units": ["Feudal Knights"], "inverse": True},
            {"op": "set_setup", "category": "first", "key": "max_exp", "value": 3},
            {"op": "remove_unit", "category": "first", "unit": "Feudal Knights"}], do_save=True)
        self.assertTrue(e["saved"])
        cf = bcat.parse((self.data / "descr_custom_battle_categories.txt").read_text("latin-1"))
        self.assertEqual([c.name for c in cf.categories], ["first", "no_knights"])
        self.assertEqual(cf.categories[0].setup["max_exp"], "3")
        with self.assertRaises(ValueError):
            actions.battles_categories_edit(str(self.mod), [{"op": "set_setup", "category": "first", "key": "max_exp",
                                                             "value": 99}])

    def test_historic_battle(self):
        self.put("data/world/maps/battle/historical/hastings/descr_battle.txt",
                 "battle\thastings\tplayable\r\nfaction england\r\narmy\r\nunit\t\tFeudal Knights\texp 1 armour 0 "
                 "weapon_lvl 0\r\nunit\t\tNo Such Unit\texp 1 armour 0 weapon_lvl 0\r\n")
        b = actions.battles_list(str(self.mod))
        self.assertEqual(b["battles"][0]["folder"], "historical/hastings")
        self.assertIn("battles.unit_unknown", self.codes("battles"))


class Saves(Base):
    def test_header(self):
        p = self.root / "saves" / "a.sav"
        p.parent.mkdir()
        saves.write_test_header(p, "mods/mymod/data")
        saves.write_test_header(self.root / "saves" / "b.sav", "data", complete=False, version=12)
        h = actions.saves_info(str(p))
        self.assertEqual((h["mod"], h["campaign"], h["complete"], h["this_build_loads_it"]),
                         ("mods/mymod", "imperial_campaign", True, True))
        lst = actions.saves_list(str(self.root / "saves"))
        self.assertEqual(lst["half_written"], ["b.sav"])
        self.assertEqual(lst["refused"], ["b.sav"])


class Release(Base):
    def test_diff_hotfix_package_verify(self):
        old = self.root / "v1" / "mymod"
        import shutil
        shutil.copytree(self.mod, old)
        self.put("data/text/new.txt", "x")
        edu = (self.data / "export_descr_unit.txt").read_text("latin-1")
        (self.data / "export_descr_unit.txt").write_text(edu.replace("soldier", "soldier ", 1), "latin-1")
        d = actions.release_diff(str(old), str(self.mod))
        self.assertFalse(d["needs_new_campaign"], d)
        strat = self.data / "world/maps/campaign/imperial_campaign/descr_strat.txt"
        strat.write_bytes(strat.read_bytes() + b"\r\n")
        d = actions.release_diff(str(old), str(self.mod))
        self.assertTrue(d["needs_new_campaign"])
        # a unit removed means a new campaign
        lines = edu.split("\r\n")
        cut = "\r\n".join(lines[:lines.index(next(x for x in lines if x.startswith("type") and "Sergeant" in x))])
        (self.data / "export_descr_unit.txt").write_text(cut, "latin-1")
        rows = {r["file"]: r for r in actions.release_diff(str(old), str(self.mod))["files"]}
        self.assertEqual(rows["data/export_descr_unit.txt"]["verdict"], "new_campaign")
        out = self.root / "hotfix.zip"
        r = actions.release_hotfix(str(old), str(self.mod), str(out), only="save_ok", do_save=True)
        names = zipfile.ZipFile(out).namelist()
        self.assertIn("mymod/data/text/new.txt", names)
        self.assertNotIn("mymod/data/export_descr_unit.txt", names)
        self.assertIn("data/export_descr_unit.txt", r["held_back"])
        (self.mod / ".twex").mkdir(exist_ok=True)
        (self.mod / ".twex" / "junk").write_text("x")
        pk = self.root / "rel.zip"
        actions.release_package(str(self.mod), str(pk), do_save=True)
        names = zipfile.ZipFile(pk).namelist()
        self.assertIn("mymod/twit-manifest.json", names)
        self.assertFalse(any(".twex/" in n for n in names))
        actions.release_manifest(str(self.mod), do_save=True)
        self.assertTrue(actions.release_verify(str(self.mod))["ok"])
        (self.data / "text/new.txt").write_text("changed")
        self.assertEqual(actions.release_verify(str(self.mod))["changed"], ["data/text/new.txt"])


class Settings(Base):
    def test_cfg_findings_set_preset(self):
        game = self.root / "game"
        (game / "mods").mkdir(parents=True)
        mod = game / "mods" / "mymod"
        self.mod.rename(mod)
        self.mod = mod
        cfg = self.put("mymod.cfg", "[features]\r\nmod = mods/mymod\r\n[video]\r\nwindowed = maybe\r\n"
                       "gamma = 90 ; brighter\r\n[log]\r\nto = logs/x.txt\r\nlevel = script_err trace\r\n"
                       "level = no_such_channel info\r\n[nothing]\r\nthere = 1\r\njunk line\r\n"
                       "i_like_crashing_my_game = true\r\n")
        f = scfg.parse(cfg.read_text())
        codes = [c for c, *_ in scfg.findings(f, "m2ex", game)]
        for want in ("cfg.bad_value", "cfg.semicolon", "cfg.log_to_ignored", "cfg.trace", "cfg.log_channel",
                     "cfg.unknown", "cfg.no_equals"):
            self.assertIn(want, codes)
        self.assertIn("cfg.unknown", self.codes("cfg"))
        r = actions.cfg_set(str(cfg), {"video.windowed": "true", "video.borderless_window": "1"}, do_save=True)
        self.assertTrue(r["saved"])
        vals = scfg.parse(cfg.read_text()).values()
        self.assertEqual((vals["video.windowed"], vals["video.borderless_window"]), ("true", "1"))
        with self.assertRaises(ValueError):
            actions.cfg_set(str(cfg), {"video.gamma": "bright"})
        actions.cfg_preset(str(cfg), "sounds", do_save=True)
        levels = [l.value for l in scfg.parse(cfg.read_text()).lines if l.key == "log.level"]
        self.assertIn("data_sound debug", levels)
        actions.cfg_preset(str(cfg), "quiet", do_save=True)
        levels = [l.value for l in scfg.parse(cfg.read_text()).lines if l.key == "log.level"]
        self.assertEqual(levels, ["* error"])
        self.assertGreater(actions.cfg_options("log.")["matching"], 3)
        new = actions.cfg_new(str(mod))
        self.assertEqual(new["plan"]["changes"], [])         # mymod.cfg is there already and the same name


class CrashDumps(Base):
    def test_dump(self):
        p = self.root / "r.dmp"
        dump.write_test_dump(p)
        d = actions.crash_dump(str(p))
        self.assertEqual((d["exception"]["module"], d["exception"]["offset"]), ("M2EX.exe", "0x123456"))
        self.assertIn("null", d["summary"][-1])
        with self.assertRaises(dump.DumpError):
            dump.read(self.root / "r.dmp.txt" if (self.root / "r.dmp.txt").write_text("x") else p)


class EngineFiles(Base):
    def test_catalogue_and_mod(self):
        cat = actions.files_catalogue("m2ex", "descr_sounds")
        self.assertGreater(cat["count"], 10)
        self.put("data/descr_sm_faction.txt", "x")
        self.put("data/descr_settlement_plan.txt", "plan x\r\n  world data/settlements/x/y.world\r\n")
        r = actions.files_mod(str(self.mod))
        self.assertEqual(r["not_read_by_the_engine"][0]["did_you_mean"], "descr_sm_factions.txt")
        self.assertIn("files.not_read", self.codes("files"))
        refs = actions.files_refs(str(self.mod))
        self.assertEqual(refs["missing"][0]["path"], "data/settlements/x/y.world")

    def test_tools(self):
        game = self.root / "g"
        game.mkdir()
        (game / "M2EX.exe").write_bytes(b"")
        r = actions.tools_run(str(game), "campaign_editor", "custom/mymap", mod="mymod")
        self.assertEqual(r["command"][1:], ["--features.mod=mods/mymod", "--editor.campaign=custom/mymap"])
        self.assertFalse(r["started"])
        with self.assertRaises(ValueError):
            actions.tools_run(str(game), "ui_unpack")
        self.assertTrue(any(t["name"] == "ui_pack" for t in actions.tools_list()["tools"]))
        rx = actions.tools_run(str(game), "ui_unpack", "out", game="rex")
        self.assertIn("-ui-unpack:out", rx["command"])


class ModChain(unittest.TestCase):
    def test_parent_mod_files_are_found(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t) / "game" / "mods"
            parent = fixtures.make_m2ex_mod(root / "americas")
            child = root / "americas" / "my_mod"
            (child / "data").mkdir(parents=True)
            (child / "data" / "descr_x.txt").write_text("x")
            m = Mod(child)
            self.assertEqual(m.parent_mods, [parent.resolve()])
            p = m.find("export_descr_unit.txt")
            self.assertIsNotNone(p)
            self.assertTrue(m.rel(p).startswith("(parent mod americas) data/"))
            self.assertEqual(m.data_rel(p), "data/export_descr_unit.txt")


class CommandLine(Base):
    def test_cli_runs(self):
        p = self.root / "a.sav"
        saves.write_test_header(p)
        self.assertEqual(cli.main(["saves", "info", str(p)]), 0)
        self.assertEqual(cli.main(["--text", "files", "catalogue", "descr_ex", "--game", "m2ex"]), 0)
        self.assertEqual(cli.main(["sound", "overview", str(self.mod)]), 0)
        self.assertEqual(cli.main(["cfg", "presets"]), 0)
