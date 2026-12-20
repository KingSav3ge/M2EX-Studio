# Squirrel API map (api.d.nut)

`api.d.nut` is written by the engine from its own bindings (`M2EX.exe --generate-script-docs`, `REX.exe -generate-script-docs`). It is valid Quirrel with empty bodies for editors; the game never loads it. Each engine generates its own, and each build can differ.

## Look things up with TWEX, not by reading the file
| Question | CLI | MCP |
|---|---|---|
| Summary, class names | `twex script api` | `twex_script_api {}` |
| A word in names or docs | `twex script api WORD [--kind function\|property\|enum] [--limit N]` | `twex_script_api {query}` |
| One class | `twex script api --class Faction` (root tables without `::`: `game`, `stratMap`, `buildings`, `units`, `vnv`, `events`, `scripting`; enums as `Enum.DiplomaticRelation`) | `{owner}` |
| Leave out Medieval II-only members | `--game rex` | `{game: "rex"}` |
| Another build's file | `--api-file PATH`, or `--api-file m2ex\|rex --engine-source DIR` (reads `docs/scripting/generated/m2\|rtw/api.d.nut`) | `{api_file, engine_source}` |
| What two files differ in | `twex script api-diff m2ex rex --engine-source DIR` | `twex_script_api_diff` |
| Event / condition names, payload fields | `twex script events\|conditions WORD --game G` | `twex_script_vocab` |
| M2-only members used in a REX mod | `twex script check MOD` | `twex_script_check` |

Each hit gives type, read-only/read-write, params, return, doc, line, and `m2ex_only`.

