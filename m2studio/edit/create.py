"""Creating new units, buildings, ancillaries and traits, and variants of
existing ones for chosen factions, cultures or religions, built from assets
the mod (or the game) already has.

A **target** says who the new entry is for: everyone, some factions, some
cultures, or some religions. Medieval II has no "religion" owner, so a
religion becomes the factions whose descr_sm_factions entry has it; a
culture can be named directly where the game takes one (a unit's ownership,
a building's ``requires factions { }``, ``ExcludeCultures``).

What gets built, and from what:

- a **unit**: from scratch or as a copy of a unit, owned by the target, with
  a battle model chosen from the modeldb, optionally a look for the target
  factions taken from any model's texture set (the texture set is added to
  the model, so the men wear it), a card and an info picture chosen from any
  in the mod or the game (copied into each target faction's folder), its
  text, and recruitment at chosen building levels for the target;
- a **building**: from scratch or as a copy of a building, with its levels
  renamed, its requirements set to the target, its text copied, and each
  level's picture (and construction picture) for the target cultures, copied
  from the base building's or from a picture you choose;
- an **ancillary** or a **trait**: from scratch or as a copy, its picture
  (ancillaries) chosen from any ancillary picture, kept from cultures
  outside the target (``ExcludeCultures``) and given by a trigger per target
  faction (``FactionType``), with its text.

Everything comes back as one :class:`SavePlan` to review.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
import re
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from ..formats.modeldb import ModelDbError, TextureSet
from ..game.moddata import ModData
from .dataedit import DataSession, Pool, join_line, split_line
from .mapdoc import MapDoc, StudioError
from .save import FileChange, SavePlan

KINDS = ("everyone", "factions", "cultures", "religions")


@dataclass
class Target:
    kind: str = "everyone"
    names: List[str] = field(default_factory=list)

    def describe(self) -> str:
        return "everyone" if self.kind == "everyone" else f"{self.kind} {', '.join(self.names)}"


def resolve(md: ModData, target: Target) -> Tuple[List[str], List[str], List[str]]:
    """(owners, factions, cultures) for a target. ``owners`` is what goes in
    an ownership line or a ``factions { }`` list."""
    info = md.faction_info()
    cultures_all = md.names_of("cultures") or sorted({c for c, _ in info.values() if c})
    if target.kind == "everyone":
        return ["all"], [f for f in info if f != "slave"], list(cultures_all)
    names = [n for n in target.names if n]
    if not names:
        raise StudioError(f"Choose at least one of the {target.kind}.")
    low = {n.lower() for n in names}
    if target.kind == "factions":
        missing = [n for n in names if n.lower() not in {f.lower() for f in info}]
        if missing and info:
            raise StudioError(f"No faction {', '.join(missing)} in descr_sm_factions.txt.")
        facs = [f for f in info if f.lower() in low] or names
        cults = sorted({info[f][0] for f in facs if f in info and info[f][0]})
        return facs, facs, cults
    if target.kind == "cultures":
        facs = [f for f, (c, _) in info.items() if c.lower() in low]
        return names, facs, names
    if target.kind == "religions":
        facs = [f for f, (_, r) in info.items() if r.lower() in low]
        if not facs:
            raise StudioError(f"No faction follows {', '.join(names)}.")
        cults = sorted({info[f][0] for f in facs if info[f][0]})
        return facs, facs, cults
    raise StudioError(f"Unknown target {target.kind}.")


# -- the assets that can be chosen -----------------------------------------------
class Assets:
    """What the mod (and the game under it) has to build from."""

    def __init__(self, md: ModData):
        self.md = md
        self._lists: Dict[str, Dict[str, str]] = {}

    def _files(self, folder: str) -> Dict[str, str]:
        if folder not in self._lists:
            self._lists[folder] = self.md.list_files(folder)
        return self._lists[folder]

    @staticmethod
    def _is_picture(rel: str) -> bool:
        return rel.endswith((".tga", ".tga.dds", ".dds"))

    def unit_cards(self) -> List[Tuple[str, str]]:
        """(path, where) of every unit card: ui/units/<faction>/#<unit>.tga."""
        return sorted((r, w) for r, w in self._files("ui/units").items()
                      if self._is_picture(r) and r.rsplit("/", 1)[-1].startswith("#"))

    def info_pictures(self) -> List[Tuple[str, str]]:
        return sorted((r, w) for r, w in self._files("ui/unit_info").items()
                      if self._is_picture(r) and "_info" in r.rsplit("/", 1)[-1])

    def ancillary_pictures(self) -> List[Tuple[str, str]]:
        return sorted((r, w) for r, w in self._files("ui/ancillaries").items() if self._is_picture(r))

    def building_pictures(self) -> List[Tuple[str, str]]:
        out = []
        for c in self.md.names_of("cultures"):
            for r, w in self._files(f"ui/{c.lower()}/buildings").items():
                if self._is_picture(r) and "/construction/" not in r and "_constructed." not in r:
                    out.append((r, w))
        return sorted(out)

    def models(self) -> List[str]:
        db = self.md.modeldb()
        return [m.name for m in db.models] if db is not None else sorted(self.md.model_names()[0])

    def texture_sets(self) -> List[Tuple[str, str]]:
        """(model, faction) of every texture set in the modeldb - a look that
        can be given to other factions."""
        db = self.md.modeldb()
        if db is None:
            return []
        return [(m.name, t.faction) for m in db.models for t in m.textures]

    def read(self, rel: str) -> Optional[bytes]:
        return self.md.read_any(rel)


