"""Bringing units and factions over from another mod.

An import is planned as a save (:class:`SavePlan`): the review lists every
file it writes, each replaced file is backed up first, and History can take
it back. Nothing already in this mod is overwritten - a unit, model, string
or picture that exists here is kept, and the plan says so.

Units: the ``export_descr_unit.txt`` block, the battle models it uses (from
a text ``descr_model_battle.txt`` into a text one, or from a binary
``battle_models.modeldb`` into a binary one), its mount from
``descr_mount.txt`` with the mount's model, its three strings from
``export_units.txt``, its unit card and info pictures, and the mesh, texture
and sprite files its battle models name. Ownership can be kept, renamed
faction by faction, or replaced; texture sets for factions this mod doesn't
have are left out of the copied models.

Factions: the ``descr_sm_factions.txt`` block (renamed if wanted), its
``descr_names.txt`` block, its strings in ``expanded.txt``, the files its
block names, a place in its sound accent, and ``max_factions`` in
``descr_ex.txt`` raised if needed. Cultures, religions, banners and the
campaign itself are left to you; the plan lists what still needs doing.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from ..formats.text import TextDoc, strip_comment
from ..game.moddata import Block, BlockFile, ModData, read_strings, unit_refs
from .mapdoc import MapDoc, ModFolder, StudioError
from .save import FileChange, SavePlan

_PATH = re.compile(r"[\w./\\\-]+\.(?:mesh|texture|dds|tga|spr|cas)\b", re.IGNORECASE)


@dataclass
class ImportPlan:
    plan: SavePlan
    notes: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


def _data_of(path) -> Path:
    p = Path(path).expanduser().resolve()
    if (p / "data").is_dir():
        return p / "data"
    if p.name.lower() == "data":
        return p
    raise StudioError(f"{p} isn't a mod folder (it has no data folder).")


class _Writer:
    """Collects edited text files and copied binaries for one plan."""

    def __init__(self, doc: MapDoc, label: str):
        self.doc = doc
        self.root = doc.mod.root
        self.data = doc.mod.data
        self.plan = SavePlan(self.root, label)
        self.texts: Dict[Path, TextDoc] = {}
        self.blockfiles: Dict[Path, BlockFile] = {}
        self.copied: Set[Path] = set()

    def text(self, path: Path, utf16_new: bool = False) -> TextDoc:
        if path not in self.texts:
            self.texts[path] = TextDoc.read(path) if path.is_file() else TextDoc.new(
                ["¬ Written by M2EX Studio"] if utf16_new else [], utf16=utf16_new)
            self.texts[path].path = path
        return self.texts[path]

    def blocks(self, path: Path, header: str) -> BlockFile:
        if path not in self.blockfiles:
            bf = BlockFile(self.text(path), header)
            self.blockfiles[path] = bf
        return self.blockfiles[path]

    def copy(self, src, rel: str, why: str) -> bool:
        """Add a file: ``src`` is a Path or the bytes (from a pack)."""
        dst = self.data / rel
        if dst in self.copied:
            return False
        if dst.is_file() or _find_ci(self.data, rel) is not None:
            return False
        self.copied.add(dst)
        data = src if isinstance(src, (bytes, bytearray)) else Path(src).read_bytes()
        self.plan.changes.append(FileChange(self.doc.mod.rel(dst), "create", bytes(data), why))
        return True

    def finish(self) -> SavePlan:
        for path, doc in self.texts.items():
            data = doc.encode()
            old = path.read_bytes() if path.is_file() else None
            if data != old:
                self.plan.changes.append(FileChange(self.doc.mod.rel(path),
                                                    "write" if old is not None else "create", data,
                                                    "imported entries added"))
        from .save import add_twins
        add_twins(self.plan, self.root)
        return self.plan


def _find_ci(base: Path, rel: str) -> Optional[Path]:
    """A file under ``base`` matching ``rel`` without regard to case (mods
    made on Windows mix cases freely)."""
    p = base / rel
    if p.is_file():
        return p
    cur = base
    for part in Path(rel.replace("\\", "/")).parts:
        if not cur.is_dir():
            return None
        low = part.lower()
        nxt = next((c for c in cur.iterdir() if c.name.lower() == low), None)
        if nxt is None:
            return None
        cur = nxt
    return cur if cur.is_file() else None


def _strings_lines(strings: Dict[str, str], keys: Iterable[str]) -> List[str]:
    out = []
    for k in keys:
        if k in strings:
            v = strings[k].split("\n")
            out.append("{" + k + "}" + v[0])
            out.extend(v[1:])
    return out


# ---------------------------------------------------------------------------
# units

def source_units(src) -> List[Tuple[str, str, str]]:
    """(unit, dictionary key, ownership) for every unit in another mod."""
    md = ModData(_data_of(src))
    f = md.file("units")
    if f is None:
        raise StudioError("That mod has no export_descr_unit.txt in its data folder.")
    out = []
    for b in f.blocks:
        r = unit_refs(b)
        out.append((b.name, (r.get("dictionary") or [(0, "")])[0][1],
                    ", ".join(v for _, v in r.get("ownership", []))))
    return out


def _set_ownership(lines: List[str], owners: Sequence[str]) -> List[str]:
    """Replace a unit block's ownership and era lines with ``owners``,
    where the first of them stood (before recruit_priority_offset)."""
    kept, at = [], None
    for ln in lines:
        w = strip_comment(ln).split()
        if w and (w[0] == "ownership" or (w[0] == "era" and len(w) > 1 and w[1] in "012")):
            if at is None:
                at = len(kept)
            continue
        kept.append(ln)
    if at is None:
        at = next((i for i, ln in enumerate(kept)
                   if strip_comment(ln).split()[:1] in (["unit_info"], ["recruit_priority_offset"])), len(kept))
    return kept[:at] + [f"ownership        {', '.join(owners)}"] + kept[at:]


def plan_units(doc: MapDoc, src, names: Sequence[str], owners: Optional[Sequence[str]] = None,
               rename: Optional[Dict[str, str]] = None) -> ImportPlan:
    """Plan importing the units ``names`` from the mod at ``src``.

    ``owners``: replace each unit's ownership with these factions/cultures.
    Otherwise ``rename`` maps the source's faction names to this mod's, and
    owners this mod doesn't know are dropped (listed in the plan)."""
    sdata = _data_of(src)
    smd, tmd = ModData(sdata), ModData(doc.mod.data)
    sunits = smd.file("units")
    if sunits is None:
        raise StudioError("That mod has no export_descr_unit.txt.")
    if not names:
        raise StudioError("Choose at least one unit.")
    w = _Writer(doc, f"import {len(names)} unit(s) from {Path(src).name}")
    ip = ImportPlan(w.plan)
    tunits = w.blocks(tmd.path("units"), ModData.FILES["units"][1])
    known = {x.lower() for x in tmd.names_of("factions")} | {x.lower() for x in tmd.names_of("cultures")} | {"all"}
    rename = {k.lower(): v for k, v in (rename or {}).items()}
    sstrings, tstrings = smd.unit_strings(), tmd.unit_strings()
    s_models = smd.text_models()
    t_models = w.blocks(tmd.path("models"), ModData.FILES["models"][1]) if tmd.text_models() is not None else None
    _, t_where = tmd.model_names()
    need_models: List[str] = []
    need_mounts: List[str] = []
    new_strings: List[str] = []
    dropped: Set[str] = set()
    pending_units: List[List[str]] = []       # appended once the models are settled (a model may be renamed)
    pending_mounts: List[List[str]] = []
    for name in names:
        b = sunits.get(name)
        if b is None:
            ip.warnings.append(f"{name} isn't in that mod.")
            continue
        if tunits.get(name) is not None:
            ip.notes.append(f"{name} is already in this mod; left as it is.")
            continue
        refs = unit_refs(b)
        lines = list(b.lines())
        src_owners = [v for _, v in refs.get("ownership", [])]
        if owners:
            new_owners = list(owners)
        else:
            new_owners = []
            for o in src_owners:
                o2 = rename.get(o.lower(), o)
                if not known or o2.lower() in known:
                    if o2 not in new_owners:
                        new_owners.append(o2)
                else:
                    dropped.add(o)
        if not new_owners:
            ip.warnings.append(f"{name}: none of its owners ({', '.join(src_owners)}) exist here; "
                               f"choose owners for it.")
            continue
        lines = _set_ownership(lines, new_owners)
        pending_units.append(lines)
        ip.notes.append(f"{name}: owned by {', '.join(new_owners)}.")
        for _, m in refs.get("model", []):
            if m.lower() not in [x.lower() for x in need_models]:
                need_models.append(m)
        for _, mt in refs.get("mount", []):
            if mt.lower() not in [x.lower() for x in need_mounts]:
                need_mounts.append(mt)
        dic = (refs.get("dictionary") or [(0, "")])[0][1]
        if dic:
            keys = [dic + s for s in ("", "_descr", "_descr_short")]
            fresh = [k for k in keys if k not in tstrings and k in sstrings]
            new_strings += _strings_lines(sstrings, fresh)
            missing = [k for k in keys if k not in sstrings and k not in tstrings]
            if missing:
                ip.warnings.append(f"{name}: {', '.join(missing)} aren't in either mod's export_units.txt.")
            # unit card and info picture, for every faction folder the source has
            for folder, fac, fname, src_f in _pictures(smd, dic):
                dest_fac = rename.get(fac.lower(), fac)
                w.copy(src_f, f"{folder}/{dest_fac}/{fname}", f"picture for {name}")
    if dropped:
        ip.warnings.append(f"Owners this mod doesn't have were dropped: {', '.join(sorted(dropped))}. "
                           f"Map them to your factions to keep them.")
    if new_strings:
        tdoc = w.text(tmd.text_dir() / "export_units.txt", utf16_new=True)
        tdoc.append(new_strings)
    # mounts: the descr_mount block, and its model joins the models to copy
    if need_mounts:
        s_mounts = smd.file("mounts")
        t_mounts = w.blocks(tmd.path("mounts"), ModData.FILES["mounts"][1]) if tmd.has("mounts") else None
        for mt in need_mounts:
            if t_mounts is not None and t_mounts.get(mt) is not None:
                continue
            sb = s_mounts.get(mt) if s_mounts else None
            if sb is None or t_mounts is None:
                ip.warnings.append(f"The mount {mt} isn't in this mod's descr_mount.txt"
                                   + ("" if sb is not None else " or that mod's") + "; add it by hand.")
                continue
            pending_mounts.append(list(sb.lines()))
            ip.notes.append(f"Mount {mt} copied into descr_mount.txt.")
            for _, v in sb.values("model"):
                mm = v.split()[0] if v.split() else ""
                if mm and mm.lower() not in [x.lower() for x in need_models]:
                    need_models.append(mm)
    # battle models and the files they name
    t_known, _ = tmd.model_names()
    s_db = smd.modeldb()
    t_db = tmd.modeldb()
    factions_here = {x.lower() for x in tmd.names_of("factions")}
    db_entries: List[str] = []
    model_rename: Dict[str, str] = {}
    for m in need_models:
        new_name = ""
        if m.lower() in t_known:
            ours = _model_sig(t_db.get(m) if t_db is not None else None,
                              t_models.get(m) if t_models is not None else None)
            theirs = _model_sig(s_db.get(m) if s_db is not None else None,
                                s_models.get(m) if s_models is not None else None)
            why = _sig_differs(ours, theirs)
            if not why:
                if ours is not None and theirs is not None:
                    ip.notes.append(f"Battle model {m} is already here and the same as that mod's; left as it is.")
                continue
            new_name = _fresh_model_name(m, Path(src).name, t_known)
            model_rename[m.lower()] = new_name
            ip.notes.append(f"Battle model {m} is already here but differs from that mod's ({why}); "
                            f"theirs comes in as {new_name} and the imported units use that.")
        if s_db is not None and t_db is not None:
            sm = s_db.get(m)
            if sm is None:
                ip.warnings.append(f"The battle model {m} is in neither mod.")
                continue
            text, dropped_tex, kept = _db_entry(s_db, sm, rename, factions_here, new_name)
            db_entries.append(text)
            t_known.add((new_name or m).lower())
            ip.notes.append(f"Battle model {new_name or m} copied into battle_models.modeldb.")
            if dropped_tex:
                ip.notes.append(f"Model {m}: texture sets for {', '.join(dropped_tex)} left out "
                                f"(no such faction here).")
            for rel in kept.files():
                _copy_model_file(w, ip, smd, tmd, rel, m)
            continue
        sb = s_models.get(m) if s_models else None
        if sb is None:
            ip.warnings.append(f"The battle model {m} isn't in this mod"
                               + (" and that mod has no text descr_model_battle.txt to copy it from."
                                  if s_models is None else " or that one."))
            continue
        if t_models is None:
            ip.warnings.append(f"The battle model {m} is in that mod's descr_model_battle.txt, Rome: Total War's "
                               f"model file, which Medieval II doesn't read; it can't go into this mod's "
                               f"{t_where or 'battle_models.modeldb'}.")
            continue
        mlines, dropped_tex = _model_textures(list(sb.lines()), rename,
                                              {x.lower() for x in tmd.names_of("factions")})
        if new_name:
            mlines = _rename_lines(mlines, {"type"}, {m.lower(): new_name})
        t_models.append_block(mlines)
        t_known.add((new_name or m).lower())
        ip.notes.append(f"Battle model {new_name or m} copied.")
        if dropped_tex:
            ip.notes.append(f"Model {m}: texture lines for {', '.join(dropped_tex)} left out "
                            f"(no such faction here).")
        for ln in mlines:
            for rel in _PATH.findall(ln):
                rel = rel.replace("\\", "/")
                if rel.lower().startswith("data/"):
                    rel = rel[5:]
                srcf = smd.source(rel) if tmd.where(rel) is None else None
                if srcf is not None:
                    w.copy(srcf, rel, f"file for model {m}")
                elif tmd.where(rel) is None:
                    alt = None
                    if rel.lower().endswith(".texture"):
                        alt = smd.source(rel[:-8] + ".dds")
                        if alt is not None:
                            w.copy(alt, rel[:-8] + ".dds", f"file for model {m}")
                    if alt is None:
                        ip.warnings.append(f"{rel} (named by model {m}) is in neither mod's loose files.")
    for lines in pending_mounts:
        t_mounts.append_block(_rename_lines(lines, {"model"}, model_rename) if model_rename else lines)
    for lines in pending_units:
        tunits.append_block(_rename_lines(lines, {"soldier", "officer", "armour_ug_models"}, model_rename)
                            if model_rename else lines)
    if db_entries:
        n = t_db.append(db_entries)
        path = t_db.path
        w.plan.changes.append(FileChange(doc.mod.rel(path), "write", t_db.encode(),
                                         f"{n} battle model(s) added"))
    w.finish()
    return ip


