"""File > New mod folder."""
import codecs
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from fixtures import add_mod_data, make_mod  # noqa: E402
from twit.studio.check import rules  # noqa: E402
from twit.studio.edit import newmod, save  # noqa: E402
from twit.studio.edit.mapdoc import MapDoc  # noqa: E402


class NewMod(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.mods = Path(self.tmp.name) / "mods"
        self.mods.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_empty_mod_opens_and_undoes(self):
        np_ = newmod.plan(newmod.NewModSpec(self.mods, "Fresh_Mod", from_game=False))
        e = save.apply(np_.plan)
        root = self.mods / "Fresh_Mod"
        for f in ("data/ui/units/mercs", "data/unit_models/_units", "data/world/maps/campaign/imperial_campaign",
                  "data/ui/northern_european/portraits/portraits", "data/sounds/music"):
            self.assertTrue((root / f).is_dir(), f)
        t = (root / "data/text/export_units.txt").read_bytes()
        self.assertTrue(t.startswith(codecs.BOM_UTF16_LE + "¬".encode("utf-16-le")))
        self.assertTrue((root / "data/descr_sm_factions.txt").read_bytes().startswith(b";"))
        self.assertIn(b"@mods\\Fresh_Mod\\Fresh_Mod.cfg", (root / "Fresh_Mod.bat").read_bytes())
        self.assertFalse((root / "data/descr_projectile.txt").exists())          # group not chosen
        d = MapDoc(root)
        self.assertEqual((d.width, d.height), (120, 90))
        self.assertEqual(rules.run(d).failed, {})
        save.undo_save(root, e["id"])
        self.assertEqual([p for p in root.rglob("*") if ".twex" not in p.parts], [])

    def test_copy_from_a_mod(self):
        src = add_mod_data(make_mod(Path(self.tmp.name) / "src"))
        np_ = newmod.plan(newmod.NewModSpec(self.mods, "Copy_Mod", groups=["core", "text"], source=src,
                                            starter_map=False, launcher=False, from_game=False))
        save.apply(np_.plan)
        root = self.mods / "Copy_Mod"
        self.assertEqual((root / "data/descr_sm_factions.txt").read_bytes(),
                         (src / "data/descr_sm_factions.txt").read_bytes())
        self.assertTrue((root / "data/descr_mount.txt").read_bytes().startswith(b";"))   # source lacks it
        self.assertFalse((root / "data/world/maps/base/map_regions.tga").exists())

    def test_from_the_base_game(self):
        import struct
        from test_pack import make_pack
        game = Path(self.tmp.name)
        (game / "packs").mkdir()
        (game / "data").mkdir()
        (game / "data" / "descr_caps_ex.txt").write_bytes(b"; M2EX's own\r\n")
        def s(v):
            return struct.pack("<H", len(v)) + v.encode("utf-16-le")
        sb = struct.pack("<HHI", 2, 2048, 1) + s("Spearmen") + s("Spearmen") + struct.pack("<I", 0)
        make_pack(game / "packs" / "data_0.pack", {"data/descr_sm_factions.txt": b"faction england\r\n",
                                                    "data/text/export_units.txt.strings.bin": sb})
        np_ = newmod.plan(newmod.NewModSpec(self.mods, "Game_Mod", groups=["core", "text", "campaign_rules"],
                                            starter_map=False, launcher=False))
        save.apply(np_.plan)
        root = self.mods / "Game_Mod" / "data"
        self.assertEqual((root / "descr_sm_factions.txt").read_bytes(), b"faction england\r\n")
        self.assertEqual((root / "descr_caps_ex.txt").read_bytes(), b"; M2EX's own\r\n")
        self.assertIn("{Spearmen}Spearmen", (root / "text/export_units.txt").read_bytes().decode("utf-16"))
        self.assertTrue((root / "descr_mount.txt").read_bytes().startswith(b";  descr_mount"))   # nowhere: empty

    def test_refusals(self):
        (self.mods / "Taken").mkdir()
        (self.mods / "Taken" / "x.txt").write_text("x")
        self.assertTrue(newmod.check(newmod.NewModSpec(self.mods, "Taken")))
        self.assertTrue(newmod.check(newmod.NewModSpec(self.mods, "bad name")))
        self.assertTrue(newmod.check(newmod.NewModSpec(self.mods, "ok", groups=["nope"])))


if __name__ == "__main__":
    unittest.main()
