"""A preview of Medieval II's campaign HUD, put together from a mod's own
sprite sheets.

Positions, sizes and scaling rules here were read as facts from the M2EX
engine source (which is private); no engine code or text is included. The
drawing code, names and labels are TWEX's own.

What the engine fixes, and this module reproduces:

- The bottom panel is three sprites side by side. Its height is the left
  one's; the left and right ones hang from its top edge and the middle one
  stands on its bottom edge. It is centred on the canvas and stands on the
  canvas's bottom edge.
- Buttons, minimap, cards and texts sit at fixed distances from the panel's
  top-left corner, whatever size the panel's sprites are. Only the four tabs
  follow the art: they start where the left sprite ends and stand edge to
  edge, each as wide as its unselected sprite.
- A button that is switched off is drawn at the size of its switched-on
  sprite.
- The classic interface is laid out on a 1024 x 768 canvas stretched over the
  screen, so it widens on wide screens. The rescaled interface uses a canvas
  864 units high with the screen's own shape, never narrower than 1024.
- A sprite's rectangle is in pixels of its page. ``w`` and ``h`` are its size
  on the canvas, and also on the page unless ``tw`` and ``th`` are given.
- The game reads the binary ``.sd`` sheet where there is one, and the
  ``.sd.xml`` when there isn't or descr_caps_ex.txt has ``sprite_format xml``.
- A page comes from the player's culture's interface folder, else the first
  culture's, else ``ui/``.

Approximate (marked on the piece): every text, since the game's font isn't
read - the words are samples; and all positions when a panel sprite is
missing, because the panel's size is then assumed.

Left out, because they depend on the campaign being played or on something
other than these two sheets: the HD interface (drawn by scripts), the wide
panel for 40-unit armies, the map mode bar (it has a sheet of its own), the
wooden pillar over a restricted minimap, highlights under the mouse, queue
progress on the build and train buttons, the card scroll bar, the cards'
pictures (their slots are outlined), and the faction shields shown at the top
during other factions' turns. The minimap shows the campaign's radar picture
without the faction colours the game lays over it.

For a sprite its sheet doesn't name, the game may draw the sheet's first
sprite. Here the piece is left out and listed as missing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

from ...formats import spritebin
from ..game.moddata import ModData
from . import sprites, uiassets
from .mapdoc import StudioError

STRATEGY = "ui/strategy.sd.xml"
SHARED = "ui/shared.sd.xml"

CLASSIC, RESCALED = "classic", "rescaled"
STYLES = (CLASSIC, RESCALED)
SCREENS = ((1024, 768), (1280, 720), (1366, 768), (1600, 900), (1920, 1080), (1920, 1200), (2560, 1440),
           (3440, 1440), (3840, 2160))

BASE_W, BASE_H = 1024, 768          # the classic canvas, and the least the rescaled one can be
RESCALED_H = 864
NOMINAL_PANEL_H = 182               # used only when the left panel sprite is missing
MAX_SIDE = 8192                     # a sprite or screen larger than this is a mistake in the file
TEXT_H = 13                         # assumed height of a line of the game's small font

PANEL_SPRITES = ("STRAT_HUD_LEFT", "STRAT_HUD_MIDDLE", "STRAT_HUD_RIGHT")

# Offsets from the panel's top-left corner, in canvas units.
RADAR = (0, 50, 250, 125)
RACK_AT, RACK_W, RACK_ROWS = (270, 54), 478, 2
BUILDING_SLOT = (60, 60, 8)         # width, height, slots in a row
ZOOM_IN_AT, ZOOM_OUT_AT = (20, 13), (55, 13)
SYMBOL_AT = (734, 1)
BUILD_AT, TRAIN_AT = (773, 97), (865, 97)
END_TURN_AT, MISSIONS_AT, FINANCE_AT = (960, 1), (234, 1), (948, 82)
SELECTION_AT = (804, 3)             # the selected item's box; its arrows are placed from here
PREVIOUS_DX, NEXT_DX, ARROWS_DY = -10, 132, 33
MONEY_AT = (955, 160)
SEASON_AT = (100, 13)
TURN_CENTRE = (981, 73)


class Box(NamedTuple):
    x: float
    y: float
    w: float
    h: float

    def holds(self, px: float, py: float) -> bool:
        return self.x <= px < self.x + self.w and self.y <= py < self.y + self.h

    def moved(self, dx: float, dy: float) -> "Box":
        return Box(self.x + dx, self.y + dy, self.w, self.h)


@dataclass(frozen=True)
class Art:
    """One sprite as a sheet describes it."""
    sheet: str
    name: str
    page: str
    cut: Tuple[int, int, int, int]      # x, y, w, h in the page's pixels; w = 0: the whole picture
    size: Tuple[int, int]               # on the canvas
    opaque: bool = False


@dataclass
class Piece:
    key: str
    label: str
    group: str
    box: Box                            # on the canvas
    art: Optional[Art] = None
    text: str = ""
    align: str = "left"
    colour: Tuple[int, int, int] = (226, 196, 120)
    approximate: bool = False
    note: str = ""


@dataclass
class HudLayout:
    style: str
    canvas: Tuple[int, int]
    screen: Tuple[int, int]
    panel: Box
    pieces: List[Piece] = field(default_factory=list)       # in drawing order
    missing: List[Tuple[str, str, str]] = field(default_factory=list)   # (sheet, sprite, what it is)
    notes: List[str] = field(default_factory=list)

    def piece(self, key: str) -> Optional[Piece]:
        return next((p for p in self.pieces if p.key == key), None)

    def on_screen(self, box: Box) -> Tuple[int, int, int, int]:
        """``box`` in screen pixels: left, top, right, bottom. Edges are
        rounded, not sizes, so pieces that meet on the canvas still meet."""
        kx, ky = self.screen[0] / self.canvas[0], self.screen[1] / self.canvas[1]
        return (round(box.x * kx), round(box.y * ky), round((box.x + box.w) * kx), round((box.y + box.h) * ky))

    def at(self, x: float, y: float) -> Optional[Piece]:
        """The topmost piece at a screen pixel."""
        cx, cy = x * self.canvas[0] / self.screen[0], y * self.canvas[1] / self.screen[1]
        return next((p for p in reversed(self.pieces) if p.box.holds(cx, cy)), None)


# -- the sheets --------------------------------------------------------------------
class Sheets:
    """The two sprite sheets the campaign HUD is drawn from. A sheet that can't
    be used is listed in ``problems`` and has no sprites."""

    def __init__(self, md: ModData):
        self.problems: List[str] = []
        self._art: Dict[str, List[Art]] = {}
        self._by_name: Dict[str, Dict[str, Art]] = {}
        caps = _text(md, "descr_caps_ex.txt")
        xml_first = bool(re.search(r"^\s*sprite_format\s+xml\b", caps, re.M | re.I))
        for rel in (STRATEGY, SHARED):
            old = rel[:-4]                                      # the binary sheet beside it
            art = self._read_old(md, old, rel) if not xml_first and md.where(old) else []
            if not art:
                art = self._read(md, rel)
                if not art and xml_first and md.where(old):
                    art = self._read_old(md, old, rel)
                    if art:
                        self.problems.append(f"This preview shows {old} instead. With 'sprite_format xml' in "
                                             f"descr_caps_ex.txt ({md.where('descr_caps_ex.txt')}), the game wants "
                                             f"a version 7 {rel}.")
            self._art[rel] = art
            names: Dict[str, Art] = {}
            for a in art:
                names.setdefault(a.name.lower(), a)
            self._by_name[rel] = names

    def _read_old(self, md: ModData, old: str, rel: str) -> List[Art]:
        """A binary .sd sheet, which the game reads unless descr_caps_ex.txt has ``sprite_format xml``."""
        try:
            data = md.read_any(old)
            text = spritebin.to_xml(spritebin.read(data, "sd"))
        except (ValueError, OSError) as exc:
            self.problems.append(f"{old} can't be read: {exc}.")
            return []
        return self._arts(sprites.SpriteDefs(rel, text), rel)

    def _read(self, md: ModData, rel: str) -> List[Art]:
        try:
            defs = sprites.SpriteDefs.read(md, rel)
        except StudioError as exc:
            self.problems.append(str(exc))
            return []
        except (ValueError, OSError) as exc:
            self.problems.append(f"{rel} can't be read: {exc}.")
            return []
        found = re.search(r'<\w+[^>]*\bversion\s*=\s*"(\d+)"', defs.text())
        version = int(found.group(1)) if found else 0
        if version < 7:
            self.problems.append(f"{rel} is in an older layout ({f'version {version}' if found else 'no version'}); "
                                 "M2EX reads version 7. TWEX can make one from the .sd file.")
            return []
        return self._arts(defs, rel)

    def _arts(self, defs, rel: str) -> List[Art]:
        out: List[Art] = []
        try:
            for sp in defs.sprites():
                tag = _tag(defs.lines[sp.line], sp.name)
                if "file" not in tag:
                    out.append(Art(rel, sp.name, sp.page.file,
                                   (sp.x, sp.y, int(tag.get("tw") or 0) or sp.w, int(tag.get("th") or 0) or sp.h),
                                   (sp.w, sp.h), sp.alpha.strip() == "0"))
            for line in defs.lines:
                for m in sprites._SPRITE.finditer(line):
                    tag = dict(sprites._ATTR.findall(m.group(1)))
                    if "file" in tag and "name" in tag:         # a sprite with a picture of its own
                        out.append(Art(rel, tag["name"], tag["file"], (0, 0, 0, 0),
                                       (int(tag.get("w") or 0), int(tag.get("h") or 0)),
                                       tag.get("alpha", "1").strip() == "0"))
        except ValueError as exc:
            self.problems.append(f"{rel} can't be read: {exc}.")
            return []
        if not out:
            self.problems.append(f"{rel} lists no sprites.")
        return out

    def find(self, sheet: str, name: str) -> Optional[Art]:
        """The sprite, if the sheet has it with a usable size."""
        a = self._by_name[sheet].get(name.lower())
        return a if a is not None and all(0 < n <= MAX_SIDE for n in a.size) else None

    def all(self, sheet: str) -> List[Art]:
        return list(self._art[sheet])


def _tag(line: str, name: str) -> Dict[str, str]:
    for m in sprites._SPRITE.finditer(line):
        a = dict(sprites._ATTR.findall(m.group(1)))
        if a.get("name") == name:
            return a
    return {}


def _text(md: ModData, rel: str) -> str:
    data = md.read_any(rel)
    return data.decode("latin-1") if data else ""


@dataclass(frozen=True)
class Symbol:
    label: str
    sprite: str
    culture: str = ""


def symbols(md: ModData, sheets: Sheets) -> List[Symbol]:
    """The symbols the HUD can show: each faction's ``logo_index`` (a sprite's
    name, or its number in the sheet), else every FACTION_LOGO_ sprite."""
    listed = sheets.all(STRATEGY)
    out = []
    factions = md.file("factions")
    for b in (factions.blocks if factions else []):
        logo = (b.value("logo_index") or "").split()
        if not logo:
            continue
        name = logo[0]
        if name.isdigit():
            if int(name) >= len(listed):
                continue
            name = listed[int(name)].name
        culture = (b.value("culture") or "").split()
        out.append(Symbol(b.name, name, culture[0] if culture else ""))
    if out:
        return out
    return [Symbol(a.name[len("FACTION_LOGO_"):].replace("_", " ").lower(), a.name) for a in listed
            if a.name.upper().startswith("FACTION_LOGO_")]


# -- where things go -----------------------------------------------------------------
def canvas_for(style: str, screen: Tuple[int, int]) -> Tuple[int, int]:
    """The canvas the interface is laid out on, for a screen size."""
    sw, sh = screen
    if not (0 < sw <= MAX_SIDE and 0 < sh <= MAX_SIDE):
        raise StudioError(f"A screen of {sw} x {sh} can't be previewed.")
    if style == CLASSIC:
        return BASE_W, BASE_H
    if style != RESCALED:
        raise StudioError(f"No interface style {style}: {' or '.join(STYLES)}.")
    w = round(RESCALED_H * sw / sh)
    if w >= BASE_W:
        return w, RESCALED_H
    return BASE_W, max(BASE_H, round(BASE_W * sh / sw))


def fitted(box: Box, across: int, up: int) -> Box:
    """The largest ``across`` : ``up`` rectangle in the middle of ``box``."""
    k = min(box.w / across, box.h / up)
    w, h = round(across * k), round(up * k)
    return Box(box.x + (box.w - w) // 2, box.y + (box.h - h) // 2, w, h)


@dataclass(frozen=True)
class Settings:
    """What the campaign database says about the HUD."""
    radar_zoom: bool = True
    tab_text_down: int = 18

    @classmethod
    def read(cls, md: ModData) -> "Settings":
        text = re.sub(r"<!--.*?-->", "", _text(md, "descr_campaign_db.xml"), flags=re.S)
        zoom = re.search(r'<enable_radar_zoom\s+bool\s*=\s*"(\w+)"', text)
        down = re.search(r'<hud_tab_text_vert_offset\s+uint\s*=\s*"(\d+)"', text)
        return cls(zoom is None or zoom.group(1).lower() in ("true", "1"),
                   min(100, int(down.group(1))) if down else 18)


class _Arranger:
    def __init__(self, sheets: Sheets, layout: HudLayout):
        self.sheets, self.out = sheets, layout
        self.sure = True

    def add(self, key: str, label: str, group: str, at: Tuple[float, float], size=None, **kw) -> Piece:
        """A piece ``at`` an offset from the panel's corner."""
        art = kw.get("art")
        box = Box(*at, *(size or art.size)).moved(self.out.panel.x, self.out.panel.y)
        piece = Piece(key, label, group, box, **kw)
        piece.approximate = piece.approximate or not self.sure
        self.out.pieces.append(piece)
        return piece

    def sprite(self, key: str, label: str, group: str, at, name: str, sheet: str = STRATEGY,
               off: str = "", note: str = "") -> Optional[Piece]:
        """A sprite piece. ``off`` is drawn in place of ``name``, at its size."""
        art = self.sheets.find(sheet, name)
        size = art.size if art else None
        if off:
            name, art = off, self.sheets.find(sheet, off)
            size = size or (art.size if art else None)
        if art is None:
            self.out.missing.append((sheet, name, label))
            return None
        return self.add(key, label, group, at, size, art=art, note=note)

    def words(self, key: str, label: str, box: Box, text: str, align: str = "left", colour=None) -> None:
        self.add(key, label, "Text", box[:2], box[2:], text=text, align=align, approximate=True,
                 colour=colour or Piece.colour, note="Sample text; the game's font isn't read.")


