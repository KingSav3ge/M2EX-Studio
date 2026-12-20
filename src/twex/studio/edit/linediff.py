"""The exact lines a save would change in one file, for a save plan's preview.

Used by TWEX's save plans (twex.save, through twex.actions.plan_dict) and the
map editor's save review (twex.studio). Standard library only, so the browser
edition can carry it.

    changes(old, new) -> {"kind": "text", "added": 2, "removed": 1,
                          "hunks": [{"line": 12, "removed": ["old"], "added": ["new", "more"]}],
                          "more": 0}

``line`` is the first line number the hunk touches in the file as it is now
(for a hunk that only adds, the line the new text goes before). A file that
isn't text gives {"kind": "binary", "note": "..."} with its sizes and how many
bytes differ. ``limit`` caps the lines listed in one file; ``more`` counts the
changed lines left out.
"""
from __future__ import annotations

import difflib
from pathlib import Path
from typing import List, Optional, Tuple

LINE_LIMIT = 60          # changed lines listed per file
NEW_FILE_LIMIT = 12      # lines listed for a file that is created or deleted
WIDTH = 200              # characters kept of one line
DIFF_CAP = 40000         # lines past which a middle part is not matched line by line


def decode(data: bytes) -> Optional[str]:
    """The text of a game file, or None if it isn't text."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError:
            return None
    if b"\x00" in data[:8192]:
        return None
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def _short(line: str) -> str:
    line = line.rstrip("\r\n")
    return line if len(line) <= WIDTH else line[:WIDTH] + f"... ({len(line):,} characters)"


def _binary_note(old: Optional[bytes], new: Optional[bytes]) -> str:
    if old is None:
        return f"new binary file, {len(new or b''):,} bytes"
    if new is None:
        return f"binary file removed ({len(old):,} bytes)"
    same = min(len(old), len(new))
    differ = sum(1 for a, b in zip(old, new) if a != b) + abs(len(old) - len(new))
    first = next((i for i in range(same) if old[i] != new[i]), same)
    size = f"{len(old):,} bytes" if len(old) == len(new) else f"{len(old):,} -> {len(new):,} bytes"
    return f"binary file, {size}, {differ:,} byte{'s' if differ != 1 else ''} differ (first at offset {first:,})"


def _opcodes(a: List[str], b: List[str]) -> List[Tuple[str, int, int, int, int]]:
    # common head and tail first: a save usually touches a few lines of a long file
    head = 0
    while head < len(a) and head < len(b) and a[head] == b[head]:
        head += 1
    tail = 0
    while tail < len(a) - head and tail < len(b) - head and a[-1 - tail] == b[-1 - tail]:
        tail += 1
    ma, mb = a[head:len(a) - tail], b[head:len(b) - tail]
    if not ma and not mb:
        return []
    if len(ma) + len(mb) > DIFF_CAP:
        return [("replace", head, head + len(ma), head, head + len(mb))]
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ma, mb, autojunk=False).get_opcodes():
        if tag != "equal":
            out.append((tag, i1 + head, i2 + head, j1 + head, j2 + head))
    return out


def changes(old: Optional[bytes], new: Optional[bytes], limit: int = LINE_LIMIT) -> dict:
    """What changes in one file between old and new bytes (None: no file)."""
    if old == new:
        return {"kind": "same"}
    t_old = decode(old) if old is not None else ""
    t_new = decode(new) if new is not None else ""
    if t_old is None or t_new is None:
        return {"kind": "binary", "note": _binary_note(old, new)}
    a, b = t_old.splitlines(), t_new.splitlines()
    if old is None or new is None:
        limit = min(limit, NEW_FILE_LIMIT)
    if a == b:
        how = "line endings" if t_old.replace("\r\n", "\n") == t_new.replace("\r\n", "\n") else "encoding or final newline"
        return {"kind": "text", "added": 0, "removed": 0, "hunks": [], "more": 0,
                "note": f"only the {how} change"}
    hunks, shown, more, added, removed = [], 0, 0, 0, 0
    for _tag, i1, i2, j1, j2 in _opcodes(a, b):
        removed += i2 - i1
        added += j2 - j1
        h = {"line": i1 + 1, "removed": [], "added": []}
        for key, src in (("removed", a[i1:i2]), ("added", b[j1:j2])):
            room = max(0, limit - shown)
            h[key] = [_short(x) for x in src[:room]]
            shown += len(h[key])
            more += len(src) - len(h[key])
        if h["removed"] or h["added"]:
            hunks.append(h)
    return {"kind": "text", "added": added, "removed": removed, "hunks": hunks, "more": more}


def of_change(root, c, limit: int = LINE_LIMIT) -> dict:
    """changes() for one planned FileChange (rel, action, data), against the file
    on disk now. Folders give {}."""
    if c.action in ("mkdir", "rmdir"):
        return {}
    target = Path(root) / c.rel
    old = target.read_bytes() if target.is_file() else None
    return changes(old, None if c.action == "delete" else c.data, limit)


def text(d: dict, indent: str = "      ") -> List[str]:
    """changes() as lines for reading: '@ line 12', '- old', '+ new'."""
    if not d or d.get("kind") == "same":
        return []
    if d["kind"] == "binary":
        return [indent + d["note"]]
    out = [indent + d["note"]] if d.get("note") else []
    for h in d["hunks"]:
        out.append(f"{indent}@ line {h['line']}")
        out += [f"{indent}- {x}" for x in h["removed"]]
        out += [f"{indent}+ {x}" for x in h["added"]]
    if d.get("more"):
        out.append(f"{indent}... {d['more']:,} more changed line{'s' if d['more'] != 1 else ''}")
    return out
