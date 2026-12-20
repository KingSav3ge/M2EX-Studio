# Battle animations

TWEX 1.0 reads, checks and changes the battle animations of Medieval II on M2EX and Rome on REX:
the `.cas` clips, the skeleton files, and the packed databases in `data/animations`. Everything
here follows the engines' own readers (the REX/M2EX source at 51f3291, read for facts; see
NOTICE.md). Command line `twex anim ...`, MCP tools `twex_anim_*`, the window's **Animations**
page, `twex check --only anim`, and the agent's twex-animator helper all do the same work.

## Which files the game reads

The game reads its battle animations one of two ways, never both:

1. **The packs**: `data/animations/pack.idx` + `pack.dat` (the clips) and `skeletons.idx` +
   `skeletons.dat` (the skeleton types). M2EX layers them: the mod's, the mods it builds on, the
   game's; a clip or type in a higher layer hides the same one lower down. The packs are used when a
   skeletons pack loads, and one loads only if its version is `(24 << 16) | N`, N being the
   `Version N` line of the `descr_skeleton.txt` the game finds. Then **`descr_skeleton.txt` is not
   read at all**, and a loose `.cas` with the path of a packed clip isn't read either.
2. **`descr_skeleton.txt` as text**, when no skeletons pack fits (changing the Version line does
   it). Every `.cas` it names must then be there loose or in the archives.

On top of either, M2EX and REX read **`descr_skeleton_ex.txt`** as text: new skeleton types that
can inherit from packed ones with `parent` and replace only some clips. That is the way to add
or change animations on M2EX without unpacking or repacking the game's. M2EX also builds monster
skeletons from `descr_monsters.txt`, and siege engines use `descr_engine_skeleton.txt`.

`twex anim overview MOD --base-data GAME` says which route a mod takes and why.

## How the engine reads descr_skeleton.txt

TWEX reads it step by step as the engine does (`twex/anim/skeleton.py` has the details):

- Medieval II: `Version N`, then each `type <id>` with, in this order and each optional,
  `reference_points`, `suppress_refpoints_warning`, `scale`, `force_hit_positions_to_cylinder`,
  `parent`, `remove_attack_anims`, `variant_skeleton`, `no_deltas`; then the strike settings and
  `locomotion_table`; then the `anim` lines. A header word out of order is passed over.
  After a type's anim lines only `type` or `Version` may follow: anything else stops the file.
  Rome: `type`, `scale`, `force_hit_positions_to_cylinder`, the anim lines, no Version line.
- `anim <slot> <file> <options>`: the slot must be one of the engine's words (`twex anim slots`), or
  the file stops. The file name runs to a **tab or a comma**; a space doesn't end it.
- Options are read in a fixed order, each once: `-evade`/`-parry`, `-prob N`, `-fr`, `-id X Y Z`,
  `-if FRAME`, `-mintd`, `-maxtd`, `-ld X Y Z`, `-evt FILE` (Rome has no `-evade`, `-parry`, `-prob`).
  The reader stops at the first word that isn't the next one it looks for, so an option out of
  order, a typo like `--id`, and everything after them are never read. `twex anim fix-options`
  (or `twex fix MOD anim.fix_options`) puts them in order. Note that this makes them count: a
  defend clip whose `-evade` was never read starts to evade.
- In the source TWEX read, the reader doesn't step past the number after `-prob`, so nothing after
  `-prob N` on a line is read. No reordering helps (`-prob` comes before `-fr`); it's an engine fix.
- Ids keep their case. A type id used twice, or a `parent` defined below its child, stops the file.
  A `.cas` that can't be loaded drops that whole type on M2EX.

## Clips (.cas)

`twex anim cas FILE` gives the version, keys, the frames the engine plays, length, bones, whether it
loops, the root's travel and problems. The engine plays 20 frames a second, two at a time, so a clip
should have an **odd** number of keys; M2EX fixes an even one on loading (drops the last key of a
loop, repeats it on a one-shot), the original game always dropped it. All clips of one type need the
bones of its first clip; a bone has no keys or one per frame; up to 96 bones (64 in the original
game); the loader refuses versions newer than 3.23.

Changes (`twex anim cas-edit FILE OPS [--out NEW] [--save]`), each on the result of the last:

