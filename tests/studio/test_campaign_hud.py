"""The campaign HUD preview: where the pieces go, mods with other panel sizes,
missing sprites and pages, and the tab."""
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from fixtures import add_mod_data, make_mod  # noqa: E402
from twit.formats import spritebin  # noqa: E402
from twit.studio.edit import campaign_hud as hud  # noqa: E402
from twit.studio.edit.mapdoc import MapDoc, StudioError  # noqa: E402
from twit.studio.game.moddata import ModData  # noqa: E402

RED, GREEN, BLUE = (200, 0, 0, 255), (0, 200, 0, 255), (0, 0, 200, 255)

# name -> (x, y, w, h), on a 1100 x 500 page
STRATEGY = {
    "STRAT_HUD_LEFT": (0, 0, 280, 180), "STRAT_HUD_RIGHT": (280, 0, 284, 180), "STRAT_HUD_MIDDLE": (564, 0, 460, 140),
    "HUD_TAB_LEFT": (0, 200, 110, 60), "HUD_TAB_MID": (110, 200, 115, 58), "HUD_TAB_RIGHT": (225, 200, 112, 58),
    "HUD_TAB_MID_SELECTED": (340, 200, 116, 58),
    "BUILD_BUTTON_IMAGE": (0, 300, 80, 82), "BUILD_BUTTON_IMAGE_DISABLED": (80, 300, 70, 70),
    "TRAIN_BUTTON_IMAGE": (150, 300, 80, 84), "TRAIN_BUTTON_IMAGE_DISABLED": (230, 300, 80, 84),
    "END_TURN_BUTTON_IMAGE": (310, 300, 60, 68), "MISSION_BUTTON": (370, 300, 64, 58),
    "FINANCE_BUTTON_IMAGE": (440, 300, 68, 68), "SEASON_ICON_SUMMER": (510, 300, 32, 32),
    "FACTION_LOGO_ENGLAND": (550, 300, 64, 72),
}
SHARED = {
    "CONTROL_DEC": (0, 0, 24, 32), "CONTROL_INC": (24, 0, 24, 32), "RADAR_PLUS_BUTTON_IMAGE": (48, 0, 38, 40),
    "RADAR_MINUS_BUTTON_IMAGE": (86, 0, 38, 40), "RADAR_MINUS_BUTTON_IMAGE_DISABLED": (124, 0, 38, 40),
}


def sheet(page, size, named, version=7):
    rows = "".join(f'    <sprite name="{n}" x="{x}" y="{y}" w="{w}" h="{h}" alpha="1"/>\n'
                   for n, (x, y, w, h) in named.items())
    return (f'<sprite_definitions version="{version}">\n  <page file="{page}" w="{size[0]}" h="{size[1]}">\n'
            f'{rows}  </page>\n</sprite_definitions>\n')


def tga(size, colour, spots=()):
    im = Image.new("RGBA", size, colour)
    for (x, y, w, h), c in spots:
        im.paste(c, (x, y, x + w, y + h))
    buf = io.BytesIO()
    im.save(buf, format="TGA")
    return buf.getvalue()


class HudBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = add_mod_data(make_mod(Path(self.tmp.name) / "game" / "mods" / "mod"))
        self.data = self.root / "data"
        self.write("ui/strategy.sd.xml", sheet("strat.tga", (1100, 500), STRATEGY))
        self.write("ui/shared.sd.xml", sheet("shared.tga", (200, 50), SHARED))
        self.write("ui/southern_european/interface/strat.tga",
                   tga((1100, 500), RED, [(STRATEGY["END_TURN_BUTTON_IMAGE"], GREEN)]))
        self.write("ui/southern_european/interface/shared.tga", tga((200, 50), BLUE))

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, content):
        p = self.data / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content.encode() if isinstance(content, str) else content)

    @property
    def md(self):
        return ModData(self.data)

    def arrange(self, screen=(1024, 768), **kw):
        kw.setdefault("symbol", "FACTION_LOGO_ENGLAND")
        return hud.arrange(hud.Sheets(self.md), screen, **kw)


