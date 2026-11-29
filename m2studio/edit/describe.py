"""Short descriptions of the things the Studio lets you pick: units, battle
models, looks (a model's texture set for one faction), buildings and their
levels, ancillaries, traits, and pictures. Each gives a few lines of text
and, where there is one, a picture to show beside it (a path under data,
read with :meth:`ModData.read_any`).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from ..game.moddata import ModData
from .dataedit import DataSession


@dataclass
class Description:
    title: str
    lines: List[str] = field(default_factory=list)
    picture: Optional[str] = None           # path under data

    def text(self) -> str:
        return "\n".join([self.title, ""] + self.lines)

    def html(self) -> str:
        import html as h
        body = "".join(f"<div>{h.escape(x)}</div>" if x else "<br>" for x in self.lines)
        return f"<b>{h.escape(self.title)}</b><br><br>{body}"


def _parts(v: Optional[str]) -> List[str]:
    return [x.strip() for x in (v or "").split(",")]


def _recruiters(md: ModData) -> Dict[str, List[str]]:
    """unit (lower case) -> 'building / level' that recruit it."""
    key = "_describe_recruiters"
    if key in md._cache:
        return md._cache[key]
    out: Dict[str, List[str]] = {}
    p = md.data / "export_descr_buildings.txt"
    if p.is_file():
        building, level, levels = "", "", []
        for raw in p.read_text(encoding="latin-1", errors="replace").splitlines():
            t = raw.split(";", 1)[0].strip()
            w = t.split()
            if not w:
                continue
            if w[0] == "building" and len(w) > 1:
                building, levels = w[1], []
            elif w[0] == "levels":
                levels = w[1:]
            elif w[0] in levels:
                level = w[0]
            m = re.match(r'recruit_pool\s+"([^"]*)"', t)
            if m:
                out.setdefault(m.group(1).lower(), []).append(f"{building} / {level}")
    md._cache[key] = out
    return out


def _model_users(md: ModData) -> Dict[str, List[str]]:
    """model (lower case) -> units whose soldier, officer or armour upgrades use it."""
    key = "_describe_model_users"
    if key in md._cache:
        return md._cache[key]
    out: Dict[str, List[str]] = {}
    f = md.file("units")
    if f is not None:
        for b in f.blocks:
            names = set()
            for k in ("soldier", "officer"):
                for _i, v in b.values(k):
                    if v:
                        names.add(_parts(v)[0].lower())
            for m in _parts(b.value("armour_ug_models")):
                if m:
                    names.add(m.lower())
            for n in names:
                out.setdefault(n, []).append(b.name)
    md._cache[key] = out
    return out


def find_card(md: ModData, dictionary: str, factions: List[str], kind: str = "card") -> Optional[str]:
    """The card (or info picture) the game would show for a unit."""
    folders = [f for f in factions if f and f != "all"] + (["mercs"] if kind == "card" else ["merc"])
    for f in folders:
        for ext in (".tga", ".tga.dds"):
            rel = (f"ui/units/{f}/#{dictionary}{ext}" if kind == "card"
                   else f"ui/unit_info/{f}/{dictionary}_info{ext}")
            if md.where(rel):
                return rel
    return None


def _short(lst: List[str], n: int = 6) -> str:
    return ", ".join(lst[:n]) + (f" and {len(lst) - n} more" if len(lst) > n else "") if lst else "-"


# -- units ---------------------------------------------------------------------
def unit(md: ModData, s: DataSession, name: str) -> Description:
    if s.blocks.get(name) is None:
        return Description(name, ["Not in export_descr_unit.txt."])
    v = lambda k: s.value(name, k) or ""                 # noqa: E731
    dic = v("dictionary").split()[0] if v("dictionary") else ""
    title = s.string(dic) if dic else None
    d = Description(f"{name}" + (f" - \"{title}\"" if title and title != name else ""))
    sold = _parts(v("soldier"))
    pri, arm, mental, cost = _parts(v("stat_pri")), _parts(v("stat_pri_armour")), _parts(v("stat_mental")), \
        _parts(v("stat_cost"))
    d.lines.append(f"{v('category')} / {v('class')}" + (f", {sold[1]} men" if len(sold) > 1 else ""))
    if sold and sold[0]:
        d.lines.append(f"Battle model: {sold[0]}" + (f", mount {v('mount')}" if v("mount") else ""))
    if len(pri) >= 2:
        d.lines.append(f"Attack {pri[0]}, charge {pri[1]}" + (f", {pri[2]} range {pri[3]}" if len(pri) > 3 and
                                                                pri[2] != "no" else "") + f" ({pri[7] if len(pri) > 7 else ''})")
    if len(arm) >= 3:
        d.lines.append(f"Armour {arm[0]}, defence {arm[1]}, shield {arm[2]}")
    if mental and mental[0]:
        d.lines.append(f"Morale {mental[0]}" + (f", {mental[1]}, {mental[2]}" if len(mental) > 2 else ""))
    if len(cost) >= 3:
        d.lines.append(f"Cost {cost[1]}, upkeep {cost[2]}, {cost[0]} turn(s)")
    owners = _parts(v("ownership"))
    d.lines.append(f"Owned by: {_short(owners, 8)}")
    rec = _recruiters(md).get(name.lower(), [])
    d.lines.append(f"Recruited at: {_short(sorted(set(rec)), 5)}")
    short = s.string(dic + "_descr_short") if dic else None
    if short:
        d.lines += ["", short.strip()]
    d.picture = find_card(md, dic, owners) if dic else None
    return d


# -- models and looks ----------------------------------------------------------
def model(md: ModData, name: str) -> Description:
    db = md.modeldb()
    m = db.get(name) if db is not None else None
    if m is None:
        return Description(name, ["Not in the modeldb this Studio can read."])
    d = Description(f"Battle model {m.name}")
    d.lines.append(f"Scale {m.scale:g}, {len(m.lods)} level(s) of detail")
    if m.lods:
        d.lines.append(f"Mesh: {m.lods[0][0]}")
    d.lines.append(f"Looks for: {_short([t.faction for t in m.textures], 10)}")
    for mt in m.mounts[:3]:
        d.lines.append(f"Skeleton ({mt.kind}): {mt.skeleton}" + (f", {mt.skeleton2}" if mt.skeleton2 else ""))
    users = _model_users(md).get(m.name.lower(), [])
    d.lines.append(f"Used by: {_short(users, 6)}")
    if m.textures:
        d.picture = m.textures[0].texture
    return d


def look(md: ModData, model_name: str, faction: str) -> Description:
    db = md.modeldb()
    m = db.get(model_name) if db is not None else None
    t = next((x for x in (m.textures if m else []) if x.faction.lower() == faction.lower()), None)
    if t is None:
        return Description(f"{model_name} / {faction}", ["No such texture set."])
    d = Description(f"How {model_name} looks for {faction}")
    d.lines += [f"Texture: {t.texture}", f"Normal map: {t.normal}", f"Sprite: {t.sprite or '-'}"]
    missing = [x for x in (t.texture, t.normal) if x and md.where(x) is None]
    if missing:
        d.lines.append(f"Not found anywhere: {', '.join(missing)}")
    users = _model_users(md).get(m.name.lower(), [])
    d.lines.append(f"Worn by the {faction} men of: {_short(users, 6)}")
    d.picture = t.texture
    return d


# -- buildings -----------------------------------------------------------------
def level_title(s: DataSession, lvl: str, cultures: List[str], suffix: str = "") -> Optional[str]:
    """A level's text; when the plain key holds a placeholder (DLVA keeps
    "DO NOT TRANSLATE" there and the real names per culture), a culture's."""
    t = s.string(lvl + suffix)
    if t and t.strip() not in (lvl, "DO NOT TRANSLATE") and "do not translate" not in t.lower():
        return t.strip()
    for c in cultures:
        tc = s.string(f"{lvl}_{c.lower()}{suffix}")
        if tc and "do not translate" not in tc.lower():
            return tc.strip() + f" ({c})"
    return None

