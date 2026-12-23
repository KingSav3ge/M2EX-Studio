"""What each engine build knows, read from the engine's own source: the
campaign-script vocabulary per game, the data files per game, and what the
builds people actually have installed lack compared with the newest source.

The engine source (Pannoniae/m2tw and forks, branch 2022) builds two games
from one tree. romans.vcxproj builds REX (Rome) and medieval2.vcxproj builds
M2EX (Medieval II). Many files under src/game are compiled into both, and
src/game_rtw holds Rome's own copies of the rest; inside a shared file,
`#ifdef RTW` blocks are Rome only and `#ifndef RTW` / `#ifdef M2TW` blocks
Medieval II only. So which game reads something is decided by the two
project files and those blocks, not by the folder the code sits in. scan()
follows both.

What it collects, for each game:

  * events: the names campaign scripts can wait for (monitor_event), with
    what each event exports, from the engine's event registrations;
  * conditions: the condition names, with their parameters, sample use,
    whether they are for battle, campaign or either, and whether the engine
    marks them implemented;
  * commands: the campaign-script command words (log, set_counter,
    console_command ...) with the same details where the engine documents
    them;
  * files: every data file name the game's code opens.

The details are the engine's own one-line documentation (the same text the
game's dump_docudemon console command writes); no engine code is kept.

scan_builds() runs the same scan, plus the switch catalogue of ex.scan and
the script API files, at older commits through git, and keeps for each build
only the names it lacks (and the ones it has that the newest source dropped).
TWIT ships the result for the builds the team has installed (KNOWN_BUILDS) in
data/engine_facts.json; `twit ex facts-scan --engine-source DIR --save`
reads a newer checkout into TWIT's own folder, where load() looks first.

Written for this project.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Dict, Iterable, List, Optional, Set, Tuple

FORMAT = "twit.engine-facts/1"
SHIPPED = Path(__file__).with_name("data") / "engine_facts.json"
GAMES = ("m2ex", "rex")
PROJECTS = {"m2ex": "medieval2.vcxproj", "rex": "romans.vcxproj"}
API_DIRS = {"m2ex": "docs/scripting/generated/m2", "rex": "docs/scripting/generated/rtw"}

#: Builds the team runs, oldest first. "games" are the engines that build is installed for.
KNOWN_BUILDS = [
    {"commit": "078b01a2c", "label": "REX of Oct 5 2026 (John's first REX install)", "games": ["rex"]},
    {"commit": "7c1e582c8", "label": "stable build of Dec 4 2026 (installed for both games until Dec 21)",
     "games": ["m2ex", "rex"]},
    {"commit": "e00a81ef5", "label": "Pontus M2EX of Dec 6 2026", "games": ["m2ex"]},
    {"commit": "4fb3cf725", "label": "Pontus REX of Dec 7 2026", "games": ["rex"]},
]

#: Statement words of the campaign-script language itself. They are commands to the engine too,
#: but scripts use them as structure, so the command check treats them as known in every build.
STRUCTURE = {"script", "end_script", "monitor_event", "end_monitor", "monitor_conditions", "if", "end_if",
             "while", "end_while", "else", "and", "or", "not", "terminate_monitor", "for_each", "end_for"}

# ---------------------------------------------------------------------------
# which source files each game compiles


def compile_lists(root: Path) -> Dict[str, Optional[Set[str]]]:
    """Lower-case source paths (src/...) each game's project compiles; None where the project file is missing."""
    out: Dict[str, Optional[Set[str]]] = {}
    for game, proj in PROJECTS.items():
        p = root / proj
        if not p.is_file():
            out[game] = None
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        out[game] = {m.group(1).replace("\\", "/").lower()
                     for m in re.finditer(r'<ClCompile\s+Include="([^"]+)"', text)}
    return out


def games_of(rel: str, lists: Dict[str, Optional[Set[str]]]) -> List[str]:
    """The games that compile a source file. Headers count for a game when that game compiles a .cpp in
    the same folder. Without project files, fall back to the folders: src/game_rtw is REX, src/game M2EX."""
    low = rel.replace("\\", "/").lower()
    if any(v is None for v in lists.values()):
        if low.startswith("src/game_rtw/"):
            return ["rex"]
        if low.startswith("src/game/"):
            return ["m2ex"]
        return list(GAMES)
    out = []
    for game in GAMES:
        files = lists[game] or set()
        if low.endswith((".cpp", ".c", ".cc")):
            if low in files:
                out.append(game)
        else:
            folder = low.rsplit("/", 1)[0] + "/"
            if any(f.startswith(folder) and "/" not in f[len(folder):] for f in files):
                out.append(game)
    return out


