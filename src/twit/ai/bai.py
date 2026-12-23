"""The battle AI settings: config_ai_battle.xml (M2EX).

The engine reads this file one setting at a time by path
("gta/defend-line/formed-percentage") and falls back to its own default
when the path is missing or its text doesn't convert. That makes three
quiet failures a modder can't see in game, and read_settings() reports
each:

* a value that doesn't convert ("0.5f", "true" for a 1/0 switch, a
  trailing word): the default is used instead;
* a path the engine never reads (often a misspelt tag): it does nothing;
* a second element with the same tag: only the first is read.

Settings that depend on the difficulty are read under a child named for
it: very_easy, easy, medium, hard, very_hard, fair, extreme, hell. Files
written for the retail game have only the middle four, so on M2EX's added
difficulties those settings fall back to the engine's default.

REX has no battle AI settings file; its battle AI is in descr_formations_ai.txt
(formations.py) and the engine.

Written for this project from the engine source (engine_scan.py).
"""
from __future__ import annotations

from dataclasses import dataclass, field
import difflib
from pathlib import Path
import re
from typing import Dict, List, Optional

from ..formats import xmlspan
from ..formats.xmlspan import Element, Patch
from . import engine_scan
from .schema import DIFFICULTIES, RETAIL_DIFFICULTIES

FILE = "config_ai_battle.xml"


def settings_table(engine_source=None) -> Dict[str, dict]:
    """Path -> {type, default, read_in}: the shipped table, or a fresh scan of an engine checkout."""
    return engine_scan.scan(engine_source) if engine_source else engine_scan.shipped()["settings"]


@dataclass
class Setting:
    path: str
    text: str
    line: int
    el: Element = field(repr=False, default=None)
    comment: str = ""


@dataclass
class BaiFile:
    src: str
    doc: xmlspan.Document
    leaves: Dict[str, Setting] = field(default_factory=dict)       # first element for each path
    repeats: List[Setting] = field(default_factory=list)
    path: Optional[Path] = None

    def element(self, path: str) -> Optional[Element]:
        """The element the engine would read for a path (first child of each name, as TinyXML)."""
        el = self.doc.root
        for part in [p for p in path.split("/") if p]:
            el = el.find(part)
            if el is None:
                return None
        return el


def _comment_before(el: Element) -> str:
    par = el.parent
    if par is None:
        return ""
    sibs = par.children
    i = sibs.index(el)
    j = i - 1
    while j >= 0 and isinstance(sibs[j], xmlspan.Text) and not sibs[j].raw.strip():
        j -= 1
    if j >= 0 and isinstance(sibs[j], xmlspan.Comment):
        return " ".join(sibs[j].text.split())
    return ""


def read_text(src: str, path=None) -> BaiFile:
    doc = xmlspan.read(src)
    f = BaiFile(src, doc, path=Path(path) if path else None)
    for el in doc.root.iter():
        if el is doc.root or el.elements:
            continue
        p = el.path()
        s = Setting(p, el.text, el.line, el, _comment_before(el))
        if p in f.leaves or not _is_first(el):
            f.repeats.append(s)
        else:
            f.leaves[p] = s
    return f


def _is_first(el: Element) -> bool:
    e = el
    while e.parent is not None:
        if e.parent.find(e.tag) is not e:
            return False
        e = e.parent
    return True


def read(path) -> BaiFile:
    return read_text(Path(path).read_bytes().decode("latin-1"), path)


