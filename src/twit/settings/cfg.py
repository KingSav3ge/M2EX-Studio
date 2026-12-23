"""A .cfg as the M2EX/REX settings reader reads it, and what it does with
each line (from the engine source):

  * ``[section]`` starts a section; ``key = value`` sets ``section.key``.
  * ``#`` starts a comment. ``;`` does NOT: ``video.gamma = 90 ; brighter`` is
    the value ``90 ; brighter``, which a number setting refuses.
  * A line with no ``=`` is skipped ("unrecognised line"); so is an unknown
    setting ("unknown option"), an empty value, and a value the setting can't
    take ("bad value"). Each leaves only a line in the log.
  * Switches take true/false, yes/no, on/off or 1/0 (any case).
  * ``log.level`` and ``log.file`` add up (every line counts); for any other
    setting the last line wins.
  * ``log.to`` is ignored: the log is always system.log.txt beside the exe.
  * ``i_like_crashing_my_game = true`` switches the log off and the crash
    report's stack trace; reports made with it are ignored by the engine team.
  * ``log.level <channel> trace`` makes the game write so much it runs like a
    slideshow (the release build warns about it).

Written for this project.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import difflib
import json
from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple

from .. import paths

BOOL_TRUE = ("true", "yes", "on", "1")
BOOL_FALSE = ("false", "no", "off", "0")
LEVELS = ("trace", "debug", "info", "warning", "warn", "error", "fatal", "always", "none", "off", "disable")
COMPOSING = ("log.level", "log.file", "log.dbgwnd")
INT_TYPES = ("int", "int32", "card32", "card16", "unsigned int", "unsigned", "uint32_t", "int16", "card8", "size_t")
FLOAT_TYPES = ("float", "float32", "double")


@dataclass
class CfgLine:
    line: int
    section: str
    key: str            # section.key
    value: str
    raw: str


@dataclass
class CfgFile:
    path: Optional[Path]
    lines: List[CfgLine] = field(default_factory=list)
    skipped: List[Tuple[int, str]] = field(default_factory=list)      # lines with no '='

    def values(self) -> Dict[str, str]:
        out: Dict[str, str] = {}
        for l in self.lines:
            out[l.key] = l.value
        return out


def parse(text: str, path: Optional[Path] = None) -> CfgFile:
    cf = CfgFile(path)
    section = ""
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            continue
        if "=" not in line:
            cf.skipped.append((n, line))
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        cf.lines.append(CfgLine(n, section, f"{section}.{k}" if section else k, v, raw))
    return cf


_CAT: Dict[str, dict] = {}


def catalogue() -> dict:
    """The settings TWIT knows: a fresh one read from an engine (twit cfg catalogue) if there is one, else the one
    shipped (read from KingSav3ge/m2tw at 51f3291)."""
    if "cat" not in _CAT:
        mine = paths.config_dir() / "cfg_options.json"
        src = mine if mine.is_file() else Path(__file__).parent / "data" / "options.json"
        _CAT["cat"] = json.loads(src.read_text(encoding="utf-8"))
    return _CAT["cat"]


def options(game: str) -> Dict[str, dict]:
    cat = catalogue()["options"]
    out = {k: v for k, v in cat.items() if game in v.get("games", [])}
    for k, v in list(cat.items()):
        if v.get("alias") and game in v.get("games", []):
            out.setdefault(v["alias"], dict(v, alias_of=k))
    return out


def check_value(opt: dict, value: str) -> Optional[str]:
    """None when the setting takes the value, else why not."""
    t = (opt.get("type") or "").lower()
    v = value.strip().strip('"')
    if "switch" in opt.get("kind", "") or t == "bool":
        if v.lower() not in BOOL_TRUE + BOOL_FALSE:
            return "takes true/false (or yes/no, on/off, 1/0)"
    elif t in INT_TYPES or t.startswith(("int", "card", "unsigned")):
        if not re.fullmatch(r"-?\d+", v):
            return "takes a whole number"
        if (t.startswith(("card", "unsigned", "uint"))) and v.startswith("-"):
            return "takes a whole number 0 or more"
    elif t in FLOAT_TYPES:
        try:
            float(v.rstrip("fF"))
        except ValueError:
            return "takes a number"
    return None


def findings(cf: CfgFile, game: str, game_folder: Optional[Path] = None) -> List[Tuple[str, str, str, int]]:
    """(code, severity, message, line) for everything the engine would skip, ignore or regret."""
    opts = options(game)
    names = list(opts)
    out: List[Tuple[str, str, str, int]] = []
    seen: Dict[str, int] = {}
    chans = catalogue().get("log_channels", {})
    for n, txt in cf.skipped:
        out.append(("cfg.no_equals", "warning", f"'{txt}' has no '=': the engine skips the line.", n))
    for l in cf.lines:
        opt = opts.get(l.key)
        if ";" in l.value:
            out.append(("cfg.semicolon", "warning", f"{l.key}: ';' isn't a comment in a .cfg (use '#'), so the value "
                        f"is '{l.value}'" + (": the setting refuses it and the line is skipped." if opt and
                                              check_value(opt, l.value) else "."), l.line))
        if opt is None:
            other = "rex" if game == "m2ex" else "m2ex"
            if l.key in options(other):
                out.append(("cfg.other_game", "warning", f"{l.key} is a setting of {other.upper()}, not "
                            f"{game.upper()}: the engine skips it.", l.line))
                continue
            near = difflib.get_close_matches(l.key, names, n=1, cutoff=0.8)
            out.append(("cfg.unknown", "warning", f"The engine has no setting {l.key} and skips the line" +
                        (f" (did you mean {near[0]}?)" if near else "") + ".", l.line))
            continue
        if not l.value:
            out.append(("cfg.empty", "warning", f"{l.key} has no value: the engine skips the line.", l.line))
            continue
        if l.key not in COMPOSING:
            why = check_value(opt, l.value.split(";")[0] if ";" not in l.value else l.value)
            if why:
                out.append(("cfg.bad_value", "warning", f"{l.key} {why}; '{l.value}' is skipped, so the setting "
                            "keeps its default" + (f" ({opt['default']})" if opt.get("default") else "") + ".", l.line))
            if l.key in seen:
                out.append(("cfg.twice", "note", f"{l.key} is set again (first on line {seen[l.key]}): the last one "
                            "counts.", l.line))
            seen.setdefault(l.key, l.line)
        if l.key == "log.to":
            out.append(("cfg.log_to_ignored", "note", "log.to is ignored: the game always writes system.log.txt "
                        "beside its exe.", l.line))
        if l.key == "i_like_crashing_my_game" and l.value.lower() in BOOL_TRUE:
            out.append(("cfg.logging_off", "error", "i_like_crashing_my_game is on: the game writes no log and no "
                        "stack trace on a crash, and the engine team ignores crash reports made with it.", l.line))
        if l.key == "log.level":
            w = l.value.split()
            if len(w) != 2:
                out.append(("cfg.log_level_form", "warning", "log.level takes '<channel> <level>', for example "
                            "'script_err info'.", l.line))
            else:
                ch, lv = w
                if lv.lower() not in LEVELS:
                    out.append(("cfg.log_level_word", "warning", f"'{lv}' isn't a log level ({', '.join(LEVELS[:6])}).",
                                l.line))
                if lv.lower() == "trace":
                    out.append(("cfg.trace", "warning", f"log.level {ch} trace writes so much the game runs like a "
                                "slideshow; use it only while chasing one problem, then set it back to info.", l.line))
                if "*" not in ch and chans and ch not in chans:
                    near = difflib.get_close_matches(ch, list(chans), n=1, cutoff=0.75)
                    out.append(("cfg.log_channel", "note", f"No part of the engine logs under '{ch}'" +
                                (f" (did you mean {near[0]}?)" if near else "") + ": the line has no effect.", l.line))
        if l.key == "features.mod" and game_folder is not None:
            target = game_folder / l.value.replace("\\", "/").strip('"')
            if not target.is_dir():
                out.append(("cfg.mod_missing", "error", f"features.mod = {l.value}, but {target} isn't a folder: the "
                            "game starts without the mod.", l.line))
    return out
