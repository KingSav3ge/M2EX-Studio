# Total War Extended: Engine & Mod Building Tool

**TWEX:EMBT** (TWEX for short) is an interactive Total War tool for working on the **M2EX** and
**REX** engine upgrades for *Medieval II: Total War* and *Rome: Total War*. It also builds mods from
the ground up, and triages and fixes existing mods and their maps.

It is one program with one core, used four ways: a Python library, the `twex` command line, an MCP
server for AI assistants such as Claude Code and Codex, and a window for people. All four do the same
work the same way. TWEX reads a mod the way the engine reads it, checks it, and changes it with a
preview, a backup and an undo. It can also simulate the campaign, build and test the engine and the
mod, and start a new mod from nothing.

### Start here

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/windows/)
   (tick "Add python.exe to PATH" in the installer).
2. Double-click **`TWEX.bat`**. The first time, it sets itself up (a few minutes, and it needs the
   internet once). After that it opens straight away.
3. In the window, **Browse…** to your mod folder (the one with `data` inside it).

You can also drop a mod folder onto `TWEX.bat` to open TWEX on that mod, and `TWEX.bat --repair` sets
it up again if something went wrong. Nothing is written to your mod until you press **Save** on a plan
you have previewed, and every save can be undone from the **History** page. The full set-up, running
without Python, and the window's pages are in [Start here on Windows](#start-here-on-windows) and
[docs/WINDOW.md](docs/WINDOW.md). What changed in each version is in [CHANGELOG.md](CHANGELOG.md).

### The agent team

The **TWEX Agent** is a Claude Code plugin that ships inside TWEX. Its 33 agents are organised like a
crew. The Foreman takes the job and hands each part to the supervisor for that area, and each
supervisor runs its helpers. Every agent works through TWEX's tools, so its changes get the same
preview, backup and undo. Hand edits are backed up too, and `twex undo` takes them back.

| Under the Foreman (twex-modder) | Helpers |
|---|---|
| **Campaign** supervisor | map and regions, campaign start (descr_strat), REX senates, campaign simulator |
| **Armies** supervisor | roster porting, battle models, textures, animations, unit features, unit balance, battles |
| **AI** lead | campaign AI, battle AI and formations |
| **Presentation** supervisor | unit cards and interface art, sprite sheets and layouts, sound, English text, translations |
| **Engine** supervisor | engine builds and installs, engine settings, Squirrel scripts, porting between M2EX and REX |
| **Quality** supervisor | full checks, crash debugging, releases and hotfixes |

