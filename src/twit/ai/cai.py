"""The campaign AI database: descr_campaign_ai_db_ex.xml (M2EX).

Reading gives each faction_ai_label as plain data: its defend and invasion
decision lists, each decision a dict of min_entry, max_entry and
faction_attitude fields plus the note written in it. That same plain form
is what a CAI profile file holds, so a label can go out of one mod and into
another unchanged.

Writing changes only what it must: a global's value in place; a label that
is added, replaced or removed as a whole block, laid out like the rest of
the file; every other label, comment and byte stays as it was.

Written for this project from the engine source (see schema.py).
"""
from __future__ import annotations

from dataclasses import dataclass, field
import copy
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from ..formats import xmlspan
from ..formats.xmlspan import Element, Patch
from . import schema

FILE_M2EX = "descr_campaign_ai_db_ex.xml"
FILE_RETAIL = "descr_campaign_ai_db.xml"
PARTS = ("min_entry", "max_entry", "faction_attitude")
LISTS = ("defend", "invasion")          # the order the engine runs them in each turn
LIST_TAG = {"defend": "defend_decisions", "invasion": "invasion_decisions"}


@dataclass
class Decision:
    list: str
    index: int
    min: Dict[str, str] = field(default_factory=dict)
    max: Dict[str, str] = field(default_factory=dict)
    attitude: Dict[str, str] = field(default_factory=dict)
    note: str = ""
    line: int = 0
    stray: List[str] = field(default_factory=list)      # child tags the engine doesn't read
    repeats: List[str] = field(default_factory=list)    # parts given twice (the engine reads the first)

    def as_dict(self) -> dict:
        d = {"min": dict(self.min), "max": dict(self.max), "attitude": dict(self.attitude)}
        if self.note:
            d["note"] = self.note
        return d

    @property
    def continues(self) -> bool:
        return self.attitude.get("continue", "").strip().lower() == "true"


@dataclass
class Label:
    name: str
    line: int = 0
    defend: List[Decision] = field(default_factory=list)
    invasion: List[Decision] = field(default_factory=list)
    missing_lists: List[str] = field(default_factory=list)
    stray: List[str] = field(default_factory=list)
    el: Optional[Element] = field(default=None, repr=False)

    def decisions(self, which: str) -> List[Decision]:
        return self.defend if which == "defend" else self.invasion

    def as_dict(self) -> dict:
        return {"name": self.name, "defend": [d.as_dict() for d in self.defend],
                "invasion": [d.as_dict() for d in self.invasion]}

    def referenced_factions(self) -> List[str]:
        out = []
        for d in self.defend + self.invasion:
            for part in (d.min, d.max):
                f = part.get("target_faction")
                if f and f not in out:
                    out.append(f)
        return out


@dataclass
class Global:
    name: str
    value: str
    kind_attr: str
    line: int
    el: Element = field(repr=False, default=None)


@dataclass
class CaiDb:
    src: str
    doc: xmlspan.Document
    globals: Dict[str, Global] = field(default_factory=dict)
    labels: List[Label] = field(default_factory=list)
    stray: List[Tuple[str, int]] = field(default_factory=list)      # root children the engine doesn't read
    path: Optional[Path] = None

    def label(self, name: str) -> Optional[Label]:
        for lb in self.labels:
            if lb.name == name:
                return lb
        return None

    def names(self) -> List[str]:
        return [lb.name for lb in self.labels]

    def global_value(self, name: str):
        """A global as the engine ends up with it (its default when the file leaves it out)."""
        kind, default, _ = schema.GLOBALS[name]
        g = self.globals.get(name)
        if g is None:
            return default
        if kind == "bool":
            return g.value.strip().lower() == "true"
        return schema.atoi(g.value) if kind == "int" else schema.atof(g.value)


def _note(el: Element) -> str:
    for c in el.children:
        if isinstance(c, xmlspan.Comment):
            return " ".join(c.text.split())
    return ""


