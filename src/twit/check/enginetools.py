"""twit check: rules from what the M2EX/REX engine team's own data tools say
about the files a mod ships (the engine repo's tools/ folder, read in
December 2026 for facts only; no tool code is copied):

* descr_*.txt and export_descr_*.txt must have CRLF line ends: a bare LF
  throws the engine's parser off from there on (about six asserts per
  faction, the engine team's coding rules say).
* the new (R5) lighting puts every light number in one linear unit: 1.0 is
  what a white surface fully facing the light shows at exposure 1. Global
  lighting envs keep exposure at 1 and set the level by their light values. Fire and light effects gained
  keyframe_colour_linear inside `type light` blocks (a torch core is about 3,
  a burning building about 5.5); an old keyframe_colour there is still read,
  as 0-255 bytes converted on load.
* grass atlases are grey masks (mid-grey on average) that the engine tints
  with the battlefield's ground colour; only the bottom quarter (the flower
  row) keeps its own colour.
* REX's HD battle terrain: descr_geography_ex.txt names the textures under
  terrain/battlefield_ex/, by climate, season and ground type.

Written for this project.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple

from . import Context, rule

CAP = 40


def own_dir(mod, rel: str) -> Optional[Path]:
    """A folder under the mod's own data, matched in any case."""
    cur = mod.data
    for part in rel.split("/"):
        if not cur.is_dir():
            return None
        nxt = cur / part
        if not nxt.is_dir():
            nxt = next((q for q in cur.iterdir() if q.is_dir() and q.name.lower() == part.lower()), None)
            if nxt is None:
                return None
        cur = nxt
    return cur


CRLF_NAME = re.compile(r"^(descr_|export_descr_)[^/\\]*\.txt$", re.I)


# ---------------------------------------------------------------------------
# line ends

def lone_lf(data: bytes) -> Tuple[int, int]:
    """(how many LFs have no CR before them, the line of the first), for an 8-bit text file. A UTF-16
    file gives (0, 0): it isn't read this way."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff") or (len(data) > 1 and data[1:2] == b"\0"):
        return 0, 0
    n, first = 0, 0
    at = data.find(b"\n")
    while at != -1:
        if at == 0 or data[at - 1:at] != b"\r":
            n += 1
            if not first:
                first = data.count(b"\n", 0, at) + 1
        at = data.find(b"\n", at + 1)
    return n, first


def to_crlf(data: bytes) -> bytes:
    """Every line end as CRLF (a CR on its own is left alone)."""
    return data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")


def own_descr_files(mod) -> Iterator[Path]:
    """The mod's own descr_*.txt and export_descr_*.txt, in data and every folder under it."""
    if not mod.data.is_dir():
        return
    for q in sorted(mod.data.rglob("*.txt")):
        if CRLF_NAME.match(q.name) and q.is_file():
            yield q


@rule("files")
def _line_ends(c: Context) -> None:
    n = 0
    for q in own_descr_files(c.mod):
        try:
            bare, first = lone_lf(q.read_bytes())
        except OSError:
            continue
        if not bare:
            continue
        n += 1
        if n <= CAP:
            c.add("files.bare_lf", "error", f"{bare} line(s) end in a bare LF, with no CR (the first is line {first}). "
                  "The engine reads descr_ files with CRLF line ends, and a bare LF throws its parser off from there "
                  "on. Editors and git set to Unix line ends cause this.", q, first, fix="files.to_crlf")
    if n > CAP:
        c.add("files.bare_lf", "error", f"...and {n - CAP} more descr_ files with bare LF line ends.", c.mod.data,
              fix="files.to_crlf")


# ---------------------------------------------------------------------------
# lighting

LIGHT_KEYS = ("keyframe_colour", "keyframe_colour_linear")
BYTE_LIKE = 50.0          # no designed light level comes near this; 0-255 bytes do


def light_blocks(text: str) -> List[dict]:
    """The `type light` blocks of an effects file: for each, its first line and the colour keys in it with their
    rows' numbers ({"line", "keys": {key: [(line, [numbers])]}})."""
    out: List[dict] = []
    depth = 0
    light_at: Optional[int] = None        # depth outside the light block being read
    pending_light = False
    cur: Optional[dict] = None
    key: Optional[str] = None
    key_at: Optional[int] = None          # depth outside the key's block
    pending_key: Optional[str] = None
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split(";", 1)[0].strip()
        if not line:
            continue
        words = line.replace("{", " { ").replace("}", " } ").replace(",", " ").split()
        for i, w in enumerate(words):
            if w == "{":
                if pending_light:
                    light_at, pending_light = depth, False
                elif pending_key and cur is not None:
                    key, key_at, pending_key = pending_key, depth, None
                    cur["keys"].setdefault(key, [])
                depth += 1
            elif w == "}":
                depth -= 1
                if key_at is not None and depth == key_at:
                    key = key_at = None
                if light_at is not None and depth == light_at:
                    light_at, cur = None, None
            elif i == 0 and w == "type" and len(words) > 1 and words[1] == "light" and light_at is None:
                pending_light = True
                cur = {"line": n, "keys": {}}
                out.append(cur)
                break
            elif i == 0 and light_at is not None and key is None and w in LIGHT_KEYS:
                pending_key = w
            elif i == 0 and key is not None and cur is not None:
                nums = []
                for x in words:
                    if x in ("{", "}"):
                        break
                    try:
                        nums.append(float(x))
                    except ValueError:
                        nums = []
                        break
                if nums:
                    cur["keys"][key].append((n, nums))
                break
    return out


