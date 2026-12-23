"""A new campaign on a new map: generated, saved, reopened and checked."""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from fixtures import add_mod_data, make_mod  # noqa: E402
from twit.studio.check import rules  # noqa: E402
from twit.studio.edit import newmap as N, save  # noqa: E402
from twit.studio.edit.mapdoc import MapDoc, StudioError  # noqa: E402
from twit.studio.game import vocab  # noqa: E402


def mod(tmp):
    root = make_mod(Path(tmp))
    add_mod_data(root)
    edu = root / "data/export_descr_unit.txt"
    edu.write_bytes(edu.read_bytes().replace(b"ownership        england\r\n",
                                             b"attributes       sea_faring, general_unit\r\nownership        england\r\n"))
    return root


class NewMap(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = mod(self.tmp.name)
        self.doc = MapDoc(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, **kw):
        spec = N.NewMapSpec("new_lands", width=72, height=56, provinces=9, factions=["england"],
                            title="The New Lands", seed=3, **kw)
        nm = N.build(self.doc, spec)
        plan, notes, warnings = N.plan(self.doc, nm)
        save.apply(plan)
        return nm, plan

    def test_island_campaign(self):
        nm, plan = self.make()
        self.assertEqual(len(nm.provinces), 9)
        base = (self.root / "data/world/maps/base/map_regions.tga").read_bytes()
        d = MapDoc(self.root, "new_lands")
        self.assertTrue(d.own_map)
        self.assertEqual((d.width, d.height), (72, 56))
        self.assertEqual((self.root / "data/world/maps/base/map_regions.tga").read_bytes(), base)
        self.assertEqual(len(d.provinces()), 9)
        self.assertEqual(d.strat.owner(nm.provinces[0].name) in ("england", "slave"), True)
        eng = d.strat.faction("england")
        self.assertEqual(len(eng.settlements), 1)
        self.assertEqual(eng.characters[0].name, "Alfred")
        self.assertIn("Knights", d.strat.doc.text)
        self.assertEqual(d.names.get(nm.provinces[0].name), nm.provinces[0].shown)
        # every settlement has its own province on all four sides
        for m in d.markers():
            if m.kind == "settlement":
                k = d.keys[m.y, m.x + 1]
                self.assertTrue(all(d.keys[b, a] == k for a, b in
                                    ((m.x + 1, m.y), (m.x - 1, m.y), (m.x, m.y + 1), (m.x, m.y - 1))))
        # ports stand where working mods keep them: on the province's own coast
        ports = [m for m in d.markers() if m.kind == "port"]
        self.assertTrue(ports)
        for m in ports:
            self.assertFalse(d.water[m.y, m.x])
            self.assertTrue(any(d.water[b, a] for a, b in ((m.x + 1, m.y), (m.x - 1, m.y), (m.x, m.y + 1),
                                                          (m.x, m.y - 1)) if d.on_map(a, b)))
            self.assertEqual(d.marker_of(m.region, "port"), (m.x, m.y))
        rep = rules.run(d)
        fatal = [f for f in rep.findings if f.severity == "fatal"]       # the rules' worst severity
        self.assertEqual(fatal, [], [f.message for f in fatal][:5])
        self.assertEqual(rep.failed, {})
        # the base map's campaign isn't sharing the new map
        self.assertEqual(d.mod.sharing("new_lands"), ["new_lands"])
        self.assertEqual(MapDoc(self.root, "imperial_campaign").own_map, False)

    def test_save_and_undo_on_own_map(self):
        self.make()
        d = MapDoc(self.root, "new_lands")
        (d.map_dir / "map.rwm").write_bytes(b"x")
        with d.step("paint"):
            d.put("ground_types", [0], vocab.GROUND["swamp"].rgb)
        p = save.plan(d)
        rels = [c.rel for c in p.changes]
        self.assertIn("data/world/maps/campaign/new_lands/map_ground_types.tga", rels)
        self.assertIn("data/world/maps/campaign/new_lands/map.rwm", rels)
        self.assertFalse(any("maps/base" in r for r in rels))

    def test_refusals(self):
        bad = N.check_spec(self.doc, N.NewMapSpec("imperial_campaign", factions=["slave"]))
        self.assertTrue(any("already" in b for b in bad))
        self.assertTrue(any("rebels" in b for b in bad))
        with self.assertRaises(StudioError):
            N.build(self.doc, N.NewMapSpec("x y"))

    def test_picture_land(self):
        from PIL import Image
        img = Image.new("RGB", (200, 150), (20, 60, 200))
        for x in range(30, 170):
            for y in range(25, 125):
                if ((x - 100) / 70) ** 2 + ((y - 75) / 50) ** 2 < 1:
                    img.putpixel((x, y), (120 + (x % 40), 110, 90))
        pic = Path(self.tmp.name) / "land.png"
        img.save(pic)
        nm, _ = self.make(land="picture", picture=pic)
        land = nm.layers["regions"]
        self.assertGreater(len(nm.provinces), 5)

    def test_partition_pieces(self):
        land = np.zeros((40, 60), bool)
        land[5:35, 5:30] = True
        land[10:20, 40:55] = True
        land[2, 58] = True
        owner, notes = N.partition(land, 6)
        self.assertTrue((owner[land] >= 0).all())
        self.assertTrue((owner[~land] < 0).all())
        self.assertEqual(len(set(owner[10:20, 40:55].ravel())), 1 if owner.max() < 6 else 2)
        self.assertTrue(any("islet" in n for n in notes))


if __name__ == "__main__":
    unittest.main()
