"""Changing the size of a whole campaign map (twex.studio.edit.mapsize, twex mapsize).

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
"""
from pathlib import Path
import re
import sys
import tempfile
import unittest

from twex import actions

try:
    import numpy as np
    from PIL import Image
except ImportError:
    np = None
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent / "studio"))

CAMP = "data/world/maps/campaign/imperial_campaign"
BASE = "data/world/maps/base"
SCRIPT = """script
monitor_event CharacterTurnEnd CharacterIsLocal
\tand I_CharacterTypeNearTile england named_character, 3 5,20 ; near 5,20
\tand IsPositionInRect 2 4 3 5
\treveal_tile 5, 20
\treveal_radius 5, 20, 4
\treveal_area 2, 4, 9, 21
\tsnap_strat_camera 5,20
\tmove Bob the Old, 5, 20
\treposition_character Bob, 6, 20
\tconsole_command create_character england assassin "Tom" 20 5,20
\tspawn_army
\t\tfaction england
\t\tcharacter Sir Tom, named character, age 20, x 5, y 20, direction N
\t\tunit Knights exp 1 armour 0 weapon_lvl 0
\tend
\tspawn_character england Tim, spy, age 20, x 5, y 20
\tadd_events
\t\tevent earthquake quake
\t\tdate 5
\t\tposition 5, 20
\tend_add_events
\tcamera_position 5 20 0 0 0 -1
\tset_counter five 5
\tadd_money england 500, 20
end_monitor
end_script
"""
TWICE = {"3 5,20": "6 11,40", "Rect 2 4 3 5": "Rect 4 8 6 10", "tile 5, 20": "tile 11, 40", "radius 5, 20, 4": "radius 11, 40, 8",
         "area 2, 4, 9, 21": "area 4, 8, 19, 43", "camera 5,20": "camera 11,40", "Old, 5, 20": "Old, 11, 40", "Bob, 6, 20": "Bob, 13, 40",
         "20 5,20\n": "20 11,40\n", "x 5, y 20": "x 11, y 40", "position 5, 20": "position 11, 40"}
MORE = {"3 5,20": "3 7,23", "Rect 2 4 3 5": "Rect 4 7 3 5", "tile 5, 20": "tile 7, 23", "radius 5, 20, 4": "radius 7, 23, 4",
        "area 2, 4, 9, 21": "area 4, 7, 11, 24", "camera 5,20": "camera 7,23", "Old, 5, 20": "Old, 7, 23", "Bob, 6, 20": "Bob, 8, 23",
        "20 5,20\n": "20 7,23\n", "x 5, y 20": "x 7, y 23", "position 5, 20": "position 7, 23"}


