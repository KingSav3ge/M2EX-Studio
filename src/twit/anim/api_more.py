"""The `anim` functions added in 1.1 (re-exported by twit.actions): unit models on their skeletons,
campaign map character animations, writing skeletons.dat, and the Blender bridge. Plain arguments in,
plain data out; anything that writes returns a save plan and writes only with do_save.

Written for this project.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from .. import save
from . import bridge as br
from . import cas as cas_mod
from . import casgeo
from . import mesh as mesh_mod
from . import pack as pack_mod
from . import skelpack as sp
from . import strat as st
from . import survey as sv
from .api import _commit, _ctx, _root_for


# ---------------------------------------------------------------------------
# the bind pose a model is skinned against

def _find_ci(folder: Path, name: str) -> Optional[Path]:
    return sv._find_ci(folder, name) if folder and folder.is_dir() else None


def packed_record(m, type_name: str) -> Optional[sp.Record]:
    """A skeleton type's full record from the first skeletons pack layer that has it."""
    for d in m.data_dirs:
        f = d / "animations"
        if not f.is_dir():
            continue
        idx = _find_ci(f, "skeletons.idx")
        if idx is None or _find_ci(f, "skeletons.dat") is None:
            continue
        try:
            head, recs, dat = pack_mod.records(idx)
        except (pack_mod.PackError, OSError):
            continue
        for r in recs:
            if r.idx.split(b"\0", 1)[0].decode("latin-1") == type_name:
                try:
                    return sp.parse_record(type_name, dat[r.offset:r.offset + r.size])
                except sp.SkelPackError:
                    return None
    return None


def bind_from_clip(a: cas_mod.CasAnim) -> Tuple[List[str], List[mesh_mod.Mat]]:
    """Bone names and inverse bind matrices from a clip's frame 0 (when no skeletons.dat says otherwise)."""
    names = [n.name for n in a.bones]
    worlds = casgeo.node_worlds(a, 0.0)[1:]
    return names, [mesh_mod.mat_inverse(w) for w in worlds]


def bind_for(m, type_name: Optional[str], clip: cas_mod.CasAnim) -> Tuple[List[str], List[mesh_mod.Mat], str]:
    """The inverse bind matrices to skin with: the skeleton type's from skeletons.dat when a pack has it, else
    from its default clip in the skeleton files, else from frame 0 of the clip itself."""
    if m is not None and type_name:
        rec = packed_record(m, type_name)
        if rec is not None and len(rec.bones) == len(clip.bones):
            return [b.name for b in rec.bones], [b.inv for b in rec.bones], f"skeletons.dat ({type_name})"
        s = sv.survey(m, "m2ex", read_packs=False)
        t = s.all_types().get(type_name, (None, None))[1]
        if t is not None:
            line = next((x for x in t.anims if x.slot == "default"), None)
            p = sv.find_cas(m, line.cas) if line else None
            if p is not None:
                try:
                    d = cas_mod.read(p)
                    if len(d.bones) == len(clip.bones):
                        n, inv = bind_from_clip(d)
                        return n, inv, f"the default clip of {type_name} ({line.cas})"
                except cas_mod.CasError:
                    pass
    n, inv = bind_from_clip(clip)
    return n, inv, "frame 0 of the clip (no skeletons.dat or default clip found for the type)"


def pose_model(ml: mesh_mod.MeshList, clip: cas_mod.CasAnim, frame: float, bones: Sequence[str],
               inverse: Sequence[mesh_mod.Mat], choice: Optional[Dict[str, int]] = None, weapons: bool = True):
    """Vertices and triangles of a battle model posed by a clip at a frame."""
    world = casgeo.node_worlds(clip, frame)[1:]
    m = ml.meshes[0]
    return mesh_mod.skin(m, bones, world, inverse), mesh_mod.triangles(m, mesh_mod.pick_variations(m, choice,
                                                                                                    weapons))


# ---------------------------------------------------------------------------
# battle models

def anim_model_info(path, skeleton_clip=None) -> dict:
    """A battle model (.mesh): vertices, variation groups, bone map, materials and problems; with a clip of
    its skeleton, also which bone slots name no bone of it."""
    ml = mesh_mod.read(path)
    bones = cas_mod.read(skeleton_clip).bone_names() if skeleton_clip else []
    return mesh_mod.info(ml, bones)


