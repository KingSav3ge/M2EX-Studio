"""Medieval II's battle map files, the link to IWTE (with a stand-in for the program), and changing pictures and sounds."""
from __future__ import annotations

import array
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from twex import actions
from twex.battles import iwte, worldfiles as wf

try:
    import numpy as np
    from PIL import Image
    HAVE = True
except ImportError:
    HAVE = False
try:
    import PySide6  # noqa: F401
    HAVE_QT = HAVE
except ImportError:
    HAVE_QT = False


def undo(mod) -> None:
    actions.undo(mod, actions.history(mod)["entries"][0]["id"])


def text(s: str) -> bytes:
    return struct.pack("<I", len(s)) + s.encode()


def desc(name, world, **params) -> bytes:
    b = struct.pack("<I", 22) + wf.MAGIC + bytes((3, 4, 4, 4, 8, 1, 0, 0, 0, 0, 0)) + text(name) + text(params.pop("category", "settlement"))
    b += b"\0\0" + text(world) + b"\0\0" + struct.pack("<I", len(params)) + (b"\0\0" if params else b"")
    return b + b"".join(text(k) + text(v) for k, v in params.items())


def world(stem: str) -> bytes:
    # the byte after a name may be a letter, so only the length says where it ends
    return b"xx" + b"".join(text(stem + e) + b"j\1" for e in (".worldTerrain", ".worldPathfinding", ".animInstances")) + b"wall_a.texture\0"


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        p = mock.patch.dict(os.environ, {"TWEX_CONFIG": str(self.dir / "config")})
        p.start()
        self.addCleanup(p.stop)
        self.mod = self.dir / "mod"
        s = self.mod / "data" / "settlements" / "town"
        s.mkdir(parents=True)
        (self.mod / "data" / "descr_cultures.txt").write_text("culture northern_european\nculture greek\nculture steppe\n", "latin-1")
        (self.mod / "data" / "export_descr_unit.txt").write_text("", "latin-1")
        (self.mod / "data" / "packagedb.txt").write_text(".\\settlements\n", "latin-1")
        self.stem = "settlements/town/town_a"
        (s / "town_a.worldpkgdesc").write_bytes(desc("town_A", self.stem + ".world", culture="northern_european", type="small_town",
                                                     environment="generic"))
        (s / "town_a.world").write_bytes(world(self.stem))
        for e in (".worldcollision", ".worldTerrain", ".worldPathfinding", ".animInstances"):
            (s / ("town_a" + e)).write_bytes(e.encode())
        t = self.mod / "data" / "blockset" / "textures"
        t.mkdir(parents=True)
        (t / "wall_a.texture").write_bytes(b"picture")
        self.town = s


