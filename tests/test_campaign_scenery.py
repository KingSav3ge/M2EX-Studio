"""What the 3D map puts over the ground: trees, rock, roads, bridges, winter and people (twex.campaign.scenery).

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
"""
import struct
import unittest

from twex import actions
from twex.anim import cas, casgeo

from . import test_campaign_map3d as base
from .test_campaign_map3d import BLUE, GREEN, RED, WHITE, Image, model, np, tga

AIR = "data/terrain/aerial_map"
CLIMATES = """climates
{
 mild
}
climate mild
{
 colour 200 100 50
 winter
 strategy summer sparse_tree elm.cas 1
 strategy summer dense_tree elm_big.cas 1
 strategy winter sparse_tree elm_bare.cas 2
}
"""
GROUND = "climate default\n{\n fertility_low green.tga white.tga\n forest_sparse green.tga white.tga\n mountains_high green.tga white.tga\n}\n"
ROADS = """building hinterland_roads
{
 levels roads paved_roads
 {
  roads city requires factions { all, }
  {
   capability
   {
    road_level 0 requires factions { all, }
   }
  }
  paved_roads city requires factions { all, }
  {
   capability
   {
    road_level 1
   }
  }
 }
}
"""


def rock():
    """A tile set of a single hill and the four tiles of a ridge that goes east."""
    a = cas.new_anim(["Scene Root"], [-1], [[]], [[]], [(0.0, 0.0, 0.0)], 1)
    a.version = 3.18
    objs = []
    for name, west, east in (("1x1", 0, 0), ("1x4_00", 0, .5), ("1x4_10", .5, .5), ("1x4_20", .5, .5), ("1x4_30", .5, 0)):
        for layer in ("overlay", "underlay"):
            v = [(-.5, 0, -.5), (.5, 0, -.5), (.5, 0, .5), (-.5, 0, .5), (-.5, west, 0), (0, .5, 0), (.5, east, 0)]
            f = [(0, 5, 1), (0, 4, 5), (1, 5, 6), (3, 2, 5), (3, 5, 4), (2, 6, 5)]
            objs.append(casgeo.GeoObject("rigid", f"mount_{name}_{layer}", 0, positions=v, faces=f))
    a.chunks.append(casgeo.make_chunk(objs, casgeo.RIGID, 3.18))
    body = struct.pack("<iiB", 1, 1, 0) + b"\\textures\\mountain4.tga\0" + struct.pack("<14f", *[1.0] * 14) + b"\1"
    a.chunks.append(cas.Chunk(5, struct.pack("<Ii", len(body) + 8, 5) + body))
    return cas.to_bytes(a)