def _model_meshes(m) -> Dict[str, dict]:
    """Battle model -> skeletons and LOD files, from battle_models.modeldb or descr_model_battle.txt."""
    out: Dict[str, dict] = {}
    db = m.find("unit_models/battle_models.modeldb")
    if db:
        try:
            from ..studio.formats.modeldb import ModelDb
            for x in ModelDb.read(db).models:
                out[x.name] = {"skeletons": [s for mt in x.mounts for s in (mt.skeleton, getattr(mt, "skeleton2", ""))
                                             if s and s != "0"],
                               "meshes": [p for p, _d in x.lods]}
            return out
        except Exception:
            pass
    dmb = m.find("descr_model_battle.txt")
    if dmb:
        from ..formats.text import TextDoc
        from . import skeleton as sk
        cur = None
        for raw in TextDoc.read(dmb).lines:
            ws = [w for _i, w in sk.words(sk._code(raw))]
            if not ws:
                continue
            if ws[0] == "type" and len(ws) > 1:
                cur = out.setdefault(ws[1], {"skeletons": [], "meshes": []})
            elif cur is not None and ws[0].startswith("skeleton"):
                cur["skeletons"] += [s for s in ws[1:] if s != "none"]
            elif cur is not None and ws[0] in ("mesh", "model") and len(ws) > 1:
                path = next((w for w in ws[1:] if "/" in w or "\\" in w or w.lower().endswith(".mesh")), None)
                if path:
                    stem = path[:-5] if path.lower().endswith(".mesh") else path
                    cur["meshes"].append(path if path.lower().endswith(".mesh") else stem + "_lod0.mesh")
    return out


def anim_models(mod, skeleton: str = "", model: str = "", base_data=None, game=None, limit: int = 100) -> dict:
    """Battle models and the .mesh files they wear, for a skeleton type or a model name, with whether each file
    is found - what the preview can put on a clip."""
    m, g = _ctx(mod, base_data, game)
    rows = []
    for name, x in sorted(_model_meshes(m).items()):
        if skeleton and skeleton not in x["skeletons"]:
            continue
        if model and model.lower() not in name.lower():
            continue
        files = []
        for f in x["meshes"][:4]:
            p = m.find(sv.strip_data(f))
            files.append({"file": f, "found": bool(p), "path": str(p) if p else None})
        rows.append({"model": name, "skeletons": x["skeletons"], "meshes": files})
        if len(rows) >= limit:
            break
    return {"mod": str(m.root), "count": len(rows), "models": rows}


def anim_model_pose(mesh_path, clip, frame: float = 0, mod=None, skeleton: str = "", base_data=None,
                    game=None) -> dict:
    """A battle model posed by a clip at a frame: where its vertices end up (bounds and a sample), and which
    bind pose it was skinned against."""
    ml = mesh_mod.read(mesh_path)
    a = cas_mod.read(clip)
    m = _ctx(mod, base_data, game)[0] if mod else None
    bones, inv, source = bind_for(m, skeleton, a)
    verts, tris = pose_model(ml, a, frame, bones, inv)
    xs, ys, zs = ([v[i] for v in verts] for i in range(3)) if verts else ([0.0], [0.0], [0.0])
    sb = mesh_mod.slot_bones(ml.meshes[0], bones)
    return {"mesh": str(mesh_path), "clip": str(clip), "frame": frame, "vertices": len(verts),
            "triangles": len(tris), "bind_pose_from": source,
            "slots_without_a_bone": sorted({i for _n, i in ml.meshes[0].bonemap} - set(sb)),
            "bounds": {"min": [round(min(v), 3) for v in (xs, ys, zs)],
                       "max": [round(max(v), 3) for v in (xs, ys, zs)]},
            "problems": mesh_mod.problems(ml, bones)}


# ---------------------------------------------------------------------------
# campaign map characters

def _strat(m) -> Tuple[Optional[Path], Optional[st.StratFile]]:
    from .. import rr
    p = m.find(st.FILE)
    return (p, st.read(p, rr.is_rr(m))) if p else (None, None)


def _text_types(m, g) -> Dict[str, object]:
    s = sv.survey(m, g, read_packs=True)
    out = {}
    for f in (s.battle, s.extra):
        for t in (f.types if f else []):
            out.setdefault(t.name, t)
    return out, s


