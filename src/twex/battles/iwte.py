"""Working with IWTE, a separate program by wilddog and Makanyane, on Medieval II's battle maps.

IWTE (https://github.com/makanyane/IWTE) reads and edits .world files. TWEX doesn't contain it, download it or change it: a
modder says where their own copy is, and TWEX starts it with a task file of its own making. Everything happens in a scratch
folder with copies of the files, never in the mod; what comes back goes through TWEX's preview, backup and undo.

IWTE is by wilddog and Makanyane, building on work by Argantonio and KnightErrant. Written for TWEX.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
from typing import Callable, Dict, List, Optional, Tuple

from ..paths import config_dir
from . import worldfiles as wf

PAGES = ("https://github.com/makanyane/IWTE", "https://www.twcenter.net/resources/iwte.2741/")
WHAT = ("IWTE is a separate program by wilddog and Makanyane, building on work by Argantonio and KnightErrant. It shows and edits "
        "settlement models and much else. TWEX doesn't include or download it: get it from its own page, then say here where its "
        ".exe is.")
#: the first version that takes a task file on its command line
FIRST = (25, 2, 1, 2)
OPEN_KEYS = (("world_file_full_path_in", ".world"), ("collision_file_full_path_in", ".worldcollision"),
             ("animinstances_file_full_path_in", ".animinstances"))
NOTE = "twex-iwte.json"


class IwteError(ValueError):
    pass


# ---------------------------------------------------------------------------
# where it is

def _settings() -> Path:
    return config_dir() / "iwte.json"


def version(exe) -> Optional[Tuple[int, int, int, int]]:
    """(year, month, 1 for a beta or 2, letter or number) from the program's or its folder's name, which is the only place
    that says it."""
    for name in (Path(exe).stem, Path(exe).parent.name):
        m = re.search(r"v?(\d\d)_(\d\d)(?:_(beta)(?:_(\d+))?|_([A-Za-z])(?![A-Za-z]))?", name, re.I)
        if m:
            last = int(m[4] or 1) if m[3] else ord(m[5].upper()) - 64 if m[5] else 0
            return int(m[1]), int(m[2]), 1 if m[3] else 2, last
    return None


def _in_folder(p: Path) -> Path:
    if p.is_dir():
        found = sorted(p.glob("IWTE*.exe"), key=lambda x: version(x) or (0, 0, 0, 0))
        if not found:
            raise IwteError(f"There is no IWTE*.exe in {p}")
        return found[-1]
    return p


def iwte_status(exe=None, do_save: bool = True) -> dict:
    """Where the user's own IWTE is and whether it can be used. exe: remember this one (its folder will do); "none" forgets it."""
    if exe and do_save:
        if str(exe).strip().lower() == "none":
            _settings().unlink(missing_ok=True)
        else:
            p = _in_folder(Path(str(exe).strip().strip('"')))
            if not p.is_file() or p.suffix.lower() != ".exe":
                raise IwteError(f"{p} isn't a program")
            _settings().parent.mkdir(parents=True, exist_ok=True)
            _settings().write_text(json.dumps({"exe": str(p.resolve())}), "utf-8")
    try:
        kept = json.loads(_settings().read_text("utf-8")).get("exe")
    except (OSError, ValueError, AttributeError):
        kept = None
    res = {"what": WHAT, "pages": list(PAGES), "exe": kept, "ready": False, "version": None}
    if not kept:
        return {**res, "next": "Say where your own copy is."}
    if not Path(kept).is_file():
        return {**res, "next": f"{kept} isn't there any more. Say where it is now."}
    v = version(kept)
    res["version"] = None if v is None else Path(kept).stem
    if v is not None and v < FIRST:
        return {**res, "next": "This version is too old: TWEX needs 25_02_beta_2 or newer, the first that can be started with a task. "
                               "Get a newer one from its page."}
    if v is None:
        res["note"] = "Its name gives no version. TWEX needs 25_02_beta_2 or newer."
    return {**res, "ready": True}


def _exe() -> Path:
    s = iwte_status()
    if not s["ready"]:
        raise IwteError(f"{s['what']} {s['next']} {PAGES[0]}")
    return Path(s["exe"])