@unittest.skipIf(np is None, "NumPy or Pillow isn't installed")
class Scenery(unittest.TestCase):
    put, of = base.Map3d.put, staticmethod(base.Map3d.__dict__["of"].__func__)
    shot, world = base.Map3d.shot, base.Map3d.world

    def setUp(self):
        base.Map3d.setUp(self)
        for n, t in (("descr_climates.txt", CLIMATES), ("descr_aerial_map_ground_types.txt", GROUND), ("export_descr_buildings.txt", ROADS),
                     ("descr_character.txt", "type general\nfaction slave\nstrat_model captain\nstrat_model prince\n"),
                     ("descr_model_strat.txt", "type captain\nskeleton none\nindiv_range 40\ntexture slave, models_strat/textures/white.tga\n"
                                               "model_flexi models_strat/captain.cas, max\n")):
            self.put(f"data/{n}", t.encode())
        self.put("data/models_strat/captain.cas", model("blue", 0.7))
        for n, c in (("elm", "red"), ("elm_big", "red"), ("elm_bare", "blue")):
            self.put(f"{AIR}/tree_models/{n}.cas", model(c, 0.3))
        for n, c in (("dirt", "red"), ("stone", "blue")):
            self.put(f"{AIR}/bridges/bridge_{n}.cas", model(c, 0.5, east=0.3))
        for d in ("tree_models/textures", "bridges/textures", "ground_types"):
            for n, c in (("red", RED), ("blue", BLUE), ("green", (60, 90, 60)), ("white", (170, 170, 170))):
                self.put(f"{AIR}/{d}/{n}.tga", tga(c))
        self.put(f"{AIR}/{'tile_models/mountains/mountain_tile_set.cas'}", rock())
        self.put(f"{AIR}/tile_textures/mountain4.tga", tga(RED))
        self.put(f"{AIR}/tile_textures/winter/mountain4.tga", tga(BLUE))

    def paint(self, code, tiles, colour):
        p = self.root / f"data/world/maps/base/map_{code}.tga"
        with Image.open(p) as im:
            a = np.asarray(im.convert("RGB")).copy()
        for x, y in tiles:
            if code == "features":
                a[23 - y, x] = colour
            else:
                a[2 * (23 - y):2 * (23 - y) + 3, 2 * x:2 * x + 3] = colour
        Image.fromarray(a).save(p)

    def test_trees_and_winter(self):
        self.paint("ground_types", [(10, 14)], (0, 128, 128))
        k = dict(span=6, pitch=85, kinds=["port"])
        r, summer = self.shot("10,14", extras=["trees"], **k)
        self.assertEqual((r["season"], r["over_the_ground"]), ("summer", ["trees"]))
        self.assertGreater(self.of(summer, RED)[0].size, 300)
        rows, cols = self.of(summer, RED)
        self.assertTrue(abs(cols.mean() - 120) < 25 and np.ptp(cols) < 60)        # on their tile
        self.assertEqual(self.of(self.shot("10,14", extras=[], **k)[1], RED)[0].size, 0)
        winter = self.shot("10,14", season="winter", extras=["trees"], **k)[1]
        self.assertEqual(self.of(winter, RED)[0].size, 0)
        self.assertGreater(self.of(winter, BLUE)[0].size, 300)
        self.assertGreater(winter[20, 20, 0], summer[20, 20, 0] + 60)             # and the ground is white
        self.assertTrue(np.array_equal(summer, self.shot("10,14", extras=["trees"], **k)[1]))          # the same every time
        with self.assertRaisesRegex(ValueError, "season is"):
            self.shot("10,14", season="spring", **k)
        with self.assertRaisesRegex(ValueError, "no clouds to draw"):
            self.shot("10,14", extras=["clouds"], **k)

    def test_rock(self):
        tiles = [(8, 12), (9, 12), (10, 12), (11, 12), (20, 12)]
        self.paint("ground_types", tiles, (196, 128, 128))
        s = self.world().scenery
        got = sorted((x, y, p, t) for b in ((1, 1), (2, 1)) for x, y, p, t in s.block(*b))
        ridge = [p[1] if t == 0 else 3 - p[1] for x, _y, p, t in got if x < 12]
        self.assertEqual(ridge, [0, 1, 2, 3])                                     # four tiles as one ridge, either way round
        self.assertEqual([p[0] for _x, _y, p, _t in got], ["1x4"] * 4 + ["1x1"])
        pic = self.shot("10,12", span=10, pitch=85, kinds=["port"], extras=["mountains"])[1]
        rows, cols = self.of(pic, RED)
        self.assertGreater(np.ptp(cols), 60)                                      # 4 tiles of 24 pixels, thin at the ends
        self.assertGreater(self.of(self.shot("10,12", span=10, pitch=85, kinds=["port"], season="winter",
                                             extras=["mountains"])[1], BLUE)[0].size, 200)

    def roads(self, a="roads", b="paved_roads"):
        p = self.root / "data/world/maps/campaign/imperial_campaign/descr_strat.txt"
        t = p.read_bytes()
        for r, lv in (("A", a), ("B", b)):
            if lv:
                t = t.replace(f"\tregion {r}_Province\r\n".encode(),
                              f"\tregion {r}_Province\r\n\tbuilding\r\n\t{{\r\n\t\ttype hinterland_roads {lv}\r\n\t}}\r\n".encode())
        p.write_bytes(t)

    def test_roads(self):
        from twex.campaign import scenery
        self.roads()
        self.assertEqual(scenery.road_levels(self.world().m), {"roads": 0, "paved_roads": 1})
        river = [(14, y) for y in range(8, 24)]
        self.paint("features", river, (0, 0, 255))
        self.paint("features", [(14, 17)], (0, 255, 255))
        s = self.world().scenery
        box = (0, 0, 32, 24)
        ways = s.roads(box)
        self.assertEqual(sorted(lv for lv, _w in ways), [0, 1, 1])               # A to the border, B to it and to its port
        a = next(w for lv, w in ways if lv == 0)
        self.assertEqual((a[0], (14, 17) in a), ((3, 20), True))
        self.assertTrue(all(abs(p[0] - q[0]) + abs(p[1] - q[1]) == 1 for p, q in zip(a, a[1:])))
        i = a.index((14, 17))
        self.assertEqual((a[i - 1], a[i + 1]), ((13, 17), (15, 17)))              # straight over
        r, pic = self.shot("14,17", span=6, pitch=85, kinds=["port"], extras=["roads"])
        rows, cols = self.of(pic, RED)
        self.assertGreater(np.ptp(rows), np.ptp(cols) * 0.5)
        self.assertTrue(abs(cols.mean() - 120) < 15 and cols.size > 100)          # the dirt bridge
        self.assertEqual(self.of(self.shot("14,17", span=6, pitch=85, kinds=["port"], extras=[])[1], RED)[0].size, 0)

    def test_no_ford_no_way(self):
        self.roads(b=None)
        self.paint("features", [(14, y) for y in range(8, 24)], (0, 0, 255))
        self.assertEqual(self.world().scenery.roads((0, 0, 32, 24)), [])

    def test_people(self):
        s = self.world().scenery
        self.assertEqual([(p.name, p.x, p.y, p.model) for p in s.people()], [("Bob", 4, 20, "captain")])
        _r, pic = self.shot("4,20", span=6, pitch=60, kinds=["port"], extras=["characters"])
        rows, cols = np.nonzero(pic.min(2) > 120)
        self.assertTrue(rows.size > 100 and abs(cols.mean() - 120) < 20)          # in the faction's white picture
        self.put("data/descr_model_strat.txt", b"type other\nskeleton none\nindiv_range 40\n")
        self.assertIn("no captain", " ".join(self.shot("4,20", span=6, extras=["characters"])[0]["notes"]))


if __name__ == "__main__":
    unittest.main()
