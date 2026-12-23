"""Savegames and replays: what the header at the start of each says.

From the engine source (KingSav3ge/m2tw at 51f3291, the save header and the
game-select record; facts only), the start of a .sav is:

    u8   header version, plus 128 while the save is being written (a save the
         game crashed during keeps the +128: "not fully written")
    u8   game-select version (1, 8-12)
    u16 + UTF-16  the data folder the game ran from (data, or mods/<mod>/data)
    u32 x 5 (x 4 before game-select 12)   the data certificate: checksums of the
         data folder, export_descr_unit.txt, animations (always 0), the custom
         battle categories, and the water settings
    16 bytes      the exe: build date stamp, size, build, exe type, version, CPU
                  variant, checksum
    u32 base checksum, u32 game checksum, i32 random seed, u32 tick mask
    u16 + UTF-16  game name; the world script (the campaign's descr_strat.txt or
                  a battle); the map name
    u8   game type (campaign, scripted battle, custom battle, battle from a campaign)

Saves go in <mod folder>/saves when a mod is running, else the game's saves folder.

M2EX loads header versions 3 to 10 (as of 51f3291); a newer save made by a
newer build is refused. TWIT reads this much and no further: the rest of the
file is the whole campaign, written by the engine object by object.

Written for this project.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import struct
from typing import List

HEADER_MIN, HEADER_MAX = 3, 10
SELECT_VERSIONS = {1: 4, 8: 4, 9: 4, 10: 4, 11: 4, 12: 5}      # game-select version -> certificate slots
CERT_NAMES = ("data folder", "export_descr_unit.txt", "animations", "custom battle categories", "water settings")
GAME_TYPES = {0: "campaign", 1: "scripted battle (descr_battle.txt)", 2: "custom battle", 3: "battle from a campaign"}


class SaveFileError(Exception):
    pass


class _R:
    def __init__(self, b: bytes):
        self.b, self.at = b, 0

    def take(self, n: int) -> bytes:
        if self.at + n > len(self.b):
            raise SaveFileError("the file ends inside its header")
        out = self.b[self.at:self.at + n]
        self.at += n
        return out

    def u8(self) -> int:
        return self.take(1)[0]

    def u32(self) -> int:
        return struct.unpack("<I", self.take(4))[0]

    def i32(self) -> int:
        return struct.unpack("<i", self.take(4))[0]

    def ustr(self) -> str:
        n = struct.unpack("<H", self.take(2))[0]
        if n > 4096:
            raise SaveFileError("a name in the header is implausibly long: not a save from this engine")
        return self.take(2 * n).decode("utf-16-le", "replace")


def read_header(path) -> dict:
    p = Path(path)
    with p.open("rb") as f:
        raw = f.read(65536)
    r = _R(raw)
    v = r.u8()
    out = {"file": str(p), "bytes": p.stat().st_size,
           "modified": datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
           "complete": v < 128, "header_version": v & 127}
    hv = v & 127
    out["this_build_loads_it"] = HEADER_MIN <= hv <= HEADER_MAX
    if not out["this_build_loads_it"]:
        out["why"] = (f"header version {hv}: the engine read by TWIT (51f3291) loads {HEADER_MIN}-{HEADER_MAX}; a newer "
                      "build made it" if hv > HEADER_MAX else f"header version {hv} is older than any the engine reads")
    sv = r.u8()
    out["game_select_version"] = sv
    if sv not in SELECT_VERSIONS:
        out["note"] = f"game-select version {sv} isn't one TWIT knows, so it read no further"
        return out
    out["data_folder"] = r.ustr()
    cert = [r.u32() for _ in range(SELECT_VERSIONS[sv])]
    out["certificate"] = {CERT_NAMES[i]: f"{c:08x}" for i, c in enumerate(cert)}
    stamp, size, build, exe_type, ver, codegen, checksum = struct.unpack("<IIBBBBI", r.take(16))
    try:
        when = datetime.fromtimestamp(stamp, timezone.utc).strftime("%Y-%m-%d") if stamp else ""
    except (OverflowError, OSError, ValueError):
        when = ""
    out["exe"] = {"built": when, "size": size, "build": build, "type": exe_type,
                  "version": f"{ver & 15}.{ver >> 4}", "cpu_variant": codegen,
                  "checksum": f"{checksum:08x}"}
    out["base_checksum"], out["game_checksum"] = f"{r.u32():08x}", f"{r.u32():08x}"
    r.i32()
    r.u32()
    out["game_name"] = r.ustr()
    out["world_script"] = r.ustr()
    out["map_name"] = r.ustr()
    gt = r.u8()
    out["game_type"] = GAME_TYPES.get(gt, str(gt))
    df = out["data_folder"].replace("\\", "/").strip("/")
    out["mod"] = None if df.lower() in ("", "data") else df[:-5] if df.lower().endswith("/data") else df
    ws = out["world_script"].replace("\\", "/")
    parts = ws.split("/")
    if "campaign" in [x.lower() for x in parts]:
        i = [x.lower() for x in parts].index("campaign")
        if i + 1 < len(parts):
            out["campaign"] = parts[i + 1]
    return out


def saves_info(path) -> dict:
    """One savegame's (or replay's) header: whether it was fully written, whether this engine build loads it, the
    mod and campaign it was made with, the exe that made it, and the data checksums multiplayer compares."""
    return read_header(path)


def saves_list(folder, mod: str = "", limit: int = 200) -> dict:
    """Every .sav (and replay) under a folder (a game's saves folder, or mods/<mod>/saves), newest first, with
    its mod, campaign and whether this engine build loads it."""
    root = Path(folder)
    files = sorted((q for q in root.rglob("*") if q.is_file() and q.suffix.lower() in (".sav", ".replay", ".rpl")),
                   key=lambda q: q.stat().st_mtime, reverse=True)
    rows: List[dict] = []
    for q in files:
        try:
            h = read_header(q)
        except (SaveFileError, OSError) as e:
            rows.append({"file": q.name, "error": str(e)})
            continue
        if mod and (h.get("mod") or "").lower().rstrip("/").split("/")[-1] != mod.lower():
            continue
        rows.append({"file": q.relative_to(root).as_posix(), "mod": h.get("mod"), "campaign": h.get("campaign"),
                     "complete": h["complete"], "loads": h["this_build_loads_it"], "modified": h["modified"],
                     "header_version": h["header_version"]})
        if len(rows) >= limit:
            break
    by_mod = {}
    for r in rows:
        by_mod[r.get("mod") or "(the game itself)"] = by_mod.get(r.get("mod") or "(the game itself)", 0) + 1
    return {"folder": str(root), "saves": rows, "by_mod": by_mod,
            "half_written": [r["file"] for r in rows if r.get("complete") is False],
            "refused": [r["file"] for r in rows if r.get("loads") is False]}


def write_test_header(path, data_folder: str = "mods/test/data", world_script: str =
                      "data/world/maps/campaign/imperial_campaign/descr_strat.txt", complete: bool = True,
                      version: int = HEADER_MAX) -> None:
    """A file with just a header, laid out as the engine writes one (for tests)."""
    def ustr(s: str) -> bytes:
        return struct.pack("<H", len(s)) + s.encode("utf-16-le")
    b = bytes([version + (0 if complete else 128), 12]) + ustr(data_folder) + struct.pack("<5I", 1, 2, 0, 3, 0)
    b += struct.pack("<IIBBBBI", 1766000000, 123456, 1, 0, 0x01, 0, 0xABCDEF01)
    b += struct.pack("<IIiI", 7, 8, 9, 10) + ustr("game") + ustr(world_script) + ustr("map") + bytes([0])
    Path(path).write_bytes(b + bytes(64))
