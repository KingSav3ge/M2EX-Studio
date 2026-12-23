---
name: twex-modding
description: How to mod Medieval II on the M2EX engine and Rome on the REX engine end to end with TWEX - data files and their cross-references, descr_strat and the campaign map, units and battle_models.modeldb, Squirrel/Quirrel scripts and the engine's API, converting campaign_script.txt, engine builds and patches, crash triage from system.log.txt, testing levels, hotfix packaging, UI files, and which TWEX tool does each job. Use for any M2EX, REX, Medieval II or Rome Total War modding or tooling task, including work on DLVA, AWiTW or TWEX itself.
---

## Codex integration

Use the `twex` MCP server. Codex prefixes its tool names with the server name.
If the server is unavailable, invoke `$twex-setup` and use the local CLI
launcher described in [local-install.md](references/local-install.md).
The `twex agents install` and `twex agents plugin` commands generate Claude
resources. This Codex installation already provides its own skills and agents.

For delegated work, use the installed `twex-modder` lead and the named
`twex-*` specialists when the user requests delegation or the task warrants
the workflow described by the lead. Keep edits coordinated in one owner.
Use the hook's backup for hand edits. If a critical hand edit is necessary,
explain the reason and obtain the user's explicit approval before creating
the exact session approval record described in local-install.md.

# M2EX / REX modding with TWEX

This skill is the working knowledge behind the twex-modder agent and its specialists. Read this
page first, then only the reference the job needs.

## The rules that hold for every job

- TWEX first (MCP tools `twex_*`; the `twex` CLI gives the same JSON). Writes return a plan
  until called again with `save: true`; every save is backed up; `twex_undo` takes it back.
- Work on a copy (`twex_copy_mod`) unless the user named the mod to change.
- Always pass `base_data`. A mod replaces base files whole, never merges them; base files live
  in `data/packs/*.pack` (Medieval II) or `.pak` (Rome): unpack the text once with
  `twex_archive_extract` (match `*.txt,*.xml`) and pass that folder. `files_not_found` in a check
  means those rules did not run.
- Pass `game` (`m2ex` or `rex`) when detection is empty. `twex_games` lists the differences.
- The engine source is private. Never copy it anywhere; name files or functions at most.
- Keep evidence levels distinct, and never call a fix done that has not run in the game.
- Copy `system.log.txt` before relaunching: the game rewrites it at every start. For a thin
  log, set `level = * trace` in the `[log]` section of the mod's `.cfg`, then set it back.

## TWEX tool map (1.3)

TWEX 1.3 serves 231 `twex_*` tools and, when numpy and Pillow are installed, the map editor's 35
`studio_*` tools, all from one MCP server (`twex mcp`). The CLI gives the same JSON.

