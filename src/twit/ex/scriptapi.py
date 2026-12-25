"""The engines' current script API, for both languages and both games.

Each engine build writes its own reference (docs/scripting/generated/m2
and /rtw in the engine source): api.d.nut, the Squirrel declarations, and
eop.lua, the Lua stub in EOP's spelling. They change with every build, and
the two games' files differ. TWIT ships an older Medieval II api.d.nut
(script/api.py); this module reads the current ones:

  * sync() copies both games' files from an engine checkout into TWIT's
    own folder (~/.twit/api, or %APPDATA%\\TWIT\\api), so later look-ups
    need no checkout. Run it again after each engine update.
  * api_file(game) / lua_file(game) find the file to use: a path given,
    else the engine checkout given (or TWIT_ENGINE_SOURCE), else the copy
    sync() kept.
  * events(), namespaces(), lua_api(): what the files declare.
  * check_squirrel() and check_lua(): calls to names the API doesn't have -
    events.on() with an event name the engine doesn't know (it throws at
    load), members of the engine's own tables (game., stratMap., ui. ...)
    that don't exist, and Lua handlers named like events that no event
    calls.

Written for this project. The API files themselves are the engine's. Apart
from that older Medieval II api.d.nut, they are not shipped with TWIT.
"""
from __future__ import annotations

import difflib
import json
import re
import shutil
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from ..paths import env
from ..script import api as sq_api
from ..script import nutcheck
from . import scan

GAME_DIRS = {"m2ex": "m2", "rex": "rtw"}


def cache_dir() -> Path:
    return scan.user_dir() / "api"


def sync(engine_source: str, do_save: bool = False) -> dict:
    root = Path(engine_source)
    gen = root / "docs" / "scripting" / "generated"
    if not gen.is_dir():
        raise ValueError(f"{engine_source}: no docs/scripting/generated folder; give the engine checkout")
    files = []
    for game, sub in GAME_DIRS.items():
        for name in ("api.d.nut", "eop.lua"):
            p = gen / sub / name
            if p.is_file():
                files.append((game, sub, name, p))
    commit = scan._commit(root)
    out = {"engine_source": str(root), "commit": commit, "to": str(cache_dir()),
           "files": [{"game": g, "file": n, "bytes": p.stat().st_size} for g, _s, n, p in files], "saved": False}
    if do_save:
        for _g, sub, name, p in files:
            dest = cache_dir() / sub
            dest.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, dest / name)
        (cache_dir() / "source.json").write_text(json.dumps({"commit": commit, "from": str(root),
                                                           "source_names": source_names(root)}, indent=1),
                                                 encoding="utf-8")
        out["saved"] = True
        for f in (_load_lua, _text, _newer, sq_api.load):
            f.cache_clear()
    else:
        out["note"] = "A dry run: nothing was copied. Run it again with save."
        out["dry_run"] = True
    return out


_NAME = re.compile(r'constexpr\s+const\s+char\s*\*\s*k\w+\s*=\s*"([A-Za-z_]\w*)"')


def source_names(engine_source) -> Dict[str, List[str]]:
    """Per game, the member names the script bindings' source registers (src/game/scripting/sq). An API file is
    only written when somebody runs the engine's generator, so a checkout's can lag behind its own source."""
    folder = Path(engine_source) / "src" / "game" / "scripting" / "sq"
    out: Dict[str, set] = {g: set() for g in GAME_DIRS}
    for p in sorted(folder.glob("*.cpp")) if folder.is_dir() else ():
        stack: List[str] = []
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            s = line.strip()
            if s.startswith("#if"):
                stack.append("rex" if re.match(r"#if(def\s+|\s+defined\s*\(\s*)RTW\b", s) else
                             "m2ex" if re.match(r"#if(ndef\s+|\s+!\s*defined\s*\(\s*)RTW\b", s) else "")
            elif s.startswith("#else") and stack:
                stack[-1] = {"rex": "m2ex", "m2ex": "rex"}.get(stack[-1], "")
            elif s.startswith("#endif") and stack:
                stack.pop()
            else:
                for name in _NAME.findall(s):
                    for g in out:
                        if all(x in ("", g) for x in stack):
                            out[g].add(name)
    return {g: sorted(v) for g, v in out.items()}


