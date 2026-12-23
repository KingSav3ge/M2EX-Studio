"""Battle animations (twit.anim): .cas clips, the skeleton files read as the engine reads them,
the packs, the checks, the actions, the CLI, the MCP tools and the window page."""
import json
import math
import os
from pathlib import Path
import struct
import tempfile
import unittest

from twit import actions
from twit.anim import cas, pack, skeleton as sk, survey as sv
from twit.formats.text import TextDoc


def q(a):
    return (0.0, math.sin(a / 2), 0.0, math.cos(a / 2))


def clip(frames=5, bones=3, travel=0.1, loop=False, version=cas.DEFAULT_VERSION):
    names = ["Scene Root"] + [f"bone_{i}" for i in range(bones)]
    parents = [-1] + list(range(bones))
    rk = [[]]
    for k in range(bones):
        keys = [q(i * 0.1 * (k + 1)) for i in range(frames)]
        if loop:
            keys[-1] = keys[0]
        rk.append(keys)
    tk = [[], [(0.0, 0.9, i * travel) for i in range(frames)]] + [[] for _ in range(bones - 1)]
    bp = [(0.0, 0.0, 0.0), (0.0, 0.0, 0.0)] + [(0.0, 0.3, 0.0)] * (bones - 1)
    return cas.new_anim(names, parents, rk, tk, bp, frames, version=version)


SKEL = """Version 14

type fs_test
scale 1.0
anim\tstand_a_idle\tdata/animations/test/stand.cas
anim\twalk\tdata/animations/test/walk.cas\t-fr\t-evt:data/animations/test/walk.evt
anim\trun\tdata/animations/test/run.cas\t-if:9\t-fr
anim\tdie_forward_1\tdata/animations/test/die.cas\t-if:40
anim\tidle_1\tdata/animations/test/bad.cas
anim\tidle_2\tdata/animations/test/missing.cas --id:0,1,2

type fs_child
parent fs_test
anim\tidle_1\tdata/animations/test/walk.cas
"""


def make_mod(root: Path) -> Path:
    d = root / "data"
    (d / "animations" / "test").mkdir(parents=True)
    for name, frames in (("stand", 5), ("walk", 9), ("run", 6), ("die", 7)):
        (d / f"animations/test/{name}.cas").write_bytes(cas.to_bytes(clip(frames)))
    (d / "animations/test/bad.cas").write_bytes(cas.to_bytes(clip(5, 4)))
    (d / "animations/test/walk.evt").write_text("event\tSOUND\tfoot\t2\nevent SOUND foot 6 RANDOM\n")
    (d / "descr_skeleton.txt").write_bytes(SKEL.replace("\n", "\r\n").encode())
    (d / "export_descr_unit.txt").write_text("")
    return root


