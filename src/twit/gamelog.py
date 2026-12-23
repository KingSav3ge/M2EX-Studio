"""Running a mod, and reading what the game wrote.

Ported from M2EX Studio (m2studio/edit/gamelog.py) by KingSav3ge / Ian Cameron
of T!DEMarch Studios, https://github.com/KingSav3ge/M2EX-Studio. Modified for
this project; every change is marked with "twit:" in a comment:

  * setup() takes the game, so a REX mod is found in the game folder itself
    and started with REX.exe -mod:<name>; the M2EX path is as it was
  * report() was added: the grouped problems and the newest crash report as
    plain data, for the command line and the MCP server
  * hints speak of twit check where they spoke of the Studio's menus

Starting: the engine sits in the game folder. An M2EX mod sits in its mods
folder and is started through its .cfg file (M2EX.exe @mods\\<mod>\\<mod>.cfg,
run from the game folder), which carries the mod's M2EX options; a mod with
no .cfg file is started with --features.mod=mods/<mod>. A REX mod sits in
the game folder and is started with REX.exe -mod:<mod>.

The log: system.log.txt in the game folder (written afresh at every start),
unless the .cfg's [log] section names another file with "to = ...". Lines
look like "09:12:48.936 [script.err] [error] Script Error in data/x.txt, at
line 156, column 53" and a message may run on over the following lines
(with an "at ..." stack for assertions).

Crashes: the game writes reports/report-<user>-<pid>-<date>.txt (and a .dmp)
in the game folder, with the exception and the stack.

The summary picks out the errors, ties each to the file and line the game
names where it names one, says what the common ones mean, and counts the
repeats.
"""
from __future__ import annotations

import os
import re
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .studio.edit import backup             # standard library only

HEAD = re.compile(r"^(\d\d:\d\d:\d\d\.\d+) \[([^\]]+)\] \[(\w+)\] ?(.*)$")
LEVELS = {"fatal": 0, "error": 1, "warning": 2, "info": 3, "debug": 4, "trace": 5}

# where a message names a file (and maybe a line)
FILE_LINE = [
    re.compile(r"in ((?:mods/[^/\s]+/)?data/[^\s,]+?),? at line (\d+)(?:, column (\d+))?", re.I),
    re.compile(r"(?:mods/[^/\s]+/)?(data/[\w/\\.\-#]+\.(?:txt|xml|cas|tga|dds|texture|mesh|bik|db|sd|lua))", re.I),
    re.compile(r"open include file ([\w.\-/]+)", re.I),
    re.compile(r"\[(data/[^\]]+\.bik)\]", re.I),
]

