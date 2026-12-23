"""Unit models: drawing them, unit cards from them, a new model from parts of two (twex.campaign.models, mixparts).

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
"""
from array import array
from pathlib import Path
import struct
import tempfile
import unittest

from twex import actions
from twex.anim import mesh as mm

try:
    import numpy as np
    from PIL import Image
except ImportError:
    np = None

RED, GREEN, BLUE, WHITE = (220, 20, 20, 255), (20, 200, 20, 255), (20, 20, 220, 255), (240, 240, 240, 255)
BODY = ["bone_pelvis", "bone_head"]
FILES = {
    "data/descr_sm_factions.txt": "faction milan\nculture southern_european\nfaction slave\nculture southern_european\n",
    "data/export_descr_unit.txt": "type Red Men\ndictionary Red_Men ; words\ncategory infantry\nsoldier red, 60, 0, 1\n"
                                  "ownership milan, slave\n\ntype Boat\ndictionary Boat\ncategory ship\nsoldier red, 8, 0, 1\n"
                                  "ownership milan\n",
}


def square(x0, x1, y0, y1, u0, u1, slot):
    """A square facing the front: 4 vertices with their texture place and bone."""
    return [((x, y, 0.0), (u, v), slot) for x, y, u, v in ((x0, y0, u0, 1.0), (x1, y0, u1, 1.0), (x1, y1, u1, 0.0), (x0, y1, u0, 0.0))]


def make_mesh(groups, held="bone_weapon01"):
    """groups: [(group, name, square)]"""
    verts = [v for _g, _n, sq in groups for v in sq]
    ml = mm.new_mesh([v[0] for v in verts], [(0, 1, 2)], BODY + [held], [v[2] for v in verts])
    m = ml.meshes[0]
    m.streams["2f"].insert(0, mm.Stream("2f", mm.TEXCOORD0, array("f", [c for v in verts for c in v[1]])))
    m.streams["C32"].append(mm.Stream("C32", mm.NORMAL, array("I", [0x8080FF00] * len(verts))))
    m.variations = [mm.Variation(g, n, array("H", [4 * k + i for i in (0, 1, 2, 0, 2, 3)])) for k, (g, n, _s) in enumerate(groups)]
    return ml


