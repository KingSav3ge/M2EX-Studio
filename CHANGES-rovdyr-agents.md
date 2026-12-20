# Rovdyr's AWiTW agents in twex

What changed in twex-studio 0.3.0 to bring in the nine development agents Rovdyr (Rovdyr740)
wrote for A World in Total War. 2026-12-20.

## Where it comes from, and on what terms

Rovdyr's files are in `_dev/agents` (and `.claude/agents`) of Rovdyr740/World_In_Total_War. That
repository has no licence file, so no text or code was copied. The facts and methods in his files
were taken, and everything below was written new in this project's words. Each new file says so,
and NOTICE.md lists every part under his name.

## How each of his agents was used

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

## New check rules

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

## Triage

`twex triage` has a new `diagnosis`: the last error before the end of the log (or the last
script warning), the three likeliest causes ranked with the evidence for each and a quick test
that tells them apart, and, when a crash left no errors in the log, the advice to set
`level = * trace` in the mod's .cfg and run again. The top cause goes into `do_first`.
(`src/twex/diagnose.py`.)

## Agents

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

## Other changes

- `formats/moddata.py`: units now carry their mount and projectiles; `parse_type_names` reads
  descr_mount.txt, descr_projectile.txt and similar.
- `formats/mapscan.py`: port tiles with no sea next to them. `formats/tga.py`: `read_size`.
- `formats/modeldb.py`: new; checks every string's length without needing the full layout.
- `pyproject.toml`: the agent files are package data.
- README, AGENTS.md, NOTICE.md, HANDOFF.md, docs/PLAN.md, docs/FEATURE_MAP.md updated.

## Tests

`tests/test_rovdyr.py`, 23 tests: each rule silent on the whole test mod and then broken one way
at a time; both fixes with save and undo; the modeldb reader (lengths, strings with spaces,
numbers such as `1e-005` and `-1.#QNAN0`, a too-long length that would swallow numbers); the
diagnosis (last error, ranking, trace advice, inside triage); the agents (nine, credited, no
model line, install as a plan then a save, MCP and CLI). Whole suite: 169 run, 13 skipped (the
same 13 as before: reference folders and PySide6), all pass. pyflakes wasn't run (not installed
here); the code compiles.

## Not verified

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