class Files(Case):
    def test_a_complete_set(self):
        r = actions.battles_maps(self.mod, game="m2ex")
        self.assertEqual((r["sets"], r["complete"]), (1, 1))
        self.assertEqual(r["findings"], [])
        self.assertEqual(r["maps"][0]["type"], "small_town")

    def test_what_is_missing_is_named(self):
        (self.town / "town_a.worldTerrain").unlink()
        (self.town / "town_a.worldcollision").unlink()
        (self.mod / "data" / "blockset" / "textures" / "wall_a.texture").unlink()
        r = actions.battles_maps(self.mod, game="m2ex")
        self.assertEqual(r["complete"], 0)
        self.assertEqual(sorted(x.rsplit(".", 1)[-1].lower() for x in r["maps"][0]["missing"]), ["worldcollision", "worldterrain"])
        self.assertEqual(sorted(f["code"] for f in r["findings"]), ["battlemap.part_missing"] * 2 + ["battlemap.texture_missing"])
        got = actions.check(self.mod, only=["battlemap"], game="m2ex")
        self.assertEqual(got["counts"]["error"], 2)

    def test_the_rest_may_be_the_games(self):
        base = self.dir / "game" / "data" / "settlements" / "town"
        base.mkdir(parents=True)
        shutil.move(self.town / "town_a.worldTerrain", base / "town_a.worldTerrain")
        self.assertEqual(actions.battles_maps(self.mod, self.dir / "game", "m2ex")["complete"], 1)

    def test_copies_with_the_old_contents(self):
        d = self.town.parent / "city"
        d.mkdir()
        shutil.copy(self.town / "town_a.worldpkgdesc", d / "city_a.worldpkgdesc")
        shutil.copy(self.town / "town_a.world", d / "city_a.world")
        self.assertEqual(sorted(f["code"] for f in actions.battles_maps(self.mod, game="m2ex")["findings"]),
                         ["battlemap.not_named", "battlemap.same_twice"])

    def test_a_culture_without_maps(self):
        for n, t in enumerate(("village", "large_town", "city", "large_city", "huge_city", "castle")):
            (self.town / f"x{n}.worldpkgdesc").write_bytes(desc(f"x{n}", self.stem + ".world", culture="northern_european", type=t))
        (self.town / "y.worldpkgdesc").write_bytes(desc("y", self.stem + ".world", culture="southern_european", type="city"))
        f = actions.battles_maps(self.mod, game="m2ex")["findings"]
        self.assertEqual([x["code"] for x in f], ["battlemap.culture_without"])
        self.assertIn("steppe", f[0]["message"])

    def test_a_broken_description_and_the_other_game(self):
        (self.town / "bad.worldpkgdesc").write_bytes(desc("a", "b", culture="c")[:-3])
        self.assertIn("battlemap.desc_unreadable", [f["code"] for f in actions.battles_maps(self.mod, game="m2ex")["findings"]])
        with self.assertRaises(ValueError):
            actions.battles_maps(self.mod, game="rex")


    @unittest.skipUnless(HAVE_QT, "PySide6 isn't installed")
    def test_the_window_lists_them(self):
        from PySide6.QtWidgets import QApplication
        from twex.gui.window import MainWindow
        _app = QApplication.instance() or QApplication([])
        w = MainWindow(background=False)
        w.mod.setText(str(self.mod))
        w.game.setCurrentText("m2ex")
        w.do_battle_maps()
        self.assertEqual((w.bmp_table.rowCount(), w.bmp_table.item(0, 4).text()), (1, "yes"))
        w.bmp_table.selectRow(0)
        self.assertEqual(w.iwt_world.text(), self.stem + ".world")
        w.do_iwte_view()
        self.assertIn("github.com/makanyane/IWTE", w.out.toPlainText())
        w.close()


def glb(material="wall_a_dds") -> bytes:
    pts = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0)
    tri = struct.pack("<3H", 0, 1, 2) + b"\0\0"
    j = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
         "nodes": [{"children": [1], "translation": [10, 0, 5]}, {"mesh": 0, "scale": [2, 2, 2]}, ],
         "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 0}]}], "materials": [{"name": material}],
         "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"},
                       {"bufferView": 1, "componentType": 5123, "count": 3, "type": "SCALAR"}],
         "bufferViews": [{"buffer": 0, "byteLength": 36}, {"buffer": 0, "byteOffset": 36, "byteLength": 6}], "buffers": [{"byteLength": 44}]}
    t = json.dumps(j).encode()
    t += b" " * (-len(t) % 4)
    b = pts + tri
    return b"glTF" + struct.pack("<II", 2, 28 + len(t) + len(b)) + struct.pack("<I4s", len(t), b"JSON") + t + struct.pack("<I4s", len(b), b"BIN\0") + b


STAND_IN = '''
import re, sys, time, pathlib
t = open(sys.argv[2], encoding="utf-8").read()
assert sys.argv[1] == "--st" and sys.argv[3] == "--uh"
if pathlib.Path(__file__).with_name("slow").exists():
    time.sleep(30)
get = lambda k: re.search("<" + k + ">\\\\s+\\"?([^\\"\\n]*)", t).group(1)
name = t.strip().splitlines()[-1].replace("\\\\", "/").strip("/")
assert (pathlib.Path(get("mod_directory_in")) / name).is_file()
o = pathlib.Path(get("directory_out")) / (name[:-6] + ".glb")
o.parent.mkdir(parents=True)
o.write_bytes(pathlib.Path(__file__).with_name("x.glb").read_bytes())
'''