# ---------------------------------------------------------------------------
# the scratch folder

def work_dir() -> Path:
    return config_dir() / "iwte-work"


def _task(rows, tail=()) -> str:
    return "\n".join(["# made by TWEX"] + [f"<{k}>  {v}" for k, v in rows] + list(tail)) + "\n"


def _quoted(p: Path) -> str:
    return f'"{p}"'


def _world(m, world: str) -> Tuple[str, Path]:
    rel = str(world).replace("\\", "/").strip().strip("/")
    rel = rel[5:] if rel.lower().startswith("data/") else rel
    if ".." in rel.split("/") or not rel.lower().endswith(".world"):
        raise IwteError("Give a .world file by its path in data, such as settlements/north_european/settlements/city/x.world")
    p = m.find(rel)
    if p is None:
        raise IwteError(f"There is no data/{rel} in the mod or the game")
    return rel, p


def _copy_set(m, rel: str, p: Path, to: Path, pictures: bool) -> Tuple[Dict[str, str], List[str]]:
    """Copies the set to to/data. ({ending: path in data}, what isn't there)"""
    raw = p.read_bytes()
    parts, gone = {}, []
    for x in [rel, rel[:rel.rfind(".")] + ".worldcollision"] + wf.refs(raw):
        src = m.find(x)
        if src is None:
            gone.append(x)
            continue
        dst = to / "data" / x
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        parts[Path(x).suffix.lower()] = x
    if pictures:
        folder = to / "data" / "blockset" / "textures"
        folder.mkdir(parents=True, exist_ok=True)
        for x in wf.textures(raw):
            name = x.rsplit("/", 1)[-1]
            src = m.find("blockset/textures/" + name) or m.find(x)
            if src is None:
                gone.append("blockset/textures/" + name)
            else:
                shutil.copyfile(src, folder / name)
    return parts, gone


def _run_hidden(exe: Path, task: Path, seconds: float, cancelled: Optional[Callable[[], bool]]) -> str:
    log = task.with_suffix(".log")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    with open(log, "wb") as out:
        proc = subprocess.Popen([str(exe), "--st", str(task).replace("\\", "/"), "--uh"], cwd=exe.parent, stdout=out,
                                stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=flags)
        end, why = time.monotonic() + seconds, ""
        while proc.poll() is None and not why:
            time.sleep(0.05)
            if cancelled and cancelled():
                why = "Stopped."
            elif time.monotonic() > end:
                why = f"IWTE took longer than {seconds:g} seconds, so TWEX stopped it."
        if why:
            _stop(proc)
    text = log.read_bytes().decode("utf-8", "replace")
    if why:
        raise IwteError(why)
    if proc.returncode:
        raise IwteError(f"IWTE ended with code {proc.returncode}. Its last lines: " + " / ".join(text.strip().splitlines()[-4:]))
    return text


