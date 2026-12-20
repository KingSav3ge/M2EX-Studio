"""New factions and changes to existing ones.

A new faction is made from a template (a faction of this mod) - every data
file that keys something by faction name gets the new faction too, so it
looks, sounds and plays like the template until you change it:

- descr_sm_factions.txt: the template's block under the new name (before
  slave, which the game wants last), with its culture, religion and colours
  set; a loading-screen logo only the template uses is copied under the new
  name;
- descr_names.txt: the template's name lists (a character named from no
  list crashes the game);
- export_descr_unit.txt: the new faction beside the template in every
  ownership and era line; export_descr_buildings.txt: beside it in every
  ``factions { }`` requirement;
- the battle models (modeldb) and campaign map models (descr_model_strat):
  the template's texture sets copied for the new faction (without them its
  men stand as bare skeletons);
- unit cards and info pictures: the template's folders copied;
- descr_sounds_accents.txt and descr_sounds_music_types.txt: added beside
  the template; descr_banners_new.xml: the template's one-line entries copied;
- traits and ancillaries: triggers that test ``FactionType <template>``
  copied for the new faction;
- text: its name and every ``EMT_<FACTION>_...`` line of expanded.txt (the
  template's names swapped for the new ones), and the campaign screen's
  title and description;
- the campaign: descr_win_conditions.txt, and in descr_strat.txt its place in
  the faction lists, its section (AI, treasury), its capital taken from its
  owner, a leader and heir, and its diplomacy (neutral or the template's).

The files go into one plan to review; the descr_strat part is then made in
the open campaign as one undo step (saved with Review and save).

Editing a faction changes its descr_sm_factions entry, its name, its
campaign description and its victory conditions.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from ..formats.text import TextDoc, strip_comment
from ..game import strat as S
from ..game.moddata import BlockFile, ModData, read_strings
from .mapdoc import MapDoc, StudioError
from .save import FileChange, SavePlan, add_twins

NAME = re.compile(r"[a-z][a-z0-9_]*")


def _word(name: str) -> re.Pattern:
    return re.compile(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])", re.IGNORECASE)


@dataclass
class NewFaction:
    name: str                                   # internal name, lower case
    template: str                               # a faction of this mod
    display: str = ""                           # "Brittany"
    full: str = ""                              # "Duchy of Brittany"
    culture: str = ""
    religion: str = ""
    primary: Optional[Tuple[int, int, int]] = None
    secondary: Optional[Tuple[int, int, int]] = None
    ai: str = ""                                # descr_strat AI line; empty: the template's
    denari: Optional[int] = None
    roster: str = "playable"                    # playable / unlockable / nonplayable / ""
    capital: str = ""                           # a region taken from its owner
    leader: Tuple[str, str, int] = ("", "", 40)     # first name, surname, age
    heir: Tuple[str, str, int] = ("", "", 22)
    diplomacy: str = "neutral"                  # neutral / template
    title: str = ""                             # campaign screen
    description: str = ""
    hold: List[str] = field(default_factory=list)   # victory: regions to hold
    take: Optional[int] = None
    short_take: Optional[int] = None
    leader_title: str = ""                      # "Duke of Brittany"
    heir_title: str = ""                        # "Heir to the Duchy"


@dataclass
class Result:
    plan: SavePlan
    notes: List[str]
    warnings: List[str]
    campaign: Optional[Callable[[MapDoc], List[str]]] = None   # the descr_strat part, run after the save


class _Files:
    """Text files read once, changed in memory, written as one plan."""

    def __init__(self, doc: MapDoc, label: str):
        self.doc = doc
        self.md = ModData(doc.mod.data)
        self.docs: Dict[Path, TextDoc] = {}
        self.orig: Dict[Path, bytes] = {}
        self.new_files: Dict[str, Tuple[bytes, str]] = {}
        self.plan = SavePlan(doc.mod.root, label)
        self.notes: List[str] = []
        self.warnings: List[str] = []

    def text(self, path: Path, utf16_new: bool = False) -> Optional[TextDoc]:
        if path not in self.docs:
            if path.is_file():
                d = TextDoc.read(path)
                self.orig[path] = d.encode()
            elif utf16_new:
                d = TextDoc.new(["¬ Written by M2EX Studio"], utf16=True)
                self.orig[path] = b""
            else:
                return None
            self.docs[path] = d
        return self.docs[path]

    def data(self, rel: str) -> Path:
        return self.doc.mod.data / rel

    def copy(self, src: str, dst: str, why: str) -> bool:
        if dst.lower() in {k.lower() for k in self.new_files} or self.md.where(dst) == "mod":
            return False
        b = self.md.read_any(src)
        if b is None:
            return False
        self.new_files[dst] = (b, why)
        return True

    def extra(self, change: FileChange) -> None:
        self.plan.changes.append(change)

    def finish(self) -> SavePlan:
        for path, d in self.docs.items():
            data = d.encode()
            if data != self.orig[path]:
                self.plan.changes.append(FileChange(self.doc.mod.rel(path), "write" if self.orig[path] else "create",
                                                    data, "the new faction"))
        for rel, (b, why) in sorted(self.new_files.items()):
            self.plan.changes.append(FileChange(f"data/{rel}", "create", b, why))
        add_twins(self.plan, self.doc.mod.root)
        return self.plan


# -- small text helpers -----------------------------------------------------------
def _add_after_in_list(text: str, old: str, new: str, sep: str = ",") -> str:
    """In a comma (or space) separated list, ``new`` right after ``old``."""
    rx = _word(old)
    if _word(new).search(text) or not rx.search(text):
        return text
    m = rx.search(text)
    joiner = ", " if sep == "," else " "
    return text[:m.end()] + joiner + new + text[m.end():]


def _swap_display(text: str, pairs: Sequence[Tuple[str, str]]) -> str:
    """Template names in a text put to the new faction's, longest first, in one pass."""
    pairs = [(a, b) for a, b in pairs if a and b and a != b]
    if not pairs:
        return text
    pairs.sort(key=lambda p: -len(p[0]))
    rx = re.compile("|".join(r"(?<![A-Za-z0-9_])" + re.escape(a) for a, _ in pairs))
    look = {a.lower(): b for a, b in pairs}
    return rx.sub(lambda m: look.get(m.group(0).lower(), m.group(0)), text)


