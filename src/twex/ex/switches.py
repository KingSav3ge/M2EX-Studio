"""descr_caps_ex.txt and descr_ex.txt: the EX engines' switch files, read,
checked against what the engine's parser accepts, and edited.

Both files are 'key value' lines with ';' comments. The engine reads them
top to bottom and quietly skips what it doesn't understand: a key it
doesn't know, a word it doesn't expect, a number it can't read. Each of
those only shows as a line in system.log, and the game carries on with its
default, so a typo in a switch file looks like a setting that does nothing.
The catalogue (scan.py) says, key by key, what the parser takes; this
module turns that into findings and into edits that keep the file's own
comments and layout.

Written for this project.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import difflib
import re
from typing import Dict, List, Optional, Tuple

from ..formats.text import TextDoc
from . import scan

FILES = ("descr_caps_ex.txt", "descr_ex.txt")

# Switches added by Ian's engine patches of 17 Dec 2026 (m2ex-engine-patches-2026-12-17):
# read only by an engine built with those patches.
PATCH_KEYS = {
    "outside_family_succession": ("descr_caps_ex.txt", "suc.patch", "bool"),
    "keep_descr_strat_surnames": ("descr_caps_ex.txt", "surnames.patch", "bool"),
    "ai_disband_when_broke": ("descr_caps_ex.txt", "debt.patch", "bool"),
}
# Read only by engine builds newer than the shipped catalogue. A scan of a checkout that has them wins.
NEWER_KEYS = {
    "ui_panels": ("descr_caps_ex.txt", {"type": "bool", "bool_rule": "only_true_enables", "on_words": ["on", "true"]}),
}

# What a few switches mean for the rest of the mod, for checks and for the window.
GROUPS = {
    "Buildings and culture": ["building_dismantle", "building_downgrade", "building_sidegrade", "convert_culture",
                              "convert_culture_cost_factor", "downgrade_cost_factor", "sidegrade_cost_factor"],
    "Recruitment and population": ["default_recruitment_slots", "default_naval_recruitment_slots",
                                   "population_on_recruit", "population_on_disband", "population_normalise",
                                   "unit_replenish_rate", "unit_replenish_cost", "ai_naval_recruitment_weight",
                                   "armour_upgrade_gating", "weapon_upgrade_points", "armour_upgrade_points"],
    "Sea trade and blockades": ["trade_fleet_source", "sea_trade_base_multiplier", "sea_trade_distance_exponent",
                                "sea_trade_max_mp", "blockade_ship_building", "blockade_sea_trade"],
    "Family": ["child_birth_multiplier", "player_adoption", "age_of_manhood", "max_age", "old_age",
               "max_age_before_death", "max_num_children", "max_num_ancillaries", "min_adoption_age",
               "max_adoption_age", "max_age_for_conception", "max_age_for_marriage_for_male",
               "max_age_for_marriage_for_female", "daughters_age_of_consent", "daughters_retirement_age",
               "age_difference_min", "age_difference_max", "parent_to_child_min_age_diff", "max_age_of_child"],
    "Diplomacy and sieges": ["bribe_armies", "bribe_settlements", "bribe_cost_army", "bribe_cost_settlement",
                             "siege_surrender", "siege_surrender_odds", "siege_surrender_odds_certain",
                             "siege_surrender_max_chance", "siege_surrender_relief_radius",
                             "siege_surrender_wall_bonus", "protectorate_invasions_enable", "client_status_enable",
                             "client_kingdom_only_units_enable", "superfaction_min_regions"],
    "Campaign map": ["pass_through_neutral_armies", "one_fort_per_general_per_turn",
                     "one_watchtower_per_general_per_turn", "frozen_sea_tiles", "land_bridge_roads",
                     "fog_of_war_shroud", "brigand_order_scaling", "faction_unlock", "max_factions",
                     "enable_observer_faction", "horde_initial_xp", "horde_initial_armor", "horde_initial_weapon"],
    "Battle": ["horse_rework", "ai_dismount_field", "ai_dismount_min_armour", "ai_dismount_infantry_share",
               "ai_dismount_max_share", "wall_melee_hit_chance_multiplier", "battle_time_multiplier",
               "easy_nightfight", "max_battle_teams", "max_players_per_team", "elephant_thrown_damage",
               "pike_sidearm_on_rout_pursuit"],
    "Data sources": ["model_battle_source", "geography_source", "items_source", "vegetation_source",
                     "resource_role_source", "sprite_format", "portrait_pool", "enable_file_toggles"],
}
_GROUP_OF = {k: g for g, ks in GROUPS.items() for k in ks}


@dataclass
class Entry:
    key: str
    value: str
    line: int                      # 1-based
    active: bool                   # False: a commented-out ';key value' line
    comment: List[str] = field(default_factory=list)       # the comment lines just above it
    trailing: str = ""             # a ';' comment after the value

    def as_dict(self) -> dict:
        d = {"key": self.key, "value": self.value, "line": self.line, "active": self.active}
        if self.comment:
            d["about"] = " ".join(self.comment)[:600]
        if self.trailing:
            d["trailing_comment"] = self.trailing
        return d


_LINE = re.compile(r"^(\s*)([A-Za-z_][\w]*)(\s+)([^;]*?)(\s*)(;.*)?$")
_COMMENTED = re.compile(r"^(\s*;+\s*)([a-z_][\w]*)(\s+)([^;]*?)\s*$")


def read(text: str, known: Optional[set] = None) -> List[Entry]:
    """Every setting line, and every commented-out line naming a known key."""
    out: List[Entry] = []
    comments: List[str] = []
    for n, raw in enumerate(text.splitlines(), 1):
        s = raw.strip()
        if not s:
            comments = []
            continue
        if s.startswith(";"):
            m = _COMMENTED.match(raw)
            if m and known and m.group(2) in known and len(m.group(4).split()) <= 4:
                out.append(Entry(m.group(2), m.group(4).strip(), n, False, list(comments)))
            body = s.lstrip(";").strip()
            if body and not set(body) <= set(";-=*"):
                comments.append(body)
            continue
        m = _LINE.match(raw)
        if m:
            out.append(Entry(m.group(2), m.group(4).strip(), n, True, list(comments),
                             (m.group(6) or "").lstrip(";").strip()))
        else:
            w = s.split(";")[0].split()
            if w:
                out.append(Entry(w[0], " ".join(w[1:]), n, True, list(comments)))
        comments = []
    return out


# ---------------------------------------------------------------------------
# what the engine takes

def specs(fname: str, game: str, engine_source: Optional[str] = None) -> Dict[str, dict]:
    cat = scan.load(engine_source)
    out = {}
    for k, d in cat["switches"].get(fname, {}).items():
        out[k] = d
    for k, (f, patch, typ) in PATCH_KEYS.items():
        if f == fname and k not in out:
            out[k] = {"games": ["m2ex", "rex"], "type": typ, "bool_rule": "only_true_enables", "patch": patch}
    for k, (f, d) in NEWER_KEYS.items():
        if f == fname and k not in out:
            out[k] = {"games": ["m2ex", "rex"], "newer": True, **d}
    return out


def where(key: str, engine_source: Optional[str] = None) -> List[str]:
    cat = scan.load(engine_source)
    files = [f for f, ks in cat["switches"].items() if key in ks]
    files += [f for k, (f, _p, _t) in PATCH_KEYS.items() if k == key and f not in files]
    files += [f for k, (f, _d) in NEWER_KEYS.items() if k == key and f not in files]
    return files


def _number(tok: str, kind: str):
    try:
        return int(tok) if kind == "int" else float(tok)
    except ValueError:
        if kind == "int":
            try:
                float(tok)
                return "fraction"
            except ValueError:
                return None
        return None


def _fmt(v) -> str:
    return str(int(v)) if isinstance(v, float) and v == int(v) else str(v)


def default_of(spec: dict) -> Optional[str]:
    d = spec.get("doc_default")
    if d is None:
        return None
    ok, _eff, _why = effective(d, spec)
    return d if ok else None


def effective(value: str, spec: dict) -> Tuple[bool, Optional[str], str]:
    """(understood as written, what the engine ends up with, why it differs)."""
    t = spec.get("type")
    words = value.split()
    first = words[0] if words else ""
    if t == "retired":
        return True, None, "the engine reads the line and ignores it"
    if t == "bool":
        rule = spec.get("bool_rule", "only_true_enables")
        if first in ("true", "false"):
            return True, first, ""
        if "on_words" in spec and first in ("on", "off"):       # the engine tests for "on" as well as "true"
            return True, "true" if first in spec["on_words"] else "false", ""
        on = rule == "only_false_disables"
        return False, "true" if on else "false", (
            f"only 'true' turns it on, so {first!r} means false" if not on
            else f"only 'false' turns it off, so {first!r} means true")
    if t == "choice":
        opts = spec.get("options", [])
        if first in opts:
            if spec.get("bool_rule") == "only_enabled_enables" and first != "enabled":
                return True, "disabled", ""
            return True, first, ""
        if spec.get("or_number"):
            n = _number(first, spec["or_number"])
            if isinstance(n, (int, float)):
                v = n
                if "min" in spec and v < spec["min"]:
                    return True, _fmt(spec["min"]), f"below {spec['min']}, so the engine uses {spec['min']}"
                return True, _fmt(v), ""
        if spec.get("bool_rule") == "only_enabled_enables":
            return False, "disabled", f"only 'enabled' turns it on, so {first!r} means disabled"
        return False, None, f"{first!r} is not one of {', '.join(opts)}; the engine logs it and keeps its default"
    if t in ("int", "float"):
        n_want = spec.get("count", 1)
        if len(words) < n_want:
            return False, None, f"needs {n_want} numbers, has {len(words)}"
        out = []
        why = ""
        for w in words[:n_want]:
            n = _number(w, t)
            if n is None:
                return False, None, f"{w!r} is not a number; the engine reads it as 0"
            if n == "fraction":
                n = int(float(w))
                why = f"{w} is read as a whole number ({n})"
            if "min" in spec and n < spec["min"]:
                why = f"{_fmt(n)} is below {_fmt(spec['min'])}, so the engine uses {_fmt(spec['min'])}"
                n = spec["min"]
            if "max" in spec and n > spec["max"]:
                why = f"{_fmt(n)} is above {_fmt(spec['max'])}, so the engine uses {_fmt(spec['max'])}"
                n = spec["max"]
            out.append(_fmt(n))
        if len(words) > n_want:
            why = (why + "; " if why else "") + f"only the first {n_want} value(s) are read"
        return True, " ".join(out), why
    if t == "text":
        return bool(value), value, "" if value else "no value"
    return True, value, ""


def describe(spec: dict) -> str:
    t = spec.get("type")
    if t == "bool" and "on_words" in spec:
        return "on or off (true and false work too)"
    if t == "bool":
        return "true or false" + (" (only 'false' turns it off)" if spec.get("bool_rule") == "only_false_disables"
                                  else " (only 'true' turns it on)")
    if t == "choice":
        s = " | ".join(spec.get("options", []))
        if spec.get("or_number"):
            s += f" | a number{' >= ' + _fmt(spec['min']) if 'min' in spec else ''}"
        return s
    if t in ("int", "float"):
        n = spec.get("count", 1)
        rng = ""
        if "min" in spec and "max" in spec:
            rng = f" {_fmt(spec['min'])} to {_fmt(spec['max'])}"
        elif "min" in spec:
            rng = f" at least {_fmt(spec['min'])}"
        elif "max" in spec:
            rng = f" at most {_fmt(spec['max'])}"
        kind = "whole number" if t == "int" else "number"
        return (f"{n} {kind}s" if n > 1 else f"a {kind}") + rng
    if t == "retired":
        return "no longer used"
    return t or "?"


# ---------------------------------------------------------------------------
# checking

def d_repeats(spec: Optional[dict]) -> bool:
    return bool(spec and spec.get("repeats"))


def check_text(fname: str, text: str, game: str, engine_source: Optional[str] = None) -> List[dict]:
    """Findings for one switch file: code, severity, message, line."""
    sp = specs(fname, game, engine_source)
    other = FILES[1] if fname == FILES[0] else FILES[0]
    sp_other = specs(other, game, engine_source)
    found: List[dict] = []
    seen: Dict[str, int] = {}

    def add(code, sev, msg, line):
        found.append({"code": "ex." + code, "severity": sev, "message": msg, "line": line})
    for e in read(text):
        k = e.key
        if k in seen and not d_repeats(sp.get(k)):
            add("switch_repeated", "warning", f"{k} is set again (first on line {seen[k]}); the engine takes the "
                "later line.", e.line)
        seen[k] = e.line
        d = sp.get(k)
        if d is None:
            if k in sp_other:
                add("switch_wrong_file", "error", f"{k} belongs in {other}; in {fname} the engine skips it, so it "
                    "has no effect.", e.line)
                continue
            near = difflib.get_close_matches(k, list(sp) + list(sp_other), n=1, cutoff=0.8)
            same = [x for x, dd in sp.items() if dd.get("sets") == k]
            hint = (f" The engine reads this setting as {same[0]}." if same
                    else f" Did you mean {near[0]}?" if near else "")
            add("switch_unknown", "warning", f"{k} is not a {fname} setting this engine reads; it skips the line "
                f"(system.log: unknown keyword).{hint}", e.line)
            continue
        if game not in d.get("games", ["m2ex", "rex"]):
            add("switch_other_game", "warning", f"{k} is read only by "
                f"{'REX' if d['games'] == ['rex'] else 'M2EX'}; this game skips it.", e.line)
            continue
        if d.get("patch"):
            add("switch_needs_patch", "note", f"{k} is read only by an engine built with Ian's {d['patch']} "
                "(17 Dec 2026); the engine at the catalogue's commit skips it.", e.line)
        if d.get("newer"):
            add("switch_newer", "note", f"{k} is read only by engine builds newer than the one TWEX's catalogue was "
                "made from; an older build skips the line.", e.line)
        if d.get("type") == "retired":
            add("switch_retired", "note", f"{k} is no longer used by the engine; the line can go.", e.line)
            continue
        ok, eff, why = effective(e.value, d)
        if not ok:
            add("switch_value", "error", f"{k} {e.value}: {why}. Takes {describe(d)}.", e.line)
        elif why:
            add("switch_value_changed", "warning", f"{k} {e.value}: {why}.", e.line)
        if d.get("doc_options_not_read") and e.value.split()[:1] and e.value.split()[0] in d["doc_options_not_read"]:
            add("switch_documented_not_read", "error", f"{k} {e.value}: the engine's own file mentions "
                f"{e.value.split()[0]!r}, but its parser only reads {', '.join(d['options'])}; it logs this and "
                "keeps the default.", e.line)
    return found


def values(text: str) -> Dict[str, Entry]:
    """The active value of each key (the last line wins, as in the engine)."""
    out: Dict[str, Entry] = {}
    for e in read(text):
        out[e.key] = e
    return out


# ---------------------------------------------------------------------------
# editing

def set_values(doc: TextDoc, fname: str, game: str, changes: Dict[str, Optional[str]],
               engine_source: Optional[str] = None, force: bool = False, comment_out: bool = True) -> List[str]:
    """Change doc in place: key -> new value, or None to switch the key off (commented out, or the line
    removed when comment_out is False). Values the engine wouldn't read are refused unless force.
    Returns what was done, one line per key."""
    sp = specs(fname, game, engine_source)
    said: List[str] = []
    for key, value in changes.items():
        d = sp.get(key)
        if d is None:
            right = [f for f in where(key, engine_source) if f != fname]
            if right:
                raise ValueError(f"{key} belongs in {right[0]}, not {fname}")
            near = difflib.get_close_matches(key, list(sp), n=3, cutoff=0.6)
            if not force:
                raise ValueError(f"{fname} has no setting {key!r}" + (f"; did you mean {', '.join(near)}?" if near else ""))
        elif game not in d.get("games", ["m2ex", "rex"]) and not force:
            raise ValueError(f"{key} is not read by this game")
        if value is not None and d is not None and not force:
            value = str(value).strip()
            if d.get("type") == "bool" and "on_words" not in d and value.lower() in ("yes", "on", "1", "no", "off", "0"):
                value = "true" if value.lower() in ("yes", "on", "1") else "false"
            ok, _eff, why = effective(value, d)
            if not ok:
                raise ValueError(f"{key} {value}: {why}. It takes {describe(d)}.")
            if why:
                said.append(f"{key}: {why}")
        entries = [e for e in read(doc.text, set(sp) | {key}) if e.key == key]
        active = [e for e in entries if e.active]
        if value is None:
            if not active:
                said.append(f"{key} was not set")
                continue
            for e in reversed(active):
                if comment_out:
                    doc.set(e.line - 1, ";" + doc.lines[e.line - 1])
                else:
                    doc.delete(e.line - 1, e.line)
            said.append(f"{key} off ({'commented out' if comment_out else 'removed'}); the engine uses its default")
            continue
        if active:
            e = active[-1]
            raw = doc.lines[e.line - 1]
            m = _LINE.match(raw)
            if m:
                new = f"{m.group(1)}{key}{m.group(3)}{value}" + (f"{m.group(5) or ' '}{m.group(6)}" if m.group(6) else "")
            else:
                new = f"{key} {value}"
            doc.set(e.line - 1, new)
            for extra in active[:-1]:              # earlier copies the engine overrides anyway
                doc.set(extra.line - 1, ";" + doc.lines[extra.line - 1])
            said.append(f"{key} {e.value} -> {value}")
        elif entries:
            e = entries[-1]
            raw = doc.lines[e.line - 1]
            m = _COMMENTED.match(raw)
            lead = re.match(r"^\s*", raw).group(0)
            gap = m.group(3) if m else " "
            doc.set(e.line - 1, f"{lead}{key}{gap}{value}")
            said.append(f"{key} set to {value} (was commented out on line {e.line})")
        else:
            add = [f"{key} {value}"]
            if doc.lines and doc.lines[-1].strip():
                add.insert(0, "")
            doc.append(add)
            said.append(f"{key} added: {value}")
    return said


def new_file_text(fname: str, game: str, engine_source: Optional[str] = None) -> str:
    """A starting file: a heading and the engine's shipped value for each key, commented out."""
    sp = specs(fname, game, engine_source)
    lines = [f"; {fname}", "; Started by TWEX. Lines starting with ';' are off; the engine then uses its default.",
             "; Remove the ';' to set a value. See 'twex ex switches' for what each key takes.", ""]
    by_group: Dict[str, List[str]] = {}
    for k, d in sorted(sp.items()):
        if game not in d.get("games", []) or d.get("type") in ("retired", None) or d.get("patch") or d.get("newer"):
            continue
        by_group.setdefault(_GROUP_OF.get(k, "Other"), []).append(k)
    for g in list(GROUPS) + ["Other"]:
        ks = by_group.get(g)
        if not ks:
            continue
        lines.append(f"; ---- {g}")
        for k in ks:
            d = sp[k]
            shipped = (d.get("shipped") or {}).get(game)
            lines.append(f";{k} {shipped if shipped else default_of(d) or ''}".rstrip())
            lines.append(f";   takes {describe(d)}")
        lines.append("")
    return "\r\n".join(lines) + "\r\n"


def group_of(key: str) -> str:
    return _GROUP_OF.get(key, "Other")
