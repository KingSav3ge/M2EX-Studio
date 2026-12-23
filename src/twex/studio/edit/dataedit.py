"""Editing the mod's data files: units (export_descr_unit.txt), buildings
(export_descr_buildings.txt), traits (export_descr_character_traits.txt)
and ancillaries (export_descr_ancillaries.txt), with the text each one shows
in game (export_units, export_buildings, export_VnVs, export_ancillaries).

A :class:`DataSession` holds one file and its text table in memory. Entries
are blocks, each from its header line (``type``, ``building``, ``Trait`` /
``Trigger``, ``Ancillary`` / ``Trigger``) to the next. Everything is edited
line by line, so lines nobody touched - comments, tabs, the odd spacing -
come back exactly as they were. Nothing is written until :meth:`plan`
gives a :class:`SavePlan` to review; edits in the session can be undone.

What each kind of entry may hold, and the checks on it, are in
:mod:`twex.studio.edit.dataschema`.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from ..formats.text import TextDoc, indent_of, strip_comment
from ..game.moddata import BlockFile, ModData
from .mapdoc import MapDoc, StudioError
from .save import FileChange, SavePlan, add_twins


@dataclass(frozen=True)
class Kind:
    key: str
    label: str                  # "Units"
    file: str                   # relative to data
    header: str                 # regex; group 1 is the entry's name
    strings: str                # the text table, in data/text
    heads: Tuple[str, ...]      # the header words, first is the main one


KINDS: Dict[str, Kind] = {
    "units": Kind("units", "Units", "export_descr_unit.txt", r"^type\s+(.+?)\s*$", "export_units.txt",
                  ("type",)),
    "buildings": Kind("buildings", "Buildings", "export_descr_buildings.txt", r"^(building\s+[^\s;{]+)",
                      "export_buildings.txt", ("building",)),
    "traits": Kind("traits", "Traits", "export_descr_character_traits.txt",
                   r"^((?:Trait|Trigger)\s+[^\s;]+)", "export_VnVs.txt", ("Trait", "Trigger")),
    "ancillaries": Kind("ancillaries", "Ancillaries", "export_descr_ancillaries.txt",
                        r"^((?:Ancillary|Trigger)\s+[^\s;]+)", "export_ancillaries.txt", ("Ancillary", "Trigger")),
}


@dataclass
class Line:
    at: int                     # line number in the file
    key: str
    value: str
    comment: str                # with its ';', or ""
    indent: str


@dataclass
class Level:
    """One level of a building: its header line, braces and body."""
    name: str
    settlement: str             # city / castle
    header: int
    open: int
    close: int
    requires: str


@dataclass
class Pool:
    at: int
    unit: str
    initial: str
    per_turn: str
    maximum: str
    experience: str
    requires: str


_POOL = re.compile(r'^(\s*)recruit_pool\s+"([^"]*)"\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s*(.*?)\s*$')


def split_line(raw: str) -> Tuple[str, str, str, str]:
    """(indent, key, value, comment) of a ``key value ; comment`` line."""
    body, sep, rest = raw.partition(";")
    comment = sep + rest if sep else ""
    ind = indent_of(body)
    words = body.strip().split(None, 1)
    if not words:
        return ind, "", "", comment
    return ind, words[0], (words[1].strip() if len(words) > 1 else ""), comment


def join_line(indent: str, key: str, value: str, comment: str = "", width: int = 17) -> str:
    """A ``key value`` line laid out the way the game's own files are: the
    value in a column after the key (at least one space)."""
    gap = " " * max(1, width - len(key)) if value != "" else ""
    out = f"{indent}{key}{gap}{value}"
    if comment:
        out += ("  " if out.strip() else "") + comment
    return out


class DataSession:
    """One data file and its text table, edited in memory."""

    def __init__(self, doc: MapDoc, kind: str):
        if kind not in KINDS:
            raise StudioError(f"There's no editor for {kind}.")
        self.doc, self.kind = doc, KINDS[kind]
        self.md = ModData(doc.mod.data)
        self.path = doc.mod.data / self.kind.file
        if not self.path.is_file():
            raise StudioError(f"This mod has no {self.kind.file} of its own (the game uses its own copy). "
                              f"Copy one in first - File > New mod folder can fill it from the base game.")
        self.text = TextDoc.read(self.path)
        self.blocks = BlockFile(self.text, self.kind.header)
        self.strings_path = self.md.text_dir() / self.kind.strings
        self.strings = (TextDoc.read(self.strings_path) if self.strings_path.is_file()
                        else TextDoc.new(["¬ Written by M2EX Studio"], utf16=True))
        self._orig = (self.text.encode(), self.strings.encode())
        self._undo: List[Tuple[List[str], List[str], List[str], List[str], str]] = []
        self._redo: List[Tuple[List[str], List[str], List[str], List[str], str]] = []
        self._skeys: Optional[Dict[str, Tuple[int, int]]] = None

    # -- the entries ------------------------------------------------------
    def names(self) -> List[str]:
        return self.blocks.names()

    def label(self, name: str) -> Tuple[str, str]:
        """(kind word, short name): ("Trigger", "AlignSeason"); ("", name)
        for units."""
        if self.kind.key == "units":
            return "", name
        w = name.split(None, 1)
        return w[0], (w[1] if len(w) > 1 else "")

    def short(self, name: str) -> str:
        return self.label(name)[1]

    def block(self, name: str):
        b = self.blocks.get(name)
        if b is None:
            raise StudioError(f"There's no {name} in {self.kind.file}.")
        return b

    def block_text(self, name: str) -> str:
        return "\n".join(self.block(name).lines())

    def lines(self, name: str) -> List[Line]:
        """The block's ``key value`` lines (not the header, blanks or comments)."""
        b = self.block(name)
        out = []
        for i in range(b.start + 1, b.stop):
            ind, key, value, comment = split_line(self.text.lines[i])
            if key:
                out.append(Line(i, key, value, comment, ind))
        return out

    def values(self, name: str, key: str) -> List[str]:
        return [ln.value for ln in self.lines(name) if ln.key == key]

    def value(self, name: str, key: str) -> Optional[str]:
        v = self.values(name, key)
        return v[0] if v else None

    # -- undo -------------------------------------------------------------
    def _step(self, label: str) -> None:
        self._undo.append((list(self.text.lines), list(self.text.endings),
                           list(self.strings.lines), list(self.strings.endings), label))
        self._redo.clear()
        if len(self._undo) > 200:
            del self._undo[0]

    def _swap(self, src, dst) -> str:
        lines, ends, slines, sends, label = src.pop()
        dst.append((list(self.text.lines), list(self.text.endings),
                    list(self.strings.lines), list(self.strings.endings), label))
        self.text.lines[:], self.text.endings[:] = lines, ends
        self.strings.lines[:], self.strings.endings[:] = slines, sends
        self.text.version += 1
        self.strings.version += 1
        self._changed()
        return label

    def undo(self) -> Optional[str]:
        return self._swap(self._undo, self._redo) if self._undo else None

    def redo(self) -> Optional[str]:
        return self._swap(self._redo, self._undo) if self._redo else None

    def can_undo(self) -> bool:
        return bool(self._undo)

    def can_redo(self) -> bool:
        return bool(self._redo)

    def _changed(self) -> None:
        self.blocks.index()
        self._skeys = None

    def unsaved(self) -> bool:
        return (self.text.encode(), self.strings.encode()) != self._orig

    # -- editing lines ----------------------------------------------------
    def set_value(self, name: str, at: int, value: str, key: Optional[str] = None) -> None:
        """Change the value (and optionally the key) of line ``at``, keeping
        its indent, its column and its comment."""
        b = self.block(name)
        if not b.start < at < b.stop:
            raise StudioError("That line isn't in this entry.")
        raw = self.text.lines[at]
        ind, old_key, old_value, comment = split_line(raw)
        key = key or old_key
        self._step(f"{name}: {key}")
        if key == old_key and old_value:
            # keep the spacing between key and value as it was
            body = raw.split(";", 1)[0]
            m = re.match(r"^(\s*\S+)(\s+)", body)
            gap = m.group(2) if m else " "
            new = f"{ind}{key}{gap}{value}"
            tail = body[len(body.rstrip()):] if comment else ""
            new += (tail or ("  " if comment else "")) + comment
        else:
            new = join_line(ind, key, value, comment)
        self.text.set(at, new)
        self._changed()

    def add_line(self, name: str, key: str, value: str = "", after: Optional[int] = None) -> int:
        """Add ``key value`` to the entry: after line ``after``, else after
        the last line with the same key, else at the end. Returns its line."""
        b = self.block(name)
        lines = self.lines(name)
        if after is None:
            same = [ln.at for ln in lines if ln.key == key]
            after = same[-1] if same else self._place(name, key, lines[-1].at if lines else b.start)
        ind = indent_of(self.text.lines[after]) if after > b.start else (lines[0].indent if lines else "")
        self._step(f"{name}: add {key}")
        self.text.insert(after + 1, [join_line(ind, key, value)])
        self._changed()
        return after + 1

    def _place(self, name: str, key: str, last: int) -> int:
        """The line a new unit line goes after: the engine reads a unit's lines in a fixed order."""
        if self.kind.key != "units":
            return last
        from ...ex.units import _order
        from .dataschema import soldiers_block
        rank, inside = _order("m2ex"), soldiers_block(self, name)[0]
        if key not in rank:
            return last
        before = [ln for ln in self.lines(name) if ln.at not in inside and rank.get(ln.key, len(rank)) <= rank[key]]
        if not before:
            return self.block(name).start
        return inside[-1] if before[-1].key == "soldiers" and inside else before[-1].at

    def remove_line(self, name: str, at: int) -> None:
        b = self.block(name)
        if not b.start < at < b.stop:
            raise StudioError("That line isn't in this entry.")
        self._step(f"{name}: remove {split_line(self.text.lines[at])[1]}")
        self.text.delete(at, at + 1)
        self._changed()

    def set_block_text(self, name: str, text: str) -> str:
        """Replace the whole entry with ``text``; returns its (maybe new) name."""
        new_lines = text.replace("\r\n", "\n").split("\n")
        while new_lines and not new_lines[-1].strip():
            new_lines.pop()
        if not new_lines:
            raise StudioError("An entry can't be empty; use Delete to remove it.")
        m = re.compile(self.kind.header).match(strip_comment(new_lines[0]))
        if not m:
            raise StudioError(f"The first line has to be the entry's header ({' / '.join(self.kind.heads)} "
                              f"and the name).")
        new_name = m.group(1).strip()
        if new_name.lower() != name.lower() and self.blocks.get(new_name) is not None:
            raise StudioError(f"There's already a {new_name}.")
        # a header line in the middle would split the entry
        rx = re.compile(self.kind.header)
        for ln in new_lines[1:]:
            if rx.match(strip_comment(ln)):
                raise StudioError(f"The line '{ln.strip()}' would start another entry; add it with New instead.")
        b = self.block(name)
        self._step(f"edit {new_name}")
        self.text.replace_span(b.start, b.stop, new_lines)
        self._changed()
        return new_name

    # -- whole entries ----------------------------------------------------
    def add_entry(self, lines: Sequence[str], after: Optional[str] = None, step: bool = True) -> str:
        """Add an entry (its lines, header first) after ``after`` or at the end."""
        m = re.compile(self.kind.header).match(strip_comment(lines[0]))
        if not m:
            raise StudioError("A new entry has to start with its header line.")
        name = m.group(1).strip()
        if self.blocks.get(name) is not None:
            raise StudioError(f"There's already a {name}.")
        if step:
            self._step(f"new {name}")
        if after is not None:
            b = self.block(after)
            self.text.insert(b.stop, [""] + list(lines))
        else:
            if self.text.lines and self.text.lines[-1].strip():
                self.text.append([""])
            self.text.append(list(lines))
        self._changed()
        return name

    def header_for(self, word: str, short: str) -> str:
        if self.kind.key == "units":
            return f"type             {short}"
        return f"{word} {short}"

    def new_entry(self, short: str, word: Optional[str] = None) -> str:
        from .dataschema import template
        word = word or self.kind.heads[0]
        self._check_short(short)
        lines = template(self, word, short)
        return self.add_entry(lines)

    def duplicate(self, name: str, short: str) -> str:
        """A copy of ``name`` called ``short``, right after it, with its text
        entries copied under the new name too."""
        self._check_short(short)
        word, old_short = self.label(name)
        lines = list(self.block(name).lines())
        lines[0] = self._rename_header(lines[0], short)
        if self.kind.key == "units":
            # a unit's text is found by its dictionary name: give the copy its own
            for i, ln in enumerate(lines):
                ind, key, value, comment = split_line(ln)
                if key == "dictionary":
                    new_dic = re.sub(r"\W+", "_", short).strip("_")
                    lines[i] = join_line(ind, key, new_dic, comment)
        elif word == "Ancillary":
            # its text keys follow its name
            for i, ln in enumerate(lines):
                ind, key, value, comment = split_line(ln)
                if key in ("Description", "EffectsDescription") and value.lower().startswith(old_short.lower()):
                    lines[i] = join_line(ind, key, short + value[len(old_short):], comment)
        word = self.label(name)[0]
        new_name = f"{word} {short}" if word else short
        if self.blocks.get(new_name) is not None:
            raise StudioError(f"There's already a {new_name}.")
        self._step(f"copy {name} as {new_name}")        # one step for the copy and its text
        new = self.add_entry(lines, after=name, step=False)
        old_keys, new_keys = self.string_keys(name, of_copy=new)
        for ok, nk in zip(old_keys, new_keys):
            v = self.string(ok)
            if v is not None and self.string(nk) is None:
                self._set_string(nk, v)
        return new

    def rename(self, name: str, short: str) -> str:
        self._check_short(short)
        b = self.block(name)
        new_header = self._rename_header(self.text.lines[b.start], short)
        word = self.label(name)[0]
        new_name = f"{word} {short}" if word else short
        if self.blocks.get(new_name) is not None:
            raise StudioError(f"There's already a {new_name}.")
        self._step(f"rename {name} to {new_name}")
        self.text.set(b.start, new_header)
        self._changed()
        return new_name

    def delete(self, name: str) -> None:
        b = self.block(name)
        stop = b.stop
        while stop < len(self.text.lines) and not self.text.lines[stop].strip():
            stop += 1
        self._step(f"delete {name}")
        self.text.delete(b.start, stop)
        self._changed()

    def _check_short(self, short: str) -> None:
        if not short or not short.strip():
            raise StudioError("Give it a name.")
        if self.kind.key != "units" and re.search(r"\s", short):
            raise StudioError("The name can't have spaces in it.")
        if ";" in short or "{" in short or "}" in short or '"' in short:
            raise StudioError("The name can't have ; { } or quotes in it.")

    def _rename_header(self, header: str, short: str) -> str:
        if self.kind.key == "units":
            ind, key, value, comment = split_line(header)
            return join_line(ind, key, short, comment)
        body, sep, rest = header.partition(";")
        m = re.match(r"^(\s*\S+\s+)(\S+)(.*)$", body)
        return m.group(1) + short + m.group(3) + sep + rest

    # -- uses elsewhere ---------------------------------------------------
    def uses(self, name: str, limit: int = 400) -> List[Tuple[str, int, str]]:
        """Where else the entry's name appears: (file, line number, line), in
        the mod's text files under data (not the text tables)."""
        short = self.short(name)
        if self.kind.key == "buildings":
            words = [short] + [lv.name for lv in self.levels(name)]
        else:
            words = [short]
        rx = re.compile(r"(?<![\w-])(" + "|".join(re.escape(w) for w in words) + r")(?![\w-])", re.IGNORECASE)
        out: List[Tuple[str, int, str]] = []
        for p in sorted(self.md.data.rglob("*.txt")):
            if "/text/" in p.as_posix().lower() or p == self.path or p.stat().st_size > 30_000_000:
                continue
            try:
                lines = TextDoc.read(p).lines
            except Exception:
                continue
            for i, ln in enumerate(lines):
                if rx.search(strip_comment(ln)):
                    out.append((p.relative_to(self.doc.mod.root).as_posix(), i + 1, ln.strip()))
                    if len(out) >= limit:
                        return out
        # within the same file, outside the entry itself
        b = self.block(name)
        for i, ln in enumerate(self.text.lines):
            if not b.start <= i < b.stop and rx.search(strip_comment(ln)):
                out.append((self.doc.mod.rel(self.path), i + 1, ln.strip()))
                if len(out) >= limit:
                    break
        return out

    # -- buildings: levels and recruitment --------------------------------
    def levels(self, name: str) -> List[Level]:
        b = self.block(name)
        lines = self.text.lines
        out: List[Level] = []
        names: List[str] = []
        i = b.start + 1
        depth = 0
        lv_depth = None
        while i < b.stop:
            t = strip_comment(lines[i])
            w = t.split()
            if w[:1] == ["levels"] and lv_depth is None:
                names = w[1:]
                lv_depth = depth
            elif lv_depth is not None and depth == lv_depth + 1 and w and w[0] in names:
                rest = t.split(None, 1)[1] if len(w) > 1 else ""
                settle = w[1] if len(w) > 1 and w[1] in ("city", "castle") else ""
                req = rest[len(settle):].strip() if settle else rest
                # its body: from the next "{" to the matching "}"
                j = i + 1
                while j < b.stop and not strip_comment(lines[j]).startswith("{"):
                    j += 1
                d, k = 0, j
                while k < b.stop:
                    tt = strip_comment(lines[k])
                    d += tt.count("{") - tt.count("}")
                    if d <= 0 and k > j or (d == 0 and k == j and "}" in tt):
                        break
                    k += 1
                out.append(Level(w[0], settle, i, j, min(k, b.stop - 1), req))
                i = k + 1
                continue
            depth += t.count("{") - t.count("}")
            i += 1
        return out

    def level_names(self, name: str) -> List[str]:
        for ln in self.lines(name):
            if ln.key == "levels":
                return ln.value.split()
        return []

    def pools(self, name: str, level: str) -> List[Pool]:
        lv = next((x for x in self.levels(name) if x.name == level), None)
        if lv is None:
            return []
        out = []
        for i in range(lv.open, lv.close + 1):
            m = _POOL.match(self.text.lines[i].split(";", 1)[0])
            if m:
                out.append(Pool(i, m.group(2), m.group(3), m.group(4), m.group(5), m.group(6), m.group(7)))
        return out

    def set_pool(self, name: str, pool: Pool) -> None:
        """Rewrite the recruit_pool line ``pool.at`` from ``pool``."""
        raw = self.text.lines[pool.at]
        m = _POOL.match(raw.split(";", 1)[0])
        if not m:
            raise StudioError("That line isn't a recruit_pool line.")
        comment = ";" + raw.split(";", 1)[1] if ";" in raw else ""
        self._step(f"{self.short(name)}: recruit {pool.unit}")
        self.text.set(pool.at, self._pool_line(m.group(1), pool) + (("  " + comment) if comment else ""))
        self._changed()

    @staticmethod
    def _pool_line(indent: str, p: Pool) -> str:
        line = f'{indent}recruit_pool "{p.unit}" {p.initial} {p.per_turn} {p.maximum} {p.experience}'
        return line + (f" {p.requires}" if p.requires.strip() else "")

    def add_pool(self, name: str, level: str, pool: Pool) -> int:
        """Add a recruit_pool line to the level's capability block (made if
        the level has none)."""
        lv = next((x for x in self.levels(name) if x.name == level), None)
        if lv is None:
            raise StudioError(f"{level} isn't a level of {self.short(name)}.")
        lines = self.text.lines
        cap = next((i for i in range(lv.open, lv.close) if strip_comment(lines[i]) == "capability"), None)
        self._step(f"{self.short(name)}: recruit {pool.unit} at {level}")
        if cap is None:
            ind = indent_of(lines[lv.open]) + "    "
            new = [f"{ind}capability", f"{ind}{{", self._pool_line(ind + "    ", pool), f"{ind}}}"]
            self.text.insert(lv.open + 1, new)
            at = lv.open + 3
        else:
            open_ = next(i for i in range(cap, lv.close) if strip_comment(lines[i]).startswith("{"))
            d, k = 0, open_
            while k <= lv.close:
                tt = strip_comment(lines[k])
                d += tt.count("{") - tt.count("}")
                if d == 0:
                    break
                k += 1
            ind = indent_of(lines[open_]) + "    "
            existing = [i for i in range(open_, k) if _POOL.match(lines[i].split(";", 1)[0])]
            at = (existing[-1] + 1) if existing else open_ + 1
            if existing:
                ind = _POOL.match(lines[existing[-1]].split(";", 1)[0]).group(1)
            self.text.insert(at, [self._pool_line(ind, pool)])
        self._changed()
        return at

    def remove_pool(self, name: str, pool: Pool) -> None:
        if not _POOL.match(self.text.lines[pool.at].split(";", 1)[0]):
            raise StudioError("That line isn't a recruit_pool line.")
        self._step(f"{self.short(name)}: stop recruiting {pool.unit}")
        self.text.delete(pool.at, pool.at + 1)
        self._changed()

    # -- the text table ---------------------------------------------------
    def _string_index(self) -> Dict[str, Tuple[int, int]]:
        """key (lower case) -> (first line, one past its last line)."""
        if self._skeys is None:
            idx: Dict[str, Tuple[int, int]] = {}
            lines = self.strings.lines
            starts = []
            for i, ln in enumerate(lines):
                m = re.match(r"^\s*\{([^}]*)\}", ln)
                if m:
                    starts.append((i, m.group(1).strip()))
            for k, (i, key) in enumerate(starts):
                stop = starts[k + 1][0] if k + 1 < len(starts) else len(lines)
                # trailing blank lines and ¬ comment lines belong to no entry
                while stop - 1 > i and (not lines[stop - 1].strip() or lines[stop - 1].lstrip().startswith("¬")):
                    stop -= 1
                idx.setdefault(key.lower(), (i, stop))
            self._skeys = idx
        return self._skeys

    def string(self, key: str) -> Optional[str]:
        span = self._string_index().get(key.lower())
        if span is None:
            return None
        i, stop = span
        first = re.sub(r"^\s*\{[^}]*\}", "", self.strings.lines[i], count=1)
        return "\n".join([first] + self.strings.lines[i + 1:stop]).rstrip()

    def has_strings(self) -> bool:
        """The text table is on disk, or has been written to since."""
        return self.strings_path.is_file() or bool(self._string_index())

    def set_string(self, key: str, value: str) -> None:
        self._step(f"text {key}")
        self._set_string(key, value)

    def _set_string(self, key: str, value: str) -> None:
        new = value.replace("\r\n", "\n").split("\n")
        new[0] = "{" + key + "}" + new[0]
        span = self._string_index().get(key.lower())
        if span is None:
            self.strings.append(new)
        else:
            self.strings.replace_span(span[0], span[1], new)
        self._skeys = None

    def write_effects(self, name: str) -> List[Tuple[str, str]]:
        """The effects text of a trait's levels or an ancillary, written from its Effect lines (one undo step):
        [(key, text)] of those that changed."""
        from ...campaign import effects
        b = self.block(name)
        got = []
        for lv in effects.levels("\n".join(self.text.lines[b.start:b.stop])):
            text = effects.describe(lv.effects)
            if text and self.string(lv.key) != text:
                got.append((lv.key, text))
        if got:
            self._step(f"{self.short(name)}: effects text")
            for key, text in got:
                self._set_string(key, text)
        return got

    def string_keys(self, name: str, of_copy: Optional[str] = None) -> Tuple[List[str], List[str]]:
        """The text keys an entry shows in game, and (with ``of_copy``) the
        same keys for a copy called that."""
        from .dataschema import string_keys
        keys = string_keys(self, name)
        if of_copy is None:
            return keys, []
        return keys, string_keys(self, of_copy)

    # -- checks and saving ------------------------------------------------
    def problems(self, name: str) -> List[str]:
        from .dataschema import problems
        return problems(self, name)

    def plan(self) -> SavePlan:
        p = SavePlan(self.doc.mod.root, f"edit {self.kind.label.lower()}")
        data = self.text.encode()
        if data != self._orig[0]:
            p.changes.append(FileChange(self.doc.mod.rel(self.path), "write", data, f"{self.kind.label} edited"))
        sdata = self.strings.encode()
        if sdata != self._orig[1]:
            p.changes.append(FileChange(self.doc.mod.rel(self.strings_path),
                                        "write" if self.strings_path.is_file() else "create", sdata,
                                        f"text for {self.kind.label.lower()}"))
        add_twins(p, self.doc.mod.root)
        return p

    def saved(self) -> None:
        """After the plan was written: what's on disk is the new starting point."""
        self._orig = (self.text.encode(), self.strings.encode())
