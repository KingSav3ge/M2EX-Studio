"""A small MCP server over stdin/stdout, with no dependencies.

It speaks JSON-RPC 2.0, one message per line, and offers the same functions
as the CLI (both call twex.actions). Every tool returns JSON text.

Tools that change files take "save". Without it they return the plan - each
file that would be created or changed, and why - and write nothing. With
save true they write, keeping what they replace in the folder's
.twex/history, and return the history entry that twex_undo takes back.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import traceback
from typing import Callable, Dict, Optional, Tuple

from .. import PROJECT, __version__, about, actions, runlog
from ..inspect import campaign_summary
from ..mod import Mod, ModError
from ..save import SaveError
from ..sim import SimConfig, run_batch, simulate

PROTOCOL = "2024-11-05"

_MOD = {
    "mod": {"type": "string", "description": "The mod folder, the one with data inside it."},
    "base_data": {"type": "string", "description": "A game or parent-mod folder for files the mod doesn't have."},
    "campaign": {"type": "string", "description": "Campaign folder name. Default imperial_campaign."},
    "game": {"type": "string", "enum": ["m2ex", "rex"], "description": "Default: worked out from the files."},
}
_SIM = {
    **_MOD,
    "turns": {"type": "integer", "minimum": 1, "default": 50},
    "seed": {"type": "integer", "default": 0},
    "config": {"type": "object", "description": "Sim settings to change; see twex_sim_config for the names. "
                                                "{\"parts\": {\"fleets\": false}} switches a part of the model off "
                                                "(family, agents, diplomacy, religion, unrest, pope, senate, missions, "
                                                "buildings, mercenaries, fleets, hordes, emergence, forts, script)."},
    "overrides": {"type": "object", "description": "What-if changes to the start, without editing the mod: "
                  "{factions: {name: {money, kings_purse, ai_military}}, regions: {name: {owner, population, level, "
                  "castle, farm_level, resources, buildings}}, relations: [[a, b, war|allied|neutral]]}."},
    "adjacency": {"type": "string", "enum": ["auto", "complete"], "default": "auto"},
    "links": {"type": "array", "description": "Region links as [[a, b], ...], instead of map_regions.tga."},
}


def _schema(props: dict, required=("mod",)) -> dict:
    return {"type": "object", "properties": props, "required": list(required), "additionalProperties": False}


def _mod(a: dict) -> Mod:
    return Mod(Path(a["mod"]), Path(a["base_data"]) if a.get("base_data") else None)


def _sim_args(a: dict) -> dict:
    return dict(campaign=a.get("campaign"), game=a.get("game"), turns=int(a.get("turns", 50)),
                seed=int(a.get("seed", 0)), cfg=SimConfig.from_dict(a["config"]) if a.get("config") else None,
                overrides=a.get("overrides"), adjacency=a.get("adjacency", "auto"), links=a.get("links"))


TOOLS: Dict[str, Tuple[str, dict, Callable[[dict], object]]] = {
    "twex_about": ("Version and credits of the Total War Extended: Engine & Mod Building Tool.",
                   _schema({}, ()), lambda a: about()),
    "twex_detect_game": ("Whether a mod is for M2EX (Medieval II) or REX (Rome), and why. Reads only.",
                         _schema({k: _MOD[k] for k in ("mod", "base_data", "campaign")}),
                         lambda a: _mod(a).detect_game(a.get("campaign"))),
    "twex_campaign": ("A campaign's starting position from descr_strat.txt: dates, factions, money, settlements, "
                      "armies, units missing from export_descr_unit.txt and lines that could not be read. Reads only.",
                      _schema(_MOD), lambda a: campaign_summary(_mod(a), a.get("campaign"), a.get("game"))),
    "twex_sim_run": ("Simulate one campaign without the game and return the ranking, events and the model's "
                     "assumptions. A strategic model, not the engine: compare runs with each other. Same seed, same "
                     "result. Reads only.",
                     _schema({**_SIM, "timeline": {"type": "boolean", "default": False},
                              "events": {"type": "boolean", "default": True}}),
                     lambda a: simulate(_mod(a), events=a.get("events", True), timeline=a.get("timeline", False),
                                        **_sim_args(a))),
    "twex_sim_batch": ("Simulate many campaigns from the same start with different seeds and add them up per "
                       "faction: survival rate, how often it leads, regions held. For balance checks. Reads only.",
                       _schema({**_SIM, "runs": {"type": "integer", "minimum": 1, "default": 20}}),
                       lambda a: run_batch(_mod(a), runs=int(a.get("runs", 20)), **_sim_args(a))),
    "twex_sim_diff": ("Balance check for a change: run two batches from the same seeds and return what moved per "
                      "faction (survival, lead rate, regions, strength, money). The second batch is the same mod "
                      "with overrides, or another mod folder given as against (such as an edited working copy). "
                      "A model, not the engine. Reads only.",
                      _schema({**{k: v for k, v in _SIM.items() if k != "overrides"},
                               "overrides": _SIM["overrides"], "against": {"type": "string", "description":
                                                                          "Another mod folder to compare with."},
                               "runs": {"type": "integer", "minimum": 1, "default": 20}}),
                      lambda a: actions.sim_diff(a["mod"], a.get("against"), a.get("overrides"), a.get("base_data"),
                                                 a.get("campaign"), a.get("game"), int(a.get("turns", 50)),
                                                 int(a.get("runs", 20)), int(a.get("seed", 0)), a.get("config"),
                                                 a.get("adjacency", "auto"), a.get("links"))),
    "twex_sim_config": ("The simulator's settings and their defaults.", _schema({}, ()),
                        lambda a: SimConfig().to_dict()),
    "twex_sim_baseline": ("Test data for balance and for comparing the model with the game: many seeded campaigns "
                          "of one start, each faction's median and quartiles at checkpoint turns (towns, money, "
                          "income, strength, units), its wars, peace, alliances, conquests, survival and the turn it "
                          "fell, with the seeds, settings and files read (SHA-256). With the part cai on, M2EX "
                          "factions go to war by their descr_campaign_ai_db_ex.xml labels. Reads only.",
                          _schema({**_SIM, "runs": {"type": "integer", "minimum": 1, "default": 20},
                                   "checkpoints": {"type": "array", "items": {"type": "integer"}},
                                   "label": {"type": "string"}, "jobs": {"type": "integer", "minimum": 1,
                                                                         "default": 1}}),
                          lambda a: _baseline(a)),
    "twex_sim_baseline_compare": ("Two baselines of the same start (their JSON, as twex_sim_baseline returned "
                                  "them): each faction's change in a measure at the last checkpoint, largest first.",
                                  _schema({"a": {"type": "object"}, "b": {"type": "object"},
                                           "key": {"type": "string", "default": "regions"},
                                           "top": {"type": "integer", "default": 25}}, ("a", "b")),
                                  lambda a: _baseline_mod().compare(a["a"], a["b"], a.get("key", "regions"),
                                                                    int(a.get("top", 25)))),
}


def _baseline_mod():
    from ..sim import baseline
    return baseline


def _baseline(a: dict):
    kw = _sim_args(a)
    kw.pop("adjacency", None)
    kw.pop("links", None)
    return _baseline_mod().baseline(_mod(a), runs=int(a.get("runs", 20)), checkpoints=a.get("checkpoints") or
                                    (10, 25, 50), jobs=int(a.get("jobs", 1)), label=a.get("label", ""), **kw)


_S, _I, _B = {"type": "string"}, {"type": "integer"}, {"type": "boolean"}
_GAME = {"type": "string", "enum": ["m2ex", "rex"]}
_SAVE = {"type": "boolean", "default": False,
         "description": "False (default): return the plan and write nothing. True: write it, with a backup in "
                        "the folder's .twex/history that twex_undo takes back."}
_MODG = {k: _MOD[k] for k in ("mod", "base_data", "game")}

#: tools that can write (with save true); every other tool only reads
WRITES = {"twex_engine_build", "twex_load_test", "twex_archive_build", "twex_strings_bin", "twex_strings_build", "twex_ui_edit_sprites",
          "twex_ui_edit_layout", "twex_agents_install", "twex_agents_plugin", "twex_archive_extract", "twex_fix", "twex_undo", "twex_copy_mod", "twex_new_mod", "twex_strat_edit", "twex_script_convert",
          "twex_script_new", "twex_engine_install"}

TOOLS.update({
    "twex_games": ("What differs between M2EX and REX: exe, solution, data tree, package, where a mod folder "
                   "sits and the command that starts it, and the build configurations.",
                   _schema({}, ()), lambda a: actions.games()),
    "twex_check": ("Check a mod: every finding with a code, a severity (fatal, error, warning, note), the file "
                   "and line, and the code of an automatic fix where there is one. Follows references from the "
                   "campaign to factions, regions, units and buildings, through the mod and then base_data. "
                   "only names rule groups: strat, factions, units, models, buildings, refs, map, script, files, ai. "
                   "baseline: a known-good copy of the mod (such as the last version that started); each finding "
                   "then says in_baseline, and baseline counts the new ones. Reads only.",
                   _schema({**_MOD, "only": {"type": "array", "items": _S}, "limit": {"type": "integer", "default": 300},
                            "baseline": _S}),
                   lambda a: actions.check(a["mod"], a.get("base_data"), a.get("campaign"), a.get("game"),
                                           a.get("only"), int(a.get("limit", 300)), a.get("baseline"))),
    "twex_fix": ("Apply automatic fixes from twex_check by code (or [\"all\"]). Returns the plan; writes only "
                 "with save.",
                 _schema({**_MOD, "codes": {"type": "array", "items": _S}, "save": _SAVE}, ("mod", "codes")),
                 lambda a: actions.fix(a["mod"], list(a["codes"]), a.get("base_data"), a.get("campaign"),
                                       a.get("game"), bool(a.get("save", False)))),
    "twex_triage": ("One report on a mod's state: the checks, the game's last log and crash report if the mod "
                    "sits in a game folder (or log names one), and what to do first. baseline: the last version "
                    "known to start; what to do first then counts only findings it doesn't also have. Without it "
                    "the mod's last good start is used when TWEX has one ('none': no baseline). Reads only.",
                    _schema({**_MOD, "log": _S, "baseline": _S}),
                    lambda a: actions.triage(a["mod"], a.get("base_data"), a.get("campaign"), a.get("game"), a.get("log"),
                                             a.get("baseline"))),
    "twex_mod_diff": ("What changed between two snapshots of a mod (such as the last version that started and "
                      "today's): files under data added, removed or changed, and by name the units, regions, "
                      "settlements, factions and characters added, removed or changed, each changed field with "
                      "was and now. Both are read through base_data. With old alone, old is the mod, compared "
                      "with its last good start (twex_last_good). Reads only.",
                      _schema({"old": _S, "new": _S, "base_data": _S, "campaign": _S,
                               "limit": {"type": "integer", "default": 200}}, ("old",)),
                      lambda a: actions.mod_diff(a["old"], a.get("new"), a.get("base_data"), a.get("campaign"),
                                                 int(a.get("limit", 200)))),
    "twex_last_good": ("The mod's last good start: a snapshot TWEX keeps in <mod>/.twex/last-good when a start "
                       "from TWEX reaches the campaign map. twex_triage compares with it when no baseline is "
                       "given; twex_mod_diff with the mod alone lists what changed since. take keeps the mod as "
                       "it is now (only when the user says this version works). Writes only inside .twex.",
                       _schema({"mod": _S, "take": _B}),
                       lambda a: actions.last_good(a["mod"], bool(a.get("take", False)))),
    "twex_log": ("Read a system.log.txt: problems grouped, repeats counted, each tied to the file and line the "
                 "game names, with what the common ones mean; and the newest crash report beside it. Give log, "
                 "or mod to find the log from its game folder. Reads only.",
                 _schema({"log": _S, "mod": _S, "game": _GAME, "worst": {"type": "string", "default": "warning"},
                          "limit": {"type": "integer", "default": 100}}, ()),
                 lambda a: actions.log_report(a.get("log"), a.get("mod"), a.get("game"), a.get("worst", "warning"),
                                              int(a.get("limit", 100)))),
    "twex_archive_list": ("What is in a Medieval II .pack (v3 or v4) or a Rome .pak: file names and sizes. match "
                          "takes name patterns, comma separated (*.txt, data/world/*). Reads only.",
                          _schema({"archive": _S, "match": _S, "limit": {"type": "integer", "default": 200}}, ("archive",)),
                          lambda a: actions.archive_list(a["archive"], a.get("match", ""), int(a.get("limit", 200)))),
    "twex_archive_extract": ("Unpack files from the game's archives into a folder, to pass as base_data when the "
                             "game keeps its files in archives. Existing files in dest are never replaced; list "
                             "archives in the order the game should prefer them. Returns what would be written; "
                             "writes only with save.",
                             _schema({"archives": {"type": "array", "items": _S}, "dest": _S, "match": _S, "save": _SAVE},
                                     ("archives", "dest")),
                             lambda a: actions.archive_extract(list(a["archives"]), a["dest"], a.get("match", ""),
                                                               bool(a.get("save", False)))),
    "twex_port_report": ("What a mod uses that the other engine lacks, as a list of work for porting it: events "
                         "and conditions in its campaign script, Squirrel API members in its .nut files, and "
                         "descr_strat.txt lines the other game doesn't read. to is the engine to port to. "
                         "engine_source (an engine checkout) makes the Squirrel part exact. Reads only.",
                         _schema({**_MOD, "to": _GAME, "engine_source": _S, "limit": {"type": "integer", "default": 40}},
                                 ("mod", "to")),
                         lambda a: actions.port_report(a["mod"], a["to"], a.get("base_data"), a.get("campaign"),
                                                       a.get("game"), a.get("engine_source"), int(a.get("limit", 40)))),
    "twex_agents_list": ("The TWEX Agent TWEX ships (twex-agent by KingSav3ge / Ian "
                         "Cameron): its lead agent, twex-modder, and its helper agents (validator, crash debugger, "
                         "cartographer, campaign setup, units, battle models, balance, strings, 2D art, Squirrel "
                         "scripts, engine builds), with how to install them.",
                         _schema({}, ()), lambda a: actions.agents_list()),
    "twex_agents_install": ("Put the TWEX Agent's agents (names: some of them; default all) in a project's "
                            ".claude/agents folder and its twex-modding skill in .claude/skills. Returns the plan; "
                            "writes only with save.",
                            _schema({"project": _S, "names": {"type": "array", "items": _S}, "save": _SAVE},
                                    ("project",)),
                            lambda a: actions.agents_install(a["project"], a.get("names"), bool(a.get("save", False)))),
    "twex_agents_plugin": ("Write the whole twex-agent Claude Code plugin (a local marketplace: agents, skill, "
                           "commands, edit guard, TWEX's MCP server) into a folder, for 'claude plugin marketplace "
                           "add'. Returns the plan; writes only with save.",
                           _schema({"folder": _S, "save": _SAVE}, ("folder",)),
                           lambda a: actions.agents_plugin(a["folder"], bool(a.get("save", False)))),
    "twex_history": ("The saves twex made in a folder (a mod or a game folder), newest first.",
                     _schema({"folder": _S}, ("folder",)), lambda a: actions.history(a["folder"])),
    "twex_stats": ("How TWEX's own runs went on this computer (ok, problems found, refused, crashed: a bug in TWEX), "
                   "by tool, with the last failures; and for each mod that had a full check, its open issues by "
                   "severity, what is new, back or solved since the check before, and the last solved. mod keeps "
                   "to one mod; days 0 is everything kept. Reads only.",
                   _schema({"mod": _S, "days": {"type": "integer", "minimum": 0, "default": 30},
                            "limit": {"type": "integer", "minimum": 0, "default": 15}}, ()),
                   lambda a: actions.stats(int(a.get("days", 30)), a.get("mod"), int(a.get("limit", 15)))),
    "twex_undo": ("Take a save back: the files it replaced return, and the undo is itself in the history. "
                  "Refused when a file changed since, unless despite_conflicts.",
                  _schema({"folder": _S, "entry": _S, "despite_conflicts": _B}, ("folder", "entry")),
                  lambda a: actions.undo(a["folder"], a["entry"], bool(a.get("despite_conflicts", False)))),
    "twex_copy_mod": ("Make a working copy of a mod folder to try changes on. Use this before editing a mod "
                      "the user didn't name as disposable.",
                      _schema({"mod": _S, "dest": _S}, ("mod", "dest")),
                      lambda a: actions.copy_mod(a["mod"], a["dest"])),
    "twex_new_mod": ("A new mod folder for M2EX or REX: launcher, data folder, README; optionally a campaign "
                     "copied from base_data (from_campaign) and a first Squirrel script. parent is the game's "
                     "mods folder (M2EX) or the game folder (REX). Returns the plan; writes only with save.",
                     _schema({"parent": _S, "name": _S, "game": _GAME, "base_data": _S, "from_campaign": _S,
                              "script": _S, "script_kind": {"type": "string", "enum": ["module", "plugin"]},
                              "save": _SAVE}, ("parent", "name", "game")),
                     lambda a: actions.new_mod(a["parent"], a["name"], a["game"], a.get("base_data"),
                                               a.get("from_campaign"), a.get("script"),
                                               a.get("script_kind", "module"), bool(a.get("save", False)))),
    "twex_strat_ops": ("The campaign edit operations twex_strat_edit takes, with an example of each.",
                       _schema({}, ()), lambda a: actions.strat_ops()),
    "twex_strat_edit": ("Edit a campaign's descr_strat.txt with a list of operations (see twex_strat_ops): "
                        "settings, flags, rosters, faction money and AI, settlement owner and fields, add or "
                        "remove settlements and factions, move or remove characters, diplomacy. Only the lines "
                        "concerned change; a result that wouldn't read cleanly is refused. adopt puts an edited "
                        "copy in the mod when the file is the base game's. Returns the plan; writes only with save.",
                        _schema({**_MOD, "ops": {"type": "array", "items": {"type": "object"}}, "adopt": _B,
                                 "save": _SAVE}, ("mod", "ops")),
                        lambda a: actions.strat_edit(a["mod"], list(a["ops"]), a.get("base_data"), a.get("campaign"),
                                                     a.get("game"), bool(a.get("adopt", False)),
                                                     bool(a.get("save", False)))),
    "twex_script_vocab": ("Search the engine's events, conditions or campaign-script commands for one game: name, "
                          "description, what an event exports, parameters and a sample, and whether the other "
                          "engine has it too. Use this instead of reading engine source. Reads only.",
                          _schema({"kind": {"type": "string", "enum": ["events", "conditions", "commands"]},
                                   "game": _GAME,
                                   "query": _S, "category": _S, "limit": {"type": "integer", "default": 30}},
                                  ("kind", "game")),
                          lambda a: actions.script_vocab(a["kind"], a["game"], a.get("query", ""),
                                                         a.get("category", ""), int(a.get("limit", 30)))),
    "twex_script_compare": ("Events, conditions or commands that M2EX has and REX lacks, and the reverse: what a "
                            "script ported between the games can't rely on.",
                            _schema({"kind": {"type": "string", "enum": ["events", "conditions", "commands"]}}, ()),
                            lambda a: actions.script_compare(a.get("kind", "events"))),
    "twex_script_api": ("Search the engine's Squirrel API: classes, properties (type, read-only or read/write) "
                        "and functions (parameters, return type), and the Enum tables. No query and no owner "
                        "gives a summary with the class names. game rex leaves out members marked Medieval II "
                        "only. api_file names another api.d.nut: a path, or m2ex / rex for that engine's own "
                        "generated file in engine_source. Reads only.",
                        _schema({"query": _S, "owner": _S, "game": _GAME,
                                 "kind": {"type": "string", "enum": ["function", "property", "enum"]},
                                 "limit": {"type": "integer", "default": 40}, "api_file": _S,
                                 "engine_source": _S}, ()),
                        lambda a: actions.script_api_search(a.get("query", ""), a.get("owner", ""), a.get("game", ""),
                                                            a.get("kind", ""), int(a.get("limit", 40)), a.get("api_file"),
                                                            a.get("engine_source"))),
    "twex_script_api_diff": ("Compare two Squirrel API files: the classes and members each has that the other "
                             "lacks. a and b are each a path, \"shipped\" (the file twex carries), or m2ex / rex "
                             "for the file that engine generates in engine_source (an engine source checkout). "
                             "Use it to see what REX lacks that M2EX has, or how far the shipped file is behind "
                             "the engine. Reads only.",
                             _schema({"a": _S, "b": _S, "engine_source": _S, "limit": {"type": "integer", "default": 60}},
                                     ("a",)),
                             lambda a: actions.script_api_diff(a["a"], a.get("b"), a.get("engine_source"),
                                                               int(a.get("limit", 60)))),
    "twex_script_convert": ("Convert a campaign text script to Squirrel, Lua or another text dialect. Give from "
                            "and to profiles, or game for its text-to-Squirrel pair. Squirrel targets use TWEX's "
                            "own writer: Squirrel that runs on that engine's real API (::events.on, "
                            "evaluateCondition, runScriptCommand), one file with its runtime inside, and a report "
                            "of findings (error = won't work as written, warning = works differently) with lines. "
                            "writer original keeps the Total War Script Converter's portable sketch. Without out "
                            "or mod the text is returned; out writes a file outside any mod; mod plans it into "
                            "the mod's script folder, written only with save.",
                            _schema({"src": _S, "from": _S, "to": _S, "game": _GAME, "out": _S, "mod": _S, "edb": _S,
                                     "resources": _S, "optimize": _B, "writer": _S, "save": _SAVE}, ("src",)),
                            lambda a: actions.script_convert_file(a["src"], a.get("from"), a.get("to"), a.get("game"),
                                                                  a.get("out"), a.get("mod"), a.get("edb"),
                                                                  a.get("resources"), bool(a.get("optimize", False)),
                                                                  bool(a.get("save", False)), a.get("writer") or "twex")),
    "twex_script_new": ("Add a first Squirrel script to a mod: a module under script/modules (loaded by the base "
                        "game's script) or a plugin with its own manifest. Returns the plan; writes only with save.",
                        _schema({**_MODG, "name": _S, "kind": {"type": "string", "enum": ["module", "plugin"]},
                                 "save": _SAVE}, ("mod", "name")),
                        lambda a: actions.script_new(a["mod"], a["name"], a.get("kind", "module"), a.get("game"),
                                                     bool(a.get("save", False)))),
    "twex_script_check": ("Check a mod's .nut files against the API file: members that are Medieval II only, "
                          "used in a REX mod. Reads only.",
                          _schema({**_MODG, "api_file": _S}),
                          lambda a: actions.script_check(a["mod"], a.get("game"), a.get("api_file"))),
    "twex_engine_doctor": ("Whether this machine can build REX and M2EX (Windows with MSVC), and what is missing.",
                           _schema({}, ()), lambda a: actions.engine_doctor()),
    "twex_engine_source": ("Check a checkout of the engine source: required files and folders, branch and "
                           "commit, both games' data trees and campaigns, shared-data collisions. Reads only.",
                           _schema({"source": _S}, ("source",)), lambda a: actions.engine_source_check(a["source"])),
    "twex_engine_plan": ("The commands that build the engines from a source checkout, in order with the reason "
                         "for each: game m2ex, rex or all; config Fast, Debug, Release, Bench, Retail (and the "
                         "clang and sanitizer ones). Runs nothing.",
                         _schema({"source": _S, "game": {"type": "string", "enum": ["m2ex", "rex", "all"]},
                                  "config": _S, "package": _B, "steam": _B, "first_time": _B,
                                  "method": {"type": "string", "enum": ["build.py", "msbuild"]}}, ("source",)),
                         lambda a: actions.engine_plan(a["source"], a.get("game", "all"), a.get("config", "Release"),
                                                       bool(a.get("package", False)), bool(a.get("steam", False)),
                                                       bool(a.get("first_time", False)),
                                                       a.get("method", "build.py"))),
    "twex_engine_build": ("Build the engines from a source checkout: the plan from twex_engine_plan and, with run "
                          "true, carrying it out (Windows with Visual Studio only; long). method build.py (the "
                          "engine's script) or msbuild (the M2TW Build Tool's sequence: NvTriStrip, BaseClasses, "
                          "then the full build). Without run, nothing runs. Only run when the user asked to build.",
                          _schema({"source": _S, "game": {"type": "string", "enum": ["m2ex", "rex", "all"]},
                                   "config": _S, "package": _B, "steam": _B, "first_time": _B,
                                   "method": {"type": "string", "enum": ["build.py", "msbuild"]}, "run": _B, "log": _S},
                                  ("source",)),
                          lambda a: actions.engine_build(a["source"], a.get("game", "all"), a.get("config", "Release"),
                                                         bool(a.get("package")), bool(a.get("steam")),
                                                         bool(a.get("first_time")), a.get("method", "build.py"),
                                                         bool(a.get("run")), a.get("log"))),
    "twex_load_test": ("Does the game load? Start REX.exe or M2EX.exe unattended, once per case (menu, campaign, "
                       "battle), and judge from system.log.txt whether it got there while still running (the M2TW "
                       "Build Tool's test). Off Windows give runner (such as [\"wine\"]). Without run, only the plan; "
                       "with run the game starts on this machine, so only when the user asked for a test.",
                       _schema({"game_dir": _S, "game": _GAME, "cases": {"type": "array", "items": _S}, "mod": _S,
                                "campaign": _S, "battle": _S, "runner": {"type": "array", "items": _S},
                                "timeout": {"type": "number"}, "out_dir": _S, "run": _B}, ("game_dir",)),
                       lambda a: actions.load_test(a["game_dir"], a.get("game", "m2ex"), a.get("cases"), a.get("mod"),
                                                   a.get("campaign", "imperial_campaign"), a.get("battle"),
                                                   a.get("runner"), a.get("timeout"), a.get("out_dir"),
                                                   bool(a.get("run")))),
    "twex_archive_build": ("Put a folder's files into a new archive: pack3 (Medieval II's own .pack layout, 64 KiB "
                           "blocks LZO1X compressed as the game's own packs are), pack4 (M2EX's newer .pack, zstd "
                           "when Python has it), pak0 or pak1 (Rome, stored). compress false stores every file. "
                           "Names are paths from the folder, with prefix before them. Returns the plan; writes only "
                           "with save. No TWEX-built archive has been loaded by the game yet.",
                           _schema({"folder": _S, "out": _S, "format": {"type": "string", "enum":
                                    ["pack3", "pack4", "pak0", "pak1"]}, "prefix": _S, "match": _S,
                                    "compress": {"type": "boolean", "default": True}, "save": _SAVE},
                                   ("folder", "out")),
                           lambda a: actions.archive_build(a["folder"], a["out"], a.get("format", "pack3"),
                                                           a.get("prefix", ""), a.get("match", ""),
                                                           bool(a.get("save", False)), bool(a.get("compress", True)))),
    "twex_strings_build": ("Compile a mod's strings .txt ({tag}value lines) into the .txt.strings.bin the engine "
                           "also reads, beside it unless out is given. style auto: enumerated (by position) for "
                           "shared, tooltips, battle, strat and battle_ed, hashed (tag and value) otherwise. The "
                           "engine reads the .bin only where there is no .txt of that name. Returns the plan; "
                           "writes only with save.",
                           _schema({"file": _S, "out": _S, "style": {"type": "string", "enum":
                                    ["auto", "hashed", "enumerated"]}, "game": _GAME, "save": _SAVE}, ("file",)),
                           lambda a: actions.strings_build(a["file"], a.get("out"), a.get("style", "auto"),
                                                           a.get("game", "m2ex"), bool(a.get("save", False)))),
    "twex_strings_bin": ("Read a compiled .strings.bin (the base game's text) and, with out, plan the UTF-16 .txt "
                         "a mod keeps. Writes only with save.",
                         _schema({"file": _S, "out": _S, "save": _SAVE}, ("file",)),
                         lambda a: actions.strings_bin(a["file"], a.get("out"), bool(a.get("save", False)))),
    "twex_ui_sprites": ("Rome's sprite sheets (.sd.xml, or a binary .sd/.rsd): each page (a .tga) and the sprites "
                        "cut from it, and any sprite off its page. Reads only.", _schema({"file": _S}, ("file",)),
                        lambda a: actions.ui_sprites(a["file"])),
    "twex_ui_sd_to_xml": ("A binary sprite sheet (Medieval II's .sd v6, Rome's .rsd v2-v5) as the version-7 .sd.xml "
                          "the EX engines read. Returns the plan; writes only with save.",
                          _schema({"file": _S, "out": _S, "root": _S, "save": _SAVE}, ("file",)),
                          lambda a: actions.ui_sd_to_xml(a["file"], a.get("out"), a.get("root"),
                                                         bool(a.get("save", False)))),
    "twex_ui_edit_sprites": ("Move or resize sprites on a .sd.xml: edits [{name, x, y, w, h}]; only those numbers "
                             "change. Returns the plan; writes only with save.",
                             _schema({"file": _S, "edits": {"type": "array", "items": {"type": "object"}}, "root": _S,
                                      "save": _SAVE}, ("file", "edits")),
                             lambda a: actions.ui_edit_sprites(a["file"], a["edits"], a.get("root"),
                                                               bool(a.get("save", False)))),
    "twex_ui_layout": ("A Rome menu layout (.lnt): its pages, UI pieces (identifier, text, x, y, width, height) "
                       "and textures, and any piece off the layout. Reads only.", _schema({"file": _S}, ("file",)),
                       lambda a: actions.ui_layout(a["file"])),
    "twex_ui_edit_layout": ("Move or resize UI pieces in a .lnt: edits [{piece, x, y, w, h}] (piece is its name, "
                            "or name#2 for the second of that name). Returns the plan; writes only with save.",
                            _schema({"file": _S, "edits": {"type": "array", "items": {"type": "object"}}, "root": _S,
                                     "save": _SAVE}, ("file", "edits")),
                            lambda a: actions.ui_edit_layout(a["file"], a["edits"], a.get("root"),
                                                             bool(a.get("save", False)))),
    "twex_engine_status": ("Which EX engine build is in a game folder: the commit and date stamped in REX.exe or "
                           "M2EX.exe, what the build matrix knows of that build, and the mods found. Reads only.",
                           _schema({"game_dir": _S, "matrix": _S}, ("game_dir",)),
                           lambda a: actions.engine_status(a["game_dir"], a.get("matrix"))),
    "twex_engine_install": ("Put a built engine package (build.py's release folder, or an unpacked REX.7z / "
                            "M2EX.7z) into a game folder: program files, and the data tree with data. Refused "
                            "for the wrong game's folder. Returns the plan; writes only with save, keeping the "
                            "replaced build in the game folder's history.",
                            _schema({"package": _S, "game_dir": _S, "data": _B, "save": _SAVE}, ("package", "game_dir")),
                            lambda a: actions.engine_install(a["package"], a["game_dir"], bool(a.get("data", False)),
                                                             bool(a.get("save", False)))),
})

# -- campaign AI (CAI) and battle AI (BAI) ---------------------------------------------------------
_AIMOD = {k: v for k, v in _MOD.items()}
_AIMOD["engine_source"] = {"type": "string", "description": "An engine checkout: supplies the engine's own "
                                                             "descr_campaign_ai_db_ex.xml and current battle settings."}
_O = {"type": "object"}
_LABEL_SRC = {"label": _S, "preset": _S, "knobs": _O, "profile": _S}


def _m(a: dict) -> dict:
    return dict(base_data=a.get("base_data"), game=a.get("game"))


def _sv(a: dict) -> bool:
    return bool(a.get("save", False))


TOOLS.update({
    "twex_ai_overview": ("Campaign and battle AI of a mod in one report: which AI files the engine reads (M2EX "
                         "reads only descr_campaign_ai_db_ex.xml; REX has no CAI file, only descr_strat personas), "
                         "every faction_ai_label with the factions that use it and how many of its decisions can "
                         "never be reached, the globals, each faction's personas, and labels scripts switch to. "
                         "Reads only.",
                         _schema(_AIMOD), lambda a: actions.ai_overview(a["mod"], campaign=a.get("campaign"),
                                                                         engine_source=a.get("engine_source"), **_m(a))),
    "twex_ai_cai_label": ("One campaign AI label: its defend and invasion decisions in plain form (min, max, "
                          "attitude, note), who uses it, and entries an earlier one hides. Reads only.",
                          _schema({**_AIMOD, "label": _S}, ("mod", "label")),
                          lambda a: actions.ai_cai_label(a["mod"], a["label"], engine_source=a.get("engine_source"),
                                                         **_m(a))),
    "twex_ai_cai_explain": ("The decision tester: what a label (or a preset or profile) decides about one "
                            "target in one situation, entry by entry, as the engine does: defend list, then "
                            "invasion list, first match stops unless continue, then the globals' priority changes. "
                            "situation fields: stance, frontline_balance, military_balance, is_neighbour, "
                            "target_human, difficulty, faction_standing, turn_number ... (the answer lists all). "
                            "Reads only.",
                            _schema({**_AIMOD, **_LABEL_SRC, "situation": _O, "asked_to_attack": _B},
                                    ("mod", "situation")),
                            lambda a: actions.ai_cai_explain(a["mod"], a.get("label"), a["situation"],
                                                             preset=a.get("preset"), knobs=a.get("knobs"),
                                                             profile=a.get("profile"),
                                                             engine_source=a.get("engine_source"),
                                                             asked_to_attack=bool(a.get("asked_to_attack")), **_m(a))),
    "twex_ai_cai_survey": ("How a label (or preset or profile) behaves across 1,728 situations: invasion and "
                           "defence types and mean invade priority per stance. fixed holds fields fixed, e.g. "
                           "{\"difficulty\": \"hell\"}. Reads only.",
                           _schema({**_AIMOD, **_LABEL_SRC, "fixed": _O}),
                           lambda a: actions.ai_cai_survey(a["mod"], a.get("label"), preset=a.get("preset"),
                                                           knobs=a.get("knobs"), profile=a.get("profile"),
                                                           fixed=a.get("fixed"), engine_source=a.get("engine_source"),
                                                           **_m(a))),
    "twex_ai_cai_compare": ("Where two campaign AI labels decide differently over the same situations. a and b "
                            "are each {label}, {preset, knobs}, {profile} or {mod, label} (another mod). Reads only.",
                            _schema({**_AIMOD, "a": _O, "b": _O, "fixed": _O}, ("mod", "a", "b")),
                            lambda a: actions.ai_cai_compare(a["mod"], a["a"], a["b"], fixed=a.get("fixed"),
                                                             engine_source=a.get("engine_source"), **_m(a))),
    "twex_ai_presets": ("The campaign AI presets (balanced, expansionist, defensive, opportunist, loyal_ally, "
                        "zealot, merchant, horde, minor_power) and their settings, the battle AI presets, the "
                        "descr_strat personas each game accepts, and the per-faction target rules.",
                        _schema({}, ()), lambda a: actions.ai_cai_presets()),
    "twex_ai_cai_new": ("Start a descr_campaign_ai_db_ex.xml in a mod that has none: engine-default globals "
                        "and a default label from a preset. Returns the plan; writes only with save.",
                        _schema({**_MOD, "preset": _S, "save": _SAVE}),
                        lambda a: actions.ai_cai_new(a["mod"], a.get("preset", "balanced"), do_save=_sv(a), **_m(a))),
    "twex_ai_cai_globals": ("Set campaign AI globals ({invade_priority_max: 1200, ...}; twex_ai_overview lists "
                            "them). Returns the plan; writes only with save.",
                            _schema({**_AIMOD, "values": _O, "save": _SAVE}, ("mod", "values")),
                            lambda a: actions.ai_cai_globals(a["mod"], a["values"], engine_source=a.get("engine_source"),
                                                             do_save=_sv(a), **_m(a))),
    "twex_ai_cai_edit": ("Change one label with operations: add {list, at, decision}, remove {list, index}, "
                         "move {list, index, to}, set {list, index, part: min|max|attitude, field, value or null}, "
                         "scale/shift {field, by, list?, when?}, target {faction, stance: rival|prey|friend|ignore, "
                         "weight}, rename {name}. Indexes count from 0. Shows how its behaviour moved. Returns the "
                         "plan; writes only with save.",
                         _schema({**_AIMOD, "label": _S, "ops": {"type": "array", "items": _O}, "save": _SAVE},
                                 ("mod", "label", "ops")),
                         lambda a: actions.ai_cai_edit(a["mod"], a["label"], list(a["ops"]),
                                                       engine_source=a.get("engine_source"), do_save=_sv(a), **_m(a))),
    "twex_ai_cai_build": ("Build a campaign AI label from a preset, with any setting (knobs) changed and "
                          "per-faction rules [{faction, stance, weight}], put it in the mod, and optionally give "
                          "it to factions with the preset's personas. Returns the plan and a survey of the label; "
                          "writes only with save.",
                          _schema({**_AIMOD, "name": _S, "preset": _S, "knobs": _O,
                                   "factions": {"type": "array", "items": _S}, "personas": _B,
                                   "rules": {"type": "array", "items": _O}, "replace": _B, "save": _SAVE},
                                  ("mod", "name")),
                          lambda a: actions.ai_cai_build(a["mod"], a["name"], a.get("preset", "balanced"),
                                                         a.get("knobs"), a.get("factions"), a.get("personas", True),
                                                         bool(a.get("replace")), a.get("rules"),
                                                         campaign=a.get("campaign"),
                                                         engine_source=a.get("engine_source"), do_save=_sv(a), **_m(a))),
    "twex_ai_assign": ("Give factions a campaign AI label (M2EX) and/or personas {building, troops, betrayal} "
                       "(both games) in descr_strat.txt, or a preset's personas. Returns the plan; writes only "
                       "with save.",
                       _schema({**_AIMOD, "factions": {"type": "array", "items": _S}, "label": _S, "personas": _O,
                                "preset": _S, "save": _SAVE}, ("mod", "factions")),
                       lambda a: actions.ai_assign(a["mod"], list(a["factions"]), a.get("label"), a.get("personas"),
                                                   a.get("preset"), campaign=a.get("campaign"),
                                                   engine_source=a.get("engine_source"), do_save=_sv(a), **_m(a))),
    "twex_ai_cai_copy": ("Copy a campaign AI label under a new name (to change it for one faction). Returns the "
                         "plan; writes only with save.",
                         _schema({**_AIMOD, "label": _S, "new_name": _S, "save": _SAVE}, ("mod", "label", "new_name")),
                         lambda a: actions.ai_cai_copy(a["mod"], a["label"], a["new_name"],
                                                       engine_source=a.get("engine_source"), do_save=_sv(a), **_m(a))),
    "twex_ai_cai_remove": ("Remove a campaign AI label (not default). Says who still names it. Returns the "
                           "plan; writes only with save.",
                           _schema({**_AIMOD, "label": _S, "save": _SAVE}, ("mod", "label")),
                           lambda a: actions.ai_cai_remove(a["mod"], a["label"], engine_source=a.get("engine_source"),
                                                           do_save=_sv(a), **_m(a))),
    "twex_ai_cai_import_retail": ("Put a mod's descr_campaign_ai_db.xml (ignored by M2EX) under the name M2EX "
                                  "reads. Returns the plan; writes only with save.",
                                  _schema({**_MOD, "save": _SAVE}),
                                  lambda a: actions.ai_cai_import_retail(a["mod"], do_save=_sv(a), **_m(a))),
    "twex_ai_profile_export": ("Write a campaign AI label as a portable profile file (twex.cai-profile/1) with "
                               "the personas of a faction that uses it (personas_of) and, optionally, the "
                               "globals, to keep in a library or bring to another mod. Writes only with save.",
                               _schema({**_AIMOD, "label": _S, "out": _S, "notes": _S, "personas_of": _S,
                                        "with_globals": _B, "save": _SAVE}, ("mod", "label", "out")),
                               lambda a: actions.ai_profile_export(a["mod"], a["label"], a["out"], a.get("notes", ""),
                                                                   a.get("personas_of"), None,
                                                                   bool(a.get("with_globals")),
                                                                   campaign=a.get("campaign"),
                                                                   engine_source=a.get("engine_source"),
                                                                   do_save=_sv(a), **_m(a))),
    "twex_ai_profile_import": ("Bring a CAI profile into a mod as a label: as_name renames it, remap {old: new} "
                               "maps faction names, drop_unknown leaves out decisions about factions the mod "
                               "lacks, assign gives it to factions (with the profile's personas unless personas "
                               "is false). Returns the plan; writes only with save.",
                               _schema({**_AIMOD, "profile": _S, "as_name": _S, "remap": _O, "drop_unknown": _B,
                                        "assign": {"type": "array", "items": _S}, "personas": _B,
                                        "apply_globals": _B, "replace": _B, "save": _SAVE}, ("mod", "profile")),
                               lambda a: actions.ai_profile_import(a["mod"], a["profile"], a.get("as_name"),
                                                                   a.get("remap"), bool(a.get("drop_unknown")),
                                                                   a.get("assign"), a.get("personas", True),
                                                                   bool(a.get("apply_globals")),
                                                                   bool(a.get("replace")), campaign=a.get("campaign"),
                                                                   engine_source=a.get("engine_source"),
                                                                   do_save=_sv(a), **_m(a))),
    "twex_ai_bai_settings": ("Every config_ai_battle.xml setting the M2EX engine reads (path, type, default, "
                             "where the engine reads it). match filters the paths. Reads only.",
                             _schema({"engine_source": _S, "match": _S}, ()),
                             lambda a: actions.ai_bai_settings(a.get("engine_source"), a.get("match", ""))),
    "twex_ai_bai_show": ("The value the engine ends up with for every battle AI setting of a mod and where it "
                         "comes from (file or engine default), values that don't convert, paths it never reads, "
                         "difficulty levels missing, and the formations it uses. Reads only.",
                         _schema({**_AIMOD, "changed_only": _B, "match": _S}),
                         lambda a: actions.ai_bai_show(a["mod"], changed_only=bool(a.get("changed_only")),
                                                       match=a.get("match", ""), engine_source=a.get("engine_source"),
                                                       **_m(a))),
    "twex_ai_bai_set": ("Set battle AI settings: values {path: value or null to reset}, a preset (balanced, "
                        "aggressive, cautious, siege_defender, engine_defaults) with knobs, and/or "
                        "fill_difficulties from a level (e.g. very_hard) for the levels the file lacks. Returns "
                        "the plan; writes only with save.",
                        _schema({**_AIMOD, "values": _O, "preset": _S, "knobs": _O, "fill_difficulties": _S,
                                 "allow_unread": _B, "save": _SAVE}),
                        lambda a: actions.ai_bai_set(a["mod"], a.get("values"), a.get("preset"), a.get("knobs"),
                                                     a.get("fill_difficulties"), bool(a.get("allow_unread")),
                                                     engine_source=a.get("engine_source"), do_save=_sv(a), **_m(a))),
    "twex_ai_bai_profile_export": ("Write a mod's battle AI settings (only those that differ from the engine's "
                                   "defaults unless changed_only is false) and optionally its formations as a "
                                   "BAI profile file. Writes only with save.",
                                   _schema({**_AIMOD, "out": _S, "notes": _S, "changed_only": _B,
                                            "with_formations": _B, "save": _SAVE}, ("mod", "out")),
                                   lambda a: actions.ai_bai_profile_export(a["mod"], a["out"], a.get("notes", ""),
                                                                           a.get("changed_only", True),
                                                                           bool(a.get("with_formations")),
                                                                           engine_source=a.get("engine_source"),
                                                                           do_save=_sv(a), **_m(a))),
    "twex_ai_bai_profile_apply": ("Apply a BAI profile to a mod: its settings and the formations it carries. "
                                  "Returns the plan; writes only with save.",
                                  _schema({**_AIMOD, "profile": _S, "formations": _B, "save": _SAVE},
                                          ("mod", "profile")),
                                  lambda a: actions.ai_bai_profile_apply(a["mod"], a["profile"],
                                                                         a.get("formations", True),
                                                                         engine_source=a.get("engine_source"),
                                                                         do_save=_sv(a), **_m(a))),
    "twex_ai_formations": ("The battle AI's formations in descr_formations_ai.txt (both games): purposes, "
                           "priority, which factions may use each, and what stops the engine loading any. faction: "
                           "only those it can use. Reads only.",
                           _schema({**_MOD, "faction": _S}),
                           lambda a: actions.ai_formations(a["mod"], faction=a.get("faction"), **_m(a))),
    "twex_ai_formations_edit": ("Change formations: {op: factions, formation, factions: [..] or null for all}, "
                                "{op: priority, formation, value}, {op: purposes, formation, purposes}, {op: copy, "
                                "formation, name}, {op: remove, formation}. Refused if the result would stop the "
                                "engine reading the file. Returns the plan; writes only with save.",
                                _schema({**_MOD, "ops": {"type": "array", "items": _O}, "save": _SAVE}, ("mod", "ops")),
                                lambda a: actions.ai_formations_edit(a["mod"], list(a["ops"]), do_save=_sv(a),
                                                                     **_m(a))),
    "twex_ai_descr_ex": ("The descr_ex.txt settings that change the AI (dismounting, naval recruitment, "
                         "protectorate invasions, siege surrender, superfactions) with the mod's values and the "
                         "engine's defaults. Reads only.",
                         _schema(_MOD), lambda a: actions.ai_descr_ex(a["mod"], **_m(a))),
})
WRITES |= {"twex_ai_cai_new", "twex_ai_cai_globals", "twex_ai_cai_edit", "twex_ai_cai_build", "twex_ai_assign",
           "twex_ai_cai_copy", "twex_ai_cai_remove", "twex_ai_cai_import_retail", "twex_ai_profile_export",
           "twex_ai_profile_import", "twex_ai_bai_set", "twex_ai_bai_profile_export", "twex_ai_bai_profile_apply",
           "twex_ai_formations_edit"}

# -- what the EX engines added (twex/ex) -----------------------------------------------------
_EXMOD = {k: v for k, v in _MOD.items()}
_EXMOD["engine_source"] = {"type": "string", "description": "An engine checkout, read instead of TWEX's "
                                                            "catalogue or synced API."}
_SWF = {"type": "string", "enum": ["descr_caps_ex.txt", "descr_ex.txt"]}
_GAME = {"type": "string", "enum": ["m2ex", "rex"]}


def _ex(a: dict) -> dict:
    return dict(base_data=a.get("base_data"), game=a.get("game"), engine_source=a.get("engine_source"))


TOOLS.update({
    "twex_ex_catalogue": ("What the engine's own parsers read, as TWEX knows it: switch keys of descr_caps_ex.txt "
                          "and descr_ex.txt, unit lines and attributes, capability words, unit limits. With "
                          "engine_source, scanned from that checkout (save keeps it for later). Reads only "
                          "unless save.",
                          _schema({"engine_source": _S, "save": _SAVE}, ()),
                          lambda a: actions.ex_catalogue(a.get("engine_source"), _sv(a))),
    "twex_ex_switches": ("descr_caps_ex.txt or descr_ex.txt: every setting this game's engine reads, what it takes "
                         "(kind, words, range), the mod's value, what the engine ends up with and why (a bool other "
                         "than true/false, a clamped number, a word it doesn't read), the mod file's own comment, "
                         "lines the engine skips, and findings. Reads only.",
                         _schema({**_EXMOD, "file": _SWF, "group": _S, "set_only": _B, "match": _S}),
                         lambda a: actions.ex_switches(a["mod"], a.get("file", "descr_caps_ex.txt"),
                                                       group=a.get("group"), set_only=bool(a.get("set_only")),
                                                       match=a.get("match", ""), **_ex(a))),
    "twex_ex_switch_set": ("Set switches: values {key: value}, null to switch a key off (commented out; remove "
                           "true deletes the line). Each key goes to the file it belongs in; a value the engine "
                           "wouldn't read is refused (force to write it anyway). Keeps the file's comments and "
                           "layout; starts the file when the mod has none. Returns the plan; writes only with save.",
                           _schema({**_EXMOD, "values": _O, "file": _SWF, "force": _B, "remove": _B, "save": _SAVE},
                                   ("mod", "values")),
                           lambda a: actions.ex_switch_set(a["mod"], a["values"], a.get("file"),
                                                           force=bool(a.get("force")), remove=bool(a.get("remove")),
                                                           do_save=_sv(a), **_ex(a))),
    "twex_ex_switch_new": ("Start descr_caps_ex.txt or descr_ex.txt in a mod: every key this game reads, commented "
                           "out, with what it takes. Writes only with save.",
                           _schema({**_EXMOD, "file": _SWF, "save": _SAVE}, ("mod", "file")),
                           lambda a: actions.ex_switch_new(a["mod"], a["file"], do_save=_sv(a), **_ex(a))),
    "twex_ex_units": ("The M2EX/REX lines of export_descr_unit.txt: how many units use dismounting, crowd "
                      "spacing, soldiers blocks, replenish_rate, new attributes; one unit in full (unit); the "
                      "units using one line or attribute (feature); and findings (line order, unknown lines, "
                      "dismount lines that do nothing, models the game doesn't load, limits). Reads only.",
                      _schema({**_EXMOD, "unit": _S, "feature": _S, "limit": {"type": "integer"}}),
                      lambda a: actions.ex_units(a["mod"], unit=a.get("unit"), feature=a.get("feature"),
                                                 limit=int(a.get("limit", 60)), **_ex(a))),
    "twex_ex_units_edit": ("Change units with operations: {op: set, unit, key, value} (placed where the engine "
                           "reads it), {op: remove, unit, key}, {op: add_attribute|remove_attribute, unit, "
                           "attribute}, {op: spacing, unit, spacing_factor, status_spacing[8], fatigue_spacing[6], "
                           "morale_spacing[7]}, {op: dismount, unit, model|skeleton, as, attack[2], armour[3], "
                           "health, morale, speed} (adds can_dismount), {op: replenish, unit, rate}, {op: soldiers, "
                           "unit, skeleton, default[models], armour {1: [models]}} (soldier line to a soldiers "
                           "block). Returns the plan and the unit's findings after; writes only with save.",
                           _schema({**_EXMOD, "ops": {"type": "array", "items": _O}, "force": _B, "save": _SAVE},
                                   ("mod", "ops")),
                           lambda a: actions.ex_units_edit(a["mod"], list(a["ops"]), force=bool(a.get("force")),
                                                           do_save=_sv(a), **_ex(a))),
    "twex_ex_senate": ("REX's descr_senate_ex.txt: each senate with the superfactions it serves, its settings, "
                       "offices (slot, rank, tenure, events), unit rewards and reward pools, and findings "
                       "(unknown words, offices nobody can reach, reward units not in the EDU, events never set). "
                       "Reads only.",
                       _schema(_MOD), lambda a: actions.ex_senate(a["mod"], campaign=a.get("campaign"), **_m(a))),
    "twex_ex_senate_edit": ("Change descr_senate_ex.txt. Operations on a block named by path (a list of heads, "
                            "e.g. [\"senate roman_senate\", \"offices\", \"office Consul\"]; [] is the file): "
                            "{op: set, path, key, value}, {op: remove, path, key}, {op: add_block, path, head, "
                            "lines {key: value}}, {op: remove_block, path}, {op: add_senate, name, superfactions, "
                            "copy_of}. Returns the plan and findings after; writes only with save.",
                            _schema({**_MOD, "ops": {"type": "array", "items": _O}, "save": _SAVE}, ("mod", "ops")),
                            lambda a: actions.ex_senate_edit(a["mod"], list(a["ops"]), campaign=a.get("campaign"),
                                                             do_save=_sv(a), **_m(a))),
    "twex_ex_counters": ("Event counters across the mod: where the campaign script, descr_strat, scripts "
                         "(Squirrel and Lua), buildings, units, traits and senates set and read each one; those "
                         "read and never set, and those probably set by a script that builds the name. Reads only.",
                         _schema({**_MOD, "match": _S, "limit": {"type": "integer"}}),
                         lambda a: actions.ex_counters(a["mod"], campaign=a.get("campaign"),
                                                       match=a.get("match", ""), limit=int(a.get("limit", 80)),
                                                       **_m(a))),
    "twex_ex_pools": ("Recruitment pools in export_descr_buildings.txt (both games): every recruit_pool line with "
                      "its numbers and requirements, findings (wrong number of values, pools that never fill, "
                      "Rome's 'recruit' line in Medieval II), and capabilities only the other game reads. Reads "
                      "only.",
                      _schema({**_EXMOD, "unit": _S, "limit": {"type": "integer"}}),
                      lambda a: actions.ex_pools(a["mod"], unit=a.get("unit"), limit=int(a.get("limit", 60)),
                                                 **_ex(a))),
    "twex_ex_api_sync": ("Copy both games' current script API (api.d.nut for Squirrel, eop.lua for Lua) from an "
                         "engine checkout into TWEX's own folder, so later API look-ups and script checks need no "
                         "checkout. Run again after each engine update. Copies only with save.",
                         _schema({"engine_source": _S, "save": _SAVE}, ("engine_source",)),
                         lambda a: actions.ex_api_sync(a["engine_source"], _sv(a))),
    "twex_ex_api": ("Search one game's current script API in both languages (classes, functions, properties, "
                    "events); with no query, what the API holds and where TWEX has it from. Reads only.",
                    _schema({"query": _S, "game": _GAME, "lang": {"type": "string", "enum": ["both", "squirrel",
                                                                                              "lua"]},
                             "limit": {"type": "integer"}, "engine_source": _S}, ()),
                    lambda a: actions.ex_api(a.get("query", ""), a.get("game", "m2ex"), a.get("lang", "both"),
                                             int(a.get("limit", 40)), a.get("engine_source"))),
    "twex_ex_api_events": ("The event names scripts can handle in one game: Squirrel's ::events.on names or Lua's "
                           "on... handlers. Reads only.",
                           _schema({"game": _GAME, "lang": {"type": "string", "enum": ["squirrel", "lua"]},
                                    "match": _S, "engine_source": _S}, ()),
                           lambda a: actions.ex_api_events(a.get("game", "m2ex"), a.get("lang", "squirrel"),
                                                           a.get("match", ""), a.get("engine_source"))),
    "twex_ex_script_check": ("A mod's .nut and .lua scripts against the current API: events.on() names the engine "
                             "doesn't know (it throws on load), members of the engine's tables (game., stratMap., "
                             "ui. ...) that don't exist, Lua handlers no event calls. Reads only.",
                             _schema({**_EXMOD, "limit": {"type": "integer"}}),
                             lambda a: actions.ex_script_check(a["mod"], limit=int(a.get("limit", 100)),
                                                               **_ex(a))),
    "twex_ex_eop": ("An EOP (M2TWEOP) mod on M2EX or REX: which EOP files it carries, every call of its Lua plugin "
                    "against the engine's EOP layer (calls that stop the script, calls that do nothing, events "
                    "newer than the engine), EOP launcher settings that are on, and the units it adds from files. "
                    "Reads only.",
                    _schema({**_EXMOD, "limit": {"type": "integer"}}),
                    lambda a: actions.ex_eop(a["mod"], limit=int(a.get("limit", 200)), **_ex(a))),
    "twex_ex_facts": ("Campaign-script events, conditions and commands per engine (m2ex, rex), read from the engine "
                      "source following which files each game's project compiles: parameters, samples, what an "
                      "event exports, Rome Remastered stub events that never fire, and the known builds that lack "
                      "each name. Reads only.",
                      _schema({"query": _S, "game": _GAME, "kind": {"type": "string",
                                                                    "enum": ["events", "conditions", "commands"]},
                               "limit": {"type": "integer"}, "engine_source": _S}, ()),
                      lambda a: actions.ex_facts(a.get("query", ""), a.get("game", ""), a.get("kind", ""),
                                                 int(a.get("limit", 60)), a.get("engine_source"))),
    "twex_ex_builds": ("The engine builds TWEX compared with the newest engine source (John's Oct 5 REX, the Dec 4 "
                       "stable build, Pontus M2EX Dec 6 and REX Dec 7): counts of what each lacks, and with build "
                       "the names themselves (switches, script names, unit lines, capabilities, data files, "
                       "Squirrel API members and events). Reads only.",
                       _schema({"build": _S, "limit": {"type": "integer"}}, ()),
                       lambda a: actions.ex_builds(a.get("build", ""), int(a.get("limit", 40)))),
    "twex_ex_build_check": ("What a mod uses that one engine build doesn't know: switch keys it ignores, "
                            "campaign-script names that stop the script, unit lines, capabilities, data files it "
                            "never opens, Squirrel calls and events it lacks. build: a commit; without it, the build "
                            "of the REX.exe/M2EX.exe in game_folder or the base data's game folder. Reads only.",
                            _schema({**_EXMOD, "campaign": _S, "build": _S, "game_folder": _S}),
                            lambda a: actions.ex_build_check(a["mod"], a.get("base_data"), a.get("game"),
                                                             a.get("build", ""), a.get("game_folder", ""),
                                                             a.get("campaign"))),
    "twex_ex_limits": ("The engines' real limits, per game, checked against the engine source: army size (20 or "
                       "40 by the player's army mode), factions, record tables that grow and fixed caps. Reads only.",
                       _schema({"query": _S, "game": _GAME}, ()),
                       lambda a: actions.ex_limits(a.get("query", ""), a.get("game", ""))),
    "twex_ex_eop_convert": ("A draft Squirrel module for one engine (m2ex or rex, converted separately) from an "
                            "EOP Lua script or an EOP mod's plugin scripts. Into a mod as "
                            "script/modules/eop_<name>.nut when save is true; review every TWEX: note.",
                            _schema({"src": _S, "game": _GAME, "out": _S, "mod": _S, "engine_source": _S,
                                     "save": {"type": "boolean"}}, ("src",)),
                            lambda a: actions.ex_eop_convert(a["src"], a.get("game", "m2ex"), a.get("out"),
                                                             a.get("mod"), a.get("engine_source"),
                                                             bool(a.get("save")))),
})
WRITES |= {"twex_ex_switch_set", "twex_ex_switch_new", "twex_ex_units_edit", "twex_ex_senate_edit",
           "twex_ex_catalogue", "twex_ex_api_sync", "twex_ex_eop_convert"}

# -- 0.9.0: script templates, test packs, the feature scan, engine additions and branches ----------------
_DRAFT = {"type": "object", "description": "The draft as a JSON object (see twex engine mod-catalog and the "
                                          "Build Tool's docs/modding-cli.md)."}
_PORTS = {"type": "string", "description": "rex, m2ex or both (default: the draft's)."}
_RUN = {"type": "boolean", "default": False, "description": "Carry the plan out. Without it nothing is run."}
TOOLS.update({
    "twex_script_templates": ("KingSav3ge's Script Templates shipped with TWEX (MIT), in two sets: game m2ex (67, "
                              "Medieval II, the default) or rex (61, Rome). What each does and which others it "
                              "needs. query filters by name or text. Reads only.",
                              _schema({"query": _S, "game": _GAME}, ()),
                              lambda a: actions.script_templates(a.get("query", ""), a.get("game") or "m2ex")),
    "twex_script_template": ("One script template (settings, what it needs, with source true its code), or a "
                             "templates document: load_modules, ui_main_patch, edct_patterns, holy_war_traits, "
                             "campaign_script_patterns, notes, guide, descr_ex, descr_caps_ex, credits. Reads only.",
                             _schema({"name": _S, "source": _B, "game": _GAME}, ("name",)),
                             lambda a: actions.script_template(a["name"], bool(a.get("source", False)),
                                                               a.get("game") or "m2ex")),
    "twex_script_template_add": ("Add script templates of one set (game m2ex or rex, default m2ex), and every "
                                 "template they need, to FOLDER/script/<set>, with the loader "
                                 "script/modules/00_compat.nut that picks the set (FOLDER is the game folder). "
                                 "names: template names. settings: {template: {setting: value}} to fill in "
                                 "on the way (see twex_script_settings). Returns the plan with what to do next; "
                                 "writes only with save.",
                                 _schema({"folder": _S, "names": {"type": "array", "items": _S},
                                          "with_optional": _B, "settings": _O, "save": _SAVE, "game": _GAME}, ("folder", "names")),
                                 lambda a: actions.script_template_add(a["folder"], list(a["names"]),
                                                                       bool(a.get("with_optional", False)),
                                                                       bool(a.get("save", False)),
                                                                       a.get("game") or "m2ex", a.get("settings"))),
    "twex_script_settings": ("The settings at the top of a script as fields, with what the script says about each: a "
                             "template's name (the copy in folder, the game folder, or as shipped when it isn't there), or "
                             "any .nut under folder. values {setting: value} changes only those values, in the copy "
                             "in folder. Dry run unless save.",
                             _schema({"folder": _S, "name": _S, "values": _O, "game": _GAME, "save": _SAVE}, ("folder", "name")),
                             lambda a: actions.script_settings(a["folder"], a["name"], a.get("values"), bool(a.get("save", False)),
                                                               a.get("game") or "m2ex")),
    "twex_script_lint": ("The M2EX Script Templates' three Squirrel checkers on a .nut or a folder: pitfalls "
                         "('base' as a name, .find(, delete, ::campaign., UnitType.name, one-string "
                         "runScriptCommand, hoisting), lint (brackets, strings, undefined calls) and freevars "
                         "(names never declared). Lines to look at, not a parser. Reads only.",
                         _schema({"path": _S, "checks": {"type": "array", "items": {"type": "string", "enum":
                                  ["pitfalls", "lint", "freevars"]}}, "strict": _B, "limit": _I}, ("path",)),
                         lambda a: actions.script_lint(a["path"], a.get("checks"), bool(a.get("strict", False)),
                                                       int(a.get("limit", 200)))),
    "twex_feature_scan": ("Which catalogued REX/M2EX features a mod's scripts and files name (Warrior_Queen's "
                          "testing hub scanner and catalogue): commands, conditions, events and engine files. "
                          "Textual use, not proof they work. Reads only.",
                          _schema({"mod": _S, "used_only": _B}, ("mod",)),
                          lambda a: actions.feature_scan(a["mod"], None, bool(a.get("used_only", False)))),
    "twex_testpack_new": ("Start a test pack (the testing hub's pack.json format) in folder/<id>: engine rex or "
                          "m2ex, install overlay (files copied into a mod) or modfolder (a whole small mod), the "
                          "build features it needs, and its tests [{name, expected}]. Writes only with save.",
                          _schema({"folder": _S, "id": _S, "engine": _GAME, "install": {"type": "string", "enum":
                                   ["overlay", "modfolder"]}, "features": {"type": "array", "items": _S},
                                   "tests": {"type": "array", "items": {"type": "object"}}, "target_hint": _S,
                                   "save": _SAVE}, ("folder", "id", "engine")),
                          lambda a: actions.testpack_new(a["folder"], a["id"], a["engine"], a.get("install", "overlay"),
                                                         a.get("features"), a.get("tests"), a.get("target_hint", ""),
                                                         bool(a.get("save", False)))),
    "twex_testpack_kit": ("Small mods that try TWEX's own riskier changes in the game, one folder each in folder: mixed-model, "
                          "own-place-model, renamed-faction, joined-regions, copied-campaign, larger-map (which: only these). Made from "
                          "the game folder base_data, each with WHAT-TO-LOOK-FOR.txt. They aren't put in the game or started: that is "
                          "the user's choice. Writes only with save.",
                          _schema({"folder": _S, "base_data": _S, "which": {"type": "array", "items": _S}, "game": _GAME, "save": _SAVE},
                                  ("folder", "base_data")),
                          lambda a: actions.testpack_kit(a["folder"], a["base_data"], a.get("which"), a.get("game"),
                                                         bool(a.get("save", False)))),
    "twex_testpack_check": ("What is wrong with a test pack: its pack.json fields, the folder its install mode "
                            "needs, files that look like game assets. Reads only.",
                            _schema({"pack": _S}, ("pack",)), lambda a: actions.testpack_check(a["pack"])),
    "twex_testpack_list": ("The test packs under a folder; with game_dir, which ones the REX/M2EX build there can "
                           "run (every feature a pack needs is among the build matrix's features for that build). "
                           "Reads only.", _schema({"folder": _S, "game_dir": _S}, ("folder",)),
                           lambda a: actions.testpack_list(a["folder"], a.get("game_dir"))),
    "twex_testpack_install": ("Copy a test pack's overlay into a mod (or its modfolder into a new folder) as a "
                              "save plan; twex_undo takes it out again. Writes only with save.",
                              _schema({"pack": _S, "dest": _S, "save": _SAVE}, ("pack", "dest")),
                              lambda a: actions.testpack_install(a["pack"], a["dest"], bool(a.get("save", False)))),
    "twex_testpack_report": ("The testing hub's test-report form filled in for a pack (its id, the build in "
                             "game_dir, each test) as text for the user to paste. Sends nothing. Reads only.",
                             _schema({"pack": _S, "game_dir": _S, "result": _S, "results": {"type": "object"},
                                      "notes": _S}, ("pack",)),
                             lambda a: actions.testpack_report(a["pack"], a.get("game_dir"), a.get("result", ""),
                                                               a.get("results"), a.get("notes", ""))),
    "twex_engine_mod_catalog": ("For engine and event drafts (the M2TW Build Tool's modding): the 24 native "
                                "hooks, the action library, or a game's events or conditions (search, context, "
                                "limit). Reads only.",
                                _schema({"kind": {"type": "string", "enum": ["hooks", "actions", "events",
                                                                             "conditions"]}, "port": _GAME,
                                         "search": _S, "context": _S, "limit": _I}, ("kind",)),
                                lambda a: actions.engine_mod_catalog(a["kind"], a.get("port", "m2ex"),
                                                                     a.get("search", ""), a.get("context", ""),
                                                                     int(a.get("limit", 30)))),
    "twex_engine_mod_validate": ("Check an event draft against both games' vocabularies (and one output format: "
                                 "campaign, squirrel, lua). Reads only.",
                                 _schema({"draft": _DRAFT, "ports": _PORTS, "format": _S}, ("draft",)),
                                 lambda a: actions.engine_mod_validate(a["draft"], a.get("ports"), a.get("format"))),
    "twex_engine_mod_render": ("The campaign-script, Squirrel or Lua an event draft makes, without writing. "
                               "Reads only.", _schema({"draft": _DRAFT, "format": _S, "port": _GAME}, ("draft",)),
                               lambda a: actions.engine_mod_render(a["draft"], a.get("format", "campaign"),
                                                                   a.get("port"))),
    "twex_engine_mod_apply": ("Put an event draft's campaign-script, Squirrel or Lua output into a mod (an include "
                              "file and a managed include line, or a plugin module and a managed require). Returns "
                              "the plan; writes only with save.",
                              _schema({"draft": _DRAFT, "mod": _S, "format": _S, "port": _GAME, "campaign": _S,
                                       "save": _SAVE}, ("draft", "mod")),
                              lambda a: actions.engine_mod_apply(a["draft"], a["mod"], a.get("format", "campaign"),
                                                                 a.get("port"), a.get("campaign", "imperial_campaign"),
                                                                 bool(a.get("save", False)))),
    "twex_engine_edit_data": ("The Build Tool's explicit data edits on a mod's files: operations replace, "
                              "insert_before, insert_after, append, ensure_line, create, replace_bytes, with "
                              "target edb, edu, descr_strat, campaign_script, text, ui, maps or a path. All are "
                              "checked before any file is planned. Writes only with save.",
                              _schema({"mod": _S, "operations": {"type": "array", "items": {"type": "object"}},
                                       "campaign": _S, "save": _SAVE}, ("mod", "operations")),
                              lambda a: actions.engine_mod_edit_data(a["mod"], list(a["operations"]),
                                                                     a.get("campaign", "imperial_campaign"),
                                                                     bool(a.get("save", False)))),
    "twex_engine_trigger_add": ("Append a trait or ancillary trigger (when_to_test, conditions, effects) to a "
                                "mod's traits or ancillaries file, checked against the port's events and "
                                "conditions. Writes only with save.",
                                _schema({"draft": _DRAFT, "mod": _S, "port": _S, "allow_unknown_events": _B,
                                         "allow_unknown_conditions": _B, "save": _SAVE}, ("draft", "mod")),
                                lambda a: actions.engine_mod_trigger(a["draft"], a["mod"], a.get("port", "m2ex"),
                                                                     bool(a.get("allow_unknown_events", False)),
                                                                     bool(a.get("allow_unknown_conditions", False)),
                                                                     bool(a.get("save", False)))),
    "twex_engine_add": ("Add to the engine source: kind condition, edb-condition, script-command, squirrel-api, "
                        "or event (a native-hook event). Checked and rendered; with save, repo (the bare branch "
                        "repository) and branch, committed to that local branch. Nothing is pushed. Build the "
                        "branch afterwards on Windows.",
                        _schema({"kind": {"type": "string", "enum": ["condition", "edb-condition", "script-command",
                                                                     "squirrel-api", "event"]},
                                 "draft": _DRAFT, "repo": _S, "branch": _S, "ports": _PORTS, "remote_only": _B,
                                 "source_url": _S, "save": _SAVE}, ("kind", "draft")),
                        lambda a: actions.engine_mod_add(a["kind"], a["draft"], a.get("repo"), a.get("branch", ""),
                                                         a.get("ports"), bool(a.get("remote_only", False)),
                                                         a.get("source_url", ""), bool(a.get("save", False)))),
    "twex_engine_branches": ("The branches and worktrees of an engine branch repository or checkout. Reads only.",
                             _schema({"repo": _S}, ("repo",)), lambda a: actions.engine_branches(a["repo"])),
    "twex_engine_branch_repo": ("Make the bare branch repository engine additions are committed to, from a "
                                "checkout or URL. A plan until run.",
                                _schema({"repo": _S, "source": _S, "run": _RUN}, ("repo", "source")),
                                lambda a: actions.engine_branch_repo(a["repo"], a["source"], bool(a.get("run")))),
    "twex_engine_branch_new": ("Start an engine branch from a ref (default origin/2022). A plan until run.",
                               _schema({"repo": _S, "name": _S, "start": _S, "run": _RUN}, ("repo", "name")),
                               lambda a: actions.engine_branch_new(a["repo"], a["name"], a.get("start", "origin/2022"),
                                                                   bool(a.get("run")))),
    "twex_engine_branch_checkout": ("Check an engine branch out into its own folder (a git worktree) to build it. "
                                    "A plan until run.",
                                    _schema({"repo": _S, "branch": _S, "dest": _S, "run": _RUN},
                                            ("repo", "branch", "dest")),
                                    lambda a: actions.engine_branch_checkout(a["repo"], a["branch"], a["dest"],
                                                                             bool(a.get("run")))),
    "twex_engine_remote_build": ("Build a branch on a Windows machine reached over SSH (a VM or another PC), as "
                                 "the Build Tool's VM pipeline does: bundle, copy, unpack, build.py or MSBuild, copy "
                                 "REX.7z / M2EX.7z back and hash them. A plan until run; never starts a VM.",
                                 _schema({"source": _S, "host": _S, "branch": _S, "config": _S, "game": _S,
                                          "remote_dir": _S, "out": _S, "port": _I, "method": _S, "run": _RUN},
                                         ("source", "host")),
                                 lambda a: actions.engine_remote_build(a["source"], a["host"], a.get("branch", ""),
                                                                       a.get("config", "Release"), a.get("game", "all"),
                                                                       a.get("remote_dir", "C:/twex-build"),
                                                                       a.get("out"), a.get("port"),
                                                                       a.get("method", "build.py"),
                                                                       bool(a.get("run")))),
    "twex_engine_vm_check": ("Which virtual machine managers and SSH tools this computer has. Reads only.",
                             _schema({}, ()), lambda a: actions.engine_vm_check()),
})
WRITES |= {"twex_script_template_add", "twex_script_settings", "twex_testpack_new", "twex_testpack_kit", "twex_testpack_install", "twex_engine_mod_apply",
           "twex_engine_edit_data", "twex_engine_trigger_add", "twex_engine_add", "twex_engine_branch_repo",
           "twex_engine_branch_new", "twex_engine_branch_checkout", "twex_engine_remote_build"}

# -- 1.0.0: battle animations (twex/anim) --------------------------------------------------------
_ANMOD = {k: v for k, v in _MOD.items() if k != "campaign"}
_OPS = {"type": "array", "items": _O}
_N = {"type": "number"}


def _an(a: dict) -> dict:
    return dict(base_data=a.get("base_data"), game=a.get("game"))


TOOLS.update({
    "twex_anim_overview": ("A mod's battle animations: which files the game reads (descr_skeleton.txt, "
                           "descr_skeleton_ex.txt, descr_engine_skeleton.txt, the packs in data/animations) and by "
                           "which route (the packs, or descr_skeleton.txt as text), with each pack's version and "
                           "problems. Pass base_data to see the game's own packs. Reads only.",
                           _schema(_ANMOD), lambda a: actions.anim_overview(a["mod"], **_an(a))),
    "twex_anim_types": ("Skeleton types: where each comes from, its parent, scale, anim lines and how many battle "
                        "models use it. query filters by name. Reads only.",
                        _schema({**_ANMOD, "query": _S}),
                        lambda a: actions.anim_types(a["mod"], a.get("query", ""), **_an(a))),
    "twex_anim_type": ("One skeleton type: header, strike settings, every anim line with the options the engine "
                       "reads and what it leaves unread and why, slots inherited from its parent, models using it. "
                       "Reads only.", _schema({**_ANMOD, "name": _S}, ("mod", "name")),
                       lambda a: actions.anim_type(a["mod"], a["name"], **_an(a))),
    "twex_anim_find": ("Which types and slots play a .cas (any part of its path). Reads only.",
                       _schema({**_ANMOD, "cas": _S}, ("mod", "cas")),
                       lambda a: actions.anim_find(a["mod"], a["cas"], **_an(a))),
    "twex_anim_slots": ("The animation slot words the engine knows (the second word of an anim line); an unknown "
                        "one stops descr_skeleton.txt. kind engine gives descr_engine_skeleton.txt's. Reads only.",
                        _schema({"game": _GAME, "query": _S, "kind": {"type": "string", "enum": ["battle", "engine"]}},
                                ()),
                        lambda a: actions.anim_slots(a.get("game", "m2ex"), a.get("query", ""),
                                                     a.get("kind", "battle"))),
    "twex_anim_cas": ("A .cas clip: version, keys, frames the engine plays, seconds, bones, whether it loops, the "
                      "root's travel and problems (even key count, partial key tracks, too many bones, a version "
                      "the loader refuses). bones true lists every bone. Reads only.",
                      _schema({"path": _S, "bones": _B, "engine": {"type": "string",
                                                                    "enum": ["m2ex", "rex", "original"]}}, ("path",)),
                      lambda a: actions.anim_cas_info(a["path"], a.get("engine", "m2ex"), bool(a.get("bones")))),
    "twex_anim_pose": ("Every bone's place in the world at a frame of a .cas (fractions blend), for a preview. "
                       "Reads only.", _schema({"path": _S, "frame": _N}, ("path",)),
                       lambda a: actions.anim_cas_pose(a["path"], float(a.get("frame", 0)))),
    "twex_anim_compare": ("Whether two .cas clips have the same bones (so one skeleton can play both). Reads only.",
                          _schema({"a": _S, "b": _S}, ("a", "b")),
                          lambda a: actions.anim_cas_compare(a["a"], a["b"])),
    "twex_anim_cas_edit": ("Change a .cas clip with operations, each on the result of the last: {op: speed, "
                           "factor} (keys become (keys-1)/factor+1, kept odd), {op: duration, seconds}, {op: "
                           "resample, keys}, {op: trim, first, last}, {op: reverse}, {op: make_odd, how: "
                           "auto|drop|repeat}, {op: close_loop}, {op: scale, factor}, {op: travel, factor} (root's "
                           "ground travel), {op: normalise}, {op: times}, {op: graft, from, bone} (a bone and those "
                           "under it from another clip), {op: join, with, blend}. out writes elsewhere. Returns the "
                           "plan; writes only with save.",
                           _schema({"path": _S, "ops": _OPS, "out": _S, "root": _S, "save": _SAVE}, ("path", "ops")),
                           lambda a: actions.anim_cas_edit(a["path"], list(a["ops"]), a.get("out"), a.get("root"),
                                                           _sv(a))),
    "twex_anim_edit": ("Edit descr_skeleton.txt (file), descr_skeleton_ex.txt or descr_engine_skeleton.txt a line "
                       "at a time, keeping the rest: {op: set_anim, type, slot, cas?, options?, add?, index?}, {op: "
                       "remove_anim, type, slot, index?}, {op: set_header, type, word, value} (null removes; placed "
                       "in the engine's order), {op: add_type, name, parent?, copy?, after?, anims [[slot, cas, "
                       "options]]}, {op: rename_type, type, to} (parents follow), {op: remove_type, type}, {op: "
                       "set_version, version}, {op: fix_options}. Returns the plan and the problems left; writes "
                       "only with save.",
                       _schema({**_ANMOD, "ops": _OPS, "file": {"type": "string", "enum": [
                           "descr_skeleton.txt", "descr_skeleton_ex.txt", "descr_engine_skeleton.txt"]},
                           "save": _SAVE}, ("mod", "ops")),
                       lambda a: actions.anim_skeleton_edit(a["mod"], list(a["ops"]),
                                                            a.get("file", "descr_skeleton.txt"), do_save=_sv(a),
                                                            **_an(a))),
    "twex_anim_pack": ("List an animation pack: pack.idx (clips: path, scale, frames, bones), skeletons.idx "
                       "(types; Medieval II with bones and clip counts), or the animations folder for both, with "
                       "version problems. Reads only.",
                       _schema({"path": _S, "game": _GAME, "match": _S, "limit": _I}, ("path",)),
                       lambda a: actions.anim_pack_list(a["path"], a.get("game", "m2ex"), a.get("match", ""),
                                                        int(a.get("limit", 500)))),
    "twex_anim_pack_skeleton": ("One packed skeleton type (Medieval II skeletons.idx): bones, and the clip in each "
                                "slot with impact frame, impact point, defence, probability and events. Reads only.",
                                _schema({"path": _S, "name": _S}, ("path", "name")),
                                lambda a: actions.anim_pack_skeleton(a["path"], a["name"])),
    "twex_anim_unpack": ("Packed clips (Medieval II pack.dat) back to .cas files under dest/data/animations, bone "
                         "names from skeletons.dat, and the skeletons pack written out as "
                         "dest/data/descr_skeleton_unpacked.txt with .evt files. Returns the plan; writes only with "
                         "save.", _schema({"folder": _S, "dest": _S, "match": _S, "descr": _B, "limit": _I,
                                           "save": _SAVE}, ("folder", "dest")),
                         lambda a: actions.anim_pack_unpack(a["folder"], a["dest"], a.get("match", ""),
                                                            a.get("descr", True) is not False,
                                                            int(a.get("limit", 0)), _sv(a))),
    "twex_anim_pack_build": ("Write the mod's own data/animations/pack.idx/.dat from the loose .cas its skeleton "
                             "files name, as the engine packs them; M2EX puts it above the game's pack, so a clip "
                             "replaces the game's clip of the same path. Returns the plan; writes only with save.",
                             _schema({**_ANMOD, "match": _S, "include_base": _B, "save": _SAVE}),
                             lambda a: actions.anim_pack_build(a["mod"], match=a.get("match", ""),
                                                               only_own=not a.get("include_base"), do_save=_sv(a),
                                                               **_an(a))),
    "twex_anim_script": ("M2EX: Squirrel registering new clips with animations.register (from a packed slot or a "
                         ".cas, with playbackRate, travelScale, impact, tags, combat settings), each checked as the "
                         "engine checks it. With mod, the .nut is planned into it; writes only with save.",
                         _schema({"definitions": _OPS, "mod": _S, "file": _S, "save": _SAVE}, ("definitions",)),
                         lambda a: actions.anim_script(list(a["definitions"]), a.get("mod"),
                                                       a.get("file", "data/script/twex_animations.nut"), _sv(a))),
    "twex_anim_names": ("Refresh the animation slot words from an engine checkout (save keeps them). Without "
                        "engine_source, what TWEX has. Reads only unless save.",
                        _schema({"engine_source": _S, "save": _SAVE}, ()),
                        lambda a: actions.anim_names(a.get("engine_source"), _sv(a))),
})
WRITES |= {"twex_anim_cas_edit", "twex_anim_edit", "twex_anim_unpack", "twex_anim_pack_build", "twex_anim_script",
           "twex_anim_names"}

# -- 1.1.0: unit models, campaign map characters, skeletons.dat, the Blender bridge ------------------------------
_LS = {"type": "array", "items": _S}
TOOLS.update({
    "twex_anim_models": ("Battle models and the .mesh files they wear (from battle_models.modeldb or "
                         "descr_model_battle.txt), for a skeleton type or a model name, with whether each file is "
                         "found. Reads only.",
                         _schema({**_ANMOD, "skeleton": _S, "model": _S}),
                         lambda a: actions.anim_models(a["mod"], a.get("skeleton", ""), a.get("model", ""), **_an(a))),
    "twex_anim_model": ("A battle model (.mesh): vertices, variation groups, bone map, materials and problems; with "
                        "a clip of its skeleton, bone slots that name no bone of it. Reads only.",
                        _schema({"path": _S, "clip": _S}, ("path",)),
                        lambda a: actions.anim_model_info(a["path"], a.get("clip"))),
    "twex_anim_model_pose": ("A battle model posed by a clip at a frame, skinned as the engine does (against the "
                             "skeleton type's bind pose from skeletons.dat or its default clip when mod and "
                             "skeleton are given): bounds, bone slots with no bone, problems. Reads only.",
                             _schema({"mesh": _S, "clip": _S, "frame": _N, "mod": _S, "skeleton": _S, "base_data": _S,
                                      "game": _GAME}, ("mesh", "clip")),
                             lambda a: actions.anim_model_pose(a["mesh"], a["clip"], float(a.get("frame", 0)),
                                                               a.get("mod"), a.get("skeleton", ""), **_an(a))),
    "twex_anim_strat": ("Campaign map characters (descr_model_strat.txt): each strat model's skeleton, whether it "
                        "exists, which map slots (stand, walk set, selected, agent actions) it has, and whether its "
                        "model files are there. Reads only.",
                        _schema({**_ANMOD, "query": _S}),
                        lambda a: actions.anim_strat(a["mod"], a.get("query", ""), **_an(a))),
    "twex_anim_strat_model": ("One strat model: its skeleton's map slots (own or from parents), the walk clip's "
                              "ground travel, its model files and the geometry of the first one found. Reads only.",
                              _schema({**_ANMOD, "name": _S}, ("mod", "name")),
                              lambda a: actions.anim_strat_model(a["mod"], a["name"], **_an(a))),
    "twex_anim_skelpack_build": ("UNTESTED against a real pack: write the mod's data/animations/skeletons.idx/.dat "
                                 "from descr_skeleton.txt and the clips, every field worked out as the engine's text "
                                 "reader does (strike and defence tables, bind matrices, speeds). Run "
                                 "twex_anim_skelpack_verify on the game's own files first. only: just these types. "
                                 "Returns the plan; writes only with save.",
                                 _schema({**_ANMOD, "only": _LS, "save": _SAVE}),
                                 lambda a: actions.anim_skelpack_build(a["mod"], a.get("only"), do_save=_sv(a),
                                                                       **_an(a))),
    "twex_anim_skelpack_verify": ("Check TWEX's skeletons.dat writer against a real pack: work each type out from "
                                  "descr_skeleton.txt and the clips and compare it field by field with the first "
                                  "skeletons pack found. Reads only.",
                                  _schema({**_ANMOD, "only": _LS, "limit": _I}),
                                  lambda a: actions.anim_skelpack_verify(a["mod"], a.get("only"),
                                                                         limit=int(a.get("limit", 20)), **_an(a))),
    "twex_anim_skelpack_read": ("Every field of one type in a skeletons pack (skeletons.idx), the strike and "
                                "defence tables included. Reads only.",
                                _schema({"path": _S, "name": _S}, ("path", "name")),
                                lambda a: actions.anim_skelpack_read(a["path"], a["name"])),
    "twex_anim_blender_export": ("Write a clip as .twexanim.json for the TWEX Blender add-on (with a battle model "
                                 "to watch if model is given). Returns the plan; writes only with save.",
                                 _schema({"clip": _S, "out": _S, "model": _S, "save": _SAVE}, ("clip",)),
                                 lambda a: actions.anim_blender_export(a["clip"], a.get("out"), a.get("model"),
                                                                       _sv(a))),
    "twex_anim_blender_import": ("Put a clip back from Blender (.twexanim.json) into a .cas; the original .cas "
                                 "keeps everything but the keys. Returns the plan; writes only with save.",
                                 _schema({"file": _S, "dest": _S, "template": _S, "save": _SAVE}, ("file", "dest")),
                                 lambda a: actions.anim_blender_import(a["file"], a["dest"], a.get("template"),
                                                                       _sv(a))),
    "twex_anim_blender_addon": ("Write the TWEX Blender add-on (twex_anim_bridge.zip) into a folder. Returns the "
                                "plan; writes only with save.",
                                _schema({"dest": _S, "save": _SAVE}, ("dest",)),
                                lambda a: actions.anim_blender_addon(a["dest"], _sv(a))),
})
WRITES |= {"twex_anim_skelpack_build", "twex_anim_blender_export", "twex_anim_blender_import",
           "twex_anim_blender_addon"}

# -- 1.1.0: sounds, textures, languages, battles, saves, release, settings, crash dumps, files, tools ------
from . import more as _more  # noqa: E402
TOOLS.update(_more.TOOLS)
WRITES |= _more.WRITES
from . import campaign as _campaign  # noqa: E402
TOOLS.update(_campaign.TOOLS)
WRITES |= _campaign.WRITES

INSTRUCTIONS = (
    f"{PROJECT}: tools for mods and engine work on M2EX (Medieval II: Total War) and REX (Rome: Total War). "
    "Built on M2EX Studio by KingSav3ge / Ian Cameron of T!DEMarch Studios and the M2TW Build Tool by "
    "Warrior_Queen. Start with twex_detect_game and twex_check (or twex_triage). Campaign and battle AI: "
    "twex_ai_overview, then twex_ai_cai_explain or twex_ai_cai_survey to see what a label decides, "
    "twex_ai_cai_build and twex_ai_assign to build and give profiles, twex_ai_bai_show for battle settings. What the EX engines added: twex_ex_switches (descr_caps_ex / "
    "descr_ex), twex_ex_units (dismounting, spacing, soldiers blocks), twex_ex_senate (REX), twex_ex_counters, "
    "twex_ex_api (current script API). New in 0.9: twex_script_templates and twex_script_lint (KingSav3ge's "
    "M2EX script templates and checkers), twex_testpack_* and twex_feature_scan (the testing hub), "
    "twex_engine_add, twex_engine_mod_apply and twex_engine_edit_data (the Build Tool's engine modding), "
    "twex_engine_branch_* and twex_engine_remote_build. New in 1.0: battle animations, twex_anim_overview, "
    "twex_anim_type, twex_anim_cas and twex_anim_cas_edit (retime, trim, loop, graft, join clips), twex_anim_edit "
    "(descr_skeleton files), twex_anim_pack / twex_anim_unpack / twex_anim_pack_build. New in 1.1: "
    "twex_anim_model_pose (unit models on their skeleton), twex_anim_strat (campaign map characters), "
    "twex_anim_skelpack_build / _verify (skeletons.dat, untested until verified) and twex_anim_blender_* (the "
    "Blender bridge). Tools that change files "
    "return a plan and write nothing until called again with save true; every save is backed up and "
    "twex_undo takes it back. Work on a copy (twex_copy_mod) unless the user named the mod. Pass base_data "
    "(the game folder) so files the mod leaves to the game can be followed. The map editor's tools "
    "(studio_*, from M2EX Studio) open one mod's campaign map in memory: studio_open, then paint, provinces, "
    "campaign, characters and objects as undo steps; studio_plan_save shows the files, studio_save writes "
    "them with a backup in the same .twex/history that twex_undo uses.")

_STUDIO = None


def studio():
    """The map editor's MCP tools (one open map per server), or None without numpy and Pillow."""
    global _STUDIO
    if _STUDIO is None:
        try:
            from ..paths import config_dir
            from ..studio.mcp.server import Server
        except ImportError:
            _STUDIO = False
        else:
            _STUDIO = Server(config_dir())
    return _STUDIO or None


