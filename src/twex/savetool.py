"""Looking inside Medieval II campaign saves, and editing a copy of one, with Med2 Save Parser
(m2sav), a separate program by Myarta / Grommit.

m2sav (https://github.com/grommit/m2sav-release) reads and edits the saves of Medieval II and M2EX. TWEX doesn't contain it,
download it or load any part of it: a modder says in which folder their own copy is, and TWEX starts m2sav-cli.exe there and
reads what it prints. Without it TWEX still reads a save's header by itself (saves.py).

An edit never touches the save it starts from. m2sav makes a new file in a scratch folder, TWEX compares everything in the two
and shows what differs, and only then is the new file put where the user says, never over another file or in a saves folder.

Written for TWEX.
"""
from __future__ import annotations

import hashlib
import json
import mmap
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
from typing import Dict, Iterator, List, Optional, Tuple

from .paths import config_dir

PAGE = "https://github.com/grommit/m2sav-release/releases"
WHAT = ("Med2 Save Parser (m2sav) is a separate program by Myarta / Grommit. With it TWEX shows what is inside a Medieval II or M2EX campaign save: problems, "
        "factions, characters, settlements, armies and diplomacy, compares two saves, and edits a copy of one. TWEX doesn't include or "
        "download it: get it from its own page, unpack it, then say here which folder it is in.")
CLI, VIEWER = "m2sav-cli.exe", "m2sav-viewer.exe"
UNTRIED = "Editing saves from TWEX hasn't been tried in the game yet. Load the new save and look at what you changed before you rely on it."
VIEWS = ("overview", "problems", "factions", "characters", "settlements", "armies", "diplomacy")
#: the edits TWEX passes on, with what follows each
EDITS = {
    "set-treasury": "faction amount", "set-population": "settlement number", "set-trait": "character trait level",
    "add-ancillary": "character ancillary", "remove-ancillary": "character ancillary", "set-age": "character age",
    "set-stance": "faction faction allied|neutral|war", "set-building": "settlement chain level",
    "add-building": "settlement chain level", "set-settlement-level": "settlement level", "set-guild": "settlement guild points",
    "set-unit": "army unit# --soldiers N --exp 0-9 --armour N --weapon N", "set-counter": "name value",
    "set-difficulty": "[faction] --campaign LEVEL --battle LEVEL",
}
SWITCHES = {"--points", "--id", "--faction", "--born", "--alive", "--truce", "--force", "--level", "--walls", "--soldiers", "--exp",
            "--armour", "--weapon", "--script", "--event", "--campaign", "--battle"}


class SaveToolError(ValueError):
    pass


# ---------------------------------------------------------------------------
# where it is

def _settings() -> Path:
    return config_dir() / "m2sav.json"


def savetool_status(folder=None, do_save: bool = True) -> dict:
    """Where the user's own m2sav is. folder: remember this one (its .exe will do); "none" forgets it."""
    if folder and do_save:
        if str(folder).strip().lower() == "none":
            _settings().unlink(missing_ok=True)
        else:
            p = Path(str(folder).strip().strip('"'))
            p = p.parent if p.suffix.lower() == ".exe" else p
            if not (p / CLI).is_file():
                raise SaveToolError(f"There is no {CLI} in {p}")
            _settings().parent.mkdir(parents=True, exist_ok=True)
            _settings().write_text(json.dumps({"folder": str(p.resolve())}), "utf-8")
    try:
        kept = json.loads(_settings().read_text("utf-8")).get("folder")
    except (OSError, ValueError, AttributeError):
        kept = None
    res = {"what": WHAT, "page": PAGE, "folder": kept, "ready": False, "viewer": False}
    if not kept:
        return {**res, "next": "Say which folder your own copy is in."}
    if not (Path(kept) / CLI).is_file():
        return {**res, "next": f"{CLI} isn't in {kept} any more. Say where it is now."}
    return {**res, "ready": True, "viewer": (Path(kept) / VIEWER).is_file()}


def _cli() -> Path:
    s = savetool_status()
    if not s["ready"]:
        raise SaveToolError(f"{s['what']} {s['next']} {PAGE}")
    return Path(s["folder"]) / CLI


def _command(exe: Path) -> List[str]:
    return [str(exe)]