def converts(kind: str, text: str) -> bool:
    """Whether the engine's stream conversion takes this text whole (else it uses the default)."""
    t = text.strip()
    if kind == "bool":
        return t in ("0", "1")
    if kind == "int":
        return re.fullmatch(r"[+-]?\d+", t) is not None
    if kind == "float":
        return re.fullmatch(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?", t) is not None
    return True


def value_of(kind: str, text: str):
    t = text.strip()
    if kind == "bool":
        return t == "1"
    if kind == "int":
        return int(t)
    if kind == "float":
        return float(t)
    return t


def _hint(p: str, table: Dict[str, dict]) -> dict:
    """A likely meaning for a path the engine doesn't read: a group it reads per difficulty, or a near
    spelling of a setting beside it."""
    kids = [k for k in table if k.startswith(p + "/")]
    if kids and all(k.rsplit("/", 1)[-1] in DIFFICULTIES for k in kids):
        return {"read_as": f"{p}/<difficulty>: the engine reads one value per difficulty under it"}
    parent, _, last = p.rpartition("/")
    siblings = [k.rpartition("/")[2] for k in table if k.rpartition("/")[0] == parent]
    near = difflib.get_close_matches(last, siblings, n=1, cutoff=0.88)
    return {"did_you_mean": f"{parent}/{near[0]}" if parent else near[0]} if near else {}


def report(f: BaiFile, table: Dict[str, dict]) -> dict:
    """Every setting the engine reads: the value it ends up with, and where that comes from."""
    rows, problems = [], []
    for p, spec in table.items():
        s = f.leaves.get(p)
        if s is None:
            rows.append({"path": p, "type": spec["type"], "value": spec["default"], "from": "engine default"})
        elif not converts(spec["type"], s.text):
            rows.append({"path": p, "type": spec["type"], "value": spec["default"], "from": "engine default",
                         "file_text": s.text, "line": s.line})
            problems.append({"path": p, "line": s.line, "problem": f"{s.text!r} doesn't convert to {spec['type']}"
                             + (" (write 1 or 0)" if spec["type"] == "bool" else "")
                             + f"; the engine uses its default {spec['default']!r}"})
        else:
            rows.append({"path": p, "type": spec["type"], "value": value_of(spec["type"], s.text), "from": "file",
                         "line": s.line, **({"note": s.comment} if s.comment else {})})
    unread = []
    for p, s in f.leaves.items():
        if p not in table:
            unread.append({"path": p, "line": s.line, **_hint(p, table)})
    missing_difficulty = {}
    for p in table:
        last = p.rsplit("/", 1)[-1]
        if last in DIFFICULTIES:
            base = p.rsplit("/", 1)[0]
            if any(f"{base}/{d}" in f.leaves for d in DIFFICULTIES) and p not in f.leaves:
                missing_difficulty.setdefault(base, []).append(last)
    return {"settings": rows, "problems": problems, "unread": unread,
            "repeated": [{"path": s.path, "line": s.line} for s in f.repeats],
            "missing_difficulties": missing_difficulty,
            "after_root": [e.tag for e in f.doc.extra]}


# -- writing ----------------------------------------------------------------------
def _text_for(kind: str, value) -> str:
    if kind == "bool":
        if isinstance(value, str):
            v = value.strip().lower()
            if v not in ("1", "0", "true", "false"):
                raise ValueError(f"{value!r} isn't a switch (1/0, true/false)")
            return "1" if v in ("1", "true") else "0"
        return "1" if value else "0"
    if kind == "int":
        f = float(value)
        if f != int(f):
            raise ValueError(f"{value!r} isn't a whole number")
        return str(int(f))
    if kind == "float":
        s = f"{float(value):.4f}".rstrip("0")
        return s + "0" if s.endswith(".") else s
    v = str(value).strip()
    if not re.fullmatch(r"[A-Za-z0-9_\-]+", v):
        raise ValueError(f"{value!r} isn't one word")
    return v


def set_values(f: BaiFile, values: Dict[str, object], table: Dict[str, dict], allow_unread: bool = False):
    """The file's text with these settings set (None: take the element out, so the engine default applies).
    Missing elements are created under the nearest existing parent."""
    p = Patch(f.src)
    nl = xmlspan.newline_of(f.src)
    said = []
    pending: Dict[int, tuple] = {}
    for path, value in values.items():
        path = path.strip("/")
        spec = table.get(path)
        if spec is None and not allow_unread:
            near = difflib.get_close_matches(path, list(table), n=1, cutoff=0.8)
            raise ValueError(f"the engine doesn't read {path!r}" + (f" (did you mean {near[0]}?)" if near else "")
                             + "; pass allow_unread to write it anyway")
        kind = spec["type"] if spec else "text"
        el = f.element(path)
        if value is None:
            if el is not None:
                s, e = _line_span(f.src, el)
                p.replace(s, e, "")
                said.append(f"{path}: removed (engine default {spec['default'] if spec else '?'})")
            continue
        text = _text_for("text" if kind in ("formation", "purpose") else kind, value)
        if el is not None:
            if el.elements:
                raise ValueError(f"{path} is a group of settings, not one setting")
            xmlspan.set_text(p, el, text)
            said.append(f"{path} = {text}" + (f" (was {el.text})" if el.text != text else ""))
            continue
        # find the deepest existing parent
        parts = path.split("/")
        k = len(parts) - 1
        parent = f.element("/".join(parts[:k])) if k else f.doc.root
        while parent is None and k > 0:
            k -= 1
            parent = f.element("/".join(parts[:k])) if k else f.doc.root
        indent = _child_indent(f.src, parent)
        step = _step(f.src)
        lines, depth = [], 0
        for name in parts[k:-1]:
            lines.append(f"{indent}{step * depth}<{name}>")
            depth += 1
        lines.append(f"{indent}{step * depth}<{parts[-1]}>{text}</{parts[-1]}>")
        for name in reversed(parts[k:-1]):
            depth -= 1
            lines.append(f"{indent}{step * depth}</{name}>")
        if parent.self_closing:
            raise ValueError(f"{parent.path()} is written <{parent.tag}/>; give it an end tag first")
        if not parent.elements and f.src[parent.open_end:parent.close_start].strip():
            # a single value where the engine reads one per difficulty (or another group): the old value goes,
            # and the new children take its place (0.8.1; before, the old text stayed beside them)
            pending.setdefault(id(parent), (parent, []))[1].extend(lines)
            said.append(f"{path} = {text} (new, in place of the single value {parent.text!r})")
            continue
        at = f.src.rfind("\n", 0, parent.close_start) + 1
        if f.src[at:parent.close_start].strip():
            at = parent.close_start
            p.insert(at, nl + nl.join(lines) + nl + _indent_of_line(f.src, parent.start))
        else:
            p.insert(at, nl.join(lines) + nl)
        said.append(f"{path} = {text} (new)")
    for parent, lines in pending.values():
        p.replace(parent.open_end, parent.close_start, nl + nl.join(lines) + nl + _indent_of_line(f.src, parent.start))
    return p.result(), said


def _line_span(src: str, el: Element):
    s = src.rfind("\n", 0, el.start) + 1
    if src[s:el.start].strip():
        s = el.start
    e = src.find("\n", el.end)
    e = len(src) if e < 0 else e + 1
    if src[el.end:e].strip():
        e = el.end
    return s, e


def _indent_of_line(src: str, pos: int) -> str:
    s = src.rfind("\n", 0, pos) + 1
    m = re.match(r"[ \t]*", src[s:])
    return m.group(0)


def _step(src: str) -> str:
    m = re.search(r"\n([ \t]+)<", src)
    return m.group(1) if m else "    "


def _child_indent(src: str, parent: Element) -> str:
    for c in parent.elements:
        return _indent_of_line(src, c.start)
    return _indent_of_line(src, parent.start) + _step(src)


def fill_difficulties(f: BaiFile, table: Dict[str, dict], from_level: str = "very_hard",
                      scale: Optional[Dict[str, float]] = None) -> Dict[str, object]:
    """Values for the difficulty children a file lacks, copied from one it has (very_hard by default),
    optionally scaled per difficulty for numbers. Returns path -> value for set_values."""
    out: Dict[str, object] = {}
    bases = sorted({p.rsplit("/", 1)[0] for p in table if p.rsplit("/", 1)[-1] in DIFFICULTIES})
    for base in bases:
        src = f.leaves.get(f"{base}/{from_level}")
        if src is None:
            continue
        kind = table[f"{base}/{from_level}"]["type"]
        kind = "text" if kind in ("formation", "purpose") else kind
        if not converts(kind, src.text):
            continue
        for d in DIFFICULTIES:
            if f"{base}/{d}" in f.leaves:
                continue
            v = value_of(kind, src.text)
            if scale and d in scale and kind in ("float", "int"):
                v = v * scale[d]
                v = int(round(v)) if kind == "int" else round(v, 3)
            out[f"{base}/{d}"] = v
    return out


def formation_refs(f: BaiFile, table: Dict[str, dict]) -> List[dict]:
    """The formation names (type formation: must be in descr_formations_ai.txt) and formation purposes
    (type purpose) the settings use, with the engine's default where the file gives none."""
    out = []
    for p, spec in table.items():
        if spec["type"] in ("formation", "purpose"):
            s = f.leaves.get(p)
            name = s.text if s else spec["default"]
            out.append({"path": p, "kind": spec["type"], "value": name, "line": s.line if s else None,
                        "from": "file" if s else "engine default", "required": bool(spec.get("required"))})
    return out


def retail_only(table: Dict[str, dict]) -> List[str]:
    return [d for d in DIFFICULTIES if d not in RETAIL_DIFFICULTIES]
