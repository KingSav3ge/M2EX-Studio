# TWEX 0.8.0: engine additions

Asked by Ian: "build in what we can" from the gap analysis of M2EX and REX against TWEX 0.6.1
(reading, checks and safe editing for each system, in the command line, the MCP tools and the
window); "rewrite documents and descriptions to indicate this as a new and unique tool based off
the contributing resources"; "rename the agent to the TWEX Agent", its helpers as well; and
"Other systems of TWEX that should have helper Agents should have ones built". Built on 0.7.0.

[docs/EX.md](docs/EX.md) explains how to use all of it.

## What M2EX and REX added to the files (`twex ex`, `twex_ex_*`, the Engine additions page)

- **An engine catalogue** read from the engine's own parsers (commit 51f3291): 45 keys of
  `descr_caps_ex.txt` and 139 of `descr_ex.txt` with their file, game, kind of value, accepted
  words, ranges and how bad values are treated; the order the engine reads unit lines in; the
  unit attributes it knows. Facts only, no engine text. `ex catalogue --engine-source` reads a
  newer engine and keeps the result in the user's TWEX folder.
- **Switch files**: what each line really does in the engine, lines it skips, values it clamps,
  keys in the wrong file, for the other game, retired or needing Ian's engine patches; safe edits
  that refuse values the engine wouldn't read; a new file with every key; checks across files
  (battle model source, recruitment slots, trade fleets, mine flags).
- **Unit lines**: dismounting, crowd spacing, soldiers blocks with armour pools, replenishment,
  new attributes and hardy levels, raised limits; checks for order, typos, missing models and
  everything dismounting needs; edits that place each line where the engine reads it.
- **REX senates**: read, check (33 kinds of finding) and edit by block path, including a new
  senate copied from an existing one.
- **Event counters**: where each is set and read across the campaign script, buildings, units,
  senates and Squirrel scripts; counters read but never set.
- **Recruitment pools and capability words**.
- **The current script API**: `ex api-sync` copies the engine's generated Squirrel and Lua API
  (both games) into the user's TWEX folder; search, event lists, and a script check for unknown
  events and members.
- `twex check` has a new rule group, `ex`. `check` now takes the battle models from
  `descr_model_battle.txt` when `descr_caps_ex.txt` says `model_battle_source text`.
- 14 new MCP tools (82 in all), 14 `ex` commands and the **Engine additions** page.

## The TWEX Agent 1.3.0

- Renamed from the M2EX agent: the plugin is `twex-agent`, the lead `twex-modder`, every helper
  `twex-*`, the skill `twex-modding`.
- AI as a team of three, at Ian's word ("All three with ai-tuner being the lead of the three, Bai
  takes notes from Cai so armies behave in battles as befits their factions"): twex-ai-tuner
  leads twex-cai-designer and twex-bai-designer; they share an `ai-notes.md` per job, campaign
  half first, and the battle designer turns each faction's campaign behaviour into formations
  limited to that faction (the battle settings themselves apply to every faction).
- Seven new helpers: twex-engine-settings, twex-unit-features, twex-senate-designer,
  twex-sim-analyst, twex-ui-designer, twex-release-packager and twex-porter; a new reference,
  `engine-additions.md`; the tool map follows 0.8.

## Documents

- README, NOTICE, the package description and the About page now present TWEX as a new tool of
  its own, built from the works it credits, and credit the engine catalogue and Ian's engine
  patches.

## Found on DLVA (a copy of the 2026-12-15 snapshot; nothing was changed in the repository)

- 41 event counters are read but never set (after counting names scripts build from a prefix).
- 22 unit attributes are probable typos the engine ignores: `peasant` (15 units, the engine reads
  `is_peasant`) and `start_skirmishing` (7).
- 13 script members the engine's API doesn't have, such as `::game.turnNumber` and
  `::game.unitTypes`.
- The engine's own `descr_ex.txt` sample has `unit_flash_intensity`, which the parser doesn't read
  (it reads `highlight_alpha`), and documents `faction_unlock` as taking `earned`, which the
  parser doesn't take (`all` or `locked`).

## Not tested

Nothing here has run on Windows or in the game. The window page was tested without a screen.