def _model_sig(db_model, block) -> Optional[dict]:
    """What makes a battle model look the way it does, from a modeldb entry or
    a descr_model_battle block: meshes, skeletons, scale, and the texture
    file for each faction. None when there's nothing to read."""
    if db_model is not None:
        m = db_model
        return {"meshes": tuple(p.lower().replace("\\", "/") for p, _ in m.lods),
                "skeletons": tuple((x.kind.lower(), x.skeleton.lower(), x.skeleton2.lower()) for x in m.mounts),
                "scale": round(float(m.scale), 3),
                "textures": {t.faction.lower(): t.texture.lower().replace("\\", "/") for t in m.textures},
                "attachments": {t.faction.lower(): t.texture.lower().replace("\\", "/") for t in m.attachments}}
    if block is None:
        return None
    sig = {"meshes": [], "skeletons": [], "scale": 1.0, "textures": {}, "attachments": {}}
    for ln in block.lines():
        parts = strip_comment(ln).split(None, 1)
        if len(parts) < 2:
            continue
        key, val = parts[0].lower(), parts[1].strip().lower().replace("\\", "/")
        if key.startswith("model_"):
            sig["meshes"].append(val.split(",")[0].strip())
        elif key == "skeleton":
            sig["skeletons"].append(val)
        elif key == "scale":
            try:
                sig["scale"] = round(float(val.split()[0]), 3)
            except ValueError:
                pass
        elif key in ("texture", "model_tri"):
            fac, _, f = val.partition(",")
            sig["textures"][fac.strip()] = f.strip()
    sig["meshes"], sig["skeletons"] = tuple(sig["meshes"]), tuple(sig["skeletons"])
    return sig