def _strings_spans(lines: List[str]) -> Dict[str, Tuple[int, int]]:
    out: Dict[str, Tuple[int, int]] = {}
    starts = [(i, m.group(1)) for i, ln in enumerate(lines) for m in [re.match(r"^\s*\{([^}]*)\}", ln)] if m]
    for k, (i, key) in enumerate(starts):
        stop = starts[k + 1][0] if k + 1 < len(starts) else len(lines)
        while stop - 1 > i and (not lines[stop - 1].strip() or lines[stop - 1].lstrip().startswith("¬")):
            stop -= 1
        out.setdefault(key, (i, stop))
    return out


def _set_string(d: TextDoc, key: str, value: str) -> None:
    new = value.replace("\r\n", "\n").split("\n")
    new[0] = "{" + key + "}" + new[0]
    span = _strings_spans(d.lines).get(key)
    if span is None:
        d.append(new)
    else:
        d.replace_span(span[0], span[1], new)


def _refuse_json(d: TextDoc) -> None:
    """Rome Remastered writes descr_sm_factions.txt as JSON; these steps edit the line-based file only."""
    for ln in d.lines:
        st = strip_comment(ln).strip().lstrip("\ufeff")
        if st:
            if st[0] in '"{[':
                raise StudioError("This descr_sm_factions.txt is Rome Remastered's JSON form, which the "
                                  "faction steps can't edit yet: add the faction to it by hand.")
            return


# -- the steps -------------------------------------------------------------------
def _sm_factions(f: _Files, spec: NewFaction) -> Optional[Dict[str, str]]:
    path = f.data("descr_sm_factions.txt")
    d = f.text(path)
    if d is None:
        raise StudioError("This mod has no descr_sm_factions.txt of its own.")
    _refuse_json(d)
    bf = BlockFile(d, ModData.FILES["factions"][1])
    if bf.get(spec.name) is not None:
        raise StudioError(f"There's already a faction {spec.name}.")
    tb = bf.get(spec.template)
    if tb is None:
        raise StudioError(f"There's no faction {spec.template} to copy.")
    lines = list(tb.lines())
    while lines and not lines[-1].strip():
        lines.pop()
    lines[0] = re.sub(r"^(\s*faction\s+)[^\s,;]+", lambda m: m.group(1) + spec.name, lines[0])
    vals: Dict[str, str] = {}

    def set_key(key: str, value: str) -> None:
        for i, ln in enumerate(lines):
            w = strip_comment(ln).split(None, 1)
            if w and w[0] == key:
                m = re.match(r"^(\s*\S+)(\s+)", ln)
                lines[i] = f"{m.group(1)}{m.group(2)}{value}" if m else f"{key}\t{value}"
                return
        lines.insert(1, f"{key}\t\t\t\t\t\t{value}")

    if spec.culture:
        set_key("culture", spec.culture)
    if spec.religion:
        set_key("religion", spec.religion)
    for which, rgb in (("primary_colour", spec.primary), ("secondary_colour", spec.secondary)):
        if rgb:
            set_key(which, f"red {rgb[0]}, green {rgb[1]}, blue {rgb[2]}")
    for ln in lines:
        w = strip_comment(ln).split(None, 1)
        if len(w) == 2:
            vals.setdefault(w[0], w[1].strip())
    # a loading logo or campaign-map symbol only the template uses becomes the new faction's own
    for key, what in (("loading_logo", "loading-screen logo"), ("symbol", "campaign-map symbol")):
        path = vals.get(key, "")
        if not path:
            continue
        users = [b.name for b in bf.blocks if (b.value(key) or "").lower() == path.lower()]
        if users != [spec.template]:
            continue
        new_path = _word(spec.template).sub(spec.name, path) if _word(spec.template).search(path) else \
            re.sub(r"(\.\w+)$", f"_{spec.name}\\1", path)
        if f.copy(path, new_path, f"{spec.name}'s {what} (the {spec.template}'s, to change)"):
            set_key(key, new_path)
            vals[key] = new_path
    slave = bf.get("slave")
    at = slave.start if slave is not None else (bf.blocks[-1].stop if bf.blocks else len(d.lines))
    while at > 0 and not d.lines[at - 1].strip():
        at -= 1
    d.insert(at, [""] + lines + [""])
    f.notes.append(f"descr_sm_factions.txt: {spec.name}, a copy of {spec.template}" +
                   (" (before slave)." if slave is not None else "."))
    return vals


