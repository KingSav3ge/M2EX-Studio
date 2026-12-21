"""The Studio's engine as the browser edition uses it.

``worker.js`` runs this inside Pyodide. It has no browser code of its own, so
``tests/test_web.py`` runs it under ordinary Python too.

The page reads the chosen mod folder and hands over two things: the files the
engine needs (map layers, text, XML, battle models) and the names of all the
rest. Both go into an in-memory folder, the rest as empty files, so rules that
ask whether a picture or model exists get the right answer without the whole
mod being read. Paths are stored in lower case because the in-memory folder
tells ``Data`` from ``data`` and Windows doesn't; downloads get the mod's own
spelling back.

Nothing here can write to the person's mod. Changes leave as a ZIP.
"""
from __future__ import annotations

import gc
import io
import json
import time
import zipfile
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np

from twex.studio.edit import linediff, save
from twex.studio.edit.mapdoc import StudioError
from twex.studio.mcp.session import Session
from twex.studio.ui.render import VIEW_LABELS, VIEWS, Renderer

MAP_MARK = "world/maps/base/map_regions.tga"
#: read in full; everything else is only a name
TEXT_TYPES = (".txt", ".xml", ".modeldb")
MAP_TYPES = (".tga", ".hgt")


def locate(paths: Iterable[str]) -> str:
    """The part of every path that comes before ``data/``, given paths as the
    browser lists them (first part is the chosen folder's name). The mod
    folder or its data folder may be chosen. Backups kept inside the mod hold
    maps too, so the outermost one is taken."""
    hits = [p for p in paths if p.lower() == MAP_MARK or p.lower().endswith("/" + MAP_MARK)]
    if not hits:
        raise StudioError("That folder has no data/world/maps/base/map_regions.tga. "
                          "Choose the mod's folder, the one with data inside it.")
    depth = min(p.count("/") for p in hits)
    hits = [p for p in hits if p.count("/") == depth]
    if len(hits) > 1:
        raise StudioError(f"That folder holds {len(hits)} mods. Choose one mod's folder.")
    return hits[0][:-len(MAP_MARK)]


def wanted(rel: str) -> bool:
    """Whether the engine reads the contents of ``rel`` (relative to data)."""
    r = rel.lower()
    return r.endswith(TEXT_TYPES) or (r.startswith("world/maps/") and r.endswith(MAP_TYPES))


def sort_files(paths: List[str]) -> dict:
    """Which of the folder's files to read, and which only to name:
    ``{"name", "read": [[index, rel], ...], "named": [rel, ...]}``, with each
    ``rel`` relative to the mod folder."""
    prefix = locate(paths)
    low = prefix.lower()
    parts = [p for p in prefix.split("/") if p]
    if parts and parts[-1].lower() == "data":
        parts.pop()
    read, named, packs = [], [], False
    mod = "/".join(parts) + "/" if parts else ""
    for i, p in enumerate(paths):
        if p.lower().startswith(low):
            rel = p[len(prefix):]
            if wanted(rel):
                read.append([i, "data/" + rel])
            else:
                named.append("data/" + rel)
        elif p.lower().startswith(mod.lower() + "packs/") and p.lower().endswith(".pack"):
            packs = True
    return {"name": parts[-1] if parts else "mod", "read": read, "named": named, "packs": packs}


def free() -> None:
    """Free a map that was let go. A session and its map refer to each other,
    so only Python's cycle collector frees them, and it counts objects, not
    bytes: a few large arrays never prompt it. In a browser, memory taken
    stays taken (up to 4 GB in all), so a large mod opened again without this
    keeps every earlier copy until the page runs out."""
    gc.collect()


def _rgba(argb: np.ndarray) -> bytes:
    """0xAARRGGBB pixels as the R, G, B, A bytes a canvas takes."""
    a = np.ascontiguousarray(argb, dtype=np.uint32)
    return ((a & 0xFF00FF00) | ((a >> 16) & 0xFF) | ((a & 0xFF) << 16)).astype("<u4").tobytes()


