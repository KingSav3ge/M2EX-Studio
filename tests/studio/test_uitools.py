"""Interface changes: pictures, sprite sheets, faction looks, text, and what
can be switched off on screen."""
import io
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from fixtures import add_mod_data, make_mod  # noqa: E402
from test_pack import make_pack  # noqa: E402
from twex.studio.edit import factionlook, save, sprites, uiassets, uiscreen, uitext  # noqa: E402
from twex.studio.edit.mapdoc import MapDoc, StudioError  # noqa: E402
from twex.studio.game.moddata import ModData  # noqa: E402


def tga(w, h, colour=(200, 30, 30, 255)):
    buf = io.BytesIO()
    Image.new("RGBA", (w, h), colour).save(buf, format="TGA")
    return buf.getvalue()


def png(w, h, colour=(0, 0, 255, 255)):
    buf = io.BytesIO()
    Image.new("RGBA", (w, h), colour).save(buf, format="PNG")
    return buf.getvalue()


SD = """<sprite_definitions version="7">
  <page file="stratpage_01.tga" w="64" h="64">
    <sprite name="END_TURN" x="0" y="0" w="16" h="16" alpha="1"/>
<sprite name="FACTION_LOGO_ENGLAND" x="16" y="0" w="32" h="32" alpha="1"/>
  </page>
</sprite_definitions>
"""


class UiBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.game = Path(self.tmp.name) / "game"
        self.root = add_mod_data(make_mod(self.game / "mods" / "mod"))
        data = self.root / "data"
        # the game's own: a loose picture, a packed one, a packed compiled text file
        (self.game / "data/ui/ancillaries").mkdir(parents=True)
        (self.game / "data/ui/ancillaries/lute.tga").write_bytes(tga(20, 20))
        import struct

        def s(v):
            return struct.pack("<H", len(v)) + v.encode("utf-16-le")
        sb = struct.pack("<HHI", 2, 2048, 2) + s("END_TURN") + s("End Turn") + s("SAVE") + s("Save") + \
            struct.pack("<I", 0)
        (self.game / "packs").mkdir()
        make_pack(self.game / "packs" / "data_0.pack", {"data/ui/units/england/#knights.tga": tga(48, 64),
                                                         "data/text/menu_english.txt.strings.bin": sb})
        # the mod's own interface
        for rel, b in (("ui/strategy.sd.xml", SD.replace("\n", "\r\n").encode()),
                       ("ui/southern_european/interface/stratpage_01.tga", tga(64, 64, (10, 10, 10, 255))),
                       ("ui/northern_european/interface/stratpage_01.tga", tga(64, 64, (90, 90, 90, 255))),
                       ("ui/faction_symbols/england.tga", tga(30, 30))):
            p = data / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b)
        self.doc = MapDoc(self.root)
        self.md = ModData(data)

    def tearDown(self):
        self.tmp.cleanup()


class Pictures(UiBase):
    def test_categories_find_mod_game_and_pack_pictures(self):
        cats = {c.key: c for c in uiassets.categories()}
        self.assertIn(("ui/units/england/#knights.tga", "pack"), uiassets.pictures(self.md, cats["cards"]))
        self.assertIn(("ui/ancillaries/lute.tga", "game"), uiassets.pictures(self.md, cats["ancillaries"]))
        sheets = dict(uiassets.pictures(self.md, cats["interface"]))
        self.assertEqual(sheets["ui/southern_european/interface/stratpage_01.tga"], "mod")

    def test_replace_fits_the_original_size(self):
        plan = uiassets.plan_replace(self.doc, "ui/units/england/#knights.tga", png(300, 100), mode="fit")
        c = plan.changes[0]
        self.assertEqual((c.rel, c.action), ("data/ui/units/england/#knights.tga", "create"))
        im = Image.open(io.BytesIO(c.data))
        self.assertEqual((im.format, im.size), ("TGA", (48, 64)))
        self.assertEqual(im.convert("RGBA").getpixel((0, 0))[3], 0)            # fitted: transparent edges
        self.assertEqual(im.convert("RGBA").getpixel((24, 32))[:3], (0, 0, 255))
        save.apply(plan)
        self.assertEqual(self.md.where("ui/units/england/#knights.tga"), "mod")
        back = uiassets.plan_revert(MapDoc(self.root), "ui/units/england/#knights.tga")
        self.assertEqual(back.changes[0].action, "delete")
        self.assertIn("game's own is used again", back.changes[0].why)
        with self.assertRaises(StudioError):
            uiassets.plan_revert(self.doc, "ui/ancillaries/lute.tga")       # the mod has none

    def test_copy_in_and_recolour(self):
        plan = uiassets.plan_copy_in(self.doc, ["ui/ancillaries/lute.tga"])
        self.assertEqual(plan.changes[0].data, (self.game / "data/ui/ancillaries/lute.tga").read_bytes())
        rec = uiassets.plan_recolour(self.doc, "ui/ancillaries/lute.tga", hue=120)
        px = Image.open(io.BytesIO(rec.changes[0].data)).convert("RGBA").getpixel((5, 5))
        self.assertTrue(px[1] > px[0] and px[1] > px[2], px)                 # red turned green
        with self.assertRaises(StudioError):
            uiassets.encode_like("ui/x.tga.dds", Image.new("RGBA", (2, 2)))


