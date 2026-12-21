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
        "studio_check": ("Run Check map (every rule, or only the named ones: a code such as strat.parse, or "
                         "a group such as strat, region, marker, mod) and list the findings and the "
                         "automatic fixes with how much each would do.",
                         _obj({"only": {"type": "array", "items": S}, "limit": I}), True, False,
                         lambda a: s.check(a.get("only"), int(a.get("limit", 300)))),
        "studio_fix": ("Apply one of Check map's automatic fixes by its code, or all of them (code \"all\": every "
                       "fix with something to do, in a set order, repeated until nothing changes). One undo step.",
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
        **campaign_tools(s.campaign),
    }


TILE = {"type": "array", "items": {"type": "integer"}, "minItems": 2, "maxItems": 2,
        "description": "A map tile [x, y] (x east, y south, from the north-west corner)."}
WHO = {"name": {"type": "string"}, "faction": {"type": "string"},
       "nth": {"type": "integer", "description": "Which of several characters with this name (0 first), "
                                                 "when faction alone doesn't tell them apart."}}
CHARACTER_FIELDS = {
    "type": "object",
    "description": "Any of: name, kind (named character, general, admiral, spy, ...), gender (male/female), "
                   "role (leader, heir or \"\"), age, tile [x, y], extras ([\"portrait x\", \"label y\"]), "
                   "traits ([[trait, level], ...]), ancillaries ([name, ...]), units ([{type, exp 0-9, "
                   "armour 0-3, weapon 0-3}, ...] or [[type, exp, armour, weapon], ...]). A list given "
                   "replaces the whole list.",
}