def anim_strat(mod, query: str = "", base_data=None, game=None) -> dict:
    """Campaign map characters (descr_model_strat.txt): each strat model's skeleton, whether the skeleton
    exists, which of the slots the map plays it has, and whether its model files are there."""
    m, g = _ctx(mod, base_data, game)
    path, sf = _strat(m)
    if sf is None:
        raise ValueError(f"no {st.FILE} in the mod or its base data")
    types, s = _text_types(m, g)
    all_types = s.all_types()
    rows = []
    for x in sf.models:
        if query and query.lower() not in x.name.lower() and not any(query.lower() in k.lower()
                                                                     for k in x.skeletons):
            continue
        skel = x.skeletons[0] if x.skeletons else None
        t = types.get(skel) if skel else None
        table = st.slot_table(t, types, g == "rex") if t is not None else []
        files = st.cas_files(x, lambda p: m.find(p))
        rows.append({"model": x.name, "line": x.line + 1, "skeletons": x.skeletons,
                     "skeleton_found": bool(skel and skel in all_types),
                     "skeleton_from": all_types.get(skel, ("", None))[0] if skel else "",
                     "slots_known": t is not None,
                     "missing_needed": [r["slot"] for r in table if r["needed"] and not r["cas"]],
                     "slots": sum(1 for r in table if r["cas"]),
                     "model_files": len(files), "model_files_missing": sum(1 for f in files if not f["found"]),
                     "issues": x.issues})
    return {"file": m.rel(path), "models": rows, "issues": sf.issues,
            "note": "Slot lists come from descr_skeleton.txt / descr_skeleton_ex.txt as text; with the packs route "
                    "the skeleton comes from skeletons.dat and TWIT shows its slots with 'anim pack-skeleton'."}


def anim_strat_model(mod, name: str, base_data=None, game=None) -> dict:
    """One strat model: its skeleton's campaign slots (own or from parents), its model files and the
    geometry in the first one found."""
    m, g = _ctx(mod, base_data, game)
    path, sf = _strat(m)
    if sf is None:
        raise ValueError(f"no {st.FILE} in the mod or its base data")
    x = next((y for y in sf.models if y.name == name), None) or next(
        (y for y in sf.models if y.name.lower() == name.lower()), None)
    if x is None:
        raise ValueError(f"no strat model '{name}' in {st.FILE}")
    types, _s = _text_types(m, g)
    skel = x.skeletons[0] if x.skeletons else None
    t = types.get(skel) if skel else None
    files = st.cas_files(x, lambda p: m.find(p))
    geometry = None
    for f in files:
        if f["found"]:
            try:
                geometry = {"file": f["file"], **casgeo.summary(cas_mod.read(f["path"]))}
            except cas_mod.CasError as e:
                geometry = {"file": f["file"], "problem": str(e)}
            break
    walk_travel = None
    if t is not None:
        lines = {a.slot: a for a in t.anims}
        if "walk" in lines:
            p = sv.find_cas(m, lines["walk"].cas)
            if p:
                try:
                    tr = cas_mod._travel(cas_mod.read(p))
                    walk_travel = round(sum(v * v for v in (tr[0], tr[2])) ** 0.5, 3) if tr else 0.0
                except cas_mod.CasError:
                    pass
    return {"model": x.name, "skeletons": x.skeletons, "scale": x.scale, "indiv_range": x.indiv_range,
            "slots": st.slot_table(t, types, g == "rex") if t is not None else [],
            "skeleton_in_text": t is not None, "walk_ground_travel_m": walk_travel,
            "model_files": files, "geometry": geometry, "textures": [tx for tx, _l in x.textures],
            "issues": x.issues}