# what the common messages mean: (pattern, explanation)
HINTS: List[Tuple[re.Pattern, str]] = [(re.compile(p, re.I), h) for p, h in [
    (r"Unrecognised font type: (\S+)",
     "A font list (descr_font_db.txt or descr_font_db_ex.txt) names a font type this engine doesn't know, so it "
     "stops at start-up. Triage names the file and line; put back that file's earlier copy (twit history) or "
     "use a type the base game's own list has."),
    (r"already have a port position in this region",
     "Two port pixels in one region of map_regions.tga. twit check and M2EX Studio's Check map list them (\"double port\")."),
    (r"Wrong faction type: '(\w+)'",
     "The file names a faction that descr_sm_factions.txt doesn't have. Rename or remove it there; one bad name "
     "can make the whole file fail."),
    (r"resolveFaction: '(\w+)' is not a known faction",
     "The campaign script names a faction this mod doesn't have."),
    (r"Couldn.t open include file",
     "This file couldn't be read, so the one that includes it failed too: fix the first error above it."),
    (r"SOUND_DB::open failed",
     "The sound files didn't load, so the game runs without sound: see the sound errors before it."),
    (r"can't open video clip|Open failed: Error opening file",
     "A movie is missing. Add the .bik or set no_background_fmv / take the movie out of the list that names it."),
    (r"Unresolved sprite definition\(([^)]+)\)",
     "The interface asks for a sprite the .sd.xml sheet doesn't define (Mod > Interface > Interface sprites)."),
    (r"missing/invalid cursor",
     "A mouse cursor picture is missing from data/ui/cursors (or the mod's own copy)."),
    (r"out of sync in: (\S+\.cas)",
     "This model file doesn't read cleanly (a bad export or a cut-off file)."),
    (r"weighted skinning",
     "A campaign model uses weighted skinning; the game copes, the message only asks for the model type to be set."),
    (r"sub faction for a non slave faction",
     "descr_strat gives a sub_faction to a character of a faction other than slave; the game ignores it."),
    (r"unrecognized unit type '([^']+)'",
     "This unit isn't in export_descr_unit.txt; the game skips it."),
    (r"we should only have trait\((\w+)\) additional affects",
     "A trait trigger gives more than one Affects for the same trait; only the first counts."),
    (r"no value given: ",
     "An option in the preference file has no value; the game uses its default. Harmless."),
    (r"unknown option: (\S+)",
     "The .cfg file has an option this M2EX doesn't know; it's ignored."),
    (r"is not a known (?:unit|building|trait|ancillary)",
     "A name that isn't defined in the data files."),
    (r"bone index -?\d+ out of skeleton range",
     "A model file has a vertex tied to a bone its skeleton doesn't have: re-export it from the modelling tool."),
    (r"tag not found when parsing descr_campaign_db|attribute \w+ of tag \w+ not found",
     "descr_campaign_db.xml lacks a setting the game looks for; it uses the default."),
    (r"Sprite definition\(([^)]+)\) cannot be resolved",
     "The interface asks for a sprite the .sd.xml sheet doesn't define (often a faction logo, logo_index in "
     "descr_sm_factions.txt): add it in Mod > Interface > Interface sprites or point the faction at one that exists."),
    (r"Cannot find the portrait path",
     "A character portrait is missing; the game shows its culture's default instead."),
    (r"Failed to find ancillary image",
     "An ancillary's picture isn't in ui/ancillaries; it shows blank."),
    (r"SOUND_PACK\([^)]*\)::load: loading error",
     "That sound pack (the .idx/.dat pair) isn't there; with packs/voices.pack mounted this is usually harmless."),
    (r"Missing unit (?:card|image)",
     "A unit's card or info picture is missing: Mod > Unit card folders and Check map list them."),
    (r"no script VM, the HD UI will not run",
     "M2EX's HD interface needs its script engine, which isn't running, so the classic interface is used."),
]]

# messages that are only information: listed, but hidden unless asked for
HARMLESS = [re.compile(p, re.I) for p in (
    r"^mounted pack ", r"no ID3D11InfoQueue", r"borrows \S+ clips", r"wired \d+ skeletons",
    r"^ANIMATION ERROR\. (?:Duplicating last frame|Removing frame)", r"still registered$",
    r"no value given: ", r"weighted skinning", r"Impassable cliff found", r"^dismount: ",
    r"^event sound: .*no sample",
)]
_SPRITE = re.compile(r"\((ui/\w+\.sd):(\w+)\)")
_NAMED = re.compile(r"'([^']+)'|\bfor ([A-Z][A-Z0-9_]+)$|\.\.\.(?!)")

# where crashes happen and what the game was doing
CRASH_PLACES: List[Tuple[str, str]] = [
    ("SETTLEMENT::first_round_init", "setting up a settlement at the campaign start - often a settlement in "
                                     "descr_strat.txt whose buildings, level or region the game can't place"),
    ("AI_GLOBAL_PRODUCTION", "the AI choosing what to build or recruit at the start - often a building or unit "
                             "a faction can't have, or a settlement with nothing it can build"),
    ("FACTION::init", "setting up a faction at the campaign start (descr_strat.txt)"),
    ("WORLD_MAP::", "reading the campaign map"),
    ("SOUND_DB", "loading the sounds"),
    ("MODEL_DB", "loading battle models (battle_models.modeldb)"),
    ("UNIT", "units (export_descr_unit.txt)"),
    ("BUILDING", "buildings (export_descr_buildings.txt)"),
    ("CHARACTER", "characters"),
    ("SCRIPT", "the campaign script"),
    ("BATTLE", "a battle"),
]


@dataclass
class Entry:
    time: str
    channel: str
    level: str
    text: str                                  # first line
    more: List[str] = field(default_factory=list)   # continuation lines, without the stack
    stack: List[str] = field(default_factory=list)
    line_no: int = 0                           # in the log file


