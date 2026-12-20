"""check/triage --baseline (findings a known-good copy has too) and wasteland regions (cityless on purpose)."""
from pathlib import Path
import shutil
import tempfile
import unittest

from twex import actions, readable
from twex.formats.regions import parse_regions
from twex.formats.tga import Image, read_tga, write_tga

from . import fixtures_full as ff

REGIONS = "data/world/maps/base/descr_regions.txt"
MAP = "data/world/maps/base/map_regions.tga"
STRAT = "data/world/maps/campaign/imperial_campaign/descr_strat.txt"
DELTA = "Delta_Province\r\n\tDeltatown\r\n\tslave\r\n\tDelta_Rebels\r\n\t120 20 160\r\n\tgold, wine\r\n\t5\r\n\t4\r\n" \
        "\treligions { catholic 100 orthodox 0 }\r\n"


def make_delta_wasteland(root: Path) -> None:
    """Delta becomes a short wasteland record, its settlement goes and its black tile with it."""
    ff.edit(root / REGIONS, DELTA, "Delta_Province\r\n\twasteland\r\n\t120 20 160\r\n")
    text = (root / STRAT).read_bytes().decode("cp1252")
    start = text.index("settlement\r\n{\r\n\tlevel village\r\n\tregion Delta_Province")
    end = text.index("}", start) + 1
    (root / STRAT).write_bytes((text[:start] + text[end:]).encode("cp1252"))
    img = read_tga(root / MAP)
    px = bytearray(img.rgb)
    i = (2 * img.width + 13) * 3
    px[i:i + 3] = bytes((120, 20, 160))
    write_tga(root / MAP, Image(img.width, img.height, bytes(px)))


class Wasteland(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.mod = ff.make_m2ex_mod(Path(self._tmp.name) / "m2")

    def test_short_record_reads(self):
        rs = parse_regions((self.mod / REGIONS).read_bytes().decode("cp1252").replace(
            DELTA, "Delta_Province\r\n\twasteland\r\n\t120 20 160\r\n"))
        self.assertEqual([r.name for r in rs], ["Alpha_Province", "Beta_Province", "Gamma_Province", "Delta_Province"])
        self.assertTrue(rs[3].wasteland)
        self.assertEqual(rs[3].rgb, (120, 20, 160))
        self.assertFalse(rs[2].wasteland)
        self.assertEqual(rs[2].farm_level, 4)

    def test_cityless_on_purpose_is_not_a_finding(self):
        make_delta_wasteland(self.mod)
        codes = {f["code"] for f in actions.check(self.mod)["findings"]}
        self.assertNotIn("map.settlement_missing", codes)
        self.assertNotIn("strat.region_no_settlement", codes)
        # without the wasteland mark the same map is fatal
        ff.edit(self.mod / REGIONS, "Delta_Province\r\n\twasteland\r\n\t120 20 160\r\n", DELTA)
        codes = {f["code"] for f in actions.check(self.mod)["findings"]}
        self.assertIn("map.settlement_missing", codes)

    def test_wastelands_sharing_a_colour_are_a_warning(self):
        ff.edit(self.mod / REGIONS, DELTA, "Delta_Province\r\n\twasteland\r\n\t120 20 160\r\n"
                "Delta_Two\r\n\twasteland\r\n\t120 20 160\r\n")
        found = {f["code"]: f for f in actions.check(self.mod)["findings"]}
        self.assertNotIn("map.colour_twice", found)
        self.assertEqual(found["map.wasteland_colour_twice"]["severity"], "warning")


class Baseline(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        tmp = Path(self._tmp.name)
        self.good = ff.make_m2ex_mod(tmp / "good")
        # the known-good version already has one fatal: two regions share a colour
        ff.edit(self.good / REGIONS, "\t200 180 20\r\n", "\t90 40 30\r\n")
        self.mod = tmp / "now"
        shutil.copytree(self.good, self.mod)
        # this version adds another: a settlement in a region descr_regions.txt doesn't have
        ff.edit(self.mod / STRAT, "region Beta_Province", "region Nowhere_Province")

    def test_findings_the_baseline_has_are_marked(self):
        plain = actions.check(self.mod)
        rep = actions.check(self.mod, baseline=self.good)
        self.assertEqual(rep["counts"], plain["counts"])
        by_code = {}
        for f in rep["findings"]:
            by_code.setdefault(f["code"], set()).add(f["in_baseline"])
        self.assertEqual(by_code["map.colour_twice"], {True})
        self.assertEqual(by_code["strat.region_unknown"], {False})
        bl = rep["baseline"]
        self.assertGreaterEqual(bl["new"]["fatal"], 1)
        self.assertGreaterEqual(bl["also_in_baseline"]["fatal"], 1)
        self.assertFalse(bl["ok"])
        self.assertFalse(rep["findings"][0]["in_baseline"])            # the new ones come first
        self.assertIn("(baseline has it too)", readable.render(rep))
        self.assertIn("Against the baseline", readable.render(rep))

    def test_same_mod_has_nothing_new_and_triage_says_so(self):
        rep = actions.check(self.good, baseline=self.good)
        self.assertTrue(rep["baseline"]["ok"])
        self.assertEqual(rep["baseline"]["gone_count"], 0)
        tri = actions.triage(self.good, baseline=self.good)
        text = " ".join(tri["do_first"])
        self.assertIn("also in the baseline", text)
        self.assertNotIn("first: the game won't load", text)

    def test_gone_lists_what_this_version_fixed(self):
        rep = actions.check(self.good, baseline=self.mod)
        self.assertIn("strat.region_unknown", {f["code"] for f in rep["baseline"]["gone"]})


if __name__ == "__main__":
    unittest.main()