class Sprites(UiBase):
    def test_read_find_and_move(self):
        sd = sprites.SpriteDefs.read(self.md, "ui/strategy.sd.xml")
        self.assertEqual([s.name for s in sd.sprites()], ["END_TURN", "FACTION_LOGO_ENGLAND"])
        logo = sd.find("faction_logo_england")
        self.assertEqual((logo.x, logo.w, logo.page.file), (16, 32, "stratpage_01.tga"))
        self.assertEqual(sprites.page_path(self.md, "stratpage_01.tga", "southern_european"),
                         "ui/southern_european/interface/stratpage_01.tga")
        sd.set_rect("END_TURN", 0, 32, 16, 16)
        self.assertIn('<sprite name="END_TURN" x="0" y="32" w="16" h="16" alpha="1"/>', sd.text())
        self.assertIn('\r\n<sprite name="FACTION_LOGO_ENGLAND" x="16"', sd.text())         # untouched
        with self.assertRaises(StudioError):
            sd.set_rect("END_TURN", 60, 60, 16, 16)                          # off the page
        plan = sprites.plan_definitions(self.doc, sd)
        self.assertEqual(plan.changes[0].rel, "data/ui/strategy.sd.xml")

    def test_paint_a_sprite(self):
        sd = sprites.SpriteDefs.read(self.md, "ui/strategy.sd.xml")
        crop = sprites.crop(self.md, "ui/southern_european/interface/stratpage_01.tga", sd.find("END_TURN"))
        self.assertEqual(crop.size, (16, 16))
        plan = sprites.plan_sprite_picture(self.doc, sd, "FACTION_LOGO_ENGLAND", "southern_european",
                                           image_bytes=png(10, 10))
        self.assertEqual(len(plan.changes), 1)
        page = Image.open(io.BytesIO(plan.changes[0].data)).convert("RGBA")
        self.assertEqual(page.getpixel((30, 15))[:3], (0, 0, 255))           # inside the sprite
        self.assertEqual(page.getpixel((5, 40))[:3], (10, 10, 10))           # outside: as it was
        both = sprites.plan_sprite_picture(self.doc, sd, "END_TURN", "southern_european", all_cultures=True,
                                           brightness=2.0)
        self.assertEqual(len(both.changes), 2)                               # every culture's page
        pages = {c.rel: Image.open(io.BytesIO(c.data)).convert("RGBA") for c in both.changes}
        self.assertEqual(pages["data/ui/northern_european/interface/stratpage_01.tga"].getpixel((2, 2))[:3],
                         (180, 180, 180))
        self.assertEqual(pages["data/ui/southern_european/interface/stratpage_01.tga"].getpixel((2, 2))[:3],
                         (20, 20, 20))


class Factions(UiBase):
    def test_colours_and_logos(self):
        fl = factionlook.FactionLooks(self.doc)
        look = fl.look("england")
        self.assertEqual(look.culture, "northern_european")
        fl.set_colour("england", "primary", (10, 20, 30))
        fl.set("england", "logo_index", "FACTION_LOGO_ENGLAND")
        self.assertEqual(fl.look("england").primary, (10, 20, 30))
        self.assertEqual(factionlook.logo_sprites(self.md, fl.look("england"))[0][2], "FACTION_LOGO_ENGLAND")
        with self.assertRaises(StudioError):
            fl.set_colour("england", "secondary", (300, 0, 0))
        plan = fl.plan()
        self.assertEqual([c.rel for c in plan.changes], ["data/descr_sm_factions.txt"])
        save.apply(plan)
        self.assertIn("red 10, green 20, blue 30", (self.root / "data/descr_sm_factions.txt").read_text("latin-1"))