_IF = re.compile(r"^\s*#\s*(ifdef|ifndef|if|elif|else|endif)\b(.*)$")


def _cond_game(kind: str, rest: str) -> Optional[str]:
    """'rex', 'm2ex' or None (a condition that doesn't name the game) for one #if line."""
    rest = rest.split("//")[0].strip()
    if kind == "ifdef":
        return "rex" if rest == "RTW" else "m2ex" if rest == "M2TW" else None
    if kind == "ifndef":
        return "m2ex" if rest == "RTW" else "rex" if rest == "M2TW" else None
    if kind in ("if", "elif"):
        r = rest.replace(" ", "")
        if r in ("defined(RTW)", "RTW"):
            return "rex"
        if r in ("!defined(RTW)", "defined(M2TW)"):
            return "m2ex"
    return None


def for_game(text: str, game: str) -> str:
    """The text with the #if blocks that belong to the other game blanked (line numbers kept). Blocks whose
    condition doesn't name the game are kept whole, both branches."""
    other = "m2ex" if game == "rex" else "rex"
    out = []
    stack: List[Tuple[Optional[str], bool]] = []   # (game the branch is for, skipping)
    for line in text.splitlines():
        m = _IF.match(line)
        if m:
            kind, rest = m.group(1), m.group(2)
            if kind in ("ifdef", "ifndef", "if"):
                g = _cond_game(kind, rest)
                stack.append((g, g == other))
            elif kind == "elif" and stack:
                g = _cond_game(kind, rest)
                prev = stack[-1][0]
                if prev is None and g is None:
                    stack[-1] = (None, False)
                else:
                    stack[-1] = (g, g == other or (g is None and prev == game))
            elif kind == "else" and stack:
                g = stack[-1][0]
                stack[-1] = ((other if g == game else game if g == other else None), g == game)
            elif kind == "endif" and stack:
                stack.pop()
            out.append("")
            continue
        out.append("" if any(s for _, s in stack) else line)
    return "\n".join(out)


# ---------------------------------------------------------------------------
# reading the registrations


def _strings(arg: str) -> str:
    """The text of one macro argument: adjacent string literals joined, comments dropped."""
    arg = re.sub(r"/\*.*?\*/", "", arg, flags=re.S)
    parts = re.findall(r'"((?:[^"\\]|\\.)*)"', arg)
    s = "".join(parts)
    return s.replace('\\"', '"').replace("\\n", " ").replace("\\t", " ").strip()


def _macro_args(text: str, start: int) -> Optional[List[str]]:
    """The top-level arguments of the macro call whose '(' is at text[start]."""
    depth, cur, args, i, q = 0, "", [], start, None
    while i < len(text):
        ch = text[i]
        if q:
            cur += ch
            if ch == "\\" and i + 1 < len(text):
                cur += text[i + 1]
                i += 1
            elif ch == q:
                q = None
        elif ch in "\"'":
            q = ch
            cur += ch
        elif ch == "(":
            depth += 1
            if depth > 1:
                cur += ch
        elif ch == ")":
            depth -= 1
            if depth == 0:
                args.append(cur)
                return args
            cur += ch
        elif ch == "," and depth == 1:
            args.append(cur)
            cur = ""
        else:
            cur += ch
        i += 1
    return None


_DOC = {
    # macro: names of its arguments (after the class name)
    "DEFINE_EVENT_DOCUMENTATION_DEMON": ("name", "doc", "exports", "author"),
    "DEFINE_CONDITION_DOCUMENTATION_DEMON": ("name", "requires", "params", "sample", "doc", "where", "implemented",
                                             "author"),
    "DEFINE_COMMAND_DOCUMENTATION_DEMON": ("name", "params", "doc", "sample", "implemented", "author"),
}
_KIND = {"DEFINE_EVENT_DOCUMENTATION_DEMON": "events", "DEFINE_CONDITION_DOCUMENTATION_DEMON": "conditions",
         "DEFINE_COMMAND_DOCUMENTATION_DEMON": "commands"}
_REG = {
    "events": re.compile(r'DEFINE_TRIGGER_DATA\s*\(\s*\w+\s*,\s*"([^"]+)"'),
    "conditions": re.compile(r'\bCONDITION_TOKEN\s+(?:[\w:]+::)?\w+\s*\(\s*"([^"]+)"'),
    "commands": re.compile(r'(?<![\w_])TOKEN\s+(?:[\w:]+::)?\w+\s*\(\s*"([^"]+)"'),
}