def _sig_differs(ours: Optional[dict], theirs: Optional[dict]) -> str:
    """Why two models aren't the same one, or "" (also when either can't be
    read). A faction's texture only one side has isn't a difference."""
    if ours is None or theirs is None:
        return ""
    if ours["meshes"] != theirs["meshes"]:
        return "different meshes"
    if ours["skeletons"] != theirs["skeletons"]:
        return "different skeletons"
    if ours["scale"] != theirs["scale"]:
        return "a different scale"
    for kind in ("textures", "attachments"):
        clash = sorted(f for f in set(ours[kind]) & set(theirs[kind]) if ours[kind][f] != theirs[kind][f])
        if clash:
            return f"different {kind[:-1]}s for {', '.join(clash[:3])}"
    return ""


def _fresh_model_name(name: str, src_mod: str, taken: Set[str]) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", src_mod.lower()).strip("_")[:24] or "import"
    base = f"{name}_{slug}"
    new, n = base, 2
    while new.lower() in taken:
        new, n = f"{base}_{n}", n + 1
    return new


def _rename_lines(lines: List[str], keys: Set[str], names: Dict[str, str]) -> List[str]:
    """``lines`` with each model name in ``names`` (lower-case -> new) swapped
    where a line with one of ``keys`` names it; comments and spacing kept."""
    out = []
    for ln in lines:
        body, sep, comment = ln.partition(";")
        m = re.match(r"(\s*)(\S+)(\s+)(.*?)(\s*)$", body)
        if not m or m.group(2).lower() not in keys:
            out.append(ln)
            continue
        lead, key, gap, val, tail = m.groups()
        items = val.split(",")
        swap = lambda x: x.replace(x.strip(), names.get(x.strip().lower(), x.strip())) if x.strip() else x
        if key.lower() == "armour_ug_models":
            items = [swap(x) for x in items]
        elif key.lower() == "model":
            first = items[0].split()
            if first and first[0].lower() in names:
                items[0] = items[0].replace(first[0], names[first[0].lower()], 1)
        else:
            items[0] = swap(items[0])
        out.append(lead + key + gap + ",".join(items) + tail + sep + comment)
    return out