class Text(UiBase):
    def test_files_and_edits(self):
        files = dict(uitext.text_files(self.md))
        self.assertEqual(files["export_units.txt"], "mod")
        self.assertEqual(files["menu_english.txt"], "pack")
        tf = uitext.TextFile(self.doc, "menu_english.txt")              # only compiled, in the packs
        self.assertEqual(tf.get("END_TURN"), "End Turn")
        self.assertFalse(tf.unsaved())
        tf.set("END_TURN", "End the Turn")
        tf.set("NEW_KEY", "Hello")
        self.assertEqual([k for k, _ in tf.entries("turn")], ["END_TURN"])
        plan = tf.plan()
        self.assertEqual(plan.changes[0].action, "create")
        save.apply(plan)
        again = uitext.TextFile(MapDoc(self.root), "menu_english.txt")
        self.assertEqual(again.get("END_TURN"), "End the Turn")
        self.assertEqual(again.get("NEW_KEY"), "Hello")
        again.delete("NEW_KEY")
        self.assertIsNone(again.get("NEW_KEY"))


class Screen(UiBase):
    def test_switch_elements_off(self):
        els = uiscreen.campaign_elements()
        self.assertIn("finances_button", els)
        self.assertNotIn("null", els)
        p = uiscreen.script_path(self.doc)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"script\r\n\r\nmonitor_event FactionTurnStart\r\nend_monitor\r\n\r\nwait_monitors\r\nend_script\r\n")
        save.apply(uiscreen.plan_switch_off(self.doc, ["finances_button", "mission_button"]))
        self.assertEqual(uiscreen.switched_off(self.doc), ["finances_button", "mission_button"])
        self.assertTrue(p.read_bytes().startswith(b"script\r\n; >>> M2EX Studio"))
        save.apply(uiscreen.plan_switch_off(self.doc, ["radar"]))
        self.assertEqual(uiscreen.switched_off(self.doc), ["radar"])
        save.apply(uiscreen.plan_switch_off(self.doc, []))
        self.assertEqual(p.read_bytes(), b"script\r\n\r\nmonitor_event FactionTurnStart\r\nend_monitor\r\n\r\n"
                                         b"wait_monitors\r\nend_script\r\n")
        with self.assertRaises(StudioError):
            uiscreen.plan_switch_off(self.doc, ["no_such_button"])

    def test_interface_style(self):
        (self.game / "data/descr_toggles_ex.txt").write_bytes(
            b"section UI\r\n{\r\n  enabled true\r\n  default classic\r\n\r\n  option classic\r\n  {\r\n  }\r\n"
            b"  option hd\r\n  {\r\n  }\r\n}\r\n")
        md = ModData(self.root / "data")
        self.assertEqual(uiscreen.interface_style(md), ("classic", True, "game", False))
        plan = uiscreen.plan_interface_style(self.doc, "hd", False)
        self.assertEqual(plan.changes[0].action, "create")
        self.assertIn(b"  default hd\r\n", plan.changes[0].data)
        self.assertIn(b"  enabled false\r\n", plan.changes[0].data)
        self.assertIn(b"  option hd\r\n", plan.changes[0].data)


HUD_SD = """<sprite_definitions version="7">
  <page file="stratpage_01.tga" w="1024" h="512">
    <sprite name="STRAT_HUD_LEFT" x="0" y="0" w="281" h="181" alpha="1"/>
    <sprite name="STRAT_HUD_MIDDLE" x="281" y="0" w="462" h="142" alpha="1"/>
    <sprite name="STRAT_HUD_RIGHT" x="743" y="0" w="281" h="181" alpha="1"/>
    <sprite name="END_TURN_BUTTON_IMAGE" x="0" y="200" w="31" h="34" alpha="1"/>
    <sprite name="FACTION_LOGO_ENGLAND" x="40" y="200" w="34" h="38" alpha="1"/>
  </page>
</sprite_definitions>
"""


