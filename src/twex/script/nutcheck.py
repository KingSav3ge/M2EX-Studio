"""The three Squirrel (Quirrel) checkers of the M2EX Script Templates, as functions.

Ported from KingSav3ge / Ian Cameron's M2EX Script Templates
(https://github.com/KingSav3ge/M2EX-Script-Templates, tools/quirrel_pitfalls.py,
tools/nut_lint.py and tools/freevars.py at commit 5a7cadd), MIT licence:

    Copyright (c) 2026 T!DEMARCH Studios. Permission is hereby granted, free of
    charge, to any person obtaining a copy of this software ... (the full text is
    in src/twex/script/templates/LICENSE).

Modified for TWEX: each checker reads text and returns findings (line, check,
what, the line's text) instead of printing and exiting; the three run together
on a file or every .nut under a folder; nut_lint's brackets report every problem
with its line instead of stopping at the first. The rules and their regular
expressions are the originals.

  pitfalls   what breaks M2EX scripts at compile or run time: 'base' as a name or
             key, .find(, Faction.hasSeaAccess, runScriptCommand with one string,
             'delete t[k]', ::campaign., writing UnitType.name, a local function
             called above its definition
  lint       bracket balance outside strings and comments, a line break inside a
             string, functions called but never defined in the file
  freevars   names never declared in the file (Quirrel refuses unknown names when
             it compiles): format, rand, min and max without a require, typos.
             A list to look at, not a list of errors: names the game provides
             (::game, ::persistent, UI constants) are reached through '::' and
             are not reported; a few root names that may exist are.

None of them is a parser. They report lines to look at.
"""
from __future__ import annotations

from pathlib import Path
import re
from typing import Dict, List, Tuple

PITFALL_WHAT = {
    "base": "'base' is a reserved word: as a name, parameter or table key it stops the whole module compiling",
    "find": ".find( doesn't exist in Quirrel (use .indexof); inside a try it fails silently",
    "seaaccess": "Faction.hasSeaAccess always reads false: test the settlements for a port",
    "onestring": "runScriptCommand takes two strings, the command and the rest of the line",
    "delete": "'delete t[k]' is refused by M2EX: use t.$rawdelete(k)",
    "campaign": "there is no root campaign table: use ::Campaign.current()",
    "unitname": "UnitType.name is the key saves store: write displayName instead",
    "hoist": "a local function called above the line that defines it (Quirrel doesn't hoist); "
             "fine if the call is inside a function that runs later",
}


def _strip(line: str) -> str:
    out, q, i = [], None, 0
    while i < len(line):
        c = line[i]
        if q:
            if c == "\\":
                i += 2
                continue
            if c == q:
                q = None
            out.append(" ")
            i += 1
            continue
        if c in "\"'":
            q = c
            out.append(" ")
            i += 1
            continue
        if line.startswith("//", i):
            break
        out.append(c)
        i += 1
    return "".join(out)


def _closing(code: str, at: int) -> int:
    """The index just after the bracket that closes the one at `at`."""
    pair = {"(": ")", "{": "}", "[": "]"}
    o, c, depth = code[at], pair[code[at]], 0
    for i in range(at, len(code)):
        if code[i] == o:
            depth += 1
        elif code[i] == c:
            depth -= 1
            if not depth:
                return i + 1
    return len(code)


def guarded(code: str) -> Tuple[List[Tuple[int, int]], List[Tuple[int, int]]]:
    """(try bodies, probe lists) as character ranges of code without comments and strings. A probe list is what
    a foreach goes through when its body starts with a try: foreach (f in [@() a.x(), @() b.y()]) { try ... }.
    A name missing there is caught and the script goes on to its next way."""
    tries, probes = [], []
    for m in re.finditer(r"(?<![\w.])try\b\s*", code):
        if code[m.end():m.end() + 1] == "{":
            tries.append((m.end(), _closing(code, m.end())))
        else:
            end = code.find("\n", m.end())
            tries.append((m.end(), end if end >= 0 else len(code)))
    for m in re.finditer(r"(?<![\w.])foreach\s*\(", code):
        end = _closing(code, m.end() - 1)
        if re.match(r"\s*\{?\s*try\b", code[end:]):
            probes.append((m.end(), end))
    return tries, probes


def inside(at: int, ranges) -> bool:
    return any(a <= at < b for a, b in ranges)


