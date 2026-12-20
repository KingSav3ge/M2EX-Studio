"""The engines' Squirrel API, searchable.

Reads an api.d.nut: the declarations the engine writes of its own scripting
interface (M2EX.exe --generate-script-docs / REX.exe -generate-script-docs).
Classes with their properties (type, read-only or read/write) and functions
(parameters, return type), and the ::Enum tables.

The copy shipped here is the one published in squirrel-api-documentation by
Warrior_Queen (https://github.com/unlimited-fun-ship-it/squirrel-api-documentation),
unchanged, in src/twex/vendor/data. A newer one - docs/scripting/generated/m2
or /rtw in the engine source - can be named with api_file; the two ports'
files differ, and that folder is the one to trust for a given build.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
import os
import re
from typing import Dict, List, Optional

from ..games import GAMES

DEFAULT_API = Path(__file__).resolve().parents[1] / "vendor" / "data" / "api.d.nut"
M2_ONLY = "Medieval II only"


@dataclass
class Member:
    owner: str
    name: str
    kind: str                     # property, function, enum
    doc: str = ""
    type: str = ""                # a property's type, or a function's return type
    access: str = ""              # read-only / read/write, for properties
    params: List[str] = field(default_factory=list)
    line: int = 0

    @property
    def m2_only(self) -> bool:
        return M2_ONLY in self.doc

    def as_dict(self) -> dict:
        d = {"owner": self.owner, "name": self.name, "kind": self.kind, "doc": self.doc, "line": self.line}
        if self.type:
            d["type"] = self.type
        if self.access:
            d["access"] = self.access
        if self.kind == "function":
            d["params"] = self.params
            d["signature"] = f"{self.owner}.{self.name}({', '.join(p.split(' : ')[0] for p in self.params)})"
        if self.m2_only:
            d["m2ex_only"] = True
        return d


@dataclass
class ApiClass:
    name: str
    doc: str = ""
    line: int = 0
    members: Dict[str, Member] = field(default_factory=dict)


_PROP = re.compile(r"^(\S.*?)\s+\((read-only|read/write|write-only)\)\s*-\s*(.*)$")


def parse(text: str) -> Dict[str, ApiClass]:
    classes: Dict[str, ApiClass] = {}
    cur: Optional[ApiClass] = None
    comments: List[str] = []
    for n, raw in enumerate(text.splitlines(), 1):
        s = raw.strip()
        if s.startswith("//"):
            comments.append(s[2:].strip())
            continue
        m = re.match(r"class\s+(\w+)", s)
        e = re.match(r"::([\w.]+)\s*<-\s*\{", s)
        if m or e:
            name = m.group(1) if m else e.group(1)
            cur = classes.setdefault(name, ApiClass(name, " ".join(comments), n))
        elif s.startswith("}"):
            cur = None
        elif cur is not None and s:
            f = re.match(r"(?:static\s+)?function\s+(\w+)\s*\(([^)]*)\)", s)
            p = re.match(r"(\w+)\s*=\s*(.+?),?$", s)
            if f:
                mem = Member(cur.name, f.group(1), "function", line=n)
                doc = []
                for c in comments:
                    if c.startswith("@param"):
                        mem.params.append(c[6:].strip())
                    elif c.startswith("@return"):
                        mem.type = c[7:].strip()
                    else:
                        doc.append(c)
                mem.doc = " ".join(doc)
                cur.members[mem.name] = mem
            elif p:
                mem = Member(cur.name, p.group(1), "enum" if cur.name.startswith("Enum") else "property", line=n)
                joined = " ".join(comments)
                pm = _PROP.match(joined)
                if pm:
                    mem.type, mem.access, mem.doc = pm.group(1), pm.group(2), pm.group(3)
                else:
                    mem.doc = joined
                if mem.kind == "enum":
                    mem.type = p.group(2)
                cur.members[mem.name] = mem
        comments = []
    return classes


@lru_cache(maxsize=4)
def load(api_file: Optional[str] = None) -> Dict[str, ApiClass]:
    path = Path(api_file) if api_file else DEFAULT_API
    if not path.is_file():
        raise ValueError(f"no API file at {path}")
    return parse(path.read_text(encoding="utf-8", errors="replace"))


def resolve(name: Optional[str] = None, engine_source: Optional[str] = None) -> Optional[str]:
    """An API file from what a caller gave: a path; "shipped" (or nothing) for
    the file twex carries; or m2ex / rex for the file that engine generates
    in a source checkout (docs/scripting/generated/m2|rtw/api.d.nut), found
    through engine_source or the TWEX_ENGINE_SOURCE environment variable.
    Each engine generates its own file, and they differ."""
    if not name or name == "shipped":
        return None
    if name in GAMES:
        root = engine_source or os.environ.get("TWEX_ENGINE_SOURCE")
        if not root:
            raise ValueError(f"{name}: give the engine source folder (or set TWEX_ENGINE_SOURCE) to read its API file")
        path = Path(root) / "docs" / "scripting" / "generated" / GAMES[name].api_docs / "api.d.nut"
        if not path.is_file():
            raise ValueError(f"no API file at {path}")
        return str(path)
    return name


def diff(a: Optional[str] = None, b: Optional[str] = None, limit: int = 60) -> dict:
    """What two API files have that the other lacks: classes, and members by class."""
    one, two = load(a), load(b)

    def members(api):
        return {f"{c.name}.{m}" for c in api.values() for m in c.members}
    ma, mb = members(one), members(two)

    def side(names, classes):
        names = sorted(names)
        by_class: Dict[str, int] = {}
        for n in names:
            owner = n.rsplit(".", 1)[0]
            by_class[owner] = by_class.get(owner, 0) + 1
        return {"classes": sorted(classes), "members": len(names),
                "members_by_class": dict(sorted(by_class.items(), key=lambda kv: -kv[1])[:limit] if limit else by_class),
                "first_members": names[:limit] if limit else names}
    return {"a": str(a or DEFAULT_API), "b": str(b or DEFAULT_API),
            "a_totals": {"classes": len(one), "members": len(ma)}, "b_totals": {"classes": len(two), "members": len(mb)},
            "in_both": len(ma & mb), "same": ma == mb and set(one) == set(two),
            "only_in_a": side(ma - mb, set(one) - set(two)), "only_in_b": side(mb - ma, set(two) - set(one))}


def summary(api_file: Optional[str] = None) -> dict:
    api = load(api_file)
    members = [m for c in api.values() for m in c.members.values()]
    return {"file": str(api_file or DEFAULT_API), "classes": sum(not c.startswith("Enum") for c in api),
            "enums": sum(c.startswith("Enum.") for c in api),
            "functions": sum(m.kind == "function" for m in members),
            "properties": sum(m.kind == "property" for m in members),
            "m2ex_only_members": sum(m.m2_only for m in members),
            "class_names": sorted(c for c in api if not c.startswith("Enum"))}


def search(query: str = "", owner: str = "", game: str = "", kind: str = "", limit: int = 40,
           api_file: Optional[str] = None) -> dict:
    """Members whose name or description holds the query. owner names a class
    (or Enum.X); game rex leaves out what the file marks as Medieval II only."""
    api = load(api_file)
    q = query.lower()
    if owner and owner not in api:
        near = [c for c in api if owner.lower() in c.lower()]
        raise ValueError(f"no class {owner}" + (f"; did you mean {', '.join(near[:6])}?" if near else ""))
    hits = []
    for c in api.values():
        if owner and c.name != owner:
            continue
        for m in c.members.values():
            if kind and m.kind != kind:
                continue
            if game == "rex" and m.m2_only:
                continue
            if not q or q in m.name.lower() or q in m.doc.lower() or q in c.name.lower():
                hits.append(m)
    hits.sort(key=lambda m: (q not in m.name.lower(), q not in m.owner.lower(), m.owner, m.name))
    out = {"query": query, "matched": len(hits), "items": [m.as_dict() for m in (hits[:limit] if limit else hits)]}
    if owner:
        out["class"] = {"name": owner, "doc": api[owner].doc, "members": len(api[owner].members)}
    return out


def check_script(text: str, game: str, api_file: Optional[str] = None) -> List[dict]:
    """A light check of Squirrel source against the API: members marked
    Medieval II only used in a script for REX. It reads names, not types, so
    it only reports names that are M2EX-only on every class that has them."""
    if game != "rex":
        return []
    api = load(api_file)
    by_name: Dict[str, List[Member]] = {}
    for c in api.values():
        if c.name.startswith("Enum"):
            continue
        for m in c.members.values():
            by_name.setdefault(m.name, []).append(m)
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        code = line.split("//")[0]
        for name in set(re.findall(r"\.(\w+)", code)):
            ms = by_name.get(name)
            if ms and all(m.m2_only for m in ms):
                out.append({"line": n, "member": name, "on": sorted({m.owner for m in ms}),
                            "message": f".{name} is Medieval II only ({', '.join(sorted({m.owner for m in ms}))})"})
    return out
