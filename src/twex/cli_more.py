"""The command line for what 1.1.0 added: twex sound, texture, lang, battles,
saves, release, cfg, crash-dump, files and tools. Kept apart from cli.py, which
adds these parsers and hands their commands here.

Written for this project.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import actions

GROUPS = ("sound", "texture", "lang", "battles", "iwte", "saves", "release", "cfg", "crash-dump", "files", "tools")
GAMES = ["m2ex", "rex"]


def _json(v, what):
    if v is None:
        return None
    try:
        return json.loads(Path(v[1:]).read_text(encoding="utf-8") if v.startswith("@") else v)
    except (OSError, json.JSONDecodeError) as e:
        raise ValueError(f"{what}: {e}")


def add_parsers(sub, mod_args, save_arg2) -> None:
    def m(q):
        mod_args(q, False)
        return q

    # sounds -----------------------------------------------------------------------------------------
    sd = sub.add_parser("sound", help="sounds, music and voices: the events, the samples, the packs").add_subparsers(
        dest="sound_cmd", required=True)
    m(sd.add_parser("overview", help="which route the sound events come by, the files and packs read, samples "
                                     "missing"))
    q = m(sd.add_parser("events", help="sound events, with their samples and how many are missing"))
    q.add_argument("--query", default="")
    q.add_argument("--limit", type=int, default=200)
    q = m(sd.add_parser("event", help="one sound event: every sample and where it comes from"))
    q.add_argument("name")
    q = m(sd.add_parser("find", help="which events play a sample (any part of its path)"))
    q.add_argument("sample")
    m(sd.add_parser("voicelines", help="unit_campaign_voicelines.txt and the scripts' voice sets"))
    q = sd.add_parser("pack", help="list a sample pack (.idx) or every pack in a folder")
    q.add_argument("path")
    q.add_argument("--match", default="")
    q.add_argument("--limit", type=int, default=200)
    q = save_arg2(sd.add_parser("unpack", help="unpack samples from a pack into a folder"))
    q.add_argument("path")
    q.add_argument("dest")
    q.add_argument("--match", default="")
    q.add_argument("--limit", type=int, default=0)
    q = save_arg2(m(sd.add_parser("pack-build", help="build the mod's own Music, SFX or Voice pack from loose "
                                                    "samples")))
    q.add_argument("pack", choices=["Music", "SFX", "Voice"])
    q.add_argument("--source", help="a folder laid out as data/sounds/... (default: the mod)")
    q.add_argument("--match", default="")

    q = save_arg2(sd.add_parser("trim", help="cut a .wav or .mp3 to a part of itself; without times: how long it is"))
    q.add_argument("path")
    q.add_argument("--start", type=float, default=0, help="seconds")
    q.add_argument("--end", type=float, help="seconds; below 0 counts from the end")
    q.add_argument("--fade-in", type=float, default=0)
    q.add_argument("--fade-out", type=float, default=0)
    q.add_argument("--out", help="write here instead of over the sound (which is backed up)")
    q.add_argument("--root", help="the folder the plan writes under (default: the mod above data/)")

    # textures ---------------------------------------------------------------------------------------
    tx = sub.add_parser("texture", help=".texture files: read, convert to and from .dds, scan").add_subparsers(
        dest="texture_cmd", required=True)
    q = tx.add_parser("info", help="a .texture's header and picture, or a .dds/.tga's")
    q.add_argument("path")
    for name, hlp in (("to-texture", ".dds or .tga to .texture (a file or a folder)"),
                      ("to-dds", ".texture to the .dds or .tga inside (a file or a folder)")):
        q = save_arg2(tx.add_parser(name, help=hlp))
        q.add_argument("path")
        q.add_argument("--out", help="a folder to write into (default: beside each file)")
        q.add_argument("--root", help="the folder the plan writes under (default: the mod above data/)")
    q = save_arg2(tx.add_parser("change", help="resize, recolour or convert pictures (a file or a folder)"))
    q.add_argument("path")
    q.add_argument("--out", help="a file or a folder to write to (default: the picture itself, with a backup)")
    q.add_argument("--to", default="", choices=["", "texture", "dds", "tga", "png", "jpg"], help="the kind of file to make")
    q.add_argument("--width", type=int)
    q.add_argument("--height", type=int)
    q.add_argument("--scale", type=float, default=0, help="0.5 is half the size")
    q.add_argument("--fit", default="stretch", choices=["stretch", "crop", "pad"], help="when the shape changes")
    q.add_argument("--tint", default="", help="everything in one colour, such as #8A2B1C, by its lightness")
    q.add_argument("--strength", type=float, default=1, help="of the tint, 0 to 1")
    q.add_argument("--swap", default="", help='one colour for another: "#A01010 #1030A0"')
    q.add_argument("--near", type=float, default=40, help="how far from the first colour still counts, 0 to 441")
    q.add_argument("--hue", type=float, default=0, help="turn every colour by this many degrees")
    q.add_argument("--saturation", type=float, default=1)
    q.add_argument("--brightness", type=float, default=1)
    q.add_argument("--contrast", type=float, default=1)
    q.add_argument("--kind", default="auto", choices=["auto", "DXT1", "DXT3", "DXT5", "plain"], help="inside a .dds or .texture")
    q.add_argument("--match", default="", help="in a folder: only names with this in them")
    q.add_argument("--root", help="the folder the plan writes under (default: the mod above data/)")
    q = tx.add_parser("scan", help="every .texture and .dds under a folder, with the problems the engine has")
    q.add_argument("path")
    q.add_argument("--limit", type=int, default=300)

    # languages --------------------------------------------------------------------------------------
    lg = sub.add_parser("lang", help="the mod's other languages against English; translators' sheets").add_subparsers(
        dest="lang_cmd", required=True)
    m(lg.add_parser("overview", help="the languages the mod ships and how much of English each has"))
    q = m(lg.add_parser("compare", help="one language against English, file by file"))
    q.add_argument("language")
    q.add_argument("--file", default="")
    q.add_argument("--limit", type=int, default=100)
    q = save_arg2(m(lg.add_parser("export", help="a CSV sheet for translators: file, key, English, translation")))
    q.add_argument("language")
    q.add_argument("out")
    q.add_argument("--only-missing", action="store_true")
    q = save_arg2(m(lg.add_parser("import", help="read a filled-in sheet into data/text/<language>/")))
    q.add_argument("language")
    q.add_argument("sheet")

    # battles ----------------------------------------------------------------------------------------
    bt = sub.add_parser("battles", help="historical and custom battles; multiplayer battle categories"
                        ).add_subparsers(dest="battles_cmd", required=True)
    q = m(bt.add_parser("maps", help="Medieval II's settlement battle maps (.world): is each set of files complete?"))
    q.add_argument("--match", default="")
    q.add_argument("--all", action="store_true", help="the game's own too")
    q.add_argument("--limit", type=int, default=300)
    iw = sub.add_parser("iwte", help="battle maps with your own copy of IWTE (a separate program): see one, open one, bring it back"
                        ).add_subparsers(dest="iwte_cmd", required=True)
    q = iw.add_parser("status", help="where your IWTE is and whether TWEX can use it")
    q.add_argument("--exe", help="remember this IWTE .exe (or its folder); none forgets it")
    q = m(iw.add_parser("view", help="a .world as a picture"))
    q.add_argument("world", help="its path in data, such as settlements/.../x.world")
    q.add_argument("--out", help="the .png to write")
    for k, d in (("yaw", -35), ("pitch", 35), ("zoom", 1), ("seconds", 180)):
        q.add_argument("--" + k, type=float, default=d)
    q.add_argument("--width", type=int, default=1200)
    q.add_argument("--height", type=int, default=800)
    q = save_arg2(m(iw.add_parser("open", help="IWTE's own window with a copy of the set (with --save; else says what it would do)")))
    q.add_argument("world")
    iw.add_parser("works", help="the copies opened in IWTE and what changed in them")
    q = save_arg2(m(iw.add_parser("bring", help="bring what changed in IWTE into the mod")))
    q.add_argument("--folder", default="", help="which copy (default: this mod's newest)")
    m(bt.add_parser("list", help="the historical and custom battles (descr_battle.txt)"))
    m(bt.add_parser("categories", help="descr_custom_battle_categories.txt as the engine reads it"))
    q = save_arg2(m(bt.add_parser("categories-edit", help="change the custom battle categories with operations")))
    q.add_argument("ops", help="JSON or @file: a list of operations")

    # saves ------------------------------------------------------------------------------------------
    sv = sub.add_parser("saves", help="savegames: a save's header; and with your own copy of Med2 Save Parser what is in it, two "
                                             "compared, an edited copy").add_subparsers(dest="saves_cmd",
                                                                                           required=True)
    q = sv.add_parser("info", help="one save's header: mod, campaign, written fully, loads in this build")
    q.add_argument("path")
    q = sv.add_parser("list", help="every save under a folder, by mod and campaign")
    q.add_argument("folder")
    q.add_argument("--mod", default="")
    q.add_argument("--limit", type=int, default=200)
    q = sv.add_parser("tool", help="where your Med2 Save Parser (m2sav, by Myarta / Grommit; a separate program) is")
    q.add_argument("--folder", help="remember this folder; none forgets it")
    from .savetool import EDITS, VIEWS
    q = sv.add_parser("show", help="what is inside a Medieval II or M2EX save")
    q.add_argument("path")
    q.add_argument("what", nargs="?", default="overview", choices=VIEWS)
    q.add_argument("--faction", default="")
    q.add_argument("--match", default="", help="only rows with this in them")
    q.add_argument("--notes", action="store_true", help="with problems: the small ones too")
    q.add_argument("--mod", help="the mod's folder, if the save isn't in its saves folder")
    q.add_argument("--limit", type=int, default=300)
    q = sv.add_parser("compare", help="what happened between two saves of one campaign")
    q.add_argument("old")
    q.add_argument("new")
    q.add_argument("--faction", default="", help="whose traits, buildings and governors (default: the player's)")
    q.add_argument("--all", action="store_true", help="every faction's")
    q.add_argument("--mod")
    q = save_arg2(sv.add_parser("edit", help="an edited copy of a save, compared with the old one first"))
    q.add_argument("path")
    q.add_argument("out", help="the new save: a new file, not in a saves folder")
    q.add_argument("--edit", action="append", default=[], help="such as \"set-treasury england 50000\"; again for more. "
                   + "; ".join(f"{k} {v}" for k, v in EDITS.items()))
    q.add_argument("--list", dest="edit_list", help="a text file with one edit on each line")
    q.add_argument("--mod")
    q = sv.add_parser("antitraits", help="trait definitions that run into the AntiTraits faults")
    q.add_argument("mod")
    q = sv.add_parser("viewer", help="open your Med2 Save Parser's own window (needs .NET 10)")
    q.add_argument("path", nargs="?")

    # releases ---------------------------------------------------------------------------------------
    rl = sub.add_parser("release", help="manifests, what changed, hotfixes, release zips, the new-campaign rule"
                        ).add_subparsers(dest="release_cmd", required=True)
    q = save_arg2(rl.add_parser("manifest", help="every release file with its size and SHA-256"))
    q.add_argument("mod")
    q.add_argument("--out")
    q.add_argument("--exclude", default="")
    q = rl.add_parser("diff", help="what changed between two versions, and which changes need a new campaign")
    q.add_argument("old")
    q.add_argument("new")
    q.add_argument("--exclude", default="")
    q = save_arg2(rl.add_parser("hotfix", help="a zip of only what changed, with DELETE.txt and a README"))
    q.add_argument("old")
    q.add_argument("new")
    q.add_argument("out")
    q.add_argument("--only", choices=["save_ok", "new_campaign"], default="")
    q.add_argument("--name", default="")
    q.add_argument("--exclude", default="")
    q = save_arg2(rl.add_parser("package", help="the whole mod as a release zip, development files left out"))
    q.add_argument("mod")
    q.add_argument("out")
    q.add_argument("--exclude", default="")
    q = rl.add_parser("verify", help="an installed mod against its manifest")
    q.add_argument("mod")
    q.add_argument("--manifest")

    # settings ---------------------------------------------------------------------------------------
    cg = sub.add_parser("cfg", help="the game's .cfg settings: check, change, logging set-ups").add_subparsers(
        dest="cfg_cmd", required=True)
    q = cg.add_parser("read", help="a .cfg (or a mod's) and what the engine does with each line")
    q.add_argument("path")
    q.add_argument("--game", choices=GAMES)
    q.add_argument("--game-folder")
    q = cg.add_parser("options", help="the settings the engine has")
    q.add_argument("query", nargs="?", default="")
    q.add_argument("--game", choices=GAMES)
    q.add_argument("--limit", type=int, default=200)
    q = save_arg2(cg.add_parser("set", help="set settings: '{\"video.windowed\": true}' (null removes)"))
    q.add_argument("path")
    q.add_argument("values")
    q.add_argument("--game", choices=GAMES)
    q.add_argument("--force", action="store_true")
    cg.add_parser("presets", help="the ready-made logging set-ups")
    q = save_arg2(cg.add_parser("preset", help="switch on a logging set-up (quiet puts it back)"))
    q.add_argument("path")
    q.add_argument("preset")
    q.add_argument("--game", choices=GAMES)
    q = save_arg2(cg.add_parser("new", help="a .cfg for a mod in <game>/mods/<mod>"))
    q.add_argument("mod")
    q.add_argument("--game", choices=GAMES)
    q = save_arg2(cg.add_parser("catalogue", help="read the settings from an engine checkout"))
    q.add_argument("--engine-source", required=True)

    # crash dumps ------------------------------------------------------------------------------------
    q = sub.add_parser("crash-dump", help="read a crash .dmp: the exception and the module it happened in")
    q.add_argument("path", nargs="?")
    q.add_argument("--mod")
    q.add_argument("--game", choices=GAMES)

    # the engine's files -----------------------------------------------------------------------------
    fl = sub.add_parser("files", help="every data file the engine reads; files it never reads; missing paths"
                        ).add_subparsers(dest="files_cmd", required=True)
    q = fl.add_parser("catalogue", help="the data files the engine reads, by game, and what TWEX does with each")
    q.add_argument("query", nargs="?", default="")
    q.add_argument("--game", choices=list(GAMES) + ["rr"], help="rr: Rome Remastered (Rome's files and its own)")
    m(fl.add_parser("mod", help="the mod's data files: overrides, files the engine never reads"))
    q = m(fl.add_parser("refs", help="paths the mod's files name that aren't anywhere"))
    q.add_argument("--file", default="")
    q.add_argument("--limit", type=int, default=200)
    q = save_arg2(fl.add_parser("rescan", help="read the file names from an engine checkout"))
    q.add_argument("--engine-source", required=True)

    # the engine's own tools -------------------------------------------------------------------------
    tl = sub.add_parser("tools", help="the engine's own tools: editors, UI pack/unpack, database rebuilds"
                        ).add_subparsers(dest="tools_cmd", required=True)
    q = tl.add_parser("list", help="the engine's tools")
    q.add_argument("--game", choices=GAMES, default="m2ex")
    q = tl.add_parser("run", help="plan an engine tool's command, and with --run start it")
    q.add_argument("game_folder")
    q.add_argument("tool")
    q.add_argument("arg", nargs="?", default="")
    q.add_argument("--mod", default="")
    q.add_argument("--game", choices=GAMES, default="m2ex")
    q.add_argument("--runner", default="", help="e.g. wine, off Windows")
    q.add_argument("--run", action="store_true")
    q.add_argument("--wait", action="store_true")
    q = tl.add_parser("converters", help="the engine's REX-to-M2EX model and texture converters")
    q.add_argument("--engine-source", required=True)


def run(a):
    c = a.cmd
    bd = getattr(a, "base_data", None)
    g = getattr(a, "game", None)
    if c == "sound":
        k = a.sound_cmd
        if k == "overview":
            return actions.sound_overview(a.mod, bd, g)
        if k == "events":
            return actions.sound_events(a.mod, a.query, bd, g, a.limit)
        if k == "event":
            return actions.sound_event(a.mod, a.name, bd, g)
        if k == "find":
            return actions.sound_find(a.mod, a.sample, bd, g)
        if k == "voicelines":
            return actions.sound_voicelines(a.mod, bd, g)
        if k == "pack":
            return actions.sound_pack_list(a.path, a.match, a.limit)
        if k == "unpack":
            return actions.sound_pack_extract(a.path, a.dest, a.match, a.limit, a.save)
        if k == "trim":
            return actions.sound_trim(a.path, a.start, a.end, a.out, a.fade_in, a.fade_out, a.root, a.save)
        if k == "pack-build":
            return actions.sound_pack_build(a.mod, a.pack, a.source, bd, g, a.match, a.save)
    if c == "texture":
        k = a.texture_cmd
        if k == "info":
            return actions.texture_info(a.path)
        if k == "to-texture":
            return actions.texture_to_texture(a.path, a.out, a.root, a.save)
        if k == "change":
            return actions.texture_change(a.path, a.out, a.to, a.width, a.height, a.scale, a.fit, a.tint, a.strength, a.swap, a.near,
                                          a.hue, a.saturation, a.brightness, a.contrast, a.kind, a.match, a.root, a.save)
        if k == "to-dds":
            return actions.texture_to_dds(a.path, a.out, a.root, a.save)
        if k == "scan":
            return actions.texture_scan(a.path, a.limit)
    if c == "lang":
        k = a.lang_cmd
        if k == "overview":
            return actions.lang_overview(a.mod, bd)
        if k == "compare":
            return actions.lang_compare(a.mod, a.language, a.file, bd, a.limit)
        if k == "export":
            return actions.lang_export(a.mod, a.language, a.out, a.only_missing, bd, a.save)
        if k == "import":
            return actions.lang_import(a.mod, a.language, a.sheet, bd, a.save)
    if c == "iwte":
        k = a.iwte_cmd
        if k == "status":
            return actions.iwte_status(a.exe)
        if k == "view":
            return actions.iwte_view(a.mod, a.world, a.out, a.yaw, a.pitch, a.zoom, a.width, a.height, a.seconds, bd, g)
        if k == "open":
            return actions.iwte_open(a.mod, a.world, bd, g, a.save)
        if k == "works":
            return actions.iwte_works()
        if k == "bring":
            return actions.iwte_bring(a.mod, a.folder, bd, g, a.save)
    if c == "battles":
        k = a.battles_cmd
        if k == "list":
            return actions.battles_list(a.mod, bd)
        if k == "maps":
            return actions.battles_maps(a.mod, bd, g, a.match, a.all, a.limit)
        if k == "categories":
            return actions.battles_categories(a.mod, bd)
        if k == "categories-edit":
            ops = _json(a.ops, "ops")
            return actions.battles_categories_edit(a.mod, [ops] if isinstance(ops, dict) else ops, bd, a.save)
    if c == "saves":
        if a.saves_cmd == "info":
            return actions.saves_info(a.path)
        if a.saves_cmd == "tool":
            return actions.saves_tool(a.folder)
        if a.saves_cmd == "show":
            return actions.saves_show(a.path, a.what, a.faction, a.match, a.mod, a.notes, a.limit)
        if a.saves_cmd == "compare":
            return actions.saves_compare(a.old, a.new, a.faction, a.all, a.mod)
        if a.saves_cmd == "edit":
            from .savetool import read_list
            return actions.saves_edit(a.path, a.edit + (read_list(a.edit_list) if a.edit_list else []), a.out, a.mod, a.save)
        if a.saves_cmd == "antitraits":
            return actions.saves_antitraits(a.mod)
        if a.saves_cmd == "viewer":
            return actions.saves_viewer(a.path)
        return actions.saves_list(a.folder, a.mod, a.limit)
    if c == "release":
        k = a.release_cmd
        if k == "manifest":
            return actions.release_manifest(a.mod, a.exclude, a.out, a.save)
        if k == "diff":
            return actions.release_diff(a.old, a.new, a.exclude)
        if k == "hotfix":
            return actions.release_hotfix(a.old, a.new, a.out, a.only, a.exclude, a.name, a.save)
        if k == "package":
            return actions.release_package(a.mod, a.out, a.exclude, a.save)
        if k == "verify":
            return actions.release_verify(a.mod, a.manifest)
    if c == "cfg":
        k = a.cfg_cmd
        if k == "read":
            return actions.cfg_read(a.path, a.game, a.game_folder)
        if k == "options":
            return actions.cfg_options(a.query, a.game, a.limit)
        if k == "set":
            return actions.cfg_set(a.path, _json(a.values, "values"), a.game, a.force, a.save)
        if k == "presets":
            return actions.cfg_presets()
        if k == "preset":
            return actions.cfg_preset(a.path, a.preset, a.game, a.save)
        if k == "new":
            return actions.cfg_new(a.mod, a.game, a.save)
        if k == "catalogue":
            return actions.cfg_catalogue(a.engine_source, a.save)
    if c == "crash-dump":
        return actions.crash_dump(a.path, a.mod, a.game)
    if c == "files":
        k = a.files_cmd
        if k == "catalogue":
            return actions.files_catalogue(a.game or "", a.query)
        if k == "mod":
            return actions.files_mod(a.mod, bd, g)
        if k == "refs":
            return actions.files_refs(a.mod, bd, g, a.file, a.limit)
        if k == "rescan":
            return actions.files_rescan(a.engine_source, a.save)
    if c == "tools":
        k = a.tools_cmd
        if k == "list":
            return actions.tools_list(a.game)
        if k == "run":
            return actions.tools_run(a.game_folder, a.tool, a.arg, a.mod, a.game, None, a.runner, a.run, a.wait)
        if k == "converters":
            return actions.tools_converters(a.engine_source)
    raise ValueError(f"unknown command {c}")
