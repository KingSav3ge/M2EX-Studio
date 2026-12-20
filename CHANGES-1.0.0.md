# TWEX 1.0.0: battle animations

Asked by Ian on 2026-12-20: "A matter we haven't touched for Twex and that I think would make a good 1.0
iteration addition. Animation editing." TWEX now reads, checks and changes the battle animations of
Medieval II on M2EX and Rome on REX. The guide is [docs/ANIMATION.md](docs/ANIMATION.md). The TWEX Agent is
1.5.0 to match, with a new helper, twex-animator.

## Where it came from

Every format and rule comes from the engines' source (KingSav3ge/m2tw at 51f3291, read for facts, nothing
copied; see NOTICE.md): the `.cas` loader, the animation database of both games, the pack file layout, the
text reader's word and phrase rules, the skeleton pack record, descr_skeleton_ex.txt, descr_monsters.txt and
M2EX's `animations.register`. The slot words (687 for M2EX, every packed slot in order; 299 for REX; the siege
engines' words) are a list made by `anim/engine_scan.py` (`twex anim names --engine-source` refreshes it).

## What is new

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

## Found on DLVA's descr_skeleton.txt (163 types, 5,385 anim lines)

Read whole, nothing that stops the file. When the game reads it as text: 168 anim lines carry options the
engine never reads (131 with `-evade` and 19 with `-parry` after `-fr`/`-if`, so those defences never evade or
parry and their `-evt` sounds are dropped; 3 with `--id`, 3 with `-fr-evt`, 3 with `id:`/`if:` lacking the dash;
9 where nothing after `-prob N` is read); 8 types have `reference_points` or `suppress_refpoints_warning` out of
order (the bowmen and the two gunpowder primaries), so the engine passes over them;
`MTW2_Halberd_Primary` and `MTW2_Halberd_primary` differ only in capitals. `twex fix MOD anim.fix_options`
reorders 153 lines (it doesn't touch the `-prob` ones, which need the engine fix). Whether DLVA's game reads
this file or its packs depends on its skeletons.dat, which wasn't in the checkout read.

## Not done, and why

- **Writing skeletons.dat**: its strike and defence tables, speeds and IK data are worked out by the engine
  from the clips; TWEX would have to restate that whole part of the engine. M2EX's descr_skeleton_ex.txt (on
  top of the packs) or a changed Version line (text route) are the ways in.
- **New motion from nothing, and a clip on a textured model**: that is 3ds Max, Blender or Milkshape with a
  `.cas` exporter, and the game. TWEX's preview draws the bones only.
- **Campaign-map (strat) model animations** beyond descr_skeleton's stratmap types, and Rome's skeletons.dat
  records (listed by name only).
- **Tested**: on clips and packs written in the tests and on DLVA's descr_skeleton.txt. Not on a real `.cas`
  from the game or an exporter, the game's own packs, Windows, or in the game.

## Tests

`tests/test_anim.py` (32), and the window, agent and count tests updated: 691 in all.
