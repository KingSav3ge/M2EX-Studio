"""The Campaign system without a window: campaign settings and faction
lists, each faction's money and diplomacy, characters and their armies,
and resources, forts and watchtowers - everything in descr_strat.txt the
Campaign, Characters and Objects tabs edit.

Each change goes through the same engine the tabs use (``game.strat``,
``edit.objects``) inside one ``MapDoc`` step, so it is one undo step and
nothing reaches the mod until ``studio_save``. The window's rules apply:
characters stand on land unless they are admirals, objects go on land and
never on a settlement or port, a character's name has no commas. Names
the mod's own data files don't define (factions, units, traits,
ancillaries) are allowed, as in the window, and come back as warnings.

Positions are map tiles from the north-west corner (x east, y south), as
everywhere else in the tools; the file's game coordinates (y from the
south) are reported beside them.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from ..edit import objects
from ..edit.mapdoc import MapDoc, StudioError
from ..game import strat as S
from ..game.moddata import ModData

ROLES = ("", "leader", "heir")
CHAR_FIELDS = ("name", "kind", "gender", "role", "age", "tile", "extras", "traits", "ancillaries", "units")


class Campaign:
    def __init__(self, session):
        self.session = session

    # -- shared -------------------------------------------------------------------
    def doc(self) -> MapDoc:
        d = self.session.need()
        if d.strat is None:
            raise StudioError(f"The campaign {d.campaign or '-'} has no descr_strat.txt.")
        return d

    def _edit(self, label: str, fn):
        d = self.doc()
        with d.step(f"{label} (assistant)"):
            with d.edit_text("strat"):
                return fn(d.strat)

    def _defined(self, key: str) -> Optional[set]:
        """Names the mod's data file defines, or None when it has no such file."""
        md = ModData(self.doc().mod.data)
        return set(md.names_of(key)) if md.has(key) else None

    def _faction(self, name: str) -> S.Faction:
        f = self.doc().strat.faction(name)
        if f is None:
            raise StudioError(f"{name} isn't in this campaign. Factions: "
                              f"{', '.join(self.doc().strat.faction_names())}.")
        return f

    def _tile(self, gx: int, gy: int) -> List[int]:
        return list(self.doc().image_xy(gx, gy))

    def _game(self, tile) -> Tuple[int, int]:
        d = self.doc()
        try:
            x, y = (int(v) for v in tile)
        except (TypeError, ValueError):
            raise StudioError('A tile is [x, y].')
        if not d.on_map(x, y):
            raise StudioError(f"({x}, {y}) is off the {d.width} x {d.height} map.")
        return d.game_xy(x, y)

    # -- campaign settings ------------------------------------------------------
    def campaign(self) -> dict:
        d = self.doc()
        cs = S.CampaignSettings(d.strat)
        rosters = cs.rosters()
        where = {f: r for r in S.ROSTERS for f in rosters[r]}
        factions = []
        for f in d.strat.factions:
            ff = cs.faction_fields(f.name)
            factions.append({"name": f.name, "roster": where.get(f.name), "ai": ff.get("ai", ""),
                             "ai_label": ff.get("ai_label"), "denari": ff.get("denari"),
                             "settlements": len(f.settlements), "characters": len(f.characters)})
        return {"campaign": d.campaign, "file": d.mod.rel(d.mod.campaign_dir(d.campaign) / "descr_strat.txt"),
                "settings": cs.values(), "setting_keys": list(S.HEADER_VALUES), "flags": cs.flags(),
                "rosters": rosters, "factions": factions,
                "resources": objects.resource_types(d), "fort_types": objects.fort_types(d)}

    def edit_campaign(self, settings: Optional[Dict] = None, flags: Optional[Dict] = None,
                      rosters: Optional[Dict] = None) -> dict:
        settings, flags, rosters = settings or {}, flags or {}, rosters or {}
        if not (settings or flags or rosters):
            raise StudioError("Give settings, flags or rosters to change.")
        bad = [k for k in settings if k not in S.HEADER_VALUES] + [k for k in flags if k not in S.FLAGS] + \
              [k for k in rosters if k not in S.ROSTERS]
        if bad:
            raise StudioError(f"Unknown: {', '.join(bad)}. Settings: {', '.join(S.HEADER_VALUES)}; flags: "
                              f"{', '.join(S.FLAGS)}; rosters: {', '.join(S.ROSTERS)}.")
        for k, v in settings.items():
            if not str(v).strip():
                raise StudioError(f"{k} needs a value.")
        have = set(self.doc().strat.faction_names())
        for r, members in rosters.items():
            if not isinstance(members, list):
                raise StudioError(f"Roster {r} is a list of faction names.")
            missing = [m for m in members if m not in have]
            if missing:
                raise StudioError(f"Not in this campaign: {', '.join(missing)} (add them with studio_add_faction).")
        changed: List[str] = []

        def go(st):
            cs = S.CampaignSettings(st)
            vals, fl, ro = cs.values(), cs.flags(), cs.rosters()
            for k, v in settings.items():
                v = str(v).strip()
                if vals.get(k, "").split() != v.split():
                    cs.set_value(k, v)
                    changed.append(k)
            for k, on in flags.items():
                if bool(on) != fl[k]:
                    cs.set_flag(k, bool(on))
                    changed.append(k)
            for k, members in rosters.items():
                if list(members) != ro[k]:
                    cs.set_roster(k, list(members))
                    changed.append(k)
        self._edit("campaign settings", go)
        out = self.campaign()
        return {"changed": changed, "settings": out["settings"], "flags": out["flags"], "rosters": out["rosters"]}

    # -- factions -----------------------------------------------------------------
    def faction(self, name: str) -> dict:
        d = self.doc()
        f = self._faction(name)
        cs = S.CampaignSettings(d.strat)
        rosters = cs.rosters()
        st, rel = cs.standings(), cs.relations()
        return {"name": name, "fields": cs.faction_fields(name),
                "roster": next((r for r in S.ROSTERS if name in rosters[r]), None),
                "settlements": [{"region": s.region, "shown": d.label(s.region), "level": s.level,
                                 "creator": s.creator, "buildings": s.buildings} for s in f.settlements],
                "characters": [self._brief(c) for c in f.characters],
                "standings_towards": {b: v for (a, b), v in st.items() if a == name},
                "standings_from": {a: v for (a, b), v in st.items() if b == name},
                "relations": {b: k for (a, b), k in rel.items() if a == name},
                "relations_from": {a: k for (a, b), k in rel.items() if b == name}}

    def edit_faction(self, name: str, fields: Optional[Dict] = None, standings: Optional[Dict] = None,
                     relations: Optional[Dict] = None, both_ways: bool = False) -> dict:
        """fields: ai, ai_label, denari, denari_kings_purse. standings:
        {faction: -1..1 or null to drop}. relations: {faction: at_war_with,
        allied_to or neutral}. both_ways copies the standings and relations
        given to the other side too."""
        fields, standings, relations = fields or {}, standings or {}, relations or {}
        self._faction(name)
        allowed = ("ai", "ai_label", "denari", "denari_kings_purse")
        bad = [k for k in fields if k not in allowed]
        if bad:
            raise StudioError(f"Unknown field(s): {', '.join(bad)}. Allowed: {', '.join(allowed)}.")
        for k in ("denari", "denari_kings_purse"):
            if k in fields:
                try:
                    fields[k] = str(int(fields[k]))
                except (TypeError, ValueError):
                    raise StudioError(f"{k} is a whole number.")
        have = set(self.doc().strat.faction_names())
        for t in list(standings) + list(relations):
            if t not in have or t == name:
                raise StudioError(f"{t} isn't another faction in this campaign.")
        for t, k in relations.items():
            if k not in ("at_war_with", "allied_to", "neutral", None):
                raise StudioError(f"The relation with {t} is at_war_with, allied_to or neutral.")
        for t, v in standings.items():
            if v is not None and not isinstance(v, (int, float)):
                raise StudioError(f"The standing towards {t} is a number from -1 to 1, or null.")
        changed: List[str] = []

        def go(st):
            cs = S.CampaignSettings(st)
            ff = cs.faction_fields(name)
            for k, v in fields.items():
                v = str(v).strip()
                if v and ff.get(k, "") != v:
                    cs.set_faction_field(name, k, v)
                    changed.append(k)
            pairs = lambda t: [(name, t)] + ([(t, name)] if both_ways else [])
            for t, v in standings.items():
                for a, b in pairs(t):
                    cs.set_standing(a, b, None if v is None else float(v))
                changed.append(f"standing {t}")
            for t, k in relations.items():
                for a, b in pairs(t):
                    cs.set_relation(a, b, None if k in (None, "neutral") else k)
                changed.append(f"relation {t}")
        self._edit(f"faction {name}", go)
        out = self.faction(name)
        out["changed"] = changed
        return out

    def add_faction(self, name: str, ai: str = "balanced smith", denari: int = 10000,
                    roster: str = "playable") -> dict:
        name = name.strip()
        if not name or any(c in name for c in " ,\t"):
            raise StudioError("A faction name is one word.")
        if roster not in S.ROSTERS + ("",):
            raise StudioError(f"Roster is one of {', '.join(S.ROSTERS)}, or empty for none.")
        warnings = []
        defined = self._defined("factions")
        if defined is not None and name not in defined:
            warnings.append(f"{name} isn't in descr_sm_factions.txt; the game won't know it until it is.")
        self._edit(f"add faction {name}", lambda st: S.add_faction(st, name, ai, int(denari), roster))
        out = self.faction(name)
        out["warnings"] = warnings
        out["next"] = "It has no settlements or characters yet: give it provinces (studio_edit_province owner) " \
                      "and characters (studio_add_character)."
        return out

    def remove_faction(self, name: str, heir: Optional[str] = None) -> dict:
        self._faction(name)
        if heir:
            self._faction(heir)
            if heir == name:
                raise StudioError("The heir must be another faction.")
        done: List[str] = []
        self._edit(f"remove faction {name}", lambda st: done.extend(S.remove_faction(st, name, heir or None)))
        return {"removed": name, "done": done}

    # -- characters -----------------------------------------------------------------
    def _brief(self, c: S.Character) -> dict:
        return {"name": c.name, "faction": c.faction, "kind": c.kind, "tile": self._tile(c.x, c.y),
                "game": [c.x, c.y], "units": c.units}

    def _find(self, faction: Optional[str], name: str, nth: Optional[int]) -> S.Character:
        st = self.doc().strat
        if faction:
            self._faction(faction)
        found = [c for c in st.characters() if c.name == name and (not faction or c.faction == faction)]
        if not found:
            raise StudioError(f"No character called {name}" + (f" in {faction}" if faction else "") + ".")
        if nth is None:
            if len(found) > 1:
                raise StudioError(f"{len(found)} characters are called {name}: "
                                  + "; ".join(f"nth {i}: {c.faction} {c.kind} at {self._tile(c.x, c.y)}"
                                              for i, c in enumerate(found)) + ". Give faction or nth.")
            return found[0]
        if not 0 <= int(nth) < len(found):
            raise StudioError(f"nth is 0 to {len(found) - 1} for {name}.")
        return found[int(nth)]

    def characters(self, faction: Optional[str] = None, query: str = "", limit: int = 300) -> dict:
        st = self.doc().strat
        if faction:
            self._faction(faction)
        q = query.casefold()
        rows = [self._brief(c) for c in st.characters()
                if (not faction or c.faction == faction) and (not q or q in c.name.casefold()
                                                               or q in c.kind.casefold())]
        return {"total": len(rows), "characters": rows[:max(1, min(int(limit), 5000))]}

    def character(self, name: str, faction: Optional[str] = None, nth: Optional[int] = None) -> dict:
        d = self.doc()
        c = self._find(faction, name, nth)
        sp = S.character_spec(d.strat, c)
        x, y = self._tile(sp.x, sp.y)
        return {"name": sp.name, "faction": c.faction, "kind": sp.kind, "gender": sp.gender, "role": sp.role,
                "age": sp.age, "tile": [x, y], "game": [sp.x, sp.y],
                "on_water": bool(d.on_map(x, y) and d.water[y, x]), "extras": sp.extras,
                "traits": [[t, lvl] for t, lvl in sp.traits], "ancillaries": sp.ancillaries,
                "units": [{"type": u, "exp": e, "armour": a, "weapon": w} for u, e, a, w in sp.units]}

    def _apply(self, sp: S.CharacterSpec, fields: Dict, faction: str, allow_water: bool,
               keep_line: Optional[int] = None) -> List[str]:
        """Put ``fields`` into ``sp``; refuse what the window refuses and
        return warnings for what it lets through."""
        bad = [k for k in fields if k not in CHAR_FIELDS]
        if bad:
            raise StudioError(f"Unknown field(s): {', '.join(bad)}. Allowed: {', '.join(CHAR_FIELDS)}.")
        warnings: List[str] = []
        if "name" in fields:
            sp.name = str(fields["name"]).strip()
        if not sp.name or "," in sp.name:
            raise StudioError("A character needs a name without commas.")
        if "kind" in fields:
            sp.kind = str(fields["kind"]).strip()
            if sp.kind not in S.CHARACTER_KINDS:
                warnings.append(f"{sp.kind} isn't one of the usual kinds ({', '.join(S.CHARACTER_KINDS)}).")
        if "gender" in fields:
            if fields["gender"] not in ("male", "female"):
                raise StudioError("Gender is male or female.")
            sp.gender = fields["gender"]
        if "role" in fields:
            role = fields["role"] or ""
            if role not in ROLES:
                raise StudioError("Role is leader, heir or empty.")
            sp.role = role
        if "age" in fields:
            sp.age = int(fields["age"])
            if not 0 <= sp.age <= 120:
                raise StudioError("Age is 0 to 120.")
        if "tile" in fields:
            sp.x, sp.y = self._game(fields["tile"])
        if "extras" in fields:
            sp.extras = [str(e).strip() for e in fields["extras"] if str(e).strip()]
            if any("," in e for e in sp.extras):
                raise StudioError("Extras are separate items without commas, such as \"portrait x\".")
        if "traits" in fields:
            sp.traits = [(str(t[0]), int(t[1]) if len(t) > 1 else 1) for t in fields["traits"]]
        if "ancillaries" in fields:
            sp.ancillaries = [str(a).strip() for a in fields["ancillaries"] if str(a).strip()]
        if "units" in fields:
            units = []
            for u in fields["units"]:
                if isinstance(u, dict):
                    u = [u.get("type"), u.get("exp", 0), u.get("armour", 0), u.get("weapon", 0)]
                u = list(u) + [0] * (4 - len(u))
                name, e, a, w = str(u[0] or "").strip(), int(u[1]), int(u[2]), int(u[3])
                if not name:
                    raise StudioError("Each unit needs its type.")
                if not (0 <= e <= 9 and 0 <= a <= 3 and 0 <= w <= 3):
                    raise StudioError(f"{name}: experience is 0-9, armour and weapons 0-3.")
                units.append((name, e, a, w))
            sp.units = units
        d = self.doc()
        x, y = d.image_xy(sp.x, sp.y)
        if not d.on_map(x, y):
            raise StudioError(f"Game position {sp.x},{sp.y} is off the map; give a tile.")
        if d.water[y, x] and sp.kind != "admiral" and not allow_water:
            raise StudioError(f"Tile {x},{y} is water; only admirals stand at sea (pass allow_water to "
                              f"put {sp.name} there anyway, as the window lets you).")
        for key, have, what in (("units", [u[0] for u in sp.units], "export_descr_unit.txt"),
                                ("traits", [t for t, _ in sp.traits], "export_descr_character_traits.txt"),
                                ("ancillaries", sp.ancillaries, "export_descr_ancillaries.txt")):
            defined = self._defined(key)
            if defined is None:
                if have:
                    warnings.append(f"Couldn't check the {key}: the mod has no {what}.")
                continue
            unknown = sorted({h for h in have if h not in defined})
            if unknown:
                warnings.append(f"Not in {what}: {', '.join(unknown)}.")
        if sp.role:
            f = self._faction(faction)
            other = [c.name for c in f.characters if c.line != keep_line and
                     sp.role in [p.strip() for p in d.strat.doc.lines[c.line].split(",")]]
            if other:
                warnings.append(f"{faction} already has a {sp.role}: {', '.join(other)}.")
        return warnings

    def edit_character(self, name: str, fields: Dict, faction: Optional[str] = None,
                       nth: Optional[int] = None, allow_water: bool = False) -> dict:
        c = self._find(faction, name, nth)
        d = self.doc()
        sp = S.character_spec(d.strat, c)
        warnings = self._apply(sp, dict(fields), c.faction, allow_water, keep_line=c.line)
        line = c.line
        self._edit(f"edit {sp.name}", lambda st: S.replace_character(
            st, next(x for x in st.characters() if x.line == line), sp))
        same = [x for x in d.strat.characters() if x.name == sp.name and x.faction == c.faction]
        out = self.character(sp.name, c.faction, None if len(same) == 1 else
                             next(i for i, x in enumerate(same) if x.line == line))
        out["warnings"] = warnings
        return out

    def add_character(self, faction: str, fields: Dict, allow_water: bool = False) -> dict:
        d = self.doc()
        f = self._faction(faction)
        sp = S.CharacterSpec(str(fields.get("name", "")).strip())
        if "tile" not in fields:
            spot = next((d.marker_of(s.region, "settlement") for s in f.settlements
                         if d.marker_of(s.region, "settlement")), None)
            if spot is None:
                raise StudioError(f"{faction} has no settlement to start from; give the character a tile.")
            fields = dict(fields, tile=list(spot))
        warnings = self._apply(sp, dict(fields), faction, allow_water)
        self._edit(f"add {sp.name}", lambda st: S.add_character(st, faction, sp))
        same = [x for x in d.strat.characters() if x.name == sp.name and x.faction == faction]
        out = self.character(sp.name, faction, None if len(same) == 1 else len(same) - 1)
        out["warnings"] = warnings
        return out

    def remove_character(self, name: str, faction: Optional[str] = None, nth: Optional[int] = None) -> dict:
        c = self._find(faction, name, nth)
        line = c.line
        self._edit(f"delete {c.name}", lambda st: S.remove_character(
            st, next(x for x in st.characters() if x.line == line)))
        return {"removed": c.name, "faction": c.faction, "units": c.units}

    # -- resources, forts, watchtowers ---------------------------------------------------
    def _obj(self, o: S.MapObject) -> dict:
        return {"kind": o.kind, "type": o.type, "extra": o.extra, "tile": self._tile(o.x, o.y), "game": [o.x, o.y]}

    def objects(self, kind: Optional[str] = None, area: Optional[dict] = None, limit: int = 500) -> dict:
        d = self.doc()
        rows = d.strat.objects
        if kind:
            rows = [o for o in rows if o.kind == kind]
        if area:
            xs, ys = self.session.tiles(area)
            want = {d.game_xy(int(x), int(y)) for x, y in zip(xs, ys)}
            rows = [o for o in rows if (o.x, o.y) in want]
        return {"total": len(rows), "objects": [self._obj(o) for o in rows[:max(1, min(int(limit), 20000))]],
                "kinds": list(objects.KINDS), "resources": objects.resource_types(d),
                "fort_types": objects.fort_types(d)}

    def _pick(self, kind: str, tile, type_: Optional[str]) -> S.MapObject:
        d = self.doc()
        gx, gy = self._game(tile)
        x, y = d.image_xy(gx, gy)
        found = [o for o in objects.objects_at(d, x, y) if o.kind == kind and (not type_ or o.type == type_)]
        if not found:
            raise StudioError(f"No {kind}{' of ' + type_ if type_ else ''} at tile {x},{y}.")
        if len(found) > 1:
            raise StudioError(f"{len(found)} {kind}s at tile {x},{y} ({', '.join(o.type for o in found)}); "
                              f"give type.")
        return found[0]

    def add_object(self, kind: str, tile, type_: str = "", extra: str = "") -> dict:
        d = self.doc()
        x, y = d.image_xy(*self._game(tile))
        warnings = []
        if kind == "resource" and type_ and type_ not in objects.resource_types(d):
            warnings.append(f"{type_} isn't in descr_sm_resources.txt or on the map yet.")
        msg = objects.add(d, kind, x, y, type_, extra)
        return {"done": msg, "warnings": warnings}

    def move_object(self, kind: str, tile, to, type_: Optional[str] = None) -> dict:
        d = self.doc()
        o = self._pick(kind, tile, type_)
        x, y = d.image_xy(*self._game(to))
        return {"done": objects.move(d, o, x, y)}

    def delete_object(self, kind: str, tile, type_: Optional[str] = None) -> dict:
        d = self.doc()
        return {"done": objects.delete(d, self._pick(kind, tile, type_))}
