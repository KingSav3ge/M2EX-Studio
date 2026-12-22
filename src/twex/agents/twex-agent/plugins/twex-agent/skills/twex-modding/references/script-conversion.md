# Converting classic campaign scripts to Squirrel

## The two writers
- **TWEX's writer (the default for Squirrel targets, `twex.script.s2s`).** Reads the script with the
  Total War Script Converter's parser and writes Squirrel for the engine's real API. One file per
  engine (`--game m2ex` or `--game rex`; never one file for both), with its small runtime inside, so
  there is no compat table to ship. Compiled and run, in tests, with the Quirrel version the engine
  vendors (4.41.0) and a stand-in for `::game`/`::events`; not yet run in the game itself.
- **The converter's own Squirrel (`--writer original`).** Warrior_Queen's portable sketch through
  `campaign_script_compat.nut`. Neither engine can load it: `import()` (the engines use `require`),
  conditions joined with `and` (Quirrel needs `&&`), `M2TWEOP.callConsole` (EOP's, not the engines'),
  and event registration that only logs. Keep it for comparing, not for shipping. Text targets
  (`rr-text` → `rex-text` and the rest) still use the converter itself.

`twex script convert SRC --game m2ex|rex [--from m2tw-text|rtw-text|rex-text|rr-text] [--edb EDB
--resources descr_sm_resources.txt] [--out FILE | --mod MOD --save]`. MCP: `twex_script_convert`
(`src`, `game`, `from`, `to`, `edb`, `resources`, `out`, `mod`, `writer`, `save`). Into a mod it plans
`script/<game>/<stem>.nut` when the mod has the templates' loader (`script/modules/00_compat.nut`),
else `script/modules/<stem>.nut`.

## How each part is written (and why)
| Text script | Squirrel | Why |
|---|---|---|
| `monitor_event E conds` | `S.monitor(id, "E", function(e) { if (!(conds)) return ... })` → `::events.on` | `::events.on` throws on an unknown name, so only events the game has are written; others are left out and reported. |
| `monitor_conditions` | the same on `campaignTick` | |
| `terminate_monitor` | `S.end(id); return`, saved in `::persistent` | the monitor stays ended after a reload |
| top-level body | a generator resumed each `campaignTick`; each top-level step saved | a `while` waits a tick per pass instead of freezing; a loaded save doesn't repeat finished steps |
| condition that needs no trigger (`I_TurnNumber`, `RandomPercent` ...) | `::game.evaluateCondition(line)` | the engine's own parser and condition |
| condition that reads the event (`FactionType`, `Trait`, `SettlementName`, `IsFactionLeader`, `HasAncillary`, `Treasury`, `HasHiddenResource` ...) | Squirrel on the payload (`e.faction.name` ...) | a Squirrel handler has **no event trigger in scope**, so `evaluateCondition` answers these without one (nearly always false) |
| other trigger conditions | `S.condT(e, line)`, reported as **error** `needs_trigger` | needs a Squirrel form in `s2s._native`, or the engine change below |
| `declare_counter`, `set_counter`, `inc_counter`, `set`, `counter_operation`, `I_CompareCounter` | kept in `::persistent.<namespace>` | the engine's counter commands assert without a running text script |
| event counters | `::game.eventCounter` / `setEventCounter` | saved by the game, shared with any text script |
| `console_command verb args` | `::game.runConsoleCommand(verb, args)` | |
| other commands | `::game.runScriptCommand(cmd, args)` (`spawn_army ... end` passed as one command) | the engine's own parser; a refusal is logged once |
| `local` as a command's settlement or faction | the event's (or loop's) name, filled in when run | Squirrel has no trigger for `local` to mean |
| `for_each faction` / `settlement` / `character` (`in world`, `in faction X`) | `foreach` over the game's lists, with a scope table as `e` | |
| `if`/`else`/`if_not`/`while`/`holding_while`, `( )` groups (RR), `&&`/`||`/`!` | the same in Squirrel | M2's own condition sets read `and` only; an `or` from an M2 script is flagged |
| `wait`, `campaign_wait` | one tick (`yield`) | the script API has no clock; reported |
| `goto`/`set_label`, script timers | left out, reported as errors | |

## Reading the report
`report.findings`: `line`, `severity` (`error` = won't work as written, `warning` = works differently,
`info`), `code`, `text`, `why`. Counts in `errors`/`warnings`. Work the errors first, by code:
`needs_trigger`, `event_unknown`, `condition_unknown`, `command_unknown`, `for_each_unknown`, `goto`,
`timer`. Then the warnings (`local_target`, `wait`, `while_in_monitor`, `rr_hasresource`,
`event_never_fires`, `condition_stub`, `command_stub`, `spawn_army`).

## Before it ships
- [ ] Remove the text script from the mod (or both run, and every reward fires twice).
- [ ] `errors` is 0, or each listed line has a hand-written replacement.
- [ ] `twex script lint FILE` and `twex script check MOD`.
- [ ] In game: a throwaway campaign; the `[<namespace>]` log lines; a save, a reload, an end turn.

## The engine change that closes the gap
In builds up to now, `::game.evaluateCondition` and `runScriptCommand` run with no event trigger
inside a Squirrel handler. The engine branch `squirrel-trigger-scope` (local, in John's dev clone; not
in any release yet) puts the handler's event in scope and adds `::game.evaluateConditionAt(line,
settlement)`, `evaluateConditionFor(line, character)`, `runScriptCommandAt(cmd, args, settlement)` and
`runScriptCommandFor(cmd, args, character)` for loops. Converted scripts detect it
(`"evaluateConditionAt" in ::game`) and use it, so on such a build `needs_trigger` conditions and
unfilled `local` commands work; on older builds they still read false or run with no subject.

## Sources and credit
The parser is the Total War Script Converter by Warrior_Queen (unlimited-fun-ship-it), CC BY-NC-SA
4.0 + source availability, carried unchanged in src/twex/vendor/twscript. TWEX's writer is in
src/twex/script/s2s; what the engines offer comes from TWEX's engine facts and API files. Conventions
from KingSav3ge/M2EX-Script-Templates (T!DEMARCH Studios / Ian Cameron, MIT).
