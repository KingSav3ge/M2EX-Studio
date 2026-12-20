# Plan

The aim: one toolkit that the M2EX/REX teams can do their engine work with, and that a modder
can start a mod from nothing with, as M2EX Studio allows today. Both through the same core, from
a window, a terminal or an assistant.

The steps are in order. Each ends with tests passing and a commit. None has a date.

## Shape

```
core library (twex)          no window, no required dependencies
  games      what differs between M2EX and REX
  formats    read and write the games' files
  mod        find files, base data behind a mod, save plan, history, undo
  check      rules and fixes
  edit       map, campaign and data edits
  engine     source, branches, build, install, run, log
  script     campaign script, Squirrel, conversion, checkers, templates
  sim        campaign simulation
CLI (twex ...)               JSON out, exit codes
MCP server (twex mcp)        the same functions as tools
GUI                          a window over the same core
```

Two tracks share that core:

- **Engine track**, for the M2EX/REX teams: build, branch, install, run headless, read logs,
  add events, conditions and commands, compare REX with M2EX, test a change.
- **Mod track**, for modders: new mod, new map, paint, campaign, units and buildings, scripts,
  check, save safely, run, read the log, simulate.

## Done so far (0.3.0)

- Licence adopted. `TextDoc`, save/history/undo, the `descr_strat.txt` editor and the game-log
  reader ported from M2EX Studio; the editor and the log reader extended to REX.
- Readers for both games, with game detection; campaign simulation.
- One service layer (`actions.py`) under the CLI, the MCP server (35 tools) and the window.
- `twex check` with rules from the testing hub's `rex_data_lint` and the Studio's Check map,
  for both games; three automatic fixes; `triage`.
- Campaign edits as data (`strat edit`), new mods for both games, working copies.
- Scripting: vocabulary per engine, API search and comparison, the script converter, new
  module or plugin.
- Engine: source check, build plan, doctor, build stamp from the exe, install with undo.
- A first window in PySide6 with the credits on its About tab.
- Used on real files: see [FIELD_NOTES.md](FIELD_NOTES.md).
- From Rovdyr's development agents for A World in Total War (rewritten in this project's
  words): 19 more check codes (mounts, projectiles, unit cards, battle-model string lengths and
  files, strings keys, region and building names, settlement levels, character names,
  `map_heights.tga` size, ports on the coast, stale `map.rwm`), two fixes, the crash diagnosis
  in `triage`, and nine Claude Code agents (`agents list`, `agents install`).

## Step 0: decisions

1. **Licence: decided.** CC BY-NC-SA 4.0 plus source availability, Warrior_Queen's terms
   ([LICENSE.md](../LICENSE.md)).
2. **GUI toolkit: decided.** PySide6.
3. **Engine source access: partly there.** The owner's private fork (KingSav3ge/m2tw, branch
   `2022`) could be read file by file but not cloned, so docs, `build.py`, the data trees'
   text files and the generated script API were read, and `src/` was not. A full clone with a
   token is still needed for any engine change. The tool never stores a token.
4. **Repository home and name** for the new project: open. Nothing has been pushed.

## Step 1: mod core, from M2EX Studio

1. Text documents that keep encoding, line endings and untouched lines (`formats/text.py`).
   **Done.**
2. Save plan, history and undo (`save.py`), as the one way anything is written. **Done**,
   except the map-document parts (signed-height check, text twins), which come with item 5.
3. The formats: TGA writer with RLE, HGT, `.pack`, model database, `.strings.bin`.
4. `descr_strat.txt` editing on line indexes (`edit/strat.py`), with operations, a command
   and an MCP tool over it (`edit/ops.py`). **Done** for both games. Still to do: armies and
   units inside an army, campaign objects (resources, forts, watchtowers), and moving the
   simulator and `twex campaign` from the read-only model in `formats/strat.py` onto it.
5. Regions, terrain, names, mercenaries, mod data. (A reference-following reader of factions,
   cultures, units, buildings and strings exists in `formats/moddata.py`; the editors don't.)
6. The Studio's 35 MCP tools under `twex_*` names, with the old names kept as aliases. Until
   the map modules are ported, a bridge that finds an installed M2EX Studio and passes its
   `studio_*` tools through would give assistants the map editor from one server.

For each module: port, add the REX variant, test both games.

## Step 2: checks

1. `twex check` with rule codes, severities and JSON, and fixes behind a save plan. **Done.**
2. The campaign, faction, unit, building, script and file rules, from `rex_data_lint` and the
   Studio's Check map, for both games. **Done.** With the map rules (region colours on
   `map_regions.tga`, settlement and port tiles) and the reference rules (traits, ancillaries,
   resources, mercenaries, win conditions, rebels, religions) and Rome's own files, there are about 75 codes and 4 fixes.
3. Still to port from the Studio: heights and the other map layers, coastline and port
   placement, names, and their fixes.
4. The rest of `rex_data_lint` for Rome: faction fields and art, entries in the character,
   banner, loading-bar and names files, senate superfactions, clone factions, order-level
   categories, model types defined twice. **Done.** Still to do: battle-model textures, and
   land bridges from the REX documentation.
5. Run every rule on complete **Rome** data. On Medieval II they have met one complete mod
   (see the field notes); on Rome only the test mods.
