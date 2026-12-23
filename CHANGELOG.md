# Changelog

Every TWEX version, newest first. Work done after the newest version is in [HANDOFF.md](HANDOFF.md) until the next version is cut.

## Unreleased: campaign editors

Four editors on a new window page, **Campaign editors**, each with a command and MCP tools
([docs/CAMPAIGN_EDITORS.md](docs/CAMPAIGN_EDITORS.md)).

- Family trees (`twex family`): wives, children, heirs, ages and portraits for both games, and what the game would drop.
- Campaign rules (`twex rules`): the 272 settings of Medieval II's `descr_campaign_db.xml`, each with its default, range and
  meaning, or "unknown"; and the lines in a mod's file that do nothing.
- Data forms (`twex forms`): mercenaries, rebels, events, religions, cultures, mounts, resources, names, guilds and
  disasters, line by line. Lines TWEX doesn't know are kept as they are and shown so.
- Settlements in bulk (`twex settlements`): add, raise or remove buildings and garrison units in every settlement that
  fits a filter by owner, region, level, city or castle, or building. A building's `requires` line is checked where the
  files can settle it; the settlements that fail it, or that depend on play, are listed.
- Rename a faction everywhere (`twex faction rename`): data files, texts, battle models, scripts and the pictures the
  game finds by its name. Places that only have the same word are left and listed.
- One emblem for all of a faction's pictures (`twex faction emblem`), each at its own size.
- Join two neighbouring regions (`twex regions merge`), with mercenary pools, victory conditions and music lists.
- Radar maps drawn from the regions map in the owners' colours (`twex radar draw`).
- Effects text of traits and ancillaries written from their effects (`twex effects write`, and a button in both forms).
- Several campaigns in one mod (`twex campaigns`): list them, copy one into the menu's custom campaigns, rename it, and
  set the menu's title and description for the campaign and for each faction. TWEX now also finds the campaigns in
  `campaign/custom`.
- The unit list for Feral Interactive's Medieval II unit card scene for Blender (`twex portraits list`).
- Line the map up with the real world without the internet (`twex earth`): work out where the map lies from a few towns,
  and redraw a map picture with known corners to lie over it.
- Unit models in 3D (`twex models`, and a **Unit models** tab to turn and zoom them): a unit in a faction's textures, in any
  pose of its skeleton, on its mount, weapons in hand. Unit cards and info pictures are drawn from it for every owner that
  lacks them, siege engines with their crew and ships included. A new Medieval II battle model can be made from parts of
  several, also from Milkshape `.ms3d` files; TWEX says that it isn't proven in the game.
- Unit sprites (`twex models sprites`): which battle models name a sprite that isn't there, and drawing them from the model.
  A mixed model gets its own. None has been seen in a battle yet.
- The campaign map in 3D (`twex places map`, and a **Map in 3D** tab to move, turn and zoom it): the ground from heights, ground
  types and climates, rivers, borders, owners, mountain rock, trees in summer or winter, roads and bridges, and the models of
  settlements, ports, forts, watchtowers, resources and characters.
- A campaign map model of its own for one settlement, port, fort, watchtower or resource, or scenery on empty ground
  (`twex places`), through a script TWEX writes for M2EX and REX; and other models for the map's bridges. Not proven in
  the game yet.
- Change the size of the whole campaign map (`twex mapsize`, and **Resize map** on the Map page): open sea added at the sides, or
  the same land on up to 8 times as many tiles each way. Every coordinate in the campaigns, events, disasters, script lines,
  historic battles and custom battle places moves with it, and maps with `map_heights.hgt` can now be resized too. Squirrel and
  Lua scripts that may hold coordinates are listed. Not proven in the game yet.
- Script templates: their settings as fields to fill in (`twex script settings`, and a box on the Script templates page), with
  each one's meaning and shipped value. Only the values change in the script.
- Small test mods for what only the game can prove (`twex testpack kit`), each with a list of what to look for.
- Medieval II's battle maps (`twex battles maps`, a **Battle maps** tab and the check group `battlemap`): is every settlement's
  set of `.world` files complete, which culture has no maps, and which sets are copies still pointing at the model they came from.
- With your own copy of IWTE, a separate program by wilddog and Makanyane that TWEX neither includes nor downloads
  (`twex iwte`): look at a battle map in TWEX's 3D view, or open a copy of it in IWTE and bring the changes back with a preview,
  a backup and undo.
- A **Saves** page. With your own copy of Med2 Save Parser, a separate program by Myarta / Grommit that TWEX neither includes nor
  downloads (`twex saves tool`): what is inside a Medieval II or M2EX campaign save, with links to the mod's files; what changed
  between two saves; an edited copy, after TWEX has shown every value that differs; and the check group `antitraits`. No edited
  save has been loaded in the game yet.
- Pictures resized, recoloured and converted, one or a whole folder (`twex texture change`), and sounds cut to a part of
  themselves (`twex sound trim`).
- `twex check` reads a `battle_models.modeldb` that is written on one line. It reported every unit's model as missing.
- A map edit in a mod without a names file of its own no longer leaves an empty one, which would have hidden the game's
  names of regions and settlements.
- `.mesh` files whose first list has an object number are read and written back unchanged. Most of DLVA's are such files.
- The building form's recruit table can be narrowed by unit name and by the factions a line is open to.
- The simulator, `twex check`, `twex campaign` and mod comparisons count the units in a settlement's own `garrisoned_army`.
- The unit, building, trait and ancillary forms say once that a text file is missing, not once for every text.
- The unit form knows M2EX's crowd spacing lines and M2EX's and REX's `soldiers` block (several models for each armour
  level), and puts a new line where the engine reads it.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder

Mylae's M2TW Mod Editor, https://m2tw-editor.base44.app (ideas only)
- TWEX's windows are taken down before Python ends. Left to Python, that sometimes crashed as it closed, seen in the
  window tests.
- The Map page could stop TWEX as a background job ended: the job's thread was let go before it had finished.

## TWEX 1.3.2: more false alarms fixed

2026-12-22. Details in [HANDOFF.md](HANDOFF.md).

- Map: lakes and the sea's other blues (red 41 with green 140 or 141) are water, as in both engines. They are no longer
  a fatal "colour belongs to no region", and a port beside them is no longer dry.
- Rome (REX): campaign map characters are checked by Rome's own clip names (`stand`, `stand_to_walk` ...) and need no
  default pose; `geography_source text` looks for Rome's `descr_geography.txt`; commas between a mercenary pool's
  regions are read as separators.
- `ui_panels` takes on and off as well as true and false. TWEX notes that only newer engine builds read it.
- Scripts: an engine call inside a `try`, or in a list of ways that a loop tries in turn, is no longer reported as an
  unknown member or as the `campaign` pitfall. With an engine checkout, names its source registers count as known even
  when its API file hasn't been written again yet.
- campaign_script.txt: the lines inside `add_events`, `spawn_army` and `set_faction_banner` blocks are no longer
  taken for unknown commands.
- `ex catalogue` reads newer engine sources properly: on/off switches, settings that may stand on several lines, and
  no words from other files' parsers.

## TWEX 1.3.1: the run log, twex stats and false alarms fixed

2026-12-22. Each item has its own entry in [HANDOFF.md](HANDOFF.md).

- The run log: every command, MCP tool call and window action is recorded on your computer as ok, problems found,
  refused or crashed, with its time and any error. It is on by default and never sent; `TWEX_RUN_LOG=0` turns it off.