**Caveats.** The shipped file (Warrior_Queen's copy, unchanged in TWEX) declares the 221 M2EX trigger events exactly, so it is the Medieval II generation: `--game rex` only hides members marked "Medieval II only"; for REX truth, use REX's own file. TWEX counts 107 classes/tables, 42 enums, 951 functions, 1,498 properties, 157 M2-only members; Ian's guide quotes a 2026-10-31 file with 86 classes and about 2,160 members, so the copies differ. Event names are comments in `::events`, which `script api` does not index: use `script events`. The file does not declare `::Campaign.current()` or `::persistent`, which tested M2EX templates use.

## Object model
Objects are generation-counted handles: a dead one reads `valid == false` and every other member null, never an error. Check `.valid`. Factions and regions are addressed by id; `index` is the slot.

## Roots
| Root | For |
|---|---|
| `::Campaign.current()` | The campaign singleton (test `isOpen`). Factions, calendar, diplomacy, settlements, events, crusade/jihad, cardinals. |
| `::game` | Counters, script/console bridge, text, log, mod name/path, factions by slot, religions/cultures/climates, save/load. |
| `::stratMap` | Regions, settlements by name, tiles, paths, camera. |
| `::units`, `::buildings`, `::vnv` | EDU unit types; live EDB (edits hit every settlement, not saved); trait/ancillary records (shared by all holders). |
| `::events` | `on(name, handler)`, `clear()`. |
| `::scripting` | `apiVersion()`, `engineVersion()`, `port()`. |
| `::rebels`, `::campaignDb`, `::difficulty`, `::mapText`, `::mapImages`, `::mounts`, `::fbx`, `::sound`, `::ui` | Rebel data, campaign rules DB, map overlays, models, sound, reading native UI. |
| `Battle.current()` | The running battle or null. |

## Most useful members (checked against the shipped file)
**Campaign:** `isOpen`, `turnNumber` (ro), `year` (rw: moves the date, not the turn), `season` (0 winter … 3 autumn), `startYear`, `timescale` (M2; 0 in Rome), `factionCount`, `factionIdLimit` (≠ count), `currentFaction`, `settlementCount`; `factionByOrder(i)` (walk every faction), `factionById(id)`, `factionByName(name)`, `settlement(i)`, `settlementByName(name)`, `isPlayerFaction(id)`, `diplomacyWith(aId, bId)`, `checkStance(rel, a, b)`, `setStance(rel, a, b)` (Factions; `rel` = `::Enum.DiplomaticRelation.war` etc.; `trade` toggles), `findCharacterByLabel(label)`, `raiseEvent(name, title, body, isChoice, x, y, factionIds)` (last four M2 only).

**::game:** `eventCounter(name)` (null ≠ 0), `setEventCounter(name, v)` (fires monitors), `runScriptCommand(cmd, args)` → bool, `runConsoleCommand(cmd, args)` → text, `evaluateCondition(line)`, `localFactionId()`, `faction(i)`/`factionCount()`, `modName()`, `modPath()`, `log(msg)`, `text(key)`, `setText(key, v)` (existing keys only, not saved), `showHistoricEvent(pic, title, body)`, `reloadScripts()`, `setAncillaryLimit(n)`, `setIgnoreRecruitmentOwnership(b)`, `save(path)`, `load(path)`.

**Faction:** `id`, `name`, `displayName` (rw), `money` (rw, unbooked), `kingsPurse` (M2), `isPlayerControlled` (int), `status` (M2: 0 alive … 4 dead until emerged), `religionId` (M2), `aiLabel` (M2), `capital`, `leader`, `heir`, `settlementCount`/`settlement(i)`, `characterCount`/`character(i)` (on map), `characterRecordCount`/`characterRecord(i)`, `armyCount`/`army(i)`, `setLeader(record, replaceExisting)`, `spawnArmy(...)` (15 args, see `twex script api spawnArmy`), `createCharacter(type, age, name, lastName, subFaction, portrait, x, y)`, `isNeighbourFaction(other)`, `setMilitaryAccess(target, on)`, `setStandingTowards(target, f)` (M2), `setBannerFrom(name)` (M2, saved), `aiStats()`, `economyAt(turnsAgo)`.

**Settlement:** `name` (descr_strat label; renaming breaks lookups), `owner` (rw: real capture), `regionId`, `tileX`/`tileY`, `level`, `population`, `governor`, `army` (garrison), `turnsOwned`, `hasPort`, `isCastle` (M2); `changeOwner(f, convertGarrison)`, `createBuilding(levelName)`, `destroyBuilding(chain, refund)`, `buildingOfChain(chain)`, `hasBuildingLevel(level, exact)`, `createGarrisonArmy()`, `upgrade()`, `religion(id)`, `setReligion(id, share)` (M2), `recruitPool(i)`/`setRecruitPool(unitIdx, n)` (M2), `queueRecruitmentOption(i)`.

**Region:** `id`, `name`, `displayName` (rw, saved), `faction` (rw: real capture), `settlement`, `isSea`, `seaConnectedCount`; `setHiddenResource(name, on)` (not saved), `hasHiddenResource(name)`, `religionHistory(id, turnsAgo)` (M2). **::stratMap:** `region(id)`, `regionCount()`, `findRegion(name)`, `findSettlement(name)` (walks regions), `tile(x, y)` (`.regionId`, `.settlement`).

**Character** (on map): `x`, `y` (ro), `record`, `army`, `faction`; `moveTo(x, y)` (order only), `relocate(x, y)`, `kill()`, `switchFaction(f, keepArmy, keepBodyguard)`, `isGeneral()`. **CharacterRecord** (lasting, incl. dead): `shortName`, `lastName`, `displayName` (ro), `age`, `label` (M2), `isAlive` (flag only), `character`, `faction`; `addTrait(name, level)`, `removeTrait(name)`, `addTraitPoints(name, pts)`, `traitLevel(name)`, `addAncillary(name)`, `children()`, `birthChild(...)`, `marryWife(name, age)`, `setAsHeir(b)`.

**Army / Unit:** `Army.createUnit(type, exp, armour, weapon, soldiers)`, `unitCount`/`unit(i)`, `moveTo(x, y, forceMerge)`, `isNavy`; `Unit.type`, `soldiers` (≤0 kills), `experience`, `kill()`. **UnitType:** `name` (save key: never rename), `displayName`, `recruitCost`, `soldierCount`, `setOwnership(factionId, on)`, `hasOwnership(factionId)`. **::units:** `get(name)`, `indexOf(name)`, `at(i)`, `count()`, `clone(baseIdx, key)`/`createFromFile(path, key)` (in `unitDbParsed` only).

**AI hooks:** `aiTurn` gives `FactionAi` (`ltgd` → `FactionLtgd.policy` 0 intense war … 4 survive, `attitudeTowards(id)`); `setProductionControllers` gives `FactionProductionAi.setBuildBias(cap, v)`, `setRecruitBias(cat, v)`.

## Proposed, not in any build
Ian's engine patches of 2026-12-17 (against Pannoniae/m2tw branch 2022 @6a1da7930d54) have not been compiled, tested or pushed. Never use these in a mod until a build has them (`twex script api abdicate` with that build's file):
- `Faction.abdicate()` — living leader steps down for a valid heir (also fixes `setLeader` flags).
- `Faction.annexVassal(vassal)` — absorbs a vassal via the engine's handover; treasury not moved; eligibility left to the script.
- `Faction.startCivilWar(rival, claimant, townLoyaltyBelow, generalLoyaltyBelow)` — rival must be a dormant faction.
- `Campaign.setPlayerFaction(faction)` — script form of the console `control` command; single player, own turn (M2 only).
- `descr_caps_ex.txt` switches, off when absent: `outside_family_succession`, `keep_descr_strat_surnames`, `ai_disband_when_broke`. Faction-specific unit names `{<dictionary>_name_<faction>}` in `export_units.txt` (unitnames patch).

## Sources and credit
Adapted and summarised from api.d.nut in squirrel-api-documentation by Warrior_Queen (unlimited-fun-ship-it; file generated by the REX/M2EX engine), CC BY-NC-SA 4.0 + source availability; "M2EX Squirrel scripting guide.md" in KingSav3ge/M2EX-Script-Templates (T!DEMARCH Studios / Ian Cameron, MIT); the README of Ian's M2EX engine patches (2026-12-17); TWEX `script/api.py` and `mcp/server.py`.
