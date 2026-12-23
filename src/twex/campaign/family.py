"""Family trees in descr_strat.txt: the character_record and relative lines.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX; no code, text or layout of RMCE is used.

A faction's family is two kinds of people and the lines that join them:

    character        Henry, named character, male, leader, age 40, x 1, y 2, portrait henry
    character_record Matilda,  female, age 38, alive, never_a_leader
    relative         Henry,  Matilda,  Edward,  Alys,  end

People on the map have a character line; wives, children and the dead have a
character_record. A relative line names a father, his wife (or none), then his
children, eldest first. Only the lines an edit is about change, and inside
them only the words concerned.

Where the games differ:

* M2EX: a character may carry a label, and relative lines may use it for a
  name; records may be off_map, current_leader or current_heir; "dead" takes
  the years since the death; the ages and the number of children come from
  <family_tree> in descr_campaign_db.xml.
* REX: character lines have no sex and no label; those limits come from
  descr_ex.txt.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Dict, List, Optional, Tuple

from ..edit import strat as es
from ..formats.text import TextDoc, read_text, strip_comment

FAMILY_KINDS = ("named character", "princess")
LIMITS = {"max_children": 4, "max_age": 120, "manhood": 16, "consent": 12, "parent_gap": 12}
#: limit -> (M2EX: name in <family_tree>, REX: key in descr_ex.txt)
_LIMIT_KEYS = {"max_children": ("max_number_of_children", "max_num_children"), "max_age": ("max_age", "max_age"),
               "manhood": ("age_of_manhood", "age_of_manhood"),
               "consent": ("daughters_age_of_consent", "daughters_age_of_consent"),
               "parent_gap": ("parent_to_child_min_age_diff", "parent_to_child_min_age_diff")}


@dataclass
class Person:
    name: str
    line: int                       # 0-based
    on_map: bool                    # a character line, not a character_record
    kind: str = ""                  # a character's kind
    sex: str = "male"
    age: Optional[int] = None
    alive: bool = True
    dead_for: Optional[int] = None  # years since the death
    role: str = ""                  # leader, heir, past_leader or ""
    off_map: bool = False
    non_family: bool = False
    label: str = ""
    portrait: str = ""
    father: Optional["Person"] = field(default=None, repr=False)
    spouse: Optional["Person"] = field(default=None, repr=False)
    children: List["Person"] = field(default_factory=list, repr=False)

    def called(self, name: str) -> bool:
        return bool(name) and (name == self.name or name == self.label)

    def as_dict(self) -> dict:
        d = {"name": self.name, "sex": self.sex, "age": self.age, "alive": self.alive, "role": self.role,
             "on_map": self.on_map, "line": self.line + 1, "father": self.father.name if self.father else None,
             "spouse": self.spouse.name if self.spouse else None, "children": [c.name for c in self.children]}
        for k in ("kind", "dead_for", "label", "portrait", "off_map", "non_family"):
            if getattr(self, k):
                d[k] = getattr(self, k)
        return d


@dataclass
class Relative:
    line: int
    names: List[str]                # father, wife or none, children
    ended: bool                     # closed by "end"


def _split(line: str) -> Tuple[str, List[str], str]:
    """A line as (first word and its spacing, raw comma fields, spacing and comment)."""
    at = line.find(";")
    body, tail = (line, "") if at < 0 else (line[:at], line[at:])
    kept = body.rstrip()
    tail = body[len(kept):] + tail
    m = re.match(r"(\s*\S+)(.*)$", kept)
    return m.group(1), m.group(2).split(","), tail


def _put(raw: str, new: str) -> str:
    """A raw field with other text, in the same spacing."""
    old = raw.strip()
    if not old:
        return (raw or " ") + new
    i = raw.find(old)
    return raw[:i] + new + raw[i + len(old):]


def _join(head: str, fields: List[str], tail: str) -> str:
    return head + ",".join(fields) + tail


def limits(mod, game: str) -> dict:
    """The ages and the number of children this mod's engine settings allow, and where they came from."""
    out, src = dict(LIMITS), "the engine's defaults"
    if game == "m2ex":
        p = mod.find("descr_campaign_db.xml")
        if p is not None:
            text = re.sub(r"<!--.*?-->", "", read_text(p), flags=re.S)
            m = re.search(r"<family_tree\b.*?</family_tree>", text, re.S)
            for k, (tag, _r) in _LIMIT_KEYS.items():
                v = re.search(rf"<{tag}\s+uint\s*=\s*\"\s*(\d+)", m.group(0)) if m else None
                if v:
                    out[k], src = int(v.group(1)), mod.rel(p)
    else:
        p = mod.find("descr_ex.txt")
        if p is not None:
            for ln in read_text(p).splitlines():
                w = strip_comment(ln).split()
                for k, (_m, key) in _LIMIT_KEYS.items():
                    if len(w) > 1 and w[0] == key and w[1].isdigit():
                        out[k], src = int(w[1]), mod.rel(p)
    out["max_children"] = min(out["max_children"], 255)
    return {**out, "from": src}