class Clips(unittest.TestCase):
    def test_a_clip_reads_back_to_the_same_bytes(self):
        a = clip(7)
        data = cas.to_bytes(a)
        b = cas.parse(data)
        self.assertEqual(b.num_keys, 7)
        self.assertEqual(b.bone_names(), ["bone_0", "bone_1", "bone_2"])
        self.assertEqual(cas.to_bytes(b), data)

    def test_unknown_chunks_are_kept_byte_for_byte(self):
        a = clip(5)
        data = cas.to_bytes(a) + struct.pack("<Ii", 12, 13) + b"xyzw"
        b = cas.parse(data)
        self.assertEqual([c.cls for c in b.chunks], [0, 13])
        self.assertEqual(cas.to_bytes(b), data)
        c, _ = cas.reverse(b)
        self.assertTrue(cas.to_bytes(c).endswith(b"xyzw"))

    def test_older_versions_read(self):
        for v in (2.12, 3.0, 3.1):
            a = clip(5, version=v)
            b = cas.parse(cas.to_bytes(a))
            self.assertEqual(b.num_keys, 5, v)
            for x, y in zip(b.nodes[2].rkeys, a.nodes[2].rkeys):
                for u, v in zip(x, y):
                    self.assertAlmostEqual(u, v, 6)

    def test_what_the_engine_would_do(self):
        info = cas.info(clip(6))
        self.assertEqual(info["frames_played"], 7)          # a one-shot: the last key repeated
        self.assertTrue(any(p.get("code") == "even_keys" for p in info["problems"]))
        self.assertEqual(cas.info(clip(6, loop=True))["frames_played"], 5)
        self.assertTrue(any("newer than" in p["message"] for p in cas.problems(cas.parse(cas.to_bytes(
            clip(5, version=3.3))))))
        a = clip(5)
        a.nodes[2].rkeys = a.nodes[2].rkeys[:2]
        self.assertTrue(any(p["severity"] == "error" for p in cas.problems(a)))

    def test_retiming(self):
        b, said = cas.speed(clip(9), 2.0)
        self.assertEqual(b.num_keys, 5)
        self.assertIn("speed x2", said)
        b, _ = cas.speed(clip(9), 0.5)
        self.assertEqual(b.num_keys, 17)
        self.assertEqual(b.times[-1], 16 / 20)
        b, _ = cas.duration(clip(9), 1.0)
        self.assertEqual(b.num_keys, 21)
        b, _ = cas.resample(clip(5), 9)
        mid = b.nodes[1].rkeys[4]
        self.assertAlmostEqual(abs(sum(x * y for x, y in zip(mid, clip(5).nodes[1].rkeys[2]))), 1.0, 5)

    def test_trim_reverse_odd_loop(self):
        b, _ = cas.trim(clip(9), 2, -2)
        self.assertEqual(b.num_keys, 6)
        r, _ = cas.reverse(clip(5))
        self.assertEqual(r.nodes[1].rkeys[0], clip(5).nodes[1].rkeys[-1])
        o, said = cas.make_odd(clip(6))
        self.assertEqual(o.num_keys, 7)
        self.assertIn("repeated", said)
        o, _ = cas.make_odd(clip(6, loop=True))
        self.assertEqual(o.num_keys, 5)
        lp, _ = cas.close_loop(clip(7))
        self.assertTrue(cas.is_loop(lp))

    def test_graft_and_join(self):
        a, b = clip(5), cas.reverse(clip(9))[0]
        g, said = cas.graft(a, b, "bone_1")
        self.assertEqual(g.nodes[1].rkeys, a.nodes[1].rkeys)
        self.assertNotEqual(g.nodes[2].rkeys, a.nodes[2].rkeys)
        self.assertIn("1 bone(s) under it", said)
        j, said = cas.join(a, a, blend=1)
        self.assertEqual(j.num_keys, 9)
        self.assertAlmostEqual(j.nodes[1].tkeys[-1][2], 0.8, 5)      # the root keeps travelling
        with self.assertRaises(cas.CasError):
            cas.graft(a, clip(5, 4), "bone_1")

    def test_pose_follows_the_hierarchy(self):
        p = cas.pose(clip(5), 0)
        self.assertEqual(p[-1]["position"], [0.0, 1.5, 0.0])
        p = cas.pose(clip(5), 4)
        self.assertAlmostEqual(p[1]["position"][2], 0.4, 5)

    def test_not_a_cas(self):
        with self.assertRaises(cas.CasError):
            cas.parse(b"\0\0\0\0hello world")


