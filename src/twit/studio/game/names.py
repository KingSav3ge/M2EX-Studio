"""The two files that name provinces and settlements.

text/imperial_campaign_regions_and_settlement_names.txt (UTF-16, a BOM, CRLF)
holds ``{Key}Display name`` lines: one for each province and one for each
settlement. Lines that are not entries (the generator's '¬' header, comments,
blanks) are kept where they are.

world/maps/campaign/<campaign>/descr_regions_and_settlement_name_lookup.txt
(8-bit) lists the same keys, one per line, province then settlement; the game
uses the order as its string index, so additions go on the end and removals
take out exactly their lines.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from ..formats.text import TextDoc

_ENTRY = re.compile(r"^\s*\{([^}]*)\}(.*)$")

NAMES_REL = "text/imperial_campaign_regions_and_settlement_names.txt"
LOOKUP_NAME = "descr_regions_and_settlement_name_lookup.txt"


class NamesFile:
    def __init__(self, doc: TextDoc):
        self.doc = doc

    @classmethod
    def read(cls, path: Path) -> "NamesFile":
        return cls(TextDoc.read(path))

    @classmethod
    def empty(cls) -> "NamesFile":
        return cls(TextDoc.new(["¬ Written by M2EX Studio"], utf16=True))

    def _index(self) -> Dict[str, int]:
        out: Dict[str, int] = {}
        for i, line in enumerate(self.doc.lines):
            m = _ENTRY.match(line)
            if m:
                out.setdefault(m.group(1), i)
        return out

    def _stamp(self):
        return (id(self.doc), id(self.doc.lines), len(self.doc.lines), self.doc.version)

    def entries(self) -> Dict[str, str]:
        """key -> shown text (the first entry for a key wins, as in the game).
        Kept until the document changes: a names file runs to thousands of
        lines and is asked about every province."""
        cache = getattr(self, "_cache", None)
        if cache is not None and cache[0] == self._stamp():
            return dict(cache[1])
        out: Dict[str, str] = {}
        for line in self.doc.lines:
            m = _ENTRY.match(line)
            if m:
                out.setdefault(m.group(1), m.group(2))
        self._cache = (self._stamp(), out)
        return dict(out)

    def get(self, key: str) -> Optional[str]:
        cache = getattr(self, "_cache", None)
        if cache is None or cache[0] != self._stamp():
            self.entries()
        return self._cache[1].get(key)

    def set(self, key: str, value: str) -> None:
        idx = self._index()
        if key in idx:
            self.doc.set(idx[key], f"{{{key}}}{value}")
        else:
            self.doc.append([f"{{{key}}}{value}"])

    def remove(self, key: str) -> None:
        idx = self._index()
        if key in idx:
            self.doc.delete(idx[key], idx[key] + 1)

    def rename_key(self, old: str, new: str) -> None:
        idx = self._index()
        if old in idx:
            value = _ENTRY.match(self.doc.lines[idx[old]]).group(2)
            self.doc.set(idx[old], f"{{{new}}}{value}")


class LookupFile:
    def __init__(self, doc: TextDoc):
        self.doc = doc

    @classmethod
    def read(cls, path: Path) -> "LookupFile":
        return cls(TextDoc.read(path))

    def keys(self) -> List[str]:
        return [l.strip() for l in self.doc.lines if l.strip()]

    def __contains__(self, key: str) -> bool:
        return key in self.keys()

    def add(self, keys: Iterable[str]) -> None:
        have = set(self.keys())
        new = [k for k in keys if k not in have]
        if not new:
            return
        # drop trailing blank lines so the new names follow the last one
        while self.doc.lines and not self.doc.lines[-1].strip():
            self.doc.delete(len(self.doc.lines) - 1, len(self.doc.lines))
        self.doc.append(new)

    def remove(self, keys: Iterable[str]) -> None:
        drop = set(keys)
        for i in range(len(self.doc.lines) - 1, -1, -1):
            if self.doc.lines[i].strip() in drop:
                self.doc.delete(i, i + 1)

    def rename(self, old: str, new: str) -> None:
        for i, l in enumerate(self.doc.lines):
            if l.strip() == old:
                self.doc.set(i, l.replace(old, new))


def twin_path(path: Path) -> Optional[Path]:
    """The other copy of a text file when a mod keeps both ``data/text/x.txt``
    and ``data/text/english/x.txt`` (M2EX loads the english folder's copy, and
    the root one too; keeping both in step means either reading is right)."""
    p = Path(path)
    if p.parent.name.lower() == "english" and p.parent.parent.name.lower() == "text":
        other = p.parent.parent / p.name
    elif p.parent.name.lower() == "text":
        other = p.parent / "english" / p.name
    else:
        return None
    return other if other.is_file() else None


def mirror_entries(old: bytes, new: bytes, twin: bytes) -> Optional[bytes]:
    """``twin`` with the same {key}value changes that turned ``old`` into
    ``new`` (keys added, changed or removed). None if nothing to change."""
    o = NamesFile(TextDoc.decode(old)).entries()
    n = NamesFile(TextDoc.decode(new)).entries()
    t = NamesFile(TextDoc.decode(twin))
    before = t.doc.encode()
    for k, v in n.items():
        if o.get(k) != v:
            t.set(k, v)
    for k in o:
        if k not in n:
            t.remove(k)
    after = t.doc.encode()
    return None if after == before else after
