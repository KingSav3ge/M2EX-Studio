"""The Studio's MCP server: JSON-RPC 2.0, one message per line on stdin and
stdout (the MCP stdio transport), standard library only.

Start with ``python run.py --mcp``. Point a Claude or Codex plugin's MCP
configuration at that command. Logging goes to stderr; stdout carries only
protocol messages.
"""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from .. import __version__
from ..edit.mapdoc import StudioError
from .session import LAYERS, Session

PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")

AREA = {
    "type": "object",
    "description": 'Which map tiles (x east, y south, from the north-west corner): exactly one of '
                   '{"tiles": [[x, y], ...]}, {"rect": [x0, y0, x1, y1]} (corners included) or '
                   '{"circle": [x, y, radius]}.',
    "properties": {
        "tiles": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}, "minItems": 2,
                                             "maxItems": 2}},
        "rect": {"type": "array", "items": {"type": "integer"}, "minItems": 4, "maxItems": 4},
        "circle": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
    },
}


def _obj(props: Dict[str, Any], required=()) -> dict:
    return {"type": "object", "properties": props, "required": list(required), "additionalProperties": False}


# name -> (description, input schema, read only, destructive, call)
def tools(s: Session) -> Dict[str, tuple]:
    S, I, N, B = {"type": "string"}, {"type": "integer"}, {"type": "number"}, {"type": "boolean"}
    return {
        "studio_open": (
            "Open a mod folder (the one holding data, or data itself) in M2EX Studio, on a campaign's map "
            "(default: the first campaign). Refused while the open mod has unsaved changes unless discard is "
            "true. Returns the map's size, provinces, campaigns, whether it uses signed heights and any "
            "layer problems.",
            _obj({"mod": S, "campaign": S, "discard": B}, ["mod"]), True, False,
            lambda a: _open(s, a)),
        "studio_status": ("What is open, whether it has unsaved changes, and the undo and redo steps.",
                          _obj({}), True, False, lambda a: s.status()),
        "studio_inspect_tile": (
            "Describe one map tile as the Studio's Selection panel does: province, owner, settlement, "
            "height (signed HGT value on signed maps), ground, climate, features. Includes the "
            "m2ex-studio.selection/1 context.",
            _obj({"x": I, "y": I, "view": S}, ["x", "y"]), True, False,
            lambda a: s.inspect_tile(int(a["x"]), int(a["y"]), a.get("view") or "political")),
        "studio_province": ("One province: its record in descr_regions.txt, shown names, owner and "
                            "settlement level.", _obj({"name": S}, ["name"]), True, False,
                            lambda a: s.province(a["name"])),
        "studio_list_provinces": ("Provinces with their shown name, settlement, owner and colour; query "
                                  "filters by key, shown name or settlement.",
                                  _obj({"query": S, "limit": I}), True, False,
                                  lambda a: s.provinces(a.get("query", ""), int(a.get("limit", 200)))),
        "studio_palette": ("The values a layer can be painted with (provinces and @sea on regions; ground "
                           "types; climates; features...). Layers: " + ", ".join(LAYERS) + ".",
                           _obj({"layer": S}, ["layer"]), True, False, lambda a: s.palette(a["layer"])),
        "studio_paint": (
            "Paint a layer over an area with one palette value, as the Studio's brush does: settlement and "
            "port tiles are left alone and province warnings come back. One undo step; nothing is written "
            "to disk until studio_save. over=empty paints only tiles with no province (regions).",
            _obj({"layer": S, "value": S, "area": AREA, "over": S}, ["layer", "value", "area"]), False, False,
            lambda a: s.paint(a["layer"], a["value"], a["area"], a.get("over", "all"))),
        "studio_make_sea": ("Make an area sea on regions, heights and ground types together (legacy TGA "
                            "maps; refused on signed-height maps). One undo step.",
                            _obj({"area": AREA}, ["area"]), False, False, lambda a: s.make_sea(a["area"])),
        "studio_make_land": ("Make water tiles in an area land with a low height and a crossable ground "
                             "(legacy TGA maps). One undo step.", _obj({"area": AREA, "height": I}, ["area"]),
                             False, False, lambda a: s.make_land(a["area"], int(a.get("height", 24)))),
        "studio_heights": (
            "Change heights over an area: op raise, lower, smooth, flatten, set or noise, by amount (or to "
            "level for set/flatten). On signed maps this edits map_heights.hgt in game units, land only; "
            "on legacy maps the height TGA. One undo step.",
            _obj({"op": S, "area": AREA, "amount": N, "level": N}, ["op", "area"]), False, False,
            lambda a: s.heights(a["op"], a["area"], a.get("amount", 4), a.get("level"))),
        "studio_edit_province": (
            "Change a province's fields as the Province panel does: creator, rebels, legion, resources "
            "(list), triumph, farming, religions ([[name, percent], ...] adding to 100), shown, "
            "settlement_shown, owner, level. One undo step.",
            _obj({"name": S, "fields": {"type": "object"}}, ["name", "fields"]), False, False,
            lambda a: s.edit_province(a["name"], a["fields"])),
        "studio_check": ("Run Check map (every rule, or only the named ones) and list the findings and the "
                         "automatic fixes with how much each would do.",
                         _obj({"only": {"type": "array", "items": S}, "limit": I}), True, False,
                         lambda a: s.check(a.get("only"), int(a.get("limit", 300)))),
        "studio_fix": ("Apply one of Check map's automatic fixes by its code. One undo step.",
                       _obj({"code": S}, ["code"]), False, False, lambda a: s.fix(a["code"])),
        "studio_undo": ("Undo the last edit step (not a save).", _obj({}), False, False, lambda a: s.undo()),
        "studio_redo": ("Redo the last undone step.", _obj({}), False, False, lambda a: s.redo()),
        "studio_plan_save": ("What saving would write: each file, created, changed or removed, and why. "
                             "Writes nothing.", _obj({"label": S}), True, False,
                             lambda a: s.plan_save(a.get("label", "save"))),
        "studio_save": (
            "Write the open changes to the mod through the Studio's save: every file replaced is backed up "
            "in the mod's history, signed-height saves are read back and checked, and the save can be "
            "undone with studio_undo_save. Label says what the save is.",
            _obj({"label": S}, ["label"]), False, True, lambda a: s.save(a["label"])),
        "studio_history": ("The mod's saves, newest first, with the files each wrote.",
                           _obj({"limit": I}), True, False, lambda a: s.history(int(a.get("limit", 30)))),
        "studio_undo_save": (
            "Put back the files a save replaced, from its backup. Refused when they changed since, unless "
            "despite_conflicts. Reopens the mod.", _obj({"entry": S, "despite_conflicts": B}, ["entry"]),
            False, True, lambda a: s.undo_save(a["entry"], bool(a.get("despite_conflicts", False)))),
        "studio_forge_inbox": (
            "Process the Studio's Forge inbox against the open mod: take in work items, results and "
            "handoffs; check changesets; with apply, save them (each a History entry).",
            _obj({"apply": B}), False, True, lambda a: s.forge_inbox(bool(a.get("apply", False)))),
    }