def pitfalls(text: str) -> List[dict]:
    lines = text.split("\n")
    code = [_strip(x) for x in lines]
    tries, probes = guarded("\n".join(code))
    start = 0
    defined: Dict[str, int] = {}
    for n, line in enumerate(code, 1):
        m = re.search(r"\blocal\s+function\s+(\w+)", line) or re.search(r"\blocal\s+(\w+)\s*=\s*(?:function|@\()", line)
        if m:
            defined.setdefault(m.group(1), n)
    out = []
    for n, line in enumerate(code, 1):
        hits = []
        if re.search(r"(?<![\w.$])base\b(?!\s*\.)", line) and not re.search(r"\bbase_\w", line):
            hits.append("base")
        at, start = start, start + len(line) + 1
        if any(not inside(at + m.start(), probes) for m in re.finditer(r"\.find\s*\(", line)):
            hits.append("find")
        if re.search(r"\bhasSeaAccess\b", lines[n - 1].split("//")[0]):
            hits.append("seaaccess")
        if re.search(r"runScriptCommand\s*\([^(),]*\)", line):
            hits.append("onestring")
        if re.search(r"(?<![\w$])delete\s", line):
            hits.append("delete")
        if any(not inside(at + m.start(), tries + probes) for m in re.finditer(r"::campaign\.", line)):
            hits.append("campaign")
        if re.search(r"\b(?:ut|unitType|utype|type|t)\.name\s*=(?!=)", line):
            hits.append("unitname")
        for name, dn in defined.items():
            if dn > n and re.search(r"(?<![\w.])" + name + r"\s*\(", line) and not re.search(r"function\s+" + name, line):
                hits.append("hoist:" + name)
        for h in hits:
            kind = h.split(":", 1)[0]
            out.append({"line": n, "check": "pitfalls." + kind, "what": PITFALL_WHAT[kind] +
                        (f" ({h.split(':', 1)[1]})" if ":" in h else ""), "text": lines[n - 1].strip()[:160]})
    return out


LINT_KEYWORDS = set("""local function return if else foreach for while in try catch null true false this delete typeof
 break continue throw class extends constructor static clone resume yield enum const base rawin instanceof println
 getroottable""".split())


def lint(text: str) -> List[dict]:
    s = text
    stack, out, code = [], [], []
    i, line, n = 0, 1, len(s)
    pairs = {")": "(", "]": "[", "}": "{"}
    while i < n:
        c = s[i]
        if c == "\n":
            line += 1
        if s.startswith("//", i):
            j = s.find("\n", i)
            i = n if j < 0 else j
            continue
        if s.startswith("/*", i):
            j = s.find("*/", i)
            if j < 0:
                out.append({"line": line, "check": "lint.comment", "what": "a /* comment that never ends", "text": ""})
                break
            line += s[i:j].count("\n")
            i = j + 2
            continue
        if c in "\"'":
            j = i + 1
            while j < n and s[j] != c:
                if s[j] == "\\":
                    j += 1
                if j < n and s[j] == "\n":
                    out.append({"line": line, "check": "lint.string", "what": "a line break inside a string "
                                "(an unterminated string?)", "text": ""})
                    break
                j += 1
            code.append(" ")
            i = j + 1
            continue
        if c in "([{":
            stack.append((c, line))
        elif c in ")]}":
            if not stack or stack[-1][0] != pairs[c]:
                opened = f" (the open {stack[-1][0]} is on line {stack[-1][1]})" if stack else ""
                out.append({"line": line, "check": "lint.brackets", "what": f"unmatched {c}{opened}", "text": ""})
                if stack and c in pairs and pairs[c] in [x[0] for x in stack]:
                    while stack and stack[-1][0] != pairs[c]:
                        stack.pop()
                    if stack:
                        stack.pop()
            else:
                stack.pop()
        code.append(c)
        i += 1
    for ch, ln in stack[-5:]:
        out.append({"line": ln, "check": "lint.brackets", "what": f"{ch} opened here is never closed", "text": ""})
    src = "".join(code)
    defined = set(re.findall(r"\blocal\s+function\s+(\w+)", src)) | set(re.findall(r"\blocal\s+(\w+)", src)) | \
        set(re.findall(r"^function\s+(\w+)", src, re.M))
    for args in re.findall(r"function\s*\w*\s*\(([^)]*)\)", src):
        defined |= {p.split("=")[0].strip() for p in args.split(",")}
    for a, b in re.findall(r"foreach\s*\(\s*(\w+)\s*(?:,\s*(\w+))?\s+in", src):
        defined |= {a, b}
    defined |= set(re.findall(r"catch\s*\(\s*(\w+)", src))
    used = set(re.findall(r"(?<![\.\w:])([A-Za-z_]\w*)\s*\(", src))
    for u in sorted(u for u in used if u not in defined and u not in LINT_KEYWORDS):
        out.append({"line": None, "check": "lint.undefined_call", "what": f"{u}() is called but not defined in "
                    "this file (fine if the game or a require provides it)", "text": ""})
    return out


FREE_KW = set("""base break case catch class clone const constructor continue default delete else enum extends false for
foreach function if in instanceof let local null resume return static switch this throw true try typeof while yield
__FILE__ __LINE__ rawcall""".split())
FREE_BUILTIN = set("""println print getroottable require assert type array callee getconsttable setroottable
ROBJ_SOLID ROBJ_TEXT ROBJ_BOX ROBJ_IMAGE ROBJ_TEXTAREA S_HOVER S_ACTIVE FLOW_HORIZONTAL FLOW_VERTICAL ALIGN_CENTER
SIZE_TO_CONTENT FMT_KEEP_SPACES FMT_IGNORE_TAGS FFT_SHADOW FFT_GLOW MR_AREA vargv""".split())
FREE_STRICT = {"println", "getroottable", "require"}
_TOK = re.compile(r'''(?P<nl>\n)|(?P<ws>[ \t\r]+)|(?P<c1>//[^\n]*)|(?P<c2>/\*.*?\*/)|(?P<str>[@$]?"(?:[^"\\]|\\.)*")|
(?P<chr>'(?:[^'\\]|\\.)')|(?P<num>0x[0-9a-fA-F]+|\d+(?:\.\d+)?(?:e[+-]?\d+)?)|(?P<id>[A-Za-z_]\w*)|(?P<op>::|\?\.|\S)''',
                  re.X | re.S)