def campaign_tools(c) -> Dict[str, tuple]:
    """The Campaign, Characters and Objects tabs (descr_strat.txt)."""
    S, I, N, B = {"type": "string"}, {"type": "integer"}, {"type": "number"}, {"type": "boolean"}
    return {
        "studio_campaign": (
            "The open campaign's settings (start/end date, timescale, spawn values...), flags, faction "
            "rosters (playable, unlockable, nonplayable) and every faction with its AI, money and how many "
            "settlements and characters it has; also the resource and fort types.",
            _obj({}), True, False, lambda a: c.campaign()),
        "studio_edit_campaign": (
            "Change campaign settings ({start_date: \"1180 summer\", timescale: \"0.5\", ...}), flags "
            "({night_battles_enabled: true}) and rosters ({playable: [faction, ...]}, the whole list), as "
            "the Campaign tab does. One undo step.",
            _obj({"settings": {"type": "object"}, "flags": {"type": "object"}, "rosters": {"type": "object"}}),
            False, False, lambda a: c.edit_campaign(a.get("settings"), a.get("flags"), a.get("rosters"))),
        "studio_faction": (
            "One faction in the campaign: AI, ai_label, money, roster, settlements (with level and "
            "buildings), characters, and its standings and relations towards others and theirs towards it.",
            _obj({"name": S}, ["name"]), True, False, lambda a: c.faction(a["name"])),
        "studio_edit_faction": (
            "Change a faction's fields (ai, ai_label, denari, denari_kings_purse), standings ({faction: "
            "-1..1, or null to drop}) and relations ({faction: at_war_with | allied_to | neutral}); "
            "both_ways applies the standings and relations given from the other side too. One undo step.",
            _obj({"name": S, "fields": {"type": "object"}, "standings": {"type": "object"},
                  "relations": {"type": "object"}, "both_ways": B}, ["name"]), False, False,
            lambda a: c.edit_faction(a["name"], a.get("fields"), a.get("standings"), a.get("relations"),
                                     bool(a.get("both_ways", False)))),
        "studio_add_faction": (
            "Add a faction to the campaign: an empty section (AI, money) and a place in a roster. Give it "
            "provinces with studio_edit_province (owner) and characters with studio_add_character. Warns "
            "when descr_sm_factions.txt doesn't define it. One undo step.",
            _obj({"name": S, "ai": S, "denari": I, "roster": S}, ["name"]), False, False,
            lambda a: c.add_faction(a["name"], a.get("ai") or "balanced smith", int(a.get("denari", 10000)),
                                    a.get("roster", "playable"))),
        "studio_remove_faction": (
            "Take a faction out of the campaign with its characters, roster places and diplomacy; its "
            "settlements go to heir, or are removed when no heir is given. One undo step.",
            _obj({"name": S, "heir": S}, ["name"]), False, False,
            lambda a: c.remove_faction(a["name"], a.get("heir"))),
        "studio_characters": (
            "Characters in the campaign (all, or one faction's), with kind, tile and army size; query "
            "filters by name or kind.",
            _obj({"faction": S, "query": S, "limit": I}), True, False,
            lambda a: c.characters(a.get("faction"), a.get("query", ""), int(a.get("limit", 300)))),
        "studio_character": (
            "One character as the Characters tab's editor shows it: kind, gender, role, age, tile, extras, "
            "traits, ancillaries and army.", _obj(WHO, ["name"]), True, False,
            lambda a: c.character(a["name"], a.get("faction"), a.get("nth"))),
        "studio_edit_character": (
            "Change a character: any of its fields, including tile to move it. Refused on water unless it "
            "is an admiral or allow_water. Unknown units, traits and ancillaries come back as warnings. "
            "One undo step.",
            _obj(dict(WHO, fields=CHARACTER_FIELDS, allow_water=B), ["name", "fields"]), False, False,
            lambda a: c.edit_character(a["name"], a["fields"], a.get("faction"), a.get("nth"),
                                       bool(a.get("allow_water", False)))),
        "studio_add_character": (
            "Add a character to a faction (fields as for studio_edit_character; name required). Without a "
            "tile it stands at the faction's first settlement. One undo step.",
            _obj({"faction": S, "fields": CHARACTER_FIELDS, "allow_water": B}, ["faction", "fields"]),
            False, False,
            lambda a: c.add_character(a["faction"], a["fields"], bool(a.get("allow_water", False)))),
        "studio_remove_character": (
            "Delete a character and its army. One undo step.", _obj(WHO, ["name"]), False, False,
            lambda a: c.remove_character(a["name"], a.get("faction"), a.get("nth"))),
        "studio_objects": (
            "Resources, forts and watchtowers on the campaign map (all, one kind, or in an area), with the "
            "resource and fort types the mod has.",
            _obj({"kind": S, "area": AREA, "limit": I}), True, False,
            lambda a: c.objects(a.get("kind"), a.get("area"), int(a.get("limit", 500)))),
        "studio_add_object": (
            "Place a resource (type required), fort or watchtower on a land tile that isn't a settlement or "
            "port. One undo step.", _obj({"kind": S, "tile": TILE, "type": S, "extra": S}, ["kind", "tile"]),
            False, False, lambda a: c.add_object(a["kind"], a["tile"], a.get("type", ""), a.get("extra", ""))),
        "studio_move_object": (
            "Move the resource, fort or watchtower at tile to another land tile; type picks one when "
            "several share the tile. One undo step.",
            _obj({"kind": S, "tile": TILE, "to": TILE, "type": S}, ["kind", "tile", "to"]), False, False,
            lambda a: c.move_object(a["kind"], a["tile"], a["to"], a.get("type"))),
        "studio_delete_object": (
            "Delete the resource, fort or watchtower at tile. One undo step.",
            _obj({"kind": S, "tile": TILE, "type": S}, ["kind", "tile"]), False, False,
            lambda a: c.delete_object(a["kind"], a["tile"], a.get("type"))),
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
                                          "History entry. Call studio_plan_save and review its file list before "
                                          "studio_save. This is a separate session from the desktop window; "
                                          "save or close its unsaved work before editing the same mod. "
                                          "Use a disposable copy unless the user named the mod."}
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
