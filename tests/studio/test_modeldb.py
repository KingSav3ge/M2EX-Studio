"""battle_models.modeldb: reading, round trips, appending, and importing
units between two mods that keep their models in one."""
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from fixtures import add_mod_data, make_mod  # noqa: E402
from twex.studio.edit import modimport, save  # noqa: E402
from twex.studio.edit.mapdoc import MapDoc  # noqa: E402
from twex.studio.formats import modeldb as M  # noqa: E402

BLANK = "5 blank " + " ".join(["0"] * 39) + "\n"


def S(v):
    return f"{len(v)} {v}" if v else "0"


def entry(name, factions=("england",), mount=False, att_sprite=False):
    d = f"unit_models/_units/{name}"
    tex = "".join(f"{S(f)}\n{S(f'{d}/textures/{name}_{f}.texture')}\n{S(f'{d}/textures/{name}_normal.texture')}\n"
                  f"{S(f'unit_sprites/{f}_{name}_sprite.spr')}\n" for f in factions)
    a = f"{d}/textures/{name}_att.texture"
    att = f"1\n{S('england')}\n{S(a)}\n{S(a)}\n" + (f"{S('unit_sprites/x_sprite.spr')}\n" if att_sprite else "0\n")
    if mount:
        mt = f"1\n{S('horse')} {S('fs_hc_spearman')} 0 \n0\n0\n"
    else:
        mt = f"1\n{S('none')} {S('MTW2_Spear')} 0 \n1 {S('MTW2_Mace_Pri')}\n0\n"
    lod = f"{S(f'{d}/{name}_lod0.mesh')} 121\n"
    return f"{S(name)}\n1 1\n{lod}{len(factions)}\n{tex}{att}{mt}-1 0 0 0 0 0 0\n"


def db_text(entries, blank=True):
    body = (BLANK if blank else "") + "".join(entries)
    return f"22 serialization::archive 3 0 0 0 0 {len(entries) + (1 if blank else 0)} 0 0\n{body}"


def padded_first(name):
    # the shape of a modeldb with no blank entry: pairs of zeros after fields
    m = f"unit_models/_units/{name}/{name}_lod0.mesh"
    return (f"{S(name)} 1 0 0 1 0 0\n{S(m)} 121 0 0\n1 0 0\n{S('england')}\n"
            f"{S('a.texture')}\n{S('n.texture')}\n{S('s_sprite.spr')}\n0 0 0\n1 0 0\n"
            f"{S('none')} {S('MTW2_Spear')} 0 \n0\n0 0 0\n-1 0 0 0 0 0 0 0 0\n")


class Reading(unittest.TestCase):
    def test_round_trip_and_fields(self):
        t = db_text([entry("spearmen"), entry("knights", ("england", "france"), mount=True, att_sprite=True)])
        db = M.ModelDb.parse(t)
        self.assertEqual([m.name for m in db.models], ["spearmen", "knights"])
        self.assertEqual(db.encode().decode("latin-1"), t)
        k = db.get("KNIGHTS")
        self.assertEqual(k.factions(), ["england", "france"])
        self.assertEqual(k.mounts[0].kind, "horse")
        self.assertEqual(k.attachments[0].sprite, "unit_sprites/x_sprite.spr")
        self.assertIn("unit_models/_units/knights/knights_lod0.mesh", k.files())

    def test_no_blank_first_entry_padded(self):
        t = "22 serialization::archive 3 0 0 0 0 2 0 0\n" + padded_first("pony") + entry("archers")
        db = M.ModelDb.parse(t)
        self.assertTrue(db.models[0].padded)
        self.assertEqual(db.models[0].lods[0][1], 121)
        self.assertEqual(db.models[1].name, "archers")
        # the padded entry comes out unpadded when copied elsewhere
        again = M.ModelDb.parse(db_text([db.entry_text(db.models[0]), entry("x")]))
        self.assertEqual(again.models[0].lods, db.models[0].lods)

    def test_append(self):
        db = M.ModelDb.parse(db_text([entry("a")]))
        other = M.ModelDb.parse(db_text([entry("b"), entry("c")]))
        db.append([other.entry_text(other.get("c")), other.entry_text(other.get("b"), "b2")])
        self.assertEqual(db.count, 4)
        self.assertEqual([m.name for m in db.models], ["a", "c", "b2"])

    def test_bad_file(self):
        with self.assertRaises(M.ModelDbError):
            M.ModelDb.parse("12 not_an_archive 3")
        with self.assertRaises(M.ModelDbError):
            M.ModelDb.parse(db_text([entry("a")])[:-30])


