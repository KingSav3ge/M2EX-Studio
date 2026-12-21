# TWEX: gaps and bugs found while building and testing twex-agent

Written against TWEX 0.4.0; checked again against TWEX 0.6.0 on 2026-12-20 for twex-agent 1.1.0, and
against TWEX 0.7.0 (campaign and battle AI) for 1.2.0.
Lines marked **Covered** or **Partly covered** say what 0.5 or 0.6 changed; every other line was
still open in 0.6.0.

Found on 2026-12-20 while reading TWEX's source against Warrior_Queen's and Ian's repositories,
and while running three sample jobs (crash triage, a campaign variant, a Squirrel module) on a
small test mod. Each line is a proposed change for TWEX, not something this plugin changed.
The agent works around each one today (see `skills/twex-modding/references/twex-coverage.md`).

## Wrong or misleading output
- **Partly covered (0.5):** `engine build --method msbuild` now builds NvTriStrip and BaseClasses
  first and names `VcpkgInstalledDir`. Still open: `engine plan`: first-time steps use `dotnet restore`; the tree uses packages.config, so it
  should be `nuget restore` (or msbuild `/t:Restore /p:RestorePackagesConfig=true`). The plan also
  leaves out `vcpkg install --triplet x64-windows-static-md` and `vcpkg integrate install`, the
  NvTriStrip prerequisite build and the VcpkgInstalledDir workaround (M2TW Build Tool BUILD-GUIDE).
- `script convert --out` tells the user to run `twex script compat`, which doesn't exist.
- `script new` writes a module with no mod gate (`::game.modName()`) and no self-start, which
  M2EX's module loader needs (M2EX Script Templates guide).
- `strat edit` rewrote the whitespace of an edited `faction_relationships` line (space to tab).
- The stale `map.rwm` check ignores `map_heights.hgt` and `descr_terrain.txt`.

## Missing
- An MCP tool for `play`; `play` and the log lookup assume the mod sits in `<game>/mods/` (REX
  builds were tested with `-mod:mods/R2`); no option to name the game folder.
- **Covered (0.5):** a CLI/MCP command for the build `run()` that exists in `engine/build.py`
  (`twex engine build --run`, `twex_engine_build`).
- `log`/`triage`: a rule for `script: MOD FAILED [modules.<name>]`, and a warning when the log is
  older than the data files it blames.
- `fix`: an ownership typo close to a known faction (`englnd` -> `england`).
- **Partly covered (0.5):** strat operations for army units (replace, remove, add), resources and
  forts. The map editor's `studio_*` tools edit characters with their armies, resources, forts and
  watchtowers; `twex_strat_ops` still has none of them.
- A line diff in write plans (`strat edit`, `fix`, `new mod`), so a plan shows the exact lines.
- Dry runs for `copy` and `undo` (both act at once), and plain-text errors with `--text`.
- **Partly covered (0.5):** `campaign` summary: diplomacy (wars, standings). `studio_faction`
  shows a faction's standings and relations; `twex_campaign` still leaves them out.
- `history`: say "no saves yet" when empty.
- MCP `twex_script_check` takes `api_file` but not `engine_source`.
- `script api`: index the `::events` hooks and the `::Campaign.current()` / `::persistent` roots the
  templates use; the shipped `api.d.nut` is the Medieval II generation, so REX answers need REX's.
- `--help`: document the exit codes (1 means findings of error or worse).
- **Partly covered (0.5):** writing `battle_models.modeldb`, EDU and EDB edits, map pixel work,
  strings `.bin`. Map pixel work is in the `studio_*` tools; reading `.strings.bin` is
  `twex_strings_bin`; the modeldb, EDU and EDB editors and importers are in the window's Map page
  only, with no MCP tool or CLI command; writing `.strings.bin` is not done.

## From a read-only check of Deus Lo Vult: Ascendance (2026-12-20)
- Severity: `do_first` says the campaign won't load with "fatal" findings that the last
  version known to start also had (cityless regions, a region colour shared by several
  "Wasteland" entries). **Covered (1.1):** `check`/`triage --baseline`, wasteland records read as
  cityless on purpose, and `mod-diff`. A rule for intentionally cityless regions, and a `--baseline OTHER_MOD`
  option that marks findings the known-good version also has, would make triage trustworthy on
  large mods.
- `files_read` lists 5 files though findings came from 10+; `files_not_found` names only
  map_regions.tga, not the other missing layers.
- Triage's launch line reads `--features.mod=mods/` (empty name) for a folder outside `mods/`.
- Wanted checks: names of deleted regions still used in scripts and text; every map layer's size
  against descr_terrain after a crop or resize; descr_strat coordinates inside the map; a
  faction's completeness across descr_names, character types, accents and banners; ai_labels
  defined in the AI database (covered 0.7: `ai.cai_label_missing`, with the rest of rule group `ai`); accent name case between EDU and descr_sounds_accents.
- A diff of two mod snapshots ("what changed since the last good start"). **Covered (1.1):** `twex mod-diff`.

## From two community scripts (Aster's plague.nut, bugaj's General Titles)
- The shipped `api.d.nut` lacks members tested scripts use on the 2026-12-07 builds:
  `::UI.onFrame`, `::UI.keyboard`, `UiCardManager.hoveredSettlement`/`selectedEnemySettlement`,
  `::game.campaign()`, `::vnv.ancillary()`, `::persistent`. Ship a newer API file, or read the
  installed engine's.
- `check --only script` on a mod with scripts but no campaign reports "read: nothing" while
  `script check` reads 31 files: say which `.nut` files each check read.