class Layout(HudBase):
    def test_canvas(self):
        self.assertEqual(hud.canvas_for(hud.CLASSIC, (1920, 1080)), (1024, 768))
        self.assertEqual(hud.canvas_for(hud.RESCALED, (1920, 1080)), (1536, 864))
        self.assertEqual(hud.canvas_for(hud.RESCALED, (1000, 1000)), (1024, 1024))      # too narrow: grows taller
        for style, screen in ((hud.CLASSIC, (0, 768)), ("other", (1024, 768))):
            with self.assertRaises(StudioError):
                hud.canvas_for(style, screen)

    def test_places(self):
        lay = self.arrange()
        self.assertEqual((lay.missing, lay.notes), ([], []))
        self.assertEqual(lay.panel, (0, 588, 1024, 180))
        want = {"panel_left": (0, 588, 280, 180), "panel_middle": (280, 628, 460, 140),
                "panel_right": (740, 588, 284, 180), "minimap": (0, 638, 250, 125),
                "tab_units": (280, 588, 110, 60), "tab_buildings": (390, 588, 116, 58),
                "tab_agents": (505, 588, 115, 58), "tab_passengers": (620, 588, 112, 58),
                "end_turn": (960, 589, 60, 68), "symbol": (734, 589, 64, 72), "build": (773, 685, 80, 82),
                "previous": (794, 624, 24, 32), "next": (936, 624, 24, 32), "zoom_out": (55, 601, 38, 40)}
        self.assertEqual({k: tuple(lay.piece(k).box) for k in want}, want)
        self.assertEqual(lay.piece("tab_buildings").art.name, "HUD_TAB_MID_SELECTED")
        self.assertTrue(all(p.approximate == bool(p.text) for p in lay.pieces))

    def test_nothing_selected(self):
        lay = self.arrange(settlement=False)
        build = lay.piece("build")
        self.assertEqual((build.art.name, build.box[2:]), ("BUILD_BUTTON_IMAGE_DISABLED", (80, 82)))
        self.assertEqual(lay.piece("tab_buildings").art.name, "HUD_TAB_MID")
        self.assertIsNone(lay.piece("cards"))

    def test_rescaled_is_centred_and_scaled(self):
        lay = self.arrange((1920, 1080), style=hud.RESCALED)
        self.assertEqual(tuple(lay.panel), (256, 684, 1024, 180))
        self.assertEqual(lay.on_screen(lay.panel), (320, 855, 1600, 1080))
        self.assertEqual(lay.at(1530, 870).key, "end_turn")
        self.assertIsNone(lay.at(10, 1070))                         # beside the panel

    def test_other_panel_sizes(self):
        named = dict(STRATEGY, STRAT_HUD_LEFT=(0, 0, 200, 190), STRAT_HUD_MIDDLE=(564, 0, 400, 150))
        self.write("ui/strategy.sd.xml", sheet("strat.tga", (1100, 500), named))
        lay = self.arrange()
        self.assertEqual(tuple(lay.panel), (70, 578, 884, 190))
        self.assertEqual(tuple(lay.piece("panel_middle").box), (270, 618, 400, 150))
        self.assertEqual(lay.piece("tab_units").box.x, 270)         # tabs follow the left part
        self.assertEqual(lay.piece("end_turn").box[:2], (1030, 579))      # buttons keep their distance

    def test_settings_and_minimap_shape(self):
        self.write("descr_campaign_db.xml", '<root><!-- <enable_radar_zoom bool="true"/> -->'
                   '<enable_radar_zoom bool="false"/><hud_tab_text_vert_offset uint="25"/></root>')
        settings = hud.Settings.read(self.md)
        self.assertEqual(settings, hud.Settings(False, 25))
        lay = self.arrange(settings=settings, map_size=(100, 100))
        self.assertIsNone(lay.piece("zoom_in"))
        self.assertEqual(lay.piece("tab_units_text").box.y, 588 + 25)
        self.assertEqual(tuple(lay.piece("minimap_map").box), (62, 638, 125, 125))