| Job | MCP tool (CLI) | Key inputs |
|---|---|---|
| Version, credits | `twex_about` (`about`) | |
| Which game, and why | `twex_detect_game` (`detect`) | mod, base_data |
| M2EX vs REX differences | `twex_games` (`games`) | |
| Check a mod | `twex_check` (`check`) | mod, base_data, only: strat factions units buildings models refs map script files ai ex anim sound texture lang battles cfg; baseline marks findings a known-good copy has too |
| Apply automatic fixes | `twex_fix` (`fix`) | mod, codes (or ["all"]), save |
| One report: checks + log + crash + suspects | `twex_triage` (`triage`) | mod, base_data, log, baseline (a known-good copy) |
| What changed since it last worked | `twex_mod_diff` (`mod-diff`) | old, new, base_data: files, units, regions, settlements, factions, characters, each change with was and now; old alone compares the mod with its last good start |
| The last good start | `twex_last_good` (`last-good`) | mod, take (only when the user says this version works); kept by TWEX when a start reaches the campaign map, and triage's default baseline |
| How TWEX's own runs went, and a mod's open, new and solved issues | `twex_stats` (`stats`) | mod, days, limit; from the run log in TWEX's settings folder. "crashed" is a bug in TWEX: report it |
| Read system.log.txt | `twex_log` (`log`) | log, worst |
| Campaign start summary | `twex_campaign` (`campaign`) | mod |
| Edit descr_strat | `twex_strat_ops` (`strat ops`), then `twex_strat_edit` (`strat edit`) | ops (JSON list), adopt, save |
| Family trees: wives, children, heirs, ages | `twex_family_show` (`family show`), `twex_family_edit` (`family edit`) | faction, ops, save |
| Campaign rules, descr_campaign_db.xml (M2EX) | `twex_rules_show` (`rules show`), `twex_rules_set` (`rules set`) | section, find; values, save |
| Mercenaries, rebels, events, religions, cultures, mounts, resources, names, guilds, disasters | `twex_forms_show` (`forms show`), `twex_forms_edit` (`forms edit`) | form, entry, ops, save; lines TWEX doesn't know are kept |
| Buildings and garrisons of many settlements | `twex_settlements_show` (`settlements show`), `twex_settlements_edit` (`settlements edit`) | where (faction, region, level, kind, has, without), ops, save; read `skipped` |
| Rename a faction everywhere; one emblem for all its pictures | `twex_faction_rename` (`faction rename`), `twex_faction_emblem` (`faction emblem`) | old, new, script_keys; faction, picture, whole; save; read `left` |
| Join two regions; radar maps in owners' colours | `twex_regions_merge` (`regions merge`), `twex_radar_draw` (`radar draw`) | region, into, keep_port; width, borders; save |
| Effects text of traits and ancillaries | `twex_effects_text` (`effects write`) | kind, name, overwrite, save |
| Several campaigns in one mod: list, copy, rename, menu texts | `twex_campaigns_list` (`campaigns list`), `twex_campaigns_new` (`campaigns new`), `twex_campaigns_rename` (`campaigns rename`), `twex_campaigns_text` (`campaigns text`) | name, source, title, description, script; old; faction; save. The menu lists only campaigns in `campaign/custom` |
| Unit list for Feral's unit card scene for Blender | `twex_portraits_list` (`portraits list`) | units, faction, folder, out |
| A unit or battle model in 3D: its parts, poses, a picture | `twex_models_show` (`models show`) | what, faction, out, parts, pose, yaw, pitch |
| Unit cards and info pictures drawn from the units' models | `twex_models_cards` (`models cards`) | units, faction, kinds, overwrite; dry run first |
| A new battle model from parts of several (not proven in the game: say so) | `twex_models_mix` (`models mix`) | name, base, take, drop, weapons_from; dry run first |
| Battle models whose sprite isn't there, or sprites for a new model (not seen in a battle yet: say so) | `twex_models_sprites` (`models sprites`) | what (units, models or one .spr), missing, faction; dry run first |
| The campaign map in 3D around a place, as a picture to look at | `twex_places_map` (`places map`) | at, span, yaw, pitch, colours, relief, out |
| Places on the campaign map and their models | `twex_places_show` (`places show`) | kind, find, own |
| A model of its own for one settlement, port, fort, watchtower or resource, or scenery (not proven in the game: say so) | `twex_places_set`, `twex_places_clear` (`places set`, `places clear`) | place, model, second, also, size, turn, lift, picture; dry run first |
| Another model for every bridge of a kind | `twex_places_bridge` (`places bridge`) | kind: dirt, stone, highway; model; dry run first |
| The whole campaign map larger (sea at the sides) or finer, every coordinate in step (not proven in the game: say so) | `twex_mapsize` (`mapsize`) | north, south, west, east, or times; read `left`; dry run first |
| Line the map up with the real world, offline | `twex_earth_fit` (`earth fit`), `twex_earth_picture` (`earth picture`) | towns (London=51.51,-0.13), save; picture, north, south, west, east, plain, out |
| Map, provinces, heights, armies, resources, forts, diplomacy | `studio_open`, then `studio_*` edits, `studio_plan_save`, `studio_save` (`map edit`, `map info`, `map render`, `map tools`) | mod, campaign; area, tile, fields |
| Copy a mod / new mod | `twex_copy_mod` (`copy`), `twex_new_mod` (`new mod`) | from_campaign, script |
| Read or unpack archives | `twex_archive_list`, `twex_archive_extract` (`archive list`, `archive extract`) | archives, dest, match, save |
| Build an archive | `twex_archive_build` (`archive build`) | folder, out, format: pack3 pack4 pak0 pak1, compress (default on: LZO1X blocks in pack3, zstd in pack4 when Python has it; CLI `--store` turns it off), save |
| Compile a strings `.txt` into `.strings.bin` | `twex_strings_build` (`archive strings-build`) | file, out, style: auto hashed enumerated, save; the engine reads a `.bin` only where there is no `.txt` of that name |
| Compiled text `.strings.bin` to `.txt` | `twex_strings_bin` (`archive strings`) | file, out, save |
| Rome sprite sheets (`.sd.xml`; old binary `.sd`/`.rsd` too) | `twex_ui_sprites`, `twex_ui_edit_sprites`, `twex_ui_sd_to_xml` (`ui sprites`, `ui set-sprites`, `ui sd-to-xml`) | file, edits, out, save |
| Rome menu layouts (`.lnt`) | `twex_ui_layout`, `twex_ui_edit_layout` (`ui layout`, `ui set-layout`) | file, edits, save |
| Porting between engines | `twex_port_report` (`port-report`) | to: m2ex/rex |
| Script events/conditions/commands | `twex_script_vocab` (`script events`, `script conditions`, `script commands`), `twex_script_compare` (`script compare`) | game, query |
| Squirrel API | `twex_script_api` (`script api`), `twex_script_api_diff` (`script api-diff`) | query, owner, api_file, engine_source |
| Convert campaign scripts | `twex_script_convert` (`script convert`, `script profiles`) | src, game, out or mod+save |
| New script / check scripts | `twex_script_new` (`script new`), `twex_script_check` (`script check`) | name, kind: module/plugin |
| Ian's script templates (67 for M2EX, 61 for REX) | `twex_script_templates` (`script templates`), `twex_script_template` (`script template`), `twex_script_template_add` (`script template-add`) | game (m2ex or rex, default m2ex) on all three; query; name, source (also docs: load_modules, ui_main_patch, edct_patterns, notes, guide); folder (the game folder: modules go in script/<set>, the loader in script/modules), names, with_optional, save |
| A script template's settings (prices, chances, lists) read and changed without touching its code | `twex_script_settings` (`script settings`) | folder, name, values, game, save |
| The templates' Squirrel checkers | `twex_script_lint` (`script lint`) | path, checks: pitfalls lint freevars, strict |
| Feature use in a mod (testing hub) | `twex_feature_scan` (`features`) | mod, used_only |
| Test packs (testing hub format) | `twex_testpack_new`, `twex_testpack_check`, `twex_testpack_list`, `twex_testpack_install`, `twex_testpack_report` (`testpack new`, `testpack check`, `testpack list`, `testpack install`, `testpack report`) | folder, id, engine, install: overlay/modfolder, features, tests; pack, dest, game_dir, result; install saves with undo; the report is text for the user to paste |
| Small mods to try TWEX's own unproven changes in the game (the user starts it, not you) | `twex_testpack_kit` (`testpack kit`) | folder, base_data, which, game, save |
| Balance and what-ifs | `twex_sim_run`, `twex_sim_batch`, `twex_sim_diff`, `twex_sim_config` (`sim run`, `sim batch`, `sim diff`, `sim config`) | turns, runs, overrides, against, config.parts (CLI `--without`, `--with`); with the part `cai` on (default), M2EX factions go to war by their campaign AI labels; `cai_scale` (off) is the other reading, which scales the simulator's odds by each label: use one, not both |
| Test data (baselines) | `twex_sim_baseline`, `twex_sim_baseline_compare` (`sim baseline`, `sim baseline-compare`) | runs, turns, checkpoints, label, jobs; `--sheet` writes a CSV for numbers from a real campaign of the same start |
| Engine build readiness | `twex_engine_doctor`, `twex_engine_source`, `twex_engine_plan` (`engine doctor`, `engine source`, `engine plan`) | source, game, config |
| Run a build | `twex_engine_build` (`engine build --run`) | source, game, config, method: build.py or msbuild, run |
| Installed engine build | `twex_engine_status`, `twex_engine_install` (`engine status`, `engine install`) | game_dir, package, save |
| Event drafts for a mod (Build Tool modding) | `twex_engine_mod_catalog`, `twex_engine_mod_validate`, `twex_engine_mod_render`, `twex_engine_mod_apply` (`engine mod-catalog`, `engine mod-validate`, `engine mod-render`, `engine mod-apply`) | kind: hooks actions events conditions; draft (JSON), port, format: campaign squirrel lua, mod, campaign, save |
| Add to the engine source | `twex_engine_add` (`engine add`) | kind: condition edb-condition script-command squirrel-api event, draft, repo (bare branch repository), branch, ports, save (commits to the local branch, never pushes) |
| Data edits and trait or ancillary triggers | `twex_engine_edit_data` (`engine edit-data`), `twex_engine_trigger_add` (`engine trigger-add`) | mod, operations (replace, insert_before, insert_after, append, ensure_line, create, replace_bytes); draft, port, save |
| Engine branches | `twex_engine_branches`, `twex_engine_branch_repo`, `twex_engine_branch_new`, `twex_engine_branch_checkout` (`engine branches`, `engine branch-repo`, `engine branch-new`, `engine branch-checkout`) | repo, source, name, start, dest, run |
| Build on a Windows machine over SSH | `twex_engine_remote_build` (`engine remote-build`), `twex_engine_vm_check` (`engine vm-check`) | source, host, branch, config, game, method, run |
| Does the game load? | `twex_load_test` (`test-load --run`) | game_dir, cases: menu campaign battle, mod, runner |
| Saves and undo | `twex_history`, `twex_undo` (`history`, `undo`) | folder, entry |
| Campaign AI: what is there, who uses it | `twex_ai_overview` (`ai overview`), `twex_ai_cai_label` (`ai label`) | mod, base_data, engine_source |
| Campaign AI: what a label decides | `twex_ai_cai_explain` (`ai explain`), `twex_ai_cai_survey` (`ai survey`), `twex_ai_cai_compare` (`ai compare`) | label or preset+knobs or profile; situation; a, b |
| Campaign AI presets, profiles for factions | `twex_ai_presets` (`ai presets`), `twex_ai_cai_build` (`ai build`), `twex_ai_assign` (`ai assign`) | name, preset, knobs, rules, factions, personas, save |
| Change campaign AI labels and globals | `twex_ai_cai_edit` (`ai edit`), `twex_ai_cai_copy` (`ai copy`), `twex_ai_cai_remove` (`ai remove`), `twex_ai_cai_globals` (`ai globals`), `twex_ai_cai_new` (`ai new`), `twex_ai_cai_import_retail` (`ai import-retail`) | label, ops, values, save |
| Share AI between mods | `twex_ai_profile_export` (`ai profile-export`), `twex_ai_profile_import` (`ai profile-import`) | label, out, personas_of; profile, as_name, remap, assign |
| Battle AI settings | `twex_ai_bai_settings` (`ai bai-settings`), `twex_ai_bai_show` (`ai bai`), `twex_ai_bai_set` (`ai bai-set`) | values, preset, knobs, fill_difficulties, save |
| Battle AI profiles | `twex_ai_bai_profile_export` (`ai bai-profile-export`), `twex_ai_bai_profile_apply` (`ai bai-profile-apply`) | out, with_formations; profile |
| Battle formations, per faction | `twex_ai_formations` (`ai formations`), `twex_ai_formations_edit` (`ai formations-edit`) | faction; ops: factions priority purposes copy remove |
| AI switches in descr_ex.txt | `twex_ai_descr_ex` (`ai descr-ex`) | mod |
| What the engine's switch files hold, from its own parsers | `twex_ex_catalogue` (`ex catalogue`) | game, engine_source, save |
| Read the switch files: what the engine really uses | `twex_ex_switches` (`ex switches`) | mod, file: descr_caps_ex.txt or descr_ex.txt, engine_source |
| Change switches / start a switch file | `twex_ex_switch_set` (`ex switch-set`), `twex_ex_switch_new` (`ex switch-new`) | values {key: value, null = off}, force, save |
| Unit additions: overview, one unit, who uses a line | `twex_ex_units` (`ex units`) | mod, unit, feature |
| Change units: lines, attributes, spacing, dismount, replenish, soldiers | `twex_ex_units_edit` (`ex units-edit`) | unit, ops (JSON list), save |
| REX senates | `twex_ex_senate` (`ex senate`), `twex_ex_senate_edit` (`ex senate-edit`) | senate; ops on a block path, add_senate, save |
| Event counters: set where, read where, never set | `twex_ex_counters` (`ex counters`) | mod, campaign, counter |
| Recruitment pools and capability words | `twex_ex_pools` (`ex pools`) | mod, campaign |
| Engine's current script API (Squirrel and Lua) | `twex_ex_api_sync` (`ex api-sync`), `twex_ex_api` (`ex api`), `twex_ex_api_events` (`ex api-events`) | engine_source, save; game, query, lua |
| Check scripts against the current API | `twex_ex_script_check` (`ex script-check`) | mod, game |
| EOP (M2TWEOP) mod on M2EX/REX: Lua calls missing or ignored, newer events, launcher settings, EOP units | `twex_ex_eop` (`ex eop`) | mod, game |
| EOP Lua to a draft Squirrel module, per engine | `twex_ex_eop_convert` (`ex eop-convert`) | src (.lua or mod), game, out or mod, save |
| Engine facts: campaign-script names per engine, from the source, with builds lacking each | `twex_ex_facts` (`ex facts`) | query, game, kind |
| Builds the team runs and what each lacks; a mod against one build | `twex_ex_builds` (`ex builds`), `twex_ex_build_check` (`ex build-check`) | build; mod, build or game_folder |
| Real limits per engine (army size, factions, record tables) | `twex_ex_limits` (`ex limits`) | query, game |
| Refresh the engine facts from a checkout | (`ex facts-scan`) | engine_source, save |
| Battle animations: route, files, packs | `twex_anim_overview` (`anim overview`) | mod, base_data |
| Skeleton types, one type, who plays a .cas | `twex_anim_types` (`anim types`), `twex_anim_type` (`anim type`), `twex_anim_find` (`anim find`) | query; name; cas |
| Animation slot words the engine knows | `twex_anim_slots` (`anim slots`), `twex_anim_names` (`anim names`) | game, query, kind: battle engine; engine_source, save |
| Read a .cas clip, a pose, two clips' bones | `twex_anim_cas` (`anim cas`), `twex_anim_pose` (`anim pose`), `twex_anim_compare` (`anim compare`) | path, bones; frame; a, b |
| Change a .cas clip | `twex_anim_cas_edit` (`anim cas-edit`) | path, ops: speed duration resample trim reverse make_odd close_loop scale travel normalise times graft join, out, save |
| Edit descr_skeleton.txt / descr_skeleton_ex.txt / descr_engine_skeleton.txt | `twex_anim_edit` (`anim edit`, `anim fix-options`) | mod, file, ops: set_anim remove_anim set_header add_type rename_type remove_type set_version fix_options, save |
| Animation packs: list, one packed type, unpack, build the mod's clip pack | `twex_anim_pack` (`anim pack`), `twex_anim_pack_skeleton` (`anim pack-skeleton`), `twex_anim_unpack` (`anim unpack`), `twex_anim_pack_build` (`anim pack-build`) | path, game, match; name; folder, dest, descr, save; mod, include_base, save |
| M2EX scripted clips (animations.register) | `twex_anim_script` (`anim script`) | definitions, mod, file, save |
| Battle models (.mesh) on a skeleton: list, read, pose with a clip | `twex_anim_models` (`anim models`), `twex_anim_model` (`anim model`), `twex_anim_model_pose` (`anim model-pose`) | mod, skeleton, model; path, clip; mesh, clip, frame, mod, skeleton |
| Campaign map characters (descr_model_strat.txt) and their map slots | `twex_anim_strat` (`anim strat`), `twex_anim_strat_model` (`anim strat-model`) | mod, query; name |
| skeletons.dat: write (untested until verified), verify against a real pack, read every field | `twex_anim_skelpack_build` (`anim skelpack-build`), `twex_anim_skelpack_verify` (`anim skelpack-verify`), `twex_anim_skelpack_read` (`anim skelpack-read`) | mod, only, save; mod, only, limit; path, name |
| Blender bridge: clip out, clip back, the add-on | `twex_anim_blender_export` (`anim blender-export`), `twex_anim_blender_import` (`anim blender-import`), `twex_anim_blender_addon` (`anim blender-addon`) | clip, out, model, save; file, dest, template, save; dest, save |
| Sounds: route (events pack or descr_sounds), events, one event, where a sample is used | `twex_sound_overview` (`sound overview`), `twex_sound_events` (`sound events`), `twex_sound_event` (`sound event`), `twex_sound_find` (`sound find`) | mod, base_data, game; query, limit; name; sample |
| Campaign voice lines (unit_campaign_voicelines.txt) | `twex_sound_voicelines` (`sound voicelines`) | mod, base_data, game |
| Sound packs (.idx/.dat): list, unpack, build the mod's pack | `twex_sound_pack` (`sound pack`), `twex_sound_unpack` (`sound unpack`), `twex_sound_pack_build` (`sound pack-build`) | path, match, limit; dest, save; mod, pack: music sfx voice, source, save |
| .texture files: read, DDS to .texture, .texture to DDS, scan a folder | `twex_texture_info` (`texture info`), `twex_texture_to_texture` (`texture to-texture`), `twex_texture_to_dds` (`texture to-dds`), `twex_texture_scan` (`texture scan`) | path; out, root, save; limit |
| Text and languages: overview, missing keys, export a sheet, import a translation | `twex_lang_overview` (`lang overview`), `twex_lang_compare` (`lang compare`), `twex_lang_export` (`lang export`), `twex_lang_import` (`lang import`) | mod, base_data, game, language, file, limit; out, only_missing, save; sheet, save |
| Historic and custom battles, battle unit categories | `twex_battles_list` (`battles list`), `twex_battles_categories` (`battles categories`), `twex_battles_categories_edit` (`battles categories-edit`) | mod, base_data, game; ops: add_category remove_category add_unit remove_unit set_setup, save |
| Medieval II's battle maps: is each set of .world files complete | `twex_battles_maps` (`battles maps`) | mod, base_data, match, all, limit |
| A battle map with the user's own IWTE (a separate program, never downloaded): find it, see one, open one on the user's screen, bring it back | `twex_iwte_status` (`iwte status`, `iwte works`), `twex_iwte_view` (`iwte view`), `twex_iwte_open` (`iwte open`), `twex_iwte_bring` (`iwte bring`) | exe; mod, base_data, world, out, yaw, pitch, zoom, width, height, seconds; save; folder |
| Resize, recolour or convert pictures; cut a sound | `twex_texture_change` (`texture change`), `twex_sound_trim` (`sound trim`) | path, out, to, width, height, scale, fit, tint, strength, swap, near, hue, saturation, brightness, contrast, kind, match, root, save; start, end, fade_in, fade_out |
| Saved games: one header, a folder | `twex_saves_info` (`saves info`), `twex_saves_list` (`saves list`) | path; folder, mod, limit |
| Inside a Medieval II save, with the user's own Med2 Save Parser (by Myarta / Grommit; a separate program, never downloaded): find it, read, compare two, open its window, check a mod's AntiTraits | `twex_saves_tool` (`saves tool`), `twex_saves_show` (`saves show`), `twex_saves_compare` (`saves compare`), `twex_saves_viewer` (`saves viewer`), `twex_saves_antitraits` (`saves antitraits`) | folder; path, what, faction, match, notes; old, new; mod |
| An edited copy of a save: list the edits, look at every value that differs, then write a new file. Never in a saves folder; the user copies it there | `twex_saves_edit` (`saves edit`) | path, edits, out, save |
| Releases: manifest, diff two versions (does it need a new campaign), hotfix, package, verify | `twex_release_manifest` (`release manifest`), `twex_release_diff` (`release diff`), `twex_release_hotfix` (`release hotfix`), `twex_release_package` (`release package`), `twex_release_verify` (`release verify`) | mod, out, exclude, save; old, new; only, name; manifest |
| Engine settings (.cfg): read and check, every option, set, presets, a new mod .cfg, rescan | `twex_cfg_read` (`cfg read`), `twex_cfg_options` (`cfg options`), `twex_cfg_set` (`cfg set`), `twex_cfg_presets` (`cfg presets`), `twex_cfg_preset` (`cfg preset`), `twex_cfg_new` (`cfg new`), `twex_cfg_catalogue` (`cfg catalogue`) | path, game, game_folder; query, limit; values, force, save; preset; mod; engine_source |
| Crash dumps (.dmp) | `twex_crash_dump` (`crash-dump`) | path, mod, game |
| Every file the engine reads, what a mod has, who refers to a file, rescan | `twex_files_catalogue` (`files catalogue`), `twex_files_mod` (`files mod`), `twex_files_refs` (`files refs`), `twex_files_rescan` (`files rescan`) | query, game; mod, base_data; file, limit; engine_source, save |
| The engine's own tools (editors, UI unpack, modeldb, map.rwm, script docs), the model converters | `twex_tools_list` (`tools list`), `twex_tools_run` (`tools run`), `twex_tools_converters` (`tools converters`) | game; game_folder, tool, arg, mod, runner, run, wait; engine_source |
| This agent | `twex_agents_list`, `twex_agents_install`, `twex_agents_plugin` (`agents list`, `agents install`, `agents plugin`) | project, names; folder; save |
| Start the game (CLI only) | `twex play MOD [--base-data GAME] [--start]` | |
| Start it and keep the logs of a failed start | `twex game-watch MOD [--base-data GAME]` (what `play --start` runs in the background: a failed or crashed start leaves `TWEX crash - MOD - <time>.md` on the desktop with every log; ask the user for that file) | |
| The window, for a person | `twex gui` (Map page: the editor's units, buildings, traits, text, interface and import tools) | |

`twex_engine_build`, `twex_load_test`, `twex_engine_branch_*`, `twex_engine_remote_build` and `twex_tools_run` return a
plan until `run` is true, and a run starts programs on the user's machine (or a remote one): run them
only on the user's yes. `twex_engine_add` commits to a local branch with `save`; it never pushes.
Since 0.9 TWEX's checks also read files the mod and base data don't have loose from the game's
`.pack` archives (shown as `(pack NAME) data/...`; TWEX_PACKS=0 turns it off). The simulator models money,
growth, war and battles and, each switchable (`twex_sim_config` lists them), family and traits,
agents, diplomacy offers, religion and unrest, the Pope and the senate, missions, named buildings,
mercenaries, fleets and sea crossings, hordes, emerging factions, forts and the safe part of a
campaign script. TWEX's remaining gaps and the tools to use instead are in
[twex-coverage.md](references/twex-coverage.md); check `twex_about` for a newer release that
closes them.

## Recipes

TWEX's exit codes: 0 done, 1 findings of error or worse (not a TWEX crash), 2 bad arguments.
`twex_copy_mod`, `twex_undo` and a saving `twex_engine_install` act at once; everything else that
writes plans first (`twex_engine_build` and `twex_load_test` until `run` is true). Map editor
edits stay in memory until `studio_save`. Hand edits are backed up by the edit guard, one entry per
session in `twex_history` (id `agent-...`); `twex_undo` with that id puts them back and removes files
the session made. Tell the user that id after hand edits.

**Never invent engine names.** A font type, sprite, model, faction, culture or option the engine
doesn't know can stop the game at start-up (`Unrecognised font type: ...` is a fatal assert). Use
only names that the base game's own files, the mod or these references already have; if none
fits, say so and ask. Don't hand-edit `descr_font_db.txt` or `descr_font_db_ex.txt` unless the
user asked for that font change.

**"My mod won't load / crashes."** `twex_triage` with base data and the log. Start from the last
error before the end of the log and the crash report's phase (campaign load: map files, map.rwm,
descr_strat; battle load: modeldb, textures, skeletons). Prove it with quoted lines. `twex_fix`
for findings with a fix code (plan, then save). Re-run triage. Read
[data-files.md](references/data-files.md) and [lessons-awitw-fixes.md](references/lessons-awitw-fixes.md).

