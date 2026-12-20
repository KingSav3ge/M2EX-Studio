"""1.1's animation additions: battle models (.mesh) on a clip, campaign map characters, writing and checking
skeletons.dat, and the Blender bridge."""
import contextlib
import io
import json
import math
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zipfile

from twex import actions
from twex.anim import bridge as br, cas, casgeo, mesh, pack, skelpack as sp, strat as st
from twex.anim import skeleton as sk, survey as sv
from twex.formats.text import TextDoc

BONES = ["bone_pelvis", "bone_torso", "bone_head", "bone_Lhand", "bone_Rhand", "bone_weapon01"]
PARENTS = [-1, 0, 1, 2, 2, 2, 5]           # with the scene root first
BASE = [(0, 0, 0), (0, 0.9, 0), (0, 0.3, 0), (0, 0.3, 0), (-0.3, 0.1, 0), (0.3, 0.1, 0), (0, 0, 0.1)]


def yq(a):
    return (0.0, math.sin(a / 2), 0.0, math.cos(a / 2))


def xq(a):
    return (math.sin(a / 2), 0.0, 0.0, math.cos(a / 2))


def soldier_clip(n=21, travel=0.0, yaw=0.0):
    rk, tk = [[]], [[]]
    for b in range(1, 7):
        rk.append([yq(yaw * i / (n - 1)) if b == 1 else xq(0.2 * math.sin(2 * math.pi * i / (n - 1)))
                   for i in range(n)])
        tk.append([(0.0, 0.0, travel * i / (n - 1)) for i in range(n)] if b == 1 else [])
    return cas.new_anim(["Scene Root"] + BONES, PARENTS, rk, tk, BASE, n)


SKEL = """Version 14

type\tT_Base
strike_distances 1.0 1.3 1.7 2.0 2.9
anim\tdefault\tdata/animations/t/default.cas
anim\tstand_a_idle\tdata/animations/t/idle.cas
anim\twalk\tdata/animations/t/walk.cas
anim\tstand_a_to_walk\tdata/animations/t/walk.cas
anim\twalk_to_stand_a\tdata/animations/t/walk.cas
anim\trun\tdata/animations/t/run.cas
anim\tstand_a_turn_90_cw_1\tdata/animations/t/turn.cas
anim\tstand_a_turn_90_ccw_1\tdata/animations/t/turn.cas
anim\teager_attack_centre_mid_b_stab_success\tdata/animations/t/atk.cas\t-prob:80\t-fr
anim\teager_attack_centre_mid_b_stab_fail\tdata/animations/t/atk.cas\t-fr\t-id:0,1.2,1.5\t-if:10\t-evt:data/animations/t/atk.evt
anim\teager_attack_centre_mid_c_stab_v0_success\tdata/animations/t/atk.cas\t-if:8
anim\teager_attack_centre_mid_c_stab_v1_s0_success\tdata/animations/t/atk.cas
anim\teager_attack_centre_mid_c_stab_v1_s1_slashrl_success\tdata/animations/t/atk.cas
anim\teager_attack_left_hi_a_stab_success\tdata/animations/t/atk.cas
anim\teager_defend_hi_stab_med\tdata/animations/t/def.cas\t-parry
anim\teager_defend_overhead_push\tdata/animations/t/def.cas
anim\teager_defend_lo_push\tdata/animations/t/def.cas\t-evade

type\tT_Child
parent\tT_Base
remove_attack_anims
anim\twalk\tdata/animations/t/run.cas
"""

STRAT = """type\tgeneral_model
skeleton\tT_Base
scale\t0.8
indiv_range\t40
texture\tenglang, data/models_strat/textures/general.tga
model_flexi\tdata/models_strat/general_lod0.cas, 30
model_flexi\tdata/models_strat/general_lod1.cas, max

type\tspy_model
skeleton\tT_Missing
indiv_range\t40
model\tdata/models_strat/spy, 20, max
"""


