"""The settings at the top of a script, as fields: read them, and change only their values.

A script template keeps what a modder may change in one table near its top (local CFG = { ... }, DATA or CONFIG) and in
plain capitals (local STEPS = 2). This reads those tables: numbers, texts, yes or no, short lists, and tables of them.
Everything else in the file, comments and spacing included, stays as it is.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Dict, List, Optional, Tuple

TABLES = ("DATA", "CFG", "CONFIG", "SETTINGS")
_TOKEN = re.compile(r"""
    (?P<space>\s+) | (?P<note>//[^\n]*|/\*.*?\*/|\#[^\n]*)
  | (?P<text>@"(?:[^"]|"")*" | "(?:\\.|[^"\\\n])*")
  | (?P<number>0[xX][0-9a-fA-F]+|(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?)
  | (?P<word>[A-Za-z_]\w*) | (?P<sign><-|.)""", re.X | re.S)
_CLOSE = {"{": "}", "[": "]", "(": ")"}
_ESC = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\", "'": "'"}


@dataclass
class Tok:
    kind: str
    text: str
    start: int
    stop: int


@dataclass
class Field:
    key: str                    # CFG.price, or CFG.rates.war for a table inside
    kind: str                   # number, text, yes/no, nothing or list
    value: object
    about: str
    start: int
    stop: int


def tokens(text: str) -> List[Tok]:
    return [Tok(m.lastgroup, m.group(), m.start(), m.end()) for m in _TOKEN.finditer(text) if m.lastgroup != "space"]


def _literal(ts: List[Tok]) -> Optional[Tuple[str, object]]:
    """The kind and value of one plain value, or None for anything worked out."""
    if len(ts) == 2 and ts[0].text == "-" and ts[1].kind == "number":
        got = _literal(ts[1:])
        return got and (got[0], -got[1])
    if len(ts) != 1:
        return None
    t = ts[0]
    if t.kind == "number":
        s = t.text
        return "number", int(s, 16) if s[:2].lower() == "0x" else float(s) if re.search(r"[.eE]", s) else int(s)
    if t.kind == "text":
        if t.text[0] == "@":
            return "text", t.text[2:-1].replace('""', '"')
        return "text", re.sub(r"\\(.)", lambda m: _ESC.get(m.group(1), m.group(0)), t.text[1:-1])
    if t.text in ("true", "false"):
        return "yes/no", t.text == "true"
    return ("nothing", None) if t.text == "null" else None


def write(kind: str, value) -> str:
    """A value as Squirrel."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        if value != value or value in (float("inf"), float("-inf")):
            raise ValueError("a setting can't be endless")
        return repr(value)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(write("", v) for v in value) + "]"
    s = str(value)
    for a, b in (("\\", "\\\\"), ('"', '\\"'), ("\n", "\\n"), ("\r", ""), ("\t", "\\t")):
        s = s.replace(a, b)
    return f'"{s}"'


class _Reader:
    def __init__(self, text: str):
        self.text, self.all = text, tokens(text)
        self.fields: List[Field] = []

    def end(self, i: int) -> int:
        """The place after the bracket that closes the one at i."""
        deep = 0
        while i < len(self.all):
            t = self.all[i]
            if t.kind == "sign":
                deep += (t.text in "{[(") - (t.text in ")]}")
                if deep == 0:
                    return i + 1
            i += 1
        raise ValueError("a bracket isn't closed")

    def value(self, i: int) -> Tuple[List[int], int]:
        """The tokens of the value that starts at i, and the place after it."""
        got: List[int] = []
        while i < len(self.all):
            t = self.all[i]
            if t.kind == "note":
                i += 1
                continue
            if t.kind == "sign" and t.text in ",;}])":
                break
            if got and "\n" in self.text[self.all[got[-1]].stop:t.start]:
                last = self.all[got[-1]]
                if not (last.kind == "sign" and last.text not in "}])" or t.kind == "sign" and t.text not in "{[(-"):
                    break                                               # the next entry, with no comma between
            if t.kind == "sign" and t.text in "{[(":
                j = self.end(i)
                got += [k for k in range(i, j) if self.all[k].kind != "note"]
                i = j
            else:
                got.append(i)
                i += 1
        return got, i

    def about(self, first: int, last: int) -> str:
        """The remark behind the value on its line, or the lines above that hold only remarks."""
        stop, line = self.all[last].stop, self.text.find("\n", self.all[last].stop)
        line = len(self.text) if line < 0 else line
        for t in self.all[last + 1:last + 4]:
            if t.start > line:
                break
            if t.kind == "note" and not self.text[stop:t.start].strip(" \t,;"):
                return self.clean([t.text])
        above, k = [], first - 1
        below = self.all[first].start
        while k >= 0 and self.all[k].kind == "note":
            t = self.all[k]
            alone = not self.text[self.text.rfind("\n", 0, t.start) + 1:t.start].strip()
            if not alone or self.text[t.stop:below].count("\n") > 1:
                break
            if k == 0 and "\n" not in self.text[:t.start].strip():
                return ""                                               # the file's own heading, not about this setting
            above.insert(0, t.text)
            below, k = t.start, k - 1
        return self.clean(above)

    @staticmethod
    def clean(notes: List[str]) -> str:
        return re.sub(r"\s+", " ", " ".join(re.sub(r"^(//+|#+|/\*+)|\*+/$", "", n).strip(" -=") for n in notes)).strip()[:300]

    def add(self, key: str, first: int, got: List[int], deep: int = 0) -> None:
        ts = [self.all[k] for k in got]
        if not ts:
            return
        one = _literal(ts)
        if one is None and ts[0].text == "[":
            items, cur, ok = [], [], True
            for t in ts[1:-1]:
                if t.text == "," and t.kind == "sign":
                    items.append(cur)
                    cur = []
                else:
                    cur.append(t)
            items += [cur] if cur else []
            vals = [_literal(x) for x in items]
            if all(vals) and len(vals) <= 60:
                one = ("list", [v for _k, v in vals])
        if one is None and ts[0].text == "{" and self.all[got[0]] is ts[0] and deep < 3:
            self.table(got[0], key, deep + 1)
            return
        if one is not None:
            self.fields.append(Field(key, one[0], one[1], self.about(first, got[-1]), ts[0].start, ts[-1].stop))

    def table(self, i: int, name: str, deep: int = 0) -> None:
        stop, i = self.end(i) - 1, i + 1
        while i < stop:
            t = self.all[i]
            if t.kind == "note" or t.text in ",;":
                i += 1
                continue
            if t.text == "function":
                while self.all[i].text != "{" and i < stop:
                    i = self.end(i) if self.all[i].text == "(" else i + 1
                i = self.end(i) if i < stop else stop
                continue
            first, key = i, None
            if t.kind in ("word", "text"):
                key, i = t.text if t.kind == "word" else str(_literal([t])[1]), i + 1
            elif t.text == "[":
                j = self.end(i)
                one = _literal(self.all[i + 1:j - 1])
                key, i = None if one is None else str(one[1]), j
            else:
                i += 1
                continue
            if i >= stop or self.all[i].text not in ("=", ":", "<-"):
                continue
            got, i = self.value(i + 1)
            if key is not None:
                self.add(f"{name}.{key}", first, got, deep)

    def read(self) -> List[Field]:
        i, deep = 0, 0
        while i < len(self.all):
            t = self.all[i]
            if t.kind == "sign" and t.text in "{[(":
                i = self.end(i)
                continue
            if t.text in ("local", "const", "let") and i + 3 < len(self.all) and self.all[i + 2].text == "=":
                name = self.all[i + 1].text
                if name in TABLES and self.all[i + 3].text == "{":
                    self.table(i + 3, name)
                elif re.fullmatch(r"[A-Z][A-Z0-9_]+", name):
                    got, j = self.value(i + 3)
                    if got and (_literal([self.all[k] for k in got]) or [None])[0] in ("number", "text", "yes/no"):
                        self.add(name, i, got)
                    i = max(j, i + 3)
                    continue
                i += 3
                continue
            i += 1
        return self.fields


def rows(text: str) -> List[dict]:
    return [{"setting": f.key, "value": f.value, "kind": f.kind, "about": f.about} for f in read(text)]


def read(text: str) -> List[Field]:
    """Every setting of a script, in the file's order."""
    return _Reader(text).read()


def _wanted(f: Field, new):
    """new as the kind the setting has; texts from a command or a field are understood."""
    if isinstance(new, str) and f.kind != "text":
        s = new.strip()
        one = _literal([t for t in tokens(s)])
        if f.kind == "list" and s.startswith("["):
            got = _Reader("local CFG = { x = " + s + "\n}").read()
            one = (got[0].kind, got[0].value) if got else None
        if one is None and f.kind == "yes/no" and s.lower() in ("yes", "no", "on", "off"):
            one = ("yes/no", s.lower() in ("yes", "on"))
        if one is None and f.kind == "nothing":
            one = ("text", new)
        if one is None:
            raise ValueError(f"{f.key} is a {f.kind}; {new!r} isn't one")
        new = one[1]
    kind = ("nothing" if new is None else "yes/no" if isinstance(new, bool) else "number" if isinstance(new, (int, float)) else
            "list" if isinstance(new, (list, tuple)) else "text")
    if f.kind != "nothing" and kind != f.kind:
        raise ValueError(f"{f.key} is a {f.kind}; {new!r} isn't one")
    return new


def change(text: str, values: Dict[str, object]) -> Tuple[str, List[str]]:
    """The script with other values, and what was changed. A key may leave out the table's name when only one fits."""
    fields = read(text)
    by = {f.key: f for f in fields}
    edits, said = {}, []
    for key, new in values.items():
        f = by.get(key)
        if f is None:
            near = [x for x in fields if x.key.split(".", 1)[-1] == key or x.key.lower() == key.lower()]
            if len(near) != 1:
                raise ValueError(f"no setting {key}; there are {', '.join(list(by)[:25]) or 'none'}")
            f = near[0]
        new = _wanted(f, new)
        if new == f.value and isinstance(new, bool) == isinstance(f.value, bool):
            continue
        if f.kind == "number" and isinstance(f.value, float) and isinstance(new, int):
            new = float(new)                                    # 5.0 / 2 is 2.5 in Squirrel, 5 / 2 is 2
        edits[f.start] = (f.stop, write(f.kind, new))
        said.append(f"{f.key}: {write(f.kind, f.value)} becomes {write(f.kind, new)}")
    for start in sorted(edits, reverse=True):
        stop, new = edits[start]
        text = text[:start] + new + text[stop:]
    return text, said