**"Make a variant of a campaign."** `twex_new_mod` with `from_campaign` and base data makes a
mod that holds only the campaign's descr_strat.txt (a full `twex_copy_mod` is for trying changes
on an existing mod). Then `twex_strat_edit` on the new mod. To show the plan before anything
exists, rehearse both saves in a scratch folder and show the diff.

**"What would stop it starting?" with no log or no game.** First find the tree the user
actually runs (a large mod repo can hold old `data/`, authoring sources and dated snapshots of the
installed mod: read its README, CURRENT-BUILD or manifest). Then compare with the last version
known to reach a campaign (`twex_last_good`: TWEX keeps one when a start from TWEX reaches the campaign
map, and `twex_triage` uses it when no baseline is given): `twex_triage` (or `twex_check`) with baseline set to that version marks
each finding `in_baseline` and counts only the new ones in what to do first; treat only those as
candidates, and `twex_mod_diff` on the two shows what else moved. A finding that the known-good
version also has is not the new blocker. Regions written
as wastelands (`wasteland` where the settlement goes) are cityless on purpose and aren't reported. Rank the
candidates, each with a test that tells it apart, and ask for one failing launch's log.

**"Change the campaign."** `twex_strat_ops`, then `twex_strat_edit` without save, show the plan,
then save. Armies, characters, resources, forts, watchtowers and diplomacy go through the map
editor's tools instead: `studio_open`, then `studio_add_character`, `studio_edit_character`,
`studio_add_object` or `studio_edit_faction`, `studio_plan_save`, `studio_save` (one save, in the
same history `twex_undo` reads). Then `twex_check --only strat refs`. Read [campaign-and-map.md](references/campaign-and-map.md).

