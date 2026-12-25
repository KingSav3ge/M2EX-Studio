# Engine additions: what M2EX and REX added to the game's files

M2EX (Medieval II) and REX (Rome) read files and lines the original games never had. TWIT
reads them the way the engines' own parsers do, says which lines the engine ignores or reads
differently from what the file says, and changes them safely: every edit is a dry run first,
then a save with a backup that `twit undo` (or the History page) takes back.

Everything here is in three places that do the same thing: the command line (`twit ex ...`), the
MCP tools (`twit_ex_*`) and the window's **Engine additions** page. `twit check` runs the
findings as the rule group `ex` (`twit check MOD --only ex`).

## Where TWIT's knowledge comes from

TWIT ships a catalogue of facts it read from the engine's parsers (the engine source at commit
8a9870b, 21 Dec 2026): every switch key, which file and game reads it, the kind of value, the words it
accepts, its range and how it treats a bad value; the order the engine reads a unit's lines in;
the unit attributes it knows. The catalogue holds no engine code or comment text. TWIT's separate list
of script events, conditions and commands does include the engine's own help texts (see
[NOTICE.md](../NOTICE.md)). When your engine is newer, read it again:

```
twit ex catalogue --engine-source C:\path\to\m2tw --save
```

That keeps the new catalogue in your TWIT folder (`%APPDATA%\TWIT`, or `TWIT_HOME`), which TWIT
then prefers to the shipped one. Pass `--engine-source` to any `ex` command to read the engine
for that run only.

## The switch files: `descr_caps_ex.txt` and `descr_ex.txt`

```
twit ex switches MOD --file descr_caps_ex.txt
twit ex switch-set MOD '{"siege_surrender": "true", "unit_replenish_rate": 5}'
twit ex switch-set MOD '{"siege_surrender": "true"}' --save
twit ex switch-new MOD descr_ex.txt --save
```

- `switches` gives, for every key, what the mod sets, what the engine uses, and why they differ:
  `yes` where only `true` counts, a word the engine doesn't take, a number it clamps, a key in the
  wrong file, a key only the other game reads, a key only a patched engine reads, a key the
  engine no longer reads. It also lists the lines the engine skips completely.
- `switch-set` finds each key's file, changes the line in place (or un-comments it, or adds it at
  the end), and refuses values the engine wouldn't read. `null` comments a key out (`--remove`
  deletes the line). `yes`, `on` and `1` become `true` (`ui_panels` takes `on` and `off` as they are).
  `--force` writes anyway.
- `switch-new` starts a file with every key the engine reads, commented out, grouped.
- Checks across files (`check --only ex`): `model_battle_source text` without
  `descr_model_battle.txt`; `default_recruitment_slots 0` with no `recruitment_slots` in
  buildings; `trade_fleet_source capability` with no `trade_fleet` capabilities;
  `resource_role_source data_only` with no `has_mine` flags.

## Unit lines (`export_descr_unit.txt`)

```
twit ex units MOD                        overview: how many units use each addition, findings
twit ex units MOD --unit "Mailed Knights"
twit ex units MOD --feature dismount_model
twit ex units-edit MOD @ops.json --save
```

Operations (a JSON list):

| Operation | Example |
|---|---|
| set a line (placed where the engine reads it) | `{"op": "set", "unit": "U", "key": "replenish_rate", "value": 10}` |
| remove a line | `{"op": "remove", "unit": "U", "key": "spacing_factor"}` |
| add or remove an attribute | `{"op": "add_attribute", "unit": "U", "attribute": "hardy_20"}` |
| crowd spacing | `{"op": "spacing", "unit": "U", "spacing_factor": 0.8, "status_spacing": [8 numbers]}` (also `fatigue_spacing` 6, `morale_spacing` 7; vanilla fills gaps) |
| dismounting (Medieval II) | `{"op": "dismount", "unit": "U", "model": "foot_model", "attack": [9, 2], "armour": [7, 4, 3], "health": 2, "morale": 9}` (marks `can_dismount` too) |
| several models | `{"op": "soldiers", "unit": "U", "skeleton": "S", "default": ["m1", "m2"], "armour": {"1": ["m3"]}}` |
| replenishment | `{"op": "replenish", "unit": "U", "rate": 10}` |

Findings include lines out of order or unknown (the engine stops reading the unit there), a
`soldiers` block mixed with a `soldier` line, models no battle model file has (from
`descr_model_battle.txt` when `model_battle_source` is `text`, otherwise the modeldb), attributes
the engine ignores and probable typos (`peasant` for `is_peasant`), spacing lists of the wrong
length, replenishment outside 0-100, and everything a dismounting unit needs (cavalry, a mount of
class horse, `can_dismount`, `horse_rework` not 0, a model the game loads). The limits 245 hit
points, 600 men and 9 officers come from the engine's release notes; TWIT didn't find them in the
source it read.

## REX senates (`descr_senate_ex.txt`)

```
twit ex senate MOD
twit ex senate-edit MOD @ops.json --save
```

Operations act on a block named by its path, a list of block heads (`[]` is the file):

| Operation | Example |
|---|---|
| set a setting | `{"op": "set", "path": ["senate roman_senate"], "key": "capital_settlement", "value": "Roma"}` |
| remove a setting | `{"op": "remove", "path": [...], "key": "K"}` |
| add a block | `{"op": "add_block", "path": ["senate roman_senate", "offices"], "head": "office Tribune", "lines": {"rank": 15}}` |
| remove a block | `{"op": "remove_block", "path": ["senate roman_senate", "offices", "office Tribune"]}` |
| add a senate | `{"op": "add_senate", "name": "greek_council", "superfactions": ["greek_cities"], "copy_of": "roman_senate"}` |

