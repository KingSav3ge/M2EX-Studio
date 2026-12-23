"""Finding a mod's files. Nothing here writes to the mod.

Since 0.9.0 a file that is in neither the mod's data folder nor the base data
folder is also looked for in the archives the game reads: the mod's own
``packs`` folder, then the game's ``packs`` (the base data folder's, or the
game the mod sits in under ``mods``). Such a file is unpacked once into TWEX's
cache (``<settings>/pack-cache``, keyed by the archive's path, size and time)
and read from there, so every check and reader sees it as a file. Findings show
it as ``(pack data_0.pack) data/...``. TWEX_PACKS=0 in the environment, or
Mod(..., packs=False), switches this off. The archives are read with M2EX
Studio's pack reader (twex.studio.formats.pack), as the Map page reads them.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path
from typing import Dict, List, Optional

from .formats import regions as regions_fmt
from .formats import strat as strat_fmt
from .formats import units as units_fmt
from .formats.text import read_text
from .games import GameProfile, get_game


class ModError(Exception):
    pass


def _find(folder: Path, name: str) -> Optional[Path]:
    """A file in a folder, whatever the case of its name (mods are made on Windows)."""
    p = folder / name
    if p.is_file():
        return p
    if folder.is_dir():
        low = name.lower()
        for q in folder.iterdir():
            if q.name.lower() == low and q.is_file():
                return q
    return None


def _data_dir(root: Path) -> Path:
    root = Path(root)
    if (root / "data").is_dir():
        return root / "data"
    if (root / "world").is_dir() or _find(root, "export_descr_unit.txt"):
        return root
    raise ModError(f"{root}: no data folder found. Give the mod folder, the one with data inside it.")


# The engine looks for these in the mod and the mods it sits in, never in the game's own data: a mod
# without its own copy plays with the engine's defaults.
NOT_FROM_THE_GAME = ("descr_caps_ex.txt",)


@dataclass
class Mod:
    """A mod folder, with an optional base data folder (the game's own, or the
    mod it builds on) that supplies the files the mod doesn't have."""
    root: Path
    base_data: Optional[Path] = None
    packs: Optional[bool] = None            # None: on unless TWEX_PACKS=0
    from_packs: Dict[str, str] = field(default_factory=dict, repr=False)   # cached path -> "pack: data/rel"

    def __post_init__(self) -> None:
        self.root = Path(self.root)
        self.data = _data_dir(self.root)
        self.data_dirs: List[Path] = [self.data]
        self.parent_mods: List[Path] = self._parent_mods()
        self.data_dirs += [q / "data" for q in self.parent_mods]
        if self.base_data:
            self.data_dirs.append(_data_dir(Path(self.base_data)))
        if self.packs is None:
            self.packs = os.environ.get("TWEX_PACKS", "1").strip().lower() not in ("0", "no", "off", "false")
        self._chain = None

    def data_rel(self, path: Path) -> str:
        """data/<path> of a file in any of the data folders (the mod's, a parent mod's or the base)."""
        path = Path(path).resolve()
        for d in self.data_dirs:
            if path.is_relative_to(d.resolve()):
                return "data/" + path.relative_to(d.resolve()).as_posix()
        if str(path) in self.from_packs:
            return self.from_packs[str(path)].split(": ", 1)[1]
        raise ValueError(f"{path} is in none of the mod's data folders")

    def _parent_mods(self) -> List[Path]:
        """The mods this one sits inside, as the engine reads them (since 1.1.0): a mod at
        mods/americas/my_mod reads my_mod, then americas, then the game. Only folders between the mod and a
        folder called "mods" count, and only those with a data folder."""
        out: List[Path] = []
        p = self.root.resolve().parent
        found_mods = False
        chain: List[Path] = []
        while p != p.parent:
            if p.name.lower() == "mods":
                found_mods = True
                break
            chain.append(p)
            p = p.parent
        if found_mods:
            out = [q for q in chain if (q / "data").is_dir()]
        return out

    # -- the game's archives ---------------------------------------------------
    def pack_chain(self):
        """The archives this mod's files may come from, in the game's order (the mod's own packs, then the
        game's), or None. Opened on first use."""
        if not self.packs:
            return None
        if self._chain is None:
            from .studio.formats.pack import GamePacks, ModPacks, PackChain
            parts, seen = [], set()

            def add(gp):
                if gp is not None and gp.root.resolve() not in seen and gp.packs:
                    seen.add(gp.root.resolve())
                    parts.append(gp)
            add(ModPacks.of(self.root))
            if self.base_data:
                base = Path(self.base_data)
                for r in (base, base.parent if base.name.lower() == "data" else None):
                    if r is not None and (r / "packs").is_dir():
                        add(GamePacks(r))
                add(ModPacks.of(base) if (base / "packs").is_dir() and base.parent.name.lower() == "mods" else None)
            if self.root.parent.name.lower() == "mods" and (self.root.parent.parent / "packs").is_dir():
                add(GamePacks(self.root.parent.parent))
            self._chain = PackChain(parts) if len(parts) > 1 else (parts[0] if parts else False)
        return self._chain or None

    def pack_names(self) -> List[str]:
        """Every file in those archives, as data/<path> in lower case."""
        ch = self.pack_chain()
        return sorted(set(ch.names())) if ch else []

    def _from_pack(self, rel: str) -> Optional[Path]:
        ch = self.pack_chain()
        if not ch:
            return None
        rel = rel.replace("\\", "/").lstrip("/")
        pack = ch.where(rel)
        if pack is None:
            return None
        st = pack.path.stat()
        key = hashlib.sha1(f"{pack.path.resolve()}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()[:16]
        from .paths import config_dir
        dest = config_dir() / "pack-cache" / key / "data" / rel.lower()
        if not dest.is_file():
            data = ch.read(rel)
            if data is None:
                return None
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(dest.name + ".part")
            tmp.write_bytes(data)
            os.replace(tmp, dest)
        self.from_packs[str(dest.resolve())] = f"{pack.path.name}: data/{rel.lower()}"
        return dest

    def campaigns(self) -> List[str]:
        names = []
        for d in self.data_dirs:
            camp = d / "world" / "maps" / "campaign"
            for folder, pre in ((camp, ""), (camp / "custom", "custom/")):       # custom: the menu's custom campaigns
                if folder.is_dir():
                    for p in sorted(folder.iterdir()):
                        if p.is_dir() and _find(p, "descr_strat.txt") and pre + p.name not in names:
                            names.append(pre + p.name)
        pre = "data/world/maps/campaign/"
        for n in self.pack_names():
            if n.startswith(pre) and n.endswith("/descr_strat.txt"):
                c = n[len(pre):-len("/descr_strat.txt")]
                if "/" not in c.removeprefix("custom/") and c not in [x.lower() for x in names]:
                    names.append(c)
        return names

    def default_campaign(self) -> str:
        names = self.campaigns()
        if not names:
            raise ModError(f"{self.root}: no campaign with a descr_strat.txt found")
        return "imperial_campaign" if "imperial_campaign" in names else names[0]

    def campaign_file(self, campaign: str, name: str) -> Optional[Path]:
        """A map file: the campaign's own copy first, then maps/base, in the mod and then the base data."""
        for d in self.data_dirs:
            for folder in (d / "world" / "maps" / "campaign" / campaign, d / "world" / "maps" / "base"):
                p = _find(folder, name)
                if p:
                    return p
        for rel in (f"world/maps/campaign/{campaign}/{name}", f"world/maps/base/{name}"):
            p = self._from_pack(rel)
            if p:
                return p
        return None

    def data_file(self, name: str) -> Optional[Path]:
        for d in self.data_dirs:
            p = _find(d, name)
            if p:
                return p
        return self._from_pack(name)

    def find(self, rel: str, own: bool = False) -> Optional[Path]:
        """The file the engine would read for a path under data (forward
        slashes, any case): the mod's copy, else the base data's. A mod's
        file replaces the base game's whole file. descr_caps_ex.txt is the
        exception: a mod without one gets the engine's defaults, not the game's file."""
        parts = [x for x in rel.replace("\\", "/").split("/") if x]
        dirs = self.data_dirs[:1] if own else self.data_dirs
        alone = len(parts) == 1 and parts[0].lower() in NOT_FROM_THE_GAME
        if alone and not own and not (self.base_data and self._in_mods(Path(self.base_data))):
            dirs = self.data_dirs[:1 + len(self.parent_mods)]   # a base that is itself a mod is still read
        for d in dirs:
            cur: Optional[Path] = d
            for i, part in enumerate(parts):
                last = i == len(parts) - 1
                nxt = cur / part
                if not (nxt.is_file() if last else nxt.is_dir()):
                    low = part.lower()
                    nxt = next((q for q in cur.iterdir() if q.name.lower() == low
                                and (q.is_file() if last else q.is_dir())), None) if cur.is_dir() else None
                if nxt is None:
                    cur = None
                    break
                cur = nxt
            if cur is not None and parts:
                return cur
        if not own and parts and not alone:
            return self._from_pack("/".join(parts))
        return None

    @staticmethod
    def _in_mods(p: Path) -> bool:
        return any(q.name.lower() == "mods" for q in p.resolve().parents)

    def text_file(self, name: str, own: bool = False) -> Optional[Path]:
        """A strings file: data/text/<name>, or data/text/english/<name> where the EX engines keep them."""
        return self.find(f"text/{name}", own) or self.find(f"text/english/{name}", own)

    def is_own(self, path: Path) -> bool:
        return Path(path).resolve().is_relative_to(self.root.resolve())

    def rel(self, path: Path) -> str:
        """A path as findings show it: relative to the mod folder, or marked as the base game's."""
        path = Path(path).resolve()
        if path.is_relative_to(self.root.resolve()):
            return path.relative_to(self.root.resolve()).as_posix()
        for q in self.parent_mods:
            if path.is_relative_to((q / "data").resolve()):
                return f"(parent mod {q.name}) data/" + path.relative_to((q / "data").resolve()).as_posix()
        if self.base_data and path.is_relative_to(self.data_dirs[-1].resolve()):
            return "(base) data/" + path.relative_to(self.data_dirs[-1].resolve()).as_posix()
        if str(path) in self.from_packs:
            pack, rel = self.from_packs[str(path)].split(": ", 1)
            return f"(pack {pack}) {rel}"
        return str(path)

    # -- parsed files ------------------------------------------------------
    def strat(self, campaign: Optional[str] = None) -> strat_fmt.Campaign:
        campaign = campaign or self.default_campaign()
        p = self.campaign_file(campaign, "descr_strat.txt")
        if not p:
            raise ModError(f"campaign {campaign!r} has no descr_strat.txt")
        return strat_fmt.parse_strat(read_text(p))

    def regions(self, campaign: Optional[str] = None) -> List[regions_fmt.Region]:
        p = self.campaign_file(campaign or self.default_campaign(), "descr_regions.txt")
        return regions_fmt.parse_regions(read_text(p)) if p else []

    def units(self) -> Dict[str, units_fmt.UnitType]:
        p = self.data_file("export_descr_unit.txt")
        return units_fmt.parse_units(read_text(p)) if p else {}

    def detect_game(self, campaign: Optional[str] = None) -> Dict[str, object]:
        """Which engine the mod is for, and why. An empty game means the files don't say."""
        reasons = []
        votes = {"m2ex": 0, "rex": 0}
        try:
            c = self.strat(campaign)
            if c.game_guess:
                votes[c.game_guess] += 2
                reasons.append(f"descr_strat.txt reads as {c.game_guess}")
        except ModError:
            pass
        regs = self.regions(campaign) if self.campaigns() else []
        if regs:
            g = "m2ex" if any(r.religions for r in regs) else "rex"
            votes[g] += 2
            reasons.append(f"descr_regions.txt {'has' if g == 'm2ex' else 'has no'} religions lines")
        for name, g in (("descr_religions.txt", "m2ex"), ("descr_senate_ex.txt", "rex"),
                        ("export_descr_guilds.txt", "m2ex"), ("battle_models.modeldb", "m2ex")):
            hit = self.data_file(name) or self.data_file("unit_models/" + name)
            if hit and hit.is_relative_to(self.data):
                votes[g] += 1
                reasons.append(f"has {name}")
        from . import rr
        rr_why = rr.signals(self)
        if rr_why:
            votes["rex"] += 2
            reasons += [f"Rome Remastered: {w}" for w in rr_why]
        game = "" if votes["m2ex"] == votes["rex"] else max(votes, key=votes.get)
        return {"game": game, "votes": votes, "reasons": reasons, "rome_remastered": bool(rr_why)}

    def game(self, name: Optional[str] = None, campaign: Optional[str] = None) -> GameProfile:
        if name:
            return get_game(name)
        found = self.detect_game(campaign)["game"]
        if not found:
            raise ModError("can't tell whether this mod is for M2EX or REX: pass the game (m2ex or rex)")
        return get_game(str(found))
