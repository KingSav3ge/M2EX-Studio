"""Texture functions for the command line (twex texture ...), the MCP tools
(twex_texture_*) and the window's Textures tab. Writes go through a save
plan: a dry run until do_save.

Written for this project.
"""
from __future__ import annotations

from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple

from .. import save
from . import fmt

PIC_EXT = (".dds", ".tga")


def info(path) -> dict:
    """A .texture's header and picture (size, format, mipmaps, alpha) and what the engine will make of it; or a
    .dds / .tga picture's own header."""
    p = Path(path)
    data = p.read_bytes()
    if p.suffix.lower() == ".texture":
        t = fmt.read(data)
        return {"file": str(p), **t.as_dict()}
    pic = fmt.picture(data)
    return {"file": str(p), "picture": pic.as_dict(), "problems": fmt.picture_problems(pic)}


def _root(dest: Path, root) -> Path:
    if root:
        return Path(root).resolve()
    d = dest.resolve()
    for parent in d.parents:
        if parent.name.lower() == "data":
            return parent.parent
    return d.parent if d.suffix else d


def _gather(path: Path, exts) -> List[Path]:
    if path.is_dir():
        return sorted(q for q in path.rglob("*") if q.is_file() and q.name.lower().endswith(exts))
    return [path]


def _texture_name(p: Path) -> str:
    n = p.name
    low = n.lower()
    for suffix in (".tga.dds", ".dds", ".tga"):
        if low.endswith(suffix):
            return n[: -len(suffix)] + ".texture"
    return n + ".texture"


def to_texture(path, out=None, root=None, do_save: bool = False) -> dict:
    """.dds (or .tga) to .texture: one file, or every one under a folder. x.dds and x.tga.dds become x.texture
    beside them (or under out, keeping the folder layout). Dry run until do_save."""
    src = Path(path)
    files = _gather(src, PIC_EXT)
    if not files:
        raise ValueError(f"no .dds or .tga files at {src}")
    dest_dir = Path(out) if out else None
    base = _root(dest_dir or (src if src.is_dir() else src.parent), root)
    plan: Dict[str, bytes] = {}
    skipped = []
    for f in files:
        try:
            data = fmt.wrap(f.read_bytes())
        except fmt.TextureError as e:
            skipped.append(f"{f.name}: {e}")
            continue
        target = ((dest_dir / f.relative_to(src).parent) if (dest_dir and src.is_dir()) else (dest_dir or f.parent)) \
            / _texture_name(f)
        rel = target.resolve().relative_to(base).as_posix() if target.resolve().is_relative_to(base) else None
        if rel is None:
            raise ValueError(f"{target} is outside {base}; give root, the folder to write under")
        plan[rel] = data
    p = save.plan_files(base, plan, f"to .texture ({len(plan)})", {k: "converted" for k in plan})
    from ..actions import commit
    return commit(p, do_save, {"converted": len(plan), "skipped": skipped[:50]})


def to_dds(path, out=None, root=None, do_save: bool = False) -> dict:
    """.texture to the picture inside it (.dds or .tga): one file or a folder. Dry run until do_save."""
    src = Path(path)
    files = _gather(src, (".texture",))
    if not files:
        raise ValueError(f"no .texture files at {src}")
    dest_dir = Path(out) if out else None
    base = _root(dest_dir or (src if src.is_dir() else src.parent), root)
    plan: Dict[str, bytes] = {}
    skipped = []
    for f in files:
        data = f.read_bytes()
        try:
            t = fmt.read(data)
        except fmt.TextureError as e:
            skipped.append(f"{f.name}: {e}")
            continue
        ext = t.picture.kind if t.picture.kind in ("dds", "tga") else t.extension or "dds"
        target = ((dest_dir / f.relative_to(src).parent) if (dest_dir and src.is_dir()) else (dest_dir or f.parent)) \
            / (f.stem + "." + ext)
        if not target.resolve().is_relative_to(base):
            raise ValueError(f"{target} is outside {base}; give root, the folder to write under")
        plan[target.resolve().relative_to(base).as_posix()] = data[t.size:]
    p = save.plan_files(base, plan, f"from .texture ({len(plan)})", {k: "unwrapped" for k in plan})
    from ..actions import commit
    return commit(p, do_save, {"converted": len(plan), "skipped": skipped[:50]})


def scan(path, limit: int = 300) -> dict:
    """Every .texture (and .dds) under a folder: size, format, mipmaps, and the problems the engine would have."""
    root = Path(path)
    rows, counts = [], {"files": 0, "with_problems": 0}
    for f in _gather(root, (".texture", ".dds")):
        counts["files"] += 1
        try:
            d = info(f)
        except (fmt.TextureError, OSError) as e:
            d = {"file": str(f), "problems": [str(e)]}
        if d.get("problems"):
            counts["with_problems"] += 1
            if len(rows) < limit:
                pic = d.get("picture", {})
                rows.append({"file": f.relative_to(root).as_posix() if root.is_dir() else f.name,
                             "size": f"{pic.get('width')}x{pic.get('height')}" if pic else "",
                             "format": pic.get("format", ""), "problems": d["problems"]})
    return {"folder": str(root), **counts, "problems": rows}


TEX_RE = re.compile(r"[\w ./\\()'-]+?\.(?:texture|tga|dds)", re.I)


def model_textures(text: str) -> List[Tuple[str, int]]:
    """Texture paths named in descr_model_battle.txt (texture lines) or a modeldb, with their line."""
    out: List[Tuple[str, int]] = []
    for n, raw in enumerate(text.split("\n"), 1):
        line = raw.split(";", 1)[0]
        if "texture" not in line.lower() and ".texture" not in line.lower():
            continue
        for m in re.finditer(r"([A-Za-z0-9_./\\() '-]+?\.(?:texture|tga|dds))(?=[\s,]|$)", line, re.I):
            path = m.group(1).strip().replace("\\", "/")
            if "/" in path:
                out.append((path.split()[-1] if " " in path and not path.startswith(("unit", "data")) else path, n))
    return out


def resolve(mod, rel: str) -> Optional[Path]:
    """The file the engine loads for a model texture path: the .texture (it swaps a .tga or .dds name for
    .texture), else the path as written."""
    r = rel.replace("\\", "/")
    r = r[5:] if r.lower().startswith("data/") else r
    stem = re.sub(r"\.(tga|dds|texture)$", "", r, flags=re.I)
    return mod.find(stem + ".texture") or mod.find(r)
