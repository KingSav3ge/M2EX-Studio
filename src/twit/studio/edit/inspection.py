"""Read-only descriptions of a selected native map tile or campaign item.

Coordinates passed here are image tiles (north at row zero). Campaign entries
are converted from the game's south-origin coordinates before reading layers.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field, replace
from typing import List, Optional, Tuple

from ..game import vocab
from .. import __version__
from ..game.strat import Character, MapObject
from .mapdoc import MapDoc


@dataclass
class SelectionInfo:
    title: str
    rows: List[Tuple[str, str]] = field(default_factory=list)
    province: Optional[str] = None


def _name(doc: MapDoc, key: str) -> str:
    shown = doc.label(key)
    return f"{shown} ({key})" if shown != key else key


def region_at(doc: MapDoc, x: int, y: int):
    """Resolve settlement and port pixels with the game's ownership rules."""
    if not doc.on_map(x, y):
        return None
    key = int(doc.keys[y, x])
    if key in (vocab.SETTLEMENT_KEY, vocab.PORT_KEY):
        kind = "settlement" if key == vocab.SETTLEMENT_KEY else "port"
        return doc.region_named.get(doc.marker_owner(kind, x, y))
    return doc.region_at(x, y)


def _rgb(rgb) -> str:
    return "%d %d %d" % tuple(rgb)


def _layer_value(doc: MapDoc, code: str, x: int, y: int) -> str:
    if not doc.usable(code):
        layer = doc.layers.get(code)
        return (layer.problem if layer else "") or "Layer unavailable"
    rgb = doc.colour_at(code, x, y)
    table = {"ground_types": vocab.GROUND_TYPES, "features": vocab.FEATURES,
             "climates": doc.climates}.get(code, ())
    match = next((s for s in table if s.rgb == rgb), None)
    if match:
        return f"{match.label} ({_rgb(rgb)})"
    return ("Unlabelled colour " if code in ("ground_types", "features", "climates")
            else "") + _rgb(rgb)


def _height(doc: MapDoc, x: int, y: int) -> str:
    if doc.signed_mode:
        if not doc.signed_usable():
            return "Unreadable signed heights: " + doc.signed.problem
        return f"{doc.signed_at(x, y):.3f} game units (map_heights.hgt)"
    if not doc.usable("heights"):
        return "Height layer unavailable"
    rgb = doc.colour_at("heights", x, y)
    if doc.water[y, x]:
        return f"Sea; colour {_rgb(rgb)} (map_heights.tga)"
    return f"{rgb[0]} / 255 (map_heights.tga)"


def province(doc: MapDoc, name: Optional[str]) -> Optional[SelectionInfo]:
    r = doc.region_named.get(name or "")
    if r is None:
        return None
    rows = [("Province", _name(doc, r.name)),
            ("Starting owner", doc.owner(r.name) or "Unassigned")]
    if not r.wasteland:
        rows.append(("Settlement", _name(doc, r.settlement)))
    settlement = doc.strat.settlement(r.name) if doc.strat else None
    if settlement:
        rows.append(("Settlement level", settlement.level))
    return SelectionInfo(("Wasteland: " if r.wasteland else "Province: ") + doc.label(r.name),
                         rows, r.name)