def env_values(text: str) -> Dict[str, List[str]]:
    vals: Dict[str, List[str]] = {}
    for raw in text.splitlines():
        words = raw.split(";", 1)[0].split()
        if words:
            vals[words[0].lower()] = words[1:]
    return vals


def _luma(nums: List[str]) -> Optional[float]:
    try:
        r, g, b = (float(x) for x in nums[:3])
    except ValueError:
        return None
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


@rule("lighting")
def _effects_light(c: Context) -> None:
    old_files: List[str] = []
    n = 0
    for q in own_descr_files(c.mod):
        try:
            text = q.read_bytes().decode("latin-1")
        except OSError:
            continue
        if "light" not in text or "keyframe_colour" not in text:
            continue
        blocks = light_blocks(text)
        old = 0
        for b in blocks:
            rows = b["keys"].get("keyframe_colour_linear", [])
            hot = next(((ln, nums) for ln, nums in rows if max(nums[1:4] or [0]) > BYTE_LIKE), None)
            if hot and n < CAP:
                n += 1
                c.add("lighting.linear_bytes", "warning", f"keyframe_colour_linear has {max(hot[1][1:4]):g} here. This "
                      "key takes light levels in the engine's linear unit (a torch core is about 3, a burning "
                      "building about 5.5), not 0-255 colour bytes: at this level the light washes everything out. "
                      "Use keyframe_colour for bytes.", q, hot[0])
            if "keyframe_colour" in b["keys"] and "keyframe_colour_linear" not in b["keys"]:
                old += 1
        if old:
            old_files.append(f"{q.name} ({old})")
    if old_files:
        c.add("lighting.old_light_keys", "note", "Light blocks that still use keyframe_colour (0-255 bytes): "
              + ", ".join(old_files[:12]) + (f" and {len(old_files) - 12} more" if len(old_files) > 12 else "")
              + ". M2EX/REX from the Pontus builds on read keyframe_colour_linear and convert these on load, so "
              "they keep the original game's level; the game's own effect files now use keyframe_colour_linear. "
              "Nothing to do unless the lights look wrong.", c.mod.data)


@rule("lighting")
def _envs(c: Context) -> None:
    folder = own_dir(c.mod, "globallighting")
    if folder is None:
        return
    exposure = []
    for q in sorted(folder.rglob("*.txt")):
        try:
            vals = env_values(q.read_bytes().decode("latin-1"))
        except OSError:
            continue
        ex = vals.get("exposure")
        try:
            if ex and abs(float(ex[0]) - 1.0) > 1e-3:
                exposure.append(f"{q.relative_to(folder).as_posix()} ({ex[0]})")
        except ValueError:
            pass
    if exposure:
        c.add("lighting.old_envs", "note", "These lighting envs set an exposure other than 1: "
              + ", ".join(exposure[:10]) + (f" and {len(exposure) - 10} more" if len(exposure) > 10 else "")
              + ". The M2EX/REX lighting from the Pontus builds on keeps exposure at 1 in every env and sets the "
              "level by the light values, in one linear unit, so an env written for the original lighting can look "
              "too dark or too bright. Check a battle in the build you ship for.", folder)


# ---------------------------------------------------------------------------
# grass

FLOWER_V = 0.75           # the bottom quarter of a grass atlas (the flower row) keeps its colour
COLOURED = 24.0           # mean max-min of R, G, B over the blades; a grey mask is near 0


