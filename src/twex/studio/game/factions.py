"""Faction colours from descr_sm_factions.txt, for the political view.

The file is a list of ``faction <name>`` sections; each has a
``primary_colour red R, green G, blue B`` line (and a secondary one). Newer
mods use a JSON-like descr_sm_factions; only the classic layout is read and
anything else simply gives no colours.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, Tuple

from ..formats.text import TextDoc, strip_comment

_COL = re.compile(r"red\s+(\d+)\s*,\s*green\s+(\d+)\s*,\s*blue\s+(\d+)")


def faction_colours(data_dir: Path) -> Dict[str, Tuple[int, int, int]]:
    path = Path(data_dir) / "descr_sm_factions.txt"
    out: Dict[str, Tuple[int, int, int]] = {}
    if not path.is_file():
        return out
    current = None
    for raw in TextDoc.read(path).lines:
        line = strip_comment(raw)
        if not line:
            continue
        words = line.split()
        if words[0] == "faction" and len(words) > 1:
            current = words[1].rstrip(",")
        elif words[0] == "primary_colour" and current and current not in out:
            m = _COL.search(line)
            if m:
                out[current] = tuple(min(255, int(v)) for v in m.groups())
    return out