def _run(args: List[str], ok=(0,)) -> Tuple[str, List[str]]:
    """(what it printed, its warnings)"""
    exe = _cli()
    try:
        r = subprocess.run([*_command(exe), *args], capture_output=True, stdin=subprocess.DEVNULL, timeout=600, cwd=exe.parent,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        raise SaveToolError("m2sav took longer than ten minutes, so TWEX stopped it.") from None
    out, err = (x.decode("utf-8", "replace").replace("\r\n", "\n").lstrip("\ufeff") for x in (r.stdout, r.stderr))
    if r.returncode == 3:
        raise SaveToolError("This save comes from a newer engine build than your m2sav reads. Look for a newer m2sav on its page: "
                            f"{PAGE}")
    if r.returncode not in ok:
        lines = [x for x in (err + "\n" + out).splitlines() if "error" in x.lower()] or (err or out).strip().splitlines()[-3:]
        raise SaveToolError("m2sav: " + " ".join(lines or [f"it ended with code {r.returncode}"]))
    return out, [x.strip() for x in err.splitlines() if x.strip().lower().startswith(("warning", "notice"))]


def _save(path) -> Path:
    p = Path(str(path).strip().strip('"'))
    if not p.is_file():
        raise SaveToolError(f"There is no save {p}")
    return p.resolve()


def _mod(mod) -> List[str]:
    return ["--mod", str(Path(mod).resolve())] if mod else []


class _Scratch:
    def __enter__(self) -> Path:
        base = config_dir() / "m2sav-work"
        base.mkdir(parents=True, exist_ok=True)
        self.at = Path(tempfile.mkdtemp(prefix="run-", dir=base))
        return self.at

    def __exit__(self, *_a) -> None:
        shutil.rmtree(self.at, ignore_errors=True)


def _model(save: Path, mod, at: Path) -> Tuple[dict, List[str]]:
    out = at / "model.json"
    _o, warn = _run(["json", str(save), *_mod(mod), "--out", str(out)])
    data = json.loads(out.read_text("utf-8-sig"))
    out.unlink()
    return data, warn


# ---------------------------------------------------------------------------
# where a name stands in the mod's files

class Places:
    """The line of the mod's files where a faction, settlement, trait, ancillary, unit or building level is defined."""
    FILES = {"faction": ("descr_sm_factions.txt", r"^\s*faction\s+([^\s,;]+)"),
             "trait": ("export_descr_character_traits.txt", r"^\s*Trait\s+(\S+)"),
             "ancillary": ("export_descr_ancillaries.txt", r"^\s*Ancillary\s+(\S+)"),
             "unit": ("export_descr_unit.txt", r"^\s*type\s+([^;\r\n]+?)\s*(?:;|$)"),
             "building": ("export_descr_buildings.txt", r"^[ \t]*(\S+)(?:[ \t]+(?:city|castle))?[ \t]+requires\b")}

    def __init__(self, folder: Optional[str]):
        self.m, self.known = None, {}
        if folder and Path(folder).is_dir():
            from .mod import Mod
            try:
                self.m = Mod(Path(folder), packs=False)
            except (OSError, ValueError):
                self.m = None

    def _table(self, kind: str) -> Dict[str, str]:
        if kind not in self.known:
            t: Dict[str, str] = {}
            if self.m is not None:
                if kind == "settlement":
                    t = self._settlements()
                else:
                    name, rx = self.FILES[kind]
                    p = self.m.find(name)
                    for n, line in enumerate(self._lines(p), 1):
                        got = re.match(rx, line, re.I)
                        if got:
                            t.setdefault(got[1].lower(), f"data/{name}:{n}")
            self.known[kind] = t
        return self.known[kind]

    @staticmethod
    def _lines(p) -> List[str]:
        return p.read_bytes().decode("latin-1").splitlines() if p else []

    def _settlements(self) -> Dict[str, str]:
        t: Dict[str, str] = {}
        folder = self.m.data / "world" / "maps"
        for p in (sorted(folder.glob("base/descr_regions.txt")) + sorted(folder.glob("campaign/*/descr_regions.txt"))) if folder.is_dir() else ():
            block: List[str] = []
            for n, raw in enumerate(self._lines(p), 1):
                line = raw.split(";", 1)[0]
                if line.strip() and not line[:1].isspace():
                    block = [line]
                elif line.strip() and block:
                    block.append(line)
                    w = line.strip()
                    if len(block) <= 3 and re.fullmatch(r"[^\s,]+", w) and not w.lower().startswith("legion:"):
                        t.setdefault(w.lower(), f"data/{p.relative_to(self.m.data).as_posix()}:{n}")
                        block = []
        return t

    def of(self, kind: str, name) -> str:
        if not name:
            return ""
        t = self._table(kind)
        return t.get(str(name).lower()) or t.get(str(name).lower().replace(" ", "_"), "")


# ---------------------------------------------------------------------------
# reading

def _overview(save: Path, mod) -> List[dict]:
    text, _w = _run(["info", str(save), *_mod(mod)])
    rows, last = [], None
    for line in text.splitlines():
        m = re.match(r"(\S.*?)\s{2,}(.*)", line)
        if m:
            last = {"what": m[1], "is": m[2].strip()}
            rows.append(last)
        elif last and line.startswith(" ") and line.strip():
            last["is"] += "; " + line.strip()
    return rows


def _problems(save: Path, mod, notes: bool) -> List[dict]:
    text, _w = _run(["scan", str(save), *_mod(mod), "--tsv", *(["--notes"] if notes else [])])
    out, head = [], None
    for line in text.splitlines():
        cells = line.split("\t")
        if head is None:
            head = cells if cells[0] == "severity" else None
        elif len(cells) >= 4:
            out.append(dict(zip(head, cells)))
    return out


def saves_show(save, what: str = "overview", faction: str = "", match: str = "", mod=None, notes: bool = False,
               limit: int = 300) -> dict:
    """What is inside a campaign save, through the user's own m2sav. what: overview, problems, factions, characters, settlements,
    armies or diplomacy. mod: its folder, when the save isn't in its saves folder. notes: with problems, the small ones too."""
    if what not in VIEWS:
        raise SaveToolError(f"what is one of {', '.join(VIEWS)}")
    p, mod_folder, warn = _save(save), mod, []
    with _Scratch() as at:
        if what == "overview":
            rows = _overview(p, mod)
        elif what == "problems":
            rows = _problems(p, mod, notes)
            mod_folder = mod or _above(p) or _model(p, mod, at)[0].get("mod_folder")
            place = Places(mod_folder)
            for r in rows:
                name = re.sub(r"\s*\(.*\)$", "", r.get("where", ""))
                r["in_the_mod"] = place.of("settlement", name) or place.of("faction", name) or place.of("trait", name)
            if faction:
                rows = [r for r in rows if f"({faction.lower()})" in r.get("where", "").lower() or r.get("where", "").lower() == faction.lower()]
        else:
            d, warn = _model(p, mod, at)
            mod_folder = mod or d.get("mod_folder")
            if what == "settlements":
                _people(d, _run(["settlements", str(p), *_mod(mod)])[0])
            rows = _rows(d, what, faction.strip().lower(), Places(mod_folder))
    if match:
        rows = [r for r in rows if match.lower() in json.dumps(r, ensure_ascii=False).lower()]
    return {"save": str(p), "what": what, "count": len(rows), "rows": rows[:limit], "more": max(0, len(rows) - limit),
            "mod_folder": str(mod_folder) if mod_folder else _above(p), "warnings": warn[:20]}


def _people(d: dict, table: str) -> None:
    """the population, which m2sav has in its table of settlements and not in its json"""
    lines = [x.split("\t") for x in table.splitlines() if "\t" in x]
    if lines and "population" in lines[0] and "path" in lines[0]:
        i, k = lines[0].index("path"), lines[0].index("population")
        known = {x[i]: x[k] for x in lines[1:] if len(x) > max(i, k)}
        for s in d.get("settlements", []):
            n = known.get(s.get("path"), "")
            s["population"] = int(n) if n.isdigit() else None


def _above(p: Path) -> Optional[str]:
    return str(p.parent.parent) if p.parent.name.lower() == "saves" and (p.parent.parent / "data").is_dir() else None


def _rows(d: dict, what: str, faction: str, place: Places) -> List[dict]:
    fs = d.get("factions", [])
    if faction and faction not in {str(f.get("name")).lower() for f in fs}:
        raise SaveToolError(f"No faction {faction} in this save.")
    who = {c["id"]: c.get("name") for c in d.get("characters", [])}
    standing = {a["id"]: a for a in d.get("characters_and_agents", [])}

    def mine(x) -> bool:
        return not faction or str(x.get("faction") or x.get("name")).lower() == faction

    def person(i):
        return (standing.get(i) or {}).get("name") or who.get(i) or ""
    out = []
    if what == "factions":
        for f in fs:
            if not faction or str(f["name"]).lower() == faction:
                out.append({"faction": f["name"], "active": f.get("active"), "player": f.get("player"), "culture": f.get("culture"),
                            "religion": f.get("religion"), "treasury": f.get("treasury"), "income": f.get("net_income"),
                            "leader": who.get(f.get("leader"), ""), "heir": who.get(f.get("heir"), ""), "capital": f.get("capital"),
                            "settlements": len(f.get("settlements", [])), "in_the_mod": place.of("faction", f["name"])})
    elif what == "characters":
        for c in d.get("characters", []):
            if mine(c):
                on = standing.get(c.get("characters_and_agent")) or {}
                out.append({"name": c["name"], "faction": c.get("faction"), "age": c.get("age"), "born": c.get("born"), "died": c.get("died"),
                            "role": "leader" if c.get("leader") else "heir" if c.get("heir") else on.get("type", ""),
                            "x": on.get("x"), "y": on.get("y"), "in_settlement": on.get("in_settlement"),
                            "traits": ", ".join(f"{t['name']} {t['level']}" for t in c.get("traits", [])),
                            "ancillaries": ", ".join(map(str, c.get("ancillaries", []))),
                            "in_the_mod": [x for x in (place.of("trait", t["name"]) for t in c.get("traits", [])) if x][:12] if faction else []})
    elif what == "settlements":
        for s in d.get("settlements", []):
            if mine(s):
                out.append({"settlement": s["name"], "faction": s.get("faction"), "level": s.get("level"), "population": s.get("population"), "capital": s.get("capital"),
                            "x": s.get("x"), "y": s.get("y"), "governor": person(s.get("governor")),
                            "buildings": ", ".join(str(b.get("name")) for b in s.get("buildings", [])),
                            "in_the_mod": place.of("settlement", s["name"])})
    elif what == "armies":
        for a in d.get("armies", []):
            if mine(a):
                us = [str(u.get("type")) for u in a.get("units", [])]
                out.append({"army": f"garrison of {a['garrison_of']}" if a.get("garrison_of") else person(a.get("commander")) or "no commander",
                            "faction": a.get("faction"), "fleet": a.get("navy"), "x": a.get("x"), "y": a.get("y"), "soldiers": a.get("soldiers"),
                            "units": ", ".join(us),
                            "not_in_the_mod": sorted({u for u in us if place.m and not place.of("unit", u)}) if place._table("unit") else []})
    else:
        for f in fs:
            if f.get("active") and (not faction or str(f["name"]).lower() == faction):
                st = f.get("stances", {})
                out.append({"faction": f["name"], **{k: ", ".join(n for n, s in st.items() if s == v)
                                                     for k, v in (("allied", "allied"), ("at_war", "war"))}, "in_the_mod": place.of("faction", f["name"])})
    return out


def saves_compare(old, new, faction: str = "", everything: bool = False, mod=None) -> dict:
    """What happened between two saves of one campaign: factions, diplomacy, characters and settlements."""
    a, b = _save(old), _save(new)
    text, warn = _run(["diff", str(a), str(b), *_mod(mod), *(["--faction", faction] if faction else []), *(["--all"] if everything else [])])
    parts: Dict[str, List[str]] = {}
    now = "about"
    for line in text.splitlines():
        m = re.match(r"==\s*([^:]+?)(?::\s*(.*))?$", line)
        if m:
            now = m[1]
            parts[now] = [m[2]] if m[2] else []
        elif line.strip():
            parts.setdefault(now, []).append(line.rstrip())
    return {"old": str(a), "new": str(b), "changes": parts, "warnings": warn[:20],
            "note": "m2sav's comparison leaves out a settlement's population."}


# ---------------------------------------------------------------------------
# everything in two saves, compared

_CLASS = re.compile(rb'"\$class"')
_PLACE = re.compile(rb'[ \t]*"\$(?:offset|path)":[^\n]*\n?')
LOOK = 400


def _blocks(b) -> List[Tuple[int, int]]:
    at = [m.start() for m in _CLASS.finditer(b)]
    return list(zip([0] + at, at + [len(b)]))


def raw_changes(old: Path, new: Path, most: int = 300) -> Tuple[List[dict], int]:
    """(what differs between two `json --raw` files, how many) apart from where things lie in the file. Read a piece at a time,
    since each can be over 200 MB."""
    with open(old, "rb") as f, open(new, "rb") as g, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as a, \
            mmap.mmap(g.fileno(), 0, access=mmap.ACCESS_READ) as b:
        A, B = _blocks(a), _blocks(b)
        rows: List[dict] = []
        n = i = j = 0

        def same(x, y) -> bool:
            p, q = a[x[0]:x[1]], b[y[0]:y[1]]
            return p == q or _PLACE.sub(b"", p) == _PLACE.sub(b"", q)

        def tell(x, y) -> None:
            nonlocal n
            for before, after in _lines(a, x, b, y):
                n += 1
                if len(rows) < most:
                    at = before or after
                    rows.append({**_where(*at[:2]), "before": _value(before and before[2]), "after": _value(after and after[2])})
        while i < len(A) and j < len(B):
            if same(A[i], B[j]):
                i, j = i + 1, j + 1
                continue
            left, right = len(A) - i, len(B) - j
            add = next((k for k in range(1, min(LOOK, right)) if same(A[i], B[j + k])), 0) if left < right else 0
            cut = next((k for k in range(1, min(LOOK, left)) if same(A[i + k], B[j])), 0) if left > right else 0
            if add:
                for k in range(add):
                    tell(None, B[j + k])
                j += add
            elif cut:
                for k in range(cut):
                    tell(A[i + k], None)
                i += cut
            else:
                tell(A[i], B[j])
                i, j = i + 1, j + 1
        for x in A[i:]:
            tell(x, None)
        for y in B[j:]:
            tell(None, y)
    return rows, n


def _lines(a, x, b, y) -> Iterator[tuple]:
    """pairs ((file, position, text), the same in the other) for the lines that differ"""
    from difflib import SequenceMatcher

    def cut(m, r):
        out, at = [], r[0] if r else 0
        for line in (m[r[0]:r[1]].split(b"\n") if r else ()):
            t = line.strip().rstrip(b",")
            if t and t not in (b"{", b"}", b"[", b"]") and not t.startswith((b'"$offset"', b'"$path"')):
                out.append((m, at, t.decode("utf-8", "replace")))
            at += len(line) + 1
        return out
    p, q = cut(a, x), cut(b, y)
    for op, i1, i2, j1, j2 in SequenceMatcher(None, [t[2] for t in p], [t[2] for t in q], autojunk=False).get_opcodes():
        if op != "equal":
            for k in range(max(i2 - i1, j2 - j1)):
                yield (p[i1 + k] if i1 + k < i2 else None), (q[j1 + k] if j1 + k < j2 else None)


def _value(t: Optional[str]) -> Optional[str]:
    return t if t is None else re.sub(r'^"[^"]+":\s*', "", t)


def _where(m, at: int) -> dict:
    """{"record", "path", "field"} of a line: outwards from it, by its indent, to the nearest record"""
    end = m.find(b"\n", at)
    line = m[at:end if end >= 0 else len(m)]
    indent = len(line) - len(line.lstrip())
    names = []
    got = re.match(rb'\s*"([^"]+)":', line)
    if got and not got[1].startswith(b"$"):
        names.append(got[1].decode("utf-8", "replace"))
    record = path = ""
    while indent >= 2 and at > 0:
        indent -= 2
        lead = b"\n" + b" " * indent
        at = max(m.rfind(lead + c, 0, at) for c in (b'"', b"{", b"["))
        if at < 0:
            break
        at += 1
        head = m[at:at + 600]
        got = re.match(rb'\s*"([^"]+)":', head)
        body = re.match(rb'[^\n]*\n\s*"\$class": "([^"]*)"(?:,\s*"\$path": "([^"]*)")?', head)
        if body:
            record = record or body[1].decode("utf-8", "replace")
            if body[2]:
                path = body[2].decode("utf-8", "replace")
                break
        if got:
            names.append(got[1].decode("utf-8", "replace"))
    return {"record": record, "path": path, "field": ".".join(reversed(names))}


# ---------------------------------------------------------------------------
# editing a copy

def edit_line(words) -> str:
    """One edit as m2sav's list has it, from its words or a written line; refuses what TWEX doesn't pass on."""
    if isinstance(words, str):
        if "\n" in words or "\r" in words:
            raise SaveToolError("One edit is one line.")
        try:
            lex = shlex.shlex(words, posix=True, punctuation_chars=False)
            lex.whitespace_split, lex.escape, lex.quotes, lex.commenters = True, "", '"', ""
            words = list(lex)
        except ValueError as e:
            raise SaveToolError(f"{words}: {e}") from None
    words = [str(w) for w in words]
    if not words or words[0] not in EDITS:
        raise SaveToolError(f"An edit starts with one of: {', '.join(EDITS)}")
    for w in words:
        if any(c in w for c in '"\r\n'):
            raise SaveToolError("Names can't hold quotes or line ends.")
        if w.startswith("--") and w not in SWITCHES:
            raise SaveToolError(f"{w} isn't something an edit can have here.")
    if len(words) < 3:
        raise SaveToolError(f"{words[0]} needs: {EDITS[words[0]]}")
    return " ".join(f'"{w}"' if re.search(r"[\s#]", w) or not w else w for w in words)


def read_list(path) -> List[str]:
    return [x.strip() for x in Path(path).read_text("utf-8-sig").splitlines() if x.strip() and not x.strip().startswith("#")]


def _target(save: Path, out) -> Path:
    if not str(out or "").strip():
        raise SaveToolError("Say where to write the new save.")
    o = Path(str(out).strip().strip('"')).resolve()
    if o.suffix.lower() != ".sav":
        raise SaveToolError("The new save's name ends in .sav")
    if o.exists():
        raise SaveToolError(f"{o} is there already. Give another name: TWEX never writes over a save.")
    if "saves" in [x.lower() for x in o.parent.parts]:
        raise SaveToolError("TWEX doesn't write into a saves folder. Write it somewhere else, then copy it there yourself.")
    return o


def saves_edit(save, edits, out, mod=None, do_save: bool = False) -> dict:
    """Edits a copy of a save with m2sav: edits is a list of lines such as `set-treasury england 50000`. Always makes the new
    save in a scratch folder and compares everything in it with the old one; with do_save it is then put at out, a new file
    outside any saves folder. All edits or none."""
    p, o = _save(save), _target(_save(save), out)
    lines = [edit_line(e) for e in ([edits] if isinstance(edits, str) else edits or [])]
    if not lines:
        raise SaveToolError("There is nothing in the list of edits.")
    before = _sum(p)
    with _Scratch() as at:
        lst, made = at / "edits.txt", at / "new.sav"
        lst.write_text("\n".join(lines) + "\n", "utf-8")
        text, warn = _run(["apply", str(p), str(lst), *_mod(mod or _above(p)), "--out", str(made)])
        if not made.is_file():
            raise SaveToolError("m2sav said it was done but wrote no save.")
        said = [x.strip() for x in text.splitlines()
                if x.strip() and not x.startswith(("wrote ", "Copy it into", "applied ", "== line"))]
        for src, dst in ((p, "a.json"), (made, "b.json")):
            _run(["json", str(src), "--raw", *_mod(mod or _above(p)), "--out", str(at / dst)])
        changed, n = raw_changes(at / "a.json", at / "b.json")
        names = _names(_model(made, mod or _above(p), at)[0])
        for r in changed:
            r["of"] = next((names[x] for x in _up(r["path"]) if x in names), "")
        if _sum(p) != before:
            raise SaveToolError("The old save changed while TWEX was working on it. Is the game running? Nothing was written.")
        res = {"save": str(p), "out": str(o), "edits": lines, "done": said, "changes": changed, "changed": n,
               "more": max(0, n - len(changed)), "warnings": warn, "untried": UNTRIED, "saved": False,
               "plan": {"summary": f"1 new save, {n} value{'s' if n != 1 else ''} different from the old one" if n else "Nothing to save.",
                        "label": "an edited copy of a save", "folder": str(o.parent), "notes": [UNTRIED],
                        "changes": [{"file": o.name, "action": "create", "bytes": made.stat().st_size,
                                     "why": f"{p.name} with {len(lines)} edit{'s' if len(lines) != 1 else ''}", "lines": {
                                         "kind": "binary", "note": "A new file: the old save stays as it is."}}] if n else []}}
        res["note"] = ("Nothing is written yet. With save, the new save is written; the old one stays as it is." if n else
                       "These edits change nothing in the save.")
        if do_save and n:
            o.parent.mkdir(parents=True, exist_ok=True)
            try:
                with open(made, "rb") as f, open(o, "xb") as g:
                    shutil.copyfileobj(f, g, 1 << 20)
            except FileExistsError:
                raise SaveToolError(f"{o} is there already. TWEX never writes over a save.") from None
            res.update(saved=True, sha256=_sum(o), note="Copy it into the mod's saves folder yourself to load it.")
    return res


def _up(path: str) -> List[str]:
    """/9/127/4 -> itself, /9/127, /9"""
    w = path.strip("/").split("/")
    return ["/" + "/".join(w[:k]) for k in range(len(w), 0, -1)]


def _names(d: dict) -> Dict[str, str]:
    """what the places in a save's tree belong to"""
    by = {x["id"]: x.get("name") for k in ("characters", "characters_and_agents") for x in d.get(k, [])}
    out = {x["path"]: x["name"] for k in ("characters", "characters_and_agents", "settlements") for x in d.get(k, []) if x.get("path")}
    for k in ("characters_and_agents", "armies"):                           # what is a faction's own lies beside its people
        for x in d.get(k, []):
            if x.get("path") and x.get("faction"):
                out.setdefault(x["path"].rsplit("/", 1)[0], x["faction"])
    out.update({a["path"]: f"garrison of {a['garrison_of']}" if a.get("garrison_of") else f"army of {by.get(a.get('commander')) or a.get('faction')}"
                for a in d.get("armies", []) if a.get("path")})
    return out


def _sum(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# the rest

def saves_antitraits(mod) -> dict:
    """Trait definitions that run into the AntiTraits faults, by line of the mod's traits file (needs no save)."""
    text, _w = _run(["check-antitraits", str(Path(mod).resolve())])
    out, head = [], ""
    for line in text.splitlines():
        if line.startswith("== "):
            head = line[3:].rsplit(":", 1)[0]
        elif head and re.match(r"  (?:line\s+\d+  )?\S+: ", line):
            m = re.match(r"  (?:line\s+(\d+)  )?(\S+): (.*)", line)
            out.append({"kind": head, "line": int(m[1] or 0), "trait": m[2], "text": m[3]})
    return {"mod": str(mod), "count": len(out), "traits": out}


def check(c) -> None:
    """twex check, rule group "antitraits": only when the user's own m2sav is there"""
    if not savetool_status()["ready"] or not (c.mod.data / "export_descr_character_traits.txt").is_file():
        return
    try:
        rows = saves_antitraits(c.mod.root)["traits"]
    except (OSError, ValueError):
        return
    p, kinds = c.mod.data / "export_descr_character_traits.txt", {}
    for r in rows:
        kinds.setdefault(r["kind"], []).append(r)
    for kind, some in kinds.items():
        names = ", ".join(r["trait"] for r in some[:8]) + (f" and {len(some) - 8} more" if len(some) > 8 else "")
        c.add("antitraits." + ("undefined" if "no trait" in kind else "twice" if "more than once" in kind else "too_many" if "over 20" in kind
                               else "shared" if "two or more" in kind else "no_going_back"),
              "warning" if "no trait" in kind or "more than once" in kind else "note",
              f"{kind[0].upper() + kind[1:]}: {names}. Found by Med2 Save Parser (Myarta / Grommit), not tried in the game. "
              "`twex saves antitraits MOD` explains each.", p, some[0]["line"] or None)


def saves_viewer(save=None, run: bool = True) -> dict:
    """Opens the user's own m2sav-viewer.exe. It needs the .NET 10 Desktop Runtime."""
    s = savetool_status()
    exe = _cli().parent / VIEWER
    if not s["viewer"]:
        raise SaveToolError(f"There is no {VIEWER} in {exe.parent}")
    line = [str(exe), *([str(_save(save))] if save else [])]
    if run:
        subprocess.Popen(line, cwd=exe.parent)
    return {"command": line, "started": run, "note": "The viewer needs the .NET 10 Desktop Runtime (x64). Windows says so if it's missing."}