| op | does |
|---|---|
| `speed`, factor | faster (> 1) or slower: keys become (keys - 1) / factor + 1, kept odd |
| `duration`, seconds | stretch or squeeze to a length (kept odd) |
| `resample`, keys | to an exact number of keys |
| `trim`, first, last | keep keys first to last (negative counts from the end) |
| `reverse` | play backwards |
| `make_odd`, how | auto (as the engine would), drop or repeat the last key |
| `close_loop` | last pose = first, for walks, runs and idles |
| `scale`, factor | every translation and base pose |
| `travel`, factor | how far the root moves across the ground |
| `normalise` | unit quaternions |
| `times` | time codes 1/20 s apart |
| `graft`, from, bone | a bone and those under it from another clip of the same skeleton |
| `join`, with, blend | another clip of the same skeleton after this one |

Rotations are blended along the shortest arc. A retimed attack needs its `-if` impact frame moved
with it. Chunks TWEX doesn't change are written back byte for byte. `twex anim pose FILE --frame N`
gives every bone's place (the window draws it), `twex anim compare A B` whether two clips share
bones.

## Editing the skeleton files

`twex anim edit MOD OPS --file descr_skeleton.txt|descr_skeleton_ex.txt|descr_engine_skeleton.txt`:

- `{"op": "set_anim", "type", "slot", "cas"?, "options"?, "add"?, "index"?}`: point a slot at another
  clip or give it other options (add: another clip for the slot, picked at random).
- `{"op": "remove_anim", "type", "slot", "index"?}`
- `{"op": "set_header", "type", "word", "value"}`: scale, parent, variant_skeleton... placed in the
  order the engine reads them; null removes.
- `{"op": "add_type", "name", "parent"?, "copy"?, "after"?, "anims": [[slot, cas, options]]}`
- `{"op": "rename_type", "type", "to"}`: parent and variant lines follow.
- `{"op": "remove_type", "type"}`, `{"op": "set_version", "version"}`, `{"op": "fix_options"}`.

Only the lines concerned change; everything else stays byte for byte. Without a copy of its own,
the mod gets the base game's file with the change; `descr_skeleton_ex.txt` is started if missing.

## Packs

- `twex anim pack PATH` lists `pack.idx` (path, scale, frames, bones) and `skeletons.idx` (types,
  with bones and clip counts on Medieval II), with version problems.
- `twex anim pack-skeleton SKELETONS.idx TYPE`: one packed type, each slot's clip with impact frame,
  impact point, defence, probability and events.
- `twex anim unpack FOLDER DEST --save`: packed clips back to `.cas` (bone names, parents and resting
  places from `skeletons.dat`), and `descr_skeleton_unpacked.txt` with the `.evt` files its events
  need. Strike settings, reference points and parents aren't written back: check before using it.
- `twex anim pack-build MOD --save`: the mod's own `pack.idx/.dat` from its loose `.cas`, made the way
  the engine makes a packed clip. M2EX puts it above the game's, so a clip there replaces the game's
  clip of the same path in every type that plays it.

Writing `skeletons.dat` is covered below (1.1, untested against a real pack).

## A clip on the unit's model (1.1)

A Medieval II unit wears a `.mesh` model (a Boost binary archive of the graphics library's mesh list:
vertex streams, variation groups of triangles, materials and a bone map). Each vertex names two palette
slots and a weight; the bone map gives each slot the names of the bones that drive it. The engine skins
a vertex as `w * M[main] + (1 - w) * M[second]`, where a bone's `M` is its place in the pose times the
inverse of its place in the skeleton's default pose (the matrices `skeletons.dat` keeps). TWEX does the
same:

- `twex anim models MOD --skeleton TYPE` lists the battle models that wear a skeleton type and their
  `.mesh` files (from `battle_models.modeldb`, or `descr_model_battle.txt`'s `model` lines:
  `path_lod0.mesh` onwards).
- `twex anim model FILE.mesh [--clip CLIP.cas]` reads a model (it writes it back byte for byte) and lists
  problems: a stream of the wrong length, a triangle past the vertices, a slot the bone map doesn't name,
  and, with a clip, slots that name no bone of the skeleton (those vertices stay put in battle).
- `twex anim model-pose MESH CLIP --frame N [--mod MOD --skeleton TYPE]` skins it on the clip. The bind
  pose comes from the type's record in `skeletons.dat` when a pack has it, else from the type's `default`
  clip, else from the clip's first frame (the result says which).