def _db_entry(db, model, rename: Dict[str, str], factions: Set[str], new_name: str = ""):
    """A modeldb entry ready to append: texture sets renamed by ``rename``
    and dropped for factions not here (``merc`` always stays; if nothing is
    left the first set becomes ``merc``). Verbatim when nothing changes."""
    import copy
    m = copy.deepcopy(model)
    dropped: List[str] = []
    changed = False
    for attr in ("textures", "attachments"):
        sets = getattr(m, attr)
        keep = []
        for t in sets:
            new = rename.get(t.faction.lower(), t.faction)
            if new != t.faction:
                changed = True
                t.faction = new
            if new.lower() == "merc" or not factions or new.lower() in factions:
                keep.append(t)
            else:
                dropped.append(t.faction)
                changed = True
        if sets and not keep:
            first = copy.deepcopy(sets[0])
            first.faction = "merc"
            keep = [first]
        setattr(m, attr, keep)
    from ..formats.modeldb import serialize
    if not changed and not model.padded and not new_name:
        return db.raw(model), [], m
    if new_name:
        m.name = new_name
    return serialize(m, m.name), sorted(set(dropped)), m


def _pictures(smd: ModData, dic: str):
    """(folder, faction folder, file name, Path or bytes) for each card and
    info picture of the unit ``dic`` the source mod has, loose or in its
    own packs."""
    want = (dic.lower(), dic.lower() + "_info")
    seen = set()
    for folder in ("ui/units", "ui/unit_info"):
        base = smd.data / folder
        if base.is_dir():
            for fac_dir in base.iterdir():
                if fac_dir.is_dir():
                    for f in fac_dir.iterdir():
                        stem = f.name.lower().split(".")[0].lstrip("#")
                        if stem in want:
                            seen.add(f"{folder}/{fac_dir.name}/{f.name}".lower())
                            yield folder, fac_dir.name, f.name, f
    packs = smd.own_packs
    if packs is None:
        return
    for key in packs.names():
        parts = key.split("/")
        if len(parts) != 5 or parts[0] != "data" or f"{parts[1]}/{parts[2]}" not in ("ui/units", "ui/unit_info"):
            continue
        stem = parts[4].split(".")[0].lstrip("#")
        rel = "/".join(parts[1:])
        if stem in want and rel not in seen:
            data = packs.read(rel)
            if data is not None:
                yield f"{parts[1]}/{parts[2]}", parts[3], parts[4], data