def building_picture(md: ModData, level: str, cultures: List[str]) -> Optional[str]:
    for c in cultures:
        c = c.lower()
        rel = f"ui/{c}/buildings/#{c}_{level}.tga"
        if md.where(rel):
            return rel
    return None


def building(md: ModData, s: DataSession, name: str) -> Description:
    full = name if name.startswith("building ") else f"building {name}"
    if s.blocks.get(full) is None:
        return Description(name, ["Not in export_descr_buildings.txt."])
    d = Description(full)
    levels = s.levels(full)
    cultures = md.names_of("cultures")
    for lv in levels:
        title = level_title(s, lv.name, cultures)
        pools = s.pools(full, lv.name)
        d.lines.append(f"{lv.name}" + (f" (\"{title}\")" if title else "") + (f", {lv.settlement}" if lv.settlement else ""))
        req = re.search(r"factions\s*\{([^}]*)\}", lv.requires)
        if req:
            d.lines.append(f"    for {_short([x for x in _parts(req.group(1)) if x], 6)}")
        if pools:
            d.lines.append(f"    recruits {_short([p.unit for p in pools], 4)}")
    if levels:
        d.picture = building_picture(md, levels[0].name, md.names_of("cultures"))
    return d


def level(md: ModData, s: DataSession, building_name: str, level_name: str) -> Description:
    full = building_name if building_name.startswith("building ") else f"building {building_name}"
    lv = next((x for x in s.levels(full) if x.name == level_name), None) if s.blocks.get(full) else None
    if lv is None:
        return Description(level_name, ["No such level."])
    cultures = md.names_of("cultures")
    title = level_title(s, level_name, cultures)
    d = Description(f"{level_name}" + (f" - \"{title}\"" if title else "") + f" ({s.short(full)})")
    if lv.requires:
        d.lines.append(f"Requires: {lv.requires}")
    pools = s.pools(full, level_name)
    d.lines.append(f"Recruits: {_short([p.unit for p in pools], 8)}")
    desc = level_title(s, level_name, cultures, "_desc_short") or level_title(s, level_name, cultures, "_desc")
    if desc:
        d.lines += ["", desc.strip()[:400]]
    d.picture = building_picture(md, level_name, md.names_of("cultures"))
    return d