Findings: unbalanced braces; senates that serve no superfaction, or superfactions no faction
belongs to; office slots that are neither classic nor declared, ranks shared, and
`requires_tenure` that names no office of the same senate; unit rewards that aren't EDU units;
reward pool entries and tiers the engine won't take; unknown missions, mission keys and values;
unknown settlements and factions; unknown or ignored keys and bad values; and `requires_event`
conditions nothing sets.

## Event counters, pools and capabilities

```
twit ex counters MOD [--counter NAME]
twit ex pools MOD
```

`counters` lists every event counter with where it is set (campaign script `set_event_counter`,
`inc_event_counter`, `historic_event`, `generate_random_counter`; Squirrel
`game.setEventCounter`) and where it is read (`event_counter` in buildings and units,
`requires_event` in senates, `game.eventCounter`). A counter read but never set means a condition
that never comes true. Names a script builds from a prefix count as probably set. `pools` checks
`recruit_pool` lines (numbers, caps, experience) and capability words only the other game reads.

## The script API (Squirrel and Lua)

```
twit ex api-sync --engine-source C:\path\to\m2tw --save
twit ex api --game m2ex spawnArmy
twit ex api-events --game rex
twit ex script-check MOD
```

`api-sync` copies the engine's generated API files (Squirrel `api.d.nut` and Lua `eop.lua`, for
each game) into your TWIT folder. TWIT itself ships only an older `api.d.nut` for M2EX. `api` and `api-events` search them, and
`script-check` reports `::events.on("Name", ...)` with a name the engine doesn't have (the engine
throws), members of the engine's namespaces that don't exist, and Lua handlers for unknown events.
Without a sync, TWIT uses that older file for M2EX and has none for REX.

## EOP (M2TWEOP) mods

```
twit ex eop MOD --game m2ex
twit ex eop-convert MOD --game rex --mod MOD --save
twit ex eop-convert eopData/eopScripts/luaPluginScript.lua --game m2ex --out my_module.nut
```

M2EX and REX run EOP Lua plugins through their own EOP-compatible layer, so most EOP scripts work
unchanged. `ex eop` says how far: which EOP files the mod carries (launcher, DLL, `eopData`), every
call in its plugin scripts checked against the engine's `eop.lua` (`eop.call_missing` stops the
script; `eop.call_ignored` and `eop.member_ignored` do nothing on this engine; `eop.event_missing`
never fires, with a note when EOP added the event after the engine's snapshot), EOP launcher settings
that are on, and the units the mod adds from files at run time. `check` counts those EOP units as
known, so recruit and mercenary lines that name them are no longer errors.

`ex eop-convert` writes a draft Squirrel module for one engine from EOP Lua: handlers become
`::events.on(...)`, EOP calls with a Squirrel counterpart are renamed (about 120), calls into EOP-only
tables and ImGui are removed, and every place that needs a person is marked `// TWIT:`. Convert once
per engine: M2EX and REX keep separate scripts. It needs a synced `api.d.nut` (`ex api-sync`).
Nothing here is EOP code (EOP is GPLv3): only its public names and file layout.

## Script names, engine builds and limits

`twit.ex.facts` reads the engine source the way each game is built: `medieval2.vcxproj` (M2EX) and
`romans.vcxproj` (REX) say which files each game compiles, and `#ifdef RTW` / `#ifndef RTW` blocks in
the shared files are kept for one game only. From that it lists, per game, every campaign-script
event (with what it exports), condition and command (parameters, sample, battle or campaign), and
every data file the game opens. REX's Rome Remastered stub events are marked: REX accepts them but
never fires them. The text kept is the engine's one-line documentation; no code.

It also compares the builds the team runs with the newest source and keeps what each lacks:
switches, script names, unit lines and attributes, capabilities, data files, Squirrel API members
and Squirrel events.

```
twit ex facts WORD [--game m2ex|rex --kind events|conditions|commands]
twit script commands [WORD] --game rex          # the same names, as a searchable list
twit ex builds [COMMIT]                         # the compared builds; one build's missing names
twit ex build-check MOD [--build COMMIT | --game-folder GAME]
twit ex limits [WORD] [--game G]
twit ex facts-scan --engine-source C:\path\to\m2tw --save   # read a newer checkout (git for the builds)
```

`build-check` without `--build` reads the build stamp of the REX.exe or M2EX.exe in the game folder
(or the base data's), and `check` does the same in its `build` group whenever an exe sits next to the
mod. `check` also reports campaign-script commands the game doesn't have (`script.command_unknown`:
the script stops loading), monitors on REX stub events (`script.event_never_fires`), and descr_strat
armies over 20 units (`strat.army_over_classic_cap`: only the 40-unit army modes keep them) or 40
(`strat.army_over_cap`). The limits list holds only limits the source enforces; the record tables
(units, battle models, mounts, ships, engines) grow past their starting size in every compared build.

## What this does not prove

Every finding is about what the engine will read, from its source. None of it has been run in the
game. After a change, play the part it touches: a battle for units and spacing, a few campaign
turns for switches, senates and counters, and the script's first event for scripts.
