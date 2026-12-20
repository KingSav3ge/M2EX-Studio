# TWEX 1.1.0: the animation part

Asked by Ian on 2026-12-20: "Build them into TWEX", about the four things TWEX 1.0.0 left out of
animation editing. This file covers that part of 1.1. The rest of 1.1, and the final README, come from
the wider sweep of gaps that is being built alongside it. The guide is [docs/ANIMATION.md](docs/ANIMATION.md).
The TWEX Agent is 1.6.0 to match, and its twex-animator helper does all four.

## Where it came from

The engines' source (KingSav3ge/m2tw at 51f3291), read for facts with nothing copied (see NOTICE.md):
the `.mesh` layout and how a soldier is skinned, the `.cas` geometry chunks, how the model database reads
`descr_model_strat.txt`, which slots a campaign map character plays, and every field of a skeleton pack
record with the sums the engine uses to work it out (the strike and defence tables, the bind matrices,
speeds, angles). No community format notes were used.

## What is new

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

## Tested, and not yet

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

# TWEX 1.1.0: the gap work

Asked by Ian on 2026-12-20: "What else is there about M2EX/REX engine work or modding that TWEX
doesn't/Can't do but can? If we can make TWEX do it, make it do it", then "build it all into 1.1".
The survey found twelve jobs TWEX could take on and eight it can't. All twelve are built, each with
commands, MCP tools, a window page and checks. Read from the engine source for facts, nothing copied.

## What is new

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

## Out of reach

The gap list (`TWEX-gap-list.md`) has all eight with why. In short: battle maps and settlements
(`.world` and its siblings), making art, models and animations from nothing, recording sound, a whole
savegame past its header, the events pack record by record, multiplayer, movies and font sheets, and
running the game or building the engine anywhere but Windows.

## Tested

The full suite passes on Linux (count in the README). Nothing has been run on Windows or in the game.