def grass_colour(data: bytes) -> Optional[float]:
    """How coloured a grass atlas's blades are (mean channel spread, 0-255, over the top three quarters where the
    alpha shows), or None when it can't be read here (Pillow missing, or a format Pillow doesn't decode)."""
    try:
        from io import BytesIO
        from PIL import Image
        import numpy as np
    except ImportError:
        return None
    from ..texture import fmt
    if data[:4] != b"DDS " and not (len(data) > 18 and data[2] in (2, 10)):
        try:
            data = fmt.unwrap(data)
        except Exception:
            return None
    try:
        img = Image.open(BytesIO(data))
        img.draft("RGBA", (256, 256))
        img = img.convert("RGBA")
        if max(img.size) > 256:
            img = img.resize((max(1, img.size[0] * 256 // max(img.size)), max(1, img.size[1] * 256 // max(img.size))))
    except Exception:
        return None
    a = np.asarray(img)
    top = a[: max(1, int(a.shape[0] * FLOWER_V))]
    shown = top[..., 3] > 96
    if shown.sum() < 16:
        return None
    rgb = top[..., :3][shown].astype(np.int16)
    return float((rgb.max(axis=1) - rgb.min(axis=1)).mean())


@rule("texture")
def _grass(c: Context) -> None:
    folder = own_dir(c.mod, "new_vegetation/grass")
    if folder is None:
        return
    coloured = []
    for q in sorted(folder.rglob("*")):
        if q.suffix.lower() not in (".dds", ".texture", ".tga") or not q.is_file():
            continue
        try:
            spread = grass_colour(q.read_bytes())
        except OSError:
            continue
        if spread is not None and spread > COLOURED:
            coloured.append(q)
    for q in coloured[:CAP]:
        c.add("texture.grass_coloured", "note", "This grass atlas is coloured. M2EX/REX tint grass "
              "with the battlefield's ground colour and expect grey blades (mid-grey on average); only the bottom "
              "quarter, the flower row, keeps its own colour. A coloured atlas gets tinted twice and looks too dark "
              "or the wrong hue (the Pontus builds ship grey atlases). Make the blades grey.", q)


# ---------------------------------------------------------------------------
# REX's HD battle terrain

def geography_textures(text: str) -> List[Tuple[int, str, str, str, str]]:
    """(line, climate, season, ground type, texture) for every texture line of a descr_geography(_ex).txt."""
    out = []
    stack: List[Tuple[str, str]] = []
    pending: List[str] = []
    words: List[str] = []

    def flush(n: int) -> None:
        nonlocal words, pending
        if words and stack and stack[-1][0] == "season" and words[0] == "texture" and len(words) >= 3:
            climate = next((nm for k, nm in reversed(stack) if k == "climate"), "")
            out.append((n, climate, stack[-1][1], words[1], words[2]))
        elif words:
            pending = words
        words = []

    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split(";", 1)[0].replace("{", " { ").replace("}", " } ")
        for tok in line.split():
            if tok == "{":
                hdr = words or pending
                words, pending = [], []
                if not stack and hdr and (len(hdr) == 1 or (len(hdr) == 3 and hdr[1] == "modifies")):
                    stack.append(("climate", hdr[0]))
                elif stack and stack[-1][0] == "climate" and len(hdr) == 2 and hdr[0] == "season":
                    stack.append(("season", hdr[1]))
                else:
                    stack.append(("other", " ".join(hdr)))
            elif tok == "}":
                flush(n)
                pending = []
                if stack:
                    stack.pop()
            else:
                words.append(tok)
        flush(n)
    return out


@rule("refs", games=("rex",))
def _geography_ex(c: Context) -> None:
    p = c.mod.find("descr_geography_ex.txt", own=True)
    if p is None:
        return
    text = p.read_bytes().decode("latin-1")
    missing = 0
    seen = set()
    for n, climate, season, gtype, tex in geography_textures(text):
        if tex.lower() == "none" or tex.lower() in seen:
            continue
        seen.add(tex.lower())
        rel = tex.replace("\\", "/")
        rel = rel[5:] if rel.lower().startswith("data/") else rel
        if not any(c.mod.find(x) is not None for x in (rel, rel + ".dds", rel.rsplit(".", 1)[0] + ".dds")):
            missing += 1
            if missing <= CAP:
                c.add("refs.geography_texture_missing", "warning", f"{climate}, {season}, {gtype}: the HD battle "
                      f"terrain texture {tex} isn't in the mod or the game (as {tex} or {tex}.dds). That ground "
                      "shows untextured in REX's HD battle terrain.",
                      p, n)
    if missing > CAP:
        c.add("refs.geography_texture_missing", "warning", f"...and {missing - CAP} more missing HD terrain "
              "textures.", p)


# ---------------------------------------------------------------------------
# positional strings files

def bin_header(path: Path) -> Optional[Tuple[int, int]]:
    """(style, count) of a .strings.bin, or None when it isn't one."""
    try:
        with open(path, "rb") as f:
            head = f.read(8)
    except OSError:
        return None
    if len(head) < 8:
        return None
    import struct
    version, count = struct.unpack("<II", head)
    style = version - 0x8000000
    return (style, count) if style in (1, 2) else None


@rule("files")
def _positional_bins(c: Context) -> None:
    from ..formats import strings as st
    folder = c.mod.data / "text"
    if not folder.is_dir():
        return
    tables = st.ENUMERATED_TABLES.get(c.game.id, ())
    for b in sorted(folder.rglob("*.strings.bin")):
        name = b.name[:-len(".strings.bin")].lower()
        if name not in tables:
            continue
        mine = bin_header(b)
        if mine is None:
            continue
        rel = b.relative_to(c.mod.data).as_posix()
        if mine[0] != 1:
            continue
        base = next((d / rel for d in c.mod.data_dirs[1:] if (d / rel).is_file()), None)
        theirs = bin_header(base) if base else None
        if theirs and theirs[0] == 1 and theirs[1] != mine[1]:
            c.add("text.bin_count", "error", f"{b.name} has {mine[1]} strings; the game's own has {theirs[1]}. The "
                  "engine reads this file by position, matching each string to the original game's list of names, "
                  "so from the first missing or extra string on, every line shows in the wrong place.", b)