class Web:
    def __init__(self, root: str = "/mod"):
        self.root = Path(root)
        self.session = Session()
        self.render: Optional[Renderer] = None
        self.spelling: Dict[str, str] = {}
        self.named: set = set()
        self._made: set = set()

    # -- taking the folder in ---------------------------------------------
    def place(self, rel: str) -> str:
        """Where to write ``rel``. The page writes the file itself: handing
        100 MB layers through Python would copy them several times."""
        low = rel.replace("\\", "/").lower()
        if any(p in ("", ".", "..") for p in low.split("/")):
            raise StudioError(f"{rel} isn't a path inside the mod.")
        target = self.root / low
        if target.parent not in self._made:
            target.parent.mkdir(parents=True, exist_ok=True)
            self._made.add(target.parent)
        self.spelling[low] = rel
        return str(target)

    def name_only(self, rels: Iterable[str]) -> None:
        for rel in rels:
            Path(self.place(rel)).touch()
            self.named.add(rel.lower())

    def original_name(self, rel: str) -> str:
        """The mod's own spelling of ``rel``; a new file takes the spelling
        of the folder it goes in."""
        if rel in self.spelling:
            return self.spelling[rel]
        folder = rel.rsplit("/", 1)[0] + "/" if "/" in rel else ""
        if folder:
            for low, real in self.spelling.items():
                if low.startswith(folder):
                    return real[:len(folder)] + rel[len(folder):]
        return rel

    # -- the engine ----------------------------------------------------------
    def open(self, campaign: Optional[str] = None) -> dict:
        self.session.open(str(self.root), campaign)
        self.render = Renderer(self.session.need())
        free()
        return self.status()

    def discard(self) -> dict:
        out = self.session.discard()
        self.render = Renderer(self.session.need())
        free()
        return out

    def close(self) -> None:
        """Let go of the map. The page calls this before dropping a mod."""
        self.session.doc = None
        self.render = None
        free()

    def status(self) -> dict:
        d = self.session.need()
        out = self.session.status()
        out["views"] = [{"code": v, "label": VIEW_LABELS[v]} for v in VIEWS
                        if v == "political" or d.usable(v) or (v == "heights" and d.signed_mode)]
        out["markers"] = [[m.kind, m.x, m.y, m.region] for m in d.markers()]
        return out

    def _box(self) -> Tuple[int, int, int, int]:
        d = self.session.need()
        return 0, 0, d.width - 1, d.height - 1

    def base_image(self, view: str) -> bytes:
        if view not in VIEWS:
            raise StudioError(f"There is no view called {view}.")
        self.render.view = view
        self.render.refresh_political()
        return _rgba(self.render._base_box(self._box()))

    def overlay_image(self, borders: bool, coast: bool, rivers: bool) -> bytes:
        r = self.render
        r.show_borders, r.show_coast, r.show_rivers, r.selected = bool(borders), bool(coast), bool(rivers), None
        return _rgba(r._over_box(self._box()))

    def outline(self, name: str) -> Optional[Tuple[dict, bytes]]:
        """The selected province's edge: where it goes, and its pixels."""
        r = self.render
        was = r.show_borders, r.show_coast, r.show_rivers
        r.selected = name
        try:
            r.show_borders = r.show_coast = r.show_rivers = False
            box = r.selected_box()
            if box is None:
                return None
            d = self.session.need()
            box = (max(0, box[0] - 1), max(0, box[1] - 1),
                   min(d.width - 1, box[2] + 1), min(d.height - 1, box[3] + 1))
            return ({"x": box[0], "y": box[1], "w": box[2] - box[0] + 1, "h": box[3] - box[1] + 1},
                    _rgba(r._over_box(box)))
        finally:
            r.selected = None
            r.show_borders, r.show_coast, r.show_rivers = was

    def inspect(self, x: int, y: int, view: str) -> dict:
        out = self.session.inspect_tile(int(x), int(y), view)
        out.pop("selection_context", None)
        return out

    def province(self, name: str) -> dict:
        out = self.session.province(name)
        out.pop("selection_context", None)
        self.render.selected = name
        box = self.render.selected_box()
        self.render.selected = None
        out["box"] = list(box) if box else None
        return out

    # -- taking changes out ----------------------------------------------------
    def _plan(self) -> save.SavePlan:
        p = save.plan(self.session.need(), "browser edition")
        for c in p.changes:
            if c.action == "write" and c.rel in self.named:
                # its contents were never read, so a change would be built on an empty file
                raise StudioError(f"{self.original_name(c.rel)} wasn't read, so it can't be changed here.")
        return p

    def changes(self) -> dict:
        p = self._plan()
        return {"summary": p.summary(),
                "changes": [{"file": self.original_name(c.rel), "action": c.action, "why": c.why, "bytes": c.size,
                             "lines": "\n".join(linediff.text(linediff.of_change(p.root, c), ""))}
                            for c in p.changes]}

    def download(self) -> bytes:
        p = self._plan()
        if p.empty():
            raise StudioError("There is nothing to download: no files have changed.")
        d = self.session.need()
        notes = [f"TWEX map editor, browser edition: changes to {d.mod.root.name}",
                 time.strftime("%Y-%m-%d %H:%M"), "",
                 "To use them: close the game and the Studio, then copy what is inside",
                 '"changed" over the mod folder (the one with data inside it).',
                 'To go back: copy what is inside "originals" the same way, then delete',
                 "the files marked new below.", ""]
        stamp = time.localtime()[:6]
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            def put(name: str, data: bytes) -> None:
                info = zipfile.ZipInfo(name, stamp)
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, data)
            for c in p.changes:
                real = self.original_name(c.rel)
                if c.action == "delete":
                    notes.append(f"DELETE   {real}  ({c.why})")
                    continue
                put(f"changed/{real}", c.data)
                if c.action == "write":
                    put(f"originals/{real}", (p.root / c.rel).read_bytes())
                notes.append(f"{'changed' if c.action == 'write' else 'new':8} {real}  ({c.why})")
            if any(c.action == "delete" for c in p.changes):
                notes += ["", "Delete the files marked DELETE yourself: a ZIP can't. If map.rwm is",
                          "left in place, the game keeps using the old map."]
            put("READ ME FIRST.txt", ("\r\n".join(notes) + "\r\n").encode("utf-8"))
        return buf.getvalue()


ACTIONS = {
    "status": lambda w, a: w.status(),
    "inspect": lambda w, a: w.inspect(a["x"], a["y"], a["view"]),
    "province": lambda w, a: w.province(a["name"]),
    "provinces": lambda w, a: w.session.provinces(limit=5000),
    "check": lambda w, a: w.session.check(limit=10000),
    "fix": lambda w, a: w.session.fix(a["code"]),
    "undo": lambda w, a: w.session.undo(),
    "redo": lambda w, a: w.session.redo(),
    "changes": lambda w, a: w.changes(),
    "discard": lambda w, a: w.discard(),
}


def call(web: Web, action: str, args: str) -> str:
    """One request from the page, JSON in and out."""
    return json.dumps(ACTIONS[action](web, json.loads(args)))
