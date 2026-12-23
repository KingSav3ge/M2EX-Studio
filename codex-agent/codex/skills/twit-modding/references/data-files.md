# M2EX / REX data files: what holds what, what breaks

Paths are under a mod's `data/`. M2EX = Medieval II on the M2EX engine; REX = Rome on the REX engine. Unless marked REX, the notes are for M2EX.

## Mod folder and overrides

- **M2EX:** `<game>/mods/<mod>/data/...` plus `<mod>.cfg`. Start with `M2EX.exe @mods\<mod>\<mod>.cfg` (or `--features.mod=mods/<mod>`) from the game folder. **REX:** the mod folder sits in the game folder; start with `REX.exe -mod:<mod>`.
- A mod holds **only the files it changes**. A file in the mod replaces the base file **whole**: nothing merges. An empty `descr_sm_factions.txt` means a game with no factions (TWIT `factions.none`). Delete a placeholder and the base copy is used again.
- Files the mod lacks come from the game's `data/` and then its archives: Medieval II `data/packs/*.pack`, Rome `.pak`. Kingdoms campaigns keep theirs in packs as `mods/<campaign>/data/...`. Unpack once with `twit archive extract` and pass `--base-data`, or TWIT checks miss references (read `files_not_found`). `twit archive build` packs a folder into pack3, pack4, pak0 or pak1 (no built archive has been loaded by the game yet), and `twit archive strings` turns a `.strings.bin` into the `.txt` a mod keeps.
- A campaign's own map files (`world/maps/campaign/<name>/`) are read before `world/maps/base/`.
- Windows ignores case: two files differing only in case collide (TWIT `files.case_clash`).
- Git LFS pointers are not the file. Map layers and the modeldb in Ian's repos are often pointers (`map.not_fetched`, `modeldb.not_fetched`); `git lfs pull` first.
- Encodings: `descr_*` files are 8-bit (Windows-1252) with CRLF and `;` comments; keep each file's line endings. Strings files are UTF-16LE (below).

## The files, and the web between them

| File | Holds | Named by / names |
|---|---|---|
| `descr_sm_factions.txt` | Every faction: culture, religion, colours, symbol, loading logo, standard/logo indexes, `can_have_princess`, `has_family_tree` | Names cultures. Everything keyed by faction points here. Rebels (`slave`) must exist |
| `descr_cultures.txt` | Cultures | Factions, building `factions {}` lists, unit ownership |
| `descr_names.txt` | Per faction: `characters`, `surnames`, `women` | Each faction needs a block; wives and daughters come from `women` |
| `descr_character.txt` | Character types (general, princess, agents) per faction, with strat models | A faction with `can_have_princess yes` needs a `princess` entry. Names `descr_model_strat.txt` models |
| `descr_ex.txt` | M2EX settings, incl. `max_factions` | Must be ≥ the faction count (TWIT `factions.over_max`) |
| `descr_caps_ex.txt` | M2EX switches, e.g. `enable_file_toggles true` | Needed before `descr_toggles_ex.txt` takes effect |
| `descr_settlement_mechanics.xml` | Settlement economy and order rules (`.xml` in Medieval II) | Not covered by our sources; edit by hand with care |
| `export_descr_unit.txt` (EDU) | Units: `type`, `dictionary`, `soldier` model, mount, weapons, `ownership`, `era` | Named by EDB, descr_strat armies, mercenaries, rebels. Names modeldb models, `descr_mount`, `descr_projectile`, `descr_sounds_accents` |
| `unit_models/battle_models.modeldb` | Battle models (M2EX only) | See units-and-modeldb.md. REX uses text `descr_model_battle.txt` |
| `export_descr_buildings.txt` (EDB) | Building trees, levels, `recruit_pool` lines, `hidden_resources` declaration | Names EDU types, factions/cultures, hidden resources from descr_regions |
| `export_descr_character_traits.txt`, `export_descr_ancillaries.txt` | Traits, ancillaries, their triggers | Text in `export_VnVs.txt`, `export_ancillaries.txt`; triggers test `FactionType` etc. |
| `descr_mercenaries.txt` (campaign folder) | `pool`s: `regions` list, `unit` lines | Names EDU types and regions |
| `descr_win_conditions.txt` (campaign) | Victory terms per faction | Names factions, regions |
| `campaign_script.txt` (campaign) | Text script | Names factions, regions, events; M2EX may add Squirrel `.nut` |
| `descr_banners_new.xml` | Banners (Medieval II). REX: `descr_banners.txt` | Names factions |
| `text/*.txt` | Displayed strings | Keys named by every file above |