def _names(f: _Files, spec: NewFaction) -> None:
    d = f.text(f.data("descr_names.txt"))
    if d is None:
        return
    bf = BlockFile(d, ModData.FILES["names"][1])
    if bf.get(spec.name) is not None:
        return
    tb = bf.get(spec.template)
    if tb is None:
        f.warnings.append(f"descr_names.txt has no names for {spec.template}; give {spec.name} some, or its "
                          f"characters will have none.")
        return
    nl = list(tb.lines())
    while nl and not nl[-1].strip():
        nl.pop()
    nl[0] = re.sub(r"(faction:\s*)\S+", lambda m: m.group(1) + spec.name, nl[0])
    d.insert(tb.stop, [""] + nl + [""] if d.lines[tb.stop - 1].strip() else nl + [""])
    f.notes.append(f"descr_names.txt: {spec.template}'s names for {spec.name}.")


def _list_lines(f: _Files, rel: str, keys: Sequence[str], spec: NewFaction, sep: str = ",",
                only_in_braces: bool = False) -> int:
    d = f.text(f.data(rel))
    if d is None:
        return 0
    n = 0
    rx = _word(spec.template)
    for i, ln in enumerate(d.lines):
        body, s_, comment = ln.partition(";")
        w = body.split(None, 1)
        if not w or not rx.search(body):
            continue
        if only_in_braces:
            new = re.sub(r"factions\s*\{([^}]*)\}",
                         lambda m: m.group(0).replace(m.group(1), _add_after_in_list(m.group(1), spec.template,
                                                                                     spec.name)), body)
        elif w[0] in keys:
            head_len = len(body) - len(body.lstrip()) + len(w[0])
            new = body[:head_len] + _add_after_in_list(body[head_len:], spec.template, spec.name, sep)
        else:
            continue
        if new != body:
            d.set(i, new + s_ + comment)
            n += 1
    return n


def _units_and_buildings(f: _Files, spec: NewFaction) -> None:
    n = _list_lines(f, "export_descr_unit.txt", ("ownership", "era"), spec)
    if n:
        f.notes.append(f"export_descr_unit.txt: {spec.name} added beside {spec.template} on {n} line(s).")
    n = _list_lines(f, "export_descr_buildings.txt", (), spec, only_in_braces=True)
    if n:
        f.notes.append(f"export_descr_buildings.txt: {spec.name} added to {n} requirement(s).")


def _sounds(f: _Files, spec: NewFaction) -> None:
    n = _list_lines(f, "descr_sounds_accents.txt", ("factions",), spec)
    n += _list_lines(f, "descr_sounds_music_types.txt", ("factions",), spec, sep=" ")
    if n:
        f.notes.append(f"Voices and music: {spec.name} added beside {spec.template} ({n} line(s)).")


def _banners(f: _Files, spec: NewFaction) -> None:
    d = f.text(f.data("descr_banners_new.xml"))
    if d is None:
        return
    rx = re.compile(r'(Faction\s*=\s*")(' + re.escape(spec.template) + r')(")', re.IGNORECASE)
    out, n, multi = [], 0, 0
    for ln in d.lines:
        out.append(ln)
        m = rx.search(ln)
        if m:
            if ln.rstrip().endswith("/>"):
                spelled = spec.name.title() if m.group(2)[:1].isupper() else spec.name
                out.append(rx.sub(lambda x: x.group(1) + spelled + x.group(3), ln))
                n += 1
            else:
                multi += 1
    if n:
        d.replace_span(0, len(d.lines), out)
        f.notes.append(f"descr_banners_new.xml: {n} banner entr(ies) of {spec.template} copied for {spec.name}.")
    if multi:
        f.warnings.append(f"descr_banners_new.xml has {multi} entr(ies) for {spec.template} over several lines; "
                          f"copy those for {spec.name} by hand.")


def _strat_models(f: _Files, spec: NewFaction) -> None:
    d = f.text(f.data("descr_model_strat.txt"))
    if d is None:
        return
    rx = re.compile(r"^(\s*texture\w*\s+)(" + re.escape(spec.template) + r")(\s*,.*)$", re.IGNORECASE)
    out, n = [], 0
    for ln in d.lines:
        out.append(ln)
        m = rx.match(ln.split(";", 1)[0])
        if m:
            out.append(m.group(1) + spec.name + m.group(3))
            n += 1
    if n:
        d.replace_span(0, len(d.lines), out)
        f.notes.append(f"descr_model_strat.txt: {n} campaign-map texture line(s) copied for {spec.name}.")


def _battle_models(f: _Files, spec: NewFaction) -> None:
    db = f.md.modeldb()
    if db is None:
        return
    from ..formats.modeldb import TextureSet
    pairs = []
    for m in db.models:
        sets = [t for t in m.textures if t.faction.lower() == spec.template.lower()]
        if not sets or any(t.faction.lower() == spec.name for t in m.textures) or m.padded:
            continue
        new = copy.deepcopy(m)
        t = sets[0]
        new.textures.append(TextureSet(spec.name, t.texture, t.normal, t.sprite))
        att = next((a for a in m.attachments if a.faction.lower() == spec.template.lower()), None)
        if att is not None:
            new.attachments.append(TextureSet(spec.name, att.texture, att.normal, att.sprite))
        pairs.append((m, new))
    if not pairs:
        return
    db.replace_many(pairs)
    f.extra(FileChange(f.doc.mod.rel(db.path), "write", db.encode(),
                       f"{spec.template}'s looks for {spec.name} on {len(pairs)} model(s)"))
    f.notes.append(f"battle_models.modeldb: {spec.template}'s looks copied for {spec.name} on {len(pairs)} model(s).")


