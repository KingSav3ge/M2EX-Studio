"""The MapBuilder-style features: map integrity repairs, land detection from
a picture, scaling land heights, and rivers from the heights."""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from fixtures import A_RGB, make_mod  # noqa: E402
from twit.studio.check import fixes, rules  # noqa: E402
from twit.studio.edit import generate as G, paint, repair  # noqa: E402
from twit.studio.edit.mapdoc import MapDoc  # noqa: E402
from twit.studio.game import vocab  # noqa: E402


class Repairs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_mod(Path(self.tmp.name) / "mod")
        self.doc = MapDoc(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def codes(self):
        return {f.rule for f in rules.run(self.doc).findings if f.severity == "fatal"}

    def test_clean_map_has_nothing(self):
        for code in ("settlement_place", "port_extra", "ground_nearest", "feature_none", "speck_join"):
            self.assertEqual(fixes.FIXES[code].count(self.doc), 0, code)

    def test_settlements(self):
        d = self.doc
        # A's settlement removed, B gets a second one, and B's own is put on impassable ground
        paint._write(d, "regions", np.array([3]), np.array([3]), A_RGB)
        paint._write(d, "regions", np.array([24]), np.array([8]), vocab.SETTLEMENT_RGB)
        paint._write(d, "ground_types", np.array([28]), np.array([3]), vocab.GROUND["impassable_land"].rgb)
        self.assertEqual(fixes.FIXES["settlement_place"].count(d), 2)
        msg = fixes.apply(d, "settlement_place")
        self.assertIn("1 settlement(s) placed", msg)
        self.assertEqual(fixes.FIXES["settlement_place"].count(d), 0)
        sett = [m for m in d.markers() if m.kind == "settlement"]
        self.assertEqual(sorted(m.region for m in sett), ["A_Province", "B_Province"])
        b = next(m for m in sett if m.region == "B_Province")
        self.assertEqual((b.x, b.y), (24, 8))                 # the good one is kept
        a = next(m for m in sett if m.region == "A_Province")
        self.assertTrue((d.keys[a.y - 1:a.y + 2, a.x - 1:a.x + 2] != vocab.SETTLEMENT_KEY).sum() == 8)
        self.assertNotIn("marker.no_settlement", self.codes())
        d.undo()
        self.assertEqual(fixes.FIXES["settlement_place"].count(d), 2)

    def test_ports_ground_features_specks(self):
        d = self.doc
        sea_row = d.height * 2 // 3
        paint._write(d, "regions", np.array([20]), np.array([sea_row - 1]), vocab.PORT_RGB)
        paint._write(d, "ground_types", np.array([5, 6]), np.array([5, 20]), [(90, 150, 60), (120, 10, 10)])
        paint._write(d, "features", np.array([7]), np.array([7]), (12, 34, 56))
        paint._write(d, "regions", np.array([8]), np.array([8]), (1, 2, 3))
        self.assertEqual(fixes.FIXES["port_extra"].count(d), 1)
        self.assertEqual(fixes.FIXES["ground_nearest"].count(d), 2)
        self.assertEqual(fixes.FIXES["feature_none"].count(d), 1)
        self.assertEqual(fixes.FIXES["speck_join"].count(d), 1)
        for code in ("port_extra", "ground_nearest", "feature_none", "speck_join"):
            fixes.apply(d, code)
            self.assertEqual(fixes.FIXES[code].count(d), 0, code)
        self.assertEqual(d.colour_at("ground_types", 5, 5), vocab.GROUND["fertility_medium"].rgb)
        self.assertIn(d.colour_at("ground_types", 6, 20),
                      [vocab.GROUND[c].rgb for c in vocab.WATER_GROUND])
        self.assertEqual(int(d.keys[8, 8]), d.region_named["A_Province"].key)
        found = {f.rule for f in rules.run(d).findings}
        self.assertFalse({"marker.extra", "ground.unknown", "feature.unknown", "region.undeclared"} & found)


class Generators(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_mod(Path(self.tmp.name) / "mod")
        self.doc = MapDoc(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_land_mask_ways(self):
        pic = np.zeros((40, 60, 3), np.uint8)
        pic[:] = (20, 40, 160)                   # sea
        pic[10:30, 10:50] = (120, 160, 80)       # land
        pic[2, 2] = (120, 160, 80)               # a speck
        for way in ("colour", "auto", "border"):
            m = G.land_mask(pic, way, min_island=4)
            self.assertEqual(int(m.sum()), 20 * 40, way)
        self.assertEqual(int(G.land_mask(pic, "brightness", threshold=100).sum()), 20 * 40 + 1)
        mask = np.zeros_like(pic)
        mask[0:5] = 255
        self.assertEqual(int(G.land_mask(pic, "mask", mask=mask).sum()), 5 * 60)
        self.assertEqual(int(G.land_mask(pic, "mask", mask=mask, invert=True).sum()), 35 * 60)
        smooth = G.land_mask(pic, "brightness", threshold=100, cleanup=1)
        self.assertFalse(smooth[2, 2])

    def test_land_mask_cleanup_and_islands_by_hand(self):
        rng = np.random.default_rng(5)
        for h, w, share in ((1, 1, 1.0), (1, 9, 0.5), (9, 1, 0.5), (23, 31, 0.3), (23, 31, 0.45), (30, 17, 0.6)):
            land = rng.random((h, w)) < share
            pic = np.where(land[..., None], 255, 0).astype(np.uint8).repeat(3, 2)
            # each cell by its 3 x 3, the edge repeated
            want = np.array([[sum(land[min(max(y + b, 0), h - 1), min(max(x + a, 0), w - 1)]
                                  for b in (-1, 0, 1) for a in (-1, 0, 1)) >= 5
                              for x in range(w)] for y in range(h)])
            self.assertTrue((G.land_mask(pic, "brightness", cleanup=1) == want).all(), (h, w))
            # islands walked cell by cell, corners joining
            keep, seen = land.copy(), np.zeros_like(land)
            for y, x in zip(*np.nonzero(land)):
                if seen[y, x]:
                    continue
                seen[y, x] = True
                island = [(y, x)]
                for cy, cx in island:
                    for b in range(max(cy - 1, 0), min(cy + 2, h)):
                        for a in range(max(cx - 1, 0), min(cx + 2, w)):
                            if land[b, a] and not seen[b, a]:
                                seen[b, a] = True
                                island.append((b, a))
                if len(island) < 6:
                    for c in island:
                        keep[c] = False
            self.assertTrue((G.land_mask(pic, "brightness", min_island=6) == keep).all(), (h, w))

    def test_scale_heights(self):
        res = G.scale_land_heights(self.doc, 50)
        h = res.layers["heights"]
        land = G.land_corners(self.doc.layers["heights"].pixels)
        self.assertTrue((h[land][:, 0] == 35).all())
        self.assertTrue((h[~land] == self.doc.layers["heights"].pixels[~land]).all())

    def test_rivers(self):
        d = self.doc
        # a slope: high in the north, falling to the sea in the south
        hp = d.layers["heights"].pixels.copy()
        land = G.land_corners(hp)
        rows = np.arange(hp.shape[0])[:, None].repeat(hp.shape[1], 1)
        cols = np.arange(hp.shape[1])[None, :].repeat(hp.shape[0], 0)
        grey = np.clip(220 - rows * 6 + (np.abs(cols - hp.shape[1] // 2) * 2), 1, 255).astype(np.uint8)
        hp[land] = np.repeat(grey[land][:, None], 3, axis=1)
        d.put_layer("heights", hp)
        res = G.rivers_from_heights(d, min_drain=6, min_length=3)
        G.apply(d, res)
        fk = d.tile_keys("features")
        river = np.isin(fk, [vocab.FEATURE[c].key for c in vocab.RIVER_PARTS])
        self.assertGreater(int(river.sum()), 3)
        self.assertEqual(paint.river_warnings(d), [])
        for m in d.markers():
            self.assertFalse(river[max(0, m.y - 1):m.y + 2, max(0, m.x - 1):m.x + 2].any())
        self.assertFalse((river & d.water).any())


if __name__ == "__main__":
    unittest.main()


class Thin(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_mod(Path(self.tmp.name) / "mod")
        self.doc = MapDoc(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_thin_province_is_widened(self):
        from fixtures import B_RGB
        d = self.doc
        # A shrinks to a one-tile-wide strip down column 2, with its settlement gone
        h = d.height * 2 // 3
        ys, xs = np.nonzero(d.keys == d.region_named["A_Province"].key)
        keep = xs == 2
        paint._write(d, "regions", xs[~keep], ys[~keep], B_RGB)
        paint._write(d, "regions", np.array([3, 28]), np.array([3, 3]), B_RGB)     # both settlements go
        paint._write(d, "regions", np.array([28]), np.array([3]), vocab.SETTLEMENT_RGB)   # B gets one back
        self.assertEqual(repair.settlement_spots(d, d.region_named["A_Province"].key).shape[0], 0)
        msg = fixes.apply(d, "settlement_place")
        self.assertIn("widened", msg)
        a = next(m for m in d.markers() if m.kind == "settlement" and m.region == "A_Province")
        win = d.keys[a.y - 1:a.y + 2, a.x - 1:a.x + 2]
        self.assertEqual(int((win == d.region_named["A_Province"].key).sum()), 8)
        self.assertLess(a.y, h)


class Latitude(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_mod(Path(self.tmp.name) / "mod")
        add = __import__("fixtures").add_mod_data
        add(self.root)
        clim = self.root / "data/descr_climates.txt"
        clim.write_bytes(b"climates\r\n{\r\n\tsandy_desert\r\n\tmediterranean\r\n}\r\n\r\n"
                         b"climate sandy_desert\r\n{\r\n\tcolour\t255 200 0\r\n\theat\t1\r\n}\r\n\r\n"
                         b"climate mediterranean\r\n{\r\n\tcolour\t0 200 100\r\n\theat\t1\r\n}\r\n")
        self.doc = MapDoc(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_bands(self):
        d = self.doc
        self.assertTrue(any(c.rgb for c in d.climates))
        res = G.climates_by_latitude(d, [(40, "sandy_desert"), (90, "mediterranean")], 22, 56)
        cl = res.layers["climates"]
        land = G.land_corners(d.layers["heights"].pixels)
        top = np.nonzero(land[:, 0])[0].min()
        bot = np.nonzero(land[:, 0])[0].max()
        self.assertEqual(tuple(cl[top, 0]), (0, 200, 100))
        self.assertEqual(tuple(cl[bot, 0]), (255, 200, 0))
