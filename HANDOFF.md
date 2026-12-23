# Handoff

For whoever picks this project up next, person or assistant. Newest entry first. Read this,
then [docs/PLAN.md](docs/PLAN.md) and [docs/FEATURE_MAP.md](docs/FEATURE_MAP.md).

## 2026-12-22 — Claude — Campaign editors (unreleased; the version number is given at merge)

Ian asked for our own versions of the campaign editing ideas in RMCE and Mylae's editor. Neither's code, text or layout
was read or used: the forms come from the feature lists, the file formats and the engine's parsers.

- `twex.campaign`: `family.py`, `rules.py` with `data/campaign_rules.json`, `formschema.py` and `dataforms.py`,
  `settlements.py`; `api.py` is what the command line, MCP (`mcp/campaign.py`) and the window (`gui/campaign_page.py`) call.
- `studio/edit/mapsize.py`: resizing. `Sides` and `Finer` say where a tile goes; `mapops.resize_plan` and `twex mapsize` use it.
  The height guard in both `save.py` lets `map_heights.tga` through only when the same plan writes the `.hgt` after it. A
  river mouth is led to the water without closing a loop (`_mouth`). On a copy of the installed DLVA, 1.5 times (4800 x 2625)
  took 33 s and 2.8 GB of memory; the map check found nothing new, and undo put every file back byte for byte. No size over
  3200 x 1750 has been tried in the game. `.twex/realworld.json` isn't moved; the new edges are given as a note.
- A form's fields are in the engine's order; `findings` compares a file's errors before and after, so a mod with old
  errors can still be edited. Chariot and scorpion cart lines aren't checked for order.
- A garrison with no character goes in `garrisoned_army` inside the settlement's block. Both engines read it, and
  `SettlementStart.garrison` holds those units for the simulator, `check`, the campaign summary and mod comparisons.
- `requires.py` answers yes, no or can't say for a `requires` line. The engines parse it right to left without giving
  `and` precedence. On an old Stainless Steel data folder 698 of the 706 starting buildings meet theirs; the other 8 are
  temples in settlements of another faith's owner. On a copy of the installed DLVA 3,897 of 4,026 depend on play (its
  governor event counters), 76 meet theirs and 53 don't. `sim.data.requirement_holds` is older and doesn't read `or`.
- `studio/edit/dataschema.py`: `soldiers`, `spacing_factor`, `status_spacing`, `fatigue_spacing`, `morale_spacing`.
  `DataSession.add_line` puts a new unit line in the engine's order instead of at the end.
- Second part: `renames.py` (contexts in which a word means the faction; everything else goes in `left`), `emblem.py`,
  `merge.py` (on `mapops.delete_province`), `radar.py`, `effects.py`; `requires.can_have` for the recruit table's filter.
  Tried on a copy of the installed DLVA: each saved, and undo put every file back byte for byte. After renaming England,
  `twex check` had no finding it didn't have before.
- An emblem isn't put where the old picture is a narrow strip (DLVA's menu buttons) unless `whole` is given, nor in a
  loading logo or sprite that other factions share, nor in DDS files.
- Third part: `campaigns.py`, `portraits.py`, `earth.py`. Both engines list only `maps/campaign/custom/<folder>` in the
  menu; `Mod.campaigns()` now gives those as `custom/<folder>`. A copied campaign shares the map and region names.
- The unit list's fourteen columns are those of Feral's public scene (MIT). Poses are the first of each kind; mounts and
  engines are left as `/`, because the scene's own names for them aren't in the mod.
- Skipped: an OpenTWEMP preset. Its presets are small JSON files, but the format isn't described anywhere public, and
  OpenTWEMP keeps the presets, not the mod.
- Fourth part: `anim/view3d.py` draws `.mesh` models with NumPy (no graphics card), `campaign/models.py` finds a unit's model,
  textures, mount and pose, `campaign/mixparts.py` joins parts, `gui/models_page.py` is the tab. Facts it rests on: a body's
  bones go by number, not by the names in the mesh's bone map (DLVA's heavy horse has a man's names in it); weapon and
  shield bones go by name with the hand their weapon skeleton starts from; both texture sheets share one set of
  coordinates, the figure's left of 0.5. All 2,369 `.mesh` files of the installed DLVA read and write back the same.
- A mixed model's textures are stacked, so parts keep their pictures.
- Fifth part: `campaign/map3d.py` (the map drawn with `anim/view3d.py`), `campaign/places.py` (own models), `anim/casgeo.py`
  (`place`, `retexture`, `materials`), `gui/map3d_page.py`. One tile is one unit; heights are drawn at 0.0006 of a metre in
  Medieval II and 0.0003 in Rome; a port turns to the sea tile beside it.
- `twex_places.nut` is both the script and the list, a row a place with the map's size, because scripts can't ask for the
  campaign's name. The engines don't save these models, so it sets them again at `campaignMapLoaded`. There is no call for one
  bridge: `places bridge` replaces the file for all bridges over a kind of road.