_DEFINE = re.compile(r"^[ \t]*#[ \t]*define[ \t]+(\w+)\(([^)]*)\)((?:[^\n]*\\\n)*[^\n]*)", re.M)
_REG_PARAM = {
    "events": re.compile(r"DEFINE_TRIGGER_DATA\s*\(\s*\w+\s*,\s*(\w+)\s*\)"),
    "conditions": re.compile(r"\bCONDITION_TOKEN\s+(?:[\w:]+::)?\w+\s*\(\s*(\w+)\s*,"),
    "commands": re.compile(r"(?<![\w_])TOKEN\s+(?:[\w:]+::)?\w+\s*\(\s*(\w+)\s*,"),
}


def _local_macros(text: str) -> List[dict]:
    """Macros defined in a file that register a name (an event, condition or command) from one of their
    parameters, e.g. a family of counter commands or Rome Remastered's stub events. For each: its name,
    the kind, the parameter that holds the registered name and those holding documentation."""
    out = []
    for m in _DEFINE.finditer(text):
        name, params = m.group(1), [x.strip() for x in m.group(2).split(",")]
        body = m.group(3).replace("\\\n", " ")
        if name.endswith("DOCUMENTATION_DEMON") or name == "DEFINE_TRIGGER_DATA":
            continue
        for kind, rx in _REG_PARAM.items():
            r = rx.search(body)
            if r and r.group(1) in params:
                docs = {}
                for macro, fields in _DOC.items():
                    d = re.search(r"\b" + macro + r"\s*\(", body)
                    if d:
                        args = _macro_args(body, d.end() - 1) or []
                        for field, a in zip(fields, [x.strip() for x in args[1:]]):
                            first = a.split()[0] if a.split() else ""
                            if first in params and field != "name":
                                docs[field] = params.index(first)
                out.append({"macro": name, "kind": kind, "index": params.index(r.group(1)), "docs": docs,
                            "stub": "STUB" in name.upper()})
                break
    return out


def scan_text(text: str) -> Dict[str, Dict[str, dict]]:
    """Events, conditions and commands registered in one (already game-filtered) source text, with their
    documentation where the file gives it."""
    out: Dict[str, Dict[str, dict]] = {"events": {}, "conditions": {}, "commands": {}}
    for mac in _local_macros(text):
        for m in re.finditer(r"(?<![\w#])" + mac["macro"] + r"\s*\(", text):
            line_start = text.rfind("\n", 0, m.start()) + 1
            if re.match(r"\s*#\s*define\b", text[line_start:m.start() + 1]) or \
                    text[line_start:m.start()].lstrip().startswith("//"):
                continue
            args = _macro_args(text, m.end() - 1)
            if not args or len(args) <= mac["index"]:
                continue
            name = _strings(args[mac["index"]])
            if not re.fullmatch(r"\w+", name or ""):
                continue
            d = out[mac["kind"]].setdefault(name, {})
            d["registered"] = True
            if mac["stub"]:
                d["stub"] = True
            for field, i in mac["docs"].items():
                if i < len(args):
                    v = _strings(args[i])
                    if field == "exports":
                        d["exports"] = [x.strip() for x in v.split(",") if x.strip()]
                    elif field == "implemented":
                        d["implemented"] = not v.lower().startswith("no")
                    elif v:
                        d[field] = v
    for kind, rx in _REG.items():
        for m in rx.finditer(text):
            out[kind].setdefault(m.group(1), {})["registered"] = True
    for macro, names in _DOC.items():
        kind = _KIND[macro]
        for m in re.finditer(r"\b" + macro + r"\s*\(", text):
            if text[max(0, m.start() - 8):m.start()].rstrip().endswith("define"):
                continue
            args = _macro_args(text, m.end() - 1)
            if not args or len(args) < 2:
                continue
            vals = dict(zip(names, (_strings(a) for a in args[1:])))
            name = vals.pop("name", "")
            vals.pop("author", None)
            if not name or not re.fullmatch(r"[\w]+", name):
                continue
            d = out[kind].setdefault(name, {})
            d["documented"] = True
            for k, v in vals.items():
                if k == "implemented":
                    d["implemented"] = not v.lower().startswith("no")
                elif k == "exports":
                    d["exports"] = [x.strip() for x in v.split(",") if x.strip()]
                elif k == "where":
                    low = v.lower()
                    d["where"] = "battle" if low.startswith("battle") else "strat" if low.startswith("strat") else "either"
                elif v:
                    d[k] = v
    return out


