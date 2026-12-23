# Units and battle_models.modeldb

## A unit is ported only when all of these exist (M2EX)

1. **EDU entry** (`export_descr_unit.txt`): a unique `type` and a unique `dictionary`. Key lines, in order: `type`, `dictionary`, `category`, `class`, `voice_type`, `accent` (optional, right after `voice_type`), `soldier` (model, men, extras, mass), `officer`, `mount`, `attributes`, `formation`, `stat_health`, `stat_pri` (11 or 12 values; the 3rd is the projectile or `no`), `stat_pri_attr`, `stat_sec`, `stat_sec_attr`, `stat_pri_armour`, `stat_sec_armour`, `stat_heat`, `stat_ground`, `stat_mental`, `stat_charge_dist`, `stat_fire_delay`, `stat_food`, `stat_cost` (8 values: turns, cost, upkeep, weapon upgrade, armour upgrade, custom cost, custom limit, custom extra), `armour_ug_levels`, `armour_ug_models`, `ownership`, `era 0/1/2`. Ranges: 4-100 men, 0-300 extras, at most 3 animals per handler. `ownership` lists factions or cultures that exist (`units.owner_unknown`).
2. **Model** in `unit_models/battle_models.modeldb`, plus every `armour_ug_models` and `officer` model it names. Give each a texture set for **every owning faction, plus `slave` and `merc`** when rebels or mercenaries field it (the RoQ plan's rule; what the game does without one was not checked).
3. **Files**: meshes, textures and sprites under `unit_models/...` (the modeldb names them). **Skeletons** must be in `descr_skeleton.txt` with their animation packs. A donor's custom skeleton or animations must come too; say so whenever that happens.
4. **Mount** in `descr_mount.txt` with its own model. **Projectiles** in `descr_projectile.txt`.
5. **Text**: `{dict}`, `{dict_descr}`, `{dict_descr_short}` in `text/export_units.txt` (UTF-16LE with a BOM; keep `text/english/` in step).
6. **Cards**: `ui/units/<faction>/#<dictionary>.tga` and `ui/unit_info/<faction>/<dictionary>_info.tga`, one per owning faction. The folder must be named exactly after the faction. The fallbacks are `ui/units/mercs` and `ui/unit_info/merc` (note the different spellings). `.tga.dds` copies count too.
7. **Recruitment**: EDB `recruit_pool "type" start per-turn max exp requires factions { f, }` at the right culture, building and level. Optionally a mercenary pool line (`unit Name, exp 1 cost 300 replenish 0.04 - 0.11 max 2 initial 1 ...`).
8. **Voice/accent**: an accent missing from `descr_sounds_accents.txt` is fatal.

Check with `twit check MOD --base-data BASE --only units buildings models`. Relevant codes: `units.type_twice`, `units.no_dictionary`, `units.dictionary_twice`, `units.name_missing`, `units.model_unknown`, `units.mount_unknown`, `units.projectile_unknown`, `units.card_missing`, `units.info_missing`, `buildings.unit_unknown`, `mercs.unit_unknown`, `modeldb.*`. M2EX Studio's unit editor also checks value words and counts, era order, accents and "no building recruits it".

## battle_models.modeldb surgery

- A Boost text archive, read as Latin-1 (one byte per character). It starts `22 serialization::archive 3 0 0 0 0 <count> 0 0`, then `<count>` entries. Most files begin with a `blank` entry of 39 numbers.
- **Every string is its length, a space, then exactly that many characters** (`14 mailed_knights`). One wrong length or a wrong count, and the game misreads everything after it and stops on load. **Never count by hand.** Compute with a script that reads and writes the whole file, and prove it first: an untouched read-then-write must give back identical bytes.
- An entry holds: name, scale, LOD meshes with distances, then main texture sets (`faction texture normal sprite`), attachment texture sets (the sprite is usually a bare `0`), then mounts (`type skeleton skeleton2` plus weapon lists), then a torch index and six floats.
- **Append verbatim and bump only the count.** M2EX Studio's importer (in TWIT's window since 0.5, Map page) does this, so nothing else in the file changes.
- **Name clash:** compare meshes, skeletons, scale and shared texture sets. If they are the same, keep ours. If they differ, rename theirs (`<name>_<mod>` in M2EX Studio, or a donor prefix such as `dn_`) and point the imported units, armour upgrades and mounts at the new name. Never overwrite an entry another unit uses: of the 359 names DLVA and ROCSS share, 283 are different models.
- Texture sets for factions the mod doesn't have are dead weight. DLVA carries 103 models with sets for normans, timu, turkey and knights_templar. Drop them when importing, but keep at least one set (`merc`).
- `descr_model_battle.txt` is Rome's (REX) text equivalent. Medieval II doesn't read it.
- TWIT **reads only**: `modeldb.header`, `modeldb.length_wrong` (with the line), `modeldb.file_missing` (looked for only when some files are loose), `units.model_unknown`. Its MCP tools and command line cannot write the modeldb, so do the writing with the importer in TWIT's window (a person drives it) or a project script.

