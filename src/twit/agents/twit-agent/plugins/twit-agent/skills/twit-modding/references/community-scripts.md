# Two community M2EX scripts, as worked examples

Real M2EX Squirrel (Quirrel) scripts Ian shared on 2026-12-20, read for how the API is used in
practice. Their members were checked against TWEX 0.4.0's API lookup (`twit_script_api`), and
both pass Ian's `quirrel_pitfalls.py`, `nut_lint.py` and `freevars.py --strict`; neither was run
in the game here.

## plague.nut by Aster: a hotkey that infects a settlement

A one-file script, loaded once with `script_run` from the console. Each frame it checks a hotkey
(F9 by default); on a press it takes the settlement from the UI's card manager (the selected
settlement, then the selected enemy settlement, then the one under the cursor) and sets its
plague state (`plagueTurns` and `plagueDeaths` to 0, `plagued` to true), printing a line either
way.

What it shows:
- A per-frame UI hook: `::UI.onFrame(fn)` and a key test `::UI.keyboard.pressed(key, false)`.
- The card manager: `::ui.cardManager()` with `.selectedSettlement`,
  `.selectedEnemySettlement`, `.hoveredSettlement`.
- Writable settlement state: `Settlement.plagued` (writing sets the state; it does not roll the
  spread, and a fort's `plagued` refuses false: there is no cure entry point),
  `Settlement.plagueTurns`, `Settlement.plagueDeaths`.
- A console-run tool needs no mod gate; a module loaded under every mod does.

## General Titles by bugaj: title ancillaries in a general's name

A multi-file script (version 0.1.0, 2026-12-13, tested by its author on M2EX "Pontus Edition #1"
test release of 2026-12-07, Quirrel VM 4.41.0). When a general gains an ancillary of a type the
mod lists as a title, it adds the title and a Roman numeral (the count of holders so far) to the
general's short name; it also numbers faction leaders. It is designed for mods with regional
title ancillaries (Stainless Steel, ROC-LMA, SSHIP and the like).

Set-up its author gives: put the whole `generalTitles` folder in the mod's `script` folder (not
in `script/modules`), add `require("generalTitles/script");` to the mod's `main.nut`, and list the
mod's title ancillary types in `data/titles/descr_ancillary_types.nut`. Its rules for a mod: one
holder per title; titles leave a general only by death or transfer; no renaming of generals,
ancillary display names or labels during a campaign.

What it shows:
- A multi-file layout with Quirrel modules: `import "generalTitles/helper" as helper;` and
  data tables in their own `.nut` files.
- Events it handles with `::events.on`: `newGameStart`, `newGameLoaded`, `AcquiredAncillary`,
  `BecomesFactionLeader`, `CeasedFactionLeader`, `BecomesFactionHeir`, `CeasedFactionHeir`,
  `Birth`, `CharacterMarries`, `CharacterMarriesPrincess`. It skips `BecomesFactionLeader` while
  a new campaign is being built.
- Saved state under one root: `::persistent[<root>][<table>]`, with its own sequence counters.
- Character records: `.shortName`, `.lastName`, `.label`, `.name`, ancillary `.displayName`.
- Lookups: `::game.campaign()`, `::game.faction(i)`, `::game.factionCount()`,
  `::game.evaluateCondition(...)`, `::vnv.ancillary(...)`.

## What these tell the agent about the API file

TWIT (0.4.0 to 0.6, the same file) ships the Medieval II `api.d.nut` that Warrior_Queen published, and it lags the
builds people use: `::UI.onFrame`, `::UI.keyboard`, `UiCardManager.hoveredSettlement` and
`selectedEnemySettlement`, `::game.campaign()`, `::vnv.ancillary()` and `::persistent` are used by
these tested scripts but not found by `twit_script_api`. So:
- A member the API lookup does not find is unproven, not wrong: look for it in Ian's templates and
  in tested community scripts, and ask which engine build the mod targets.
- A member the lookup does find is in the shipped file; it still needs a launch to prove it
  behaves as documented.
- `twit_script_check` reads names for Medieval-II-only members in REX mods; it does not flag
  unknown names, and found nothing in either script.

## Sources and credit

plague.nut by Aster (no licence stated: described here in our own words, not copied). General
Titles and Faction Leaders Name Coiners Quirrel script by bugaj, 0.1.0, 2026-12-13 ("feel free
to use, edit and share back"): summarised. Both shared by Ian Cameron on 2026-12-20. API
lookups from TWEX 0.4.0 with Warrior_Queen's Squirrel API documentation (CC BY-NC-SA 4.0 plus
source availability).