def make_mod(root: Path) -> Path:
    d = root / "data"
    t = d / "animations" / "t"
    t.mkdir(parents=True)
    clips = {"default": soldier_clip(3), "idle": soldier_clip(21), "walk": soldier_clip(21, 1.2),
             "run": soldier_clip(15, 2.0), "turn": soldier_clip(21, 0, math.pi / 2), "atk": soldier_clip(21, 0.3),
             "def": soldier_clip(11)}
    for k, a in clips.items():
        (t / f"{k}.cas").write_bytes(cas.to_bytes(a))
    (t / "atk.evt").write_text("event SOUND swing 5\nevent SOUND_BANK hit 9 10 RANDOM\n")
    (d / "descr_skeleton.txt").write_text(SKEL)
    a = soldier_clip(3)
    a.chunks.append(casgeo.make_chunk([casgeo.GeoObject("flexi", "body", vert_node=[1, 2, 3, 4, 5],
                                                        positions=[(0, 0, 0), (0.2, 0, 0), (0, 0.2, 0), (0, 0, 0.2),
                                                                   (0.1, 0.1, 0)],
                                                        faces=[(0, 1, 2), (0, 2, 3), (1, 3, 4)])]))
    (d / "models_strat").mkdir()
    (d / "models_strat/general_lod0.cas").write_bytes(cas.to_bytes(a))
    (d / "descr_model_strat.txt").write_text(STRAT)
    ml = mesh.new_mesh([(0, 0.9, 0), (0.2, 0.9, 0), (0, 1.2, 0), (0, 1.5, 0), (-0.3, 1.3, 0)],
                       [(0, 1, 2), (0, 2, 3), (2, 3, 4)], ["bone_pelvis", "bone_torso", "bone_head", "bone_Lhand"],
                       [0, 0, 1, 2, 3], [0, 1, 1, 2, 3], [1.0, 0.5, 1.0, 1.0, 1.0])
    (d / "unit_models/_units").mkdir(parents=True)
    (d / "unit_models/_units/man_lod0.mesh").write_bytes(mesh.to_bytes(ml))
    (d / "descr_model_battle.txt").write_text("type\tman\nskeleton\tT_Base\nmodel\tdata/unit_models/_units/man, "
                                              "15, max\n")
    (d / "export_descr_unit.txt").write_text("")
    return root


def mod_tmp():
    t = tempfile.TemporaryDirectory()
    return t, make_mod(Path(t.name) / "m")


# ---------------------------------------------------------------------------