6. `triage`: one report per mod, worst first, with the game's log. **Done.**

## Step 3: start from nothing

1. New mod folder for M2EX and for REX. **Done**, with a campaign copied in and a first script.
2. New map: island, picture, real world; generators.
3. Painting and map operations as commands (they already are, in the Studio's MCP tools).
4. A walkthrough in the docs. **Done** ([WALKTHROUGH.md](WALKTHROUGH.md)) as far as an edited,
   checked campaign; "loads in the game" waits on running the game (Step 4.2).

## Step 4: engine track, from the M2TW Build Tool

1. `twex engine source | plan | doctor`: **done**; they read and plan, and run nothing.
   Still to do: fetch, branches, and running the plan (on Windows directly, on Linux by
   calling the Build Tool's VM pipeline).
2. `twex run`: one launcher for people and for headless tests. The log half is done
   (`gamelog.py`, `twex log`, `triage`); starting the game and judging the load by log markers
   is not.
3. `twex engine catalog | validate | render | insert | apply | add`, from `m2tw-modding`.
4. One vocabulary catalogue. The Build Tool's generated vocabulary is carried and searchable
   (**done**); the REX reference lists and the script commands are still to add.
5. The REX and M2EX parity matrix as a command. `script compare` and `script api-diff` cover
   events, conditions and the Squirrel API (**done**); commands, EDB conditions and data files
   are still to add.
6. `twex engine status`: the installed build's commit from the exe. **Done.** Still to do:
   stamp it on every log report and simulator run.
7. `twex engine install` with undo. **Done** for unpacked packages; reading `.7z` is not.
8. Test packs in the testing hub's `pack.json` format.
9. `.pack` (v3 LZO, v4 zstd) and Rome's `.pak` readers, from `docs/pack_formats.md`.
   **Done** as `archive list` and `archive extract`; LZO is decoded in pure Python and agrees
   with the reference library. Still to do: try them on real archives; let `Mod` read base
   files from archives directly; a model-database and `.strings.bin` reader.

## Step 5: scripting

1. The converter as `twex script convert`. **Done**, with its Python implementation carried
   unchanged.
2. A checker on the engine's `api.d.nut`. **Started**: Medieval II only members in a REX
   script. Still to do: unknown members, argument counts, writes to read-only properties, and
   the three checkers of the Script Templates, all run by `twex check` too.
3. Refresh the shipped API file, per port (see the field notes: it is 764 members behind).
4. Script Templates as `twex script add <template>`, filling the data table from the mod.
5. A linter for text campaign scripts from the vocabulary: unknown events, conditions, commands.
6. The two guides linked from the docs.

## Step 6: simulation, further

1. Check the model against the game: run AI-only campaigns headless with an activity log (the
   Script Templates' `ai_activity_log.nut` already writes one), and fit the settings to them.
2. Sea links from ports, so islands and crossings count. **Done in 0.6.0** (coasts linked across
   each sea, fleets, blockades, sea battles).
3. Buildings and recruitment from `export_descr_buildings.txt`, not a cost ladder. **Done in 0.6.0.**
4. The parts of the campaign script that can be read as data: spawns, money, dated events.
   **Done in 0.6.0** for its safe subset; Squirrel scripts and descr_events are still to come.
5. Unrest, religion (M2EX) and the senate (REX). **Done in 0.6.0**, with family and traits, agents,
   diplomacy offers, the Pope, missions, mercenaries, hordes, emerging factions and forts
   ([CAMPAIGN_SIM.md](CAMPAIGN_SIM.md) lists what is still left out).
6. An engine-backed mode: the same command, played by the real game headless, for the cases
   where a model won't do.

## Step 7: GUI

1. A first window over `actions` with the credits on its About tab. **Done.**
2. The Studio's map window over the new core, with a game switch.
3. The Build Manager's screens as panels.
4. A simulation panel: run, batch and compare are there as buttons; charts are not.
5. Long jobs off the window's thread, with progress.

## Using it on real work

Done once, on copies: [FIELD_NOTES.md](FIELD_NOTES.md). To repeat with a complete game folder
and a full engine clone: the same jobs with every rule's file present, a build, a load in the
game, and one real engine change through a branch.

## New features proposed

- **Balance diff**: done as `twex sim diff`.
- **Mod doctor**: done as `twex triage`.
- **REX to M2EX porting report**, and back: done as `twex port-report` (script events and
  conditions, Squirrel API members, campaign lines). Still to add: data files and EDB conditions.
- **Engine change impact**: for an engine branch, which mods' files touch the changed feature.
- **Campaign script linter** from the vocabulary: unknown commands, events and conditions.
- **Reproducible test packs**: a mod, a seed and expected log markers, for the testing hub.
- **Mod diff and merge** at the level of units, regions and settlements, not text lines.
- **Recorded sessions**: every tool call an assistant makes, replayable as a script.
- **API drift watch**: `script api-diff` in the engine's CI, failing when a port loses a member.
- **Guess the lost list**: done as the fix `strat.list_unlisted_factions` (into nonplayable;
  factions no file defines are left for a person).
- **Check without loose files**: read the base game out of its packs (Step 4.9).
- **Session bridge to M2EX Studio**: its 35 tools through this server until the map is ported.