def arrange(sheets: Sheets, screen: Tuple[int, int] = (1920, 1080), style: str = CLASSIC, symbol: str = "",
            settlement: bool = True, settings: Settings = Settings(),
            map_size: Optional[Tuple[int, int]] = None) -> HudLayout:
    """Every piece of the HUD and where it goes. ``symbol`` is the faction's
    logo sprite; ``settlement``: one of the player's settlements is selected.
    ``map_size`` (tiles) is given when the minimap keeps the map's shape,
    which it does if the campaign has a radar_map_background.tga."""
    canvas = canvas_for(style, screen)
    panels = [sheets.find(STRATEGY, n) for n in PANEL_SPRITES]
    widths = [a.size[0] if a else 0 for a in panels]
    gaps = panels.count(None)
    if gaps:
        share = max(0, BASE_W - sum(widths)) // gaps
        widths = [w if a else share for w, a in zip(widths, panels)]
    height = panels[0].size[1] if panels[0] else NOMINAL_PANEL_H
    total = sum(widths)
    panel = Box(max(0, (canvas[0] - total) // 2), canvas[1] - height, total, height)
    layout = HudLayout(style, canvas, tuple(screen), panel)
    put = _Arranger(sheets, layout)
    if gaps:
        put.sure = False
        layout.notes.append("Part of the panel is missing, so its size is assumed and every position is approximate.")

    # the panel, then what stands on it
    left = 0
    for key, label, art, name, w in zip(("panel_left", "panel_middle", "panel_right"),
                                        ("Panel, left part", "Panel, middle part", "Panel, right part"),
                                        panels, PANEL_SPRITES, widths):
        if art is None:
            layout.missing.append((STRATEGY, name, label))
        else:
            put.add(key, label, "Panel", (left, height - art.size[1] if key == "panel_middle" else 0), art=art)
        left += w

    radar = put.add("minimap", "Minimap", "Minimap", RADAR[:2], RADAR[2:],
                    note="The campaign's radar picture; the game adds faction colours and the camera's outline.")
    if map_size and min(map_size) > 0:
        inner = fitted(radar.box, *map_size)
        put.add("minimap_map", "Minimap, the map itself", "Minimap",
                (inner.x - panel.x, inner.y - panel.y), inner[2:],
                note="Keeps the map's shape; radar_map_background.tga shows around it.")
    if settlement:
        w, h, across = BUILDING_SLOT
        put.add("cards", "Card area", "Cards", RACK_AT, (RACK_W, h * RACK_ROWS),
                note=f"Two rows of {across} building cards, {w} x {h}. Unit and agent cards are 48 x 64, ten in a row.")

    _tabs(put, sheets, widths[0], settlement, settings)

    off = "" if settlement else "_DISABLED"
    idle = "" if settlement else "Switched off: nothing is selected."
    for key, label, at, name in (("build", "Construction", BUILD_AT, "BUILD_BUTTON_IMAGE"),
                                 ("train", "Recruitment", TRAIN_AT, "TRAIN_BUTTON_IMAGE")):
        put.sprite(key, label, "Buttons", at, name, off=off and name + off, note=idle)
    arrows = ARROWS_DY + SELECTION_AT[1]
    back = put.sprite("previous", "Previous item", "Buttons", (SELECTION_AT[0] + PREVIOUS_DX, arrows),
                      "CONTROL_DEC", SHARED)
    on = put.sprite("next", "Next item", "Buttons", (SELECTION_AT[0] + NEXT_DX, arrows), "CONTROL_INC", SHARED)
    if settlement and back and on:
        x = SELECTION_AT[0] + PREVIOUS_DX + back.box.w + 2
        middle = SELECTION_AT[1] + (2 * ARROWS_DY + on.box.h) / 2
        put.words("selected_name", "Selected item's name",
                  Box(x, middle - TEXT_H, NEXT_DX - PREVIOUS_DX - back.box.w - 4, 2 * TEXT_H), "City\nSettlement",
                  "centre")
    if symbol:
        put.sprite("symbol", "Faction symbol", "Buttons", SYMBOL_AT, symbol)
    put.sprite("end_turn", "End turn", "Buttons", END_TURN_AT, "END_TURN_BUTTON_IMAGE")
    put.sprite("missions", "Missions", "Buttons", MISSIONS_AT, "MISSION_BUTTON")
    put.sprite("finance", "Finances", "Buttons", FINANCE_AT, "FINANCE_BUTTON_IMAGE")
    if settings.radar_zoom:
        put.sprite("zoom_in", "Minimap, zoom in", "Minimap", ZOOM_IN_AT, "RADAR_PLUS_BUTTON_IMAGE", SHARED)
        put.sprite("zoom_out", "Minimap, zoom out", "Minimap", ZOOM_OUT_AT, "RADAR_MINUS_BUTTON_IMAGE", SHARED,
                   off="RADAR_MINUS_BUTTON_IMAGE_DISABLED", note="Switched off: the minimap starts zoomed out.")
    season = put.sprite("season", "Season", "Date", SEASON_AT, "SEASON_ICON_SUMMER",
                        note="SEASON_ICON_WINTER in winter.")
    if season:
        put.words("date", "Year", Box(SEASON_AT[0] + season.box.w + 4,
                                      SEASON_AT[1] + (season.box.h - TEXT_H) / 2, 60, TEXT_H), "1080 AD")
    put.words("turn", "Turn or year", Box(TURN_CENTRE[0] - TEXT_H / 2, TURN_CENTRE[1] - TEXT_H / 2, 34, TEXT_H), "1")
    put.words("income", "Change next turn", Box(MONEY_AT[0] - 2, MONEY_AT[1] - TEXT_H, 66, TEXT_H), "(+1250)",
              colour=(60, 220, 110))
    put.words("money", "Treasury", Box(*MONEY_AT, 66, TEXT_H), "10000")
    return layout


def _tabs(put: _Arranger, sheets: Sheets, x: float, settlement: bool, settings: Settings) -> None:
    """The four tabs. A tab keeps its unselected width when it is selected.
    The unselected ones are drawn from right to left, then the selected one,
    then (here) the captions."""
    chosen, pictures, captions = None, [], []
    for key, label, name, caption in (("tab_units", "Tab: army or fleet", "HUD_TAB_LEFT", "Army"),
                                      ("tab_buildings", "Tab: settlement", "HUD_TAB_MID", "City"),
                                      ("tab_agents", "Tab: agents", "HUD_TAB_MID", "Agents"),
                                      ("tab_passengers", "Tab: passengers", "HUD_TAB_RIGHT", "Army")):
        selected = settlement and key == "tab_buildings"
        wanted = name + ("_SELECTED" if selected else "")
        plain, art = sheets.find(STRATEGY, name), sheets.find(STRATEGY, wanted)
        if art is None:
            put.out.missing.append((STRATEGY, wanted, label))
        elif selected:
            chosen = (key, label, x, art)
        else:
            pictures.insert(0, (key, label, x, art))
        width = (plain or art).size[0] if plain or art else 0
        if width:
            colour = (0, 0, 0) if selected else None if settlement else (150, 150, 150)
            captions.append((key + "_text", label + ", caption", Box(x, settings.tab_text_down, width, TEXT_H),
                             caption, "centre", colour))
        x += width
    for key, label, at, art in pictures + ([chosen] if chosen else []):
        put.add(key, label, "Tabs", (at, 0), art=art, note="Selected." if chosen and key == chosen[0] else "")
    for words in captions:
        put.words(*words)


# -- drawing ---------------------------------------------------------------------------
class Pages:
    """The sheets' pages as one culture sees them, each opened once."""

    def __init__(self, md: ModData, culture: str):
        self.md, self.culture = md, culture
        cultures = md.names_of("cultures")
        self._folders = [f"ui/{c.lower()}/interface/" for c in dict.fromkeys([culture] + cultures[:1]) if c]
        self._open: Dict[str, object] = {}

    def path(self, file: str) -> Optional[str]:
        return next((d + file for d in self._folders + ["ui/"] if self.md.where(d + file)), None)

    def _page(self, file: str):
        if file not in self._open:
            rel = self.path(file)
            if rel is None:
                self._open[file] = f"The page {file} isn't in the mod or the game for {self.culture or 'any culture'}."
            else:
                try:
                    data = self.md.read_any(rel) or self.md.read_any(rel + ".dds")
                    if data is None:
                        raise StudioError("no data")
                    self._open[file] = uiassets.load_image(data).convert("RGBA")
                except (StudioError, OSError, ValueError):
                    self._open[file] = f"The page {rel} can't be read as a picture."
        return self._open[file]

    def cut(self, art: Art):
        """The sprite's picture. StudioError says why there isn't one."""
        page = self._page(art.page)
        if isinstance(page, str):
            raise StudioError(page)
        x, y, w, h = art.cut
        if not w:
            im = page
        elif x < 0 or y < 0 or h <= 0 or x + w > page.width or y + h > page.height:
            raise StudioError(f"{art.name} ({w} x {h} at {x}, {y}) reaches outside its page {art.page} "
                              f"({page.width} x {page.height}).")
        else:
            im = page.crop((x, y, x + w, y + h))
        if art.opaque:
            im = im.copy()
            im.putalpha(255)
        return im


@dataclass
class Radar:
    """The campaign's minimap pictures (Pillow images), when it has them."""
    picture: object = None
    background: object = None

    @classmethod
    def read(cls, md: ModData, campaign: str) -> "Radar":
        def load(name):
            for rel in (f"world/maps/campaign/{campaign}/{name}", f"world/maps/campaign/{campaign}/{name}.dds"):
                data = md.read_any(rel)
                if data:
                    try:
                        return uiassets.load_image(data).convert("RGBA")
                    except StudioError:
                        return None
            return None
        return cls(load("radar_map2.tga"), load("radar_map_background.tga")) if campaign else cls()


def compose(layout: HudLayout, pages: Pages, radar: Optional[Radar] = None, texts: bool = True,
            behind: Tuple[int, int, int, int] = (74, 84, 70, 255)):
    """The HUD as a Pillow picture the size of the screen, and a list of what
    couldn't be drawn (those pieces are outlined in magenta)."""
    from PIL import Image, ImageDraw
    out = Image.new("RGBA", layout.screen, behind)
    draw = ImageDraw.Draw(out)
    problems: List[str] = []
    radar = radar or Radar()

    def paste(im, box: Box) -> None:
        x0, y0, x1, y1 = layout.on_screen(box)
        if x1 > max(x0, 0) and y1 > max(y0, 0):
            if im.size != (x1 - x0, y1 - y0):
                im = im.resize((x1 - x0, y1 - y0), Image.BILINEAR)
            if x0 < 0 or y0 < 0:                # a panel taller than the screen
                im = im.crop((max(0, -x0), max(0, -y0), im.width, im.height))
            out.alpha_composite(im, (max(0, x0), max(0, y0)))

    inner = layout.piece("minimap_map")
    for p in layout.pieces:
        if p.art:
            try:
                paste(pages.cut(p.art), p.box)
            except StudioError as exc:
                if str(exc) not in problems:
                    problems.append(str(exc))
                x0, y0, x1, y1 = layout.on_screen(p.box)
                draw.rectangle((x0, y0, max(x0, x1 - 1), max(y0, y1 - 1)), outline=(255, 0, 255, 255))
        elif p.key in ("minimap", "minimap_map"):
            im = radar.background if p.key == "minimap" and inner else radar.picture
            if im is not None:
                paste(im, p.box)
            else:
                x0, y0, x1, y1 = layout.on_screen(p.box)
                draw.rectangle((x0, y0, x1 - 1, y1 - 1), fill=(38, 52, 66, 255))
        elif p.key == "cards":
            _slots(draw, layout, p.box)
        elif p.text and texts:
            _write(draw, layout, p)
    return out, problems


def _slots(draw, layout: HudLayout, area: Box) -> None:
    w, h, across = BUILDING_SLOT
    for row in range(RACK_ROWS):
        for col in range(across):
            slot = Box(area.x + col * w, area.y + row * h, min(w, area.w - col * w), h)
            x0, y0, x1, y1 = layout.on_screen(slot)
            draw.rectangle((x0 + 1, y0 + 1, x1 - 2, y1 - 2), outline=(150, 130, 90, 255))


def _write(draw, layout: HudLayout, p: Piece) -> None:
    from PIL import ImageFont
    x0, y0, x1, y1 = layout.on_screen(p.box)
    lines: Sequence[str] = p.text.split("\n")
    step = (y1 - y0) / len(lines)
    try:
        font = ImageFont.load_default(max(8, round(step * 0.85)))
    except (TypeError, OSError, ImportError):   # an older Pillow has one size only
        font = ImageFont.load_default()
    for i, line in enumerate(lines):
        x = x0 if p.align == "left" else x0 + (x1 - x0 - draw.textlength(line, font=font)) / 2
        if sum(p.colour) > 200:                 # a shadow, so samples can be read on busy art
            draw.text((x + 1, y0 + i * step + 1), line, font=font, fill=(0, 0, 0, 255))
        draw.text((x, y0 + i * step), line, font=font, fill=p.colour + (255,))


def describe(piece: Piece, layout: HudLayout, pages: Pages) -> List[Tuple[str, str]]:
    """(what, value) lines about a piece, for a details panel."""
    x0, y0, x1, y1 = layout.on_screen(piece.box)
    b = piece.box
    out = [("Piece", piece.label), ("On screen", f"{x1 - x0} x {y1 - y0} at {x0}, {y0}"),
           ("On the canvas", f"{b.w:g} x {b.h:g} at {b.x:g}, {b.y:g} (canvas {layout.canvas[0]} x {layout.canvas[1]})")]
    if piece.art:
        a = piece.art
        x, y, w, h = a.cut
        out += [("Sprite", a.name), ("Sheet", a.sheet), ("Page", pages.path(a.page) or f"{a.page} (not found)"),
                ("Rectangle", f"{w} x {h} at {x}, {y}" if w else "the whole picture")]
    if piece.approximate:
        out.append(("Position", "approximate"))
    if piece.note:
        out.append(("Note", piece.note))
    return out