@dataclass
class Problem:
    level: str
    channel: str
    message: str
    count: int
    first_time: str
    log_line: int
    file: str = ""                             # data/... as the game names it
    line: int = 0
    column: int = 0
    hint: str = ""
    detail: List[str] = field(default_factory=list)
    harmless: bool = False
    examples: List[str] = field(default_factory=list)    # the files of messages grouped together


def parse(text: str) -> List[Entry]:
    out: List[Entry] = []
    for no, raw in enumerate(text.splitlines(), 1):
        m = HEAD.match(raw)
        if m:
            out.append(Entry(m.group(1), m.group(2), m.group(3).lower(), m.group(4).rstrip(), line_no=no))
            continue
        if not out:
            continue
        t = raw.strip()
        if not t:
            continue
        e = out[-1]
        if t.startswith("at ") and ("(" in t or "File and line" in t):
            e.stack.append(t[3:].strip())
        elif not e.text:
            e.text = t
        else:
            e.more.append(t)
    return out


def _file_ref(msg: str) -> Tuple[str, int, int]:
    for k, rx in enumerate(FILE_LINE):
        m = rx.search(msg)
        if m:
            path = m.group(1).replace("\\", "/")
            path = re.sub(r"^mods/[^/]+/", "", path)
            if k == 2 and not path.startswith("data/"):
                path = "data/" + path
            line = int(m.group(2)) if k == 0 and m.group(2) else 0
            col = int(m.group(3)) if k == 0 and m.group(3) else 0
            return path, line, col
    return "", 0, 0


def hint_for(msg: str) -> str:
    for rx, h in HINTS:
        if rx.search(msg):
            return h
    return ""


def _message(e: Entry) -> str:
    """The message itself: an assertion's header (ERROR: file(line)) gives way to the text under it."""
    if e.text.startswith(("ERROR:", "ASSERT FAILED", "DATA:")) and e.more:
        return e.more[0]
    return e.text


_ANY_FILE = re.compile(r"(?:mods/[^/\s]+/)?data/[\w/\\.\-#]+|[\w/\\.\-]+\.(?:cas|bik|tga|dds|texture|mesh|txt|xml)\b",
                       re.I)


def _key(msg: str) -> str:
    """Messages that differ only in numbers count as one (an assertion that
    repeats the error logged just before it joins that error), and so do
    messages that differ only in the file they name - unless they point at a
    line of it, which makes each its own problem."""
    if " at line " not in msg:
        msg = _ANY_FILE.sub("<file>", _SPRITE.sub("(<sprite>)", msg))
        msg = _NAMED.sub("<name>", msg)
    return re.sub(r"\b[0-9a-f]{6,}\b|\d+", "#", msg)


def summarize(entries: List[Entry], worst: str = "warning", skip_channels=("system.rpt",)) -> List[Problem]:
    """The problems at ``worst`` or worse, most serious first, repeats counted."""
    limit = LEVELS.get(worst, 2)
    seen: Dict[str, Problem] = {}
    order: List[str] = []
    for e in entries:
        if LEVELS.get(e.level, 3) > limit or e.channel in skip_channels:
            continue
        msg = " ".join([e.text] + e.more).strip()
        text = _message(e)
        k = _key(text)
        p = seen.get(k)
        if p is None:
            f, ln, col = _file_ref(msg)
            p = Problem(e.level, e.channel, text, 0, e.time, e.line_no, f, ln, col, hint_for(msg),
                        ([e.text] + e.more)[:6] + [f"at {s}" for s in e.stack[:4]],
                        any(rx.search(text) for rx in HARMLESS))
            seen[k] = p
            order.append(k)
        elif e.stack and not any(d.startswith("at ") for d in p.detail):
            p.detail += [f"at {s}" for s in e.stack[:4]]
        if not (e.channel == "core.assert" and p.channel != "core.assert" and p.count):
            p.count += 1
        ex = ""
        if " at line " in msg:
            f2, ln2, _ = _file_ref(msg)
            ex = f"{f2}:{ln2}" if f2 else ""
        else:
            sm, nm, fm = _SPRITE.search(text), _NAMED.search(text), _ANY_FILE.search(text)
            ex = sm.group(2) if sm else (next(g for g in nm.groups() if g) if nm and any(nm.groups()) else
                                         (fm.group(0) if fm else ""))
        if ex and ex not in p.examples and len(p.examples) < 80:
            p.examples.append(ex)
        if LEVELS.get(e.level, 3) < LEVELS.get(p.level, 3):
            p.level = e.level
    probs = [seen[k] for k in order]
    probs.sort(key=lambda p: (LEVELS.get(p.level, 3), p.log_line))
    return probs


