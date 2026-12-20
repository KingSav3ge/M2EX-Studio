"""Reading and writing the game's strings files the way the engine reads
them (see the package notes).

Written for this project.
"""
from __future__ import annotations

import codecs
from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Dict, List, Tuple

COMMENT = ("¬", "#")
LANGUAGES = ("english", "french", "german", "italian", "spanish", "russian", "polish", "czech", "hungarian",
             "chinese", "japanese", "korean", "portuguese", "turkish", "brazilian")
PLACEHOLDER = re.compile(r"%[0-9]*[sdSDfiuc]|\\n|\{\{|\[\[[^\]]*\]\]")


@dataclass
class Entry:
    key: str
    text: str
    line: int


@dataclass
class StringsFile:
    path: Path
    encoding: str
    entries: List[Entry] = field(default_factory=list)
    empty: List[Tuple[str, int]] = field(default_factory=list)       # keys the engine drops
    duplicates: List[Tuple[str, int, int]] = field(default_factory=list)
    unclosed: List[int] = field(default_factory=list)                # lines with '{' and no '}'

    def keys(self) -> Dict[str, Entry]:
        out: Dict[str, Entry] = {}
        for e in self.entries:
            out[e.key] = e              # the last one wins, as in the engine's map
        return out


def decode(raw: bytes) -> Tuple[str, str]:
    for bom, enc in ((codecs.BOM_UTF16_LE, "utf-16-le"), (codecs.BOM_UTF16_BE, "utf-16-be"),
                     (codecs.BOM_UTF8, "utf-8")):
        if raw.startswith(bom):
            return raw[len(bom):].decode(enc, "replace"), enc + " with BOM"
    if len(raw) > 2 and raw[1:2] == b"\0" and raw[0:1] != b"\0":
        return raw.decode("utf-16-le", "replace"), "utf-16-le without BOM"
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace"), "8-bit"


def parse(path) -> StringsFile:
    p = Path(path)
    text, enc = decode(p.read_bytes())
    sf = StringsFile(p, enc)
    first_seen: Dict[str, int] = {}
    # tag style: '{KEY}text', the text running to the next '{'
    pos = 0
    line_at = [0]
    for m in re.finditer(r"\n", text):
        line_at.append(m.end())

    def line_of(i: int) -> int:
        lo, hi = 0, len(line_at) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if line_at[mid] <= i:
                lo = mid
            else:
                hi = mid - 1
        return lo + 1

    while True:
        a = text.find("{", pos)
        if a < 0:
            break
        b = text.find("}", a + 1)
        nxt = text.find("{", a + 1)
        ln = line_of(a)
        # a '{' after a comment mark on its line belongs to the comment
        start = text.rfind("\n", 0, a) + 1
        if any(text[start:a].lstrip().startswith(c) for c in COMMENT):
            pos = a + 1
            continue
        if b < 0 or (0 <= nxt < b):
            sf.unclosed.append(ln)
            pos = a + 1
            continue
        key = text[a + 1:b].rstrip(" ")
        end = nxt if nxt >= 0 else len(text)
        raw = text[b + 1:end]
        val = []
        for ch in raw:
            if ch in COMMENT:
                break
            if ch in "\r\n\t\u2028\u2029":
                continue
            val.append(ch)
        value = "".join(val).replace("\\\\", "\\")
        if not key:
            pos = b + 1
            continue
        if not value.strip():
            sf.empty.append((key, ln))
        else:
            if key in first_seen:
                sf.duplicates.append((key, ln, first_seen[key]))
            first_seen.setdefault(key, ln)
            sf.entries.append(Entry(key, value, ln))
        pos = b + 1
    return sf


def encode(entries: List[Tuple[str, str]], header: str = "") -> bytes:
    """A strings file the way the game ships them: UTF-16 little-endian with its mark, CRLF, '{KEY}text'."""
    lines = []
    if header:
        lines += ["¬" + h for h in header.splitlines()]
    lines += ["{" + k + "}" + v for k, v in entries]
    return codecs.BOM_UTF16_LE + ("\r\n".join(lines) + "\r\n").encode("utf-16-le")


def placeholders(text: str) -> List[str]:
    return sorted(PLACEHOLDER.findall(text))