def _walk(root: Path, subs: Iterable[str], exts=(".cpp", ".h", ".hpp", ".inl")):
    for sub in subs:
        for dp, _dn, fn in os.walk(root / sub):
            for f in fn:
                if f.endswith(exts):
                    p = Path(dp, f)
                    yield p, p.relative_to(root).as_posix()


_FILE = re.compile(r'"[A-Za-z0-9_%./\\-]*?\b((?:descr|export)_[A-Za-z0-9_]*\.(?:txt|xml|json|db))"')


def scan_vocab(root) -> dict:
    """Per game: events, conditions, commands and data files, from an engine checkout."""
    root = Path(root)
    if not (root / "src" / "game").is_dir():
        raise ValueError(f"{root}: no src/game folder; give the engine checkout (Pannoniae/m2tw or a fork)")
    lists = compile_lists(root)
    games: Dict[str, dict] = {g: {"events": {}, "conditions": {}, "commands": {}, "files": set()} for g in GAMES}
    for path, rel in _walk(root, ("src/game", "src/game_rtw", "src/core")):
        who = games_of(rel, lists) if not rel.startswith("src/core/") else list(GAMES)
        if not who:
            continue
        try:
            raw = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        interesting = ("TOKEN" in raw or "DOCUMENTATION_DEMON" in raw or "DEFINE_TRIGGER_DATA" in raw)
        has_files = "descr_" in raw or "export_" in raw
        if not interesting and not has_files:
            continue
        for game in who:
            text = for_game(raw, game)
            if interesting and not rel.startswith("src/core/"):
                found = scan_text(text)
                for kind, names in found.items():
                    for name, d in names.items():
                        games[game][kind].setdefault(name, {}).update(d)
            if has_files:
                for m in _FILE.finditer(text):
                    if "%" not in m.group(1):
                        games[game]["files"].add(m.group(1))
    out = {}
    for game, d in games.items():
        g = {}
        for kind in ("events", "conditions", "commands"):
            # documented but never registered in this game's code: the docs outlived the feature
            g[kind] = {}
            for n, v in sorted(d[kind].items(), key=lambda kv: kv[0].lower()):
                v = dict(v)
                if not v.pop("registered", False):
                    continue            # documented, but this game's code never registers it
                v.pop("documented", None)
                g[kind][n] = v
        g["files"] = sorted(d["files"], key=str.lower)
        out[game] = g
    return out


def _commit(root: Path) -> Tuple[str, str]:
    try:
        r = subprocess.run(["git", "-C", str(root), "log", "-1", "--format=%H %cs"], capture_output=True,
                           text=True, timeout=30)
        if r.returncode == 0 and r.stdout.strip():
            h, d = r.stdout.split()
            return h, d
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    from ..engine.source import git_head
    return git_head(root).get("commit") or "", ""


def _api_names(root: Path) -> Dict[str, dict]:
    """Per game: the script API's members ('Owner.name') and the Squirrel event names, from the generated
    api.d.nut files in the checkout (docs/scripting/generated)."""
    from ..script import api as sq_api
    from . import scriptapi
    out = {}
    for game, d in API_DIRS.items():
        p = root / d / "api.d.nut"
        if not p.is_file():
            continue
        classes = sq_api.parse(p.read_text(encoding="utf-8", errors="replace"))
        members = sorted(f"{c}.{m}" for c, cl in classes.items() for m in cl.members)
        out[game] = {"api": members, "sq_events": sorted(scriptapi.events(p))}
    return out


def scan(root) -> dict:
    """Everything this module reads from one checkout."""
    root = Path(root)
    commit, date = _commit(root)
    vocab = scan_vocab(root)
    api = _api_names(root)
    data = {"format": FORMAT, "engine_commit": commit, "engine_date": date, "games": vocab, "builds": []}
    for game, d in api.items():
        data["games"][game]["api_members"] = len(d["api"])
        data["games"][game]["sq_events"] = d["sq_events"]
    return data


# ---------------------------------------------------------------------------
# builds


