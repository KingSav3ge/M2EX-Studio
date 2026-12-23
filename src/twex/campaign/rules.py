"""The campaign rules of M2EX: descr_campaign_db.xml, every setting with what it does, its type and its range.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX; no code, text or layout of RMCE is used.

A setting is one element with one attribute, named for its type:

    <family_tree>
        <max_age uint="100"/>

The engine looks for each setting in one section and under one type. A
setting it can't find keeps the engine's default; a number outside the range
is moved to the nearest end. So the common mistakes do nothing at all, and
survey() points them out: a setting in the wrong section, under the wrong
type, twice, or one the engine never reads.

data/campaign_rules.json holds the settings. Its explanations are TWEX's own;
"unknown" means nobody has worked it out yet. REX has no such file: its
settings are in descr_ex.txt (twex ex switches).
"""
from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple

from ..formats import xmlspan as xs

FILE = "descr_campaign_db.xml"
TYPES = ("uint", "int", "float", "bool", "string")
KEYED = {"building_assault_damage"}                 # rows keyed by a building's name


@lru_cache(maxsize=1)
def catalogue() -> List[dict]:
    return json.loads((Path(__file__).parent / "data" / "campaign_rules.json").read_text("utf-8"))["settings"]


def by_name() -> Dict[Tuple[str, str], dict]:
    return {(s["section"], s["name"]): s for s in catalogue()}


def limits_of(s: dict, value_of) -> Tuple[Optional[float], Optional[float]]:
    """A setting's range as numbers; some are another setting's value."""
    def n(v):
        return value_of(v) if isinstance(v, str) else v
    return n(s.get("min")), n(s.get("max"))


def range_text(s: dict) -> str:
    if s["type"] == "bool":
        return "true or false"
    if "words" in s:
        return ", ".join(s["words"])
    lo, hi = s.get("min"), s.get("max")
    if lo is None and hi is None:
        return "no limit"
    if hi is None:
        return f"{lo} or more"
    return f"{hi} or less" if lo is None else f"{lo} to {hi}"


def parse(s: dict, text) -> object:
    """The value the engine takes from this text; ValueError when the text isn't of the setting's type."""
    t = str(text).strip()
    if isinstance(text, bool):
        t = "true" if text else "false"
    if s["type"] == "bool":
        if t.lower() not in ("true", "false"):
            raise ValueError(f"{s['name']} is true or false, not {t!r}")
        return t.lower() == "true"
    if s["type"] == "string":
        if t not in s.get("words", [t]):
            raise ValueError(f"{s['name']} is one of {', '.join(s['words'])}, not {t!r}")
        return t
    if not re.fullmatch(r"[+-]?\d+" if s["type"] != "float" else r"[+-]?(\d+\.?\d*|\.\d+)f?", t):
        raise ValueError(f"{s['name']} is a {'whole ' if s['type'] != 'float' else ''}number, not {t!r}")
    n = float(t.rstrip("f")) if s["type"] == "float" else int(t)
    if s["type"] == "uint" and n < 0:
        raise ValueError(f"{s['name']} can't be below 0")
    return n


def _show(s: dict, v) -> str:
    return ("true" if v else "false") if s["type"] == "bool" else str(v)


