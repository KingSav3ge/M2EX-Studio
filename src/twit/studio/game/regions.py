"""descr_regions.txt: one record per province.

A record is nine or ten lines (comments and blank lines between them don't
count):

    Name_Province
        legion: Name          (optional)
        Settlement            the settlement's internal name
        creator_faction
        rebel_faction
        R G B                 its colour in map_regions.tga
        resource, resource    comma list
        5                     triumph value
        4                     farming level
        religions { catholic 80 orthodox 20 }

Records are found by their colour line - three numbers 0-255 - and the lines
around it, so comments and odd spacing elsewhere don't matter. Every edit is
made to the one line it concerns, keeping its indentation and comment.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from ..formats.text import TextDoc, indent_of, strip_comment
from .vocab import Rgb, pack

_RGB = re.compile(r"^(\d{1,3})\s+(\d{1,3})\s+(\d{1,3})$")

FIELDS = ("name", "legion", "settlement", "creator", "rebels", "rgb", "resources",
          "triumph", "farming", "religions")


@dataclass
class Region:
    name: str
    settlement: str
    creator: str
    rebels: str
    rgb: Rgb
    resources: List[str] = field(default_factory=list)
    triumph: int = 5
    farming: int = 0
    religions: List[Tuple[str, int]] = field(default_factory=list)
    legion: Optional[str] = None
    #: field -> line number in the document, for records read from a file
    lines: Dict[str, int] = field(default_factory=dict, repr=False)

    @property
    def key(self) -> int:
        return pack(self.rgb)

    @property
    def wasteland(self) -> bool:
        """An M2EX / REX wasteland region: ``wasteland`` where the settlement
        goes; no settlement, owner or economy (the rest is read but ignored)."""
        return self.settlement.lower() == "wasteland"

    @property
    def span(self) -> Tuple[int, int]:
        """(first line, one past the last line) of the record."""
        nums = list(self.lines.values())
        return (min(nums), max(nums) + 1) if nums else (0, 0)

    def field_text(self, name: str) -> str:
        if name == "name":
            return self.name
        if name == "legion":
            return f"legion: {self.legion}" if self.legion else ""
        if name == "rgb":
            return "%d %d %d" % self.rgb
        if name == "resources":
            return ", ".join(self.resources) if self.resources else "none"
        if name == "religions":
            inner = " ".join(f"{n} {p}" for n, p in self.religions)
            return f"religions {{ {inner} }}"
        return str(getattr(self, name))

    def record_lines(self, indent: str = "\t") -> List[str]:
        if self.wasteland and not self.creator:
            return [self.name, indent + "wasteland", indent + self.field_text("rgb")]
        out = [self.name]
        for f in FIELDS[1:]:
            if f == "legion" and not self.legion:
                continue
            out.append(indent + self.field_text(f))
        return out


def _resources(text: str) -> List[str]:
    if text.strip().lower() == "none":
        return []
    return [r.strip() for r in text.split(",") if r.strip()]


def _religions(text: str) -> List[Tuple[str, int]]:
    m = re.match(r"religions\s*\{(.*)\}", text)
    if not m:
        return []
    words = m.group(1).split()
    out = []
    for i in range(0, len(words) - 1, 2):
        try:
            out.append((words[i], int(words[i + 1])))
        except ValueError:
            pass
    return out


def _int(text: str, default: int = 0) -> int:
    try:
        return int(text.split()[0])
    except (ValueError, IndexError):
        return default


class RegionsFile:
    def __init__(self, doc: TextDoc):
        self.doc = doc
        self.regions: List[Region] = []
        self.problems: List[str] = []
        self._parse()

    @classmethod
    def read(cls, path: Path) -> "RegionsFile":
        return cls(TextDoc.read(path))

    # -- reading ---------------------------------------------------------
    def _parse(self) -> None:
        self.regions = []
        self.problems = []
        content = [(i, strip_comment(l)) for i, l in enumerate(self.doc.lines)]
        content = [(i, t) for i, t in content if t]
        for k, (line_no, text) in enumerate(content):
            m = _RGB.match(text)
            if not m or k < 4:
                continue
            rgb = tuple(int(v) for v in m.groups())
            if max(rgb) > 255:
                continue
            if k >= 2 and content[k - 1][1].lower() == "wasteland":
                # M2EX's short wasteland record: name, wasteland, colour
                name_at = content[k - 2]
                if not (_RGB.match(name_at[1]) or " " in name_at[1]):
                    self.regions.append(Region(
                        name=name_at[1], settlement="wasteland", creator="", rebels="", rgb=rgb,
                        lines={"name": name_at[0], "settlement": content[k - 1][0], "rgb": line_no}))
                    continue
            lines: Dict[str, int] = {}
            back = content[k - 4:k]
            if back[0][1].lower().startswith("legion:"):
                if k < 5:
                    continue
                name_at = content[k - 5]
                legion = back[0][1].split(":", 1)[1].strip() or None
                lines["legion"] = back[0][0]
            else:
                name_at = back[0]
                legion = None
            fields_ok = all(not t.startswith("religions") and "{" not in t and not _RGB.match(t)
                            for _, t in back[1:4])
            if _RGB.match(name_at[1]) or " " in name_at[1] or name_at[1].lstrip("-").isdigit() \
                    or not fields_ok:
                # name it by the nearest unindented line above, if there is one
                head = next((self.doc.lines[i].strip() for i, _ in reversed(content[max(0, k - 5):k])
                             if self.doc.lines[i][:1] not in (" ", "\t")), "")
                what = f"the record {head} is incomplete" if head else "a colour line has no record around it"
                self.problems.append(f"line {line_no + 1}: {what}; a province record is its name, an "
                                     f"optional legion line, settlement, creator faction, rebels, colour, "
                                     f"resources, triumph value, farming level and religions.")
                continue
            lines["name"] = name_at[0]
            lines["settlement"], lines["creator"], lines["rebels"] = (back[1][0], back[2][0], back[3][0])
            lines["rgb"] = line_no
            after = content[k + 1:k + 5]
            vals = {}
            for f, item in zip(("resources", "triumph", "farming", "religions"), after):
                if f == "religions" and not item[1].startswith("religions"):
                    break
                if f in ("triumph", "farming") and not item[1].split()[0].lstrip("-").isdigit():
                    break
                lines[f] = item[0]
                vals[f] = item[1]
            if len(vals) < 4:
                self.problems.append(f"{name_at[1]}: record is missing lines after its colour")
            self.regions.append(Region(
                name=name_at[1], settlement=back[1][1], creator=back[2][1], rebels=back[3][1],
                rgb=rgb, resources=_resources(vals.get("resources", "")),
                triumph=_int(vals.get("triumph", "5"), 5), farming=_int(vals.get("farming", "0")),
                religions=_religions(vals.get("religions", "")), legion=legion, lines=lines))
        seen: Dict[int, str] = {}
        for r in self.regions:
            if r.key in seen:
                self.problems.append(f"{r.name} has the same colour as {seen[r.key]}")
            seen.setdefault(r.key, r.name)

    def get(self, name: str) -> Optional[Region]:
        return next((r for r in self.regions if r.name == name), None)

    def by_key(self) -> Dict[int, Region]:
        out: Dict[int, Region] = {}
        for r in self.regions:
            out.setdefault(r.key, r)
        return out

    def names(self) -> List[str]:
        return [r.name for r in self.regions]

    # -- editing ---------------------------------------------------------
    def set_field(self, name: str, fieldname: str, value) -> None:
        r = self.get(name)
        if r is None:
            raise KeyError(name)
        if fieldname == "rgb":
            value = tuple(int(v) for v in value)
        elif fieldname == "resources" and isinstance(value, str):
            value = _resources(value)
        elif fieldname in ("triumph", "farming"):
            value = int(value)
        setattr(r, fieldname, value)
        if fieldname == "legion":
            self._set_legion(r)
        elif fieldname in r.lines:
            i = r.lines[fieldname]
            self.doc.set(i, _keep_shape(self.doc.lines[i], r.field_text(fieldname)))
        else:
            # a field the record was missing: rewrite the record whole
            self.replace(name, r)
        self._parse()

    def _set_legion(self, r: Region) -> None:
        if "legion" in r.lines:
            i = r.lines["legion"]
            if r.legion:
                self.doc.set(i, _keep_shape(self.doc.lines[i], r.field_text("legion")))
            else:
                self.doc.delete(i, i + 1)
        elif r.legion:
            at = r.lines["name"] + 1
            indent = indent_of(self.doc.lines[r.lines["settlement"]]) or "\t"
            self.doc.insert(at, [indent + r.field_text("legion")])

    def replace(self, name: str, new: Region) -> None:
        r = self.get(name)
        if r is None:
            raise KeyError(name)
        a, b = r.span
        indent = indent_of(self.doc.lines[r.lines.get("settlement", a)]) or "\t"
        self.doc.replace_span(a, b, new.record_lines(indent))
        self._parse()

    def add(self, region: Region) -> None:
        """Append a record at the end of the file."""
        if self.get(region.name):
            raise ValueError(f"{region.name} is already in descr_regions.txt")
        indent = "\t"
        if self.regions:
            r = self.regions[-1]
            indent = indent_of(self.doc.lines[r.lines["settlement"]]) or "\t"
        # records in the game's own files follow one another without a gap
        self.doc.append(region.record_lines(indent))
        self._parse()

    def remove(self, name: str) -> None:
        r = self.get(name)
        if r is None:
            raise KeyError(name)
        a, b = r.span
        self.doc.delete(a, b)
        self._parse()

    def rename(self, old: str, new: str) -> None:
        self.set_field(old, "name", new)


def _keep_shape(old_line: str, new_text: str) -> str:
    """``new_text`` in place of ``old_line``'s content, keeping the line's
    indentation and any comment after it."""
    indent = indent_of(old_line)
    i = old_line.find(";")
    comment = ""
    if i >= 0:
        before = old_line[:i]
        gap = before[len(before.rstrip()):]
        comment = (gap or " ") + old_line[i:]
    return indent + new_text + comment
