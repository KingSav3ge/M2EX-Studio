# Battle animations (M2EX and REX)

What the engine reads, from its source (TWIT's `twit/anim` follows it step by step), and the
TWIT tools for each job.

## Two routes

The game reads its battle animations one of two ways, and only one at a time:

- **The packs** (`data/animations/pack.idx`/`.dat` for clips, `skeletons.idx`/`.dat` for skeleton
  types). M2EX layers them: the mod's, the mods it builds on, the game's. A clip or type a higher
  layer has hides the same one lower down, so a mod's pack.dat need only hold the clips it adds or
  changes. They are used when at least one skeletons pack loads. A skeletons pack is skipped unless
  its version is `(24 << 16) | N`, where N is the `Version N` line of the descr_skeleton.txt the game
  finds. With the packs in use, **descr_skeleton.txt is not read**, and a loose .cas with the path
  of a packed clip is not read either.
- **descr_skeleton.txt as text**, when no skeletons pack loads (a changed Version line does it).
  Then every .cas it names must be there loose or in the archives.

On top of either route, M2EX and REX read **descr_skeleton_ex.txt** as text: new types, which may
inherit from packed ones with `parent` and replace only some clips (their own .cas are read
loose). A type id already in use is refused and stops that file. M2EX also builds monster
skeletons from `descr_monsters.txt` (`parent_skeleton`, `animation <slot> <source slot>`), and
siege engines use `descr_engine_skeleton.txt` (its own slot words).

`twit_anim_overview` says which route a mod takes (pass base_data so the game's packs are seen).

## descr_skeleton.txt, the way the engine reads it

- Medieval II: `Version N`, then per type `type <id>` and, in this order, each optional:
  `reference_points`, `suppress_refpoints_warning`, `scale`, `force_hit_positions_to_cylinder`,
  `parent`, `remove_attack_anims`, `variant_skeleton`, `no_deltas`. A header word out of order is
  passed over. Then the strike settings (`strike_directions` 5 angles, `strike_heights` 4,
  `strike_distances` 5, `in_awareness`, `in_zone`, `in_centre`), `locomotion_table`, then the
  `anim` lines one after another. After them only `type` or `Version` may follow; anything else
  stops the file. Rome: `type`, `scale`, `force_hit_positions_to_cylinder`, the anim lines; no
  Version line.
- `anim <slot> <file> <options>`. The slot word must be one the engine knows
  (`twit_anim_slots`); an unknown one stops the file. The file name runs to a **tab or a comma**:
  spaces belong to it, so a space before the options makes them part of the file name.
- Words split at spaces, tabs, commas and colons, so `-if:18` = `-if 18`. Options are read in a fixed
  order, each once: `-evade` or `-parry`, `-prob N` (Medieval II), `-fr`, `-id X Y Z`, `-if FRAME`,
  `-mintd DEG`, `-maxtd DEG`, `-ld X Y Z`, `-evt FILE`. The reader stops at the first word that
  isn't the next option it looks for: an option out of order, `--id`, and all after are ignored
  (M2EX logs "Parameters ... are out of order"). `twit_anim_edit` with `fix_options` reorders them.
- In the engine source TWIT read (M2EX at 51f3291) the reader doesn't step past the number after
  `-prob`, so nothing after `-prob N` on a line is read. Reordering can't help (`-prob` comes before
  `-fr`); it is an engine fix (one missing next_word), worth raising with the M2EX team.
- Type ids are matched with their case. A parent must be defined above its child. A .cas that
  can't be loaded drops that whole type in M2EX ("skipping this skeleton type"); every model using
  it then has no animations.
- Defaults: no `-if` puts the impact at half the clip; an impact frame past the end is moved there
  too. `-evt` files hold `event TYPE id frame [end] [RANDOM] [LOOPED]` lines, TYPE one of SOUND,
  SOUND_BANK, SHOCKWAVE, SOUND_VOICE, SOUND_AMBIENT, DETACH, ATTACH.

## .cas clips

- 20 frames a second, played two at a time, so the key count should be **odd**. An even one is
  fixed on loading: M2EX drops the last key of a clip that loops (first and last pose the same) and
  repeats it on a one-shot; the original game always dropped it, which made corpses spin and fly.
  `make_odd` fixes the file.
- Every clip of one type needs the same bones as the clip that sets the type up (its first).
  A bone has no keys or one per frame. M2EX and REX take up to 96 bones (the original game 64).
- The loader refuses a .cas newer than version 3.23, and logs "out of sync" for a chunk whose
  size doesn't match its contents (a bad export or a cut-off file).
- Retiming: `speed` (factor > 1 is faster), `duration` (seconds) or `resample` (keys); rotations
  are blended along the shortest arc. A retimed attack needs its `-if` impact frame moved with it.

## Packs

- `twit_anim_pack` lists pack.idx (path, scale, frames, bones) and skeletons.idx (Medieval II:
  bones and clips per type). `twit_anim_pack_skeleton` shows one type's clips with impact frame,
  impact point, defence, probability and events.
- `twit_anim_unpack` turns packed clips back into .cas (bone names, parents and resting places from
  skeletons.dat) and writes the skeletons pack out as `descr_skeleton_unpacked.txt` with .evt files.
  Strike settings, reference points and parents aren't in that text: check it before it replaces a
  descr_skeleton.txt.
- `twit_anim_pack_build` writes the mod's own pack.idx/.dat from its loose .cas, as the engine packs
  them.
- `twit_anim_skelpack_build` (1.1) writes skeletons.idx/.dat, working out every field as the engine's
  text reader and finalise do: bones and IK, the inverse bind matrices from the default clip's first
  frame, each slot's options and events, speeds, the strike table (built from the attack slot names)
  and the defence table. UNTESTED against a pack the engine wrote: run `twit_anim_skelpack_verify` on
  the game's own descr_skeleton.txt, clips and skeletons.dat first, and keep the game's pack backed
  up. descr_skeleton_ex.txt is still the safer way to add types on M2EX. `twit_anim_skelpack_read`
  shows every field of one packed type.

## Models and the campaign map (1.1)

- `twit_anim_models` lists the battle models that wear a skeleton and their .mesh files;
  `twit_anim_model_pose` skins a model on a clip at a frame (each vertex blends two bones by weight,
  against the skeleton's bind pose), and `twit_anim_model` lists bone slots that name no bone of the
  skeleton: those vertices stay put in battle.
- descr_model_strat.txt gives each campaign map character a skeleton type from the same skeleton
  files. The map plays stand_a_idle, the walk set (stand_a_to_walk, walk, walk_to_stand_a; the
  engine divides the path by their ground travel), selected, the turns and the agent and army
  actions. `twit_anim_strat` / `twit_anim_strat_model` show which a character has; a skeleton that
  isn't a type, or a missing file from a `model` line, stops the whole campaign model database.

## Blender (1.1)

`twit_anim_blender_addon` writes the TWIT Blender add-on; `twit_anim_blender_export` writes a clip
(and a model to watch) as .twitanim.json for it; `twit_anim_blender_import` puts the keys back into
the original .cas and refuses a clip whose bones changed. Each bone rests at its base pose place, so
Blender's pose values are the clip's own and nothing drifts on the way.

## M2EX's scripted clips

`animations.register({...})` (Squirrel) makes a new clip from a packed slot (`source` or
`sources`) or a `.cas` (`clip`, same bones), with `playbackRate` 0.1-10, `travelScale`, `impactFrame`,
`impact`, `role` (idle move attack defend death missile siege other), `tags`, unit filters and
combat settings. It is built onto every rig with its source at the next battle start.
`twit_anim_script` writes and checks the definitions; `twit_check` with only: anim checks them in a
mod's scripts.

## Recipes

- **Units stand still or slide:** `twit_check` (only: anim) for a stopped file or a dropped type;
  `twit_anim_type` for the type the model's skeleton names (`twit_anim_types` shows models per type).
- **A faster or slower attack:** `twit_anim_cas_edit` with speed to a new .cas, then point the slot at
  it (`twit_anim_edit` set_anim, with the impact frame scaled) in descr_skeleton_ex.txt as a new type
  with `parent`, and point the unit's model at that type; or, on M2EX, `twit_anim_script` with
  playbackRate and no new file.
- **A new weapon style from two clips:** graft the arms of one onto the legs of another (same
  skeleton), make_odd, check with `twit_anim_cas`.
