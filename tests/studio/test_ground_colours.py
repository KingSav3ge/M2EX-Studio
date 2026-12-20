"""Ground-type colours as the engine reads map_ground_types.tga.

Low fertility, high fertility and sparse forest were once swapped round, so
the Studio showed sparse forest as low fertility and painted OSM forests as
high fertility.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from twex.studio.game.vocab import GROUND, GROUND_TYPES  # noqa: E402


class GroundColours(unittest.TestCase):
    def test_engine_legend(self):
        expected = {
            "fertility_low": (101, 124, 0),
            "fertility_medium": (96, 160, 64),
            "fertility_high": (0, 128, 0),
            "forest_sparse": (0, 128, 128),
            "forest_dense": (0, 64, 0),
        }
        for code, rgb in expected.items():
            self.assertEqual(GROUND[code].rgb, rgb, code)

    def test_colours_are_distinct(self):
        colours = [s.rgb for s in GROUND_TYPES]
        self.assertEqual(len(colours), len(set(colours)))


if __name__ == "__main__":
    unittest.main()