**"Change the map."** Map layers, `descr_regions.txt` and region colours change together; delete
`map.rwm` after any map-layer, `.hgt`, `descr_regions` or `descr_terrain` change. Pixel work goes
through TWEX's `studio_*` tools (M2EX Studio's editor, inside TWEX since 0.5): `studio_open`,
`studio_paint`, `studio_heights`, `studio_edit_province`, `studio_check`, then `studio_plan_save`
and `studio_save`; `studio_undo_save` or `twex_undo` takes a save back. `twex map render` draws
the result for the user to look at. Read campaign-and-map.md.

**"Add or port a unit."** EDU entry, modeldb entry (count-sensitive), textures, cards, strings,
recruitment in EDB, mercenaries, then `twex_check --only units buildings refs`. Read
[units-and-modeldb.md](references/units-and-modeldb.md); for balance, `twex_sim_diff` on a copy.

**"Write a script."** Find events and members with `twex_script_vocab` and `twex_script_api`.
The vocabulary's `exports` are trigger tokens, not proven Squirrel field names: take payload
field names from Ian's templates or guide, and log a payload once in game when unsure.
`twex_script_new` (still in 0.6) writes a bare module with no mod gate: rewrite it to the gated,
self-starting pattern in squirrel-scripting.md, or start from Ian's templates. Write into the
mod's `script/modules` and say that loading from a mod folder is not yet proven on M2EX;
installing into the game's own `script\modules` needs the user's yes and a backup. Re-apply
runtime edits that saves don't keep. There is no offline Squirrel compiler here: the first
launch is the compile test, so name the log line that proves it loaded. Read [squirrel-scripting.md](references/squirrel-scripting.md),
[squirrel-api-map.md](references/squirrel-api-map.md) and, for real examples and members the
shipped API file lacks, [community-scripts.md](references/community-scripts.md).