def read_text(src: str, path=None) -> CaiDb:
    doc = xmlspan.read(src)
    db = CaiDb(src, doc, path=Path(path) if path else None)
    for el in doc.root.elements:
        if el.tag in schema.GLOBALS:
            kind = schema.GLOBALS[el.tag][0]
            a = el.attr(kind)
            if el.tag not in db.globals:        # TinyXML's lookup finds the first
                db.globals[el.tag] = Global(el.tag, a.value if a else "", kind, el.line, el)
        elif el.tag == "faction_ai_label":
            lb = Label(el.get("name", ""), el.line, el=el)
            for which in LISTS:
                lst = el.find(LIST_TAG[which])
                if lst is None:
                    lb.missing_lists.append(which)
                    continue
                for i, de in enumerate(lst.findall("decision_entry")):
                    d = Decision(which, i, line=de.line, note=_note(de))
                    for part, store in zip(PARTS, (d.min, d.max, d.attitude)):
                        found = de.findall(part)
                        if found:
                            store.update({a.name: a.value for a in found[0].attrs})
                            if len(found) > 1:
                                d.repeats.append(part)
                    d.stray = [c.tag for c in de.elements if c.tag not in PARTS]
                    lb.decisions(which).append(d)
            lb.stray = [c.tag for c in el.elements if c.tag not in LIST_TAG.values()]
            db.labels.append(lb)
        else:
            db.stray.append((el.tag, el.line))
    return db


def read(path) -> CaiDb:
    return read_text(Path(path).read_bytes().decode("latin-1"), path)


def encode(text: str) -> bytes:
    return text.encode("latin-1", errors="replace")


# -- writing ----------------------------------------------------------------------
def _attrs(d: Dict[str, str]) -> str:
    return " ".join(f'{k}="{xmlspan.escape(str(v))}"' for k, v in d.items())


def label_xml(label: dict, nl: str = "\r\n", indent: str = "\t", step: str = "\t") -> str:
    """A whole <faction_ai_label> block from its plain form, laid out as CA's file is."""
    i1, i2, i3, i4 = indent, indent + step, indent + step * 2, indent + step * 3
    out = [f'{i1}<faction_ai_label name="{xmlspan.escape(label["name"])}">', ""]
    for which in LISTS:
        out.append(f"{i2}<{LIST_TAG[which]}>")
        for d in label.get(which, []):
            out.append(f"{i3}<decision_entry>")
            if d.get("note"):
                note = str(d["note"]).replace("--", "- -")
                out.append(f"{i4}<!-- {note} -->")
            for part, key in zip(PARTS, ("min", "max", "attitude")):
                vals = d.get(key) or {}
                if vals:
                    out.append(f"{i4}<{part}\t{_attrs(vals)}/>")
            out.append(f"{i3}</decision_entry>")
        out.append(f"{i2}</{LIST_TAG[which]}>")
        out.append("")
    out.append(f"{i1}</faction_ai_label>")
    return nl.join(out)


def _block_span(src: str, el: Element) -> Tuple[int, int]:
    """The element's whole lines: from the start of its line to its end of line."""
    s = src.rfind("\n", 0, el.start) + 1
    if src[s:el.start].strip():
        s = el.start
    e = src.find("\n", el.end)
    e = len(src) if e < 0 else e + 1
    if src[el.end:e].strip():
        e = el.end
    return s, e