class Sheets(HudBase):
    def test_missing_sprites(self):
        named = {k: v for k, v in STRATEGY.items() if k not in ("MISSION_BUTTON", "STRAT_HUD_MIDDLE")}
        self.write("ui/strategy.sd.xml", sheet("strat.tga", (1100, 500), named))
        lay = self.arrange()
        self.assertEqual([m[1] for m in lay.missing], ["STRAT_HUD_MIDDLE", "MISSION_BUTTON"])
        self.assertIsNone(lay.piece("missions"))
        self.assertEqual(lay.piece("panel_right").box.x, 740)       # the gap is what's left of 1024
        self.assertTrue(lay.piece("end_turn").approximate)

    def test_unusable_sheets(self):
        (self.data / "ui/shared.sd.xml").unlink()
        self.write("ui/strategy.sd.xml", sheet("strat.tga", (1100, 500), STRATEGY, version=5))
        s = hud.Sheets(self.md)
        self.assertEqual(len(s.problems), 2)
        self.assertIn("version 5", s.problems[0])
        self.assertIn("no ui/shared.sd.xml", s.problems[1])
        self.write("ui/strategy.sd.xml", '<sprites version="7">\n<page file="a.tga">\n<sprite name="A" x="?"/>')
        self.assertIn("can't be read", hud.Sheets(self.md).problems[0])

    def test_binary_sheet_wins_unless_switched(self):
        self.write("ui/strategy.sd", b"x")
        broken = hud.Sheets(self.md)                    # a broken .sd is reported, and the .xml used
        self.assertIn("strategy.sd can't be read", broken.problems[0])
        self.assertIsNotNone(broken.find(hud.STRATEGY, "STRAT_HUD_LEFT"))
        only = spritebin.Sheet("sd", 6, [spritebin.Page("old.tga", 256, 256)],
                               [spritebin.Sprite("STRAT_HUD_LEFT", 0, 10, 20, 100, 70)], "STRATEGY_SPRITES")
        self.write("ui/strategy.sd", spritebin.build(only))
        sheets = hud.Sheets(self.md)
        self.assertEqual(sheets.problems, [])
        self.assertEqual([(a.name, a.page) for a in sheets.all(hud.STRATEGY)], [("STRAT_HUD_LEFT", "old.tga")])
        self.write("descr_caps_ex.txt", "sprite_format xml\n")
        self.assertEqual(hud.Sheets(self.md).problems, [])

    def test_larger_art_and_own_pictures(self):
        text = sheet("strat.tga", (1100, 500), STRATEGY)
        text = text.replace('name="MISSION_BUTTON"', 'name="MISSION_BUTTON" tw="128" th="116"')
        text = "\n".join(ln for ln in text.split("\n") if "END_TURN" not in ln)
        text = text.replace("</sprite_definitions>",
                            '<sprite name="END_TURN_BUTTON_IMAGE" file="turn.tga" w="60" h="68"/>\n'
                            '</sprite_definitions>')
        self.write("ui/strategy.sd.xml", text)
        self.write("ui/turn.tga", tga((120, 136), GREEN))
        lay = self.arrange()
        mission, turn = lay.piece("missions"), lay.piece("end_turn")
        self.assertEqual((mission.box[2:], mission.art.cut), ((64, 58), (370, 300, 128, 116)))
        self.assertEqual((turn.box[2:], hud.Pages(self.md, "").cut(turn.art).size), ((60, 68), (120, 136)))

    def test_symbols(self):
        found = hud.symbols(self.md, hud.Sheets(self.md))
        self.assertTrue(found)
        sm = self.data / "descr_sm_factions.txt"
        sm.write_bytes(b"faction\tengland\r\nculture\tnorthern_european\r\nlogo_index\tFACTION_LOGO_ENGLAND\r\n"
                       b"faction\tfrance\r\nculture\tsouthern_european\r\nlogo_index\t11\r\n")
        found = hud.symbols(self.md, hud.Sheets(self.md))
        self.assertEqual(found, [hud.Symbol("england", "FACTION_LOGO_ENGLAND", "northern_european"),
                                 hud.Symbol("france", "END_TURN_BUTTON_IMAGE", "southern_european")])
        sm.unlink()
        self.assertEqual(hud.symbols(self.md, hud.Sheets(self.md)), [hud.Symbol("england", "FACTION_LOGO_ENGLAND")])


