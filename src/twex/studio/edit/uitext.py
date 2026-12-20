"""The game's text: the ``{key}value`` files in data/text (menu_english.txt,
tooltips.txt, strat.txt, shared.txt, campaign_descriptions.txt, ...).

Every text file the game can read is listed: the mod's own, and the game's
(loose, or in the packs as ``.txt.strings.bin``). Editing one the mod
doesn't have yet copies the game's into the mod first (a compiled one is
written out as the ``.txt`` a mod keeps). Entries are edited in place, so
the rest of the file, comments included, stays as it was; M2EX's
``text/english`` copy is written too.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from ..formats import stringsbin
from ..formats.text import TextDoc
from ..game.moddata import ModData
from .mapdoc import MapDoc, StudioError
from .save import FileChange, SavePlan, add_twins

_KEY = re.compile(r"^\s*\{([^}]*)\}")


def text_files(md: ModData) -> List[Tuple[str, str]]:
    """(file name, where) of every text file: 'mod', 'game' or 'pack'."""
    out: Dict[str, str] = {}
    for d in (md.text_dir(), md.data / "text"):
        if d.is_dir():
            for p in d.iterdir():
                if p.is_file() and p.name.lower().endswith(".txt"):
                    out.setdefault(p.name, "mod")
    for rel, where in md.list_files("text").items():
        name = rel.split("/")[-1]
        if rel.count("/") != 1:
            continue
        if name.endswith(".txt.strings.bin"):
            name = name[:-len(".strings.bin")]
        elif not name.endswith(".txt"):
            continue
        if name.lower() not in {k.lower() for k in out}:
            out[name] = where
    return sorted(out.items(), key=lambda x: x[0].lower())


class TextFile:
    """One text file, edited in memory."""

    def __init__(self, doc: MapDoc, name: str):
        self.doc, self.name = doc, name
        self.md = ModData(doc.mod.data)
        self.path = self.md.text_dir() / name
        if not self.path.is_file() and (self.md.data / "text" / name).is_file():
            self.path = self.md.data / "text" / name
        self.new = not self.path.is_file()
        if not self.new:
            self.text = TextDoc.read(self.path)
        else:
            self.path = self.md.data / "text" / name
            data = self.md.read_any(f"text/{name}")
            if data is None:
                binary = self.md.read_any(f"text/{name}.strings.bin")
                if binary is None:
                    raise StudioError(f"There's no {name} in the mod or the game.")
                data = stringsbin.to_txt(stringsbin.read(binary), "from the base game")
            self.text = _parse(data)
        self._orig = None if self.new else self.text.encode()
        self._index: Optional[Dict[str, Tuple[int, int]]] = None
        self._edited = False

    # -- reading ------------------------------------------------------------
    def _spans(self) -> Dict[str, Tuple[int, int]]:
        if self._index is None:
            lines = self.text.lines
            starts = [(i, m.group(1)) for i, ln in enumerate(lines) for m in [_KEY.match(ln)] if m]
            idx = {}
            for k, (i, key) in enumerate(starts):
                stop = starts[k + 1][0] if k + 1 < len(starts) else len(lines)
                while stop - 1 > i and (not lines[stop - 1].strip() or lines[stop - 1].lstrip().startswith("¬")):
                    stop -= 1
                idx.setdefault(key, (i, stop))
            self._index = idx
        return self._index

    def keys(self) -> List[str]:
        return list(self._spans())

    def get(self, key: str) -> Optional[str]:
        span = self._spans().get(key)
        if span is None:
            low = key.lower()
            span = next((v for k, v in self._spans().items() if k.lower() == low), None)
            if span is None:
                return None
        i, stop = span
        first = _KEY.sub("", self.text.lines[i], count=1)
        return "\n".join([first] + self.text.lines[i + 1:stop]).rstrip()

    def entries(self, find: str = "") -> List[Tuple[str, str]]:
        f = find.lower()
        out = []
        for k in self._spans():
            v = self.get(k) or ""
            if not f or f in k.lower() or f in v.lower():
                out.append((k, v))
        return out

    # -- editing ------------------------------------------------------------
    def set(self, key: str, value: str) -> None:
        if not key or "{" in key or "}" in key:
            raise StudioError("A key can't be empty or have { } in it.")
        new = value.replace("\r\n", "\n").split("\n")
        new[0] = "{" + key + "}" + new[0]
        span = self._spans().get(key)
        if span is None:
            self.text.append(new)
        else:
            self.text.replace_span(span[0], span[1], new)
        self._index = None
        self._edited = True

    def delete(self, key: str) -> None:
        span = self._spans().get(key)
        if span is None:
            raise StudioError(f"No {key}.")
        self.text.delete(span[0], span[1])
        self._index = None
        self._edited = True

    def unsaved(self) -> bool:
        if self._orig is None:
            return self._edited
        return self.text.encode() != self._orig

    def plan(self) -> SavePlan:
        p = SavePlan(self.doc.mod.root, f"edit {self.name}")
        data = self.text.encode()
        if not self.unsaved():
            return p
        p.changes.append(FileChange(self.doc.mod.rel(self.path), "create" if self._orig is None else "write",
                                    data, "the game's text, edited" if self._orig is None else "text edited"))
        add_twins(p, self.doc.mod.root)
        return p

    def saved(self) -> None:
        self._orig = self.text.encode()


def _parse(data: bytes) -> TextDoc:
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "x.txt"
        p.write_bytes(data)
        return TextDoc.read(p)
