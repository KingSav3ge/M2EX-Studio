"""The small test mods for TWEX's own changes (twex.campaign.testkit).

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
"""
from pathlib import Path
import sys
import tempfile
import unittest

from twex import actions
from twex.formats.moddata import parse_modeldb_names

try:
    import numpy as np
    sys.path.insert(0, str(Path(__file__).resolve().parent / "studio"))
except ImportError:
    np = None

NAMES = "data/text/imperial_campaign_regions_and_settlement_names.txt"


def tree(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file() and ".twex" not in p.parts}


class ModelNames(unittest.TestCase):
    def test_one_line_and_many(self):
        many = "22 serialization::archive 3 0 0\n5 blank 0 0\n8 Peasants 1 1\n25 unit_models/a_lod0.mesh 5\n5 milan\n"
        for text in (many, many.replace("\n", " ")):                            # some tools write it all on one line
            names = parse_modeldb_names(text)
            self.assertLessEqual({"blank", "peasants", "milan"}, names)
            self.assertFalse([n for n in names if "/" in n])


@unittest.skipIf(np is None, "NumPy isn't installed")
class Kit(unittest.TestCase):
    def setUp(self):
        from fixtures import make_mod
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.game = make_mod(Path(t.name) / "game")
        self.out = Path(t.name) / "out"
        self.out.mkdir()
        self.was = tree(self.game)

    def kit(self, *which, **k):
        r = actions.testpack_kit(self.out, str(self.game), list(which), game="m2ex", **k)
        self.assertEqual(tree(self.game), self.was)                             # the game's own files are only read
        return r

    def test_map_kits(self):
        r = self.kit("joined-regions", "larger-map")
        self.assertEqual(([x["test"] for x in r["mods"]], r["left"], r["saved"]), (["joined-regions", "larger-map"], [], False))
        self.assertEqual(list(self.out.iterdir()), [])
        r = self.kit("joined-regions", "larger-map", do_save=True)
        joined, larger = self.out / "twex_test_joined_regions", self.out / "twex_test_larger_map"
        text = (joined / "WHAT-TO-LOOK-FOR.txt").read_text("utf-8")
        for words in (r["mods"][0]["what"], "[   ] walking:", "Start twex_test_joined_regions.bat", "Keep it to yourself"):
            self.assertIn(words, text)
        self.assertTrue((joined / "twex_test_joined_regions.bat").is_file())
        self.assertFalse((joined / ".twex").exists())
        gone = r["mods"][0]["what"].split()[0]
        self.assertNotIn(gone, (joined / "data/world/maps/base/descr_regions.txt").read_text("latin-1"))
        head = lambda p: np.frombuffer((p / "data/world/maps/base/map_regions.tga").read_bytes()[12:16], "<u2")
        self.assertEqual((head(larger) - head(self.game)).tolist(), [16, 12])
        self.assertEqual((larger / NAMES).exists(), (self.game / NAMES).exists())
        again = self.kit("larger-map", do_save=True)
        self.assertIn("is there already", again["left"][0])
        actions.undo(self.out, r["history_entry"])
        self.assertEqual(tree(self.out), {})

    def test_what_cannot_be_made(self):
        r = self.kit("mixed-model")
        self.assertEqual(r["mods"], [])
        self.assertIn("mixed-model: ", r["left"][0])
        with self.assertRaisesRegex(ValueError, "no test nothing"):
            self.kit("nothing")
        with self.assertRaisesRegex(ValueError, "base data"):
            actions.testpack_kit(self.out, None)

    def test_names_are_not_emptied(self):
        """a mod without a names file of its own keeps showing the game's names after a map edit"""
        (self.game / NAMES).unlink(missing_ok=True)
        from twex.studio.edit import mapops
        from twex.studio.edit.mapdoc import MapDoc
        doc = MapDoc(self.game)
        region = next(iter(doc.region_named))
        near = sorted(mapops.neighbours(doc, region), key=lambda q: -q[1])[0][0]
        r = actions.regions_merge(self.game, region, near, do_save=True)
        self.assertTrue(r["saved"])
        self.assertFalse((self.game / NAMES).exists())


if __name__ == "__main__":
    unittest.main()