class Hud(UiBase):
    def setUp(self):
        super().setUp()
        (self.root / "data/ui/strategy.sd.xml").write_bytes(HUD_SD.encode())
        (self.root / "data/ui/southern_european/interface/stratpage_01.tga").write_bytes(
            tga(1024, 512, (120, 100, 60, 255)))
        self.md = ModData(self.root / "data")

    def test_layout(self):
        from twex.studio.edit import hudlayout
        ps = {p.name: p for p in hudlayout.pieces(self.md, "FACTION_LOGO_ENGLAND")}
        self.assertEqual(ps["left panel"].box, (0, 587, 281, 181))
        self.assertEqual(ps["middle panel"].box, (281, 626, 462, 142))         # stands on the bottom
        self.assertEqual(ps["right panel"].box, (743, 587, 281, 181))
        self.assertEqual(ps["end turn"].box, (960, 588, 62, 68))               # the engine's place and size
        self.assertEqual(ps["faction"].sprite, "FACTION_LOGO_ENGLAND")
        self.assertIn("BUILD_BUTTON_IMAGE (ui/strategy.sd.xml)", hudlayout.missing(self.md))
        self.assertEqual(hudlayout.piece_at(list(ps.values()), 990, 620).name, "end turn")
        # a taller left panel moves the whole HUD up
        sd = sprites.SpriteDefs.read(self.md, "ui/strategy.sd.xml")
        sd.set_rect("STRAT_HUD_LEFT", 0, 0, 300, 221)
        save.apply(sprites.plan_definitions(self.doc, sd))
        ps = {p.name: p for p in hudlayout.pieces(ModData(self.root / "data"))}
        self.assertEqual(ps["left panel"].box, (0, 547, 300, 221))
        self.assertEqual(ps["middle panel"].box[:2], (300, 626))
        self.assertEqual(ps["end turn"].box, (960, 548, 62, 68))
        self.assertEqual(ps["radar (the campaign's small map)"].box, (0, 597, 250, 125))
        im, _ = hudlayout.compose(ModData(self.root / "data"), "southern_european", screen=(1920, 1080))
        self.assertEqual(im.size, (1920, 1080))
        im, _ = hudlayout.compose(ModData(self.root / "data"), "southern_european")
        self.assertEqual(im.getpixel((10, 700))[:3], (120, 100, 60))           # the left panel drawn


class Window(UiBase):
    def test_interface_window(self):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication, QWidget
        app = QApplication.instance() or QApplication([])
        from twex.studio.ui.uitools import InterfaceDialog

        class FakeWindow(QWidget):
            plans = []

            def review_plan(self, plan, notes, warnings, title, on_done=None, **_kw):
                self.plans.append(plan)
                save.apply(plan)
                if on_done:
                    on_done(None)

        host = FakeWindow()
        p = uiscreen.script_path(self.doc)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"script\r\nend_script\r\n")
        dlg = InterfaceDialog(host, self.doc)
        # pictures: the pack's card is listed and shown
        dlg.p_cat.setCurrentIndex(0)
        dlg.p_find.setText("knights")
        dlg.p_list.setCurrentRow(0)
        self.assertIn("48 x 64", dlg.p_info.toPlainText())
        # sprites: pick one, it's outlined on its page
        dlg.select_sprite("ui/strategy.sd.xml", "END_TURN")
        self.assertIsNotNone(dlg.s_page.pixmap())
        self.assertEqual([sb.value() for sb in dlg.s_rect], [0, 0, 16, 16])
        dlg.s_rect[1].setValue(16)
        dlg.apply_rect()
        self.assertIn(b'name="END_TURN" x="0" y="16"', (self.root / "data/ui/strategy.sd.xml").read_bytes())
        # factions
        dlg.f_list.setCurrentRow(dlg.fl.factions().index("england"))
        dlg.f_fields["logo_index"].setText("FACTION_LOGO_ENGLAND")
        dlg._set_field("logo_index")
        self.assertTrue(dlg.fl.unsaved())
        dlg.review(dlg.fl.plan(), "Faction looks", then=dlg.fl.saved)
        self.assertIn(b"FACTION_LOGO_ENGLAND", (self.root / "data/descr_sm_factions.txt").read_bytes())
        # text
        dlg.t_file.setCurrentIndex(dlg.t_file.findData("menu_english.txt"))
        dlg.t_find.setText("END_TURN")
        dlg.t_table.item(0, 1).setText("Finish")
        dlg._text_save()
        self.assertEqual(uitext.TextFile(MapDoc(self.root), "menu_english.txt").get("END_TURN"), "Finish")
        # on screen
        items = dlg.e_list.findItems("radar", Qt.MatchExactly)
        items[0].setCheckState(Qt.Checked)
        dlg._save_elements()
        self.assertEqual(uiscreen.switched_off(self.doc), ["radar"])
        dlg.close()
        app.processEvents()


if __name__ == "__main__":
    unittest.main()
