"""The campaign map in 3D and models of their own for places and bridges (twex.campaign.map3d, places).

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
"""
from pathlib import Path
import struct
import sys
import tempfile
import unittest

from twex import actions
from twex.anim import cas, casgeo
from twex.script import nutcheck

try:
    import numpy as np
    from PIL import Image
except ImportError:
    np = None
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent / "studio"))

RED, BLUE, GREEN, WHITE = (230, 10, 10), (10, 10, 230), (10, 230, 10), (250, 250, 250)
STRAT = "data/models_strat/residences"
CULTURES = """culture southern_european
{
village
{
 normal %(s)s/village.CAS, base
}
}
fort %(s)s/fort.cas, base
fort_wall %(s)s/walls.cas
fishing_village %(s)s/fishing.cas, base
port_land %(s)s/quay.cas, base
port_sea %(s)s/dock.cas,
watchtower %(s)s/tower.cas, base
""" % {"s": STRAT}


def model(colour="red", size=0.8, east=0.0, inside=None):
    """A standing model: a box, longer to the east when asked, with a picture of one colour."""
    s = size / 2
    v = [(x, y, z) for x in (-s, s + east) for y in (0.0, size) for z in (-s, s)]
    f = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (1, 5, 7), (1, 7, 3), (0, 2, 6), (0, 6, 4)]
    a = cas.new_anim(["Scene Root"], [-1], [[]], [[]], [(0.0, 0.0, 0.0)], 1)
    a.version = 3.18
    box = casgeo.GeoObject("rigid", "town", 0, positions=v, faces=f)
    a.chunks.append(casgeo.make_chunk([box], casgeo.RIGID, 3.18))
    name = f"\\textures\\{colour}.tga".encode() + b"\0"
    body = struct.pack("<iiB", 1, 1, 1 if inside else 0) + name + (inside or b"") + struct.pack("<14f", *[1.0] * 14) + b"\1"
    a.chunks.append(cas.Chunk(5, struct.pack("<Ii", len(body) + 8, 5) + body))
    return cas.to_bytes(a)


def tga(colour):
    import io
    b = io.BytesIO()
    Image.new("RGB", (8, 8), colour).save(b, "TGA")
    return b.getvalue()