# -- crash reports -------------------------------------------------------------
@dataclass
class Crash:
    path: Path
    when: str
    mod: str
    exception: str
    frames: List[Tuple[str, str]]              # (function, source(line))
    doing: str
    scripting: List[str]
    symbols: str = ""                          # the report's Symbols line: "XDB loaded (git: ...)" or "XDB not loaded"
    symbols_mismatch: bool = False             # the report says the exe and its .xdb are from different builds


def read_crash(path: Path) -> Crash:
    text = Path(path).read_text("utf-8", errors="replace")
    lines = text.splitlines()
    when = lines[0].strip() if lines else ""
    mod = next((ln.split(":", 1)[1].strip() for ln in lines if ln.startswith("Mod:")), "")
    exc = next((ln.strip() for ln in lines if ln.startswith("Exception")), "")
    frames: List[Tuple[str, str]] = []
    in_stack = False
    for ln in lines:
        if ln.strip() == "Stack":
            if frames:
                break
            in_stack = True
            continue
        if in_stack:
            if not ln.strip():
                if frames:
                    break
                continue
            parts = re.split(r"\s{2,}", ln.strip())
            if len(parts) >= 3:
                frames.append((parts[2], parts[3] if len(parts) > 3 else ""))
    doing = ""
    for fn, _ in frames:
        doing = next((d for k, d in CRASH_PLACES if k in fn.upper() or k in fn), "")
        if doing:
            break
    scripting = []
    if "Scripting" in lines:
        i = lines.index("Scripting")
        for ln in lines[i + 1:]:
            if not ln.strip():
                break
            scripting.append(ln.strip())
    symbols = next((ln.split(":", 1)[1].strip() for ln in lines if ln.startswith("Symbols:")), "")
    mismatch = any("XDB/BUILD MISMATCH" in ln for ln in lines)
    return Crash(Path(path), when, mod, exc, frames, doing, scripting, symbols, mismatch)


def crash_summary(c: Crash) -> List[str]:
    out = [f"The game crashed ({c.exception or 'no exception given'}) - {c.when}.", f"Mod: {c.mod}"]
    if c.frames:
        fn, src = c.frames[0]
        out.append(f"In {fn.split('+')[0]} ({src})")
    if c.doing:
        out.append(f"It was {c.doing}.")
    for s in c.scripting:
        if s.startswith("Phase:"):
            out.append(f"Game phase: {s.split(':', 1)[1].strip()}")
    if c.symbols_mismatch:
        out.append("The function names below are wrong: the game's .exe and its .xdb symbol file are from different "
                   "builds. Put the .exe and .xdb from the same build side by side, and crash again for a stack "
                   "that can be read.")
    elif c.symbols.lower().startswith("xdb not loaded") and not any("::" in fn for fn, _ in c.frames):
        out.append("The stack has no function names: no .xdb symbol file was found beside the game's .exe (REX.xdb "
                   "beside REX.exe, M2EX.xdb beside M2EX.exe). Copy the one from the same build there.")
    out.append("Call stack (newest first):")
    out += [f"  {fn.split('+')[0]}  {src}" for fn, src in c.frames[:8]]
    return out


# -- the game and the mod ------------------------------------------------------------
@dataclass
class Setup:
    game: Optional[Path]                       # the folder with the engine's exe
    exe: Optional[Path]
    mod_name: str
    cfg: Optional[Path]
    log: Optional[Path]
    problems: List[str]
    game_id: str = "m2ex"                      # twit: which engine

    def command(self) -> List[str]:
        # twit: REX takes -mod:<name>; M2EX is as it was
        if self.game_id == "rex":
            return [str(self.exe), f"-mod:{self.mod_name}"]
        if self.cfg is not None:
            return [str(self.exe), f"@mods\\{self.mod_name}\\{self.cfg.name}"]
        return [str(self.exe), f"--features.mod=mods/{self.mod_name}"]

    def reports(self) -> Path:
        return self.game / "reports" if self.game else Path()