def name_lists(mod) -> Optional[Dict[str, Dict[str, List[str]]]]:
    """descr_names.txt by faction: characters, surnames and women. None when there is no such file."""
    p = mod.find("descr_names.txt")
    if p is None:
        return None
    out: Dict[str, Dict[str, List[str]]] = {}
    cur: List[Dict[str, List[str]]] = []
    part = ""
    for ln in read_text(p).splitlines():
        t = strip_comment(ln).strip()
        if not t:
            continue
        if t.lower().startswith("faction:"):
            facs = [x for x in re.split(r"[\s,]+", t[8:].strip()) if x]
            cur = [out.setdefault(f, {"characters": [], "surnames": [], "women": []}) for f in facs]
            part = ""
        elif t in ("characters", "surnames", "women", "settlements"):
            part = t
        elif part and part != "settlements":
            for c in cur:
                c[part].append(t)
    return out


class Family:
    """One faction's family, read from and edited in a StratFile."""

    def __init__(self, sf: es.StratFile, faction: str, lim: Optional[dict] = None):
        self.sf, self.name = sf, faction
        self.lim = lim or dict(LIMITS)
        self.read()

    # -- reading ----------------------------------------------------------------------------
    def read(self) -> None:
        self.sf.parse()
        fac = self.sf.faction(self.name)
        if fac is None:
            raise ValueError(f"no faction {self.name} in this campaign")
        self.fac = fac
        self.people: List[Person] = []
        self.relatives: List[Relative] = []
        self.name_faction: Dict[str, str] = {}
        lines = self.sf.doc.lines
        for i in range(fac.start + 1, fac.stop):
            t = strip_comment(lines[i])
            w = t.split(None, 1)
            if len(w) < 2:
                continue
            if w[0] == "character":
                self.people.append(self._character(i, w[1]))
            elif w[0] == "character_record":
                self.people.append(self._record(i, w[1]))
            elif w[0] == "relative":
                names = [x.strip() for x in w[1].split(",")]
                ended = "end" in names
                names = names[:names.index("end")] if ended else names
                self.relatives.append(Relative(i, [x for x in names if x], ended))
            elif w[0] == "name_faction":                       # M2EX: another faction's names for a kind
                p = w[1].rsplit(None, 1)
                if len(p) == 2:
                    self.name_faction[p[0]] = p[1]
        self._link()

    def _character(self, i: int, text: str) -> Person:
        f = [x.strip() for x in text.split(",")]
        if f and f[0].startswith("sub_faction") and len(f) > 1:
            f = f[1:]
        p = Person(f[0], i, True, kind=f[1] if len(f) > 1 else "")
        for x in f[2:]:
            w = x.split()
            if not w:
                continue
            if w[0] in ("male", "female"):
                p.sex = w[0]
            elif w[0] in ("leader", "heir"):
                p.role = w[0]
            elif w[0] == "non_family":
                p.non_family = True
            elif w[0] == "age" and len(w) > 1 and w[1].isdigit():
                p.age = int(w[1])
            elif w[0] in ("label", "portrait") and len(w) > 1:
                setattr(p, w[0], w[1])
        return p

    def _record(self, i: int, text: str) -> Person:
        f = [x.strip() for x in text.split(",")]
        p = Person(f[0], i, False, sex="male" if "male" in f[1:] else "female")
        for x in f[1:]:
            w = x.split()
            if not w:
                continue
            if w[0] == "age" and len(w) > 1 and w[1].isdigit():
                p.age = int(w[1])
            elif w[0] == "dead":
                p.alive = False
                p.dead_for = int(w[1]) if len(w) > 1 and w[1].isdigit() else None
            elif w[0] == "off_map":
                p.off_map = True
            elif w[0] == "label" and len(w) > 1:
                p.label = w[1]
            elif w[0] in ("past_leader", "current_leader", "current_heir"):
                p.role = {"current_leader": "leader", "current_heir": "heir"}.get(w[0], w[0])
        return p

    def find(self, name: str) -> Optional[Person]:
        return next((p for p in self.people if p.called(name)), None)

    def need(self, name: str) -> Person:
        hits = [p for p in self.people if p.called(name)]
        if not hits:
            raise ValueError(f"nobody called {name!r} in {self.name}")
        if len(hits) > 1:
            raise ValueError(f"{len(hits)} people in {self.name} are called {name!r}; the game would take the first. "
                             "Rename one, or use a label")
        return hits[0]

    def _link(self) -> None:
        """Join people as the engines do, noting each line or name they pass over."""
        self.skipped: List[Tuple[int, str, str]] = []           # line, code, message
        for r in self.relatives:
            say = lambda code, msg: self.skipped.append((r.line, code, msg))        # noqa: E731,B023
            if len(r.names) < 2:
                say("family.line_short", "A relative line needs a father, a wife (or none), any children, then end.")
                continue
            man = self.find(r.names[0])
            if man is None:
                say("family.unknown_name", f"{r.names[0]} is nobody in {self.name}, so the game skips this whole "
                    "relative line.")
                continue
            if man.on_map and man.kind != "named character":
                say("family.not_family_kind", f"{man.name} is a {man.kind}: only named characters can head a family. "
                    "The game skips the line.")
                continue
            if man.sex == "female":
                say("family.head_female", f"{man.name} is a woman; the first name on a relative line is the husband.")
            if r.names[1] != "none":
                wife = self.find(r.names[1])
                bad = (f"{r.names[1]} is nobody in {self.name}" if wife is None else
                       f"{wife.name} is a man" if wife.sex == "male" else
                       f"{wife.name} is already married to {wife.spouse.name}" if wife.spouse else
                       f"{man.name} is already married to {man.spouse.name}" if man.spouse else "")
                if bad:
                    say("family.unknown_name" if wife is None else "family.bad_wife",
                        f"{bad}, so the game skips this whole relative line, children included.")
                    continue
                man.spouse, wife.spouse = wife, man
            if man.children and r.names[2:]:
                say("family.second_line", f"{man.name} already has children on an earlier relative line; the game "
                    "can't add more from a second one.")
                continue
            cap = self.lim["max_children"]
            for n in r.names[2:2 + cap]:
                kid = self.find(n)
                if kid is None:
                    say("family.unknown_name", f"{n} is nobody in {self.name}, so {man.name} loses that child.")
                    continue
                if kid.on_map and kid.kind not in (FAMILY_KINDS if self.sf.game == "m2ex" else FAMILY_KINDS[:1]):
                    say("family.not_family_kind", f"{kid.name} is a {kid.kind} and can't be in the family tree.")
                    continue
                man.children.append(kid)
                if kid.father is not None and kid.father is not man:
                    say("family.two_fathers", f"{kid.name} is already the child of {kid.father.name}.")
                else:
                    kid.father = man
            for n in r.names[2 + cap:]:
                say("family.too_many_children", f"{man.name} has more than {cap} children on the line; the game stops "
                    f"reading after {cap}, so {n} is left out.")

    # -- checking ---------------------------------------------------------------------------
    def findings(self, names: Optional[Dict[str, Dict[str, List[str]]]] = None, portrait=None) -> List[dict]:
        """What the game would reject, drop or dislike. names: name_lists(). portrait: a function that says
        whether a custom portrait folder has its pictures (None: not checked)."""
        out: List[dict] = []
        lim = self.lim
        m2 = self.sf.game == "m2ex"

        def add(code, sev, msg, line):
            out.append({"code": code, "severity": sev, "message": msg, "faction": self.name, "line": line + 1})
        for line, code, msg in self.skipped:
            add(code, "error", msg, line)
        for r in self.relatives:
            if not r.ended and len(r.names) - 2 < lim["max_children"]:
                add("family.no_end", "error", "The relative line has no end after its last name.", r.line)
        seen: Dict[str, Person] = {}
        labels: Dict[str, Person] = {}
        for p in self.people:
            in_tree = not p.on_map or p.kind in FAMILY_KINDS
            if p.name in seen:
                a = seen[p.name]
                if in_tree and (a.on_map is False or a.kind in FAMILY_KINDS):
                    add("family.same_name", "warning", f"Two people are called {p.name} (also line {a.line + 1}); a "
                        "relative line can only mean the first.", p.line)
            else:
                seen[p.name] = p
            if p.label:
                if p.label in labels:
                    add("family.same_label", "error", f"The label {p.label} is used twice.", p.line)
                labels[p.label] = p
                if not re.search(r"\d", p.label):
                    add("family.label_no_number", "warning", f"The label {p.label} has no number in it; the engine "
                        "warns that it could clash with a name.", p.line)
            if not in_tree:
                continue
            if p.age is None:
                add("family.no_age", "warning", f"{p.name} has no age; the game takes 20.", p.line)
            age = 20 if p.age is None else p.age
            if age > lim["max_age"]:
                add("family.too_old", "error", f"{p.name} is {age}; the most is {lim['max_age']}"
                    + (", and the game leaves the character out." if p.on_map else "."), p.line)
            if p.on_map and age < (lim["manhood"] if p.sex == "male" else lim["consent"]):
                add("family.too_young", "error", f"{p.name} is {age}, too young for the map (men {lim['manhood']}, "
                    f"women {lim['consent']}); " + ("the game leaves the character out." if m2 else
                                                    "make them a character_record."), p.line)
            if not p.on_map:
                if p.alive and p.sex == "male" and age >= lim["manhood"] and not p.off_map:
                    add("family.man_off_map", "error", f"{p.name} is a living man of {age}: from {lim['manhood']} he "
                        "must be a named character on the map" + (" or off_map." if m2 else "."), p.line)
                if m2 and not p.alive and p.dead_for is None:
                    add("family.no_death", "warning", f"{p.name} is dead but the line doesn't say for how many years "
                        "(dead 5).", p.line)
                if p.alive and p.role == "past_leader":
                    add("family.living_past_leader", "error", f"{p.name} is alive, so can't be a past_leader.", p.line)
                if p.sex == "female" and p.role:
                    add("family.woman_leader", "error", f"{p.name} is a woman and the game allows her no {p.role}.",
                        p.line)
                if p.sex == "female" and not p.spouse and not p.father:
                    add("family.unattached", "error", f"{p.name} has no husband and no father on any relative line, "
                        "so the game removes her.", p.line)
                elif p.sex == "male" and m2 and age < lim["manhood"] and not p.father:
                    add("family.unattached", "error", f"{p.name} is a child with no father on any relative line, so "
                        "the game removes him.", p.line)
            elif p.role == "heir" and self.name != "slave" and not p.father and not p.spouse:
                add("family.heir_outside", "warning", f"{p.name} is heir but is on no relative line.", p.line)
            if p.portrait and portrait is not None:
                gone = portrait(p.portrait)
                if gone:
                    add("family.no_portrait", "warning", f"{p.name}'s portrait {p.portrait} has no "
                        f"{', '.join(gone)} in data/ui/custom_portraits/{p.portrait}.", p.line)
            if names is not None and self.name != "slave":       # rebels take their names from many lands
                self._check_name(p, names, add)
        for p in self.people:
            last = None
            for k in p.children:
                if p.age is not None and k.age is not None and p.age - k.age < lim["parent_gap"]:
                    add("family.parent_too_young", "error", f"{p.name} ({p.age}) is less than {lim['parent_gap']} "
                        f"years older than {k.name} ({k.age}).", k.line)
                if last is not None and None not in (last.age, k.age) and k.age >= last.age:
                    add("family.child_order", "warning", f"{p.name}'s children should run eldest first: {k.name} "
                        f"({k.age}) comes after {last.name} ({last.age}).", k.line)
                last = k
        for role in ("leader", "heir"):
            who = [p for p in self.people if p.role == role]
            if len(who) > 1:
                add(f"family.two_{role}s", "error", f"{self.name} has {len(who)} {role}s: "
                    + ", ".join(p.name for p in who) + ".", who[1].line)
        if self.name != "slave" and any(p.on_map and p.kind == "named character" for p in self.people) \
                and not any(p.role == "leader" for p in self.people):
            add("family.no_leader", "warning", f"{self.name} has named characters but no leader; the game picks one.",
                self.fac.start)
        return out

    def _check_name(self, p: Person, names, add) -> None:
        fac = self.name_faction.get(p.kind or "named character", self.name)
        have = names.get(fac)
        if have is None:
            return                                                     # twex check reports a faction without names
        first, _, sur = p.name.partition(" ")
        part = "women" if p.sex == "female" else "characters"
        rest = "newer engine builds show it as it is spelled here, older ones have no name to show"
        # women marry in from other lands, and a record's name is looked up in every faction's list
        anywhere = {n for f in names.values() for k in ("women", "characters") for n in f[k]}
        if first not in have[part]:
            if first in anywhere:
                add("family.name_elsewhere", "info", f"{first} is not among {fac}'s {part} in descr_names.txt, but "
                    "another list has it.", p.line)
            else:
                add("family.name_not_listed", "warning", f"{first} is in no list of descr_names.txt; {rest}.", p.line)
        if sur and sur not in have["surnames"]:
            if sur in {n for f in names.values() for n in f["surnames"]}:
                add("family.name_elsewhere", "info", f"The surname {sur} is not among {fac}'s in descr_names.txt, but "
                    "another faction has it.", p.line)
            else:
                add("family.name_not_listed", "warning", f"The surname {sur} is in no list of descr_names.txt; "
                    f"{rest}.", p.line)

    # -- editing ----------------------------------------------------------------------------
    def _fields(self, line: int):
        return _split(self.sf.doc.lines[line])

    def _write(self, line: int, head: str, fields: List[str], tail: str) -> None:
        self.sf.doc.set(line, _join(head, fields, tail))

    def _set_field(self, p: Person, words: Tuple[str, ...], new: Optional[str], before: Tuple[str, ...] = ()) -> None:
        """Replace the field whose first word is one of words, add it (before the first field that starts with
        one of before, else last), or take it out (new None)."""
        head, f, tail = self._fields(p.line)
        firsts = [(x.split() or [""])[0] for x in f]
        start = 1
        at = next((i for i in range(start, len(f)) if firsts[i] in words), None)
        if at is not None:
            if new is None:
                del f[at]
            else:
                f[at] = _put(f[at], new)
        elif new is not None:
            i = next((i for i in range(start, len(f)) if firsts[i] in before), len(f))
            f.insert(i, " " + new)
        self._write(p.line, head, f, tail)
        self.read()

    def set_age(self, name: str, age: int) -> str:
        p = self.need(name)
        self._set_field(p, ("age",), f"age {_whole(age, 'age')}", ("x", "", "alive", "dead", "off_map"))
        return f"{p.name} is {age}"

    def set_portrait(self, name: str, portrait: Optional[str]) -> str:
        p = self.need(name)
        if not p.on_map:
            raise ValueError(f"{p.name} is a character_record; only a character on the map can name a portrait")
        if portrait and re.search(r"[\s,;/\\]", portrait):
            raise ValueError("a portrait is a folder name in data/ui/custom_portraits, without spaces or commas")
        self._set_field(p, ("portrait",), f"portrait {portrait}" if portrait else None)
        return f"{p.name}: portrait {portrait or 'removed'}"

    def set_role(self, name: str, role: Optional[str]) -> str:
        """leader, heir or None; whoever had it loses it."""
        if role not in ("leader", "heir", None, ""):
            raise ValueError("role is leader, heir or empty")
        p = self.need(name)
        if role:
            if not (p.on_map and p.kind == "named character"):
                raise ValueError(f"{p.name} is not a named character on the map, so can't be {role}")
            if p.sex == "female":
                raise ValueError(f"{p.name} is a woman; the game allows only men as {role}")
            for q in [q for q in self.people if q.role == role and q is not p]:
                if not q.on_map:
                    raise ValueError(f"{q.name} is {role} on a character_record; change that line first")
                self._set_field(q, ("leader", "heir"), None)
        self._set_field(self.need(name), ("leader", "heir"), role or None, ("age",))
        return f"{p.name} is {role}" if role else f"{p.name} is neither leader nor heir"

    def set_life(self, name: str, alive: bool, dead_for: Optional[int] = None, past_leader: Optional[bool] = None
                 ) -> str:
        p = self.need(name)
        if p.on_map:
            raise ValueError(f"{p.name} is on the map, so is alive; remove the character first")
        if alive and (past_leader or (past_leader is None and p.role == "past_leader")):
            raise ValueError(f"{p.name} is a past leader, so must be dead")
        word = "alive" if alive else "dead" + (f" {_whole(dead_for or 0, 'dead_for')}" if self.sf.game == "m2ex"
                                                or dead_for is not None else "")
        self._set_field(p, ("alive", "dead", "off_map"), word, ("past_leader", "never_a_leader"))
        if past_leader is not None:
            self._set_field(self.need(name), ("past_leader", "never_a_leader"),
                            "past_leader" if past_leader else "never_a_leader")
        return f"{p.name} is {word}"

    def rename(self, name: str, new: str) -> str:
        p = self.need(name)
        new = _name(new)
        if self.find(new):
            raise ValueError(f"{self.name} already has a {new}")
        old = p.name
        lines = self.sf.doc.lines
        head, f, tail = self._fields(p.line)
        i = 1 if f[0].split()[:1] == ["sub_faction"] else 0
        f[i] = _put(f[i], new)
        self._write(p.line, head, f, tail)
        for r in self.relatives:
            head, f, tail = _split(lines[r.line])
            f = [_put(x, new) if x.strip() == old else x for x in f]
            self._write(r.line, head, f, tail)
        self.read()
        return f"{old} is now {new}"

    def add_record(self, name: str, sex: str, age: int, alive: bool = True, dead_for: Optional[int] = None,
                   past_leader: bool = False) -> str:
        name = _name(name)
        if self.find(name):
            raise ValueError(f"{self.name} already has a {name}")
        if sex not in ("male", "female"):
            raise ValueError("sex is male or female")
        age = _whole(age, "age")
        if alive and sex == "male" and age >= self.lim["manhood"]:
            raise ValueError(f"a living man of {self.lim['manhood']} or more must be a named character on the map; add "
                             "him there (the map editor, or a character line), then join him to the family")
        if past_leader and (alive or sex == "female"):
            raise ValueError("a past leader must be a man who is dead")
        years = f" {_whole(dead_for or 0, 'dead_for')}" if self.sf.game == "m2ex" or dead_for is not None else ""
        rex = "" if self.sf.game == "m2ex" else "command 0, influence 0, management 0, subterfuge 0, "
        text = (f"character_record\t\t{name}, \t{sex}, {rex}age {age}, {'alive' if alive else 'dead' + years}, "
                f"{'past_leader' if past_leader else 'never_a_leader'}")
        recs = [p.line for p in self.people if not p.on_map]
        if recs:
            at, block = max(recs) + 1, [text]
        elif self.relatives:
            at, block = self.relatives[0].line, [text, ""]
        else:
            chars = self.fac.characters
            at = max(chars[-1].stop if chars else 0, max([p.line + 1 for p in self.people if p.on_map] + [0]))
            at, block = (at or self.fac.stop), ["", text]
        self.sf.doc.insert(at, block)
        self.read()
        return f"added {name}"

    def remove_record(self, name: str) -> str:
        p = self.need(name)
        if p.on_map:
            raise ValueError(f"{p.name} is a character on the map; remove the character in the campaign editor")
        self._detach(p)
        p = self.need(name)
        self.sf.doc.delete(p.line, p.line + 1)
        self.read()
        return f"removed {p.name}"

    def _detach(self, p: Person) -> None:
        """Take a person off every relative line."""
        call = {p.name, p.label} - {""}
        for r in sorted(self.relatives, key=lambda r: -r.line):
            if r.names and r.names[0] in call:
                self.sf.doc.delete(r.line, r.line + 1)
            elif call & set(r.names):
                self._change_line(r, wife="none" if r.names[1] in call else None, drop=call)
        self.read()
        self._drop_empty()

    def _drop_empty(self) -> None:
        for r in sorted(self.relatives, key=lambda r: -r.line):
            if r.names[1:] == ["none"]:                          # a father alone says nothing
                self.sf.doc.delete(r.line, r.line + 1)
        self.read()

    def _change_line(self, r: Relative, wife: Optional[str] = None, drop=(), add: Optional[Tuple[int, str]] = None
                     ) -> None:
        head, f, tail = self._fields(r.line)
        if wife is not None:
            f[1] = _put(f[1], wife)
        f = f[:2] + [x for x in f[2:] if x.strip() not in drop]
        if add is not None:
            i, name = add
            pad = re.match(r"\s*", f[2] if len(f) > 3 else f[1]).group(0) or " "
            f.insert(2 + i, pad + name)
        if f[-1].strip() != "end":
            f.append(" end")
        self._write(r.line, head, f, tail)

    def _line_of(self, man: Person) -> Relative:
        """His relative line, made if he has none."""
        for r in self.relatives:
            if r.names and man.called(r.names[0]):
                return r
        text = f"relative \t{man.name}, \tnone, \tend"
        if self.relatives:
            at, block = self.relatives[-1].line + 1, [text]
        else:
            recs = [p.line + 1 for p in self.people if not p.on_map]
            chars = self.fac.characters
            at = max(recs) if recs else (chars[-1].stop if chars else self.fac.stop)
            block = ["", text]
        self.sf.doc.insert(at, block)
        self.read()
        return next(r for r in self.relatives if r.names[0] == man.name)

    def _head(self, name: str) -> Person:
        man = self.need(name)
        if man.sex != "male":
            raise ValueError(f"{man.name} is a woman; name the husband or father")
        if man.on_map and man.kind != "named character":
            raise ValueError(f"{man.name} is a {man.kind}; only named characters can have a family")
        if man.on_map is False and man.alive and (man.age or 0) < self.lim["manhood"]:
            raise ValueError(f"{man.name} is a child")
        return man

    def marry(self, husband: str, wife: str) -> str:
        man, woman = self._head(husband), self.need(wife)
        if woman.sex != "female":
            raise ValueError(f"{woman.name} is a man")
        if woman.on_map:
            raise ValueError(f"{woman.name} is a {woman.kind} on the map; a starting wife must be a character_record")
        for p in (man, woman):
            if p.spouse:
                raise ValueError(f"{p.name} is already married to {p.spouse.name}")
        if woman.age is not None and woman.alive and woman.age < self.lim["consent"]:
            raise ValueError(f"{woman.name} is {woman.age}; wives are at least {self.lim['consent']}")
        self._change_line(self._line_of(man), wife=woman.name)
        self.read()
        return f"{man.name} marries {woman.name}"

    def unmarry(self, name: str) -> str:
        p = self.need(name)
        if not p.spouse:
            raise ValueError(f"{p.name} isn't married")
        man = p if p.sex == "male" else p.spouse
        self._change_line(self._line_of(man), wife="none")
        self.read()
        self._drop_empty()
        return f"{p.name} is no longer married"

    def add_child(self, father: str, child: str) -> str:
        man, kid = self._head(father), self.need(child)
        if kid is man:
            raise ValueError("a man can't be his own father")
        up = man
        while up is not None:
            if up is kid:
                raise ValueError(f"{kid.name} is an ancestor of {man.name}")
            up = up.father
        ok = FAMILY_KINDS if self.sf.game == "m2ex" else FAMILY_KINDS[:1]
        if kid.on_map and kid.kind not in ok:
            raise ValueError(f"{kid.name} is a {kid.kind} and can't be in the family tree")
        if kid.father:
            raise ValueError(f"{kid.name} is already the child of {kid.father.name}")
        if len(man.children) >= self.lim["max_children"]:
            raise ValueError(f"{man.name} already has {len(man.children)} children; the most is "
                             f"{self.lim['max_children']}")
        if None not in (man.age, kid.age) and man.age - kid.age < self.lim["parent_gap"]:
            raise ValueError(f"{man.name} ({man.age}) must be at least {self.lim['parent_gap']} years older than "
                             f"{kid.name} ({kid.age})")
        r = self._line_of(man)
        kids = [self.find(n) for n in r.names[2:]]
        at = next((i for i, k in enumerate(kids) if k and None not in (k.age, kid.age) and k.age < kid.age), len(kids))
        self._change_line(r, add=(at, kid.name))
        self.read()
        return f"{kid.name} is a child of {man.name}"

    def remove_child(self, child: str) -> str:
        kid = self.need(child)
        if not kid.father:
            raise ValueError(f"{kid.name} has no father here")
        dad = kid.father
        self._change_line(self._line_of(dad), drop={kid.name, kid.label} - {""})
        self.read()
        self._drop_empty()
        return f"{kid.name} is no longer a child of {dad.name}"

    def sort_children(self, father: str) -> str:
        """Eldest first, as the game wants them."""
        man = self._head(father)
        r = self._line_of(man)
        head, f, tail = self._fields(r.line)
        kids = [i for i in range(2, len(f)) if f[i].strip() not in ("", "end")]
        names = sorted((f[i].strip() for i in kids),
                       key=lambda n: -((self.find(n).age or 0) if self.find(n) else -1))
        for i, n in zip(kids, names):
            f[i] = _put(f[i], n)
        self._write(r.line, head, f, tail)
        self.read()
        return f"{man.name}'s children run eldest first"

    def tree(self) -> List[str]:
        """The family as indented lines, for reading."""
        out: List[str] = []
        done = set()

        def one(p: Person, depth: int) -> None:
            if id(p) in done:
                return
            done.add(id(p))
            bits = [str(p.age) if p.age is not None else "?"] + ([p.role.replace("_", " ")] if p.role else []) + \
                   ([] if p.alive else ["dead"])
            text = f"{p.name} ({', '.join(bits)})"
            if p.spouse:
                done.add(id(p.spouse))
                s = p.spouse
                text += f" + {s.name} ({s.age if s.age is not None else '?'}{'' if s.alive else ', dead'})"
            out.append("    " * depth + text)
            for k in p.children or (p.spouse.children if p.spouse else []):
                one(k, depth + 1)
        tree = [p for p in self.people if not p.on_map or p.kind in FAMILY_KINDS]
        for p in tree:
            if not p.father and not (p.spouse and (p.sex == "female" or p.spouse.father)) and (p.children or p.spouse):
                one(p, 0)
        for p in tree:
            if id(p) not in done:
                one(p, 0)
                if p.role != "leader":
                    out[-1] += " - on no relative line"
        return out