def _picture_suffix(rel: str) -> str:
    name = rel.rsplit("/", 1)[-1]
    return ".tga.dds" if name.endswith(".tga.dds") else ("." + name.split(".", 1)[1] if "." in name else ".tga")


class _Build:
    """Sessions and copies for one plan."""

    def __init__(self, doc: MapDoc, label: str):
        self.doc = doc
        self.md = ModData(doc.mod.data)
        self.sessions: Dict[str, DataSession] = {}
        self.files: Dict[str, Tuple[bytes, str]] = {}
        self.extra: List[FileChange] = []
        self.notes: List[str] = []
        self.warnings: List[str] = []
        self.label = label

    def session(self, kind: str) -> DataSession:
        if kind not in self.sessions:
            self.sessions[kind] = DataSession(self.doc, kind)
        return self.sessions[kind]

    def copy_asset(self, src: str, dst: str, why: str) -> bool:
        """Copy the picture ``src`` (anywhere the game can see) to ``dst`` in
        the mod, unless the mod already has ``dst``."""
        if dst.lower() in {k.lower() for k in self.files} or self.md.where(dst) == "mod":
            return False
        data = self.md.read_any(src)
        if data is None:
            self.warnings.append(f"{src} couldn't be read, so {dst} wasn't made.")
            return False
        self.files[dst] = (data, why)
        return True

    def plan(self) -> SavePlan:
        p = SavePlan(self.doc.mod.root, self.label)
        for s in self.sessions.values():
            p.changes += s.plan().changes
        p.changes += self.extra
        for rel, (data, why) in self.files.items():
            p.changes.append(FileChange(f"data/{rel}", "create", data, why))
        return p


@dataclass
class Result:
    plan: SavePlan
    notes: List[str]
    warnings: List[str]
    name: str


# -- units -----------------------------------------------------------------------
@dataclass
class UnitSpec:
    name: str
    target: Target = field(default_factory=Target)
    base: Optional[str] = None                   # a unit to copy
    model: Optional[str] = None                  # its battle model (default: the base's)
    look: Optional[Tuple[str, str]] = None       # (model, faction): a texture set for the target's factions
    card: Optional[str] = None                   # a card picture to use (path under data)
    info: Optional[str] = None                   # an info picture
    recruit: List[Tuple[str, str]] = field(default_factory=list)   # (building, level)
    pool: Tuple[str, str, str, str] = ("1", "0.5", "4", "0")
    title: str = ""
    description: str = ""
    short: str = ""