def _names(root: Path) -> Dict[str, Dict[str, Set[str]]]:
    """The comparable name sets of one checkout: per game, per category."""
    from . import scan as switch_scan
    vocab = scan_vocab(root)
    api = _api_names(root)
    try:
        cat = switch_scan.scan(root)
    except Exception:                       # an old tree the switch scanner doesn't understand
        cat = {"switches": {}, "edu": {}, "capabilities": {}}
    out: Dict[str, Dict[str, Set[str]]] = {}
    for game in GAMES:
        g = vocab.get(game, {})
        sw = {f"{f}:{k}" for f, keys in cat.get("switches", {}).items() for k, v in keys.items()
              if game in (v.get("games") or GAMES)}
        edu = cat.get("edu", {}).get(game, {})
        out[game] = {
            "events": set(g.get("events", {})),
            "conditions": set(g.get("conditions", {})),
            "commands": set(g.get("commands", {})),
            "files": set(g.get("files", [])),
            "switches": sw,
            "unit_lines": set(edu.get("line_order", [])),
            "unit_attributes": set(edu.get("attributes", [])),
            "capabilities": set(cat.get("capabilities", {}).get(game, [])),
            "api": set(api.get(game, {}).get("api", [])),
            "sq_events": set(api.get(game, {}).get("sq_events", [])),
        }
    return out


SPARSE = ["/src/game/", "/src/game_rtw/", "/src/core/scripting/", "/romans.vcxproj", "/medieval2.vcxproj",
          "/data_m2tw/data/descr_ex.txt", "/data_m2tw/data/descr_caps_ex.txt",
          "/data_rtw/data/descr_ex.txt", "/data_rtw/data/descr_caps_ex.txt",
          "/docs/scripting/generated/m2/api.d.nut", "/docs/scripting/generated/rtw/api.d.nut"]


def _git(root: Path, *args, timeout=1800) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=timeout)


def checkout_at(root: Path, commit: str, dest: Path) -> Path:
    """A sparse worktree of the checkout at one commit, holding only what the scans read."""
    r = _git(root, "worktree", "add", "--no-checkout", "--detach", str(dest), commit)
    if r.returncode != 0:
        raise ValueError(f"git worktree add {commit}: {r.stderr.strip()}")
    for args in (("sparse-checkout", "init", "--no-cone"), ("sparse-checkout", "set", "--no-cone", *SPARSE),
                 ("checkout", "--quiet", "--detach", commit)):
        r = _git(dest, *args)
        if r.returncode != 0:
            raise ValueError(f"git {' '.join(args[:2])} at {commit}: {r.stderr.strip()}")
    return dest


def build_diff(tip: Dict[str, Dict[str, Set[str]]], old: Dict[str, Dict[str, Set[str]]], games) -> dict:
    lacks, extra = {}, {}
    for game in games:
        lacks[game] = {k: sorted(tip[game][k] - old[game][k], key=str.lower) for k in tip[game]
                       if old[game][k] or k in ("events", "conditions", "commands", "files")}
        extra[game] = {k: sorted(old[game][k] - tip[game][k], key=str.lower) for k in tip[game]
                       if old[game][k] - tip[game][k]}
        # a category the old tree has nothing of (no api.d.nut then) can't be compared
        for k in tip[game]:
            if not old[game][k] and k not in lacks[game]:
                lacks[game].setdefault("_not_compared", []).append(k)
    return {"lacks": lacks, "dropped_since": extra}


def scan_builds(root, builds: Optional[List[dict]] = None, tip_names=None) -> List[dict]:
    """For each build: what it lacks compared with the checkout's current commit. Needs git and the
    builds' commits in the checkout's history."""
    root = Path(root)
    builds = builds if builds is not None else KNOWN_BUILDS
    if shutil.which("git") is None:
        raise ValueError("scanning builds needs git")
    tip = tip_names or _names(root)
    out = []
    with tempfile.TemporaryDirectory(prefix="twit-build-") as tmp:
        for b in builds:
            dest = Path(tmp) / b["commit"]
            try:
                checkout_at(root, b["commit"], dest)
                r = _git(dest, "log", "-1", "--format=%H %cs")
                full, date = (r.stdout.split() + ["", ""])[:2]
                old = _names(dest)
            finally:
                _git(root, "worktree", "remove", "--force", str(dest))
            entry = {"commit": b["commit"], "full_commit": full, "date": date, "label": b.get("label", ""),
                     "games": list(b.get("games", GAMES))}
            entry.update(build_diff(tip, old, entry["games"]))
            out.append(entry)
    return out


# ---------------------------------------------------------------------------
# loading