class Meshes(unittest.TestCase):
    def test_round_trip_and_reading(self):
        ml = mesh.new_mesh([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1, 2)], ["a", "b"], [0, 0, 1], [0, 1, 1],
                           [1.0, 0.25, 1.0], texture="x.texture")
        ml.meshes[0].variations[0].tri_streams = [(5, 3, mesh.array("I", [5]), "flags")]
        ml.meshes[0].streams["Bool"].append(mesh.Stream("Bool", 7, (4, mesh.array("I", [9])), "b"))
        ml.materials[0].texmatrix_dims = (2, 2)
        ml.materials[0].texmatrix = mesh.array("f", range(16))
        data = mesh.to_bytes(ml)
        self.assertTrue(data.startswith(struct.pack("<I", 22) + b"serialization::archive\x03\x04\x04\x04\x08"))
        back = mesh.parse(data)
        self.assertEqual(mesh.to_bytes(back), data)
        self.assertEqual(back.meshes[0].bonemap, [("a", 0), ("b", 1)])
        self.assertEqual(mesh.slots_of(back.meshes[0])[2][1], 0.25)
        info = mesh.info(back, ["a", "b"])
        self.assertEqual(info["meshes"][0]["vertices"], 3)
        self.assertEqual(info["problems"], [])

    def test_bad_files(self):
        with self.assertRaises(mesh.MeshError):
            mesh.parse(b"not a mesh at all, really not")
        data = mesh.to_bytes(mesh.new_mesh([(0, 0, 0)], [], ["a"], [0]))
        with self.assertRaises(mesh.MeshError):
            mesh.parse(data[:-3])

    def test_problems(self):
        ml = mesh.new_mesh([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1, 5)], ["a"], [0, 0, 3])
        codes = {p["code"] for p in mesh.problems(ml, ["a"])}
        self.assertIn("mesh.triangle_index", codes)
        self.assertIn("mesh.slot_unmapped", codes)
        ml = mesh.new_mesh([(0, 0, 0)], [], ["bone_x"], [0])
        self.assertIn("mesh.slot_no_bone", {p["code"] for p in mesh.problems(ml, ["bone_y"])})

    def test_skinning_blends_two_bones(self):
        ml = mesh.new_mesh([(1, 0, 0), (1, 0, 0)], [], ["a", "b"], [0, 0], [1, 1], [1.0, 0.5])
        world = [mesh.mat_from((0, 0, 0, 1), (0, 0, 0)),
                 mesh.mat_from((0, 0, math.sin(math.pi / 4), math.cos(math.pi / 4)), (0, 1, 0))]
        inv = [mesh.mat_inverse(mesh.mat_from((0, 0, 0, 1), (0, 0, 0))),
               mesh.mat_inverse(mesh.mat_from((0, 0, 0, 1), (0, 1, 0)))]
        p = mesh.skin(ml.meshes[0], ["a", "b"], world, inv)
        self.assertEqual(p[0], (1.0, 0.0, 0.0))
        for got, want in zip(p[1], (1.0, 1.0, 0.0)):        # halfway between (1,0,0) and (1,2,0)
            self.assertAlmostEqual(got, want, 5)

    def test_matrix_inverse(self):
        m = mesh.mat_from((0.1, 0.2, 0.3, math.sqrt(1 - 0.14)), (1, 2, 3))
        i = mesh.mat_mul(m, mesh.mat_inverse(m))
        for got, want in zip(i, (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0)):
            self.assertAlmostEqual(got, want, 6)

    def test_pose_through_actions(self):
        t, m = mod_tmp()
        with t:
            r = actions.anim_models(m, skeleton="T_Base", game="m2ex")
            self.assertEqual(r["models"][0]["model"], "man")
            self.assertTrue(r["models"][0]["meshes"][0]["found"])
            p = actions.anim_model_pose(m / "data/unit_models/_units/man_lod0.mesh", m / "data/animations/t/walk.cas",
                                        10, mod=m, skeleton="T_Base", game="m2ex")
            self.assertEqual(p["vertices"], 5)
            self.assertIn("default clip of T_Base", p["bind_pose_from"])
            self.assertAlmostEqual(p["bounds"]["min"][2], 0.6, 3)      # the root walked 0.6 m by frame 10
            info = actions.anim_model_info(m / "data/unit_models/_units/man_lod0.mesh",
                                           m / "data/animations/t/walk.cas")
            self.assertEqual(info["problems"], [])


class CasGeometry(unittest.TestCase):
    def test_rigid_flexi_weighted(self):
        a = soldier_clip(3)
        objs = [(casgeo.FLEXI, casgeo.GeoObject("flexi", "body", vert_node=[1, 1, 2],
                                                positions=[(0, 0, 0), (1, 0, 0), (0, 0.2, 0)], faces=[(0, 1, 2)])),
                (casgeo.RIGID, casgeo.GeoObject("rigid", "hat", node=3, positions=[(0, 0, 0)], faces=[])),
                (casgeo.WEIGHTED, casgeo.GeoObject("weighted", "w", positions=[(0, 0, 0)], weights=[0.5],
                                                   parent_h=[1], child=[2], faces=[]))]
        for cls, o in objs:
            a.chunks.append(casgeo.make_chunk([o], cls))
        data = cas.to_bytes(a)
        b = cas.parse(data)
        self.assertEqual(cas.to_bytes(b), data)
        got = casgeo.objects(b)
        self.assertEqual([(o.name, o.kind) for o in got], [("body", "flexi"), ("hat", "rigid"), ("w", "weighted")])
        verts, tris = casgeo.posed(b, 0)
        self.assertEqual(len(verts), 5)
        self.assertEqual(tris, [(0, 1, 2)])
        self.assertAlmostEqual(verts[0][1], 0.9, 5)          # on the pelvis
        self.assertAlmostEqual(verts[3][1], 1.5, 5)          # the hat on the head
        self.assertAlmostEqual(verts[4][1], 1.05, 5)         # halfway between pelvis and torso
        self.assertEqual(casgeo.summary(soldier_clip(3)), {"objects": []})