@lru_cache(maxsize=8)
def _newer(game: str, api: str, engine_source: Optional[str]) -> frozenset:
    if engine_source:
        names = source_names(engine_source).get(game, [])
    elif Path(api).parent.parent == cache_dir():
        names = cached().get("source_names", {}).get(game, [])
    else:
        names = []
    if not names:
        return frozenset()
    known = {m for c in sq_api.load(api).values() for m in c.members}
    return frozenset(names) - known


def newer_names(game: str, api, engine_source: Optional[str] = None) -> frozenset:
    """Names the engine's source registers and no class of the API file has: added since the file was written."""
    return _newer(game, str(api), engine_source or env("ENGINE_SOURCE"))


def cached() -> dict:
    p = cache_dir() / "source.json"
    d = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    d["files"] = sorted(str(q.relative_to(cache_dir())) for q in cache_dir().rglob("*") if q.is_file()) \
        if cache_dir().is_dir() else []
    return d


def _find(game: str, name: str, path: Optional[str], engine_source: Optional[str]) -> Optional[Path]:
    if path:
        return Path(path)
    sub = GAME_DIRS.get(game, "m2")
    src = engine_source or env("ENGINE_SOURCE")
    if src:
        p = Path(src) / "docs" / "scripting" / "generated" / sub / name
        if p.is_file():
            return p
    p = cache_dir() / sub / name
    return p if p.is_file() else None


def api_file(game: str, path: Optional[str] = None, engine_source: Optional[str] = None,
             fallback: bool = True) -> Tuple[Optional[Path], str]:
    p = _find(game, "api.d.nut", path, engine_source)
    if p:
        return p, "current"
    if fallback and game == "m2ex":
        return sq_api.DEFAULT_API, "shipped (older build, Medieval II only)"
    return None, "none"


def lua_file(game: str, path: Optional[str] = None, engine_source: Optional[str] = None) -> Optional[Path]:
    return _find(game, "eop.lua", path, engine_source)


@lru_cache(maxsize=8)
def _text(path: str) -> str:
    return Path(path).read_text(encoding="utf-8", errors="replace")


def events(path) -> List[str]:
    """The names events.on() takes, from the ::events table's comments."""
    text = _text(str(path))
    m = re.search(r"^::events\s*<-\s*\{(.*?)^\}", text, re.M | re.S)
    if not m:
        return []
    names = []
    lines = m.group(1).splitlines()
    for i, line in enumerate(lines):
        if re.match(r"\s*//\s*Event:", line) and i + 1 < len(lines):
            nm = re.match(r"\s*//\s*([A-Za-z_]\w*)\s*$", lines[i + 1])
            if nm:
                names.append(nm.group(1))
    return names


def namespaces(path) -> Dict[str, set]:
    """The engine's own tables (game, stratMap, ui.hud ...) and what each holds."""
    classes = sq_api.load(str(path))
    out: Dict[str, set] = {}
    for name, c in classes.items():
        if name[:1].islower():
            out[name] = set(c.members)
    for name in list(out):                 # nested tables are members of their parent
        if "." in name:
            parent, child = name.rsplit(".", 1)
            out.setdefault(parent, set()).add(child)
    return out


# ---------------------------------------------------------------------------
# Lua (eop.lua)

@lru_cache(maxsize=4)
def _load_lua(path: str) -> dict:
    text = _text(path)
    globals_: Dict[str, dict] = {}
    classes: Dict[str, dict] = {}
    doc: List[str] = []
    cur_class = None
    for n, raw in enumerate(text.splitlines(), 1):
        s = raw.strip()
        if s.startswith("---@class"):
            cur_class = s.split()[1].split(":")[0]
            classes.setdefault(cur_class, {"line": n, "doc": " ".join(doc), "members": {}})
            doc = []
            continue
        if s.startswith("---@field") and cur_class:
            w = s.split(None, 3)
            if len(w) >= 3:
                classes[cur_class]["members"][w[1]] = {"kind": "field", "type": w[2],
                                                       "doc": w[3] if len(w) > 3 else "", "line": n}
            continue
        if s.startswith("--- "):
            doc.append(s[4:])
            continue
        if s.startswith("---@"):
            continue
        m = re.match(r"function\s+([\w]+)[:.](\w+)\s*\(([^)]*)\)", s)
        if m:
            classes.setdefault(m.group(1), {"line": n, "doc": "", "members": {}})["members"][m.group(2)] = {
                "kind": "function", "params": [p.strip() for p in m.group(3).split(",") if p.strip()],
                "doc": " ".join(doc), "line": n}
            doc = []
            continue
        m = re.match(r"function\s+(\w+)\s*\(([^)]*)\)", s)
        if m:
            globals_[m.group(1)] = {"kind": "function", "params": [p.strip() for p in m.group(2).split(",") if p.strip()],
                                    "doc": " ".join(doc), "line": n}
            doc = []
            continue
        m = re.match(r"(\w+)\s*=\s*nil\b", s)
        if m:
            d = " ".join(doc)
            globals_[m.group(1)] = {"kind": "event" if d.startswith("Event:") else "global", "doc": d, "line": n}
            doc = []
            continue
        if s and not s.startswith("--"):
            doc = []
    return {"globals": globals_, "classes": classes}