class Iwte(Case):
    def setUp(self):
        super().setUp()
        self.tool = self.dir / "IWTE_v26_08_A"
        self.tool.mkdir()
        self.exe = self.tool / "IWTE_v26_08_A.exe"
        self.exe.write_bytes(b"stand-in")
        (self.tool / "run.py").write_text(STAND_IN, "utf-8")
        (self.tool / "x.glb").write_bytes(glb())
        real = subprocess.Popen

        def start(cmd, **k):
            if cmd[0] != str(self.exe.resolve()):
                return real(cmd, **k)
            if "--uh" not in cmd:
                self.opened = cmd
                return None
            return real([sys.executable, "-I", str(self.tool / "run.py"), *cmd[1:]], **k)
        p = mock.patch.object(iwte.subprocess, "Popen", start)
        p.start()
        self.addCleanup(p.stop)

    def test_versions(self):
        for name, ok in (("IWTE_v26_08_A.exe", True), ("IWTE_v25_02_beta_2.exe", True), ("IWTE_v25_02_A.exe", True),
                         ("IWTE_v25_02_beta_1.exe", False), ("IWTE_v24_06_C.exe", False)):
            self.assertEqual(iwte.version(Path("x") / name) >= iwte.FIRST, ok, name)
        self.assertIsNone(iwte.version("tools/iwte.exe"))

    def test_without_it_and_with_an_old_one(self):
        s = actions.iwte_status()
        self.assertFalse(s["ready"])
        self.assertIn("makanyane", " ".join(s["pages"]))
        with self.assertRaises(ValueError):
            actions.iwte_open(self.mod, self.stem + ".world", game="m2ex")
        old = self.dir / "IWTE_v24_01_A.exe"
        old.write_bytes(b"")
        self.assertIn("too old", actions.iwte_status(old)["next"])
        self.assertTrue(actions.iwte_status(self.tool)["ready"])           # its folder does
        self.assertIsNone(actions.iwte_status("none")["exe"])

    @unittest.skipUnless(HAVE, "NumPy and Pillow aren't installed")
    def test_view(self):
        actions.iwte_status(self.exe)
        before = {p: p.read_bytes() for p in self.mod.rglob("*") if p.is_file()}
        r = actions.iwte_view(self.mod, "data/" + self.stem + ".world", self.dir / "a.png", width=64, height=64, game="m2ex")
        self.assertEqual((r["triangles"], r["size"], r["missing_files"]), (1, [2.0, 2.0, 0.0], []))
        self.assertTrue((self.dir / "a.png").is_file())
        self.assertEqual({p: p.read_bytes() for p in self.mod.rglob("*") if p.is_file()}, before)
        self.assertEqual(list(iwte.work_dir().iterdir()), [])
        (self.tool / "slow").write_text("")
        with self.assertRaisesRegex(ValueError, "longer than"):
            actions.iwte_view(self.mod, self.stem + ".world", seconds=0.5, game="m2ex")
        self.assertEqual(list(iwte.work_dir().iterdir()), [])

    def test_open_and_bring_back(self):
        actions.iwte_status(self.exe)
        w = self.stem + ".world"
        self.assertNotIn("copied", actions.iwte_open(self.mod, w, game="m2ex"))
        at = Path(actions.iwte_open(self.mod, w, game="m2ex", do_save=True)["folder"])
        task = Path(self.opened[2]).read_text("utf-8")
        self.assertIn("open_world_files", task)
        self.assertEqual(task.count("full_path_in"), 3)
        self.assertEqual(actions.iwte_bring(self.mod, game="m2ex")["changes"], [])
        (at / "data" / w).write_bytes(world(self.stem) + b"new")
        (at / "data" / self.stem).with_name("town_new.worldcollision").write_bytes(b"other name")
        self.assertEqual(len(actions.iwte_works()["works"][0]["changed"]), 2)
        old = (self.town / "town_a.world").read_bytes()
        actions.iwte_bring(self.mod, game="m2ex")
        self.assertEqual((self.town / "town_a.world").read_bytes(), old)
        r = actions.iwte_bring(self.mod, game="m2ex", do_save=True)
        self.assertEqual((self.town / "town_a.world").read_bytes(), world(self.stem) + b"new")
        self.assertEqual((self.town / "town_a.worldcollision").read_bytes(), b"other name")
        self.assertTrue(r["saved"])
        undo(self.mod)
        self.assertEqual((self.town / "town_a.world").read_bytes(), old)

    def test_only_its_own_folders_and_mod(self):
        actions.iwte_status(self.exe)
        at = actions.iwte_open(self.mod, self.stem + ".world", game="m2ex", do_save=True)["folder"]
        other = self.dir / "other"
        shutil.copytree(self.mod, other)
        with self.assertRaises(ValueError):
            actions.iwte_bring(other, at, game="m2ex")
        with self.assertRaises(ValueError):
            actions.iwte_bring(self.mod, self.dir, game="m2ex")
        with self.assertRaises(ValueError):
            actions.iwte_open(self.mod, "../x.world", game="m2ex")