def tile(doc: MapDoc, x: int, y: int, view: str) -> Optional[SelectionInfo]:
    if not doc.on_map(x, y):
        return None
    gx, gy = doc.game_xy(x, y)
    key = int(doc.keys[y, x])
    r = region_at(doc, x, y)
    info = province(doc, r.name) if r else None
    title = info.title if info else ("Sea" if doc.water[y, x] else "No province")
    rows = [("Map tile", f"{x}, {y}"), ("Game coordinates", f"{gx}, {gy}")]
    if info:
        rows.extend(info.rows)
    rows.append(("Region colour", _rgb(vocab.unpack(key))))
    height = _height(doc, x, y)
    values = {"heights": height}
    rows.append(("Height", height))
    for code, label in (("ground_types", "Ground type"), ("features", "Feature"),
                        ("climates", "Climate")):
        value = _layer_value(doc, code, x, y)
        values[code] = value
        rows.append((label, value))
    if view not in ("political", "regions"):
        value = values.get(view)
        if value is None:
            value = _layer_value(doc, view, x, y)
            rows.append((view.replace("_", " ").capitalize(), value))
        label = {"ground_types": "Ground type", "features": "Feature", "climates": "Climate",
                 "heights": "Signed height" if doc.signed_mode else "Height"}.get(
                     view, view.replace("_", " ").capitalize())
        title = f"{label}: {value}"
    if key in (vocab.SETTLEMENT_KEY, vocab.PORT_KEY):
        marker = "Settlement" if key == vocab.SETTLEMENT_KEY else "Port"
        title = f"{marker}: {doc.label(r.settlement) if r else 'unassigned marker'}"
        rows.insert(2, ("Marker", marker))
    if doc.strat:
        objects = [o for o in doc.strat.objects if (o.x, o.y) == (gx, gy)]
        characters = [c for c in doc.strat.characters() if (c.x, c.y) == (gx, gy)]
        if objects:
            rows.append(("Objects", "; ".join(
                o.kind.capitalize() + (f": {o.type}" if o.type else "") for o in objects)))
        if characters:
            rows.append(("Characters", "; ".join(f"{c.name} ({c.kind}, {c.faction})" for c in characters)))
        if view in ("political", "regions") and key not in (vocab.SETTLEMENT_KEY, vocab.PORT_KEY):
            if len(objects) == 1 and not characters:
                title = objects[0].kind.capitalize() + (f": {objects[0].type}" if objects[0].type else "")
            elif len(characters) == 1 and not objects:
                title = "Character: " + characters[0].name
            elif objects or characters:
                title = f"Tile {x}, {y}: {len(objects) + len(characters)} campaign items"
    return SelectionInfo(title, rows, r.name if r else None)


def _campaign_item(doc: MapDoc, item) -> SelectionInfo:
    x, y = doc.image_xy(item.x, item.y)
    info = tile(doc, x, y, "political")
    if info is None:
        info = SelectionInfo("Outside the map", [("Map tile", f"{x}, {y}"),
                                                  ("Game coordinates", f"{item.x}, {item.y}"),
                                                  ("Location", "Outside the map")])
    return replace(info, rows=list(info.rows) + [("Campaign file line", str(item.line + 1))])


def object_info(doc: MapDoc, item: MapObject) -> SelectionInfo:
    info = _campaign_item(doc, item)
    info.title = item.kind.capitalize() + (f": {item.type}" if item.type else "")
    if item.extra:
        info.rows.append(("Object properties", item.extra))
    return info


def character_info(doc: MapDoc, item: Character) -> SelectionInfo:
    info = _campaign_item(doc, item)
    info.title = "Character: " + item.name
    info.rows.extend((("Faction", item.faction), ("Character type", item.kind)))
    army = Counter(name for _, name in item.unit_lines)
    info.rows.append(("Army", "; ".join(f"{name} × {count}" for name, count in army.items()) or "No units"))
    if item.traits:
        info.rows.append(("Traits", "; ".join(f"{name} {level}" for _, name, level in item.traits)))
    if item.ancillaries:
        info.rows.append(("Ancillaries", ", ".join(name for _, name in item.ancillaries)))
    return info


def context(doc: MapDoc, info: SelectionInfo) -> dict:
    """A user-exported selection snapshot for an assistant/plugin conversation.

    This contains the displayed description, not native file bodies or local
    directory paths. Exporting never starts a connection or uploads anything.
    """
    return {"format": "m2ex-studio.selection/1", "studio_version": __version__,
            "mod": doc.mod.root.name, "campaign": doc.campaign,
            "map_size": [doc.width, doc.height],
            "selection": {"title": info.title, "province": info.province,
                          "fields": [{"label": key, "value": value} for key, value in info.rows]}}