class Rules:
    def __init__(self, src: str):
        self.read(src)

    def read(self, src: str) -> None:
        self.src = src
        self.doc = xs.read(src)
        self.sections: Dict[str, xs.Element] = {}
        for e in self.doc.root.elements:
            self.sections.setdefault(e.tag, e)

    def element(self, section: str, name: str) -> Optional[xs.Element]:
        sec = self.sections.get(section)
        return sec.find(name) if sec else None

    def value(self, s: dict):
        """(the value the engine uses, where it comes from: file, or default with the reason)"""
        e = self.element(s["section"], s["name"])
        if e is None:
            return s["default"], "not in the file"
        raw = e.get(s["type"])
        if raw is None:
            return s["default"], f"no {s['type']}= on the line"
        try:
            return parse(s, raw), "file"
        except ValueError:
            return s["default"], "not a value the engine can read"

    def value_named(self, name: str):
        s = next(x for x in catalogue() if x["name"] == name)
        return self.value(s)[0]

    def rows(self, section: Optional[str] = None) -> List[dict]:
        out = []
        for s in catalogue():
            if section and s["section"] != section:
                continue
            v, src = self.value(s)
            e = self.element(s["section"], s["name"])
            row = {"section": s["section"], "name": s["name"], "type": s["type"], "value": v, "from": src,
                   "default": s["default"], "range": range_text(s), "help": s["help"]}
            if e is not None:
                row["line"] = e.line
            out.append(row)
        return out

    def findings(self) -> List[dict]:
        out: List[dict] = []
        known = by_name()
        home: Dict[str, List[str]] = {}
        for sec, name in known:
            home.setdefault(name, []).append(sec)

        def add(code, sev, msg, line):
            out.append({"code": code, "severity": sev, "message": msg, "line": line})
        seen_sec = set()
        sections = {s["section"] for s in catalogue()}
        for sec in self.doc.root.elements:
            if sec.tag not in sections:
                add("rules.unknown_section", "warning", f"The engine has no section <{sec.tag}>.", sec.line)
                continue
            if sec.tag in seen_sec:
                add("rules.section_twice", "warning", f"A second <{sec.tag}>: the engine reads the first.", sec.line)
                continue
            seen_sec.add(sec.tag)
            seen = set()
            for t in sec.text_nodes:
                add("rules.stray_text", "info", f"Stray text {t.raw.strip()[:20]!r} in <{sec.tag}>; the engine passes "
                    "over it.", self.doc.line_of(t.start + len(t.raw) - len(t.raw.lstrip())))
            for e in sec.elements:
                s = known.get((sec.tag, e.tag))
                if s is None:
                    if e.tag in KEYED:
                        add("rules.not_read", "info", f"{e.tag} is not read by the engine.", e.line)
                    elif e.tag in home:
                        add("rules.wrong_section", "warning", f"{e.tag} does nothing in <{sec.tag}>: the engine reads "
                            f"it in <{home[e.tag][0]}>.", e.line)
                    else:
                        add("rules.not_read", "warning", f"The engine never reads {e.tag}.", e.line)
                    continue
                if e.tag in seen:
                    add("rules.twice", "warning", f"{e.tag} is given twice; the engine reads the first.", e.line)
                    continue
                seen.add(e.tag)
                raw = e.get(s["type"])
                if raw is None:
                    has = next((a.name for a in e.attrs if a.name in TYPES), None)
                    add("rules.wrong_type", "warning", f"{e.tag} is written as {has or 'nothing'} but the engine wants "
                        f"{s['type']}, so it uses its default, {_show(s, s['default'])}.", e.line)
                    continue
                try:
                    v = parse(s, raw)
                except ValueError as err:
                    add("rules.bad_value", "error", f"{err}.", e.line)
                    continue
                lo, hi = limits_of(s, self.value_named)
                if (lo is not None and v < lo) or (hi is not None and v > hi):
                    add("rules.out_of_range", "warning", f"{e.tag} is {raw.strip()}, outside {range_text(s)}; the "
                        f"engine uses {lo if lo is not None and v < lo else hi}.", e.line)
        for a, b in (("min_bribe_chance", "max_bribe_chance"), ("min_revolt_chance", "max_revolt_chance"),
                     ("min_adoption_age", "max_adoption_age"), ("age_difference_min", "age_difference_max"),
                     ("min_capture_percent", "max_capture_percent")):
            if self.value_named(a) > self.value_named(b):
                s = next(x for x in catalogue() if x["name"] == a)
                e = self.element(s["section"], a)
                add("rules.crossed", "warning", f"{a} is above {b}.", e.line if e else self.doc.root.line)
        return out

    def set(self, section: str, name: str, value) -> str:
        """Set one setting; None puts the engine's default. Only its own characters change."""
        s = by_name().get((section, name))
        if s is None:
            where = [x["section"] for x in catalogue() if x["name"] == name]
            raise ValueError(f"no setting {name} in {section}" + (f"; it belongs in {where[0]}" if where else ""))
        text = _show(s, s["default"]) if value is None else (
            ("true" if value else "false") if isinstance(value, bool) else str(value).strip())
        v = parse(s, text)
        lo, hi = limits_of(s, self.value_named)
        if (lo is not None and v < lo) or (hi is not None and v > hi):
            raise ValueError(f"{name} is {range_text(s)}, not {text}")
        if s["type"] == "bool":
            text = text.lower()
        was = _show(s, self.value(s)[0])
        p = xs.Patch(self.src)
        e = self.element(section, name)
        nl = xs.newline_of(self.src)
        if e is not None:
            wrong = [a for a in e.attrs if a.name in TYPES and a.name != s["type"]]
            if e.attr(s["type"]) is None and len(wrong) == 1:         # the right value under the wrong type
                p.replace(wrong[0].start, wrong[0].start + len(wrong[0].name), s["type"])
                p.replace(wrong[0].vstart, wrong[0].vend, xs.escape(text))
            else:
                xs.set_attr(p, e, s["type"], text)
        else:
            new = f'<{name} {s["type"]}="{xs.escape(text)}"/>'
            sec = self.sections.get(section)
            root = self.doc.root
            if sec is None:
                pad = root.elements[0].indent(self.src) if root.elements else "\t"
                at = self.src.rfind("\n", 0, root.close_start) + 1
                if root.self_closing or self.src[at:root.close_start].strip():
                    raise ValueError("the file's root element has an unusual layout; add the section by hand first")
                p.insert(at, f"{pad}<{section}>{nl}{pad}{pad}{new}{nl}{pad}</{section}>{nl}")
            elif sec.self_closing:
                pad = sec.indent(self.src)
                p.replace(sec.start, sec.end, f"<{section}>{nl}{pad}\t{new}{nl}{pad}</{section}>")
            else:
                pad = sec.elements[-1].indent(self.src) if sec.elements else sec.indent(self.src) + "\t"
                at = self.src.rfind("\n", 0, sec.close_start) + 1
                if self.src[at:sec.close_start].strip():
                    at, new = sec.close_start, new                    # all on one line: no layout to keep
                    p.insert(at, new)
                else:
                    p.insert(at, f"{pad}{new}{nl}")
        self.read(p.result())
        return f"{section}/{name}: {was} -> {text}"