# -- ancillaries and traits ------------------------------------------------------
def character(md: ModData, s: DataSession, name: str) -> Description:
    if s.blocks.get(name) is None:
        return Description(name, ["Not found."])
    word, short = s.label(name)
    d = Description(name)
    keys = s.string_keys(name)[0]
    title = s.string(keys[0]) if keys else None
    if title:
        d.title += f" - \"{title.strip()}\""
    for key in ("Type", "Characters", "ExcludeCultures", "WhenToTest", "Condition"):
        val = s.value(name, key)
        if val:
            d.lines.append(f"{key}: {val}")
    effects = s.values(name, "Effect")
    if effects:
        d.lines.append(f"Effects: {_short(effects, 6)}")
    for key in ("Affects", "AcquireAncillary"):
        for val in s.values(name, key):
            d.lines.append(f"{key} {val}")
    levels = s.values(name, "Level")
    if levels:
        d.lines.append(f"Levels: {_short(levels, 6)}")
    for k in keys[1:2]:
        text = s.string(k)
        if text:
            d.lines += ["", text.strip()[:400]]
    img = s.value(name, "Image")
    if img:
        d.picture = f"ui/ancillaries/{img}"
    return d


# -- pictures ------------------------------------------------------------------
def picture(md: ModData, rel: str, where: str = "") -> Description:
    parts = rel.split("/")
    name = parts[-1]
    d = Description(name, [f"{rel}" + (f"  ({where})" if where else "")], rel)
    units = md.file("units")
    if rel.startswith("ui/units/") and len(parts) == 4:
        dic = name.lstrip("#").split(".")[0]
        d.title = f"Unit card from the {parts[2]} folder"
        users = [b.name for b in (units.blocks if units else [])
                 if (b.value("dictionary") or "").split()[:1] and
                 (b.value("dictionary") or "").split()[0].lower() == dic.lower()]
        d.lines.append(f"The card of: {_short(users, 4)}" if users else f"No unit here has the dictionary {dic}.")
    elif rel.startswith("ui/unit_info/") and len(parts) == 4:
        dic = name.split(".")[0]
        dic = dic[:-5] if dic.lower().endswith("_info") else dic
        d.title = f"Unit info picture from the {parts[2]} folder"
        users = [b.name for b in (units.blocks if units else [])
                 if (b.value("dictionary") or "").split()[:1] and
                 (b.value("dictionary") or "").split()[0].lower() == dic.lower()]
        d.lines.append(f"The info picture of: {_short(users, 4)}" if users else f"No unit here has the dictionary {dic}.")
    elif "/buildings/" in rel and len(parts) >= 4:
        culture = parts[1]
        lvl = name.lstrip("#").split(".")[0]
        if lvl.lower().startswith(culture.lower() + "_"):
            lvl = lvl[len(culture) + 1:]
        d.title = f"Building picture ({culture})"
        d.lines.append(f"The level {lvl}")
    elif rel.startswith("ui/ancillaries/"):
        d.title = "Ancillary picture"
        anc = md.data / "export_descr_ancillaries.txt"
        if anc.is_file():
            users, cur = [], ""
            for raw in anc.read_text(encoding="latin-1", errors="replace").splitlines():
                w = raw.split(";", 1)[0].split()
                if w[:1] == ["Ancillary"] and len(w) > 1:
                    cur = w[1]
                elif w[:1] == ["Image"] and len(w) > 1 and w[1].lower() == name.lower():
                    users.append(cur)
            d.lines.append(f"Used by: {_short(users, 5)}" if users else "No ancillary uses it yet.")
    return d
