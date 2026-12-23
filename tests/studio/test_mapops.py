"""Delete province, resize, bundle, objects and scatter."""
import hashlib
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from fixtures import make_mod  # noqa: E402
from twex.studio.check import rules  # noqa: E402
from twex.studio.edit import mapops, objects as O, save  # noqa: E402
from twex.studio.edit.mapdoc import MapDoc, StudioError  # noqa: E402


def snapshot(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file() and ".twex" not in p.parts}


class MapOps(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_mod(Path(self.tmp.name))
        # a second campaign sharing the map
        src = self.root / "data/world/maps/campaign/imperial_campaign"
        dst = self.root / "data/world/maps/campaign/second"
        dst.mkdir()
        for f in src.iterdir():
            (dst / f.name).write_bytes(f.read_bytes())
        self.doc = MapDoc(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_delete_province_everywhere_and_undo(self):
        d = self.doc
        self.assertEqual(mapops.neighbours(d, "A_Province"), [("B_Province", 16)])
        res = mapops.delete_province(d, "A_Province", "B_Province")
        self.assertEqual([r.name for r in d.provinces()], ["B_Province"])
        self.assertIsNone(d.names.get("A_Province"))
        self.assertNotIn("Atown", d.lookup.keys())
        self.assertIsNone(d.strat.settlement("A_Province"))
        self.assertIsNone(d.other_strats()["second"].settlement("A_Province"))
        self.assertNotIn("Atown", d.other_lookups()["second"].keys())
        self.assertEqual(d.region_at(5, 5).name, "B_Province")
        self.assertEqual(len(d.markers()), 2)
        self.assertEqual(rules.run(d).count("fatal"), 0)
        names = {c.rel.split("/")[-2] + "/" + c.rel.split("/")[-1] for c in save.plan(d).changes}
        self.assertIn("second/descr_strat.txt", names)
        d.undo()
        self.assertTrue(save.plan(d).empty())
        self.assertFalse(d.unsaved())

    def test_merge_with_its_lists_and_undo(self):
        from twex import actions
        mercs = self.root / "data/world/maps/campaign/imperial_campaign/descr_mercenaries.txt"
        mercs.write_bytes(b"pool one\r\n\tregions A_Province B_Province\r\n")
        nut = self.root / "script/modules/a.nut"
        nut.parent.mkdir(parents=True)
        nut.write_bytes(b'local r = "A_Province"\n')
        orig = snapshot(self.root)
        res = actions.regions_merge(self.root, "A_Province", "B_Province", do_save=True)
        self.assertEqual(res["regions"], 1)
        self.assertEqual(mercs.read_bytes(), b"pool one\r\n\tregions B_Province\r\n")
        self.assertTrue(any(x.startswith("script/modules/a.nut:1") for x in res["left"]), res["left"])
        actions.undo(self.root, res["history_entry"])
        self.assertEqual(snapshot(self.root), orig)
        with self.assertRaises(ValueError):
            actions.regions_merge(self.root, "A_Province", "Nowhere")

    def test_resize_moves_everything_and_undoes(self):
        d, root = self.doc, self.root
        orig = snapshot(root)
        rp = mapops.resize_plan(d, north=2, south=3, west=1, east=-2)
        self.assertEqual((rp.refused, rp.size), ([], (31, 29)))
        e = save.apply(rp.plan)
        d2 = MapDoc(root)
        self.assertEqual((d2.width, d2.height, d2.problems), (31, 29, []))
        self.assertEqual(d2.marker_of("A_Province", "settlement"), (4, 5))
        self.assertEqual([(o.x, o.y) for o in d2.strat.objects], [(6, 23)])
        self.assertEqual([(c.x, c.y) for c in d2.other_strats()["second"].characters()], [(5, 23)])
        self.assertEqual(rules.run(d2).count("fatal"), 0)
        self.assertEqual(mapops.resize_plan(d2, west=-5).refused, ["Aland's settlement at 4,5"])
        save.undo_save(root, e["id"])
        self.assertEqual(snapshot(root), orig)

    def test_resize_needs_saved_work(self):
        O.add(self.doc, "watchtower", 5, 5)
        with self.assertRaises(StudioError):
            mapops.resize_plan(self.doc, north=1)

    def test_bundle(self):
        dest = Path(self.tmp.name) / "b.zip"
        n = mapops.bundle(self.doc, dest)
        names = zipfile.ZipFile(dest).namelist()
        self.assertEqual(n, len(names))
        self.assertIn("reference/map_regions.txt", names)
        self.assertIn("map_regions.tga", names)

    def test_objects_and_scatter(self):
        d = self.doc
        O.add(d, "fort", 10, 5, "fort_wooden", "culture greek")
        with self.assertRaises(StudioError):
            O.add(d, "watchtower", 10, 20)                     # sea
        fort = next(o for o in d.strat.objects if o.kind == "fort")
        O.move(d, fort, 12, 6)
        self.assertEqual(O.objects_at(d, 12, 6)[0].kind, "fort")
        O.delete(d, O.objects_at(d, 12, 6)[0])
        res = O.scatter_plan(d, {"iron": 6}, spacing=3, seed=4)
        self.assertEqual(len(res.placed), 6)
        O.scatter_apply(d, res)
        pts = [d.image_xy(o.x, o.y) for o in d.strat.objects if o.type == "iron"]
        for i, a in enumerate(pts):
            self.assertFalse(d.water[a[1], a[0]])
            for b in pts[i + 1:]:
                self.assertGreaterEqual(max(abs(a[0] - b[0]), abs(a[1] - b[1])), 3)
        self.assertEqual(rules.run(d).count("fatal"), 0)
        while d.undo():
            pass
        self.assertTrue(save.plan(d).empty())


if __name__ == "__main__":
    unittest.main()