def strat_checks(c) -> None:
    """Rule group anim, strat part: campaign map characters."""
    m = c.mod
    path, sf = _strat(m)
    if sf is None:
        return
    for i in sf.issues + [i for x in sf.models for i in x.issues]:
        c.add(i["code"], i["severity"], i["message"], path, i.get("line"))
    s = c._cache.get("anim_survey") or sv.survey(m, sv.game_key(c.game.id))
    all_types = s.all_types()
    types = {}
    for f in (s.battle, s.extra):
        for t in (f.types if f else []):
            types.setdefault(t.name, t)
    seen_missing = packed = 0
    for x in sf.models:
        for k, skel in enumerate(x.skeletons):
            if all_types and skel not in all_types:
                near = [n for n in all_types if n.lower() == skel.lower()]
                c.add("strat.skeleton_missing", "fatal",
                      f"Strat model '{x.name}' names skeleton '{skel}', which isn't a skeleton type"
                      + (f" ('{near[0]}' has other capitals)" if near else "") +
                      ": the engine refuses the whole campaign model database.", path,
                      (x.skeleton_line or x.line) + 1)
        t = types.get(x.skeletons[0]) if x.skeletons else None
        if t is not None:
            table = st.slot_table(t, types, c.game.id == "rex")
            miss = [r["slot"] for r in table if r["needed"] and not r["cas"]]
            if miss:
                c.add("strat.slot_missing", "error",
                      f"Strat model '{x.name}': its skeleton {t.name} has no {', '.join(miss)} clip; the map "
                      "needs these to stand and walk" + (" (and the default one to skin the model)."
                                                         if "default" in miss else "."), path, x.line + 1)
        rr = getattr(c, "rr", False)
        for f in st.cas_files(x, lambda p: m.find(p)):
            if not f["found"] and rr:
                packed += 1
                continue
            if not f["found"] and seen_missing < 40:
                seen_missing += 1
                c.add("strat.model_file_missing", "fatal" if f["kind"] == "model" else "error",
                      f"Strat model '{x.name}': {f['file']} isn't there"
                      + (": the engine stops loading the model database." if f["kind"] == "model"
                         else ": this LOD will be missing."), path, f["line"])
    if packed:
        c.add("strat.model_files_packed", "note",
              f"{packed} model files the strat models name aren't loose. Rome Remastered keeps its character "
              "models in its packs, which TWIT can't look inside, so they aren't reported missing; unpack them "
              "(the game's unpack_characters option) to check them.", path)


# ---------------------------------------------------------------------------
# skeletons.dat

def _context(m, g, use_packs: bool = True) -> sp.DeriveContext:
    """How to get a clip: the loose .cas, else (use_packs) a packed clip turned back into a .cas."""
    packed: Dict[str, Tuple[Path, object]] = {}
    sks: Dict[str, pack_mod.PackedSkeleton] = {}
    if use_packs:
        for d in m.data_dirs:
            f = d / "animations"
            idx = _find_ci(f, "pack.idx") if f.is_dir() else None
            if idx and _find_ci(f, "pack.dat"):
                try:
                    head, recs, dat = pack_mod.records(idx)
                    for r in recs:
                        c = pack_mod._clip_idx(r.idx)
                        packed.setdefault(c[4].lower(), (idx, r, dat))
                except (pack_mod.PackError, OSError):
                    pass
            sidx = _find_ci(f, "skeletons.idx") if f.is_dir() else None
            if sidx and _find_ci(f, "skeletons.dat"):
                try:
                    for k, v in pack_mod.skeletons(sidx).items():
                        sks.setdefault(k, v)
                except (pack_mod.PackError, OSError):
                    pass

    def load(path: str, scale: float, deltas: bool, ycomp: bool):
        p = sv.find_cas(m, path)
        if p is not None:
            a = cas_mod.read(p)
            return pack_mod.clip_data(a, scale, deltas, ycomp, sp.engine_path(path)), a
        hit = packed.get(sp.engine_path(path).lower())
        if hit is None:
            raise OSError(f"{path} not found loose or in a pack.dat")
        _idx, r, dat = hit
        c = pack_mod.read_clip(r, dat, "m2ex")
        owner = next((s for s in sks.values() if any(e.path.lower() == c.path.lower() for e in s.slots)
                      and len(s.bones) == c.bones), None)
        if owner is None:
            raise OSError(f"{path} is packed but no packed skeleton names its bones")
        a = pack_mod.clip_to_cas(c, owner)
        return pack_mod.clip_data(a, scale, deltas, ycomp, sp.engine_path(path)), a

    def events(path: str):
        p = m.find(sv.strip_data(path))
        return sv.read_evt(p)[0] if p else []
    return sp.DeriveContext(load, events)


