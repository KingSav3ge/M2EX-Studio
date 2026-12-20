# Squirrel (Quirrel) scripting on M2EX and REX

Both engines run `.nut` files in Quirrel, a stricter Squirrel (M2EX: Quirrel 4.41 plus a LuaJIT VM for EOP-style Lua). Branch on `::scripting.port()` (`"medieval2"`/`"romans"`).

**Trust order:** the `api.d.nut` of your build; Ian's M2EX guide (Proven = seen in a launch); Warrior_Queen's REX guide, which says it is AI-generated and uses calls the API lacks. Prove anything else with one `sq` console line.

## Where scripts live and how they load
- Root script world: `<game>\script\manifest.nut` (`return { name = "base", entry = "main", apiVersion = 1 }`) and stock `script\main.nut`, which `require`s every `script\modules\*.nut` once, **in name order**, on the first `campaignMapLoaded` or `battleTick`. A module that fails to compile logs `script: MOD FAILED [modules.<name>]`; the others still load.
- **Module** = a file in `script/modules/`. **Plugin** = its own `script/manifest.nut` (`name`, `entry`, `apiVersion`) plus `script/<entry>.nut`, run after `base`; the entry is read from that mod only (`twex script new MOD NAME --kind module|plugin`; `twex check` flags a missing entry as fatal).
- M2EX (Proven): the game-folder `script\modules` runs under **every** mod. Gate each module: a filename prefix plus `if (::game.modName() != MOD) return` per handler (or a prefix check in `main.nut`'s `loadMods`, lost when an update overwrites `main.nut`).
- Modules load too late for `pluginLoad`, `unitDbParsed`, `gameInit`, `newGameStart` (likely `newGameLoaded`): **self-start at require time**. Adding unit types (`::units.clone`, only in `unitDbParsed`) needs a build-phase plugin (where it is found: Open).
- UI: `script/ui/main.nut` (daRg HD UI), `script/ui/tools.nut` (`::uiTools` windows). Native UI can be read/repositioned, not created. M2EX dropped `::UI`; the templates' panel kit (`::dlvaUI`) replaces it.

## Lifecycle and events
`pluginLoad` → `unitDbParsed` → `gameInit` (menu) → `newGameStart`, `newGameLoaded` (a loaded save skips both; its signal is the `GameReloaded` trigger) → `campaignMapLoaded`, `turnChanged(turn)`, triggers, ticks → `exitToMenu`/`unloadCampaign` (all held references die).
- `::events.on(name, fn)`; an unknown name **throws** at registration. No per-handler `off()` (only `::events.clear()`); registering twice runs twice.
- **Trigger events** (221 M2EX, 262 REX, e.g. `FactionTurnStart`, `GeneralCaptureSettlement`, `EventCounter`; no "on" prefix) pass one payload: `e.faction`, `e.settlement`; missing fields read null. List: `twex script events WORD --game G`.
- **Engine hooks** pass their own args: `campaignTick`/`battleTick` (hot), `aiTurn`/`calculateLtgd`/`setProductionControllers` (borrowed views, dead after return), `calculateUnitValue`, `characterDied`, `factionDied`, `createSaveFile`/`loadSaveFile`, `draw` (ImGui only). `campaignMapLoaded` refires after every battle.

## State and saving
- M2EX (Proven): `::persistent.<ns>` is saved in the campaign save: no functions or nulls, object keys dropped, ≤100,000 entries per namespace; key by id; one namespace per mod.
- Event counters (`::game.eventCounter` → null if absent; `setEventCounter`) are global, saved, and fire text-script monitors; `declare_counter` counters are separate.
- **Not saved, re-apply on `campaignMapLoaded` and `GameReloaded`:** unit ownership grants, `UnitType.displayName`/stats, trait/ancillary edits, `Region.setHiddenResource`, `setText`, colours, ground move costs, building-DB edits. Saved: `Region.displayName`, `Faction.setBannerFrom`, money, counters, character/settlement state.
- Reload safety: store random rolls; run periodic work once per new turn/quarter, remembering the last done; pay through one route. Save breakers: renaming `UnitType.name` (or trait/ancillary names); a fleet on an ocean tile outside a sea region.

## Patterns
- **State machine:** one numeric state, an `if/else if` chain, each branch writes the next state once; other handlers only set flags.
- **Player choice (M2EX):** `Campaign.raiseEvent(pic, title, body, true, -1, -1, [ids])` bumps `<pic>_accepted`/`_declined`, shared per picture: one open choice per picture; snapshot counts, then poll. Templates: `::dlvaInc.ask/handle`.
- **Bridges:** major-event and `spawn_script` (emergent faction) scripts stay text and cannot read Squirrel; feed them event counters (initialise on load) or hidden resources (re-apply on load).
- **Algorithms:** `turn % n == 0 && turn > 0`; weighted pick = one roll vs cumulative thresholds; detect change against last turn's stored value.

## Quirrel gotchas
`base` reserved (even as a table key); treat `type` as reserved; no hoisting; `.indexof() != null`, never `.find`; `t.$rawdelete(k)`, never `delete`; new slots need `<-` (`::x <- {}`); unknown names fail compile: `local format = require("string").format`, `require("math").rand`. No root `::campaign`: `::Campaign.current()`, test `.isOpen`. `f.aiStats()` is a method. Log in every `catch`. `runScriptCommand(cmd, args)`: two strings, false when refused; `runConsoleCommand` returns text, never success. `UnitType.setOwnership(factionId, on)` takes the id. `Faction.hasSeaAccess` reads false in practice. Masks hold 32 factions.

## Debugging
`println`/`::game.log` → `system.log.txt`, one prefix per module; a probe run as `sq ::myp_probe()`. Console: `sq <line>`, `script_reload`. Lint: templates' `tools/quirrel_pitfalls.py`, `nut_lint.py`, `freevars.py --strict`. Throwaway save; AI-order scripts start log-only. REX guide (unverified): launch options `enable_logging verbose_script_logging`.

## Performance
Throttle tick hooks (`if (++t.n % 30 != 0) return`). `stratMap.findSettlement` walks regions: cache, drop the cache on `unloadCampaign`. Keep major-event scripts cheap.

## Examples (template conventions: prefix, gate, logged catch)
```squirrel
local P = "[MYP] ", MOD = "my_mod", NS = "mypCore"
local function log(m) { try { println(P + m) } catch (e) {} }
local function root() {
    if (!(NS in ::persistent)) ::persistent[NS] <- {}
    local s = ::persistent[NS]
    foreach (k, v in { lastTurn = -1, stage = 0 }) if (!(k in s)) s[k] <- v
    return s
}
local function step() {
    if (::game.modName() != MOD) return
    local c = ::Campaign.current()
    if (c == null || !c.isOpen) return
    local s = root()
    if (c.turnNumber <= s.lastTurn) return      // once per turn, reload-safe
    s.lastTurn = c.turnNumber
    if (s.stage == 0) { ::game.showHistoricEvent("myp_intro", "A stranger", "..."); s.stage = 1 }
    else if (s.stage == 1 && ::game.eventCounter("myp_town_taken") == 1) s.stage = 2
}
try { step() } catch (e) { log("first step: " + e) }   // self-start
::events.on("turnChanged", function(...) { try { step() } catch (e) { log("step: " + e) } })
```
```squirrel
// Re-apply an unsaved edit on every map open and save load
local function apply() {
    local r = ::stratMap.findRegion("Normandy")
    if (r != null) r.setHiddenResource("myp_flag", true)
}
::events.on("campaignMapLoaded", function(...) { try { apply() } catch (e) { log("apply: " + e) } })
::events.on("GameReloaded", function(e) { try { apply() } catch (x) { log("apply: " + x) } })
// In a handler: feed a text monitor/major event testing  I_EventCounter myp_spies > 5
local n = ::game.eventCounter("myp_spies")
::game.setEventCounter("myp_spies", (n == null ? 0 : n) + 1)
```

## Disagreements and unverified points
- **Mod-folder scripts:** TWEX (citing the engine's scripting README) says `mods/<mod>/script/modules/*.nut` loads via the mod overlay; Ian calls the mod scope Open and installs to the game folder; the REX guide says the mod's `script` folder loads. Test with a module that only logs.
- **Campaign object:** REX guide uses `::campaign`; Ian found it does not exist on M2EX. The shipped `api.d.nut` declares neither `::Campaign.current()` nor `::persistent`, though both are used in tested templates.
- **`persistent` across saves:** M2EX: saved (Proven). REX guide: script-reload only. On REX keep must-survive flags in event counters until tested.
- **Choice events on REX:** the API marks `raiseEvent`'s `isChoice`, `x`, `y`, `factionIds` "Medieval II only"; the REX guide uses them on REX.
- REX guide calls not in the API file: `Settlement.provokeRebellion`, `Building.destroy`, `Settlement.region` (use `::stratMap.region(s.regionId)`), `::game.settlement(i)` (use `Campaign.settlement(i)`), bare `rand()`, handler removal; it tests event counters with `I_CompareCounter` where the API names `I_EventCounter`. `EventCounter` payload field names (`name`/`value`) are unverified.
- `Campaign.factionByName`: Open in Ian's guide; his notes and the patch review say it works. One `sq` test settles it.

## Sources and credit
Adapted and summarised from: KingSav3ge/M2EX-Script-Templates ("M2EX Squirrel scripting guide.md", M2EX-NOTES.md, docs/, tools/), T!DEMARCH Studios / Ian Cameron, MIT; rex-squirrel-guide by Warrior_Queen (unlimited-fun-ship-it), after Eduardo Sousa and Komissar, CC BY-NC-SA 4.0 + source availability; squirrel-api-documentation api.d.nut (engine-generated; same licence); TWEX `script/plugin.py`. Examples rewritten in the templates' style.