- In the window: open a clip, choose the model (and its skeleton type) and **Show on it**; the model
  moves with the slider and Play. A campaign model (`.cas` with geometry) shows the same way.

## Campaign map characters (1.1)

`descr_model_strat.txt` gives each general, agent and admiral on the map a strat model: `type`,
`skeleton <type> [<second>]` (required), `scale`, `indiv_range` (required), texture lines, then `model`
lines (a LOD set `<path>_lod0.cas` ..., or `_high/_med/_low/_lowest`, or one `<path>.cas`) or
`model_flexi` lines. The skeleton is a type from the same skeleton files the battles use. On the map a
character plays `stand_a_idle`, the walk set (`stand_a_to_walk`, `walk`, `walk_to_stand_a`; the engine
divides the path by their ground travel to count the cycles, and asserts there is some), the turns,
`selected`, and the agent and army actions (ambush, siege, building, spying, assassinate, sabotage,
diplomacy, capture, victory and more).

- `twex anim strat MOD` lists every strat model: its skeleton, whether that is a type, which map slots it
  has (its own or its parents') and whether its model files are there.
- `twex anim strat-model MOD NAME`: one model in full, with the walk clip's ground travel and the
  geometry of its first model file (rigid, flexi and weighted objects are read from the `.cas`).
- Checks: `strat.skeleton_missing` (fatal: the engine refuses the whole campaign model database),
  `strat.model_file_missing` (fatal for `model` lines, a missing LOD for `model_flexi`),
  `strat.slot_missing` (no default, stand or walk set), `strat.no_skeleton`, `strat.no_indiv_range`.
- In the window: the Animations page's **Campaign map** tab; **Preview on its idle clip** puts the model
  on its skeleton's `stand_a_idle` clip in the Clips tab.

## Writing skeletons.dat (1.1, UNTESTED)

`twex anim skelpack-build MOD [--only TYPE ...] --save` writes the mod's
`data/animations/skeletons.idx/.dat` from its `descr_skeleton.txt` and the clips (loose, or packed ones
turned back into `.cas`). Every field is worked out the way the engine's text reader and its `finalise`
do (skeleton.cpp, strike_table.cpp, defense_table.cpp, zone_scanner.cpp, anim_db.h):

- bones from the first clip of a type without a parent (base pose times scale, bone types from their
  names, IK on the bones both hands share), or copied from the parent;
- each slot's options: `-evade`/`-parry`, `-prob` (50 by default), the turn over the clip (none with
  `-fr`, and none under a tenth of pi), `-id` (with `force_hit_positions_to_cylinder`'s one metre),
  `-if` (half the clip when missing) and the root's travel to it, the turn limits (10 and 179 degrees),
  `-ld`, the events (sorted by frame); slots the parent has and the type doesn't (all but the attacks
  with `remove_attack_anims`);
- walk, run and charge speeds, "can shoot", "turns on the spot";
- the strike table, built from the attack slots in slot order (the slot names say direction, height,
  distance, style, variant, chain step and result), with the probabilities, zone averages and the
  engine's alternate zones;
- the defence table, including the engine's quirk: the rows with no weight are written one place past
  their block, so they land on the next block's light weight (and the last one is lost);
- the inverse bind matrices from frame 0 of the `default` clip (only when `default` and `stand_a_idle`
  are there, as in the engine), the variant id and the strike settings.