def _copy_model_file(w, ip, smd: ModData, tmd: ModData, rel: str, model: str) -> None:
    """One file a battle model names, from the source mod if this one lacks
    it. A .texture may be shipped as .dds; a sprite brings the files beside it
    that share its name (its texture pages)."""
    rel = rel.replace("\\", "/")
    if rel.lower().startswith("data/"):
        rel = rel[5:]
    if tmd.where(rel) is not None:          # here already, or the game's own (shared by every mod)
        return
    srcf = smd.source(rel)
    if srcf is None and rel.lower().endswith(".texture"):
        alt = smd.source(rel[:-8] + ".dds")
        if alt is not None:
            w.copy(alt, rel[:-8] + ".dds", f"file for model {model}")
            return
    if srcf is None:
        ip.warnings.append(f"{rel} (named by model {model}) is in neither mod, nor in the game's data or packs.")
        return
    w.copy(srcf, rel, f"file for model {model}")
    if rel.lower().endswith(".spr"):
        stem = rel.rsplit("/", 1)[-1][:-4].lower()
        folder = rel.rsplit("/", 1)[0] if "/" in rel else ""
        pages = []
        if isinstance(srcf, Path):
            pages = [(f.name, f) for f in srcf.parent.iterdir()
                     if f.is_file() and f != srcf and f.name.lower().startswith((stem + ".", stem + "_"))]
        elif smd.own_packs is not None:
            pre = f"data/{folder.lower()}/"
            for key in smd.own_packs.names():
                if key.startswith(pre) and "/" not in key[len(pre):]:
                    name = key[len(pre):]
                    if name != stem + ".spr" and name.startswith((stem + ".", stem + "_")):
                        data = smd.own_packs.read(key[5:])
                        if data is not None:
                            pages.append((name, data))
        for name, f in pages:
            w.copy(f, f"{folder}/{name}" if folder else name, f"sprite page for model {model}")