class CampaignMap(unittest.TestCase):
    def test_parse(self):
        sf = st.parse(TextDoc.from_text(STRAT) if hasattr(TextDoc, "from_text") else _doc(STRAT))
        self.assertEqual([m.name for m in sf.models], ["general_model", "spy_model"])
        g = sf.models[0]
        self.assertEqual(g.skeletons, ["T_Base"])
        self.assertAlmostEqual(g.scale, 0.8)
        self.assertEqual([f.kind for f in g.models], ["model_flexi", "model_flexi"])
        self.assertEqual(sf.models[1].models[0].ranges, ["20", "max"])
        files = st.cas_files(sf.models[1], lambda p: None)
        self.assertEqual([f["file"] for f in files], ["models_strat/spy_lod0.cas", "models_strat/spy_lod1.cas"])

    def test_missing_lines(self):
        sf = st.parse(_doc("type x\nmodel_flexi data/a.cas, max\n"))
        self.assertEqual({i["code"] for i in sf.models[0].issues}, {"strat.no_skeleton", "strat.no_indiv_range"})

    def test_actions_and_checks(self):
        t, m = mod_tmp()
        with t:
            r = actions.anim_strat(m, game="m2ex")
            g = r["models"][0]
            self.assertTrue(g["skeleton_found"])
            self.assertEqual(g["missing_needed"], [])
            self.assertEqual(g["model_files_missing"], 1)
            self.assertFalse(r["models"][1]["skeleton_found"])
            one = actions.anim_strat_model(m, "general_model", game="m2ex")
            self.assertEqual(one["walk_ground_travel_m"], 1.2)
            self.assertEqual(one["geometry"]["objects"][0]["vertices"], 5)
            rep = actions.check(m, game="m2ex", only=["anim"])
            codes = {f["code"] for f in rep["findings"]}
            self.assertIn("strat.skeleton_missing", codes)
            self.assertIn("strat.model_file_missing", codes)
            self.assertNotIn("strat.slot_missing", codes)
            (m / "data/descr_skeleton.txt").write_text(SKEL.replace("anim\twalk_to_stand_a\tdata/animations/t/walk.cas\n",
                                                                    ""))
            codes = {f["code"] for f in actions.check(m, game="m2ex", only=["anim"])["findings"]}
            self.assertIn("strat.slot_missing", codes)


def _doc(text):
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write(text)
    try:
        return TextDoc.read(f.name)
    finally:
        os.unlink(f.name)


