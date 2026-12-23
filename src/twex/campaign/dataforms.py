"""Data forms: mercenaries, rebels, events, religions, cultures, mounts, resources, names, guilds and disasters.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Some ideas for the forms come from Mylae's M2TW Mod Editor, https://m2tw-editor.base44.app (ideas only).
Written for TWEX; no code, text or layout of either is used.

A DataForm holds one file. Its entries are blocks (a pool, a rebel_type, a mount ...) and every line of an entry is
a row: its key, its value, the parts of the value, and what it means (formschema). Edits replace the words
concerned; comments, tabs and lines TWEX doesn't know stay exactly as they are.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Dict, List, Optional, Tuple

from ..formats.text import TextDoc, indent_of, read_text, strip_comment
from ..studio.edit.dataedit import split_line
from ..studio.edit.dataschema import is_number
from . import formschema as fs

HEAD = "(before the first entry)"


@dataclass
class Row:
    line: int                                   # 0-based
    key: str
    index: int                                  # 1 for the first line with this key in the entry
    value: str
    start: int                                  # where the value is in the line
    stop: int
    comment: str = ""
    spec: Optional[fs.F] = None                 # None: a line TWEX doesn't know
    parts: Dict[str, Tuple[str, int, int]] = field(default_factory=dict)     # name -> text, start, stop

    def as_dict(self) -> dict:
        d = {"line": self.line + 1, "key": self.key, "index": self.index, "value": self.value,
             "known": self.spec is not None,
             "pick": (self.spec.refers or (self.key if self.spec.choices else "")) if self.spec else "",
             "help": self.spec.help if self.spec else "TWEX doesn't know this line; it is kept as it is."}
        if self.parts:
            d["parts"] = {k: v[0] for k, v in self.parts.items()}
        if self.comment:
            d["comment"] = self.comment
        return d


@dataclass
class Entry:
    name: str                                   # with #2, #3 ... when the file has the name more than once
    start: int
    stop: int


def _keyed(text: str, base: int, keys) -> Dict[str, Tuple[str, int, int]]:
    """The parts of a unit line whose values follow keywords: name, then keyword value ..."""
    word = "|".join(keys)
    m = re.search(rf",|\s(?=(?:{word})(?:\s|$))", text)
    end = m.start() if m else len(text)
    name = text[:end].rstrip()
    out = {"name": (name, base, base + len(name))}
    pos = end
    rx = re.compile(rf"(?<![^\s,])({word})(?![^\s,])")
    while True:
        m = rx.search(text, pos)
        if not m:
            break
        k = m.group(1)
        at = m.end()
        v = re.compile(r"\s*(\{[^}]*\}|[^\s,]+\s*-\s*[^\s,]+|[^\s,]+)" if k == "replenish" or k in ("religions", "events")
                       else r"\s*([^\s,]+)").match(text, at)
        if k == "crusading" or not v:
            out.setdefault(k, (k, base + m.start(), base + m.end()))
            pos = at
            continue
        out.setdefault(k, (v.group(1), base + v.start(1), base + v.end(1)))
        pos = v.end()
    return out


def parts_of(spec: Optional[fs.F], value: str, base: int) -> Dict[str, Tuple[str, int, int]]:
    if spec is None:
        return {}
    if spec.layout == "merc":
        return _keyed(value, base, fs.MERC_KEYS)
    if spec.layout == "rebel":
        return _keyed(value, base, fs.REBEL_KEYS)
    if not spec.parts:
        return {}
    out: Dict[str, Tuple[str, int, int]] = {}
    rx = r"[^,]*[^,\s]" if spec.layout == "comma" else r"[^\s,]+"
    for n, m in enumerate(re.finditer(rx, value)):
        lead = len(m.group(0)) - len(m.group(0).lstrip())
        name = spec.parts[n] if n < len(spec.parts) else f"extra {n - len(spec.parts) + 1}"
        out[name] = (m.group(0).strip(), base + m.start() + lead, base + m.end())
    return out


class DataForm:
    def __init__(self, form: fs.Form, doc: TextDoc, game: str):
        self.form, self.doc, self.game = form, doc, game
        self.read()

    # -- reading ----------------------------------------------------------------------------
    def read(self) -> None:
        lines = self.doc.lines
        rx = re.compile(self.form.header)
        until = re.compile(self.form.until) if self.form.until else None
        starts: List[Tuple[int, str]] = []
        end = len(lines)
        for i, raw in enumerate(lines):
            t = strip_comment(raw).strip()
            if until and until.match(t):
                end = i
                break
            m = rx.match(t)
            if m:
                starts.append((i, " ".join(m.group(1).split())))
        self.entries: List[Entry] = []
        count: Dict[str, int] = {}
        for k, (i, name) in enumerate(starts):
            stop = starts[k + 1][0] if k + 1 < len(starts) else end
            while stop - 1 > i and not strip_comment(lines[stop - 1]).strip():
                stop -= 1
            count[name] = count.get(name, 0) + 1
            self.entries.append(Entry(name if count[name] == 1 else f"{name}#{count[name]}", i, stop))
        self.end = end

    def names(self) -> List[str]:
        return [e.name for e in self.entries]

    def entry(self, name: str) -> Entry:
        if name == HEAD:
            first = self.entries[0].start if self.entries else self.end
            return Entry(HEAD, -1, first)
        want = " ".join(str(name).split())
        hits = [e for e in self.entries if e.name == want]
        if not hits and self.form.key == "names":               # "england" finds "england, normandy"
            hits = [e for e in self.entries if want in re.split(r"[\s,]+", e.name)]
        if not hits and self.form.key == "events":              # the label alone
            hits = [e for e in self.entries if e.name.split()[-1] == want]
        if not hits and self.form.key == "religions":
            hits = [e for e in self.entries if e.name == f"religion {want}"]
        if len(hits) != 1:
            raise ValueError(f"{self.form.file} has " + (f"{len(hits)} entries that could be {name!r}: "
                             + ", ".join(e.name for e in hits[:5]) if hits else f"no {name!r}"))
        return hits[0]

    def spec(self, key: str, cls: str = "") -> Optional[fs.F]:
        hits = [f for f in self.form.fields if f.key == key and self.game in f.games]
        return next((f for f in hits if not f.classes or cls in f.classes), None)

    def _class(self, e: Entry) -> str:
        """A mount's class."""
        if self.form.key == "mounts":
            for i in range(e.start + 1, e.stop):
                w = strip_comment(self.doc.lines[i]).split()
                if w[:1] == ["class"] and len(w) > 1:
                    return w[1]
        return ""

    def rows(self, name: str) -> List[Row]:
        e = self.entry(name)
        lines, cls = self.doc.lines, self._class(e)
        out: List[Row] = []
        seen: Dict[str, int] = {}
        path: List[str] = []
        last = ""

        def add(i, key, value, start, comment, spec):
            seen[key] = seen.get(key, 0) + 1
            out.append(Row(i, key, seen[key], value, start, start + len(value), comment, spec,
                           parts_of(spec, value, start)))
        section = ""
        for i in range(e.start + 1, e.stop):
            _ind, key, value, comment = split_line(lines[i])
            if not key:
                continue
            body = lines[i].split(";", 1)[0]
            whole = body.strip()
            at = body.find(whole)
            if self.form.key in fs.SECTIONED:
                if self.spec(whole):
                    section = whole
                    continue
                add(i, section or "?", whole, at, comment, self.spec(section))
                continue
            if whole == "{":
                path.append(last)
                last = ""
                continue
            if whole == "}":
                if path:
                    path.pop()
                continue
            if self.form.key == "religions" and e.name == "religions":
                add(i, "religion", whole, at, comment, self.spec("religion"))
                continue
            nxt = next((strip_comment(lines[j]).strip() for j in range(i + 1, e.stop)
                        if strip_comment(lines[j]).strip()), "")
            last = key if nxt == "{" and not value else ""
            if last:                        # a word that opens a block
                if key == "models":
                    add(i, "models", "", at + len(key), comment, self.spec("models"))
                continue
            inside = "/".join(p for p in path if p)
            k = f"{inside}/{key}" if inside else key
            if k == "model" and out and out[-1].key == "driver_offset":
                k = "driver_model"
            start = at + len(key) + len(whole[len(key):]) - len(whole[len(key):].lstrip())
            add(i, k, value, start if value else at + len(key), comment, self.spec(k, cls))
        return out

    def row(self, name: str, key: str, index: int = 1) -> Row:
        rows = [r for r in self.rows(name) if r.key == key]
        hit = next((r for r in rows if r.index == index), None)
        if hit is None:
            raise ValueError(f"{name} has " + (f"only {len(rows)} {key} lines" if rows else f"no {key} line"))
        return hit

    def lists(self, refs: "Refs") -> Dict[str, List[str]]:
        """The names a value may be picked from, from the open mod's own files: what -> names. The words the engine
        itself fixes (a mount's class, a rebel's category) go under the line's key."""
        out: Dict[str, List[str]] = {}
        for f in self.form.fields:
            if self.game not in f.games:
                continue
            if f.refers:
                own = {n.split("#")[0] for n in self.names()} if f.refers == self.form.key else refs.get(f.refers)
                out[f.refers] = sorted(own)
            elif f.choices:
                out[f.key] = list(f.choices)
        return out

    # -- checking ---------------------------------------------------------------------------
    def findings(self, refs: Optional["Refs"] = None, only: Optional[str] = None) -> List[dict]:
        out: List[dict] = []
        kind = self.form.key
        if refs is not None:                            # once for the file, not once for every entry
            for what in dict.fromkeys([f.refers for f in self.form.fields if f.refers and self.game in f.games]
                                      + (["name_text"] if kind == "names" and self.game == "m2ex" else [])):
                if what != kind and self.entries and not refs.get(what):
                    out.append({"code": f"{kind}.not_checked", "severity": "info", "entry": None, "line": None,
                                "message": f"{_FILES[what]} wasn't found or can't be read here, so names from it aren't "
                                           "checked."})

        def add(code, sev, msg, line, entry):
            out.append({"code": f"{kind}.{code}", "severity": sev, "message": msg, "entry": entry, "line": line + 1})
        regions: Dict[str, str] = {}
        for e in self.entries:
            if only is None or e.name == only or kind == "mercenaries":
                before = len(out)
                self._check(e, refs, add, regions)
                if only is not None and e.name != only:
                    del out[before:]
        names = self.names()
        for n in names:
            if "#" in n and kind != "disasters" and only in (None, n):
                e = self.entry(n)
                add("twice", "warning", f"{n.split('#')[0]} is in the file more than once.", e.start, n)
        if kind == "religions" and only is None:
            lst = [r.value for r in self.rows("religions")] if "religions" in names else []
            for n in names:
                if n.startswith("religion ") and n.split()[1] not in lst:
                    add("not_in_list", "error", f"{n.split()[1]} is not in the religions list.", self.entry(n).start, n)
            for n in lst:
                if f"religion {n}" not in names:
                    add("no_picture", "warning", f"{n} has no entry with its picture.", self.entry("religions").start,
                        "religions")
        return out

    def _check(self, e: Entry, refs, add, regions) -> None:
        kind, cls = self.form.key, self._class(e)
        rows = self.rows(e.name)
        have = {r.key for r in rows}
        say = lambda code, sev, msg, line: add(code, sev, msg, line, e.name)            # noqa: E731
        order = {f.key: n for n, f in reversed(list(enumerate(self.form.fields)))
                 if self.game in f.games and (not f.classes or cls in f.classes)}
        for f in self.form.fields:
            if f.required and f.key not in have and order.get(f.key) is not None:
                say("missing", "error", f"{e.name} has no {f.key} line; the engine expects one.", e.start)
        if kind == "mounts" and not have & {"model", "models"}:
            say("missing", "error", f"{e.name} has no model line; the engine expects one.", e.start)
        high = -1
        for r in rows:
            s = r.spec
            if s is None:
                if not r.key.startswith("models/"):
                    say("unknown_line", "info", f"TWEX doesn't know the line {r.key} {r.value[:30]!r}; it is kept as it "
                        "is.", r.line)
                continue
            at = order.get(r.key, 0)
            if self.form.ordered and cls not in ("chariot", "scorpion_cart") and r.key not in ("port_land", "port_sea") \
                    and not (kind == "resources" and at > 2) and "/" not in r.key and r.key != "driver_model":
                if at < high:
                    say("order", "error", f"{r.key} comes too late: the engine reads the lines of an entry in a fixed "
                        "order.", r.line)
                high = max(high, at)
            self._check_value(r, say)
            if refs is not None and s.refers:
                self._check_ref(e, r, refs, say)
        v = {r.key: r.value for r in reversed(rows)}
        if kind == "mounts":
            seats = sum(r.key == "rider_offset" for r in rows)
            if v.get("riders", "").isdigit() and int(v["riders"]) != seats:
                say("riders", "error", f"{e.name} has {v['riders']} riders but {seats} rider_offset lines.", e.start)
            if self.game == "m2ex" and "x_radius" in v and "y_offset" not in v:
                say("missing", "error", f"{e.name} has x_radius without the y_offset line Medieval II wants after it.",
                    e.start)
            if v.get("horses", "").isdigit() and int(v["horses"]) != sum(r.key == "horse_offset" for r in rows):
                say("horses", "error", f"{e.name}'s horses and its horse_offset lines don't match.", e.start)
        elif kind == "cultures":
            land, sea = (sum(r.key == k for r in rows) for k in ("port_land", "port_sea"))
            if land != sea:
                say("ports", "error", f"{e.name} has {land} port_land and {sea} port_sea lines; they go in pairs.",
                    e.start)
        elif kind == "rebels":
            n = sum(r.key == "unit" for r in rows)
            if n > 20:
                say("too_many_units", "error", f"{e.name} has {n} units; the engine reads 20.", e.start)
        elif kind == "events":
            word = e.name.split()[0]
            if word not in fs.EVENT_KINDS or (word == "counter" and self.game == "rex"):
                say("unknown_kind", "error", f"The engine has no kind of event called {word}.", e.start)
        elif kind == "disasters":
            a, b = v.get("min_scale", ""), v.get("max_scale", "")
            if a.isdigit() and b.isdigit() and int(a) > int(b):
                say("scale", "warning", f"{e.name}: min_scale is above max_scale.", e.start)
        elif kind == "mercenaries":
            for r in rows:
                if r.key == "regions":
                    for w in r.value.split():
                        if w in regions and regions[w] != e.name:
                            say("region_twice", "warning", f"{w} is already in the pool {regions[w]}.", r.line)
                        regions.setdefault(w, e.name)
        elif kind == "names" and refs is not None and self.game == "m2ex" and refs.get("name_text"):
            gone = sorted({r.value for r in rows if r.key in ("characters", "surnames", "women")
                           and r.value not in refs.get("name_text")})
            if gone:
                say("no_text", "warning", f"{len(gone)} names of {e.name} are not in text/names.txt: "
                    + ", ".join(gone[:8]) + (" ..." if len(gone) > 8 else "") + ".", e.start)

    def _check_value(self, r: Row, say) -> None:
        s = r.spec
        if s.layout == "flag":
            return
        if not r.value and not s.choices and s.layout != "list" and r.key != "models":
            say("empty", "error", f"{r.key} has no value.", r.line)
            return
        if s.choices and r.value and r.value not in s.choices:
            say("bad_word", "error", f"{r.key} is one of {', '.join(s.choices)}, not {r.value!r}.", r.line)
        if s.layout == "merc":
            for k in fs.MERC_NEEDED:
                if k not in r.parts:
                    say("unit_line", "error", f"{r.parts['name'][0]} has no {k} on its line.", r.line)
            for k in ("exp", "armour", "weapon_lvl", "cost", "max", "initial", "start_year", "end_year"):
                if k in r.parts and not is_number(r.parts[k][0]):
                    say("not_a_number", "error", f"{r.parts['name'][0]}: {k} is {r.parts[k][0]!r}, not a number.", r.line)
            rep = r.parts.get("replenish")
            m = re.fullmatch(r"([\d.]+)\s*-\s*([\d.]+)", rep[0]) if rep else None
            if rep and not m:
                say("not_a_number", "error", f"{r.parts['name'][0]}: replenish is two numbers with - between, such as "
                    "0.02 - 0.10.", r.line)
            elif m and float(m.group(1)) > float(m.group(2)):
                say("replenish", "warning", f"{r.parts['name'][0]}: replenish runs from high to low.", r.line)
            if "initial" in r.parts and "max" in r.parts and all(is_number(r.parts[k][0]) for k in ("initial", "max")) \
                    and float(r.parts["initial"][0]) > float(r.parts["max"][0]):
                say("initial", "warning", f"{r.parts['name'][0]}: initial is above max.", r.line)
            faiths = r.parts.get("religions", ("",))[0].strip("{} ").split()
            if "crusading" in r.parts and len(faiths) != 1:
                say("crusading", "error", f"{r.parts['name'][0]}: crusading needs exactly one religion before it.", r.line)
            other = ("religions", "crusading", "events", "start_year", "end_year") if self.game == "rex" else ("restrict",)
            for k in other:
                if k in r.parts:
                    say("other_game", "error", f"{r.parts['name'][0]}: {k} is not read by this game.", r.line)
            seq = [k for k in sorted(r.parts, key=lambda k: r.parts[k][1]) if k in fs.MERC_KEYS]
            if seq != sorted(seq, key=fs.MERC_KEYS.index) or {"crusading", "events"} <= set(seq):
                say("unit_line", "error", f"{r.parts['name'][0]}: the words must run {', '.join(fs.MERC_KEYS)}, and "
                    "crusading and events can't both be there.", r.line)
        elif s.layout == "rebel":
            for k in fs.REBEL_KEYS:
                if k in r.parts and not is_number(r.parts[k][0]):
                    say("not_a_number", "error", f"{r.parts['name'][0]}: {k} is {r.parts[k][0]!r}, not a number.", r.line)
        elif s.parts:
            got = [p[0] for p in r.parts.values()]
            if s.counts and len(got) not in s.counts:
                say("count", "error", f"{r.key} has {len(got)} values; it takes {' or '.join(map(str, s.counts))} "
                    f"({', '.join(s.parts)}).", r.line)
            for n in s.numeric:
                if n < len(got) and not is_number(got[n]):
                    say("not_a_number", "error", f"{r.key}: {s.parts[n]} is {got[n]!r}, not a number.", r.line)
        elif s.numeric and not is_number(r.value):
            say("not_a_number", "error", f"{r.key} is {r.value!r}, not a number.", r.line)

    def _check_ref(self, e: Entry, r: Row, refs: "Refs", say) -> None:
        what = r.spec.refers
        if what in ("mounts", "cultures", "guilds") and what == self.form.key:
            known = {n.split("#")[0] for n in self.names()}
        else:
            known = refs.get(what)
        if not known:
            return
        words = ([r.parts["name"][0]] if "name" in r.parts else r.value.split() if r.spec.layout == "list" else [r.value])
        for w in words:
            if w not in known:
                sev = "warning" if what in ("rebel_text", "cultures") else "error"
                say(f"no_{what.rstrip('s')}", sev, f"{w} is not {_WHAT.get(what, 'known')}.", r.line)
            elif self.form.key == "rebels" and what == "units" and w not in refs.get("rebel_units"):
                say("not_rebel", "error", f"The rebels (slave) don't own {w}, so the engine leaves it out.", r.line)
        if r.spec.layout == "merc":
            for k, src in (("religions", "religions"), ("events", "events")):
                for w in r.parts.get(k, ("",))[0].strip("{} ").split():
                    if refs.get(src) and w not in refs.get(src):
                        say(f"no_{src.rstrip('s')}", "error" if k == "religions" else "info",
                            f"{r.parts['name'][0]}: {w} is not {_WHAT[src]}.", r.line)

    # -- editing ----------------------------------------------------------------------------
    def set(self, name: str, key: str, value, index: int = 1, part: Optional[str] = None) -> str:
        r = self.row(name, key, index)
        text = _clean(value)
        raw = self.doc.lines[r.line]
        label = f"{name}: {key}" + (f" {index}" if index > 1 else "")
        if part is None:
            if r.spec is not None and r.spec.layout == "flag" and text:
                raise ValueError(f"{key} has no value: it is there or not")
            gap = "" if r.value or not text else "\t"
            self.doc.set(r.line, raw[:r.start] + gap + text + raw[r.stop:])
            self.read()
            return f"{label} is {text}" + (f" (was {r.value})" if r.value and r.value != text else "")
        unit = f" {r.parts['name'][0]}" if "name" in r.parts else ""
        if part in r.parts:
            old, a, b = r.parts[part]
            if value is None or (part == "crusading" and text in ("", "false", "False")):
                if part == "name" or r.spec.layout not in ("merc", "rebel"):
                    raise ValueError(f"{part} can't be taken out of {key}")
                a = raw.rfind(part, 0, b)
                while a > 0 and raw[a - 1] in " \t":
                    a -= 1
                self.doc.set(r.line, raw[:a] + raw[b:])
                self.read()
                return f"{label}{unit}: no {part}"
            if part == "crusading":
                return f"{label}{unit}: crusading already"
            self.doc.set(r.line, raw[:a] + self._braced(part, text) + raw[b:])
            self.read()
            return f"{label}{unit}: {part} is {text} (was {old})"
        keys = {"merc": fs.MERC_KEYS, "rebel": fs.REBEL_KEYS}.get(r.spec.layout if r.spec else "", ())
        if part not in keys:
            have = list(r.parts) + [k for k in keys if k not in r.parts]
            raise ValueError(f"{key} has no part {part!r}" + (f"; it has {', '.join(have)}" if have else ""))
        if value is None:
            return f"{label}{unit}: no {part} already"
        new = part if part == "crusading" else f"{part} {self._braced(part, text)}"
        later = [k for k in keys[keys.index(part) + 1:] if k in r.parts]
        if later:
            a = min(raw.rfind(k, 0, r.parts[k][1] + (len(k) if k == "crusading" else 0)) for k in later)
            self.doc.set(r.line, raw[:a] + new + " " + raw[a:])
        else:
            comma = "," if r.spec.layout == "rebel" and set(r.parts) == {"name"} and "," not in r.value else ""
            self.doc.set(r.line, raw[:r.stop] + comma + " " + new + raw[r.stop:])
        self.read()
        return f"{label}{unit}: {part} is {text or 'on'}"

    @staticmethod
    def _braced(part: str, text: str) -> str:
        if part in ("religions", "events"):
            return "{ " + " ".join(text.strip("{} ").replace(",", " ").split()) + " }"
        return text

    def add_line(self, name: str, key: str, value="") -> str:
        e = self.entry(name)
        cls, text = self._class(e), _clean(value)
        spec = self.spec(key, cls)
        if spec is None:
            keys = list(dict.fromkeys(f.key for f in self.form.fields if self.spec(f.key, cls)))
            raise ValueError(f"{key} is not a line of {self.form.label.lower()} in this game; the lines are "
                             f"{', '.join(keys)}")
        if "/" in key or key == "models":
            raise ValueError(f"{key} is inside a block; edit it as text")
        rows = self.rows(name)
        same = [r for r in rows if r.key == key]
        if same and not spec.repeat:
            raise ValueError(f"{name} already has a {key} line; change it instead")
        listed = self.form.key in fs.SECTIONED or (self.form.key == "religions" and e.name == "religions")
        if listed:
            if not text:
                raise ValueError("give the name")
            if any(r.value == text for r in same):
                raise ValueError(f"{name} already has {text} among its {key}")
            if same:
                self.doc.insert(same[-1].line + 1, [indent_of(self.doc.lines[same[-1].line]) + text])
            elif self.form.key == "religions":
                at = next(i for i in range(e.start, e.stop) if strip_comment(self.doc.lines[i]).strip() == "{")
                self.doc.insert(at + 1, ["\t" + text])
            else:
                heads = [i for i in range(e.start + 1, e.stop) if strip_comment(self.doc.lines[i]).strip() == key]
                self.doc.insert(heads[0] + 1 if heads else e.stop, ["\t\t" + text] if heads else ["", f"\t{key}",
                                                                                            "\t\t" + text])
            self.read()
            return f"{name}: {text} added to {key}"
        order = [f.key for f in self.form.fields if self.game in f.games and (not f.classes or cls in f.classes)]
        prior = same or [r for r in rows if r.key in order and order.index(r.key) < order.index(key)]
        at = max((r.line for r in prior), default=e.start)
        if self.form.braces and not prior:
            at = next((i for i in range(e.start, e.stop) if strip_comment(self.doc.lines[i]).strip() == "{"), e.start)
        self.doc.insert(at + 1, [self._line("model" if key == "driver_model" else key, text, prior[-1].line if prior else None)])
        self.read()
        return f"{name}: added {key} {text}".rstrip()

    def _line(self, key: str, text: str, like: Optional[int]) -> str:
        """A line laid out as the one it follows."""
        if like is None:
            ind = "\t" if self.form.key in ("mercenaries", "religions") else "    " if self.form.key == "guilds" else ""
            gap = " " if self.form.key in ("mercenaries", "guilds") else "\t" * max(1, 5 - len(key) // 4)
            return (ind + key + (gap + text if text else "")).rstrip()
        m = re.match(r"(\s*)(\S+)(\s*)", self.doc.lines[like])
        ind, gap = m.group(1), m.group(3)
        if "\t" in gap:
            col = len((m.group(2) + gap).expandtabs(4)) if m.group(2) != key else 0
            if col:
                gap = "\t" * max(1, -(-(col - len(key)) // 4))
        elif m.group(2) != key:
            gap = " " * max(1, len(m.group(2) + gap) - len(key))
        return (ind + key + ((gap or " ") + text if text else "")).rstrip()

    def remove_line(self, name: str, key: str, index: int = 1) -> str:
        r = self.row(name, key, index)
        if key == "models" or key.startswith("models/"):
            raise ValueError(f"{key} is inside a block; edit it as text")
        self.doc.delete(r.line, r.line + 1)
        self.read()
        return f"{name}: removed {key} {r.value}".rstrip()

    def new(self, name: str, values: Optional[dict] = None, copy_of: Optional[str] = None) -> str:
        name = _entry_name(name, self.form.key)
        if name in self.names() and self.form.key not in ("disasters", "events"):
            raise ValueError(f"{self.form.file} already has {name}")
        faith = name.split()[-1] if self.form.key == "religions" else ""
        head = self.form.head.format(faith or name)
        if copy_of:
            e = self.entry(copy_of)
            block = [head] + self.doc.lines[e.start + 1:e.stop]
        else:
            block = [head] + (["{"] if self.form.braces else [])
            values = dict(values or {})
            cls = str(values.get("class", ""))
            for f in self.form.fields:
                if self.game in f.games and (not f.classes or cls in f.classes) and f.key in values:
                    v = values.pop(f.key)
                    if self.form.key in fs.SECTIONED:
                        block += ["", f"\t{f.key}"] + [f"\t\t{_clean(x)}" for x in (v if isinstance(v, list) else [v])]
                        continue
                    for x in (v if isinstance(v, list) else [v]):
                        if f.layout == "flag" and x is True:
                            x = ""
                        block.append(self._line(f.key, _clean(x), None))
            if values:
                raise ValueError(f"{', '.join(values)}: not lines of {self.form.label.lower()} in this game")
            block += ["}"] if self.form.braces else []
        at = self.entries[-1].stop if self.entries else self.end
        self.doc.insert(at, [""] + block)
        self.read()
        made = next(e for e in self.entries if e.start == at + 1)
        said = [f"new {made.name}" + (f", a copy of {copy_of}" if copy_of else "")]
        if copy_of and values:
            for k, v in values.items():
                said.append(self.set(made.name, k, v))
        if faith and faith not in [r.value for r in self.rows("religions")]:
            said.append(self.add_line("religions", "religion", faith))
        return "; ".join(said)

    def delete(self, name: str) -> str:
        e = self.entry(name)
        if e.name in (HEAD, "religions"):
            raise ValueError(f"{e.name} can't be removed")
        stop = e.stop
        while stop < len(self.doc.lines) and not self.doc.lines[stop].strip():
            stop += 1
        self.doc.delete(e.start, stop)
        self.read()
        said = f"removed {e.name}"
        if self.form.key == "religions":
            faith = e.name.split()[1]
            r = next((r for r in self.rows("religions") if r.value == faith), None)
            if r:
                said += "; " + self.remove_line("religions", "religion", r.index)
        return said

    def rename(self, name: str, new: str) -> str:
        e = self.entry(name)
        if e.name in (HEAD, "religions"):
            raise ValueError(f"{e.name} can't be renamed")
        new = _entry_name(new, self.form.key)
        if new in self.names():
            raise ValueError(f"{self.form.file} already has {new}")
        raw = self.doc.lines[e.start]
        ind = len(raw) - len(raw.lstrip())
        m = re.match(self.form.header, strip_comment(raw).strip())
        self.doc.set(e.start, raw[:ind + m.start(1)] + new + raw[ind + m.end(1):])
        self.read()
        said = f"{e.name} is now {new}"
        if self.form.key == "religions":
            r = next((r for r in self.rows("religions") if r.value == e.name.split()[1]), None)
            if r:
                self.set("religions", "religion", new.split()[1], r.index)
        return said

    def text(self, name: str) -> str:
        e = self.entry(name)
        return "\n".join(self.doc.lines[max(0, e.start):e.stop])

    def set_text(self, name: str, text: str) -> str:
        e = self.entry(name)
        if e.name == HEAD:
            raise ValueError("edit those lines one by one")
        new = str(text).replace("\r\n", "\n").rstrip("\n").split("\n")
        rx = re.compile(self.form.header)
        heads = [x for x in new if rx.match(strip_comment(x).strip())]
        if len(heads) != 1 or heads[0] != new[0]:
            raise ValueError("the text must be one entry, with its first line at the top")
        if " ".join(rx.match(strip_comment(new[0]).strip()).group(1).split()) != e.name.split("#")[0]:
            raise ValueError("keep the entry's name; rename is an operation of its own")
        self.doc.replace_span(e.start, e.stop, new)
        self.read()
        return f"{e.name}: text replaced"


_FILES = {"units": "export_descr_unit.txt", "regions": "descr_regions.txt", "religions": "descr_religions.txt",
          "cultures": "descr_cultures.txt", "mounts": "descr_mount.txt", "buildings": "export_descr_buildings.txt",
          "guilds": "export_descr_guilds.txt", "rebel_text": "text/rebel_faction_descr.txt",
          "name_text": "text/names.txt"}
_WHAT = {"units": "a unit in export_descr_unit.txt", "regions": "a region in descr_regions.txt",
         "religions": "a religion", "cultures": "a culture in descr_cultures.txt", "mounts": "a mount in this file",
         "buildings": "a building in export_descr_buildings.txt", "guilds": "a guild in this file",
         "rebel_text": "in text/rebel_faction_descr.txt", "events": "in descr_events.txt; a script may set it"}


def _clean(v) -> str:
    t = "" if v is None else "true" if v is True else "false" if v is False else str(v).strip()
    if ";" in t or "\n" in t or "\r" in t:
        raise ValueError("a value can't have a ; or a new line in it")
    return t


def _entry_name(name: str, kind: str) -> str:
    n = " ".join(str(name).split())
    if not n or re.search(r"[;{}#\"]", n):
        raise ValueError(f"{name!r} can't be a name")
    words = len(n.split())
    if kind == "religions":
        n = n if n.startswith("religion ") else f"religion {n}"
        if len(n.split()) != 2:
            raise ValueError("a religion's name has no spaces")
    elif kind == "events" and words != 2:
        raise ValueError("an event's name is its kind and its label, such as: historic gunpowder_discovered")
    elif kind not in ("mounts", "events", "names") and words != 1:
        raise ValueError("that name can't have spaces")
    return n


class Refs:
    """The names other files know, read when first asked for. An empty set: that file wasn't found."""

    def __init__(self, mod, game: str, campaign: Optional[str]):
        self.mod, self.game, self.campaign = mod, game, campaign
        self._got: Dict[str, set] = {}

    def get(self, what: str) -> set:
        if what not in self._got:
            self._got[what] = getattr(self, "_" + what, set)()
        return self._got[what]

    def _headers(self, path, rx: str) -> set:
        if path is None:
            return set()
        r = re.compile(rx)
        return {m.group(1) for ln in read_text(path).splitlines() for m in [r.match(strip_comment(ln).strip())] if m}

    def _units(self) -> set:
        return set(self.mod.units())

    def _rebel_units(self) -> set:
        return {n for n, u in self.mod.units().items() if "slave" in u.owners or "all" in u.owners}

    def _regions(self) -> set:
        return {r.name for r in self.mod.regions(self.campaign)}

    def _religions(self) -> set:
        p = self.mod.find("descr_religions.txt") if self.game == "m2ex" else None
        return self._headers(p, r"^religion\s+(\S+)")

    def _cultures(self) -> set:
        return self._headers(self.mod.find("descr_cultures.txt"), r"^culture\s+(\S+)")

    def _buildings(self) -> set:
        return self._headers(self.mod.find("export_descr_buildings.txt"), r"^building\s+(\S+)")

    def _events(self) -> set:
        return self._headers(self.mod.campaign_file(self.campaign, "descr_events.txt"), r"^event\s+\S+\s+(\S+)")

    def _strings(self, name: str) -> set:
        p = self.mod.text_file(name)
        return self._headers(p, r"^\{([^}]*)\}") if p is not None and p.suffix.lower() == ".txt" else set()

    def _rebel_text(self) -> set:
        return self._strings("rebel_faction_descr.txt")

    def _name_text(self) -> set:
        return self._strings("names.txt")


def used_by(mod, form: fs.Form, name: str, campaigns: List[str], own) -> List[str]:
    """Lines elsewhere that name an entry, as "file:line". own: the form's own file, not searched for its header."""
    word = name.split("#")[0].split()[-1] if form.key in ("events", "religions") else name.split("#")[0]
    out: List[str] = []
    for file, rx in form.used:
        r = re.compile(rx.format(re.escape(word)))
        paths = [mod.find(file)] if file not in ("descr_strat.txt", "descr_regions.txt", "descr_mercenaries.txt") \
            else [mod.campaign_file(c, file) for c in campaigns]
        for p in dict.fromkeys(x for x in paths if x is not None):
            for n, ln in enumerate(read_text(p).splitlines(), 1):
                t = strip_comment(ln).strip()
                if r.search(t) and not (p == own and re.match(form.header, t) and form.key != "guilds"):
                    out.append(f"{mod.rel(p)}:{n}")
    return out


OPS = {"set": ("entry", "key", "value"), "add_line": ("entry", "key"), "remove_line": ("entry", "key"),
       "new": ("name",), "delete": ("entry",), "rename": ("entry", "name"), "text": ("entry", "text")}


def apply_op(f: DataForm, op: dict, users=None) -> str:
    """One operation. users(entry) lists what still names an entry, to stop one in use from going."""
    kind = op.get("op") if isinstance(op, dict) else None
    if kind not in OPS:
        raise ValueError(f"op is one of {', '.join(OPS)}")
    missing = [k for k in OPS[kind] if k not in op]
    if missing:
        raise ValueError(f"{kind}: needs {', '.join(missing)}")
    if kind == "set":
        return f.set(op["entry"], op["key"], op["value"], int(op.get("index") or 1), op.get("part"))
    if kind == "add_line":
        return f.add_line(op["entry"], op["key"], op.get("value", ""))
    if kind == "remove_line":
        return f.remove_line(op["entry"], op["key"], int(op.get("index") or 1))
    if kind == "new":
        return f.new(op["name"], op.get("values"), op.get("copy_of"))
    if kind == "text":
        return f.set_text(op["entry"], op["text"])
    e = f.entry(op["entry"])
    twin = f.form.key in ("events", "disasters") and sum(x.name.split("#")[0] == e.name.split("#")[0]
                                                         for x in f.entries) > 1
    used = users(e.name) if users and not twin else []
    if used:
        raise ValueError(f"{e.name} is still used in {', '.join(used[:6])}" + (f" and {len(used) - 6} more places"
                                                                              if len(used) > 6 else "")
                         + "; change those first")
    return f.delete(op["entry"]) if kind == "delete" else f.rename(op["entry"], op["name"])