def freevars(text: str, strict: bool = False) -> List[dict]:
    builtin = FREE_STRICT if strict else FREE_BUILTIN
    toks, line = [], 1
    for m in _TOK.finditer(text):
        k, v = m.lastgroup, m.group(0)
        if k == "nl":
            line += 1
            toks.append(("nl", "NL", line))
            continue
        if k in ("ws", "c1"):
            continue
        if k == "c2":
            line += v.count("\n")
            continue
        if k == "str":
            line += v.count("\n")
        toks.append((k, v, line))
    decl = set()
    for i, (k, v, _ln) in enumerate(toks):
        if k != "id":
            continue
        p = toks[i - 1][1] if i else ""
        if p in ("local", "let", "const", "function", "enum", "class", "foreach_var"):
            decl.add(v)
        if p == "function" or (p == "(" and i > 1 and toks[i - 2][1] == "function"):
            decl.add(v)
    for i, (k, v, _ln) in enumerate(toks):
        if v in ("local", "let"):
            depth, j = 0, i + 1
            while j < len(toks) and not (depth <= 0 and toks[j][1] in ("NL", ";")):
                t = toks[j][1]
                if t in "([{":
                    depth += 1
                elif t in ")]}":
                    depth -= 1
                if toks[j][0] == "id" and ((depth == 0 and toks[j - 1][1] == ",") or
                                           (depth == 1 and i + 1 < len(toks) and toks[i + 1][1] == "{"
                                            and toks[j - 1][1] in ("{", ","))):
                    decl.add(toks[j][1])
                j += 1
    for i, (k, v, _ln) in enumerate(toks):
        if v in ("function", "@", "catch", "foreach"):
            j = i + 1
            if j < len(toks) and toks[j][0] == "id" and v == "function":
                j += 1
            if j < len(toks) and toks[j][1] == "(":
                depth = 0
                while j < len(toks):
                    t = toks[j][1]
                    if t == "(":
                        depth += 1
                    elif t == ")":
                        depth -= 1
                        if depth == 0:
                            break
                    elif depth == 1 and toks[j][0] == "id" and toks[j - 1][1] in ("(", ","):
                        decl.add(toks[j][1])
                    if v == "foreach" and t == "in":
                        break
                    j += 1
    out, seen = [], set()
    for i, (k, v, ln) in enumerate(toks):
        if k != "id" or v in FREE_KW or v in builtin or v in decl:
            continue
        p = toks[i - 1][1] if i else ""
        nx = toks[i + 1][1] if i + 1 < len(toks) else ""
        if p in (".", "::", "$") or (p == "?" and i > 1 and toks[i - 2][1] == "."):
            continue
        if nx in ("=", "<-") and p in ("{", ",", "NL"):
            continue
        if nx == "=" or p == "?.":
            continue
        if (v, ln) in seen:
            continue
        seen.add((v, ln))
        out.append({"line": ln, "check": "freevars", "what": f"{v} is never declared in this file", "text": ""})
    return out


CHECKS = ("pitfalls", "lint", "freevars")


def check_text(text: str, checks=CHECKS, strict: bool = False) -> List[dict]:
    found = []
    if "pitfalls" in checks:
        found += pitfalls(text)
    if "lint" in checks:
        found += lint(text)
    if "freevars" in checks:
        found += freevars(text, strict)
    return sorted(found, key=lambda f: (f["line"] is None, f["line"] or 0, f["check"]))


def check_path(path, checks=CHECKS, strict: bool = False, limit: int = 200) -> dict:
    """The checkers on one .nut, or on every .nut under a folder."""
    path = Path(path)
    files = [path] if path.is_file() else sorted(p for p in path.rglob("*.nut") if ".twex" not in p.parts)
    out, total = [], {c: 0 for c in CHECKS}
    for f in files:
        text = f.read_text(encoding="utf-8", errors="replace")
        found = check_text(text, checks, strict)
        for x in found:
            total[x["check"].split(".")[0]] += 1
        rel = f.name if path.is_file() else f.relative_to(path).as_posix()
        out.append({"file": rel, "findings": found[:limit], "count": len(found)})
    return {"path": str(path), "files": len(files), "counts": total,
            "ok": total["pitfalls"] == 0 and not any(x["check"] == "lint.brackets" or x["check"] == "lint.string"
                                                   for r in out for x in r["findings"]),
            "results": out,
            "note": "Ported from the M2EX Script Templates' checkers (KingSav3ge, MIT). Not a parser: they point "
                    "at lines to look at. freevars lists names to check, not certain errors. A module that "
                    "doesn't compile in game shows as 'script: MOD FAILED [modules.NAME]' in system.log.txt."}
