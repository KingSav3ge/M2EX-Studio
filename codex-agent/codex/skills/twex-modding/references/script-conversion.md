# Converting classic campaign scripts to Squirrel

## What the tools do
- **Total War Script Converter** (Warrior_Queen; Python reference plus native CLI/GUI): parses classic `campaign_script.txt` into one IR and emits text, Squirrel or Lua by **profile**. Sources: `rtw-text`, `rex-text`, `rr-text`, `m2tw-text`. Targets: those, `rex-squirrel` (implemented), `m2ex-squirrel` (partial), `lua` (partial). Structure is kept; every engine call goes through one shim table, `campaign_script_compat.nut` (`local CS = import(...)`), and anything unmapped is kept as `CS.condition(...)`/`CS.command(...)` and listed in the report, never dropped. It calls itself an early AI-generated prototype; its output is never run through a Squirrel interpreter.
- **TWEX** carries that converter unchanged. `twex script profiles`; `twex script convert SRC --game m2ex|rex` (defaults: `m2tw-text`→`m2ex-squirrel`, `rtw-text`→`rex-squirrel`; or `--from/--to`), `--edb`/`--resources` for Rome Remastered hidden resources, `--optimize`. Output: returned as text, `--out FILE`, or `--mod MOD [--save]`, which plans `script/modules/<stem>.nut` plus `script/campaign_script_compat.nut`. MCP: `twex_script_convert` (`src`, `from`, `to`, `game`, `out`, `mod`, `save`). Read `report.unsupported` and `unmapped_count`.

## What converts cleanly (structurally)
`monitor_event` → `CS.onEvent`, `monitor_conditions` → `CS.onConditions`; `if`/`if_not`/`while`/`while_not`; counters; `include_script` (inlined); `return`, `break`; mapped conditions (`I_CompareCounter`, `FactionType`, `Trait`, `I_IsPlayerTurn`, `I_Treasury`, `I_SettlementOwner`, `SettlementBuildingExists`, event-counter tests); mapped commands (`console_command`, `historic_event`, `set_faction_standing`, `kill_character`, `set_event_counter`, `give_trait`).

## What needs hand work
- **The shim does nothing by itself.** `onEvent`, `onConditions`, conditions, `forEach`, standing, traits and kills only log until a host handler is set. Its counters are a private table: not the engine's event counters and not saved.
- **Likely compile/run faults (read from the code, not tried in the engine):** two or more conditions are joined with `and`/`or`, not `&&`/`||`; braced blocks (`spawn_army {...}`) become `{ "line", ... }` tables without keys; `import()` is not how M2EX loads files (`require`); the shim makes new slots with `=` instead of `<-` and reads handler slots it never declares, which Squirrel rejects; `CS.unsupportedCommand` is emitted but not defined; the console path calls EOP's `M2TWEOP.callConsole`, not `::game.runConsoleCommand(verb, args)`.
- **`terminate_monitor` becomes a plain `return`**: the handler keeps firing every time, and the report does not flag it (tested). Use a saved done-flag.
- Every `CS.condition`/`CS.command` line in the report; `for_each` (host iteration); `holding_while` (runs to completion, 1,000,000 cap); `goto`/`set_label` (shims only); M2 `spawn_army ... end` form (the `end` line is reported as a command).
- By hand: `message_prompt`+`ScriptPromptCallback` → `raiseEvent(..., isChoice)` + counters (M2EX); `store_counter` → `::persistent` by id; `monitor_conditions` → throttled `campaignTick`.
- Major-event and `spawn_script` files are not converted: they stay text and are fed through event counters or hidden resources.
- The planned module has no mod gate and does not self-start.

## Recommended route
1. Run `twex script convert SRC --game G` (no save); use the output and report as a **work list**, not a module to ship.
2. Keep the text `campaign_script.txt` running; move one monitor at a time into an idiomatic module (see `squirrel-scripting.md`): gate, self-start, `::events.on`, real API calls (`twex script api WORD`), event counters for anything the text script still reads.
3. Delete the moved monitor from the text script in the same change, so nothing fires twice.

## Review checklist
- [ ] `unmapped_count` is 0, or every listed line has a hand-written replacement.
- [ ] No `and`/`or`/`not` keywords; no keyless `{ "..." }` tables; no `import(`.
- [ ] Every event name passes `twex script events NAME --game G` (an unknown name throws at load); M2EX-only events avoided in REX (`twex script compare`).
- [ ] Engine counters via `::game.eventCounter`/`setEventCounter`; persistent state in `::persistent`; null-safe reads.
- [ ] Each `terminate_monitor` is now a saved done-flag.
- [ ] Module gated on `::game.modName()`, self-starting, catches logged.
- [ ] Lint (`quirrel_pitfalls.py`, `nut_lint.py`, `freevars.py --strict`), `twex script check MOD`, then a throwaway campaign: no `MOD FAILED` in `system.log.txt`, save, reload, end turn.

## Sources and credit
Adapted and summarised from totalwar-script-converter (README, docs/architecture.md, profiles/, `campaign_script_compat.nut`, `totalwar_script_converter.py`) by Warrior_Queen (unlimited-fun-ship-it), CC BY-NC-SA 4.0 + source availability; TWEX `script/convert.py` and `actions.py`; conventions from KingSav3ge/M2EX-Script-Templates (T!DEMARCH Studios / Ian Cameron, MIT).
