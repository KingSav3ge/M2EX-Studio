"""twit check, rule group "anim": battle animations.

What the engine does with each problem is from its source (see skeleton.py,
pack.py and cas.py): stops reading descr_skeleton.txt (and the game's
animations fail to load), drops one skeleton type, skips an option, or plays
something other than what the file says. The quiet ones matter most.

Written for this project.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional

from . import cas as cas_mod
from . import engine_scan
from . import skeleton as sk
from . import survey as sv

MAX_READ = 6000          # .cas files read for their keys and bones in one check
CAP = 40                 # findings of one kind before they are summed up


def run(c) -> None:
    mod, game = c.mod, sv.game_key(c.game.id)
    s = sv.survey(mod, game)
    c._cache["anim_survey"] = s
    for p in s.packs:
        where = p.folder / "pack.idx" if p.folder else None
        if p.error:
            c.add("anim.pack_unreadable", "error", f"The animation packs in {p.folder.name} can't be read: {p.error}",
                  where)
        for part, name in ((p.clips, "pack.idx"), (p.skeletons, "skeletons.idx")):
            for prob in (part or {}).get("problems", []):
                c.add("anim.pack_skipped", "warning" if p.own else "note", f"{name}: {prob}", p.folder / name)
    if s.battle and s.battle_path:
        _file(c, s, s.battle, s.battle_path, read_cas=(s.route == "text"))
        if s.route == "packs" and mod.is_own(s.battle_path):
            c.add("anim.text_not_read", "note", "The game uses the animation packs (" + s.route_why.split(",")[0] +
                  "), so this descr_skeleton.txt isn't read: changes to it don't show in the game. Put new or "
                  "changed types in descr_skeleton_ex.txt (M2EX and REX read it on top of the packs), or change "
                  "its Version line to make the game read this file as text (then every .cas it names must be "
                  "there loose).", s.battle_path, (s.battle.version_line or 0) + 1)
    if s.extra and s.extra_path:
        _file(c, s, s.extra, s.extra_path, read_cas=True, extra=True)
    if s.engines and s.engines_path:
        _file(c, s, s.engines, s.engines_path, read_cas=False)
    if s.route == "packs":
        _shadowed(c, s)
    _models(c, s)
    _monsters(c, s)
    _scripts(c, s)
    from .api_more import strat_checks
    strat_checks(c)


def _file(c, s: sv.Survey, f: sk.SkeletonFile, path, read_cas: bool, extra: bool = False) -> None:
    mod = c.mod
    name = path.name
    for i in f.issues:
        msg = i.message
        if extra and i.code in ("anim.expected_type", "anim.unknown_slot", "anim.duplicate_type"):
            msg = msg.replace("the game's animations fail to load", "only the types above it are added") \
                .replace("the engine stops reading the file here", "the engine stops reading this file here "
                                                                       "(the types above it are kept)")
        c.add(i.code, i.severity if not extra else "error", msg, path, i.line + 1)
    if extra and s.battle:
        main = {t.name for t in s.battle.types} if s.route == "text" else set(s.all_types())
        for t in f.types:
            if t.name in main and s.all_types().get(t.name, ("",))[0] != sv.EXTRA:
                c.add("anim.extra_duplicate", "error", f"'{t.name}' is already a skeleton type of the game: the "
                      "engine refuses it here and stops reading descr_skeleton_ex.txt. Give it a new name and "
                      "inherit from the old one with 'parent'.", path, t.line + 1)
                break
    # options the engine doesn't read
    n = 0
    for t in f.types:
        for a in t.anims:
            if a.ignored and a.why_ignored:
                n += 1
                if n <= CAP:
                    prob = a.why_ignored.startswith("the reader doesn't step")
                    sev = "note" if prob else "warning"
                    c.add("anim.options_ignored", sev, f"{t.name} {a.slot}: the engine reads no further than "
                          f"'{a.ignored[:60]}' ({a.why_ignored}), so those options are ignored."
                          + (" `twit anim fix-options` puts them in order." if "out of order" in a.why_ignored
                             or "--" in a.why_ignored else ""), path, a.line + 1,
                          fix="" if prob else "anim.fix_options")
        for ln, w in t.passed_over:
            if w in sk.M2_HEADER:
                c.add("anim.header_out_of_order", "warning", f"{t.name}: '{w}' is out of order, so the engine passes "
                      f"over it (the order is {', '.join(sk.M2_HEADER)}).", path, ln + 1)
            elif w == "type":
                c.add("anim.type_without_anims", "error", f"{t.name} has no anim line: the engine runs on into the "
                      "next type and takes its lines as this one's.", path, t.line + 1)
    if n > CAP:
        c.add("anim.options_ignored", "warning", f"... and {n - CAP} more lines whose options the engine doesn't "
              "read.", path)
    # parents, variants
    known = s.all_types()
    defined = set()
    for t in f.types:
        if t.variant and t.variant not in known and not f.type(t.variant):
            c.add("anim.variant_unknown", "warning", f"{t.name}: variant_skeleton '{t.variant}' isn't a skeleton "
                  "type, so the engine links no variant.", path, t.header["variant_skeleton"][1] + 1)
        if extra and t.parent and t.parent not in known and t.parent not in defined:
            c.add("anim.parent_unknown", "error", f"{t.name}: parent '{t.parent}' isn't a skeleton type the game "
                  "has here.", path, t.header["parent"][1] + 1)
        defined.add(t.name)
        ci = [u.name for u in f.types if u.name != t.name and u.name.lower() == t.name.lower()]
        if ci and t.name < ci[0]:
            c.add("anim.type_case", "note", f"'{t.name}' and '{ci[0]}' differ only in capitals: the engine keeps "
                  "them apart, but models that name one with other capitals may not get the one meant.", path,
                  t.line + 1)
    if f.kind == "engine" or not read_cas:
        return
    _cas_files(c, s, f, path)


def _cas_files(c, s: sv.Survey, f: sk.SkeletonFile, path) -> None:
    mod = c.mod
    missing: Dict[str, List[str]] = {}
    packed = s.packed_clip_paths()
    read = 0
    bad: List[tuple] = []
    for t in f.types:
        bones_first = None
        for a in t.anims:
            if a.line >= (f.stops_at if f.stops_at is not None else 10 ** 9):
                break
            p = sv.find_cas(mod, a.cas) if a.cas else None
            if p is None:
                if a.cas.lower() in packed and f is s.extra:
                    continue
                missing.setdefault(t.name, []).append(a.cas)
                continue
            if a.evt:
                ep = mod.find(sv.strip_data(a.evt))
                if ep is None:
                    bad.append(("anim.evt_missing", "warning", f"{t.name} {a.slot}: event file {a.evt} isn't there; "
                                "the engine logs 'animation event script not found' and the clip plays without its "
                                "sounds.", a.line))
                else:
                    _evs, probs = sv.read_evt(ep)
                    for pr in probs[:1]:
                        bad.append(("anim.evt_bad", "warning", f"{a.evt}: {pr}", a.line))
            if read >= MAX_READ:
                continue
            read += 1
            try:
                ca = cas_mod.read(p)
            except cas_mod.CasError as e:
                bad.append(("anim.cas_unreadable", "error", f"{t.name} {a.slot}: {a.cas} can't be read ({e}); the "
                            "engine drops the whole type.", a.line))
                continue
            for pr in cas_mod.problems(ca, s.game):
                if pr["severity"] in ("error", "warning") and pr.get("code") != "even_keys":
                    bad.append(("anim.cas_problem", pr["severity"], f"{a.cas}: {pr['message']}", a.line))
            if ca.num_keys % 2 == 0 and ca.num_keys > 1:
                bad.append(("anim.even_keys", "note", f"{a.cas}: {ca.num_keys} keys; the engine "
                            f"{'drops' if cas_mod.is_loop(ca) else 'repeats'} the last one on loading. "
                            "`twit anim cas-edit ... make_odd` fixes the file.", a.line))
            nb = len(ca.bones)
            if bones_first is None:
                bones_first = (nb, a.cas)
            elif nb != bones_first[0]:
                bad.append(("anim.bone_count", "error", f"{t.name} {a.slot}: {a.cas} has {nb} bones but "
                            f"{bones_first[1]} (the clip that sets up the type) has {bones_first[0]}: the engine "
                            "can't add it to the skeleton.", a.line))
            fr = a.impact_frame
            played = cas_mod._played(ca)
            if fr is not None and fr >= played:
                bad.append(("anim.impact_frame", "warning", f"{t.name} {a.slot}: impact frame {fr} is past the "
                            f"clip's {played} frames; the engine uses frame {played >> 1} instead.", a.line))
    for code, sev, msg, line in bad[:CAP * 3]:
        c.add(code, sev, msg, path, line + 1)
    if len(bad) > CAP * 3:
        c.add("anim.cas_problem", "warning", f"... and {len(bad) - CAP * 3} more clip problems.", path)
    for tname, files in list(missing.items())[:CAP]:
        t = f.type(tname)
        spaced = next((x for x in files if " -" in x), None)
        c.add("anim.cas_missing", "error", f"{tname}: {len(files)} .cas file(s) not found, e.g. {files[0]}. M2EX "
              "drops the whole type ('skipping this skeleton type') and every model using it."
              + (f" ('{spaced}' runs on past the .cas: a file name ends at a tab or comma, not a space, so put a "
                 "tab before the options.)" if spaced else ""), path, t.line + 1)
    if len(missing) > CAP:
        c.add("anim.cas_missing", "error", f"... and {len(missing) - CAP} more types with missing .cas files.", path)


def _shadowed(c, s: sv.Survey) -> None:
    """Loose .cas files under the path of a packed clip: the packed one is played."""
    packed = s.packed_clip_paths()
    if not packed:
        return
    root = c.mod.data_dirs[0] / "animations"
    if not root.is_dir():
        return
    hits = []
    for p in root.rglob("*"):
        if p.suffix.lower() == ".cas":
            rel = "data/" + p.relative_to(c.mod.data_dirs[0]).as_posix()
            if rel.lower() in packed and packed[rel.lower()].endswith("(base)"):
                hits.append(rel)
    if hits:
        c.add("anim.loose_shadowed", "warning", f"{len(hits)} loose .cas file(s) have the path of a clip in the base "
              f"game's pack.dat (e.g. {hits[0]}): with the packs in use the packed clip is played, not the loose "
              "file. `twit anim pack-build` writes them into a pack.dat of the mod's own, which the engine puts "
              "above the game's.", c.mod.data_dirs[0] / "animations")


def _models(c, s: sv.Survey) -> None:
    types = s.all_types()
    if not types or (s.route == "packs" and not any(p.skeletons for p in s.packs)):
        return
    users = sv.skeleton_users(c.mod)
    missing = {sk_: ms for sk_, ms in users.items() if sk_ not in types}
    for name, models in sorted(missing.items())[:CAP]:
        near = [t for t in types if t.lower() == name.lower()]
        hint = f" ('{near[0]}' has other capitals)" if near else ""
        c.add("anim.model_skeleton", "error", f"{len(set(models))} battle model(s) use the skeleton '{name}', which "
              f"isn't a skeleton type here{hint}: {', '.join(sorted(set(models))[:5])}.", c.mod.find(
                  "unit_models/battle_models.modeldb") or c.mod.find("descr_model_battle.txt"))


def _monsters(c, s: sv.Survey) -> None:
    p = c.mod.find(sv.MONSTERS)
    if not p or s.game != "m2ex":
        return
    from ..formats.text import TextDoc
    types = s.all_types()
    words = set(engine_scan.words("m2ex"))
    for n, raw in enumerate(TextDoc.read(p).lines, 1):
        ws = [w for _i, w in sk.words(sk._code(raw))]
        if not ws:
            continue
        if ws[0] == "parent_skeleton" and len(ws) > 1 and types and ws[1] not in types:
            c.add("anim.monster_parent", "error", f"Monster parent_skeleton '{ws[1]}' isn't a skeleton type: the "
                  "engine stops reading descr_monsters.txt.", p, n)
        if ws[0] == "animation" and len(ws) > 2:
            for w in ws[1:3]:
                if w not in words:
                    c.add("anim.monster_slot", "error", f"'{w}' isn't an animation slot the engine knows: the "
                          "engine stops reading descr_monsters.txt.", p, n)


_REGISTER = re.compile(r"animations\s*\.\s*register(?:ThirdPersonAttack)?\s*\(\s*\{(.*?)\}\s*[,)]", re.S)
_FIELD = re.compile(r"\b(source|role|skeleton|clip)\s*=\s*\"([^\"]*)\"")
_SOURCES = re.compile(r"\bsources\s*=\s*\[([^\]]*)\]")
_TAGS = re.compile(r"\btags\s*=\s*\[([^\]]*)\]")
ROLES = {"idle", "move", "attack", "defend", "death", "missile", "siege", "other"}
TAGS = {"missile_release", "direct_control_only", "siege_attack", "gate_attack", "grab_victim", "throw_victim",
        "swimming", "debug_melee_area", "guard_shield", "guard_weapon", "guard_evade"}


def _scripts(c, s: sv.Survey) -> None:
    """M2EX's animations.register: sources must be slot words, clips must exist, roles and tags known."""
    if s.game != "m2ex":
        return
    root = c.mod.data_dirs[0]
    folder = root / "script" if (root / "script").is_dir() else None
    if folder is None:
        return
    words = set(engine_scan.words("m2ex"))
    types = s.all_types()
    for p in folder.rglob("*.nut"):
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if "animations" not in text:
            continue
        for m in _REGISTER.finditer(text):
            body = m.group(1)
            line = text.count("\n", 0, m.start()) + 1
            srcs = [v for k, v in _FIELD.findall(body) if k == "source"]
            for sm in _SOURCES.finditer(body):
                srcs += re.findall(r"\"([^\"]+)\"", sm.group(1))
            for src in srcs:
                if src not in words:
                    c.add("anim.script_source", "error", f"animations.register: source '{src}' isn't an animation "
                          "slot: the definition has nothing to build from." + sk._near(src, words), p, line)
            for k, v in _FIELD.findall(body):
                if k == "role" and v not in ROLES:
                    c.add("anim.script_role", "error", f"animations.register: role '{v}' isn't one the engine knows "
                          f"({', '.join(sorted(ROLES))}).", p, line)
                if k == "clip" and v and sv.find_cas(c.mod, v) is None:
                    c.add("anim.script_clip", "error", f"animations.register: clip {v} isn't there; the engine logs "
                          "it and skips the definition.", p, line)
                if k == "skeleton" and v and types and v not in types:
                    c.add("anim.script_skeleton", "warning", f"animations.register: skeleton '{v}' isn't a type "
                          "here, so the definition is built on no rig.", p, line)
            for tm in _TAGS.finditer(body):
                for tag in re.findall(r"\"([^\"]+)\"", tm.group(1)):
                    if tag not in TAGS:
                        c.add("anim.script_tag", "error", f"animations.register: tag '{tag}' isn't one the engine "
                              "takes.", p, line)
