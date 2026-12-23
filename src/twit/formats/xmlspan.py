"""A small XML reader that remembers where everything is, so an edit changes
only the characters it means to.

The game's XML files (descr_campaign_ai_db_ex.xml, config_ai_battle.xml)
are hand-written: tabs, comments between and inside elements, CA's notes
after tags, sometimes a second element after the root. ElementTree would
read them, but writing back would lose the layout and most comments. Here
every element, attribute value and text run keeps its offsets in the text,
and Patch replaces spans of the original text, so a file saved with one
value changed differs from the old one in that value only.

The engine reads these files with TinyXML: one root element is used; nodes
after it are parsed and ignored. read() does the same and reports them.
Written for this project.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Iterator, List, Optional, Tuple, Union


class XmlError(ValueError):
    def __init__(self, message: str, line: int = 0, col: int = 0):
        super().__init__(f"line {line}, column {col}: {message}" if line else message)
        self.line, self.col, self.reason = line, col, message


_ENT = {"&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&apos;": "'"}


def unescape(s: str) -> str:
    return re.sub(r"&(amp|lt|gt|quot|apos);", lambda m: _ENT[m.group(0)], s)


def escape(s: str, quote: bool = True) -> str:
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return s.replace('"', "&quot;") if quote else s


@dataclass
class Attr:
    name: str
    value: str
    start: int            # the name's first character
    vstart: int           # the value's first character (inside the quotes)
    vend: int


@dataclass
class Comment:
    start: int
    end: int
    text: str


@dataclass
class Text:
    start: int
    end: int
    raw: str

    @property
    def value(self) -> str:
        return unescape(self.raw)


@dataclass
class Element:
    tag: str
    start: int                      # the '<' of the start tag
    open_end: int                   # one past the start tag's '>'
    end: int = 0                    # one past the end tag's '>' (open_end when self-closing)
    close_start: int = 0            # the '<' of the end tag (open_end when self-closing)
    self_closing: bool = False
    attrs: List[Attr] = field(default_factory=list)
    children: List[Union["Element", Comment, Text]] = field(default_factory=list)
    line: int = 0
    parent: Optional["Element"] = field(default=None, repr=False)

    def attr(self, name: str) -> Optional[Attr]:
        for a in self.attrs:
            if a.name == name:
                return a
        return None

    def get(self, name: str, default: Optional[str] = None) -> Optional[str]:
        a = self.attr(name)
        return a.value if a else default

    @property
    def elements(self) -> List["Element"]:
        return [c for c in self.children if isinstance(c, Element)]

    def find(self, tag: str) -> Optional["Element"]:
        """The first child element with this tag, as TinyXML's FirstChildElement."""
        for c in self.children:
            if isinstance(c, Element) and c.tag == tag:
                return c
        return None

    def findall(self, tag: str) -> List["Element"]:
        return [c for c in self.children if isinstance(c, Element) and c.tag == tag]

    @property
    def text(self) -> str:
        """The element's own text, whitespace trimmed (as TinyXML condenses it)."""
        return " ".join("".join(c.value for c in self.children if isinstance(c, Text)).split())

    @property
    def text_nodes(self) -> List[Text]:
        return [c for c in self.children if isinstance(c, Text) and c.raw.strip()]

    def iter(self) -> Iterator["Element"]:
        yield self
        for c in self.elements:
            yield from c.iter()

    def path(self) -> str:
        bits, e = [], self
        while e is not None and e.parent is not None:
            bits.append(e.tag)
            e = e.parent
        return "/".join(reversed(bits))

    def indent(self, src: str) -> str:
        """The whitespace before this element on its line."""
        i = src.rfind("\n", 0, self.start) + 1
        m = re.match(r"[ \t]*", src[i:self.start])
        return m.group(0) if m and i + len(m.group(0)) == self.start else ""


@dataclass
class Document:
    src: str
    root: Element
    extra: List[Element] = field(default_factory=list)      # elements after the root (ignored by the engine)
    comments: List[Comment] = field(default_factory=list)   # top-level comments

    def line_of(self, pos: int) -> int:
        return self.src.count("\n", 0, pos) + 1


_NAME = re.compile(r"[A-Za-z_:][-A-Za-z0-9_:.]*")
_ATTR = re.compile(r"\s*([A-Za-z_:][-A-Za-z0-9_:.]*)\s*=\s*(\"([^\"]*)\"|'([^']*)')")