def _model_textures(lines: List[str], rename: Dict[str, str], factions: Set[str]):
    """A model block with each ``texture <faction>, <file>`` line renamed by
    ``rename`` and dropped when the faction doesn't exist here (``merc``
    always stays). If that leaves no texture at all, the first becomes the
    ``merc`` one, so the model still draws."""
    out, dropped, first_tex = [], [], None
    for ln in lines:
        m = re.match(r"^(\s*texture\s+)([^,\s]+)(\s*,.*)$", ln)
        if not m:
            out.append(ln)
            continue
        fac = m.group(2)
        new = rename.get(fac.lower(), fac)
        if first_tex is None:
            first_tex = (len(out), m.group(1) + "merc" + m.group(3))
        if new.lower() == "merc" or not factions or new.lower() in factions:
            out.append(m.group(1) + new + m.group(3))
        else:
            dropped.append(fac)
    if first_tex and not any(re.match(r"^\s*texture\s", l) for l in out):
        out.insert(first_tex[0], first_tex[1])
    return out, dropped


# ---------------------------------------------------------------------------
# factions

def source_factions(src) -> List[str]:
    md = ModData(_data_of(src))
    if not md.has("factions"):
        raise StudioError("That mod has no descr_sm_factions.txt.")
    return md.names_of("factions")


