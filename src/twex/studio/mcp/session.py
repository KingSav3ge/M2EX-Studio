"""The Studio without a window: one open mod and what can be done to it.

Every edit goes through the same engine the window uses (``edit.paint``,
``MapDoc`` steps, ``check.rules``, ``edit.save``), so an assistant gets the
Studio's protections: settlement and port tiles are left alone, signed
heights stay land-only, each edit is one undo step, and a save backs up
what it replaces and can be undone from History. Nothing is written to the
mod until ``save``.

Coordinates are map tiles counted from the north-west corner (x east,
y south), as the window shows them.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from .. import __version__
from ..check import fixes, rules
from ..edit import inspection, linediff, paint, save
from ..edit.mapdoc import MapDoc, StudioError

MAX_TILES = 4_000_000
LAYERS = ("regions", "heights", "ground_types", "climates", "features", "trade_routes", "roughness", "fog")


def _summary(res: paint.Result) -> dict:
    return {"summary": res.summary(), "changed": res.changed, "protected": res.protected,
            "warnings": [{"message": w.message, "tile": list(w.tile) if w.tile else None, "rule": w.rule}
                         for w in res.warnings[:100]]}


class Session:
    def __init__(self, config_dir: Optional[Path] = None):
        self.doc: Optional[MapDoc] = None
        self.config_dir = config_dir
        from .campaign import Campaign
        self.campaign = Campaign(self)

    # -- the mod ---------------------------------------------------------------
    def need(self) -> MapDoc:
        if self.doc is None:
            raise StudioError("Open a mod first (studio_open).")
        return self.doc

    def open(self, mod: str, campaign: Optional[str] = None) -> dict:
        if self.doc is not None and self.doc.unsaved():
            raise StudioError("The open mod has unsaved changes. Save them (studio_save) or "
                              "throw them away (studio_open with discard) first.")
        self.doc = MapDoc(mod, campaign or None)
        return self.status()

    def discard(self) -> dict:
        d = self.need()
        self.doc = MapDoc(d.mod.root, d.campaign)
        return self.status()

    def status(self) -> dict:
        d = self.doc
        if d is None:
            return {"open": False, "studio_version": __version__}
        return {"open": True, "studio_version": __version__, "mod": str(d.mod.root), "campaign": d.campaign,
                "campaigns": d.mod.campaigns(), "map": d.mod.rel(d.map_dir),
                "size": [d.width, d.height], "provinces": len(d.provinces()),
                "signed_heights": d.signed_mode, "unsaved": d.unsaved(),
                "undo": [s.label for s in d.undo_steps[-10:]], "redo": [s.label for s in d.redo_steps[-10:]],
                "problems": d.problems}

    # -- looking -----------------------------------------------------------------
    def inspect_tile(self, x: int, y: int, view: str = "political") -> dict:
        d = self.need()
        if not d.on_map(x, y):
            raise StudioError(f"({x}, {y}) is off the {d.width} x {d.height} map.")
        info = inspection.tile(d, x, y, view)
        return self._info(info)

    def province(self, name: str) -> dict:
        d = self.need()
        r = d.region_named.get(name)
        if r is None:
            raise StudioError(f"There's no province called {name}.")
        out = self._info(inspection.province(d, name))
        s = d.strat.settlement(name) if d.strat else None
        out["record"] = {"name": r.name, "settlement": r.settlement, "creator": r.creator, "rebels": r.rebels,
                         "rgb": list(r.rgb), "resources": r.resources, "triumph": r.triumph,
                         "farming": r.farming, "religions": [list(p) for p in r.religions], "legion": r.legion,
                         "shown": d.names.get(name) or "", "settlement_shown": d.names.get(r.settlement) or "",
                         "owner": s.faction if s else None, "level": s.level if s else None,
                         "wasteland": r.wasteland}
        return out

    def _info(self, info) -> dict:
        if info is None:
            return {"title": None, "rows": []}
        return {"title": info.title, "province": info.province, "rows": [list(r) for r in info.rows],
                "selection_context": inspection.context(self.need(), info)}

    def provinces(self, query: str = "", limit: int = 200) -> dict:
        d = self.need()
        q = query.casefold()
        rows = []
        for r in d.provinces():
            shown = d.label(r.name)
            if q and q not in r.name.casefold() and q not in shown.casefold() and q not in r.settlement.casefold():
                continue
            rows.append({"name": r.name, "shown": shown, "settlement": r.settlement, "owner": d.owner(r.name),
                         "rgb": list(r.rgb), "wasteland": r.wasteland})
        return {"total": len(rows), "provinces": rows[:max(1, min(limit, 5000))]}

    def palette(self, layer: str) -> dict:
        d = self.need()
        self._layer(layer)
        return {"layer": layer, "values": [{"value": v, "label": lab, "rgb": list(rgb)}
                                           for v, lab, rgb in paint.palette(d, layer)]}

    # -- painting ------------------------------------------------------------------
    def _layer(self, layer: str) -> None:
        if layer not in LAYERS:
            raise StudioError(f"Layer is one of: {', '.join(LAYERS)}.")

    def tiles(self, area: dict) -> Tuple[np.ndarray, np.ndarray]:
        """``{"tiles": [[x, y], ...]}``, ``{"rect": [x0, y0, x1, y1]}`` (both
        corners included) or ``{"circle": [x, y, radius]}``."""
        d = self.need()
        if not isinstance(area, dict) or sum(k in area for k in ("tiles", "rect", "circle")) != 1:
            raise StudioError('Give exactly one of "tiles", "rect" or "circle".')
        if "tiles" in area:
            pts = np.asarray(area["tiles"], dtype=np.int64)
            if pts.ndim != 2 or pts.shape[1] != 2:
                raise StudioError('"tiles" is a list of [x, y] pairs.')
            xs, ys = pts[:, 0], pts[:, 1]
        elif "rect" in area:
            x0, y0, x1, y1 = (int(v) for v in area["rect"])
            x0, x1 = sorted((max(0, x0), min(d.width - 1, x1)))
            y0, y1 = sorted((max(0, y0), min(d.height - 1, y1)))
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
            xs, ys = gx.ravel(), gy.ravel()
        else:
            cx, cy, r = (float(v) for v in area["circle"])
            ri = int(np.ceil(r))
            gx, gy = np.meshgrid(np.arange(int(cx) - ri, int(cx) + ri + 1), np.arange(int(cy) - ri, int(cy) + ri + 1))
            keep = (gx - cx) ** 2 + (gy - cy) ** 2 <= r * r
            xs, ys = gx[keep], gy[keep]
        if len(xs) > MAX_TILES:
            raise StudioError(f"At most {MAX_TILES:,} tiles in one edit.")
        return xs, ys

    def paint(self, layer: str, value: str, area: dict, over: str = "all") -> dict:
        d = self.need()
        self._layer(layer)
        if over not in ("all", "empty"):
            raise StudioError('"over" is "all" or "empty".')
        if layer == "heights":
            raise StudioError("Heights are changed with studio_heights.")
        rgb = paint.colour_for(d, layer, value)
        return _summary(paint.fill(d, layer, self.tiles(area), rgb, f"paint {layer} {value} (assistant)", over=over))

    def make_sea(self, area: dict) -> dict:
        return _summary(paint.water(self.need(), self.tiles(area), "make sea (assistant)"))

    def make_land(self, area: dict, height: int = 24) -> dict:
        return _summary(paint.make_land(self.need(), self.tiles(area), height=height))

    def heights(self, op: str, area: dict, amount: float = 4, level: Optional[float] = None) -> dict:
        d = self.need()
        t = self.tiles(area)
        if d.signed_mode:
            res = paint.signed_heights(d, t, op, float(amount), level, f"{op} signed heights (assistant)")
        else:
            res = paint.heights(d, t, op, int(amount), None if level is None else int(level), f"{op} heights (assistant)")
        out = _summary(res)
        out["signed"] = d.signed_mode
        return out

    def edit_province(self, name: str, fields: Dict) -> dict:
        """The Province panel's fields: creator, rebels, legion, resources
        (list), triumph, farming, religions ([[name, percent], ...]), shown,
        settlement_shown, owner, level. One undo step."""
        d = self.need()
        r = d.region_named.get(name)
        if r is None:
            raise StudioError(f"There's no province called {name}.")
        allowed = {"creator", "rebels", "legion", "resources", "triumph", "farming", "religions", "shown",
                   "settlement_shown", "owner", "level"}
        unknown = set(fields) - allowed
        if unknown:
            raise StudioError(f"Unknown field(s): {', '.join(sorted(unknown))}. Allowed: {', '.join(sorted(allowed))}.")
        if "religions" in fields:
            rel = [(str(a), int(b)) for a, b in fields["religions"]]
            if sum(b for _, b in rel) != 100:
                raise StudioError("Religion percentages must add up to 100.")
            fields = dict(fields, religions=rel)
        texts = ["regions", "names"] + (["strat"] if d.strat else [])
        changed = []
        with d.step(f"edit {d.label(name)} (assistant)"):
            with d.edit_text(*texts):
                rf = d.regions_file
                for f in ("creator", "rebels", "legion", "resources", "triumph", "farming", "religions"):
                    if f in fields and getattr(rf.get(name), f) != fields[f]:
                        rf.set_field(name, f, fields[f])
                        changed.append(f)
                for f, key in (("shown", name), ("settlement_shown", r.settlement)):
                    if f in fields and fields[f] and fields[f] != (d.names.get(key) or ""):
                        d.names.set(key, fields[f])
                        changed.append(f)
                s = d.strat.settlement(name) if d.strat else None
                if ("owner" in fields or "level" in fields) and s is None:
                    raise StudioError(f"{name} has no settlement in the campaign, so it has no owner or level.")
                if "owner" in fields and fields["owner"] != s.faction:
                    d.strat.set_owner(name, fields["owner"])
                    changed.append("owner")
                if "level" in fields and fields["level"] != d.strat.settlement(name).level:
                    d.strat.set_settlement_field(name, "level", fields["level"])
                    changed.append("level")
        return {"changed": changed, "province": self.province(name)["record"]}

    # -- checking ------------------------------------------------------------------
    def check(self, only: Optional[List[str]] = None, limit: int = 300) -> dict:
        """``only`` names rules by code (``strat.parse``) or by the part
        before the dot (``strat`` for every ``strat.*`` rule)."""
        if only:
            codes = [r.code for r in rules.RULES]
            picked = {c for o in only for c in codes if c == o or c.startswith(o + ".")}
            unknown = [o for o in only if not any(c == o or c.startswith(o + ".") for c in codes)]
            if unknown:
                groups = sorted({c.split(".")[0] for c in codes})
                raise StudioError(f"No rule called {', '.join(unknown)}. Groups: {', '.join(groups)}; "
                                  f"or a full code such as {codes[0]}.")
            only = sorted(picked)
        rep = rules.run(self.need(), only)
        return {"summary": rep.summary(), "fatal": rep.count("fatal"), "warnings": rep.count("warn"),
                "notes": rep.count("note"), "rules_failed": rep.failed,
                "findings": [{"rule": f.rule, "severity": f.severity, "message": f.message,
                              "tile": list(f.tile) if getattr(f, "tile", None) else None,
                              "file": getattr(f, "file", "")} for f in rep.findings[:limit]],
                "fixes": {c: {"label": f.label, "count": f.count(self.need())} for c, f in fixes.FIXES.items()}}

    def fix(self, code: str) -> dict:
        if code not in fixes.FIXES and code != fixes.ALL:
            raise StudioError(f"No fix called {code}. Fixes: {', '.join(fixes.FIXES)}, or all.")
        return {"result": fixes.apply(self.need(), code)}

    # -- undo, saving ---------------------------------------------------------------
    def undo(self) -> dict:
        st = self.need().undo()
        return {"undone": st.label if st else None, **self.status()}

    def redo(self) -> dict:
        st = self.need().redo()
        return {"redone": st.label if st else None, **self.status()}

    def plan_save(self, label: str = "save") -> dict:
        p = save.plan(self.need(), label)
        return {"summary": p.summary(), "changes": [{"file": c.rel, "action": c.action, "why": c.why,
                                                     "bytes": c.size, "lines": linediff.of_change(p.root, c)}
                                                    for c in p.changes], "notes": p.notes}

    def save(self, label: str) -> dict:
        d = self.need()
        if not label.strip():
            raise StudioError("Give the save a label saying what it is.")
        entry = save.save(d, label)
        if entry is None:
            return {"saved": False, "summary": "Nothing to save."}
        return {"saved": True, "entry": entry["id"], "files": [f["rel"] for f in entry["files"]],
                "signed_check": entry.get("signed_check")}

    def history(self, limit: int = 30) -> dict:
        return {"saves": [{"id": e["id"], "label": e["label"], "time": e["time"],
                           "files": [f["rel"] for f in e["files"]]} for e in save.history(self.need().mod.root)[:limit]]}

    def undo_save(self, entry_id: str, despite_conflicts: bool = False) -> dict:
        d = self.need()
        if d.unsaved():
            raise StudioError("Save or discard the open changes before undoing a save.")
        root = d.mod.root
        conflicts = save.undo_conflicts(root, entry_id)
        if conflicts and not despite_conflicts:
            return {"undone": False, "conflicts": conflicts,
                    "summary": "These files changed since that save; undo later saves first, or pass "
                               "despite_conflicts."}
        entry = save.undo_save(root, entry_id)
        self.doc = MapDoc(root, d.campaign)
        return {"undone": True, "entry": entry["id"], "label": entry["label"]}

    # -- the Forge inbox ---------------------------------------------------------------
    def forge_inbox(self, apply: bool = False) -> dict:
        from ..plugins.forge import inbox
        from ..plugins.forge.workspace import Workspace
        d = self.need()
        if apply and d.unsaved():
            raise StudioError("Save or discard the open changes first, so the inbox's saves can't clash with them.")
        if self.config_dir is None:
            raise StudioError("The server was started without a config folder.")
        data = self.config_dir / "plugin-data" / "forge"
        ws = Workspace.open(data / "workspace.json")
        box = inbox.folder(data)
        box.mkdir(parents=True, exist_ok=True)
        log: List[str] = []
        refused = inbox.process(ws, box, d.mod.root, d.campaign, apply=apply, log=log.append)
        if apply:
            self.doc = MapDoc(d.mod.root, d.campaign)
        return {"refused": refused, "log": log, "inbox": str(box)}