def handle(msg: dict) -> Optional[dict]:
    """Answer one JSON-RPC message. Notifications get no answer."""
    mid, method = msg.get("id"), msg.get("method")

    def ok(result):
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    def err(code, text):
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": text}}

    if mid is None:
        return None
    if method == "initialize":
        return ok({"protocolVersion": PROTOCOL, "capabilities": {"tools": {}},
                   "serverInfo": {"name": "twex", "version": __version__}, "instructions": INSTRUCTIONS})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        listed = [{"name": n, "description": d, "inputSchema": s,
                   "annotations": {"readOnlyHint": n not in WRITES,
                                   "destructiveHint": n in ("twex_undo", "twex_engine_install")}}
                  for n, (d, s, _) in TOOLS.items()]
        st = studio()
        return ok({"tools": listed + (st.tool_list() if st else [])})
    if method == "tools/call":
        params = msg.get("params") or {}
        if str(params.get("name", "")).startswith("studio_"):
            st = studio()
            if st is None:
                return ok({"content": [{"type": "text", "text": json.dumps(
                    {"error": "The map editor needs numpy and Pillow: pip install \"twex-studio[map]\"."})}],
                    "isError": True})
            args = params.get("arguments") or {}
            with runlog.recorded("mcp", params["name"], args.get("mod")) as run:
                got = st.call(params["name"], args)
                if got.get("isError"):
                    text = got["content"][0]["text"]
                    run.fail("crashed" if text.startswith("Studio error:") else "refused", text)
                return ok(got)
        tool = TOOLS.get(params.get("name"))
        if not tool:
            return err(-32602, f"unknown tool {params.get('name')!r}")
        args = params.get("arguments") or {}
        extra = sorted(set(args) - set(tool[1]["properties"]))
        missing = [k for k in tool[1]["required"] if k not in args]
        try:
            if extra or missing:
                raise ValueError("; ".join(x for x in (
                    "unknown arguments: " + ", ".join(extra) if extra else "",
                    "missing arguments: " + ", ".join(missing) if missing else "") if x))
            if params["name"] == "twex_stats":              # looking at the log is no run worth counting
                result = tool[2](args)
            else:
                result = runlog.call("mcp", params["name"].removeprefix("twex_"), lambda: tool[2](args),
                                     args.get("mod"))
            return ok({"content": [{"type": "text", "text": json.dumps(result)}], "isError": False})
        except (ModError, SaveError, ValueError, KeyError, OSError) as e:
            return ok({"content": [{"type": "text", "text": json.dumps({"error": str(e)})}], "isError": True})
        except Exception as e:              # a bug in TWEX: answer, and keep serving
            traceback.print_exc(file=sys.stderr)
            return ok({"content": [{"type": "text", "text": json.dumps(
                {"error": f"TWEX hit an error it didn't expect ({type(e).__name__}: {e}). This is a bug in TWEX, "
                          "not in the mod; the server is still running."})}], "isError": True})
    return err(-32601, f"unknown method {method!r}")


def serve(stdin=None, stdout=None) -> int:
    stdin, stdout = stdin or sys.stdin, stdout or sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "not JSON"}}
        else:
            try:
                reply = handle(msg) if isinstance(msg, dict) else None
            except Exception as e:
                traceback.print_exc(file=sys.stderr)
                reply = {"jsonrpc": "2.0", "id": msg.get("id"),
                         "error": {"code": -32603, "message": f"{type(e).__name__}: {e}"}}
        if reply is not None:
            stdout.write(json.dumps(reply) + "\n")
            stdout.flush()
    return 0