def anim_skelpack_build(mod, only: Optional[List[str]] = None, base_data=None, game=None,
                        do_save: bool = False) -> dict:
    """UNTESTED: write the mod's data/animations/skeletons.idx + .dat from its descr_skeleton.txt and the clips,
    working out every field (strike and defence tables included) as the engine's text reader would. only: just
    these types (M2EX layers packs, so a mod's pack can hold only what it changes). Dry run until do_save."""
    m, g = _ctx(mod, base_data, game)
    if g == "rex":
        raise ValueError("TWIT writes Medieval II skeleton packs only")
    s = sv.survey(m, g, read_packs=False)
    if s.battle is None:
        raise ValueError("no descr_skeleton.txt to build from")
    if s.battle.version is None:
        raise ValueError("descr_skeleton.txt has no Version line; the pack's version comes from it")
    fatal = [i for i in s.battle.issues if i.severity == "fatal"]
    if fatal:
        raise ValueError("descr_skeleton.txt has lines that stop the engine reading it (fix them first, see "
                         "'twit check --only anim'): " + "; ".join(f"line {i.line + 1}: {i.message}"
                                                                     for i in fatal[:3]))
    recs, dropped = sp.derive_file(s.battle, _context(m, g), only)
    if only:
        unknown = [n for n in only if n not in {r.name for r in recs}]
        if unknown and not recs:
            raise ValueError(f"none of {', '.join(unknown)} could be built (see dropped)")
    idx, dat = sp.write_pack(recs, s.battle.version)
    files = {"data/animations/skeletons.idx": idx, "data/animations/skeletons.dat": dat}
    p = save.plan_files(m.root, files, "skeletons pack (untested)",
                        {k: f"{len(recs)} types, Version {s.battle.version}" for k in files})
    p.notes.append(sp.UNTESTED)
    p.notes.append("The game reads a mod's skeletons pack only together with clip packs that hold every clip it "
                   "names (build the mod's pack.dat with 'anim pack-build'); descr_skeleton_ex.txt still loads "
                   "on top as text.")
    return _commit(p, do_save, {"types": [sp.summary(r) for r in recs][:60], "type_count": len(recs),
                                "dropped": dropped[:40], "version": sp.pack_version(s.battle.version),
                                "untested": sp.UNTESTED, "unsure": sp.UNSURE})


def anim_skelpack_verify(mod, only: Optional[List[str]] = None, base_data=None, game=None,
                         limit: int = 20) -> dict:
    """Check TWIT's skeletons.dat writer against a real pack: work each type out from descr_skeleton.txt and
    the clips, and compare it field by field with the type in the first skeletons pack found (the mod's,
    else the base game's). A clean result for the game's own files is what lifts 'untested'."""
    m, g = _ctx(mod, base_data, game)
    s = sv.survey(m, g, read_packs=False)
    if s.battle is None:
        raise ValueError("no descr_skeleton.txt to work types out from")
    real: Dict[str, sp.Record] = {}
    source = None
    for d in m.data_dirs:
        f = d / "animations"
        idx = _find_ci(f, "skeletons.idx") if f.is_dir() else None
        if idx and _find_ci(f, "skeletons.dat"):
            head, recs = sp.read_pack(idx)
            real = {r.name: r for r in recs}
            source = str(idx)
            break
    if not real:
        raise ValueError("no skeletons.idx/.dat found in the mod or its base data to compare with")
    ours, dropped = sp.derive_file(s.battle, _context(m, g), only)
    same, differ, rows = 0, 0, []
    for r in ours:
        t = real.get(r.name)
        if t is None:
            rows.append({"type": r.name, "result": "not in the pack"})
            continue
        d = sp.compare(r, t, limit)
        if d:
            differ += 1
            rows.append({"type": r.name, "result": "differs", "differences": d})
        else:
            same += 1
    text_names = {r.name for r in ours} | {x["type"] for x in dropped}
    only_pack = sorted(n for n in real if n not in text_names)
    return {"pack": source, "compared": same + differ, "same": same, "differ": differ,
            "types": rows[:200], "dropped": dropped[:40], "only_in_pack": only_pack[:100],
            "verdict": ("Every compared type matches: TWIT's writer agrees with this pack." if same and not differ
                        else "Differences found: don't trust a written pack until they are explained." if differ
                        else "Nothing could be compared."),
            "unsure": sp.UNSURE}


