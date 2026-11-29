"""The campaign map's bottom panel (the HUD) as Medieval II draws it.

Where each piece goes is the engine's, not the mod's: the numbers here are
the ones the RTW-M2TW Campaign Editor (RMCE, tools/LegacyCampaignEditor)
uses in its own HUD view, which its author took from the M2EX engine
source. They are facts about the game, written here in the Studio's own
code. The rules:

- everything is laid out on a fixed 1024 x 768 canvas, and the whole canvas
  is stretched to the screen (across and down separately, no anchoring);
- the three panels STRAT_HUD_LEFT, _MIDDLE and _RIGHT are laid side by side
  from the left edge, each as wide as its sprite; the left and right ones
  hang from the HUD's top, the middle one stands on the bottom;
- the HUD's top is 768 minus the LEFT panel's height (587 with the game's
  own, 181 high); everything else - the radar, the unit cards, the buttons
  - moves up or down with it;
- each button is drawn at a fixed place and size, its sprite stretched to
  that size.

So a mod moves the HUD by making the left panel taller or shorter, widens
or narrows the panels by their sprites' widths, and changes every piece's
look; the places of the buttons themselves are fixed.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from ..game.moddata import ModData
from . import sprites, uiassets

CANVAS = (1024, 768)
HUD_TOP = 587                                  # with the game's own 181-high left panel
SHEETS = {"strategy": "ui/strategy.sd.xml", "shared": "ui/shared.sd.xml"}
PANELS = ("strategy", "STRAT_HUD_LEFT", "STRAT_HUD_MIDDLE", "STRAT_HUD_RIGHT")
DEFAULT_LEFT = (281, 181)
RADAR = (0, 637, 250, 125)
CARDS = (270, 641, 478, 128)
TEXTS = (("name", 821, 623, "Edward"), ("money", 955, 747, "10000"), ("date", 136, 609, "1080"))
TEXT_COLOUR = (255, 245, 139)

# piece, sheet, sprite (a trailing * takes the first sprite starting so), x, y, w, h on 1024 x 768
PIECES: Tuple[Tuple[str, str, str, int, int, int, int], ...] = (
    ("tab: units", "strategy", "HUD_TAB_LEFT_SELECTED", 281, 587, 115, 62),
    ("tab: buildings", "strategy", "HUD_TAB_MID", 396, 587, 116, 58),
    ("tab: agents", "strategy", "HUD_TAB_MID", 512, 587, 116, 58),
    ("tab: passengers", "strategy", "HUD_TAB_RIGHT", 628, 587, 115, 58),
    ("radar zoom in", "shared", "RADAR_PLUS_BUTTON_IMAGE", 20, 600, 39, 40),
    ("radar zoom out", "shared", "RADAR_MINUS_BUTTON_IMAGE", 55, 600, 39, 40),
    ("build button", "strategy", "BUILD_BUTTON_IMAGE", 773, 684, 81, 82),
    ("build ring", "strategy", "BUTTON_OUTER_RING_LRG", 773, 684, 81, 85),
    ("recruit button", "strategy", "TRAIN_BUTTON_IMAGE", 865, 684, 81, 85),
    ("recruit ring", "strategy", "BUTTON_OUTER_RING_LRG", 865, 684, 81, 85),
    ("faction", "strategy", "FACTION_LOGO_*", 734, 588, 68, 76),
    ("end turn", "strategy", "END_TURN_BUTTON_IMAGE", 960, 588, 62, 68),
    ("missions", "strategy", "MISSION_BUTTON", 234, 588, 65, 58),
    ("finance", "strategy", "FINANCE_BUTTON_IMAGE", 948, 669, 68, 68),
    ("previous", "shared", "CONTROL_DEC", 794, 623, 25, 32),
    ("next", "shared", "CONTROL_INC", 936, 623, 25, 32),
    ("season", "strategy", "SEASON_ICON_SUMMER", 100, 600, 32, 32),
)


@dataclass
class Piece:
    name: str
    sheet: str                       # "strategy" / "shared", or "" for what the game draws itself
    sprite: str
    box: Tuple[int, int, int, int]   # on 1024 x 768
    kind: str = "sprite"             # sprite / panel / radar / cards / text
    text: str = ""


def _defs(md: ModData) -> Dict[str, Optional[sprites.SpriteDefs]]:
    out = {}
    for k, rel in SHEETS.items():
        try:
            out[k] = sprites.SpriteDefs.read(md, rel)
        except Exception:
            out[k] = None
    return out


def _find(defs, sheet: str, name: str, faction_logo: Optional[str] = None):
    sd = defs.get(sheet)
    if sd is None:
        return None
    if name.endswith("*"):
        if faction_logo:
            sp = sd.find(faction_logo)
            if sp is not None:
                return sp
        pre = name[:-1].lower()
        return next((s for s in sd.sprites() if s.name.lower().startswith(pre)
                     and not s.name.lower().endswith("_shadow")), None)
    return sd.find(name)


def pieces(md: ModData, faction_logo: Optional[str] = None, defs=None) -> List[Piece]:
    """The HUD's pieces in the order the game draws them."""
    defs = defs if defs is not None else _defs(md)
    panels = [_find(defs, PANELS[0], n) for n in PANELS[1:]]
    left = (panels[0].w, panels[0].h) if panels[0] is not None else DEFAULT_LEFT
    top = CANVAS[1] - left[1]
    dy = top - HUD_TOP
    out: List[Piece] = []
    x = 0
    for label, sp in zip(("left panel", "middle panel", "right panel"), panels):
        if sp is None:
            continue
        y = top if label != "middle panel" else top + left[1] - sp.h
        out.append(Piece(label, PANELS[0], sp.name, (x, y, sp.w, sp.h), "panel"))
        x += sp.w
    rx, ry, rw, rh = RADAR
    out.append(Piece("radar (the campaign's small map)", "", "", (rx, ry + dy, rw, rh), "radar"))
    cx, cy, cw, ch = CARDS
    out.append(Piece("unit cards", "", "", (cx, cy + dy, cw, ch), "cards"))
    for label, sheet, name, px, py, w, h in PIECES:
        sp = _find(defs, sheet, name, faction_logo)
        if sp is None:
            continue
        out.append(Piece(label, sheet, sp.name, (px, py + dy, w, h)))
    for label, tx, ty, sample in TEXTS:
        out.append(Piece(f"{label} (text)", "", "", (tx, ty + dy, 8 * len(sample), 14), "text", sample))
    return out


