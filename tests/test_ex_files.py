"""descr_pip_backgrounds_ex.txt and battle map saves (map.wfc)."""
import struct
import unittest

from twit import actions
from twit.formats import pipbg, wfc

from .test_check import Base

PIPS = """; pips
pip_background_opacity 110
pip_background_colour 0 0 0
pip_background pip_catholic.tga 140
pip_background pip_islam.tga 140 8 24 12
pip_background pip_islam.tga 90
pip_background_scope label 200
pip_background_scope ribbon 200
pip_background_opacity 300
pip_background_colour 0 0
pip_backdrop 1
"""


class Pips(unittest.TestCase):
    def test_lines(self):
        rep = pipbg.check(PIPS, "m2ex")
        codes = [f["code"] for f in rep["findings"]]
        self.assertEqual(set(rep["pips"]), {"pip_catholic.tga", "pip_islam.tga"})
        self.assertEqual(codes.count("pipbg.value"), 2)
        self.assertEqual(codes.count("pipbg.scope"), 2)           # ribbon; label on M2EX
        self.assertIn("pipbg.twice", codes)
        self.assertIn("pipbg.line_unknown", codes)
        self.assertEqual(pipbg.check(PIPS.split("pip_background_scope ribbon")[0], "rex")["findings"][0]["code"],
                         "pipbg.twice")


def _sr(count=3, ver=5):
    rec = b"SR" + struct.pack("<H", ver) + struct.pack("<4i", 0, 0, 1, 1) + bytes([0, 0])
    if ver >= 6:
        rec += b"\0"
    rec += struct.pack("<4f", 0, 0, 1, 1) + struct.pack("<I", count)
    return rec + b"".join(struct.pack("<I", 1000 + i) for i in range(count))


def _map(fat: bool):
    road = b"\x01" + struct.pack("<I", 1) + struct.pack("<I", 3) + (struct.pack("<QQ", 0, 0) if fat
                                                                     else struct.pack("<II", 0, 0))
    return b"TOPO" + b"\0" * 40 + road + _sr() + _sr(ver=6)


class Wfc(unittest.TestCase):
    def test_road_counts(self):
        self.assertEqual(wfc.check(_map(False)), [])
        got = wfc.check(_map(True))
        self.assertEqual(got[0]["code"], "wfc.road_counts")
        self.assertIn("8 surplus bytes", got[0]["message"])
        self.assertEqual(wfc.check(b"NOPE")[0]["code"], "wfc.not_topo")


class InCheck(Base):
    def test_rules(self):
        d = self.m2 / "data"
        (d / "descr_pip_backgrounds_ex.txt").write_text(PIPS)
        m = d / "world/maps/battle/custom/broken_ford"
        m.mkdir(parents=True)
        (m / "map.wfc").write_bytes(_map(True))
        got = {f["code"] for f in actions.check(self.m2, only=["files"])["findings"]}
        self.assertTrue({"pipbg.value", "pipbg.scope", "wfc.road_counts"} <= got, got)


if __name__ == "__main__":
    unittest.main()