def user_dir() -> Path:
    from .scan import user_dir as d
    return d()


def saved_path() -> Path:
    return user_dir() / "engine_facts.json"


_CACHE: Dict[str, dict] = {}


def load(engine_source: Optional[str] = None) -> dict:
    """The facts: from a checkout when given (no build comparison then), else TWIT's saved copy, else the
    shipped one."""
    key = str(engine_source or "")
    if key in _CACHE:
        return _CACHE[key]
    if engine_source:
        data = scan(engine_source)
    else:
        p = saved_path()
        p = p if p.is_file() else SHIPPED
        data = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {"format": FORMAT, "games": {}}
    _CACHE[key] = data
    return data


def clear_cache() -> None:
    _CACHE.clear()


def rescan(engine_source: str, builds: bool = True, do_save: bool = False, dest: Optional[Path] = None) -> dict:
    """Scan a checkout (and, with builds, the known builds in its history) and save it for the other tools."""
    root = Path(engine_source)
    data = scan(root)
    problems = []
    if builds:
        try:
            data["builds"] = scan_builds(root)
        except (ValueError, OSError, subprocess.SubprocessError) as e:
            problems.append(str(e))
    out = {"engine_commit": data["engine_commit"], "engine_date": data.get("engine_date"),
           "counts": {g: {k: len(v) for k, v in d.items() if isinstance(v, (list, dict))}
                      for g, d in data["games"].items()},
           "builds": [{"commit": b["commit"], "date": b.get("date"), "label": b.get("label"),
                       "lacks": {g: {k: len(v) for k, v in d.items() if k != "_not_compared"}
                                 for g, d in b["lacks"].items()}} for b in data["builds"]],
           "problems": problems, "saved": False}
    if do_save:
        p = dest or saved_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=1, sort_keys=False) + "\n", encoding="utf-8")
        out["saved"] = str(p)
        clear_cache()
    return out


# ---------------------------------------------------------------------------
# questions


def vocab(game: str, kind: str, engine_source: Optional[str] = None) -> Dict[str, dict]:
    """events, conditions or commands of one game, from the facts."""
    return load(engine_source).get("games", {}).get(game, {}).get(kind, {}) or {}


def find_build(commit: Optional[str], data: Optional[dict] = None) -> Optional[dict]:
    """The known build whose commit starts with (or is a prefix of) the given one."""
    if not commit:
        return None
    c = commit.lower()
    for b in (data or load()).get("builds", []):
        for h in (b.get("full_commit") or "", b.get("commit") or ""):
            h = h.lower()
            if h and (h.startswith(c) or c.startswith(h)):
                return b
    return None


def lookup(query: str = "", game: str = "", kind: str = "", limit: int = 60,
           engine_source: Optional[str] = None) -> dict:
    """Search events, conditions and commands by name (and say which builds lack each)."""
    data = load(engine_source)
    q = query.lower()
    rows = []
    for g in ([game] if game else GAMES):
        gd = data.get("games", {}).get(g, {})
        for k in ([kind] if kind else ("events", "conditions", "commands")):
            for name, d in gd.get(k, {}).items():
                if q and q not in name.lower() and q not in (d.get("doc") or "").lower():
                    continue
                row = {"game": g, "kind": k[:-1], "name": name, **d}
                missing = [b["commit"] for b in data.get("builds", [])
                           if g in b.get("games", []) and name in b.get("lacks", {}).get(g, {}).get(k, [])]
                if missing:
                    row["not_in_builds"] = missing
                rows.append(row)
    rows.sort(key=lambda r: (r["name"].lower(), r["game"]))
    only = {}
    for k in ("events", "conditions", "commands"):
        a = set(data.get("games", {}).get("m2ex", {}).get(k, {}))
        b = set(data.get("games", {}).get("rex", {}).get(k, {}))
        only[k] = {"m2ex_only": len(a - b), "rex_only": len(b - a), "both": len(a & b)}
    return {"engine_commit": data.get("engine_commit"), "engine_date": data.get("engine_date"),
            "found": len(rows), "results": rows[:limit], "split": only}