def put_label(db: CaiDb, label: dict, replace: bool = True, after: Optional[str] = None) -> str:
    """The file's text with this label added (before </root>, or after another) or put in place of one."""
    _check_label_dict(label)
    nl = xmlspan.newline_of(db.src)
    old = db.label(label["name"])
    block = label_xml(label, nl)
    p = Patch(db.src)
    if old is not None:
        if not replace:
            raise ValueError(f"the file already has a label called {label['name']}")
        s, e = _block_span(db.src, old.el)
        p.replace(s, e, block + nl)
    else:
        anchor = db.label(after) if after else None
        if after and anchor is None:
            raise ValueError(f"no label called {after} to put it after")
        if anchor is not None:
            s, e = _block_span(db.src, anchor.el)
            p.insert(e, nl + block + nl)
        else:
            root = db.doc.root
            s = db.src.rfind("\n", 0, root.close_start) + 1
            if db.src[s:root.close_start].strip():
                s = root.close_start
            p.insert(s, block + nl + nl)
    return p.result()


def remove_label(db: CaiDb, name: str) -> str:
    lb = db.label(name)
    if lb is None:
        raise ValueError(f"no label called {name}")
    if name == "default":
        raise ValueError("the default label can't be removed: the engine needs it for every faction whose own "
                         "label is missing")
    p = Patch(db.src)
    s, e = _block_span(db.src, lb.el)
    p.replace(s, e, "")
    return p.result()


def set_global(db: CaiDb, name: str, value) -> str:
    if name not in schema.GLOBALS:
        raise ValueError(f"no global called {name}; the engine reads: {', '.join(schema.GLOBALS)}")
    kind = schema.GLOBALS[name][0]
    text = _value_text(kind, value)
    p = Patch(db.src)
    g = db.globals.get(name)
    if g is not None:
        xmlspan.set_attr(p, g.el, kind, text)
    else:
        nl = xmlspan.newline_of(db.src)
        first = next((lb for lb in db.labels), None)
        where = _block_span(db.src, first.el)[0] if first else db.doc.root.close_start
        p.insert(where, f'\t<{name} {kind}="{text}"/>{nl}{nl}')
    return p.result()


def _value_text(kind: str, value) -> str:
    if kind == "bool":
        if isinstance(value, str):
            if value.lower() not in ("true", "false"):
                raise ValueError(f"{value!r} isn't true or false")
            return value.lower()
        return "true" if value else "false"
    if kind == "int":
        return str(int(float(value)))
    return _num(float(value))


def _num(f: float) -> str:
    s = f"{f:.4f}".rstrip("0")
    return s + "0" if s.endswith(".") else s


# -- plain-form labels: checking and changing ------------------------------------------------
def _check_label_dict(label: dict) -> None:
    if not isinstance(label, dict) or not label.get("name"):
        raise ValueError("a label needs a name")
    if not re.fullmatch(r"[A-Za-z0-9_\-]+", label["name"]):
        raise ValueError(f"{label['name']!r}: a label name is letters, digits, _ and - (descr_strat reads one word)")
    for which in LISTS:
        for n, d in enumerate(label.get(which, [])):
            for key, known in (("min", schema.FIELDS), ("max", schema.FIELDS), ("attitude", schema.ATTITUDE)):
                for k, v in (d.get(key) or {}).items():
                    if k not in known:
                        near = _near(k, known)
                        raise ValueError(f"{which} decision {n + 1}: the engine has no {key} field {k!r}"
                                         + (f" (did you mean {near}?)" if near else ""))
                    _check_value(k, v, schema.FIELDS[k][0] if key != "attitude" else schema.ATTITUDE[k][0],
                                 f"{which} decision {n + 1}, {key}")


def _check_value(name: str, value, kind: str, where: str) -> None:
    v = str(value)
    bad = None
    if kind == "bool" and v.lower() not in ("true", "false"):
        bad = "true or false"
    elif kind in ("int", "count") and not re.fullmatch(r"[+-]?\d+", v.strip()):
        bad = "a whole number"
    elif kind == "count" and v.strip().startswith("-"):
        bad = "0 or more (the engine reads a negative count as about four billion)"
    elif kind == "float" and not re.fullmatch(r"[+-]?(\d+\.?\d*|\.\d+)", v.strip()):
        bad = "a number"
    elif kind == "stance" and v not in schema.STANCES:
        bad = "one of " + ", ".join(schema.STANCES)
    elif kind == "difficulty" and v.lower() not in schema.DIFFICULTIES:
        bad = "one of " + ", ".join(schema.DIFFICULTIES)
    elif kind == "defend" and v.lower() not in schema.DEFENCE:
        bad = "one of " + ", ".join(schema.DEFENCE)
    elif kind == "invade" and v.lower() not in schema.INVASION:
        bad = "one of " + ", ".join(schema.INVASION)
    if bad:
        raise ValueError(f"{where}: {name}={v!r} should be {bad}")


