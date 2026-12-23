"""Rome Remastered's JSON-like data files.

Feral rewrote several Rome files as JSON, but not strict JSON:

  * ``;`` (and ``//``) start a comment that runs to the end of the line,
    outside strings: ``;;tags for faction groups``;
  * a comma may follow the last item of an object or a list;
  * a file may hold a run of ``"key": value`` members with no braces around
    them (descr_sm_resources.txt, descr_campaigns.txt, descr_sm_factions.txt);
  * a list may hold ``"key": value`` members too: descr_sm_factions.txt writes
    ``"factions": [ "huns": { ... }, "goths": { ... }, ]``.

``loads`` reads all of that. Objects, and lists that hold members, come back
as :class:`Obj`, a dict that keeps each key's line (``obj.lines[key]``,
1-based) and its own line (``obj.line``). A key given twice keeps its last
value; ``obj.repeated`` lists the ones that were.

The rules come from Feral's published files and guides
(github.com/FeralInteractive/romeremastered: the example mods'
descr_sm_factions.txt, descr_campaigns.txt, data_controlled_*.json and
descr_sm_resources.md). The reader is written for this project.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple


class FeralJsonError(ValueError):
    def __init__(self, message: str, line: int):
        super().__init__(f"line {line}: {message}")
        self.line = line
        self.reason = message


class Obj(dict):
    """An object (or a list of members): a dict that remembers where each key was."""

    def __init__(self, line: int = 0):
        super().__init__()
        self.line = line
        self.lines: Dict[str, int] = {}
        self.repeated: List[str] = []


_TOKEN = re.compile(r"""
    (?P<ws>[ \t\r\n\ufeff]+)
  | (?P<comment>(?:;|//)[^\n]*)
  | (?P<str>"(?:[^"\\\n]|\\.)*")
  | (?P<num>-?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?(?![\w.]))
  | (?P<punct>[{}\[\]:,])
  | (?P<word>[A-Za-z_][\w.\-]*)
""", re.X)

_ESC = {'"': '"', "\\": "\\", "/": "/", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t"}


def _unquote(s: str) -> str:
    body = s[1:-1]
    if "\\" not in body:
        return body
    out, i = [], 0
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body):
            nxt = body[i + 1]
            if nxt == "u" and re.fullmatch(r"[0-9a-fA-F]{4}", body[i + 2:i + 6] or ""):
                out.append(chr(int(body[i + 2:i + 6], 16)))
                i += 6
                continue
            # Feral's paths are written with single backslashes; keep the ones that aren't escapes
            out.append(_ESC.get(nxt, "\\" + nxt))
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _tokens(text: str) -> List[Tuple[str, str, int]]:
    out: List[Tuple[str, str, int]] = []
    pos, line, n = 0, 1, len(text)
    while pos < n:
        m = _TOKEN.match(text, pos)
        if not m:
            raise FeralJsonError(f"can't read {text[pos:pos + 20]!r}", line)
        kind = m.lastgroup
        tok = m.group()
        if kind not in ("ws", "comment"):
            out.append((kind, tok, line))
        line += tok.count("\n")
        pos = m.end()
    return out


class _Parser:
    def __init__(self, toks: List[Tuple[str, str, int]]):
        self.t = toks
        self.i = 0

    def peek(self, k: int = 0) -> Optional[Tuple[str, str, int]]:
        j = self.i + k
        return self.t[j] if j < len(self.t) else None

    def line(self) -> int:
        p = self.peek() or (self.t[-1] if self.t else ("", "", 1))
        return p[2]

    def take(self, want: Optional[str] = None) -> Tuple[str, str, int]:
        p = self.peek()
        if p is None:
            raise FeralJsonError(f"the file ends where {want or 'a value'} was expected", self.line())
        if want is not None and p[1] != want:
            raise FeralJsonError(f"expected {want!r}, found {p[1]!r}", p[2])
        self.i += 1
        return p

    def is_member(self) -> bool:
        a, b = self.peek(), self.peek(1)
        return bool(a and b and a[0] in ("str", "word") and b[1] == ":")

    def member_into(self, obj: Obj) -> None:
        kind, tok, line = self.take()
        key = _unquote(tok) if kind == "str" else tok
        self.take(":")
        val = self.value()
        if key in obj:
            obj.repeated.append(key)
        obj[key] = val
        obj.lines[key] = line

    def value(self) -> Any:
        kind, tok, line = self.take()
        if tok == "{":
            obj = Obj(line)
            while True:
                p = self.peek()
                if p is None:
                    raise FeralJsonError("an object opened here is never closed", line)
                if p[1] == "}":
                    self.i += 1
                    return obj
                if p[1] == ",":
                    self.i += 1
                    continue
                if not self.is_member():
                    raise FeralJsonError(f"expected \"key\": value, found {p[1]!r}", p[2])
                self.member_into(obj)
        if tok == "[":
            items: List[Any] = []
            members: Optional[Obj] = None
            while True:
                p = self.peek()
                if p is None:
                    raise FeralJsonError("a list opened here is never closed", line)
                if p[1] == "]":
                    self.i += 1
                    if members is not None:
                        if items:
                            raise FeralJsonError("a list holds both plain values and \"key\": value members",
                                                 line)
                        return members
                    return items
                if p[1] == ",":
                    self.i += 1
                    continue
                if self.is_member():
                    if members is None:
                        members = Obj(line)
                    self.member_into(members)
                else:
                    items.append(self.value())
        if kind == "str":
            return _unquote(tok)
        if kind == "num":
            return float(tok) if any(c in tok for c in ".eE") else int(tok)
        if kind == "word":
            low = tok.lower()
            if low in ("true", "false"):
                return low == "true"
            if low == "null":
                return None
            return tok           # a bare word: kept as text
        raise FeralJsonError(f"unexpected {tok!r}", line)


def loads(text: str) -> Any:
    """Read a Feral JSON file. Raises FeralJsonError with the line where reading stopped."""
    toks = _tokens(text)
    p = _Parser(toks)
    if not toks:
        return Obj(1)
    if not p.is_member():
        v = p.value()
        while p.peek() is not None and p.peek()[1] == ",":
            p.i += 1
        if p.peek() is not None:
            raise FeralJsonError(f"more after the end of the data: {p.peek()[1]!r}", p.peek()[2])
        return v
    top = Obj(toks[0][2])
    while p.peek() is not None:
        if p.peek()[1] == ",":
            p.i += 1
            continue
        if not p.is_member():
            raise FeralJsonError(f"expected \"key\": value, found {p.peek()[1]!r}", p.peek()[2])
        p.member_into(top)
    return top


def looks_like(text: str) -> bool:
    """Whether a file is written in this form: its first word, past comments, is a quoted key, '{' or '['."""
    for raw in text.splitlines():
        s = raw.strip().lstrip("\ufeff")
        if not s or s.startswith((";", "//")):
            continue
        return s[0] in '"{['
    return False


def get(obj: Any, *path: str, default: Any = None) -> Any:
    """obj[path[0]][path[1]]..., or default where a step is missing or isn't an object."""
    cur = obj
    for k in path:
        if not isinstance(cur, dict) or k not in cur:
            return default
        cur = cur[k]
    return cur