def missing(md: ModData, defs=None) -> List[str]:
    defs = defs if defs is not None else _defs(md)
    names = [(PANELS[0], n) for n in PANELS[1:]] + [(s, n) for _l, s, n, *_r in PIECES]
    return [f"{n} ({SHEETS[s]})" for s, n in names if _find(defs, s, n) is None]


def piece_at(ps: List[Piece], x: float, y: float) -> Optional[Piece]:
    """The topmost piece under a point on 1024 x 768."""
    for p in reversed(ps):
        bx, by, bw, bh = p.box
        if bx <= x < bx + bw and by <= y < by + bh:
            return p
    return None


def radar_picture(md: ModData, campaign_dir) -> Optional[bytes]:
    for name in ("radar_map2.tga", "radar_map1.tga"):
        if campaign_dir is not None and (campaign_dir / name).is_file():
            return (campaign_dir / name).read_bytes()
    return None


def compose(md: ModData, culture: str, faction_logo: Optional[str] = None, screen: Tuple[int, int] = CANVAS,
            campaign_dir=None, highlight: Optional[str] = None):
    """The HUD as the game draws it, on a dark campaign map, stretched to
    ``screen``. Returns (picture, pieces)."""
    from PIL import Image, ImageDraw
    defs = _defs(md)
    ps = pieces(md, faction_logo, defs)
    canvas = Image.new("RGBA", CANVAS, (38, 52, 40, 255))
    pages: Dict[str, object] = {}

    def page(file):
        if file not in pages:
            rel = sprites.page_path(md, file, culture)
            try:
                pages[file] = uiassets.load_image(md.read_any(rel)).convert("RGBA") if rel else None
            except Exception:
                pages[file] = None
        return pages[file]

    draw = ImageDraw.Draw(canvas)
    radar = radar_picture(md, campaign_dir)
    for p in ps:
        x, y, w, h = p.box
        if p.kind in ("panel", "sprite"):
            sp = _find(defs, p.sheet, p.sprite)
            pg = page(sp.page.file) if sp is not None else None
            if pg is None:
                continue
            piece = pg.crop((sp.x, sp.y, sp.x + sp.w, sp.y + sp.h))
            if piece.size != (w, h):
                piece = piece.resize((w, h), Image.LANCZOS)
            canvas.alpha_composite(piece, (x, y))
        elif p.kind == "radar":
            if radar is not None:
                try:
                    r = uiassets.load_image(radar).convert("RGBA").resize((w, h))
                    canvas.alpha_composite(r, (x, y))
                except Exception:
                    pass
        elif p.kind == "cards":
            for i in range(6):
                draw.rectangle((x + 4 + i * 50, y + 18, x + 4 + i * 50 + 46, y + 18 + 62), outline=(200, 200, 200, 160))
        elif p.kind == "text":
            draw.text((x, y), p.text, fill=TEXT_COLOUR + (255,))
    if highlight:
        for p in ps:
            if p.name == highlight:
                x, y, w, h = p.box
                draw.rectangle((x, y, x + w - 1, y + h - 1), outline=(255, 0, 255, 255), width=2)
    if screen != CANVAS:
        canvas = canvas.resize(screen, Image.LANCZOS)
    return canvas, ps