def _near(word: str, known) -> str:
    import difflib
    m = difflib.get_close_matches(word, list(known), n=1, cutoff=0.75)
    return m[0] if m else ""


def label_dict(db_or_label, name: Optional[str] = None) -> dict:
    lb = db_or_label.label(name) if name is not None else db_or_label
    if lb is None:
        raise ValueError(f"no label called {name}")
    return lb.as_dict()


def edit_label(label: dict, ops: List[dict]) -> Tuple[dict, List[str]]:
    """Apply operations to a label's plain form. Returns the new form and what each did.

    ops: {"op": "add", "list": "invasion", "at": 0, "decision": {min, max, attitude, note}}
         {"op": "remove", "list": ..., "index": n}            (indexes count from 0)
         {"op": "move", "list": ..., "index": n, "to": m}
         {"op": "set", "list": ..., "index": n, "part": "min|max|attitude", "field": f, "value": v or null}
         {"op": "scale", "field": "invade_priority", "by": 1.25, "list": optional}
         {"op": "shift", "field": "invade_priority", "by": 100, "list": optional, "when": {part: {field: value}}}
         {"op": "target", "faction": f, "stance": "rival|friend|ignore|prey", "weight": n}
         {"op": "rename", "name": new}
    """
    lab = copy.deepcopy(label)
    said = []
    for n, op in enumerate(ops, 1):
        kind = op.get("op")
        which = op.get("list")
        if which is not None and which not in LISTS:
            raise ValueError(f"operation {n}: list is defend or invasion, not {which!r}")
        if kind == "add":
            lst = lab.setdefault(which or "invasion", [])
            at = int(op.get("at", len(lst)))
            lst.insert(at, _clean_decision(op.get("decision") or {}))
            said.append(f"added a {which or 'invasion'} decision at {at + 1}")
        elif kind == "remove":
            lst = lab[which]
            i = int(op["index"])
            lst.pop(i)
            said.append(f"removed {which} decision {i + 1}")
        elif kind == "move":
            lst = lab[which]
            d = lst.pop(int(op["index"]))
            lst.insert(int(op["to"]), d)
            said.append(f"moved {which} decision {int(op['index']) + 1} to {int(op['to']) + 1}")
        elif kind == "set":
            d = lab[which][int(op["index"])]
            part = {"min": "min", "max": "max", "attitude": "attitude", "min_entry": "min", "max_entry": "max",
                    "faction_attitude": "attitude"}[op["part"]]
            store = d.setdefault(part, {})
            if op.get("value") is None:
                store.pop(op["field"], None)
                said.append(f"{which} decision {int(op['index']) + 1}: removed {part} {op['field']}")
            else:
                store[op["field"]] = str(op["value"]).lower() if isinstance(op["value"], bool) else str(op["value"])
                said.append(f"{which} decision {int(op['index']) + 1}: {part} {op['field']}={store[op['field']]}")
        elif kind in ("scale", "shift"):
            fld = op.get("field", "invade_priority")
            if schema.ATTITUDE.get(fld, ("",))[0] != "int":
                raise ValueError(f"operation {n}: {fld} isn't a number in faction_attitude")
            count = 0
            for w in ([which] if which else LISTS):
                for d in lab.get(w, []):
                    if fld not in d.get("attitude", {}):
                        continue
                    if not _matches_when(d, op.get("when")):
                        continue
                    v = schema.atoi(d["attitude"][fld])
                    d["attitude"][fld] = str(int(round(v * float(op["by"]))) if kind == "scale"
                                             else v + int(op["by"]))
                    count += 1
            said.append(f"{kind}d {fld} by {op['by']} in {count} decisions")
        elif kind == "target":
            said.append(_target_rule(lab, op))
        elif kind == "rename":
            lab["name"] = op["name"]
            said.append(f"renamed to {op['name']}")
        else:
            raise ValueError(f"operation {n}: no operation called {kind!r}; see edit_label's list")
    _check_label_dict(lab)
    return lab, said