def _cfg_values(path: Path) -> Dict[Tuple[str, str], str]:
    out, section = {}, ""
    for raw in path.read_text("utf-8", errors="replace").splitlines():
        t = raw.split("#", 1)[0].strip()
        if t.startswith("[") and t.endswith("]"):
            section = t[1:-1].strip().lower()
        elif "=" in t:
            k, v = t.split("=", 1)
            out[(section, k.strip().lower())] = v.strip()
    return out


def setup(mod_root: Path, game: Optional[Path] = None, game_id: str = "m2ex") -> Setup:
    """Where the engine, the mod's .cfg and the log are. twit: game_id says which engine."""
    mod_root = Path(mod_root)
    problems = []
    exe_name = "REX.exe" if game_id == "rex" else "M2EX.exe"
    if game is None:
        # twit: an M2EX mod sits in <game>/mods, a REX mod in <game>
        if game_id == "rex":
            game = mod_root.parent
        elif mod_root.parent.name.lower() == "mods":
            game = mod_root.parent.parent
    exe = None
    if game is not None:
        exe = next((p for p in game.iterdir() if p.is_file() and p.name.lower() == exe_name.lower()), None) \
            if game.is_dir() else None
        if exe is None:
            problems.append(f"There's no {exe_name} in {game}.")
    else:
        problems.append(f"The mod isn't in a game's mods folder, so {exe_name} can't be found from it.")
    if " " in mod_root.name:
        problems.append("The mod folder's name has a space in it; the engine needs a name without spaces.")
    cfgs = sorted(mod_root.glob("*.cfg"))
    cfg = next((c for c in cfgs if c.stem.lower() == mod_root.name.lower()), None)
    if cfg is None:
        for c in cfgs:
            v = _cfg_values(c)
            if v.get(("features", "mod"), "").replace("\\", "/").lower().endswith(mod_root.name.lower()):
                cfg = c
                break
    log = game / "system.log.txt" if game is not None else None
    # Since 1.1.0: M2EX and REX ignore [log] to = ...; the log is always system.log.txt beside the exe
    # (engine source, KingSav3ge/m2tw at 51f3291).
    return Setup(game, exe, mod_root.name, cfg, log, problems, game_id)


#: how many earlier logs keep_previous_log keeps for each game
KEEP_LOGS = 10


def logs_dir(game_id: str = "m2ex") -> Path:
    """Where TWIT keeps the game's earlier logs: outside the game folder and the mod."""
    from .ex.scan import user_dir
    return user_dir() / "logs" / game_id


def keep_previous_log(s: Setup) -> Optional[Path]:
    """The game rewrites system.log.txt on every start, so copy the last one aside first.

    The copy is named for when the game last wrote the log; only the newest KEEP_LOGS are kept.
    Returns the copy, or None when there was no log or it couldn't be copied."""
    if s.log is None or not s.log.is_file() or s.log.stat().st_size == 0:
        return None
    try:
        folder = logs_dir(s.game_id)
        folder.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(s.log.stat().st_mtime))
        dest = folder / f"system.log.{stamp}.txt"
        if not dest.exists():
            backup.copy(s.log, dest, s.log.name)
        old = sorted(folder.glob("system.log.*.txt"), key=lambda p: p.name)
        for p in old[:-KEEP_LOGS]:
            p.unlink()
        return dest
    except backup.BackupError:
        dest.unlink(missing_ok=True)            # a bad copy would stand in the way of a good one
        return None
    except OSError:
        return None


def launch(s: Setup) -> subprocess.Popen:
    """Start the game. The last system.log.txt is copied aside first (keep_previous_log); the copy's
    path is on the returned process as previous_log."""
    if s.exe is None or s.game is None:
        raise RuntimeError(" ".join(s.problems) or "No engine exe found.")
    kept = keep_previous_log(s)
    proc = subprocess.Popen(s.command(), cwd=str(s.game))
    proc.previous_log = kept                    # type: ignore[attr-defined]
    return proc


def newest_report(s: Setup, since: float = 0.0) -> Optional[Path]:
    d = s.reports()
    if not d.is_dir():
        return None
    got = [p for p in d.glob("report-*.txt") if p.stat().st_mtime >= since]
    return max(got, key=lambda p: p.stat().st_mtime) if got else None