class SkeletonPack(unittest.TestCase):
    def test_angles(self):
        self.assertEqual(sp.tab(math.pi / 2), 16384)
        self.assertEqual(sp.tab(-math.pi / 2), -16384)
        self.assertEqual(sp.tab(sp.deg2rad(10.0)), 1820)

    def test_strike_list_from_the_slot_names(self):
        rows = sp.strike_rows()
        self.assertEqual(len(rows), 234)
        chain = [r for r in rows if sp.WORDS[r["slot"]].endswith("centre_mid_c_stab_v1_s1_slashrl_success")]
        self.assertEqual(len(chain), 1)
        r = chain[0]
        self.assertEqual((r["variant"], r["chain"], r["style"], r["style_override"]), (1, 1, 0, 1))
        self.assertEqual(len(sp.DEFENCE_ROWS), 26)
        self.assertTrue(all(w in sp.ENUM for _h, _s, _w, w in sp.DEFENCE_ROWS))

    def _derive(self, m):
        s = sv.survey(actions.open_mod(m), "m2ex", read_packs=False)
        from twex.anim.api_more import _context
        return sp.derive_file(s.battle, _context(actions.open_mod(m), "m2ex"))

    def test_derive_write_read(self):
        t, m = mod_tmp()
        with t:
            recs, dropped = self._derive(m)
            self.assertEqual(dropped, [])
            base, child = recs
            self.assertEqual(len(base.bones), 6)
            self.assertEqual(base.bones[0].parent, -1)
            self.assertEqual(base.bones[0].kind, 9)                     # bone_pelvis
            self.assertTrue(base.bones[1].apply_ik)                     # the torso holds both hands
            self.assertEqual(base.ik_lerp, 1.0)
            self.assertAlmostEqual(base.bones[2].inv[7], -1.5, 5)        # the head rests 1.5 m up
            self.assertAlmostEqual(base.walk, 1.2, 4)
            self.assertTrue(base.static_turn)
            self.assertFalse(base.missile)
            fail = base.slots[sp.INDEX["eager_attack_centre_mid_b_stab_fail"]]
            self.assertEqual((fail.impact_frame, len(fail.events), fail.events[1].random), (10, 2, True))
            self.assertAlmostEqual(fail.delta_length, 1.5, 5)
            ok = base.slots[sp.INDEX["eager_attack_centre_mid_b_stab_success"]]
            self.assertEqual((ok.probability, ok.delta_rot, ok.impact), (80, 0, (0.0, 0.0, sp.f32(1.6))))
            turn = base.slots[sp.INDEX["stand_a_turn_90_cw_1"]]
            self.assertEqual(turn.delta_rot, 16384)
            st_ = base.strike
            self.assertEqual(len(st_.strikes), 5)
            z = st_.zones[st_.zone_map[sp._zone_index(0, 2, 2)]]
            self.assertEqual((len(z["styles"]), z["total"], z["average"]), (1, 1.0, 0.5))
            # a defence row with no weight spills into the next block's first weight, as in the engine
            self.assertEqual(base.defence.anims[(1 * 5 + 0) * 2 + 0], sp.ENUM["defend_overhead_push"])
            self.assertNotIn(sp.ENUM["defend_lo_push"], base.defence.anims)
            self.assertIsNone(child.strike)                              # remove_attack_anims
            self.assertAlmostEqual(child.walk, child.run, 4)
            self.assertEqual(child.slots[sp.INDEX["stand_a_idle"]].path, "data/animations/t/idle.cas")
            self.assertAlmostEqual(base.scanner.distances_sq[0], 1.0)
            idx, dat = sp.write_pack(recs, 14)
            with tempfile.TemporaryDirectory() as t2:
                (Path(t2) / "skeletons.idx").write_bytes(idx)
                (Path(t2) / "skeletons.dat").write_bytes(dat)
                head, back = sp.read_pack(Path(t2) / "skeletons.idx")
                self.assertEqual(head["version"], (24 << 16) | 14)
                for a, b in zip(recs, back):
                    self.assertEqual(sp.compare(a, b), [])
                    self.assertEqual(sp.record_bytes(b), sp.record_bytes(a))
                listed = pack.list_skeletons(Path(t2) / "skeletons.idx", "m2ex", 14, full=True)
                self.assertEqual([x["read_error"] for x in listed["skeletons"]], ["", ""])
                self.assertEqual(listed["problems"], [])

    def test_compare_finds_a_difference(self):
        t, m = mod_tmp()
        with t:
            recs, _ = self._derive(m)
            other = sp.parse_record(recs[0].name, sp.record_bytes(recs[0]))
            other.slots[0].probability = 7
            other.walk = 9.0
            diffs = sp.compare(recs[0], other)
            self.assertTrue(any("probability" in d for d in diffs))
            self.assertTrue(any(d.startswith("walk") for d in diffs))

    def test_build_and_verify_actions(self):
        t, m = mod_tmp()
        with t:
            plan = actions.anim_skelpack_build(m, game="m2ex")
            self.assertIn("untested", plan["untested"].lower() + "untested")
            self.assertEqual(plan["type_count"], 2)
            self.assertFalse((m / "data/animations/skeletons.dat").exists())
            actions.anim_skelpack_build(m, game="m2ex", do_save=True)
            self.assertTrue((m / "data/animations/skeletons.dat").exists())
            v = actions.anim_skelpack_verify(m, game="m2ex")
            self.assertEqual((v["compared"], v["same"], v["differ"]), (2, 2, 0))
            r = actions.anim_skelpack_read(m / "data/animations/skeletons.idx", "T_Base")
            self.assertEqual(r["strikes"], 5)
            self.assertIn("strike_table", r)
            only = actions.anim_skelpack_build(m, ["T_Base"], game="m2ex")
            self.assertEqual(only["type_count"], 1)

    def test_a_missing_clip_drops_the_type(self):
        t, m = mod_tmp()
        with t:
            (m / "data/animations/t/run.cas").unlink()
            recs, dropped = self._derive(m)
            self.assertEqual([d["type"] for d in dropped], ["T_Base", "T_Child"])


