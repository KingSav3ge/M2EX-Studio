# Walkthrough: from an empty folder to a checked campaign, and repairing a mod

Every step here was run with twex 0.3.0 on copies (see [FIELD_NOTES.md](FIELD_NOTES.md) for what
came out). `GAME` stands for the game folder: the Rome folder with `REX.exe`, or the Medieval II
folder with `M2EX.exe`. Commands print JSON; put `--text` first for a summary.

## 1. A REX mod from nothing

A REX mod is a folder beside `REX.exe`, started with `REX.exe -mod:<name>`.

```
twex new mod GAME gaul_rising --game rex --base-data GAME --from-campaign imperial_campaign --script gaul_rising
```

That is a dry run: it lists `gaul_rising.bat`, `README.txt`, the campaign's `descr_strat.txt`
copied from the game and `script/modules/gaul_rising.nut`. Add `--save` to create them.
`--from-campaign` needs the campaign loose in the base folder (not only inside the game's
archives). A mod holds only the files it changes, so nothing else is copied.

```
twex check gaul_rising --base-data GAME
twex --text campaign gaul_rising --base-data GAME
```

Change the start. `twex strat ops` lists the operations with an example of each.

```
twex strat edit gaul_rising --base-data GAME '[
  {"op": "faction_field", "faction": "gauls", "key": "denari", "value": 12000},
  {"op": "set_value", "key": "start_date", "value": "-280 summer"}]'
```

Read the plan, run it again with `--save`. Two lines of the file change and nothing else does.
An operation that can't be done (a region with no settlement, a faction that isn't there) stops
the whole edit, and so does a result that would no longer read cleanly.

Compare the balance before and after:

```
twex sim batch gaul_rising --base-data GAME --turns 60 --runs 50
```

The simulator needs `map_regions.tga` and `descr_regions.txt` from the mod or the base data to
know which regions touch; `--adjacency complete` runs without them, with every region touching
every other, which is only good for a rough look.

## 2. An M2EX mod from nothing

An M2EX mod sits in the game's `mods` folder and is started through its `.cfg` file.

```
twex new mod GAME/mods northern_crown --game m2ex --base-data GAME --from-campaign imperial_campaign --script crown --script-kind plugin --save
twex strat edit GAME/mods/northern_crown --base-data GAME '[
  {"op": "faction_field", "faction": "england", "key": "denari", "value": 15000},
  {"op": "relation", "faction": "england", "target": "scotland", "kind": "at_war_with"}]' --save
```

`--script-kind plugin` gives the mod its own `script/manifest.nut` and entry file; the default,
`module`, is one file under `script/modules` that the base game's script loads.

An old text campaign script becomes a Squirrel module with Warrior_Queen's converter:

```
twex script convert campaign_script.txt --game m2ex --mod GAME/mods/northern_crown --save
twex script check GAME/mods/northern_crown
```

The conversion report says what it mapped; read it, because what the converter can't map it
lists instead of dropping.

## 3. Triage and repair

```
twex copy broken_mod work_copy                 # never repair the only copy
twex triage work_copy --base-data GAME
```

Triage gives the findings worst first, the game's last log and crash report if the mod is in a
game folder (or `--log` names one), and `do_first`. Then:

```
twex fix work_copy all --base-data GAME        # what the automatic fixes would write
twex fix work_copy all --base-data GAME --save
twex --text check work_copy --base-data GAME   # what is left needs a person
twex history work_copy
twex undo work_copy <entry>                    # if the fix was not what you wanted
```

Three fixes exist so far: missing unit names, missing campaign lists, strings files that aren't
UTF-16. A fix adds what is missing and never guesses: a faction the campaign names that no file
defines stays a finding for a person to settle.

## 4. Engine work

```
twex engine doctor                              # can this machine build
twex engine source SOURCE                       # is the checkout complete; shared-data rules
twex engine plan SOURCE --game rex --config Release --package --first-time
twex engine status GAME                         # which build is installed (commit from the exe)
twex engine install SOURCE/release_rtw GAME     # a dry run; --save writes, undo puts the old build back
twex script api-diff m2ex rex --engine-source SOURCE     # what one port's API has that the other lacks
twex script api-diff shipped m2ex --engine-source SOURCE # how far twex's API file is behind
```

`plan` runs nothing; the engines build on Windows with MSVC, and on Linux the M2TW Build Tool
drives a Windows VM for it.

## The same from an assistant

Every command above is an MCP tool of the same name with `twex_` in front (`twex_check`,
`twex_strat_edit`, ...). Tools that write take `save`; without it they return the plan.
