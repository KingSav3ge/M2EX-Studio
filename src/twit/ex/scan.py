"""What the engine reads, found in its own source: the catalogue behind the
`ex` tools.

The EX engines read their setting files with a hand-written parser: a chain
of `parser.word_is("key")` tests, each followed by `parser.next_word()` and
the value read as a number (`get_int`, `get_float`, often clamped with
CLAMPED, MIN or MAX), compared with a few words (`word_is("true")`,
`word_is("timed")`), or copied as text. A key no branch knows is skipped,
and so is a word no branch knows: the engine logs it in system.log and
carries on with its default. scan() walks those chains in an engine
checkout and writes down, for each key:

  * the file (descr_caps_ex.txt, descr_ex.txt) and the games whose build
    reads it (#ifdef RTW sections are REX only, #ifndef RTW M2EX only);
  * the kind of value: bool (and whether only "true" turns it on or only
    "false" turns it off - "yes" or "1" then mean the other thing), a
    choice of words, int, float, several numbers, text;
  * the range the engine clamps to, where the code says;
  * the value in the file the engine ships for that game, and the default
    its comment gives, where it gives one.

The same scan reads export_descr_unit.txt's reader (unit_db.cpp) for the
order of a unit's lines, the attributes the engine acts on and the ones it
accepts and ignores, and the capability words each game's buildings
reader knows (capabilities.cpp, capability_type.h).

TWIT ships the result for the engine it was written against
(data/engine_catalogue.json). `twit ex catalogue --engine-source DIR`
scans a newer checkout; `--save` keeps it in TWIT's own folder, where the
other ex tools look first. The catalogue holds names, kinds and ranges
only: the engine's descriptions are read from the mod's own files (most
mods copy the engine's commented files) or from an engine checkout.

Written for this project.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .. import paths

ENGINE_COMMIT = "8a9870b1dd194c16c289b7736ae80ca29190df39"
SHIPPED = Path(__file__).with_name("data") / "engine_catalogue.json"
FORMAT = "twit.engine-catalogue/1"

SWITCH_FILES = {
    "descr_caps_ex.txt": "src/game/descr_caps_ex.cpp",
    "descr_ex.txt": "src/game/descr_ex.cpp",
}
GAME_DATA = {"m2ex": "data_m2tw/data", "rex": "data_rtw/data"}

# ---------------------------------------------------------------------------
# reading C++ well enough


def _consts(texts: List[str]) -> Dict[str, float]:
    """Numeric constants (#define NAME 12, const int NAME = 12;, constexpr ...)."""
    out: Dict[str, float] = {}
    for t in texts:
        for m in re.finditer(r"#define\s+(\w+)\s+\(?\s*([-+]?\d+(?:\.\d+)?)f?u?\s*\)?", t):
            out[m.group(1)] = float(m.group(2))
        for m in re.finditer(r"(?:const|constexpr)\s+[\w:<> ]+?\s+(\w+)\s*=\s*\(?\s*([-+]?\d+(?:\.\d+)?)f?u?\s*\)?\s*;", t):
            out[m.group(1)] = float(m.group(2))
    return out


def _num(tok: str, consts: Dict[str, float]):
    tok = tok.strip().rstrip("u").rstrip("f")
    tok = re.sub(r"^\w+\s*\(\s*(.*)\s*\)$", r"\1", tok)        # card32(1) and the like
    tok = tok.rstrip("u").rstrip("f")
    try:
        v = float(tok)
    except ValueError:
        if tok in consts:
            v = consts[tok]
        else:
            return None
    return int(v) if v == int(v) else v


def _split_args(s: str) -> List[str]:
    out, depth, cur = [], 0, ""
    for ch in s:
        if ch == "(":
            depth += 1
        elif ch == ")":
            if depth == 0:
                break
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return [x.strip() for x in out]


def _value_of(body: List[str], consts: Dict[str, float]) -> dict:
    """The kind of value a key's branch reads, from the code after next_word()."""
    code = "\n".join(body)
    words = re.findall(r'word_is\("([^"]+)"\)', code)
    nums = re.findall(r"get_(int|uint|float)\s*\(", code)
    d: dict = {}
    sets = re.search(r"\bg_(\w+?)(?:_[rgbxy])?\s*=[^=]", code)
    if sets:
        d["sets"] = sets.group(1)
    if "true" in words or "false" in words:
        d["type"] = "bool"
        # g = word_is("true") -> only "true" turns it on; g = !word_is("false") -> only "false" turns it off
        d["bool_rule"] = "only_false_disables" if re.search(r'!\s*parser\.word_is\("false"\)', code) else "only_true_enables"
        if "on" in words and d["bool_rule"] == "only_true_enables":
            d["on_words"] = sorted(set(words) - {"false", "off"})
        return d
    if "enabled" in words and set(words) <= {"enabled", "disabled"}:
        d["type"] = "choice"
        d["options"] = ["enabled", "disabled"]
        d["bool_rule"] = "only_enabled_enables"
        return d
    opts = [w for w in dict.fromkeys(words) if w not in ("{", "}")]
    if opts:
        d["type"] = "choice"
        d["options"] = opts
        if nums:
            d["or_number"] = "float" if "float" in nums else "int"
    elif nums:
        d["type"] = "float" if nums[0] == "float" else "int"
        if len(nums) > 1:
            d["count"] = len(nums)
    elif re.search(r"get_terminated_word|phrase\(\)|strncpy|strcpy|std::string|\.assign\(", code):
        d["type"] = "text"
    else:
        d["type"] = "unknown"
    lo = hi = None
    m = re.search(r"CLAMPED\s*(?:<[^>]*>)?\s*\(", code)
    if m:
        args = _split_args(code[m.end():])
        if len(args) >= 3:
            lo, hi = _num(args[1], consts), _num(args[2], consts)
    else:
        mm = re.search(r"\bMIN\s*(?:<[^>]*>)?\s*\(", code)
        mx = re.search(r"\bMAX\s*(?:<[^>]*>)?\s*\(", code)
        if mm:
            a = _split_args(code[mm.end():])
            cands = [_num(x, consts) for x in a]
            nums_ = [c for c in cands if isinstance(c, (int, float))]
            if nums_:
                hi = nums_[0]
        if mx:
            a = _split_args(code[mx.end():])
            cands = [_num(x, consts) for x in a]
            nums_ = [c for c in cands if isinstance(c, (int, float))]
            if nums_ and (hi is None or nums_[0] != hi):
                lo = nums_[0]
    if lo is None and re.search(r"if\s*\(\s*\w+\s*<\s*0(?:\.0f?)?\s*\)", code):
        lo = 0
    if lo is not None:
        d["min"] = lo
    if hi is not None:
        d["max"] = hi
    return d


_BRANCH = re.compile(r"^(\s*)(?:\}\s*)?(?:else\s+)?(?:if|while)\s*\(\s*(.*)$")
_RETIRED_WORDS = ("retired", "no longer read", "are gone", "removed", "keep loading quietly", "loads as before")


def _helpers(text: str) -> Dict[str, str]:
    """Bodies of the file's static helpers that take the parser: name -> code."""
    out = {}
    for m in re.finditer(r"^static\s+\w+\s+(\w+)\s*\(\s*DESCR_PARSER&\s*\w+\s*\)\s*\{", text, re.M):
        i, depth = m.end(), 1
        while i < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        out[m.group(1)] = text[m.end():i - 1]
    return out


def _own_functions(text: str) -> str:
    """The text without the functions that open another descr file with the same parser class."""
    main = re.search(r'setup_path_make\("(descr_(?:caps_)?ex\.txt)"\)', text)
    if not main:
        return text
    lines = text.splitlines()
    for m in reversed(list(re.finditer(r'DESCR_PARSER\s+\w+\([^;]*setup_path_make\("([^"]+)"\)', text))):
        if m.group(1) == main.group(1):
            continue
        at = text.count("\n", 0, m.start())
        lead = len(lines[at]) - len(lines[at].lstrip())
        top = next((i for i in range(at, -1, -1) if lines[i].strip() and
                    len(lines[i]) - len(lines[i].lstrip()) < lead and "(" in lines[i]), None)
        if top is None:
            continue
        ind = len(lines[top]) - len(lines[top].lstrip())
        end = next((i for i in range(at, len(lines)) if lines[i].rstrip() == " " * ind + "}"), None)
        if end is not None:
            for i in range(top, end + 1):
                lines[i] = ""
    return "\n".join(lines)


def _repeating(text: str) -> set:
    """Keys whose reader adds each line to a list, so they may stand in the file more than once."""
    out = set()
    for body in re.split(r"^(?=static\s+bool\s+\w+\()", text, flags=re.M)[1:]:
        body = re.split(r"^\}", body, flags=re.M)[0]
        if "emplace_back" in body or "push_back" in body:
            out.update(k for k in re.findall(r'word_is\("([^"]+)"\)', body))
    return out


def scan_parser(text: str, consts: Dict[str, float]) -> Dict[str, dict]:
    """Every key a word_is chain reads, with its value and the games that read it."""
    text = _own_functions(text)
    helpers = _helpers(text)
    lines = text.splitlines()
    keys: Dict[str, dict] = {}
    stack: List[str] = []              # #if state: "rtw", "m2", "any"
    mode = "key"
    current: List[str] = []
    indent = -1
    body: List[str] = []
    saw_value = False
    recent_comments: List[str] = []
    group_comment = ""

    def games() -> List[str]:
        if "rtw" in stack:
            return ["rex"]
        if "m2" in stack:
            return ["m2ex"]
        return ["m2ex", "rex"]

    def close():
        nonlocal current, body, saw_value, mode
        if current:
            if saw_value:
                v = _value_of(body, consts)
            elif any(w in group_comment.lower() for w in _RETIRED_WORDS):
                v = {"type": "retired"}
            else:
                v = None                      # handled elsewhere (e.g. parse_early)
            for k in current:
                d = keys.setdefault(k, {"games": games()})
                for g in games():
                    if g not in d["games"]:
                        d["games"].append(g)
                if v and d.get("type") in (None, "unknown", "retired"):
                    d.update(v)
                elif v is None:
                    d.setdefault("type", None)
        current, body, saw_value, mode = [], [], False, "key"

    for raw in lines:
        s = raw.strip()
        if s.startswith("#ifdef RTW") or s.startswith("#if defined(RTW)"):
            stack.append("rtw"); continue
        if s.startswith("#ifndef RTW") or s.startswith("#if !defined(RTW)"):
            stack.append("m2"); continue
        if s.startswith("#if"):
            stack.append("any"); continue
        if s.startswith("#else") and stack:
            stack[-1] = {"rtw": "m2", "m2": "rtw"}.get(stack[-1], "any"); continue
        if s.startswith("#endif") and stack:
            stack.pop(); continue
        if s.startswith("//"):
            recent_comments.append(s)
            continue
        if raw and not raw[0].isspace() and re.match(r"^(static\s+)?\w[\w:<>*& ]*\(", raw):
            close()
            continue
        found = re.findall(r'word_is\("([^"]+)"\)', s)
        if found and "is_line_return()" in s:      # an optional word further along the same line
            continue
        m = _BRANCH.match(raw)
        lead = len(raw) - len(raw.lstrip())
        new_branch = bool(m and found) and (mode == "key" or lead <= indent)
        assign = re.match(r"^const\s+bool\s+\w+\s*=\s*parser\.word_is", s)
        if (new_branch or assign) and not (current and not saw_value and mode == "key" and lead > indent):
            if not (assign is None and current and set(found) <= set(current)):
                close()
                current = list(dict.fromkeys(found))
                indent = lead
                group_comment = " ".join(recent_comments)
                recent_comments = []
                continue
        if found and current and mode == "key":
            current.extend(k for k in found if k not in current)
            continue
        recent_comments = []
        call = re.search(r"\b(\w+)\s*\(\s*parser\s*\)", s)
        if current and call and call.group(1) in helpers and "word_is" not in s:
            body.extend(helpers[call.group(1)].splitlines())
            saw_value = True
            close()
            continue
        if "next_word()" in s and current:
            mode = "value"
            saw_value = True
            body.append(s)
            continue
        if ("next_line()" in s or s.startswith("continue;") or s.startswith("return true")) and current:
            if mode == "value" or not saw_value:
                close()
            continue
        if mode == "value":
            body.append(s)
    close()
    pairs = (("_x", "_y"), ("_left", "_right"), ("_min", "_max"), ("_y", "_x"), ("_right", "_left"), ("_max", "_min"))
    for k, d in keys.items():
        if d.get("type") is None:
            for a, b in pairs:
                twin = k[:-len(a)] + b if k.endswith(a) else None
                if twin and keys.get(twin, {}).get("type"):
                    d.update({x: y for x, y in keys[twin].items() if x != "games"})
                    break
    for k in _repeating(text) & set(keys):
        keys[k]["repeats"] = True
    for k in ("true", "false"):
        keys.pop(k, None)
    return keys


# ---------------------------------------------------------------------------
# the shipped data files: which keys they set, and the defaults their comments give

_DEFAULT = re.compile(r"\(\s*default[:\s]+([-\w. ]{1,24}?)\s*[,)=]", re.I)
_RANGE = re.compile(r"range\s*\(\s*([-\d.]+)\s*-\s*([-\d.]+)\s*\)|\(\s*([-\d.]+)\s*-\s*([-\d.]+)\s*[,)]|"
                    r"\b([-\d.]+)\s*(?:\.\.|to)\s*([-\d.]+)\b", re.I)


def scan_data_file(text: str) -> Dict[str, dict]:
    """key -> {shipped: value or None (commented out), line, doc_default}"""
    out: Dict[str, dict] = {}
    comments: List[str] = []
    for n, raw in enumerate(text.splitlines(), 1):
        s = raw.strip()
        if not s:
            comments = []
            continue
        if s.startswith(";"):
            body = s.lstrip(";").strip()
            m = re.match(r"^([a-z][a-z0-9_]+)\s+(\S.*?)\s*$", body)
            if m and "_" in m.group(1) and not re.search(r"\s(=|-)\s", body[:40]) and len(body.split()) <= 6 \
                    and not body.endswith("."):
                d = out.setdefault(m.group(1), {"line": n, "shipped": None})
                d.setdefault("commented", m.group(2).split(";")[0].strip())
                _doc(d, comments)
            comments.append(body)
            continue
        w = s.split(";")[0].split()
        if not w:
            continue
        d = out.setdefault(w[0], {"line": n})
        d["shipped"] = " ".join(w[1:])
        d["line"] = n
        _doc(d, comments)
        comments = []
    return out


def _doc(d: dict, comments: List[str]) -> None:
    m = _DEFAULT.search(comments[-1]) if comments else None
    if m and "doc_default" not in d:
        d["doc_default"] = m.group(1).strip().rstrip(".,")
    opts = re.findall(r"^\s*([a-z_][\w]*)\s*(?:=|-)\s+\S", "\n".join(comments), re.M)
    if opts and "doc_options" not in d:
        d["doc_options"] = list(dict.fromkeys(opts))


# ---------------------------------------------------------------------------
# export_descr_unit.txt

EDU_REQUIRED = ["type", "dictionary", "category", "class", "soldier|soldiers", "attributes", "formation",
                "stat_health", "stat_pri", "stat_pri_attr", "stat_sec", "stat_sec_attr", "stat_pri_armour",
                "stat_sec_armour", "stat_heat", "stat_ground", "stat_mental", "stat_charge_dist",
                "stat_fire_delay", "stat_food", "stat_cost", "ownership"]


def scan_edu(text: str) -> dict:
    """The order of a unit's lines, the attributes the engine acts on, and the ones it ignores."""
    start = text.find("bool UNIT_DESCRIPTION::read(")
    end = text.find("\nvoid UNIT_DESCRIPTION::ethnicities_resolve")
    body = text[start:end] if start >= 0 and end > start else text
    order: List[str] = []

    def add(k):
        if k not in order and k not in ("{", "}", "cost", "time", "xp", "default"):
            order.append(k)
    attrs: List[str] = []
    ignored: List[str] = []
    in_attr = False
    for raw in body.splitlines():
        s = raw.strip()
        if 'word_is("attributes")' in s:
            add("attributes")
            in_attr = True
            continue
        if in_attr and re.match(r"^\s{4}if \(parser\.word_is\(\"move_speed_mod\"\)", raw):
            in_attr = False
        found = re.findall(r'word_is\("([a-z_0-9]+)"\)', s)
        stats = re.findall(r'parse_(?:attack|defend)_stat\(parser,\s*"([a-z_]+)"(?:,\s*"([a-z_]+)")?', s)
        if in_attr:
            if "Realistic Projectiles" in s or "Accepted and ignored" in s:
                continue
            for f in found:
                if f not in attrs:
                    attrs.append(f)
            continue
        for a, b in stats:
            add(a)
            if b:
                add(b)
        if re.match(r"^\s{4,8}(?:\}\s*)?(?:else\s+)?(?:if|while)\s*\(", raw) or "soldiers_block" in s:
            for f in found:
                add(f)
    # the attributes the reader accepts and ignores (Realistic Projectiles tags)
    m = re.search(r"else if \((parser\.word_is\(\"no_helmet\"\).*?)\)\s*\{\s*//\s*Realistic", body, re.S)
    if m:
        ignored = re.findall(r'word_is\("([a-z_]+)"\)', m.group(1))
        attrs = [a for a in attrs if a not in ignored]
    hardy = sorted(set(re.findall(r'attribute == "([a-z_]*hardy)"', text)))
    for h in hardy:
        if h not in attrs:
            attrs.append(h)
    hm = re.search(r"expected hardy_0 to hardy_(\d+)", text)
    limits = {"hardy_max": int(hm.group(1)) if hm else None}
    sm = re.search(r"m_edu_soldier_min\s*=\s*(\d+)", text)
    if sm:
        limits["soldiers_min"] = int(sm.group(1))
    rr = re.search(r"m_replenish_rate\s*=\s*CLAMPED\(parser\.get_float\(\),\s*([\d.]+)f?,\s*([\d.]+)f?\)", text)
    if rr:
        limits["replenish_rate"] = [float(rr.group(1)), float(rr.group(2))]
    for key, rx in (("stat_heat", r"m_stat_fatigue\s*=\s*CLAMPED<int8>\(int8\(parser\.get_int\(\)\),\s*(-?\d+),\s*(-?\d+)\)"),
                    ("stat_ground", r"m_stat_ground_scrub\s*=\s*CLAMPED<int8>\(int8\(parser\.get_int\(\)\),\s*(-?\d+),\s*(-?\d+)\)")):
        mm = re.search(rx, text)
        if mm:
            limits[key] = [int(mm.group(1)), int(mm.group(2))]
    spacing = {}
    # the counts are engine enums (combat states, fatigue levels, morale states); the M2EX docs list them
    known = {"status_spacing": 8, "fatigue_spacing": 6, "morale_spacing": 7}
    for k in known:
        mm = re.search(r'word_is\("%s"\)\)\s*\{(.*?)next_line' % k, body, re.S)
        if mm:
            loop = re.search(r"for\s*\([^;]*;\s*\w+\s*<\s*(\d+)\s*;", mm.group(1))
            spacing[k] = int(loop.group(1)) if loop else known[k]
    order = [k for k in order if k != "lock_morale"]
    for extra in re.findall(r'has_attribute\(RESOURCE_ID\("([a-z_]+)"\)\)', text):
        if extra not in attrs and extra != "hide_capability_string":
            attrs.append(extra)
    if 'word_is("ethnicity")' in body and "ethnicity" not in order:
        i = order.index("ownership") + 1 if "ownership" in order else len(order)
        order[i:i] = ["ethnicity", "tattoo_colour", "tattoo_color"]
    return {"line_order": order, "attributes": attrs, "ignored_attributes": ignored, "limits": limits,
            "spacing_counts": spacing}


def scan_capabilities(texts: List[str]) -> List[str]:
    words = set()
    for t in texts:
        words.update(re.findall(r'"([a-z][a-z_]{2,})"', t))
    return sorted(words)


# ---------------------------------------------------------------------------

def _read(root: Path, rel: str) -> Optional[str]:
    p = root / rel
    return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else None


# Limits from the REX/M2EX 04/12 release notes, not found in the source files this scan reads.
RELEASE_NOTE_LIMITS = {"stat_health_max": 245, "soldiers_max": 600, "officers_max": 9}


def scan(engine_root) -> dict:
    root = Path(engine_root)
    if not (root / "src" / "game").is_dir():
        raise ValueError(f"{engine_root}: no src/game folder; give the engine checkout (Pannoniae/m2tw or a fork)")
    heads = [t for t in (_read(root, f) for f in ("src/game/descr_ex.h", "src/game/descr_caps_ex.h",
                                                   "src/game/unit_db.h")) if t]
    out: dict = {"format": FORMAT, "engine_commit": _commit(root), "switches": {}, "edu": {}, "capabilities": {}}
    for fname, src in SWITCH_FILES.items():
        text = _read(root, src)
        if text is None:
            continue
        keys = scan_parser(text, _consts(heads + [text]))
        for game, data in GAME_DATA.items():
            dt = _read(root, f"{data}/{fname}")
            if dt is None:
                continue
            for k, d in scan_data_file(dt).items():
                if k not in keys:
                    continue
                e = keys[k]
                e.setdefault("shipped", {})[game] = d.get("shipped")
                if d.get("doc_default") and "doc_default" not in e:
                    e["doc_default"] = d["doc_default"]
                if d.get("doc_options") and e.get("type") == "choice":
                    extra = [o for o in d["doc_options"] if o not in e["options"] and o != k
                             and o not in ("true", "false", "default", "n")]
                    if extra and len(extra) < 4:
                        e["doc_options_not_read"] = extra
        out["switches"][fname] = dict(sorted(keys.items()))
    for game, src in (("m2ex", "src/game/unit_db.cpp"), ("rex", "src/game_rtw/unit_db.cpp")):
        t = _read(root, src)
        if t:
            extra = _read(root, src.replace("unit_db.cpp", "dismount.cpp")) or ""
            out["edu"][game] = scan_edu(t + "\n" + extra)
            out["edu"][game]["limits"].update(RELEASE_NOTE_LIMITS)
            out["edu"][game]["limits"]["_from_release_notes"] = sorted(RELEASE_NOTE_LIMITS)
    for game, folder in (("m2ex", "src/game"), ("rex", "src/game_rtw")):
        ts = [t for t in (_read(root, f"{folder}/capabilities.cpp"), _read(root, f"{folder}/capability_type.h")) if t]
        if ts:
            out["capabilities"][game] = scan_capabilities(ts)
    return out


def _commit(root: Path) -> str:
    head = root / ".git" / "HEAD"
    try:
        ref = head.read_text().strip()
        if ref.startswith("ref:"):
            p = root / ".git" / ref.split(None, 1)[1]
            if p.is_file():
                return p.read_text().strip()
            packed = root / ".git" / "packed-refs"
            if packed.is_file():
                for line in packed.read_text().splitlines():
                    if line.endswith(ref.split(None, 1)[1]):
                        return line.split()[0]
        return ref
    except OSError:
        return ""


# ---------------------------------------------------------------------------
# where the catalogue comes from

def user_dir() -> Path:
    named = paths.env("HOME")
    if named:
        return Path(named)
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", ""))
        return paths.carried_over(base / "TWIT", base / "TWEX")
    return paths.carried_over(Path.home() / ".twit", Path.home() / ".twex")


def saved_path() -> Path:
    return user_dir() / "engine_catalogue.json"


_CACHE: Dict[str, dict] = {}


def load(engine_source: Optional[str] = None) -> dict:
    """The catalogue: scanned from engine_source when given (or TWIT_ENGINE_SOURCE), else the one
    saved by `twit ex catalogue --save`, else the one TWIT ships."""
    src = engine_source or paths.env("ENGINE_SOURCE")
    key = f"src:{src}" if src else "default"
    if key in _CACHE:
        return _CACHE[key]
    if src:
        cat = scan(src)
        cat["from"] = f"engine source {src}"
    else:
        p = saved_path() if saved_path().is_file() else SHIPPED
        cat = json.loads(p.read_text(encoding="utf-8"))
        cat["from"] = "saved scan" if p != SHIPPED else "shipped with TWIT"
    _CACHE[key] = cat
    return cat


def clear_cache() -> None:
    _CACHE.clear()


def write_shipped(engine_root) -> Path:
    cat = scan(engine_root)
    SHIPPED.write_text(json.dumps(cat, indent=1, sort_keys=False) + "\n", encoding="utf-8")
    return SHIPPED