class BinaryImport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.dst = add_mod_data(make_mod(base / "dst"))
        self.src = add_mod_data(make_mod(base / "src"))
        for root in (self.dst, self.src):
            (root / "data/descr_model_battle.txt").unlink()       # binary modeldbs only
        (self.dst / "data/unit_models").mkdir(parents=True, exist_ok=True)
        (self.dst / "data/unit_models/battle_models.modeldb").write_bytes(
            ("22 serialization::archive 3 0 0 0 0 2 0 0\n" + padded_first("peasant") + entry("knight")).encode())
        (self.src / "data/unit_models").mkdir(parents=True, exist_ok=True)
        (self.src / "data/unit_models/battle_models.modeldb").write_bytes(
            db_text([entry("peasant"), entry("knight"), entry("longbow", ("england", "wales"))]).encode())
        edu = self.src / "data/export_descr_unit.txt"
        edu.write_bytes(edu.read_bytes() + (
            "\r\ntype             Longbowmen\r\ndictionary       Longbowmen\r\ncategory         infantry\r\n"
            "soldier          longbow, 60, 0, 1\r\nownership        england, wales\r\n"
            "recruit_priority_offset 0\r\n").encode())
        txt = self.src / "data/text/export_units.txt"
        txt.write_bytes(txt.read_bytes() + "{Longbowmen}Longbowmen\r\n{Longbowmen_descr}Bows.\r\n"
                        "{Longbowmen_descr_short}Bows.\r\n".encode("utf-16-le"))
        for rel in ("unit_models/_units/longbow/longbow_lod0.mesh",
                    "unit_models/_units/longbow/textures/longbow_england.texture",
                    "unit_models/_units/longbow/textures/longbow_wales.texture",
                    "unit_models/_units/longbow/textures/longbow_normal.texture",
                    "unit_models/_units/longbow/textures/longbow_att.texture",
                    "unit_sprites/england_longbow_sprite.spr", "unit_sprites/england_longbow_sprite.tga"):
            p = self.src / "data" / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(rel.encode())

    def tearDown(self):
        self.tmp.cleanup()

    def test_import_between_binary_modeldbs(self):
        d = MapDoc(self.dst)
        before = (self.dst / "data/unit_models/battle_models.modeldb").read_bytes()
        ip = modimport.plan_units(d, self.src, ["Longbowmen"])
        rels = {c.rel for c in ip.plan.changes}
        self.assertIn("data/unit_models/battle_models.modeldb", rels)
        self.assertIn("data/unit_models/_units/longbow/textures/longbow_england.texture", rels)
        self.assertNotIn("data/unit_models/_units/longbow/textures/longbow_wales.texture", rels)  # no wales here
        self.assertIn("data/unit_sprites/england_longbow_sprite.tga", rels)                       # the sprite's page
        self.assertTrue(any("wales left out" in n for n in ip.notes))
        entry_ = save.apply(ip.plan)
        db = M.ModelDb.read(self.dst / "data/unit_models/battle_models.modeldb")
        self.assertEqual([m.name for m in db.models], ["peasant", "knight", "longbow"])
        self.assertTrue(db.models[0].padded)                       # the first entry is left as it was
        self.assertEqual(db.get("longbow").factions(), ["england"])
        save.undo_save(self.dst, entry_["id"])
        self.assertEqual((self.dst / "data/unit_models/battle_models.modeldb").read_bytes(), before)

    def test_files_from_the_other_mods_own_packs(self):
        # a Kingdoms campaign keeps its files in <mod>/packs, not loose
        from test_pack import make_pack
        packed = {}
        for f in list((self.src / "data/unit_models/_units/longbow").rglob("*")) + \
                list((self.src / "data/unit_sprites").glob("*")):
            if f.is_file():
                packed["data/" + f.relative_to(self.src / "data").as_posix()] = f.read_bytes()
                f.unlink()
        packed["data/ui/units/england/#Longbowmen.tga"] = b"card"
        (self.src / "packs").mkdir()
        make_pack(self.src / "packs" / "campaign_data.pack", packed)
        ip = modimport.plan_units(MapDoc(self.dst), self.src, ["Longbowmen"])
        got = {c.rel.lower(): c.data for c in ip.plan.changes}
        tex = "data/unit_models/_units/longbow/textures/longbow_england.texture"
        self.assertEqual(got[tex], tex[5:].encode())
        self.assertIn("data/unit_sprites/england_longbow_sprite.tga", got)          # its page, from the pack
        self.assertEqual(got["data/ui/units/england/#longbowmen.tga"], b"card")
        self.assertFalse([x for x in ip.warnings if "neither" in x], ip.warnings)

    def test_modeldb_checks_and_report(self):
        from twex.studio.check import rules
        from twex.studio.check.modrules import missing_files_report
        from twex.studio.game.moddata import ModData
        db = self.dst / "data/unit_models/battle_models.modeldb"
        db.write_bytes(db.read_bytes() + entry("ghost", ("atlantis",)).encode())
        t = db.read_bytes().replace(b" 0 0 0 0 2 0 0", b" 0 0 0 0 3 0 0", 1)
        db.write_bytes(t)
        (self.dst / "data/descr_model_battle.txt").write_bytes(b"type stray\r\n")
        doc = MapDoc(self.dst)
        found = {f.rule: f.message for f in rules.run(doc, only=["mod.models", "mod.dmb"]).findings}
        self.assertIn("textures for atlantis", found["mod.models"])
        self.assertIn("ignored", found["mod.dmb"])
        self.assertEqual(ModData(self.dst / "data").model_names()[1], "battle_models.modeldb")
        rep = missing_files_report(ModData(self.dst / "data"))
        self.assertIn("unit_models/battle_models.modeldb:", rep)
        self.assertIn("unit_models/_units/ghost/ghost_lod0.mesh", rep)
        self.assertIn("couldn't be looked in", rep)

    def test_models_already_there_are_left(self):
        d = MapDoc(self.dst)
        ip = modimport.plan_units(d, self.src, ["Knights"])
        self.assertNotIn("data/unit_models/battle_models.modeldb", {c.rel for c in ip.plan.changes})

    def test_same_name_different_model_comes_in_renamed(self):
        edu = self.src / "data/export_descr_unit.txt"
        edu.write_bytes(edu.read_bytes() + (
            "\r\ntype             Militia\r\ndictionary       Militia\r\ncategory         infantry\r\n"
            "soldier          peasant, 60, 0, 1   ; townsfolk\r\nownership        england\r\n"
            "recruit_priority_offset 0\r\n").encode())
        ip = modimport.plan_units(MapDoc(self.dst), self.src, ["Militia"])
        self.assertTrue(any("peasant is already here but differs" in n and "peasant_src" in n for n in ip.notes),
                        ip.notes)
        save.apply(ip.plan)
        db = M.ModelDb.read(self.dst / "data/unit_models/battle_models.modeldb")
        self.assertEqual([m.name for m in db.models], ["peasant", "knight", "peasant_src"])
        self.assertTrue(db.models[0].padded)                      # ours untouched
        edu_here = (self.dst / "data/export_descr_unit.txt").read_text(encoding="latin-1")
        self.assertIn("soldier          peasant_src, 60, 0, 1   ; townsfolk", edu_here)