def _matches_when(d: dict, when: Optional[dict]) -> bool:
    for part, fields in (when or {}).items():
        for k, v in fields.items():
            if str(d.get(part, {}).get(k)) != str(v):
                return False
    return True


def _clean_decision(d: dict) -> dict:
    out = {k: {str(a): (str(b).lower() if isinstance(b, bool) else str(b)) for a, b in (d.get(k) or {}).items()}
           for k in ("min", "max", "attitude")}
    if d.get("note"):
        out["note"] = str(d["note"])
    return out


# What a per-faction rule adds. Each goes at the top of its list with continue="true", so the rest of the
# ladder still decides the defence and the invasion type; the rule only moves the numbers.
TARGET_RULES = {
    "rival": ("invasion", {"invade_priority": 1, "pts_desire": 1}, "a rival: more eager to invade, wants its land"),
    "prey": ("invasion", {"invade_priority": 2}, "a chosen target: much more eager to invade"),
    "friend": ("defend", {"pts_alliance": 1, "alliance_against": -1}, "a friend: wants an alliance, not one "
                                                                       "against it"),
    "ignore": ("invasion", {"invade_priority": -2}, "left alone: much less eager to invade"),
}


def _target_rule(lab: dict, op: dict) -> str:
    fac, kind = op.get("faction"), op.get("stance", "rival")
    if not fac or kind not in TARGET_RULES:
        raise ValueError(f"a target rule needs a faction and a stance: {', '.join(TARGET_RULES)}")
    weight = int(op.get("weight", 100))
    which, fields, what = TARGET_RULES[kind]
    note = f"TWIT target rule: {fac} is {what}"
    lst = lab.setdefault(which, [])
    lst[:] = [d for d in lst if not (d.get("note", "").startswith((f"TWIT target rule: {fac} is", f"TWEX target rule: {fac} is")))]
    att = {k: str(v * weight) for k, v in fields.items()}
    att["continue"] = "true"
    lst.insert(0, {"min": {"target_faction": fac}, "max": {"target_faction": fac}, "attitude": att, "note": note})
    return f"{fac}: {kind} ({', '.join(f'{k} {v}' for k, v in att.items() if k != 'continue')})"


def faction_order(sm_factions_text: Optional[str]) -> Dict[str, int]:
    """Factions by their position in descr_sm_factions.txt, which is how the engine numbers them."""
    out: Dict[str, int] = {}
    if not sm_factions_text:
        return out
    from ..formats import moddata
    for f in moddata.parse_sm_factions(sm_factions_text):     # both layouts, Rome Remastered's JSON too
        if f.name not in out:
            out[f.name] = len(out)
    return out


def religion_order(religions_text: Optional[str]) -> Dict[str, int]:
    """Religions by their position in descr_religions.txt."""
    out: Dict[str, int] = {}
    if not religions_text:
        return out
    m = re.search(r"\breligions\s*\{(.*?)\}", religions_text, re.S)
    body = m.group(1) if m else religions_text
    for line in body.splitlines():
        w = line.split(";")[0].split()
        if w and re.fullmatch(r"\w+", w[0]) and w[0] not in ("religions", "{", "}") and w[0] not in out:
            out[w[0]] = len(out)
    return out
