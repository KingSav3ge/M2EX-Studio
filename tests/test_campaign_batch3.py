"""Several campaigns in one mod, the unit card list and the real map picture (twex.campaign).

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
"""
from pathlib import Path
import sys
import tempfile
import unittest

from twex import actions
from twex.formats.text import read_text
from twex.mod import Mod

try:
    import numpy as np
    from PIL import Image
    sys.path.insert(0, str(Path(__file__).resolve().parent / "studio"))
except ImportError:
    np = None

CAMP = "data/world/maps/campaign/"
FILES = {
    "data/descr_sm_factions.txt": "faction milan\nculture southern_european\nfaction slave\nculture southern_european\n",
    CAMP + "imperial_campaign/descr_strat.txt": "; made up\r\ncampaign\t\timperial_campaign ; here\r\nplayable\r\n\tmilan\r\nend\r\n",
    CAMP + "imperial_campaign/campaign_script.txt": "script\r\nadd_money milan 5\r\nend_script\r\n",
    CAMP + "imperial_campaign/map.rwm": "made by the game",
    "data/text/campaign_descriptions.txt": "\ufeff{IMPERIAL_CAMPAIGN_TITLE}Grand\r\n{IMPERIAL_CAMPAIGN_MILAN_TITLE}Milan\r\n"
                                           "{IMPERIAL_CAMPAIGN_MILAN_DESCR}A rich\\ncity\r\n",
    "data/export_descr_unit.txt": "type Milan Archers\ndictionary Milan_Archers ; words\ncategory infantry\n"
                                  "soldier archer_m, 60, 0, 1\nownership milan, slave\n",
    "script/modules/a.nut": 'if (name == "later") {}\n',
}


def modeldb() -> str:
    from twex.studio.formats.modeldb import Model, Mount, TextureSet, serialize
    att = "unit_models/att/Gun_"
    m = Model("archer_m", 1.0, [("unit_models/en_archer_lod0.mesh", 6400)],
              [TextureSet("milan", "unit_models/textures/EN Archer_milan.texture",
                          "unit_models/textures/EN_Archer_normal.texture", "unit_sprites/a.spr")],
              [TextureSet("milan", att + "diff.texture", att + "norm.texture", "")],
              [Mount("None", "MTW2_Bowman", "", ["MTW2_Bow_primary"], [])], -1, [0.0] * 6)
    return "22 serialization::archive 3 0 0 0 0 2 0 0\n5 blank " + " ".join(["0"] * 39) + "\n" + serialize(m, m.name)


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name) / "mod"
        for rel, text in FILES.items():
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(text.encode("utf-16-le" if text[0] == "\ufeff" else "utf-8"))

    def state(self):
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*")
                if p.is_file() and ".twex" not in p.parts}


class Campaigns(Base):
    def text(self):
        return read_text(self.root / "data/text/campaign_descriptions.txt")

    def test_copy_rename_and_undo(self):
        was = self.state()
        r = actions.campaigns_new(self.root, "early", title="Early Start", description="Long ago", script=False,
                                  game="m2ex", do_save=True)
        self.assertEqual(r["campaign"], "custom/early")
        new = self.root / CAMP / "custom/early"
        self.assertEqual(sorted(p.name for p in new.iterdir()), ["campaign_script.txt", "descr_strat.txt", "description.txt"])
        self.assertIn(b"campaign\t\tearly ; here\r\n", (new / "descr_strat.txt").read_bytes())
        self.assertNotIn(b"add_money", (new / "campaign_script.txt").read_bytes())
        for line in ("{EARLY_TITLE}Early Start", "{EARLY_MILAN_TITLE}Milan", "{EARLY_MILAN_DESCR}A rich\\ncity",
                     "{IMPERIAL_CAMPAIGN_TITLE}Grand"):
            self.assertIn(line, self.text())
        self.assertEqual(Mod(self.root).campaigns(), ["imperial_campaign", "custom/early"])
        got = {c["campaign"]: c for c in actions.campaigns_list(self.root, game="m2ex")["campaigns"]}
        self.assertEqual((got["custom/early"]["title"], got["custom/early"]["menu"]), ("Early Start", "custom campaigns"))
        mid = self.state()
        r2 = actions.campaigns_rename(self.root, "custom/early", "later", game="m2ex", do_save=True)
        self.assertFalse((new / "descr_strat.txt").exists())
        self.assertNotIn("EARLY", self.text())
        self.assertIn("{LATER_TITLE}Early Start", self.text())
        actions.undo(self.root, r2["history_entry"])
        self.assertEqual(self.state(), mid)
        actions.undo(self.root, r["history_entry"])
        self.assertEqual(self.state(), was)

    def test_refusals(self):
        with self.assertRaisesRegex(ValueError, "stay imperial_campaign"):
            actions.campaigns_rename(self.root, "imperial_campaign", "other", game="m2ex")
        with self.assertRaisesRegex(ValueError, "letters"):
            actions.campaigns_new(self.root, "a b/c", game="m2ex")
        with self.assertRaisesRegex(ValueError, "already"):
            actions.campaigns_new(self.root, "Imperial_Campaign", game="m2ex")

    def test_text(self):
        r = actions.campaigns_text(self.root, faction="milan", game="m2ex")
        self.assertEqual(r["now"], {"title": "Milan", "description": "A rich\\ncity"})
        actions.campaigns_text(self.root, faction="milan", description="One\nTwo", game="m2ex", do_save=True)
        self.assertIn("{IMPERIAL_CAMPAIGN_MILAN_DESCR}One\\nTwo\r\n", self.text())
        self.assertIn("{IMPERIAL_CAMPAIGN_MILAN_TITLE}Milan\r\n", self.text())
        with self.assertRaisesRegex(ValueError, "no faction"):
            actions.campaigns_text(self.root, faction="venice", title="x", game="m2ex")