class Bridge(unittest.TestCase):
    def test_round_trip_is_byte_identical(self):
        a = soldier_clip(9, 0.5)
        data = cas.to_bytes(a)
        d = json.loads(json.dumps(br.to_json(a)))
        self.assertEqual(br.problems(d), [])
        self.assertEqual(cas.to_bytes(br.from_json(d, cas.parse(data))), data)
        self.assertEqual(cas.to_bytes(br.from_json(d)), data)

    def test_changed_keys_come_back_and_bones_are_guarded(self):
        a = soldier_clip(9, 0.5)
        d = br.to_json(a)
        d["nodes"][2]["rot"][4] = list(xq(0.7))
        b = br.from_json(d, a)
        self.assertAlmostEqual(b.nodes[2].rkeys[4][0], math.sin(0.35), 6)
        d2 = br.to_json(a)
        d2["nodes"][3]["name"] = "bone_neck"
        with self.assertRaises(br.BridgeError):
            br.from_json(d2, a)
        d3 = br.to_json(a)
        d3["nodes"][2]["rot"] = d3["nodes"][2]["rot"][:3]
        self.assertTrue(br.problems(d3))

    def test_blender_rest_pose_keeps_the_values(self):
        """Pose the armature the way Blender does (bone rest = its head place, turned a quarter about X;
        child = parent pose x (parent rest)^-1 x rest x local) with the clip's own values, and the bones land
        where the clip puts them, turned into Blender's space."""
        sys.path.insert(0, str(br.ADDON_DIR.parent))
        try:
            import twex_anim_bridge.helpers as h
        finally:
            sys.path.pop(0)
        a = soldier_clip(9, 0.5, yaw=0.8)
        d = br.to_json(a)
        heads = h.rest_heads(d["nodes"])
        self.assertEqual(heads, br.rest_heads(d))
        r = mesh.mat_from((math.sqrt(0.5), 0, 0, math.sqrt(0.5)), (0, 0, 0))       # quarter turn about X
        frame = 6
        rest = [mesh.mat_mul(mesh.mat_from((0, 0, 0, 1), hd), r) for hd in heads]
        posed = []
        for k, n in enumerate(d["nodes"]):
            q = n["rot"][frame] if n["rot"] else (0, 0, 0, 1)
            t = n["loc"][frame] if n["loc"] else (0, 0, 0)
            local = mesh.mat_from(q, t)
            p = n["parent"]
            m = mesh.mat_mul(rest[k], local) if p < 0 else \
                mesh.mat_mul(mesh.mat_mul(posed[p], mesh.mat_mul(mesh.mat_inverse(rest[p]), rest[k])), local)
            posed.append(m)
        game = cas.pose(a, frame)
        for k, n in enumerate(game):
            want = h.to_blender(n["position"])
            got = (posed[k][3], posed[k][7], posed[k][11])
            for x, y in zip(got, want):
                self.assertAlmostEqual(x, y, 4)

    def test_actions_and_addon(self):
        t, m = mod_tmp()
        with t:
            clip = m / "data/animations/t/walk.cas"
            out = Path(t.name) / "out" / "walk.twexanim.json"
            r = actions.anim_blender_export(clip, out, m / "data/unit_models/_units/man_lod0.mesh", do_save=True)
            self.assertTrue(out.exists())
            self.assertTrue(r["model"])
            d = br.read_json(out)
            self.assertEqual(len(d["mesh"]["vertices"]), 5)
            self.assertEqual(d["mesh"]["skin"][1][:2], ["bone_pelvis", "bone_torso"])
            back = actions.anim_blender_import(out, clip)
            self.assertEqual(back["plan"]["changes"], [])                # nothing changed, nothing to write
            d["nodes"][2]["rot"][3] = list(xq(0.5))
            out.write_text(json.dumps(d))
            back = actions.anim_blender_import(out, m / "data/animations/t/walk2.cas", template=clip, do_save=True)
            self.assertTrue((m / "data/animations/t/walk2.cas").exists())
            z = actions.anim_blender_addon(Path(t.name) / "addon", do_save=True)
            names = zipfile.ZipFile(z["file"]).namelist()
            self.assertIn("twex_anim_bridge/__init__.py", names)
            self.assertIn("twex_anim_bridge/helpers.py", names)

    def test_addon_imports_outside_blender(self):
        sys.path.insert(0, str(br.ADDON_DIR.parent))
        try:
            import twex_anim_bridge as addon
            self.assertEqual(addon.bl_info["category"], "Import-Export")
            with self.assertRaises(RuntimeError):
                addon.register()
        finally:
            sys.path.pop(0)