def _cards(f: _Files, spec: NewFaction) -> None:
    n = 0
    for folder in ("ui/units", "ui/unit_info"):
        for rel in f.md.list_files(f"{folder}/{spec.template}"):
            name = rel.rsplit("/", 1)[-1]
            n += f.copy(rel, f"{folder}/{spec.name}/{name}", f"{spec.template}'s picture, for {spec.name}")
    if n:
        f.notes.append(f"{n} unit card(s) and info picture(s) copied from {spec.template}'s folders.")


def _triggers(f: _Files, spec: NewFaction) -> None:
    for rel in ("export_descr_character_traits.txt", "export_descr_ancillaries.txt"):
        d = f.text(f.data(rel))
        if d is None:
            continue
        bf = BlockFile(d, r"^((?:Trait|Ancillary|Trigger)\s+[^\s;]+)")
        rx = re.compile(r"(FactionType\s+)(" + re.escape(spec.template) + r")(?![A-Za-z0-9_])", re.IGNORECASE)
        add, skipped = [], 0
        for b in bf.blocks:
            if not b.name.startswith("Trigger "):
                continue
            body = list(b.lines())
            tests = [m for x in body for m in re.finditer(r"(not\s+)?FactionType\s+(\w+)", strip_comment(x))]
            if not any(rx.search(strip_comment(x)) for x in body):
                continue
            if any(m.group(1) or m.group(2).lower() != spec.template.lower() for m in tests):
                skipped += 1
                continue
            while body and not body[-1].strip():
                body.pop()
            tname = b.name.split(None, 1)[1]
            new_name = f"{tname}_{spec.name}"
            if bf.get(f"Trigger {new_name}") is not None:
                continue
            body[0] = re.sub(r"^(\s*Trigger\s+)\S+", lambda m: m.group(1) + new_name, body[0])
            body = [rx.sub(lambda m: m.group(1) + spec.name, x) for x in body]
            add.append(body)
        if add:
            if d.lines and d.lines[-1].strip():
                d.append([""])
            for body in add:
                d.append(body + [""])
            f.notes.append(f"{rel}: {len(add)} trigger(s) testing FactionType {spec.template} copied for {spec.name}.")
        if skipped:
            f.warnings.append(f"{rel}: {skipped} trigger(s) test {spec.template} along with other factions (or "
                              f"\"not FactionType\"); they weren't copied - add {spec.name} to them by hand.")


def _texts(f: _Files, spec: NewFaction, campaign: str) -> None:
    exp_path = f.md.text_dir() / "expanded.txt"
    d = f.text(exp_path, utf16_new=True)
    up_t, up_n = spec.template.upper(), spec.name.upper()
    spans = _strings_spans(d.lines)
    old_val = None
    for k, (i, stop) in spans.items():
        if k.upper() == up_t:
            old_val = re.sub(r"^\s*\{[^}]*\}", "", d.lines[i])
    t_short, t_full = "", ""
    if old_val:
        parts = [p.strip() for p in old_val.split(" - ", 1)]
        t_short, t_full = parts[0], (parts[1] if len(parts) > 1 else "")
    display = spec.display or spec.name.replace("_", " ").title()
    full = spec.full or display
    pairs = [(t_full, full), (t_short, display)]
    added = 0
    new_lines = []
    for k, (i, stop) in spans.items():
        ku = k.upper()
        if ku == up_t:
            nk, text = up_n, (f"{display} - {full}" if full != display else display)
        elif ku.startswith(f"EMT_{up_t}_"):
            nk = f"EMT_{up_n}_" + k[len(f"EMT_{up_t}_"):]
            first = re.sub(r"^\s*\{[^}]*\}", "", d.lines[i])
            text = _swap_display("\n".join([first] + d.lines[i + 1:stop]), pairs)
        else:
            continue
        if nk not in spans:
            v = text.split("\n")
            new_lines += ["{" + nk + "}" + v[0]] + v[1:]
            added += 1
    if up_n not in spans and not any(ln.startswith("{" + up_n + "}") for ln in new_lines):
        new_lines.insert(0, "{" + up_n + "}" + (f"{display} - {full}" if full != display else display))
        added += 1
    if new_lines:
        d.append(new_lines)
        f.notes.append(f"expanded.txt: {added} line(s) for {spec.name} ({display}).")
    # the campaign screen
    if campaign:
        cd = f.text(f.md.text_dir() / "campaign_descriptions.txt", utf16_new=True)
        cspans = _strings_spans(cd.lines)
        cu = campaign.upper()

        def tmpl(suffix):
            span = cspans.get(f"{cu}_{up_t}_{suffix}")
            if span is None:
                return None
            first = re.sub(r"^\s*\{[^}]*\}", "", cd.lines[span[0]])
            return _swap_display("\n".join([first] + cd.lines[span[0] + 1:span[1]]), pairs)
        for suffix, mine in (("TITLE", spec.title), ("DESCR", spec.description)):
            key = f"{cu}_{up_n}_{suffix}"
            val = mine or tmpl(suffix) or (full if suffix == "TITLE" else f"The {full}.")
            _set_string(cd, key, val)
        f.notes.append(f"campaign_descriptions.txt: {cu}_{up_n}_TITLE and _DESCR.")