def _stop(proc) -> None:
    """The program unpacks itself and runs as a child of what was started, so both have to end."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    else:
        proc.kill()
    try:
        proc.wait(10)
    except subprocess.TimeoutExpired:
        pass


def export(m, world: str, seconds: float = 180, cancelled: Optional[Callable[[], bool]] = None) -> Tuple[object, dict]:
    """(the parts to draw, what was found) of a battle map model, through a hidden run of IWTE in a folder deleted after."""
    from ..anim import glb
    exe = _exe()
    rel, p = _world(m, world)
    base = work_dir()
    base.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="view-", dir=base))
    try:
        _parts, gone = _copy_set(m, rel, p, tmp / "mod", True)
        (tmp / "game" / "data").mkdir(parents=True)
        task = tmp / "twex_view_task.txt"
        task.write_text(_task([("task_id", "world_list_to_extract"), ("mod_directory_in", _quoted(tmp / "mod")),
                               ("m2_directory_in", _quoted(tmp / "game")), ("directory_out", _quoted(tmp / "out")),
                               ("extract_file_type", "glb"), ("world_name_list", "")], ["\\data\\" + rel.replace("/", "\\")]), "utf-8")
        said = _run_hidden(exe, task, seconds, cancelled)
        made = [x for x in (tmp / "out").rglob("*.glb")] if (tmp / "out").is_dir() else []
        if not made:
            raise IwteError("IWTE made no model. Its last lines: " + " / ".join(said.strip().splitlines()[-4:]))
        parts, unseen = glb.parts(made[0].read_bytes(), glb.beside(made[0], tmp / "mod" / "data" / "blockset" / "textures"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for x in parts:                                 # seen from far off a big picture only makes specks
        x.pictures = [_smaller(q) for q in x.pictures]
    lo, hi = bounds(parts)
    return parts, {"world": "data/" + rel, "from": m.rel(p), "triangles": sum(len(x.tris) for x in parts),
                   "size": [round(float(b - a), 1) for a, b in zip(lo, hi)], "missing_files": gone, "textures_not_shown": unseen,
                   "made_by": exe.stem}


def _smaller(pic, most: int = 512):
    if pic is None or max(pic.shape[:2]) <= most:
        return pic
    import numpy as np
    from PIL import Image
    k = max(pic.shape[:2]) / most
    return np.asarray(Image.fromarray(pic).resize((max(int(pic.shape[1] / k), 1), max(int(pic.shape[0] / k), 1)), Image.BOX))


def lighter(parts, most: int = 60000):
    """The parts with only their largest triangles, quick to draw while the view is being turned."""
    import numpy as np
    from ..anim import view3d
    light, share = [], most / max(sum(len(x.tris) for x in parts), 1)
    for x in parts:
        t = x.tris
        if share < 1 and len(t):
            a, b, c = (x.verts[t[:, k]] for k in range(3))
            big = np.linalg.norm(np.cross(b - a, c - a), axis=1)
            t = t[np.argsort(-big)[:max(int(len(t) * share), 1)]]
        used, new = np.unique(t, return_inverse=True)
        light.append(view3d.Part(x.verts[used], x.uv[used], new.reshape(-1, 3), np.zeros(len(t), int), x.pictures))
    return light


def bounds(parts):
    from ..anim import view3d
    return view3d.bounds(parts)


def iwte_view(mod, world: str, out=None, yaw: float = -35, pitch: float = 35, zoom: float = 1, width: int = 1200, height: int = 800,
              seconds: float = 180, base_data=None, game=None, do_save: bool = True) -> dict:
    """A battle map model (.world) as a picture: IWTE turns it into a model TWEX can draw. out: the PNG to write."""
    from ..campaign.api import _open, _write_out
    from ..campaign.models import _camera, png
    from ..anim import view3d
    m, _g = _open(mod, base_data, game)
    parts, res = export(m, world, seconds)
    if out and do_save:
        res["wrote"] = _write_out(out, png(view3d.draw(parts, width, height, _camera(yaw, pitch, zoom))))
    return res


# ---------------------------------------------------------------------------
# opening a set in IWTE's own window, and bringing it back

def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def iwte_open(mod, world: str, base_data=None, game=None, do_save: bool = False) -> dict:
    """Starts IWTE's own window with a copy of a .world set in a scratch folder (do_save; else says what it would do)."""
    from ..campaign.api import _open
    exe = _exe()
    m, _g = _open(mod, base_data, game)
    rel, p = _world(m, world)
    if not do_save:
        return {"world": "data/" + rel, "program": str(exe), "folder": str(work_dir()),
                "next": "Nothing was started. With save, TWEX copies the set there and starts IWTE with the copy."}
    base = work_dir()
    base.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix=f"open-{Path(rel).stem[:40]}-", dir=base))
    parts, gone = _copy_set(m, rel, p, folder, True)
    files = {x: _sha(folder / "data" / x) for x in parts.values()}
    (folder / NOTE).write_text(json.dumps({"mod": str(m.root.resolve()), "world": rel, "files": files}, indent=1), "utf-8")
    task = folder / "twex_open_task.txt"
    task.write_text(_task([("task_id", "open_world_files")] + [(k, _quoted(folder / "data" / parts[e])) for k, e in OPEN_KEYS
                                                               if e in parts]), "utf-8")
    subprocess.Popen([str(exe), "--st", str(task).replace("\\", "/")], cwd=exe.parent, stdin=subprocess.DEVNULL,
                     creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
    return {"world": "data/" + rel, "folder": str(folder), "copied": ["data/" + x for x in files], "missing_files": gone,
            "next": "IWTE is starting with the copy. Save there in the same folder, over the copy or under another name, then bring "
                    "the changes into the mod."}


def iwte_works() -> dict:
    """The copies that were opened in IWTE, newest first, and which of their files changed."""
    rows = []
    for p in sorted(work_dir().glob("open-*/" + NOTE), key=lambda x: -x.stat().st_mtime) if work_dir().is_dir() else ():
        try:
            n = json.loads(p.read_text("utf-8"))
            rows.append({"folder": str(p.parent), "world": "data/" + n["world"], "mod": n["mod"], "changed": sorted(_changed(p.parent, n))})
        except (OSError, ValueError, KeyError):
            continue
    return {"works": rows, "folder": str(work_dir())}


def _changed(folder: Path, note: dict) -> Dict[str, Path]:
    """{path in data: the file to take}. A file saved beside the copy under another name counts for the one with its ending, when
    there is just one such."""
    out: Dict[str, Path] = {}
    for x, sha in note["files"].items():
        own = folder / "data" / x
        if own.is_file() and _sha(own) != sha:
            out[x] = own
    known = {(folder / "data" / x).resolve() for x in note["files"]}
    for x in note["files"]:
        if x in out:
            continue
        more = [q for q in sorted((folder / "data" / x).parent.glob("*")) if q.is_file() and q.resolve() not in known
                and q.suffix.lower() == Path(x).suffix.lower()]
        if len(more) > 1:
            raise IwteError(f"There are {len(more)} new {Path(x).suffix} files in {more[0].parent}: keep the one to use.")
        if more:
            out[x] = more[0]
    return out


def iwte_bring(mod, folder: str = "", base_data=None, game=None, do_save: bool = False) -> dict:
    """Brings the files changed in IWTE into the mod, as a plan or saved with a backup. folder: which copy, the newest of this
    mod's unless given. The files keep the names the set had."""
    from ..campaign.api import _commit, _open
    m, _g = _open(mod, base_data, game)
    if folder:
        at = Path(folder)
    else:
        mine = [w for w in iwte_works()["works"] if Path(w["mod"]) == m.root.resolve()]
        if not mine:
            raise IwteError("Nothing of this mod was opened in IWTE yet.")
        at = Path(mine[0]["folder"])
    if work_dir().resolve() not in at.resolve().parents or not (at / NOTE).is_file():
        raise IwteError(f"{at} isn't one of the folders TWEX made for IWTE")
    note = json.loads((at / NOTE).read_text("utf-8"))
    if Path(note["mod"]) != m.root.resolve():
        raise IwteError(f"That copy was made from {note['mod']}, not from this mod.")
    take = _changed(at, note)
    if not take:
        return {"folder": str(at), "changes": [], "next": "No file there differs from the copy TWEX made. Save in IWTE first."}
    files, said, warn = {}, [], []
    for x, src in take.items():
        raw = src.read_bytes()
        now = m.find(x)
        if now is not None and _sha(now) != note["files"][x]:
            warn.append(f"data/{x} changed since the copy was made; this replaces it.")
        if x.lower().endswith(".world"):
            lack = [r for r in wf.refs(raw) if m.find(r) is None and r not in take]
            if not raw or not wf.refs(raw):
                raise IwteError(f"{src} doesn't look like a finished .world")
            warn += [f"The new .world names {r}, which isn't there." for r in lack]
        files["data/" + x] = raw
        said.append(f"data/{x}: {len(raw):,} bytes from IWTE" + ("" if src.name.lower() == Path(x).name.lower() else f" ({src.name})"))
    return _commit(m, files, f"{note['world'].rsplit('/', 1)[-1]} changed in IWTE", said, True, do_save, {"folder": str(at)}, warn)
