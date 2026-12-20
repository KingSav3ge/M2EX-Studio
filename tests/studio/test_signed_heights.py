"""Signed heights: map_heights.hgt read, shown, painted, undone and saved.

The small fixture is the test mod from fixtures.py (32 x 24 tiles, sea along
the bottom third) with a 65 x 49 HGT beside its TGA: land samples positive
and fractional, sea samples negative. DlvaFixture runs the real candidate
edits on a temporary copy of the installed DLVA map files and is skipped
when those aren't on this machine.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

import numpy as np  # noqa: E402

import dlva_fixture  # noqa: E402
from fixtures import make_mod  # noqa: E402
from twex.studio.edit import candidate, paint, save  # noqa: E402
from twex.studio.edit.mapdoc import MapDoc, StudioError  # noqa: E402
from twex.studio.formats import hgt  # noqa: E402

W, H = 32, 24                       # tiles
GW, GH = 2 * W + 1, 2 * H + 1       # 65 x 49 samples
SEA_IMG_ROW = (H * 2 // 3) * 2 + 1  # first image row of sea on the TGA layers (33)


def image_heights() -> np.ndarray:
    """(GH, GW) float32, image order (row 0 = north): land 100.25 + ..., sea < 0."""
    py, px = np.mgrid[0:GH, 0:GW].astype(np.float64)
    land = 100.25 + 0.5 * px - 0.125 * py
    sea = -50.75 - 0.25 * px - 2.0 * (py - SEA_IMG_ROW)
    return np.where(py < SEA_IMG_ROW, land, sea).astype(np.float32)


def add_hgt(root: Path, samples_sw: np.ndarray = None) -> Path:
    base = root / "data/world/maps/base"
    if samples_sw is None:
        samples_sw = image_heights()[::-1].copy()
    hgt.write(base / "map_heights.hgt", samples_sw)
    # the installed DLVA pair: the HGT is written after the TGA
    t = (base / "map_heights.tga").stat().st_mtime
    os.utime(base / "map_heights.hgt", (t + 2, t + 2))
    return base / "map_heights.hgt"


def raw(w: int, h: int, values) -> bytes:
    return np.array([w, h], "<u4").tobytes() + np.asarray(values, "<f4").tobytes()


class Format(unittest.TestCase):
    def test_round_trip_keeps_signed_fractional_bits(self):
        a = np.array([[-3122.256, -0.5, 0.0], [1e-3, 98.8973159790039, 9511.272]], np.float32)
        data = hgt.encode(a)
        self.assertEqual(data[:8], raw(3, 2, [])[:8])
        back = hgt.decode(data)
        self.assertTrue(np.array_equal(back.view(np.uint32), a.view(np.uint32)))
        self.assertEqual(hgt.encode(back), data)

    def test_sample_offset_is_southwest_x_fastest(self):
        w, h = 5, 3
        vals = np.arange(w * h, dtype=np.float32) - 7.25
        data = raw(w, h, vals)
        s = hgt.decode(data)
        for y in range(h):
            for x in range(w):
                off = hgt.offset(w, x, y)
                self.assertEqual(off, 8 + 4 * (w * y + x))
                v = np.frombuffer(data, "<f4", count=1, offset=off)[0]
                self.assertEqual(s[y, x], v)          # row 0 of the array = south edge

    def test_malformed_files_are_refused(self):
        good = raw(3, 2, np.zeros(6))
        bad = {
            "short header": good[:5],
            "zero width": raw(0, 2, []),
            "zero height": raw(3, 0, []),
            "absurd size": raw(1 << 20, 1, []),
            "too short": good[:-4],
            "too long": good + b"\0\0\0\0",
            "nan": raw(3, 2, [0, 1, np.nan, 3, 4, 5]),
            "inf": raw(3, 2, [0, 1, 2, 3, -np.inf, 5]),
        }
        for why, data in bad.items():
            with self.subTest(why), self.assertRaises(hgt.HgtError):
                hgt.decode(data)
        with self.assertRaises(hgt.HgtError):
            hgt.decode(good, expect=(2, 3))
        with self.assertRaises(hgt.HgtError):
            hgt.encode(np.zeros((2, 3), np.float64))
        with self.assertRaises(hgt.HgtError):
            hgt.encode(np.full((2, 3), np.nan, np.float32))


class SignedDoc(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_mod(Path(self.tmp.name))
        self.base = self.root / "data/world/maps/base"
        self.hgt = add_hgt(self.root)
        self.tga = self.base / "map_heights.tga"
        self.hgt_bytes = self.hgt.read_bytes()
        self.tga_bytes = self.tga.read_bytes()
        self.doc = MapDoc(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    # -- reading -------------------------------------------------------------
    def test_opens_in_signed_mode(self):
        d = self.doc
        self.assertTrue(d.signed_mode and d.signed_usable())
        self.assertEqual(d.signed.samples.shape, (GH, GW))
        self.assertEqual(d.problems, [])

    def test_orientation_southwest_file_to_north_up_screen(self):
        d = self.doc
        img = image_heights()
        # the file's first row is the south edge, the screen's first row the north
        self.assertTrue(np.array_equal(d.signed_view(), img))
        self.assertEqual(d.signed.samples[0, 0], img[GH - 1, 0])
        for x, y in ((0, 0), (5, 3), (W - 1, H - 1), (17, 20)):
            self.assertEqual(d.signed_at(x, y), float(img[2 * y + 1, 2 * x + 1]))
            sw_row = GH - 1 - (2 * y + 1)
            off = hgt.offset(GW, 2 * x + 1, sw_row)
            v = np.frombuffer(self.hgt_bytes, "<f4", count=1, offset=off)[0]
            self.assertEqual(d.signed_at(x, y), float(v))
        self.assertGreater(d.signed_at(2, 1), 0)        # north land
        self.assertLess(d.signed_at(2, H - 1), 0)       # south sea
        self.assertTrue(np.array_equal(d.signed_tiles(), img[1::2, 1::2]))

    def test_readout_keeps_fractions_and_sign(self):
        self.assertEqual(paint.signed_height_at(self.doc, 1, 1), float(np.float32(100.25 + 1.5 - 0.375)))
        self.assertLess(paint.signed_height_at(self.doc, 1, H - 1), 0)

    def test_malformed_hgt_is_reported_not_replaced_by_tga(self):
        for why, data in (("length", self.hgt_bytes[:-4]),
                          ("size", raw(GW - 1, GH, np.zeros((GW - 1) * GH))),
                          ("nan", self.hgt_bytes[:8] + np.full(GW * GH, np.nan, "<f4").tobytes())):
            with self.subTest(why):
                self.hgt.write_bytes(data)
                d = MapDoc(self.root)
                self.assertTrue(d.signed_mode)
                self.assertFalse(d.signed_usable())
                self.assertTrue(any("map_heights.hgt" in p for p in d.problems))
                # no silent fallback: the TGA can't be edited and the brushes refuse
                with self.assertRaises(StudioError):
                    d.put("heights", np.array([0]), (9, 9, 9))
                with self.assertRaises(StudioError):
                    paint.signed_heights(d, ([3], [3]), "raise", 1.0)
                self.assertIsNone(paint.signed_height_at(d, 3, 3))
                self.assertTrue(save.plan(d).empty())
        self.assertEqual(self.tga.read_bytes(), self.tga_bytes)

    def test_tga_only_mod_keeps_the_legacy_path(self):
        self.hgt.unlink()
        d = MapDoc(self.root)
        self.assertFalse(d.signed_mode)
        res = paint.heights(d, ([5], [5]), "raise", 3)
        self.assertEqual(res.changed, 1)
        self.assertEqual(paint.height_at(d, 5, 5), 73)
        entry = save.save(d)
        self.assertIsNotNone(entry)
        self.assertNotIn("signed_check", entry)
        self.assertNotEqual(self.tga.read_bytes(), self.tga_bytes)
        self.assertFalse(self.hgt.exists())

    # -- no-op ---------------------------------------------------------------
    def test_open_and_save_without_edits_changes_nothing(self):
        self.assertTrue(save.plan(self.doc).empty())
        self.assertIsNone(save.save(self.doc))
        self.assertEqual(self.hgt.read_bytes(), self.hgt_bytes)
        self.assertEqual(self.tga.read_bytes(), self.tga_bytes)
        self.assertTrue((self.base / "map.rwm").is_file())

    def test_edit_then_undo_saves_nothing(self):
        d = self.doc
        paint.signed_heights(d, ([5], [5]), "raise", 2.5)
        self.assertTrue(d.unsaved())
        d.undo()
        self.assertFalse(d.unsaved())
        self.assertTrue(save.plan(d).empty())
        self.assertEqual(self.hgt.read_bytes(), self.hgt_bytes)

    # -- brushes -------------------------------------------------------------
    def test_raise_moves_inland_samples_by_fractional_amounts(self):
        d = self.doc
        before = d.signed.samples.copy()
        res = paint.signed_heights(d, ([8], [6]), "raise", 2.375)
        moved = d.signed.samples != before
        self.assertEqual(int(moved.sum()), 4)          # the tile's 2 x 2 block of samples
        self.assertGreater(res.changed, 0)
        diff = (d.signed.samples.astype(np.float64) - before)[moved]
        self.assertTrue(np.allclose(diff, 2.375, atol=1e-4))
        self.assertAlmostEqual(paint.signed_height_at(d, 8, 6),
                               float(image_heights()[13, 17]) + 2.375, places=3)
        # the TGA in memory and on disk is untouched
        self.assertFalse(d.layers["heights"].dirty)

    def test_lower_keeps_land_above_zero(self):
        d = self.doc
        paint.signed_heights(d, ([8], [6]), "lower", 5000.0)
        v = d.signed_view()[13:15, 17:19]
        self.assertTrue((v >= paint.SIGNED_LAND_FLOOR).all())
        self.assertTrue((d.signed.samples > 0)[image_heights()[::-1] > 0].all())

    def test_set_and_flatten_take_fractional_levels(self):
        d = self.doc
        paint.signed_heights(d, ([10, 11], [5, 5]), "set", level=123.456)
        self.assertEqual(d.signed_at(10, 5), float(np.float32(123.456)))
        with self.assertRaises(StudioError):
            paint.signed_heights(d, ([10], [5]), "set", level=-1.0)
        res = paint.signed_heights(d, ([12], [5]), "smooth", 50.0)
        self.assertGreater(res.changed, 0)
        res = paint.signed_heights(d, ([13], [5]), "noise", 3.0, seed=7)
        self.assertGreater(res.changed, 0)

    def test_coast_sea_markers_and_rivers_are_left_alone(self):
        d = self.doc
        # a river on tile (20, 8)
        d.put("features", np.array([8 * W + 20]), (0, 0, 255))
        d.mark_saved()
        before = d.signed.samples.copy()
        sea_row = H * 2 // 3
        tiles = ([3, 20, 6, 6, 9], [3, 8, sea_row - 1, sea_row, sea_row + 2])
        paint.signed_heights(d, tiles, "raise", 10.0)
        changed = np.argwhere(d.signed_view() != before[::-1])   # image (py, px)
        touched = set()
        for py, px in changed:
            for tx, ty in paint._sample_tiles(d, np.array([px]), np.array([py])):
                touched.add((int(tx[0]), int(ty[0])))
        self.assertNotIn((3, 3), touched)               # A's settlement
        self.assertNotIn((20, 8), touched)              # the river
        for x, y in touched:
            self.assertFalse(d.water[y, x])
        # no water sample moved; the coast tile's shared samples didn't either
        self.assertTrue(np.array_equal(d.signed.samples[before <= 0], before[before <= 0]))
        self.assertTrue(touched)                        # the inland tile did move

    def test_inland_tile_next_to_coast_keeps_shared_samples(self):
        d = self.doc
        sea_row = H * 2 // 3
        before = d.signed_view().copy()
        coast = sea_row - 1                            # the last land row of tiles
        self.assertFalse(d.water[coast, 6])
        self.assertTrue(d.water[sea_row, 6])
        paint.signed_heights(d, ([6], [coast]), "raise", 10.0)
        after = d.signed_view()
        # its own row of samples moved; the row it shares with the sea did not
        own_row, shared_row = 2 * coast + 1, 2 * coast + 2
        self.assertFalse(np.array_equal(after[own_row], before[own_row]))
        self.assertTrue(np.array_equal(after[shared_row], before[shared_row]))

    def test_legacy_height_writers_are_refused(self):
        d = self.doc
        regions = d.layers["regions"].pixels.copy()
        ground = d.layers["ground_types"].pixels.copy()
        with self.assertRaises(StudioError):
            d.put("heights", np.array([0]), (9, 9, 9))
        with self.assertRaises(StudioError):
            d.put_layer("heights", d.layers["heights"].pixels.copy())
        with self.assertRaises(StudioError):
            paint.water(d, ([5], [5]))
        with self.assertRaises(StudioError):
            paint.make_land(d, ([5], [H - 1]))
        from twex.studio.edit import mapops
        with self.assertRaises(StudioError):
            mapops.resize_plan(d, north=2)
        # a failed step left nothing behind
        self.assertFalse(d.can_undo())
        self.assertTrue(np.array_equal(d.layers["regions"].pixels, regions))
        self.assertTrue(np.array_equal(d.layers["ground_types"].pixels, ground))
        self.assertTrue(save.plan(d).empty())

    def test_set_samples_is_all_or_nothing(self):
        d = self.doc
        with self.assertRaises(StudioError):          # (0, 0) from the south is sea
            paint.set_signed_samples(d, [17, 0], [GH - 14, 0], [111.5, 1.0])
        self.assertFalse(d.can_undo())
        with self.assertRaises(StudioError):
            paint.set_signed_samples(d, [17], [GH - 14], [-1.0])
        res = paint.set_signed_samples(d, [17], [GH - 14], [111.5])
        self.assertEqual(res.changed, 1)
        self.assertEqual(float(d.signed.samples[GH - 14, 17]), 111.5)

    # -- undo / redo ---------------------------------------------------------
    def test_undo_redo_are_bit_exact(self):
        d = self.doc
        orig = d.signed.samples.copy()
        paint.signed_heights(d, ([8, 9], [6, 6]), "raise", 0.1)
        one = d.signed.samples.copy()
        paint.signed_heights(d, ([8], [6]), "smooth", 33.0)
        two = d.signed.samples.copy()
        d.undo()
        self.assertTrue(np.array_equal(d.signed.samples.view(np.uint32), one.view(np.uint32)))
        d.undo()
        self.assertTrue(np.array_equal(d.signed.samples.view(np.uint32), orig.view(np.uint32)))
        self.assertEqual(d.signed.encode(), self.hgt_bytes)
        self.assertFalse(d.unsaved())
        d.redo()
        d.redo()
        self.assertTrue(np.array_equal(d.signed.samples.view(np.uint32), two.view(np.uint32)))
        self.assertTrue(d.unsaved())

    def test_changes_reach_listeners(self):
        d = self.doc
        seen = []
        d.listeners.append(seen.append)
        paint.signed_heights(d, ([8], [6]), "raise", 1.0)
        self.assertTrue(seen and "heights" in seen[-1].layers)
        x0, y0, x1, y1 = seen[-1].box
        self.assertTrue(x0 <= 8 <= x1 and y0 <= 6 <= y1)

    # -- saving --------------------------------------------------------------
    def test_save_writes_hgt_only_and_checks_the_provider(self):
        d = self.doc
        paint.signed_heights(d, ([8], [6]), "raise", 2.5)
        p = save.plan(d)
        rels = {c.rel: c.action for c in p.changes}
        self.assertEqual(rels, {"data/world/maps/base/map_heights.hgt": "write",
                                "data/world/maps/base/map.rwm": "delete"})
        entry = save.save(d)
        self.assertTrue(entry["signed_check"]["ok"], entry["signed_check"])
        self.assertEqual(self.tga.read_bytes(), self.tga_bytes)
        self.assertEqual(self.hgt.read_bytes(), d.signed.encode())
        self.assertFalse((self.base / "map.rwm").exists())
        self.assertGreaterEqual(self.hgt.stat().st_mtime, self.tga.stat().st_mtime)
        # the backup holds the original bytes, and the record says what was checked
        folder = self.root / save.HISTORY_DIR / entry["id"] / "before"
        self.assertEqual((folder / "data/world/maps/base/map_heights.hgt").read_bytes(), self.hgt_bytes)
        self.assertIn("signed_check", save.history(self.root)[0])
        # reopened from disk, the engine-side view is the edited signed file
        again = MapDoc(self.root)
        self.assertTrue(again.signed_usable())
        self.assertTrue(np.array_equal(again.signed.samples, d.signed.samples))
        # undoing the save puts the exact original back, and the TGA is still untouched
        save.undo_save(self.root, entry["id"])
        self.assertEqual(self.hgt.read_bytes(), self.hgt_bytes)
        self.assertEqual(self.tga.read_bytes(), self.tga_bytes)
        self.assertTrue((self.base / "map.rwm").is_file())          # its backup came back
        self.assertGreaterEqual(self.hgt.stat().st_mtime, self.tga.stat().st_mtime)

    def test_undo_save_removes_a_cache_built_since(self):
        d = self.doc
        (self.base / "map.rwm").unlink()
        paint.signed_heights(d, ([8], [6]), "raise", 2.5)
        entry = save.save(d)
        (self.base / "map.rwm").write_bytes(b"rebuilt by the game from the edited hgt")
        p = save.undo_plan(self.root, entry["id"])
        self.assertIn(("data/world/maps/base/map.rwm", "delete"), [(c.rel, c.action) for c in p.changes])

    def test_legacy_tga_save_beside_hgt_is_still_blocked(self):
        p = save.SavePlan(self.root, "legacy")
        p.changes.append(save.FileChange("data/world/maps/base/map_heights.tga", "write", self.tga_bytes))
        with self.assertRaises(StudioError):
            save.apply(p)
        self.assertFalse((self.root / save.HISTORY_DIR).exists())

    def test_provider_check_catches_a_newer_tga_and_a_stale_cache(self):
        d = self.doc
        paint.signed_heights(d, ([8], [6]), "raise", 2.5)
        entry = save.save(d)
        t = self.hgt.stat().st_mtime
        os.utime(self.tga, (t + 60, t + 60))
        (self.base / "map.rwm").write_bytes(b"stale")
        chk = save.check_signed_provider(d, entry, save._sha(self.tga_bytes))
        self.assertFalse(chk["ok"])
        self.assertTrue(any("newer" in f for f in chk["failed"]))
        self.assertTrue(any("map.rwm" in f for f in chk["failed"]))

    def test_text_only_save_on_a_signed_map_leaves_both_height_files(self):
        d = self.doc
        with d.step("roughen"), d.edit_text("terrain"):
            d.terrain.set("fractal_multiplier", 0.6)
        entry = save.save(d)
        self.assertEqual([f["rel"] for f in entry["files"]],
                         ["data/world/maps/base/descr_terrain.txt", "data/world/maps/base/map.rwm"])
        self.assertTrue(entry["signed_check"]["ok"], entry["signed_check"])
        self.assertEqual(self.hgt.read_bytes(), self.hgt_bytes)
        self.assertEqual(self.tga.read_bytes(), self.tga_bytes)


class Candidate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_mod(Path(self.tmp.name) / "mod")
        add_hgt(self.root)
        self.doc = MapDoc(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rows) -> Path:
        path = Path(self.tmp.name) / "c" / "candidate" / "CANDIDATE.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        f = lambda v: np.array([v], "<f4").tobytes().hex()  # noqa: E731
        fwd = [[x, y, hgt.offset(GW, x, y), f(old), f(new)] for x, y, old, new in rows]
        path.write_text(json.dumps({"layers": {candidate.HGT_KEY: {"forward": fwd},
                                               "data/world/maps/base/map_ground_types.tga": {}}}))
        return path

    def test_applies_and_ignores_other_layers(self):
        d = self.doc
        x, y = 17, GH - 14
        old = float(d.signed.samples[y, x])
        res = candidate.apply(d, candidate.read(self.write([(x, y, old, 123.0625)])))
        self.assertEqual(res.changed, 1)
        self.assertEqual(float(d.signed.samples[y, x]), 123.0625)
        self.assertTrue(any("ground_types" in n for n in res.notes))
        d.undo()
        self.assertEqual(float(d.signed.samples[y, x]), old)

    def test_refuses_a_candidate_for_another_map(self):
        d = self.doc
        path = self.write([(17, GH - 14, 1.5, 123.0)])          # wrong old value
        with self.assertRaises(StudioError):
            candidate.apply(d, candidate.read(path))
        self.assertFalse(d.can_undo())
        path = self.write([(GW + 3, 0, 1.0, 2.0)])
        with self.assertRaises(StudioError):
            candidate.apply(d, candidate.read(path))
        bad = Path(self.tmp.name) / "bad.json"
        bad.write_text("{}")
        with self.assertRaises(StudioError):
            candidate.read(bad)


class SignedView(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_mod(Path(self.tmp.name))
        add_hgt(self.root)
        self.doc = MapDoc(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_heights_view_colours_follow_the_hgt(self):
        from twex.studio.ui.render import Renderer, signed_colours
        r = Renderer(self.doc)
        r.view = "heights"
        r.full()
        land, sea = int(r.base[1, 1]), int(r.base[H - 1, 1])
        self.assertNotEqual(land, sea)
        b = sea & 0xFF
        self.assertGreater(b, (sea >> 16) & 0xFF)               # sea is blue
        # deeper sea is darker; higher land differs from lower land
        c = signed_colours(np.array([-10.0, -90.0, 10.0, 900.0]), -100.0, 1000.0)
        self.assertGreater(c[0] & 0xFF, c[1] & 0xFF)
        self.assertNotEqual(c[2], c[3])
        # an edit repaints from the samples, not the TGA
        paint.signed_heights(self.doc, ([8], [6]), "set", level=999.0)
        r.patch((8, 6, 8, 6))
        self.assertEqual(int(r.base[6, 8]), int(signed_colours(np.array([999.0]), -100.0, 1000.0)[0]))

    def test_unreadable_hgt_is_shown_as_unreadable(self):
        from twex.studio.ui.render import Renderer
        (self.root / "data/world/maps/base/map_heights.hgt").write_bytes(raw(2, 2, np.zeros(4)))
        d = MapDoc(self.root)
        r = Renderer(d)
        r.view = "heights"
        r.full()
        self.assertEqual(len(np.unique(r.base)), 1)


@unittest.skipIf(dlva_fixture.available() is not None, f"DLVA fixture: {dlva_fixture.available()}")
class DlvaFixture(unittest.TestCase):
    """The atlas-caux-bray-pass candidate's 78 HGT edits on a temporary copy
    of the installed DLVA map (the install itself is only read)."""

    @classmethod
    def setUpClass(cls):
        cls.edits, cls.layer = dlva_fixture.edits()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = dlva_fixture.copy_map(Path(self.tmp.name) / "dlva")
        self.base = self.root / "data/world/maps/base"
        self.pins = {n: dlva_fixture.sha(self.base / n) for n in
                     ("map_heights.hgt", "map_heights.tga", "map_ground_types.tga")}
        self.doc = MapDoc(self.root)

    def tearDown(self):
        self.doc = None
        self.tmp.cleanup()

    def test_installed_pair_opens_signed(self):
        self.assertEqual(self.pins["map_heights.hgt"], dlva_fixture.BEFORE_SHA)
        self.assertEqual(self.layer["before"], dlva_fixture.BEFORE_SHA)
        self.assertEqual(self.layer["after"], dlva_fixture.AFTER_SHA)
        d = self.doc
        self.assertTrue(d.signed_usable())
        self.assertEqual(d.signed.samples.shape, (3081, 6801))
        self.assertEqual(d.signed.digest, dlva_fixture.BEFORE_SHA)

    def test_open_and_save_without_edits_is_byte_exact(self):
        self.assertTrue(save.plan(self.doc).empty())
        self.assertIsNone(save.save(self.doc))
        for name, digest in self.pins.items():
            self.assertEqual(dlva_fixture.sha(self.base / name), digest, name)

    def test_reproduces_the_78_edits_and_undo_restores_the_original(self):
        d = self.doc
        xs = [e[0] for e in self.edits]
        ys = [e[1] for e in self.edits]
        new = np.array([e[4] for e in self.edits], np.float32)
        for x, y, off, old, _ in self.edits:
            self.assertEqual(off, hgt.offset(6801, x, y))
            self.assertEqual(float(d.signed.samples[y, x]), old)
        res = paint.set_signed_samples(d, xs, ys, new, label="atlas-caux-bray-pass heights")
        self.assertEqual(res.changed, 78)
        self.assertEqual(dlva_fixture.sha(d.signed.encode()), dlva_fixture.AFTER_SHA)
        self.assertFalse(d.layers["heights"].dirty)
        self.assertFalse(d.layers["ground_types"].dirty)

        entry = save.save(d, "atlas-caux-bray-pass heights")
        self.assertTrue(entry["signed_check"]["ok"], entry["signed_check"])
        self.assertEqual([f["rel"] for f in entry["files"]], [dlva_fixture.HGT_REL])
        self.assertEqual(dlva_fixture.sha(self.base / "map_heights.hgt"), dlva_fixture.AFTER_SHA)
        self.assertEqual(dlva_fixture.sha(self.base / "map_heights.tga"), self.pins["map_heights.tga"])
        self.assertEqual(dlva_fixture.sha(self.base / "map_ground_types.tga"),
                         self.pins["map_ground_types.tga"])
        # the editor's undo restores the exact original samples
        d.undo()
        self.assertEqual(dlva_fixture.sha(d.signed.encode()), dlva_fixture.BEFORE_SHA)
        d.redo()
        self.assertEqual(dlva_fixture.sha(d.signed.encode()), dlva_fixture.AFTER_SHA)
        # and undoing the save restores the exact original file
        save.undo_save(self.root, entry["id"])
        self.assertEqual(dlva_fixture.sha(self.base / "map_heights.hgt"), dlva_fixture.BEFORE_SHA)
        self.assertEqual(dlva_fixture.sha(self.base / "map_heights.tga"), self.pins["map_heights.tga"])
        again = MapDoc(self.root)
        self.assertEqual(again.signed.digest, dlva_fixture.BEFORE_SHA)

    def test_candidate_command_dry_run_save_and_check(self):
        run = [sys.executable, "-B", "-m", "twex", "map"]
        env = dict(os.environ, PYTHONPATH=str(HERE.parents[1] / "src"))
        hgt_path = self.base / "map_heights.hgt"

        def go(*args):
            return subprocess.run(run + list(args), capture_output=True, text=True, env=env, timeout=600)

        dry = go("signed-candidate", str(dlva_fixture.CANDIDATE), str(self.root))
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        self.assertIn(dlva_fixture.AFTER_SHA, dry.stdout)
        self.assertEqual(dlva_fixture.sha(hgt_path), dlva_fixture.BEFORE_SHA)     # nothing written
        done = go("signed-candidate", str(dlva_fixture.CANDIDATE), str(self.root), "--save")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(dlva_fixture.sha(hgt_path), dlva_fixture.AFTER_SHA)
        self.assertEqual(dlva_fixture.sha(self.base / "map_heights.tga"), self.pins["map_heights.tga"])
        self.assertEqual(dlva_fixture.sha(self.base / "map_ground_types.tga"),
                         self.pins["map_ground_types.tga"])
        self.assertIn("map_heights.tga unchanged", done.stdout)
        chk = go("signed-check", str(self.root))
        self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)
        self.assertNotIn("FAILED", chk.stdout)
        again = go("signed-candidate", str(dlva_fixture.CANDIDATE), str(self.root))
        self.assertEqual(again.returncode, 1)                 # its old values are gone now
        self.assertIn("REFUSED", again.stdout)
        entry = save.history(self.root)[0]
        save.undo_save(self.root, entry["id"])
        self.assertEqual(dlva_fixture.sha(hgt_path), dlva_fixture.BEFORE_SHA)


if __name__ == "__main__":
    unittest.main()