class TextModelClash(unittest.TestCase):
    def test_text_models(self):
        with tempfile.TemporaryDirectory() as t:
            dst = add_mod_data(make_mod(Path(t) / "dst"))
            src = add_mod_data(make_mod(Path(t) / "Other Mod"))
            dmb = src / "data/descr_model_battle.txt"
            dmb.write_bytes(dmb.read_bytes().replace(b"unit_models/x.tga", b"unit_models/z.tga"))
            (src / "data/unit_models/z.tga").write_bytes(b"z")
            edu = src / "data/export_descr_unit.txt"
            edu.write_bytes(edu.read_bytes() + (
                "\r\ntype             Militia\r\ndictionary       Militia\r\ncategory         infantry\r\n"
                "soldier          peasant, 60, 0, 1\r\nownership        england\r\n"
                "recruit_priority_offset 0\r\n\r\ntype             Lancers\r\ndictionary       Lancers\r\n"
                "category         cavalry\r\nsoldier          knight, 40, 0, 1\r\nownership        england\r\n"
                "recruit_priority_offset 0\r\n").encode())
            ip = modimport.plan_units(MapDoc(dst), src, ["Militia", "Lancers"])
            self.assertTrue(any("knight is already here and the same" in n for n in ip.notes), ip.notes)
            save.apply(ip.plan)
            here = (dst / "data/descr_model_battle.txt").read_text(encoding="latin-1")
            self.assertIn("type peasant_other_mod", here)
            self.assertIn("unit_models/z.tga", here)
            self.assertEqual(here.count("type knight"), 1)          # the same model: not copied again
            edu_here = (dst / "data/export_descr_unit.txt").read_text(encoding="latin-1")
            self.assertIn("soldier          peasant_other_mod, 60", edu_here)
            self.assertIn("soldier          knight, 40", edu_here)


