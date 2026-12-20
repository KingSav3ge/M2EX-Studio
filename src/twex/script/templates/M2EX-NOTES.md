# M2EX scripting notes

What I've learned writing scripts for M2EX. If I've got something wrong, tell me and I'll fix it.

## 1. How modules load

- The root script world is `<game>\script\manifest.nut` (plugin `base`, entry `main.nut`), in the **game
  root**, not the mod folder. So everything in `<game>\script\modules\` runs under **every** mod. So
  each module should gate itself (`::game.modName() == "<mod folder>"`, or a check for a mod-only faction).
- Stock `main.nut` calls `require()` on every `script/modules/*.nut`, once, on the first `campaignMapLoaded`
  or `battleTick`, in name order. A module that fails to compile logs `script: MOD FAILED [modules.x]`
  and the rest still load. I use the order on purpose: `00_panel_kit` and
  `01_event_engine` sort first because other modules use them.
- Consequence: modules miss build-phase hooks (`pluginLoad`, `gameDbsRead`, `unitDbParsed`,
  `newGameStart`...). A module must **self-start at require time**: read state, then register handlers.
  Otherwise it loads but never runs. Unit cloning (`::units.clone`) is only allowed in
  `unitDbParsed`, so script cannot add unit types.
- `campaignMapLoaded` fires again after every battle; guard one-time work.
- Console: `sq <one line>` runs Squirrel in the live VM. Each of my modules exposes `sq ::<name>_probe()`
  and logs with its own prefix (`[INC]`, `[REIGN]`...) to `system.log`.

## 2. Language pitfalls

| Pitfall | What happened | Do this |
| --- | --- | --- |
| `base` is reserved | Whole module fails to compile. That includes a **table key** `base = ...`, which simple checkers miss. | Never use `base` as identifier, parameter or key. `tools/quirrel_pitfalls.py` checks it. |
| No hoisting | Calling a local function above its definition fails. | Define helpers first. |
| No `.find` | Quirrel strings/arrays have `.indexof()`. `.find()` throws, and inside a `try` it fails silently. | `s.indexof(x) != null`. |
| `delete` refused | `delete t[k]` stopped a module from compiling. | `t.$rawdelete(k)`. New slots with `<-`. |
| No root `::campaign` | Code reading `::campaign.x` silently gets nothing. | `::Campaign.current()` (check `.isOpen`). |
| `UnitType.name` is the save key | Renaming it made saves fail to load. | Write `UnitType.displayName`. |
| `Faction.hasSeaAccess` | Always reads false. | Check `hasPort` on the settlements and `seaConnectedCount` on their regions. |
| `runScriptCommand` with one string | `::game.runScriptCommand("set_religion x catholic")` always threw. | Two strings: `::game.runScriptCommand("set_religion", "x catholic")`. |
| `rename_faction` without a comma | The script command wants `rename_faction <faction>, "Name"`. | `::game.runScriptCommand("rename_faction", fn + ", \"" + text + "\"")`, or write `Faction.displayName`, which is writable. |
| Trusting `runScriptCommand` not to throw | A refused command returns `false` instead of throwing, so a `try` alone counts it as done. | Compare the result with `false`. |
| `change_population_religion` order | It takes settlement, faith to take **from**, percent, faith to give **to**. The other way round converts the wrong people. | `lit.name + " pagan " + pct + " catholic"`. |
| `UnitType.setOwnership` | Documented with a faction **id**. Passing a Faction object raised no error. | Pass the id, then read it back with `hasOwnership`. |
| `Settlement.recruitmentOptions` fills the log | Reading it makes the engine log "unit ownership does not allow this" for every banked unit the owner may not field. | Go through `recruitPool(i)` and test `UnitType.hasOwnership` first. |
| `format` is not a root name | The stock scripts load it from the string library; a bare `format(...)` is an unknown name. Treat `rand`, `min` and `max` the same way. A test outside the game that supplies its own `format` hides the fault. | `local format = require("string").format` at the top of the file. `tools/freevars.py` finds such names (`--strict` is stricter). |
| `f.aiStats` is a method | Reading it as a field gives a function. | `f.aiStats()`. |

## 3. State and saving

- `::persistent.<namespace>` is saved inside the campaign save. No functions, no nulls, references
  used as keys are dropped, max 100,000 entries per namespace.
- My pattern: `root()` returns `::persistent.<ns>`, falls back to a `::<ns>Volatile` table if
  persistent is unavailable, and fills missing default keys every call (old saves upgrade themselves).
- Runtime database edits are **not saved**: unit ownership grants, `displayName`, ancillary renames,
  hidden resources, colours. Re-apply them on `campaignMapLoaded` (and `GameReloaded`) from persistent.
- Event counters (`::game.eventCounter`, `::game.setEventCounter`) are global, one value per name, saved,
  and fire campaign-script monitors. `declare_counter` counters live in the campaign script and are not
  the same namespace.
- Reload safety: anything random that matters is rolled once and stored (a receipt / a saved roll),
  so reloading cannot re-roll it. Quarter steps run once per new quarter (`year*4+season`), not per
  `turnChanged`, so re-ending a turn after a reload never repeats them.

## 4. Reaching the game

- Factions: `::game.factionCount()` + `::game.faction(i)`, or `Campaign.factionByOrder(i)` (turn order).
  Ids are a fixed space; the count shrinks as factions die. `factionByName` on `Campaign.current()` is
  the one to use; `::campaign` does not exist.
- Map: `::stratMap.regionCount()`, `region(i)`, `tile(x,y)` (`.regionId`, `.settlement`), `findRegion(name)`.
- Calendar: `Campaign.year`, `Campaign.season`.
- Messages: `::game.showHistoricEvent(picture, title, body)`; `Campaign.raiseEvent(pic, title, body,
  isChoice, x, y, factionIds)` raises a choice event whose answer bumps `<pic>_accepted` / `<pic>_declined`
  event counters. Those counters are shared by picture, so keep **one** player choice open at a time.
- Campaign-script bridge: `::game.runScriptCommand(cmd, args)` runs one descr_campaign_script command (no
  if/while/monitor); `::game.runConsoleCommand(verb, args)`.
- AI: hooks `aiTurn`, `calculateLtgd` (long-term goals: `attitudeTowards(id)`), `setProductionControllers`
  (`setRecruitBias`, `setBuildBias`). `set_ai_personality` only reached faction ids 0-30 in testing;
  `Faction.aiLabel` switches a faction's entry in descr_campaign_ai_db and gets past that.
- Masks like `neighbourFactionMask` hold 32 bits; use per-id calls (`isNeighbourFaction(id)`) past id 31.
- API spelling fallback: My scripts often try several spellings in a row
  (`try { a() } catch(e) { try { b() } ... }`) and remember the one that worked (see `API.own` in
  technology_spread). Some fallbacks (`::campaign.*`) are dead; they are harmless but can be removed.

### Confirm a console command before counting it

`::game.runConsoleCommand(verb, args)` returns the console's **text**, or an empty string. It never returns true or false,
so `!= false` is always true and a refused command looks like a success. `::game.runScriptCommand` does return a
boolean. So let the caller say how to see the result in the game state, log the text, and report success only then:

```squirrel
local function console(verb, rest, confirm = null) {
    local ran = false
    try {
        local said = ::game.runConsoleCommand(verb, rest); ran = true
        if (said != null && said != "") log(verb + " " + rest + ": " + said)
    } catch (e) {}
    if (ran && (confirm == null || confirm())) return true
    try { ran = ::game.runScriptCommand("console_command", verb + " " + rest) == true } catch (e) { ran = false }
    if (ran && (confirm == null || confirm())) return true
    log(verb + " " + rest + " did not take effect")
    return false
}

// the war exists, the town changed hands
console("diplomatic_stance", fname(a) + " " + fname(b) + " war", @() atWar(a, b))
```

Do not do this for money: if the treasury updates late, the second route pays again. Write `f.money = f.money + n` once.
A `Settlement` has `tileX`/`tileY`; `x`/`y` belong to characters, forts and ports.

- Without a `confirm`, success only means that the command ran.
- `confirm` has to read something that changes at once. If the change shows up later, the second path repeats the
  command, which matters for money and new units.
- Used in `faith_leaders_and_holy_wars`, `faith_yearly_practices`, `culture_mechanics` and `military_orders_events`.

## 5. UI

- M2EX removed the old immediate-mode `::UI`. I re-created the part I need as
  `::dlvaUI` (modules/00_panel_kit.nut) and draw it on the daRg overlay through `::uiTools`
  (ui/panel_kit_renderer.nut). The stock `ui/tools.nut` loads registered tools.
- In the classic UI the daRg scene only runs while something holds it: `hud.keepScene(true)` in
  ui/main.nut (docs/ui_main_patch.md).
- Native UI cannot be created by script, only read and repositioned.

## 6. Data-file switches you may need

- `data/descr_ex.txt`: `max_factions N`, `client_status_enable true` (starting vassals).
- `data/descr_caps_ex.txt`: `sprite_format xml` (otherwise every .sd.xml sprite sheet is ignored) and
  `enable_file_toggles true` (otherwise Extended Options, incl. the HD interface, stay locked).
- One army per settlement tile; extra stacks sit on top and log a warning.
- EDCT is parsed before EDAN: traits must not name ancillaries; use `HasAncType`.
- The engine looks up a trait named `immortality` at births and marriages.
- M2EX falls back to vanilla packs for missing files, not Kingdoms.
