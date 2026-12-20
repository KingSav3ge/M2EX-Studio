"""The engine file catalogue and the checks over it, for the command line
(twex files ...), the MCP tools (twex_files_*) and the window.

Written for this project.
"""
from __future__ import annotations

import difflib
import json
from pathlib import Path
import re
from typing import List, Tuple

from .. import paths

# what TWEX does with each file (the commands that read, check or change it)
TWEX_COVERS = {
    "descr_strat.txt": "check, strat edit, map editor, sim", "descr_regions.txt": "check, map editor, sim",
    "descr_sm_factions.txt": "check, map editor (Mod data)", "export_descr_unit.txt": "check, ex units, map editor",
    "export_descr_buildings.txt": "check, map editor, sim", "descr_cultures.txt": "check",
    "descr_mercenaries.txt": "check, sim", "descr_names.txt": "check", "descr_character.txt": "check, sim",
    "descr_rebel_factions.txt": "check", "descr_model_battle.txt": "check, texture", "descr_mount.txt": "check",
    "descr_projectile.txt": "check", "descr_sm_resources.txt": "check", "descr_banners.txt": "check",
    "descr_caps_ex.txt": "ex switches", "descr_ex.txt": "ex switches", "descr_senate_ex.txt": "ex senate",
    "descr_campaign_ai_db_ex.xml": "ai", "descr_campaign_ai_db.xml": "ai", "config_ai_battle.xml": "ai",
    "descr_formations_ai.txt": "ai", "descr_skeleton.txt": "anim", "descr_skeleton_ex.txt": "anim",
    "descr_engine_skeleton.txt": "anim", "descr_monsters.txt": "anim checks", "descr_sounds.txt": "sound",
    "descr_sounds_music_types.txt": "sound", "unit_campaign_voicelines.txt": "sound",
    "descr_custom_battle_categories.txt": "battles", "descr_battle.txt": "battles", "descr_toggles_ex.txt": "ex, ui",
    "descr_ethnicities_ex.txt": "ex units", "descr_win_conditions.txt": "check", "descr_events.txt": "ex counters, sim",
    "descr_settlement_plan.txt": "files (paths it names)", "descr_sm_landmarks.txt": "files (paths it names)",
    "export_descr_character_traits.txt": "check, map editor", "export_descr_ancillaries.txt": "check, map editor",
    "descr_religions.txt": "check, sim", "descr_offmap_models.txt": "files (paths it names)",
}
ASSET = re.compile(r"(?:^|[\s,=\"'])((?:data/)?[A-Za-z0-9_\-()]+(?:/[A-Za-z0-9_\-(). ]+)+\.(?:world|cas|texture|tga|dds|"
                   r"mesh|spr|wav|mp3|bik|txt|xml|png))(?=$|[\s,;\"'])", re.I)
SKIP_REFS = ("descr_model_battle.txt", "descr_skeleton.txt", "descr_skeleton_ex.txt", "descr_engine_skeleton.txt",
             "descr_strat.txt", "export_descr_unit.txt")


# Rome Remastered's files TWEX reads (see twex.rr)
TWEX_COVERS_RR = {"descr_campaigns.txt": "detect (marks RR data)", "data_controlled_features.json": "detect",
                  "descr_skeleton_feral_overrides.txt": "anim (its skeleton types)"}


def covers(name: str) -> str:
    low = name.lower()
    if low in TWEX_COVERS_RR:
        return TWEX_COVERS_RR[low]
    if low in TWEX_COVERS:
        return TWEX_COVERS[low]
    if low.startswith(("descr_sounds", "export_descr_sounds")):
        return "sound (read through descr_sounds.txt)"
    return ""


def _catalogue() -> dict:
    mine = paths.config_dir() / "engine_files.json"
    src = mine if mine.is_file() else Path(__file__).parent / "data" / "engine_files.json"
    return json.loads(src.read_text(encoding="utf-8"))


def _with_rr(files: dict) -> dict:
    """The engine catalogue plus Rome Remastered's own files (game "rr"); RR reads Rome's files too."""
    from .. import rr
    out = {k: list(v) for k, v in files.items()}
    low = {k.lower(): k for k in out}
    for name in rr.FILES:
        k = low.get(name.lower(), name)
        out.setdefault(k, [])
        if "rr" not in out[k]:
            out[k].append("rr")
    for k, gs in out.items():
        if "rex" in gs and "rr" not in gs:
            gs.append("rr")
    return out