def _whole(v, what: str) -> int:
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise ValueError(f"{what} must be a whole number, not {v!r}")
    if n < 0:
        raise ValueError(f"{what} can't be below 0")
    return n


def _name(name: str) -> str:
    n = " ".join(str(name).split())
    if not n or re.search(r"[,;{}]", n) or n in ("end", "none"):
        raise ValueError(f"{name!r} can't be a name")
    return n


OPS = {
    "set_age": (("person", "age"), lambda f, o: f.set_age(o["person"], o["age"])),
    "set_role": (("person", "role"), lambda f, o: f.set_role(o["person"], o["role"])),
    "set_portrait": (("person", "portrait"), lambda f, o: f.set_portrait(o["person"], o["portrait"])),
    "set_life": (("person", "alive"), lambda f, o: f.set_life(o["person"], bool(o["alive"]), o.get("dead_for"),
                                                              o.get("past_leader"))),
    "rename": (("person", "name"), lambda f, o: f.rename(o["person"], o["name"])),
    "add_person": (("name", "sex", "age"), None),
    "remove_person": (("person",), lambda f, o: f.remove_record(o["person"])),
    "marry": (("husband", "wife"), lambda f, o: f.marry(o["husband"], o["wife"])),
    "unmarry": (("person",), lambda f, o: f.unmarry(o["person"])),
    "add_child": (("father", "child"), lambda f, o: f.add_child(o["father"], o["child"])),
    "remove_child": (("child",), lambda f, o: f.remove_child(o["child"])),
    "sort_children": (("father",), lambda f, o: f.sort_children(o["father"])),
}


