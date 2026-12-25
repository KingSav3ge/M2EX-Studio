"""Battle map saves (map.wfc) written by x64 builds before the engine's road-count fix.

What is known, from the engine's docs/battle_editor/README.md: map.wfc starts with TOPO and is one stream with
no section lengths. The road section writes its collection counts; x64 builds before commit 03d9ebc85 wrote them
as 8 bytes where the reader takes 4. The surplus bytes push the reader off the 'SR' topography records, the
topography load stops, and the map opens flat with the buildings floating. Builds with the fix read the old
framing too, but every other build loads such a map flat.

This module finds the run of SR records that ends the file and looks just before it for the road section's
header: a 1 byte, the road format version (1), a 32-bit mask of which collections follow (1, 2 or 3), then each
collection's count. Counts of 0 written 8 bytes wide are the surplus. Only road-free maps can be judged this
way; a map with roads is reported as not checked. The method closely follows the engine project's own
helper script, docs/battle_editor/tools/check_map.py (see NOTICE.md).
"""
from __future__ import annotations

import struct
from typing import List, Optional, Tuple

ROAD_FORMAT = 1


def _records_from(d: bytes, start: int) -> Tuple[int, int]:
    """(records, end offset) of the SR records chained from start."""
    o, n, size = start, 0, len(d)
    while o + 8 < size and d[o:o + 2] == b"SR":
        ver = struct.unpack_from("<H", d, o + 2)[0]
        if not 3 <= ver <= 6:
            break
        p = o + 4 + 16 + 2 + (1 if ver >= 6 else 0) + 16
        if p + 4 > size:
            break
        count = struct.unpack_from("<I", d, p)[0]
        p += 4
        if p + count * 4 > size:
            break
        o, n = p + count * 4, n + 1
    return n, o


def find_records(d: bytes, limit: int = 0x200000) -> Optional[int]:
    """Where the chain of SR records that runs to the end of the file starts, or None."""
    i = 0
    while True:
        i = d.find(b"SR", i + 1)
        if i < 0 or i > limit:
            return None
        n, end = _records_from(d, i)
        if n >= 2 and end == len(d):
            return i


def surplus(d: bytes, records: int) -> int:
    """Surplus bytes in an empty road section just before the records (0 when it is framed right)."""
    for mask in (3, 1, 2):
        fat = bin(mask).count("1")
        o = records - (1 + 4 + 4 + fat * 8)
        if o < 0 or d[o] != 1:
            continue
        if struct.unpack_from("<I", d, o + 1)[0] != ROAD_FORMAT or struct.unpack_from("<I", d, o + 5)[0] != mask:
            continue
        if all(struct.unpack_from("<Q", d, o + 9 + k * 8)[0] == 0 for k in range(fat)):
            return fat * 4
    return 0


def check(data: bytes) -> List[dict]:
    """Findings for one map.wfc: code, severity, message."""
    if data[:4] != b"TOPO":
        return [{"code": "wfc.not_topo", "severity": "error",
                 "message": "This map.wfc doesn't start with TOPO: it isn't a battle map save the engine reads."}]
    at = find_records(data)
    if at is None:
        return [{"code": "wfc.records", "severity": "warning",
                 "message": "The topography records can't be followed to the end of the file. The map may load "
                            "flat; a map with roads can't be judged this way."}]
    n = surplus(data, at)
    if n:
        return [{"code": "wfc.road_counts", "severity": "error",
                 "message": f"{n} surplus bytes in the road section: saved by an x64 build before the road-count "
                            "fix (03d9ebc85). Builds without the fix load it flat, with the buildings floating. "
                            "The engine repository's docs/battle_editor/tools/repair_map.py takes the surplus bytes out; or "
                            "open and save the map again in a build with the fix."}]
    return []