def _win_conditions(f: _Files, spec: NewFaction, campaign_dir: Optional[Path]) -> None:
    if campaign_dir is None:
        return
    d = f.text(campaign_dir / "descr_win_conditions.txt")
    if d is None:
        return
    lines = d.lines
    names = [i for i, ln in enumerate(lines) if strip_comment(ln) and len(strip_comment(ln).split()) == 1
             and NAME.fullmatch(strip_comment(ln).strip())]
    if any(strip_comment(lines[i]).strip() == spec.name for i in names):
        return
    start = next((i for i in names if strip_comment(lines[i]).strip() == spec.template), None)
    block: List[str] = []
    if start is not None:
        j = start + 1
        while j < len(lines) and strip_comment(lines[j]):
            block.append(lines[j])
            j += 1
    else:
        block = ["hold_regions", "take_regions 15", "short_campaign hold_regions", "take_regions 7"]
    out = [spec.name]
    seen_take = 0
    for ln in block:
        w = strip_comment(ln).split()
        if not w:
            continue
        if w[0] == "hold_regions" or (w[:2] == ["short_campaign", "hold_regions"]):
            head = "short_campaign hold_regions" if w[0] == "short_campaign" else "hold_regions"
            regions = spec.hold or ([spec.capital] if spec.capital else w[1 + (w[0] == "short_campaign"):])
            out.append(f"{head} {' '.join(regions)}".rstrip())
        elif w[0] == "take_regions" and len(w) > 1:
            seen_take += 1
            n = spec.take if seen_take == 1 else spec.short_take
            out.append(f"take_regions {n if n is not None else w[1]}")
        else:
            out.append(ln)
    if lines and lines[-1].strip():
        d.append([""])
    d.append(out + [""])
    f.notes.append(f"descr_win_conditions.txt: {spec.name}'s victory conditions.")


def _sounds_db(f: _Files, spec: NewFaction) -> None:
    d = f.text(f.data("descr_sounds_db.xml"))
    if d is None:
        return
    rx = re.compile(r"(<Faction>\s*)" + re.escape(spec.template) + r"(\s*</Faction>)", re.I)
    if re.search(r"<Faction>\s*" + re.escape(spec.name) + r"\s*</Faction>", d.text, re.I):
        return
    out, n = [], 0
    for ln in d.lines:
        out.append(ln)
        if rx.search(ln):
            out.append(rx.sub(lambda m: m.group(1) + spec.name + m.group(2), ln))
            n += 1
    if n:
        d.replace_span(0, len(d.lines), out)
        f.notes.append(f"descr_sounds_db.xml: {spec.name} added beside {spec.template} ({n} list(s)).")


def _movies(f: _Files, spec: NewFaction) -> None:
    for c in f.doc.mod.campaigns():
        d = f.text(f.doc.mod.campaign_dir(c) / "descr_faction_movies.xml")
        if d is None or re.search(r"<name>\s*" + re.escape(spec.name) + r"\s*</name>", d.text, re.I):
            continue
        lines = d.lines
        i = next((k for k, ln in enumerate(lines)
                  if re.search(r"<name>\s*" + re.escape(spec.template) + r"\s*</name>", ln, re.I)), None)
        if i is None:
            continue
        a = i
        while a > 0 and "<faction>" not in lines[a].lower():
            a -= 1
        b = i
        while b < len(lines) and "</faction>" not in lines[b].lower():
            b += 1
        if b >= len(lines) or "<faction>" not in lines[a].lower():
            continue
        block = [re.sub(r"(<name>\s*)" + re.escape(spec.template), lambda m: m.group(1) + spec.name, ln,
                        flags=re.I) for ln in lines[a:b + 1]]
        d.insert(b + 1, [""] + block)
        f.notes.append(f"{c}/descr_faction_movies.xml: {spec.template}'s movies for {spec.name}.")


def _menu_pictures(f: _Files, spec: NewFaction) -> None:
    """Pictures found by the faction's name (the campaign screen's buttons and the like)."""
    rx = _word(spec.template)
    n = 0
    for folder in ("menu", "ui/faction_icons", "ui/faction_symbols"):
        for rel in f.md.list_files(folder):
            name = rel.rsplit("/", 1)[-1]
            if rx.search(name.rsplit(".", 1)[0].replace("_", " ")) or name.lower().startswith(spec.template + "."):
                new = rel.rsplit("/", 1)[0] + "/" + rx.sub(spec.name, name)
                n += f.copy(rel, new, f"{spec.template}'s picture, for {spec.name}")
    if n:
        f.notes.append(f"{n} menu and faction picture(s) found by {spec.template}'s name copied for {spec.name}.")


def _titles(f: _Files, spec: NewFaction) -> None:
    if not (spec.leader_title or spec.heir_title):
        return
    d = f.text(f.md.text_dir() / "expanded.txt", utf16_new=True)
    up = spec.name.upper()
    if spec.leader_title:
        _set_string(d, f"EMT_{up}_FACTION_LEADER_TITLE", spec.leader_title)
        _set_string(d, f"EMT_{up}_FACTION_LEADER", "The " + spec.leader_title)
    if spec.heir_title:
        _set_string(d, f"EMT_{up}_FACTION_HEIR_TITLE", spec.heir_title)
        _set_string(d, f"EMT_{up}_FACTION_HEIR", "The " + spec.heir_title)
    f.notes.append("expanded.txt: the leader's and heir's titles.")


