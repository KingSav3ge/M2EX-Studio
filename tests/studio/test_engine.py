"""The file formats, the map document, painting and saving."""
import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from fixtures import A_RGB, B_RGB, SEA_RGB, make_mod  # noqa: E402
from twex.studio.edit import connect, paint, save, shapes  # noqa: E402
from twex.studio.edit.mapdoc import MapDoc, StudioError  # noqa: E402
from twex.studio.formats import tga  # noqa: E402
from twex.studio.formats.text import TextDoc  # noqa: E402
from twex.studio.game import vocab  # noqa: E402
from twex.studio.game.regions import Region, RegionsFile  # noqa: E402
from twex.studio.game.strat import StratFile  # noqa: E402
from twex.studio.game.terrain import Terrain, block_span, tile_blocks, tile_pixels  # noqa: E402

SAMPLE = Path(os.environ.get("M2EX_SAMPLE_MOD", "/home/claude/work/sample"))


def snapshot(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file() and ".twex" not in p.parts}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_mod(Path(self.tmp.name))
        self.doc = MapDoc(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def tiles(self, *pairs):
        return np.array([p[0] for p in pairs]), np.array([p[1] for p in pairs])


# ---------------------------------------------------------------------------
class Formats(unittest.TestCase):
    def test_tga_round_trips_every_layout(self):
        rng = np.random.default_rng(1)
        for h, w in ((1, 1), (3, 300), (17, 129), (40, 600)):
            a = rng.integers(0, 3, (h, w, 3), dtype=np.uint8) * 80
            a[0, :min(w, 200)] = 7
            for lay in (tga.TgaLayout(2, 24), tga.TgaLayout(10, 24),
                        tga.TgaLayout(10, 32, 8, True, b"id", True),
                        tga.TgaLayout(2, 32, 8), tga.TgaLayout(10, 24, cross_rows=True)):
                data = tga.encode(a, lay)
                back, lay2 = tga.read(data)
                self.assertTrue(np.array_equal(back, a))
                self.assertEqual(tga.encode(back, lay2), data)

    @unittest.skipUnless((SAMPLE / "data/world/maps/base/map_regions.tga").is_file(), "no sample mod")
    def test_game_files_come_back_byte_for_byte(self):
        for p in sorted((SAMPLE / "data/world/maps/base").glob("*.tga")):
            raw = p.read_bytes()
            self.assertEqual(tga.encode(*tga.read(raw)), raw, p.name)
        for p in SAMPLE.rglob("*.txt"):
            raw = p.read_bytes()
            self.assertEqual(TextDoc.decode(raw).encode(), raw, p.name)

    def test_text_edits_keep_line_ends(self):
        d = TextDoc.decode(b"a\r\nb")
        d.replace_span(1, 2, ["q", "r"])
        self.assertEqual(d.encode(), b"a\r\nq\r\nr")
        d = TextDoc.decode(b"a\nb\n")
        d.append(["c"])
        self.assertEqual(d.encode(), b"a\nb\nc\n")
        u = TextDoc.decode("﻿{A}B\r\n".encode("utf-16-le"))
        self.assertTrue(u.utf16)
        self.assertEqual(u.lines[0], "{A}B")

    def test_terrain_edit(self):
        t = Terrain.parse(TextDoc.decode(b"dimensions\r\n{\r\n\twidth  10\r\n\theight  8\r\n}\r\n"))
        self.assertEqual((t.width, t.height), (10, 8))
        t.set("width", 12)
        self.assertIn(b"width  12", t.doc.encode())
        t.set("max_land_height", 900)
        self.assertEqual(Terrain.parse(t.doc).max_land_height, 900)

    def test_tile_blocks_cover_every_pixel_once(self):
        W, H = 5, 4
        for rule, iw, ih in (("centre", 2 * W + 1, 2 * H + 1), ("double", 2 * W, 2 * H), ("tile", W, H)):
            ys, xs = np.mgrid[0:H, 0:W]
            pix, owner = tile_blocks(rule, xs.ravel(), ys.ravel(), iw)
            self.assertEqual(sorted(pix.tolist()), list(range(iw * ih)), rule)
            for i, (x, y) in enumerate(zip(xs.ravel(), ys.ravel())):
                x0, y0, x1, y1 = block_span(rule, x, y)
                want = {yy * iw + xx for yy in range(y0, y1 + 1) for xx in range(x0, x1 + 1)}
                self.assertEqual(set(pix[owner == i].tolist()), want)
                self.assertEqual(set(tile_pixels(rule, [x], [y], iw).tolist()), want)


class RegionsAndStrat(Base):
    def test_regions_read_and_edit(self):
        rf = self.doc.regions_file
        self.assertEqual(rf.names(), ["A_Province", "B_Province"])
        a = rf.get("A_Province")
        self.assertEqual((a.settlement, a.rgb, a.resources, a.farming), ("Atown", A_RGB, ["gold"], 4))
        raw = rf.doc.encode()
        rf.set_field("A_Province", "farming", 2)
        rf.set_field("A_Province", "legion", "Alegion")
        self.assertEqual(rf.get("A_Province").legion, "Alegion")
        rf.set_field("A_Province", "legion", None)
        rf.set_field("A_Province", "farming", 4)
        self.assertEqual(rf.doc.encode(), raw)
        rf.add(Region("Z_Province", "Ztown", "slave", "slave", (1, 2, 3)))
        self.assertEqual(rf.get("Z_Province").resources, [])
        self.assertIn(b"\tnone\r\n", rf.doc.encode())

    def test_m2ex_wasteland_records(self):
        import tempfile
        from twex.studio.formats.text import TextDoc
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "descr_regions.txt"
            p.write_bytes(b"London_Province\r\n\tLondon\r\n\tengland\r\n\tEnglish_Rebels\r\n\t10 20 30\r\n"
                          b"\tnone\r\n\t5\r\n\t3\r\n\treligions { catholic 100 }\r\n"
                          b"Old_Wastes\r\n\twasteland\r\n\tengland\r\n\tEnglish_Rebels\r\n\t40 50 60\r\n"
                          b"\tnone\r\n\t5\r\n\t3\r\n\treligions { catholic 90 }\r\n"
                          b"Sahara_Province\r\n\twasteland\r\n\t80 40 20\r\n")
            rf = RegionsFile(TextDoc.read(p))
            self.assertEqual(rf.problems, [])
            self.assertEqual([(r.name, r.wasteland, r.rgb) for r in rf.regions],
                             [("London_Province", False, (10, 20, 30)), ("Old_Wastes", True, (40, 50, 60)),
                              ("Sahara_Province", True, (80, 40, 20))])
            self.assertEqual(rf.get("Sahara_Province").record_lines(),
                             ["Sahara_Province", "\twasteland", "\t80 40 20"])

    def test_strat_index_and_edits(self):
        st = self.doc.strat
        self.assertEqual([s.region for s in st.settlements()], ["A_Province", "B_Province"])
        self.assertEqual(st.owner("B_Province"), "slave")
        self.assertEqual([(o.kind, o.x, o.y) for o in st.objects], [("resource", 5, 20)])
        c = st.characters()[0]
        self.assertEqual((c.name, c.x, c.y, c.units), ("Bob", 4, 20, 1))
        raw = st.doc.encode()
        st.rename_region("A_Province", "Q_Province")
        self.assertIsNotNone(st.settlement("Q_Province"))
        st.rename_region("Q_Province", "A_Province")
        self.assertEqual(st.doc.encode(), raw)
        st.add_settlement("slave", "C_Province")
        self.assertEqual(st.owner("C_Province"), "slave")
        st.remove_settlement("C_Province")
        self.assertEqual(st.doc.encode(), raw)

    @unittest.skipUnless((SAMPLE / "data/world/maps/base/descr_regions.txt").is_file(), "no sample mod")
    def test_sample_counts(self):
        rf = RegionsFile.read(SAMPLE / "data/world/maps/base/descr_regions.txt")
        self.assertEqual(len(rf.regions), 234)
        st = StratFile.read(SAMPLE / "data/world/maps/campaign/imperial_campaign/descr_strat.txt")
        self.assertEqual((len(st.factions), len(st.settlements()), len(st.characters())), (34, 234, 336))
        kinds = [o.kind for o in st.objects]
        self.assertEqual((kinds.count("resource"), kinds.count("fort"), kinds.count("watchtower")),
                         (1139, 102, 295))


class Connect(unittest.TestCase):
    def test_labels_match_a_flood_fill(self):
        rng = np.random.default_rng(0)
        for _ in range(150):
            h, w = rng.integers(1, 25, 2)
            m = rng.random((h, w)) < rng.random()
            lab, n = connect.label(m)
            ref = np.zeros((h, w), int)
            k = 0
            for y in range(h):
                for x in range(w):
                    if m[y, x] and not ref[y, x]:
                        k += 1
                        stack = [(y, x)]
                        ref[y, x] = k
                        while stack:
                            a, b = stack.pop()
                            for c, d in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
                                if 0 <= c < h and 0 <= d < w and m[c, d] and not ref[c, d]:
                                    ref[c, d] = k
                                    stack.append((c, d))
            self.assertEqual(n, k)
            self.assertEqual(len(set(zip(lab[m].tolist(), ref[m].tolist()))), n)

    def test_touching_edge(self):
        m = np.ones((5, 5), bool)
        m[1:4, 1:4] = False
        m[2, 2] = True
        self.assertFalse(connect.touching_edge(m)[2, 2])
        self.assertTrue(connect.touching_edge(m)[0, 0])


# ---------------------------------------------------------------------------
class Document(Base):
    def test_open(self):
        d = self.doc
        self.assertEqual((d.width, d.height), (32, 24))
        self.assertEqual(d.problems, [])
        self.assertEqual(d.sea_key(), vocab.pack(SEA_RGB))
        self.assertEqual(int(d.water.sum()), 32 * 8)
        self.assertEqual(d.marker_of("A_Province", "settlement"), (3, 3))
        self.assertEqual(d.marker_of("B_Province", "port"), (28, 15))
        self.assertEqual(d.label("A_Province"), "Aland")
        self.assertFalse(d.unsaved())
        self.assertTrue(save.plan(d).empty())

    def test_accepts_the_data_folder(self):
        self.assertEqual(MapDoc(self.root / "data").mod.root, self.root.resolve())

    def test_failed_step_leaves_no_trace(self):
        d = self.doc
        before = d.layers["regions"].pixels.copy()
        with self.assertRaises(StudioError):
            with d.step("broken"):
                paint._write(d, "regions", *self.tiles((10, 10)), B_RGB)
                raise StudioError("no")
        self.assertTrue(np.array_equal(before, d.layers["regions"].pixels))
        self.assertFalse(d.undo_steps)

    def test_listeners_hear_one_change_per_step(self):
        heard = []
        self.doc.listeners.append(heard.append)
        paint.fill(self.doc, "regions", shapes.rect((10, 4), (20, 8), 32, 24), B_RGB)
        self.assertEqual(len(heard), 1)
        self.assertEqual(heard[0].box, (10, 4, 15, 8))
        self.assertIn("regions", heard[0].layers)


class Painting(Base):
    def test_province_colour_by_name_and_undo(self):
        d = self.doc
        rgb = paint.colour_for(d, "regions", "B_Province")
        res = paint.fill(d, "regions", shapes.rect((2, 5), (6, 7), 32, 24), rgb, "paint")
        self.assertEqual(res.changed, 15)
        self.assertEqual(d.region_at(4, 6).name, "B_Province")
        d.undo()
        self.assertEqual(d.region_at(4, 6).name, "A_Province")
        d.redo()
        self.assertEqual(d.region_at(4, 6).name, "B_Province")

    def test_markers_are_never_painted_over(self):
        d = self.doc
        res = paint.fill(d, "ground_types", shapes.rect((0, 0), (31, 15), 32, 24),
                         vocab.GROUND["hills"].rgb)
        self.assertEqual(res.protected, 3)
        self.assertEqual(d.colour_at("ground_types", 3, 3), vocab.GROUND["fertility_medium"].rgb)
        res = paint.fill(d, "regions", shapes.rect((0, 0), (31, 23), 32, 24), B_RGB)
        self.assertEqual(len(d.markers()), 3)

    def test_closed_layers_refuse_meaningless_colours(self):
        with self.assertRaises(StudioError):
            paint.colour_for(self.doc, "ground_types", "1 2 3")
        with self.assertRaises(StudioError):
            paint.colour_for(self.doc, "regions", "Nowhere_Province")
        self.assertEqual(paint.colour_for(self.doc, "heights", "40 40 40"), (40, 40, 40))

    def test_over_empty_and_same(self):
        d = self.doc
        paint.fill(d, "regions", shapes.rect((0, 10), (31, 20), 32, 24), A_RGB, over="empty")
        self.assertEqual(d.region_at(20, 18).name, "A_Province")      # was sea
        self.assertEqual(d.region_at(20, 12).name, "B_Province")      # was B, left
        d.undo()
        paint.fill(d, "regions", shapes.rect((0, 0), (31, 23), 32, 24), SEA_RGB,
                   over="same", seed=(20, 5))
        self.assertIsNone(d.region_at(20, 5))
        self.assertEqual(d.region_at(5, 5).name, "A_Province")

    def test_water_and_land(self):
        d = self.doc
        t = shapes.rect((4, 5), (6, 6), 32, 24)
        paint.water(d, t)
        self.assertTrue(d.water[5, 4])
        self.assertIsNone(d.region_at(4, 5))
        self.assertEqual(d.colour_at("ground_types", 4, 5), (128, 0, 0))
        paint.make_land(d, t)
        self.assertFalse(d.water[5, 4])
        self.assertEqual(d.colour_at("heights", 4, 5), (24, 24, 24))
        self.assertEqual(d.colour_at("ground_types", 4, 5), vocab.GROUND["fertility_medium"].rgb)

    def test_heights_change_land_only(self):
        d = self.doc
        t = shapes.rect((0, 14), (31, 17), 32, 24)          # coast: rows 14-15 land, 16-17 sea
        paint.heights(d, t, "raise", 10)
        self.assertEqual(paint.height_at(d, 5, 14), 80)
        self.assertIsNone(paint.height_at(d, 5, 17))
        self.assertEqual(d.colour_at("heights", 5, 17), (0, 0, 200))
        paint.heights(d, t, "lower", 500)
        self.assertEqual(paint.height_at(d, 5, 14), 1)       # never down into the sea
        paint.heights(d, t, "set", level=100)
        paint.heights(d, self.tiles((5, 15)), "set", level=200)
        paint.heights(d, self.tiles((5, 15)), "smooth", 100)
        self.assertLess(paint.height_at(d, 5, 15), 200)

    def test_marker_rules(self):
        d = self.doc
        paint.place_marker(d, "A_Province", "settlement", 5, 5)
        self.assertEqual(d.marker_of("A_Province", "settlement"), (5, 5))
        self.assertEqual(d.region_at(3, 3).name, "A_Province")     # old pixel back to A
        with self.assertRaises(StudioError):
            paint.place_marker(d, "A_Province", "settlement", 20, 5)   # B's tile
        paint.fill(d, "features", self.tiles((6, 6)), vocab.FEATURE["river"].rgb)
        with self.assertRaises(StudioError):
            paint.place_marker(d, "A_Province", "settlement", 6, 6)    # river
        with self.assertRaises(StudioError):
            paint.place_marker(d, "A_Province", "port", 8, 8)          # inland
        paint.place_marker(d, "A_Province", "port", 8, 15)            # coast
        self.assertEqual(d.marker_of("A_Province", "port"), (8, 15))

    def test_enclosure_fills_only_what_the_stroke_closes(self):
        d = self.doc
        ring = shapes.polygon([(4, 4), (12, 4), (12, 12), (4, 12)], 32, 24, outline=1)
        # a lake already closed in by B stays as it is
        lake_ring = shapes.rect((20, 4), (24, 8), 32, 24, outline=1)
        paint.fill(d, "regions", lake_ring, A_RGB)
        paint.fill(d, "regions", self.tiles((22, 6)), SEA_RGB)
        inside, note = paint.enclosed(d, "regions", vocab.pack(B_RGB), ring)
        self.assertEqual(note, "")
        got = set(zip(inside[0].tolist(), inside[1].tolist()))
        self.assertIn((8, 8), got)
        self.assertNotIn((22, 6), got)
        self.assertEqual(len(got), 7 * 7)

    def test_new_province_and_recolour(self):
        d = self.doc
        reg = paint.new_province(d, paint.NewProvince("C_Province", "Ctown", shown="Cland"))
        first = reg.rgb
        self.assertEqual(d.label("C_Province"), "Cland")
        self.assertEqual(d.owner("C_Province"), "slave")
        self.assertIn("Ctown", d.lookup.keys())
        paint.fill(d, "regions", shapes.rect((4, 6), (8, 9), 32, 24), reg.rgb)
        paint.recolour(d, "C_Province", (11, 22, 33))
        self.assertEqual(d.region_at(5, 7).rgb, (11, 22, 33))
        self.assertEqual(d.regions_file.get("C_Province").rgb, (11, 22, 33))
        with self.assertRaises(StudioError):
            paint.recolour(d, "C_Province", A_RGB)
        d.undo()                                                     # recolour
        self.assertEqual(d.region_at(5, 7).rgb, first)
        d.undo()
        d.undo()                                                     # the province itself
        self.assertIsNone(d.regions_file.get("C_Province"))
        self.assertIsNone(d.strat.settlement("C_Province"))
        self.assertTrue(save.plan(d).empty())

    def test_copy_and_paste(self):
        d = self.doc
        clip = paint.copy_area(d, (0, 12, 10, 20), ["regions", "heights", "ground_types"])
        self.assertEqual(clip.size, (11, 9))
        res = paint.paste_area(d, clip, 18, 0, keep_sea=True)
        self.assertGreater(res.changed, 0)
        self.assertEqual(d.region_at(20, 1).name, "A_Province")
        self.assertEqual(d.region_at(20, 7).name, "B_Province")      # copy's sea left the map alone
        self.assertEqual(len(d.markers()), 3)
        d.undo()
        paint.paste_area(d, clip.flipped(True), 18, 0, keep_sea=False)
        self.assertTrue(d.water[7, 20])

    def test_warnings(self):
        d = self.doc
        res = paint.fill(d, "regions", shapes.rect((0, 6), (15, 6), 32, 24), B_RGB)
        self.assertTrue(any(w.rule == "province.pieces" for w in res.warnings))
        res = paint.fill(d, "regions", self.tiles((3, 2), (2, 3), (4, 3), (3, 4)), B_RGB)
        self.assertTrue(any(w.rule == "settlement.owner" for w in res.warnings))
        river = vocab.FEATURE["river"].rgb
        res = paint.fill(d, "features", self.tiles((10, 10), (11, 11)), river)
        rules = {w.rule for w in res.warnings}
        self.assertIn("river.diagonal", rules)
        self.assertIn("river.no_source", rules)


class Saving(Base):
    def test_save_reopen_and_undo(self):
        d, root = self.doc, self.root
        orig = snapshot(root)
        paint.new_province(d, paint.NewProvince("C_Province", "Ctown"))
        paint.fill(d, "regions", shapes.rect((5, 10), (9, 14), 32, 24),
                   paint.colour_for(d, "regions", "C_Province"))
        paint.place_marker(d, "C_Province", "settlement", 7, 12)
        p = save.plan(d)
        self.assertEqual({c.rel.split("/")[-1] for c in p.changes},
                         {"map_regions.tga", "descr_regions.txt", "descr_strat.txt", "map.rwm",
                          "imperial_campaign_regions_and_settlement_names.txt",
                          "descr_regions_and_settlement_name_lookup.txt"})
        entry = save.save(d, "new province")
        self.assertFalse(d.unsaved())
        after = snapshot(root)
        d2 = MapDoc(root)
        self.assertEqual(d2.marker_of("C_Province", "settlement"), (7, 12))
        self.assertEqual(save.undo_conflicts(root, entry["id"]), [])
        save.undo_save(root, entry["id"])
        self.assertEqual(snapshot(root), orig)
        save.undo_save(root, save.history(root)[0]["id"])
        self.assertEqual(snapshot(root), after)

    def test_only_painted_layers_are_written(self):
        paint.fill(self.doc, "ground_types", self.tiles((1, 1)), vocab.GROUND["hills"].rgb)
        rels = [c.rel for c in save.plan(self.doc).changes]
        self.assertEqual([r.split("/")[-1] for r in rels], ["map_ground_types.tga", "map.rwm"])

    def test_paint_then_undo_saves_nothing(self):
        paint.fill(self.doc, "regions", self.tiles((1, 1)), B_RGB)
        self.doc.undo()
        self.assertTrue(save.plan(self.doc).empty())

    def test_conflict_reported(self):
        paint.fill(self.doc, "regions", self.tiles((1, 1)), B_RGB)
        e = save.save(self.doc)
        reg = self.root / "data/world/maps/base/descr_regions.txt"
        tgaf = self.root / "data/world/maps/base/map_regions.tga"
        tgaf.write_bytes(tgaf.read_bytes() + b"x")
        self.assertEqual(save.undo_conflicts(self.root, e["id"]), ["data/world/maps/base/map_regions.tga"])
        self.assertTrue(reg.is_file())


@unittest.skipUnless((SAMPLE / "data/world/maps/base/map_regions.tga").is_file(), "no sample mod")
class SampleMod(unittest.TestCase):
    def test_open_paint_and_plan(self):
        d = MapDoc(SAMPLE)
        self.assertEqual((d.width, d.height), (510, 487))
        self.assertEqual(len(d.provinces()), 234)
        self.assertTrue(save.plan(d).empty())
        r = d.provinces()[10]
        ys, xs = np.nonzero(d.keys == r.key)
        x, y = int(xs[len(xs) // 2]), int(ys[len(ys) // 2])
        paint.heights(d, (np.array([x]), np.array([y])), "raise", 3)
        p = save.plan(d)
        self.assertEqual([c.rel.split("/")[-1] for c in p.changes][:1], ["map_heights.tga"])
        d.undo()
        self.assertTrue(save.plan(d).empty())


if __name__ == "__main__":
    unittest.main()