## Merging a roster from another mod (lessons from the RoQ work order)

- **Permission first.** RoQ units in DLVA are a *private build only* until the RoQ team gives permission. Credit donors (RoQ team, Rovdyr) and keep a provenance line per unit.
- **Step 0: check what's already there.** List donor models already in the live modeldb (an earlier install brought some in under an unknown prefix) and skip duplicates. Compare donor versions (RoQ 1.2.1 against 1.3) before taking files.
- **Fold variants.** 22 desert units became 7 shared records: one EDU unit with a different faction texture per owner (chichimeca `_guax`, slave `_zaca`, merc no suffix). Leftover models become extra texture lines or are dropped.
- **Use one prefix and folder:** `dn_` models in `unit_models/_DN/`, with `DN_` dictionaries, matching the earlier install's convention.
- **Rescale stats to the target mod.** Use DLVA's tiers and armourer scale (RoQ counts armour 1-6), aiming for parity with comparable rosters.
- **Recruitment** copies the target's existing pattern (`requires factions { ... }`, like DLVA's `dn_WITW` units). **Add no new hidden resources**: DLVA uses 63, and AWiTW found tags past slot 64 silently failing.
- **Placement guesses** (e.g. Lenca and Chorotega owners) are marked as inferences until checked against the registry.
- Afterwards: mercenary pools, AI army templates, an install receipt with rollback, and a **new campaign** to test.
- Rovdyr's workflow: write each port as a fragment in the project's source tree (never in the assembled EDU or a generated `data/`), rename on clash with the donor's tag, and log the unit, donor, donor type name, model and factions in a ports manifest.

## Balance notes

- Normalise first: donor mods use different stat scales. Give every unit a role (levy spear, heavy cavalry, missile...) and a tier 1-5, then balance within role and tier, not by name (Rovdyr).
- Elites of every culture should give comparable value per cost through their own strengths (morale, speed, charge, missiles, terrain), not copied stats. Show the value formula and before/after tables, and record why each stat changed.
- Price matters: check `stat_cost` cost and upkeep together with the stats.
- For campaign-level effects, edit a copy and run `twit sim diff MOD --against COPY --runs 50`. It is a model, not the game: read its assumptions.
- The vanilla 500-unit limit doesn't bind M2EX: DLVA runs with 504 units.

## Sources and credit

Adapted and summarised from **M2EX Studio** by Ian Cameron (KingSav3ge): `formats/modeldb.py`, `edit/dataschema.py`, `game/cards.py`, `game/mercs.py`, GUIDE (unit editor, import). Also from **Rovdyr's** (Rovdyr740) AWiTW modeldb-surgeon, roster-merger and unit-balancer notes (no licence: facts only, rewritten), **TWIT** (`check/`, `formats/modeldb.py`), the **DLVA RoQ work order** and the **AWiTW 0.9.2 patches**. Unverified: whether M2EX enforces the 64 hidden-resource cap; exact mount field layout beyond M2EX Studio's reader.