Map files (`descr_strat`, `descr_regions`, TGAs): see campaign-and-map.md.

## Text and `.strings.bin`

- `data/text/*.txt`: **UTF-16LE with a BOM**, first line `¬`, then `{KEY}Value` per line. Never save as UTF-8 (TWIT `text.not_utf16`, fix `text.to_utf16`; M2EX Studio `mod.text_header`). Whether the EX engines insist on UTF-16 is unconfirmed; keep it anyway.
- A unit needs `{dict}`, `{dict_descr}`, `{dict_descr_short}` in `export_units.txt` (TWIT `units.name_missing`, fix `units.add_missing_names`).
- Region and settlement names: `imperial_campaign_regions_and_settlement_names.txt` (TWIT `regions.display_missing`).
- Duplicate keys: one wins silently (`text.key_twice`).
- `.strings.bin` is the compiled copy. The base game ships its text only as `.txt.strings.bin` in packs. A `.bin` older than its `.txt` **hides the new text** (`text.strings_bin_stale`, fix `text.delete_stale_bins`); the game rebuilds it. Don't hand-edit or ship `.bin` files.
- M2EX keeps text in `data/text/english/` too. When both `text/x.txt` and `text/english/x.txt` exist, M2EX Studio says M2EX reads the english one and writes both. TWIT looks in `text/` first. Keep the two in sync.

## Classic mistakes

| Mistake | Effect | Caught by |
|---|---|---|
| Faction in descr_strat not in descr_sm_factions | crash on campaign load | `strat.faction_unknown`, `strat.roster_unknown` |
| No `playable`/`unlockable`/`nonplayable` list | won't load | `strat.roster_missing` (fix `strat.add_missing_rosters`) |
| Faction section but in no list | error | `strat.faction_unlisted` (fix `strat.list_unlisted_factions`) |
| Faction with no culture, or an unknown one | fatal | `factions.no_culture`, `factions.culture_unknown` |
| More factions than `max_factions` | fatal | `factions.over_max` |
| Unit `type` twice; no `dictionary` | fatal | `units.type_twice`, `units.no_dictionary` |
| Two units share a `dictionary` | same name and card | `units.dictionary_twice` |
| Soldier model not in the modeldb | battle crash | `units.model_unknown` |
| Mount or projectile not defined | fatal | `units.mount_unknown`, `units.projectile_unknown` |
| EDB recruits a unit the EDU lacks | fatal | `buildings.unit_unknown` |
| Army or mercenary unit not in EDU | fatal / error | `strat.unit_unknown`, `mercs.unit_unknown`, `rebels.unit_unknown` |
| Accent not in `descr_sounds_accents.txt` | fatal (DLVA had 5 such units) | M2EX Studio `mod.units` |
| A faction name the mod lacks in a sound file | **drops the whole sound database** | M2EX Studio `mod.faction_names` |
| Trigger testing a faction the mod lacks | log error on every test | M2EX Studio `mod.trigger_factions` |
| `can_have_princess yes` with no princess entry, model, or women's names | crash at marriage (AWiTW 0.9.2) | none in TWIT; AWiTW `check_marriage.py` |
| Over 64 hidden resources | ones past slot 64 silently fail (seen in SS-based AWiTW; M2EX limit unverified) | none in TWIT |
| Region in descr_strat not in descr_regions | fatal | `strat.region_unknown` |
| Unknown settlement level or building | fatal | `strat.settlement_level_unknown`, `strat.building_unknown`, `strat.building_level_unknown` |
| Win conditions naming unknown factions or regions | error | `win.faction_unknown`, `win.region_unknown` |
| Over 128 building trees (vanilla limit) | note only (M2EX expected to allow) | `buildings.over_vanilla_limit` |

An army unit missing from EDU: TWIT rates it fatal, while TWIT's log reader says the game skips the unit and logs an error. Treat it as must-fix either way; which happens in a given build is unverified.

Run `twit check MOD --base-data BASE [--only strat factions units models buildings refs map script files]`. `twit triage MOD --log system.log.txt` adds the crash's last error and suspects. Fixes plan only: `twit fix MOD CODE` shows the plan, and it writes only with `--save`. The six fix codes are `map.delete_rwm`, `strat.add_missing_rosters`, `strat.list_unlisted_factions`, `text.delete_stale_bins`, `text.to_utf16`, `units.add_missing_names`.