**"Make the engine do X" or "this switch does nothing."** Hand it to twex-engine-settings:
`twex_ex_switches` shows what the engine really uses for each line, `twex_ex_switch_set` changes
values it will read, and `twex_check --only ex` lists what a switch needs elsewhere. Unit lines
(dismounting, spacing, soldiers blocks) go to twex-unit-features, senates to twex-senate-designer.
Read [engine-additions.md](references/engine-additions.md).

**"Does my installed engine know this?" / "Is that really a limit?"** `twex_ex_build_check` on the mod
(it finds the REX.exe/M2EX.exe in the game folder) lists what that build ignores or rejects;
`twex_ex_facts` and `twex_ex_limits` answer from the engine source. Read
[engine-source.md](references/engine-source.md).

**"Animations: a new move, a faster attack, a broken skeleton, units standing like statues."** Hand it
to twex-animator: `twex_anim_overview` says whether the game reads the packs or descr_skeleton.txt
as text, `twex_check` with only: anim lists what the engine would drop or ignore, `twex_anim_cas_edit`
retimes or reshapes a clip, `twex_anim_edit` changes the skeleton files, and on M2EX a new type in
descr_skeleton_ex.txt inherits from a packed one with `parent`. Unit models on a clip, campaign map
characters, skeletons.dat (untested until `twex_anim_skelpack_verify` comes back clean) and the Blender
bridge are twex-animator's too. Read [battle-animations.md](references/battle-animations.md).

