# What the engine source says: script names, builds, limits

Read when a question turns on what M2EX or REX *really* reads or allows: a campaign-script name, a
switch that "does nothing", a file the game ignores, an army or record limit, or which installed
build a feature needs. Everything here was read from the engine source (John's `KingSav3ge/m2tw`
fork, branch `2022`, commit 8a9870b of 21 Dec 2026) and is kept by TWIT as names and facts, plus the engine's own help
texts for script events, conditions and commands.
**Privacy rule:** the engine source is private. Quote names, numbers and file names, never code.

## Tools

| Question | MCP tool (CLI) |
|---|---|
| Is this event / condition / campaign-script command real in M2EX or REX, what are its parameters, which builds lack it? | `twit_ex_facts` (`ex facts WORD --game G --kind events\|conditions\|commands`) |
| The same, as a searchable list per game | `twit_script_vocab` (`script events`, `script conditions`, `script commands`) |
| What one engine has that the other lacks | `twit_script_compare` (`script compare commands`) |
| Which builds TWIT compared, and what one of them lacks | `twit_ex_builds` (`ex builds [COMMIT]`) |
| What this mod uses that the installed (or a named) build doesn't know | `twit_ex_build_check` (`ex build-check MOD [--build C \| --game-folder DIR]`) |
| Real limits per game | `twit_ex_limits` (`ex limits [WORD] --game G`) |
| Refresh all of it from a newer checkout (needs git for the builds) | `ex facts-scan --engine-source DIR --save` |

`twit_check` uses the same facts: `script.command_unknown` (a command word the game doesn't have:
the script stops loading), `script.event_never_fires` (a REX stub event), `strat.army_over_cap`
and `strat.army_over_classic_cap`, and the `build` group, which runs when a REX.exe or M2EX.exe
sits in the base data's game folder or above the mod (`build.switch_unknown`,
`build.script_name_unknown`, `build.unit_line_unknown`, `build.capability_unknown`,
`build.file_unread`, `build.api_missing`).

## One tree, two games

- `medieval2.vcxproj` builds M2EX and `romans.vcxproj` builds REX. About 1,370 and 1,330 source
  files; many under `src/game` are compiled into **both** (the Squirrel layer, descr_ex and
  descr_caps_ex readers, the HD aerial map, settlement labels, toggles), while `src/game_rtw`
  holds Rome's own copies of the rest (its triggers, script commands, unit_db, senate).
  So "it's in src/game" does not mean "M2EX only". TWIT decides by the project files.
- Inside a shared file, `#ifdef RTW` blocks are REX only, `#ifndef RTW` / `#ifdef M2TW` blocks
  M2EX only.
- Campaign-script names, newest source: M2EX 221 events, 452 conditions, 270 commands; REX 262
  events, 347 conditions, 293 commands. Shared: 139 events, 307 conditions, 205 commands.
- **REX's 82 Rome Remastered stub events** (AdvisorOpened, UnitsGrouped, TacticalMapShown ...) are
  registered so RR scripts parse, but the engine never fires them: a `monitor_event` on one never
  runs. Its documentation says "[RR stub: never fires]".
- The Squirrel API (`api.d.nut`, generated into `docs/scripting/generated/m2|rtw`) has about
  3,750 members on M2EX and 3,690 on REX.

## Builds the team runs (compared with 21 Dec 2026)

| Build | For | Lacks (highlights) |
|---|---|---|
| 078b01a2c, 5 Oct 2026 | REX (John's first install) | 80 switches (siege_surrender*, unit_replenish_*, ai_dismount_*, water_*, frozen_sea_*, etw_flag_*, settlement queue limits ...), 18 data files (descr_toggles_ex, descr_water_ex, descr_skeleton_ex, descr_senate_ex, descr_ethnicities_ex, descr_aerial_map_ex ...), the 95 RR events and 84 RR commands, 724 Squirrel members |
| 7c1e582c8, 4 Dec 2026 (stable) | both | M2EX: 15 switches (unit_replenish_rate/cost, blockade_*, default_naval_recruitment_slots, enable_observer_faction ...), descr_colours_ex / descr_ethnicities_ex / descr_font_db_ex / descr_pip_backgrounds_ex / descr_settlement_labels_ex / descr_campaign_music, unit lines ethnicity, replenish_rate, tattoo_colour; 5 conditions; 82 Squirrel members. REX also: descr_senate_ex.txt, the RR events/commands, ai_dismount_*, horse_rework |
| e00a81ef5, 6 Dec 2026 (Pontus) | M2EX | 12 switches, 5 data files, IsMinorSettlement, 81 Squirrel members |
| 4fb3cf725, 7 Dec 2026 (Pontus) | REX | 12 switches, 7 data files (descr_senate_ex.txt among them), the RR events/commands, 78 Squirrel members |

`ex builds COMMIT` lists every name. A switch a build doesn't know is skipped silently (the
default holds); an unknown campaign-script name stops the script; `events.on` throws on an
unknown Squirrel event.

## Limits (enforced, per the source)

| Limit | M2EX | REX | Note |
|---|---|---|---|
| Units in an army (campaign) | 20 or 40 | 20 or 40 | The player's army-size option. descr_strat armies over the cap lose the extra units ("There is a maximum of N units per army"). |
| Units in an army, any mode | 40 | 40 | |
| Factions | 31 by default | 31 | `max_factions` in descr_ex.txt raises it; read as given. |
| Factions in one battle | 8 | 8 | Battle teams clamp to 2..8. |
| Climates | 32 | 32 | 32-bit masks. |
| Turns per year | 365 | 365 | Cut to 365. |
| Units, battle models, mounts, ships, engines | no cap | no cap | The tables reserve 500 / 255 / 100 / 100 / 128 and grow, in every compared build. The old 500-unit limit is gone. |

Constants that look like caps (MAX_SETTLEMENTS 500, MAX_MODEL_TYPES_UNIT 300 ...) are
unused or reserve sizes; don't quote them as limits.