def files_catalogue(game: str = "", query: str = "") -> dict:
    """The data files the engine reads, by game, with what TWEX does with each. Game rr (Rome Remastered)
    lists Rome's files and RR's own, with what RR changed."""
    from .. import rr
    cat = _catalogue()
    g = {"rex": "rex", "rtw": "rex", "rr": "rr", "rome_remastered": "rr", "": ""}.get(game, "m2ex")
    q = query.lower()
    files = _with_rr(cat["files"])
    rows = []
    for f, gs in sorted(files.items()):
        if (g and g not in gs) or q not in f.lower():
            continue
        row = {"file": f, "games": gs, "twex": covers(f)}
        note = rr.file_note(f)
        if note and "rr" in gs:
            row["rome_remastered"] = note
        rows.append(row)
    return {"source": cat.get("source") + "; Rome Remastered's files from Feral's guides and the RR install",
            "count": len(rows), "files": rows, "twex_covers": sum(1 for r in rows if r["twex"])}


def files_rescan(engine_source, do_save: bool = False) -> dict:
    """Read the file names from an engine checkout into TWEX's settings folder (engine_files.json)."""
    from .scan import scan
    data = scan(engine_source)
    dest = paths.config_dir() / "engine_files.json"
    out = {"dry_run": not do_save, "file": str(dest), "files": len(data["files"])}
    if do_save:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(data, indent=0), encoding="utf-8")
        out["saved"] = True
    return out


def _own_data_files(m) -> List[Path]:
    out = []
    for p in sorted(m.data.iterdir()) if m.data.is_dir() else []:
        if p.is_file() and p.suffix.lower() in (".txt", ".xml", ".json"):
            out.append(p)
    return out


def files_mod(mod, base_data=None, game=None) -> dict:
    """The mod's data files against the catalogue: which engine files it overrides (and what TWEX does with each),
    and files at the top of data/ the engine never reads, with the name it probably meant."""
    from ..actions import game_of, open_mod
    from .. import rr
    m = open_mod(mod, base_data)
    g = "rex" if game_of(m, game).id == "rex" else "m2ex"
    is_rr = g == "rex" and rr.is_rr(m)
    files = _with_rr(_catalogue()["files"]) if is_rr else _catalogue()["files"]
    if is_rr:
        g = "rr"
    cat = {k.lower(): (k, v) for k, v in files.items()}
    names = [k for k, (_n, gs) in cat.items() if g in gs]
    overrides, unknown, other_game = [], [], []
    for p in _own_data_files(m):
        low = p.name.lower()
        if low in cat:
            name, gs = cat[low]
            if g in gs:
                row = {"file": name, "twex": covers(name)}
                if is_rr and rr.file_note(name):
                    row["rome_remastered"] = rr.file_note(name)
                overrides.append(row)
            else:
                other_game.append({"file": p.name, "read_by": gs})
        elif re.match(r"(descr|export|config)_", low):
            near = difflib.get_close_matches(low, names, n=1, cutoff=0.8)
            unknown.append({"file": p.name, "did_you_mean": cat[near[0]][0] if near else None})
    return {"mod": str(m.root), "game": "rex" if is_rr else g, "rome_remastered": is_rr, "overrides": overrides, "not_read_by_the_engine": unknown,
            "read_only_by_the_other_game": other_game,
            "twex_reads": sum(1 for o in overrides if o["twex"]), "of": len(overrides)}


def path_refs(text: str) -> List[Tuple[str, int]]:
    out = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split(";", 1)[0]
        for mt in ASSET.finditer(line):
            out.append((mt.group(1).strip(), n))
    return out


def files_refs(mod, base_data=None, game=None, file: str = "", limit: int = 200) -> dict:
    """Paths the mod's own data files name (.world, .cas, .texture, .tga, .wav …) that are in neither the mod, its
    parent mods, the base data nor the game's packs. Files TWEX checks elsewhere (models, skeletons, campaign) are
    left to those checks."""
    from ..actions import open_mod
    m = open_mod(mod, base_data)
    rows, scanned = [], []
    for p in _own_data_files(m):
        if p.name.lower() in SKIP_REFS or (file and p.name.lower() != file.lower()):
            continue
        refs = path_refs(p.read_bytes().decode("latin-1"))
        if not refs:
            continue
        miss = []
        for ref, ln in refs:
            r = ref[5:] if ref.lower().startswith("data/") else ref
            if m.find(r) is None and m.find(ref) is None and not (m.root / ref).is_file():
                miss.append({"path": ref, "line": ln})
        scanned.append({"file": p.name, "paths": len(refs), "missing": len(miss)})
        for x in miss:
            if len(rows) < limit:
                rows.append(dict(x, file=p.name))
    return {"files_scanned": scanned, "missing": rows,
            "note": "" if m.base_data else "Without the game folder as base data, paths to the game's own files show "
                                           "as missing."}
