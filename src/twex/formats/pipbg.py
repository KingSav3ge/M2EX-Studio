"""descr_pip_backgrounds_ex.txt: the EX engines' optional plates behind pips (religion pips and the like).

Format from the engine's docs/pip_backgrounds.md (newer engine source than the Dec 4 and Pontus Dec 7 builds):

    pip_background_opacity 0..255
    pip_background_colour <r> <g> <b>
    pip_background <pip file name> <opacity> [<r> <g> <b>]
    pip_background_scope <scroll|details|label> <opacity> [<r> <g> <b>]

A per-pip line wins over a per-scope one, which wins over the global default; opacity 0 turns a plate off.
The label scope (the campaign-map settlement label) exists only in the Rome build (REX).
"""
from __future__ import annotations

from typing import Dict, List, Optional

from .text import clean_lines

SCOPES = ["scroll", "details", "label"]
KEYS = ["pip_background_opacity", "pip_background_colour", "pip_background", "pip_background_scope"]


def _byte(s: str) -> Optional[int]:
    return int(s) if s.isdigit() and 0 <= int(s) <= 255 else None


def check(text: str, game: str = "rex") -> Dict[str, object]:
    """{pips: {file name: line}, findings: [...]}"""
    out: List[dict] = []
    pips: Dict[str, int] = {}

    def bad(code, sev, msg, n):
        out.append({"code": code, "severity": sev, "message": msg, "line": n})

    for n, s in clean_lines(text):
        w = s.split()
        key = w[0].lower()
        args = w[1:]
        if key not in KEYS:
            bad("pipbg.line_unknown", "warning", f"'{w[0]}' isn't one of " + ", ".join(KEYS) + "; the engine "
                "ignores the line.", n)
            continue
        if key == "pip_background_opacity":
            if len(args) != 1 or _byte(args[0]) is None:
                bad("pipbg.value", "error", "pip_background_opacity takes one number from 0 to 255.", n)
            continue
        if key == "pip_background_colour":
            if len(args) != 3 or any(_byte(a) is None for a in args):
                bad("pipbg.value", "error", "pip_background_colour takes three numbers from 0 to 255 (r g b).", n)
            continue
        # per-pip and per-scope: a name, an opacity, then nothing or r g b
        if len(args) not in (2, 5) or any(_byte(a) is None for a in args[1:]):
            bad("pipbg.value", "error", f"{key} takes a {'pip file name' if key == 'pip_background' else 'scope'}, "
                "an opacity (0 to 255) and, optionally, r g b (0 to 255).", n)
            continue
        name = args[0].lower()
        if key == "pip_background_scope":
            if name not in SCOPES:
                bad("pipbg.scope", "error", f"scope {args[0]} isn't one of " + ", ".join(SCOPES) + ".", n)
            elif name == "label" and game != "rex":
                bad("pipbg.scope", "warning", "The label scope (the campaign-map settlement label) is in the Rome "
                    "build only; M2EX has no plate there.", n)
        else:
            if name in pips:
                bad("pipbg.twice", "warning", f"{args[0]} has a second pip_background line; the first is used.", n)
            pips.setdefault(name, n)
    return {"pips": pips, "findings": out}
