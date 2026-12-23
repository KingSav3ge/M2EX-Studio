"""battle_models.modeldb: the binary-text battle model database.

The file is one stream of whitespace-separated tokens. A *string* is written
as its length, a space, then exactly that many characters (so a string can hold
spaces and apostrophes); a number is a bare token. It opens::

    22 serialization::archive 3 0 0 0 0 <count> 0 0

and then holds ``count`` entries. Most mods start with a ``blank`` entry of 39
numbers (some put a name in one of those slots). A file without one pads its
first real entry with an extra pair of zeros after most of its fields - the
game reads it that way, so this reader does too.

One model entry::

    name  scale  [pad]  lod-count [pad]  (mesh distance)*  [pad]
    main-texture-count [pad]  (faction texture normal sprite)*
    attachment-texture-count  (faction texture normal sprite)*  [pad]
    mount-count [pad]  (type skeleton skeleton n weapons* n weapons*)*  [pad]
    torch-index  six-floats  [pad]

An attachment texture's sprite is usually a bare ``0`` (no name).

Entries keep the exact text they were read from, so copying one into another
file appends it verbatim and nothing else in either file is rewritten.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

MAGIC = "serialization::archive"
ENCODING = "latin-1"            # one byte per character, so text spans are byte spans
BLANK_FIELDS = 39


class ModelDbError(ValueError):
    pass


@dataclass
class TextureSet:
    faction: str
    texture: str
    normal: str
    sprite: str


@dataclass
class Mount:
    kind: str
    skeleton: str
    skeleton2: str
    weapons: List[str] = field(default_factory=list)
    weapons2: List[str] = field(default_factory=list)


@dataclass
class Model:
    name: str
    scale: float
    lods: List[Tuple[str, int]]
    textures: List[TextureSet]
    attachments: List[TextureSet]
    mounts: List[Mount]
    torch_index: int
    torch: List[float]
    start: int = 0                  # span of the entry's own text in the file
    stop: int = 0
    padded: bool = False

    def files(self) -> List[str]:
        """Every mesh, texture and sprite file the entry names, once each."""
        out: List[str] = []
        for m, _ in self.lods:
            out.append(m)
        for t in self.textures + self.attachments:
            out += [t.texture, t.normal, t.sprite]
        seen, uniq = set(), []
        for f in out:
            if f and f != "0" and f.lower() not in seen:
                seen.add(f.lower())
                uniq.append(f)
        return uniq

    def factions(self) -> List[str]:
        return sorted({t.faction for t in self.textures + self.attachments})


class _Reader:
    def __init__(self, text: str, start: int = 0):
        self.s, self.i, self.n = text, start, len(text)

    def _ws(self) -> None:
        s, i, n = self.s, self.i, self.n
        while i < n and s[i] in " \t\r\n":
            i += 1
        self.i = i

    def token(self) -> str:
        self._ws()
        j = self.i
        s, n = self.s, self.n
        while j < n and s[j] not in " \t\r\n":
            j += 1
        tok, self.i = s[self.i:j], j
        if not tok:
            raise ModelDbError(f"the file ends early (at character {self.i})")
        return tok

    def peek(self) -> str:
        at = self.i
        try:
            return self.token()
        except ModelDbError:
            return ""
        finally:
            self.i = at

    def int(self) -> int:
        at = self.i
        tok = self.token()
        try:
            return int(tok)
        except ValueError:
            raise ModelDbError(f"a number was expected at character {at}, found {tok[:40]!r}") from None

    def float(self) -> float:
        at = self.i
        tok = self.token()
        try:
            return float(tok)
        except ValueError:
            raise ModelDbError(f"a number was expected at character {at}, found {tok[:40]!r}") from None

    def string(self) -> str:
        length = self.int()
        if length <= 0:
            return ""
        self._ws()
        if self.i + length > self.n:
            raise ModelDbError(f"a name at character {self.i} is longer than what is left of the file")
        val = self.s[self.i:self.i + length]
        self.i += length
        return val

    def sprite(self) -> str:
        """An attachment's sprite: a bare 0, or a length and a .spr path that
        fills exactly that length."""
        at = self.i
        tok = self.token()
        if tok == "0":
            return ""
        try:
            length = int(tok)
        except ValueError:
            raise ModelDbError(f"an attachment sprite was expected at character {at}") from None
        self._ws()
        val = self.s[self.i:self.i + length]
        if val.lower().endswith(".spr") and (self.i + length >= self.n or self.s[self.i + length] in " \t\r\n"):
            self.i += length
            return val
        raise ModelDbError(f"the attachment sprite at character {at} isn't a 0 or a .spr name")


def _entry(r: _Reader, pad: bool) -> Model:
    def skip_pad():
        if pad:
            r.int()
            r.int()

    name = r.string()
    scale = r.float()
    skip_pad()
    n = r.int()
    skip_pad()
    lods = [(r.string(), r.int()) for _ in range(n)]
    skip_pad()
    n = r.int()
    skip_pad()
    textures = [TextureSet(r.string(), r.string(), r.string(), r.string()) for _ in range(n)]
    n = r.int()
    atts = [TextureSet(r.string(), r.string(), r.string(), r.sprite()) for _ in range(n)]
    skip_pad()
    n = r.int()
    skip_pad()
    mounts = []
    for _ in range(n):
        kind, sk, sk2 = r.string(), r.string(), r.string()
        w = [r.string() for _ in range(r.int())]
        w2 = [r.string() for _ in range(r.int())]
        mounts.append(Mount(kind, sk, sk2, w, w2))
    skip_pad()
    ti = r.int()
    torch = [r.float() for _ in range(6)]
    skip_pad()
    return Model(name, scale, lods, textures, atts, mounts, ti, torch, padded=pad)


@dataclass
class ModelDb:
    text: str
    count: int
    count_span: Tuple[int, int]
    models: List[Model]
    blank: Optional[Tuple[int, int]] = None
    path: Optional[Path] = None

    @classmethod
    def parse(cls, text: str, path: Optional[Path] = None) -> "ModelDb":
        r = _Reader(text)
        if text.startswith("﻿") or text.startswith("ï»¿"):
            r.i = 3 if text.startswith("ï»¿") else 1
        if r.string() != MAGIC:
            raise ModelDbError("this isn't a battle_models.modeldb (it doesn't start with serialization::archive)")
        span = None
        ints = []
        for k in range(8):
            r._ws()
            at = r.i
            ints.append(r.int())
            if k == 5:
                span = (at, r.i)
        count = ints[5]
        models: List[Model] = []
        blank = None
        for k in range(count):
            r._ws()
            at = r.i
            pad = False
            if k == 0:
                if r.string().lower() == "blank":
                    for _ in range(BLANK_FIELDS):
                        v = r.int()
                        nxt = r.peek()
                        if v > 0 and nxt and not nxt.lstrip("-").replace(".", "", 1).isdigit():
                            r._ws()
                            r.i += v                 # a name in a blank slot
                    blank = (at, r.i)
                    continue
                r.i = at
                pad = True
            try:
                m = _entry(r, pad)
            except ModelDbError as exc:
                raise ModelDbError(f"entry {k} (from character {at}): {exc}") from None
            m.start, m.stop = at, r.i
            models.append(m)
        return cls(text, count, span, models, blank, path)

    @classmethod
    def read(cls, path) -> "ModelDb":
        p = Path(path)
        return cls.parse(p.read_bytes().decode(ENCODING), p)

    def encode(self) -> bytes:
        return self.text.encode(ENCODING)

    # -- looking up --------------------------------------------------------
    def index(self) -> Dict[str, Model]:
        return {m.name.lower(): m for m in self.models}

    def get(self, name: str) -> Optional[Model]:
        return self.index().get(name.lower())

    def raw(self, m: Model) -> str:
        return self.text[m.start:m.stop]

    # -- writing -----------------------------------------------------------
    def entry_text(self, m: Model, new_name: str = "") -> str:
        """The entry as text that can stand anywhere but first in a file with a
        blank entry, or after the first entry: verbatim unless it was the
        padded first entry or is renamed."""
        if not m.padded and not new_name:
            return self.raw(m)
        return serialize(m, new_name or m.name)

    def append(self, entries: Iterable[str]) -> int:
        """Append entry texts at the end of the model list and raise the
        count. Returns how many were added."""
        add = list(entries)
        if not add:
            return 0
        end = self.models[-1].stop if self.models else (self.blank[1] if self.blank else self.count_span[1])
        body = "".join(("\n" if not e.startswith(("\n", "\r")) else "") + e.strip(" ") for e in add)
        a, b = self.count_span
        new_count = self.count + len(add)
        self.text = self.text[:a] + str(new_count) + self.text[b:end] + body + self.text[end:]
        reparsed = ModelDb.parse(self.text, self.path)
        self.__dict__.update(reparsed.__dict__)
        return len(add)

    def replace(self, m: Model, new: Model) -> None:
        """Put ``new`` where the entry ``m`` is (same place, count unchanged)."""
        if m.padded:
            raise ModelDbError(f"{m.name} is the file's first entry, kept in its padded form; "
                               f"it can't be rewritten here")
        body = serialize(new, new.name).rstrip("\n")
        self.text = self.text[:m.start] + body + self.text[m.stop:]
        reparsed = ModelDb.parse(self.text, self.path)
        self.__dict__.update(reparsed.__dict__)

    def replace_many(self, pairs: Iterable[Tuple[Model, Model]]) -> int:
        """Several replacements, parsed once at the end."""
        pairs = sorted(pairs, key=lambda p: -p[0].start)
        for m, _ in pairs:
            if m.padded:
                raise ModelDbError(f"{m.name} is the file's first entry, kept in its padded form; "
                                   f"it can't be rewritten here")
        text = self.text
        for m, new in pairs:
            text = text[:m.start] + serialize(new, new.name).rstrip("\n") + text[m.stop:]
        self.text = text
        self.__dict__.update(ModelDb.parse(self.text, self.path).__dict__)
        return len(pairs)


def _s(v: str) -> str:
    return f"{len(v)} {v}" if v else "0"


def _num(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else repr(float(v))


def serialize(m: Model, name: str) -> str:
    """An entry in the unpadded form, one field group per line."""
    lines = [f"{_s(name)} {_num(m.scale)} {len(m.lods)}"]
    for mesh, dist in m.lods:
        lines.append(f"{_s(mesh)} {dist}")
    lines.append(str(len(m.textures)))
    for t in m.textures:
        lines += [_s(t.faction), _s(t.texture), _s(t.normal), _s(t.sprite)]
    lines.append(str(len(m.attachments)))
    for t in m.attachments:
        lines += [_s(t.faction), _s(t.texture), _s(t.normal), _s(t.sprite) if t.sprite else "0"]
    lines.append(str(len(m.mounts)))
    for mt in m.mounts:
        lines.append(f"{_s(mt.kind)} {_s(mt.skeleton)} {_s(mt.skeleton2)}")
        lines.append(" ".join([str(len(mt.weapons))] + [_s(w) for w in mt.weapons]))
        lines.append(" ".join([str(len(mt.weapons2))] + [_s(w) for w in mt.weapons2]))
    lines.append(" ".join([str(m.torch_index)] + [_num(v) for v in m.torch]))
    return "\n".join(lines) + "\n"