class SkeletonFiles(unittest.TestCase):
    def parse(self, text, game="m2ex"):
        return sk.parse(TextDoc.decode(text.encode()), game)

    def test_options_read_in_the_engines_order(self):
        sf = self.parse(SKEL)
        t = sf.type("fs_test")
        run = t.slots()["run"][0]
        self.assertEqual([p.name for p in run.params], ["-if"])
        self.assertIn("out of order", run.why_ignored)
        walk = t.slots()["walk"][0]
        self.assertEqual(walk.evt, "data/animations/test/walk.evt")
        miss = t.slots()["idle_2"][0]
        self.assertEqual(miss.cas, "data/animations/test/missing.cas --id:0")    # a space doesn't end the name

    def test_nothing_after_prob_is_read(self):
        sf = self.parse("type a\nanim\twalk\tx.cas\t-evade -prob 10 -fr -if:4\n")
        a = sf.types[0].anims[0]
        self.assertEqual([p.name for p in a.params], ["-evade", "-prob"])
        self.assertIn("-prob", a.why_ignored)
        self.assertEqual(a.ignored, "-fr -if:4")

    def test_what_stops_the_file(self):
        sf = self.parse("type a\nanim\tnot_a_slot\tx.cas\ntype b\nanim\twalk\ty.cas\n")
        self.assertEqual(sf.issues[0].code, "anim.unknown_slot")
        self.assertEqual(sf.stops_at, 1)
        sf = self.parse("type a\nanim\twalk\tx.cas\nscale 2\ntype b\nanim\twalk\tx.cas\n")
        self.assertEqual(sf.issues[0].code, "anim.expected_type")
        sf = self.parse("type a\nparent b\nanim\twalk\tx.cas\n")
        self.assertEqual(sf.issues[0].code, "anim.parent_unknown")
        sf = self.parse("type a\nanim\twalk\tx.cas\ntype a\nanim\twalk\tx.cas\n")
        self.assertEqual(sf.issues[0].code, "anim.duplicate_type")
        sf = self.parse("type A\nanim\twalk\tx.cas\ntype a\nanim\twalk\tx.cas\n")     # ids keep their case
        self.assertEqual(sf.issues, [])

    def test_header_words_out_of_order_are_passed_over(self):
        sf = self.parse("type a\nscale 1.2\nreference_points x.txt\nanim\twalk\tx.cas\n")
        t = sf.types[0]
        self.assertEqual(t.scale, 1.2)
        self.assertNotIn("reference_points", t.header)
        self.assertEqual(t.passed_over[0][1], "reference_points")

    def test_rome(self):
        sf = self.parse("type a\nscale 0.9\nanim\tstand\tx.cas\t-fr\t-if:3\n", "rex")
        self.assertEqual(sf.types[0].anims[0].impact_frame, 3)
        self.assertEqual(self.parse("Version 3\ntype a\n", "rex").issues[0].code, "anim.expected_type")

    def test_edits(self):
        doc = TextDoc.decode(SKEL.replace("\n", "\r\n").encode())
        sf = sk.parse(doc)
        sk.set_anim(doc, sf, "fs_test", "walk", "data/animations/test/walk2.cas")
        sf = sk.parse(doc)
        self.assertEqual(sf.type("fs_test").slots()["walk"][0].cas, "data/animations/test/walk2.cas")
        self.assertEqual(sf.type("fs_test").slots()["walk"][0].evt, "data/animations/test/walk.evt")
        sk.set_header(doc, sk.parse(doc), "fs_test", "parent", "fs_child") if False else None
        sk.set_header(doc, sk.parse(doc), "fs_child", "scale", "1.1")
        sf = sk.parse(doc)
        self.assertEqual(sf.type("fs_child").scale, 1.1)
        self.assertEqual(sf.type("fs_child").parent, "fs_test")       # still read: scale comes before parent
        sk.add_type(doc, sf, "fs_new", parent="fs_test", anims=[("run", "data/x.cas", "-if:3")])
        sk.rename_type(doc, sk.parse(doc), "fs_test", "fs_base")
        sf = sk.parse(doc)
        self.assertEqual(sf.type("fs_child").parent, "fs_base")
        self.assertEqual(sf.type("fs_new").parent, "fs_base")
        sk.set_version(doc, sf, 15)
        self.assertEqual(sk.parse(doc).version, 15)
        self.assertTrue(doc.encode().endswith(b"\r\n"))
        with self.assertRaises(ValueError):
            sk.remove_type(doc, sk.parse(doc), "fs_base")

    def test_fix_options(self):
        doc = TextDoc.decode(b"type a\r\nanim\twalk\tx.cas\t-if:9\t-fr\t--id:1,2,3\r\n")
        sf = sk.parse(doc)
        self.assertTrue(sk.fix_params(doc, sf, 1))
        a = sk.parse(doc).types[0].anims[0]
        self.assertEqual([p.name for p in a.params], ["-fr", "-id", "-if"])
        self.assertEqual(a.ignored, "")

    def test_slot_words_cover_the_engine(self):
        from twit.anim import engine_scan
        self.assertGreater(len(engine_scan.words("m2ex")), 600)
        self.assertEqual(len(engine_scan.slots()), engine_scan.load()["m2ex"]["battle"]["packed_slots"])
        self.assertIn("stand", engine_scan.words("rex"))
        self.assertIn("dying", engine_scan.words("m2ex", "engine"))


