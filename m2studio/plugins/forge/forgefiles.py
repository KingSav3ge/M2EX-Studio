"""The hosted Forge's own record files, read into inbox records.

Three come out of the Forge (web app 0.6.1):

- **The handoff Markdown** (Sources & handoff > Export handoff,
  ``DLVA_Development_Handoff.md``, from ``dlva_export_handoff``)::

      # Deus Lo Vult: Ascendance — development handoff
      Imported source: KingSav3ge/Deus-Lo-Vult@<commit>
      ...
      ## Source limits
      - ...
      ## Development board
      - [In progress] <title> — <area>; <priority>; baseline <commit>
        <notes, indented two spaces>
      ## Validation evidence
      - <gate title>: <passed|failed|blocked|reported|not_run>; baseline <commit>; <source>
        <evidence, indented>

  It carries titles but no item ids or revisions.

- **The work-item list**, ``dlva_list_work_items``'s result:
  ``{"items": [{"id", "title", "area", "status", "priority", "notes",
  "baseline_sha", "revision", "updated_at"}]}``.

- **The validation gates**, ``dlva_release_readiness``'s result:
  ``{"ready", "baseline_consistent", "gates": [{"id", "title", "command",
  "status", "evidence", "baseline_sha", "revision", "updated_at",
  "attribution"}], "notice"}``.

Each becomes the same item and validation rows a ``m2ex-forge.inbox/1``
package holds, so they go through the same rules when taken in.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

#: the Forge's validation gates, by id and by title, to the Studio's checks
GATES: Dict[str, str] = {
    "source": "offline validation", "source verification": "offline validation",
    "map": "map compile", "native map compilation": "map compile",
    "selection": "faction selection", "faction selection": "faction selection",
    "campaign": "campaign start", "campaign start": "campaign start",
    "movement": "movement / end turn", "movement and end turn": "movement / end turn",
    "battle": "battle", "battle load and resolution": "battle",
    "save": "save / reload", "save and reload": "save / reload",
    "release": "archive integrity", "archive integrity": "archive integrity",
}
TITLE_MARK = "development handoff"
ITEM_LINE = re.compile(r"^- \[(?P<status>[^\]]+)\] (?P<title>.+) — (?P<area>[^;]+); (?P<priority>[^;]+); "
                       r"baseline (?P<baseline>\S+)\s*$")
GATE_LINE = re.compile(r"^- (?P<title>[^:]+): (?P<status>[a-z_ ]+); baseline (?P<baseline>\S+)(?:; (?P<source>.*))?$")
SOURCE_LINE = re.compile(r"^Imported source: (?P<repo>[^@\s]+)@(?P<commit>[0-9a-f]{40})")


def outcome(status: str) -> str:
    return str(status).strip().replace("_", " ").lower()


def check(gate_id: str, title: str) -> Optional[str]:
    return GATES.get(str(gate_id).strip().lower()) or GATES.get(str(title).strip().lower())


def slug(title: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return ("forge-" + s)[:120].rstrip("-") or "forge-item"


def is_handoff(text: str) -> bool:
    head = text[:4000]
    return head.startswith("# ") and TITLE_MARK in head.split("\n", 1)[0].lower() and \
        "\n## Development board" in text


def _blocks(lines: List[str]) -> List[Tuple[str, str]]:
    """Each ``- `` line with the indented lines under it."""
    out: List[Tuple[str, str]] = []
    for line in lines:
        if line.startswith("- "):
            out.append((line, ""))
        elif out and (line.startswith("  ") or not line.strip()):
            head, body = out[-1]
            out[-1] = (head, body + line[2:] + "\n" if line.strip() else body + "\n")
    return [(h, b.strip("\n")) for h, b in out]


def parse_handoff(text: str) -> dict:
    """The Markdown handoff as rows: items (no ids), validations, the source
    line and the source limits. Raises ValueError when a board or gate line
    doesn't have the shape the Forge writes."""
    lines = text.replace("\r\n", "\n").split("\n")

    def section(name: str) -> List[str]:
        try:
            start = next(i for i, l in enumerate(lines) if l.strip() == f"## {name}")
        except StopIteration:
            return []
        end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
        return lines[start + 1:end]

    source = next((m.groupdict() for m in map(SOURCE_LINE.match, lines[:20]) if m), {})
    items, validations, bad = [], [], []
    for head, body in _blocks(section("Development board")):
        m = ITEM_LINE.match(head)
        if not m:
            bad.append(head[:120])
            continue
        items.append({"title": m["title"].strip(), "area": m["area"].strip(), "status": m["status"].strip(),
                      "priority": m["priority"].strip(), "baseline": m["baseline"], "notes": body,
                      "revision": 0})
    for head, body in _blocks(section("Validation evidence")):
        m = GATE_LINE.match(head)
        if not m:
            bad.append(head[:120])
            continue
        c = check("", m["title"])
        if c is None:
            bad.append(f"unknown gate: {m['title']}")
            continue
        validations.append({"check": c, "outcome": outcome(m["status"]), "baseline": m["baseline"],
                            "evidence": body,
                            "notes": f"Forge gate: {m['title'].strip()}; {(m['source'] or '').strip()}".rstrip("; ")})
    if bad:
        raise ValueError(f"{len(bad)} line(s) are not in the Forge's handoff shape, e.g. {bad[0]!r}")
    limits = "\n".join(l for l in section("Source limits") if l.strip())
    return {"items": items, "validations": validations, "source": source, "limits": limits}


def items_from_list(raw: dict) -> List[dict]:
    out = []
    for it in raw.get("items", []):
        if not isinstance(it, dict):
            out.append(it)
            continue
        out.append({"id": it.get("id"), "title": it.get("title", ""), "area": it.get("area", ""),
                    "status": it.get("status", ""), "priority": it.get("priority", ""),
                    "notes": it.get("notes", ""), "baseline": it.get("baseline_sha") or it.get("baseline") or "",
                    "revision": it.get("revision", 0), "updated": it.get("updated_at", "")})
    return out


def validations_from_gates(raw: dict) -> List[dict]:
    out = []
    for g in raw.get("gates", []):
        if not isinstance(g, dict):
            out.append(g)
            continue
        c = check(g.get("id", ""), g.get("title", ""))
        title = g.get("title") or g.get("id") or "?"
        cmd = f"; command: {g['command']}" if g.get("command") else ""
        out.append({"check": c or f"unknown gate {title}", "outcome": outcome(g.get("status", "")),
                    "evidence": str(g.get("evidence") or ""), "baseline": str(g.get("baseline_sha") or ""),
                    "notes": f"Forge gate: {title} (revision {g.get('revision', '?')}){cmd}"})
    return out


def is_item_list(raw: dict) -> bool:
    items = raw.get("items")
    return (isinstance(items, list) and "format" not in raw and "schema" not in raw and
            all(isinstance(i, dict) and "id" in i and "title" in i for i in items[:5]))


def is_readiness(raw: dict) -> bool:
    return isinstance(raw.get("gates"), list) and "ready" in raw