def builds_report(commit: str = "", engine_source: Optional[str] = None, limit: int = 40) -> dict:
    """The known builds and, for one, what it lacks."""
    data = load(engine_source)
    out = {"engine_commit": data.get("engine_commit"), "engine_date": data.get("engine_date"), "builds": []}
    for b in data.get("builds", []):
        out["builds"].append({"commit": b["commit"], "date": b.get("date"), "label": b.get("label"),
                              "games": b.get("games"),
                              "lacks": {g: {k: len(v) for k, v in d.items() if k != "_not_compared"}
                                        for g, d in b.get("lacks", {}).items()}})
    if commit:
        b = find_build(commit, data)
        if b is None:
            raise ValueError(f"no known build {commit}; known: " + ", ".join(x["commit"] for x in data.get("builds", [])))
        out["build"] = {"commit": b["commit"], "date": b.get("date"), "label": b.get("label"),
                        "lacks": {g: {k: v[:limit] for k, v in d.items()} for g, d in b.get("lacks", {}).items()},
                        "dropped_since": b.get("dropped_since", {})}
    return out


# ---------------------------------------------------------------------------
# a mod against one build


def installed_build(folders: Iterable, game: str) -> Optional[Tuple[str, str]]:
    """(commit, folder) of the game's EX engine exe in the first folder (or its parents up to the game
    folder) that has one: the build a mod in that install runs on."""
    from ..engine import detect
    from ..games import GAMES as PROFILES
    exe_name = PROFILES[game].exe if game in PROFILES else ""
    seen = set()
    for f in folders:
        if not f:
            continue
        p = Path(f).expanduser()
        for q in [p, *p.parents][:4]:
            if q in seen or not q.is_dir():
                continue
            seen.add(q)
            exe = next((x for x in q.iterdir() if x.name.lower() == exe_name.lower() and x.is_file()), None) \
                if exe_name else None
            if exe is not None:
                commit, _date = detect.read_stamp(exe)
                if not commit:
                    commit, _d = detect.read_log_stamp(q)
                if commit:
                    return commit, str(q)
    return None


def _own(mod, rel: str) -> Optional[Path]:
    p = mod.data / rel
    return p if p.is_file() else None


