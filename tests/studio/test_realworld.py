"""The real-world box, heights from elevation tiles (a fake tile server),
and Koppen-Geiger climates (a synthetic GeoTIFF)."""
import io
import re
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, TiffImagePlugin

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from fixtures import make_mod  # noqa: E402
from twex.studio.edit import generate as G, realworld as R  # noqa: E402
from twex.studio.edit.mapdoc import MapDoc, StudioError  # noqa: E402

CLIMATES = (b"climates\r\n{\r\n\tsandy_desert\r\n\ttemperate_deciduous_forest\r\n}\r\n"
            b"climate sandy_desert\r\n{\r\n\tcolour 255 0 0\r\n}\r\n"
            b"climate temperate_deciduous_forest\r\n{\r\n\tcolour 0 166 81\r\n}\r\n")


def fake_tiles(metres_per_degree: float):
    calls = []

    def fetch(url):
        z, x, y = map(int, re.search(r"/(\d+)/(\d+)/(\d+)\.png", url).groups())
        calls.append((z, x, y))
        world = 256 * 2 ** z
        lon = (x * 256 + np.arange(256) + 0.5) / world * 360 - 180
        m = np.tile((lon + 180) * metres_per_degree, (256, 1))
        v = m + 32768
        a = np.stack([np.floor(v / 256), np.floor(v) % 256, np.floor((v - np.floor(v)) * 256)], 2)
        buf = io.BytesIO()
        Image.fromarray(a.astype(np.uint8)).save(buf, "PNG")
        return buf.getvalue()
    return fetch, calls


class RealWorld(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_mod(Path(self.tmp.name))
        (self.root / "data/descr_climates.txt").write_bytes(CLIMATES)
        self.doc = MapDoc(self.root)
        self.box = R.Box(50, 40, 0, 20)

    def tearDown(self):
        self.tmp.cleanup()

    def test_box_saved_and_mylae_file(self):
        self.assertEqual(R.load_box(self.doc), (None, ""))
        (self.doc.mod.base / "bbox_coords.txt").write_text("# box\nnorth=10\nsouth=5\nwest=1\neast=4\n")
        self.assertEqual(R.load_box(self.doc), (R.Box(10, 5, 1, 4), "bbox_coords.txt"))
        R.save_box(self.doc, self.box)
        self.assertEqual(R.load_box(self.doc), (self.box, "saved"))
        with self.assertRaises(StudioError):
            R.save_box(self.doc, R.Box(10, 20, 0, 1))

    def test_projection(self):
        p = R.Projection(self.box, 32, 24)
        lat, lon = p.to_geo([0, 31], [0, 23])
        self.assertTrue(np.allclose(lat, [50, 40]) and np.allclose(lon, [0, 20]))
        fx, fy = p.to_tile(45.0, 10.0)
        self.assertAlmostEqual(float(fx), 15.5)
        la, lo = p.to_geo(fx, fy)
        self.assertAlmostEqual(float(la), 45.0)

    def test_heights_true_to_scale(self):
        fetch, calls = fake_tiles(2.0)                   # 360-400 m across the box
        res = R.heights_from_real(self.doc, self.box, fetch)
        h = res.layers["heights"]
        land = G.land_corners(self.doc.layers["heights"].pixels)
        fx, fy = R.corner_positions(*h.shape[:2])
        _, lon = R.Projection(self.box, 32, 24).to_geo(fx, fy)
        want = np.clip(np.rint((lon + 180) * 2.0 * 255 / 1000), 1, 255)
        self.assertLessEqual(int(np.abs(h[..., 0][land].astype(int) - want[land]).max()), 1)
        self.assertTrue((h[~land] == self.doc.layers["heights"].pixels[~land]).all())   # sea untouched
        self.assertGreater(len(calls), 0)
        G.apply(self.doc, res)
        self.assertEqual(int(self.doc.water.sum()), 32 * 8)

    def test_koppen(self):
        z = np.zeros((180, 360), np.uint8)
        z[:, :190] = 4                                      # BWh west of 10 E
        z[:, 190:] = 15                                     # Cfb east of it
        ifd = TiffImagePlugin.ImageFileDirectory_v2()
        ifd[33550] = (1.0, 1.0, 0.0)
        ifd.tagtype[33550] = 12
        ifd[33922] = (0.0, 0.0, 0.0, -180.0, 90.0, 0.0)
        ifd.tagtype[33922] = 12
        p = Path(self.tmp.name) / "k.tif"
        Image.fromarray(z).save(p, tiffinfo=ifd)
        sug = R.suggest_koppen(self.doc)
        self.assertEqual((sug["BWh"], sug["Cfb"]), ("sandy_desert", "temperate_deciduous_forest"))
        G.apply(self.doc, R.koppen_climates(self.doc, self.box, p, sug))
        self.assertEqual(self.doc.colour_at("climates", 2, 5), (255, 0, 0))
        self.assertEqual(self.doc.colour_at("climates", 28, 5), (0, 166, 81))
        self.assertEqual(self.doc.colour_at("climates", 5, 20), (200, 100, 50))     # sea kept


if __name__ == "__main__":
    unittest.main()
