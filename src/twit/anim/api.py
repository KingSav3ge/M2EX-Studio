"""The `anim` functions behind the CLI, the MCP server and the window
(re-exported by twit.actions): battle animations, their .cas files, the
skeleton files and the packed databases. Plain arguments in, plain data out;
anything that changes files returns a save plan and writes only with
do_save, through actions.commit (backed up, undoable).

Written for this project.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from .. import save
from ..formats.text import TextDoc
from . import cas as cas_mod
from . import engine_scan
from . import pack as pack_mod
from . import skeleton as sk
from . import survey as sv


def _ctx(mod, base_data=None, game=None):
    from ..actions import game_of, open_mod
    m = open_mod(mod, base_data)
    return m, sv.game_key(game_of(m, game).id)


def _commit(p, do_save, extra=None):
    from ..actions import commit
    return commit(p, do_save, extra)


# ---------------------------------------------------------------------------
# looking

def anim_overview(mod, base_data=None, game=None) -> dict:
    """Which animation files the game will read, by which route, and how many types and clips."""
    m, g = _ctx(mod, base_data, game)
    s = sv.survey(m, g)
    types = s.all_types()
    out = {"mod": str(m.root), "game": g, "route": s.route, "why": s.route_why,
           "files": {}, "packs": [], "types": len(types),
           "types_from": _count(v[0] for v in types.values())}
    for name, path, f in ((sv.BATTLE, s.battle_path, s.battle), (sv.EXTRA, s.extra_path, s.extra),
                          (sv.ENGINES, s.engines_path, s.engines)):
        if path:
            out["files"][name] = {"path": m.rel(path), "version": f.version if f else None,
                                  "types": len(f.types) if f else 0,
                                  "anim_lines": sum(len(t.anims) for t in f.types) if f else 0,
                                  "stops_at_line": (f.stops_at + 1) if f and f.stops_at is not None else None}
    for p in s.packs:
        out["packs"].append({"folder": m.rel(p.folder), "own": p.own,
                             "clips": len((p.clips or {}).get("clips", [])),
                             "clip_pack_version": (p.clips or {}).get("version"),
                             "skeletons": len((p.skeletons or {}).get("skeletons", [])),
                             "skeleton_pack_version": (p.skeletons or {}).get("version"),
                             "built_for_descr_version": (p.skeletons or {}).get("descr_version"),
                             "problems": (p.clips or {}).get("problems", []) + (p.skeletons or {}).get("problems", [])
                             + ([p.error] if p.error else [])})
    return out


def _count(items) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for x in items:
        out[x] = out.get(x, 0) + 1
    return out


def anim_types(mod, query: str = "", base_data=None, game=None, limit: int = 300) -> dict:
    """Skeleton types: where each comes from, its parent, scale, clips, and how many battle models use it."""
    m, g = _ctx(mod, base_data, game)
    s = sv.survey(m, g)
    users = sv.skeleton_users(m)
    rows = []
    for name, (src, t) in s.all_types().items():
        if query and query.lower() not in name.lower():
            continue
        rows.append({"type": name, "from": src, "parent": t.parent if t else None, "scale": t.scale if t else None,
                     "anim_lines": len(t.anims) if t else None, "line": (t.line + 1) if t else None,
                     "models": len(set(users.get(name, [])))})
    rows.sort(key=lambda r: r["type"].lower())
    return {"route": s.route, "count": len(rows), "types": rows[:limit]}


def anim_type(mod, name: str, base_data=None, game=None) -> dict:
    """One skeleton type: its header, every anim line with what the engine reads of it, the slots it inherits,
    and the models using it."""
    m, g = _ctx(mod, base_data, game)
    s = sv.survey(m, g)
    found = None
    for fname, f in ((sv.EXTRA, s.extra), (sv.BATTLE, s.battle)):
        if f and f.type(name):
            found = (fname, f, f.type(name))
            break
    users = sorted(set(sv.skeleton_users(m).get(name, [])))
    if not found:
        if name in s.all_types():
            return {"type": name, "from": s.all_types()[name][0], "models": users,
                    "note": "Packed only: `twit anim pack-skeletons` lists its clips."}
        raise ValueError(f"no skeleton type '{name}'")
    fname, f, t = found
    own = {a.slot for a in t.anims}
    inherited = []
    par = f.type(t.parent) if t.parent else None
    if t.parent and par is None and s.battle and f is s.extra:
        par = s.battle.type(t.parent)
    if par:
        inherited = sorted({a.slot for a in par.anims} - own)
    return {"type": t.name, "file": fname, "line": t.line + 1,
            "header": {k: v[0] for k, v in t.header.items()},
            "strike": {k: v[0] for k, v in t.strike.items()}, "locomotion_table": t.locomotion_table,
            "anims": [{"line": a.line + 1, "slot": a.slot, "cas": a.cas,
                       "options": {p.name: p.args for p in a.params},
                       "not_read": a.ignored, "why_not_read": a.why_ignored,
                       "found": sv.find_cas(m, a.cas) is not None} for a in t.anims],
            "inherited_slots": inherited, "models": users}


def anim_slots(game: str = "m2ex", query: str = "", kind: str = "battle", limit: int = 800) -> dict:
    """The animation slot words the engine knows (descr_skeleton.txt's second word)."""
    ws = engine_scan.words(game, kind)
    if query:
        ws = [w for w in ws if query.lower() in w]
    cat = engine_scan.load()
    return {"game": sv.game_key(game), "kind": kind, "engine_commit": cat.get("engine_commit"),
            "count": len(ws), "slots": ws[:limit]}


def anim_names(engine_source=None, do_save: bool = False) -> dict:
    """The slot words from an engine checkout (saved for later with do_save), else the saved or shipped list."""
    if engine_source:
        cat = engine_scan.scan(engine_source)
        if do_save:
            engine_scan.saved_path().parent.mkdir(parents=True, exist_ok=True)
            engine_scan.saved_path().write_text(json.dumps(cat, indent=1) + "\n", encoding="utf-8")
            engine_scan.clear_cache()
    else:
        cat = engine_scan.load()
    return {"engine_commit": cat.get("engine_commit"), "saved": bool(engine_source and do_save),
            "m2ex_slots": len(cat["m2ex"]["battle"]["words"]), "m2ex_packed_slots": cat["m2ex"]["battle"]["packed_slots"],
            "rex_slots": len(cat["rex"]["battle"]["words"]), "m2ex_engine_anims": cat["m2ex"]["engine"],
            "rex_engine_anims": cat["rex"]["engine"]}


def anim_find(mod, cas: str, base_data=None, game=None) -> dict:
    """Which types and slots use a .cas (any part of its path)."""
    m, g = _ctx(mod, base_data, game)
    s = sv.survey(m, g, read_packs=False)
    hits = []
    for fname, f in ((sv.BATTLE, s.battle), (sv.EXTRA, s.extra)):
        for t in (f.types if f else []):
            for a in t.anims:
                if cas.lower().replace("\\", "/") in a.cas.lower():
                    hits.append({"file": fname, "type": t.name, "slot": a.slot, "cas": a.cas, "line": a.line + 1})
    return {"query": cas, "count": len(hits), "uses": hits[:500]}


# ---------------------------------------------------------------------------
# .cas files

def anim_cas_info(path, engine: str = "m2ex", bones: bool = False) -> dict:
    a = cas_mod.read(path)
    out = cas_mod.info(a, engine)
    if bones:
        out["bone_list"] = [{"index": k, "name": n.name, "parent": n.parent, "rotation_keys": len(n.rkeys),
                             "translation_keys": len(n.tkeys), "base_pose": [round(x, 4) for x in n.base_pose]}
                            for k, n in enumerate(a.nodes)]
    return out


def anim_cas_pose(path, frame: float = 0) -> dict:
    a = cas_mod.read(path)
    return {"file": str(path), "frame": frame, "keys": a.num_keys, "nodes": cas_mod.pose(a, frame)}


def anim_cas_compare(a, b) -> dict:
    """Whether two clips can share a skeleton, and how they differ in length."""
    x, y = cas_mod.read(a), cas_mod.read(b)
    diff = cas_mod.hierarchy_differences(x, y)
    return {"a": str(a), "b": str(b), "same_bones": not diff, "differences": diff,
            "keys": [x.num_keys, y.num_keys], "seconds": [x.length_seconds, y.length_seconds]}


def _root_for(path: Path, root) -> Path:
    if root:
        return Path(root).resolve()
    p = path.resolve()
    for parent in p.parents:
        if parent.name.lower() == "data":
            return parent.parent
    return p.parent


def anim_cas_edit(path, ops: List[dict], out=None, root=None, do_save: bool = False) -> dict:
    """Change a .cas (speed, duration, trim, reverse, make_odd, close_loop, scale, travel, normalise, times,
    graft, join), each change on the result of the last. Written over the file, or to out; dry run until
    do_save. The folder the plan writes into is the mod folder above data/, or root."""
    src = Path(path)
    a = cas_mod.read(src)
    said = []
    for op in ops:
        a, s = cas_mod.apply_op(a, op)
        said.append(s)
    dest = Path(out) if out else src
    base = _root_for(dest, root)
    if not dest.resolve().is_relative_to(base):
        base = dest.resolve().parent
    rel = dest.resolve().relative_to(base).as_posix()
    p = save.plan_files(base, {rel: cas_mod.to_bytes(a)}, f"animation {dest.name}", {rel: "; ".join(said)})
    return _commit(p, do_save, {"changes": said, "result": {k: v for k, v in cas_mod.info(a).items()
                                                          if k in ("keys", "seconds", "bones", "loops", "problems")}})


# ---------------------------------------------------------------------------
# the skeleton files

SKEL_OPS = ("set_anim", "remove_anim", "set_header", "add_type", "rename_type", "remove_type", "set_version",
            "fix_options")


def anim_skeleton_edit(mod, ops: List[dict], file: str = "descr_skeleton.txt", base_data=None, game=None,
                       do_save: bool = False) -> dict:
    """Edit descr_skeleton.txt, descr_skeleton_ex.txt or descr_engine_skeleton.txt a line at a time. ops:
    {op: set_anim, type, slot, cas?, options?, add?, index?} | {op: remove_anim, type, slot, index?} |
    {op: set_header, type, word, value (null removes)} | {op: add_type, name, parent?, copy?, after?, anims?
    [[slot, cas, options]]} | {op: rename_type, type, to} | {op: remove_type, type} | {op: set_version, version}
    | {op: fix_options}. The mod's own copy is edited; without one, the base game's is copied in."""
    m, g = _ctx(mod, base_data, game)
    if file not in (sv.BATTLE, sv.EXTRA, sv.ENGINES):
        raise ValueError(f"file is {sv.BATTLE}, {sv.EXTRA} or {sv.ENGINES}")
    kind = "engine" if file == sv.ENGINES else "battle"
    own = m.find(file, own=True)
    notes = []
    if own:
        doc = TextDoc.read(own)
    else:
        base = m.find(file)
        if base:
            doc = TextDoc.read(base)
            notes.append(f"The mod had no {file}; the plan copies the base game's into the mod with the change.")
        elif file == sv.EXTRA:
            doc = TextDoc.new(["; M2EX/REX: skeleton types added on top of the animation packs or descr_skeleton.txt",
                               "; (written by TWIT)"])
            notes.append("A new descr_skeleton_ex.txt: M2EX and REX read it after the packs, so its types can "
                         "inherit from packed ones with 'parent' and replace only some clips.")
        else:
            raise ValueError(f"neither the mod nor its base has {file}")
    said = []
    for op in ops:
        sf = sk.parse(doc, g, kind)
        kindop = op.get("op")
        if kindop == "set_anim":
            said.append(sk.set_anim(doc, sf, op["type"], op["slot"], op.get("cas"), op.get("options"),
                                    bool(op.get("add")), int(op.get("index", 0))))
        elif kindop == "remove_anim":
            said.append(sk.remove_anim(doc, sf, op["type"], op["slot"], op.get("index")))
        elif kindop == "set_header":
            said.append(sk.set_header(doc, sf, op["type"], op["word"], op.get("value")))
        elif kindop == "add_type":
            if file == sv.EXTRA and op.get("parent") and not sf.type(op["parent"]):
                # the parent may be a packed type or one of descr_skeleton.txt: add without the local check
                sf2 = sk.SkeletonFile(sf.kind, sf.game, sf.version, sf.version_line, list(sf.types), sf.issues)
                sf2.types.append(sk.SkelType(op["parent"], len(doc.lines), len(doc.lines)))
                said.append(sk.add_type(doc, sf2, op["name"], op["parent"], op.get("copy"), op.get("after"),
                                        [tuple(x) for x in op.get("anims", [])]))
            else:
                said.append(sk.add_type(doc, sf, op["name"], op.get("parent"), op.get("copy"), op.get("after"),
                                        [tuple(x) for x in op.get("anims", [])]))
        elif kindop == "rename_type":
            said.append(sk.rename_type(doc, sf, op["type"], op["to"]))
        elif kindop == "remove_type":
            said.append(sk.remove_type(doc, sf, op["type"]))
        elif kindop == "set_version":
            said.append(sk.set_version(doc, sf, int(op["version"])))
        elif kindop == "fix_options":
            n = 0
            for t in sf.types:
                for a in t.anims:
                    if a.ignored and not a.why_ignored.startswith("the reader doesn't step") and sk.fix_params(doc, sf, a.line, g):
                        n += 1
            said.append(f"options reordered on {n} line(s)")
        else:
            raise ValueError(f"no edit called '{kindop}'; edits: {', '.join(SKEL_OPS)}")
    after = sk.parse(doc, g, kind)
    rel = "data/" + file
    p = save.plan_files(m.root, {rel: doc.encode()}, f"{file}: " + "; ".join(said)[:80], {rel: "; ".join(said)})
    p.notes.extend(notes)
    return _commit(p, do_save, {"changes": said,
                                "problems_after": [{"line": i.line + 1, "severity": i.severity, "message": i.message}
                                                   for i in after.issues]})


# ---------------------------------------------------------------------------
# packs

def _base(path) -> Path:
    p = Path(path)
    if p.is_dir():
        return p
    return p


def anim_pack_list(path, game: str = "m2ex", match: str = "", limit: int = 500) -> dict:
    """List a pack: give pack.idx (clips) or skeletons.idx (skeleton types), or the animations folder for both."""
    g = sv.game_key(game)
    p = Path(path)
    out = {}
    targets = []
    if p.is_dir():
        targets = [q for q in (p / "pack.idx", p / "skeletons.idx") if q.is_file()]
        if not targets:
            raise ValueError(f"{p}: no pack.idx or skeletons.idx")
    else:
        targets = [p]
    for t in targets:
        head = pack_mod.read_header(t.with_suffix(".idx"))
        if head["tag"] == "SKEL.PACK":
            r = pack_mod.list_skeletons(t, g, full=(g != "rex"), match=match)
            r["skeletons"] = r["skeletons"][:limit]
            out["skeletons"] = r
        else:
            r = pack_mod.list_clips(t, g, match)
            r["shown"] = min(limit, len(r["clips"]))
            r["clips"] = r["clips"][:limit]
            out["clips"] = r
    return out


def anim_pack_skeleton(path, name: str) -> dict:
    """One packed skeleton type: bones and the clip in each slot with its options and events."""
    sks = pack_mod.skeletons(path)
    s = sks.get(name)
    if s is None:
        raise ValueError(f"no skeleton '{name}' in {path}")
    return {"type": s.name, "scale": s.scale, "read_error": s.read_error,
            "bones": [{"name": b.name, "parent": b.parent, "moves": b.moves} for b in s.bones],
            "anims": [{"slot": e.word, "cas": e.path, "impact_frame": e.impact_frame,
                       "impact": [round(v, 3) for v in e.impact], "defence": pack_mod.DEFENCE.get(e.defence, ""),
                       "probability": e.probability, "events": e.events} for e in s.slots]}


def anim_pack_unpack(folder, dest, match: str = "", descr: bool = True, limit: int = 0, do_save: bool = False) -> dict:
    """Turn packed clips back into .cas files under dest/data/animations/..., using the skeletons pack for bone
    names, and (descr) write the skeletons pack out as dest/data/descr_skeleton_unpacked.txt with its .evt
    files. Medieval II packs only. Dry run until do_save."""
    folder = Path(folder)
    if not (folder / "pack.idx").is_file() or not (folder / "skeletons.idx").is_file():
        raise ValueError(f"{folder}: pack.idx/.dat and skeletons.idx/.dat are all needed")
    head, recs, dat = pack_mod.records(folder / "pack")
    sks = pack_mod.skeletons(folder / "skeletons")
    by_clip: Dict[tuple, pack_mod.PackedSkeleton] = {}
    for s in sks.values():
        for e in s.slots:
            by_clip.setdefault((e.path.lower(), round(s.scale, 4)), s)
            by_clip.setdefault((e.path.lower(), None), s)
    files: Dict[str, bytes] = {}
    skipped = []
    done = 0
    seen = set()
    for r in recs:
        c = pack_mod.read_clip(r, dat, "m2ex", keys=False)
        if match and match.lower() not in c.path.lower():
            continue
        if c.path.lower() in seen:
            continue                      # the same clip at another scale
        s = by_clip.get((c.path.lower(), round(c.scale, 4))) or by_clip.get((c.path.lower(), None))
        if s is None:
            skipped.append(f"{c.path}: no skeleton uses it, so its bones have no names")
            continue
        c = pack_mod.read_clip(r, dat, "m2ex")
        try:
            a = pack_mod.clip_to_cas(c, s)
        except pack_mod.PackError as e:
            skipped.append(str(e))
            continue
        rel = sv.strip_data(c.path)
        files["data/" + rel] = cas_mod.to_bytes(a)
        seen.add(c.path.lower())
        done += 1
        if limit and done >= limit:
            break
    notes = ["Clips come back at the scale they were packed for; one whose key count was made odd on packing "
             "keeps the odd count. Time codes are written 1/20 s apart."]
    if descr:
        v = head.get("version", 0)
        sk_head = pack_mod.read_header(folder / "skeletons.idx")
        lines, evts = pack_mod.skeleton_text(sks, sk_head["version"] & 0xFFFF)
        files["data/descr_skeleton_unpacked.txt"] = TextDoc.new(lines).encode()
        for evt, ev_lines in evts.items():
            files["data/" + sv.strip_data(evt)] = TextDoc.new(ev_lines).encode()
        notes.append("descr_skeleton_unpacked.txt lists every packed type with all its clips; the strike "
                     "settings, reference points and parents are not in it. Check it before it replaces a "
                     "descr_skeleton.txt.")
    dest = Path(dest)
    p = save.plan_files(dest, files, f"unpack animations from {folder.name}",
                        {k: "unpacked" for k in files})
    p.notes.extend(notes)
    return _commit(p, do_save, {"clips": done, "skipped": skipped[:50], "skipped_count": len(skipped)})


def anim_pack_build(mod, base_data=None, game=None, match: str = "", only_own: bool = True,
                    do_save: bool = False) -> dict:
    """Write the mod's own data/animations/pack.idx + pack.dat from the loose .cas files its skeleton files name
    (each at its type's scale), as the engine would pack them. M2EX puts a mod's clip pack above the game's, so
    a clip here replaces the game's clip of the same path in every type that plays it. Medieval II only."""
    m, g = _ctx(mod, base_data, game)
    if g == "rex":
        raise ValueError("TWIT writes Medieval II clip packs only")
    s = sv.survey(m, g, read_packs=False)
    want: Dict[tuple, tuple] = {}
    for f in (s.battle, s.extra):
        for t in (f.types if f else []):
            for a in t.anims:
                if match and match.lower() not in a.cas.lower():
                    continue
                key = (a.cas.lower(), round(t.scale, 5))
                if key not in want:
                    deltas = not ("no_deltas" in t.header or a.slot == "default")
                    want[key] = (a.cas, t.scale, deltas, a.slot in ("climb_up", "climb_down"))
    clips, missing, notown, errors = [], [], [], []
    for (_k, (path, scale, deltas, ycomp)) in sorted(want.items()):
        p = sv.find_cas(m, path)
        if p is None:
            missing.append(path)
            continue
        if only_own and not m.is_own(p):
            notown.append(path)
            continue
        try:
            clips.append(pack_mod.clip_data(cas_mod.read(p), scale, deltas, ycomp, path))
        except (cas_mod.CasError, pack_mod.PackError) as e:
            errors.append(f"{path}: {e}")
    if not clips:
        raise ValueError("no loose .cas of the mod's own to pack" + (f" ({len(missing)} named ones are missing)"
                                                                     if missing else ""))
    idx, dat = pack_mod.write_pack(clips)
    files = {"data/animations/pack.idx": idx, "data/animations/pack.dat": dat}
    p = save.plan_files(m.root, files, "animation clip pack", {k: f"{len(clips)} clips" for k in files})
    p.notes.append("The mod's pack.dat is used only while a skeletons pack loads (the game's, when the Version "
                   "line of descr_skeleton.txt matches it). New skeleton types belong in descr_skeleton_ex.txt.")
    if any((m.root / k).is_file() for k in files):
        p.notes.append("This replaces the mod's own pack.idx/.dat: clips in them that aren't built here are lost "
                       "(the old files are kept in the save history).")
    return _commit(p, do_save, {"clips": len(clips), "missing": missing[:30], "missing_count": len(missing),
                                "base_game_files_left_out": len(notown), "errors": errors[:20]})


# ---------------------------------------------------------------------------
# M2EX scripted animations

REGISTER_FIELDS = ("id", "role", "source", "sources", "clip", "skeleton", "impactFrame", "impact", "tags",
                   "unitType", "unitCategory", "playbackRate", "travelScale", "blendSeconds", "selectionWeight",
                   "minRange", "maxRange", "damageMultiplier", "knockbackMultiplier", "interruptible",
                   "moveDuringAttack")


def _sq(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_sq(x) for x in v) + "]"
    return json.dumps(str(v))


def anim_script(definitions: List[dict], mod=None, file: str = "data/script/twit_animations.nut",
                do_save: bool = False) -> dict:
    """Squirrel for M2EX's animations.register: new clips made from packed ones (or a .cas) with their own
    speed (playbackRate), travel, impact and combat settings, built at the next battle start. Each definition
    is checked as the engine checks it; with mod, the file is planned into the mod (dry run until do_save).
    The mod's script must load it (require or the manifest), as for any module."""
    from . import check as ck
    words = set(engine_scan.words("m2ex"))
    problems, blocks = [], []
    for d in definitions:
        if "id" not in d or ":" not in str(d["id"]):
            problems.append(f"{d.get('id')}: id is required, as namespace:name")
        for src in ([d["source"]] if "source" in d else []) + list(d.get("sources", [])):
            if src not in words:
                problems.append(f"{d.get('id')}: source '{src}' isn't an animation slot." + sk._near(src, words))
        if "role" in d and d["role"] not in ck.ROLES:
            problems.append(f"{d.get('id')}: role '{d['role']}' isn't one of {', '.join(sorted(ck.ROLES))}")
        for tag in d.get("tags", []):
            if tag not in ck.TAGS:
                problems.append(f"{d.get('id')}: tag '{tag}' isn't one the engine takes")
        rate = d.get("playbackRate")
        if rate is not None and not (0.1 <= float(rate) <= 10):
            problems.append(f"{d.get('id')}: playbackRate {rate} is outside 0.1 to 10")
        body = ",\n".join(f"    {k} = {_sq(v)}" for k, v in d.items())
        blocks.append("animations.register({\n" + body + "\n});")
    code = "// Written by TWIT: animations registered with M2EX's animations.register.\n" \
           "// They are built onto every rig that has their source at the next battle start.\n\n" + \
           "\n\n".join(blocks) + "\n"
    out = {"code": code, "problems": problems}
    if mod is None:
        return out
    from ..actions import open_mod
    m = open_mod(mod)
    rel = file.replace("\\", "/")
    p = save.plan_files(m.root, {rel: code.encode("utf-8")}, "scripted animations", {rel: f"{len(blocks)} animations"})
    p.notes.append("Load this file from the mod's script (require it, or list it in the manifest) so it runs.")
    return _commit(p, do_save, out)