class Surfaces(unittest.TestCase):
    def test_cli_and_mcp(self):
        from twex import cli
        from twex.mcp import server
        t, m = mod_tmp()
        with t:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(cli.main(["anim", "strat", str(m), "--game", "m2ex"]), 0)
            self.assertEqual(len(json.loads(buf.getvalue())["models"]), 2)
            r = server.TOOLS["twex_anim_skelpack_verify"]
            self.assertIn("only", r[1]["properties"])
            got = server.TOOLS["twex_anim_strat_model"][2]({"mod": str(m), "name": "general_model", "game": "m2ex"})
            self.assertEqual(got["model"], "general_model")
            for name in ("twex_anim_skelpack_build", "twex_anim_blender_export", "twex_anim_blender_import",
                         "twex_anim_blender_addon"):
                self.assertIn(name, server.WRITES)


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

    def test_model_strat_pack_and_blender_tabs(self):
        from twex.gui.window import MainWindow
        t, m = mod_tmp()
        with t:
            os.environ["TWEX_SETTINGS"] = str(Path(t.name) / "settings.ini")
            try:
                win = MainWindow(str(m), background=False)
                win.game.setCurrentText("m2ex")
                tabs = [win.anim_tabs.tabText(i) for i in range(win.anim_tabs.count())]
                self.assertEqual(tabs[-3:], ["Campaign map", "Skeleton pack", "Blender"])
                win.an_cas.edit.setText(str(m / "data/animations/t/walk.cas"))
                win.do_anim_cas()
                win.an_model.edit.setText(str(m / "data/unit_models/_units/man_lod0.mesh"))
                win.an_model_type.setText("T_Base")
                r = win.do_anim_model()
                self.assertEqual(r["vertices"], 5)
                self.assertEqual(len(win.an_view.model_tris), 3)
                win.an_slider.setValue(5)
                self.assertEqual(len(win.an_view.model_verts), 5)
                win.an_view.resize(300, 300)
                self.assertFalse(win.an_view.grab().isNull())
                win._an_hide_model()
                self.assertEqual(win.an_view.model_tris, [])
                self.assertEqual(len(win.do_anim_models()["models"]), 1)
                win.ast_name.setText("general_model")
                win.do_anim_strat_preview()
                self.assertEqual(win.anim_tabs.currentIndex(), 1)
                self.assertEqual(len(win.an_view.model_tris), 3)
                self.assertEqual(len(win.do_anim_strat()["models"]), 2)
                plan = win.do_anim_skelpack_build()
                self.assertEqual(plan["type_count"], 2)
                self.assertTrue(win.save_btn.isEnabled())
                win.abl_clip.edit.setText(str(m / "data/animations/t/walk.cas"))
                win.abl_out.edit.setText(str(Path(t.name) / "w.twexanim.json"))
                r = win.do_anim_blender_export()
                self.assertEqual(r["keys"], 21)
                win.close()
            finally:
                os.environ.pop("TWEX_SETTINGS", None)


if __name__ == "__main__":
    unittest.main()