def lua_api(game: str, path: Optional[str] = None, engine_source: Optional[str] = None) -> dict:
    p = lua_file(game, path, engine_source)
    if p is None:
        raise ValueError(f"no eop.lua for {game}: run 'twit ex api-sync --engine-source DIR --save' once, or give "
                         "--engine-source")
    return _load_lua(str(p))


def lua_events(game: str, path: Optional[str] = None, engine_source: Optional[str] = None) -> List[str]:
    return sorted(k for k, v in lua_api(game, path, engine_source)["globals"].items() if v["kind"] == "event")


def summary(game: str, engine_source: Optional[str] = None) -> dict:
    out: dict = {"game": game}
    p, which = api_file(game, None, engine_source)
    if p:
        s = sq_api.summary(str(p))
        out["squirrel"] = {"file": str(p), "which": which, "classes": s["classes"], "enums": s["enums"],
                           "functions": s["functions"], "properties": s["properties"],
                           "events": len(events(p)), "tables": len(namespaces(p))}
    lp = lua_file(game, None, engine_source)
    if lp:
        la = _load_lua(str(lp))
        out["lua"] = {"file": str(lp), "classes": len(la["classes"]),
                      "functions": sum(v["kind"] == "function" for v in la["globals"].values())
                      + sum(m["kind"] == "function" for c in la["classes"].values() for m in c["members"].values()),
                      "events": sum(v["kind"] == "event" for v in la["globals"].values())}
    if "squirrel" not in out and "lua" not in out:
        out["note"] = ("No current API files: run 'twit ex api-sync --engine-source DIR --save' with an engine "
                       "checkout, or pass --engine-source.")
    out["cache"] = {k: v for k, v in cached().items() if k != "source_names"}
    return out


def search(query: str, game: str, lang: str = "both", limit: int = 40, engine_source: Optional[str] = None) -> dict:
    q = query.lower()
    out: dict = {"query": query, "game": game}
    if lang in ("both", "squirrel"):
        p, which = api_file(game, None, engine_source)
        if p:
            r = sq_api.search(query, game=game, limit=limit, api_file=str(p))
            ev = [e for e in events(p) if q in e.lower()]
            out["squirrel"] = {"file_is": which, "matched": r["matched"], "items": r["items"],
                               "events": ev[:limit]}
    if lang in ("both", "lua"):
        lp = lua_file(game, None, engine_source)
        if lp:
            la = _load_lua(str(lp))
            items = []
            for k, v in la["globals"].items():
                if q in k.lower() or q in v["doc"].lower():
                    items.append({"name": k, **v})
            for cn, c in la["classes"].items():
                for k, v in c["members"].items():
                    if q in k.lower() or q in cn.lower() or q in v.get("doc", "").lower():
                        items.append({"name": f"{cn}.{k}", **v})
            items.sort(key=lambda d: (q not in d["name"].lower(), d["name"]))
            out["lua"] = {"matched": len(items), "items": items[:limit]}
    return out


# ---------------------------------------------------------------------------
# checking scripts

_ON = re.compile(r"""(?:::)?\bevents\s*\.\s*on\s*\(\s*["']([^"']+)["']""")
_CALL = re.compile(r"(?<![\w.])(::)?([a-z]\w*(?:\.[a-z]\w*)?)\.([A-Za-z_]\w*)")


def _strip_sq(text: str, keep_strings: bool = False) -> str:
    """Comments removed (line numbers kept); string contents blanked unless keep_strings."""
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    out = []
    for line in text.splitlines():
        res, i, q = [], 0, None
        while i < len(line):
            ch = line[i]
            if q:
                if ch == "\\":
                    res.append(line[i:i + 2] if keep_strings else "__"[:len(line[i:i + 2])])
                    i += 2
                    continue
                if ch == q:
                    q = None
                    res.append(ch)
                else:
                    res.append(ch if keep_strings else "_")
                i += 1
                continue
            if ch in "\"'":
                q = ch
                res.append(ch)
            elif line.startswith("//", i) or ch == "#":
                break
            else:
                res.append(ch)
            i += 1
        out.append("".join(res))
    return "\n".join(out)