def against_build(mod, game: str, build: dict, campaign: Optional[str] = None) -> List[dict]:
    """What the mod uses that one build doesn't know: switch keys, campaign-script names, unit lines and
    attributes, building capabilities, data files and script API names. Only the mod's own files are read."""
    from ..formats import moddata
    from ..formats.text import clean_lines, read_text
    lacks = {k: set(v) for k, v in build.get("lacks", {}).get(game, {}).items() if k != "_not_compared"}
    if not lacks:
        return []
    label = f"build {build['commit']}" + (f" ({build['date']})" if build.get("date") else "")
    out: List[dict] = []

    def add(code, severity, msg, path=None, line=None):
        out.append({"code": code, "severity": severity, "message": msg,
                    "path": str(path) if path else None, "line": line})

    for fname in ("descr_ex.txt", "descr_caps_ex.txt"):
        p = _own(mod, fname)
        if p is None:
            continue
        missing = {k.split(":", 1)[1] for k in lacks.get("switches", ()) if k.startswith(fname + ":")}
        for key, (_val, line) in moddata.parse_ex_settings(read_text(p)).items():
            if key in missing:
                add("build.switch_unknown", "warning", f"{fname}: {label} doesn't read '{key}'; it keeps its "
                    f"default there. Newer builds read it.", p, line)
    script = None
    try:
        script = mod.campaign_file(campaign or mod.default_campaign(), "campaign_script.txt")
    except Exception:
        script = None
    if script is not None and Path(script).resolve().is_relative_to(mod.data.resolve()):
        text = read_text(script)
        for kind, parse in (("events", moddata.parse_script_events), ("conditions", moddata.parse_script_conditions),
                            ("commands", moddata.parse_script_commands)):
            missing = {n.lower() for n in lacks.get(kind, ())}
            done = set()
            for name, line in parse(text):
                if name.lower() in missing and name.lower() not in done:
                    done.add(name.lower())
                    add("build.script_name_unknown", "error",
                        f"campaign_script.txt uses the {kind[:-1]} {name}, which {label} doesn't have: the script "
                        f"stops loading there.", script, line)
    edu = _own(mod, "export_descr_unit.txt")
    if edu is not None and (lacks.get("unit_lines") or lacks.get("unit_attributes")):
        lines_missing, attrs_missing = lacks.get("unit_lines", set()), lacks.get("unit_attributes", set())
        seen = set()
        for n, s in clean_lines(read_text(edu)):
            parts = s.split(None, 1)
            key = parts[0].lower()
            if key in lines_missing and key not in seen:
                seen.add(key)
                add("build.unit_line_unknown", "warning", f"export_descr_unit.txt: {label} doesn't read the "
                    f"'{key}' line.", edu, n)
            if key == "attributes" and len(parts) > 1:
                for a in (x.strip().lower() for x in parts[1].split(",")):
                    if a in attrs_missing and a not in seen:
                        seen.add(a)
                        add("build.unit_line_unknown", "warning", f"export_descr_unit.txt: {label} doesn't know "
                            f"the attribute '{a}'.", edu, n)
    edb = _own(mod, "export_descr_buildings.txt")
    if edb is not None and lacks.get("capabilities"):
        caps = lacks["capabilities"] - {"disabled"}
        seen = set()
        for n, s in clean_lines(read_text(edb)):
            w = s.split(None, 1)[0].lower()
            if w in caps and w not in seen:
                seen.add(w)
                add("build.capability_unknown", "warning", f"export_descr_buildings.txt: {label} doesn't know the "
                    f"capability '{w}'.", edb, n)
    files = {f.lower() for f in lacks.get("files", ())}
    if files and mod.data.is_dir():
        for q in sorted(mod.data.rglob("*")):
            if q.is_file() and q.name.lower() in files:
                files.discard(q.name.lower())
                add("build.file_unread", "warning", f"{label} never opens {q.name}; it is read from newer builds "
                    f"on.", q)
    api_missing = lacks.get("api", set())
    sq_missing = lacks.get("sq_events", set())
    if api_missing or sq_missing:
        nuts = sorted(mod.root.glob("script/**/*.nut")) + sorted(mod.data.glob("**/*.nut"))
        by_name: Dict[str, Set[str]] = {}
        for full in api_missing:
            owner, name = full.rsplit(".", 1)
            by_name.setdefault(name, set()).add(owner)
        lower_owned = {full for full in api_missing if full[:1].islower()}       # game.x, stratMap.y ...
        flagged = set()
        for q in nuts:
            for n, raw in enumerate(q.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                code = raw.split("//")[0]
                for m in re.finditer(r"(?:::)?([A-Za-z_][\w.]*)\.(\w+)\s*\(?", code):
                    full = f"{m.group(1)}.{m.group(2)}"
                    if full in lower_owned and full not in flagged:
                        flagged.add(full)
                        add("build.api_missing", "error", f"{q.name} calls {full}, which {label} doesn't have.", q, n)
                for m in re.finditer(r"""events\.on\(\s*["'](\w+)["']""", code):
                    if m.group(1) in sq_missing and m.group(1) not in flagged:
                        flagged.add(m.group(1))
                        add("build.api_missing", "error", f"{q.name} listens for {m.group(1)}, which {label} "
                            f"doesn't have: events.on throws on an unknown name.", q, n)
    return out


def build_check(mod_path, game: Optional[str] = None, build: str = "", game_folder: str = "",
                base_data: Optional[str] = None, campaign: Optional[str] = None) -> dict:
    """A mod against one engine build: the build named, or the one installed in a game folder."""
    from ..mod import Mod
    m = Mod(Path(mod_path), Path(base_data) if base_data else None)
    g = game or m.game(None, campaign).id
    if g not in GAMES:
        raise ValueError("give --game m2ex or rex")
    found_in = None
    if not build:
        hit = installed_build([game_folder, base_data, m.root], g)
        if hit is None:
            raise ValueError("no build given and no engine exe found: pass --build COMMIT or --game-folder DIR")
        build, found_in = hit
    data = load()
    b = find_build(build, data)
    if b is None:
        newer = data.get("engine_commit", "")
        return {"game": g, "build": build, "found_in": found_in, "known": False, "findings": [],
                "note": f"{build} isn't one of the builds TWIT compared (" +
                        ", ".join(x["commit"] for x in data.get("builds", [])) +
                        f"). If it is newer than {newer[:9]} it knows everything TWIT does; otherwise run "
                        "'twit ex facts-scan --engine-source DIR --save' with a checkout that has it."}
    if g not in b.get("games", []) and g not in b.get("lacks", {}):
        raise ValueError(f"build {b['commit']} was compared for {', '.join(b.get('games', []))} only")
    findings = against_build(m, g, b, campaign)
    return {"game": g, "build": b["commit"], "date": b.get("date"), "label": b.get("label"), "found_in": found_in,
            "known": True, "findings": findings, "counts": _count(findings)}


def _count(findings: List[dict]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for f in findings:
        out[f["severity"]] = out.get(f["severity"], 0) + 1
    return out