def plan_unit(doc: MapDoc, spec: UnitSpec) -> Result:
    b = _Build(doc, f"new unit {spec.name}")
    owners, factions, _cults = resolve(b.md, spec.target)
    us = b.session("units")
    if spec.base:
        us.block(spec.base)
        name = us.duplicate(spec.base, spec.name)
        b.notes.append(f"{name}: a copy of {spec.base}, for {spec.target.describe()}.")
    else:
        name = us.new_entry(spec.name)
        b.notes.append(f"{name}: a new unit for {spec.target.describe()}.")
    lines = {ln.key: ln for ln in us.lines(name)}
    # owners, and the custom battle eras
    if "ownership" in lines:
        us.set_value(name, lines["ownership"].at, ", ".join(owners))
    else:
        us.add_line(name, "ownership", ", ".join(owners))
    for ln in [x for x in us.lines(name) if x.key == "era"]:
        era = ln.value.split()[0] if ln.value.split() else "0"
        if factions and spec.target.kind != "everyone":
            us.set_value(name, ln.at, f"{era} {', '.join(factions)}")
    # the battle model
    sold = next((x for x in us.lines(name) if x.key == "soldier"), None)
    old_model = sold.value.split(",")[0].strip() if sold else ""
    model = spec.model or old_model
    if spec.model and sold and spec.model != old_model:
        rest = sold.value.split(",", 1)[1] if "," in sold.value else " 60, 0, 1"
        us.set_value(name, sold.at, f"{spec.model},{rest}")
        for ln in [x for x in us.lines(name) if x.key == "armour_ug_models"]:
            parts = [p.strip() for p in ln.value.split(",")]
            parts = [spec.model if p.lower() == old_model.lower() else p for p in parts]
            us.set_value(name, ln.at, ", ".join(parts))
        b.notes.append(f"{name} uses the battle model {spec.model}.")
    known, where = b.md.model_names()
    if known and model and model.lower() not in known:
        b.warnings.append(f"The battle model {model} isn't in {where}.")
    # a look for the target factions, on the model itself
    if spec.look and model:
        _give_look(b, model, spec.look, factions if spec.target.kind != "everyone" else ["merc"])
    # pictures
    dic = (us.value(name, "dictionary") or re.sub(r"\W+", "_", name)).split()[0]
    folders = factions if spec.target.kind != "everyone" else []
    card_dirs = [("ui/units", f) for f in folders] or [("ui/units", "mercs")]
    info_dirs = [("ui/unit_info", f) for f in folders] or [("ui/unit_info", "merc")]
    if spec.card:
        n = sum(b.copy_asset(spec.card, f"{d}/{f}/#{dic}{_picture_suffix(spec.card)}", f"card for {name}")
                for d, f in card_dirs)
        b.notes.append(f"Card: {spec.card.rsplit('/', 1)[-1]} copied for {n} faction folder(s).")
    if spec.info:
        n = sum(b.copy_asset(spec.info, f"{d}/{f}/{dic}_info{_picture_suffix(spec.info)}", f"info picture for {name}")
                for d, f in info_dirs)
        b.notes.append(f"Info picture: {spec.info.rsplit('/', 1)[-1]} copied for {n} faction folder(s).")
    # text
    for key, value in ((dic, spec.title), (dic + "_descr", spec.description), (dic + "_descr_short", spec.short)):
        if value:
            us.set_string(key, value)
        elif us.string(key) is None:
            us.set_string(key, name if key == dic else f"{name}.")
    # recruitment
    if spec.recruit:
        bs = b.session("buildings")
        req = "" if owners == ["all"] else "requires factions { " + ", ".join(owners) + ", }"
        for building, level in spec.recruit:
            bname = building if building.startswith("building ") else f"building {building}"
            bs.add_pool(bname, level, Pool(0, name, *spec.pool, req))
        b.notes.append(f"Recruited at {', '.join(lv for _, lv in spec.recruit)}.")
    return Result(b.plan(), b.notes, b.warnings, name)