def check_squirrel(text: str, game: str, api_path=None, engine_source: Optional[str] = None,
                   locals_: Optional[set] = None) -> List[dict]:
    p = Path(api_path) if api_path else api_file(game, None, engine_source, fallback=False)[0]
    if p is None:
        return []
    evs = set(events(p))
    tables = namespaces(p)
    roots = {n.split(".")[0] for n in tables}
    out = []
    code = _strip_sq(text)
    withstr = _strip_sq(text, keep_strings=True).splitlines()
    shadowed = set(locals_ or ())
    for m in re.finditer(r"\b(?:local|function|let|const)\s+([a-z]\w*)", code):
        shadowed.add(m.group(1))
    for m in re.finditer(r"\b(?:let|local|const)\s*\{([^}]*)\}", code):
        for name in re.split(r"[\s,=]+", m.group(1)):
            if re.fullmatch(r"[a-z]\w*", name):
                shadowed.add(name)
    for m in re.finditer(r"function\s*\w*\s*\(([^)]*)\)|foreach\s*\(([^)]*?)\bin\b", code):
        for name in re.split(r"[\s,=]+", m.group(1) or m.group(2) or ""):
            if re.fullmatch(r"[a-z]\w*", name):
                shadowed.add(name)
    tries, probes = nutcheck.guarded(code)
    newer = newer_names(game, p, engine_source)
    start = 0
    added = set()                       # members a script adds to an engine table itself
    for m in re.finditer(r"(?:::)?([a-z]\w*(?:\.[a-z]\w*)?)\.(\w+)\s*(?:<-|=(?!=))", code):
        added.add((m.group(1), m.group(2)))
    for n, line in enumerate(code.split("\n"), 1):
        at, start = start, start + len(line) + 1
        for m in _ON.finditer(withstr[n - 1] if n - 1 < len(withstr) else line):
            if "events" not in line[m.start():m.start() + 9]:
                continue                     # inside a string
            name = m.group(1)
            if evs and name not in evs:
                near = difflib.get_close_matches(name.removeprefix("on"), sorted(evs), n=1, cutoff=0.75)
                out.append({"line": n, "code": "script.event_unknown", "severity": "error",
                            "message": f"events.on({name!r}): this engine has no such event and throws when the "
                            "script loads." + (f" Did you mean {near[0]!r}?" if near else "")})
        for m in _CALL.finditer(line):
            explicit, owner, member = m.group(1), m.group(2), m.group(3)
            root = owner.split(".")[0]
            if root not in roots or (not explicit and root in shadowed):
                continue
            if owner not in tables:
                # owner may be 'game.camera' (a table) or 'game' plus member chain
                if root in tables and owner.split(".")[1] in tables[root]:
                    continue
                continue
            if member not in tables[owner] and (owner, member) not in added:
                if member in newer or nutcheck.inside(at + m.start(), tries + probes):
                    continue            # in the engine's source but not yet in its API file, or a caught fallback
                near = difflib.get_close_matches(member, sorted(tables[owner]), n=1, cutoff=0.75)
                out.append({"line": n, "code": "script.member_unknown", "severity": "warning",
                            "message": f"{'::' if explicit else ''}{owner}.{member}: the engine's {owner} table has "
                            "no such member in this build's API." + (f" Did you mean {near[0]}?" if near else "")})
    return out


def check_lua(text: str, game: str, engine_source: Optional[str] = None) -> List[dict]:
    lp = lua_file(game, None, engine_source)
    if lp is None:
        return []
    la = _load_lua(str(lp))
    evs = {k for k, v in la["globals"].items() if v["kind"] == "event"}
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        m = re.match(r"\s*function\s+(on[A-Z]\w*)\s*\(", line)
        if m and m.group(1) not in evs:
            near = difflib.get_close_matches(m.group(1), sorted(evs), n=1, cutoff=0.8)
            out.append({"line": n, "code": "script.lua_handler_unknown", "severity": "warning",
                        "message": f"{m.group(1)} looks like an event handler, but this engine has no such event, so "
                        "nothing calls it." + (f" Did you mean {near[0]}?" if near else "")})
    return out
