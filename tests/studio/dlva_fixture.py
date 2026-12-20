"""The real DLVA signed-height fixture: the 78 HGT sample edits of the
atlas-caux-bray-pass candidate, applied with the Studio's own tools to a
temporary copy of the installed map files.

Nothing here writes to the installed mod: its map files are only read
(copied once into a temp folder that the caller deletes). The paths can be
overridden with DLVA_MOD (the mod folder) and DLVA_CANDIDATE (CANDIDATE.json).
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np

MOD = Path(os.environ.get("DLVA_MOD", r"C:\Program Files (x86)\Steam\steamapps\common"
                                      r"\Medieval II Total War\mods\Deus_Lo_Vult_Ascendance_Beta_1180"))
CANDIDATE = Path(os.environ.get("DLVA_CANDIDATE", str(
    Path.home() / "Documents/DLVA/work/atlas-caux-bray-pass-48d9ffc0-20261129/candidate/CANDIDATE.json")))
HGT_REL = "data/world/maps/base/map_heights.hgt"
BEFORE_SHA = "69c3427ef4538eb7623c54a5a62c723357e8351d102dc2e2539395d518e1c578"
AFTER_SHA = "30ff3d29738307f69a0b6fd350257b49777bc82984f9188b2909bd9342c1b237"
#: what a map folder needs for the Studio to open it
MAP_FILES = ("descr_terrain.txt", "descr_regions.txt", "map_regions.tga", "map_heights.tga",
             "map_heights.hgt", "map_ground_types.tga", "map_climates.tga", "map_features.tga")
#: the province names file the Studio opens with every map
NAMES_REL = "data/text/imperial_campaign_regions_and_settlement_names.txt"


def sha(path_or_bytes) -> str:
    data = path_or_bytes if isinstance(path_or_bytes, (bytes, bytearray)) else Path(path_or_bytes).read_bytes()
    return hashlib.sha256(data).hexdigest()


def available() -> Optional[str]:
    """None when the fixture can run, else why not."""
    if not CANDIDATE.is_file():
        return f"{CANDIDATE} not found"
    base = MOD / "data/world/maps/base"
    missing = [n for n in MAP_FILES if not (base / n).is_file()]
    if not (MOD / NAMES_REL).is_file():
        missing.append(NAMES_REL)
    if missing:
        return f"{base} lacks {', '.join(missing)}"
    return None


def edits() -> Tuple[List[Tuple[int, int, int, float, float]], dict]:
    """[(x, y_from_south, byte_offset, old, new)] and the HGT layer record."""
    data = json.loads(CANDIDATE.read_text(encoding="utf-8"))
    layer = data["layers"][HGT_REL]
    out = []
    for x, y, off, old_hex, new_hex in layer["forward"]:
        old = float(np.frombuffer(bytes.fromhex(old_hex), dtype="<f4")[0])
        new = float(np.frombuffer(bytes.fromhex(new_hex), dtype="<f4")[0])
        out.append((int(x), int(y), int(off), old, new))
    return out, layer


def copy_map(dest: Path) -> Path:
    """A minimal mod in ``dest`` holding copies of the installed base map
    files (read-only use of the install). Returns the mod folder."""
    base = dest / "data/world/maps/base"
    base.mkdir(parents=True)
    src = MOD / "data/world/maps/base"
    for name in MAP_FILES:
        shutil.copy2(src / name, base / name)
    (dest / NAMES_REL).parent.mkdir(parents=True)
    shutil.copy2(MOD / NAMES_REL, dest / NAMES_REL)
    return dest
