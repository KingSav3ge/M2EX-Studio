"""MCP tools for what 1.1.0 added (twex_sound_*, twex_texture_*, twex_lang_*,
twex_battles_*, twex_saves_*, twex_release_*, twex_cfg_*, twex_crash_dump,
twex_files_*, twex_tools_*). server.py adds them to its list.

Written for this project.
"""
from __future__ import annotations

from typing import Callable, Dict, Tuple

from .. import actions
from ..savetool import EDITS

S = {"type": "string"}
B = {"type": "boolean"}
I = {"type": "integer"}
N = {"type": "number"}
G = {"type": "string", "enum": ["m2ex", "rex"]}
MOD = {"mod": {"type": "string", "description": "The mod folder, the one with data inside it."},
       "base_data": {"type": "string", "description": "The game folder (or a parent mod) for files the mod lacks."},
       "game": G}
SAVE = {"save": {"type": "boolean", "description": "Write it, with a backup; without, a dry run that shows the plan."}}


def sch(props: dict, required=()) -> dict:
    return {"type": "object", "properties": props, "required": list(required), "additionalProperties": False}


def _m(a):
    return dict(base_data=a.get("base_data"), game=a.get("game"))


TOOLS: Dict[str, Tuple[str, dict, Callable[[dict], object]]] = {
    # sounds
    "twex_sound_overview": ("A mod's sounds: which route the game takes for sound events (data/sounds/events.dat, or "
                            "descr_sounds.txt and the files it includes) and why, the files read, the sample packs, "
                            "how many events and samples, and how many samples are in no pack and not loose. Reads "
                            "only.", sch(MOD, ("mod",)), lambda a: actions.sound_overview(a["mod"], **_m(a))),
    "twex_sound_events": ("Sound events whose name or a sample's path contains query, with sample counts and how many "
                          "are missing. Reads only.", sch({**MOD, "query": S, "limit": I}, ("mod",)),
                          lambda a: actions.sound_events(a["mod"], a.get("query", ""), limit=int(a.get("limit", 200)),
                                                         **_m(a))),
    "twex_sound_event": ("One sound event: every sample and where it comes from (a pack, loose, or MISSING). Reads "
                         "only.", sch({**MOD, "name": S}, ("mod", "name")),
                         lambda a: actions.sound_event(a["mod"], a["name"], **_m(a))),
    "twex_sound_find": ("Which events play a sample (any part of its path). Reads only.",
                        sch({**MOD, "sample": S}, ("mod", "sample")),
                        lambda a: actions.sound_find(a["mod"], a["sample"], **_m(a))),
    "twex_sound_voicelines": ("unit_campaign_voicelines.txt (campaign card voices per unit or character) with what "
                              "the engine does with each line, and the voice sets the scripts define. Reads only.",
                              sch(MOD, ("mod",)), lambda a: actions.sound_voicelines(a["mod"], **_m(a))),
    "twex_sound_pack": ("List a sample pack (Music.idx, SFX.idx, Voice.idx: SND.PACK) or every pack in a folder: "
                        "version, samples with size, rate and format, and whether the engine loads it; events.idx "
                        "shows its header and whether the engine accepts its version. Reads only.",
                        sch({"path": S, "match": S, "limit": I}, ("path",)),
                        lambda a: actions.sound_pack_list(a["path"], a.get("match", ""), int(a.get("limit", 200)))),
    "twex_sound_unpack": ("Unpack samples from a pack into a folder, each at its path; files already there are left. "
                          "Dry run unless save.", sch({"path": S, "dest": S, "match": S, "limit": I, **SAVE},
                                                      ("path", "dest")),
                          lambda a: actions.sound_pack_extract(a["path"], a["dest"], a.get("match", ""),
                                                               int(a.get("limit", 0)), bool(a.get("save")))),
    "twex_sound_pack_build": ("Build the mod's own data/sounds/<Music|SFX|Voice>.idx/.dat from the loose samples under "
                              "data/sounds/<pack> (or source); the engine reads a mod's packs before the game's. Dry run "
                              "unless save.", sch({**MOD, "pack": {"type": "string", "enum": ["Music", "SFX", "Voice"]},
                                                   "source": S, "match": S, **SAVE}, ("mod", "pack")),
                              lambda a: actions.sound_pack_build(a["mod"], a["pack"], a.get("source"),
                                                                 match=a.get("match", ""), do_save=bool(a.get("save")),
                                                                 **_m(a))),
    "twex_sound_trim": ("Cut a .wav or .mp3 to start..end seconds (an end below 0 counts from the end), with fades for plain wavs; "
                        "an mp3 isn't encoded again. Without times: how long it is. Writes over it, with a backup, unless out. Dry "
                        "run unless save.", sch({"path": S, "start": N, "end": N, "fade_in": N, "fade_out": N, "out": S, "root": S,
                                                 **SAVE}, ("path",)),
                        lambda a: actions.sound_trim(a["path"], a.get("start") or 0, a.get("end"), a.get("out"),
                                                     a.get("fade_in") or 0, a.get("fade_out") or 0, a.get("root"),
                                                     bool(a.get("save")))),
    # textures
    "twex_texture_info": ("A .texture's header (version, extension, alpha flag) and picture (size, format, mipmaps), "
                          "with what the engine will do about it; or a .dds/.tga's own header. Reads only.",
                          sch({"path": S}, ("path",)), lambda a: actions.texture_info(a["path"])),
    "twex_texture_to_texture": (".dds or .tga to .texture (48-byte header + the picture), one file or a folder; x.dds "
                                "and x.tga.dds become x.texture. Dry run unless save.",
                                sch({"path": S, "out": S, "root": S, **SAVE}, ("path",)),
                                lambda a: actions.texture_to_texture(a["path"], a.get("out"), a.get("root"),
                                                                     bool(a.get("save")))),
    "twex_texture_to_dds": (".texture to the .dds or .tga inside, one file or a folder. Dry run unless save.",
                            sch({"path": S, "out": S, "root": S, **SAVE}, ("path",)),
                            lambda a: actions.texture_to_dds(a["path"], a.get("out"), a.get("root"), bool(a.get("save")))),
    "twex_texture_scan": ("Every .texture and .dds under a folder with the problems the engine has with it (not a "
                          "multiple of 4, no mipmaps, wrong header, too big). Reads only.",
                          sch({"path": S, "limit": I}, ("path",)),
                          lambda a: actions.texture_scan(a["path"], int(a.get("limit", 300)))),
    "twex_texture_change": ("Resize (width, height or scale; fit stretch, crop or pad), recolour (tint #RRGGBB with strength; swap "
                            "'#from #to' with near; hue in degrees; saturation, brightness, contrast) or convert (to texture, dds, "
                            "tga, png, jpg) one picture or a folder of them. Writes over the picture, with a backup, unless out. "
                            "Dry run unless save.",
                            sch({"path": S, "out": S, "to": {"type": "string", "enum": ["texture", "dds", "tga", "png", "jpg"]},
                                 "width": I, "height": I, "scale": N, "fit": {"type": "string", "enum": ["stretch", "crop", "pad"]},
                                 "tint": S, "strength": N, "swap": S, "near": N, "hue": N, "saturation": N, "brightness": N,
                                 "contrast": N, "kind": {"type": "string", "enum": ["auto", "DXT1", "DXT3", "DXT5", "plain"]},
                                 "match": S, "root": S, **SAVE}, ("path",)),
                            lambda a: actions.texture_change(do_save=bool(a.get("save")),
                                                             **{k: v for k, v in a.items() if k != "save" and v is not None})),
    # languages
    "twex_lang_overview": ("The languages a mod ships (data/text/<language>/) and how much of English each has. A key "
                           "a translation lacks shows in English. Reads only.", sch(MOD, ("mod",)),
                           lambda a: actions.lang_overview(a["mod"], a.get("base_data"))),
    "twex_lang_compare": ("One language against English, file by file: missing, extra and empty keys, duplicates, "
                          "unclosed '{', placeholders that differ. Reads only.",
                          sch({**MOD, "language": S, "file": S, "limit": I}, ("mod", "language")),
                          lambda a: actions.lang_compare(a["mod"], a["language"], a.get("file", ""), a.get("base_data"),
                                                         int(a.get("limit", 100)))),
    "twex_lang_export": ("A CSV sheet for translators (file, key, English, translation), written to out. Dry run unless "
                         "save.", sch({**MOD, "language": S, "out": S, "only_missing": B, **SAVE},
                                      ("mod", "language", "out")),
                         lambda a: actions.lang_export(a["mod"], a["language"], a["out"], bool(a.get("only_missing")),
                                                       a.get("base_data"), bool(a.get("save")))),
    "twex_lang_import": ("Read a filled-in translators' sheet into data/text/<language>/: changed keys replaced on their "
                         "lines, new ones added. Dry run unless save.",
                         sch({**MOD, "language": S, "sheet": S, **SAVE}, ("mod", "language", "sheet")),
                         lambda a: actions.lang_import(a["mod"], a["language"], a["sheet"], a.get("base_data"),
                                                       bool(a.get("save")))),
    # battles
    "twex_battles_maps": ("Medieval II's settlement battle maps: each .worldpkgdesc with its .world and the files that belong to it, "
                          "whether the set is complete, and cultures without maps. all: the game's own too. Reads only.",
                          sch({**MOD, "match": S, "all": B, "limit": I}, ("mod",)),
                          lambda a: actions.battles_maps(a["mod"], match=a.get("match", ""), everything=bool(a.get("all")),
                                                         limit=int(a.get("limit", 300)), **_m(a))),
    "twex_iwte_status": ("Where the user's own copy of IWTE (a separate program by wilddog and Makanyane; not part of TWEX, never "
                         "downloaded by it) is, whether TWEX can use it, and the copies opened in it. exe: remember this one.",
                         sch({"exe": S}), lambda a: {**actions.iwte_status(a.get("exe")), **actions.iwte_works()}),
    "twex_iwte_view": ("A battle map model (.world) as a PNG, through a hidden run of the user's IWTE in a scratch folder. The mod "
                       "isn't touched.", sch({**MOD, "world": S, "out": S, "yaw": N, "pitch": N, "zoom": N, "width": I, "height": I,
                                              "seconds": N}, ("mod", "world")),
                       lambda a: actions.iwte_view(a["mod"], a["world"], a.get("out"), a.get("yaw", -35), a.get("pitch", 35),
                                                   a.get("zoom", 1), int(a.get("width", 1200)), int(a.get("height", 800)),
                                                   a.get("seconds", 180), **_m(a))),
    "twex_iwte_open": ("Start IWTE's own window, on the user's screen, with a copy of a .world set in a scratch folder. Only says "
                       "what it would do unless save.", sch({**MOD, "world": S, **SAVE}, ("mod", "world")),
                       lambda a: actions.iwte_open(a["mod"], a["world"], do_save=bool(a.get("save")), **_m(a))),
    "twex_iwte_bring": ("Bring the files changed in IWTE from that copy into the mod. Dry run unless save.",
                        sch({**MOD, "folder": S, **SAVE}, ("mod",)),
                        lambda a: actions.iwte_bring(a["mod"], a.get("folder", ""), do_save=bool(a.get("save")), **_m(a))),
    "twex_battles_list": ("The historical and custom battles (descr_battle.txt under world/maps/battle) with their "
                          "factions and unit counts. Reads only.", sch(MOD, ("mod",)),
                          lambda a: actions.battles_list(a["mod"], a.get("base_data"))),
    "twex_battles_categories": ("descr_custom_battle_categories.txt (custom and multiplayer battle rules) as the "
                                "engine reads it: units, unit types, limits, budgets, and the first error, which stops "
                                "the file. Reads only.", sch(MOD, ("mod",)),
                                lambda a: actions.battles_categories(a["mod"], a.get("base_data"))),
    "twex_battles_categories_edit": ("Change the custom battle categories: {op: add_category, name, label?, tooltip?, "
                                     "units?, unit_types? [[category|class, value]], limits? [{kind?, n, units?}], "
                                     "setup? {max_money, max_exp, max_attack, max_defense}, hidden?, inverse?} | {op: "
                                     "remove_category, name} | {op: add_unit|remove_unit, category, unit} | {op: "
                                     "set_setup, category, key, value}. Refused whole if the result wouldn't load. Dry "
                                     "run unless save.", sch({**MOD, "ops": {"type": "array", "items": {"type": "object"}},
                                                             **SAVE}, ("mod", "ops")),
                                     lambda a: actions.battles_categories_edit(a["mod"], list(a["ops"]),
                                                                               a.get("base_data"), bool(a.get("save")))),
    # saves
    "twex_saves_info": ("A savegame's header: fully written or not, whether this engine build loads it, the mod and "
                        "campaign it was made with, the exe, the data checksums. Reads only.",
                        sch({"path": S}, ("path",)), lambda a: actions.saves_info(a["path"])),
    "twex_saves_list": ("Every save under a folder, newest first, by mod and campaign, with the half-written ones and "
                        "the ones this build refuses. Reads only.", sch({"folder": S, "mod": S, "limit": I}, ("folder",)),
                        lambda a: actions.saves_list(a["folder"], a.get("mod", ""), int(a.get("limit", 200)))),
    "twex_saves_tool": ("Where the user's own copy of Med2 Save Parser is (m2sav, by Myarta / Grommit: a separate program, not part of "
                        "TWEX, never downloaded by it). folder: remember the folder the user named; none forgets it.",
                        sch({"folder": S}), lambda a: actions.saves_tool(a.get("folder"))),
    "twex_saves_show": ("What is inside a Medieval II or M2EX campaign save, through the user's Med2 Save Parser. what: overview, problems, "
                        "factions, characters, settlements, armies or diplomacy. mod: its folder, when the save isn't in its saves folder. "
                        "Reads only.", sch({"path": S, "what": S, "faction": S, "match": S, "mod": S, "notes": B, "limit": I}, ("path",)),
                        lambda a: actions.saves_show(a["path"], a.get("what") or "overview", a.get("faction", ""), a.get("match", ""),
                                                     a.get("mod"), bool(a.get("notes")), int(a.get("limit", 100)))),
    "twex_saves_compare": ("What happened between two saves of one campaign, through the user's Med2 Save Parser: factions, diplomacy, "
                           "characters, settlements. faction or all: whose details. Reads only.",
                           sch({"old": S, "new": S, "faction": S, "all": B, "mod": S}, ("old", "new")),
                           lambda a: actions.saves_compare(a["old"], a["new"], a.get("faction", ""), bool(a.get("all")), a.get("mod"))),
    "twex_saves_edit": ("An edited copy of a campaign save, through the user's Med2 Save Parser. edits: a list of lines, all or none: "
                        + "; ".join(f"{k} {v}" for k, v in EDITS.items()) + ". Names with spaces in double quotes. out: a new .sav, never over "
                        "a file or in a saves folder. Shows every value that differs from the old save; writes out only with save. Not yet "
                        "tried in the game.", sch({"path": S, "edits": {"type": "array", "items": S}, "out": S, "mod": S, **SAVE},
                                                  ("path", "edits", "out")),
                        lambda a: actions.saves_edit(a["path"], list(a["edits"]), a["out"], a.get("mod"), bool(a.get("save")))),
    "twex_saves_antitraits": ("A mod's trait definitions that run into the AntiTraits faults, by line, through the user's Med2 Save Parser. "
                              "Reads only.", sch({"mod": S}, ("mod",)), lambda a: actions.saves_antitraits(a["mod"])),
    "twex_saves_viewer": ("Open the window of the user's Med2 Save Parser on their screen, with a save if given. Needs .NET 10. Only says what it would start unless run.",
                          sch({"path": S, "run": B}), lambda a: actions.saves_viewer(a.get("path"), bool(a.get("run")))),
    # release
    "twex_release_diff": ("What changed between two versions of a mod (folders), file by file, and whether each change "
                          "needs a new campaign or a saved game picks it up. Reads only.",
                          sch({"old": S, "new": S, "exclude": S}, ("old", "new")),
                          lambda a: actions.release_diff(a["old"], a["new"], a.get("exclude", ""))),
    "twex_release_hotfix": ("A hotfix zip of what changed from old to new, with DELETE.txt and a README saying whether "
                            "saves carry on; only: save_ok or new_campaign. Dry run unless save.",
                            sch({"old": S, "new": S, "out": S, "only": S, "name": S, "exclude": S, **SAVE},
                                ("old", "new", "out")),
                            lambda a: actions.release_hotfix(a["old"], a["new"], a["out"], a.get("only", ""),
                                                             a.get("exclude", ""), a.get("name", ""),
                                                             bool(a.get("save")))),
    "twex_release_package": ("The whole mod as a release zip (TWEX history, git, backups, saves, logs, map.rwm, art "
                             "sources left out) with a manifest inside. Dry run unless save.",
                             sch({"mod": S, "out": S, "exclude": S, **SAVE}, ("mod", "out")),
                             lambda a: actions.release_package(a["mod"], a["out"], a.get("exclude", ""),
                                                               bool(a.get("save")))),
    "twex_release_manifest": ("Every release file with its size and SHA-256, as twex-manifest.json. Dry run unless "
                              "save.", sch({"mod": S, "out": S, "exclude": S, **SAVE}, ("mod",)),
                              lambda a: actions.release_manifest(a["mod"], a.get("exclude", ""), a.get("out"),
                                                                 bool(a.get("save")))),
    "twex_release_verify": ("An installed mod against its manifest: files missing, changed, extra. Reads only.",
                            sch({"mod": S, "manifest": S}, ("mod",)),
                            lambda a: actions.release_verify(a["mod"], a.get("manifest"))),
    # settings
    "twex_cfg_read": ("A .cfg (or a mod folder, for its .cfg) and what the engine does with each line: unknown "
                      "settings, bad values, ';' taken as part of a value, log.to ignored, trace logging, logging "
                      "switched off. Reads only.", sch({"path": S, "game": G, "game_folder": S}, ("path",)),
                      lambda a: actions.cfg_read(a["path"], a.get("game"), a.get("game_folder"))),
    "twex_cfg_options": ("The settings the engine registers (name, kind, default), searched by name. Reads only.",
                         sch({"query": S, "game": G, "limit": I}),
                         lambda a: actions.cfg_options(a.get("query", ""), a.get("game"), int(a.get("limit", 200)))),
    "twex_cfg_set": ("Set settings in a .cfg: values {\"section.key\": value, null removes}; refused when the engine "
                     "wouldn't take a value, unless force. Dry run unless save.",
                     sch({"path": S, "values": {"type": "object"}, "game": G, "force": B, **SAVE}, ("path", "values")),
                     lambda a: actions.cfg_set(a["path"], a["values"], a.get("game"), bool(a.get("force")),
                                               bool(a.get("save")))),
    "twex_cfg_presets": ("The ready-made logging set-ups and the log.level lines each adds. Reads only.", sch({}),
                         lambda a: actions.cfg_presets()),
    "twex_cfg_preset": ("Switch on a logging set-up in a .cfg (scripts, sounds, data, campaign_ai, battle_ai, "
                        "animation; quiet puts it back). Dry run unless save.",
                        sch({"path": S, "preset": S, "game": G, **SAVE}, ("path", "preset")),
                        lambda a: actions.cfg_preset(a["path"], a["preset"], a.get("game"), bool(a.get("save")))),
    "twex_cfg_new": ("A .cfg for a mod in <game>/mods/<mod>: [features] mod and errors-only logging. Dry run unless "
                     "save.", sch({"mod": S, "game": G, **SAVE}, ("mod",)),
                     lambda a: actions.cfg_new(a["mod"], a.get("game"), bool(a.get("save")))),
    "twex_cfg_catalogue": ("Read the settings from an engine checkout into TWEX's settings folder. Dry run unless save.",
                           sch({"engine_source": S, **SAVE}, ("engine_source",)),
                           lambda a: actions.cfg_catalogue(a["engine_source"], bool(a.get("save")))),
    # crash dumps
    "twex_crash_dump": ("Read a crash minidump (.dmp): the exception, the module and offset it happened in, the "
                        "loaded modules, a summary. Give path, or mod for the newest dump of its game. Reads only.",
                        sch({"path": S, "mod": S, "game": G}),
                        lambda a: actions.crash_dump(a.get("path"), a.get("mod"), a.get("game"))),
    # the engine's files
    "twex_files_catalogue": ("The data files the engine reads, by game, with what TWEX does with each. Reads only.",
                             sch({"query": S, "game": {"type": "string", "enum": ["m2ex", "rex", "rr"],
                                                       "description": "rr: Rome Remastered"}}),
                             lambda a: actions.files_catalogue(a.get("game", ""), a.get("query", ""))),
    "twex_files_mod": ("A mod's data files against the catalogue: which engine files it overrides, files the engine "
                       "never reads (with the name it probably meant), files only the other game reads. Reads only.",
                       sch(MOD, ("mod",)), lambda a: actions.files_mod(a["mod"], **_m(a))),
    "twex_files_refs": ("Paths the mod's own files name (.world, .cas, .texture, .tga, .wav …) that are nowhere: not "
                        "in the mod, a parent mod, the base data or the game's packs. Reads only.",
                        sch({**MOD, "file": S, "limit": I}, ("mod",)),
                        lambda a: actions.files_refs(a["mod"], a.get("base_data"), a.get("game"), a.get("file", ""),
                                                     int(a.get("limit", 200)))),
    "twex_files_rescan": ("Read the data file names from an engine checkout into TWEX's settings folder. Dry run unless "
                          "save.", sch({"engine_source": S, **SAVE}, ("engine_source",)),
                          lambda a: actions.files_rescan(a["engine_source"], bool(a.get("save")))),
    # the engine's tools
    "twex_tools_list": ("The engine's own tools: the campaign map and battlefield editors, UI unpack and pack, the "
                        "sound events pack, map.rwm, the vegetation and geography databases, the script docs. Reads "
                        "only.", sch({"game": G}), lambda a: actions.tools_list(a.get("game", "m2ex"))),
    "twex_tools_run": ("Plan an engine tool's command (exe, settings, folder) and, with run, start it on this machine "
                       "(Windows, or with runner such as wine).",
                       sch({"game_folder": S, "tool": S, "arg": S, "mod": S, "game": G, "runner": S, "run": B,
                            "wait": B}, ("game_folder", "tool")),
                       lambda a: actions.tools_run(a["game_folder"], a["tool"], a.get("arg", ""), a.get("mod", ""),
                                                   a.get("game", "m2ex"), None, a.get("runner", ""),
                                                   bool(a.get("run")), bool(a.get("wait")))),
    "twex_tools_converters": ("The engine's REX-to-M2EX model and texture converters in an engine checkout, and how to "
                              "run them. Reads only.", sch({"engine_source": S}, ("engine_source",)),
                              lambda a: actions.tools_converters(a["engine_source"])),
}
WRITES = {"twex_saves_edit", "twex_saves_viewer", "twex_sound_trim", "twex_texture_change", "twex_iwte_open", "twex_iwte_bring",
          "twex_sound_unpack", "twex_sound_pack_build", "twex_texture_to_texture", "twex_texture_to_dds",
          "twex_lang_export", "twex_lang_import", "twex_battles_categories_edit", "twex_release_hotfix",
          "twex_release_package", "twex_release_manifest", "twex_cfg_set", "twex_cfg_preset", "twex_cfg_new",
          "twex_cfg_catalogue", "twex_files_rescan", "twex_tools_run"}