@unittest.skipUnless(HAVE, "NumPy and Pillow aren't installed")
class Pictures(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.ui = self.dir / "mod" / "data" / "ui"
        self.ui.mkdir(parents=True)
        a = np.zeros((32, 64, 4), np.uint8)
        a[:, :32], a[:, 32:] = (160, 16, 16, 255), (90, 90, 90, 255)
        a[:4, :, 3] = 0
        self.pic = a
        Image.fromarray(a).save(self.ui / "a.tga")

    def open(self, p):
        return np.asarray(Image.open(p).convert("RGBA")).astype(int)

    def test_resize_in_place_with_undo(self):
        old = (self.ui / "a.tga").read_bytes()
        actions.texture_change(self.ui / "a.tga", width=128)
        self.assertEqual((self.ui / "a.tga").read_bytes(), old)
        r = actions.texture_change(self.ui / "a.tga", width=128, do_save=True)
        self.assertEqual(r["pictures"][0]["size"], "128x64")
        self.assertEqual(self.open(self.ui / "a.tga").shape, (64, 128, 4))
        undo(self.dir / "mod")
        self.assertEqual((self.ui / "a.tga").read_bytes(), old)

    def test_fit(self):
        for fit in ("crop", "pad"):
            actions.texture_change(self.ui / "a.tga", self.ui / f"{fit}.png", width=32, height=32, fit=fit, do_save=True)
        self.assertEqual(self.open(self.ui / "pad.png")[2, 16, 3], 0)
        self.assertEqual(self.open(self.ui / "crop.png")[20, 2, 0], 160)

    def test_colours(self):
        actions.texture_change(self.ui / "a.tga", self.ui / "b.png", swap="#A01010 #1030A0", do_save=True)
        b = self.open(self.ui / "b.png")
        self.assertGreater(b[20, 5, 2], b[20, 5, 0] + 40)
        self.assertEqual(list(b[20, 50, :3]), [90, 90, 90])
        self.assertEqual(b[1, 5, 3], 0)
        actions.texture_change(self.ui / "a.tga", self.ui / "c.png", saturation=0, do_save=True)
        c = self.open(self.ui / "c.png")[20, 5]
        self.assertLessEqual(max(c[:3]) - min(c[:3]), 1)
        actions.texture_change(self.ui / "a.tga", self.ui / "d.png", hue=360, do_save=True)
        self.assertLessEqual(np.abs(self.open(self.ui / "d.png") - self.pic.astype(int)).max(), 1)

    def test_convert_a_folder(self):
        actions.texture_change(self.ui, to="texture", do_save=True)
        i = actions.texture_info(self.ui / "a.texture")
        self.assertEqual((i["picture"]["width"], i["picture"]["mipmaps"], i["problems"]), (64, 7, []))
        actions.texture_change(self.ui / "a.texture", self.ui / "back.png", do_save=True)
        self.assertLess(np.abs(self.open(self.ui / "back.png")[8:, :, :3] - self.pic[8:, :, :3]).max(), 12)
        actions.texture_change(self.ui / "a.tga", self.ui / "p.dds", width=30, height=17, kind="plain", do_save=True)
        self.assertEqual(self.open(self.ui / "p.dds").shape, (17, 30, 4))

    def test_nothing_asked(self):
        for k in ({}, {"tint": "red"}, {"width": 99999}, {"to": "gif"}):
            with self.assertRaises(ValueError):
                actions.texture_change(self.ui / "a.tga", **k)


def wav(samples, rate=1000, extra=b"") -> bytes:
    d = array.array("h", samples).tobytes()
    b = b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16) + extra + b"data" + struct.pack("<I", len(d)) + d
    return b"RIFF" + struct.pack("<I", 4 + len(b)) + b"WAVE" + b