@unittest.skipIf(np is None, "NumPy or Pillow isn't installed")
class Models(unittest.TestCase):
    def setUp(self):
        from twex.campaign import mixparts
        from twex.studio.formats.modeldb import Model, Mount, TextureSet, serialize
        from twex.texture import fmt
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name) / "mod"
        for rel, text in FILES.items():
            self.put(rel, text.encode())
        entries = []
        for name, colour, shield, held in (("red", RED, GREEN, "bone_weapon01"), ("blue", BLUE, WHITE, "bone_axe")):
            groups = [("Body", "one", square(-0.4, 0.4, 0, 1.2, 0.0, 0.4, 0)), ("Head", "h1", square(-0.2, 0.2, 1.2, 1.8, 0.1, 0.3, 1)),
                      ("Head", "h2", square(-0.1, 0.1, 1.2, 1.8, 0.1, 0.3, 1)),
                      ("shield0", "s", square(-0.9, -0.5, 0.4, 1.0, 0.6, 0.9, 2))]
            self.put(f"data/unit_models/{name}_lod0.mesh", mm.to_bytes(make_mesh(groups, held)))
            for tag, c in (("fig", colour), ("att", shield), ("n", (128, 128, 255, 0))):
                a = np.zeros((16, 16, 4), np.uint8)
                a[:] = c
                self.put(f"data/unit_models/{name}_{tag}.texture", fmt.wrap(mixparts.dds(a)))
            tex = [TextureSet(f, f"unit_models/{name}_fig.texture", f"unit_models/{name}_n.texture", f"unit_sprites/{name}.spr")
                   for f in ("milan", "slave")]
            att = [TextureSet(f, f"unit_models/{name}_att.texture", f"unit_models/{name}_n.texture", "") for f in ("milan", "slave")]
            entries.append(serialize(Model(name, 1.0, [(f"unit_models/{name}_lod0.mesh", 6400)], tex, att,
                                           [Mount("None", "MTW2_" + name, "", ["w"], [])], -1, [0.0] * 6), name))
        self.put("data/unit_models/battle_models.modeldb",
                 ("22 serialization::archive 3 0 0 0 0 3 0 0\n5 blank " + " ".join(["0"] * 39) + "\n" + "".join(entries)).encode())
        self.a = dict(game="m2ex")

    def put(self, rel, data):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def state(self):
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*")
                if p.is_file() and ".twex" not in p.parts}

    @staticmethod
    def colours(pic):
        """which of the four plain colours are seen, by the strongest channel"""
        a = np.asarray(pic).reshape(-1, 4).astype(int)
        a = a[a[:, 3] > 200][:, :3]
        out = set()
        for name, k in (("red", 0), ("green", 1), ("blue", 2)):
            if (a[:, k] > 2 * np.delete(a, k, 1).max(1) + 20).any():
                out.add(name)
        if (a.min(1) > 120).any():
            out.add("white")
        return out

    def shot(self, what, **k):
        out = self.root.parent / f"{len(list(self.root.parent.iterdir()))}.png"
        r = actions.models_show(self.root, what, out=out, width=120, height=160, yaw=0, pitch=0, **k, **self.a)
        with Image.open(out) as im:
            return r, np.asarray(im.convert("RGBA"))

    def test_show(self):
        r, pic = self.shot("Red Men")
        self.assertEqual((r["model"], r["unit"], r["faction"]), ("red", "Red Men", "milan"))
        self.assertEqual(r["parts"], {"Body": ["one"], "Head": ["h1", "h2"], "shield0": ["s"]})
        self.assertEqual(self.colours(pic), {"red", "green"})
        self.assertEqual(pic[0, 0, 3], 0)                                       # see-through around it
        self.assertTrue(any("skeleton" in n for n in r["notes"]))                # none packed here: as it was made
        xs = np.nonzero((pic[..., 3] > 200) & (pic[..., 1] > 100))[1]
        self.assertGreater(xs.min(), 60)                                         # what is at -x is on our right: left-handed axes
        self.assertEqual(self.colours(self.shot("red", picks={"shield0": "none"})[1]), {"red"})
        wide = (self.shot("red", picks={"Head": "h1"})[1][..., 3] > 0).sum()
        self.assertGreater(wide, (self.shot("red", picks={"Head": 2})[1][..., 3] > 0).sum())
        for bad, words in ((dict(picks={"Tail": 1}), "no part tail"), (dict(picks={"Head": "h9"}), "has no h9"), (dict(width=5), "16 to 4096")):
            with self.assertRaisesRegex(ValueError, words):
                actions.models_show(self.root, "red", **bad, **self.a)
        with self.assertRaisesRegex(ValueError, "no unit or battle model"):
            actions.models_show(self.root, "green men", **self.a)

    def test_cards_and_undo(self):
        self.put("data/ui/units/slave/#Red_Men.tga", b"mine")
        was = self.state()
        r = actions.models_cards(self.root, background="#102030", **self.a)
        self.assertFalse(r["saved"])
        self.assertEqual(self.state(), was)
        r = actions.models_cards(self.root, background="#102030", do_save=True, **self.a)
        self.assertEqual(sorted(x["file"] for x in r["pictures"]), [
            "data/ui/unit_info/milan/Red_Men_info.tga", "data/ui/unit_info/slave/Red_Men_info.tga", "data/ui/units/milan/#Red_Men.tga"])
        self.assertTrue(any("Boat, milan: descr_character.txt gives milan no ship" in x for x in r["left"]))
        with Image.open(self.root / "data/ui/units/milan/#Red_Men.tga") as im:
            self.assertEqual(im.size, (48, 64))
            self.assertEqual(im.getpixel((47, 0))[3], 0)
            self.assertIn("red", self.colours(im))
        with Image.open(self.root / "data/ui/unit_info/milan/Red_Men_info.tga") as im:
            self.assertEqual((im.size, im.convert("RGB").getpixel((159, 0))), ((160, 210), (16, 32, 48)))
        self.assertIn("Nothing to draw", actions.models_cards(self.root, **self.a)["next"])
        again = actions.models_cards(self.root, ["red_men", "nobody"], "slave", ("card",), overwrite=True, **self.a)
        self.assertEqual([x["new"] for x in again["pictures"]], [False])
        self.assertIn("nobody: no such unit", again["left"])
        one = actions.models_cards(self.root, ["Red Men"], overwrite=True, **self.a)            # not the Boat after it
        self.assertEqual((one["made"], one["left"]), (4, []))
        actions.undo(self.root, r["history_entry"])
        self.assertEqual(self.state(), was)

    def test_engine_and_ship_cards(self):
        from .test_campaign_map3d import model, tga
        edu = self.root / "data/export_descr_unit.txt"
        edu.write_bytes(edu.read_bytes() + b"\ntype Thrower\ndictionary Thrower\ncategory siege\nsoldier red, 16, 2, 1\nengine big thrower\nownership milan\n")
        ml = make_mesh([("Body", "frame", square(-1.5, 1.5, 0, 2, 0.0, 0.9, 0))])
        ml.materials[0].textures = ["siege_engines/textures/wood.texture"]
        self.put("data/siege_engines/thrower.mesh", mm.to_bytes(ml))
        self.put("data/siege_engines/textures/wood.texture", (self.root / "data/unit_models/blue_fig.texture").read_bytes())
        self.put("data/descr_engines.txt", b"type big thrower\nculture all\nengine_model_group normal\nengine_mesh siege_engines/thrower.mesh, 40.0\n"
                                           b"engine_mesh siege_engines/far.mesh, max\nengine_model_group dead\nengine_mesh siege_engines/broken.mesh, max\n")
        self.put("data/descr_character.txt", b"type admiral\nfaction milan\nstrat_model cog\n")
        self.put("data/descr_model_strat.txt", b"type cog\nskeleton none\nindiv_range 40\ntexture milan models_strat/textures/sail.tga\nmodel_flexi models_strat/cog.cas, max\n"
                                               b"type galley\nskeleton none\nindiv_range 40\ntexture models_strat/textures/red.tga\nmodel_flexi models_strat/cog.cas, max\n")
        self.put("data/models_strat/cog.cas", model("red"))
        self.put("data/models_strat/textures/sail.tga", tga((250, 250, 250)))
        self.put("data/models_strat/textures/red.tga", tga(RED[:3]))
        r = actions.models_cards(self.root, ["Thrower", "Boat"], kinds=("card",), do_save=True, **self.a)
        self.assertEqual((sorted(x["file"] for x in r["pictures"]), r["left"]),
                         (["data/ui/units/milan/#Boat.tga", "data/ui/units/milan/#Thrower.tga"], []))
        with Image.open(self.root / "data/ui/units/milan/#Thrower.tga") as im:
            self.assertTrue({"red", "blue"} <= set(self.colours(im)))                   # the engine and one of its crew
        with Image.open(self.root / "data/ui/units/milan/#Boat.tga") as im:
            a = np.asarray(im).astype(int)
            self.assertGreater(((a[..., 3] > 200) & (a[..., :3].min(2) > 100)).sum(), 100)
        r, pic = self.shot("Boat", ship="galley")
        self.assertIn("red", self.colours(pic))
        with self.assertRaisesRegex(ValueError, "has no raft"):
            actions.models_show(self.root, "Boat", ship="raft", **self.a)

    def test_mix(self):
        was = self.state()
        out = self.root.parent / "mixed.png"
        k = dict(take={"blue": ["head", "shield0"]}, **self.a)
        dry = actions.models_mix(self.root, "both", "Red Men", out=out, **k)
        self.assertEqual(self.state(), was)
        self.assertFalse(dry["game_ready"])
        self.assertIn("Not proven game-ready", dry["about_that"])
        with Image.open(out) as im:
            self.assertEqual(self.colours(im.convert("RGBA")), {"red", "blue", "white"})     # red body, blue head, white shield
        r = actions.models_mix(self.root, "both", "Red Men", do_save=True, **k)
        self.assertEqual(self.colours(self.shot("both")[1]), {"red", "blue", "white"})        # the same from the saved files
        ml = mm.read(self.root / "data/unit_models/_Units/both/both_lod0.mesh")
        m = ml.meshes[0]
        self.assertEqual([(v.group, v.name) for v in m.variations], [("Body", "one"), ("Head", "h1"), ("Head", "h2"), ("shield0", "s")])
        self.assertEqual(m.num_vertices, 16)
        self.assertEqual(m.bonemap, [("bone_pelvis", 0), ("bone_head", 1), ("bone_weapon01", 2), ("bone_axe", 3)])
        self.assertEqual(mm.slots_of(m)[0], [0] * 4 + [1] * 8 + [3] * 4)                      # its shield keeps its own bone
        self.assertEqual(mm.problems(ml), [])
        from twex.studio.formats.modeldb import ModelDb
        db = ModelDb.read(self.root / "data/unit_models/battle_models.modeldb")
        new = db.get("both")
        self.assertEqual((db.count, [t.faction for t in new.textures], new.textures[0].sprite, new.mounts[0].skeleton),
                         (4, ["milan", "slave"], "unit_sprites/red.spr", "MTW2_red"))
        self.assertEqual(new.textures[0].texture, new.textures[1].texture)                    # the same sources, one file
        with self.assertRaisesRegex(ValueError, "already"):
            actions.models_mix(self.root, "both", "red", **k)
        actions.undo(self.root, r["history_entry"])
        self.assertEqual(self.state(), was)

    def test_sprites(self):
        from types import SimpleNamespace as N
        from unittest import mock
        from twex.anim import view3d as v3
        from twex.campaign import sprites as sp
        slots = [N(word=w, path=w) for w in ("stand_a_idle", "walk", "ready", "eager_attack_right_mid_b_stab_success",
                                             "eager_attack_centre_mid_c_stab_success", "eager_attack_centre_mid_c_stab_fail", "retreat")]
        frames = {"stand_a_idle": 31, "walk": 9, "ready": 31, "eager_attack_centre_mid_c_stab_success": 5}

        def pose(_s, _name, slot="", at=0.0, weapons=()):
            here = np.eye(4)
            here[2, 3] = 5 * at if slot == "walk" else 0                         # the clip walks 5 metres
            return BODY, np.array([here, here]), slot, here[:3, 3], 2
        with mock.patch.multiple(v3.Skeletons, get=lambda _s, n: N(name=n, slots=slots, bones=[]),
                                 clip=lambda _s, p: N(frames=frames.get(p, 7)), pose=pose):
            was = self.state()
            r = actions.models_sprites(self.root, **self.a)
            self.assertEqual(r["without_their_sprite"], {"red": ["unit_sprites/red.spr"], "blue": ["unit_sprites/blue.spr"]})
            out = self.root.parent / "s.png"
            r = actions.models_sprites(self.root, ["Red Men"], out=out, **self.a)
            self.assertEqual(self.state(), was)
            r = actions.models_sprites(self.root, missing=True, do_save=True, **self.a)
            self.assertEqual([x["model"] for x in r["made"]], ["red", "blue"])
            mix = actions.models_mix(self.root, "both", "red", take={"blue": ["head"]}, **self.a)
        self.assertEqual(mix["sprites"], 1)
        data = (self.root / "data/unit_sprites/milan_red_sprite.spr").read_bytes()
        s = sp.parse(data)
        self.assertEqual(sp.to_bytes(s), data)
        self.assertEqual([len(m) // 4 for m in s.moves], [1, 4, 0, 1, 0, 0, 0, 0, 0, 0, 2, 1, 0, 0, 0, 0])
        self.assertAlmostEqual(s.scale, 21.368, 2)
        u, v, left, top, right, bottom, page = s.moves[0][0]
        metre = 256 / s.scale
        self.assertAlmostEqual((bottom - top) * 256 / metre, 1.8, delta=0.5)                           # as tall as the man
        self.assertGreater(v, bottom - 4 / 256)                                                        # his feet are the middle
        self.assertEqual({round(r[4] - r[2], 4) for r in s.moves[1][::4]}, {round(right - left, 4)})   # he walks on the spot
        sheet = v3.picture(self.root / "data/unit_sprites/milan_red_sprite_000.texture")
        self.assertEqual((sheet.shape, page), ((256, 256, 4), 0))
        self.assertEqual(self.colours(sheet), {"red"})                                                 # and not the green shield
        from twex.studio.formats.modeldb import ModelDb
        db = ModelDb.read(self.root / "data/unit_models/battle_models.modeldb")
        self.assertEqual({t.sprite for t in db.get("red").textures}, {"unit_sprites/milan_red_sprite.spr"})
        seen = actions.models_sprites(self.root, ["data/unit_sprites/milan_red_sprite.spr"], out=self.root.parent / "t.png", do_save=True, **self.a)
        self.assertEqual((seen["frames"]["walk"], seen["problems"]), (4, []))
        page = (self.root / "data/unit_sprites/milan_red_sprite_000.texture")
        kept = page.read_bytes()
        page.unlink()
        seen = actions.models_sprites(self.root, ["unit_sprites/milan_red_sprite.spr"], **self.a)
        self.assertEqual(seen["problems"], ["unit_sprites/milan_red_sprite_000.texture isn't there"])
        with self.assertRaisesRegex(ValueError, "stops in the middle"):
            sp.parse(data[:-9])
        page.write_bytes(kept)
        actions.undo(self.root, r["history_entry"])
        self.assertEqual(self.state(), was)

    @staticmethod
    def ms3d(parts, joints, picture=""):
        """A .ms3d from [(name, [((x, y, z), (s, t), [(joint, percent)])...three a triangle])]."""
        pts = [c for _n, cs in parts for c in cs]
        b = b"MS3D000000" + struct.pack("<iH", 4, len(pts))
        for p, _uv, w in pts:
            b += struct.pack("<B3fbB", 0, *p, w[0][0], 1)
        b += struct.pack("<H", len(pts) // 3)
        for k in range(0, len(pts), 3):
            uv = [pts[k + i][1] for i in range(3)]
            b += struct.pack("<H3H9f3f3fBB", 0, k, k + 1, k + 2, *(0, 0, -1) * 3, *(u[0] for u in uv), *(u[1] for u in uv), 1, 0)
        b += struct.pack("<H", len(parts))
        at = 0
        for n, cs in parts:
            m = len(cs) // 3
            b += struct.pack(f"<B32sH{m}Hb", 0, n.encode(), m, *range(at, at + m), 0)
            at += m
        b += struct.pack("<H32s16fffB128s128s", 1, b"skin", *(0,) * 18, 0, picture.encode(), b"")
        b += struct.pack("<ffiH", 24, 0, 1, len(joints))
        for j in joints:
            b += struct.pack("<B32s32s6fHH4f", 0, j.encode(), b"", *(0,) * 6, 1, 0, *(0,) * 4)
        b += struct.pack("<i4i", 1, 0, 0, 0, 0) + struct.pack("<i", 1)
        for _p, _uv, w in pts:
            more = [x for x, _s in w[1:]] + [-1] * (4 - len(w))
            b += struct.pack("<3b3B", *more[:3], *([s for _x, s in w] + [0, 0, 0])[:3])
        return b

    def test_mix_a_milkshape_part(self):
        from twex.anim import ms3d
        d = self.root.parent / "ms"
        d.mkdir()
        corners = [((-.4, 1.5, 0), (0, 0)), ((.4, 1.5, 0), (1, 0)), ((.4, 2.4, 0), (1, 1)), ((-.4, 1.5, 0), (0, 0)), ((.4, 2.4, 0), (1, 1)), ((-.4, 2.4, 0), (0, 1))]
        hat = [(p, t, [(1, 70), (0, 30)]) for p, t in corners]
        f = d / "hat.ms3d"
        f.write_bytes(self.ms3d([("head_new", hat), ("plume", hat[:3])], ["bone_pelvis", "Bone_Head"], ".\\green.tga"))
        o = ms3d.read(f.read_bytes())
        self.assertEqual((len(o.vertices), [g.name for g in o.groups], o.weights[0]), (9, ["head_new", "plume"], [(1, .7), (0, .3)]))
        k = dict(take={str(f): ["Head", "plume"]}, sprites=False, factions_=["milan"], **self.a)
        with self.assertRaisesRegex(ValueError, "green.tga beside it"):
            actions.models_mix(self.root, "hatted", "red", **k)
        Image.new("RGB", (16, 16), (0, 230, 0)).save(d / "green.dds")
        out = d / "o.png"
        r = actions.models_mix(self.root, "hatted", "red", out=out, do_save=True, **k)
        self.assertEqual((r["from"], r["parts"]["Head"], r["parts"]["plume"]), ({"hat.ms3d": ["head", "plume"]}, ["head_new"], ["plume"]))
        self.assertTrue(any("flat" in w for w in r["warnings"]))
        with Image.open(out) as im:
            self.assertIn("green", self.colours(im.convert("RGBA")))
        ml = mm.read(self.root / "data/unit_models/_Units/hatted/hatted_lod0.mesh")
        self.assertEqual(mm.problems(ml), [])
        m = ml.meshes[0]
        v = next(v for v in m.variations if v.name == "head_new")
        at = lambda sem: np.frombuffer(m.stream(sem).data, np.uint32 if m.stream(sem).kind == "C32" else np.float32).reshape(m.num_vertices, -1)
        self.assertEqual(len(set(v.tris)), 4)                                         # the shared corners are joined
        np.testing.assert_allclose(at(mm.POSITION)[v.tris[0]], (.4, 1.5, 0), atol=1e-6)       # mirrored
        np.testing.assert_allclose(at(mm.BLEND_WEIGHTS)[v.tris[0]], (.7, .3), atol=1e-6)
        self.assertEqual(int(at(mm.BLEND_INDICES)[v.tris[0], 0]) >> 8, 1 << 8 | 0)
        for bad, words in ((self.ms3d([("head", hat)], ["bone_pelvis", "bone_tail"]), "bone_tail"), (f.read_bytes()[:200], "too early"),
                           (b"nothing", "isn't a Milkshape")):
            (d / "bad.ms3d").write_bytes(bad)
            with self.assertRaisesRegex(ValueError, words):
                actions.models_mix(self.root, "x", "red", take={str(d / "bad.ms3d"): ["head"]}, skin=str(d / "green.dds"), **self.a)
        from twex.campaign.cli import _taken
        self.assertEqual(_taken(["C:/a/hat.ms3d:head,plume"]), {"C:/a/hat.ms3d": ["head", "plume"]})

    def test_mix_leaves_out_and_refuses(self):
        r = actions.models_mix(self.root, "bare", "red", drop=["Shield0"], weapons_from="blue", factions_=["slave"], do_save=True, **self.a)
        self.assertEqual((r["parts"], r["factions"]), ({"Body": ["one"], "Head": ["h1", "h2"]}, 1))
        for k, words in ((dict(take={"blue": ["tail"]}), "no part tail"), (dict(), "at least one part"),
                         (dict(take={"blue": ["head"], "bare": ["Head"]}), "both"), (dict(drop=["Head"], factions_=["venice"]), "no texture")):
            with self.assertRaisesRegex(ValueError, words):
                actions.models_mix(self.root, "x", "red", **k, **self.a)
        with self.assertRaisesRegex(ValueError, "letters"):
            actions.models_mix(self.root, "a b", "red", drop=["Head"], **self.a)
        other = make_mesh([("Head", "h", square(0, 1, 0, 1, 0, .4, 0))])
        other.meshes[0].bonemap[0] = ("bone_horse", 0)
        self.put("data/unit_models/blue_lod0.mesh", mm.to_bytes(other))
        with self.assertRaisesRegex(ValueError, "different skeletons"):
            actions.models_mix(self.root, "x", "red", take={"blue": ["Head"]}, **self.a)

    def test_list_with_an_object_number_round_trips(self):
        ml = make_mesh([("Body", "b", square(0, 1, 0, 1, 0, .4, 0))])
        ml.tracked = True
        data = mm.to_bytes(ml)
        back = mm.parse(data)
        self.assertTrue(back.tracked)
        self.assertEqual(mm.to_bytes(back), data)

    def test_dds_has_every_size(self):
        from twex.campaign import mixparts
        from twex.texture import fmt
        pic = fmt.picture(mixparts.dds(np.full((8, 32, 4), 200, np.uint8)))
        self.assertEqual((pic.width, pic.height, pic.mipmaps, pic.format), (32, 8, 6, "DXT5"))
        s = mixparts.stack([np.zeros((8, 8, 4), np.uint8), np.full((16, 16, 4), 9, np.uint8)])
        self.assertEqual((s.shape, s[0, 0, 0], s[-1, 0, 0]), ((32, 16, 4), 0, 9))


if __name__ == "__main__":
    unittest.main()
