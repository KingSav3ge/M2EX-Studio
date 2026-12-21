"""The browser edition: its Python side under ordinary Python, and its build.
The page itself needs a browser; web/README.md says how to try it.

Ported from M2EX Studio's claude/web-edition branch (6768d56): the engine is
now twex.studio."""
import gc
import io
import json
import subprocess
import sys
import tempfile
import unittest
import weakref
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(REPO / "src"), str(REPO / "web"), str(HERE)]

import bridge  # noqa: E402
import build  # noqa: E402
from fixtures import A_RGB, SEA_RGB, add_mod_data, make_mod  # noqa: E402
from twex.studio.edit.mapdoc import StudioError  # noqa: E402


def listing(folder: Path, top: str = "MyMod"):
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    return files, [f"{top}/{p.relative_to(folder).as_posix()}" for p in files]


def load(src: Path, dest: Path, respell=lambda p: p) -> bridge.Web:
    """What worker.js does with a chosen folder."""
    files, paths = listing(src)
    plan = bridge.sort_files([respell(p) for p in paths])
    web = bridge.Web(str(dest / plan["name"]))
    for i, rel in plan["read"]:
        Path(web.place(rel)).write_bytes(files[i].read_bytes())
    web.name_only(plan["named"])
    web.open()
    return web


class WebTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = Path(t.name)
        self.mod = add_mod_data(make_mod(self.tmp / "src"))

    def blacken(self):
        """Pure-black heights on land: something Check map can fix."""
        p = self.mod / "data/world/maps/base/map_heights.tga"
        im = np.asarray(Image.open(p).convert("RGB")).copy()
        im[11, 11] = 0
        Image.fromarray(im).save(p, compression="tga_rle")

    def call(self, web, action, **args):
        return json.loads(bridge.call(web, action, json.dumps(args)))

    def test_mod_or_data_folder_may_be_chosen(self):
        a = bridge.sort_files(["My/data/world/maps/base/map_regions.tga", "My/readme.txt"])
        b = bridge.sort_files(["data/world/maps/base/map_regions.tga"])
        for got in (a, b):
            self.assertEqual(got["read"], [[0, "data/world/maps/base/map_regions.tga"]])
            self.assertEqual(got["named"], [])
        self.assertEqual((a["name"], b["name"]), ("My", "mod"))

    def test_wrong_folder_is_refused(self):
        with self.assertRaisesRegex(StudioError, "map_regions.tga"):
            bridge.sort_files(["Pictures/a.png"])
        with self.assertRaisesRegex(StudioError, "holds 2 mods"):
            bridge.sort_files([f"mods/{m}/data/world/maps/base/map_regions.tga" for m in "ab"])

    def test_backups_inside_the_mod_are_not_the_mod(self):
        mark = "data/world/maps/base/map_regions.tga"
        got = bridge.sort_files([f"M/.m2ex-studio/history/0001/before/{mark}", f"M/{mark}", f"M/backups/old/{mark}"])
        self.assertEqual((got["name"], got["read"], got["named"]), ("M", [[1, mark]], []))

    def test_only_needed_files_are_read(self):
        got = bridge.sort_files(["M/data/world/maps/base/map_regions.tga", "M/data/ui/units/x.tga",
                                 "M/data/world/maps/base/map.rwm", "M/packs/a.pack", "M/data/descr_x.TXT"])
        self.assertEqual([r for _, r in got["read"]], ["data/world/maps/base/map_regions.tga", "data/descr_x.TXT"])
        self.assertEqual(got["named"], ["data/ui/units/x.tga", "data/world/maps/base/map.rwm"])
        self.assertTrue(got["packs"])

    def test_paths_stay_inside(self):
        with self.assertRaises(StudioError):
            bridge.Web(str(self.tmp / "x")).place("data/../../evil.txt")

    def test_images_are_rgba(self):
        web = load(self.mod, self.tmp / "web")
        px = np.frombuffer(web.base_image("regions"), np.uint8).reshape(24, 32, 4)
        self.assertEqual(tuple(px[8, 2]), A_RGB + (255,))
        self.assertEqual(tuple(px[23, 2]), SEA_RGB + (255,))
        self.assertEqual(len(web.overlay_image(True, True, True)), 24 * 32 * 4)
        box, outline = web.outline("A_Province")
        self.assertEqual(len(outline), box["w"] * box["h"] * 4)
        self.assertIsNone(web.outline("nowhere"))

    def test_looking_matches_the_studio(self):
        from twex.studio.mcp.session import Session
        web, s = load(self.mod, self.tmp / "web"), Session()
        s.open(str(self.mod))
        self.assertEqual(self.call(web, "inspect", x=3, y=3, view="political")["rows"], s.inspect_tile(3, 3)["rows"])
        self.assertEqual(self.call(web, "provinces"), json.loads(json.dumps(s.provinces())))
        self.assertEqual(self.call(web, "province", name="B_Province")["record"],
                         json.loads(json.dumps(s.province("B_Province")["record"])))
        self.assertEqual(self.call(web, "check")["findings"], json.loads(json.dumps(s.check(limit=10000)))["findings"])

    def test_windows_spelling_is_read_and_given_back(self):
        self.blacken()
        web = load(self.mod, self.tmp / "web", lambda p: p.replace("/data/world", "/Data/World")
                   .replace("map_heights.tga", "Map_Heights.TGA").replace("descr_strat", "Descr_Strat"))
        self.assertEqual(web.status()["campaigns"], ["imperial_campaign"])
        self.call(web, "fix", code="heights_black")
        self.assertIn("data/World/maps/base/Map_Heights.TGA", [c["file"] for c in self.call(web, "changes")["changes"]])
        self.assertEqual(web.original_name("data/world/maps/base/new.txt"), "data/World/maps/base/new.txt")

    def test_download_is_what_the_studio_would_save(self):
        from twex.studio.mcp.session import Session
        self.blacken()
        web = load(self.mod, self.tmp / "web")
        with self.assertRaisesRegex(StudioError, "nothing to download"):
            web.download()
        self.call(web, "fix", code="heights_black")
        rel = "data/world/maps/base/map_heights.tga"
        before = (self.mod / rel).read_bytes()
        with zipfile.ZipFile(io.BytesIO(web.download())) as z:
            self.assertEqual(sorted(z.namelist()), ["READ ME FIRST.txt", f"changed/{rel}", f"originals/{rel}"])
            changed, original = z.read(f"changed/{rel}"), z.read(f"originals/{rel}")
            self.assertIn("DELETE   data/world/maps/base/map.rwm", z.read("READ ME FIRST.txt").decode())
        self.assertEqual(original, before)
        self.assertEqual((self.mod / rel).read_bytes(), before)
        s = Session()
        s.open(str(self.mod))
        s.fix("heights_black")
        s.save("same fix")
        self.assertEqual(changed, (self.mod / rel).read_bytes())
        self.assertTrue(self.call(web, "status")["unsaved"])
        self.call(web, "undo")
        self.assertEqual(self.call(web, "changes")["changes"], [])
        self.call(web, "redo")
        self.assertFalse(self.call(web, "discard")["unsaved"])

    def test_a_file_only_named_is_never_written(self):
        self.blacken()
        web = load(self.mod, self.tmp / "web")
        web.named.add("data/world/maps/base/map_heights.tga")
        self.call(web, "fix", code="heights_black")
        with self.assertRaisesRegex(StudioError, "wasn't read"):
            web.download()

    def test_a_map_let_go_is_freed_at_once(self):
        """A browser never gives memory back, and Python's cycle collector
        ignores a few large arrays, so each map the page lets go must be freed
        then: a large mod opened four times ran the page out."""
        gc.disable()
        self.addCleanup(gc.enable)
        gc.collect()
        web = load(self.mod, self.tmp / "web")
        for step in (lambda: web.open(), lambda: self.call(web, "discard"), lambda: web.close()):
            doc = weakref.ref(web.session.doc)
            step()
            self.assertIsNone(doc(), step)
        web.open()
        self.assertIs(web.render.doc, web.session.doc)
        self.call(web, "discard")
        self.assertIs(web.render.doc, web.session.doc)

    def test_build_runs_without_qt_or_the_repo(self):
        out = build.build(self.tmp / "dist")
        self.assertEqual((out / "engine.zip").read_bytes(), (build.build(self.tmp / "again") / "engine.zip").read_bytes())
        for name in ("index.html", "app.js", "worker.js", "style.css", "build.json"):
            self.assertTrue((out / name).is_file(), name)
        code = ("import sys; sys.modules['PySide6'] = None; sys.path.insert(0, sys.argv[1]); import bridge; "
                "assert 'engine.zip' in bridge.__file__; import twex.studio.edit.uiscreen as u; "
                "assert u.__file__.startswith(sys.argv[1]); print(len(bridge.ACTIONS))")
        got = subprocess.run([sys.executable, "-c", code, str(out / "engine.zip")], cwd=self.tmp,
                             capture_output=True, text=True)
        self.assertEqual(got.returncode, 0, got.stderr)


if __name__ == "__main__":
    unittest.main()
