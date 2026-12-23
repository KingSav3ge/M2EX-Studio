"""What a mod can do about what shows where on screen.

In Medieval II (and in M2EX, whose documentation lists no layout file) the
place of each piece of the interface on screen is fixed by the engine. A
mod changes what is drawn there (the sprite sheets, see
:mod:`twit.studio.edit.sprites`), and it can:

- turn named campaign interface elements off for good, with the campaign
  script's ``disable_ui <element>`` (the names are the game's own list of
  campaign interface elements); the Studio keeps these in one marked block
  near the top of campaign_script.txt, run each time the script starts;
- in M2EX, choose the interface style the player starts with (classic or
  HD) and whether players may change it, in the ``UI`` section of
  descr_toggles_ex.txt (which only takes effect when descr_caps_ex.txt has
  ``enable_file_toggles true``).
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import List, Optional, Tuple

from ..formats.text import TextDoc, strip_comment
from ..game.moddata import ModData
from .mapdoc import MapDoc, StudioError
from .save import FileChange, SavePlan

BEGIN = "; >>> M2EX Studio: interface elements switched off (edit in the Studio)"
END = "; <<< M2EX Studio: interface elements"


def campaign_elements() -> List[str]:
    p = Path(__file__).resolve().parent.parent / "data" / "ui_elements_strat.txt"
    seen, out = set(), []
    for ln in p.read_text(encoding="utf-8").splitlines():
        n = ln.strip()
        if n and n != "null" and n not in seen:
            seen.add(n)
            out.append(n)
    return out


def script_path(doc: MapDoc) -> Optional[Path]:
    if not doc.campaign:
        return None
    return doc.mod.campaign_dir(doc.campaign) / "campaign_script.txt"


def switched_off(doc: MapDoc) -> List[str]:
    p = script_path(doc)
    if p is None or not p.is_file():
        return []
    lines = TextDoc.read(p).lines
    try:
        a = next(i for i, ln in enumerate(lines) if ln.strip() == BEGIN)
        b = next(i for i in range(a, len(lines)) if lines[i].strip() == END)
    except StopIteration:
        return []
    out = []
    for ln in lines[a + 1:b]:
        w = strip_comment(ln).split()
        if len(w) == 2 and w[0] == "disable_ui":
            out.append(w[1])
    return out


def plan_switch_off(doc: MapDoc, elements: List[str]) -> SavePlan:
    """Write the Studio's block (or remove it when ``elements`` is empty)."""
    p = script_path(doc)
    if p is None or not p.is_file():
        raise StudioError("This campaign has no campaign_script.txt.")
    known = set(campaign_elements())
    bad = [e for e in elements if e not in known]
    if bad:
        raise StudioError(f"Not campaign interface elements: {', '.join(bad)}.")
    t = TextDoc.read(p)
    lines = t.lines
    a = next((i for i, ln in enumerate(lines) if ln.strip() == BEGIN), None)
    if a is not None:
        b = next((i for i in range(a, len(lines)) if lines[i].strip() == END), None)
        if b is None:
            raise StudioError("campaign_script.txt has the Studio's start marker but not its end; fix it by hand.")
        t.delete(a, b + 1)
    if elements:
        at = next((i + 1 for i, ln in enumerate(t.lines) if strip_comment(ln).strip() == "script"), None)
        if at is None:
            raise StudioError("campaign_script.txt has no 'script' line to put the block after.")
        block = [BEGIN] + [f"    disable_ui {e}" for e in elements] + [END]
        t.insert(at, block)
    plan = SavePlan(doc.mod.root, "interface elements")
    plan.changes.append(FileChange(doc.mod.rel(p), "write", t.encode(),
                                   f"{len(elements)} interface element(s) switched off" if elements
                                   else "the Studio's interface block removed"))
    return plan


# -- M2EX interface style --------------------------------------------------------
_UI = re.compile(r"^\s*section\s+UI\b")


def interface_style(md: ModData) -> Tuple[Optional[str], Optional[bool], str, bool]:
    """(default, enabled, where the file is: mod/game/'', toggles on?)."""
    data = md.read_any("descr_toggles_ex.txt")
    where = md.where("descr_toggles_ex.txt") or ""
    caps = md.read_any("descr_caps_ex.txt")
    on = bool(caps and re.search(rb"^\s*enable_file_toggles\s+true", caps, re.M | re.I))
    if data is None:
        return None, None, "", on
    lines = data.decode("latin-1").splitlines()
    default = enabled = None
    inside = depth = 0
    for ln in lines:
        t = strip_comment(ln)
        if _UI.match(t):
            inside = 1
            depth = 0
            continue
        if inside:
            depth += t.count("{") - t.count("}")
            w = t.split()
            if depth == 1 and w[:1] == ["default"] and len(w) > 1:
                default = w[1]
            if depth == 1 and w[:1] == ["enabled"] and len(w) > 1:
                enabled = w[1].lower() == "true"
            if depth <= 0 and "}" in t:
                break
    return default, enabled, where, on


def plan_interface_style(doc: MapDoc, default: str, enabled: bool) -> SavePlan:
    if default not in ("classic", "hd"):
        raise StudioError("The interface style is classic or hd.")
    md = ModData(doc.mod.data)
    data = md.read_any("descr_toggles_ex.txt")
    if data is None:
        raise StudioError("Neither the mod nor the game has a descr_toggles_ex.txt (M2EX ships one).")
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "t.txt"
        p.write_bytes(data)
        t = TextDoc.read(p)
    lines = t.lines
    start = next((i for i, ln in enumerate(lines) if _UI.match(strip_comment(ln))), None)
    if start is None:
        raise StudioError("descr_toggles_ex.txt has no UI section.")
    depth, done = 0, set()
    for i in range(start + 1, len(lines)):
        s = strip_comment(lines[i])
        depth += s.count("{") - s.count("}")
        w = s.split()
        if depth == 1 and w[:1] in (["default"], ["enabled"]):
            ind = lines[i][:len(lines[i]) - len(lines[i].lstrip())]
            new = default if w[0] == "default" else ("true" if enabled else "false")
            t.set(i, f"{ind}{w[0]} {new}")
            done.add(w[0])
        if depth <= 0 and "}" in s:
            break
    if len(done) < 2:
        raise StudioError("The UI section lacks a default or enabled line; edit it by hand.")
    plan = SavePlan(doc.mod.root, "interface style")
    plan.changes.append(FileChange("data/descr_toggles_ex.txt", "write" if md.where("descr_toggles_ex.txt") == "mod"
                                   else "create", t.encode(),
                                   f"interface style {default}, players {'may' if enabled else 'may not'} change it"))
    return plan
