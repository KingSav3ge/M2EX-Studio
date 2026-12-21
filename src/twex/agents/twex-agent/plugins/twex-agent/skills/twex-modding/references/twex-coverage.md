# What TWEX covers, what it doesn't, and what to use instead

TWEX is the first tool for every job. These tables list what its current release (1.2) does
not do, and where the work is done meanwhile. Run `twex_about` (or `twex about`) at the start of a
job; when a newer TWEX offers a command for a row below, use the command and not the workaround.

Since 0.4.0, TWEX has taken in M2EX Studio's whole editor (0.5: the window's Map page, `twex map`,
and the 35 `studio_*` MCP tools) and these of Warrior_Queen's tools: the M2TW Build Tool's build
sequence (`twex_engine_build`) and unattended load test (`twex_load_test`), and the UI editor's
Rome sprite sheets and menu layouts (`twex_ui_*`). It also builds archives (`twex_archive_build`),
reads `.strings.bin` (`twex_strings_bin`), and its simulator models the rest of the campaign
(0.6). Since 0.7 it reads, checks, tests and edits the campaign AI (`descr_campaign_ai_db_ex.xml`,
the descr_strat personas and ai_label), the battle AI settings (`config_ai_battle.xml`) and the AI
formations (`descr_formations_ai.txt`), with presets and profiles (`twex_ai_*`). Its decision
tester works the way the engine reads the file, but the situations come from you, not from a
running campaign, so how an AI change plays is still for the game to show. The rows those close
are gone from the tables below. Since 0.8 it reads, checks and edits what M2EX and REX added
to the game's files (`twex_ex_*`): the engine switch files, the new unit lines (dismounting,
spacing, several models per unit, replenishment), REX's senates, event counters, recruitment pools
and capability words, and it checks scripts against the engine's current Squirrel and Lua API.
Since 0.9 it compresses the archives it builds and writes `.strings.bin` (`twex_strings_build`),
its checks read the game's `.pack` archives, it ships Ian's script templates (67 for M2EX, 61 for REX) and their three
checkers (`twex_script_templates`, `twex_script_lint`), the testing hub's test packs and feature
scan (`twex_testpack_*`, `twex_feature_scan`), and the Build Tool's engine modding (`twex_engine_add`,
`twex_engine_mod_*`, `twex_engine_edit_data`, `twex_engine_trigger_add`), its branches
(`twex_engine_branch_*`) and a build on a Windows machine over SSH (`twex_engine_remote_build`).
Since 1.0 it reads, checks and changes battle animations (`twex_anim_*`): .cas clips (retime, trim,
reverse, loop, graft, join), descr_skeleton.txt, descr_skeleton_ex.txt and descr_engine_skeleton.txt
as the engine reads them, and the packs in data/animations (list, unpack to .cas, build a mod's own
clip pack). Since 1.1 it also shows a clip on the unit's model (.mesh), reads campaign map
characters (descr_model_strat.txt) and their map slots, writes skeletons.dat (untested until
`twex_anim_skelpack_verify` comes back clean on the game's own files) and sends clips to Blender and
back through its add-on. It doesn't make new motion itself; that is the animator's work in Blender.

## Data, map and UI jobs TWEX doesn't cover

TWEX writes `descr_strat.txt` (`twex_strat_edit`, and the `studio_*` campaign tools), the map
layers and provinces (`studio_*`), the AI files (`twex_ai_*`), new mods, archives, Rome UI files,
fixes and scripts. Its MCP
tools don't edit the other data files; the window's Map page does, with a person driving it.

| Job | TWEX | Where to do it |
|---|---|---|
| Edit EDU units (stats, owners, models) | checks; the engine's new unit lines (`twex_ex_units_edit`); window Map page unit editor | the window, with the user; or a line-level script |
| Edit EDB buildings, recruitment, hidden resources | checks; window Map page building editor | the window, with the user |
| Traits, ancillaries | window Map page editors; triggers: `twex_engine_trigger_add` | the window, with the user |
| Write `battle_models.modeldb` | checks (`modeldb.*`); the window's unit import appends entries, bumps the count and renames clashes | the window; else a byte-exact script |
| Import units or factions from another mod | window Map page importers | the window, with the user |
| Add a faction across all its files | `studio_add_faction` covers the campaign only; the window's *New faction* covers the rest | the window, with the user |
| Strings files | check, re-encode, stale `.bin`; window Interface > Text | |
| Load a built archive in the game | `twex_archive_build` writes pack3, pack4, pak0, pak1; none has been loaded by the game yet | test one in game before relying on it |
| Unit cards, info pictures, interface pictures | checks cards exist; window Interface > Pictures | |
| Medieval II sprite sheets, campaign HUD | `twex_ui_*` is Rome-first; the window's Interface edits M2EX's | the window |
| `disable_ui`, interface style toggles | window Interface | |
| Banners, textures, sound faction names | checks some (`mod.*` rules in `studio_check`); since 1.1 `.texture` files (`twex_texture_*`) and sounds (`twex_sound_*`) | by hand, backed up, for banners |
| Princess and marriage data; hidden-resource count | none | AWiTW `check_marriage.py`, `check_recruitment.py` (0.9.2 patches) |
| Rome Remastered data on REX or M2EX | since 1.2.9: RR data read as RR reads it; RR lines the engine doesn't read and REX's campaign_script limits flagged (`script.rex_*`, `buildings.rr_*`, `rr.*`); see rome-remastered-and-rex.md | descr_mission_modifiers.txt by hand (no published format) |
| Diplomacy in the campaign summary | `twex_campaign` leaves it out | `studio_faction` (standings and relations) |

Notes:
- The `studio_*` tools need numpy and Pillow (`pip install "twex-studio[map]"`); without them
  TWEX serves only its `twex_*` tools.
- Their tiles count from the north-west; the game's y counts from the bottom.
- Ian's own M2EX Studio plugin, when installed, serves the same `studio_*` names from his PC; its
  saves go to `.m2ex-studio/history`, TWEX's to `.twex/history`.
- A recurring mistake no rule catches: describe the rule for TWEX.

### Sources and credit

Adapted and summarised from **TWEX** (README, FEATURE_MAP, CHANGELOG 0.5.0, `check/`), **M2EX
Studio** by Ian Cameron (KingSav3ge), the **UI editor** by Warrior_Queen (CC BY-NC-SA 4.0 +
source availability), **Rovdyr's** (Rovdyr740) AWiTW notes (facts only, rewritten) and the AWiTW
0.9.2 patches.

## Build and test jobs TWEX does not cover

| Job | TWEX | Where it is covered |
|---|---|---|
| Make or start a Windows VM | `twex_engine_vm_check` reports; `twex_engine_remote_build` builds once it answers over SSH | Build Tool `launcher/m2tw-vm-setup.sh`, `pipeline/rex-*.sh` |
| Install VS 2026, Git, Python, 7-Zip, NuGet | `engine doctor` reports only | Build Tool Dependencies tab (minimal / README-parity VS profiles) |
| Merges between branches | branches, new branches and checkouts (`twex_engine_branch_*`) | Build Tool Branches tab, `--merge-into` |
| Correct first-time restore | the plan uses `dotnet restore` and omits `vcpkg install --triplet x64-windows-static-md` and `vcpkg integrate install` | Build Tool BUILD-GUIDE §5-6 (the `msbuild` method already builds NvTriStrip and BaseClasses first and names `VcpkgInstalledDir`) |
| Stale unity recovery, retries | none | Build Tool build engine (auto-cleans `obj`) |
| Package Fast/Bench | notes only | Build Tool native zip packager |
| Verify a package (SHA-256, `7z t`, stamp, app id) | none | Build Tool publish checks |
| Install `.7z` directly | needs an unpacked folder | Build Tool Games tab (managed copies) |
| Apply engine patches, regenerate script docs | none | git `am`; `--generate-script-docs` / `--check-script-docs` |
| Several test packs in one batch | one pack at a time (`twex_testpack_*`) | Testing Hub `rex_testhub batch` |
| RTW data lint, RR scripting gap | partial overlap in `twex check` | Testing Hub `rex_data_lint.py`, `rr_scripting_gap.py` |
| Start a game from an agent | CLI `twex play` only (no MCP tool); `--base-data` names the game folder when the mod sits elsewhere; not tried on a real game | `twex_load_test` starts it unattended |
| Log location | since 1.1: always `system.log.txt` beside the exe; the engine ignores `[log] to =` (`twex_cfg_read` says so) | |
| Hotfix zip checks | since 1.1: `twex_release_hotfix`, `twex_release_diff`, `twex_release_verify` | |

Neither `twex_engine_build` nor `twex_load_test` has run against a real build or game yet. TWEX's
bundled build matrix is a snapshot of the hub's `matrix.json` (updated 2026-12-11); newer builds
read as unknown.

### Sources and credit
Adapted and summarised from TWEX source (Ian's/our own work) and from the M2TW Build Tool and
REX/M2EX Feature Testing Hub by unlimited-fun-ship-it (Warrior_Queen), CC BY-NC-SA 4.0 +
source availability.

## Scripting jobs TWEX does not cover yet

What TWEX has: `script events|conditions|compare` (trigger vocabulary), `script api|api-diff` (API search), `script convert|profiles`, `script new` (module or plugin skeleton), `script check` (M2-only members in REX mods), `check --only script` (campaign_script events/conditions, REX's limits for RR syntax, plugin manifest and entry), `port-report`, and the simulator's reading of the safe part of `campaign_script.txt`.

| Job | TWEX gap | What the repos offer |
|---|---|---|
| Catch Quirrel compile breakers before a launch | `script check` reads member names only for M2-only use in REX; no syntax or pitfall check | Ian's templates `tools/quirrel_pitfalls.py` (`base`, `.find`, `delete`, `::campaign`, one-string `runScriptCommand`, `UnitType.name` writes, hoisting), `nut_lint.py` (brackets, strings), `freevars.py --strict` (undeclared names). The engine's own analyser against live bindings is the real test (named in api.d.nut's header). |
| Typos in API members or `::events.on` names in `.nut` files | Not checked; an unknown event name throws at load | `twex script api WORD` / `script events NAME` by hand; editors that index api.d.nut. |
| Lifecycle hooks (`turnChanged`, `campaignMapLoaded`, `aiTurn`, `createSaveFile`...) | Not in the vocabulary, and `script api` does not index the `::events` comments | The `::events` table in api.d.nut; the hook table in Ian's guide. |
| Event payload field names | Vocabulary `exports` are engine tokens (`target_settlement`, `event_counter`), not proven Squirrel field names | Log the payload once; templates read `e.faction`. |
| A module that works under M2EX's loader | `script new` writes a short module: no mod gate, no self-start, no persistent root; its `campaignMapLoaded` handler misses the first map open because modules are required then | Ian's ~60 MIT modules and four shared services: `00_panel_kit` (`::dlvaUI`), `01_event_engine` (`::dlvaInc`: quarters, receipts, choice cards, chronicle), `02_options`, `03_customs_engine`. Rename the `dlva` prefix and persistent names. |
| Loading only under one mod | None | `docs/load_modules_for_one_mod.md` (prefix check in `script/main.nut`, untested in game). |
| Installing to the game-folder `script\modules` with backup and rollback | TWEX plans into the mod folder only | `tools/install_stage.py` (hash-guarded, game closed, backup, receipt) and `rollback.bat.template`. |
| Spotting `script: MOD FAILED [modules.<name>]` in `system.log.txt` | `twex log`/`triage` have no rule for it | grep the log; Ian's guide. |
| Converted output that compiles and runs | `convert` returns the converter's shim output (see script-conversion.md); `--out` points to a `twex script compat` command that does not exist; nothing wires the shim to `::events` | Nothing ready-made: hand rewrite from the report using Ian's guide. |
| daRg UI panels and script windows | None | Ian's panel kit + `script/ui/panel_kit_renderer.nut` + `docs/ui_main_patch.md` (`hud.keepScene(true)`); Warrior_Queen's rex-m2ex-menu-campaign-battle-ui-editor (Python, self-described unfinished; unclear whether edits reach the game). |
| Proving a script runs in game | `twex_load_test` proves the menu, campaign and battle load, not that a script's events fire | m2tw-build-tool `m2tw-modding apply DRAFT --format squirrel --check menu\|campaign\|battle`; rex-m2ex-testing-hub `rex_feature_scan`. Real proof: throwaway campaign, probe via `sq`, save, reload, end turn. |
| Generating event/trigger scripts from a spec | None | m2tw-build-tool `m2tw-modding validate/render/deploy` drafts (campaign, Squirrel or EOP-Lua output with a saved event-counter `once` guard). |
| New engine bindings | `engine build` builds what is in the checkout | m2tw-build-tool `m2tw-modding add squirrel-api` (commits a binding to a local engine branch, both ports); Ian's eight patches (README in project files; uncompiled). Engine source is private: never copy it into a mod or report. |
| Running a Rome Remastered campaign_script on REX | since 1.2.9 `check --only script` flags what REX can't parse or do (`script.rex_*`); no automatic rewrite | Flatten bracketed groups into counter ifs, comment out `for_each unit` and `message_prompt`, then port the rest to a Squirrel module; see rome-remastered-and-rex.md |
| REX-true API answers | Shipped api.d.nut is the Medieval II generation | `--api-file rex --engine-source DIR` with a REX checkout. |

Small fixes worth raising for TWEX: MCP `twex_script_check` takes `api_file` but not `engine_source`; `script new` could emit the gated, self-starting pattern from Ian's guide.

### Sources and credit
Adapted and summarised from TWEX (`AGENTS.md`, `src/twex/script/`, `cli.py`, `actions.py`, `mcp/server.py`, `check/`, `gamelog.py`); KingSav3ge/M2EX-Script-Templates (T!DEMARCH Studios / Ian Cameron, MIT); Warrior_Queen's (unlimited-fun-ship-it) m2tw-build-tool `docs/modding-cli.md`, rex-m2ex-testing-hub `tools/FEATURE_SCAN.md`, rex-m2ex-menu-campaign-battle-ui-editor README, squirrel-api-documentation and totalwar-script-converter, each CC BY-NC-SA 4.0 + source availability.
