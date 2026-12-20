"""OpenStreetMap features (a fake Overpass answer) and rotated boxes."""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from fixtures import make_mod  # noqa: E402
from twex.studio.edit import generate as G, osm, paint, realworld as R  # noqa: E402
from twex.studio.edit.mapdoc import MapDoc  # noqa: E402
from twex.studio.game import vocab  # noqa: E402


def geo(proj, pts):
    fx = np.array([p[0] for p in pts], float)
    fy = np.array([p[1] for p in pts], float)
    lat, lon = proj.to_geo(fx, fy)
    return [{"lat": float(a), "lon": float(b)} for a, b in zip(lat, lon)]


class OSM(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.doc = MapDoc(make_mod(Path(self.tmp.name)))
        self.box = R.Box(50, 40, 0, 20)
        self.proj = R.Projection(self.box, 32, 24)

    def tearDown(self):
        self.tmp.cleanup()

    def answer(self):
        p = self.proj
        return {"elements": [
            # a river from the north straight down to the sea at row 16
            {"type": "way", "tags": {"waterway": "river"}, "geometry": geo(p, [(10, 1), (10, 8), (11, 19)])},
            # a tributary from the east meeting it at row 6
            {"type": "way", "tags": {"waterway": "river"}, "geometry": geo(p, [(20, 6), (12, 6), (10, 6)])},
            # one running across A's settlement at (3, 3)
            {"type": "way", "tags": {"waterway": "river"}, "geometry": geo(p, [(3, 0), (3, 10)])},
            {"type": "way", "tags": {"natural": "cliff"}, "geometry": geo(p, [(24, 9), (29, 9)])},
            {"type": "node", "tags": {"natural": "volcano"}, **geo(p, [(26, 12)])[0]},
            {"type": "way", "tags": {"landuse": "forest"},
             "geometry": geo(p, [(14, 10), (19, 10), (19, 14), (14, 14), (14, 10)])},
        ]}

    def test_features(self):
        asked = []
        res = osm.features_from_osm(self.doc, self.box, lambda q: (asked.append(q), self.answer())[1],
                                    what=("rivers", "cliffs", "volcanoes", "forests"))
        self.assertIn('waterway', asked[0])
        G.apply(self.doc, res)
        d = self.doc
        river = vocab.FEATURE["river"].rgb
        self.assertEqual(d.colour_at("features", 10, 1), vocab.FEATURE["river_source"].rgb)
        self.assertEqual(d.colour_at("features", 10, 10), river)
        self.assertEqual(d.colour_at("features", 15, 6), river)            # the tributary
        self.assertEqual(d.colour_at("features", 25, 9), vocab.FEATURE["cliff"].rgb)
        self.assertEqual(d.colour_at("features", 26, 12), vocab.FEATURE["volcano"].rgb)
        self.assertEqual(d.colour_at("ground_types", 16, 12), vocab.GROUND["forest_sparse"].rgb)
        self.assertNotEqual(d.colour_at("features", 3, 3), river)          # never under the settlement
        self.assertEqual(paint.river_warnings(d), [])                     # every river by the engine's rules
        self.assertFalse(d.water[16, 10] and tuple(d.colour_at("features", 10, 17)) == river)

    def test_cardinal_and_chain(self):
        self.assertEqual(osm.cardinal([(0, 0), (2, 1)]), [(0, 0), (1, 0), (2, 0), (2, 1)])
        ways = [[(1, 1), (2, 2)], [(2, 2), (3, 3)], [(9, 9), (2, 2)]]
        self.assertEqual(len(osm.chain(ways)), 3)                          # a junction stays split
        self.assertEqual(osm.chain([[(1, 1), (2, 2)], [(2, 2), (3, 3)]]), [[(1, 1), (2, 2), (3, 3)]])

    def test_rotated_box_saved(self):
        R.save_box(self.doc, R.Box(50, 40, 0, 20, 15.0))
        self.assertEqual(R.load_box(self.doc)[0].rotation, 15.0)


if __name__ == "__main__":
    unittest.main()
