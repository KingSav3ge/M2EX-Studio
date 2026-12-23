"""Is this folder a usable checkout of the engine source, and what is in it.

Reads only. The requirements are the Build Tool's (both solutions, both
data trees, runtime/) plus the engine's own shared-data rules from
util/shared_data.py and build.py: a path may not exist in both data_shared/
and a game's data tree, and the files in SHARED_DATA_FILES must be in both
games' data.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from ..games import GAMES

REQUIRED_FILES = ("romans.sln", "medieval2.sln", "build.py", "vcpkg.json")
REQUIRED_DIRS = ("src", "runtime", "data_rtw", "data_m2tw")
SHARED_DIR = "data_shared"
#: data files build.py expects in both data_m2tw/data and data_rtw/data
SHARED_DATA_FILES = ("descr_ex.txt", "descr_caps_ex.txt", "descr_aerial_map_ex.txt")


def git_head(root: Path) -> Dict[str, Optional[str]]:
    """Branch and commit of a checkout, read from .git without running git."""
    git = root / ".git"
    if git.is_file():                     # a worktree: "gitdir: <path>"
        text = git.read_text(encoding="utf-8", errors="replace").strip()
        if text.startswith("gitdir:"):
            git = (root / text[7:].strip()).resolve()
    head = git / "HEAD"
    if not head.is_file():
        return {"branch": None, "commit": None}
    ref = head.read_text(encoding="utf-8", errors="replace").strip()
    if not ref.startswith("ref:"):
        return {"branch": None, "commit": ref}
    name = ref[4:].strip()
    commit = None
    if (git / name).is_file():
        commit = (git / name).read_text(encoding="utf-8").strip()
    elif (git / "packed-refs").is_file():
        for line in (git / "packed-refs").read_text(encoding="utf-8", errors="replace").splitlines():
            if line.endswith(" " + name):
                commit = line.split()[0]
    return {"branch": name.replace("refs/heads/", ""), "commit": commit}


def shared_collisions(root: Path, data_root: str) -> List[str]:
    """Paths that are in both data_shared/ and a game's data tree, where at least one is a file."""
    shared, port = root / SHARED_DIR, root / data_root
    out = []
    if shared.is_dir():
        for entry in shared.rglob("*"):
            rel = entry.relative_to(shared)
            other = port / rel
            if other.is_file() or (entry.is_file() and other.is_dir()):
                out.append(rel.as_posix())
    return sorted(out)


def _count(folder: Path) -> Dict[str, int]:
    n = size = 0
    if folder.is_dir():
        for p in folder.rglob("*"):
            if p.is_file():
                n += 1
                size += p.stat().st_size
    return {"files": n, "bytes": size}


def validate(path) -> dict:
    """What a build needs of the source tree, and whether it is there."""
    root = Path(path).expanduser().resolve()
    problems: List[str] = []
    warnings: List[str] = []
    if not root.is_dir():
        return {"source": str(root), "ok": False, "problems": [f"{root} isn't a folder"], "warnings": []}
    for f in REQUIRED_FILES:
        if not (root / f).is_file():
            problems.append(f"{f} is missing")
    for d in REQUIRED_DIRS:
        if not (root / d).is_dir() or not any((root / d).iterdir()):
            problems.append(f"{d}/ is missing or empty")
    games = {}
    for g in GAMES.values():
        data = root / g.data_root
        info = {"solution": g.solution, "solution_present": (root / g.solution).is_file(),
                "data_root": g.data_root, **_count(data)}
        clashes = shared_collisions(root, g.data_root)
        if clashes:
            problems.append(f"{SHARED_DIR}/ and {g.data_root}/ both have: {', '.join(clashes[:6])}"
                            + (" ..." if len(clashes) > 6 else ""))
        info["shared_collisions"] = clashes
        campaigns = data / "data" / "world" / "maps" / "campaign"
        info["campaigns"] = sorted(p.name for p in campaigns.iterdir() if p.is_dir()) if campaigns.is_dir() else []
        games[g.id] = info
    for f in SHARED_DATA_FILES:
        have = [g.id for g in GAMES.values() if (root / g.data_root / "data" / f).is_file()]
        if len(have) != len(GAMES):
            warnings.append(f"{f} should be in both games' data; it is in: {', '.join(have) or 'neither'}")
    if not (root / SHARED_DIR).is_dir():
        warnings.append(f"{SHARED_DIR}/ is missing: build.py stages it into every package")
    if not (root / "vcpkg").is_dir():
        warnings.append("vcpkg/ isn't bootstrapped yet: run bootstrap_vcpkg.bat once before the first build")
    docs = root / "docs" / "scripting" / "generated"
    return {"source": str(root), "ok": not problems, "problems": problems, "warnings": warnings,
            **git_head(root), "games": games, "runtime": _count(root / "runtime"),
            "script_docs": sorted(p.name for p in docs.iterdir() if p.is_dir()) if docs.is_dir() else []}
