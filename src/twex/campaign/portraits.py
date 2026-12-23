"""The unit list for Feral Interactive's Medieval II unit card scene for Blender (its inputfile.txt).

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX; no code, text or layout of RMCE is used.

The scene is https://github.com/FeralInteractive/medieval2-unitcards (MIT). One line per card, fourteen columns with a
tab between them: number, picture name (#dictionary), game folder, faction, pose, mount or engine, its texture, model
(source_assets/models/human/<game>/<model>_lod0.dae), main texture, main normal map, attachment texture, attachment
normal map, output folder, and the parts to show. / stands for nothing. The scene's own poses are numbered by kind of
unit; TWEX puts the first of each kind, for the person to change.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional

POSES = {"infantry": 1, "cavalry": 200, "elephant": 300, "camel": 350, "chariot": 400, "handler": 400, "siege": 500,
         "ship": 600}
COLUMNS = ("number", "picture", "game", "faction", "pose", "mount", "mount_texture", "model", "texture", "normal",
           "attachment_texture", "attachment_normal", "output", "parts")


def stem(path: str) -> str:
    """A texture's name as a .dds: data/.../EN_Peasant_milan.texture -> EN_Peasant_milan"""
    name = path.replace("\\", "/").rsplit("/", 1)[-1]
    return re.sub(r"\.(texture|dds|tga)$", "", name, flags=re.I) or "/"


def mesh(path: str) -> str:
    name = path.replace("\\", "/").rsplit("/", 1)[-1]
    return re.sub(r"(_lod\d)?\.(mesh|cas)$", "", name, flags=re.I) or "/"


def rows(md, game: str, units: Optional[List[str]] = None, faction: Optional[str] = None, first: int = 1):
    """([row], [what was left out])"""
    db = md.modeldb() if md.has_modeldb() else None
    if db is None and md.has_modeldb():
        raise ValueError("battle_models.modeldb can't be read; twex check says what is wrong with it")
    if db is None:
        raise ValueError("the list needs unit_models/battle_models.modeldb, which this mod and its base data don't have "
                         "as a file")
    info = md.faction_info()
    want = {u.lower() for u in units or ()}
    edu = md.file("units")
    if edu is None:
        raise ValueError("export_descr_unit.txt isn't in the mod or its base data")
    out, left = [], []
    for name in edu.names():
        b = md.unit(name)
        words = (b.value("dictionary") or name).split()
        dictionary = words[0].rstrip(",;") if words else name
        if want and not want & {name.lower(), dictionary.lower()}:
            continue
        want -= {name.lower(), dictionary.lower()}
        soldier = (b.value("soldier") or "").split(",")[0].strip()
        ups = [x.strip() for x in (b.value("armour_ug_models") or "").split(",") if x.strip()]
        model = db.get(ups[0] if ups else soldier) or db.get(soldier)
        if model is None:
            left.append(f"{name}: no model {soldier} in battle_models.modeldb")
            continue
        owners = [x.strip().lower() for x in (b.value("ownership") or "").split(",") if x.strip()]
        who = [f for f in info if f.lower() in owners or info[f][0].lower() in owners or "all" in owners]
        category = (b.value("category") or "infantry").split()[0].lower()
        mount = (b.value("mount") or "").lower()
        kind = next((k for k in ("elephant", "camel", "chariot") if k in mount), category)
        for f in who:
            if faction and f.lower() != faction.lower():
                continue
            tex = _for(model.textures, f)
            if tex is None:
                left.append(f"{name}, {f}: model {model.name} has no texture for it")
                continue
            att = _for(model.attachments, f)
            out.append(dict(zip(COLUMNS, (
                first + len(out), f"#{dictionary.lower()}", game, f, POSES.get(kind, 1), "/", "/",
                mesh(model.lods[0][0]) if model.lods else "/", stem(tex.texture), stem(tex.normal) if tex.normal else "/",
                stem(att.texture) if att else "/", stem(att.normal) if att and att.normal else "/", f, ""))))
    left += [f"{u}: no such unit" for u in sorted(want)]
    return out, left


def _for(sets, faction: str):
    low = {t.faction.lower(): t for t in sets}
    return low.get(faction.lower()) or low.get("merc") or (sets[0] if len(sets) == 1 else None)


def text(rows_: List[Dict]) -> str:
    """The file: the scene's script needs the last tab, and reads the parts to show after it."""
    return "".join("\t".join(str(r[c]) for c in COLUMNS) + "\n" for r in rows_)