@unittest.skipIf(np is None, "NumPy or Pillow isn't installed")
class Portraits(Base):
    def test_list(self):
        p = self.root / "data/unit_models/battle_models.modeldb"
        p.parent.mkdir()
        p.write_text(modeldb(), newline="\n")
        out = self.root.parent / "inputfile.txt"
        r = actions.portraits_list(self.root, out, folder="base", game="m2ex")
        self.assertEqual(r["cards"], 2 if len(r["left"]) == 0 else 1)
        self.assertEqual(out.read_text(encoding="utf-8").splitlines()[0],
                         "1\t#milan_archers\tbase\tmilan\t1\t/\t/\ten_archer\tEN Archer_milan\tEN_Archer_normal\tGun_diff\t"
                         "Gun_norm\tmilan\t")
        with self.assertRaisesRegex(ValueError, "there already"):
            actions.portraits_list(self.root, out, game="m2ex")
        self.assertEqual(actions.portraits_list(self.root, units=["nobody"], game="m2ex")["left"], ["nobody: no such unit"])


@unittest.skipIf(np is None, "NumPy or Pillow isn't installed")
class Earth(unittest.TestCase):
    def setUp(self):
        from fixtures import make_mod
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = make_mod(Path(t.name) / "m")

    def test_fit(self):
        from twex.campaign import earth
        from twex.studio.edit import realworld as rw
        box = rw.Box(60, 30, -15, 45)
        pr = rw.Projection(box, 32, 24)
        pts = [(x, y, *(float(v) for v in pr.to_geo(x, y))) for x, y in ((2, 3), (20, 9), (30, 22))]
        got = earth.fit(pts, 32, 24)
        for k in ("north", "south", "west", "east"):
            self.assertAlmostEqual(getattr(got, k), getattr(box, k), 4)
        self.assertEqual([p["km_off"] for p in earth.off_by(got, pts, ["a", "b", "c"], 32, 24)], [0, 0, 0])
        with self.assertRaisesRegex(ValueError, "apart both"):          # both towns are on one row of this map
            actions.earth_fit(self.root, ["Atown=50,1", "Btown=50,30"])
        with self.assertRaisesRegex(ValueError, "no town"):
            actions.earth_fit(self.root, ["Atown=50,1", "Oz=40,30"])
        with self.assertRaisesRegex(ValueError, "latitude"):
            earth.town("Atown=fifty")

    def test_picture_lies_over_the_map(self):
        from twex.studio.edit import realworld as rw
        from twex.studio.edit.mapdoc import MapDoc
        doc = MapDoc(self.root)
        pic, out = self.root.parent / "p.png", self.root.parent / "o.png"
        a = np.zeros((90, 180, 3), np.uint8)                 # two degrees a pixel, evenly: north red, south green
        a[:45] = (255, 0, 0)
        a[45:] = (0, 255, 0)
        Image.fromarray(a).save(pic)
        with self.assertRaisesRegex(ValueError, "isn't known"):
            actions.earth_picture(self.root, pic, 85, -85, -180, 180, out)
        rw.save_box(doc, rw.Box(40, -40, -20, 200 - 40))
        r = actions.earth_picture(self.root, pic, 80, -80, 0, 180, out, plain=True, lines=False)
        with Image.open(out) as im:
            got = np.asarray(im)
        n = r["pixels_per_tile"]
        self.assertEqual(got.shape[:2], (24 * n, 32 * n))
        self.assertEqual(got[5 * n, 0, 3], 0)                # west of the picture: see-through
        self.assertEqual(tuple(got[5 * n, 20 * n]), (255, 0, 0, 255))
        self.assertEqual(tuple(got[18 * n, 20 * n]), (0, 255, 0, 255))
        actions.earth_picture(self.root, pic, 80, -80, 0, 180, self.root.parent / "l.png", plain=True)
        # a town said to be in the south: the picture is bent to have the south there
        self.assertEqual(tuple(got[3 * n + 1, 28 * n + 1]), (255, 0, 0, 255))
        actions.earth_picture(self.root, pic, 80, -80, 0, 180, self.root.parent / "b.png", plain=True, lines=False,
                              towns=["Btown=-30,125"])
        with Image.open(self.root.parent / "b.png") as im:
            self.assertEqual(im.getpixel((28 * n + 1, 3 * n + 1)), (0, 255, 0, 255))


if __name__ == "__main__":
    unittest.main()