**Untested.** Nobody has compared what TWEX writes with a pack the engine wrote. Before using a written
pack, run `twex anim skelpack-verify GAME_COPY` on a copy of the game with its own `descr_skeleton.txt`,
clips and `skeletons.dat` (or a mod that has all three): it works every type out and compares it field by
field with the real one. Until that comes back clean, keep the game's pack backed up and try a written
pack on a copy of the mod. What is most likely to differ (`twex anim skelpack-verify` lists these too):
padding bytes, the "has translation" flag, the last bit of some floats, the order of events on the same
frame, and types with `reference_points` (TWEX doesn't read `.ref` files). A written pack is used only
with clip packs that hold every clip it names (`twex anim pack-build`), and its version comes from the
`Version` line. `descr_skeleton_ex.txt` is still the safer way to add or change types on M2EX.
`twex anim skelpack-read SKELETONS.idx TYPE` shows every field of one packed type, tables included.

## The Blender bridge (1.1)

New motion is made in Blender, and TWEX carries clips there and back without breaking them.

1. `twex anim blender-addon FOLDER --save` writes `twex_anim_bridge.zip`. In Blender: Edit > Preferences >
   Add-ons > Install..., pick it, tick **Import-Export: TWEX animation bridge** (Blender 2.93 or later).
2. `twex anim blender-export CLIP.cas [--model UNIT_lod0.mesh] [--out FILE] --save` writes
   `CLIP.twexanim.json` (with the model to animate against, skinned to the bones by name).
3. In Blender: File > Import > TWEX clip. Animate the bones in quaternion mode; keep their names,
   parents and rest pose. File > Export > TWEX clip (one key per frame, 20 frames a second).
4. `twex anim blender-import FILE.twexanim.json CLIP.cas --save` puts the keys back into the original
   `.cas` (or `--template ORIGINAL.cas` for a new file); everything else in the file stays as it was, and
   a clip whose bones changed is refused. Then `twex check --only anim` and `twex anim cas` as usual.

Each bone rests in Blender at its base pose place, turned a quarter turn about X (the game's y-up,
z-forward space stands up in Blender's z-up view), so a pose bone's rotation and location are the
clip's own values: nothing is converted and nothing drifts. A clip that goes out and comes back
unchanged is the same bytes. The window's **Blender** tab does the same three steps.

## M2EX's scripted clips

`animations.register({...})` in Squirrel makes a new clip from a packed slot (`source`/`sources`) or
a `.cas` (`clip`), with `playbackRate` (0.1 to 10), `travelScale`, `impactFrame`, `impact`, `role`,
`tags`, unit filters and combat settings, built at the next battle start.
`twex anim script DEFINITIONS [--mod MOD] [--save]` writes and checks them; `twex check --only anim`
checks them in a mod's scripts.

## The checks (rule group anim)

| code | what |
|---|---|
| `anim.unknown_slot`, `anim.expected_type`, `anim.duplicate_type`, `anim.parent_unknown` | the file stops here (fatal) |
| `anim.cas_missing`, `anim.cas_unreadable`, `anim.bone_count` | the type is dropped, or the clip can't join it |
| `anim.options_ignored` | options the engine never reads (fix: `anim.fix_options`) |
| `anim.header_out_of_order`, `anim.type_without_anims` | header lines passed over; a type that runs into the next |
| `anim.impact_frame`, `anim.even_keys`, `anim.cas_problem`, `anim.evt_missing`, `anim.evt_bad` | clips and event files |
| `anim.variant_unknown`, `anim.type_case`, `anim.extra_duplicate` | links between types |
| `anim.text_not_read`, `anim.pack_skipped`, `anim.loose_shadowed` | the route: files the game won't read |
| `anim.model_skeleton` | battle models naming a skeleton that isn't there |
| `anim.monster_parent`, `anim.monster_slot` | descr_monsters.txt |
| `anim.script_source`, `anim.script_role`, `anim.script_tag`, `anim.script_clip`, `anim.script_skeleton` | animations.register in scripts |
| `strat.skeleton_missing`, `strat.model_file_missing`, `strat.slot_missing`, `strat.no_skeleton`, `strat.no_indiv_range`, `strat.type_no_name`, `strat.expected_type` | campaign map characters (1.1) |

## What is tested, and what isn't

Tested: clips, clip packs and skeleton pack records written in the tests (read back, unpacked,
compared pose by pose); DLVA's `descr_skeleton.txt` (163 types, 5,385 anim lines) read whole. Not yet:
a real `.cas` from the game or an exporter, the game's own `pack.dat`/`skeletons.dat`, anything played
in the game, the window on Windows. The skeleton pack's bone record and the scale of its resting
places are read from the source's structures; the first real `skeletons.dat` will confirm them.

1.1: `.mesh` files written in the tests read back byte for byte (and the engine repository's own
`.mesh` tool reads TWEX's files and writes the same bytes); `.cas` geometry written in the tests reads
back; skeleton records worked out in the tests write, read and compare clean; the strike and defence
row lists match the engine's tables exactly; the Blender bridge round trip is byte for byte and the
rest-pose sums are checked against Blender's posing rule in Python. Not yet: a real `.mesh` or strat
`.cas` from the game, the add-on run inside Blender, and above all a `skeletons.dat` compared with the
engine's (`twex anim skelpack-verify`).
