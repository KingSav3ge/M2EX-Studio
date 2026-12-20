"""twex check, rule group "files": data files the engine never reads, and
paths the mod's files name that aren't anywhere.

Written for this project.
"""
from __future__ import annotations

from . import api as fa

CAP = 40


def run(c) -> None:
    m = c.mod
    r = fa.files_mod(m.root, m.base_data, c.game.id)
    for u in r["not_read_by_the_engine"]:
        hint = f" Did you mean {u['did_you_mean']}?" if u["did_you_mean"] else ""
        c.add("files.not_read", "warning", f"{u['file']}: no {r['game'].upper()} code reads a file of this name, so "
              f"nothing in it takes effect.{hint}", m.data / u["file"])
    for o in r["read_only_by_the_other_game"]:
        c.add("files.other_game", "note", f"{o['file']} is read only by {', '.join(x.upper() for x in o['read_by'])}, "
              f"not by {r['game'].upper()}.", m.data / o["file"])
    if not m.base_data:
        return
    refs = fa.files_refs(m.root, m.base_data, c.game.id)
    by_file = {}
    for x in refs["missing"]:
        by_file.setdefault(x["file"], []).append(x)
    totals = {s["file"]: s for s in refs["files_scanned"]}
    n = 0
    for f, rows in by_file.items():
        t = totals.get(f, {})
        if t.get("paths") and len(rows) > 0.6 * t["paths"] and t["paths"] > 5:
            c.add("files.paths_unknown", "note", f"{f}: {len(rows)} of its {t['paths']} file paths weren't found; "
                  "TWEX may not know where this file's paths start from, so they weren't reported one by one.",
                  m.data / f)
            continue
        for x in rows:
            n += 1
            if n > CAP:
                break
            sev = "error" if x["path"].lower().endswith(".world") else "warning"
            c.add("files.path_missing", sev, f"{f} names {x['path']}, which isn't in the mod, the base data or the "
                  "game's packs.", m.data / f, x["line"])