def read(src: str) -> Document:
    """Parse the text. Raises XmlError with a line and column when it isn't well formed."""
    pos, n = 0, len(src)
    stack: List[Element] = []
    roots: List[Element] = []
    top_comments: List[Comment] = []
    line_starts = [0] + [m.end() for m in re.finditer("\n", src)]

    def where(p: int) -> Tuple[int, int]:
        import bisect
        i = bisect.bisect_right(line_starts, p) - 1
        return i + 1, p - line_starts[i] + 1

    def fail(msg: str, p: int):
        ln, col = where(p)
        raise XmlError(msg, ln, col)

    def add(node):
        if stack:
            stack[-1].children.append(node)
            if isinstance(node, Element):
                node.parent = stack[-1]
        elif isinstance(node, Element):
            roots.append(node)
        elif isinstance(node, Comment):
            top_comments.append(node)
        elif isinstance(node, Text) and node.raw.removeprefix("\ufeff").removeprefix("\xef\xbb\xbf").strip():   # a UTF-8 mark
            fail("text outside the root element", node.start)

    while pos < n:
        lt = src.find("<", pos)
        if lt < 0:
            add(Text(pos, n, src[pos:]))
            break
        if lt > pos:
            add(Text(pos, lt, src[pos:lt]))
        if src.startswith("<!--", lt):
            e = src.find("-->", lt + 4)
            if e < 0:
                fail("comment never closed with -->", lt)
            add(Comment(lt, e + 3, src[lt + 4:e]))
            pos = e + 3
        elif src.startswith("<?", lt):
            e = src.find("?>", lt)
            if e < 0:
                fail("<? never closed with ?>", lt)
            pos = e + 2
        elif src.startswith("<![CDATA[", lt):
            e = src.find("]]>", lt)
            if e < 0:
                fail("CDATA never closed", lt)
            add(Text(lt, e + 3, src[lt + 9:e]))
            pos = e + 3
        elif src.startswith("<!", lt):
            e = src.find(">", lt)
            pos = e + 1 if e >= 0 else n
        elif src.startswith("</", lt):
            m = _NAME.match(src, lt + 2)
            if not m:
                fail("end tag without a name", lt)
            e = src.find(">", m.end())
            if e < 0:
                fail("end tag never closed", lt)
            if not stack:
                fail(f"</{m.group(0)}> with no element open", lt)
            if stack[-1].tag != m.group(0):
                fail(f"</{m.group(0)}> closes <{stack[-1].tag}> (opened on line {stack[-1].line})", lt)
            el = stack.pop()
            el.close_start, el.end = lt, e + 1
            pos = e + 1
        else:
            m = _NAME.match(src, lt + 1)
            if not m:
                fail("'<' that doesn't start a tag (write &lt; in text)", lt)
            el = Element(m.group(0), lt, 0, line=where(lt)[0])
            p = m.end()
            while True:
                am = _ATTR.match(src, p)
                if not am:
                    break
                vstart = am.start(3) if am.group(3) is not None else am.start(4)
                value = am.group(3) if am.group(3) is not None else am.group(4)
                if el.attr(am.group(1)):
                    fail(f"attribute {am.group(1)} given twice on <{el.tag}>", am.start(1))
                el.attrs.append(Attr(am.group(1), unescape(value), am.start(1), vstart, vstart + len(value)))
                p = am.end()
            # CA wrote notes after tags inside comments only; outside comments anything else is an error
            m2 = re.compile(r"\s*(/?)>").match(src, p)
            if not m2:
                bad = re.compile(r"\s*([^\s>]*)").match(src, p).group(1)[:30]
                fail(f"unexpected {bad!r} in <{el.tag}> (attributes are name=\"value\")", p)
            el.open_end = m2.end()
            add(el)
            if m2.group(1):
                el.self_closing, el.end, el.close_start = True, el.open_end, el.open_end
            else:
                stack.append(el)
            pos = m2.end()
    if stack:
        fail(f"<{stack[-1].tag}> opened on line {stack[-1].line} is never closed", len(src))
    if not roots:
        raise XmlError("no root element")
    return Document(src, roots[0], roots[1:], top_comments)


class Patch:
    """Replacements of spans of one text, applied together."""

    def __init__(self, src: str):
        self.src = src
        self.edits: List[Tuple[int, int, str]] = []

    def replace(self, start: int, end: int, new: str) -> None:
        self.edits.append((start, end, new))

    def insert(self, at: int, new: str) -> None:
        self.edits.append((at, at, new))

    def result(self) -> str:
        out, last = [], len(self.src)
        order = sorted(range(len(self.edits)), key=lambda i: (self.edits[i][0], self.edits[i][1], i), reverse=True)
        for start, end, new in (self.edits[i] for i in order):
            if end > last:
                raise ValueError("two edits overlap; nothing was changed")
            out.append(self.src[end:last])
            out.append(new)
            last = start
        out.append(self.src[:last])
        return "".join(reversed(out))


def newline_of(src: str) -> str:
    return "\r\n" if "\r\n" in src[:4000] else "\n"


def set_attr(patch: Patch, el: Element, name: str, value: str) -> None:
    a = el.attr(name)
    if a:
        patch.replace(a.vstart, a.vend, escape(value))
    else:
        close = el.open_end - (2 if el.self_closing else 1)
        while close > el.start and patch.src[close - 1] in " \t\r\n":
            close -= 1
        patch.insert(close, f' {name}="{escape(value)}"')


def remove_attr(patch: Patch, el: Element, name: str) -> None:
    a = el.attr(name)
    if a:
        s = a.start
        while s > el.start and patch.src[s - 1] in " \t":
            s -= 1
        patch.replace(s, a.vend + 1, "")


def set_text(patch: Patch, el: Element, value: str) -> None:
    """Replace an element's text, keeping comments and child elements."""
    nodes = el.text_nodes
    if el.self_closing:
        patch.replace(el.open_end - 2, el.open_end, f">{escape(value, False)}</{el.tag}>")
    elif nodes:
        t = nodes[0]
        lead = len(t.raw) - len(t.raw.lstrip())
        trail = len(t.raw.rstrip())
        patch.replace(t.start + lead, t.start + trail, escape(value, False))
        for t2 in nodes[1:]:
            patch.replace(t2.start, t2.end, "")
    else:
        patch.insert(el.open_end, escape(value, False))