def plan_faction(doc: MapDoc, src, faction: str, new_id: str = "") -> ImportPlan:
    sdata = _data_of(src)
    smd, tmd = ModData(sdata), ModData(doc.mod.data)
    sf = smd.file("factions")
    b = sf.get(faction) if sf else None
    if b is None:
        raise StudioError(f"That mod has no faction {faction}.")
    new_id = (new_id or faction).strip()
    if not re.fullmatch(r"[A-Za-z0-9_]+", new_id):
        raise StudioError("A faction's name is one word: letters, digits and _.")
    w = _Writer(doc, f"import faction {new_id} from {Path(src).name}")
    ip = ImportPlan(w.plan)
    tf = w.blocks(tmd.path("factions"), ModData.FILES["factions"][1])
    if tf.get(new_id):
        raise StudioError(f"This mod already has a faction {new_id}; choose another name.")
    lines = list(b.lines())
    lines[0] = re.sub(r"^(\s*faction\s+)[^\s,]+", lambda m: m.group(1) + new_id, lines[0])
    tf.append_block(lines)
    ip.notes.append(f"Faction {new_id} added to descr_sm_factions.txt" +
                    (f" (from {faction})." if new_id != faction else "."))
    # files the block names
    for ln in lines:
        for rel in _PATH.findall(ln):
            rel = rel.replace("\\", "/")
            if rel.lower().startswith("data/"):
                rel = rel[5:]
            srcf = smd.source(rel) if tmd.where(rel) is None else None
            if srcf is not None:
                w.copy(srcf, rel, f"named by faction {new_id}")
    # culture and religion must exist here
    cult = b.value("culture")
    if cult and tmd.has("cultures") and cult.split()[0].lower() not in {c.lower() for c in tmd.names_of("cultures")}:
        ip.warnings.append(f"Its culture {cult.split()[0]} isn't in this mod's descr_cultures.txt; add it or "
                           f"change the faction's culture.")
    rel_ = b.value("religion")
    if rel_ and tmd.religions() and rel_.split()[0].lower() not in {r.lower() for r in tmd.religions()}:
        ip.warnings.append(f"Its religion {rel_.split()[0]} isn't in this mod's descr_religions.txt.")
    # names
    sn = smd.file("names")
    nb = sn.get(faction) if sn else None
    if nb is not None and tmd.has("names"):
        tn = w.blocks(tmd.path("names"), ModData.FILES["names"][1])
        if tn.get(new_id) is None:
            nl = list(nb.lines())
            nl[0] = re.sub(r"(faction:\s*)\S+", lambda m: m.group(1) + new_id, nl[0])
            tn.append_block(nl)
            ip.notes.append("Its character names added to descr_names.txt.")
    elif nb is None:
        ip.warnings.append("That mod's descr_names.txt has no names for it; add a block or its characters "
                           "will have none.")
    # sound accent: join the same accent here, if this mod has it
    sa = smd.file("accents")
    if sa is not None and tmd.has("accents"):
        accent = None
        for ab in sa.blocks:
            for _, v in ab.values("factions"):
                if faction.lower() in [x.strip().lower() for x in v.split(",")]:
                    accent = ab.name
        ta = w.blocks(tmd.path("accents"), ModData.FILES["accents"][1])
        tb = ta.get(accent) if accent else None
        if tb is not None:
            got = tb.values("factions")
            if got:
                i, v = got[0]
                doc_ = ta.doc
                doc_.set(i, doc_.lines[i].rstrip() + f", {new_id}")
                ta.index()
            ip.notes.append(f"Added to the sound accent {accent}.")
        else:
            ip.warnings.append(f"Its sound accent{' ' + accent if accent else ''} isn't in this mod; give it "
                               f"one in descr_sounds_accents.txt.")
    # strings in expanded.txt
    s_exp = read_strings(smd.text_dir() / "expanded.txt")
    up_old, up_new = faction.upper(), new_id.upper()
    keys = [k for k in s_exp if k == up_old or k.startswith(up_old + "_") or k.startswith("EMT_" + up_old)]
    if keys:
        t_exp_path = tmd.text_dir() / "expanded.txt"
        t_exp = read_strings(t_exp_path)
        lines_out = []
        for k in keys:
            nk = k.replace(up_old, up_new, 1)
            if nk not in t_exp:
                lines_out += _strings_lines({nk: s_exp[k]}, [nk])
        if lines_out:
            w.text(t_exp_path, utf16_new=True).append(lines_out)
            ip.notes.append(f"{len(lines_out)} string line(s) added to expanded.txt.")
    # max_factions
    mx = tmd.max_factions()
    n = len(tmd.names_of("factions")) + 1
    if mx is not None and n > mx:
        p = doc.mod.data / "descr_ex.txt"
        ex = w.text(p)
        for i, ln in enumerate(ex.lines):
            if strip_comment(ln).split()[:1] == ["max_factions"]:
                ex.set(i, re.sub(r"(max_factions\s+)\d+", lambda m: m.group(1) + str(n), ln))
        ip.notes.append(f"max_factions in descr_ex.txt raised to {n}.")
    ip.warnings.append(f"Still to do by hand: banners and battle-model textures for {new_id}, and its "
                       f"place in a campaign (Campaign tab: add the faction).")
    w.finish()
    return ip


