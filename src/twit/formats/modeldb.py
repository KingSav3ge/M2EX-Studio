"""battle_models.modeldb (Medieval II and M2EX), read for checking.

The file is a Boost text archive. It opens with "22 serialization::archive"
and a few numbers, one of which is the number of model entries, and every
string in it is written as its length and then the string: "14 mailed_knights",
"57 unit_models/_units/...mesh". A length that doesn't match its string
makes the game read everything after it wrongly, and it stops on loading.

This reader doesn't follow the archive's layout field by field. It relies
only on the rule above: every word with a letter in it is a string, so the
number in front of it must be its length (a string with spaces in it takes
the words after it until the length is reached). That finds a wrong length
wherever it is, without knowing which field it sits in. The facts come from
Rovdyr's notes for A World in Total War (the modeldb is a length-prefixed
text archive whose counts and lengths must be recomputed by a script); the
code is new.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import List, Optional, Tuple

_NUMBER = re.compile(r"^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?(#\w+)?$")   # 1, -0.5, 1e-005, 1.#QNAN0
_LETTER = re.compile(r"[A-Za-z]")
ASSET_EXT = (".mesh", ".texture", ".dds", ".tga", ".spr")


@dataclass
class BadLength:
    line: int
    text: str            # the string as it stands (cut to 60 letters)
    given: Optional[int]  # the number in front of it, None when there is none
    actual: int


@dataclass
class ModelDbScan:
    header_ok: bool
    declared_entries: Optional[int]
    strings: int = 0
    bad: List[BadLength] = field(default_factory=list)
    paths: List[Tuple[str, int]] = field(default_factory=list)   # asset path, line
    trailing: List[BadLength] = field(default_factory=list)      # right, but the string ends in spaces


def _tokens(text: str) -> List[Tuple[str, int]]:
    out = []
    for n, raw in enumerate(text.split("\n"), 1):
        out += [(t, n) for t in raw.split()]
    return out


def _ends_in_spaces(raw: str, given: int, value: str) -> bool:
    """Whether a length longer than its string is right because it counts spaces after it: "6 spain  "
    is the six letters "spain " and the space every string is followed by."""
    pad = given - len(value)
    return pad > 0 and re.search(rf"(?<!\S){given} {re.escape(value)} {{{pad}}} ", raw) is not None


def scan(text: str) -> ModelDbScan:
    toks = _tokens(text)
    lines = text.split("\n")
    header_ok = len(toks) > 1 and toks[0][0] == "22" and toks[1][0] == "serialization::archive"
    declared = None
    if header_ok and len(toks) > 7 and toks[7][0].isdigit():
        declared = int(toks[7][0])
    out = ModelDbScan(header_ok, declared)
    i = 2 if header_ok else 0
    while i < len(toks):
        t, line = toks[i]
        if not _LETTER.search(t) or _NUMBER.match(t):
            i += 1
            continue
        out.strings += 1
        prev = toks[i - 1][0] if i > 0 else ""
        given = int(prev) if prev.isdigit() else None
        value, j = t, i
        if given is not None and given > len(value):
            # a string with spaces in it: take the next words while they fit. Only words with a
            # letter in them, so a length that is too long can't swallow the numbers after a string.
            while j + 1 < len(toks) and len(value) < given and _LETTER.search(toks[j + 1][0]) \
                    and not _NUMBER.match(toks[j + 1][0]):
                j += 1
                value += " " + toks[j][0]
        if given is not None and _ends_in_spaces(lines[line - 1], given, value):
            out.trailing.append(BadLength(line, value[:60], given, len(value)))
        elif given != len(value):
            out.bad.append(BadLength(line, t[:60], given, len(t)))
            j = i
        elif value.lower().endswith(ASSET_EXT) and ("/" in value or "\\" in value):
            out.paths.append((value.replace("\\", "/"), line))
        i = j + 1
    return out