def _give_look(b: _Build, model: str, look: Tuple[str, str], factions: Sequence[str]) -> None:
    db = b.md.modeldb()
    if db is None:
        b.warnings.append("A look can only be given in a battle_models.modeldb; this mod has none it can read.")
        return
    m = db.get(model)
    src_m = db.get(look[0])
    if m is None or src_m is None:
        b.warnings.append(f"The model {model if m is None else look[0]} isn't in the modeldb.")
        return
    src = next((t for t in src_m.textures if t.faction.lower() == look[1].lower()), None)
    if src is None:
        b.warnings.append(f"{look[0]} has no texture set for {look[1]}.")
        return
    src_att = next((t for t in src_m.attachments if t.faction.lower() == look[1].lower()), None)
    new = copy.deepcopy(m)
    added = []
    for f in factions:
        if any(t.faction.lower() == f.lower() for t in new.textures):
            continue
        new.textures.append(TextureSet(f, src.texture, src.normal, src.sprite))
        if src_att is not None and not any(t.faction.lower() == f.lower() for t in new.attachments):
            new.attachments.append(TextureSet(f, src_att.texture, src_att.normal, src_att.sprite))
        added.append(f)
    if not added:
        b.notes.append(f"{model} already has a look for {', '.join(factions)}; left as it is.")
        return
    try:
        db.replace(m, new)
    except ModelDbError as exc:
        b.warnings.append(str(exc))
        return
    b.extra.append(FileChange(b.doc.mod.rel(db.path), "write", db.encode(),
                              f"{model}: {look[0]}'s {look[1]} look for {', '.join(added)}"))
    b.notes.append(f"{model} now dresses {', '.join(added)} as {look[0]} does {look[1]}.")
    for rel in (src.texture, src.normal, src.sprite):
        if rel and b.md.where(rel) is None:
            b.warnings.append(f"{rel} (part of that look) is in neither the mod nor the game.")


# -- buildings -------------------------------------------------------------------
@dataclass
class BuildingSpec:
    name: str
    target: Target = field(default_factory=Target)
    base: Optional[str] = None                    # a building to copy (its short name)
    suffix: str = ""                              # added to each copied level's name
    picture: Optional[str] = None                 # one picture for every level, else the base's own
    titles: Dict[str, str] = field(default_factory=dict)   # new level name -> its name in game


_QUOTED = re.compile(r'"[^"]*"')


def _rename_words(line: str, names: Dict[str, str]) -> str:
    """``line`` with each whole word in ``names`` replaced, outside quotes and comments."""
    body, sep, comment = line.partition(";")
    out, pos = [], 0
    rx = re.compile(r"(?<![\w-])(" + "|".join(re.escape(k) for k in sorted(names, key=len, reverse=True))
                    + r")(?![\w-])")
    for m in _QUOTED.finditer(body):
        out.append(rx.sub(lambda x: names[x.group(1)], body[pos:m.start()]))
        out.append(m.group(0))
        pos = m.end()
    out.append(rx.sub(lambda x: names[x.group(1)], body[pos:]))
    return "".join(out) + sep + comment


def _set_requires(line: str, owners: Sequence[str]) -> str:
    body, sep, comment = line.partition(";")
    group = "factions { " + ", ".join(owners) + ", }"
    if re.search(r"factions\s*\{[^}]*\}", body):
        body = re.sub(r"factions\s*\{[^}]*\}", group, body)
    return body + sep + comment


