"""twex: the command line. JSON on stdout by default, --text for people.

Exit codes: 0 done, 1 the mod or its files have a problem (for twex check:
fatal findings or errors were found), 2 bad arguments.

Commands that change files are dry runs until --save: they print the plan
(every file that would be created or changed, and why). A save backs up
what it replaces in <folder>/.twex/history; twex undo takes it back.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import List, Optional

from . import about, actions, runlog
from .inspect import campaign_summary
from .mod import Mod, ModError
from .formats.archive import ArchiveError
from .save import SaveError
from .sim import SimConfig, run_batch, simulate


def _load_json(value: Optional[str], what: str):
    if not value:
        return None
    try:
        text = Path(value[1:]).read_text(encoding="utf-8") if value.startswith("@") else value
        return json.loads(text)
    except (OSError, json.JSONDecodeError) as e:
        raise ValueError(f"{what}: {e}")


def _mod(a) -> Mod:
    return Mod(Path(a.mod), Path(a.base_data) if a.base_data else None)


def _with_parts(cfg, a):
    """--without family,fleets switches parts of the simulator off; --with cai_scale switches parts on."""
    off = [x.strip() for x in (getattr(a, "without", None) or "").split(",") if x.strip()]
    on = [x.strip() for x in (getattr(a, "with_parts", None) or "").split(",") if x.strip()]
    if not off and not on:
        return cfg
    cfg = dict(cfg or {})
    cfg["parts"] = {**(cfg.get("parts") or {}), **{x: True for x in on}, **{x: False for x in off}}
    return cfg


def _sim_args(a) -> dict:
    cfg = _with_parts(_load_json(a.config, "--config"), a)
    return dict(campaign=a.campaign, game=a.game, turns=a.turns, seed=a.seed,
                cfg=SimConfig.from_dict(cfg) if cfg else None,
                overrides=_load_json(a.overrides, "--overrides"),
                adjacency=a.adjacency, links=_load_json(a.links, "--links"))


from .readable import (_text_about, _text_batch, _text_campaign, _text_check, _text_diff, _text_generic,  # noqa: F401
                       _text_history, _text_items, _text_log, _text_mod_diff, _text_plan, _text_run, _text_stats,
                       _text_triage)


# -- the parser -------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="twex", description="Total War Extended: Engine & Mod Building Tool")
    p.add_argument("--text", action="store_true", help="readable text instead of JSON")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("about", help="version and credits")
    sub.add_parser("games", help="what differs between M2EX and REX: exes, folders, how a mod starts")
    sub.add_parser("mcp", help="run the MCP server on stdin/stdout")
    q = sub.add_parser("gui", help="open the window (needs PySide6)")
    q.add_argument("mod", nargs="?", help="a mod folder to open")
    q = sub.add_parser("map", help="the map editor (from M2EX Studio): info, edit, render, checks; "
                                   "'twex map help' lists its commands (needs numpy and Pillow)")
    q.add_argument("args", nargs=argparse.REMAINDER, help="map command and its arguments")

    def mod_args(q, campaign=True):
        q.add_argument("mod", help="the mod folder, the one with data inside it")
        q.add_argument("--base-data", help="a game or parent-mod folder for files the mod doesn't have")
        if campaign:
            q.add_argument("--campaign", help="campaign folder name (default imperial_campaign)")
        q.add_argument("--game", choices=["m2ex", "rex"], help="default: worked out from the files")

    def save_arg(q):
        q.add_argument("--save", action="store_true", help="write it (with a backup); without this it is a dry run")

    def save_arg2(q):
        q.add_argument("--save", action="store_true", help="write it (with a backup); without, a dry run")
        return q

    mod_args(sub.add_parser("detect", help="which engine a mod is for"))
    mod_args(sub.add_parser("campaign", help="summary of a campaign's descr_strat.txt"))

    q = sub.add_parser("check", help="what is wrong with a mod: every finding with file, line and fix")
    mod_args(q)
    q.add_argument("--only", nargs="+", metavar="GROUP",
                   help="rule groups: strat factions units models buildings refs map script files ai ex anim sound texture lang battles battlemap cfg build")
    q.add_argument("--limit", type=int, default=300)
    q.add_argument("--baseline", metavar="OTHER_MOD",
                   help="a known-good copy (such as the last version that started): findings it has too are "
                        "marked, and the exit code counts only new ones")
    q = sub.add_parser("fix", help="apply automatic fixes (dry run until --save)")
    mod_args(q)
    q.add_argument("codes", nargs="*", help="fix codes from twex check, or all")
    q.add_argument("--list", action="store_true", help="list the fixes there are")
    save_arg(q)
    q = sub.add_parser("triage", help="checks, the game's last log and what to do first, in one report")
    mod_args(q)
    q.add_argument("--log", help="the game's system.log.txt, if the mod isn't in a game folder")
    q.add_argument("--baseline", metavar="OTHER_MOD",
                   help="the last version known to start: what to do first counts only findings it doesn't have "
                        "(default: the mod's last good start, if TWEX has kept one; 'none' for no baseline)")
    q = sub.add_parser("mod-diff", help="what changed between two snapshots of a mod: files, units, regions, "
                                        "settlements, factions, characters")
    q.add_argument("old", help="the earlier copy, such as the last version that started; given alone, the mod "
                               "itself, compared with its last good start")
    q.add_argument("new", nargs="?", help="the copy to compare with it")
    q.add_argument("--base-data", help="the game's data folder (or the game folder), read behind both")
    q.add_argument("--campaign")
    q.add_argument("--limit", type=int, default=200, help="entries listed per kind (counts are always whole)")
    q = sub.add_parser("last-good", help="the mod's last good start: the snapshot TWEX keeps when the game reaches "
                                         "the campaign map")
    q.add_argument("mod")
    q.add_argument("--take", action="store_true", help="keep the mod as it is now as its last good start")
    q = sub.add_parser("play", help="how the game starts a mod; with --start, start it")
    q.add_argument("mod")
    q.add_argument("--base-data", help="the game folder, if the mod isn't inside it")
    q.add_argument("--game", choices=["m2ex", "rex"])
    q.add_argument("--start", action="store_true", help="start the game with the mod")
    q.add_argument("--no-crash-file", action="store_true",
                   help="with --start, don't watch the game for a crash file on the desktop")
    q = sub.add_parser("game-watch", help="start the game with a mod and wait; if it fails or crashes, write every "
                                          "log about it to one .md on the desktop (play --start runs this)")
    q.add_argument("mod")
    q.add_argument("--base-data", help="the game folder, if the mod isn't inside it")
    q.add_argument("--game", choices=["m2ex", "rex"])
    q = sub.add_parser("log", help="read a system.log.txt: problems grouped, counted and explained")
    q.add_argument("log", nargs="?", help="the log file")
    q.add_argument("--mod", help="find the log from this mod's game folder instead")
    q.add_argument("--game", choices=["m2ex", "rex"])
    q.add_argument("--worst", default="warning", choices=["fatal", "error", "warning", "info"])
    q.add_argument("--limit", type=int, default=100)
    arc = sub.add_parser("archive", help="the games' .pack and .pak archives: list, unpack, build; .strings.bin").add_subparsers(
        dest="archive_cmd", required=True)
    q = arc.add_parser("list", help="what is in an archive")
    q.add_argument("archive")
    q.add_argument("--match", default="", help="name patterns, comma separated, such as *.txt or data/world/*")
    q.add_argument("--limit", type=int, default=200, help="0 for all")
    q = arc.add_parser("extract", help="unpack files into a folder, to use as base data (dry run until --save)")
    q.add_argument("dest", help="the folder to unpack into; files already there are never replaced")
    q.add_argument("archives", nargs="+", help="archives, in the order the game should prefer them")
    q.add_argument("--match", default="", help="name patterns, comma separated, such as *.txt,*.xml")
    save_arg(q)
    q = arc.add_parser("build", help="put a folder's files into a new .pack or .pak (dry run until --save)")
    q.add_argument("folder", help="the files to pack; names are their paths from this folder")
    q.add_argument("out", help="the archive to write, such as mymod/packs/mymod_0.pack")
    q.add_argument("--format", default="pack3", choices=["pack3", "pack4", "pak0", "pak1"],
                   help="pack3: Medieval II's own layout (default); pack4: M2EX's newer one; pak0/pak1: Rome")
    q.add_argument("--prefix", default="", help="put this before each name, such as data")
    q.add_argument("--match", default="", help="only names matching these patterns, comma separated")
    q.add_argument("--store", action="store_true", help="don't compress (pack3 blocks are LZO1X compressed by default)")
    save_arg(q)
    q = arc.add_parser("strings-build", help="compile a strings .txt into the .txt.strings.bin the engine reads "
                                            "(dry run until --save)")
    q.add_argument("file", help="the .txt, such as data/text/menu_english.txt")
    q.add_argument("--out", help="the .strings.bin to write (default: beside the .txt)")
    q.add_argument("--style", default="auto", choices=["auto", "hashed", "enumerated"],
                   help="auto: enumerated for shared, tooltips, battle, strat and battle_ed, hashed otherwise")
    q.add_argument("--game", default="m2ex", choices=["m2ex", "rex"])
    save_arg(q)
    q = arc.add_parser("strings", help="read a .strings.bin; with --out, the .txt a mod keeps (dry run until --save)")
    q.add_argument("file")
    q.add_argument("--out", help="the .txt to write")
    save_arg(q)

    q = sub.add_parser("test-load", help="start the game unattended and judge from its log whether it reached "
                                         "the menu, campaign or a battle (shows the plan until --run)")
    q.add_argument("game_dir", help="the folder with M2EX.exe or REX.exe")
    q.add_argument("--game", default="m2ex", choices=["m2ex", "rex"])
    q.add_argument("--case", default="menu", help="menu, campaign, battle, or several, comma separated")
    q.add_argument("--mod", help="the mod, as a path from the game folder (mods/my_mod) or a full path inside it")
    q.add_argument("--campaign", default="imperial_campaign")
    q.add_argument("--battle", help="the battle to load (default custom/agincourt or custom/Battle_of_Asculum)")
    q.add_argument("--runner", help="off Windows: the command that starts a Windows program, such as wine")
    q.add_argument("--timeout", type=float, help="seconds per case (default 90 for the menu, 150 otherwise)")
    q.add_argument("--out", help="where to put the results and log copies (default: TWEX's settings folder)")
    q.add_argument("--run", action="store_true", help="start the game; without this, only the plan")

    tp = sub.add_parser("testpack", help="test packs in the REX/M2EX testing hub's format: make, check, list, "
                                         "install, report").add_subparsers(dest="testpack_cmd", required=True)
    q = tp.add_parser("new", help="start a pack in FOLDER/<id> (dry run until --save)")
    q.add_argument("folder")
    q.add_argument("id", help="lower-case letters, digits, - and _ (such as m2ex-dismount-basics)")
    q.add_argument("--engine", required=True, choices=["m2ex", "rex"])
    q.add_argument("--install", default="overlay", choices=["overlay", "modfolder"])
    q.add_argument("--features", default="", help="build features it needs, comma separated (from the matrix)")
    q.add_argument("--tests", help='JSON (or @file): [{"name": "...", "expected": "..."}]')
    q.add_argument("--target-hint", default="", help="the mod an overlay is meant for, such as R2")
    save_arg(q)
    q = tp.add_parser("kit", help="small mods that try TWEX's own riskier changes in the game (a mixed model, a model for one place, a "
                                  "renamed faction, joined regions, a copied campaign, a larger map), each with what to look for")
    q.add_argument("folder", help="where to make them, one folder each (not started, nor put in the game)")
    q.add_argument("--base-data", required=True, help="the game folder, with its data unpacked: they are made from the game's own files")
    q.add_argument("--only", action="append", choices=["mixed-model", "own-place-model", "renamed-faction", "joined-regions",
                                                       "copied-campaign", "larger-map"], help="only this one; as often as needed")
    q.add_argument("--game", choices=["m2ex", "rex"])
    save_arg(q)
    q = tp.add_parser("check", help="what is wrong with a pack")
    q.add_argument("pack")
    q = tp.add_parser("list", help="the packs under a folder; with --game-dir, which the installed build can run")
    q.add_argument("folder")
    q.add_argument("--game-dir", help="the game folder with REX.exe or M2EX.exe")
    q.add_argument("--matrix", help="another build matrix file")
    q = tp.add_parser("install", help="copy a pack's overlay into a mod, or its modfolder into a new folder "
                                      "(dry run until --save; twex undo takes it out)")
    q.add_argument("pack")
    q.add_argument("dest", help="the mod folder (overlay) or the new mod folder (modfolder)")
    save_arg(q)
    q = tp.add_parser("report", help="the testing hub's test report, filled in to paste (nothing is sent)")
    q.add_argument("pack")
    q.add_argument("--game-dir")
    q.add_argument("--result", default="", choices=["", "PASS", "FAIL", "PARTIAL", "BLOCKED"])
    q.add_argument("--results", help='JSON: {"test name": "PASS"}')
    q.add_argument("--notes", default="")
    q = sub.add_parser("features", help="which catalogued REX/M2EX features a mod's scripts and files name "
                                        "(the testing hub's feature scan)")
    q.add_argument("mod")
    q.add_argument("--catalog", help="another features.tsv")
    q.add_argument("--used", action="store_true", help="only the features the mod uses")

    ui = sub.add_parser("ui", help="Rome's interface files: sprite sheets (.sd.xml) and menu layouts (.lnt)"
                        ).add_subparsers(dest="ui_cmd", required=True)
    q = ui.add_parser("sprites", help="the pages and sprites of a .sd.xml (or a binary .sd/.rsd), and any off their page")
    q.add_argument("file")
    q = ui.add_parser("sd-to-xml", help="a binary .sd (Medieval II) or .rsd (Rome) as a version-7 .sd.xml "
                      "(dry run until --save)")
    q.add_argument("file")
    q.add_argument("--out", help="the .sd.xml to write (default: beside the file)")
    q.add_argument("--root", help="plan the save from this folder (default: the mod the file is in)")
    save_arg(q)
    q = ui.add_parser("set-sprites", help="move or resize sprites (dry run until --save)")
    q.add_argument("file")
    q.add_argument("edits", help='JSON (or @file): [{"name": "radar", "x": 10, "y": 20, "w": 100, "h": 50}]')
    q.add_argument("--root", help="plan the save from this folder (default: the mod the file is in)")
    save_arg(q)
    q = ui.add_parser("layout", help="the pages and UI pieces of a .lnt menu layout, and its textures")
    q.add_argument("file")
    q = ui.add_parser("set-layout", help="move or resize UI pieces (dry run until --save)")
    q.add_argument("file")
    q.add_argument("edits", help='JSON (or @file): [{"piece": "new_game", "x": 100, "y": 200}]')
    q.add_argument("--root", help="plan the save from this folder (default: the mod the file is in)")
    save_arg(q)

    ag = sub.add_parser("agents", help="the M2EX modding agent for Claude Code (twex-agent)").add_subparsers(
        dest="agents_cmd", required=True)
    ag.add_parser("list", help="the lead agent and its helpers")
    q = ag.add_parser("install", help="put the agents and their skill in PROJECT/.claude (dry run until --save)")
    q.add_argument("project", help="the project folder (a mod's repository, for example)")
    q.add_argument("--only", help="agent names, comma separated (default: all)")
    save_arg(q)
    q = ag.add_parser("plugin", help="write the whole Claude Code plugin, a local marketplace, into FOLDER "
                                     "(dry run until --save)")
    q.add_argument("folder")
    save_arg(q)
    q = sub.add_parser("port-report", help="what a mod uses that the other engine lacks")
    mod_args(q)
    q.add_argument("--to", required=True, choices=["m2ex", "rex"])
    q.add_argument("--engine-source", help="an engine source checkout, for the two engines' own API files")
    q.add_argument("--limit", type=int, default=40)
    q = sub.add_parser("history", help="the saves twex made in a folder, newest first")
    q.add_argument("folder")
    q = sub.add_parser("stats", help="how TWEX's own runs went (ok, problems, refused, crashed), and each checked "
                                     "mod's open, new and solved issues")
    q.add_argument("mod", nargs="?", help="only this mod folder")
    q.add_argument("--days", type=int, default=30, help="how far back (0: everything kept)")
    q.add_argument("--limit", type=int, default=15, help="how many failures and issues to list")
    q = sub.add_parser("undo", help="take a save back (the files it replaced return)")
    q.add_argument("folder")
    q.add_argument("entry", help="a history entry id from twex history")
    q.add_argument("--despite-conflicts", action="store_true")
    q = sub.add_parser("copy", help="a working copy of a mod, to try changes on")
    q.add_argument("mod")
    q.add_argument("dest")

    new = sub.add_parser("new", help="start something new").add_subparsers(dest="new_cmd", required=True)
    q = new.add_parser("mod", help="a new mod folder (dry run until --save)")
    q.add_argument("parent", help="where the mod folder goes: the game's mods folder (M2EX) or the game folder (REX)")
    q.add_argument("name")
    q.add_argument("--game", required=True, choices=["m2ex", "rex"])
    q.add_argument("--base-data", help="a game folder to copy a campaign from")
    q.add_argument("--from-campaign", help="copy this campaign's descr_strat.txt from --base-data")
    q.add_argument("--script", help="add a first Squirrel script with this name")
    q.add_argument("--script-kind", choices=["module", "plugin"], default="module")
    save_arg(q)

    strat = sub.add_parser("strat", help="edit a campaign's descr_strat.txt").add_subparsers(dest="strat_cmd", required=True)
    strat.add_parser("ops", help="the edit operations and an example of each")
    q = strat.add_parser("edit", help="apply operations (dry run until --save)")
    mod_args(q)
    q.add_argument("ops", help="operations as JSON: [{\"op\": ...}, ...], one object, or @file.json")
    q.add_argument("--adopt", action="store_true", help="when the campaign file is the base game's, put an edited copy in the mod")
    save_arg(q)

    script = sub.add_parser("script", help="scripting: events, conditions, the Squirrel API, conversion").add_subparsers(
        dest="script_cmd", required=True)
    for kind in ("events", "conditions", "commands"):
        q = script.add_parser(kind, help=f"the engine's {kind}, searchable" +
                              (" (campaign-script command words)" if kind == "commands" else ""))
        q.add_argument("query", nargs="?", default="")
        q.add_argument("--game", required=True, choices=["m2ex", "rex"])
        q.add_argument("--category", default="")
        q.add_argument("--limit", type=int, default=30, help="0 for all")
    q = script.add_parser("compare", help="events, conditions or commands one engine has and the other lacks")
    q.add_argument("kind", nargs="?", default="events", choices=["events", "conditions", "commands"])
    q = script.add_parser("api", help="search the engine's Squirrel API (no query: a summary)")
    q.add_argument("query", nargs="?", default="")
    q.add_argument("--class", dest="owner", default="", help="one class, or Enum.<name>")
    q.add_argument("--game", choices=["m2ex", "rex"], help="rex leaves out members marked Medieval II only")
    q.add_argument("--kind", choices=["function", "property", "enum"], default="")
    q.add_argument("--limit", type=int, default=40)
    q.add_argument("--api-file", help="another api.d.nut: a path, or m2ex / rex for that engine's own file "
                                      "in --engine-source")
    q.add_argument("--engine-source", help="an engine source checkout (default: TWEX_ENGINE_SOURCE)")
    q = script.add_parser("api-diff", help="what two API files have that the other lacks")
    q.add_argument("a", help="a path, shipped, m2ex or rex")
    q.add_argument("b", nargs="?", default="shipped", help="a path, shipped (default), m2ex or rex")
    q.add_argument("--engine-source", help="an engine source checkout (default: TWEX_ENGINE_SOURCE)")
    q.add_argument("--limit", type=int, default=60)
    script.add_parser("profiles", help="the script converter's source and target formats")
    q = script.add_parser("convert", help="a campaign text script to Squirrel, Lua or another dialect")
    q.add_argument("src")
    q.add_argument("--from", dest="source_profile")
    q.add_argument("--to", dest="target_profile")
    q.add_argument("--game", choices=["m2ex", "rex"], help="use this game's text and Squirrel profiles")
    q.add_argument("--out", help="write the result here")
    q.add_argument("--mod", help="plan it into this mod's script folder instead (with --save to write)")
    q.add_argument("--edb", help="export_descr_buildings.txt, for hidden-resource mapping")
    q.add_argument("--resources", help="descr_sm_resources.txt")
    q.add_argument("--optimize", action="store_true")
    q.add_argument("--writer", choices=["twex", "original"], default="twex",
                   help="Squirrel targets: twex (runs on the engine, default) or original (the converter's sketch)")
    save_arg(q)
    q = script.add_parser("new", help="a first Squirrel script in a mod (dry run until --save)")
    mod_args(q, campaign=False)
    q.add_argument("name")
    q.add_argument("--kind", choices=["module", "plugin"], default="module")
    save_arg(q)
    q = script.add_parser("check", help="a mod's .nut files against the API (Medieval II only members in a REX mod)")
    mod_args(q, campaign=False)
    q.add_argument("--api-file")
    q = script.add_parser("templates", help="KingSav3ge's script templates (67 for M2EX, 61 for REX): what each "
                                            "does and needs")
    q.add_argument("query", nargs="?", default="")
    q.add_argument("--game", choices=["m2ex", "rex"], default="m2ex", help="which set (default m2ex)")
    q = script.add_parser("template", help="one template, or a templates document (load_modules, ui_main_patch, "
                                           "edct_patterns, notes, guide, campaign_script_patterns, ...)")
    q.add_argument("name")
    q.add_argument("--source", action="store_true", help="include the whole .nut")
    q.add_argument("--game", choices=["m2ex", "rex"], default="m2ex", help="which set (default m2ex)")
    q = script.add_parser("template-add", help="add templates and what they need to FOLDER/script/<set>, with the "
                                               "loader in script/modules (the game folder; dry run until --save)")
    q.add_argument("folder", help="the game folder (the game loads script/modules from there)")
    q.add_argument("--game", choices=["m2ex", "rex"], default="m2ex", help="which set (default m2ex)")
    q.add_argument("names", help="template names, comma separated")
    q.add_argument("--with-optional", action="store_true", help="also the templates they can use but don't need")
    q.add_argument("--set", action="append", default=[], metavar="TEMPLATE:SETTING=VALUE",
                   help="fill in a setting on the way; as often as needed")
    save_arg(q)
    q = script.add_parser("settings", help="the settings at the top of a script: list them, or change them with --set")
    q.add_argument("folder", help="the game folder (a template that isn't there yet is shown as it is shipped)")
    q.add_argument("name", help="a template's name, or a .nut under the folder")
    q.add_argument("--set", action="append", default=[], metavar="SETTING=VALUE", help="as often as needed")
    q.add_argument("--game", choices=["m2ex", "rex"], default="m2ex", help="which set (default m2ex)")
    save_arg(q)
    q = script.add_parser("lint", help="the templates' three Squirrel checkers (pitfalls, lint, freevars) on a "
                                       ".nut or a folder")
    q.add_argument("path")
    q.add_argument("--only", help="pitfalls, lint, freevars (comma separated)")
    q.add_argument("--strict", action="store_true", help="freevars: accept only println, getroottable and require")
    q.add_argument("--limit", type=int, default=200, help="findings shown per file")

    eng = sub.add_parser("engine", help="the engine source: check it, plan a build, find and install builds").add_subparsers(
        dest="engine_cmd", required=True)
    eng.add_parser("doctor", help="can this machine build the engines, and what is missing")
    q = eng.add_parser("source", help="is this a usable checkout of the engine source")
    q.add_argument("source")
    q = eng.add_parser("plan", help="the commands that build the engines, in order (runs nothing)")
    q.add_argument("source")
    q.add_argument("--game", default="all", choices=["m2ex", "rex", "all"])
    q.add_argument("--config", default="Release")
    q.add_argument("--package", action="store_true")
    q.add_argument("--steam", action="store_true", help="deploy to the Steam folders after building")
    q.add_argument("--first-time", action="store_true", help="include the one-time setup steps")
    q.add_argument("--method", default="build.py", choices=["build.py", "msbuild"])
    q = eng.add_parser("build", help="plan a build and, with --run, carry it out (Windows with Visual Studio)")
    q.add_argument("source")
    q.add_argument("--game", default="all", choices=["m2ex", "rex", "all"])
    q.add_argument("--config", default="Release")
    q.add_argument("--package", action="store_true")
    q.add_argument("--steam", action="store_true", help="deploy to the Steam folders after building")
    q.add_argument("--first-time", action="store_true", help="include the one-time setup steps")
    q.add_argument("--method", default="build.py", choices=["build.py", "msbuild"],
                   help="build.py (the engine's script) or msbuild (the M2TW Build Tool's MSBuild sequence)")
    q.add_argument("--run", action="store_true", help="build; without this, only the plan")
    q.add_argument("--log", help="where the compiler's output goes")
    q = eng.add_parser("status", help="which EX engine build is in a game folder")
    q.add_argument("game_dir")
    q.add_argument("--matrix", help="another build matrix file")
    q = eng.add_parser("install", help="put a built package into a game folder (dry run until --save)")
    q.add_argument("package", help="build.py's release folder, or an unpacked REX.7z / M2EX.7z")
    q.add_argument("game_dir")
    q.add_argument("--data", action="store_true", help="install the package's data tree too")
    save_arg(q)
    # the M2TW Build Tool's engine modding (twex.engine.modding) and branches (twex.engine.branches)
    q = eng.add_parser("mod-catalog", help="hooks, actions, events or conditions for engine and event drafts")
    q.add_argument("kind", choices=["hooks", "actions", "events", "conditions"])
    q.add_argument("--port", default="m2ex", help="rex or m2ex (events and conditions)")
    q.add_argument("--search", default="")
    q.add_argument("--context", default="", help="conditions: only those this context provides")
    q.add_argument("--limit", type=int, default=30, help="0 for all")
    q = eng.add_parser("mod-validate", help="check an event draft for both games, or one output format")
    q.add_argument("draft", help="a JSON file, or @file")
    q.add_argument("--port", help="rex, m2ex or both (default: the draft's)")
    q.add_argument("--format", choices=["campaign", "squirrel", "lua"])
    q = eng.add_parser("mod-render", help="the campaign-script, Squirrel or Lua an event draft makes")
    q.add_argument("draft")
    q.add_argument("--format", default="campaign", choices=["campaign", "squirrel", "lua"])
    q.add_argument("--port", help="rex or m2ex")
    q = eng.add_parser("mod-apply", help="put an event draft's output into a mod (dry run until --save)")
    q.add_argument("draft")
    q.add_argument("mod")
    q.add_argument("--format", default="campaign", choices=["campaign", "squirrel", "lua"])
    q.add_argument("--port", help="rex or m2ex")
    q.add_argument("--campaign", default="imperial_campaign")
    save_arg(q)
    q = eng.add_parser("edit-data", help="the Build Tool's explicit data edits on a mod's files (dry run until --save)")
    q.add_argument("mod")
    q.add_argument("patch", help='JSON (or @file): {"operations": [{"op": "replace", "target": "edb", "old": "...", '
                                 '"new": "..."}]}')
    q.add_argument("--campaign", default="imperial_campaign")
    save_arg(q)
    q = eng.add_parser("trigger-add", help="append a trait or ancillary trigger to a mod (dry run until --save)")
    q.add_argument("draft")
    q.add_argument("mod")
    q.add_argument("--port", default="m2ex", help="rex, m2ex or both: whose events and conditions to check")
    q.add_argument("--allow-unknown-events", action="store_true")
    q.add_argument("--allow-unknown-conditions", action="store_true")
    save_arg(q)
    q = eng.add_parser("add", help="add a condition, EDB condition, script command, Squirrel binding or native "
                                   "event to an engine branch (checked and shown; committed with --save)")
    q.add_argument("kind", choices=["condition", "edb-condition", "script-command", "squirrel-api", "event"])
    q.add_argument("draft")
    q.add_argument("--repo", help="the bare branch repository (twex engine branch-repo makes one)")
    q.add_argument("--branch", default="")
    q.add_argument("--ports", help="rex, m2ex or both (default: the draft's)")
    q.add_argument("--remote-only", action="store_true", help="make the local branch from the remote one")
    q.add_argument("--source-url", default="", help="the origin to give a new branch repository")
    save_arg(q)
    q = eng.add_parser("branches", help="the branches and worktrees of a branch repository or checkout")
    q.add_argument("repo")
    q = eng.add_parser("branch-repo", help="make the bare branch repository from a checkout or URL (plan until --run)")
    q.add_argument("repo")
    q.add_argument("--from", dest="source", required=True)
    q.add_argument("--run", action="store_true")
    q = eng.add_parser("branch-new", help="start a branch (plan until --run)")
    q.add_argument("repo")
    q.add_argument("name")
    q.add_argument("--from", dest="start", default="origin/2022")
    q.add_argument("--run", action="store_true")
    q = eng.add_parser("branch-checkout", help="a folder with a branch checked out, to build (plan until --run)")
    q.add_argument("repo")
    q.add_argument("branch")
    q.add_argument("dest")
    q.add_argument("--run", action="store_true")
    q = eng.add_parser("remote-build", help="build a branch on a Windows machine over SSH, as the Build Tool's VM "
                                            "pipeline does (plan until --run)")
    q.add_argument("source", help="an engine checkout (the branch comes from here)")
    q.add_argument("host", help="user@host or an ssh config name")
    q.add_argument("--branch", default="")
    q.add_argument("--config", default="Release", choices=["Fast", "Debug", "Release", "Bench", "Retail"])
    q.add_argument("--game", default="all", choices=["all", "m2ex", "rex"])
    q.add_argument("--remote-dir", default="C:/twex-build")
    q.add_argument("--out", help="where the packages come back to")
    q.add_argument("--port", type=int)
    q.add_argument("--method", default="build.py", choices=["build.py", "msbuild"])
    q.add_argument("--run", action="store_true")
    eng.add_parser("vm-check", help="which VM managers and SSH tools this computer has")

    sim = sub.add_parser("sim", help="simulate a campaign without the game").add_subparsers(dest="sim_cmd", required=True)
    for name, text in (("run", "one campaign"), ("batch", "many campaigns with different seeds, added up")):
        q = sim.add_parser(name, help=text)
        mod_args(q)
        q.add_argument("--turns", type=int, default=50)
        q.add_argument("--seed", type=int, default=0)
        q.add_argument("--config", help="sim settings: JSON, or @file.json")
        q.add_argument("--without", help="parts not to model, such as family,fleets (twex sim config lists them)")
        q.add_argument("--with", dest="with_parts", help="parts off by default to model, such as cai_scale")
        q.add_argument("--overrides", help="what-if changes to the start: JSON, or @file.json")
        q.add_argument("--adjacency", choices=["auto", "complete"], default="auto")
        q.add_argument("--links", help="region links as [[a, b], ...]: JSON, or @file.json")
        q.add_argument("--out", help="also write the JSON result to this file (never inside the mod)")
        if name == "run":
            q.add_argument("--timeline", action="store_true", help="include every faction's numbers each turn")
            q.add_argument("--no-events", action="store_true")
        else:
            q.add_argument("--runs", type=int, default=20)
    q = sim.add_parser("diff", help="two batches from the same seeds, and what moved per faction")
    mod_args(q)
    q.add_argument("--against", help="another mod folder to compare with (such as a working copy)")
    q.add_argument("--overrides", help="or: what-if changes to this mod's start: JSON, or @file.json")
    q.add_argument("--turns", type=int, default=50)
    q.add_argument("--runs", type=int, default=20)
    q.add_argument("--seed", type=int, default=0)
    q.add_argument("--config", help="sim settings: JSON, or @file.json")
    q.add_argument("--without", help="parts not to model, such as family,fleets (twex sim config lists them)")
    q.add_argument("--with", dest="with_parts", help="parts off by default to model, such as cai_scale")
    q.add_argument("--adjacency", choices=["auto", "complete"], default="auto")
    q.add_argument("--links", help="region links as [[a, b], ...]: JSON, or @file.json")
    sim.add_parser("config", help="the sim's settings and their defaults")
    q = sim.add_parser("baseline", help="test data: many seeded campaigns, each faction's medians and quartiles at "
                                        "checkpoint turns, with the seeds, settings and files read")
    mod_args(q)
    q.add_argument("--turns", type=int, default=50)
    q.add_argument("--runs", type=int, default=20)
    q.add_argument("--seed", type=int, default=0)
    q.add_argument("--checkpoints", default="10,25,50", help="turns to record, such as 10,25,50")
    q.add_argument("--jobs", type=int, default=1, help="campaigns run side by side")
    q.add_argument("--config", help="sim settings: JSON, or @file.json")
    q.add_argument("--without", help="parts not to model, such as family,fleets (twex sim config lists them)")
    q.add_argument("--with", dest="with_parts", help="parts off by default to model, such as cai_scale")
    q.add_argument("--overrides", help="what-if changes to the start: JSON, or @file.json")
    q.add_argument("--label", default="", help="a name for this baseline, such as the preset it tests")
    q.add_argument("--keep-runs", action="store_true", help="keep every run's numbers too")
    q.add_argument("--out", help="write the baseline here (never inside the mod)")
    q.add_argument("--sheet", help="also write a CSV sheet for numbers from a real campaign of the same start")
    q = sim.add_parser("baseline-compare", help="two baselines of the same start: each faction's change")
    q.add_argument("a")
    q.add_argument("b")
    q.add_argument("--key", default="regions", help="regions, money, income, strength or units")
    q.add_argument("--top", type=int, default=25)

    ai = sub.add_parser("ai", help="campaign AI (CAI) and battle AI (BAI): read, check, test, build, share").add_subparsers(
        dest="ai_cmd", required=True)

    def ai_mod(q, campaign=False):
        mod_args(q, campaign)
        q.add_argument("--engine-source", help="an engine checkout (supplies the engine's own AI files and settings)")
        return q

    def save_arg(q):
        q.add_argument("--save", action="store_true", help="write it (with a backup); without, a dry run")
        return q

    def which_label(q):
        q.add_argument("--label", help="a label in the mod's descr_campaign_ai_db_ex.xml")
        q.add_argument("--preset", help="a preset instead (see twex ai presets)")
        q.add_argument("--knobs", help="preset settings to change, as JSON or @file")
        q.add_argument("--profile", help="a CAI profile file instead")

    ai_mod(ai.add_parser("overview", help="the AI files the engine reads, every label and who uses it, "
                                          "each faction's personas"), True)
    q = ai_mod(ai.add_parser("label", help="one label's decisions, and those that can never be reached"))
    q.add_argument("label")
    q = ai_mod(ai.add_parser("explain", help="what a label decides in one situation, entry by entry"))
    which_label(q)
    q.add_argument("--situation", required=True, help='JSON or @file, e.g. {"stance": "Neutral", '
                                                     '"frontline_balance": 2, "is_neighbour": true}')
    q.add_argument("--asked-to-attack", action="store_true", help="an ally asked us to attack them")
    q = ai_mod(ai.add_parser("survey", help="how a label behaves across a spread of situations"))
    which_label(q)
    q.add_argument("--fixed", help="fields to hold fixed, as JSON (e.g. {\"difficulty\": \"hell\"})")
    q = ai_mod(ai.add_parser("compare", help="where two labels decide differently"))
    q.add_argument("--a", required=True, help='JSON: {"label": x} | {"preset": x, "knobs": {}} | {"profile": f} '
                                              '| {"mod": folder, "label": x}')
    q.add_argument("--b", required=True, help="the same, for the other side")
    q.add_argument("--fixed", help="fields to hold fixed, as JSON")
    ai.add_parser("presets", help="the campaign and battle AI presets, their settings and the personas")
    q = save_arg(ai_mod(ai.add_parser("new", help="start a descr_campaign_ai_db_ex.xml in the mod")))
    q.add_argument("--preset", default="balanced", help="the preset for its default label")
    q = save_arg(ai_mod(ai.add_parser("globals", help="set campaign AI globals (dry run until --save)")))
    q.add_argument("values", help='JSON or @file: {"invade_priority_max": 1200}')
    q = save_arg(ai_mod(ai.add_parser("edit", help="change a label with operations (dry run until --save)")))
    q.add_argument("label")
    q.add_argument("ops", help="JSON or @file: a list of {op: add|remove|move|set|scale|shift|target|rename, ...}")
    q = save_arg(ai_mod(ai.add_parser("build", help="build a label from a preset, optionally give it to factions"),
                        True))
    q.add_argument("name", help="the new label's name")
    q.add_argument("--preset", default="balanced")
    q.add_argument("--knobs", help="preset settings to change, as JSON or @file")
    q.add_argument("--factions", help="comma-separated factions to give it to (in descr_strat)")
    q.add_argument("--no-personas", action="store_true", help="leave the factions' personas as they are")
    q.add_argument("--rules", help='JSON: per-faction rules [{"faction": "france", "stance": "rival", "weight": 100}]')
    q.add_argument("--replace", action="store_true", help="rebuild a label that already exists")
    q = save_arg(ai_mod(ai.add_parser("assign", help="give factions a label and/or personas (both games)"), True))
    q.add_argument("factions", help="comma-separated factions")
    q.add_argument("--label")
    q.add_argument("--personas", help='JSON: {"building": "trader", "troops": "napoleon", "betrayal": "loyal"}')
    q.add_argument("--preset", help="take a preset's personas")
    q = save_arg(ai_mod(ai.add_parser("copy", help="copy a label under a new name")))
    q.add_argument("label")
    q.add_argument("new_name")
    q = save_arg(ai_mod(ai.add_parser("remove", help="remove a label")))
    q.add_argument("label")
    save_arg(ai_mod(ai.add_parser("import-retail", help="put the mod's descr_campaign_ai_db.xml under the name "
                                                        "M2EX reads")))
    q = save_arg(ai_mod(ai.add_parser("profile-export", help="write a label as a CAI profile file"), True))
    q.add_argument("label")
    q.add_argument("out", help="the profile file to write (.json)")
    q.add_argument("--notes", default="")
    q.add_argument("--personas-of", help="take the personas of this faction")
    q.add_argument("--with-globals", action="store_true")
    q = save_arg(ai_mod(ai.add_parser("profile-import", help="bring a CAI profile into the mod as a label"), True))
    q.add_argument("profile")
    q.add_argument("--as", dest="as_name", help="the label name to use")
    q.add_argument("--remap", help='JSON: faction names to map, {"old": "new"}')
    q.add_argument("--drop-unknown", action="store_true", help="leave out decisions about factions the mod lacks")
    q.add_argument("--assign", help="comma-separated factions to give it to")
    q.add_argument("--no-personas", action="store_true")
    q.add_argument("--apply-globals", action="store_true")
    q.add_argument("--replace", action="store_true")
    q = ai.add_parser("bai-settings", help="every config_ai_battle.xml setting the engine reads")
    q.add_argument("--engine-source")
    q.add_argument("--match", default="")
    q = ai_mod(ai.add_parser("bai", help="the value the engine ends up with for each battle AI setting"))
    q.add_argument("--changed-only", action="store_true")
    q.add_argument("--match", default="")
    q = save_arg(ai_mod(ai.add_parser("bai-set", help="set battle AI settings, a preset, or fill difficulties")))
    q.add_argument("--values", help='JSON or @file: {"gta/defend-line/formed-percentage": 75}; null resets one')
    q.add_argument("--preset")
    q.add_argument("--knobs", help="preset settings to change, as JSON")
    q.add_argument("--fill-difficulties", metavar="FROM", help="copy per-difficulty settings to the levels the "
                                                               "file lacks, from this one (e.g. very_hard)")
    q.add_argument("--allow-unread", action="store_true", help="write paths the engine doesn't read")
    q = save_arg(ai_mod(ai.add_parser("bai-profile-export", help="write the battle AI settings as a BAI profile")))
    q.add_argument("out")
    q.add_argument("--notes", default="")
    q.add_argument("--all", action="store_true", help="every setting the file gives, not only changed ones")
    q.add_argument("--with-formations", action="store_true")
    q = save_arg(ai_mod(ai.add_parser("bai-profile-apply", help="apply a BAI profile")))
    q.add_argument("profile")
    q.add_argument("--no-formations", action="store_true")
    q = ai_mod(ai.add_parser("formations", help="the battle AI's formations and what keeps any from loading"))
    q.add_argument("--faction", help="only those this faction can use")
    q = save_arg(ai_mod(ai.add_parser("formations-edit", help="change formations: factions, priority, purposes, "
                                                              "copy, remove")))
    q.add_argument("ops", help="JSON or @file: a list of operations")
    ai_mod(ai.add_parser("descr-ex", help="the descr_ex.txt settings that change the AI"))

    ex = sub.add_parser("ex", help="what M2EX and REX added: switch files, new unit lines, senates, event "
                                   "counters, pools, the current script API").add_subparsers(dest="ex_cmd", required=True)

    def ex_mod(q, campaign=False):
        mod_args(q, campaign)
        q.add_argument("--engine-source", help="an engine checkout (read instead of TWEX's catalogue)")
        return q
    q = ex.add_parser("catalogue", help="what the engine reads, from TWEX's catalogue or an engine checkout")
    q.add_argument("--engine-source")
    save_arg2(q)
    q = ex_mod(ex.add_parser("switches", help="descr_caps_ex.txt or descr_ex.txt: every setting, the mod's value, "
                                              "what the engine makes of it"))
    q.add_argument("--file", default="descr_caps_ex.txt", choices=["descr_caps_ex.txt", "descr_ex.txt"])
    q.add_argument("--group")
    q.add_argument("--set-only", action="store_true")
    q.add_argument("--match", default="")
    q = save_arg2(ex_mod(ex.add_parser("switch-set", help="set switches (refuses values the engine wouldn't read)")))
    q.add_argument("values", help='JSON or @file: {"siege_surrender": "true", "unit_replenish_rate": 5}; null '
                                  "switches one off")
    q.add_argument("--file", choices=["descr_caps_ex.txt", "descr_ex.txt"], help="default: the file each key is in")
    q.add_argument("--force", action="store_true", help="write keys or values the engine won't read")
    q.add_argument("--remove", action="store_true", help="remove lines for null values instead of commenting out")
    q = save_arg2(ex_mod(ex.add_parser("switch-new", help="start a switch file with every key, commented out")))
    q.add_argument("file", choices=["descr_caps_ex.txt", "descr_ex.txt"])
    q = ex_mod(ex.add_parser("units", help="the M2EX/REX unit lines a mod uses, one unit, and findings"))
    q.add_argument("--unit")
    q.add_argument("--feature", help="units using one line or attribute (dismount_model, spacing_factor, ...)")
    q.add_argument("--limit", type=int, default=60)
    q = save_arg2(ex_mod(ex.add_parser("units-edit", help="set/remove unit lines, attributes, spacing, "
                                                          "dismounting, replenishment, soldiers blocks")))
    q.add_argument("ops", help="JSON or @file: a list of operations (see docs/EX.md)")
    q.add_argument("--force", action="store_true")
    ex_mod(ex.add_parser("senate", help="REX: the senates of descr_senate_ex.txt and findings"), True)
    q = save_arg2(ex_mod(ex.add_parser("senate-edit", help="REX: change descr_senate_ex.txt"), True))
    q.add_argument("ops", help="JSON or @file: a list of operations (see docs/EX.md)")
    q = ex_mod(ex.add_parser("counters", help="event counters: where set, where read, never set"), True)
    q.add_argument("--match", default="")
    q.add_argument("--limit", type=int, default=80)
    q = ex_mod(ex.add_parser("pools", help="recruitment pools and capability words, with findings"))
    q.add_argument("--unit")
    q.add_argument("--limit", type=int, default=60)
    q = save_arg2(ex.add_parser("api-sync", help="copy both games' current script API from an engine checkout"))
    q.add_argument("--engine-source", required=True)
    q = ex.add_parser("api", help="search the current script API (Squirrel and Lua)")
    q.add_argument("query", nargs="?", default="")
    q.add_argument("--game", choices=["m2ex", "rex"], default="m2ex")
    q.add_argument("--lang", choices=["both", "squirrel", "lua"], default="both")
    q.add_argument("--limit", type=int, default=40)
    q.add_argument("--engine-source")
    an = sub.add_parser("anim", help="battle animations: skeleton types, .cas clips, the animation packs, "
                                     "checks and safe edits").add_subparsers(dest="anim_cmd", required=True)

    def an_mod(q):
        mod_args(q, False)
        return q
    an_mod(an.add_parser("overview", help="which animation files the game reads, by which route"))
    q = an_mod(an.add_parser("types", help="skeleton types: where from, parent, scale, clips, models using them"))
    q.add_argument("--query", default="")
    q = an_mod(an.add_parser("type", help="one skeleton type: every anim line and what the engine reads of it"))
    q.add_argument("name")
    q = an_mod(an.add_parser("find", help="which types and slots play a .cas (any part of its path)"))
    q.add_argument("cas")
    q = an.add_parser("slots", help="the animation slot words the engine knows")
    q.add_argument("query", nargs="?", default="")
    q.add_argument("--game", choices=["m2ex", "rex"], default="m2ex")
    q.add_argument("--kind", choices=["battle", "engine"], default="battle")
    q = save_arg2(an.add_parser("names", help="refresh the slot words from an engine checkout"))
    q.add_argument("--engine-source")
    q = an.add_parser("cas", help="a .cas clip: keys, length, bones, whether it loops, problems")
    q.add_argument("path")
    q.add_argument("--bones", action="store_true")
    q.add_argument("--engine", choices=["m2ex", "rex", "original"], default="m2ex")
    q = an.add_parser("pose", help="every bone's place at a frame (for a preview)")
    q.add_argument("path")
    q.add_argument("--frame", type=float, default=0)
    q = an.add_parser("compare", help="whether two clips can share a skeleton")
    q.add_argument("a")
    q.add_argument("b")
    q = save_arg2(an.add_parser("cas-edit", help="change a clip: speed, duration, resample, trim, reverse, "
                                                 "make_odd, close_loop, scale, travel, normalise, times, graft, join"))
    q.add_argument("path")
    q.add_argument("ops", help='JSON or @file: [{"op": "speed", "factor": 1.2}, {"op": "make_odd"}]')
    q.add_argument("--out", help="write to another file (default: over the clip)")
    q.add_argument("--root", help="the folder the save plan works in (default: the mod folder above data/)")
    q = save_arg2(an_mod(an.add_parser("edit", help="edit descr_skeleton.txt / descr_skeleton_ex.txt / "
                                                    "descr_engine_skeleton.txt a line at a time")))
    q.add_argument("ops", help="JSON or @file: a list of operations (see docs/ANIMATION.md)")
    q.add_argument("--file", default="descr_skeleton.txt",
                   choices=["descr_skeleton.txt", "descr_skeleton_ex.txt", "descr_engine_skeleton.txt"])
    q = save_arg2(an_mod(an.add_parser("fix-options", help="put anim options in the order the engine reads them")))
    q.add_argument("--file", default="descr_skeleton.txt", choices=["descr_skeleton.txt", "descr_skeleton_ex.txt"])
    q = an.add_parser("pack", help="list a pack: pack.idx, skeletons.idx or the animations folder")
    q.add_argument("path")
    q.add_argument("--game", choices=["m2ex", "rex"], default="m2ex")
    q.add_argument("--match", default="")
    q.add_argument("--limit", type=int, default=500)
    q = an.add_parser("pack-skeleton", help="one packed skeleton type: bones and the clip in each slot")
    q.add_argument("path", help="skeletons.idx (or the animations folder)")
    q.add_argument("name")
    q = save_arg2(an.add_parser("unpack", help="packed clips back to .cas, and the skeletons pack as "
                                               "descr_skeleton lines"))
    q.add_argument("folder", help="the animations folder with pack.* and skeletons.*")
    q.add_argument("dest", help="the folder to write into (data/animations/... under it)")
    q.add_argument("--match", default="")
    q.add_argument("--no-descr", action="store_true")
    q.add_argument("--limit", type=int, default=0)
    q = save_arg2(an_mod(an.add_parser("pack-build", help="write the mod's own pack.idx/.dat from its loose .cas")))
    q.add_argument("--match", default="")
    q.add_argument("--include-base", action="store_true", help="pack the base game's loose .cas too")
    q = save_arg2(an.add_parser("script", help="M2EX: Squirrel registering new clips (animations.register)"))
    q.add_argument("definitions", help="JSON or @file: a list of definitions")
    q.add_argument("--mod")
    q.add_argument("--file", default="data/script/twex_animations.nut")
    q = an_mod(an.add_parser("models", help="battle models and their .mesh files, for a skeleton type or a name"))
    q.add_argument("--skeleton", default="")
    q.add_argument("--model", default="")
    q = an.add_parser("model", help="a battle model (.mesh): vertices, groups, bone map, problems")
    q.add_argument("path")
    q.add_argument("--clip", help="a clip of its skeleton, to check the bone map against")
    q = an.add_parser("model-pose", help="a battle model posed by a clip at a frame")
    q.add_argument("mesh")
    q.add_argument("clip")
    q.add_argument("--frame", type=float, default=0)
    q.add_argument("--mod", help="the mod, to skin against its skeleton type's bind pose")
    q.add_argument("--skeleton", default="", help="the skeleton type (with --mod)")
    q.add_argument("--base-data")
    q.add_argument("--game", choices=["m2ex", "rex"])
    q = an_mod(an.add_parser("strat", help="campaign map characters: strat models, skeletons, map slots"))
    q.add_argument("--query", default="")
    q = an_mod(an.add_parser("strat-model", help="one strat model: its map slots, model files and geometry"))
    q.add_argument("name")
    q = save_arg2(an_mod(an.add_parser("skelpack-build", help="UNTESTED: write the mod's skeletons.idx/.dat "
                                                              "from descr_skeleton.txt and the clips")))
    q.add_argument("--only", nargs="*", help="just these types")
    q = an_mod(an.add_parser("skelpack-verify", help="compare TWEX's skeletons.dat writer with a real pack, "
                                                     "type by type"))
    q.add_argument("--only", nargs="*")
    q.add_argument("--limit", type=int, default=20, help="differences listed per type")
    q = an.add_parser("skelpack-read", help="every field of one type in a skeletons pack, tables included")
    q.add_argument("path", help="skeletons.idx (or the animations folder)")
    q.add_argument("name")
    q = save_arg2(an.add_parser("blender-export", help="a clip as .twexanim.json for the TWEX Blender add-on"))
    q.add_argument("clip")
    q.add_argument("--out")
    q.add_argument("--model", help="a battle model (.mesh) to watch in Blender")
    q = save_arg2(an.add_parser("blender-import", help="a clip back from Blender into a .cas"))
    q.add_argument("file", help="the .twexanim.json the add-on exported")
    q.add_argument("dest", help="the .cas to write (the original keeps everything but the keys)")
    q.add_argument("--template", help="the original .cas, when dest is a new file")
    q = save_arg2(an.add_parser("blender-addon", help="write the TWEX Blender add-on zip into a folder"))
    q.add_argument("dest")

    q = ex.add_parser("api-events", help="the event names scripts can handle")
    q.add_argument("--game", choices=["m2ex", "rex"], default="m2ex")
    q.add_argument("--lang", choices=["squirrel", "lua"], default="squirrel")
    q.add_argument("--match", default="")
    q.add_argument("--engine-source")
    q = ex_mod(ex.add_parser("script-check", help="the mod's .nut and .lua scripts against the current API"))
    q.add_argument("--limit", type=int, default=100)
    q = ex_mod(ex.add_parser("eop", help="an EOP (M2TWEOP) mod on M2EX or REX: its Lua against the engine's EOP "
                                         "layer, launcher settings, EOP units"))
    q.add_argument("--limit", type=int, default=200)
    q = save_arg2(ex.add_parser("eop-convert", help="a draft Squirrel module from an EOP Lua script, for one engine"))
    q.add_argument("src", help="a .lua file, or an EOP mod folder (its eopData/eopScripts)")
    q.add_argument("--game", choices=["m2ex", "rex"], default="m2ex")
    q.add_argument("--out", help="write the .nut here (one script)")
    q.add_argument("--mod", help="plan it into this mod as script/modules/eop_<name>.nut")
    q.add_argument("--engine-source")
    q = ex.add_parser("facts", help="campaign-script events, conditions and commands per engine, from the engine "
                                    "source, with the builds that lack each")
    q.add_argument("query", nargs="?", default="")
    q.add_argument("--game", choices=["m2ex", "rex"], default="")
    q.add_argument("--kind", choices=["events", "conditions", "commands"], default="")
    q.add_argument("--limit", type=int, default=60)
    q.add_argument("--engine-source")
    q = ex.add_parser("builds", help="the engine builds TWEX compared, and what one of them lacks")
    q.add_argument("build", nargs="?", default="")
    q.add_argument("--limit", type=int, default=40)
    q = save_arg2(ex.add_parser("facts-scan", help="read the engine facts (and the known builds, with git) from "
                                                   "an engine checkout"))
    q.add_argument("--engine-source", required=True)
    q.add_argument("--no-builds", action="store_true")
    q = ex_mod(ex.add_parser("build-check", help="what a mod uses that one engine build doesn't know"), True)
    q.add_argument("--build", default="", help="a build commit; default: the exe in --game-folder or the base data")
    q.add_argument("--game-folder", default="")
    q = ex.add_parser("limits", help="the engine's real limits per game (army size, record tables, factions ...)")
    q.add_argument("query", nargs="?", default="")
    q.add_argument("--game", choices=["m2ex", "rex"], default="")
    from . import cli_more                    # 1.1.0: sound, texture, lang, battles, saves, release, cfg, ...
    cli_more.add_parsers(sub, mod_args, save_arg2)
    from .campaign import cli as campaign_cli  # family trees, campaign rules, data forms, settlements in bulk
    campaign_cli.add_parsers(sub, mod_args, save_arg2)
    return p


def _run(a):
    """(result, text renderer or None, exit code)."""
    if a.cmd == "about":
        return about(), _text_about, 0
    if a.cmd == "games":
        return actions.games(), None, 0
    if a.cmd == "detect":
        return {"mod": a.mod, **_mod(a).detect_game(a.campaign)}, None, 0
    if a.cmd == "campaign":
        return campaign_summary(_mod(a), a.campaign, a.game), _text_campaign, 0
    if a.cmd == "check":
        out = actions.check(a.mod, a.base_data, a.campaign, a.game, a.only, a.limit, a.baseline)
        return out, _text_check, 0 if (out.get("baseline") or out)["ok"] else 1
    if a.cmd == "fix":
        if a.list or not a.codes:
            return actions.list_fixes(), None, 0
        return actions.fix(a.mod, a.codes, a.base_data, a.campaign, a.game, a.save), _text_plan, 0
    if a.cmd == "triage":
        out = actions.triage(a.mod, a.base_data, a.campaign, a.game, a.log, a.baseline)
        return out, _text_triage, 0 if (out["check"].get("baseline") or out["check"])["ok"] else 1
    if a.cmd == "last-good":
        return actions.last_good(a.mod, a.take), None, 0
    if a.cmd == "mod-diff":
        return actions.mod_diff(a.old, a.new, a.base_data, a.campaign, a.limit), _text_mod_diff, 0
    if a.cmd == "play":
        return actions.play(a.mod, a.base_data, a.game, a.start, watch=not a.no_crash_file), None, 0
    if a.cmd == "game-watch":
        out = actions.game_watch(a.mod, a.base_data, a.game)
        return out, None, 1 if out["failed"] else 0
    if a.cmd == "log":
        return actions.log_report(a.log, a.mod, a.game, a.worst, a.limit), _text_log, 0
    if a.cmd == "archive":
        if a.archive_cmd == "list":
            return actions.archive_list(a.archive, a.match, a.limit), None, 0
        if a.archive_cmd == "build":
            return actions.archive_build(a.folder, a.out, a.format, a.prefix, a.match, a.save,
                                         not a.store), _text_plan, 0
        if a.archive_cmd == "strings-build":
            return actions.strings_build(a.file, a.out, a.style, a.game, a.save), _text_plan, 0
        if a.archive_cmd == "strings":
            out = actions.strings_bin(a.file, a.out, a.save)
            return out, (_text_plan if "plan" in out else None), 0
        out = actions.archive_extract(a.archives, a.dest, a.match, a.save)
        return out, None, 1 if out["failed"] else 0
    if a.cmd == "test-load":
        cases = [c.strip() for c in a.case.split(",") if c.strip()]
        out = actions.load_test(a.game_dir, a.game, cases, a.mod, a.campaign, a.battle,
                                a.runner.split() if a.runner else None, a.timeout, a.out, a.run)
        return out, None, 1 if out.get("failed") else 0
    if a.cmd == "features":
        return actions.feature_scan(a.mod, a.catalog, a.used), None, 0
    if a.cmd == "testpack":
        c = a.testpack_cmd
        if c == "new":
            tests = _load_json(a.tests, "--tests")
            return actions.testpack_new(a.folder, a.id, a.engine, a.install, _csv(a.features), tests,
                                        a.target_hint, a.save), _text_plan, 0
        if c == "kit":
            return actions.testpack_kit(a.folder, a.base_data, a.only, a.game, a.save), None, 0
        if c == "check":
            out = actions.testpack_check(a.pack)
            return out, None, 0 if out["ok"] else 1
        if c == "list":
            return actions.testpack_list(a.folder, a.game_dir, a.matrix), None, 0
        if c == "install":
            return actions.testpack_install(a.pack, a.dest, a.save), _text_plan, 0
        out = actions.testpack_report(a.pack, a.game_dir, a.result, _load_json(a.results, "--results"), a.notes)
        return out, (lambda o: o["text"]), 0
    if a.cmd == "ui":
        c = a.ui_cmd
        if c == "sprites":
            out = actions.ui_sprites(a.file)
            return out, None, 1 if out["problems"] else 0
        if c == "sd-to-xml":
            return actions.ui_sd_to_xml(a.file, a.out, a.root, a.save), _text_plan, 0
        if c == "layout":
            out = actions.ui_layout(a.file)
            return out, None, 1 if out["problems"] else 0
        edits = _load_json(a.edits, "edits")
        edits = [edits] if isinstance(edits, dict) else edits
        if not isinstance(edits, list) or not edits:
            raise ValueError("edits: give a JSON object, or a list of them")
        if c == "set-sprites":
            return actions.ui_edit_sprites(a.file, edits, a.root, a.save), _text_plan, 0
        return actions.ui_edit_layout(a.file, edits, a.root, a.save), _text_plan, 0
    if a.cmd == "agents":
        if a.agents_cmd == "list":
            return actions.agents_list(), None, 0
        if a.agents_cmd == "plugin":
            return actions.agents_plugin(a.folder, a.save), _text_plan, 0
        names = [n.strip() for n in a.only.split(",") if n.strip()] if a.only else None
        return actions.agents_install(a.project, names, a.save), _text_plan, 0
    if a.cmd == "port-report":
        return actions.port_report(a.mod, a.to, a.base_data, a.campaign, a.game, a.engine_source, a.limit), None, 0
    if a.cmd == "history":
        return actions.history(a.folder), _text_history, 0
    if a.cmd == "stats":
        return actions.stats(a.days, a.mod, a.limit), _text_stats, 0
    if a.cmd == "undo":
        return actions.undo(a.folder, a.entry, a.despite_conflicts), None, 0
    if a.cmd == "copy":
        return actions.copy_mod(a.mod, a.dest), None, 0
    if a.cmd == "new":
        return actions.new_mod(a.parent, a.name, a.game, a.base_data, a.from_campaign, a.script, a.script_kind,
                               a.save), _text_plan, 0
    if a.cmd == "strat":
        if a.strat_cmd == "ops":
            return actions.strat_ops(), None, 0
        ops = _load_json(a.ops, "ops")
        ops = [ops] if isinstance(ops, dict) else ops
        if not isinstance(ops, list) or not ops:
            raise ValueError("ops: give a JSON object, or a list of them")
        return actions.strat_edit(a.mod, ops, a.base_data, a.campaign, a.game, a.adopt, a.save), _text_plan, 0
    if a.cmd == "script":
        c = a.script_cmd
        if c in ("events", "conditions", "commands"):
            return actions.script_vocab(c, a.game, a.query, a.category, a.limit), _text_items, 0
        if c == "compare":
            return actions.script_compare(a.kind), None, 0
        if c == "api-diff":
            return actions.script_api_diff(a.a, a.b, a.engine_source, a.limit), None, 0
        if c == "api":
            out = actions.script_api_search(a.query, a.owner, a.game or "", a.kind, a.limit, a.api_file,
                                            a.engine_source)
            return out, (_text_items if "items" in out else None), 0
        if c == "profiles":
            from .script import convert
            return {"profiles": convert.profiles()}, None, 0
        if c == "convert":
            if a.mod and a.out:
                raise ValueError("give --out or --mod, not both")
            out = actions.script_convert_file(a.src, a.source_profile, a.target_profile, a.game, a.out, a.mod,
                                              a.edb, a.resources, a.optimize, a.save, a.writer)
            return out, (_text_plan if "plan" in out else None), 0
        if c == "new":
            return actions.script_new(a.mod, a.name, a.kind, a.game, a.save), _text_plan, 0
        if c == "check":
            out = actions.script_check(a.mod, a.game, a.api_file)
            return out, None, 1 if out["findings"] else 0
        if c == "templates":
            return actions.script_templates(a.query, a.game), None, 0
        if c == "template":
            return actions.script_template(a.name, a.source, a.game), None, 0
        if c == "template-add":
            filled = {}
            for x in a.set:
                name, colon, rest = x.partition(":")
                if not colon or "=" not in rest:
                    raise ValueError(f"{x!r}: write TEMPLATE:SETTING=VALUE")
                filled.setdefault(name, {}).update([rest.split("=", 1)])
            return actions.script_template_add(a.folder, _csv(a.names), a.with_optional, a.save, a.game, filled), _text_plan, 0
        if c == "settings":
            if any("=" not in x for x in a.set):
                raise ValueError("write --set SETTING=VALUE")
            return actions.script_settings(a.folder, a.name, dict(x.split("=", 1) for x in a.set), a.save, a.game), None, 0
        if c == "lint":
            out = actions.script_lint(a.path, _csv(a.only) if a.only else None, a.strict, a.limit)
            return out, None, 0 if out["ok"] else 1
    if a.cmd == "engine":
        c = a.engine_cmd
        if c == "doctor":
            return actions.engine_doctor(), None, 0
        if c == "source":
            out = actions.engine_source_check(a.source)
            return out, None, 0 if out["ok"] else 1
        if c == "plan":
            return actions.engine_plan(a.source, a.game, a.config, a.package, a.steam, a.first_time,
                                       a.method), None, 0
        if c == "build":
            out = actions.engine_build(a.source, a.game, a.config, a.package, a.steam, a.first_time, a.method,
                                       a.run, a.log)
            return out, None, 0 if (out.get("result") or {}).get("ok", True) else 1
        if c == "status":
            return actions.engine_status(a.game_dir, a.matrix), None, 0
        if c == "install":
            return actions.engine_install(a.package, a.game_dir, a.data, a.save), _text_plan, 0
        if c == "mod-catalog":
            return actions.engine_mod_catalog(a.kind, a.port, a.search, a.context, a.limit), _text_items, 0
        if c == "mod-validate":
            out = actions.engine_mod_validate(_draft_arg(a.draft), a.port, a.format)
            return out, None, 0 if out["ok"] else 2
        if c == "mod-render":
            out = actions.engine_mod_render(_draft_arg(a.draft), a.format, a.port)
            return out, (lambda o: o.get("content") or "\n".join(o.get("errors", []))), 0 if out["ok"] else 2
        if c == "mod-apply":
            out = actions.engine_mod_apply(_draft_arg(a.draft), a.mod, a.format, a.port, a.campaign, a.save)
            return out, (_text_plan if "plan" in out else None), 0 if out.get("ok", True) else 2
        if c == "edit-data":
            return actions.engine_mod_edit_data(a.mod, _draft_arg(a.patch), a.campaign, a.save), _text_plan, 0
        if c == "trigger-add":
            out = actions.engine_mod_trigger(_draft_arg(a.draft), a.mod, a.port, a.allow_unknown_events,
                                             a.allow_unknown_conditions, a.save)
            return out, (_text_plan if "plan" in out else None), 0 if out.get("ok", True) else 2
        if c == "add":
            out = actions.engine_mod_add(a.kind, _draft_arg(a.draft), a.repo, a.branch, a.ports, a.remote_only,
                                         a.source_url, a.save)
            return out, None, 0 if out["ok"] else 2
        if c == "branches":
            return actions.engine_branches(a.repo), None, 0
        if c == "branch-repo":
            out = actions.engine_branch_repo(a.repo, a.source, a.run)
            return out, None, 0 if out.get("ok", True) else 1
        if c == "branch-new":
            out = actions.engine_branch_new(a.repo, a.name, a.start, a.run)
            return out, None, 0 if out.get("ok", True) else 1
        if c == "branch-checkout":
            out = actions.engine_branch_checkout(a.repo, a.branch, a.dest, a.run)
            return out, None, 0 if out.get("ok", True) else 1
        if c == "remote-build":
            out = actions.engine_remote_build(a.source, a.host, a.branch, a.config, a.game, a.remote_dir, a.out,
                                              a.port, a.method, a.run)
            return out, None, 0 if out.get("ok", True) else 1
        if c == "vm-check":
            return actions.engine_vm_check(), None, 0
    if a.cmd == "sim":
        if a.sim_cmd == "config":
            return SimConfig().to_dict(), None, 0
        if a.sim_cmd == "diff":
            return actions.sim_diff(a.mod, a.against, _load_json(a.overrides, "--overrides"), a.base_data, a.campaign,
                                    a.game, a.turns, a.runs, a.seed, _with_parts(_load_json(a.config, "--config"), a), a.adjacency,
                                    _load_json(a.links, "--links")), _text_diff, 0
        if a.sim_cmd == "baseline-compare":
            from .sim import baseline as bl
            ra, rb = (json.loads(Path(x).read_text(encoding="utf-8")) for x in (a.a, a.b))
            return bl.compare(ra, rb, a.key, a.top), None, 0
        mod = _mod(a)
        if a.out and Path(a.out).resolve().is_relative_to(mod.root.resolve()):
            raise ValueError("--out is inside the mod folder: write results somewhere else")
        if a.sim_cmd == "baseline":
            from .sim import baseline as bl
            cfg = _with_parts(_load_json(a.config, "--config"), a)
            out = bl.baseline(mod, runs=a.runs, turns=a.turns, seed=a.seed, campaign=a.campaign, game=a.game,
                              cfg=SimConfig.from_dict(cfg) if cfg else None,
                              overrides=_load_json(a.overrides, "--overrides"),
                              checkpoints=[int(x) for x in _csv(a.checkpoints) or []], jobs=a.jobs,
                              label=a.label, keep_runs=a.keep_runs)
            if a.out:
                Path(a.out).write_text(json.dumps(out, indent=1), encoding="utf-8")
            if a.sheet:
                if Path(a.sheet).resolve().is_relative_to(mod.root.resolve()):
                    raise ValueError("--sheet is inside the mod folder: write it somewhere else")
                Path(a.sheet).write_text(bl.sheet_csv(out), encoding="utf-8")
            return out, None, 0
        if a.sim_cmd == "run":
            out, text = simulate(mod, events=not a.no_events, timeline=a.timeline, **_sim_args(a)), _text_run
        else:
            out, text = run_batch(mod, runs=a.runs, **_sim_args(a)), _text_batch
        if a.out:
            Path(a.out).write_text(json.dumps(out, indent=1), encoding="utf-8")
        return out, text, 0
    if a.cmd == "ai":
        return _run_ai(a), None, 0
    if a.cmd == "ex":
        return _run_ex(a), None, 0
    if a.cmd == "anim":
        return _run_anim(a), None, 0
    from . import cli_more
    if a.cmd in cli_more.GROUPS:
        return cli_more.run(a), None, 0
    from .campaign import cli as campaign_cli
    if a.cmd in campaign_cli.GROUPS:
        return campaign_cli.run(a), None, 0
    raise ValueError(f"unknown command {a.cmd}")


def _draft_arg(v):
    """A JSON draft: a file path, @file, or the JSON itself."""
    if v.lstrip().startswith(("{", "[")) or v.startswith("@"):
        return _load_json(v, "draft")
    return _load_json("@" + v, "draft")


def _csv(v):
    return [x.strip() for x in v.split(",") if x.strip()] if v else None


def _run_ex(a):
    c = a.ex_cmd
    es = getattr(a, "engine_source", None)
    ms = dict(base_data=getattr(a, "base_data", None), game=getattr(a, "game", None), engine_source=es)
    if c == "catalogue":
        return actions.ex_catalogue(es, a.save)
    if c == "switches":
        return actions.ex_switches(a.mod, a.file, group=a.group, set_only=a.set_only, match=a.match, **ms)
    if c == "switch-set":
        return actions.ex_switch_set(a.mod, _load_json(a.values, "values"), a.file, force=a.force, remove=a.remove,
                                     do_save=a.save, **ms)
    if c == "switch-new":
        return actions.ex_switch_new(a.mod, a.file, do_save=a.save, **ms)
    if c == "units":
        return actions.ex_units(a.mod, unit=a.unit, feature=a.feature, limit=a.limit, **ms)
    if c == "units-edit":
        ops = _load_json(a.ops, "ops")
        return actions.ex_units_edit(a.mod, [ops] if isinstance(ops, dict) else ops, force=a.force, do_save=a.save,
                                     **ms)
    ms2 = dict(base_data=getattr(a, "base_data", None), game=getattr(a, "game", None))
    if c == "senate":
        return actions.ex_senate(a.mod, campaign=a.campaign, **ms2)
    if c == "senate-edit":
        ops = _load_json(a.ops, "ops")
        return actions.ex_senate_edit(a.mod, [ops] if isinstance(ops, dict) else ops, campaign=a.campaign,
                                      do_save=a.save, **ms2)
    if c == "counters":
        return actions.ex_counters(a.mod, campaign=a.campaign, match=a.match, limit=a.limit, **ms2)
    if c == "pools":
        return actions.ex_pools(a.mod, unit=a.unit, limit=a.limit, **ms)
    if c == "api-sync":
        return actions.ex_api_sync(a.engine_source, a.save)
    if c == "api":
        return actions.ex_api(a.query, a.game, a.lang, a.limit, es)
    if c == "api-events":
        return actions.ex_api_events(a.game, a.lang, a.match, es)
    if c == "script-check":
        return actions.ex_script_check(a.mod, limit=a.limit, **ms)
    if c == "eop":
        return actions.ex_eop(a.mod, limit=a.limit, **ms)
    if c == "eop-convert":
        return actions.ex_eop_convert(a.src, a.game, a.out, a.mod, es, a.save)
    if c == "facts":
        return actions.ex_facts(a.query, a.game, a.kind, a.limit, es)
    if c == "builds":
        return actions.ex_builds(a.build, a.limit)
    if c == "facts-scan":
        return actions.ex_facts_scan(a.engine_source, not a.no_builds, a.save)
    if c == "build-check":
        return actions.ex_build_check(a.mod, a.base_data, a.game, a.build, a.game_folder, a.campaign)
    if c == "limits":
        return actions.ex_limits(a.query, a.game)
    raise ValueError(f"unknown ex command {c}")


def _run_anim(a):
    c = a.anim_cmd
    ms = dict(base_data=getattr(a, "base_data", None), game=getattr(a, "game", None))

    def ops(v):
        o = _load_json(v, "ops")
        return [o] if isinstance(o, dict) else o
    if c == "overview":
        return actions.anim_overview(a.mod, **ms)
    if c == "types":
        return actions.anim_types(a.mod, a.query, **ms)
    if c == "type":
        return actions.anim_type(a.mod, a.name, **ms)
    if c == "find":
        return actions.anim_find(a.mod, a.cas, **ms)
    if c == "slots":
        return actions.anim_slots(a.game, a.query, a.kind)
    if c == "names":
        return actions.anim_names(a.engine_source, a.save)
    if c == "cas":
        return actions.anim_cas_info(a.path, a.engine, a.bones)
    if c == "pose":
        return actions.anim_cas_pose(a.path, a.frame)
    if c == "compare":
        return actions.anim_cas_compare(a.a, a.b)
    if c == "cas-edit":
        return actions.anim_cas_edit(a.path, ops(a.ops), a.out, a.root, a.save)
    if c == "edit":
        return actions.anim_skeleton_edit(a.mod, ops(a.ops), a.file, do_save=a.save, **ms)
    if c == "fix-options":
        return actions.anim_skeleton_edit(a.mod, [{"op": "fix_options"}], a.file, do_save=a.save, **ms)
    if c == "pack":
        return actions.anim_pack_list(a.path, a.game, a.match, a.limit)
    if c == "pack-skeleton":
        p = Path(a.path)
        return actions.anim_pack_skeleton(p / "skeletons.idx" if p.is_dir() else p, a.name)
    if c == "unpack":
        return actions.anim_pack_unpack(a.folder, a.dest, a.match, not a.no_descr, a.limit, a.save)
    if c == "pack-build":
        return actions.anim_pack_build(a.mod, match=a.match, only_own=not a.include_base, do_save=a.save, **ms)
    if c == "script":
        d = _load_json(a.definitions, "definitions")
        return actions.anim_script([d] if isinstance(d, dict) else d, a.mod, a.file, a.save)
    if c == "models":
        return actions.anim_models(a.mod, a.skeleton, a.model, **ms)
    if c == "model":
        return actions.anim_model_info(a.path, a.clip)
    if c == "model-pose":
        return actions.anim_model_pose(a.mesh, a.clip, a.frame, a.mod, a.skeleton, **ms)
    if c == "strat":
        return actions.anim_strat(a.mod, a.query, **ms)
    if c == "strat-model":
        return actions.anim_strat_model(a.mod, a.name, **ms)
    if c == "skelpack-build":
        return actions.anim_skelpack_build(a.mod, a.only, do_save=a.save, **ms)
    if c == "skelpack-verify":
        return actions.anim_skelpack_verify(a.mod, a.only, limit=a.limit, **ms)
    if c == "skelpack-read":
        p = Path(a.path)
        return actions.anim_skelpack_read(p / "skeletons.idx" if p.is_dir() else p, a.name)
    if c == "blender-export":
        return actions.anim_blender_export(a.clip, a.out, a.model, a.save)
    if c == "blender-import":
        return actions.anim_blender_import(a.file, a.dest, a.template, a.save)
    if c == "blender-addon":
        return actions.anim_blender_addon(a.dest, a.save)
    raise ValueError(f"unknown anim command {c}")


def _run_ai(a):
    c = a.ai_cmd
    ms = dict(base_data=getattr(a, "base_data", None), game=getattr(a, "game", None))
    es = getattr(a, "engine_source", None)
    if c == "presets":
        return actions.ai_cai_presets()
    if c == "bai-settings":
        return actions.ai_bai_settings(a.engine_source, a.match)
    if c == "overview":
        return actions.ai_overview(a.mod, campaign=a.campaign, engine_source=es, **ms)
    if c == "label":
        return actions.ai_cai_label(a.mod, a.label, engine_source=es, **ms)
    if c in ("explain", "survey"):
        args = dict(preset=a.preset, knobs=_load_json(a.knobs, "--knobs"), profile=a.profile, engine_source=es, **ms)
        if c == "explain":
            return actions.ai_cai_explain(a.mod, a.label, _load_json(a.situation, "--situation"),
                                          asked_to_attack=a.asked_to_attack, **args)
        return actions.ai_cai_survey(a.mod, a.label, fixed=_load_json(a.fixed, "--fixed"), **args)
    if c == "compare":
        return actions.ai_cai_compare(a.mod, _load_json(a.a, "--a"), _load_json(a.b, "--b"),
                                      fixed=_load_json(a.fixed, "--fixed"), engine_source=es, **ms)
    if c == "new":
        return actions.ai_cai_new(a.mod, a.preset, do_save=a.save, **ms)
    if c == "globals":
        return actions.ai_cai_globals(a.mod, _load_json(a.values, "values"), engine_source=es, do_save=a.save, **ms)
    if c == "edit":
        ops = _load_json(a.ops, "ops")
        return actions.ai_cai_edit(a.mod, a.label, [ops] if isinstance(ops, dict) else ops, engine_source=es,
                                   do_save=a.save, **ms)
    if c == "build":
        return actions.ai_cai_build(a.mod, a.name, a.preset, _load_json(a.knobs, "--knobs"), _csv(a.factions),
                                    not a.no_personas, a.replace, _load_json(a.rules, "--rules"),
                                    campaign=a.campaign, engine_source=es, do_save=a.save, **ms)
    if c == "assign":
        return actions.ai_assign(a.mod, _csv(a.factions), a.label, _load_json(a.personas, "--personas"), a.preset,
                                 campaign=a.campaign, engine_source=es, do_save=a.save, **ms)
    if c == "copy":
        return actions.ai_cai_copy(a.mod, a.label, a.new_name, engine_source=es, do_save=a.save, **ms)
    if c == "remove":
        return actions.ai_cai_remove(a.mod, a.label, engine_source=es, do_save=a.save, **ms)
    if c == "import-retail":
        return actions.ai_cai_import_retail(a.mod, do_save=a.save, **ms)
    if c == "profile-export":
        return actions.ai_profile_export(a.mod, a.label, a.out, a.notes, a.personas_of, None, a.with_globals,
                                         campaign=a.campaign, engine_source=es, do_save=a.save, **ms)
    if c == "profile-import":
        return actions.ai_profile_import(a.mod, a.profile, a.as_name, _load_json(a.remap, "--remap"), a.drop_unknown,
                                         _csv(a.assign), not a.no_personas, a.apply_globals, a.replace,
                                         campaign=a.campaign, engine_source=es, do_save=a.save, **ms)
    if c == "bai":
        return actions.ai_bai_show(a.mod, changed_only=a.changed_only, match=a.match, engine_source=es, **ms)
    if c == "bai-set":
        return actions.ai_bai_set(a.mod, _load_json(a.values, "--values"), a.preset, _load_json(a.knobs, "--knobs"),
                                  a.fill_difficulties, a.allow_unread, engine_source=es, do_save=a.save, **ms)
    if c == "bai-profile-export":
        return actions.ai_bai_profile_export(a.mod, a.out, a.notes, not a.all, a.with_formations, engine_source=es,
                                             do_save=a.save, **ms)
    if c == "bai-profile-apply":
        return actions.ai_bai_profile_apply(a.mod, a.profile, not a.no_formations, engine_source=es, do_save=a.save,
                                            **ms)
    if c == "formations":
        return actions.ai_formations(a.mod, faction=a.faction, **ms)
    if c == "formations-edit":
        ops = _load_json(a.ops, "ops")
        return actions.ai_formations_edit(a.mod, [ops] if isinstance(ops, dict) else ops, do_save=a.save, **ms)
    if c == "descr-ex":
        return actions.ai_descr_ex(a.mod, **ms)
    raise ValueError(f"unknown ai command {c}")


def _run_name(a) -> str:
    """The command as the run log names it: its words joined ("script_lint"), as the MCP tool is named."""
    words = [a.cmd] + [str(v) for k, v in vars(a).items() if k.endswith("_cmd") and v]
    return "_".join(words).replace("-", "_")


def _recorded_run(a):
    if a.cmd == "stats":                        # looking at the log is no run worth counting
        return _run(a)
    with runlog.recorded("cli", _run_name(a), getattr(a, "mod", None)) as run:
        got = _run(a)
        run.result(got[0], got[2])
        return got


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    a = parser.parse_args(argv)
    try:
        if a.cmd == "mcp":
            from .mcp.server import serve
            return serve()
        if a.cmd == "gui":
            from .gui import main as gui_main
            return gui_main(a.mod)
        if a.cmd == "map":
            try:
                from .studio.cli import main as map_main
            except ImportError as e:
                print(json.dumps({"error": f"The map editor needs numpy and Pillow ({e}). Install them with "
                                           "pip install \"twex-studio[map]\" (TWEX.bat does it for you)."}),
                      file=sys.stderr)
                return 1
            with runlog.recorded("cli", "_".join(["map"] + a.args[:1]).replace("-", "_")) as run:
                code = map_main(a.args, text=a.text)
                run.result(None, code or 0)
                if code not in (0, 1, None):
                    run.fail("refused", f"exit code {code}")
                return code
        out, text, code = _recorded_run(a)
    except (ModError, SaveError, ArchiveError) as e:
        print(json.dumps({"error": str(e)}), file=sys.stderr)
        return 1
    except ValueError as e:
        print(json.dumps({"error": str(e)}), file=sys.stderr)
        return 2
    print((text or _text_generic)(out) if a.text else json.dumps(out, indent=1))
    return code


if __name__ == "__main__":
    sys.exit(main())