@unittest.skipIf(np is None, "NumPy or Pillow isn't installed")
class MapSize(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        from fixtures import make_mod
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = make_mod(Path(t.name) / "m")
        self.put(f"{CAMP}/campaign_script.txt", SCRIPT.replace("\n", "\r\n").encode())
        self.put(f"{CAMP}/descr_events.txt", b"event historic x\r\ndate 5\r\n\r\nevent flood y\r\ndate 6\r\nposition 5, 20\r\n")
        self.put(f"{BASE}/descr_disasters.txt", b"event volcano\r\nfrequency 5\r\nposition 5, 20\r\nmin_scale 2\r\n")
        self.put("data/custom_locations.txt", b"custom_location Glen\r\n{\r\n    location 5 20\r\n    climate highland\r\n}\r\n")
        self.put("data/world/maps/battle/custom/Hill/descr_battle.txt",
                 b"battle Hill\r\ncharacter\tHenry, named character, male, age 30, x 5, y 20, portrait Henry\r\n"
                 b"objective x 5, y 20\r\n")
        self.put("script/modules/a.nut", b"// x = 5, y = 20\nlocal P = { x = 5, y = 20 }\nlocal n = 5\nrevealTile(5, 20)\n")
        self.put("script/modules/b.nut", b"local BOX = [18, 18]\n")
        # a river from its spring at 8,4 to a crossing at 8,9 and the sea at 8,16; a cliff; the town A at 3,3
        f = self.image("features")
        f[5:16, 8] = (0, 0, 255)
        f[4, 8], f[9, 8] = (255, 255, 255), (0, 255, 255)
        f[7, 20:23] = (255, 255, 0)
        f[2, 12] = (255, 0, 0)
        self.save_image("features", f)
        h = self.image("heights")
        h[:20, :20] = (90, 90, 90)
        h[:6, 60:] = (2, 2, 2)
        h[2:4, 62:64] = 0                                                       # black is water
        self.save_image("heights", h)

    def put(self, rel, data):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def image(self, code):
        with Image.open(self.root / f"{BASE}/map_{code}.tga") as im:
            return np.asarray(im.convert("RGB")).copy()

    def save_image(self, code, a):
        Image.fromarray(a).save(self.root / f"{BASE}/map_{code}.tga", compression="tga_rle")

    def state(self):
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*") if p.is_file() and ".twex" not in p.parts}

    def text(self, rel):
        return (self.root / rel).read_bytes().decode()

    def check(self):
        from twex.studio.edit.mapdoc import MapDoc
        from twex.studio.check import rules
        d = MapDoc(self.root)
        self.assertEqual(d.problems, [])
        self.assertEqual(rules.run(d).count("fatal"), 0, rules.run(d))
        return d

    def test_twice_as_fine(self):
        before = self.state()
        r = actions.map_resize(self.root, times=2)
        self.assertEqual((self.state(), r["size"], r["was"]), (before, [64, 48], [32, 24]))
        r = actions.map_resize(self.root, times=2, do_save=True)
        want = SCRIPT
        for a, b in TWICE.items():
            self.assertIn(a, want)
            want = want.replace(a, b)
        self.assertEqual(self.text(f"{CAMP}/campaign_script.txt"), want.replace("; near 11,40", "; near 5,20").replace("\n", "\r\n"))
        self.assertIn("position 11, 40\r\n", self.text(f"{CAMP}/descr_events.txt"))
        self.assertIn("position 11, 40\r\nmin_scale 2", self.text(f"{BASE}/descr_disasters.txt"))
        self.assertIn("location 11 40\r\n", self.text("data/custom_locations.txt"))
        b = self.text("data/world/maps/battle/custom/Hill/descr_battle.txt")
        self.assertIn("age 30, x 11, y 40, portrait Henry\r\nobjective x 5, y 20\r\n", b)
        strat = self.text(f"{CAMP}/descr_strat.txt")
        self.assertIn("resource gold, 11, 40\r\n", strat)
        self.assertIn("x 9, y 40", strat)
        self.assertEqual(r["left"], ["script/modules/a.nut:2: local P = { x = 5, y = 20 } (and 1 more like it)"])
        self.assertFalse((self.root / BASE / "map.rwm").exists())
        d = self.check()
        self.assertEqual(d.marker_of("A_Province", "settlement"), (7, 7))
        self.assertEqual(d.marker_of("B_Province", "port"), (57, 31))            # the last row before the sea
        self.assertTrue(d.water[32, 57])
        # the river is one tile wide and joined, from its spring to the sea
        f = d.tiles("features")
        self.assertEqual([tuple(int(v) for v in f[y, 17]) for y in (8, 9, 10, 19, 31)],
                         [(0, 0, 0), (255, 255, 255), (0, 0, 255), (0, 255, 255), (0, 0, 255)])
        self.assertEqual(int((f[..., 2] > 0).sum()), 31 - 9 + 1)
        self.assertEqual(np.argwhere((f[..., 0] == 255) & (f[..., 1] == 255) & (f[..., 2] == 0)).tolist(), [[15, x] for x in range(41, 46)])
        self.assertEqual(tuple(f[5, 25]), (255, 0, 0))
        # heights rise evenly between the old points, and the coast stays where it was
        h = self.image("heights")[:, 60, 0].astype(int)
        self.assertEqual(set(self.image("heights")[:, 120, 0][20:60].tolist()), {70})
        self.assertEqual(sorted(set(self.image("heights")[:10, 118:, 0].ravel().tolist()))[:2], [0, 2])
        row = self.image("heights")[20, :, 0].astype(int)
        self.assertEqual((row[30], row[44], sorted(set(np.diff(row).tolist()))), (90, 70, [-10, 0]))
        self.assertEqual(h[80], 0)
        actions.undo(self.root, r["history_entry"])
        self.assertEqual(self.state(), before)

    def test_a_mouth_beside_its_river_closes_no_loop(self):
        from twex.studio.edit.mapsize import _mouth
        out = np.zeros((6, 6, 3), np.uint8)
        blue = (0, 0, 255)
        out[1:5, 3] = blue
        out[3, 2] = blue                                    # the mouth, with the water above it
        _mouth(out, [(2, 3), (2, 2)], (3, 3), blue)
        self.assertEqual(np.argwhere(out[..., 2] > 0).tolist(), [[1, 3], [2, 2], [2, 3], [3, 3], [4, 3]])

    def test_half_as_fine_again(self):
        from twex.studio.edit import paint
        actions.map_resize(self.root, times=1.5, do_save=True)
        d = self.check()
        self.assertEqual((d.width, d.height), (48, 36))
        self.assertEqual(len([m for m in d.markers() if m.region]), 3)
        f = d.tiles("features")
        self.assertFalse([w for w in paint.river_warnings(d)], paint.river_warnings(d))
        self.assertTrue(d.water[24, 12] and (f[7:24, 12] > 0).any(1).all())       # the river still reaches the sea
        for bad, words in ((dict(times=9), "goes from"), (dict(times=2, north=1), "not both"), (dict(), "nothing to resize"),
                           (dict(times=1.001), "as large as it is")):
            with self.assertRaisesRegex(ValueError, words):
                actions.map_resize(self.root, **bad)

    def test_sides(self):
        from twex.studio.edit import realworld as rw
        from twex.studio.edit.mapdoc import MapDoc
        doc = MapDoc(self.root)
        rw.save_box(doc, rw.Box(60, 30, -15, 45))
        at = rw.Projection(rw.Box(60, 30, -15, 45), 32, 24).to_geo(3, 3)
        before = self.state()
        r = actions.map_resize(self.root, north=2, south=3, west=2, east=4, do_save=True)
        want = SCRIPT
        for a, b in MORE.items():
            want = want.replace(a, b)
        self.assertEqual(self.text(f"{CAMP}/campaign_script.txt"), want.replace("; near 7,23", "; near 5,20").replace("\n", "\r\n"))
        d = self.check()
        self.assertEqual((d.width, d.height, d.marker_of("A_Province", "settlement")), (38, 29, (5, 5)))
        self.assertEqual(self.text(f"{BASE}/descr_terrain.txt").split("lattitude")[1].split(), "{ min 17.750 max 58.833 }".split())
        said = next(n for n in r["plan"]["notes"] if "north" in n and "Earth" in n)
        box = rw.Box(*(float(v) for v in re.findall(r"(?:north|south|west|east) (-?[\d.]+\d)", said)))
        np.testing.assert_allclose(rw.Projection(box, 38, 29).to_geo(5, 5), at, atol=2e-3)
        actions.undo(self.root, r["history_entry"])
        self.assertEqual(self.state(), before)
        with self.assertRaisesRegex(ValueError, "off the map: .*settlement"):
            actions.map_resize(self.root, west=-4)

    def test_signed_heights_and_own_models(self):
        from twex.campaign import places
        from twex.studio.edit.mapdoc import MapDoc
        from twex.studio.formats import hgt
        s = np.full((49, 65), 100, np.float32)
        s[:16] = -50                                                            # south row first
        s[30:, :20] = 300
        s[45:47, 62:64] = -50
        self.put(f"{BASE}/map_heights.hgt", hgt.encode(s))
        self.put("script/modules/twex_places.nut", places.script([
            places.Row("settlement", "A_Province", 3, 20, "instead", "data/a.cas", "", "32x24"),
            places.Row("port", "B_Province", 28, 8, "instead", "data/a.cas", "", "32x24"),
            places.Row("scenery", "9,9", 9, 9, "alone", "data/a.cas", "", "10x10")]))
        before = self.state()
        r = actions.map_resize(self.root, times=2, do_save=True)
        hg, tg = (self.root / BASE / n for n in ("map_heights.hgt", "map_heights.tga"))
        self.assertGreaterEqual(hg.stat().st_mtime_ns, tg.stat().st_mtime_ns)    # else the engine would take the TGA
        d = self.check()
        n = d.signed.samples
        self.assertEqual(n.shape, (97, 129))
        self.assertEqual(set(np.unique(n[:30])), {-50.0})
        self.assertTrue(((n > 0) | (n == -50)).all())
        self.assertTrue(((d.signed_tiles() > 0) == ~d.water).all())
        self.assertIn(200.0, n)
        rs = places.read(self.root / "script/modules/twex_places.nut")
        self.assertEqual(sorted((x.kind, x.x, x.y, x.size) for x in rs),
                         [("port", 57, 16, "64x48"), ("scenery", 9, 9, "10x10"), ("settlement", 7, 40, "64x48")])
        self.assertEqual(d.marker_of("B_Province", "port"), (57, 48 - 1 - 16))
        actions.undo(self.root, r["history_entry"])
        self.assertEqual(self.state(), before)
        actions.map_resize(self.root, south=2, east=1, do_save=True)
        n = MapDoc(self.root).signed.samples
        self.assertEqual((n.shape, n[0, 0], n[-1, -1]), ((53, 67), -50.0, -50.0))
        self.put(f"{BASE}/map_heights_ex.png", b"png")
        r = actions.map_resize(self.root, south=2)
        self.assertTrue(any("map_heights_ex.png" in x for x in r["plan"]["notes"]))
        hg.unlink()
        with self.assertRaisesRegex(ValueError, "map_heights_ex.png"):
            actions.map_resize(self.root, south=2)


if __name__ == "__main__":
    unittest.main()