def anim_skelpack_read(path, name: str) -> dict:
    """Every field of one type in a skeletons pack, the strike and defence tables included."""
    _head, recs = sp.read_pack(path)
    r = next((x for x in recs if x.name == name), None)
    if r is None:
        raise ValueError(f"no type '{name}' in {path}")
    words = sp.WORDS
    out = sp.summary(r)
    out["bone_list"] = [{"name": b.name, "parent": b.parent, "type": b.kind, "ik": b.apply_ik,
                         "base": [round(x, 4) for x in b.base]} for b in r.bones]
    out["slot_list"] = [{"slot": words[k], "cas": s.path, "impact_frame": s.impact_frame,
                         "probability": s.probability, "defence": pack_mod.DEFENCE.get(s.defence, ""),
                         "events": len(s.events)} for k, s in enumerate(r.slots) if s is not None]
    if r.strike:
        out["strike_table"] = {"zones": [{"place": z["spec"], "alternate": z["alt"], "styles": len(z["styles"]),
                                          "average": round(z["average"], 3)} for z in r.strike.zones],
                               "typical_range": round(r.strike.typical_range, 3),
                               "typical_contact_frame": r.strike.typical_contact}
    if r.defence:
        out["defence_slots"] = [words[a] if a >= 0 else None for a in r.defence.anims]
    sc = r.scanner
    out["strike_settings"] = {"directions": sc.directions, "heights": [round(x, 3) for x in sc.heights],
                              "distances_sq": [round(x, 3) for x in sc.distances_sq]}
    return out


# ---------------------------------------------------------------------------
# the Blender bridge

def anim_blender_export(clip, out=None, model=None, do_save: bool = False) -> dict:
    """Write a clip as a .twitanim.json for the TWIT Blender add-on, with a battle model (.mesh) to watch if
    given. Dry run until do_save."""
    a = cas_mod.read(clip)
    mesh = br.mesh_json(mesh_mod.read(model), a.bone_names()) if model else None
    dest = Path(out) if out else Path(str(clip)).with_suffix("").with_suffix(br.SUFFIX)
    if not str(dest).lower().endswith(".json"):
        dest = Path(str(dest) + br.SUFFIX)
    import json
    data = json.dumps(br.to_json(a, mesh), separators=(",", ":")).encode("utf-8")
    base = dest.resolve().parent
    p = save.plan_files(base, {dest.name: data}, "clip for Blender", {dest.name: f"{a.num_keys} keys, "
                                                                                f"{len(a.bones)} bones"})
    return _commit(p, do_save, {"file": str(dest), "keys": a.num_keys, "bones": len(a.bones),
                                "model": bool(mesh)})


def anim_blender_import(file, dest, template=None, do_save: bool = False) -> dict:
    """Put a clip that came back from Blender into a .cas: with the original .cas as template (the default when
    dest exists), everything but the keys stays as it was. Dry run until do_save."""
    d = br.read_json(file)
    dest = Path(dest)
    tpl_path = Path(template) if template else (dest if dest.is_file() else None)
    tpl = cas_mod.read(tpl_path) if tpl_path else None
    a = br.from_json(d, tpl)
    data = cas_mod.to_bytes(a)
    base = _root_for(dest, None)
    if not dest.resolve().is_relative_to(base):
        base = dest.resolve().parent
    rel = dest.resolve().relative_to(base).as_posix()
    info = cas_mod.info(a)
    p = save.plan_files(base, {rel: data}, f"animation {dest.name} from Blender",
                        {rel: f"{a.num_keys} keys from {Path(file).name}"})
    return _commit(p, do_save, {"keys": a.num_keys, "template": str(tpl_path) if tpl_path else None,
                                "problems": info.get("problems", [])})


def anim_blender_addon(dest, do_save: bool = False) -> dict:
    """Write the TWIT Blender add-on as twit_anim_bridge.zip into dest (install it in Blender with
    Edit > Preferences > Add-ons > Install). Dry run until do_save."""
    dest = Path(dest)
    p = save.plan_files(dest.resolve(), {"twit_anim_bridge.zip": br.addon_zip()}, "TWIT Blender add-on",
                        {"twit_anim_bridge.zip": "Import-Export: TWIT animation bridge"})
    return _commit(p, do_save, {"file": str(dest / "twit_anim_bridge.zip"),
                                "install": "Blender: Edit > Preferences > Add-ons > Install..., pick the zip, tick "
                                           "'Import-Export: TWIT animation bridge'. Then File > Import > TWIT clip."})