The full tree, with what each helper does, is in [The TWEX Agent team](#the-twex-agent-team).

### What TWEX does

- **Check, triage and fix:** every check the engine would trip on, the game's log and crash
  reports read and explained, the likeliest causes with a test for each, and automatic fixes. When a
  mod started from TWEX fails or crashes, every log about it lands in one `.md` file on the desktop.
- **Campaigns and maps:** the campaign start edited line by line, and M2EX Studio's map editor in
  full: painting, provinces, settlements, new maps, generators and real-world data. A campaign
  simulator runs the campaign forward from the mod's own files.
- **Units, models and art:** units, battle models (`battle_models.modeldb`), battle and campaign
  animations, `.texture` files, unit cards, interface pictures, sprite sheets and menu layouts.
- **AI:** campaign and battle AI read, checked, tested offline, and set from presets or per-faction
  profiles.
- **Engine additions and settings:** the M2EX and REX switch files, new unit lines, REX senates,
  event counters, all 596 `.cfg` options, and the 238 files the engine reads.
- **Scripting:** Squirrel and Lua against the engine's current API, text script converted to them,
  and KingSav3ge's Script Templates (M2EX and REX sets).
- **The engine itself:** check a source checkout, add conditions, commands, bindings and events on a
  branch, plan or run a build (locally or on a Windows machine over SSH), install it with undo, and
  run the engine's own tools.
- **Sound, text and data:** sound events and packs, languages and translation sheets, historic and
  custom battles, saved-game headers, `.pack`/`.pak` archives and `.strings.bin` files, read and
  written.
- **New mods and releases:** a new M2EX or REX mod, mods that build on other mods, a load test,
  release manifests, diffs, hotfixes and packages.

Each of these, with its commands and how far it has been tested, is in
[Everything TWEX can do](#everything-twex-can-do).

### What still needs outside tools

- **Windows and the game:** running the game, building the engine (Visual Studio) and the engine's
  own tools. TWEX plans each step and runs it on your PC when you say so.
- **Battle maps and settlements** (`.world`, `.worldterrain` and the like): the engine's battlefield
  editor or IWTE.
- **Art and sound from nothing:** textures, models, sounds and new animation need GIMP or Photoshop,
  Blender (through TWEX's Blender bridge), 3ds Max or Milkshape, and Audacity. TWEX converts, packs
  and checks the results.
- **Movies and font sheets:** RAD Video Tools and the existing font tools. TWEX checks the references
  to them.
- **Whole saved games, the events pack's records, multiplayer and the Rome HUD mock-up:** the game
  itself, or Warrior_Queen's UI editor for the HUD.
- **Build machine set-up, engine branch merges and batch test packs:** the M2TW Build Tool and the
  REX/M2EX testing hub.

Why each one is outside TWEX, and what to use meanwhile, is in
[Everything TWEX can't do (yet)](#everything-twex-cant-do-yet).

TWEX was built from the contributing works [credited below](#credits): M2EX Studio, Warrior_Queen's
tools, Rovdyr's notes from A World in Total War, the M2EX Script Templates, and what the M2EX and
REX engines themselves read. Their code, formats and methods were reworked into one design and
extended well past any of them; TWEX is its own tool, not a bundle of theirs.

> **Status: version 1.3.2** ([CHANGELOG 1.3.2](CHANGELOG.md#twex-132-more-false-alarms-fixed)): more false alarms
> fixed, found on the plain games' own files: lakes and other sea colours, Rome's campaign characters, `ui_panels on`,
> and scripts that try one engine call and fall back to another.
>
> 1.3.1 ([CHANGELOG 1.3.1](CHANGELOG.md#twex-131-the-run-log-twex-stats-and-false-alarms-fixed)):
> TWEX records how its own runs went, and `twex stats` shows its successes and failures and each mod's open, new
> and solved issues; false fatal findings on DLVA and AWiTW are fixed; the MCP server keeps running after an
> unexpected error; and the REX script templates have real beliefs.
>
> 1.3.0 ([CHANGELOG 1.3.0](CHANGELOG.md#twex-130-a-script-converter-that-runs-shared-script-templates-and-fixes)):
> `twex script convert` writes Squirrel that runs on M2EX and REX, with a new twex-script-converter agent; the
> script templates are re-synced, with 21 modules shared by both games; `twex last-good` keeps the last start
> that reached the campaign map; and the Codex installer works after Codex rewrites its settings.
>
> 1.2.9 ([CHANGELOG 1.2.9](CHANGELOG.md#twex-129-rome-remastered-data-baselines-mod-diff-and-fixes)): Rome
> Remastered data is read, `check`/`triage --baseline` compare against a known-good copy, `twex mod-diff`
> shows what changed between two copies of a mod, save previews list the changed lines, and the ground
> colours, crash file and browser edition got fixes.
>
> 1.1 was two pieces of work ([CHANGELOG 1.1.0](CHANGELOG.md#twex-110-the-animation-part)).
> The **animation** part: a clip on the unit's own model (.mesh), campaign map character animations,
> writing skeletons.dat (untested until `twex anim skelpack-verify` agrees with the game's own pack) and a
> Blender bridge. The **gap** part: sounds and sound packs, `.texture` files, languages and translation
> sheets, historic and custom battles, saved games, releases and hotfixes, the engine's `.cfg` settings,
> crash dumps, the engine's own file list and tools, and mods that build on other mods. The agent is the
> TWEX Agent 1.7.0, now a team: a Foreman, five supervisors and the AI lead, and their helpers.
> Earlier versions are in [CHANGELOG.md](CHANGELOG.md). Everything below has passed this project's tests on
> Linux. **Almost nothing has been run on Windows or in the game yet** (the crash file has, on M2EX).

This README has five parts: [how to install and start TWEX](#start-here-on-windows), [how to do each
job](#every-workflow), [the agent team](#the-twex-agent-team), [everything TWEX can do](#everything-twex-can-do)
and [everything it can't](#everything-twex-cant-do-yet).

## Start here on Windows

You need **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/windows/)
(tick "Add python.exe to PATH" in the installer). Then:

1. Unzip TWEX anywhere, for example `C:\Modding\TWEX`.
2. **Double-click `TWEX.bat`.** The first time, it sets up TWEX's own Python environment in a
   `.venv` folder inside the TWEX folder and installs the window (a few minutes, needs the
   internet once). After that it opens straight away.
3. In the window, **Browse…** to your mod folder (the one with `data` in it), and to the game
   folder as **Base data** if the mod isn't inside the game. Pick a page on the left; the
   **Map** page opens the campaign map.

You can also drop a mod folder onto `TWEX.bat` to open TWEX on that mod. `TWEX.bat --repair`
sets it up again from nothing, `TWEX.bat --cli ...` runs the command line (for example
`TWEX.bat --cli --text check "C:\path\to\mod"`), and `TWEX.bat --mcp` runs the MCP server.

**Without Python:** `packaging\build_exe.bat` builds `dist\TWEX\TWEX.exe` (the window) and
`dist\TWEX\twex.exe` (the command line and MCP server) with PyInstaller. Zip `dist\TWEX` and
anyone can unzip it and double-click `TWEX.exe`. See [docs/WINDOW.md](docs/WINDOW.md).

### The window

The pages are down the left, each with its title and a sentence on what it is for. The type is
larger than 0.4.0's, and results are formatted: the first line as a heading, findings coloured
by how serious they are. The colours follow Windows' light or dark mode.

| Page | What it does |
|---|---|
| Mod | Which engine the mod is for; campaign summary; start the game with it; a working copy; a new mod |
| **Map** | **M2EX Studio's editor, whole:** the campaign map in the middle; its systems down the left (Paint, Provinces, Campaign, Check, Generate, Map tools, Mod data, Run, History, Forge, Plugins); the selected tile, province or character on the right. Paint regions, heights, ground, climates and features; new provinces; settlements and ports; new maps and generators; the campaign's factions, characters, armies and objects; units, buildings, traits, ancillaries, factions and the HUD under Mod data. It opens the mod from the top row. |
| Check and fix | Every check, by kind, in a table (double-click a finding to open its file); tick fixes and preview them |
| Play and test | Start the game with the mod; **test that it loads** unattended; triage after a crash; read a `system.log.txt` |
| Campaign | Build campaign edits from a form (pick the operation, fill in the boxes), then preview and save |
| Campaign editors | Family trees, campaign rules, data forms and settlements in bulk: tables of what the files say; change a cell, preview, save. Also renaming a faction, its emblem, joining regions, radar maps and effects text |
| Simulation | One campaign, a batch, or two compared (another folder or a what-if), with every setting |
| Scripting | Events, conditions and the Squirrel API; compare API files; check scripts; port report; new script; convert a campaign script |
| **Script templates** | KingSav3ge's script templates, an M2EX set and a REX set: what each does and needs; add them, with what they need, to a game; check Squirrel scripts with their three checkers |
| **Test packs** | Packs that try one engine feature, in the testing hub's format: make, check, install with undo, which the installed build can run, the report; the feature scan |
| Archives | List a `.pack` / `.pak`; unpack archives as base data; **build a new archive, compressed**; read a `.strings.bin` and **compile one from a `.txt`** |
| **Interface** | Rome's sprite sheets (`.sd.xml`) and menu layouts (`.lnt`): a table to change, with the sprite or the menu's boxes beside it |
| **Animations** | Which route the game reads its battle animations by; every skeleton type and the models using it; one type as the engine reads it; a clip's keys and bones with a **moving preview**; retime, trim, reverse, loop and other clip changes; edits to the skeleton files; the animation packs; M2EX's scripted clips |
| **Sounds, textures and text** | Which sound route the game takes, every event and sample, voice lines, sound packs listed, unpacked and built, a sound cut; `.texture` files read, converted and scanned, pictures resized and recoloured; languages, missing keys, translation sheets out and back |
| **Battles and release** | Historic battles and custom battle categories, read and edited; Medieval II's battle maps checked, and seen or opened with your own IWTE; release manifests, diffs (does it need a new campaign?), hotfix folders, packages and install checks |
| **Settings, crashes and engine tools** | The engine's `.cfg`: read, check, set, presets, a new mod's `.cfg`, every option; crash dumps; every file the engine reads and what the mod has of them; the engine's own tools and model converters |
| **Saves** | A saved game's header, by TWEX itself; with your own copy of Med2 Save Parser (by Myarta / Grommit, not included) what is in a Medieval II save, two saves compared, and an edited copy |
| **Engine additions** | M2EX and REX's switch files (what the engine really uses, safe changes), the new unit lines, REX senates, event counters and pools, and the engine's current script API |
| Engine | Check the engine source, plan **or run** a build (build.py or the Build Tool's MSBuild steps), see which build is installed, install a package |
| **Engine edits** | The M2TW Build Tool's engine modding: events for a mod (campaign script, Squirrel, Lua); conditions, EDB conditions, script commands, Squirrel bindings and native events committed to an engine branch; data edits and trait triggers; branches; builds on a Windows machine over SSH |
| AI and agents | Install the TWEX Agent (lead and helpers) in a project, or write its whole Claude Code plugin; the lines that connect an AI client to TWEX's MCP server |
| History | Every save TWEX and its map editor made in a folder, and undo |

Results show as readable text, with the raw data one tick away, and **Save report…** keeps
them as text or JSON. Nothing writes to your files until you press **Save** on a plan you
have previewed, after a question; every save keeps a backup that the History page undoes. The
Map page works as M2EX Studio does: edits stay in its memory until its **Review and save**,
which shows every file first; its saves go into the same `.twex/history`, so TWEX's History page
and `twex undo` take them back too. Closing TWEX with unsaved map edits asks first.

### The map editor in a browser

Double-click **TWEX Map (browser).bat** to look at a mod's map, run Check map and download its
fixes in a web browser, served from your PC only. It runs the same map editor, without Qt, and
can't write to your mod: changes come out as a ZIP with the originals beside them. It doesn't
paint or edit the campaign yet. The first visit downloads Python for the browser, so it needs
the internet once. See [the browser edition](web/README.md).

## Credits

TWEX is a new tool, and it would not exist without these works, which it was built from:

- **M2EX Studio** by **KingSav3ge / Ian Cameron of T!DEMarch Studios**, the basis of TWEX's
  modding side and its map editor: <https://github.com/KingSav3ge/TWEX-EMBT/tree/8282263> (its last version, in this repository's history)
- **M2TW Build Tool** by **Warrior_Queen**, the basis of its engine builds and load tests:
  <https://github.com/unlimited-fun-ship-it/m2tw-build-tool>

It also draws on Ian Cameron's M2EX Script Templates and engine patches; on Warrior_Queen's Total
War Script Converter, Squirrel API documentation, REX/M2EX testing hub, REX Squirrel guide and UI
editor; and on REX and M2EX themselves, by Pannoniae and the REX/M2EX team, whose parsers and
generated script API TWEX reads for facts. Several check rules and the crash diagnosis in
`triage` come from the development notes **Rovdyr** wrote for **A World in Total War**,
rewritten in TWEX's words, as did the first helpers of the **TWEX Agent** by Ian Cameron, which
TWEX ships. [NOTICE.md](NOTICE.md) lists every source, its licence, and each file carried in.
`twex about`, the MCP server and the window's About tab show the same credits.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder

Mylae's M2TW Mod Editor, https://m2tw-editor.base44.app (ideas only)

Unofficial fan tool. Not affiliated with Creative Assembly, SEGA or Feral Interactive.

## Everything TWEX can do

| Part | Commands | State |
|---|---|---|
| Tell an M2EX mod from a REX mod; what differs between the engines | `detect`, `games` | Tested |
| Campaign summary from `descr_strat.txt` | `campaign` | Tested on the engines' four campaigns |
| **Campaign editors**: family trees; every setting of `descr_campaign_db.xml` explained; forms for mercenaries, rebels, events, religions, cultures, mounts, resources, names, guilds and disasters; buildings and garrisons of many settlements at once; a faction renamed everywhere; one emblem for all its pictures; two regions joined; radar maps in owners' colours; effects text written from the effects; several campaigns in one mod; the unit list for Feral's unit card scene for Blender; unit models in 3D, unit cards and sprites drawn from them and new models from parts of several, Milkshape files too; the campaign map in 3D, with models of their own for single places; the whole map made larger or finer with every coordinate in step; a real map picture laid over the campaign map ([guide](docs/CAMPAIGN_EDITORS.md)) | `family`, `rules`, `forms`, `settlements`, `faction`, `regions`, `radar`, `effects`, `campaigns`, `portraits`, `earth`, `models`, `places`, `mapsize` | Tested on small mods for both games and on copies of DLVA's files; not tried in the game |
| **Check a mod**: campaign, factions, units (mounts, projectiles, cards), battle models (`battle_models.modeldb` string lengths and files), buildings, the map pictures (colours, settlement and port tiles, `map_heights.tga` size, a stale `map.rwm`), references between the campaign's files, strings files, scripts and files, following references through the mod and its base data | `check` | Tested, and run on a complete M2EX mod; see the limits below |
| **How TWEX's own runs went**: every command, MCP tool call and window action recorded as ok, problems found, refused or crashed, with its time and error; and for each fully checked mod its open issues, what is new, back or solved since the check before | `stats [MOD] [--days N]`; Settings, crashes and engine tools > TWEX's runs | Tested; run on DLVA and AWiTW |
| **Automatic fixes** behind a dry run, backup and undo | `fix`, `history`, `undo` | Tested |
| **Triage**: checks, the game's last log and crash report, the last error before the crash, the three likeliest causes with a test for each, and what to do first | `triage`, `log` | Tested; the log reader is ported from M2EX Studio |
| **The TWEX Agent for Claude Code** (twex-agent 1.7.1 by KingSav3ge / Ian Cameron): the Foreman twex-modder, five supervisors and the AI lead, and twenty-five helpers ([the team](#the-twex-agent-team)), its skill, commands and edit guard, all working through twex | `agents list`, `agents install`, `agents plugin` | Its self-test passes against 1.1.0, and `tests/test_agent_sync.py` fails if its tool map and TWEX's commands and tools drift apart; not yet run in a real Claude Code session |
| **Edit a campaign** with operations as data; only the lines concerned change | `strat ops`, `strat edit` | Tested on both games |
| **New mod** for M2EX or REX, optionally with a campaign copied in and a first script | `new mod`, `copy` | Tested |
| **Scripting**: events and conditions per engine, what one engine lacks, the Squirrel API, text script to Squirrel or Lua, a first module or plugin | `script ...` | Tested; the converter is Warrior_Queen's, carried unchanged |
| **Engine**: check a source checkout, the build commands in order, which build is in a game folder, install a package with undo | `engine ...` | Tested on made-up folders; building needs Windows with MSVC |
| Campaign simulation: one run, many added up, or two starts compared, with family, agents, diplomacy, religion and order, the Pope and the senate, missions, named buildings, mercenaries, fleets, hordes, emerging factions, forts and the campaign script's safe part, each read from the mod's files | `sim run`, `sim batch`, `sim diff` | Tested on both games and on Deus Lo Vult: Ascendance; a model, not the engine ([how it works](docs/CAMPAIGN_SIM.md)) |
| **Porting report**: what a mod uses that the other engine lacks | `port-report` | Tested |
| **Archives**: list and unpack Medieval II `.pack` (v3, v4) and Rome `.pak` | `archive list`, `archive extract` | Tested on archives written from the engine's format notes; no real archive has been read yet |
| **Campaign AI and battle AI**: every label and who uses it; checks (unknown fields, unreachable entries, settings that fall back to the engine's default, formations that never load); an offline decision tester (explain, survey, compare); 9 campaign AI presets and 5 battle AI presets; per-faction profiles built, assigned with personas, exported and imported between mods; battle settings by path, M2EX's extra difficulty levels, formations per faction | `ai ...` (24 commands; the Campaign AI and Battle AI pages) | Tested on a copy of DLVA and on made-up mods; how any AI change plays is not tested in game |
| **Engine additions** (M2EX and REX): the switch files read the way the engine's parsers read them (what each line really does, lines it ignores, values it clamps, what a switch needs elsewhere), with safe edits; the new unit lines (dismounting, spacing, soldiers blocks, replenishment, attributes, limits) read, checked and placed by edits; REX senates read, checked and edited; event counters followed from setter to reader; recruitment pools and capability words; scripts checked against the engine's current Squirrel and Lua API | `ex ...` (14 commands; the Engine additions page); `check --only ex` | Tested on a copy of DLVA and on the engine's own files; not run in game |
| **Battle animations**: `.cas` clips read (version, keys, bones, loops, problems), previewed and changed (speed, length, resample, trim, reverse, odd key count, loop, scale, ground travel, graft, join); `descr_skeleton.txt`, `descr_skeleton_ex.txt` and `descr_engine_skeleton.txt` read step by step as the engine reads them (what stops the file, what drops a type, which options it never reads) and edited a line at a time; the packs (`pack.idx/.dat`, `skeletons.idx/.dat`) listed, clips unpacked to `.cas` and the skeletons pack written out as text, a mod's own clip pack built; checks of models' skeletons, monster skeletons and M2EX's `animations.register` scripts | `anim ...` (17 commands; the Animations page); `check --only anim` | Tested on clips and packs written in the tests and on DLVA's `descr_skeleton.txt`; no real `.cas` or game pack has been read yet, and nothing has been played in the game |
| **Sounds**: the route the game takes (a non-empty events pack in the mod or its parents, or the `descr_sounds*.txt` files), every event, where a sample is used, campaign voice lines; sound packs (`.idx`/`.dat`) listed, unpacked and the mod's own Music, SFX or Voice pack built; checks (an events pack of the wrong version for the game, text the parser stops on, missing includes and samples, unclosed events, music for unknown regions or factions, voice lines for unknown units or sets) | `sound ...` (8 commands); `check --only sound` | Tested on vanilla Medieval II's own sound files (39 files, 11778 events) and on packs written in the tests; nothing heard in game |
| **Textures**: `.texture` files read, made from DDS and turned back to DDS, folders scanned; checks for DDS files named `.texture`, unreadable files and sizes the engine uploads uncompressed | `texture ...` (5 commands); `check --only texture` (M2EX) | Tested on files written in the tests |
| **Languages**: the languages a mod has, layered as the game layers them (English, the language, then each mod in the chain); keys missing against English, placeholders that differ; a sheet out for translators and back in, keeping each file's encoding | `lang ...` (4 commands); `check --only lang` | Tested on made-up mods |
| **Battles**: historic battles and custom battle unit categories read as the engine reads them and edited (add or remove a category or unit, set its setup); checks for unknown factions and units and words the engine doesn't know | `battles ...` (4 commands); `check --only battles` | Tested on made-up mods |
| **Saved games**: which mod, campaign, engine version and game type wrote a save, for one file or a folder | `saves info`, `saves list` | Tested on headers written in the tests from the engine's reader |
| **Inside a saved game** (Medieval II, M2EX), with your own copy of Med2 Save Parser by Myarta / Grommit: problems, factions, characters, settlements, armies, diplomacy; two saves compared; an edited copy | `saves tool`, `saves show`, `saves compare`, `saves edit`, `saves antitraits`, `saves viewer` | Tested on copies of real saves; no edited save has been loaded in the game yet |
| **Releases**: a manifest with hashes; a diff of two versions that says whether it needs a new campaign; a hotfix folder of only the changed files, with DELETE.txt and a README; a zip; a check of an install against its manifest | `release ...` (5 commands) | Tested on made-up mods |
| **Engine settings**: every `.cfg` option the engine knows (596) and its log channels (217), read from the engine source; a `.cfg` checked for unknown options, bad values and lines that don't do what they look like (`;` is not a comment, `log.to` is ignored); set values; presets for script, sound, data, AI and animation logging; a new mod's `.cfg`; a rescan from your own engine checkout | `cfg ...` (7 commands); `check --only cfg` | Tested on files written in the tests; the catalogue scanned from engine source 51f3291 |
| **Crash dumps**: a `.dmp`'s exception, the module it hit, the modules loaded and the system | `crash-dump` | Tested on dumps written in the tests |
| **The engine's files**: the 238 files the engine opens, which game reads each, what a mod has of them, who refers to a file; checks for files the engine never reads and paths that don't exist | `files ...` (4 commands); `check --only files` | Tested on made-up mods; catalogue scanned from 51f3291 |
| **The engine's own tools**: campaign and battle editors, UI unpack and pack, modeldb decompile, the events pack rebuild, map.rwm, vegetation, script docs and more, planned with the exact command line and run on your yes; the REX-to-M2EX model and texture converters found in a checkout | `tools list`, `tools run`, `tools converters` | Plans tested; nothing run, since they need the game on Windows |
| **Mod chains**: a mod that builds on another (`features.mod=mods/a/b`) is read through each parent before the game | every command that reads a mod | Tested on made-up chains |
| MCP server: 231 TWEX tools and the map editor's 35 `studio_*` tools | `mcp` | Tested |
| **Start the game** with a mod: the engine's exe, with the mod's `.cfg` or `-mod:`. If that start fails or crashes (an error exit code, a crash report or dump, or a fatal line in the log), one file on the desktop, `TWEX crash - MOD - <time>.md`, holds triage's reading, the crash report, the dump's summary, the mod's `.cfg` and the whole log; the Map page's Run and a failed `test-load` leave one too (`TWEX_CRASH_DIR` names another folder) | `play`, `game-watch` | Tested with a stand-in game on Linux; not run against a real game or on Windows |
| **The map editor** (M2EX Studio's, ported whole): paint every layer, provinces, settlements and ports, signed heights, new maps, generators and real-world data, the campaign's factions, characters and objects, units, buildings, traits, ancillaries, factions, HUD and interface pictures, Check map with fixes, Run with the log, History, the DLVA Forge plugin | `map ...`; the window's Map page; the `studio_*` MCP tools | M2EX Studio's own 308 tests pass inside TWEX; the editor was used for real on DLVA in M2EX Studio |
| **The map editor in a browser**: a mod's map and every view, tiles and provinces inspected, Check map and its fixes, undo, and a ZIP of the changed files with the originals; never writes to the mod | `web/build.py --serve`, `TWEX Map (browser).bat` | The bridge and build are tested under ordinary Python; M2EX Studio's version was run in Chromium on DLVA; the TWEX version in headless Chromium on a small test mod (open, views, Check map, a fix, the ZIP), not yet on a full mod or other browsers |
| **Load test**: start the game unattended and judge from its log whether it reached the menu, the campaign map or a battle | `test-load` | Tested with a stand-in game; not yet run against the real game |
| **Run an engine build**, with build.py or the Build Tool's MSBuild steps | `engine build --run` | The plans are tested; building needs Windows with Visual Studio and has not been run by this project |
| **Write archives**: `.pack` v3 (the game's own layout, **LZO1X compressed** as the game's own packs) and v4 (zstd when Python has it), Rome's `.pak` | `archive build` | Each format reads back through two readers in the tests, and the LZO blocks through the reference minilzo library too; no built archive has been loaded by the game yet |
| Read a compiled `.strings.bin`, or turn it into the `.txt` a mod keeps; **compile a `.txt` into a `.strings.bin`** (hashed, or by position for the five tables the engine reads that way) | `archive strings`, `archive strings-build` | Tested on files written in the tests; written from the engine's own reader, not yet read by the game |
| **Checks read the game's packs**: a file the mod and base data don't have loose is read from the mod's own `packs`, then the game's (`TWEX_PACKS=0` turns it off) | every command that reads a mod | Tested on a pack TWEX wrote; not on the game's own packs |
| **KingSav3ge's M2EX Script Templates** (74 M2EX and 61 REX modules, MIT) and their three Squirrel checkers | `script templates`, `script template`, `script template-add`, `script lint` | The ported checkers report exactly what the originals report on all 68 `.nut` files; the templates are as their author ships them |
| **Test packs** (the testing hub's `pack.json` format) and the **feature scan** | `testpack new`, `testpack check`, `testpack list`, `testpack install`, `testpack report`, `features` | Tested on packs made in the tests; the hub's own packs are private |
| **Add to the engine** (the M2TW Build Tool's engine modding): conditions, EDB conditions, script commands, Squirrel bindings and native events committed to an engine branch; event drafts as campaign script, Squirrel or Lua in a mod; data edits; trait and ancillary triggers | `engine add`, `engine mod-catalog`, `engine mod-validate`, `engine mod-render`, `engine mod-apply`, `engine edit-data`, `engine trigger-add` | All five additions committed cleanly to a local branch of the engine source (51f3291); not compiled; mod writes tested |
| **Engine branches** and **builds on a Windows machine over SSH** | `engine branches`, `engine branch-repo`, `engine branch-new`, `engine branch-checkout`, `engine remote-build`, `engine vm-check` | Branches tested with git; the remote build is tested as a plan, not run against a Windows machine |
| **Rome's interface files**: sprite sheets (`.sd.xml`) and menu layouts (`.lnt`), read and edited | `ui ...` | Tested on small files written in the tests |
| Window (PySide6): every command above, with pickers and forms | `gui` | Tested without a screen, tool by tool; not yet seen on Windows |
| Windows launcher (`TWEX.bat`) and a PyInstaller build (`TWEX.exe`) | | Launcher logic tested; set-up and the PyInstaller build run on Linux; not yet run on Windows |

## Everything TWEX can't do (yet)

| Can't do | Why | Use meanwhile |
|---|---|---|
| Run anything on Windows or in the game, or say how a change plays | This project has no Windows machine or game; every claim above is from tests | Your PC: TWEX plans every step (`play`, `test-load`, `engine build`, `tools run`) and runs it there on your word |
| Build the engine | Needs Windows and Visual Studio | `engine build --run` on your PC, or `engine remote-build` to a Windows machine |
| Battle maps and settlements (`.world`, `.worldterrain`, `.worldpathfinding` and their siblings) | Large binary formats tied to the engine's battle code | The engine's battlefield editor (`tools run`), IWTE |
| Make textures, models, sounds or animations from nothing | Art and audio work | GIMP or Photoshop, Blender (TWEX's Blender bridge), 3ds Max, Audacity; TWEX converts, packs and checks the result |
| New motion from nothing, and a clip on a textured model | 3D work | Blender with the bridge, 3ds Max or Milkshape with a `.cas` exporter; the game itself |
| Read or edit a whole saved game | Past the header a save is the engine's whole campaign state | The game; TWEX reads the header |
| Decode the events pack record by record | Its layout is the engine's internal sound tables and changes between versions | The engine rebuilds it (`tools run`); TWEX checks its header and version |
| Multiplayer play, lobbies and servers | Live network services | The game |
| Movies (`.bik`) and font picture sheets | Proprietary tools | RAD Video Tools, existing font tools; TWEX checks the references |
| The Rome HUD mock-up | The HUD's places are fixed in the game's exe | Warrior_Queen's UI editor |
| Make or start the Windows build VM; merge engine branches | Machine set-up | M2TW Build Tool (`m2tw-vm-setup.sh`, Branches tab) |
| Run several test packs in one batch | Not built yet | REX/M2EX testing hub's `rex_testhub batch` |
| `skeletons.dat` is written but untested | No game pack has been compared yet | `anim skelpack-verify` against the game's own pack before relying on it |
| Archives, `.strings.bin`, sound packs and `.texture` files written by TWEX | Written from the engine's readers; not yet loaded by the game | Load them in game before a release |
| Checks of complete REX mods | No complete REX data set has been checked | Treat REX findings as a first pass |

## Install

On Windows, `TWEX.bat` does all of this for you ([start here](#start-here-on-windows)). By hand:
Python 3.10 or newer. The core has no other dependencies; the window needs PySide6.

```
cd TWEX
python -m pip install -e .            # core, command line, MCP server
python -m pip install -e ".[map]"     # and the map editor's commands (numpy, Pillow)
python -m pip install -e ".[gui]"     # and the window (twex gui, or twex-window), with the map editor
```

## Every workflow

Every job below works three ways: in the window (the page named), on the command line (`twex ...`,
or `TWEX.bat --cli ...` on Windows) and through the MCP server (the same command as a `twex_*` tool).
Output is JSON. Put `--text` before the command for a readable summary. Nothing is written until
you add `--save` (or press **Save** in the window after the preview).

| Job | Window page | Commands, in the order you use them |
|---|---|---|
| Start a new mod | Mod | `new mod PARENT NAME --game m2ex|rex --base-data GAME [--from-campaign C] --save`, then `cfg new MOD --save` |
| Work on a copy | Mod | `copy MOD DEST` |
| Find what is wrong | Check and fix | `check MOD --base-data GAME [--only ...]`, `fix MOD all`, `fix MOD all --save`, `history MOD`, `undo MOD ENTRY` |
| After a crash | Play and test; Settings, crashes and engine tools | `triage MOD --base-data GAME`, `log GAME`, `crash-dump FILE.dmp`, `saves info FILE.sav`, `cfg read MOD/MOD.cfg`, `cfg preset MOD/MOD.cfg scripts --save` for more logging |
| Start the game and test it loads | Play and test | `play MOD [--start]`, `test-load GAME --mod mods/MOD --case menu,campaign --run` |
| Change the campaign | Campaign; Map | `campaign MOD`, `strat ops`, `strat edit MOD OPS --save`; the map with `map info`, `map render`, `map edit` |
| Balance and simulate | Simulation | `sim run`, `sim batch MOD --turns 60 --runs 50`, `sim diff MOD --against COPY` |
| Units, models, animations | Animations; Check and fix | `check --only units models anim`, `anim ...` (28 commands), `ex units`, `ex units-edit` |
| Textures | Sounds, textures and text | `texture scan FOLDER`, `texture info FILE`, `texture to-texture FILE.dds --save`, `texture to-dds FILE.texture --save`, `texture change FILE --width 512 --save` |
| Sounds and music | Sounds, textures and text | `sound overview MOD --base-data GAME`, `sound events MOD --query X`, `sound find MOD SAMPLE`, `sound pack PACK.idx`, `sound unpack PACK.idx DEST --save`, `sound trim FILE --start 1 --end 5 --save`, `sound pack-build MOD Music --source FOLDER --save`, `sound voicelines MOD` |
| Text and translations | Sounds, textures and text; Archives | `lang overview MOD`, `lang compare MOD french`, `lang export MOD french SHEET.csv --only-missing --save`, `lang import MOD french SHEET.csv --save`, `archive strings-build FILE.txt --save` |
| Historic and custom battles | Battles and release | `battles list MOD`, `battles categories MOD`, `battles categories-edit MOD OPS --save` |
| Battle maps of settlements (Medieval II) | Battles and release > Battle maps | `battles maps MOD --base-data GAME`, `iwte status --exe YOUR_IWTE`, `iwte view MOD X.world --out PIC.png`, `iwte open MOD X.world --save`, `iwte bring MOD --save` |
| Look inside a save, compare two, edit a copy (Medieval II) | Saves | `saves tool --folder YOUR_COPY`, `saves show FILE.sav problems`, `saves compare OLD.sav NEW.sav`, `saves edit FILE.sav NEW.sav --edit "set-treasury england 50000" --save` |
| Campaign and battle AI | Campaign AI; Battle AI | `ai overview MOD`, `check --only ai`, `ai presets`, `ai new`, `ai assign`, `ai profile-export`, `ai bai`, `ai formations` (24 commands) |
| Engine switches and additions | Engine additions | `ex ...` (14 commands), `check --only ex` |
| Engine settings | Settings, crashes and engine tools | `cfg options log.`, `cfg read FILE.cfg`, `cfg set FILE.cfg '{"video.windowed": "true"}' --save`, `cfg presets`, `cfg preset FILE.cfg sounds --save` |
| Scripts | Scripting; Script templates | `script events`, `script api`, `script new`, `script convert`, `script templates`, `script template-add`, `script lint` |
| Archives | Archives | `archive list`, `archive extract BASE PACKS --save`, `archive build DIR OUT.pack --save` |
| Rome's interface | Interface | `ui sprites`, `ui layout`, `ui set-sprites ... --save`, `ui set-layout ... --save` |
| The engine | Engine; Engine edits | `engine doctor`, `engine source SOURCE`, `engine plan`, `engine build --run`, `engine status GAME`, `engine install`, `engine add ...`, `engine branches`, `engine remote-build` |
| The engine's own tools | Settings, crashes and engine tools | `tools list`, `tools run GAME_FOLDER TOOL [--arg X] --run`, `tools converters SOURCE` |
| Which files the engine reads | Settings, crashes and engine tools | `files catalogue [QUERY]`, `files mod MOD`, `files refs MOD FILE` |
| Test packs | Test packs | `testpack kit`, `testpack new`, `testpack check`, `testpack install`, `testpack report`, `features MOD` |
| Release a version or a hotfix | Battles and release | `release manifest MOD --save`, `release diff OLD NEW` (says whether it needs a new campaign), `release hotfix OLD NEW OUT [--only save_ok] --save`, `release package MOD OUT --save`, `release verify INSTALLED MANIFEST` |
| Put the agent in a project | AI and agents | `agents install PROJECT --save`, `agents plugin FOLDER --save` |

`twex <command> --help` shows every option. Examples: Put `--text` before the command for a readable summary.

```
twex about
twex games                                   # the two engines side by side
twex check  MOD --base-data GAME             # what is wrong, with file, line and fix
twex triage MOD --base-data GAME             # checks + the game's log + what to do first
twex fix    MOD all                          # a dry run: what the fixes would change
twex fix    MOD all --save                   # write it, with a backup
twex history MOD                             # the saves
twex stats                                   # how TWEX's runs went, and each mod's open and solved issues
twex undo   MOD <entry>                      # take one back
twex strat ops                               # the campaign operations
twex strat edit MOD '[{"op": "faction_field", "faction": "gauls", "key": "denari", "value": 12000}]' --save
twex new mod PARENT NAME --game rex --base-data GAME --from-campaign imperial_campaign --script hello --save
twex script events Turn --game rex
twex script api money
twex script convert campaign_script.txt --game m2ex --mod MOD --save
twex engine plan SOURCE --game rex --package
twex engine status GAME
twex sim batch MOD --turns 60 --runs 50
twex sim diff  MOD --against EDITED_COPY --runs 50      # what a change moved, per faction
twex port-report MOD --to rex                # what the mod uses that REX lacks
twex archive list GAME/data/packs/data_0.pack --match "*.txt"
twex archive extract BASE_COPY GAME/data/packs/*.pack --match "*.txt,*.xml" --save   # loose base data for --base-data
twex play MOD                                # how the game starts the mod; --start starts it
twex test-load GAME --mod mods/MOD --case menu,campaign --run   # does it load? (off Windows add --runner wine)
twex map info MOD                            # the map: size, provinces, campaigns, problems
twex map render MOD map.png --view political --scale 4
twex map edit MOD '[{"tool": "studio_paint", "layer": "regions", "value": "A_Province", "area": {"rect": [10, 10, 14, 12]}}]' --save
twex map tools                               # what map edit and the MCP server can do
twex archive build MOD/data/text MOD/packs/mytext.pack --prefix data/text --save
twex archive strings GAME/data/text/menu_english.txt.strings.bin --out MOD/data/text/menu_english.txt --save
twex archive strings-build MOD/data/text/menu_english.txt --save       # the .txt.strings.bin beside it
twex script templates faith                  # KingSav3ge's script templates; template-add puts them in a game
twex script template-add GAME court_favour --save
twex script lint GAME/script/modules         # the templates' three Squirrel checkers
twex features MOD --used                     # which REX/M2EX features the mod names
twex testpack new PACKS m2ex-dismount-basics --engine m2ex --features hd_visuals --save
twex testpack install PACKS/m2ex-dismount-basics MOD --save
twex engine mod-apply event.json MOD --format campaign --save        # an event draft into the mod
twex engine add condition cond.json --repo BRANCHES.git --branch my-feature --save   # commit to a branch
twex engine remote-build SOURCE builder@winbox --branch my-feature --config Release --run
twex ui layout MOD/data/menu/main.lnt
twex ui set-sprites MOD/data/ui/roman/interface/strat3.sd.xml '[{"name": "radar", "x": 12}]' --save
twex engine build SOURCE --game m2ex --config Release --method msbuild --run
twex anim overview MOD --base-data GAME     # which route the game reads its battle animations by
twex check MOD --base-data GAME --only anim  # what the engine would drop or ignore
twex anim cas MOD/data/animations/x/slash.cas
twex anim cas-edit slash.cas '[{"op": "speed", "factor": 1.25}, {"op": "make_odd"}]' --out fast_slash.cas --save
twex anim edit MOD '[{"op": "add_type", "name": "my_fast", "parent": "MTW2_Swordsman"}]' --file descr_skeleton_ex.txt --save
twex anim unpack GAME/data/animations UNPACKED --match swordsman --save
twex sound overview MOD --base-data GAME   # which sound route the game takes
twex check MOD --base-data GAME --only sound texture lang battles battlemap cfg files
twex release diff OLD_VERSION NEW_VERSION   # does it need a new campaign?
twex cfg preset MOD/MOD.cfg scripts --save   # turn on script logging
twex crash-dump GAME/crash.dmp
twex gui MOD
```

`MOD` is the folder with `data` inside it. A mod holds only the files it changes, so give
`--base-data` (the game folder, or the mod it builds on) for everything else to be followed.
[docs/WALKTHROUGH.md](docs/WALKTHROUGH.md) goes from an empty folder to an edited, checked
campaign on each game, and repairs a damaged mod.

### With Claude Code, Codex or any MCP client

```
twex mcp
```

starts the tool server on stdin/stdout. For Claude Code, add it to `.mcp.json`:

```json
{"mcpServers": {"twex": {"command": "twex", "args": ["mcp"]}}}
```

For Codex, add to `~/.codex/config.toml`:

```toml
[mcp_servers.twex]
command = "twex"
args = ["mcp"]
```

[AGENTS.md](AGENTS.md) is the short guide for assistants. `twex agents install PROJECT --save`
puts the TWEX Agent's lead agent and its helpers in `PROJECT/.claude/agents` and its
skill in `PROJECT/.claude/skills`. `twex agents plugin FOLDER --save` writes the whole Claude Code
plugin (a local marketplace, with its commands, edit guard and TWEX as its MCP server); then
`claude plugin marketplace add FOLDER` and `claude plugin install twex-agent@tidemarch-local`.
The plugin's own README (in that folder) has the Windows steps.

The TWEX Agent for Codex (its 33 agents as Codex agents, the modding skill, five `$twex-*` skills
and an `apply_patch` hook that backs up hand edits the same way) is in
[codex-agent/](codex-agent/README.md). `python codex-agent/install.py` installs it from this
repository with the Python you run it with; the Windows bundle carries its own Python.

## The TWEX Agent team

The TWEX Agent (twex-agent 1.7.1) is a Claude Code plugin that ships inside TWEX. It works the way a
crew does: the Foreman takes the job, hands each part to the supervisor for that area, and each
supervisor runs its helpers. Every one of them works only through TWEX's tools, so every change has a
preview, a backup and an undo.

```
twex-modder (the Foreman)
├── twex-campaign-supervisor
│   ├── twex-cartographer          map files, regions, settlements, ports, rivers, heights, map.rwm
│   ├── twex-strat-planner         descr_strat starts, factions, characters, diplomacy
│   ├── twex-senate-designer       REX senates, offices, missions, event counters
│   └── twex-sim-analyst           seeded simulator runs, before and after
├── twex-armies-supervisor
│   ├── twex-roster-merger         porting units and rosters from another mod
│   ├── twex-modeldb-surgeon       battle_models.modeldb entries, counts, lengths
│   ├── twex-texture-artist        .texture and DDS files                      (new in 1.7.0)
│   ├── twex-animator              battle animations, skeletons, animation packs
│   ├── twex-unit-features         dismounting, spacing, several models, replenishment
│   ├── twex-unit-balancer         unit stats and costs, with simulator evidence
│   └── twex-battle-designer       historic battles, custom battle categories  (new in 1.7.0)
├── twex-ai-tuner (the AI lead)
│   ├── twex-cai-designer          campaign AI labels, personas, presets, profiles
│   └── twex-bai-designer          battle AI and formations, from the campaign AI's notes
├── twex-presentation-supervisor
│   ├── twex-art-director          unit cards, info pictures, banners, interface pictures
│   ├── twex-ui-designer           sprite sheets, menu layouts, the campaign HUD
│   ├── twex-sound-designer        sound events, packs, music, voice lines     (new in 1.7.0)
│   ├── twex-text-localizer        English strings files and their encodings
│   └── twex-translator            other languages, sheets, imports           (new in 1.7.0)
├── twex-engine-supervisor
│   ├── twex-engine-builder        engine builds, patches, installs, the engine's own tools
│   ├── twex-engine-settings       switch files, .cfg settings and presets
│   ├── twex-script-author         Squirrel modules and plugins, script conversion
│   └── twex-porter                moving a mod or feature between M2EX and REX
└── twex-quality-supervisor
    ├── twex-validator             a full check, and every file the engine reads (read-only)
    ├── twex-crash-debugger        logs, crash dumps, saved games, settings (read-only)
    └── twex-release-packager      manifests, diffs, hotfixes, packages, install checks
```

Thirty-three agents in all: the Foreman, five supervisors, the AI lead and twenty-six helpers. To
install: `twex agents plugin FOLDER --save`, then `claude plugin marketplace add FOLDER` and
`claude plugin install twex-agent@tidemarch-local`; or `twex agents install PROJECT --save` for a
single project. The plugin's README has the Windows steps. The agent's self-test passes against TWEX
1.1.0 and `tests/test_agent_sync.py` keeps its tool map in step with TWEX's 231 tools. It has not yet
been run in a real Claude Code session.

## The run log

TWEX keeps a small log of its own runs in its settings folder (`%APPDATA%\TWEX\run-log`): the time, the tool, how
it ended, how long it took, the mod's folder and an error's text, and for each fully checked mod its list of issues.
It stays on your computer; nothing is sent. `twex stats` reads it. Set `TWEX_RUN_LOG=0` to turn it off, or delete the
folder to clear it.

## Your files are safe

- Nothing writes without `--save` (`save: true` over MCP). Without it you get the plan: each
  file that would be created or changed, and why.
- A save copies every file it replaces into `.twex/history` inside the folder first, and
  `twex undo` puts them back. Undo refuses if a file was changed since, unless told otherwise.
- The TWEX Agent's hand edits (Claude editing a file directly, not through a TWEX save) are
  backed up into `.twex-agent-backups` before the first edit of each session. `twex history`
  and the History page list each session as `agent-<date>_<session>`, and `twex undo` puts its
  files back and removes the ones it created.
- Nothing is written outside the folder named, and the base data folder is never written to.
- `archive extract` never replaces a file that is already there.
- A campaign edit whose result would not read cleanly is refused whole.
- Text files keep their encoding, line endings and every line that wasn't edited.

## What the checks do and don't cover

`twex check` reports which files it read and which it could not find. A rule whose file is
missing does not run, so "0 findings" from a mod checked without its base data covers little.

The rules have run on the engines' own four campaigns, one REX example mod, and one complete
M2EX mod (Deus Lo Vult: Ascendance: 202 factions, 876 settlements, a 4080 x 2040 map). That
mod runs in the game and the check reports nothing fatal on it, after four reader faults it
exposed were fixed. No complete REX data set has been checked yet, so on Rome the unit, model,
building, map and reference rules have only met this project's small test mods. Nothing here
has been run in the game by this project. See [docs/FIELD_NOTES.md](docs/FIELD_NOTES.md).

## Development

```
python -m unittest discover -s tests -t .
python -m pyflakes src/twex tests            # the vendor folder is not ours to tidy, and studio/ is kept as M2EX Studio has it
```

| Folder | What's in it |
|---|---|
| `src/twex/games.py` | What differs between M2EX and REX |
| `src/twex/actions.py` | Every feature as a function with plain arguments and plain results; the CLI, MCP server and window call only this |
| `src/twex/formats` | Reading the games' files |
| `src/twex/mod.py` | Finding a mod's files, with a base data folder behind it |
| `src/twex/save.py` | Save plan, history and undo: the only way anything is written |
| `src/twex/check` | Rules and automatic fixes |
| `src/twex/edit` | The `descr_strat.txt` editor and the operations over it |
| `src/twex/script` | Events, conditions, the Squirrel API, conversion, new scripts |
| `src/twex/engine` | Source check, build plan, build stamp, install |
| `src/twex/gamelog.py` | Reading `system.log.txt` and crash reports |
| `src/twex/diagnose.py` | The last error before a crash and the likeliest causes, for `triage` |
| `src/twex/sound`, `texture`, `lang`, `battles`, `settings`, `files`, `release`, `saves.py`, `dump.py` | 1.1's gap work: sounds, textures, languages, battles, `.cfg` settings, the engine's file list, releases, saved games, crash dumps; `engine/tools.py` the engine's own tools; `cli_more.py`, `mcp/more.py` and `gui/more_page.py` their commands, tools and window pages |
| `src/twex/agents` | The TWEX Agent (`twex-agent/`, Ian's plugin folder, its tool map kept in step with TWEX) that `agents install` and `agents plugin` write out |
| `src/twex/sim` | The campaign simulator |
| `src/twex/studio` | The map editor, ported from M2EX Studio (its own formats, map document, painting, checks, window, MCP tools and plugins); `studio/cli.py` is `twex map` |
| `src/twex/cli.py`, `src/twex/mcp`, `src/twex/gui` | Command line, MCP server, window (`gui/look.py` the page rail and formatting, `gui/map_page.py` the Map page, `gui/ui_page.py` the Interface page) |
| `src/twex/paths.py` | TWEX's settings folder (`%APPDATA%\TWEX`, or `TWEX_CONFIG`): the map editor's settings, your plugins, load-test results, build logs |
| `src/twex/readable.py` | Readable text for every result: what `--text` prints and the window shows |
| `TWEX.bat`, `launcher/` | The double-click launcher for Windows and its set-up |
| `codex-agent/` | The TWEX Agent for Codex: agents and the modding skill made from the Claude plugin by `sync.py` (run it after changing an agent or the skill; a test fails until you do), its own skills, hook and installer, and `build_bundle.py` for the Windows bundle |
| `web/`, `TWEX Map (browser).bat` | The map editor's browser edition: the page, the bridge to `twex.studio`, and its build |
| `packaging/` | The PyInstaller spec and build script for `TWEX.exe` |
| `src/twex/vendor` | Warrior_Queen's files carried unchanged, with their licences |
| `tests` | Tests, on small mods written to a temporary folder |
| `docs` | [Plan](docs/PLAN.md), [feature map](docs/FEATURE_MAP.md), [walkthrough](docs/WALKTHROUGH.md), [field notes](docs/FIELD_NOTES.md), [simulator](docs/CAMPAIGN_SIM.md) |

See [CONTRIBUTING.md](CONTRIBUTING.md) and [HANDOFF.md](HANDOFF.md).

## Licence

Free, source always available, never sold: **CC BY-NC-SA 4.0 plus a source-availability
requirement**, the terms Warrior_Queen set for the M2TW Build Tool, adopted for this whole
project. In short: credit the authors, keep the same licence, charge nothing, and publish the
source of anything you build with it. See [LICENSE.md](LICENSE.md) for the full terms.