def plan_building(doc: MapDoc, spec: BuildingSpec) -> Result:
    b = _Build(doc, f"new building {spec.name}")
    owners, _factions, cultures = resolve(b.md, spec.target)
    bs = b.session("buildings")
    short = spec.name.strip()
    new_name = f"building {short}"
    if spec.base:
        base = spec.base if spec.base.startswith("building ") else f"building {spec.base}"
        old_levels = bs.level_names(base)
        suffix = spec.suffix or short
        renames = {lv: f"{lv}_{suffix}" for lv in old_levels}
        lines = list(bs.block(base).lines())
        lines[0] = re.sub(r"^(\s*building\s+)\S+", lambda m: m.group(1) + short, lines[0])
        new_lines = []
        for ln in lines:
            ln = _rename_words(ln, renames) if renames else ln
            if owners != ["all"] or "factions" in ln:
                ln = _set_requires(ln, owners)
            new_lines.append(ln)
        bs.add_entry(new_lines, after=base)
        b.notes.append(f"{new_name}: a copy of {base} for {spec.target.describe()}, levels "
                       f"{', '.join(renames.values())}.")
        # level headers without any factions list get one
        for lv in bs.levels(new_name):
            raw = bs.text.lines[lv.header]
            if owners != ["all"] and "factions" not in raw.split(";")[0]:
                body, sep, comment = raw.partition(";")
                if "requires" in body:
                    body = body.replace("requires", f"requires factions {{ {', '.join(owners)}, }} and", 1)
                else:
                    body = body.rstrip() + f" requires factions {{ {', '.join(owners)}, }} "
                bs.text.set(lv.header, body + sep + comment)
        bs._changed()
        # text: each level's own keys and its culture variants
        for old, new in renames.items():
            for suf in ("", "_desc", "_desc_short"):
                v = bs.string(old + suf)
                if v is not None and bs.string(new + suf) is None:
                    bs.set_string(new + suf, v)
                for c in cultures:
                    vc = bs.string(f"{old}_{c}{suf}")
                    if vc is not None and bs.string(f"{new}_{c}{suf}") is None:
                        bs.set_string(f"{new}_{c}{suf}", vc)
        pairs = list(renames.items())
    else:
        new = bs.new_entry(short)
        assert new == new_name
        lv = bs.levels(new_name)[0]
        raw = bs.text.lines[lv.header]
        bs.text.set(lv.header, _set_requires(raw, owners))
        bs._changed()
        for suf, v in (("", short.replace("_", " ").title()), ("_desc", "A new building."), ("_desc_short", "")):
            if bs.string(lv.name + suf) is None:
                bs.set_string(lv.name + suf, v or short)
        pairs = [(None, lv.name)]
        b.notes.append(f"{new_name}: a new building for {spec.target.describe()}, level {lv.name}.")
    for new_lv, title in spec.titles.items():
        bs.set_string(new_lv, title)
    # pictures, for each culture that can build it
    made = 0
    for old, new in pairs:
        for c in cultures:
            c = c.lower()
            for tail in ("", "_constructed"):
                dst = f"ui/{c}/buildings/#{c}_{new}{tail}.tga"
                src = None
                if spec.picture:
                    src = spec.picture if not tail else re.sub(r"(\.tga(\.dds)?)$", r"_constructed\1", spec.picture)
                elif old is not None:
                    src = f"ui/{c}/buildings/#{c}_{old}{tail}.tga"
                    if b.md.where(src) is None:              # another culture's picture of it
                        for c2 in b.md.names_of("cultures"):
                            alt = f"ui/{c2.lower()}/buildings/#{c2.lower()}_{old}{tail}.tga"
                            if b.md.where(alt) is not None:
                                src = alt
                                break
                if src and b.md.where(src) is not None:
                    made += b.copy_asset(src, dst, f"picture of {new} for {c}")
    if made:
        b.notes.append(f"{made} building picture(s) copied for {', '.join(cultures)}.")
    elif cultures:
        b.warnings.append("No building pictures were found to copy; the game shows a blank picture.")
    return Result(b.plan(), b.notes, b.warnings, new_name)


# -- ancillaries and traits -------------------------------------------------------
@dataclass
class CharacterSpec:
    kind: str                                     # "ancillaries" or "traits"
    name: str
    target: Target = field(default_factory=Target)
    base: Optional[str] = None                    # an entry to copy (short name)
    picture: Optional[str] = None                 # ancillaries: ui/ancillaries/<file>
    type: str = ""                                # ancillaries: Type
    characters: str = ""                          # traits: Characters
    effects: List[Tuple[str, str]] = field(default_factory=list)
    event: str = "CharacterTurnEnd"               # the trigger's WhenToTest
    condition: str = ""                           # more of the trigger's condition
    chance: str = "10"
    title: str = ""
    description: str = ""
    effects_text: str = ""