class Drawing(HudBase):
    def test_picture(self):
        lay = self.arrange((2048, 1536))
        im, problems = hud.compose(lay, hud.Pages(self.md, "southern_european"), texts=False)
        self.assertEqual((im.size, problems), ((2048, 1536), []))
        self.assertEqual(im.getpixel((2 * 990, 2 * 620)), GREEN)     # end turn
        self.assertEqual(im.getpixel((2 * 700, 2 * 660)), RED)       # the panel
        self.assertEqual(im.getpixel((2 * 70, 2 * 620)), BLUE)       # a zoom button, from the other sheet

    def test_culture_without_pages_uses_the_first(self):
        self.write("descr_cultures.txt", "culture\tsouthern_european\r\nculture\tgreek\r\n")
        self.assertEqual(hud.Pages(self.md, "greek").path("strat.tga"), "ui/southern_european/interface/strat.tga")
        self.write("ui/greek/interface/strat.tga", tga((1100, 500), BLUE))
        self.assertEqual(hud.Pages(self.md, "greek").path("strat.tga"), "ui/greek/interface/strat.tga")

    def test_bad_pages_are_reported(self):
        (self.data / "ui/southern_european/interface/shared.tga").unlink()
        self.write("ui/southern_european/interface/strat.tga", b"not a picture")
        _im, problems = hud.compose(self.arrange(), hud.Pages(self.md, "southern_european"))
        self.assertEqual(len(problems), 2)
        self.assertIn("can't be read as a picture", problems[0])
        self.assertIn("shared.tga isn't in the mod", problems[1])
        self.write("ui/southern_european/interface/strat.tga", tga((600, 500), RED))
        _im, problems = hud.compose(self.arrange(), hud.Pages(self.md, "southern_european"))
        self.assertTrue(any("STRAT_HUD_MIDDLE" in p and "outside its page" in p for p in problems))

    def test_panel_taller_than_the_screen(self):
        self.write("ui/strategy.sd.xml", sheet("strat.tga", (1100, 500),
                                               dict(STRATEGY, STRAT_HUD_LEFT=(0, 0, 280, 900))).replace(
                       'w="280" h="900"', 'w="280" h="900" th="180"'))
        im, problems = hud.compose(self.arrange(), hud.Pages(self.md, "southern_european"))
        self.assertEqual((im.size, problems), ((1024, 768), []))


class Tab(HudBase):
    def setUp(self):
        super().setUp()
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication, QWidget
        self.app = QApplication.instance() or QApplication([])
        from twit.studio.ui.campaign_hud_tab import CampaignHudTab
        from twit.studio.ui.uitools import InterfaceDialog
        self.host = QWidget()
        self.dlg = InterfaceDialog(self.host, MapDoc(self.root))
        self.tab = self.dlg.findChild(CampaignHudTab)

    def tearDown(self):
        self.dlg.close()
        self.app.processEvents()
        super().tearDown()

    def click(self, key):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        self.app.processEvents()                                    # settle the size first
        view = self.tab.view
        x0, y0, x1, y1 = self.tab.hud.on_screen(self.tab.hud.piece(key).box)
        src, dst = view.source(), view.target()
        k = dst.width() / src.width()
        at = QPoint(round(dst.x() + ((x0 + x1) / 2 - src.x()) * k), round(dst.y() + ((y0 + y1) / 2 - src.y()) * k))
        QTest.mouseMove(view, at)
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, at)

    def test_view_click_jump_and_save(self):
        i = self.dlg.tabs.indexOf(self.tab)
        self.assertEqual((i, self.dlg.tabs.tabText(i)), (2, "Campaign HUD"))
        self.assertIsNone(self.tab.sheets)                          # nothing read until it's shown
        self.dlg.show()
        self.dlg.tabs.setCurrentIndex(i)
        self.app.processEvents()
        self.assertEqual(self.tab.image.size, (1920, 1080))
        self.tab.screen_size.setCurrentIndex(self.tab.screen_size.findText("1280 x 720"))
        self.assertEqual(self.tab.image.size, (1280, 720))
        for near in (False, True):
            self.tab.near.setChecked(near)
            self.click("end_turn")
            self.assertEqual(self.tab.view.chosen.key, "end_turn")
        text = self.tab.details.toPlainText()
        for part in ("END_TURN_BUTTON_IMAGE", "ui/strategy.sd.xml", "60 x 68 at 310, 300"):
            self.assertIn(part, text)
        self.tab.view.grab()                                        # paints without an error
        out = Path(self.tmp.name) / "hud.png"
        self.tab.save_png(out)
        with Image.open(out) as saved:
            self.assertEqual(saved.size, (1280, 720))
        self.tab.jump.click()
        self.assertEqual(self.dlg.tabs.currentIndex(), 1)
        self.assertEqual(self.dlg._sprite().name, "END_TURN_BUTTON_IMAGE")
        self.click("minimap")
        self.assertFalse(self.tab.jump.isEnabled())                 # no sprite to jump to

    def test_broken_sheets_give_a_message(self):
        self.write("ui/strategy.sd.xml", "<<<not a sheet")
        self.tab.reload()
        self.assertIn("ui/strategy.sd.xml", self.tab.message.text())
        (self.data / "ui/strategy.sd.xml").unlink()
        (self.data / "ui/shared.sd.xml").unlink()
        self.tab.reload()
        self.assertIn("nothing to draw", self.tab.message.text())
        self.assertFalse(self.tab.save.isEnabled())
        self.tab.view.grab()


if __name__ == "__main__":
    unittest.main()