class Sounds(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = self.dir / "mod" / "data" / "sounds"
        self.s.mkdir(parents=True)

    def samples(self, p):
        b = p.read_bytes()
        self.assertEqual(struct.unpack_from("<I", b, 4)[0], len(b) - 8)
        return array.array("h", b[b.index(b"data") + 8:])

    def test_wav(self):
        p = self.s / "a.wav"
        p.write_bytes(wav(range(3000), extra=b"LIST" + struct.pack("<I", 3) + b"abc\0"))
        self.assertEqual(actions.sound_trim(p)["seconds"], 3.0)
        actions.sound_trim(p, 1, 2)
        self.assertEqual(len(self.samples(p)), 3000)
        r = actions.sound_trim(p, 1, -0.5, do_save=True)
        self.assertEqual(r["seconds_now"], 1.5)
        self.assertEqual(list(self.samples(p)), list(range(1000, 2500)))
        undo(self.dir / "mod")
        self.assertEqual(len(self.samples(p)), 3000)

    def test_fades(self):
        p = self.s / "a.wav"
        p.write_bytes(wav([1000] * 1000))
        actions.sound_trim(p, fade_in=0.1, fade_out=0.2, out=self.s / "b.wav", do_save=True)
        b = self.samples(self.s / "b.wav")
        self.assertEqual((b[0], b[50], b[500], b[-1]), (0, 500, 1000, 0))

    def test_adpcm_keeps_whole_blocks(self):
        d = bytes(range(256)) * 10                                     # 10 blocks of 256: 505 samples each
        b = b"fmt " + struct.pack("<IHHIIHHHH", 20, 0x11, 1, 5050, 2560, 256, 4, 2, 505) + b"fact" + struct.pack("<II", 4, 5000)
        b += b"data" + struct.pack("<I", len(d)) + d
        p = self.s / "a.wav"
        p.write_bytes(b"RIFF" + struct.pack("<I", 4 + len(b)) + b"WAVE" + b)
        r = actions.sound_trim(p, 0.2, 0.52, do_save=True)
        self.assertEqual(r["seconds_now"], 0.3)
        with self.assertRaises(ValueError):
            actions.sound_trim(p, fade_in=0.1)

    def test_mp3(self):
        frame = bytes((0xFF, 0xFB, 0x90, 0xC0)) + bytes(413)              # 128 kbit/s, 44100: 417 bytes, 1152 samples
        info = frame[:36] + b"Info" + frame[40:]
        p = self.s / "a.mp3"
        p.write_bytes(b"ID3\3\0\0\0\0\0\5tags!" + info + frame * 100 + b"TAG" + bytes(125))
        self.assertAlmostEqual(actions.sound_trim(p)["seconds"], 100 * 1152 / 44100, 2)
        actions.sound_trim(p, 1, 2, do_save=True)
        self.assertEqual(p.read_bytes(), frame * (77 - 38))

    def test_wrong_times(self):
        p = self.s / "a.wav"
        p.write_bytes(wav(range(100)))
        for a in ((1, 2), (-1, 1), (0.05, 0.02)):
            with self.assertRaises(ValueError):
                actions.sound_trim(p, *a)


if __name__ == "__main__":
    unittest.main()