def read_log(path: Path) -> List[Entry]:
    return parse(Path(path).read_bytes().decode("utf-8", errors="replace"))


def mod_file(mod_root: Path, rel: str) -> Optional[Path]:
    """The mod's own copy of a data/... file the game named, if it has one."""
    p = Path(mod_root) / rel
    if p.is_file():
        return p
    # the game's spelling may not match the disk's
    parts = rel.split("/")
    cur = Path(mod_root)
    for part in parts:
        if not cur.is_dir():
            return None
        nxt = next((c for c in cur.iterdir() if c.name.lower() == part.lower()), None)
        if nxt is None:
            return None
        cur = nxt
    return cur if cur.is_file() else None


# twit: the summary as plain data --------------------------------------------------
def report(log: Optional[Path] = None, reports_dir: Optional[Path] = None, worst: str = "warning",
           limit: int = 100, harmless: bool = False, since: Optional[float] = None) -> dict:
    """The problems in a system.log.txt, most serious first with repeats
    counted, and the newest crash report beside it if there is one
    (with since, only a report written at or after that time)."""
    out: dict = {"log": str(log) if log else None, "problems": [], "counts": {}, "crash": None}
    if log is not None and Path(log).is_file():
        entries = read_log(Path(log))
        probs = [p for p in summarize(entries, worst) if harmless or not p.harmless]
        out["entries"] = len(entries)
        for level in LEVELS:
            n = sum(p.count for p in probs if p.level == level)
            if n:
                out["counts"][level] = n
        out["hidden_harmless"] = 0 if harmless else sum(1 for p in summarize(entries, worst) if p.harmless)
        for p in probs[:limit]:
            d = {"level": p.level, "channel": p.channel, "message": p.message, "count": p.count,
                 "time": p.first_time, "log_line": p.log_line}
            if p.file:
                d["file"], d["line"] = p.file, p.line
            if p.hint:
                d["hint"] = p.hint
            if len(p.examples) > 1:
                d["examples"] = p.examples[:12]
            out["problems"].append(d)
    elif log is not None:
        out["note"] = f"No log at {log}: the game writes it when it starts."
    if reports_dir is not None and Path(reports_dir).is_dir():
        got = sorted(Path(reports_dir).glob("report-*.txt"), key=lambda p: p.stat().st_mtime)
        if since is not None:
            got = [p for p in got if p.stat().st_mtime >= since]
        if got:
            c = read_crash(got[-1])
            out["crash"] = {"file": str(got[-1]), "summary": crash_summary(c)}
    return out


# twit: where the mod names an unknown engine name ------------------------------------
#: messages that name something the engine doesn't know, and the text files that may define it
UNKNOWN_NAMES: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"Unrecognised font type: (\S+)", re.I), "font type"),
]
_TEXT_EXT = (".txt", ".xml")
_MAX_BYTES = 8 * 1024 * 1024


def unknown_names(problems: List[dict]) -> List[Tuple[str, str]]:
    """(what, name) for each problem in a report that names an unknown engine name."""
    out = []
    for p in problems:
        for rx, what in UNKNOWN_NAMES:
            m = rx.search(p.get("message", ""))
            if m and (what, m.group(1)) not in out:
                out.append((what, m.group(1)))
    return out


def find_name(data_dirs: List[Path], name: str, limit: int = 20) -> List[Tuple[Path, int, str]]:
    """Each line of the data folders' text files that has the name as a whole word: (file, line, text)."""
    word = re.compile(rb"(?<![\w.])" + re.escape(name.encode("utf-8", "replace")) + rb"(?![\w.])")
    found: List[Tuple[Path, int, str]] = []
    for d in data_dirs:
        if not Path(d).is_dir():
            continue
        for f in sorted(Path(d).rglob("*")):
            if f.suffix.lower() not in _TEXT_EXT or not f.is_file() or f.stat().st_size > _MAX_BYTES:
                continue
            data = f.read_bytes()
            if not word.search(data):
                continue
            for n, line in enumerate(data.splitlines(), 1):
                if word.search(line):
                    found.append((f, n, line.decode("utf-8", "replace").strip()[:200]))
                    if len(found) >= limit:
                        return found
    return found

