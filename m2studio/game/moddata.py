"""The mod's global data files: units, battle models, factions, cultures,
religions, names, sounds, skeletons, mounts, engines, traits, ancillaries
and unit text.

Most of them are lists of blocks that each begin at a header line -
``type <name>``, ``faction <name>``, ``culture <name>``, ``accent <name>``
and so on. :class:`BlockFile` finds the blocks and keeps the file's lines,
so a block can be read, copied into another mod, or edited in place.

Every file is optional: a mod that leaves one in the game's packs simply
doesn't have it loose, and checks that need it are skipped.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import os
import re
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Sequence, Set, Tuple

from ..formats.text import TextDoc, strip_comment


@dataclass
class Block:
    name: str
    start: int                  # header line
    stop: int                   # one past the last line
    file: "BlockFile" = field(repr=False, default=None)

    def lines(self) -> List[str]:
        return self.file.doc.lines[self.start:self.stop]

    def values(self, key: str) -> List[Tuple[int, str]]:
        """(line number, rest of line) for every ``key ...`` line in the block."""
        out = []
        for i in range(self.start + 1, self.stop):
            t = strip_comment(self.file.doc.lines[i])
            if not t:
                continue
            w = t.split(None, 1)
            if w[0] == key:
                out.append((i, w[1].strip() if len(w) > 1 else ""))
        return out

    def value(self, key: str) -> Optional[str]:
        got = self.values(key)
        return got[0][1] if got else None

    def text(self) -> str:
        return "\r\n".join(self.lines())


class BlockFile:
    """A text file of blocks headed by ``header`` (a regex whose group 1 is
    the block's name)."""

    def __init__(self, doc: TextDoc, header: str):
        self.doc = doc
        self.header = re.compile(header)
        self.blocks: List[Block] = []
        self.index()

    @classmethod
    def read(cls, path: Path, header: str) -> Optional["BlockFile"]:
        return cls(TextDoc.read(path), header) if Path(path).is_file() else None

    def index(self) -> None:
        self.blocks = []
        starts = []
        for i, raw in enumerate(self.doc.lines):
            t = strip_comment(raw)
            m = self.header.match(t)
            if m:
                starts.append((i, m.group(1).strip()))
        for k, (i, name) in enumerate(starts):
            stop = starts[k + 1][0] if k + 1 < len(starts) else len(self.doc.lines)
            # leave trailing blank and comment lines to the next block
            while stop - 1 > i and not strip_comment(self.doc.lines[stop - 1]):
                stop -= 1
            self.blocks.append(Block(name, i, stop, self))

    def names(self) -> List[str]:
        return [b.name for b in self.blocks]

    def get(self, name: str) -> Optional[Block]:
        low = name.lower()
        return next((b for b in self.blocks if b.name.lower() == low), None)

    def append_block(self, lines: Sequence[str]) -> None:
        if self.doc.lines and self.doc.lines[-1].strip():
            self.doc.append([""])
        self.doc.append(list(lines))
        self.index()

    def remove_block(self, name: str) -> bool:
        b = self.get(name)
        if b is None:
            return False
        stop = b.stop
        while stop < len(self.doc.lines) and not self.doc.lines[stop].strip():
            stop += 1
        self.doc.delete(b.start, stop)
        self.index()
        return True


def read_strings(path: Path) -> Dict[str, str]:
    """A string table (``{key}value``; values may run over several lines)."""
    out: Dict[str, str] = {}
    if not Path(path).is_file():
        return out
    key, val = None, []
    for line in TextDoc.read(path).lines:
        m = re.match(r"^\s*\{([^}]*)\}(.*)$", line)
        if m:
            if key is not None:
                out.setdefault(key, "\n".join(val).rstrip())
            key, val = m.group(1).strip(), [m.group(2)]
        elif key is not None:
            val.append(line)
    if key is not None:
        out.setdefault(key, "\n".join(val).rstrip())
    return out


def modeldb_names(path: Path) -> Set[str]:
    """Model names in a binary-text battle_models.modeldb: its strings are
    written as ``<length> <text>``; model names are the ones without a path
    or a file extension. Lower-cased."""
    if not Path(path).is_file():
        return set()
    data = Path(path).read_bytes().decode("latin-1")
    out: Set[str] = set()
    for m in re.finditer(r"(?<![\w.])(\d{1,3}) ([A-Za-z0-9_\-']+)(?=\s)", data):
        n, s = int(m.group(1)), m.group(2)
        if n == len(s) and not s.isdigit():
            out.add(s.lower())
    return out


class ModData:
    """Lazy access to the global data files of the mod at ``data_dir``."""

    FILES = {
        "units": ("export_descr_unit.txt", r"^type\s+(.+?)\s*$"),
        "models": ("descr_model_battle.txt", r"^type\s+(.+?)\s*$"),
        "factions": ("descr_sm_factions.txt", r"^faction\s+([^\s,]+)"),
        "cultures": ("descr_cultures.txt", r"^culture\s+([^\s;]+)"),
        "names": ("descr_names.txt", r"^faction:\s*([^\s;]+)"),
        "accents": ("descr_sounds_accents.txt", r"^accent\s+([^\s;]+)"),
        "skeletons": ("descr_skeleton.txt", r"^type\s+([^\s;]+)"),
        "mounts": ("descr_mount.txt", r"^type\s+(.+?)\s*$"),
        "engines": ("descr_engines.txt", r"^type\s+(.+?)\s*$"),
        "traits": ("export_descr_character_traits.txt", r"^Trait\s+([^\s;]+)"),
        "ancillaries": ("export_descr_ancillaries.txt", r"^Ancillary\s+([^\s;]+)"),
        "characters": ("descr_character.txt", r"^type\s+(.+?)\s*$"),
    }

    def __init__(self, data_dir: Path):
        self.data = Path(data_dir)
        self._cache: Dict[str, Optional[BlockFile]] = {}

    def path(self, key: str) -> Path:
        return self.data / self.FILES[key][0]

    @property
    def game_data(self) -> Optional[Path]:
        """The game's own data folder when the mod sits in ``<game>/mods/<mod>``:
        the engine reads a file from there when the mod doesn't have it."""
        root = self.data.parent
        if root.parent.name.lower() == "mods":
            d = root.parent.parent / "data"
            if d.is_dir():
                return d
        return None

    @property
    def packs(self):
        """The game's packs (GamePacks), when the mod sits in a game install."""
        if "_packs" not in self._cache:
            from ..formats.pack import GamePacks
            self._cache["_packs"] = GamePacks.for_mod(self.data)
        return self._cache["_packs"]

    @property
    def own_packs(self):
        """Only the mod's own packs (``<mod>/packs``), or None."""
        if "_own_packs" not in self._cache:
            from ..formats.pack import ModPacks
            self._cache["_own_packs"] = ModPacks.of(self.data.parent)
        return self._cache["_own_packs"]

    def source(self, rel: str):
        """The mod's own copy of ``rel`` (relative to data), loose or in its own
        packs: a Path, the bytes, or None. Not the game's: files in the game's
        data or packs are shared with every mod."""
        rel = rel.replace("\\", "/").lstrip("/")
        if rel.lower().startswith("data/"):
            rel = rel[5:]
        own = self.data / rel
        if own.is_file():
            return own
        if self._exists(self.data, rel):
            cur = self.data
            for part in rel.split("/"):
                cur = cur / self._cache["_dirs"][str(cur).lower()][part.lower()]
            return cur
        if self.own_packs is not None:
            try:
                return self.own_packs.read(rel)
            except Exception:
                return None
        return None

    def read_any(self, rel: str) -> Optional[bytes]:
        """The bytes the game would read for ``rel``: the mod's file (loose or
        its own packs), else the game's (its data folder, then its packs)."""
        got = self.source(rel)
        if isinstance(got, Path):
            return got.read_bytes()
        if got is not None:
            return got
        r = rel.replace("\\", "/").lstrip("/")
        if r.lower().startswith("data/"):
            r = r[5:]
        g = self.game_data
        if g is not None and self._exists(g, r):
            cur = g
            for part in r.split("/"):
                cur = cur / self._cache["_dirs"][str(cur).lower()][part.lower()]
            return cur.read_bytes()
        if self.packs is not None:
            try:
                return self.packs.read(r)
            except Exception:
                return None
        return None

    def list_files(self, folder: str) -> Dict[str, str]:
        """Every file under ``folder`` (relative to data) the game can see:
        lower-case path -> where ("mod", "game" or "pack"); the mod's own copy
        wins."""
        folder = folder.strip("/").lower()
        out: Dict[str, str] = {}
        bases = [(self.data, "mod")] + ([(self.game_data, "game")] if self.game_data else [])
        for base, where in bases:
            root = base
            for part in folder.split("/"):
                hit = None
                if root.is_dir():
                    with os.scandir(root) as entries:
                        for e in entries:
                            if e.name.lower() == part:
                                hit = Path(e.path)
                                break
                if hit is None:
                    root = None
                    break
                root = hit
            if root is None or not root.is_dir():
                continue
            for p in root.rglob("*"):
                if p.is_file():
                    rel = folder + "/" + p.relative_to(root).as_posix().lower()
                    out.setdefault(rel, where)
        if self.packs is not None:
            pre = "data/" + folder + "/"
            try:
                for n in self.packs.names():
                    if n.startswith(pre):
                        out.setdefault(n[5:], "pack")
            except Exception:
                pass
        return out

    def faction_info(self) -> Dict[str, Tuple[str, str]]:
        """faction -> (culture, religion), from descr_sm_factions.txt."""
        f = self.file("factions")
        out: Dict[str, Tuple[str, str]] = {}
        if f is None:
            return out
        for b in f.blocks:
            c = (b.value("culture") or "").split()
            r = (b.value("religion") or "").split()
            out[b.name] = (c[0] if c else "", r[0] if r else "")
        return out

    def where(self, rel: str) -> Optional[str]:
        """Where the game would find ``rel`` (relative to data): "mod", "game"
        (the game's loose data folder), "pack", or None. Case is ignored, and a
        picture named x.tga may be shipped as x.tga.dds."""
        rel = rel.replace("\\", "/").lstrip("/")
        if rel.lower().startswith("data/"):
            rel = rel[5:]
        alts = [rel] + ([rel + ".dds"] if rel.lower().endswith(".tga") else [])
        for r in alts:
            if self._exists(self.data, r):
                return "mod"
        g = self.game_data
        if g is not None:
            for r in alts:
                if self._exists(g, r):
                    return "game"
        if self.packs is not None:
            for r in alts:
                if self.packs.has(r):
                    return "pack"
        return None

    def _exists(self, base: Path, rel: str) -> bool:
        """Case-insensitive existence, with each folder listed once."""
        cache = self._cache.setdefault("_dirs", {})
        cur = base
        parts = rel.split("/")
        for k, part in enumerate(parts):
            key = str(cur).lower()
            if key not in cache:
                try:
                    cache[key] = {e.name.lower(): e.name for e in os.scandir(cur)}
                except OSError:
                    cache[key] = {}
            real = cache[key].get(part.lower())
            if real is None:
                return False
            cur = cur / real
        return cur.is_file()

    def find(self, rel: str) -> Path:
        """``rel`` in the mod's data folder, else in the game's (where the
        engine falls back to), else the mod's path (missing)."""
        own = self.data / rel
        if own.is_file():
            return own
        g = self.game_data
        if g is not None and (g / rel).is_file():
            return g / rel
        return own

    def file(self, key: str) -> Optional[BlockFile]:
        if key not in self._cache:
            name, header = self.FILES[key]
            self._cache[key] = BlockFile.read(self.data / name, header)
        return self._cache[key]

    def has(self, key: str) -> bool:
        return self.file(key) is not None

    def names_of(self, key: str) -> List[str]:
        f = self.file(key)
        return f.names() if f else []

    def religions(self) -> Set[str]:
        p = self.data / "descr_religions.txt"
        if not p.is_file():
            return set()
        out: Set[str] = set()
        lines = TextDoc.read(p).lines
        in_list = False
        for raw in lines:
            t = strip_comment(raw)
            if not t:
                continue
            w = t.split()
            if w[0] == "religions":
                in_list = True
                continue
            if in_list:
                if t.startswith("{"):
                    continue
                if t.startswith("}"):
                    in_list = False
                    continue
                out.add(w[0])
            elif w[0] == "religion" and len(w) > 1:
                out.add(w[1].rstrip("{"))
        return out

    def max_factions(self) -> Optional[int]:
        p = self.data / "descr_ex.txt"
        if not p.is_file():
            return None
        for raw in TextDoc.read(p).lines:
            w = strip_comment(raw).split()
            if len(w) >= 2 and w[0] == "max_factions" and w[1].isdigit():
                return int(w[1])
        return None

    def text_dir(self) -> Path:
        """data/text, or data/text/english when the mod keeps its text there."""
        t = self.data / "text"
        if (t / "export_units.txt").is_file() or not (t / "english").is_dir():
            return t
        return t / "english"

    def unit_strings(self) -> Dict[str, str]:
        return read_strings(self.text_dir() / "export_units.txt")

    def has_modeldb(self) -> bool:
        return (self.data / "unit_models" / "battle_models.modeldb").is_file()

    def text_models(self) -> Optional[BlockFile]:
        """descr_model_battle.txt, when it is the mod's model file: Medieval II
        reads unit_models/battle_models.modeldb, and a descr_model_battle.txt
        beside one (Rome: Total War's file) is ignored."""
        return None if self.has_modeldb() else self.file("models")

    def model_names(self) -> Tuple[Set[str], str]:
        """Lower-cased battle model names and where they came from: the
        modeldb if the mod has one, else a text descr_model_battle.txt."""
        if self.has_modeldb():
            db = self.modeldb()
            if db is not None:
                return set(db.index()), "battle_models.modeldb"
            # one this reader can't follow: names by shape
            return modeldb_names(self.data / "unit_models" / "battle_models.modeldb"), "battle_models.modeldb"
        f = self.file("models")
        if f is not None:
            return {n.lower() for n in f.names()}, "descr_model_battle.txt"
        return set(), ""

    def modeldb(self):
        """The binary battle_models.modeldb, parsed, or None (missing or
        unreadable; ``modeldb_problem`` says why)."""
        if "_modeldb" not in self._cache:
            from ..formats.modeldb import ModelDb, ModelDbError
            p = self.data / "unit_models" / "battle_models.modeldb"
            self.modeldb_problem = ""
            db = None
            if p.is_file():
                try:
                    db = ModelDb.read(p)
                except ModelDbError as exc:
                    self.modeldb_problem = str(exc)
            self._cache["_modeldb"] = db
        return self._cache["_modeldb"]

    def unit(self, name: str) -> Optional[Block]:
        f = self.file("units")
        return f.get(name) if f else None


def unit_refs(block: Block) -> Dict[str, List[Tuple[int, str]]]:
    """What a unit block points at: models, ownership, accent, mount,
    engine, dictionary - each as (line, value) pairs."""
    out: Dict[str, List[Tuple[int, str]]] = {}
    for key in ("soldier", "officer"):
        for i, v in block.values(key):
            out.setdefault("model", []).append((i, v.split(",")[0].strip()))
    for i, v in block.values("armour_ug_models"):
        for x in v.split(","):
            if x.strip():
                out.setdefault("model", []).append((i, x.strip()))
    for key in ("ownership", "dictionary", "accent", "mount", "engine"):
        for i, v in block.values(key):
            if key == "ownership":
                for x in v.split(","):
                    if x.strip():
                        out.setdefault(key, []).append((i, x.strip()))
            else:
                out.setdefault(key, []).append((i, v.split()[0] if key == "dictionary" else v))
    for era in ("0", "1", "2"):
        for i, v in block.values("era"):
            if v.split()[:1] == [era]:
                rest = v.split(None, 1)[1] if len(v.split()) > 1 else ""
                for x in rest.split(","):
                    if x.strip():
                        out.setdefault("era", []).append((i, x.strip()))
    return out