def _open(s: Session, a: dict) -> dict:
    if a.get("discard") and s.doc is not None:
        s.doc = None
    return s.open(a["mod"], a.get("campaign"))


class Server:
    def __init__(self, config_dir: Optional[Path] = None, out=None):
        self.session = Session(config_dir)
        self.table = tools(self.session)
        self.out = out or sys.stdout

    def tool_list(self) -> list:
        return [{"name": n, "description": d, "inputSchema": schema,
                 "annotations": {"readOnlyHint": ro, "destructiveHint": destructive, "openWorldHint": False}}
                for n, (d, schema, ro, destructive, _f) in self.table.items()]

    def handle(self, msg: dict) -> Optional[dict]:
        method, mid = msg.get("method"), msg.get("id")
        if mid is None:                         # a notification: no answer
            return None
        try:
            if method == "initialize":
                want = (msg.get("params") or {}).get("protocolVersion")
                result = {"protocolVersion": want if want in PROTOCOLS else PROTOCOLS[0],
                          "capabilities": {"tools": {"listChanged": False}},
                          "serverInfo": {"name": "m2ex-studio", "title": "M2EX Studio", "version": __version__},
                          "instructions": "M2EX Studio's engine. Open a mod with studio_open; edits are undo "
                                          "steps in memory until studio_save, which backs up and records a "
                                          "History entry. Use a disposable copy unless the user named the mod."}
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": self.tool_list()}
            elif method == "tools/call":
                result = self.call((msg.get("params") or {}).get("name"), (msg.get("params") or {}).get("arguments") or {})
            else:
                return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Unknown method {method}"}}
        except Exception as exc:                # a bug: answer, don't die
            traceback.print_exc(file=sys.stderr)
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32603, "message": str(exc)}}
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    def call(self, name: str, args: dict) -> dict:
        if name not in self.table:
            return {"content": [{"type": "text", "text": f"Unknown tool {name}."}], "isError": True}
        try:
            out = self.table[name][4](args)
        except (StudioError, ValueError, KeyError, TypeError, OSError) as exc:
            return {"content": [{"type": "text", "text": f"Refused: {exc}"}], "isError": True}
        except Exception as exc:
            traceback.print_exc(file=sys.stderr)
            return {"content": [{"type": "text", "text": f"Studio error: {type(exc).__name__}: {exc}"}],
                    "isError": True}
        return {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False, default=str)}],
                "structuredContent": json.loads(json.dumps(out, default=str))}

    def serve(self, inp=None) -> None:
        for line in (inp or sys.stdin):
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except ValueError:
                self._send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
                continue
            batch = msg if isinstance(msg, list) else [msg]
            replies = [r for r in (self.handle(m) for m in batch if isinstance(m, dict)) if r is not None]
            if replies:
                self._send(replies if isinstance(msg, list) else replies[0])

    def _send(self, obj) -> None:
        self.out.write(json.dumps(obj, ensure_ascii=False) + "\n")
        self.out.flush()


def main(config_dir: Optional[Path] = None) -> int:
    # stdout belongs to the protocol: anything printed elsewhere goes to stderr
    for stream in (sys.stdin, sys.stdout):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", newline="\n")
    real = sys.stdout
    sys.stdout = sys.stderr
    try:
        Server(config_dir, out=real).serve(sys.stdin)
    finally:
        sys.stdout = real
    return 0