- `twex stats` (`twex_stats`, and the window's "TWEX's runs" tab) shows those runs, the last failures, and for each
  fully checked mod which issues are open, new, solved or back.
- The MCP server no longer stops when a tool hits an error TWEX didn't expect.
- False alarms fixed: units reported without a model because the base game's `descr_caps_ex.txt` was read as the
  mod's, mercenaries with a comma after the name, short wasteland records, battle_models.modeldb names that end in
  a space (now a warning), and a config_ai_battle.xml that starts with a UTF-8 byte order mark.
- The script templates are re-synced to the templates repo at 858c231: real beliefs in 13 REX modules.
- The TWEX Agent is 1.7.1, so installed copies pick up what was added since 1.7.0.

## TWEX 1.3.0: a script converter that runs, shared script templates and fixes

2026-12-22. Each item has its own entry in [HANDOFF.md](HANDOFF.md).

- The script templates are re-synced to the templates repo at febf4ce: the engine UI hooks, 7 new M2EX modules,
  the input, marks and movie framework files, and 21 modules now written once for both games. That makes 74 M2EX
  modules and 62 REX modules. `script templates` reads a shared module's header and code from its shared file.
- A script converter that runs: `twex script convert --game m2ex|rex` now writes Squirrel for the engine's real
  script API (`::events.on`, `evaluateCondition`, `runScriptCommand`), one file per engine with its runtime inside,
  and a report that says, line by line, what won't run as written. Tested by compiling and running the output in the
  engine's own Quirrel version. The old portable output stays behind `--writer original`.
- A new agent, twex-script-converter, takes a campaign_script.txt through that report to a module per engine.
- Agents: `/twex-agent:changelog` (Codex `$twex-changelog`) writes Discord-ready release bullets in chat, and
  the crash debugger works by hypotheses it tries to disprove and checks the engine-side crash patterns first.
- The Codex installer updates and uninstalls after the Codex app has rewritten its settings file and dropped the
  installer's marker comments; it used to stop.
- The test for file names that differ only by case is skipped on disks that ignore case (Windows, macOS), where it
  could never pass.
- The last good start: when a start from TWEX reaches the campaign map, the mod is kept in
  `<mod>/.twex/last-good`. `triage` uses it as its baseline when none is given, `twex mod-diff MOD`
  compares with it, and `twex last-good` shows or takes it.
- Seven more Check map fixes in the map editor, and Fix everything (in the map window, the browser
  edition and `studio_fix all`).
- Rome Remastered scripts on REX: `check --only script` flags what REX's campaign_script can't parse or do
  (`for_each unit`, bracketed condition groups, `local_settlement`, `destroy_unit` and more).
- Rome Remastered's EDB grammar (tags, aliases, classifications, no_building_tagged), its
  data_controlled_*.json files and descr_campaigns.txt are checked, and faction groups count as faction names.
- Also checked: RR's toggles/ folder, the six feral_descr_* files and descr_sm_resources.txt's JSON form, whose
  resources now count in the descr_strat check.
- REX's script limits go by the installed build: a REX.exe from Dec 12 2026 on isn't flagged for what it fixed.
- EDB traps: an upgrade with construction 0 never finishes, and a level no upgrade leads to can't be built.
- descr_pip_backgrounds_ex.txt is checked, and so are battle maps (map.wfc) saved by x64 builds before the
  road-count fix, which load flat.
- Voice sets defined with M2EX's game.unitAudio module no longer show as missing.
- The TWEX Agent (Claude and Codex) has a new reference on Rome Remastered data, REX and M2EX.
- The TWEX Agent knows how to work on DLVA itself (sources, claims, handoffs, historical research) and how to read
  a selection copied from the map window, so the separate M2EX Studio plugin is no longer needed for either.

## TWEX 1.2.9: Rome Remastered data, baselines, mod-diff and fixes

2026-12-21. Each item has its own entry in [HANDOFF.md](HANDOFF.md).

- The map editor's low fertility, high fertility and sparse forest ground colours match the engine.
- Rome Remastered data is read: its JSON faction file, its unit and strat model lines, its file list.
- Every save plan's preview shows the exact lines each file gains and loses.
- `check` and `triage --baseline GOOD_COPY` mark the findings a known-good copy has too; wastelands
  are read as cityless on purpose.
- `twex mod-diff OLD NEW`: what changed between two copies of a mod.
- The crash file uses only this start's crash report, keeps the previous game log, and gives real times.
- The browser edition frees a map as soon as it is let go, so reopening a large mod doesn't run out of memory.

## TWEX 1.1.0: the animation part

Asked by Ian on 2026-12-20: "Build them into TWEX", about the four things TWEX 1.0.0 left out of
animation editing. This file covers that part of 1.1. The rest of 1.1, and the final README, come from
the wider sweep of gaps that is being built alongside it. The guide is [docs/ANIMATION.md](docs/ANIMATION.md).
The TWEX Agent is 1.6.0 to match, and its twex-animator helper does all four.

### Where it came from

The engines' source (KingSav3ge/m2tw at 51f3291), read for facts with nothing copied (see NOTICE.md):
the `.mesh` layout and how a soldier is skinned, the `.cas` geometry chunks, how the model database reads
`descr_model_strat.txt`, which slots a campaign map character plays, and every field of a skeleton pack
record with the sums the engine uses to work it out (the strike and defence tables, the bind matrices,
speeds, angles). No community format notes were used.

### What is new

- **A clip on the unit's model** (`anim/mesh.py`): `.mesh` battle models read and written byte for byte
  (Boost binary archive of the mesh list: streams, variation groups, materials, bone map), checked
  (stream lengths, triangles past the vertices, slots the bone map doesn't name, slots that name no bone
  of the skeleton), and skinned on a clip the way the engine does (two bones per vertex, against the
  skeleton's bind pose from `skeletons.dat`, the type's `default` clip or the clip's first frame). The
  models that wear a skeleton type come from `battle_models.modeldb` or `descr_model_battle.txt`.
  Commands `anim models`, `anim model`, `anim model-pose`; the Clips tab's **Model** row draws the model
  moving with the bones.
- **Campaign map characters** (`anim/strat.py`, `anim/casgeo.py`): `descr_model_strat.txt` read as the
  model database reads it (skeleton, scale, indiv_range, textures, `model` and `model_flexi` lines and
  their LOD files), the 42 map slots a character plays (stand, the walk set, turns, selected, agent and
  army actions) shown for its skeleton type with its parents', the walk clip's ground travel, and the
  geometry of `.cas` models (rigid, flexi and weighted objects) drawn on a clip. Commands `anim strat`,
  `anim strat-model`; checks `strat.skeleton_missing`, `strat.model_file_missing`, `strat.slot_missing`,
  `strat.no_skeleton`, `strat.no_indiv_range`, `strat.type_no_name`, `strat.expected_type`; the
  Animations page's **Campaign map** tab.
- **Writing skeletons.dat, UNTESTED** (`anim/skelpack.py`): every field of a skeleton record read,
  written and worked out from `descr_skeleton.txt` and the clips as the engine's text reader and finalise
  do: bones and IK, inverse bind matrices from frame 0 of the `default` clip, each slot's options and
  events, parent slots and `remove_attack_anims`, speeds and the "can shoot" and "turns on the spot"
  flags, the strike table (built from the attack slot names in slot order, with zone averages and the
  engine's alternate zones), the defence table (with the engine's habit of writing no-weight rows one
  place along), the variant and the strike settings. `anim skelpack-verify` works every type out and
  compares it field by field with a real pack: that check, on the game's own files, is what lifts
  "untested". `anim skelpack-read` shows every field of one packed type. Commands `anim skelpack-build`,
  `anim skelpack-verify`, `anim skelpack-read`; the **Skeleton pack** tab. A build refuses a
  descr_skeleton.txt with lines that stop the engine reading it.
- **The Blender bridge** (`anim/bridge.py`, `anim/blender/twex_anim_bridge`): a Blender add-on (2.93 or
  later) that imports a clip TWEX exported (`.twexanim.json`, with a unit model to animate against if
  wanted) as an armature and an action, and exports it back; TWEX puts the keys into the original `.cas`
  and keeps the rest of the file as it was, refusing a clip whose bones changed. Each bone rests at its
  base pose place turned a quarter turn about X, so Blender's pose values are the clip's own and nothing
  drifts; out and back unchanged is the same bytes. Commands `anim blender-addon`, `anim blender-export`,
  `anim blender-import`; the **Blender** tab.
- CLI: 11 new `twex anim` commands (28 in all). MCP: 11 new `twex_anim_*` tools (135 `twex_*` in all).
  The window's Animations page has three new tabs and the model preview. The agent (1.6.0): tool map,
  twex-animator, battle-animations.md and twex-coverage.md.
- `pyproject.toml` now ships `anim/data` and the Blender add-on with an installed TWEX (1.0.0 left
  `anim/data/anim_names.json` out of the package data; running from the folder was not affected).

### Tested, and not yet

Tested on Linux, 714 tests (692 passed, 22 skipped where a sample or tool isn't there), 23 of them new:
`.mesh` files written in the tests read back byte for byte, and the engine repository's own `.mesh`
script reads TWEX's files and writes the same bytes; `.cas` geometry written in the tests reads back (the
engine repository's `.cas` script reads it the same); skeleton records worked out from a test mod write,
read and compare clean, and the 1.0 pack reader reads them; the strike and defence row lists match the
engine's tables row for row; the Blender round trip is byte for byte, and the rest-pose sums are checked
in Python against Blender's posing rule; the window's new tabs are driven in the tests.

Not yet: a real `.mesh` or strat `.cas` from the game, the add-on run inside Blender, anything on Windows
or in the game, and above all a `skeletons.dat` compared with one the engine wrote. Run
`twex anim skelpack-verify` on a copy of the game (its own descr_skeleton.txt, clips and skeletons.dat)
before trusting a written pack; the parts most likely to differ are listed in its result and in
docs/ANIMATION.md (padding bytes, the "has translation" flag, the last bit of some floats, events on the
same frame, types with reference_points).

## TWEX 1.1.0: the gap work

Asked by Ian on 2026-12-20: "What else is there about M2EX/REX engine work or modding that TWEX
doesn't/Can't do but can? If we can make TWEX do it, make it do it", then "build it all into 1.1".
The survey found twelve jobs TWEX could take on and eight it can't. All twelve are built, each with
commands, MCP tools, a window page and checks. Read from the engine source for facts, nothing copied.

### What is new

- **Sounds** (`sound ...`, `check --only sound`): which route the game takes (events pack or the
  `descr_sounds*.txt` files), every event and where a sample is used, campaign voice lines, sound
  packs (`.idx`/`.dat`) listed, unpacked and built for the mod.
- **Textures** (`texture ...`, `check --only texture`): `.texture` files read, made from DDS and turned
  back, folders scanned for files the engine won't load.
- **Languages** (`lang ...`, `check --only lang`): which languages a mod has, keys missing against
  English, placeholders that differ, a sheet to export for translators and import back.
- **Battles** (`battles ...`, `check --only battles`): historic battles and custom battle unit
  categories, read the way the engine reads them, and edited.
- **Saved games** (`saves ...`): which mod, version and campaign wrote a save.
- **Releases** (`release ...`): a manifest with hashes, a diff that says whether a change needs a new
  campaign, a hotfix folder, a package, and a check of an install.
- **Engine settings** (`cfg ...`, `check --only cfg`): every `.cfg` option the engine knows (596) and
  its 217 log channels, a check that a `.cfg` says what its author thinks, presets for logging, and a
  new mod's `.cfg`.
- **Crash dumps** (`crash-dump`): what a `.dmp` shows: the exception, the module it hit, the system.
- **The engine's files** (`files ...`, `check --only files`): the 238 files the engine opens, what a mod
  has of them, and who refers to a file.
- **The engine's own tools** (`tools ...`): the campaign and battle editors, UI unpack and pack, modeldb
  decompile, map.rwm and more, planned and (on the user's yes) run; the model converters.
- **Mod chains**: a mod that builds on another (`features.mod=mods/a/b`) is read through its parents.
- **The TWEX Agent 1.7.0**: twex-modder is the Foreman over five supervisors and the AI lead, and four
  new helpers (sound designer, texture artist, translator, battle designer).
- **gamelog**: `log.to` is no longer used; the engine always writes `system.log.txt` beside its exe.

### Out of reach

The gap list (`TWEX-gap-list.md`) has all eight with why. In short: battle maps and settlements
(`.world` and its siblings), making art, models and animations from nothing, recording sound, a whole
savegame past its header, the events pack record by record, multiplayer, movies and font sheets, and
running the game or building the engine anywhere but Windows.

### Tested

The full suite passes on Linux (count in the README). Nothing has been run on Windows or in the game.

## TWEX 1.0.0: battle animations

Asked by Ian on 2026-12-20: "A matter we haven't touched for Twex and that I think would make a good 1.0
iteration addition. Animation editing." TWEX now reads, checks and changes the battle animations of
Medieval II on M2EX and Rome on REX. The guide is [docs/ANIMATION.md](docs/ANIMATION.md). The TWEX Agent is
1.5.0 to match, with a new helper, twex-animator.

### Where it came from

Every format and rule comes from the engines' source (KingSav3ge/m2tw at 51f3291, read for facts, nothing
copied; see NOTICE.md): the `.cas` loader, the animation database of both games, the pack file layout, the
text reader's word and phrase rules, the skeleton pack record, descr_skeleton_ex.txt, descr_monsters.txt and
M2EX's `animations.register`. The slot words (687 for M2EX, every packed slot in order; 299 for REX; the siege
engines' words) are a list made by `anim/engine_scan.py` (`twex anim names --engine-source` refreshes it).

### What is new

- **`.cas` clips** (`anim/cas.py`): read (versions 2.1 to 3.23, chunks TWEX doesn't change kept byte for byte),
  what the engine would do with them (even key counts, partial key tracks, too many bones, a version the
  loader refuses, a chunk that logs "out of sync"), a pose at any frame, and changes: speed, duration,
  resample, trim, reverse, make_odd (the engine's way, or drop or repeat), close_loop, scale, travel,
  normalise, times, graft (a bone and those under it from another clip) and join.
- **The skeleton files** (`anim/skeleton.py`): descr_skeleton.txt, descr_skeleton_ex.txt and
  descr_engine_skeleton.txt read step by step as the engine reads them: what stops the file, what drops a
  type, header words passed over, options never read (out of order, `--id`, a space where a tab belongs, the
  number after `-prob`). Edits a line at a time: set_anim, remove_anim, set_header (in the engine's order),
  add_type (parent or copy), rename_type (parents follow), remove_type, set_version, fix_options.
- **The packs** (`anim/pack.py`): pack.idx/.dat and skeletons.idx/.dat listed with their version against the
  descr_skeleton.txt Version line; one packed skeleton's bones, clips, impact points, defence, probability
  and events; packed clips turned back into `.cas` (bone names from skeletons.dat) and the skeletons pack
  written out as descr_skeleton lines with `.evt` files; a mod's own clip pack built from its loose `.cas`, the
  way the engine packs a clip.
- **Which route the game takes** (`anim/survey.py`): the packs or descr_skeleton.txt as text, and why.
- **Checks**, rule group `anim` (`check --only anim`), 32 codes, and the fix `anim.fix_options`.
- **M2EX scripted clips**: `anim script` writes `animations.register` definitions and checks them as the
  engine does; the checks read them in a mod's scripts.
- CLI `twex anim` (17 commands), MCP `twex_anim_*` (16 tools, 124 in all), the window's **Animations** page
  (with a moving stick-figure preview), the agent's twex-animator and `references/battle-animations.md`.

### Found on DLVA's descr_skeleton.txt (163 types, 5,385 anim lines)

Read whole, nothing that stops the file. When the game reads it as text: 168 anim lines carry options the
engine never reads (131 with `-evade` and 19 with `-parry` after `-fr`/`-if`, so those defences never evade or
parry and their `-evt` sounds are dropped; 3 with `--id`, 3 with `-fr-evt`, 3 with `id:`/`if:` lacking the dash;
9 where nothing after `-prob N` is read); 8 types have `reference_points` or `suppress_refpoints_warning` out of
order (the bowmen and the two gunpowder primaries), so the engine passes over them;
`MTW2_Halberd_Primary` and `MTW2_Halberd_primary` differ only in capitals. `twex fix MOD anim.fix_options`
reorders 153 lines (it doesn't touch the `-prob` ones, which need the engine fix). Whether DLVA's game reads
this file or its packs depends on its skeletons.dat, which wasn't in the checkout read.

### Not done, and why

- **Writing skeletons.dat**: its strike and defence tables, speeds and IK data are worked out by the engine
  from the clips; TWEX would have to restate that whole part of the engine. M2EX's descr_skeleton_ex.txt (on
  top of the packs) or a changed Version line (text route) are the ways in.
- **New motion from nothing, and a clip on a textured model**: that is 3ds Max, Blender or Milkshape with a
  `.cas` exporter, and the game. TWEX's preview draws the bones only.
- **Campaign-map (strat) model animations** beyond descr_skeleton's stratmap types, and Rome's skeletons.dat
  records (listed by name only).
- **Tested**: on clips and packs written in the tests and on DLVA's descr_skeleton.txt. Not on a real `.cas`
  from the game or an exporter, the game's own packs, Windows, or in the game.

### Tests

`tests/test_anim.py` (32), and the window, agent and count tests updated: 691 in all.

## TWEX 0.9.0: the gaps filled

Asked by Ian on 2026-12-20 ("Build them into TWEX"): build in what TWEX 0.8.2's README listed under
"What is not here yet", from the tools those rows named. Every row that could be done without a Windows
PC is now covered. The TWEX Agent is 1.4.0 to match.

### Archives and compiled text

- **Compressed archives.** `archive build` (and `twex_archive_build`) now LZO1X-compresses each 64 KiB block
  of a Medieval II `.pack`, as the game's own packs are, and keeps a block stored when compressing gains
  nothing. The encoder is new (`formats/lzo.py`), written from the LZO1X format the decoders read; every
  block is decoded again before it goes in, and the tests check its output against both of TWEX's decoders
  and the reference minilzo library (python-lzo). A `.pack` v4 gets zstd when Python has it (3.14, or the
  zstandard package), else it is stored; Rome's `.pak` has no compression. `--store` (or `compress: false`)
  writes the 0.8 way. On text the archives come out at about half their old size or less (13% to 47% on the folders of
  text TWEX itself ships); pack.exe's encoder may do somewhat better.
- **Writing `.strings.bin`.** `archive strings-build` (`twex_strings_build`, the Archives page) compiles a
  mod's strings `.txt` into the `.txt.strings.bin` the engine also reads. Written from the engine's own
  string table reader (read for facts): version 0x08000002 with tag and value per entry, or 0x08000001 (by
  position) for the five tables the engine reads that way (shared, tooltips, battle, strat, battle_ed). The
  `.txt` is read the way the engine reads it (`{tag}value`, `¬` and `#` comments, `\n` escapes). The engine
  reads a `.bin` only where the same folder has no `.txt` of that name; the result says so.

### Checks that read the game's packs

`Mod` (and so `check`, `triage`, the simulator and every reader) now finds a file the mod and base data
don't have loose in the archives the game reads: the mod's own `packs` folder, then the game's `packs`
(the base data folder's, or the game the mod sits in under `mods`). Each such file is unpacked once into
TWEX's settings folder (`pack-cache`) and read from there. Findings show it as `(pack data_0.pack) data/...`,
and `check` lists them under `read_from_packs`. `TWEX_PACKS=0` switches it off. The packs are read with
M2EX Studio's pack reader, as the Map page reads them.

### Ian's M2EX Script Templates, and their three checkers

- The 67 templates (with the panel kit's renderer, the docs, campaign script patterns and data templates)
  ship in `src/twex/script/templates`, copied unchanged from KingSav3ge/M2EX-Script-Templates (MIT, commit
  5a7cadd). `script templates` lists them with what each does and which others it needs (worked out from
  their NEEDS lines and the root names each defines); `script template NAME` shows one (or a document:
  load_modules, ui_main_patch, edct_patterns, notes, guide, ...); `script template-add GAME NAMES` plans
  them and everything they need into `GAME/script/modules`, with the renderer when the panel kit is in,
  and says what is left to do (data tables, prefixes, the ui/main.nut change, which start in dry run).
- `script lint PATH` runs the three checkers (pitfalls, lint, freevars), ported from the templates' tools
  as functions. On all 68 shipped `.nut` files the ported pitfalls and freevars report exactly what the
  originals report. Run on the templates themselves they point at six lines worth a look (two
  `hasSeaAccess`, three `::campaign.`, one `.find(`), all inside guarded or fallback code.
- MCP: `twex_script_templates`, `twex_script_template`, `twex_script_template_add`, `twex_script_lint`.
  Window: the new **Script templates** page.

### Test packs and the feature scan (Warrior_Queen's testing hub)

- `testpack new|check|list|install|report` work with packs in the hub's `pack.json` format: make one (overlay
  or modfolder), check it (fields, the folder its install mode needs, files that look like game assets), list
  the packs under a folder and, with `--game-dir`, which the installed build can run (every feature a pack
  needs is among the build matrix's features for that build), install it into a mod as a save plan (undo
  takes it out; the hub's installer left `.bak` files), and fill in the hub's test-report form as text to
  paste. Nothing is sent anywhere.
- `features MOD` is the hub's feature scanner rewritten in Python with the same rules and its catalogue
  (`vendor/data/features.tsv`, carried unchanged).
- MCP: `twex_testpack_new`, `_check`, `_list`, `_install`, `_report`, `twex_feature_scan`. Window: the new
  **Test packs** page.

### The M2TW Build Tool's engine modding, branches and remote builds

- The Build Tool's engine-modding modules are carried unchanged in `vendor/m2tw_modding` (fourteen files,
  commit 4f1bc8d) and TWEX's `engine/modding.py` restates its `m2tw-modding` command line around them.
- `engine mod-catalog|mod-validate|mod-render|mod-apply`: event drafts checked against both games'
  vocabularies and turned into campaign script, Squirrel or Lua; `mod-apply` puts them in a mod.
- `engine edit-data` (exact data edits) and `engine trigger-add` (trait and ancillary triggers).
- `engine add condition|edb-condition|script-command|squirrel-api|event`: an addition to the engine
  source, shown first; with `--save` committed to a branch of the bare branch repository (never pushed).
  Tried on Ian's engine fork at 51f3291: all five kinds committed cleanly to a local test branch (in a
  scratch copy, deleted afterwards; nothing pushed). Building the branch still needs Windows with Visual Studio.
- Everything that writes into a mod goes through TWEX's save plan: the Build Tool's code runs on a scratch
  copy of the files it reads, and TWEX plans what it wrote, so it is a dry run until save, backs up into
  `.twex/history` and undoes, instead of the Build Tool's own `.m2tw-build-manager/backups`.
- `engine branches|branch-repo|branch-new|branch-checkout`: the branch repository and its branches as git
  commands, shown, then run with `--run`.
- `engine remote-build SOURCE HOST`: the Build Tool's VM pipeline as a plan over SSH: bundle the branch,
  copy it to the Windows machine, unpack it, `py build.py ... --build --pack` (or MSBuild through TWEX
  there), copy `REX.7z` / `M2EX.7z` back and hash them. `engine vm-check` says which VM managers and SSH tools
  the computer has. TWEX never makes or starts a virtual machine.
- MCP: 13 `twex_engine_*` tools. Window: the new **Engine edits** page.

### Also

- 108 `twex_*` MCP tools (84 in 0.8.2). The window has three more pages; the Archives page has the
  compression switch and the `.strings.bin` compiler.
- The TWEX Agent 1.4.0: the tool map covers every new tool and command; twex-script-author uses the
  shipped templates and `twex_script_lint`; twex-engine-builder adds to the engine on a branch and
  builds over SSH; `twex-coverage.md` drops the rows this release closes.

### Still not here

- The Rome HUD mock-up: the HUD's places are fixed inside the game's exe. Warrior_Queen's UI editor.
- Making or starting the Windows build VM, and merging branches: the Build Tool (`m2tw-vm-setup.sh`,
  Branches tab).
- Running several test packs in one batch: the hub's `rex_testhub batch`.

### Tested

659 tests pass, 18 skipped, on Linux with PySide6 6.12.1 (window tests included); 32 are new in
`tests/test_090.py`. Not run on Windows, against a real game archive written by TWEX, or in the game.
`remote-build` has been planned in the tests, not run against a Windows machine.

## TWEX 0.8.2: the two 0.8.1s in one

Two TWEX 0.8.1s were made on 2026-12-20, both on 0.8.0: one while tuning A World in Total War
(AWiTW) and one while checking Deus Lo Vult: Ascendance (DLVA). This version holds both
([CHANGELOG 0.8.1](#twex-081-two-versions-both-built-on-080) lists what each added).

### The simulator's two readings of the campaign AI

Both versions made the simulator read each faction's campaign AI label, in different ways, under the
same part name. Now:

- `cai` (on by default; the AWiTW version): each turn the label decides, in the simulated situation,
  whom to invade, when to make peace, whom to court and how many units to keep home.
- `cai_scale` (off by default; the DLVA version): the label is surveyed once and the simulator's own
  war, peace, alliance and betrayal odds are scaled by it, with a preference by religion.

They model the same thing, so `cai_scale` runs only with `cai` off; with both switched on, its line in the
result's `parts` says why it stayed off. To get the DLVA version's simulation:
`twex sim baseline MOD --without cai --with cai_scale` (also `sim run`, `batch`, `diff`).

- New: `--with PARTS` switches on parts that are off by default. In the window, the Simulate tab
  lists both parts.

### Kept from both

- `twex sim baseline` and `sim baseline-compare` (AWiTW version), with their MCP tools and window box.
- Counters set by historic events in `descr_events.txt`, and named whole in a script's string (both;
  the two fixes for historic events were the same and are now one).
- `twex ai bai-set` replaces a single value when it writes per-difficulty values (DLVA version).
- Attribute typo advice, building levels written with commas, campaign AI globals read with `atof`,
  the stalemate_peace knob for AI presets (AWiTW version).

### The TWEX Agent 1.3.2

The tool map names both parts and `--with`. Nothing else changed.

### Which results change

- Simulations made with the DLVA version (part `cai` = the scaled reading) come out the same in 0.8.2
  with `--without cai --with cai_scale`; with the defaults they change, because the default reading is
  now the other one.
- Simulations made with the AWiTW version come out the same with the defaults.
- Checked run for run: two seeded 30-turn campaigns of an AWiTW test copy gave byte-identical rankings
  and event counts in the DLVA version and in 0.8.2 with those switches, and in the AWiTW version and
  in 0.8.2 with the defaults.

### Tested

607 tests pass, 20 skipped, on Linux with PySide6 6.12.1 (window tests included). New:
`tests/test_sim_cai_parts.py` (both parts, the gate between them, baselines are repeatable) and two tests
in `tests/test_sim_cai.py` (`--with`). Not run on Windows or against the game.

## TWEX 0.8.1: two versions, both built on 0.8.0

Two TWEX 0.8.1s were made on 2026-12-20, one while tuning A World in Total War (AWiTW) and one while
checking Deus Lo Vult: Ascendance (DLVA). TWEX 0.8.2 merges them ([CHANGELOG 0.8.2](#twex-082-the-two-081s-in-one)):
the AWiTW version's simulator part keeps the name `cai`, and the DLVA version's is `cai_scale`.

### The AWiTW version: campaign AI in the simulator, baselines

Asked by Ian while checking and tuning A World in Total War (AWiTW) with TWEX: "Run simulations for every
faction on every preset you create", and "accumulate test data based on the simulations to establish rough
medians that allow testing to be easier and us to develop the agent and TWEX further by seeing how the
simulation formulae differ from gameplay". Built on 0.8.0.

#### The simulator plays the campaign AI (part `cai`)

Until 0.8.0 the simulator started wars with one flat chance for every faction, so a campaign AI preset changed
nothing in a simulation. With the new part `cai` (on by default; off when the mod has no
`descr_campaign_ai_db_ex.xml`, and for REX), each M2EX faction is asked every turn, through its label, what it
decides about every faction it borders or is at war with, and about the rebels beside it, the way the engine
walks the label (`ai/cai_eval.py`):

- the situation is measured from the simulated campaign: strength on the shared frontier (armies in the regions
  that touch, and armies inside the other's lands), whole armies, income, opinions both ways, wars, allies,
  the turn, towns, the ceasefire and alliance clocks;
- a new war goes to the target with the highest invade priority (after the label's globals); the chance per turn
  comes from the kind of invasion (immediate likelier than buildup) and grows with the priority;
- the kind of invasion against an enemy, and against the rebels with its priority, sets how big an edge an army
  wants before it attacks there;
- want_peace makes peace likelier when the other side's label agrees or it is losing; want_ally warms the
  faction's opinion, which the simulator's alliance offers follow; the defence decision changes how many units
  stay home.

The war chances, edges and the rest are the model's own (`SimConfig` `cai_*`), not the engine's code for carrying
decisions out. Script commands that switch labels (`link_faction_ai`) are not run: the result's assumptions say
so. Faction strengths are now counted in one pass a turn (same sums, faster).

#### Baselines: test data from many campaigns (`twex sim baseline`, `twex_sim_baseline`)

`twex sim baseline MOD --runs 24 --turns 60 --checkpoints 10,20,30,45,60 --jobs 4 --label NAME --out B.json
--sheet B.csv` runs seeded campaigns side by side and keeps, for every faction, the median, quartiles and mean
at each checkpoint of towns, money, income, strength and units, and over the campaign its wars started, joined
and received, peace, alliances, conquests, towns lost, battles won and lost, peak size, the turn of its first war
and the turn it fell, survival, vassal and excommunication rates. Each baseline names the TWEX version, seeds,
the simulator's settings and the SHA-256 of the files it read. `--sheet` writes a CSV with the simulated medians
beside empty columns for numbers from a real campaign of the same start. `twex sim baseline-compare A B --key
regions` lists the factions that moved most. In the window: Simulate > Baselines. MCP: `twex_sim_baseline`,
`twex_sim_baseline_compare` (84 tools in all).

#### Fixes

- `ex.counter_never_set`: a counter set by a historic event in `descr_events.txt` (`event historic NAME`, as
  Stainless Steel's gunpowder, councils and the Hanseatic League) is set; 8 false warnings on AWiTW.
- `ex.attribute_typo`: no "did you mean" for a word the unit already has (SS gives Peasants both `is_peasant` and
  its own `peasant`), nor for the opposite word (`start_skirmishing` is not a slip for `start_not_skirmishing`:
  following that advice would turn skirmishing off). 74 false warnings on AWiTW; DLVA's `peasant` and
  `start_skirmishing` findings from 0.8.0 are the same false alarm.
- Campaign AI globals are read as the engine reads them (C `atof`): M2EX's own file writes `-200.0f`, which
  stopped `cai_eval` with an error.
- Building levels written with commas (`levels a, b, c`, as in Stainless Steel) are read as the engine reads
  them; before, each name kept its comma and every level was reported as having no name.
- Two check messages named commands that don't exist (`twex ai cai-explain`, `twex ai bai-fill-difficulties`).

#### The TWEX Agent 1.3.1

The tool map names the two baseline tools and the `cai` part. Nothing else changed.

#### Tested

270 tests pass, 39 skipped (the window's tests need a display library this machine lacks). Baselines were run on
a test copy of AWiTW (its sources with the round-41 map snapshot): see the AWiTW thread's report. Not run on
Windows or against the game.


### The DLVA version: the simulator reads the campaign AI; three fixes found on DLVA

Made on 2026-12-20 while checking and tuning Deus Lo Vult: Ascendance (Ian: "Run simulations for every
faction on every preset you create", and keep the results as test data to compare the simulation with
real play).

#### The simulator reads each faction's campaign AI label (part `cai` in this version, `cai_scale` since 0.8.2)

Before, `twex sim` used only a faction's military persona, so two campaign AI files gave the same
campaign. Now (`src/twex/sim/cai_bridge.py`), for M2EX:

- Each label in `descr_campaign_ai_db_ex.xml` is evaluated with TWEX's own reading of the engine's
  decision rules over neighbours in a spread of situations (stances, frontier and army balance,
  standing, enemies), against a computer-run target on medium.
- Shares taken from that (plans a war at peace, attacks at war, wants peace, wants an alliance, plans
  to attack an ally) are set against TWEX's `balanced` preset and scale the simulator's own numbers:
  `war_chance`, `war_ratio`, `attack_ratio`, `peace_chance` and readiness to sue for peace, the
  alliance chance and the chance of breaking one.
- Labels that name religions (`target_religion`) also give a preference per religion, used when a
  faction picks whom to declare war on.
- Results are cached by the file's hash in `~/.cache/twex/sim-cai` (or `$TWEX_CACHE`).
- The label a faction starts with is used throughout: labels switched by script are not followed. The
  factors are this tool's model and haven't been fitted to real campaigns; the run's `assumptions`
  say so. `--without cai` turns it off.

#### Fixes

- `twex ai bai-set`: setting per-difficulty values under an element that held one value left the old
  value beside the new children (and blank lines). The old value is now replaced.
- `twex check` (`ex.counter_never_set`): historic events in `descr_events.txt` set the counter of their
  name, and a counter name written whole in a script's string counts as probably set by that script
  (scripts often pass names to their own helpers). On DLVA this took the false alarms from 41 to 31;
  the rest are real (never set) or deliberate locks.
- Known, not changed: the `engine_defaults` battle AI preset takes out the two settlement-assault
  formations the engine requires (`assault-gate/formation`, `reform/formation`); put them back after
  applying it (the DLVA presets do).

#### Tests

`tests/test_sim_cai.py` (3 tests); `tests/test_sim_parts.py` expects `cai` off when a test mod has no
campaign AI file; `tests/test_gui.py` expects the new tick box. The whole suite passes on Linux with
PySide6 6.12.1 (620 tests, 20 skipped). Not run on Windows.

#### Window

- The Simulate tab has a "Campaign AI personalities" tick box for the new part.

## TWEX 0.8.0: engine additions

Asked by Ian: "build in what we can" from the gap analysis of M2EX and REX against TWEX 0.6.1
(reading, checks and safe editing for each system, in the command line, the MCP tools and the
window); "rewrite documents and descriptions to indicate this as a new and unique tool based off
the contributing resources"; "rename the agent to the TWEX Agent", its helpers as well; and
"Other systems of TWEX that should have helper Agents should have ones built". Built on 0.7.0.

[docs/EX.md](docs/EX.md) explains how to use all of it.

### What M2EX and REX added to the files (`twex ex`, `twex_ex_*`, the Engine additions page)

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

### The TWEX Agent 1.3.0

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

### Documents

- README, NOTICE, the package description and the About page now present TWEX as a new tool of
  its own, built from the works it credits, and credit the engine catalogue and Ian's engine
  patches.

### Found on DLVA (a copy of the 2026-12-15 snapshot; nothing was changed in the repository)

- 41 event counters are read but never set (after counting names scripts build from a prefix).
- 22 unit attributes are probable typos the engine ignores: `peasant` (15 units, the engine reads
  `is_peasant`) and `start_skirmishing` (7).
- 13 script members the engine's API doesn't have, such as `::game.turnNumber` and
  `::game.unitTypes`.
- The engine's own `descr_ex.txt` sample has `unit_flash_intensity`, which the parser doesn't read
  (it reads `highlight_alpha`), and documents `faction_unlock` as taking `earned`, which the
  parser doesn't take (`all` or `locked`).

### Not tested

Nothing here has run on Windows or in the game. The window page was tested without a screen.

## TWEX 0.7.0: campaign AI and battle AI

Asked by Ian: "What do you need to build BAI and CAI editing capabilities in TWEX", "Start building
it", and "Campaign A.I needs to ensure factions behave as best suited to their situation and the
mod it is part of but also allow modders/players to change it freely, so CAI building capabilities
need to be very capable and detailed, creating CAI profiles for factions, CAI Presets. Same goes
for BAI."

[docs/AI.md](docs/AI.md) explains how to use all of it.

### Campaign AI (M2EX's `descr_campaign_ai_db_ex.xml`, and personas for both games)

- Reads the file as the engine does, keeping every comment, tab and line ending; edits change only
  the lines concerned.
- **Overview, label, explain, survey, compare**: every label and who uses it; what a label decides
  in one situation, entry by entry; how it behaves over 1,728 situations; where two labels,
  presets, profiles or mods differ.
- **Nine presets** (balanced, expansionist, defensive, opportunist, loyal ally, zealot, merchant,
  horde, minor power) and thirteen settings to tune them; a preset becomes a full label with
  defend and invasion ladders and matching personas.
- **Build, assign, edit, copy, remove, globals, new, import-retail**: build a label from a preset
  and give it to factions; per-faction rules (rival, prey, friend, ignore); operations that add,
  move, set, scale and shift entries and report what the change does.
- **CAI profiles** (`twex.cai-profile/1`): one label with its personas and globals, to carry
  between mods, with faction renaming and dropping of factions the new mod lacks.
- REX: personas only (building, troops and betrayal), since Rome's campaign AI has no label file.

### Battle AI (M2EX's `config_ai_battle.xml`, both games' formations)

- The 253 settings the engine reads, with defaults, taken from the engine source
  (`ai/data/bai_settings.json`, regenerated by `ai/engine_scan.py` from an engine checkout).
- The value the engine actually ends up with for each setting, and why: values it can't read,
  single values where it reads one per difficulty, repeats, retail names it doesn't read.
- Set values, apply a preset (engine defaults, balanced, aggressive, cautious, siege defender,
  tuned with four settings), fill in missing difficulties; **BAI profiles**
  (`twex.bai-profile/1`).
- `descr_formations_ai.txt` read the way each game's engine does, showing where an error makes the
  engine stop reading and which formations are lost; edit factions, priority and purposes, copy
  and remove formations.
- The `descr_ex.txt` keys that change the AI, for each game.

### Checks

A new rule group, `ai` (in `twex check` and the Check page), with 31 codes: the file name
M2EX reads, missing and unused labels, unknown fields and values, entries that can never be
reached, personas the engine doesn't know, battle AI values it won't read, missing difficulties,
formations that stop the file.

### Where it is

- `twex ai ...` (24 commands), 24 `twex_ai_*` MCP tools (68 in all), and two new pages in the
  window, **Campaign AI** and **Battle AI** ([pictures](docs/images/window-cai.png),
  [2](docs/images/window-bai.png)).
- The M2EX agent is now 1.2.0: a twelfth helper, **m2ex-ai-tuner**, a reference on campaign and
  battle AI, and its tool map lists the new tools.

### Tested, and what wasn't

- 600 tests (25 new in `tests/test_ai.py`, on synthetic files for both games); the agent's
  self-test passes against 0.7.0.
- On a read-only copy of Deus Lo Vult: Ascendance (the 2026-12-15 snapshot): its 152 labels read,
  edits and profiles round-trip, and the checks found real problems (see the handoff).
- Not run on Windows or in the game. The presets' numbers are TWEX's own, and how they play in a
  campaign or battle hasn't been measured.

## TWEX 0.6.1: TWEX and the M2EX agent in step

Asked by Ian: "Sync TWEX and the M2EX Agent that now also resides within it".

### The M2EX modding agent, 1.1.0

The agent TWEX ships (m2ex-agent, by KingSav3ge / Ian Cameron of T!DEMarch Studios) was written
against TWEX 0.4.0. Version 1.1.0 describes TWEX 0.6:

- **Its tool map** (`skills/m2ex-modding/SKILL.md`) names all 44 `twex_*` tools and every `twex`
  command, with what each takes, and the map editor's 35 `studio_*` tools: the map editor
  (`studio_*`, `twex map`), running builds (`twex_engine_build`), load tests (`twex_load_test`),
  building archives and reading `.strings.bin`, Rome's sprite sheets and menu layouts
  (`twex_ui_*`), the simulator's parts and `--without`, and the agent's own `twex_agents_*` tools.
- **Its recipes and prompts** use them: armies, resources, forts and diplomacy through the map
  editor's campaign tools; map pixels through `studio_*` in TWEX (no longer only on Ian's PC);
  builds and load tests run only on the user's machine and their yes.
- **`twex-coverage.md`** lists only what TWEX 0.6 still doesn't do; **`TWEX-FEEDBACK.md`** marks
  which of its findings 0.5 and 0.6 covered or partly covered.
- The lead, eight specialists, `/m2ex-agent:setup`, the README, NOTICE and the Console agent were
  updated to match; the self-test now also checks the `studio_*` tools it names and that TWEX is
  at least the version its tool map was written for.
- The standalone zip and the copy in TWEX are the same folder and the same version.

### A test that keeps them in step

`tests/test_agent_sync.py` fails when:
- the agent names an MCP tool (`twex_*` or `studio_*`) or a `twex` command TWEX doesn't have
  (`twex script compat` is allowed: the agent names it as a gap);
- the skill's tool map leaves out an MCP tool or command TWEX has, or the skill never names one of
  the map editor's tools;
- the tool counts it states, the TWEX version its tool map is for, or the agent's version in its
  manifests, README and TWEX's README and NOTICE disagree;
- the agent's own `tools/selftest.py` fails against this TWEX.

### Not changed

TWEX's commands and tools are as in 0.6.0. The TWEX gaps the agent reports are still open unless
TWEX-FEEDBACK.md says otherwise.

## TWEX 0.6.0: the campaign simulator's missing parts, and the M2EX modding agent

### The campaign simulator

The parts 0.5.0 left out are modelled now, each from the mod's own files where it has them
([docs/CAMPAIGN_SIM.md](docs/CAMPAIGN_SIM.md) has the details):

- **Family and traits**: leaders, heirs, family members off the map (`character_record`, `relative`),
  ageing, deaths, marriages, births, children coming of age, princesses, adoption and succession.
  Ages come from `descr_campaign_db.xml`, trait effects from `export_descr_character_traits.txt`.
  Commanders' command counts in battle, governors' management in income, and a faction whose family
  dies out falls, unless `outside_family_succession` (Ian's succession patch) is on in
  `descr_caps_ex.txt`, when a general founds a new house.
- **Agents**: spies, assassins, diplomats (and bribes), merchants, priests and inquisitors, heretics
  and witches, princesses; trained where the buildings allow, at most as many a turn as
  `descr_campaign_db.xml` says, with its own chances.
- **Diplomacy offers**: peace, alliances, trade rights, vassals (and `protectorate_of` / `client_of`
  read from descr_strat), allies joining wars, broken alliances, attitudes that drift.
- **Religion and public order**: conversion, religious and heresy unrest, culture (Rome), distance,
  squalor, garrisons, governors, law and happiness buildings; revolts and rebels gathering.
- **The Pope** (M2EX): papal standing, excommunication and pardon, crusades (and jihads), papal
  missions. **The senate** (REX): superfactions keep the peace until a civil war, senate missions.
- **Missions** from the council, the Pope and the senate, with rewards from `descr_missions.txt`.
- **Buildings by name** from `export_descr_buildings.txt`: construction with costs, turns and
  requirements; income, farms, growth, order, walls, religion and free upkeep from capabilities;
  recruitment from the buildings with M2EX's recruit pools.
- **Mercenaries** from `descr_mercenaries.txt`, with years, religions and crusading.
- **Fleets**: seas and the coasts across them read from `map_regions.tga`, fleets from admirals,
  ships built, sea battles, blockades, armies crossing where their ships hold the sea.
- **Hordes** and **emerging factions** (`dead_until_emerged`, `re_emergent`, `shadowing`,
  `spawned_by`, `spawns_on_revolt`, a script's `spawn_army`).
- **Forts** from descr_strat.
- **The campaign script's safe part**: personalities, money, king's purse, diplomatic stances,
  `spawn_army` and dated, faction and religion monitors; the rest is counted and skipped.
- `ai_disband_when_broke` (Ian's debt patch) changes how a broke faction disbands.
- Characters standing on a settlement's marker now count as in that settlement's region.
- Results carry a `parts` table, and new columns per faction (family, agents, ships, own religion,
  order, papal standing, excommunication, senate standing, civil war, overlord, horde, why it left,
  when it emerged); batches add their means and rates.
- Switch parts off with `--without fleets,family`, `{"parts": {...}}` in the settings, or the new
  boxes on the window's Simulation page. Overrides can also set a faction's religion, papal standing
  and excommunication, and a region's religions.
- Speed: 30 turns of Deus Lo Vult: Ascendance in about 9 seconds with every part on.

### The M2EX modding agent replaces the nine agents

- **The Ultimate M2EX Modding & Tooling Agent** (m2ex-agent 1.0.0, by KingSav3ge / Ian Cameron of
  T!DEMarch Studios) is shipped whole in `src/twex/agents/m2ex-agent`, as he made it: the lead agent
  `m2ex-modder` and eleven helpers (validator, crash debugger, cartographer, strat planner, roster
  merger, modeldb surgeon, unit balancer, text localizer, art director, script author, engine
  builder), the `m2ex-modding` skill and references, commands, the edit guard, the self-test and
  the Console version. The nine `twex-*` agents are gone; nine of its helpers grew out of them.
- `twex agents install PROJECT` writes the agents to `PROJECT/.claude/agents` and the skill to
  `PROJECT/.claude/skills/m2ex-modding`. New: `twex agents plugin FOLDER` writes the whole plugin
  folder (a local marketplace) for `claude plugin marketplace add FOLDER`. MCP: `twex_agents_plugin`.
  The window's AI and agents page lists the lead first and can write the plugin.
- The plugin's own self-test passes against this TWEX (its MCP tools, `twex_about`, the guard).

### Tests

546 tests pass on Linux with PySide6 (18 skipped: they need files only a game install or a real archive has). New:
`tests/test_sim_parts.py` and its test mods `tests/fixtures_sim.py`; a test against Deus Lo Vult:
Ascendance runs when `TWEX_DLVA` and `TWEX_DLVA_BASE` name its folders.

### Not tested

- Anything on Windows, and against the real game: the simulator is a model, its new numbers are
  the model's own and not fitted to campaigns.
- The M2EX agent inside a real Claude Code session.
- DLVA's map: the repository's `map_regions.tga` is a Git LFS file this test couldn't fetch, so
  the test used `map_regions.native.png` converted to TGA. Its positions don't line up with the
  15 December descr_strat, so DLVA's armies started at their faction's first settlement.

## TWEX 0.5.0: the map editor, an easier window, and Warrior_Queen's tools

### The map editor (from M2EX Studio)

- **M2EX Studio's whole editor is now part of TWEX** (`src/twex/studio`, from KingSav3ge/M2EX-Studio
  at commit 8282263, version 2.0.0-stage22). Everything it does comes with it: painting regions,
  heights (TGA and signed `.hgt`), ground types, climates and features with brushes, shapes, a
  bucket and copy and paste; new provinces; moving settlements and ports; new maps (random island,
  picture, real world); generators and real-world heights, climates and OpenStreetMap features; the
  campaign's settings, factions, diplomacy, characters, armies, resources, forts and watchtowers;
  units, buildings, traits, ancillaries, factions, interface pictures, text and the HUD; importing
  units and factions from another mod; Check map with fixes; running the mod and reading its log;
  the save history; the DLVA Forge plugin and your own plugins.
- **The window's Map page** holds it: the map in the middle, its tools down the left, the selected
  tile on the right, with its own menus and toolbar. It opens the mod named in TWEX's top row.
- **One history.** The editor's saves go to the mod's `.twex/history` (M2EX Studio used
  `.m2ex-studio/history`), so TWEX's History page and `twex undo` can take a map save back, and
  the editor's History can take back a TWEX save. Saves M2EX Studio made before stay in
  `.m2ex-studio/history`, where M2EX Studio can still undo them.
- **`twex map ...`**: `info`, `tools`, `edit` (the editor's tools run as data on one open map,
  a dry run until `--save`), `render` (a PNG of any view), `check`, `signed-check`,
  `signed-candidate`, `forge-inbox`, `mcp` and `window` (the commands of M2EX Studio's `run.py`).
- **`twex mcp`** now also offers the editor's 35 `studio_*` tools, with M2EX Studio's names, so its
  skills work against TWEX.
- Settings, your own plugins and plugin data live in TWEX's settings folder: `%APPDATA%\TWEX`
  (`map-editor.json`, `plugins\`, `plugin-data\`), or the folder `TWEX_CONFIG` names. The Forge's
  inbox is `plugin-data\forge\inbox` there.
- The map editor needs numpy and Pillow. `pip install "twex-studio[gui]"` (and so `TWEX.bat`)
  installs them; `[map]` installs them without the window.

### An easier window to read

- Pages down the left in place of eleven tabs, each with a title and a sentence on what it is for.
- Larger type (at least 10.5 pt), more room around groups and buttons.
- Results formatted: the first line as a heading, findings coloured by how serious they are,
  section names in bold. The colours follow Windows' light or dark mode.
- "Play and crashes" is now "Play and test"; new **Interface** page.

### From Warrior_Queen's tools

- **Test that it loads** (`twex test-load`, Play and test page, `twex_load_test`): the M2TW Build
  Tool's unattended game-load test in Python. It starts the game once per case (menu, campaign,
  battle) with the tool's arguments, and passes when `system.log.txt` shows the tool's marker while
  the game still runs; a log from before the start doesn't count. It stops only the processes it
  started, and keeps copies of the logs in TWEX's settings folder. On Windows it starts the exe;
  elsewhere give a runner such as `wine`. Shows the plan until `--run`.
- **Run a build** (`twex engine build --run`, Engine page's Build now, `twex_engine_build`), and a
  second build method, `msbuild`: the Build Tool's sequence (NvTriStrip, BaseClasses, then the full
  build, with vcpkg's folder named). MSBuild is found through vswhere when it isn't on PATH.
- **Rome's interface files** (`twex ui ...`, Interface page, `twex_ui_*`): sprite sheets (`.sd.xml`)
  and menu layouts (`.lnt`), from Warrior_Queen's UI editor. A table of sprites or menu pieces to
  change, with the sprite cut from its picture, or the menu's pieces drawn as boxes, beside it.
  Only the numbers that change are rewritten in the file; sprites and pieces off their page are
  reported.

### Archives

- **Build archives** (`twex archive build`, Archives page, `twex_archive_build`): `.pack` v3 in the
  game's own layout, `.pack` v4, Rome's `.pak` (PAK0 and PAK1). Files are stored uncompressed. None
  of Warrior_Queen's repositories writes archives, so this is new; every format reads back through
  TWEX's reader, and v3 through M2EX Studio's too. No built archive has been loaded by the game yet.
- **A fix to reading `.pack` v3.** 0.4.0 read v3 with a layout taken from the engine notes. M2EX
  Studio reads the game's real packs (its author ran it on the real `localized.pack` and
  `data_4.pack`) with a different layout: a 24-byte header, where each record starts, the block
  sizes, then the records. TWEX now reads that layout first and falls back to 0.4.0's.
- **Compiled text** (`twex archive strings`, `twex_strings_bin`): read a `.strings.bin` and turn it
  into the UTF-16 `.txt` a mod keeps, with M2EX Studio's reader. Writing `.strings.bin` is not done.

### Tests

531 tests (17 skipped: DLVA sample files, python-lzo, zstd). New: `tests/studio/` (M2EX Studio's
own 308 tests, pointed at `twex.studio`), `tests/test_050.py` and `tests/test_gui_050.py`.

### Not tested

Nothing here has run on Windows or against the real games: the Map page inside TWEX's window
(M2EX Studio's editor itself has), the load test with the real `M2EX.exe` or `REX.exe`, a real
build, a built archive in the game, Rome's real `.sd.xml` and `.lnt` files.

## TWEX 0.4.0: a launcher and a window for people

TWEX is now usable by people as well as by AI: double-click to open it on Windows, and every
tool is in the window.

### New

- **Name.** The tool is now *Total War Expanded: Engine & Mod Build Tool* (TWEX), in the code
  (`twex.PROJECT`), the command line, the MCP server, the window, README, NOTICE and LICENSE.
- **`TWEX.bat`**: double-click to open the window. The first run sets up TWEX's own Python
  environment in `.venv` (`launcher/twex_launch.py`, standard library only); later runs open
  at once. Also `--repair`, `--cli ...` and `--mcp`, and a mod folder dropped on it.
- **`packaging/`**: a PyInstaller spec and `build_exe.bat` that make `dist\TWEX\TWEX.exe`
  (the window) and `twex.exe` (command line and MCP server) for people without Python.
- **The window, rewritten** (`src/twex/gui/window.py`): eleven tabs that reach every command,
  with folder and file pickers, forms in place of JSON (the campaign edit builder, check groups,
  fix ticks, simulator options), readable results with the raw data one tick away, Save
  report, Recent mods, settings remembered between runs, and long jobs off the window's
  thread. The preview, save-with-backup and undo flow is unchanged.
- **`twex play MOD [--start]`** (`actions.play`): how the game starts a mod, and starting it.
- **`twex-window`**: a console-less entry point for the window after `pip install`.
- **`src/twex/readable.py`**: the readable text for every result, moved out of `cli.py` (the
  CLI still has the same `_text_*` names) and a `render()` that picks the layout from the data.

### Tests

`tests/test_gui_tools.py` (every window tool, and a test that every CLI command has a place in
the window) and `tests/test_launcher.py`. The earlier window tests now run instead of skipping
when Qt's system libraries are present.

### Where the old name is still used

- The Python distribution is still called `twex-studio` (`pip install twex-studio`,
  `pyproject.toml`'s `name`), so existing installs upgrade in place. The command stays `twex`.
- `HANDOFF.md`, the Rovdyr section of this changelog and the docs that record what was done with
  0.3.0 (`docs/WALKTHROUGH.md`, `docs/FIELD_NOTES.md`, `docs/FEATURE_MAP.md`, `docs/PLAN.md`)
  keep their wording, because they describe that version.
- "M2EX Studio" in the credits is a different project (KingSav3ge's map editor) and stays.

## Rovdyr's AWiTW agents in twex

What changed in twex-studio 0.3.0 to bring in the nine development agents Rovdyr (Rovdyr740)
wrote for A World in Total War. 2026-12-20.

### Where it comes from, and on what terms

Rovdyr's files are in `_dev/agents` (and `.claude/agents`) of Rovdyr740/World_In_Total_War. That
repository has no licence file, so no text or code was copied. The facts and methods in his files
were taken, and everything below was written new in this project's words. Each new file says so,
and NOTICE.md lists every part under his name.

### How each of his agents was used

| His agent | In twex |
|---|---|
| m2tw-validator | Its list of checks became check rules (below); agent `twex-validator` runs `twex check` |
| m2tw-crash-debugger | Its method became `diagnose.py`, part of `twex triage`; agent `twex-crash-debugger` (read only) |
| m2tw-cartographer | Map rules (heights size, ports on the coast, stale map.rwm, region names); agent `twex-cartographer` |
| m2tw-text-localizer | Strings rules (keys given twice, stale .strings.bin, region and building names); agent `twex-text-localizer` |
| m2tw-strat-planner | Settlement levels and character names; agent `twex-strat-planner`, which edits through `twex strat edit` |
| m2tw-roster-merger | What a ported unit needs: mount, projectiles, cards, info pictures; agent `twex-roster-merger` |
| m2tw-modeldb-surgeon | `formats/modeldb.py` and the modeldb rules; agent `twex-modeldb-surgeon` |
| m2tw-unit-balancer | Agent `twex-unit-balancer`, which measures with `twex sim diff` on a copy |
| m2tw-art-director | Card and info-picture rules; agent `twex-art-director` |

His project's own paths (`_dev/src/data`, `deploy.py`), its donor list and its design targets
(density per continent, the city/castle share, its reference units) are not built in: the agents
tell the assistant to read each project's own notes for them. The agents leave the model choice
to the user.

### New check rules

| Code | Severity | Games | What it finds |
|---|---|---|---|
| `units.mount_unknown` | fatal | m2ex | a unit's `mount` isn't a type in descr_mount.txt |
| `units.projectile_unknown` | fatal | m2ex | a projectile in stat_pri, stat_sec or stat_ter isn't in descr_projectile.txt |
| `units.card_missing` | warning | m2ex | no `ui/units/<faction>/#<dictionary>.tga` for an owning faction (only when the mod has its own cards) |
| `units.info_missing` | warning | m2ex | no `ui/unit_info/<faction>/<dictionary>_info.tga` for an owning faction (same) |
| `modeldb.header` | fatal | m2ex | battle_models.modeldb doesn't start with `22 serialization::archive` |
| `modeldb.length_wrong` | fatal | m2ex | a string in the modeldb whose length in front of it is wrong, with its line |
| `modeldb.file_missing` | warning | m2ex | a mesh or texture the modeldb names isn't in the mod or base data (only when some are loose to find; sprites skipped) |
| `modeldb.not_fetched` | note | m2ex | the modeldb is a Git LFS pointer |
| `text.key_twice` | warning | both | a key given twice in one strings file |
| `text.strings_bin_stale` | warning | m2ex | a .strings.bin older than its .txt (fix: `text.delete_stale_bins`) |
| `regions.name_twice` | fatal | both | a region name twice in descr_regions.txt |
| `regions.name_unsafe` | warning | both | a region or settlement name with a space or a non-ASCII letter |
| `regions.display_missing` | error | both | a region or settlement with no key in imperial_campaign_regions_and_settlement_names.txt (only when the mod has that file) |
| `buildings.name_missing` | warning | m2ex | a building level with no key in export_buildings.txt (the level, or the level plus a culture suffix) |
| `strat.settlement_level_unknown` | fatal | m2ex | a settlement level other than village, town, large_town, city, large_city, huge_city |
| `factions.no_names` | error | m2ex | a faction in the campaign with no `faction:` entry in descr_names.txt |
| `map.heights_size` | fatal | both | map_heights.tga isn't twice map_regions.tga plus one, both ways |
| `map.port_dry` | error | both | a port tile with no sea tile among its eight neighbours |
| `map.rwm_stale` | warning | both | the mod's map.rwm is older than its map files (fix: `map.delete_rwm`) |

New rule group: `models`. New fixes: `map.delete_rwm`, `text.delete_stale_bins` (a fix can now
delete a file; the save keeps a backup and `twex undo` brings it back).

### Triage

`twex triage` has a new `diagnosis`: the last error before the end of the log (or the last
script warning), the three likeliest causes ranked with the evidence for each and a quick test
that tells them apart, and, when a crash left no errors in the log, the advice to set
`level = * trace` in the mod's .cfg and run again. The top cause goes into `do_first`.
(`src/twex/diagnose.py`.)

### Agents

Nine files in `src/twex/agents/`: twex-validator, twex-crash-debugger, twex-cartographer,
twex-strat-planner, twex-text-localizer, twex-modeldb-surgeon, twex-roster-merger,
twex-unit-balancer, twex-art-director.

```
twex agents list
twex agents install PROJECT [--only twex-validator,twex-crash-debugger] [--save]
```

`install` writes `PROJECT/.claude/agents/<name>.md`, a dry run until `--save`, with a backup
and undo like every other write. MCP: `twex_agents_list`, `twex_agents_install` (35 tools now).
The window has no page for them yet.

### Other changes

- `formats/moddata.py`: units now carry their mount and projectiles; `parse_type_names` reads
  descr_mount.txt, descr_projectile.txt and similar.
- `formats/mapscan.py`: port tiles with no sea next to them. `formats/tga.py`: `read_size`.
- `formats/modeldb.py`: new; checks every string's length without needing the full layout.
- `pyproject.toml`: the agent files are package data.
- README, AGENTS.md, NOTICE.md, HANDOFF.md, docs/PLAN.md, docs/FEATURE_MAP.md updated.

### Tests

`tests/test_rovdyr.py`, 23 tests: each rule silent on the whole test mod and then broken one way
at a time; both fixes with save and undo; the modeldb reader (lengths, strings with spaces,
numbers such as `1e-005` and `-1.#QNAN0`, a too-long length that would swallow numbers); the
diagnosis (last error, ranking, trace advice, inside triage); the agents (nine, credited, no
model line, install as a plan then a save, MCP and CLI). Whole suite: 169 run, 13 skipped (the
same 13 as before: reference folders and PySide6), all pass. pyflakes wasn't run (not installed
here); the code compiles.

### Not verified

- The modeldb rules were tested on made-up files only. AWiTW's own modeldb is in Git LFS and the
  download didn't finish here. The header layout (`22 serialization::archive 3 0 0 0 0 <entries>`)
  is read but the entry count isn't compared with the entries: that needs the full layout.
  Skeleton names aren't checked against descr_skeleton.txt for the same reason.
- The mount and projectile rules were run on AWiTW's real export_descr_unit.txt, descr_mount.txt
  and descr_projectile.txt (499 units, 156 mounts, 184 projectile uses): no false findings.
- Card and info-picture paths, the building-name key pattern, the region-name strings file and
  `faction:` in descr_names.txt follow Rovdyr's notes and the game's usual files; they were not
  run on a complete mod. Rome (REX) was left out of the rules marked m2ex because its layouts
  weren't confirmed.
- map.rwm and .strings.bin go by file dates, which an unzip or a copy can change.
- Only map_heights.tga's size is checked; the other map layers' sizes were not confirmed.
- Nothing was run in the game.