**Reading a crash** (Rovdyr's method): take `system.log.txt` from the end; the last error before the crash is the usual culprit. Unknown unit → EDU, modeldb, recruitment. Region or settlement → descr_regions, descr_strat, map colours. Faction → descr_sm_factions, banners, text. Crash loading a battle → modeldb, textures, skeletons. Crash loading the campaign → map files, map.rwm, descr_strat. Confirm with grep before changing anything.

## When map layers or art are missing from a repository

A mod repository can leave out map layers, textures or models on purpose (licensing, size) as
well as by Git LFS (small pointer files in their place). TWIT lists such files under
`files_not_found` or as LFS pointers; either way the rules for them did not run. Say which, and
ask for the installed copy or run the check on the user's machine.

## Sources and credit

Adapted and summarised, in our own words, from:
- **M2EX Studio** by Ian Cameron (KingSav3ge): README, docs/GUIDE.md, HANDOFF.md, `m2studio/` formats, game and check code.
- **A World in Total War agent notes** by Rovdyr (Rovdyr740): no licence, so facts only, rewritten. Also TWIT's rewritten versions of those notes.
- **TWIT** (AGENTS.md, README, docs/FEATURE_MAP.md, FIELD_NOTES.md, `check/`, `mod.py`, `games.py`).
- **AWiTW 0.9.2 fix patches**: lessons only.

Uncertain items: whether `descr_settlement_mechanics.xml` and REX's strings files work as described; the 64 hidden-resource limit on M2EX; which text folder M2EX prefers (from M2EX Studio's notes, not tested here).

## EDB traps, pip plates and battle map saves (from the engine's own docs)
- `twit_check --only buildings`: `construction_zero` (an upgrade with construction 0 is offered but never
  finishes), `level_unreachable` (a level above 0 that no `upgrades` entry leads to can never be built),
  `construction_zero_root` (a level 0 with construction 0 is never offered; only descr_strat or a script places it),
  `upgrade_backwards` and `upgrade_unknown` (upgrades go only to a later level of the levels line).
- `descr_pip_backgrounds_ex.txt` (newer engine source): `pip_background_opacity`, `pip_background_colour`,
  `pip_background <pip file> <opacity> [r g b]`, `pip_background_scope scroll|details|label ...` (label is REX only).
  Checked as `pipbg.*`.
- `map.wfc` battle maps saved by an x64 build before the road-count fix (03d9ebc85) load flat with the buildings
  floating: `wfc.road_counts`. Re-save in a build with the fix, or strip the surplus bytes.
- Voice sets made with M2EX's `game.unitAudio` defineSet count for unit_campaign_voicelines.txt, as campaignVoice's do.

## From the engine team's data tools (M2EX/REX, Dec 2026)

- **CRLF line ends.** Every `descr_*.txt` and `export_descr_*.txt` must end its lines in CRLF: a bare LF throws the
  engine's parser off from there on. `twit check` reports `files.bare_lf`; `twit fix MOD files.to_crlf` fixes it.
- **Lighting (Pontus builds on).** Global lighting envs (`data/globallighting/**`) keep `exposure 1` and set the level
  by their light values, in one linear unit (1.0 = what a white surface fully facing the light shows). Fire and light
  effects (`descr_torch_fire.txt`, Rome's `descr_effects_*.txt` ...) use `keyframe_colour_linear` inside `type light`
  blocks: light levels, not bytes (a torch core about 3, a burning building about 5.5; the shipped files peak near 5).
  An old `keyframe_colour` there is converted on load. `descr_ex.txt` has `ground_albedo_scale`.
- **Grass** atlases (`data/new_vegetation/grass/<climate>/*.dds`) are grey masks the engine tints with the ground
  colour; only the bottom quarter (the flower row) keeps its colour. A coloured atlas is tinted twice.
- **REX HD battle terrain:** `descr_geography_ex.txt` names textures under `terrain/battlefield_ex/<climate>/<season>/`
  by ground type (`texture <type> <path>.tga`); the files ship as `<path>.tga.dds` with `_pbr`/`_pbrn` twins.
- **Positional strings files.** A style-1 `.strings.bin` (shared, tooltips, battle, strat, battle_ed; shortcut in
  M2EX; diplomacy and expanded in REX) is read by position against the original game's list of names, so it must
  keep the original order and count (`text.bin_count`).
- **Crash reports** name functions from the `.xdb` beside the exe. The report's `Symbols:` line says whether it
  loaded; an exe and `.xdb` from different builds give a stack of wrong names, which the crash file now says.