# ---------------------------------------------------------------------------
# unit card folders

def plan_card_folders(doc: MapDoc, pairs: Dict[str, Dict[str, str]], fill_any: bool = False) -> ImportPlan:
    """Copy unit cards and info pictures into the folders factions need,
    from the folders chosen for them (``pairs[kind][faction] = folder``)."""
    from ..game import cards
    md = ModData(doc.mod.data)
    w = _Writer(doc, "unit card folders")
    ip = ImportPlan(w.plan)
    copies = cards.copy_plan(md, pairs, fill_any)
    per: Dict[str, int] = {}
    for src, rel in copies:
        if w.copy(src, rel, f"copied from {src.parent.name}"):
            fac = rel.split("/")[2]
            per[fac] = per.get(fac, 0) + 1
    for fac, n in sorted(per.items()):
        ip.notes.append(f"{fac}: {n} picture(s).")
    found, _ = cards.survey(md)
    chosen = {f for k in pairs.values() for f in k}
    for fc in found:
        if fc.faction in chosen:
            have = sum(1 for _, rel in copies if rel.split("/")[2] == fc.faction and rel.startswith("ui/units/"))
            short = len(fc.missing.get("card", [])) - have
            if short > 0:
                ip.warnings.append(f"{fc.faction} will still lack {short} card(s); no folder has them.")
    w.finish()
    return ip
