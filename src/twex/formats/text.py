"""Game text files: read for inspection, or kept exactly as they were except
where they are edited.

TextDoc, BOMS, EIGHT_BIT and _split are ported from M2EX Studio
(m2studio/formats/text.py) by KingSav3ge / Ian Cameron of T!DEMarch Studios,
https://github.com/KingSav3ge/M2EX-Studio, unchanged apart from being merged
into this module. The rest was written for this project.

The game's text files come in two families. The descr_* files are 8-bit
(Windows-1252 in practice; TextDoc reads them as Latin-1 so every byte
survives) with CRLF line ends, ';' comments and tabs or spaces as the author
left them. The data/text files are UTF-16 little-endian with a byte-order
mark. Mods mix in UTF-8 now and then, and line ends that change halfway down
a file.

TextDoc holds a file as a list of lines and the ending each one had. Reading
and writing an unchanged document gives back the same bytes, so a save that
edits three lines of descr_strat.txt changes three lines. Every writer in
this project goes through it.

read_text and clean_lines are for readers that only look: they decode
leniently and drop comments.
"""
from __future__ import annotations

import codecs
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Iterator, List, Optional, Tuple, Union

BOMS = (
    (codecs.BOM_UTF8, "utf-8"),
    (codecs.BOM_UTF16_LE, "utf-16-le"),
    (codecs.BOM_UTF16_BE, "utf-16-be"),
)

EIGHT_BIT = "latin-1"


@dataclass
class TextDoc:
    lines: List[str] = field(default_factory=list)
    endings: List[str] = field(default_factory=list)
    encoding: str = EIGHT_BIT
    bom: bytes = b""
    #: the ending given to lines added by an edit: whatever the file mostly uses
    newline: str = "\r\n"
    path: Optional[Path] = None
    #: bumped by every edit through the methods below, so readers can cache
    version: int = field(default=0, compare=False, repr=False)

    # -- reading and writing ---------------------------------------------
    @classmethod
    def decode(cls, data: bytes, path: Optional[Path] = None) -> "TextDoc":
        bom, encoding = b"", None
        for mark, enc in BOMS:
            if data.startswith(mark):
                bom, encoding = mark, enc
                break
        body = data[len(bom):]
        if encoding is None:
            encoding = EIGHT_BIT
        text = body.decode(encoding, errors="surrogateescape" if encoding.startswith("utf-8") else "strict")
        lines, endings = _split(text)
        crlf = sum(e == "\r\n" for e in endings)
        lf = sum(e == "\n" for e in endings)
        newline = "\n" if lf > crlf else "\r\n"
        return cls(lines, endings, encoding, bom, newline, path)

    @classmethod
    def read(cls, path: Union[str, Path]) -> "TextDoc":
        p = Path(path)
        return cls.decode(p.read_bytes(), p)

    @classmethod
    def new(cls, lines: Iterable[str] = (), utf16: bool = False, newline: str = "\r\n",
            final_newline: bool = True) -> "TextDoc":
        ls = list(lines)
        ends = [newline] * len(ls)
        if ls and not final_newline:
            ends[-1] = ""
        if utf16:
            return cls(ls, ends, "utf-16-le", codecs.BOM_UTF16_LE, newline)
        return cls(ls, ends, EIGHT_BIT, b"", newline)

    def encode(self) -> bytes:
        errors = "surrogateescape" if self.encoding.startswith("utf-8") else "strict"
        text = "".join(l + e for l, e in zip(self.lines, self.endings))
        try:
            body = text.encode(self.encoding, errors=errors)
        except UnicodeEncodeError:
            # a character the 8-bit file cannot hold: the game reads these
            # files as Windows-1252, so try that before giving up on it
            body = text.encode("cp1252", errors="replace")
        return self.bom + body

    def write(self, path: Union[str, Path, None] = None) -> None:
        Path(path or self.path).write_bytes(self.encode())

    def copy(self) -> "TextDoc":
        return TextDoc(list(self.lines), list(self.endings), self.encoding, self.bom,
                       self.newline, self.path)

    @property
    def text(self) -> str:
        return "".join(l + e for l, e in zip(self.lines, self.endings))

    @property
    def utf16(self) -> bool:
        return self.encoding.startswith("utf-16")

    # -- editing ---------------------------------------------------------
    def __len__(self) -> int:
        return len(self.lines)

    def set(self, i: int, line: str) -> None:
        self.lines[i] = line
        self.version += 1

    def insert(self, i: int, new_lines: Iterable[str]) -> None:
        """Insert lines before line ``i`` (``i == len`` appends). If the file
        had no newline after its last line, that line gets one first."""
        new = list(new_lines)
        if not new:
            return
        if i >= len(self.lines) and self.endings and self.endings[-1] == "":
            self.endings[-1] = self.newline
        self.lines[i:i] = new
        self.endings[i:i] = [self.newline] * len(new)
        self.version += 1

    def append(self, new_lines: Iterable[str]) -> None:
        self.insert(len(self.lines), new_lines)

    def delete(self, start: int, stop: int) -> None:
        """Delete lines ``start`` up to but not including ``stop``."""
        last_had_none = stop >= len(self.lines) and self.endings and self.endings[-1] == ""
        del self.lines[start:stop]
        del self.endings[start:stop]
        if last_had_none and self.endings:
            self.endings[-1] = ""
        self.version += 1

    def replace_span(self, start: int, stop: int, new_lines: Iterable[str]) -> None:
        """Replace lines ``start``..``stop-1`` with ``new_lines``."""
        new = list(new_lines)
        was_open_end = (stop >= len(self.lines) and bool(self.endings)
                        and self.endings[-1] == "")
        del self.lines[start:stop]
        del self.endings[start:stop]
        self.lines[start:start] = new
        self.endings[start:start] = [self.newline] * len(new)
        if was_open_end and self.endings and start + len(new) == len(self.lines):
            self.endings[-1] = ""
        self.version += 1

    def numbered(self) -> Iterator[Tuple[int, str]]:
        return enumerate(self.lines)


def _split(text: str) -> Tuple[List[str], List[str]]:
    lines: List[str] = []
    endings: List[str] = []
    pos = 0
    n = len(text)
    while pos < n:
        j = text.find("\n", pos)
        k = text.find("\r", pos)
        if j < 0 and k < 0:
            lines.append(text[pos:])
            endings.append("")
            break
        if k >= 0 and (j < 0 or k < j):
            if k + 1 < n and text[k + 1] == "\n":
                lines.append(text[pos:k])
                endings.append("\r\n")
                pos = k + 2
            else:                                   # a bare CR, kept as one
                lines.append(text[pos:k])
                endings.append("\r")
                pos = k + 1
        else:
            lines.append(text[pos:j])
            endings.append("\n")
            pos = j + 1
    return lines, endings


def read_text(path) -> str:
    data = Path(path).read_bytes()
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16")
    if data[:3] == b"\xef\xbb\xbf":
        return data[3:].decode("utf-8", "replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def strip_comment(line: str) -> str:
    i = line.find(";")
    return (line if i < 0 else line[:i]).strip()


def clean_lines(text: str) -> List[Tuple[int, str]]:
    """(1-based line number, text) for every line that isn't blank or a comment."""
    out = []
    for n, raw in enumerate(text.splitlines(), 1):
        s = strip_comment(raw)
        if s:
            out.append((n, s))
    return out


def indent_of(line: str) -> str:
    return line[:len(line) - len(line.lstrip())]