# -- a faction from nothing -------------------------------------------------------------
def _from_zero(f: _Files, spec: NewFaction) -> None:
    """A faction with no template: the smallest entries the game needs,
    borrowing the rebels' symbol and logos; no units, so it can't recruit
    until export_descr_unit.txt gives it some."""
    d = f.text(f.data("descr_sm_factions.txt"))
    if d is None:
        raise StudioError("This mod has no descr_sm_factions.txt of its own.")
    _refuse_json(d)
    bf = BlockFile(d, ModData.FILES["factions"][1])
    if bf.get(spec.name) is not None:
        raise StudioError(f"There's already a faction {spec.name}.")
    slave = bf.get("slave")

    def slave_val(key, default):
        return (slave.value(key) if slave is not None else None) or default
    if not spec.culture or not spec.religion:
        raise StudioError("A faction from nothing needs a culture and a religion.")
    p, q = spec.primary or (128, 128, 128), spec.secondary or (255, 255, 255)
    block = [f"faction\t\t\t\t\t\t{spec.name}", f"culture\t\t\t\t\t\t{spec.culture}",
             f"religion\t\t\t\t\t{spec.religion}",
             f"symbol\t\t\t\t\t\t{slave_val('symbol', 'models_strat/symbol_rebels.CAS')}",
             f"rebel_symbol\t\t\t\t\t{slave_val('rebel_symbol', 'models_strat/symbol_rebels.CAS')}",
             f"primary_colour\t\t\t\t\tred {p[0]}, green {p[1]}, blue {p[2]}",
             f"secondary_colour\t\t\t\tred {q[0]}, green {q[1]}, blue {q[2]}",
             f"loading_logo\t\t\t\t\t{slave_val('loading_logo', 'loading_screen/symbols/symbol128_slaves.tga')}",
             f"standard_index\t\t\t\t\t{slave_val('standard_index', '0')}",
             f"logo_index\t\t\t\t\t{slave_val('logo_index', 'FACTION_LOGO_SLAVE')}",
             f"small_logo_index\t\t\t\t{slave_val('small_logo_index', 'SMALL_FACTION_LOGO_SLAVE')}",
             "triumph_value\t\t\t\t\t5", "custom_battle_availability\t\t\tno", "can_sap\t\t\t\t\t\tno",
             "prefers_naval_invasions\t\t\t\tno", "can_have_princess\t\t\t\tno", "has_family_tree\t\t\t\t\tyes"]
    at = slave.start if slave is not None else len(d.lines)
    while at > 0 and not d.lines[at - 1].strip():
        at -= 1
    d.insert(at, [""] + block + [""])
    f.notes.append(f"descr_sm_factions.txt: {spec.name} from nothing (the rebels' symbol and logos, to change).")
    nd = f.text(f.data("descr_names.txt"))
    if nd is not None:
        men = sorted({x for x in (spec.leader[0], spec.heir[0]) if x}) or ["Name"]
        sur = sorted({x for x in (spec.leader[1], spec.heir[1]) if x}) or ["of " + (spec.display or spec.name.title())]
        BlockFile(nd, ModData.FILES["names"][1]).append_block(
            [f"faction: {spec.name}", "", "\tcharacters", ""] + [f"\t\t{m}" for m in men] +
            ["", "\tsurnames", ""] + [f"\t\t{x}" for x in sur] + ["", "\twomen", "", "\t\tMaria", ""])
        f.notes.append(f"descr_names.txt: a short name list for {spec.name} (add more names).")
    ad = f.text(f.data("descr_sounds_accents.txt"))
    if ad is not None:
        for i, ln in enumerate(ad.lines):
            body = ln.split(";", 1)[0]
            if body.split()[:1] == ["factions"] and _word("slave").search(body):
                ad.set(i, ln.replace(body, body.rstrip() + f", {spec.name}"))
                f.notes.append(f"descr_sounds_accents.txt: {spec.name} speaks with the rebels' accent.")
                break
    f.warnings.append(f"{spec.name} owns no units yet: give it some in export_descr_unit.txt (ownership lines) "
                      f"or Mod > Create, and battle-model textures, before it is played.")