- Seventh part: `campaign/scenery.py` (rock, trees, roads, characters; its heading says what is the game's own choice),
  `campaign/sprites.py` (`.spr` files and their sheets), `anim/ms3d.py` with `mixparts.from_ms3d`, `script/settings.py`,
  `campaign/testkit.py`. Milkshape's x is mirrored and its triangles run the other way round; checked on a war wagon that the
  game's tools made both ways: positions, texture places, normals and weights come out the same.
- `script/settings.py` finds a template's settings by its tables' names (DATA, CFG, CONFIG, SETTINGS) and top-level names in
  capitals, tables inside them too, and changes the value's own characters only.
- `testkit.py` needs a game folder with unpacked data. All six were built from an installed Medieval II and `twex check` found
  no fault that the game's own files don't have. None has been started in the game: that is the next step for whoever plays.
- 24 of the 1,560 battle models of the installed DLVA name a sprite that isn't there. Nothing was changed.
- Eighth part: `battles/worldfiles.py` (which files belong to a battle map), `battles/iwte.py` (starting the user's own IWTE),
  `anim/glb.py` (its models for TWEX's viewer), `texture/change.py`, `sound/trim.py`, `gui/battlemap_page.py`. IWTE's version is
  only in its file name; before 25_02_beta_2 it takes no task. Tried with IWTE_v26_08_A: a village and two large cities drawn, and
  its window opened with a copy. Nothing was saved in IWTE's own window yet: bringing changes back is tested with changed copies.
- Ninth part: `savetool.py` (starting the user's own Med2 Save Parser, by Myarta / Grommit) and `gui/saves_page.py`. An edited save is
  checked by comparing every decoded value before and after, since its own listing leaves some out. Tried with version 1.0.0 on
  copies of saves. No edited save has been loaded in the game yet.
- All 497 sets of the game are complete. 125 of DLVA's building sets are copies of `SE_masons_guild` that still describe and name
  that model, so their own `.world` files are never used. Nothing was changed.
- Not in yet: Rome's `descr_beliefs.txt`.
- Tests: tests/test_campaign_editors.py, tests/test_campaign_batch2.py, tests/test_campaign_batch3.py, tests/test_campaign_models.py, tests/test_campaign_map3d.py,
  tests/test_campaign_scenery.py, tests/test_script_settings.py, tests/test_campaign_testkit.py, tests/test_battlemaps.py, tests/test_gui_campaign.py,
  tests/studio/test_dataedit.py. Nothing was tried in the game.

## 2026-12-22 — Claude — TWEX 1.3.2: false alarms on stock files

Ian asked for the false alarms in that day's checks to be fixed. Found on two test mods that add almost nothing to the
plain games, so nearly every finding was about stock files; each was checked against the engine's parsers.

- `mapscan.is_sea`: red 41 and green 140 (sea) or 141 (lake), any blue. The studio's painting still uses 41 140 233.
- `strat.ROME_SLOTS` maps the slots to Rome's words. Rome has no `default` slot.
- `moddata.SCRIPT_DATA_BLOCKS`: `add_events`, `spawn_army` and `set_faction_banner` hold data lines, not commands.
- `nutcheck.guarded` finds try bodies and foreach probe lists. `.find` on a string is still reported inside a plain
  try, since it throws every time.
- `scriptapi.source_names` reads the names registered in a checkout's `src/game/scripting/sq`. `ex api sync` keeps
  them beside its copy of the API files.
- `switches.NEWER_KEYS` holds `ui_panels`, giving the note `ex.switch_newer`. The shipped catalogue is unchanged, so the
  other settings of unreleased engine builds are only known with an engine checkout (`ex catalogue --engine-source`).
- Not changed: engines check a port's four straight neighbours for water, TWEX all eight, so TWEX can miss a dry port
  that only touches water at a corner. tests/test_false_alarms.py. The TWEX Agent stays at 1.7.1.

## 2026-12-22 — Claude — TWEX 1.3.1

Ian asked for the version number to go up with the run log (PR 31, merged with PR 30's templates). The number is in
the same places as for 1.3.0. The TWEX Agent goes to 1.7.1 (Claude and Codex): it had changed since 1.7.0 under the same
number, and Claude Code keeps an installed copy until the number changes. No git tag or GitHub release was made.

## 2026-12-22 — Claude — the run log, twex stats, and four false alarms

Ian asked for TWEX's own successes, failures, errors and warnings, and which issues were found and solved. TWEX kept
no record, so `src/twex/runlog.py` does now: one line per CLI, MCP and window run in `<settings>/run-log/runs.jsonl`
(outcome ok, problems, refused or crashed), and an issue list per mod, game, campaign and base data, updated by full
checks only. CLI `stats`, MCP `twex_stats` (186 tools), window tab "TWEX's runs". `TWEX_RUN_LOG=0` turns it off;
`tests/__init__.py` does so for the tests. A command line argparse refuses isn't recorded.

- The MCP server ended when a tool raised something it didn't list (an IndexError, a TypeError). It now answers with
  the error and carries on.
- False alarms, found on the installed DLVA and AWiTW (1,054 fatal findings, all false): the base game's
  `descr_caps_ex.txt` was read as the mod's (the engine never does that: a mod without one gets the defaults, or its
  parent mod's), so AWiTW's 992 units were looked for in the wrong model file; a comma after a mercenary's name; the
  short wasteland record's empty owner and rebels; modeldb lengths that count a trailing space (now the warning
  `modeldb.trailing_space`). `Mod.find` holds the caps rule, so every reader follows it.
- A UTF-8 byte order mark before config_ai_battle.xml is no longer an `ai.bai_parse` error (the engine skips it too).
- Not looked into: whether the remaining errors and warnings on the two mods are all real. tests/test_runlog.py.

## 2026-12-22 — Claude — Script templates re-synced to 858c231 (REX beliefs)

TWEX's copy of the M2EX Script Templates now matches templates main at 858c231, which adds PR #7: real beliefs
in the REX set. The helpers live in script/dlva/game_core.nut on the ::dlvaRex table (belief names from
game.religionName when the engine backs it, else the mod's data/descr_beliefs.txt read with require("io");
faithOf = the strongest belief across a faction's towns weighted by population, or one set in script; culture
when the mod has no beliefs). 13 REX modules use faithOf/sameFaith, and story_events, union_offers, great_people
and court_and_crown's worship cards get their faith effects back. 17 files changed; the counts are unchanged
(74 M2EX modules, 62 REX, 178 .nut files) and REX 00_core is still a stub over game_core. Untested in game. The
engine side (game.religion* backed by Rome's belief DB) is a local commit in John's dev clone, built but not run.

## 2026-12-22 — Claude — TWEX 1.3.0

Ian asked for the open branches to be merged and a new version cut. PRs 24 (the S2S script converter), 27 (the
case-clash test skip, agent README counts) and 28 (templates at febf4ce) are merged, and the "Since 1.2.9"
changelog section is now 1.3.0. The number is in pyproject.toml, src/twex/__init__.py, the README status line,
the Codex README and NOTICE, and the Codex integration test. The agent plugin stays 1.7.0 (33 agents now, with
twex-script-converter). Full suite on Windows, Python 3.13: 900 run, 41 skipped, no failures. Still open: the
converter has not run in a game, its two Quirrel tests need TWEX_QUIRREL, and Python sometimes segfaults after
the test run has reported. No git tag or GitHub release was made.

## 2026-12-22 — Claude — Script templates re-synced to febf4ce

TWEX's copy of the M2EX Script Templates now matches templates main at febf4ce: the engine UI hooks (PR #8)
with the fixes from John's in-game tests (battle report from battle.recent(), regions from stratMap, daRg
mouse hotkey names, popup positions), and PRs #10-#12 (7 new M2EX modules, input/marks/movie framework files,
dlva/game_core.nut, and 21 modules now written once for both games). Those modules are stubs in each set that
require dlva.game_core and dlva.panels.NAME; the catalogue reads the header and code from
script/dlva/panels/NAME.nut (`shared_file` in each entry), any module that loads dlva.game_core needs
00_panel_kit (the framework ships with it), and `add` ships only the shared files of the modules being added.
REX's 00_core is now a stub over game_core. Counts: 74 M2EX modules, 62 REX, 178 .nut files in all.

## 2026-12-21 — Claude — A script converter that runs (TWEX's S2S writer)

John asked for a proper script converter built on Warrior_Queen's Total War Script Converter (S2S). TWEX already
carried it unchanged (src/twex/vendor/twscript, same as upstream 134abe5), but its Squirrel can't load on either
engine: `import()`, `and` between conditions (Quirrel needs `&&`; checked with the engine's Quirrel 4.41.0), a
keyless `{ "..." }` table, `M2TWEOP.callConsole`, and event registration that only logs. New:
`src/twex/script/s2s` keeps her parser and writes Squirrel for the real API, one runtime per engine
(runtime_m2ex.nut, runtime_rex.nut, written into each output file). What it rests on, from the engine source:
`::game.evaluateCondition` and `runScriptCommand` run with NO event trigger inside a Squirrel handler, so trigger
conditions are written in Squirrel from the payload (`_native`), the rest are `needs_trigger` errors; the
engine's counter commands assert without a text script, so counters live in `::persistent.<ns>`; the top-level
body is a generator resumed on campaignTick with saved steps. `actions.script_convert_file` routes the two
Squirrel targets here (`writer="original"` keeps the old path); CLI `--writer`, MCP `writer`. Agent:
twex-script-converter; script-conversion.md rewritten. tests/test_s2s.py; set TWEX_QUIRREL to a Quirrel 4.41
runner (built from the engine's external/quirrel plus a 30-line main) to compile and run the output against
tests/data/s2s. Not run in game yet. Legionary2's 51k-line RR script converts for REX and compiles; 799
`needs_trigger` left (trade-resource HasResource in settlement loops). Engine idea that would clear them: push
the event's trigger into the script scope while a Squirrel handler runs.

## 2026-12-21 — Claude — The M2EX Studio plugin's skills, harvested

Ian: M2EX Studio is superseded by TWEX; anything unique in its plugin's skills can be adapted, the rest can go.
From develop-dlva: new reference `dlva-project.md` (which copy is which, repo file roles checked against the repo
today, one writer per area, claims, handoffs, historical research rules, Forge retired). From develop-m2ex-studio:
reading a pasted `m2ex-studio.selection/1`, and the signed-height and marker rules, in campaign-and-map.md. Mentions of
the separate plugin as an alternative are gone. Not taken: the Forge board, snapshot, server and map companion; the
browser edition; Studio's source and release steps; commit numbers and counts that were out of date.
`studio_forge_inbox` is unchanged.

## 2026-12-21 — Claude — Lessons from the dev repo's Claude skills

From John's dev clone (m2tw/.claude/skills). Five skills: changelog and triage are the M2EX developers' own;
debugging-code, refactoring-code and dottrace-analyze are JetBrains Rider bundles (Rider debugger and
refactoring tools, .NET profiler) with nothing for TWEX. Taken, rewritten in TWEX's words, nothing copied:
`commands/changelog.md` plus Codex `$twex-changelog` (Discord bullets: past tense, scope tag, no internals,
no em-dashes, chat only); testing.md gains "Hypotheses, not causes" and "Engine-side patterns a crash can
show" (empty log/AVX2, off-map positions at start, 0xFFFFFFFF index, null read, save from another build,
33+ factions), and the twin-engine rule for fixes. crash-debugger and release-packager point at them;
sync.py maps the command name for Codex. Not taken: the triage skill's Code Atlas and private memory files
(engine-side, not shipped with the repo).

## 2026-12-21 — Claude — The Codex installer after Codex rewrites config.toml

The Codex app saves `config.toml` without comments, so the `# BEGIN/END TWEX CODEX` markers go and `install.py` stopped
with "A TWEX receipt exists without its configuration block". `without_unmarked_block` now finds TWEX's server and hook
by the receipt's folder, refuses if they aren't as installed, cuts them out, and checks that every other setting parses
the same before anything is written. A file with only one of the markers is still refused. Test:
`test_config_rewritten_by_codex`.

## 2026-12-21 — Claude — TWEX items from the engine's own docs

From the review of John's dev clone docs (m2tw/docs): `rexlimits` now goes by build (FIXED_IN: Dec 10 2026 for
message_prompt, destroy_unit, create_unit local; Dec 12 for condition groups and for_each unit), reading REX.exe's
stamp from the base data folder or the folders above the mod (`installed_build`). EDB traps
(`moddata.parse_edb_levels`; `buildings.construction_zero`, `level_unreachable`, `construction_zero_root`,
`upgrade_backwards`, `upgrade_unknown`; no false hits on Feral's five example EDBs). `twex.formats.pipbg`
(descr_pip_backgrounds_ex.txt) and `twex.formats.wfc` (map.wfc road-count surplus, road-free maps only), written
from the docs' facts, nothing copied. The sound check counts `game.unitAudio` defineSet sets. tests/test_ex_files.py.
Not tried on a real map.wfc or in game.

## 2026-12-21 — Claude — RR's remaining files, REX's script limits, and the agents taught

Asked by John: finish TWEX's additions and make sure it has been taught the RR, REX and M2EX work.

- `twex.script.rexlimits` and `check --only script` on plain REX data: `script.rex_for_each_unit` (fatal: the
  script won't load), `_for_each_character_in_settlement`, `_local_target` (local_settlement/local_character),
  `_destroy_unit`, `_message_prompt`, `_condition_group`, `_create_unit_local_in_settlement_loop`. One finding per
  kind, with the count. From the Pontus REX build's parser, found on Legionary2's Empire script
  (/mnt/project-files/rex-ports/legionary2-empire/ has the bug report and quick-fix converter).
- EDB grammar (`moddata.parse_edb_grammar`): tags, tag, alias with display_string, classification,
  no_building_tagged, is_toggled, extra_*_points. On RR and REX data: undeclared tags, unknown or deprecated
  classifications, alias strings missing from expanded_bi.txt; on plain REX, `buildings.rr_only` for is_toggled and
  extra_*_points (Pontus doesn't read them); on M2EX, `buildings.rr_grammar`.
- data_controlled_features.json, data_controlled_variables.json and descr_campaigns.txt are checked (`rr.*`, in the
  files group). Faction groups (faction tags, descr_faction_groups.txt) count as names in EDB factions lists.
- The agent's new reference rome-remastered-and-rex.md (Claude and Codex): how RR data is read, which RR lines each
  engine reads, REX's campaign_script limits, and one script set per engine. tests/test_rex_limits.py.
- Then (John: "Can we get those read"): `twex.formats.rrfiles` reads and checks toggles/ (states file and each
  classic/remastered feature file; EDB is_toggled names checked against the features), the six feral_descr_*
  files (movement multipliers, grass textures and usage, tonemap LUT, reputations and relations, AI personality)
  and descr_sm_resources.txt's JSON form, whose names now feed `strat.resource_unknown` on RR data (before, the
  line-based reader found none, so the check was skipped). tests/test_rr_files.py.
- Not done: descr_mission_modifiers.txt (Feral publishes no format; needs a copy from an RR install). The individual
  toggle files' line format isn't in the guide (both `name :: 1` and `name 1` are read). descr_faction_groups.txt's
  format is from rr.py's note, not a Feral guide. Nothing tried in RR or on Windows.

## 2026-12-21 — Claude — the last good start; more Check map fixes and Fix everything

Asked by John: keep the last good version automatically, and have more errors and warnings fixed
automatically from the map editor.

- `twex.goodcopy`: when a start from TWEX (play with start, game-watch) logs `phase DataBuild ->
  CampaignStart`, the watcher keeps the mod's text, scripts and map images in `<mod>/.twex/last-good`
  (every other file listed with size and time; unchanged files are moved, not copied again). It counts
  even if the game crashes later. `triage` uses it as the baseline when none is given (`--baseline none`
  skips); `mod-diff MOD` alone compares with it. CLI `last-good [--take]`, MCP `twex_last_good`, window
  button. tests/test_last_good.py. Not yet seen on a real start on Windows.
- Check map fixes (`studio/edit/repair_more.py`): `climate_nearest`, `marker_orphan`, `port_coast`,
  `region_values`, `character_on_map`, `port_building_drop`, `names_add`; `object_position` now also
  takes objects off the map. `fixes.apply(doc, "all")` runs every fix with something to do in
  `ALL_ORDER` as one undo step (up to 3 passes); the map window has Fix everything (menu and
  problems panel), the browser edition a Fix everything button, `studio_fix` takes `all`.
  tests/studio/test_repair_more.py.
- `port_building_drop` removes the building; a province that should have a port needs one painted.
  `names_add` writes the key with spaces as the display name.

## 2026-12-21 — Claude — rules from the engine team's data tools

Asked by John ("Build these", about the tools folder of his M2EX/REX dev clone; the survey is a Claude Doc
linked from the project thread). Facts only, nothing copied. `twex/check/enginetools.py`:

- `files.bare_lf` (error) on descr_/export_descr_ files with a bare LF line end, fix `files.to_crlf`.
- rule group `lighting`: `lighting.linear_bytes` (a keyframe_colour_linear value over 50, i.e. bytes in the linear
  key), `lighting.old_light_keys` and `lighting.old_envs` (notes: light blocks on keyframe_colour, envs with
  exposure other than 1).
- `texture.grass_coloured` (note; needs Pillow): a coloured grass atlas outside the flower row.
- `refs.geography_texture_missing` (REX): descr_geography_ex.txt textures missing as .tga and .tga.dds.
- `text.bin_count`: a positional .strings.bin with a different count from the game's own. Positional tables
  corrected: shortcut is positional in M2EX, diplomacy and expanded in REX.
- `ui sd-to-xml` / `twex_ui_sd_to_xml` and `ui sprites` on a binary .sd (v6) / .rsd (v2-v5): `formats/spritebin.py`
  (written by the TWEX finishing thread, tested here).
- The crash summary says when the report's .xdb didn't load or doesn't match the exe.

Checked against the Pontus builds' own data (envs, torch and burning-building effects, alpine grass): no
findings. Not run on a real mod or in game. Item 7 of the survey (translations) needed nothing: twex.lang already
reads the engine's layers.

## 2026-12-21 — Claude — what the engine source says: script names per game, builds, limits

Asked by John ("This is the Dev repo. Train Twex on it"), on his m2tw clone (fork KingSav3ge/m2tw, branch
2022, read at 8a9870b). Sibling work covered m2tw/docs and m2tw/tools; this is the engine source itself.

- `twex/ex/facts.py`: reads events, conditions and campaign-script commands per game, following the two
  project files (romans.vcxproj = REX, medieval2.vcxproj = M2EX) and `#ifdef RTW` blocks, plus local
  registration macros (counter-math commands, REX's 82 Rome Remastered stub events that never fire).
  `scan_builds` checks out older commits with git and keeps what each lacks. Shipped as
  `ex/data/engine_facts.json` for 078b01a2c (Oct 5 REX), 7c1e582c8 (Dec 4 stable), e00a81ef5 (Pontus M2EX),
  4fb3cf725 (Pontus REX). Notable: Dec 4 and Pontus REX don't read descr_senate_ex.txt; Oct 5 REX lacks 80
  switches and 18 data files.
- `script.vocab` prefers these facts to the Build Tool list and gains `commands`; REX's event list is the
  same 262 names, now with the stubs flagged.
- `twex/ex/limits.py`: only limits the source enforces (army 20/40 by the player's mode, factions 31 by
  default, 8 per battle, 32 climates, 365 turns a year); the record tables grow, so the old 500-unit cap
  is gone.
- Checks: `script.command_unknown`, `script.event_never_fires`, `strat.army_over_classic_cap`,
  `strat.army_over_cap`, and a `build` group (`build.*`) that runs when an engine exe is next to the mod.
- Commands `ex facts|builds|build-check|limits|facts-scan`, `script commands`; MCP twex_ex_facts,
  twex_ex_builds, twex_ex_build_check, twex_ex_limits; window: Engine additions > Script API > Engine
  builds and limits. Agent reference engine-source.md (Claude + Codex). The switch catalogue is
  refreshed to 8a9870b (`scroll_hd` is gone).
- Tests `tests/test_engine_facts.py` use a made-up engine tree. Not run in game; the build-check has not
  been run on John's installs yet.

## 2026-12-21 — Claude — EOP (M2TWEOP) mods: report, converter, units in check

Asked by John ("Make EOP our bitch", then "Do it all"). `twex/ex/eop.py`: `ex eop` (detection, plugin
Lua checked against the engine's `eop.lua`, launcher settings, EOP units), `ex eop-convert` (EOP Lua to a
draft Squirrel module per engine; output compiles under Quirrel for EOP's own sample plugin), and
`check` counting EOP run-time units as known. MCP twex_ex_eop / twex_ex_eop_convert, GUI box on the
Engine additions page. Tests in `tests/test_eop.py` use made-up API files (the real ones are private).
Not run on a real EOP mod (TATW, DaC) or in game. The findings report and the clean-room spec for the
engine features are Claude Docs linked from the project thread; UI items went to the UI framework work.
## 2026-12-21 — Claude — script templates: separate M2EX and REX sets

Asked by John: M2EX and REX get their own scripts, shipped side by side, and the compat file only picks the
set. Done in KingSav3ge/M2EX-Script-Templates PR #2 (merged) and PR #3 (the panel kit registered a renderer
name the repo doesn't ship). `src/twex/script/templates` is re-synced (SOURCE.txt has the commit):
`script/m2ex` (67, unchanged), `script/rex` (61 written for Rome plus `00_core.nut`), and the loader
`script/modules/00_compat.nut`, which reads `::scripting.port()` and requires that set.

Follow-up the same day: re-synced to templates main abd5fe1 (PR #4), where the panel kit's code is shared in
`script/dlva/panel_kit.nut` and each set's `00_panel_kit.nut` only sets its art. `template-add` now adds that
file with the panel kit, and `::dlvaUI` counts as provided by `00_panel_kit`.

Second follow-up: re-synced to templates PR #5 (the DLVA UI framework) and PR #6 (its settlement, army, mercenary
and battle report panels). The kit core now loads the rest of the framework: `script/dlva/{ui_registry,map_layers,
models,battle_stats}.nut`, `script/ui/dlva.nut` and `script/ui/dlva/*.nut` (12 files, `templates.framework_files()`).
`template-add` writes them with the panel kit, and `::dlvaUIReg`, `::dlvaMap`, `::dlvaModel` and `::dlvaBattle`
count as provided by `00_panel_kit`. None of the framework has run in game yet.

- `twex script templates|template|template-add` (and the MCP tools, and the window's Script templates page)
  take `--game m2ex|rex` (default m2ex). `template-add` writes the modules into `script/<set>` and always
  adds the loader. A template asked for in the wrong set says which set has it.
- The REX set was checked name by name against REX's generated api.d.nut on John's PC (that file comes from
  the private engine source and stays there). None of it has been played in game; its example data rows are
  still the Medieval II ones.

## 2026-12-21 — Claude — the crash file, tested on Windows with the real game

Asked by John. On his PC (M2EX from Steam, main at 4c30eb3) `twex game-watch` and `twex play --start` both
put the file on the desktop. M2EX.exe started directly from TWEX's Python and nothing else started (no Steam
relaunch, launcher or child exe), so waiting on the exe is enough. The test was a fatal at start-up
("Animation database failed to load!"), not an access-violation crash; that and the Studio Run window are
still untested on Windows. Three fixes came from it (`tests/test_crashlog.py`):

- Triage in the file read the newest crash report in `reports/` even when it was days old. `triage` and
  `gamelog.report` take `since` now, and the crash file passes the start time.
- The game rewrites `system.log.txt` on every start. `gamelog.launch` (and the Studio Run window) copies the
  last one to `<TWEX_HOME or %APPDATA%/TWEX>/logs/<game>/system.log.<time>.txt` first, keeping the newest
  10; the crash file names the copy.
- Started and Ended are the game's real start and exit, not start minus 2 s and the time the file was
  written; the file name uses the exit time.

## 2026-12-21 — Claude — save plans show changed lines; check against a known-good copy; mod-diff

Asked by John: items 1, 2 and 6 of the suggested TWEX improvements, built on the Codex branch.

- Every save plan's preview lists the exact lines each file gains and loses (`- old` / `+ new` under
  `@ line N`; binaries get sizes and how many bytes differ). `plan_dict` gives each change `lines`;
  the map editor's `studio_plan_save`, its save review dialog and the browser edition's review list
  show them too. Module `twex.studio.edit.linediff` (standard library only). tests/test_plan_lines.py.
- `check`/`triage --baseline GOOD_COPY` (MCP `baseline`, window Baseline field): each finding says
  `in_baseline`; the report counts the new ones and the baseline's that are gone; triage's do-first
  list and the exit code count only new ones. descr_regions.txt's short wasteland record (name,
  `wasteland`, colour) is now read by `twex.formats.regions`; wastelands aren't reported as missing a
  settlement, and wastelands sharing a colour are a warning. Whether the engine accepts shared
  wasteland colours is not confirmed. tests/test_baseline.py.
- `twex mod-diff OLD NEW` (MCP `twex_mod_diff`, window "What changed since the baseline"): files under
  data, units, regions, settlements, factions and characters added, removed or changed, each field
  with was and now (`twex.snapdiff`). EDB buildings and scripts are compared only as files.
  tests/test_mod_diff.py.
- Not tried on DLVA or any real mod yet.

## 2026-12-20 — Claude — TWEX reads Rome Remastered data

Asked by John, after a TWEX 1.1 run on the unpacked RR install gave 305 fatals that came from TWEX
not reading RR's formats. RR data is read as REX data (game `rex`) with a Rome Remastered flag
(`twex/rr.py`: `signals`, `is_rr`, the list of RR's own files and the ones it changed).
Formats come from Feral's guides and example mods (github.com/FeralInteractive/romeremastered);
`tests/test_rr.py` uses files written for the tests, none copied from the game.

- `formats/feraljson.py` reads Feral's JSON-like files (`;` comments, trailing commas, bare
  `"key": value` runs, members inside lists). It reads every JSON file in Feral's example mods.
- descr_sm_factions.txt in JSON: `moddata.parse_sm_factions` (fields under the old names: culture,
  symbol, rebel_symbol, loading_logo, standard_index, tags), the simulator's reader (hordes too) and
  `cai.faction_order`. An unreadable JSON file is `factions.rr_unreadable` with its line. The map
  editor's faction steps refuse the JSON file rather than break it.
- EDU: `voice_indexes`, `rebalance_statblock` (the lines after it are `Unit.rebalance`, a second
  stat set; readers use the first), `general_unit_upgrade "event"`, `infinite_ammo`, `inexhaustible`,
  9 officers. For RR data they are read; for plain REX data they are `ex.unit_line_rr` (REX stops
  there). `ex units` on RR data says how many units use them.
- descr_model_strat.txt: `no_variation` lines, `model <faction>, <ethnicity> <path>`. For RR data,
  no `strat.no_indiv_range` and unfound model files are one `strat.model_files_packed` note (RR
  packs its character models). descr_skeleton_feral_overrides.txt adds skeleton types.
- `twex detect` adds `rome_remastered` and its reasons; `twex files catalogue --game rr`;
  `files mod` on RR data counts RR's own files (and .json) as read. `script convert --game rex`
  on a script inside RR data uses the converter's `rr-text` profile.
- Checked against the Pontus test builds (REX 4fb3cf725, M2EX e00a81ef5, Dec 7) by their exe strings:
  both already name infinite_ammo, inexhaustible, general_unit_upgrade_event, ignore_registry,
  no_building_tagged, classification, display_string and merchants; neither names voice_indexes,
  rebalance_statblock, no_variation, pbr_texture, any .json or feral_ file, descr_campaigns,
  faction groups, is_toggled or extra_*_points. So on REX data those are flagged (`ex.unit_line_rr`,
  `strat.rr_line`) and the rest pass.
- NOT VERIFIED on the RR install itself (not reachable from here): re-run `twex check` on it and
  compare with the 305 fatals. The `no_indiv_range` and packed-model choices are inferred from RR's
  shipped files loading in the game. Not done yet: readers for data_controlled_*.json,
  descr_campaigns.txt, EDB `tags`/`alias`/`is_toggled`, descr_faction_groups.txt and the other
  files in `rr.FILES`.

## 2026-12-20 — Claude — the TWEX Agent for Codex in the repository

Asked by Ian: add the Codex adapter's source (TWEX-1.7.0-Codex-Agent-EMBT.zip) and fix it as the
Claude plugin was fixed. It is in `codex-agent/`, without the 96 MB Windows runtime.

- `codex-agent/sync.py` makes the Codex agents and the twex-modding skill from the Claude plugin.
  It reproduces the bundle's files byte for byte except `twex-modder.toml`, which now has the
  hand-edit undo (`agent-<date>_<session>`) and never-invent-names lines the Claude lead got.
  `tests/test_codex_sync.py` fails when they drift and runs the adapter's own tests.
- The hook already wrote `edits.json` and stopped font-list edits; its refusals for descr_strat and
  battle_models.modeldb now give the Claude guard's reasons.
- `bin/`, the tests and `install.py` work from the repository (`../src`, the running Python).
  `build_bundle.py RUNTIME OUT.zip` builds the Windows bundle; it was tried with a stand-in runtime
  only, not with a real Windows Python or in Codex.

## 2026-12-21 — Claude — browser edition on a full-size mod

Asked by John: test the browser edition on a large map and in Firefox and WebKit, then fix what broke.

- Tested in headless Chromium on a generated DLVA-sized mod (4080 x 2040 map, 1,800 provinces, 45,000 files):
  open about 6 s, every view, zoom, selection, province list, Check map (7 s), fix, review, ZIP and undo all
  work, with no page errors. The browser's Python holds about 1.7 GB for a map this size.
- Fixed: reopening a mod kept every earlier copy (about 600 MB each) because a session and its map refer to
  each other and Python's cycle collector doesn't run for a few large arrays; the 4th open failed with a
  garbled JSON error. `bridge.free()` now runs after open, discard and the new `Web.close()`
  (`tests/studio/test_web.py`); reopening six times now stays at 1.7 GB. `discard` also gives the renderer
  the new map. Running out of memory now says so instead of showing a JSON error (not forced in a browser).
- Not done: Firefox and WebKit (Playwright's browser downloads were blocked in the cloud session), the
  browser's own folder picker, iPad/iPhone memory limits. Test kit: the project's `browser-test` folder.

## 2026-12-20 — Claude — fixes from the first outside test; TWEX:EMBT; the browser edition

Asked by Ian, after Fumantze's test of 1.1.0 with the agent: the repository became TWEX (it was M2EX
Studio; now KingSav3ge/TWEX-EMBT), and the tool is "Total War Extended: Engine & Mod Building Tool".

- The test's crash (`Unrecognised font type: map_names_fallback`) came from an agent hand edit, and
  `twex undo` couldn't take it back. Now `save.history` lists each agent session's
  `.twex-agent-backups` as `agent-<date>_<session>` and undo restores it (`tests/test_agent_undo.py`);
  the guard asks before font-list edits; triage names the file and line behind an unknown font type
  (`tests/test_unknown_names.py`); the window's dry-run note names its Save button.
- Still open from that test: an error about the `descr` unit files the tester thinks is wrong; we need
  the exact message.
- `web/`: M2EX Studio's browser edition (its claude/web-edition branch, 6768d56) moved onto
  `twex.studio`. `engine.zip` holds `twex/__init__.py` and `twex/studio` without its window and plugins.
  It runs from the zip alone under ordinary Python with Qt blocked (`tests/studio/test_web.py`), and
  in headless Chromium (Playwright, Pyodide 314.0.8 from jsDelivr) on a small test mod: it opened, showed
  every view, Check map found a planted black height, the fix applied and the ZIP downloaded, with no
  page errors. Not yet tried on a full mod, in other browsers, or with the browser's own folder picker. Its two engine fixes for a 32-bit, threadless Python
  (`studio/edit/connect.py`, `studio/formats/tga.py`) came with it.

## 2026-12-20 — Claude — 1.1.0 (animation part): models, campaign map, skeletons.dat, Blender

Asked by Ian: "Build them into TWEX" (the four animation gaps 1.0.0 listed). Another thread owns the rest of
1.1 and the final README and zips; it merges this tree. [CHANGELOG 1.1.0](CHANGELOG.md#twex-110-the-animation-part) has this part.

- `src/twex/anim/`: `mesh.py` (.mesh Boost archive read/write, problems, skinning), `casgeo.py` (.cas
  geometry: rigid/flexi/weighted, posed), `strat.py` (descr_model_strat.txt, map slots), `skelpack.py`
  (skeletons.dat record read/write, derive from text, strike/defence tables, compare), `bridge.py` and
  `blender/twex_anim_bridge/` (the add-on; `helpers.py` holds its sums without bpy), `api_more.py` (actions).
  Strat checks run inside rule group `anim` (`strat_checks`).
- CLI 11 new `anim` commands (28), MCP 11 new tools (135 `twex_*`), window: Model row in Clips, tabs Campaign
  map, Skeleton pack, Blender. Version 1.1.0 in code; tests/test_anim_more.py (23).
- 1.1.0 gap work (2026-12-20): sound, texture, lang, battles, saves, release, cfg, crash-dump, files,
  tools; mod chains; agent 1.7.0 (Foreman, five supervisors and the AI lead, 25 helpers). See
  CHANGELOG 1.1.0; tests/test_gaps_110.py. Not run on Windows or in game.
- UNTESTED: skeletons.dat writing until `twex anim skelpack-verify` is run on a game copy with its own
  descr_skeleton.txt, clips and skeletons.dat. Likely differences listed in skelpack.UNSURE.
- Next: run skelpack-verify on the game's files; open a real .mesh and strat .cas; run the add-on in Blender.

## 2026-12-20 — Claude — 1.0.0: battle animations

Asked by Ian: "Animation editing" as the 1.0 addition. [CHANGELOG 1.0.0](CHANGELOG.md#twex-100-battle-animations) has the list,
[docs/ANIMATION.md](docs/ANIMATION.md) the guide.

- `src/twex/anim/`: `cas.py` (.cas read/write/changes/pose), `skeleton.py` (descr_skeleton files read as the
  engine reads them, line edits), `pack.py` (pack.idx/.dat, skeletons.idx/.dat, unpack, clip pack writer and the
  engine's clip derivation), `survey.py` (which route, which files), `check.py` (rule group `anim`), `api.py`
  (the actions), `engine_scan.py` + `data/anim_names.json` (slot words from the engine at 51f3291).
- CLI `twex anim` (17), MCP `twex_anim_*` (16; 124 in all), window `gui/anim_page.py` (Animations page with a
  stick-figure preview), fix `anim.fix_options`. Agent 1.5.0: twex-animator, references/battle-animations.md.
- Unconfirmed until a real file is read: the skeletons.dat bone record (28 bytes + 48-byte matrix + name) and
  whether its resting places are stored scaled; real exporter .cas files (version, name lengths with NUL).
- Engine note for the M2EX team: the descr_skeleton reader doesn't step past the number after `-prob`, so
  nothing after it on a line is read (ANIM_DB_BASE::read_parameters).
- Next: read the game's own pack.dat and skeletons.dat (and DLVA's), open TWEX-made .cas in the game, and try
  a mod clip pack layered over the game's.

## 2026-12-20 — Claude — 0.9.0: the 0.8 gaps filled

Asked by Ian: "Build them into TWEX" (the rows of 0.8.2's "What is not here yet").
[CHANGELOG 0.9.0](CHANGELOG.md#twex-090-the-gaps-filled) has the list.

- `formats/lzo.py` (LZO1X encoder; pack3 blocks compressed by default), `formats/strings.py` (.strings.bin
  writer from the engine's reader), `mod.py` reads the game's packs through M2EX Studio's pack reader into
  `<settings>/pack-cache` (TWEX_PACKS=0 off).
- `script/templates/` (Ian's templates, unchanged: script/m2ex 67, script/rex 61, the loader script/modules/00_compat.nut), `script/templates.py`, `script/nutcheck.py` (the three
  checkers, ported; same output as the originals on all 68 files).
- `engine/testpacks.py` (testing hub format, scan, report), `vendor/data/features.tsv`.
- `vendor/m2tw_modding/` (14 Build Tool modules, unchanged), `engine/modding.py` (their CLI restated; mod
  writes through TWEX's save plan via a scratch copy), `engine/branches.py` (branch repo, branches,
  worktrees, remote build over SSH).
- CLI: `archive strings-build`, `script templates|template|template-add|lint`, `testpack ...`, `features`,
  `engine mod-*|add|edit-data|trigger-add|branches|branch-*|remote-build|vm-check`. MCP 108 tools. Window:
  Script templates, Test packs, Engine edits pages. TWEX Agent 1.4.0.
- Next: load a TWEX-built compressed pack and a compiled .strings.bin in the game; compile a branch with an
  `engine add` condition on Windows; try `engine remote-build` against a real Windows VM.

## 2026-12-20 — Claude — 0.8.2: the two 0.8.1s merged

Two 0.8.1s were made the same night on 0.8.0 (AWiTW and DLVA threads); the coordinator asked for one
merge. [CHANGELOG 0.8.2](CHANGELOG.md#twex-082-the-two-081s-in-one) has the list.

- Simulator: the AWiTW part keeps the name `cai` (on by default, decides wars and peace from each label);
  the DLVA part is now `cai_scale` (off by default; runs only with `cai` off, otherwise its part line says
  why). `twex sim ... --with cai_scale --without cai` gives the DLVA version's behaviour. `--with` is new.
- Both sets of fixes are kept: counters set by historic events and named in script strings, bai-set
  per-difficulty values, attribute typo advice, building levels with commas, globals via atof.
- Git history (container work copy): 9996b25 0.8.0; branch awitw 0.8.1 (c0f92d3..36d11d7); branch dlva-081
  (the DLVA zip as one commit); merge-082.
- Next: fit one of the two readings to real campaigns (both sets of baselines have sheets with empty columns
  for in-game numbers) and retire the other.

## 2026-12-20 — Claude — 0.8.1 (AWiTW version): campaign AI in the simulator; baselines

Asked by Ian (AWiTW work): simulations for every faction on every AI preset, and baselines kept as test data
to compare the simulator's formulae with the game. [CHANGELOG 0.8.1](CHANGELOG.md#twex-081-two-versions-both-built-on-080) has the list.

- `sim/cai.py` (CaiMixin): the part `cai` asks each faction's label (cai_eval) about its neighbours, enemies
  and the rebels each turn; wars, peace, warmth, garrisons and attack edges follow. Numbers in SimConfig
  `cai_*`. World holds `labels` (faction -> label dict), `cai_globals`, `cai_orders`; FactionState.ai_label.
- `sim/baseline.py`: `baseline()`, `compare()`, `sheet_csv()`; format `twex.sim-baseline/1`. CLI
  `sim baseline`, `sim baseline-compare`; MCP `twex_sim_baseline`, `twex_sim_baseline_compare`; window
  Simulate > Baselines.
- Fixes: historic events set counters (ex/counters.py); attribute typo advice (ex/units.py); globals via
  atof (ai/cai_eval.py); two check messages.
- Next: fit the `cai_*` numbers and the economy against Ian's real campaigns (the baseline sheets have empty
  columns for that); run the link_faction_ai lines of the campaign script.

## 2026-12-20 — Claude — 0.8.1 (DLVA version): the simulator reads the campaign AI

Asked by Ian (DLVA thread): run simulations for every faction on every AI preset, and keep the results
as test data to compare TWEX's simulation with real play. The simulator ignored campaign AI labels, so
presets gave identical campaigns. [CHANGELOG 0.8.1](CHANGELOG.md#twex-081-two-versions-both-built-on-080) has the list.

- `src/twex/sim/cai_bridge.py` (part `cai`, `cai_scale` since 0.8.2): label survey -> factors on war, peace, alliances and
  betrayal; religion preference for labels naming religions; cached by file hash. Wired into
  `engine.diplomacy`, `engine.campaign` and `society.offers`.
- Fixes: `ai/bai.py` set_values replaces a single value when per-difficulty children are written;
  `ex/counters.py` reads `descr_events.txt` historic events and script string names.
- DLVA baselines from this version are in `/mnt/project-files/sim-baselines/dlva/` (seeds, presets,
  per-faction medians, and a sheet for in-game numbers).
- Next: fit the factors against real DLVA campaigns once Ian fills the sheet; follow scripted label
  changes (DLVA's `dlva_ai_reigns`); battle AI presets have no effect in the simulator (no tactical
  battles), say so wherever presets are compared.

## 2026-12-20 — Claude — 0.8.0: engine additions; the TWEX Agent

Asked by Ian: "build in what we can" from the M2EX/REX gap analysis, rewrite the documents to
present TWEX as a new tool built from its sources, rename the agent to the TWEX Agent (helpers
too) and give TWEX's other systems helpers. [CHANGELOG 0.8.0](CHANGELOG.md#twex-080-engine-additions) has the list,
[docs/EX.md](docs/EX.md) the guide.

- `src/twex/ex/`: `scan.py` reads the engine's parsers into `ex/data/engine_catalogue.json` (run
  `twex ex catalogue --engine-source CHECKOUT --save` on a newer engine; the shipped file came
  from KingSav3ge/m2tw at 51f3291, facts only); `switches.py` (the two switch files), `units.py`
  (EDU additions), `senate.py` (REX senates), `counters.py` (event counters, pools, capability
  words), `scriptapi.py` (the generated Squirrel/Lua API, copied into the user's TWEX folder,
  never shipped; script checks), `check.py` (rule group `ex`), `api.py` (the actions).
- CLI `twex ex` (14 commands), MCP `twex_ex_*` (14 tools, 82 in all), window `gui/ex_page.py`
  (Engine additions page). `check/__init__.py`: battle models from `descr_model_battle.txt` when
  `model_battle_source` is `text`.
- Agent 1.3.0: the folders and names are `twex-*` now (`agents/twex-agent/plugins/twex-agent`),
  seven new helpers, twex-cai-designer and twex-bai-designer under twex-ai-tuner, and
  `references/engine-additions.md`; tool map 0.8.
- Not built from the gap analysis, and why: ethnicities and looks beyond a name check, small-mod
  layering, landmarks, aerial map files, water and sound, custom battle categories, monsters,
  REX's battle look, descr_character, the city viewer and engine-side tools (each needs its own
  format work or the running game); naval queues are covered only by the switch and capability
  checks.
- Found on DLVA: see CHANGELOG 0.8.0. Not run on Windows or in the game.

## 2026-12-20 — Claude — 0.7.0: campaign AI and battle AI

Asked by Ian: "Start building it" (BAI and CAI editing), and that CAI and BAI building be "very
capable and detailed, creating CAI profiles for factions, CAI Presets. Same goes for BAI."
[CHANGELOG 0.7.0](CHANGELOG.md#twex-070-campaign-ai-and-battle-ai) has the list, [docs/AI.md](docs/AI.md) the guide.

- `src/twex/ai/`: `schema.py` (the engine's fields, globals, personas), `cai.py` (read and edit
  `descr_campaign_ai_db_ex.xml`, keeping text), `cai_eval.py` (the engine's decision rules: explain,
  survey, compare, unreachable entries), `presets.py` (CAI and BAI presets and their settings; the
  numbers are TWEX's own), `bai.py` (`config_ai_battle.xml`: what the engine ends up reading),
  `formations.py` (`descr_formations_ai.txt` for both games), `manage.py` (files, label use,
  profiles), `check.py` (rule group `ai`), `api.py` (the actions). `formats/xmlspan.py` is a small
  XML reader that keeps positions so edits touch only their lines.
- `ai/data/bai_settings.json` came from `ai/engine_scan.py` run on Pannoniae/m2tw at 51f3291 (paths,
  types and defaults only). Run it again on a newer engine to refresh it.
- Window: `gui/ai_page.py` (Campaign AI and Battle AI pages). CLI `twex ai`, MCP `twex_ai_*`.
- Agent 1.2.0: `twex-ai-tuner` and `references/campaign-and-battle-ai.md`; the tool map is 0.7.
- Found on DLVA (read-only copy, 2026-12-15 snapshot), worth fixing there: 103 of 152 labels have
  entries that can never be reached because an earlier entry matches every situation (for
  example `asc_abbasids` invasion 20 and 21 hidden by 19); the file lacks the engine's own
  `num_busy_enemies` and human-target rows; in `config_ai_battle.xml`, `15.0` for
  formed-percentage and `250.0` for unit-group-strength-tolerance aren't read (defaults 80 and 200
  apply), attack-battlegroup formation and retreat-counter are single values where the engine
  reads one per difficulty, and 71 retail settings are never read; two formations errors stop
  `descr_formations_ai.txt` (line 295 `defend_and_fire_at_will`, line 1453 `skirmisher infantry`),
  losing every formation after them.
- Next: run it on Windows and in the game; measure how presets play with the simulator or real
  campaigns; REX tested on synthetic files only.

## 2026-12-20 — Claude — 0.6.1: TWEX and the M2EX agent in step

Asked by Ian: "Sync TWEX and the M2EX Agent that now also resides within it".
[CHANGELOG 0.6.1](CHANGELOG.md#twex-061-twex-and-the-m2ex-agent-in-step) has the list.

- `src/twex/agents/twex-agent` is now twex-agent 1.1.0: its skill's tool map, references, lead,
  specialists, `/twex-agent:setup`, README and Console agent describe TWEX 0.6, and
  `TWEX-FEEDBACK.md` marks what 0.5 and 0.6 covered. The same folder is the standalone zip.
- `tests/test_agent_sync.py`: every `twex_*`, `studio_*` and `twex ...` command the agent names
  exists; the skill's tool map names every MCP tool and command TWEX has; the counts and versions
  it states are right; the agent's own `tools/selftest.py` passes. **When you add, rename or remove
  a command or MCP tool, update the tool map in the same change**, and bump the agent's version
  in `plugin.json` and `marketplace.json` (and its README title, TWEX's README and NOTICE).
- Still open from TWEX-FEEDBACK.md: `dotnet restore` and the missing vcpkg steps in the
  first-time plan, `twex script compat`, `script new`'s module pattern, no MCP tool for `play`,
  the `MOD FAILED` log rule, strat ops for armies and objects (the `studio_*` tools do them).

## 2026-12-20 — Claude — 0.6.0: the simulator's missing parts; the M2EX agent replaces the nine

Asked by Ian: "Add what's missing" to the campaign simulator, and (his upload) "This agent is to
replace the several agents that are in TWEX". [CHANGELOG 0.6.0](CHANGELOG.md#twex-060-the-campaign-simulators-missing-parts-and-the-m2ex-modding-agent) has the list,
[docs/CAMPAIGN_SIM.md](docs/CAMPAIGN_SIM.md) how the model works and what it still leaves out.

- `src/twex/sim`: `data.py` reads the files each part needs; `world.py` builds characters, fleets,
  sea links, religions, named buildings, mercenary pools; `people.py` (family, traits, agents),
  `society.py` (religion, order, revolts, emergence, hordes, diplomacy offers, the Pope, the senate,
  missions), `works.py` (buildings, recruit pools, mercenaries, fleets, the script); `engine.py` the
  turn. `config.py` `parts` switches each part; every new number there is the model's own.
- `formats/strat.py` now also reads `character_record`, `relative`, forts, the sex on character
  lines and protectorates as vassals.
- Tested on Deus Lo Vult: Ascendance (Ian's repo, the 2026-12-15 live snapshot, read-only clone):
  every part runs; 30 turns in about 9 s. Tune next: money piling up where recruit pools limit
  spending, frequent excommunication of Catholics at war with each other, early revolts.
- `src/twex/agents/twex-agent` is Ian's plugin folder unchanged; `agents/__init__.py` reads it.
  Its `TWEX-FEEDBACK.md` lists gaps in TWEX worth working through; its tool map
  (`skills/twex-modding/SKILL.md`, `references/twex-coverage.md`) still describes TWEX 0.4.0
  (brought up to 0.6 in 0.6.1).
- The old nine agents were removed (they are in 0.5.0's zip).

## 2026-12-20 — Claude — 0.5.0: M2EX Studio's map editor, an easier window, Warrior_Queen's tools

Asked by Ian: bring into TWEX what still lived only in M2EX Studio and Warrior_Queen's six
repositories, make the window easier to read, and show and edit the map as M2EX Studio does.
[CHANGELOG 0.5.0](CHANGELOG.md#twex-050-the-map-editor-an-easier-window-and-warrior_queens-tools) has the list; NOTICE.md the sources.

- `src/twex/studio` is M2EX Studio (commit 8282263) whole, with the changes NOTICE lists. Keep it
  close to the Studio, so fixes can move between the two: change only what TWEX needs, and say so
  at the top of `studio/__init__.py` and in NOTICE. Its pyflakes notes are the Studio's own.
- The Map page embeds `studio.ui.window.MainWindow` (`gui/map_page.py`); TWEX's close asks the
  editor about unsaved work. `twex map` is `studio/cli.py`. The MCP server merges the `studio_*`
  tools (`mcp/server.py`, `studio()`).
- Found while porting: 0.4.0's `.pack` v3 reader disagreed with the layout M2EX Studio reads from
  the real game packs; the Studio's layout is now read first.
- Sources read (read-only clones): KingSav3ge/M2EX-Studio @8282263; Warrior_Queen's
  m2tw-build-tool @4f1bc8d, rex-m2ex-testing-hub @6fc541a, rex-squirrel-guide @9d8295b,
  squirrel-api-documentation @5f7a6a1, rex-m2ex-menu-campaign-battle-ui-editor @f81784a,
  totalwar-script-converter @134abe5 (the vendored copies are still byte-identical).
- Not ported, and why: the Build Tool's VM pipeline (Bash and VirtualBox), its engine-source
  generators and `edit-data` (worth doing next), the testing hub's test packs and feature scan,
  the Rome HUD mock-up (positions are fixed in the exe), the converter's C++ GUI, the
  hidden-resource rewrite (C++; small, worth porting), the Squirrel guide and API viewer (web pages).
- Next steps if asked: run it on Windows; load a TWEX-built pack in the game; the items above.

## 2026-12-20 — Claude — Rovdyr's AWiTW agents folded in

169 tests passing (13 skipped, as before). See [the changelog's Rovdyr section](CHANGELOG.md#rovdyrs-awitw-agents-in-twex)
for the full list.

- Source: the nine development agents Rovdyr (Rovdyr740) wrote for A World in Total War
  (`_dev/agents` in Rovdyr740/World_In_Total_War, a private repository). It has no licence file
  (checked 2026-12-20), so nothing was copied: the facts and methods were taken and everything
  was written new. NOTICE.md lists each part.
- Checks (`check/__init__.py`, section "Rovdyr's notes"): 19 new codes and a new rule group,
  `models`. Fixes: `map.delete_rwm`, `text.delete_stale_bins` (fixes may now delete a file).
- `diagnose.py`: triage now reports the last error before the end of the log, the three
  likeliest causes with a test for each, and asks for a trace log when a crash left no errors.
- `agents/`: nine Claude Code agents, installed with `twex agents install PROJECT --save`; MCP
  tools `twex_agents_list`, `twex_agents_install`. The window has no page for them yet.
- Not verified on real files: the modeldb rules (AWiTW's modeldb is in Git LFS and couldn't be
  fetched here), the card paths, the strings-file and building-name keys, map.rwm dates. The
  mount and projectile rules were run on AWiTW's real unit list (499 units): no false findings.

## 2026-12-19 — Claude — second session: checks, editing, scripting, engine tools, window

Version 0.3.0, 146 tests passing (6 of them need the reference folders, 5 need PySide6).

### Restoring the work

```
git clone twex-studio-0.3.0.bundle total-war-ex-studio      # or: git am the .patch, or untar
cd total-war-ex-studio
python -m pip install -e ".[gui]"
TWEX_REFERENCE=<reference>/_unpacked TWEX_ENGINE_SOURCE=<engine checkout> QT_QPA_PLATFORM=offscreen \
    python -m unittest discover -s tests -t .
python -m pyflakes src/twex tests | grep -v vendor
```

`TWEX_ENGINE_SOURCE` also lets `twex script api --api-file rex` and `api-diff` find each
engine's own generated API file.

### The engine repository

- `Pannoniae/m2tw` still answers "not found". The owner's private fork **KingSav3ge/m2tw**
  (default branch `2022`) was readable, but only one file at a time through the GitHub API of
  the session; `git clone` failed for want of a token.
- Read that way, into a `reference/KingSav3ge_m2tw` folder: `docs/`, `build.py`, `util/*.py`,
  `data_shared/script`, the text files of `data_m2tw` and `data_rtw` (with the Barbarian
  Invasion and Alexander overlays), and `docs/scripting/generated/{m2,rtw}`.
- **Not read: `src/`, the solutions, binary data, history.** No engine change was made.
- The data trees are overlays on the retail games: campaigns, Rome's faction file and
  Medieval II's building file are there; `descr_regions.txt`, the unit files and the map
  images are not.
- With a token: clone it, run `twex engine source` on it (it should then pass), and redo
  [docs/FIELD_NOTES.md](docs/FIELD_NOTES.md) with a complete game folder as base data.

### What was added

| Part | File | Origin |
|---|---|---|
| Service layer | `src/twex/actions.py` | new; the CLI, MCP server and window call only this |
| Checks and fixes | `src/twex/check/`, `formats/moddata.py` | rules from the testing hub's `rex_data_lint` and the Studio's Check map, rewritten for both games |
| Campaign operations | `src/twex/edit/ops.py` | new, over the ported editor |
| New mod | `src/twex/modnew.py` | new; M2EX launcher after the Studio's |
| Game log | `src/twex/gamelog.py` | ported from M2EX Studio, REX added |
| Scripting | `src/twex/script/` | new wrappers over the carried files |
| Carried files | `src/twex/vendor/` | Warrior_Queen's converter, vocabulary, API file, build matrix; unchanged, licences beside them |
| Engine | `src/twex/engine/` | new, following the Build Tool, the testing hub and the engine's build docs |
| Window | `src/twex/gui/` | new, PySide6 |
| CLI, MCP | `src/twex/cli.py`, `mcp/server.py` | rewritten over `actions`; 29 tools, 8 able to write behind `save` |

### Verified, and how far

- The strat lint and the campaign, faction, script and file rules: on the engines' four
  campaigns and the REX example mod, with no fatal or error findings.
- Campaign edits: on the engines' Rome and Medieval II campaigns; `diff` shows only the lines
  meant.
- Fixes, save, history, undo: on a deliberately damaged copy of the example mod.
- **Only on the test mods:** the region, unit, model and building rules; real map adjacency
  in the simulator; the M2EX unit-name rule.
- **Not at all:** anything in a running game; any build; install onto a real game folder;
  the log reader on a real REX log (its patterns come from M2EX logs).
- The first session's "Not verified" list below still stands, except that real M2EX and REX
  campaign files have now been read and edited.

### Deus Lo Vult: Ascendance

The owner's M2EX mod, `KingSav3ge/Deus-Lo-Vult` (839c9d4, clones without a token; its map
layers are Git LFS pointers). Use `snapshots/20261215/live-mod` as the mod folder: it is the
installed mod's text. It is the best real test there is; its first check exposed four reader
faults, all fixed (see the field notes), and `twex check` on it should stay at 0 fatal. Its
scripts are in `snapshots/20261215/live-script` (57 modules), not yet run through
`script check`. Treat the clone as read-only: change the mod only on a copy and only when asked.

### Added after the first hand-over of 0.3.0

`check` groups `map` and `refs`; the fix `strat.list_unlisted_factions`; unknown conditions in
campaign scripts; `twex sim diff`; `twex port-report`; 31 MCP tools. The window has no
buttons for `sim diff` or `port-report` yet. Large Git LFS files of a public repository can
be fetched without git-lfs through the batch API (`<repo>.git/info/lfs/objects/batch`); do it
into a scratch copy, never into the reference clone.

### Ready for the first complete REX mod

A REX mod is expected next. Rome's rules from `rex_data_lint` are all in now, and are clean on
the engine's Rome data and the example mod, but no complete Rome data set has met the unit,
model, building, map and reference rules. Do as was done for Deus Lo Vult: clone read-only,
run `twex check` untouched, and treat every fatal finding on a mod that runs as a reader fault
until shown otherwise. Things to look at first: Rome's `descr_win_conditions.txt` (positional;
not checked yet), `descr_regions.txt` without religions, `descr_model_battle.txt` model names
against `soldier` lines, PAK archives if the mod ships any (`twex archive list` - the first
real archive the reader will have seen), and a `system.log.txt` from REX for the log reader.

`twex archive` reads `.pack` v3/v4 and `.pak`; `python-lzo` (pip) is only needed by one test
that compares the pure-Python LZO decoder with the reference library.

### Easy to trip over

- A mod checked without base data reports few findings because few rules can run. Read
  `files_not_found`.
- The shipped `api.d.nut` is 764 members behind the engine's Medieval II file, and the two
  ports' files differ (75 members one way, 7 the other). Prefer the port's own file.
- Whether the EX engines need UTF-16 strings files is unconfirmed; the finding is a warning.
- Barbarian Invasion and Alexander campaigns carry header lines the original Rome doesn't
  (`options`, `road_level`, `show_date_as_turns_remaining`, `ai_do_not_attack_faction`).
- Rome's mod folder sits in the game folder (`REX.exe -mod:name`); Medieval II's sits in
  `mods` and starts through a `.cfg`. `games.py` holds this; don't spell it out elsewhere.
- The window does its work on the window thread: a long `sim batch` freezes it until done.
- `/workspace/_scratch_fresh_start` in the sandbox was an abandoned start; it is not part of
  the project.

### Still open (owner)

- Where the repository lives and its final name. Nothing has been pushed; the session had no
  push credentials.
- Whether Warrior_Queen and Pannoniae have been told.
- M2EX Studio's repository still has no licence file.
- A token that can clone the engine repository, and a machine that can build it.

### Next steps, in order

1. Complete game data as base: rerun the field notes; fix what the unit, region and building
   rules get wrong on real files.
2. `.pack` and `.pak` readers (the engine's `docs/pack_formats.md` specifies them), so base
   files come out of the archives.
3. Port the Studio's map modules (`formats/hgt.py`, `game/regions.py`, `edit/mapdoc.py`, the
   map half of save) as an optional extra, then its map rules; or first a bridge passing its
   35 MCP tools through.
4. Run the game: launcher, headless load test, log markers (Build Tool), stamped with
   `engine status`.
5. Run a build plan: on Windows directly; on Linux through the Build Tool's VM pipeline.
6. `m2tw-modding`'s catalog, validate, render, insert and apply.
7. The API checker in full, the three Script Templates checkers, a text-script linter.
8. Refresh the carried API file per port.

## 2026-12-19 — Claude — first session: map, plan, simulator, first ports

Version 0.2.0, 61 tests passing (4 of them skip without the reference example).

### Restoring the work in a new session

The project has its own git history and has not been pushed anywhere. Three equivalent copies
were handed over; use one.

```
# 1. the bundle: an exact copy of the repository, history and hashes included (preferred)
git clone twex-studio-0.2.0.bundle total-war-ex-studio

# 2. the patch series: every commit as a mail-format patch, onto an empty repository
mkdir total-war-ex-studio && cd total-war-ex-studio && git init -b master
git am ../twex-studio-0.2.0.patch

# 3. the tarball: the working tree with its .git folder
tar xzf total-war-ex-studio-0.2.0.tar.gz
```

Then check it:

```
cd total-war-ex-studio
python -m pip install -e .
python -m unittest discover -s tests -t .        # 61 tests, OK
twex --text about
```

### Restoring the reference clones

Read-only, in a `reference` folder beside the project, never inside it and never pushed to.
Commits as reviewed:

| Repository | Commit |
|---|---|
| KingSav3ge/M2EX-Studio | 8282263 |
| KingSav3ge/M2EX-Script-Templates | 5a7cadd |
| unlimited-fun-ship-it/m2tw-build-tool | 4f1bc8d |
| unlimited-fun-ship-it/totalwar-script-converter | 134abe5 |
| unlimited-fun-ship-it/rex-squirrel-guide | 9d8295b |
| unlimited-fun-ship-it/rex-m2ex-menu-campaign-battle-ui-editor | f81784a |
| unlimited-fun-ship-it/squirrel-api-documentation | 5f7a6a1 |
| unlimited-fun-ship-it/rex-m2ex-testing-hub | 6fc541a |
| Pannoniae/rex (public docs, not the engine) | 359e21c |
| **Pannoniae/m2tw (the engine)** | **never obtained: private** |

The one real campaign file used in tests is the REX docs' example mod. To switch those four
tests on:

```
mkdir -p reference/_unpacked
unzip reference/rex/docs-site/public/example_mods/hellenic_league.zip -d reference/_unpacked
TWEX_REFERENCE=$PWD/reference/_unpacked python -m unittest discover -s tests -t .
```

### First thing to do with the new credentials

1. `git clone https://github.com/Pannoniae/m2tw reference/m2tw` (branch `2022` is the one the
   Build Tool builds). If it still fails, the token lacks read access to that repository.
2. Read it before writing anything for the engine track: `build.py`, `docs/HOW_COMPILE.md`,
   `romans.sln`, `medieval2.sln`, `data_rtw/`, `data_m2tw/`, the script-docs generator
   (`--generate-script-docs`), and where `descr_strat.txt` and `descr_regions.txt` are parsed.
3. **Check this project's format readers against the engine's own parsers.** Everything about
   file formats here came from documentation, one example mod, M2EX Studio's code and general
   knowledge of the games, not from the engine source. The list under "Not verified" below is
   where to look first.
4. `data_rtw/` and `data_m2tw/` give complete vanilla campaigns for both games: run
   `twex campaign`, `twex sim run` and the `edit/strat.py` round trips on them. That is the
   first real test with a map and a unit file, and the first real M2EX campaign file at all.
5. Never commit a token, and never write into or push to the reference clones.

### Decisions made by the owner (Ian Cameron, KingSav3ge)

- **Licence:** CC BY-NC-SA 4.0 plus source availability, Warrior_Queen's terms, for the whole
  project ("Adopt her terms"). M2EX Studio code comes in under them on his direction. M2EX
  Studio's own repository still has no licence file.
- **GUI toolkit:** PySide6.
- **Audience:** the M2EX/REX teams for engine work, and modders starting from nothing as M2EX
  Studio allows. Both are first-class.
- **Working style:** short status updates during long work; plans without dates.

### Still open

- Where the repository will live, and its final name. Nothing has been pushed.
- Whether Warrior_Queen and Pannoniae have been told about the project. The licence allows the
  use; a heads-up is courtesy, and Pannoniae's docs repository has no licence, so only facts
  were taken from it, no text.

### What exists

| Part | File | Origin | State |
|---|---|---|---|
| Game profiles | `src/twex/games.py` | new | M2EX and REX differences in one place |
| Read-only readers | `src/twex/formats/{strat,regions,units,tga}.py` | new | Both games; used by the simulator and `twex campaign` |
| `TextDoc` | `src/twex/formats/text.py` | M2EX Studio, unchanged | Byte-exact round trip checked on 563 real files |
| Save, history, undo | `src/twex/save.py` | M2EX Studio, trimmed | Generic part only; refuses paths outside the mod |
| `descr_strat.txt` editor | `src/twex/edit/strat.py` | M2EX Studio, extended to REX | Library only; changes marked `twex:` |
| Mod layout | `src/twex/mod.py` | new | Mod folder plus an optional base data folder; game detection |
| Campaign simulator | `src/twex/sim/` | new | Single runs, batches, what-if overrides |
| CLI | `src/twex/cli.py` | new | about, detect, campaign, sim run/batch/config, mcp |
| MCP server | `src/twex/mcp/server.py` | new | 6 read-only tools, no dependencies |

No command or MCP tool writes to a mod yet. The save and editing code is tested but not wired
to anything.

### Not verified: treat as assumptions

- **The simulator is a model, not the engine.** Its economy, growth, recruitment, AI and battle
  numbers are my defaults (`sim/config.py`), fitted to nothing. It is useful for comparing one
  start with another and says so in every result.
- **Settlement population thresholds** in `games.py` (400, 2000, 6000, 12000, 24000) and the
  rule that REX recruitment drains population while M2EX does not are from memory of the games.
- **REX relationship numbers:** 600 and above is read as war, 100 and below as allied. 600 as
  war matches the example mod; the allied cut-off is a guess.
- **Military AI names** and their aggression (`attack_ratio` in `sim/config.py`) are a guess.
- **`map_regions.tga` reading** has only been tested on small synthetic maps: no real map was
  available. Large maps will be slow in pure Python (a NumPy path is the fix).
- **M2EX file handling** has only been tested on synthetic files and on M2EX Studio's own
  parser logic. No real M2EX mod was available in this session.
- **Where the cost multipliers go** in the header follows the REX/M2EX documentation page, not
  the parser.
- **Nothing has been run in either game.**

### Things learned that are easy to trip over

- `gh` was not installed here; plain `git clone` worked for public repositories.
- REX character lines have no sex and carry an empty field before `x`
  (`..., age 47, , x 89, y 82`). M2EX Studio's lint flagged that as an error and its character
  writer would have inserted `male`. Both are handled in `edit/strat.py`.
- `character sub_faction <faction>, Name, kind, ...` lines exist in real REX files (30 of 177
  characters in the example). The Studio's parser took `sub_faction x` for the name; fixed here,
  and worth reporting back to M2EX Studio.
- M2EX puts the campaign script's file name on the line after `script`.
- A settlement passed to another faction keeps its `faction_creator`; that is correct.
- M2EX Studio's save history lives in `.m2ex-studio/history`; this project uses
  `.twex/history`. They do not see each other's saves yet.
- M2EX Script Templates has 67 modules. `api.d.nut` has 86 classes and about 950 functions.

### Next steps, in order

Follow [docs/PLAN.md](docs/PLAN.md). The immediate ones:

1. **Engine source** (new credentials): the five items under "First thing to do" above.
2. **Wire up editing** (Step 1.4 and 1.6): a session object holding open documents with undo,
   then `twex strat ...` commands and MCP tools that edit, show a save plan, save and undo a
   save. Port `m2studio/mcp/session.py` and `campaign.py` for this. Move `twex campaign` and
   the simulator from `formats/strat.py` onto `edit/strat.py` so there is one strat parser.
3. **Rest of the mod core** (Step 1.3, 1.5): `formats/tga.py` writer with RLE, `hgt.py`,
   `pack.py`, `modeldb.py`, `stringsbin.py`; then `game/regions.py`, `terrain.py`,
   `names.py`, `mercs.py`, `moddata.py`; then `edit/mapdoc.py` and the map-document half of
   save. These use NumPy and Pillow: make them an optional extra (`pip install twex-studio[map]`)
   so the CLI and MCP server still start without them.
4. **Checks** (Step 2): the Studio's rules for M2EX, `rex_data_lint` from the testing hub for
   REX, one finding format, `twex check`.
5. **Start from nothing** (Step 3): `newmod.py`, `newmap.py`, generators, for both games.
6. **Engine track** (Step 4), once the source is readable.
7. **Scripting** (Step 5): converter, the three checkers, a fourth on `api.d.nut`, templates.
8. **Simulator** (Step 6): sea links, buildings from the mod's files, calibration against
   headless runs of the real game.
9. **GUI** (Step 7), PySide6, with the credits on its About screen.

### Rules that have been followed and should be kept

- Reference clones are read-only. Never modify them, never push to them.
- Nothing writes into a mod except through `save.py`; tests work on temporary copies.
- Every ported file names its origin and author at the top, marks its changes, and is listed in
  `NOTICE.md`.
- M2EX and REX differences are explicit, and both are tested.
- Small commits; tests with every change; `python -m pyflakes src tests` clean.
- Credits to M2EX Studio (KingSav3ge / Ian Cameron of T!DEMarch Studios) and the M2TW Build
  Tool (Warrior_Queen) stay prominent in the README, NOTICE, LICENSE, `twex about` and, when it
  exists, the GUI's About screen.