class CardFolders(unittest.TestCase):
    def test_survey_suggest_and_copy(self):
        from twex.studio.game import cards
        from twex.studio.game.moddata import ModData
        with tempfile.TemporaryDirectory() as t:
            root = add_mod_data(make_mod(Path(t) / "mod"))
            data = root / "data"
            # england renamed from "anglia": its cards are still in ui/units/anglia
            for f in ("#Peasants.tga", "#Knights.tga"):
                (data / "ui/units/anglia").mkdir(parents=True, exist_ok=True)
                (data / "ui/units/anglia" / f).write_bytes(b"card")
            (data / "ui/units/slave").mkdir(parents=True)
            (data / "ui/units/slave/#Peasants.tga").write_bytes(b"card")
            (data / "ui/unit_info/england").mkdir(parents=True)
            (data / "ui/unit_info/england/Knights_info.tga").write_bytes(b"info")
            md = ModData(data)
            found, orphans = cards.survey(md)
            by = {fc.faction: fc for fc in found}
            self.assertEqual(orphans["card"], ["anglia"])
            self.assertIsNone(by["england"].folder["card"])
            self.assertEqual(by["england"].suggestion["card"], ("anglia", 2))
            self.assertEqual(by["england"].missing["info picture"], ["Peasants"])
            from twex.studio.check import rules
            rep = rules.run(MapDoc(root), only=["mod.unit_cards"])
            msgs = [f.message for f in rep.findings]
            self.assertTrue(any("england has no ui/units/england folder, and 2 of the 2 unit(s)" in m
                                and "anglia" in m for m in msgs))
            d = MapDoc(root)
            ip = modimport.plan_card_folders(d, {"card": {"england": "anglia"}})
            self.assertEqual(sorted(c.rel for c in ip.plan.changes),
                             ["data/ui/units/england/#Knights.tga", "data/ui/units/england/#Peasants.tga"])
            save.apply(ip.plan)
            self.assertTrue((data / "ui/units/england/#Knights.tga").is_file())
            self.assertTrue((data / "ui/units/anglia/#Knights.tga").is_file())     # copied, not moved


class CardFallbacks(unittest.TestCase):
    def test_mercs_and_pinned_folders_count(self):
        from twex.studio.game import cards
        from twex.studio.game.moddata import ModData
        with tempfile.TemporaryDirectory() as t:
            root = add_mod_data(make_mod(Path(t) / "mod"))
            data = root / "data"
            (data / "ui/units/mercs").mkdir(parents=True)
            (data / "ui/units/mercs/#Knights.tga").write_bytes(b"card")
            (data / "ui/custom").mkdir(parents=True)
            (data / "ui/custom/#Peasants.tga").write_bytes(b"card")
            edu = data / "export_descr_unit.txt"
            edu.write_bytes(edu.read_bytes().replace(b"dictionary       Peasants\r\n",
                                                     b"dictionary       Peasants\r\ncard_pic_dir     ui/custom\r\n"))
            found, _ = cards.survey(ModData(data))
            eng = {fc.faction: fc for fc in found}["england"]
            self.assertIsNone(eng.folder["card"])
            self.assertEqual(eng.missing["card"], [])             # mercs has Knights, the pin has Peasants


if __name__ == "__main__":
    unittest.main()
