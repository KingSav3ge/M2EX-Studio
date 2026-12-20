"""A faction's look in one place: its colours, its loading-screen logo, its
symbol pictures, its logos on the interface (sprites named in
descr_sm_factions.txt) and its campaign map symbol and banner index, all
read from and written to the mod's files.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from ..formats.text import TextDoc, strip_comment
from ..game.moddata import BlockFile, ModData
from .mapdoc import MapDoc, StudioError
from .save import FileChange, SavePlan

COLOUR = re.compile(r"red\s*(\d+)\s*,\s*green\s*(\d+)\s*,\s*blue\s*(\d+)", re.IGNORECASE)
KEYS = ("symbol", "rebel_symbol", "primary_colour", "secondary_colour", "loading_logo", "standard_index",
        "logo_index", "small_logo_index")


@dataclass
class Look:
    faction: str
    culture: str
    religion: str
    primary: Optional[Tuple[int, int, int]]
    secondary: Optional[Tuple[int, int, int]]
    values: Dict[str, str]

    def picture_paths(self) -> Dict[str, str]:
        """The pictures that show this faction, by what they are."""
        out = {}
        if self.values.get("loading_logo"):
            out["Loading screen logo"] = self.values["loading_logo"]
        out["Faction symbol (ui/faction_symbols)"] = f"ui/faction_symbols/{self.faction}.tga"
        return out


class FactionLooks:
    """descr_sm_factions.txt, edited in memory."""

    def __init__(self, doc: MapDoc):
        self.doc = doc
        self.md = ModData(doc.mod.data)
        self.path = doc.mod.data / "descr_sm_factions.txt"
        if not self.path.is_file():
            raise StudioError("This mod has no descr_sm_factions.txt of its own.")
        self.text = TextDoc.read(self.path)
        self.blocks = BlockFile(self.text, ModData.FILES["factions"][1])
        self._orig = self.text.encode()

    def factions(self) -> List[str]:
        return self.blocks.names()

    def _line(self, faction: str, key: str) -> Optional[int]:
        b = self.blocks.get(faction)
        if b is None:
            raise StudioError(f"No faction {faction}.")
        for i in range(b.start, b.stop):
            w = strip_comment(self.text.lines[i]).split(None, 1)
            if w and w[0] == key:
                return i
        return None

    def look(self, faction: str) -> Look:
        vals = {}
        for k in KEYS + ("culture", "religion"):
            i = self._line(faction, k)
            if i is not None:
                w = strip_comment(self.text.lines[i]).split(None, 1)
                vals[k] = w[1].strip() if len(w) > 1 else ""

        def col(k):
            m = COLOUR.search(vals.get(k, ""))
            return tuple(int(x) for x in m.groups()) if m else None
        return Look(faction, vals.get("culture", ""), vals.get("religion", ""), col("primary_colour"),
                    col("secondary_colour"), vals)

    def set(self, faction: str, key: str, value: str) -> None:
        """Set ``key`` to ``value``, keeping the line's tabs and any comment."""
        i = self._line(faction, key)
        if i is None:
            b = self.blocks.get(faction)
            after = self._line(faction, "religion") or b.start
            self.text.insert(after + 1, [f"{key}\t\t\t\t\t{value}"])
        else:
            raw = self.text.lines[i]
            body, sep, comment = raw.partition(";")
            m = re.match(r"^(\s*\S+)(\s+)", body)
            gap = m.group(2) if m else "\t"
            self.text.set(i, f"{m.group(1) if m else key}{gap}{value}" + (("  " + sep + comment) if sep else ""))
        self.blocks.index()

    def set_colour(self, faction: str, which: str, rgb: Tuple[int, int, int]) -> None:
        if any(not 0 <= c <= 255 for c in rgb):
            raise StudioError("Colours go from 0 to 255.")
        self.set(faction, f"{which}_colour", f"red {rgb[0]}, green {rgb[1]}, blue {rgb[2]}")

    def unsaved(self) -> bool:
        return self.text.encode() != self._orig

    def plan(self) -> SavePlan:
        p = SavePlan(self.doc.mod.root, "faction looks")
        if self.unsaved():
            p.changes.append(FileChange(self.doc.mod.rel(self.path), "write", self.text.encode(),
                                        "faction colours, logos and symbols"))
        return p

    def saved(self) -> None:
        self._orig = self.text.encode()


def logo_sprites(md: ModData, look: Look) -> List[Tuple[str, str, str]]:
    """(label, sprite definitions file, sprite name) of the faction's logos on
    the interface."""
    out = []
    if look.values.get("logo_index"):
        out.append(("Logo (faction screens)", "ui/strategy.sd.xml", look.values["logo_index"]))
    if look.values.get("small_logo_index"):
        out.append(("Small logo", "ui/shared.sd.xml", look.values["small_logo_index"]))
    return out