class Packs(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.addCleanup(self._t.cleanup)
        self.dir = Path(self._t.name)

    def write_skeleton_pack(self, folder, name, clip_path, descr_version=14):
        from twit.anim import engine_scan
        words = [w for _s, w in engine_scan.slots()]
        rec = bytearray(struct.pack("<fHf", 1.0, 3, 0.0))
        for k, (nm, par, bp) in enumerate((("bone_0", -1, (0, 0, 0)), ("bone_1", 0, (0, .3, 0)), ("bone_2", 1, (0, .3, 0)))):
            rec += struct.pack("<i3fi??", 0, *bp, par, k == 0, False) + b"\xff\xff" + struct.pack("<i", 0)
            rec += b"\0" * 48 + nm.encode() + b"\0"
        for w in words:
            if w == "walk":
                rec += clip_path.encode() + b"\0"
                rec += struct.pack("<h3fhfHfhh3f", 0, 0, 0, 1.6, 0, 0.0, 4, 0.0, 100, 200, 0, 0, 1)
                rec += struct.pack("<I", 1) + struct.pack("<IHH", 1, 2, 2) + b"foot\0" + b"\0\0"
                rec += struct.pack("<IH", 1, 30)
            else:
                rec += b"\0"
        rec += b"tail"
        head = pack.HEADER.pack(pack.SKEL_TAG, pack.skel_version(descr_version), 1)
        idx = head + struct.pack("<III", len(name) + 1, pack.HEADER.size, len(rec)) + name.encode() + b"\0"
        (folder / "skeletons.idx").write_bytes(idx)
        (folder / "skeletons.dat").write_bytes(head + bytes(rec))

    def test_clips_pack_and_come_back(self):
        a = clip(9)
        c = pack.clip_data(a, 1.0, True, False, "data/animations/test/walk.cas")
        self.assertEqual(c.moving_bones(), [0])
        idx, dat = pack.write_pack([c])
        (self.dir / "pack.idx").write_bytes(idx)
        (self.dir / "pack.dat").write_bytes(dat)
        listed = pack.list_clips(self.dir / "pack.idx")
        self.assertEqual(listed["problems"], [])
        self.assertEqual(listed["clips"][0]["frames"], 9)
        _h, recs, d = pack.records(self.dir / "pack")
        back = pack.read_clip(recs[0], d)
        self.assertAlmostEqual(back.length_dist, 0.8, 5)
        for u, v in zip(back.rkeys[5], c.rkeys[5]):
            self.assertAlmostEqual(u, v, 6)
        self.write_skeleton_pack(self.dir, "fs_test", "data/animations/test/walk.cas")
        sks = pack.skeletons(self.dir / "skeletons")
        s = sks["fs_test"]
        self.assertEqual(s.read_error, "")
        self.assertEqual([b.name for b in s.bones], ["bone_0", "bone_1", "bone_2"])
        self.assertEqual(s.slots[0].word, "walk")
        self.assertEqual(s.slots[0].events[0]["id"], "foot")
        self.assertEqual(s.slots[0].defence, 1)
        u = pack.clip_to_cas(back, s)
        for f in (0, 4, 8):
            self.assertEqual(cas.pose(u, f)[-1]["position"], cas.pose(a, f)[-1]["position"])
        lines, evts = pack.skeleton_text(sks, 14)
        self.assertIn("Version 14", lines)
        txt = "\n".join(lines)
        self.assertIn("-evade", txt)
        self.assertIn("-prob 30", txt)
        self.assertTrue(evts)
        self.assertEqual(sk.parse(TextDoc.new(lines)).issues, [])

    def test_the_pack_version_against_descr_skeleton(self):
        self.write_skeleton_pack(self.dir, "fs_test", "x.cas", 14)
        r = pack.list_skeletons(self.dir / "skeletons.idx", descr_version=15)
        self.assertTrue(any("skips this pack" in p for p in r["problems"]))

    def test_unpack_and_build_actions(self):
        mod = make_mod(self.dir / "mod")
        built = actions.anim_pack_build(mod, game="m2ex", do_save=True)
        self.assertTrue(built["saved"])
        self.assertGreaterEqual(built["clips"], 5)
        anims = mod / "data" / "animations"
        self.write_skeleton_pack(anims, "fs_test", "data/animations/test/walk.cas")
        out = actions.anim_pack_unpack(anims, self.dir / "out", do_save=True)
        self.assertEqual(out["clips"], 1)
        back = cas.read(self.dir / "out/data/animations/test/walk.cas")
        self.assertEqual(back.num_keys, 9)
        self.assertTrue((self.dir / "out/data/descr_skeleton_unpacked.txt").is_file())
        listed = actions.anim_pack_list(anims)
        self.assertIn("clips", listed)
        self.assertIn("skeletons", listed)
        one = actions.anim_pack_skeleton(anims / "skeletons.idx", "fs_test")
        self.assertEqual(one["anims"][0]["slot"], "walk")


class Checks(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.addCleanup(self._t.cleanup)
        self.mod = make_mod(Path(self._t.name) / "mod")

    def codes(self):
        r = actions.check(self.mod, only=["anim"], game="m2ex")
        self.assertEqual(r["rules_failed"], [])
        return {f["code"] for f in r["findings"]}, r

    def test_the_animation_rules(self):
        codes, r = self.codes()
        for c in ("anim.cas_missing", "anim.bone_count", "anim.impact_frame", "anim.options_ignored",
                  "anim.even_keys"):
            self.assertIn(c, codes)
        msg = next(f["message"] for f in r["findings"] if f["code"] == "anim.cas_missing")
        self.assertIn("tab", msg)
        self.assertIn("anim.fix_options", r["fixes"])

    def test_the_fix(self):
        out = actions.fix(self.mod, ["anim.fix_options"], game="m2ex", do_save=True)
        self.assertTrue(out["saved"])
        codes, r = self.codes()
        self.assertFalse(any(f["code"] == "anim.options_ignored" and "out of order" in f["message"]
                             for f in r["findings"]))

    def test_models_scripts_and_monsters(self):
        d = self.mod / "data"
        (d / "descr_model_battle.txt").write_text("type my_model\nskeleton fs_nothing, fs_test\n")
        (d / "script").mkdir()
        (d / "script" / "a.nut").write_text('animations.register({ id = "m:a", role = "dance", '
                                            'source = "not_a_slot", clip = "data/x.cas", tags = ["shiny"] });\n')
        (d / "descr_monsters.txt").write_text("type m\nskeleton m1\nparent_skeleton fs_gone\n")
        codes, _ = self.codes()
        for c in ("anim.model_skeleton", "anim.script_role", "anim.script_source", "anim.script_clip",
                  "anim.script_tag", "anim.monster_parent"):
            self.assertIn(c, codes)

    def test_extra_file_and_route(self):
        d = self.mod / "data"
        (d / "descr_skeleton_ex.txt").write_text("type fs_test\nanim\twalk\tdata/animations/test/walk.cas\n")
        codes, _ = self.codes()
        self.assertIn("anim.extra_duplicate", codes)
        ov = actions.anim_overview(self.mod, game="m2ex")
        self.assertEqual(ov["route"], "text")
        self.assertIn("descr_skeleton_ex.txt", ov["files"])


class Actions(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.addCleanup(self._t.cleanup)
        self.mod = make_mod(Path(self._t.name) / "mod")

    def test_types_and_one_type(self):
        t = actions.anim_types(self.mod, game="m2ex")
        self.assertEqual(t["count"], 2)
        one = actions.anim_type(self.mod, "fs_child", game="m2ex")
        self.assertIn("walk", one["inherited_slots"])
        self.assertEqual(actions.anim_find(self.mod, "walk.cas", game="m2ex")["count"], 2)

    def test_cas_edit_plans_then_saves_then_undoes(self):
        p = self.mod / "data/animations/test/run.cas"
        before = p.read_bytes()
        plan = actions.anim_cas_edit(p, [{"op": "make_odd"}, {"op": "speed", "factor": 0.5}])
        self.assertFalse(plan["saved"])
        self.assertEqual(p.read_bytes(), before)
        done = actions.anim_cas_edit(p, [{"op": "make_odd"}], do_save=True)
        self.assertEqual(cas.read(p).num_keys, 7)
        self.assertEqual(Path(done["plan"]["folder"]), self.mod.resolve())
        actions.undo(self.mod, done["history_entry"])
        self.assertEqual(p.read_bytes(), before)
        out = actions.anim_cas_edit(p, [{"op": "reverse"}], out=self.mod / "data/animations/test/run_back.cas",
                                    do_save=True)
        self.assertTrue(out["saved"])

    def test_skeleton_edit_and_extra_file(self):
        r = actions.anim_skeleton_edit(self.mod, [{"op": "add_type", "name": "fs_fast", "parent": "MTW2_Swordsman",
                                                   "anims": [["run", "data/animations/test/run.cas", "-fr"]]}],
                                       file="descr_skeleton_ex.txt", game="m2ex", do_save=True)
        self.assertTrue(r["saved"])
        text = (self.mod / "data/descr_skeleton_ex.txt").read_text()
        self.assertIn("parent\t\tMTW2_Swordsman", text)
        r = actions.anim_skeleton_edit(self.mod, [{"op": "set_anim", "type": "fs_test", "slot": "nope_slot",
                                                   "cas": "x.cas"}], game="m2ex")
        self.assertTrue(r["problems_after"])

    def test_script(self):
        out = actions.anim_script([{"id": "m:fast", "role": "attack", "source": "eager_attack_centre_mid_a_stab_success",
                                    "playbackRate": 1.3, "tags": ["guard_shield"]}])
        self.assertEqual(out["problems"], [])
        self.assertIn("animations.register({", out["code"])
        self.assertIn("playbackRate = 1.3", out["code"])
        bad = actions.anim_script([{"id": "nons", "source": "x", "playbackRate": 20}])
        self.assertEqual(len(bad["problems"]), 3)
        planned = actions.anim_script([{"id": "m:a", "source": "walk"}], self.mod)
        self.assertEqual(planned["plan"]["changes"][0]["file"], "data/script/twit_animations.nut")

    def test_slots_and_names(self):
        self.assertIn("walk", actions.anim_slots("m2ex", "walk")["slots"])
        self.assertGreater(actions.anim_names()["m2ex_packed_slots"], 600)


class Surfaces(unittest.TestCase):
    def test_cli_and_mcp(self):
        import contextlib
        import io
        from twit import cli
        from twit.mcp import server
        with tempfile.TemporaryDirectory() as t:
            mod = make_mod(Path(t) / "m")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(cli.main(["anim", "types", str(mod), "--game", "m2ex"]), 0)
            self.assertEqual(json.loads(buf.getvalue())["count"], 2)
            r = server.TOOLS["twit_anim_cas"][2]({"path": str(mod / "data/animations/test/walk.cas")})
            self.assertEqual(r["keys"], 9)
            self.assertIn("twit_anim_cas_edit", server.WRITES)


@unittest.skipUnless(os.environ.get("TWIT_DLVA_SKELETON"), "set TWIT_DLVA_SKELETON to DLVA's descr_skeleton.txt")
class DlvaFile(unittest.TestCase):
    def test_reads_whole(self):
        sf = sk.parse(TextDoc.read(os.environ["TWIT_DLVA_SKELETON"]))
        self.assertIsNone(sf.stops_at)
        self.assertGreater(len(sf.types), 150)


try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 isn't installed")
class WindowPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_the_animations_page(self):
        from twit.gui.window import MainWindow
        with tempfile.TemporaryDirectory() as t:
            os.environ["TWIT_SETTINGS"] = str(Path(t) / "settings.ini")
            try:
                mod = make_mod(Path(t) / "m")
                win = MainWindow(str(mod), background=False)
                names = [win.tabs.tabText(i) for i in range(win.tabs.count())]
                self.assertIn("Animations", names)
                win.game.setCurrentText("m2ex")
                data = win.do_anim_types()
                self.assertEqual(data["count"], 2)
                self.assertEqual(win.an_table.rowCount(), 2)
                win.an_cas.edit.setText(str(mod / "data/animations/test/walk.cas"))
                info = win.do_anim_cas()
                self.assertEqual(info["keys"], 9)
                self.assertEqual(win.an_slider.maximum(), 8)
                win.an_slider.setValue(4)
                self.assertEqual(win.an_view.frame, 4)
                win.an_view.resize(300, 300)
                img = win.an_view.grab()
                self.assertFalse(img.isNull())
                win._an_edit([{"op": "speed", "factor": 2}])
                self.assertTrue(win.save_btn.isEnabled())
                rep = win.do_anim_check()
                self.assertTrue(any(f["code"].startswith("anim.") for f in rep["findings"]))
                win.close()
            finally:
                os.environ.pop("TWIT_SETTINGS", None)


if __name__ == "__main__":
    unittest.main()