def plan_character(doc: MapDoc, spec: CharacterSpec) -> Result:
    if spec.kind not in ("ancillaries", "traits"):
        raise StudioError("That isn't an ancillary or a trait.")
    word = "Ancillary" if spec.kind == "ancillaries" else "Trait"
    b = _Build(doc, f"new {word.lower()} {spec.name}")
    owners, factions, cultures = resolve(b.md, spec.target)
    s = b.session(spec.kind)
    if spec.base:
        name = s.duplicate(f"{word} {spec.base}", spec.name)
        if word == "Trait":
            _own_levels(s, name, f"{word} {spec.base}")
    else:
        name = s.new_entry(spec.name, word)
    short = s.short(name)
    b.notes.append(f"{name} for {spec.target.describe()}" + (f" (a copy of {spec.base})." if spec.base else "."))

    def put(key: str, value: str) -> None:
        ln = next((x for x in s.lines(name) if x.key == key), None)
        if ln is None:
            s.add_line(name, key, value)
        else:
            s.set_value(name, ln.at, value)

    if word == "Ancillary":
        if spec.type:
            put("Type", spec.type)
        if spec.picture:
            fname = spec.picture.rsplit("/", 1)[-1]
            put("Image", fname)
            if b.md.where(f"ui/ancillaries/{fname}") is None:
                b.copy_asset(spec.picture, f"ui/ancillaries/{fname}", f"picture for {short}")
    elif spec.characters:
        put("Characters", spec.characters)
    # cultures that may not have it
    all_cults = b.md.names_of("cultures")
    excl = [c for c in all_cults if c.lower() not in {x.lower() for x in cultures}]
    old = next((x for x in s.lines(name) if x.key == "ExcludeCultures"), None)
    if spec.target.kind != "everyone" and excl:
        put("ExcludeCultures", ", ".join(excl))
    elif old is not None and spec.target.kind == "everyone":
        s.remove_line(name, old.at)
    # effects
    if spec.effects:
        last_level = max([x.at for x in s.lines(name) if x.key == "Level"], default=-1)
        for ln in [x for x in s.lines(name) if x.key == "Effect"][::-1]:
            if word == "Ancillary" or ln.at > last_level:
                s.remove_line(name, ln.at)
        for eff, val in spec.effects:
            s.add_line(name, "Effect", f"{eff}  {val}")
    # text
    keys = s.string_keys(name)[0]
    if word == "Ancillary":
        title_key = short
        desc_key = (s.value(name, "Description") or f"{short}_desc").split()[0]
        eff_key = (s.value(name, "EffectsDescription") or f"{short}_effects_desc").split()[0]
    else:
        lv = next((x.value.split()[0] for x in s.lines(name) if x.key == "Level" and x.value), short)
        title_key = lv
        desc_key = (s.value(name, "Description") or f"{lv}_desc").split()[0]
        eff_key = (s.value(name, "EffectsDescription") or f"{lv}_effects_desc").split()[0]
    for key, value, default in ((title_key, spec.title, short.replace("_", " ")),
                                (desc_key, spec.description, "..."), (eff_key, spec.effects_text, "")):
        if value:
            s.set_string(key, value)
        elif s.string(key) is None:
            s.set_string(key, default)
    for k in keys:
        if s.string(k) is None:
            s.set_string(k, k)
    # how it's given: a trigger per target faction (or one for everyone)
    give = (f"AcquireAncillary {short} chance  {spec.chance}" if word == "Ancillary"
            else f"Affects {short}  1  Chance  {spec.chance}")
    who = factions if spec.target.kind in ("factions", "religions") else [None]
    made = []
    for f in who:
        tname = f"{short}_{f}" if f else f"{short}_given"
        conds = ([f"FactionType {f}"] if f else []) + ([spec.condition] if spec.condition else [])
        lines = [f"Trigger {tname}", f"    WhenToTest {spec.event}", ""]
        if conds:
            lines.append(f"    Condition {conds[0]}")
            lines += [f"          and {c}" for c in conds[1:]]
            lines.append("")
        lines.append(f"    {give}")
        if s.blocks.get(f"Trigger {tname}") is None:
            s.add_entry(lines)
            made.append(tname)
    if made:
        b.notes.append(f"Given by {len(made)} trigger(s) on {spec.event}: {', '.join(made[:6])}"
                       f"{'...' if len(made) > 6 else ''}.")
    return Result(b.plan(), b.notes, b.warnings, name)


def _own_levels(s: DataSession, name: str, base: str) -> None:
    """A copied trait gets its own level names and text keys (a level's name
    is its title's key), with the base's text copied across."""
    short = s.short(name)
    old_levels = [x.value.split()[0] for x in s.lines(name) if x.key == "Level" and x.value]
    if not old_levels:
        return
    renames = {lv: f"{lv}_{short}" for lv in old_levels}
    for ln in s.lines(name):
        if ln.key not in ("Level", "Description", "EffectsDescription", "Epithet", "GainMessage", "LoseMessage"):
            continue
        v = ln.value.split()[0] if ln.value else ""
        new = None
        for old in sorted(renames, key=len, reverse=True):
            if v == old or v.startswith(old + "_"):
                new = renames[old] + v[len(old):]
                break
        if new is None:
            continue
        rest = ln.value[len(v):]
        s.set_value(name, ln.at, new + rest)
        text = s.string(v)
        if text is not None and s.string(new) is None:
            s.set_string(new, text)