def apply_op(f: Family, op: dict) -> str:
    kind = op.get("op") if isinstance(op, dict) else None
    if kind not in OPS:
        raise ValueError(f"op is one of {', '.join(OPS)}")
    missing = [k for k in OPS[kind][0] if k not in op]
    if missing:
        raise ValueError(f"{kind}: needs {', '.join(missing)}")
    if kind == "add_person":
        said = f.add_record(op["name"], op["sex"], op["age"], bool(op.get("alive", True)), op.get("dead_for"),
                            bool(op.get("past_leader")))
        if op.get("father"):
            said += "; " + f.add_child(op["father"], op["name"])
        if op.get("husband"):
            said += "; " + f.marry(op["husband"], op["name"])
        return said
    return OPS[kind][1](f, op)




def ops_for(people: List[dict], rows: List[dict]) -> List[dict]:
    """The operations that turn the people family_show listed into the rows of an edited table. A row has was
    (the name it had, empty for a new person), name, sex, age, life ("alive", "dead" or "dead 5"), role, father,
    spouse, portrait and remove."""
    old = {p["name"]: p for p in people}
    gone, cut, plain, add, join, last = [], [], [], [], [], []
    new_name = {r["was"]: r["name"].strip() for r in rows if r.get("was") and not r.get("remove")}

    def ref(n):                                     # what the table calls someone, once the renames are done
        return new_name.get(n, n)
    sex = {r["name"].strip(): r.get("sex") for r in rows}
    wed = set()
    for r in rows:
        was, name = r.get("was") or "", r["name"].strip()
        p = old.get(was)
        if r.get("remove"):
            if p:
                gone.append({"op": "remove_person", "person": was})
            continue
        if not name and not p:
            continue
        dad, mate = ref((r.get("father") or "").strip()), ref((r.get("spouse") or "").strip())
        life = (r.get("life") or "alive").split()
        dead = {"alive": life[0] == "alive", **({"dead_for": life[1]} if len(life) > 1 else {})}
        role = (r.get("role") or "").strip()
        if p is None:
            if not str(r.get("age") or "").strip():
                raise ValueError(f"give {name} an age")
            add.append({"op": "add_person", "name": name, "sex": r.get("sex") or "male", "age": r.get("age"), **dead,
                        **({"past_leader": True} if role == "past_leader" else {})})
        else:
            if name != was:
                plain.append({"op": "rename", "person": was, "name": name})
            if str(r.get("age", "")).strip() not in ("", str(p["age"])):
                plain.append({"op": "set_age", "person": name, "age": r["age"]})
            had = "alive" if p["alive"] else " ".join(["dead"] + ([str(p["dead_for"])] if "dead_for" in p else []))
            past = (role == "past_leader") != (p["role"] == "past_leader")
            if not p["on_map"] and (" ".join(life) != had or past):
                plain.append({"op": "set_life", "person": name, **dead,
                              **({"past_leader": role == "past_leader"} if past else {})})
            if role != p["role"] and "past_leader" not in (role, p["role"]):
                (last if role else cut).append({"op": "set_role", "person": name if role else was,
                                                "role": role or None})
            if (r.get("portrait") or "").strip() != p.get("portrait", ""):
                last.append({"op": "set_portrait", "person": name, "portrait": (r.get("portrait") or "").strip()
                             or None})
        was_dad = ref(p["father"]) if p and p["father"] else ""
        if dad != was_dad:
            if was_dad and not any(g["person"] == p["father"] for g in gone):
                cut.append({"op": "remove_child", "child": was})
            if dad:
                join.append({"op": "add_child", "father": dad, "child": name})
        was_mate = ref(p["spouse"]) if p and p["spouse"] else ""
        if mate != was_mate:
            if was_mate and frozenset((was, p["spouse"])) not in wed:
                wed.add(frozenset((was, p["spouse"])))
                cut.append({"op": "unmarry", "person": was})
            if mate and frozenset((name, mate)) not in wed:
                wed.add(frozenset((name, mate)))
                man, woman = (name, mate) if (r.get("sex") or sex.get(name)) == "male" else (mate, name)
                join.insert(0, {"op": "marry", "husband": man, "wife": woman})
    taken = {g["person"] for g in gone}
    cut = [c for c in cut if not (c["op"] in ("unmarry", "remove_child") and _cut_already(old, c, taken))]
    return cut + gone + plain + add + join + last


def _cut_already(old: Dict[str, dict], op: dict, taken) -> bool:
    """A tie that goes anyway because the other person is removed."""
    p = old[op.get("person") or op.get("child")]
    return (p["spouse"] if op["op"] == "unmarry" else p["father"]) in taken
