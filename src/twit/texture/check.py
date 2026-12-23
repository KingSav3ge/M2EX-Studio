"""twit check, rule group "texture": the textures battle models name.

A texture the engine can't decode stops the game when the model loads; one
it can decode but with a size or format it has to work around costs memory
or load time. Only textures in the mod itself are opened.

Written for this project.
"""
from __future__ import annotations

from . import api as tx
from . import fmt

CAP = 40


def run(c) -> None:
    mod = c.mod
    named = {}
    for src in ("descr_model_battle.txt", "unit_models/battle_models.modeldb"):
        p = mod.find(src)
        if p is None:
            continue
        try:
            text = p.read_bytes().decode("latin-1")
        except OSError:
            continue
        for rel, line in tx.model_textures(text):
            named.setdefault(rel.lower(), (rel, p, line))
    bad = 0
    loose_dds = 0
    for low, (rel, src, line) in named.items():
        f = tx.resolve(mod, rel)
        if f is None:
            stem = rel.rsplit(".", 1)[0]
            dds = mod.find(stem + ".dds", own=True) or mod.find(stem + ".tga.dds", own=True)
            if dds is not None and loose_dds < CAP:
                loose_dds += 1
                c.add("texture.dds_not_texture", "error", f"The model texture {rel} is only there as "
                      f"{dds.name}: the engine loads .texture files for models. Convert it "
                      f"(twit texture to-texture \"{dds}\").", src, line, fix="")
            continue
        if not mod.is_own(f) or f.suffix.lower() != ".texture":
            continue
        try:
            t = fmt.read(f.read_bytes())
        except (fmt.TextureError, OSError) as e:
            bad += 1
            if bad <= CAP:
                c.add("texture.unreadable", "fatal", f"{rel}: {e}. The game stops when a model using it loads.",
                      f)
            continue
        for prob in t.problems:
            sev = ("fatal" if "fails" in prob or "stops" in prob else
                   "warning" if "eight times" in prob or "4096" in prob else "note")
            bad += 1
            if bad <= CAP:
                c.add("texture.problem", sev, f"{rel}: {prob}.", f)
    if bad > CAP:
        c.add("texture.problem_more", "note", f"…and {bad - CAP} more texture problems (twit texture scan lists "
              "them all).")