# -- the whole thing ---------------------------------------------------------------
def plan_new_faction(doc: MapDoc, spec: NewFaction) -> Result:
    spec.name = spec.name.strip().lower()
    if not NAME.fullmatch(spec.name):
        raise StudioError("A faction's internal name is one word: lower-case letters, digits and _.")
    md = ModData(doc.mod.data)
    known = {x.lower() for x in md.names_of("factions")}
    if spec.template and spec.template.lower() not in known:
        raise StudioError(f"There's no faction {spec.template} to start from.")
    if spec.name in known:
        raise StudioError(f"There's already a faction {spec.name}.")
    if spec.culture and md.names_of("cultures") and spec.culture.lower() not in \
            {c.lower() for c in md.names_of("cultures")}:
        raise StudioError(f"There's no culture {spec.culture}.")
    if spec.religion and md.religions() and spec.religion.lower() not in {r.lower() for r in md.religions()}:
        raise StudioError(f"There's no religion {spec.religion}.")
    if doc.strat is not None and doc.text_dirty("strat"):
        raise StudioError("The campaign has unsaved changes. Save them (Review and save) or undo them first: "
                          "the new faction's campaign part is written with its other files.")
    f = _Files(doc, f"new faction {spec.name}")
    if spec.template:
        _sm_factions(f, spec)
        _names(f, spec)
        _units_and_buildings(f, spec)
        _sounds(f, spec)
        _sounds_db(f, spec)
        _banners(f, spec)
        _strat_models(f, spec)
        _battle_models(f, spec)
        _cards(f, spec)
        _menu_pictures(f, spec)
        _triggers(f, spec)
        _movies(f, spec)
    else:
        _from_zero(f, spec)
    cdir = doc.mod.campaign_dir(doc.campaign) if doc.campaign else None
    _texts(f, spec, doc.campaign or "")
    _titles(f, spec)
    _win_conditions(f, spec, cdir)
    mx = md.max_factions()
    n = len(known) + 1
    if mx is not None and n > mx:
        d = f.text(f.data("descr_ex.txt"))
        for i, ln in enumerate(d.lines):
            if strip_comment(ln).split()[:1] == ["max_factions"]:
                d.set(i, re.sub(r"(max_factions\s+)\d+", lambda m: m.group(1) + str(n), ln))
        f.notes.append(f"descr_ex.txt: max_factions raised to {n}.")
    if doc.strat is not None:
        # the campaign part, on a copy of descr_strat.txt, written with the rest
        sf = S.StratFile(doc.strat.doc.copy())
        got = campaign_part(doc, spec, sf)
        path = cdir / "descr_strat.txt"
        f.docs[path] = sf.doc
        f.orig[path] = doc.strat.doc.encode()
        f.notes += [f"descr_strat.txt: {g}." for g in got]
    else:
        f.warnings.append("No descr_strat.txt open: add the faction to a campaign in the Characters tab.")
    plan = f.finish()
    return Result(plan, f.notes, f.warnings, None)


def campaign_part(doc: MapDoc, spec: NewFaction, sf: Optional[S.StratFile] = None) -> List[str]:
    """The descr_strat part: on ``sf`` (a copy of the campaign's), or the open
    campaign itself (call inside doc.step)."""
    sf = sf if sf is not None else doc.strat
    done: List[str] = []
    tf = sf.faction(spec.template)
    cs = S.CampaignSettings(sf)
    tfields = cs.faction_fields(spec.template) if tf is not None else {}
    ai = spec.ai or tfields.get("ai", "") or "balanced smith"
    if ai.startswith(spec.template + ","):
        ai = ai.split(",", 1)[1].strip()
    denari = spec.denari if spec.denari is not None else int(float(tfields.get("denari", "10000") or 10000))
    bodyguard = None                       # the template leader's bodyguard, read before the file moves
    if tf is not None:
        for ch in tf.characters:
            spec_t = S.character_spec(sf, ch)
            if spec_t.role == "leader" and spec_t.units:
                bodyguard = spec_t.units[0]
                break
    S.add_faction(sf, spec.name, ai, denari, spec.roster)
    done.append(f"{spec.name} added to the campaign ({spec.roster or 'not listed'}), AI {ai}, {denari} denari")
    tl = tfields.get("ai_label")
    if tl:
        S.CampaignSettings(sf).set_faction_field(spec.name, "ai_label", tl)
    # capital
    pos = None
    if spec.capital:
        if sf.settlement(spec.capital) is None:
            raise StudioError(f"{spec.capital} has no settlement in descr_strat.txt.")
        old = sf.owner(spec.capital)
        sf.set_owner(spec.capital, spec.name)
        done.append(f"{spec.capital} taken from {old}")
        m = next((m for m in doc.markers() if m.kind == "settlement" and m.region == spec.capital), None)
        if m is not None:
            pos = doc.game_xy(m.x, m.y)
    # leader and heir, beside the capital
    for role, (first, surname, age) in (("leader", spec.leader), ("heir", spec.heir)):
        if not first:
            continue
        if pos is None:
            done.append(f"No {role} placed: give the faction a capital first.")
            continue
        name = f"{first} {surname}".strip()
        cspec = S.CharacterSpec(name, "named character", "male", role, int(age), pos[0], pos[1] + (1 if role == "heir" else 0),
                                units=[bodyguard] if bodyguard else [])
        S.add_character(sf, spec.name, cspec)
        done.append(f"{role} {name}, {age}")
    # diplomacy
    if spec.diplomacy == "template" and sf.faction(spec.template) is not None:
        cs = S.CampaignSettings(sf)
        st, rel = cs.standings(), cs.relations()
        n = 0
        for (a, b), v in st.items():
            if a == spec.template and b != spec.name:
                cs.set_standing(spec.name, b, v)
                n += 1
        for (a, b), kind in rel.items():
            if a == spec.template and b != spec.name and kind:
                cs.set_relation(spec.name, b, kind)
                n += 1
        done.append(f"{n} diplomacy line(s) as {spec.template}'s")
    return done


# -- editing -----------------------------------------------------------------------
@dataclass
class FactionInfo:
    name: str
    culture: str
    religion: str
    primary: Optional[Tuple[int, int, int]]
    secondary: Optional[Tuple[int, int, int]]
    display: str
    title: str
    description: str
    hold: List[str]
    take: Optional[int]
    short_hold: List[str]
    short_take: Optional[int]
    towns: List[str]