@unittest.skipIf(np is None, "NumPy or Pillow isn't installed")
class Map3d(unittest.TestCase):
    def setUp(self):
        from fixtures import make_mod
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = Path(t.name)
        self.root = make_mod(self.tmp / "m")
        put = self.put
        put("data/descr_sm_factions.txt", b"faction slave\r\nculture southern_european\r\nprimary_colour red 200, green 0, blue 200\r\n")
        put("data/descr_cultures.txt", CULTURES.encode())
        put("data/descr_sm_resources.txt", b"type gold\r\nitem data/models_strat/gold.cas\r\n")
        for n, c in (("village.cas", "red"), ("fishing.cas", "blue"), ("quay.cas", "blue"), ("dock.cas", "green"), ("fort.cas", "red"),
                     ("walls.cas", "green"), ("tower.cas", "white")):
            put(f"{STRAT}/{n}", model(c))
        put("data/models_strat/gold.cas", model("green", 0.4))
        for d in (f"{STRAT}/textures", "data/models_strat/textures"):
            for n, c in (("red", RED), ("blue", BLUE), ("green", GREEN), ("white", WHITE)):
                put(f"{d}/{n}.tga", tga(c))
        p = self.root / "data/world/maps/campaign/imperial_campaign/descr_strat.txt"
        p.write_bytes(p.read_bytes().replace(b"resource gold, 5, 20\r\n",
                                             b"resource gold, 5, 20\r\nfort 10 18 stone_fort_a culture southern_european\r\nwatchtower 14 18\r\n"))
        self.a = dict(game="m2ex")
        self.disk = self.tmp / "mine"
        (self.disk / "textures").mkdir(parents=True)
        (self.disk / "big tower.cas").write_bytes(model("white", 0.6, east=1.0))
        (self.disk / "textures/white.tga").write_bytes(tga(WHITE))

    def put(self, rel, data):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def state(self):
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*") if p.is_file() and ".twex" not in p.parts}

    def shot(self, at, **k):
        out = self.tmp / f"{len(list(self.tmp.iterdir()))}.png"
        r = actions.map3d_picture(self.root, out, at, width=240, height=200, **k, **self.a)
        with Image.open(out) as im:
            return r, np.asarray(im.convert("RGB")).astype(int)

    @staticmethod
    def of(pic, colour):
        """where a plain colour is: (rows, columns)"""
        k = int(np.argmax(colour))
        rest = np.delete(pic, k, 2).max(2)
        return np.nonzero((pic[..., k] > 100) & (rest < 40))

    # -- the map ------------------------------------------------------------------------------
    def test_picture(self):
        r, pic = self.shot("Atown", span=10, pitch=80)
        self.assertEqual((r["middle"], r["map"], r["settlements"], r["drawn_as"]), ([3, 20], [32, 24], ["Atown"], "models"))
        self.assertEqual(r["places_drawn"], {"settlement": 1, "port": 0, "fort": 1, "watchtower": 0, "resource": 1})
        rows, cols = self.of(pic, RED)
        self.assertLess(abs(cols.mean() - 120), 12)                  # the settlement in the middle, a box 0.8 tiles wide
        self.assertAlmostEqual(np.ptp(cols), 0.8 * 24, delta=3)
        self.assertGreater(self.of(pic, GREEN)[1].mean(), 150)       # the gold is two tiles east of it
        # turned to look south, east is on the left
        self.assertLess(self.of(self.shot("Atown", span=10, pitch=80, yaw=180)[1], GREEN)[1].mean(), 90)
        self.assertEqual(self.of(self.shot("Atown", span=10, kinds=["port"])[1], RED)[0].size, 0)

    def test_sea_and_port(self):
        r, pic = self.shot("port:B_Province", span=12, pitch=85)
        self.assertEqual(r["middle"], [28, 8])
        self.assertGreater(pic[185, 60, 2], pic[185, 60, 0] + 30)       # south of the port is the sea
        self.assertLess(pic[60, 60, 2], pic[60, 60, 1])                 # north is land
        world = self.world()
        p = world.find("port:Btown")
        self.assertEqual((p.turn, p.dock, p.models), (0.0, (0, -1), (f"{STRAT}/fishing.cas",)))        # as made, a dock lies south
        d = self.root / "data/world/maps/campaign/imperial_campaign/descr_strat.txt"
        d.write_bytes(d.read_bytes().replace(b"\tregion B_Province\r\n", b"\tregion B_Province\r\n\tbuilding\r\n\t{\r\n\t\ttype port_x port\r\n\t}\r\n"))
        self.assertEqual(self.world().find("port:Btown").models, (f"{STRAT}/quay.cas", f"{STRAT}/dock.cas"))
        rows, _c = self.of(self.shot("port:B_Province", span=12, pitch=85)[1], GREEN)
        self.assertGreater(rows.mean(), 112)                            # and the dock on the sea tile

    def world(self):
        from twex.campaign import places
        return places._world(self.root, None, "m2ex", None)[3]

    def test_colours_heights_and_words(self):
        from twex.campaign import map3d
        w = self.world()
        self.assertAlmostEqual(w.height(3.5, 20.5), 70 / 255 * 1000 * 0.0006, 5)
        self.assertEqual(w.height(10, 2), 0)
        own = w.ground(0, 9, 32, 24, 4, "owners", borders=False)
        land = w.ground(0, 9, 32, 24, 4, "land", borders=False)
        self.assertTrue((own[:, :, 0].mean() > own[:, :, 1].mean()) and land[:, :, 1].mean() > land[:, :, 0].mean())
        regions = w.ground(0, 9, 32, 24, 8, "regions", borders=True)
        self.assertGreater(np.abs(regions[20, 20].astype(int) - regions[20, 236]).max(), 10)
        self.assertEqual(self.shot("", span=500)[0]["drawn_as"], "models")          # no more than the map: 38 tiles
        big = map3d.View(16, 12, 200)
        self.assertEqual(len(map3d.scene(w, big, 200, 100)), 6)                     # the ground, and pins of five kinds
        for bad, words in (("Nowhere", "no settlement nowhere"), ("9,9", "nothing of the kind"), ("fort:Atown", "as its tile")):
            with self.assertRaisesRegex(ValueError, words):
                actions.map3d_picture(self.root, at=bad if not bad[0].isdigit() else "fort:9,9", **self.a)

    def test_click(self):
        from twex.campaign import map3d
        w = self.world()
        v = map3d.View(3, 20, 12)
        self.assertEqual(map3d.at_picture(w, v, 240, 200, 120, 98).kind, "settlement")
        self.assertEqual(map3d.at_picture(w, v, 240, 200, 160, 98).kind, "resource")
        self.assertIsNone(map3d.at_picture(w, v, 240, 200, 20, 190))
        e, n = map3d.under(map3d.View(0, 0, 10, yaw=0, pitch=90), 2, 3)
        self.assertTrue(abs(e - 2) < 0.05 and abs(n - 3) < 0.05)

    # -- models of their own ----------------------------------------------------------------------
    def test_place(self):
        before = self.state()
        r = actions.places_set(self.root, "Atown", str(self.disk / "big tower.cas"), turn=90, size=0.5, **self.a)
        self.assertEqual(self.state(), before)
        self.assertEqual((r["model"], r["how"], r["place"]["tile"]), ("data/models_strat/own/settlement_a_province/settlement_a_province.cas",
                                                                      "instead", [3, 20]))
        r = actions.places_set(self.root, "Atown", str(self.disk / "big tower.cas"), turn=90, size=0.5, do_save=True, **self.a)
        text = (self.root / "script/modules/twex_places.nut").read_text()
        self.assertIn('{ kind = "settlement", place = "A_Province", x = 3, y = 20, how = "instead", model = "' + r["model"], text)
        self.assertEqual([x for x in nutcheck.check_text(text) if x.get("severity") != "info"], [])
        a = cas.read(self.root / r["model"])
        self.assertEqual(casgeo.materials(a), ["\\textures\\white.tga"])
        self.assertTrue((self.root / r["model"]).parent.joinpath("textures/white.tga").is_file())
        v = np.array(casgeo.posed(a)[0])
        # it was 1.6 long to the east and 0.6 deep: half of that, and turned clockwise the long side goes south
        np.testing.assert_allclose(v.min(0), (-0.15, 0, -0.65), atol=1e-5)
        np.testing.assert_allclose(v.max(0), (0.15, 0.3, 0.15), atol=1e-5)
        s = actions.places_show(self.root, own=True, **self.a)
        self.assertEqual([(p["place"], p["own"][0]["model"]) for p in s["places"]], [("A_Province", r["model"])])
        self.assertEqual((s["findings"], s["counts"]["fort"]), ([], 1))
        self.assertEqual(self.of(self.shot("Atown", span=10, pitch=80)[1], RED)[0].size, 0)       # the map shows the new one
        # the settlement moves: the model stays behind, and the list says so
        reg = self.root / "data/world/maps/base/map_regions.tga"
        with Image.open(reg) as im:
            px = np.asarray(im.convert("RGB")).copy()
        px[3, 3], px[3, 5] = px[2, 2], (0, 0, 0)
        Image.fromarray(px).save(reg, compression="tga_rle")
        self.assertIn("no settlement stands", actions.places_show(self.root, **self.a)["findings"][0]["message"])
        done = actions.places_clear(self.root, "3,20", do_save=True, **self.a)
        now = self.state()
        self.assertEqual(set(now), set(before))                          # the script and the copied model are gone
        actions.undo(self.root, done["history_entry"])
        self.assertIn(r["model"], self.state())

    def test_fort_port_and_scenery(self):
        r = actions.places_set(self.root, "10,18", f"{STRAT}/tower.cas", do_save=True, **self.a)
        self.assertEqual((r["model"], r["second"]), (f"{STRAT}/tower.cas", f"{STRAT}/walls.cas"))        # the mod's own: no copy
        self.assertFalse((self.root / "data/models_strat/own").exists())
        r = actions.places_set(self.root, "port:Btown", f"{STRAT}/tower.cas", str(self.disk / "big tower.cas"), do_save=True, **self.a)
        self.assertTrue(r["second"].endswith("port_b_province_2.cas"))
        actions.places_set(self.root, "scenery:20,20", str(self.disk / "big tower.cas"), name="Old Tower", lift=0.1, do_save=True, **self.a)
        actions.places_set(self.root, "Btown", f"{STRAT}/tower.cas", also=True, picture=str(self.disk / "textures/white.tga"), do_save=True, **self.a)
        s = actions.places_show(self.root, own=True, **self.a)
        self.assertEqual(sorted((p["kind"], p["own"][0]["how"]) for p in s["places"]),
                         [("fort", "instead"), ("port", "instead"), ("scenery", "alone"), ("settlement", "also")])
        with self.assertRaisesRegex(ValueError, "another place uses"):
            actions.places_set(self.root, "Atown", str(self.disk / "big tower.cas"), name="old tower", **self.a)
        with self.assertRaisesRegex(ValueError, "second model"):
            actions.places_set(self.root, "Atown", f"{STRAT}/tower.cas", f"{STRAT}/tower.cas", **self.a)
        with self.assertRaisesRegex(ValueError, "isn't in the mod"):
            actions.places_set(self.root, "Atown", "models_strat/none.cas", **self.a)
        actions.places_clear(self.root, all_=True, do_save=True, **self.a)
        self.assertFalse((self.root / "script/modules/twex_places.nut").exists())
        self.assertFalse(any((self.root / "data/models_strat/own").rglob("*.cas")))

    def test_where_the_script_goes(self):
        self.put("script/modules/00_compat.nut", b"// loader\n")
        actions.places_set(self.root, "Atown", f"{STRAT}/tower.cas", do_save=True, **self.a)
        self.assertTrue((self.root / "script/m2ex/twex_places.nut").is_file())
        self.put("script/m2ex/twex_places.nut", b"// somebody's own\n")
        with self.assertRaisesRegex(ValueError, "didn't make it"):
            actions.places_show(self.root, **self.a)

    def test_bridge(self):
        d = "data/terrain/aerial_map/bridges"
        self.put(f"{d}/bridge_stone.cas", model("red", 0.8))
        before = self.state()
        r = actions.places_bridge(self.root, "stone", str(self.disk / "big tower.cas"), do_save=True, **self.a)
        self.assertEqual(r["tiles"], {"new": [1.6, 0.6, 0.6], "now": [0.8, 0.8, 0.8]})
        self.assertEqual(casgeo.materials(cas.read(self.root / d / "bridge_stone.cas")), ["\\textures\\own_stone_white.tga"])
        self.assertTrue((self.root / d / "textures/own_stone_white.tga").is_file())
        done = r["history_entry"]
        r = actions.places_bridge(self.root, "stone", str(self.disk / "big tower.cas"), size=0.3, **self.a)
        self.assertIn("tiles long", r["warnings"][0])
        actions.undo(self.root, done)
        self.assertEqual(self.state(), before)

    def test_models_themselves(self):
        plain = cas.parse(model())
        self.assertEqual(cas.to_bytes(plain), model())
        casgeo.place(plain, 1, 0, 0)
        casgeo.retexture(plain, {0: "\\textures\\a longer name.tga"})
        again = cas.parse(cas.to_bytes(plain))
        self.assertEqual((casgeo.materials(again), again.warnings), (["\\textures\\a longer name.tga"], []))
        held = cas.parse(model("x", inside=tga(GREEN)[:18 + 192]))
        self.assertEqual(list(casgeo.pictures_inside(held)), [0])
        with self.assertRaisesRegex(casgeo.GeoError, "inside the model"):
            casgeo.retexture(held, {0: "y.tga"})
        r = actions.models_show(self.root, f"{STRAT}/tower.cas", out=self.tmp / "t.png", width=60, height=60, **self.a)
        self.assertEqual((r["size_in_tiles"], r["textures"]), ([0.8, 0.8, 0.8], ["\\textures\\white.tga"]))
        self.assertTrue((self.tmp / "t.png").is_file())


if __name__ == "__main__":
    unittest.main()
