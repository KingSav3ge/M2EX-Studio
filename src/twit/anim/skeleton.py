"""descr_skeleton.txt (and descr_skeleton_ex.txt, descr_engine_skeleton.txt):
read the way the engine reads it, and changed a line at a time.

The engine's reader (ANIM_DB_TEMPLATE::open in the REX/M2EX source, read
for facts) is strict about order, and TWIT follows it step by step so it can
say what the game will do with each line:

* Medieval II / M2EX: ``Version N`` lines are skipped; then each skeleton is
  ``type <id>`` followed, in this order and each optional, by
  ``reference_points <file>``, ``suppress_refpoints_warning``, ``scale <f>``,
  ``force_hit_positions_to_cylinder``, ``parent <id>``,
  ``remove_attack_anims``, ``variant_skeleton <id>``, ``no_deltas``. A
  header word out of that order is not read as one: it falls into the next
  step, which reads the strike settings (``strike_directions`` 5 angles,
  ``strike_heights`` 4, ``strike_distances`` 5, ``in_awareness``,
  ``in_zone``, ``in_centre``) and passes over any other line until
  ``locomotion_table <id>`` or the first ``anim``. Then come the ``anim``
  lines, one after another. After them the next line must be ``type``
  (or ``Version``): anything else stops the whole file.
* Rome / REX: ``type``, then ``scale``, ``force_hit_positions_to_cylinder``,
  then the ``anim`` lines. REX has no Version line.
* An anim line is ``anim <slot> <file>`` and its options. The file name runs
  to a tab, a comma or the end of the line (spaces belong to it). Words are
  split at spaces, tabs, commas and colons, so ``-if:18`` and ``-if 18`` are
  the same. Options are read in a fixed order, each once: ``-evade`` or
  ``-parry`` (M2 only), ``-prob N`` (M2 only), ``-fr``, ``-id X Y Z``,
  ``-if FRAME``, ``-mintd DEG``, ``-maxtd DEG``, ``-ld X Y Z``,
  ``-evt FILE``. The reader stops at the first word that isn't the next
  option it looks for, so an option out of order, a typo such as
  ``--id``, and everything after them are ignored without a word in the log.
  In the source TWIT read (M2EX at 51f3291), the reader doesn't step past
  the number after ``-prob``, so nothing after ``-prob N`` on a line is read.
* An unknown slot word, a type id used twice, or a ``parent`` that isn't
  defined above stops the file; the game then fails to load its animations.
  A .cas file that can't be loaded drops that skeleton type only (M2EX
  logs "skipping this skeleton type").

Written for this project.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Dict, List, Optional, Tuple

from ..formats.text import TextDoc

WS = set(" \t\0\r,:")
PE = set(",\t\0\r\n;")

M2_HEADER = ("reference_points", "suppress_refpoints_warning", "scale", "force_hit_positions_to_cylinder",
             "parent", "remove_attack_anims", "variant_skeleton", "no_deltas")
M2_TAKES_VALUE = {"reference_points", "scale", "parent", "variant_skeleton"}
STRIKE = {"strike_directions": 5, "strike_heights": 4, "strike_distances": 5, "in_awareness": 1, "in_zone": 1,
          "in_centre": 1}
RTW_HEADER = ("scale", "force_hit_positions_to_cylinder")
M2_PARAMS = ("-evade|-parry", "-prob", "-fr", "-id", "-if", "-mintd", "-maxtd", "-ld", "-evt")
RTW_PARAMS = ("-fr", "-id", "-if", "-mintd", "-maxtd", "-ld", "-evt")
PARAM_ARGS = {"-evade": 0, "-parry": 0, "-prob": 1, "-fr": 0, "-id": 3, "-if": 1, "-mintd": 1, "-maxtd": 1,
              "-ld": 3, "-evt": "phrase"}


def _code(line: str) -> str:
    """The line up to a comment."""
    i = line.find(";")
    return line if i < 0 else line[:i]


def words(text: str) -> List[Tuple[int, str]]:
    """(start, word) for each word, split as the engine splits them."""
    out, i, n = [], 0, len(text)
    while i < n:
        while i < n and text[i] in WS:
            i += 1
        if i >= n:
            break
        j = i
        while j < n and text[j] not in WS:
            j += 1
        out.append((i, text[i:j]))
        i = j
    return out


def phrase_at(text: str, i: int) -> Tuple[str, int]:
    """The phrase starting at i (up to a tab, comma or line end, trailing spaces dropped) and where the next
    word starts after it."""
    j = i
    while j < len(text) and text[j] not in PE:
        j += 1
    ph = text[i:j].rstrip(" \t\r")
    k = j
    while k < len(text) and text[k] in WS:
        k += 1
    return ph, k


@dataclass
class Param:
    name: str
    args: List[str]


@dataclass
class AnimLine:
    line: int                       # 0-based line in the file
    slot: str
    cas: str
    params: List[Param] = field(default_factory=list)
    ignored: str = ""               # the text after the options the engine read, which it doesn't read
    why_ignored: str = ""
    known_slot: bool = True

    def param(self, name: str) -> Optional[Param]:
        return next((p for p in self.params if p.name == name), None)

    @property
    def evt(self) -> Optional[str]:
        p = self.param("-evt")
        return p.args[0] if p else None

    @property
    def impact_frame(self) -> Optional[int]:
        p = self.param("-if")
        try:
            return int(float(p.args[0])) if p else None
        except (ValueError, IndexError):
            return None


@dataclass
class SkelType:
    name: str
    line: int
    end: int = 0                    # one past its last line
    header: Dict[str, Tuple[str, int]] = field(default_factory=dict)   # word -> (value, line)
    strike: Dict[str, Tuple[List[str], int]] = field(default_factory=dict)
    locomotion_table: Optional[str] = None
    anims: List[AnimLine] = field(default_factory=list)
    passed_over: List[Tuple[int, str]] = field(default_factory=list)   # lines the reader skips inside the type

    @property
    def parent(self) -> Optional[str]:
        v = self.header.get("parent")
        return v[0] if v else None

    @property
    def variant(self) -> Optional[str]:
        v = self.header.get("variant_skeleton")
        return v[0] if v else None

    @property
    def scale(self) -> float:
        v = self.header.get("scale")
        try:
            return float(v[0]) if v else 1.0
        except ValueError:
            return 1.0

    def slots(self) -> Dict[str, List[AnimLine]]:
        out: Dict[str, List[AnimLine]] = {}
        for a in self.anims:
            out.setdefault(a.slot, []).append(a)
        return out


@dataclass
class Issue:
    line: int
    severity: str
    code: str
    message: str


@dataclass
class SkeletonFile:
    kind: str                        # battle / engine
    game: str                        # m2ex / rex
    version: Optional[int] = None
    version_line: Optional[int] = None
    types: List[SkelType] = field(default_factory=list)
    issues: List[Issue] = field(default_factory=list)
    stops_at: Optional[int] = None   # the line where the engine stops reading the file

    def type(self, name: str) -> Optional[SkelType]:
        """The type of that id. Ids are matched with their case, as the engine does."""
        return next((t for t in self.types if t.name == name), None)

    def names(self) -> List[str]:
        return [t.name for t in self.types]

    def cas_files(self) -> Dict[str, List[Tuple[str, int]]]:
        """Every .cas named, with the types and lines naming it."""
        out: Dict[str, List[Tuple[str, int]]] = {}
        for t in self.types:
            for a in t.anims:
                out.setdefault(a.cas, []).append((t.name, a.line))
        return out


def _read_params(rest: str, game: str) -> Tuple[List[Param], str, str]:
    """The options the engine reads from what follows the file name, and the text it leaves unread."""
    order = M2_PARAMS if game != "rex" else RTW_PARAMS
    ws = words(rest)
    k = 0
    params: List[Param] = []
    stuck = ""

    def at(i):
        return ws[i][1] if i < len(ws) else None

    for want in order:
        w = at(k)
        if w is None:
            break
        names = want.split("|")
        if w not in names:
            continue
        name = w
        n = PARAM_ARGS[name]
        if n == "phrase":
            start = ws[k + 1][0] if k + 1 < len(ws) else len(rest)
            ph, _ = phrase_at(rest, start)
            params.append(Param(name, [ph]))
            k = len(ws)
            # what follows the phrase on the line is not read
            tail = rest[start + len(ph):]
            if tail.strip(" \t\r,"):
                stuck = "text after the -evt file name"
            break
        args = [x for x in (at(k + 1 + j) for j in range(n)) if x is not None]
        params.append(Param(name, args))
        if name == "-prob":
            # the reader takes the number without stepping past it (engine source at 51f3291), so the number
            # stands where the next option is looked for and nothing after it on the line is read
            after = ws[k + 2][0] if k + 2 < len(ws) else None
            left = rest[after:].strip() if after is not None else ""
            return params, left, ("the reader doesn't step past the number after -prob" if left else "")
        k += 1 + n
    left = ""
    why = ""
    if k < len(ws):
        left = rest[ws[k][0]:].strip()
        w = ws[k][1]
        if w in PARAM_ARGS and w in [p for x in order for p in x.split("|")]:
            seen = [p.name for p in params]
            why = f"{w} is out of order (options are read as {' '.join(order)})" if w not in seen else \
                f"{w} is given twice"
        elif w.startswith("-"):
            why = f"'{w}' isn't an option the engine knows"
        else:
            why = f"'{w}' isn't an option"
    elif stuck:
        why = stuck
    return params, left, why


def parse(doc: TextDoc, game: str = "m2ex", kind: str = "battle", slot_words: Optional[set] = None) -> SkeletonFile:
    """Read a skeleton file as the engine would, keeping line numbers. slot_words: the anim names the engine
    knows (from the shipped catalogue when None)."""
    if slot_words is None:
        from . import engine_scan
        slot_words = set(engine_scan.words(game, kind))
    out = SkeletonFile(kind, game)
    lines = doc.lines
    n = len(lines)

    def code(i):
        return _code(lines[i]) if i < n else ""

    def first(i):
        ws = words(code(i))
        return ws[0][1] if ws else None

    def nxt(i):
        i += 1
        while i < n and not words(code(i)):
            i += 1
        return i

    i = nxt(-1)
    seen: Dict[str, int] = {}
    while i < n:
        w = first(i)
        if w == "Version" and game != "rex":
            ws = words(code(i))
            if len(ws) > 1 and out.version is None:
                try:
                    out.version = int(float(ws[1][1]))
                except ValueError:
                    out.issues.append(Issue(i, "error", "anim.version", f"'Version {ws[1][1]}' isn't a number."))
                out.version_line = i
            i = nxt(i)
            continue
        if w != "type":
            out.issues.append(Issue(i, "fatal", "anim.expected_type",
                                    f"The engine expects 'type <id>' here and finds '{w}': it stops reading the file "
                                    "and the game's animations fail to load."))
            out.stops_at = i
            break
        ws = words(code(i))
        if len(ws) < 2:
            out.issues.append(Issue(i, "fatal", "anim.type_no_name", "'type' without a skeleton name."))
            out.stops_at = i
            break
        t = SkelType(ws[1][1], i)
        i = nxt(i)
        if kind == "battle" and game != "rex":
            # the optional header words, each read only in its turn
            for word in M2_HEADER:
                if first(i) == word:
                    wsi = words(code(i))
                    val = wsi[1][1] if word in M2_TAKES_VALUE and len(wsi) > 1 else ""
                    if word == "reference_points" and len(wsi) > 1:
                        val, _ = phrase_at(code(i), wsi[1][0])
                    t.header[word] = (val, i)
                    i = nxt(i)
            while i < n and first(i) not in ("locomotion_table", "anim"):
                fw = first(i)
                if fw in STRIKE:
                    t.strike[fw] = ([x for _s, x in words(code(i))[1:]], i)
                else:
                    t.passed_over.append((i, fw or ""))
                    if fw == "type":
                        break
                i = nxt(i)
            if first(i) == "locomotion_table":
                wsi = words(code(i))
                t.locomotion_table = wsi[1][1] if len(wsi) > 1 else ""
                i = nxt(i)
        else:
            for word in RTW_HEADER if kind == "battle" else ("scale", "force_hit_positions_to_cylinder"):
                if first(i) == word:
                    wsi = words(code(i))
                    t.header[word] = (wsi[1][1] if word == "scale" and len(wsi) > 1 else "", i)
                    i = nxt(i)
        # the type itself
        if t.name in seen:
            out.issues.append(Issue(t.line, "fatal", "anim.duplicate_type",
                                    f"Skeleton type '{t.name}' is defined twice (first on line {seen[t.name] + 1}): "
                                    "the engine stops reading the file here."))
            out.stops_at = t.line
            out.types.append(t)
            t.end = i
            break
        seen[t.name] = t.line
        if t.parent and t.parent not in seen:
            out.issues.append(Issue(t.header["parent"][1], "fatal", "anim.parent_unknown",
                                    f"'{t.name}' inherits from '{t.parent}', which isn't defined above it: the "
                                    "engine stops reading the file here."))
            out.stops_at = t.header["parent"][1]
        while i < n and first(i) == "anim":
            c = code(i)
            ws = words(c)
            slot = ws[1][1] if len(ws) > 1 else ""
            cas_text, rest_at = phrase_at(c, ws[2][0]) if len(ws) > 2 else ("", len(c))
            params, left, why = _read_params(c[rest_at:], game) if len(ws) > 2 else ([], "", "")
            a = AnimLine(i, slot, cas_text, params, left, why, slot in slot_words)
            t.anims.append(a)
            if not a.known_slot and out.stops_at is None:
                out.issues.append(Issue(i, "fatal", "anim.unknown_slot",
                                        f"'{slot}' isn't an animation the engine knows: it stops reading the file "
                                        "here and the game's animations fail to load."
                                        + _near(slot, slot_words)))
                out.stops_at = i
            i = nxt(i)
        t.end = i
        out.types.append(t)
        if out.stops_at is not None:
            break
    return out


def _near(word: str, known: set) -> str:
    import difflib
    m = difflib.get_close_matches(word, sorted(known), 2, 0.75)
    return f" Did you mean {' or '.join(repr(x) for x in m)}?" if m else ""


# ---------------------------------------------------------------------------
# changes: each edits the document in place and returns what it did

def _fmt_anim(slot: str, cas: str, params: str = "") -> str:
    return f"\tanim\t\t{slot}\t\t{cas}" + (f"\t\t{params}" if params else "")


def set_anim(doc: TextDoc, sf: SkeletonFile, type_name: str, slot: str, cas: Optional[str] = None,
             params: Optional[str] = None, add: bool = False, index: int = 0) -> str:
    """Point a slot of a type at another .cas and/or give it other options. With add, a further line for the
    slot is added (several clips for one slot are picked from at random)."""
    t = _type(sf, type_name)
    have = [a for a in t.anims if a.slot == slot]
    if have and not add:
        a = have[min(index, len(have) - 1)]
        c = _code(doc.lines[a.line])
        comment = doc.lines[a.line][len(c):]
        ws = words(c)
        lead = c[:ws[0][0]]
        new_cas = cas if cas is not None else a.cas
        _ph, rest_at = phrase_at(c, ws[2][0]) if len(ws) > 2 else ("", len(c))
        new_params = params if params is not None else c[rest_at:].strip()
        line = lead + f"anim\t\t{slot}\t\t{new_cas}" + (f"\t\t{new_params}" if new_params else "")
        doc.set(a.line, line + (("\t" + comment.lstrip()) if comment.strip() else ""))
        return f"{t.name}: {slot} now {new_cas}" + (f" ({new_params})" if new_params else "")
    if cas is None:
        raise ValueError(f"'{t.name}' has no {slot} line; give the .cas file to add one")
    at = (have[-1].line + 1) if have else (t.anims[-1].line + 1 if t.anims else t.end)
    doc.insert(at, [_fmt_anim(slot, cas, params or "")])
    return f"{t.name}: added {slot} {cas}"


def remove_anim(doc: TextDoc, sf: SkeletonFile, type_name: str, slot: str, index: Optional[int] = None) -> str:
    t = _type(sf, type_name)
    have = [a for a in t.anims if a.slot == slot]
    if not have:
        raise ValueError(f"'{t.name}' has no {slot} line")
    gone = have if index is None else [have[index]]
    for a in sorted(gone, key=lambda x: -x.line):
        doc.delete(a.line, a.line + 1)
    return f"{t.name}: removed {len(gone)} {slot} line(s)"


def set_header(doc: TextDoc, sf: SkeletonFile, type_name: str, word: str, value: Optional[str]) -> str:
    """Set (or with value None, remove) a header line such as scale, parent or variant_skeleton, placed in the
    order the engine reads them."""
    t = _type(sf, type_name)
    order = M2_HEADER if sf.game != "rex" else RTW_HEADER
    if word not in order:
        raise ValueError(f"header words are {', '.join(order)}")
    if word in t.header:
        ln = t.header[word][1]
        if value is None:
            doc.delete(ln, ln + 1)
            return f"{t.name}: {word} removed"
        lead = re.match(r"\s*", doc.lines[ln]).group(0)
        doc.set(ln, lead + (f"{word}\t\t{value}" if value != "" else word))
        return f"{t.name}: {word} {value}".rstrip()
    if value is None:
        return f"{t.name} has no {word}"
    # after the last header word that comes before this one
    at = t.line + 1
    for w in order[:order.index(word)]:
        if w in t.header:
            at = t.header[w][1] + 1
    doc.insert(at, [(f"{word}\t\t{value}" if value != "" else word)])
    return f"{t.name}: {word} {value}".rstrip()


def add_type(doc: TextDoc, sf: SkeletonFile, name: str, parent: Optional[str] = None,
             copy_from: Optional[str] = None, after: Optional[str] = None,
             anims: Optional[List[Tuple[str, str, str]]] = None) -> str:
    """A new skeleton type: empty but for its parent (inheriting every clip it doesn't set), or a copy of
    another type's lines under a new name. anims: (slot, cas, options) lines to put in it."""
    if sf.type(name):
        raise ValueError(f"there already is a type '{name}'")
    if parent and not sf.type(parent) and sf.kind == "battle":
        raise ValueError(f"no type '{parent}' to inherit from in this file")
    if copy_from:
        src = _type(sf, copy_from)
        body = list(doc.lines[src.line:src.end])
        body[0] = re.sub(r"(type\s+)\S+", lambda m: m.group(1) + name, body[0], count=1)
        while body and not words(_code(body[-1])):
            body.pop()
        new = [""] + body
    else:
        new = ["", f"type\t\t{name}"]
        if parent:
            new.append(f"parent\t\t{parent}")
    for slot, cas, params in anims or []:
        new.append(_fmt_anim(slot, cas, params))
    if not copy_from and not parent and not anims:
        raise ValueError("a new type needs a parent, a type to copy, or anim lines")
    anchor = _type(sf, after) if after else (_type(sf, parent) if parent else None)
    at = anchor.end if anchor else len(doc.lines)
    if anchor:
        while at > anchor.line and not words(_code(doc.lines[at - 1])):
            at -= 1
    doc.insert(at, new)
    return f"added type {name}" + (f" inheriting from {parent}" if parent else "") + \
        (f", a copy of {copy_from}" if copy_from else "")


def rename_type(doc: TextDoc, sf: SkeletonFile, old: str, new: str) -> str:
    t = _type(sf, old)
    if sf.type(new):
        raise ValueError(f"there already is a type '{new}'")
    doc.set(t.line, re.sub(r"(type\s+)\S+", lambda m: m.group(1) + new, doc.lines[t.line], count=1))
    n = 0
    for u in sf.types:
        for word in ("parent", "variant_skeleton"):
            v = u.header.get(word)
            if v and v[0] == t.name:
                doc.set(v[1], doc.lines[v[1]].replace(v[0], new, 1))
                n += 1
    return f"type {old} renamed {new}" + (f" ({n} parent/variant line(s) follow it)" if n else "")


def remove_type(doc: TextDoc, sf: SkeletonFile, name: str) -> str:
    t = _type(sf, name)
    users = [u.name for u in sf.types if u.parent == t.name]
    if users:
        raise ValueError(f"{', '.join(users)} inherit from '{t.name}': change them first")
    doc.delete(t.line, t.end)
    return f"removed type {t.name} ({len(t.anims)} anim lines)"


def set_version(doc: TextDoc, sf: SkeletonFile, version: int) -> str:
    if sf.game == "rex":
        raise ValueError("Rome's descr_skeleton.txt has no Version line")
    if sf.version_line is not None:
        lead = re.match(r"\s*", doc.lines[sf.version_line]).group(0)
        doc.set(sf.version_line, f"{lead}Version {version}")
    else:
        first_type = sf.types[0].line if sf.types else len(doc.lines)
        doc.insert(first_type, [f"Version {version}", ""])
    return f"Version {sf.version} to {version}"


def _type(sf: SkeletonFile, name: str) -> SkelType:
    t = sf.type(name)
    if t is None:
        raise ValueError(f"no skeleton type '{name}' in this file")
    return t


def fix_params(doc: TextDoc, sf: SkeletonFile, line: int, game: str = "m2ex") -> Optional[str]:
    """Put an anim line's options in the order the engine reads them, fixing a doubled dash (--id), so every
    option on it is read. Returns what changed, or None."""
    c = _code(doc.lines[line])
    ws = words(c)
    if len(ws) < 3:
        return None
    _ph, rest_at = phrase_at(c, ws[2][0])
    rest = c[rest_at:]
    order = M2_PARAMS if game != "rex" else RTW_PARAMS
    flat = [p for x in order for p in x.split("|")]
    # gather options wherever they stand
    got: Dict[str, List[str]] = {}
    toks = words(rest)
    k = 0
    while k < len(toks):
        w = toks[k][1]
        w2 = "-" + w.lstrip("-") if w.startswith("--") else w
        if w2 in flat and w2 not in got:
            n = PARAM_ARGS[w2]
            if n == "phrase":
                start = toks[k + 1][0] if k + 1 < len(toks) else len(rest)
                ph, _ = phrase_at(rest, start)
                got[w2] = [ph]
                k = len(toks)
                break
            got[w2] = [toks[k + 1 + j][1] for j in range(n) if k + 1 + j < len(toks)]
            k += 1 + n
        else:
            return None        # a word TWIT can't place: leave the line alone
    parts = []
    for name in flat:
        if name in got:
            a = got[name]
            if name in ("-id", "-ld"):
                parts.append(f"{name}:{','.join(a)}")
            elif name in ("-if", "-evt"):
                parts.append(f"{name}:{a[0]}" if a else name)
            elif a:
                parts.append(f"{name} {' '.join(a)}")
            else:
                parts.append(name)
    new_rest = "\t".join(parts)
    if new_rest.split() == rest.strip().split():
        return None
    comment = doc.lines[line][len(c):]
    doc.set(line, c[:rest_at].rstrip(" \t") + "\t\t" + new_rest + (("\t" + comment.lstrip()) if comment.strip() else ""))
    return new_rest