**"Convert campaign_script.txt."** `twex_script_convert` gives a work list, not a module to ship.
Read [script-conversion.md](references/script-conversion.md).

**"Rome Remastered data, or an RR script on REX."** `twex_detect_game` says whether the data is RR's; `twex_check`
reads RR's forms there and, on plain REX or M2EX data, flags the RR lines that engine doesn't read and what REX's
campaign_script can't do (`script.rex_*`). Scripts for both engines are separate sets, one per engine. Read
[rome-remastered-and-rex.md](references/rome-remastered-and-rex.md).

**"Build or patch the engine."** `twex_engine_doctor`, `twex_engine_source`, then
`twex_engine_build` as a plan (method `msbuild` follows the M2TW Build Tool's sequence); correct
the first-time restore step as engine-builds.md says; apply patches with `git am` in a clone; run
the build (`run: true`) only on the user's machine and their yes; regenerate the script docs;
install with a backup (`twex_engine_install`, user's yes); then `twex_load_test`. Read
[engine-builds.md](references/engine-builds.md).

**"Is it fixed?" / "Ship a hotfix."** `twex_load_test` (plan, then `run` on the user's yes) proves
menu, campaign and battle loads on their machine. Read [testing.md](references/testing.md): evidence levels,
regression checks, one built folder, zip, hashes, INSTALL notes saying whether a new campaign is
needed.

**"The AI is passive / reckless / never allies / fights badly."** `twex_ai_overview`, then
`twex_check` with only: ai. Test before changing: `twex_ai_cai_explain` shows the entry that
decides a situation, `twex_ai_cai_survey` the spread, `twex_ai_cai_compare` against the engine's
own file (engine_source), a preset or another mod. Build per-faction profiles from presets
(`twex_ai_cai_build`), give them with personas (`twex_ai_assign`), keep them as profiles
(`twex_ai_profile_export`). Battle: `twex_ai_bai_show` first; fix values that fall back to the
default; `twex_ai_bai_set` with fill_difficulties for M2EX's extra levels; faction battle lines
through `twex_ai_formations_edit`. Hand bigger jobs to twex-ai-tuner. Read
[campaign-and-battle-ai.md](references/campaign-and-battle-ai.md).

**"Menus, HUD, interface pictures."** Rome's sprite sheets and menu layouts: `twex_ui_sprites` /
`twex_ui_layout`, then `twex_ui_edit_sprites` / `twex_ui_edit_layout` (plan, then save). Read
[ui-files.md](references/ui-files.md).

## Ian's projects

- **DLVA** (Deus Lo Vult: Ascendance), repo `KingSav3ge/Deus-Lo-Vult`: read
  [dlva-project.md](references/dlva-project.md) first: source, staged and installed copies, one writer per
  area, claims and handoffs between Codex and Claude, historical research.
- **AWiTW** (A World in Total War), repo `Rovdyr740/World_In_Total_War`: fixes that don't need a
  new campaign go to the `0.9.2.1` line, fixes that do go to `0.9.2.2`; `main` holds 0.9.2 as is.
- **TWEX**: Ian's toolkit; when changing it, keep CLI, MCP and window in step, add tests.

## Sources and credit

The references are adapted and summarised, in this project's own words, from: TWEX (Ian
Cameron / T!DEMarch Studios); M2EX Studio and M2EX Script Templates by KingSav3ge / Ian Cameron
of T!DEMarch Studios; Warrior_Queen's (unlimited-fun-ship-it) M2TW Build Tool, REX/M2EX testing
hub, REX Squirrel guide (based on work by Eduardo Sousa and Komissar), Squirrel API
documentation, UI editor and Total War Script Converter, all CC BY-NC-SA 4.0 plus source
availability; the method of Rovdyr's (Rovdyr740) nine AWiTW development agents (no licence, so
facts and method only, rewritten); and our own AWiTW 0.9.2 and DLVA port work. Each reference
names its sources at its end.
