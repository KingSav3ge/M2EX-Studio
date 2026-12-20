"""Generators: each one, its undo, and the window path."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from fixtures import make_mod  # noqa: E402
from twex.studio.edit import generate as G, save  # noqa: E402
from twex.studio.edit.mapdoc import MapDoc, StudioError  # noqa: E402
from twex.studio.game import vocab  # noqa: E402

CLIMATES = (b"climates\r\n{\r\n\ttemperate_deciduous_forest\r\n\talpine\r\n}\r\n"
            b"climate temperate_deciduous_forest\r\n{\r\n\tcolour 0 166 81\r\n\theat 2\r\n}\r\n"
            b"climate alpine\r\n{\r\n\tcolour 255 255 255\r\n\theat 1\r\n}\r\n")


class Generate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_mod(Path(self.tmp.name))
        (self.root / "data/descr_climates.txt").write_bytes(CLIMATES)
        self.doc = MapDoc(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_ground_from_heights(self):
        d = self.doc
        from twex.studio.edit import paint, shapes
        paint.heights(d, shapes.rect((0, 0), (5, 5), 32, 24), "set", level=180)
        G.apply(d, G.ground_from_heights(d, sea_by_distance=True))
        self.assertEqual(d.colour_at("ground_types", 2, 2), vocab.GROUND["mountains_low"].rgb)
        self.assertEqual(d.colour_at("ground_types", 10, 10), vocab.GROUND["fertility_medium"].rgb)
        self.assertEqual(d.colour_at("ground_types", 10, 17), vocab.GROUND["sea_shallow"].rgb)
        self.assertEqual(d.colour_at("ground_types", 10, 23), vocab.GROUND["sea_deep"].rgb)
        with self.assertRaises(StudioError):
            G.ground_from_heights(d, [("hills", 100)])

    def test_keep_forests(self):
        d = self.doc
        from twex.studio.edit import paint
        paint.fill(d, "ground_types", (np.array([4]), np.array([4])), vocab.GROUND["forest_dense"].rgb)
        G.apply(d, G.ground_from_heights(d, keep=G.KEEPABLE))
        self.assertEqual(d.colour_at("ground_types", 4, 4), vocab.GROUND["forest_dense"].rgb)

    def test_climates(self):
        d = self.doc
        sug = G.suggest_climates(d)
        self.assertEqual(sug["mountains_high"], "alpine")
        G.apply(d, G.climates_from_ground(d, sug))
        self.assertEqual(d.colour_at("climates", 4, 4), (0, 166, 81))
        G.apply(d, G.climates_from_ground(d, {}, fill="alpine"))
        self.assertEqual(d.colour_at("climates", 4, 20), (255, 255, 255))

    def test_adjust_keeps_the_coast(self):
        d = self.doc
        water = d.water.copy()
        G.apply(d, G.adjust_heights(d, brightness=-100, contrast=50))
        self.assertTrue(np.array_equal(water, d.water))
        self.assertGreaterEqual(d.tiles("heights")[..., 0][~d.water].min(), 1)
        G.apply(d, G.adjust_heights(d, low=100, high=120))
        self.assertTrue(100 <= d.colour_at("heights", 3, 4)[0] <= 120)
        with self.assertRaises(StudioError):
            G.adjust_heights(d)

    def test_picture(self):
        d = self.doc
        pic = np.zeros((48, 64, 3), np.uint8)
        pic[:] = (0, 0, 255)                        # sea
        pic[4:40, 2:60] = (200, 200, 200)           # a continent covering the markers
        pic[10:20, 10:20] = (90, 90, 90)
        path = Path(self.tmp.name) / "island.png"
        Image.fromarray(pic).save(path)
        G.apply(d, G.heights_from_picture(d, path, keep_coast=True))
        self.assertEqual(int(d.water.sum()), 32 * 8)
        res = G.heights_from_picture(d, path, keep_coast=False, sea_rgb=(0, 0, 255))
        self.assertEqual(res.notes[0][:30], "Land and sea from the picture ")
        G.apply(d, res)
        self.assertTrue(d.water[1, 0])               # top-left corner of the picture is sea
        self.assertFalse(d.water[18, 10])            # land now where the sea was
        # a picture drowning a settlement is refused
        pic[:] = (0, 0, 255)
        Image.fromarray(pic).save(path)
        pic[30:, :] = (200, 200, 200)
        Image.fromarray(pic).save(path)
        with self.assertRaises(StudioError):
            G.heights_from_picture(d, path, keep_coast=False, sea_rgb=(0, 0, 255))

    def test_undo_all(self):
        d = self.doc
        G.apply(d, G.ground_from_heights(d))
        G.apply(d, G.adjust_heights(d, gamma=2))
        d.undo()
        d.undo()
        self.assertTrue(save.plan(d).empty())


if __name__ == "__main__":
    unittest.main()


class FastWrites(unittest.TestCase):
    def test_put_layer_undo_redo(self):
        import tempfile
        from fixtures import make_mod
        from twex.studio.edit.mapdoc import MapDoc
        from twex.studio.formats import tga
        with tempfile.TemporaryDirectory() as t:
            d = MapDoc(make_mod(Path(t)))
            before = d.layers["heights"].pixels.copy()
            new = before.copy()
            new[5:9, 3:30] = (90, 90, 90)
            with d.step("x"):
                n = d.put_layer("heights", new)
            self.assertEqual(n, int((before != new).any(axis=2).sum()))
            self.assertTrue((d.layers["heights"].pixels == new).all())
            d.undo()
            self.assertTrue((d.layers["heights"].pixels == before).all())
            d.redo()
            self.assertTrue((d.layers["heights"].pixels == new).all())
            lay = d.layers["heights"].layout
            self.assertEqual(tga.encode_many([(new, lay), (before, lay)]),
                             [tga.encode(new, lay), tga.encode(before, lay)])