def info(doc: MapDoc, name: str) -> FactionInfo:
    from .factionlook import FactionLooks
    fl = FactionLooks(doc).look(name)
    md = ModData(doc.mod.data)
    exp = read_strings(md.text_dir() / "expanded.txt")
    cds = read_strings(md.text_dir() / "campaign_descriptions.txt")
    cu, up = (doc.campaign or "").upper(), name.upper()
    hold, take, short_hold, short_take = _read_win(doc, name)
    towns = [s.region for s in (doc.strat.faction(name).settlements if doc.strat and doc.strat.faction(name) else [])]
    return FactionInfo(name, fl.culture, fl.religion, fl.primary, fl.secondary, exp.get(up, "").strip(),
                       cds.get(f"{cu}_{up}_TITLE", "").strip(), cds.get(f"{cu}_{up}_DESCR", "").strip(),
                       hold, take, short_hold, short_take, towns)


def _read_win(doc: MapDoc, name: str):
    p = doc.mod.campaign_dir(doc.campaign) / "descr_win_conditions.txt" if doc.campaign else None
    hold, take, sh, st = [], None, [], None
    if p is None or not p.is_file():
        return hold, take, sh, st
    lines = TextDoc.read(p).lines
    i = next((k for k, ln in enumerate(lines) if strip_comment(ln).strip() == name), None)
    if i is None:
        return hold, take, sh, st
    short = False
    for ln in lines[i + 1:]:
        w = strip_comment(ln).split()
        if not w:
            break
        if w[0] == "short_campaign":
            short = True
            w = w[1:]
        if w[:1] == ["hold_regions"]:
            (sh if short else hold).extend(w[1:])
        elif w[:1] == ["take_regions"] and len(w) > 1 and w[1].isdigit():
            if short:
                st = int(w[1])
            else:
                take = int(w[1])
    return hold, take, sh, st


def plan_edit_faction(doc: MapDoc, name: str, display: Optional[str] = None, title: Optional[str] = None,
                      description: Optional[str] = None, culture: Optional[str] = None,
                      religion: Optional[str] = None, primary=None, secondary=None,
                      hold: Optional[List[str]] = None, take: Optional[int] = None,
                      short_hold: Optional[List[str]] = None, short_take: Optional[int] = None) -> Result:
    from .factionlook import FactionLooks
    f = _Files(doc, f"edit faction {name}")
    fl = FactionLooks(doc)
    if name not in fl.factions():
        raise StudioError(f"No faction {name}.")
    if culture:
        fl.set(name, "culture", culture)
    if religion:
        fl.set(name, "religion", religion)
    if primary:
        fl.set_colour(name, "primary", primary)
    if secondary:
        fl.set_colour(name, "secondary", secondary)
    if fl.unsaved():
        f.plan.changes += fl.plan().changes
        f.notes.append("descr_sm_factions.txt changed.")
    up = name.upper()
    if display is not None:
        d = f.text(f.md.text_dir() / "expanded.txt", utf16_new=True)
        _set_string(d, up, display)
    if doc.campaign and (title is not None or description is not None):
        cd = f.text(f.md.text_dir() / "campaign_descriptions.txt", utf16_new=True)
        cu = doc.campaign.upper()
        if title is not None:
            _set_string(cd, f"{cu}_{up}_TITLE", title)
        if description is not None:
            _set_string(cd, f"{cu}_{up}_DESCR", description)
    if doc.campaign and any(v is not None for v in (hold, take, short_hold, short_take)):
        p = doc.mod.campaign_dir(doc.campaign) / "descr_win_conditions.txt"
        d = f.text(p)
        if d is None:
            raise StudioError("This campaign has no descr_win_conditions.txt.")
        oh, ot, osh, ost = _read_win(doc, name)
        hold = oh if hold is None else hold
        take = ot if take is None else take
        short_hold = osh if short_hold is None else short_hold
        short_take = ost if short_take is None else short_take
        block = [name, f"hold_regions {' '.join(hold)}".rstrip(), f"take_regions {take or 0}",
                 f"short_campaign hold_regions {' '.join(short_hold)}".rstrip(), f"take_regions {short_take or 0}"]
        lines = d.lines
        i = next((k for k, ln in enumerate(lines) if strip_comment(ln).strip() == name), None)
        if i is None:
            if lines and lines[-1].strip():
                d.append([""])
            d.append(block + [""])
        else:
            j = i + 1
            while j < len(lines) and strip_comment(lines[j]):
                j += 1
            d.replace_span(i, j, block)
    plan = f.finish()
    return Result(plan, f.notes or [f"{name} changed."], f.warnings)


def name_lists(doc: MapDoc, faction: str) -> Tuple[List[str], List[str]]:
    """The men's first names and the surnames descr_names.txt gives a faction."""
    md = ModData(doc.mod.data)
    bf = md.file("names")
    b = bf.get(faction) if bf is not None else None
    if b is None:
        return [], []
    first, sur, part = [], [], ""
    for ln in b.lines()[1:]:
        t = strip_comment(ln).strip()
        if not t:
            continue
        if t in ("characters", "surnames", "women"):
            part = t
        elif part == "characters":
            first.append(t)
        elif part == "surnames":
            sur.append(t)
    return first, sur
