# M2EX script templates

These are the Squirrel scripts I've written for M2EX (Medieval II: Total War), shared so other modders can use them.
They started out in my mod, Deus Lo Vult: Ascendance, and I've reworked them so you can drop in your own factions,
regions and units.

Use them, change them, and build on them. They're under the MIT licence (see `LICENSE`). If an idea came from another mod,
I've credited it in `CREDITS.md`.

Some of these scripts haven't had a full playthrough yet, so try them on a test campaign first. If one misbehaves, open
an issue and let me know.

## Two sets, one loader

The scripts come as two sets, each written for its own engine and shipped side by side:

- `script/m2ex/` for M2EX (Medieval II: Total War)
- `script/rex/` for REX (Rome: Total War)

`script/modules/00_compat.nut` is the loader. It asks the engine which game is running (`::scripting.port()`) and
loads every module of that game's set. It holds no game logic of its own.

## How to use a script

1. Copy `script/modules/00_compat.nut`, the set folder for your game (`script/m2ex/` or `script/rex/`), `script/dlva/` and
   `script/ui/` (if you use the panel kit) into the
   game's `script` folder: `<Medieval II Total War>\script\` or `<Rome Total War>\script\`. That's the game folder,
   not your mod folder. You can copy both sets; only the running game's set loads. Keep only `00_compat.nut` in
   `script/modules`.
2. Fill in the data table near the top of the file with your own factions, regions and units. The rows already there are
   examples that show the shape. Where the set file is a few lines that require `dlva.panels.<name>`, the script is shared by
   both games: its data table is in `script/dlva/panels/<name>.nut`.
3. Copy anything it needs into the same set folder. The top of each file lists it under NEEDS:
   - `::dlvaGame` is `script/dlva/game_core.nut`: the calls that differ between the two games. `::dlvaRex` is its Rome name (`rex/00_core.nut` loads it)
   - `::dlvaInc` is `01_event_engine.nut`
   - `::dlvaOptionOn` is `02_options.nut`
   - `::dlvaCustoms` is `03_customs_engine.nut`
   - `::dlvaUI` is `00_panel_kit.nut` plus `script/dlva/panel_kit.nut` and `script/ui/panel_kit_renderer.nut`, and the small change in
     `docs/ui_main_patch.md`. The kit's code in `script/dlva/` is shared by both games; each set's `00_panel_kit.nut` only holds
     that game's art, scroll names, icons and caps. See "The panel kit" below.
4. Scripts run under every mod you have installed. Set `MOD` at the top of `00_compat.nut` to your mod's folder name to
   load the set only under your mod (`docs/load_modules_for_one_mod.md` has the older way, a check in `main.nut`).
5. Rename the `dlva_` prefix, the `::persistent` names and the console commands to your own, so two mods never share
   saved data.
6. Start a campaign and check `system.log.txt`. `[COMPAT]` lines say which set loaded; a module that didn't compile shows
   as `[COMPAT] MOD FAILED [rex.<name>]` (or `m2ex.<name>`).

## The panel kit

Both engines ship two UI frameworks: the old `::UI` toolkit and daRg. The base game's HUD runs on daRg and nothing shipped
uses `::UI` any more, so the kit draws only through daRg, on the overlay layer that `script/ui/tools.nut` gives script
tools. That makes it one framework for both games:

- `script/dlva/panel_kit.nut` is the kit's code. It is the same for M2EX and REX; change how the kit works here.
- `script/dlva/panels/art.nut` holds each game's defaults, and `script/m2ex/00_panel_kit.nut` and `script/rex/00_panel_kit.nut`
  fill `::dlvaUIArt` from it, with that game's art folder,
  colours, window size, the scrolls that hide the launcher bar, the icons for `kit.iconFor()` (faiths on M2EX, cultures on
  REX), the bar's shelf and `caps`, then require the kit. Change one game's look here.
- `script/ui/panel_kit_renderer.nut` turns what the screens draw into daRg elements every frame.

A screen registers once, from either set:

```
::dlvaUI.kit.register({ id = "ledger", name = "Ledger", title = "Realm Ledger", icon = "tab_ledger", order = 9,
    draw = function(area) { local k = ::dlvaUI.kit; k.label("Towns", area.x, area.y, area.w, 28, 16) } })
```

`draw` uses the kit's immediate calls (`label`, `para`, `button`, `tabRow`, `bar`, `checkbox`, `stepper`, `scrolled`,
`feed`, `card`, `image`, `nine`). A screen can give `view = function(ctx) -> component` instead, a daRg component that the
renderer builds once per scene and puts in the window body (`ctx = { w, h, px }`). `require("daRg")` inside `view`, not at
the top of the module. Ask `kit.has("finance")` (or `missions`, `faiths`, `cultures`, `settlementLabels`,
`nativeRadarToggle`) where the two games' UIs differ.

## The panel bundle: one switch for the whole set

`script/dlva/panels/` holds the panel scripts once for both games. The set folders load the same files, so picking single
scripts works as before. `script/dlva/panels.nut` loads them together, behind one switch that is off by default:

- **On an engine that has the setting:** `ui_panels on` in your mod's `data/descr_caps_ex.txt`. The bundle is in the engine's
  base scripts, so there is nothing to copy. Off, or with the line missing, nothing loads.
- **On an engine without it:** copy `script/dlva/` and `script/ui/`, set `enabled = true` in `script/dlva/panels_config.nut` and
  put `require("dlva.panels")` in a module of your own.

On loads the panel kit and its launcher bar, the event engine, options, customs engine, ledger, realm systems, heir and
council, court favour, ambitions, vassals, goods and changing crowns. They add game rules as well as screens (upkeep, favour, income
from goods). `skip` in `panels_config.nut` leaves single panels out. `extra` adds the ones that need your own tables first:
culture mechanics, regional cultures, prestige victories, technology spread, the opening book, ruler campaigns and, on Medieval
II, unit upgrades and the two faith scripts.

No art is needed: with `dir = null` the kit draws plain frames and lettered icons. For your own art, ship your copy of
`script/dlva/panels/art.nut` with `dir` set. `sq ::dlva_panels_status()` lists what loaded. Do not turn the bundle on in a mod
that already ships its own versions of these panels.

Where the games differ, a script asks `::dlvaGame` (`port`, `regard`, `unrestOf`, `creedOf`, `weightOf`...). Medieval II shows choices
as its accept / decline cards; Rome has none, so they wait on a Decisions page.

## The DLVA UI framework

The panel kit is the small, immediate part. The rest of the framework is a daRg toolkit that covers what both of the
engine's UI systems do (`::UI` and daRg), so a screen or overlay is written once and runs on M2EX and REX:

```
let { theme, draw, widgets, game, settings } = require("ui.dlva")
```

- `ui/dlva/theme.nut`: colour tokens, fonts and sizes, read from `::dlvaUIArt.colours` (per engine), with
  `theme.with(overrides)` for one window's own look.
- `ui/dlva/draw.nut`: boxes, frames, lines, circles, rounded boxes, images, nine-slice, text, vector canvas, progress bars
  and rings, the game's shaders (blur, frosted glass, glow, radial, rounded gradient, vignette, rounded clip), render
  targets, masks, clipping and transforms.
- `ui/dlva/widgets.nut`: rows and columns, labels, buttons, checkboxes, toggles, radios, sliders, steppers, text input and
  multi-line edit, scroll areas, popups, menus, menu bars and context menus, tooltips, selects, list boxes, sortable
  tables, trees, tabs, collapsing sections, draggable and resizable windows, modals, confirm boxes, drag and drop,
  keyboard shortcuts.
- `ui/dlva/game.nut`: the game's own UI behind one safe facade (a missing call returns a fallback and logs once): UI
  context, native panels and scrolls, end turn, the native tooltip, sprites, sounds, map modes, settlement labels,
  tile and screen positions, what is under the cursor. `game.has("finance")` says what this engine has.
- `ui/dlva/settings.nut`: a settings page built from a table of items (bool, int, float, choice, text).
- `ui/dlva/input.nut`: which keys and mouse buttons are held or were just pressed, key names, the clipboard, the frame
  time and a per-frame hook. Key checks answer false while the player types in a text box.
- `ui/dlva/movie.nut`: video inside a window. It opens with its component and closes with it. It needs an engine with
  `game.ui.movie`; without that it shows the fallback picture you give it.

- `dlva/map_layers.nut` also stands your own pictures on the campaign map (`picture` / `unpicture`).

Coming from the old `::UI` toolkit: every call has a counterpart here except distance-field text (`sdfBake`,
`drawSdfTarget`), which daRg does not need because it draws fonts at any size, the console's own completion, and raw typed
characters (`keyboard.typed`), which its text boxes handle themselves.
Scroll views take a daRg `ScrollHandler` to scroll from code.

To use your own font, ship a copy of `data/descr_font_db_ex.txt` in your mod with a `face` line for the .ttf and a `font`
line for its name, then `theme.fontNamed("my_font")`. This replaces the old toolkit's `loadFont`.

Gameplay modules reach the always-on services through `::dlvaUIReg` (`script/dlva/ui_registry.nut`, loaded by the kit):

```
::dlvaUIReg.mapMenu(function(ctx) {      // middle click on the campaign map
    if (ctx.settlement == null) return null
    return [{ label = "Inspect settlement", onClick = @() ::print("inspect") }]
})
::dlvaUIReg.tooltip(@(ctx) ctx.settlement ? "Garrison checked by DLVA" : null)   // extra tooltip lines
::dlvaUIReg.settings({ id = "ledger", title = "Ledger", store = ::persistent.ledger,
    items = [{ type = "bool", id = "warn", label = "Warn on deficit" }] })     // a tab in the settings window
::dlvaUIReg.openSettings()              // there once the interface scene is up
::dlvaUIReg.dev = true                    // dev overlay (F10): tile, UI context, map mode, frame rate
```

Map tints, map text, banners and models go through `::dlvaMap` (`script/dlva/map_layers.nut`): `tint`, `tintTile`,
`commit`, `text`, `model`, `onTile`, `banner` and their `clear` calls.

The framework also has its own panels, the same on both games (`ui/dlva/scrolls.nut`):

```
::dlvaUIReg.openPanel("settlement", settlement)   // population, growth, order, income, governor, buildings, garrison, faith or culture
::dlvaUIReg.openPanel("army", army)               // general and units
::dlvaUIReg.openPanel("mercenaries", settlement)  // what the region's mercenary pool can hire
::dlvaUIReg.openPanel("battle")                   // kills, losses, routs and prisoners for both sides of the last battle
```

They draw plain tables from `::dlvaModel` (`script/dlva/models.nut`), which reads a settlement, army, unit, character,
faction or mercenary pool once into ordinary data. `script/dlva/battle_stats.nut` takes a report when a battle ends
(`::dlvaBattle.last`, `.history`, `.onReport(fn)`). The map's context menu offers all four. Set
`::dlvaUIReg.prefs.nativeScrolls` to `"follow"` to open the settlement panel beside the game's own scroll, or
`"replace"` to close the game's one; `prefs.showBattleReport = false` stops the report opening after each battle.

None of this has been run in the game yet. All files pass the Quirrel compiler's syntax check and static analyser.

Before you install an edited script, run the checkers on it:

```
python tools/quirrel_pitfalls.py my_module.nut
python tools/nut_lint.py my_module.nut
python tools/freevars.py my_module.nut
```

Some AI scripts start in dry run: they only write to the log what they would do, until you switch them on.

## The REX set

The REX set is the same family of modules written for Rome's engine, checked against REX's own API. Where Rome
has no engine member for something, the module does it Rome's way or leaves it out; nothing is faked through a
Medieval II name. `script/rex/00_core.nut` keeps in script what Rome's engine doesn't:

- **Unrest**: Rome has no turmoil counter, so unrest turns are kept per town. While a town has turns left, its governor
  gets `UNREST_POINTS` of unrest. Set `UNREST_MODE = "building"` to keep a hidden building standing instead (give its
  EDB level a negative `order_bonus_fine`).
- **Regard** between factions, seeded from the diplomatic state. It never changes a stance by itself.
- **Turns per year**, measured from the campaign year.
- **The stipend** of small realms, added to the treasury each turn (Rome has no king's purse).
- **Turns as a protectorate**, counted from the time it is installed.
- **A faction's faith**: the belief strongest across its towns, or one a script set (see below).

Other differences:

- **Faiths are beliefs.** Rome's faiths are Barbarian Invasion's beliefs, on when the mod ships
  `data/descr_beliefs.txt`. A realm's faith is the belief strongest across its towns (`script/dlva/game_core.nut` can also keep one
  set by script, as Rome has no faith per faction). Faith shifts, conversions, the mystic and the worship cards move
  real town shares. In a mod without beliefs, faith falls back to the realm's culture (the `descr_cultures.txt`
  name) and those parts do nothing. Belief names come from the engine once it answers `religionName` on Rome, and
  until then from the mod's loose `descr_beliefs.txt`, read with the io library. The example rows are still the
  Medieval II ones: replace them with names from your Rome campaign.
- **Decisions.** Rome has no accept/decline event cards. A choice shows as a notice, and the player answers it on the
  Decisions page of the panel, or with `sq ::dlva_card(true)` / `sq ::dlva_card(false)` in the console.
- **No castles, crusades, papacy, recruitment pools or AI labels.** Those parts are left out.
- Reviving a dead faction (revivals, pretender risings) writes `Faction.status`, which REX allows but hasn't been
  tested in game.

Each REX module says what it does differently under REX SET in its header. Six modules are Medieval II only and have
no REX version: `faith_leaders_and_holy_wars`, `faith_waves`, `faith_yearly_practices`, `holy_cities`,
`military_orders_events` and `unit_upgrades`.

Nothing in the REX set has been played in game yet.

## What's here

### Core services (load first)

| File | What it does |
| --- | --- |
| `modules/00_compat.nut` | The loader: finds out which engine is running and loads the M2EX or the REX set. No game logic. |
| `rex/00_core.nut` | REX set only: what Rome's engine doesn't keep (unrest turns, regard, turns per year, stipends, protectorate turns). |
| `00_panel_kit.nut` | This game's art, scroll names, icons and caps for the shared panel kit (`script/dlva/panel_kit.nut`), which it then loads. Launcher strip of medallion buttons, one window at a time, tabs, bars, checkboxes, steppers, wrapped text, tooltips, wheel scroll. Screens call kit.register({id,title,tip,icon,order,draw=function(area){...}}) or give view = function(ctx) for a daRg component. |
| `01_event_engine.nut` | Shared services for event modules: engine-clock quarters, once-per-save receipts, an accept/decline card queue (one player card at a time, AI answers at once), a chronicle, news routing and promises with due dates. |
| `01_purse.nut` | Pays a realm through its king's purse so the money shows in the income forecast and is paid once; several scripts can share it. |
| `01_screen_marks.nut` | Marks on unit cards and a box by the map cursor for any script, drawn by `script/ui/dlva/marks.nut` through the UI framework. |
| `03_customs_engine.nut` | Rules engine for customs of a faith or culture: other modules hand it a book of data (when, needs, cost, effects, outcomes) and it runs every faction each turn, raises cards and draws a panel page with the player's buttons. Every key is documented at its top. |

### AI

| File | What it does |
| --- | --- |
| `ai_activity_log.nut` | Read-only log of what the campaign AI does each round: towns taken, sieges and their age, idle armies, treasuries, turn times. The next two need it. |
| `ai_army_templates.nut` | Per-faction army templates. Each AI turn: pick an active template by personality, steer recruiting via setProductionControllers -> setRecruitBias, add quick templates (relief/levy/raid) when besieged or short, and top up through Settlement.recruitmentOption/queueRecruitmentOption without ever creating free units. |
| `ai_personalities.nut` | Living AI personalities: a behaviour vector summed from six layers (base type, world era, ambition, ruler temperament, trait quirks, mood drift) that drives production personas, betrayal tag, agent/region biases (aiTurn) and stance to every faction (calculateLtgd). Switches Faction.aiLabel mid-game. |
| `ai_rebel_push.nut` | Sends a strong idle AI army at a weak rebel town next door, and the nearest one against rebels in its own land. Starts in dry run: it only logs until you switch it on. |
| `ai_navy.nut` | Gives idle AI fleets one order a turn: blockade an enemy port it can hold, attack a weaker enemy fleet nearby, or sail home. Starts in dry run. |
| `nomad_horde.nut` | Steppe factions that lose their last town become roaming hordes instead of dying, using the engine's own horde code, with limits on rebirths and turns and a nudge for idle hordes. Starts in dry run. |
| `ai_siege_and_invasion_watch.nut` | Logs AI sieges that could be ended by assault, and which armies could gather against an invader. Gives no orders. |
| `ai_solvency.nut` | An AI realm deep in debt stands down the troops it cannot pay, at home, mercenaries and green troops first; hopeless debt is written down once it earns again. |

### Realm, economy and settlements

| File | What it does |
| --- | --- |
| `court_and_crown.nut` | Court mechanics on the event engine: regency for under-age rulers, commander allegiance demands, estates charter when taxes are high and order falls, local worship rights, a foreign patron subsidy for a losing player. |
| `grain_and_famine.nut` | Grain stores, shortage and famine stages judged against each town's own learned seasonal normal, paid relief, delivery contracts drawn at signing (reload-safe), displacement along protected routes. |
| `settlement_rule_types.nut` | Form of rule per settlement (native / settlers / royal governor) kept as a building chain the script places; capture asks the human ruler, AI chooses by rule. Idea from EB II. |
| `small_realm_income.nut` | Income floor for tiny realms via Faction.kingsPurse (own purse + stipend), re-applied each quarter and on load. |
| `foraging.nut` | Armies in the open in an enemy region at war bring in a share of its settlement income: more on devastated land, less for small armies and for regions foraged turn after turn. The land's owner pays, the tile is despoiled, and a box by the cursor shows what the selected army would get. Needs `01_purse.nut`. Starts in dry run. |
| `field_replenishment.nut` | Worn units take in men each turn, 10% in an own settlement and 5% elsewhere in own land, scaled by faith and public order and paid for per man. A "+" on the unit card shows who gets men and why. Starts in dry run. |
| `resource_estates.nut` | Forts on map resources that pay their holder while garrisoned and give back one unit's upkeep; mine sites once the mine is built. Needs `01_purse.nut`. Starts in dry run. |
| `siege_aftermath_and_revolts.nut` | Settlement aftermath on the event engine: post-siege cards, market reopening, lasting damage, revolt stages, winter quarters. Every change is detected by comparing this quarter with the saved last quarter. |
| `convoys_mercenaries_border_quarrels.nut` | Convoys for blockaded ports, mercenary arrears, frontier incidents between neighbours, port charters that survive succession only if honoured. |
| `unit_upgrades.nut` | Veterans standing in a town that can recruit the better unit are re-equipped for gold and chevrons. Regiments can be named. AI realms use the same rules. |
| `take_up_another_crown.nut` | The player may leave the present realm and rule one that has returned, formed a nation or newly risen, from a panel page or an offer card. |
| `court_favour.nut` | Great lords stand high or low with the crown (a Senate stand-in): war service, loyalty, gifts and the court's requests move the score; it moves loyalty and other scripts can read it. |
| `vassal_annexation.nut` | A lord can take a long-loyal vassal into his own realm: years of homage, its trust and its size decide, its lords may refuse; AI lords take in small vassals now and then. |
| `goods_of_the_land.nut` | Trade goods do something for the town that works them: fish speeds growth, wine eases unrest, luxuries and cloth pay dues, a working gold or silver mine strikes coin. |
| `homeland_goals.nut` | Small or remote realms earn a seasonal return and a one-time goal for keeping their home town: working buildings, a garrison, a reserve in the treasury, trade with a partner. Examples: Venice, Egypt, Byzantium. |
| `realm_systems.nut` | The campaign systems of DLV: Battlefield Balanced (Taiji and the DLV team): a per-turn bill, inflation, an economy score with sector crises and booms, shares and loans, government and military levels and defence spending that switch EDB counters, a troop limit, militia and rebels, an optional great plague, ally sight; with a Realm panel. Counter names, chains and units in a data block. |
| `waymarks_and_refitting.nut` | Mountain passes, pilgrim roads and faith marches as hidden region resources for buildings; dated works by event counter; frontier posts show the land around; worn units refit at home way stations. |
| `battle_loot.nut` | After a won battle, units may improve weapons or armour from captured gear; the chance follows the victory and the unit's experience. Starts in dry run. |
| `realm_plague.nut` | Strikes one faction with the plague in all its settlements and characters, by console or from another script; can lift it from the settlements. |

### Faith

| File | What it does |
| --- | --- |
| `faith_yearly_practices.nut` | Yearly practices per faith as a book for `03_customs_engine`: pilgrimage, endowed monasteries and waqfs, sacred groves, a sacrifice that blesses the generals, persecution and shelter. Stock faiths as examples, more kinds (loans, omens, missions) in comments. |
| `military_orders_events.nut` | Dated, conditional events for military orders (founding, dissolution, a lost homeland, an order faction granted a town) that set event counters; all from an EVENTS table. Examples: Hospitallers, Templars, Teutonic Knights, Sword Brethren on the stock map. |
| `faith_waves.nut` | Slow religious change: a faith spreads for some years through listed regions from a date or an event counter, AI realms may adopt it (the player by console); and missions turn towns held long enough toward their owner's faith, noting mixed ones. Examples: the Cathars, the Baltic missions. |
| `faith_leaders_and_holy_wars.nut` | Faith leaders, favour (0-10) and scripted holy wars for faiths the engine leaves out (the engine only has Pope/crusade for catholic and jihad for islam), elected councils voting by priest piety, and a Faiths screen. |

### Culture

| File | What it does |
| --- | --- |
| `culture_mechanics.nut` | "Ways of Your People" as a book for `03_customs_engine`: tournaments, charters and merchant fleets, boyars, the imperial court and gold diplomacy, slave soldiers and land grants, tribute and the New Fire, for the six stock cultures. More kinds (tribute demands, kin wars, caravans) in comments. |
| `regional_cultures.nut` | Regional cultures on top of faction cultures: per-region culture tags, ethos/traditions (applied as EDB effects gated on hidden resources), a cultural regiment, and culture-clash unrest for foreign rulers. Has a panel page. |

### Characters, offices and titles

| File | What it does |
| --- | --- |
| `generals_and_climate.nut` | Hidden clime labels on campaigning lords from the climate/ground of their tile; EDCT triggers turn them into acclimatisation traits and Hard Country / Familiar Ground modifiers. Idea from EB II. |
| `military_offices.nut` | Three military offices per faction (commander, marshal, admiral) as ancillaries named by culture group; vacancies go to the best general by command/career. |
| `provincial_great_offices.nut` | Great provincial offices (Duke of X, Strategos of Y) held for the faction that holds the key city, given to the lord governing it, named by culture group. |
| `great_people.nut` | Historical scholars, builders, poets, captains and others seek a patron in their own lifetimes. A ruler takes them in for a price and a pension; they leave a court in debt, and leave a legacy at death. |
| `succession_guard.nut` | Names an heir when a faction has none, and crowns the best living lord when it has no living leader, so a realm does not fall while a grown lord is left. Raises a young kinsman when an ageing leader has nobody to follow him. |
| `noble_houses.nut` | House traits for ruling families: kin hold the house, the ruler's house is the Ruling House, a new dynasty can take over by date; also sets event counters on calendar years. Stock 1080 houses as examples. |
| `settlement_lordships.nut` | A lordship ancillary per settlement given to its governor, renamed by culture/faith/size (Count of Paris, Emir of Aleppo); ruler and heir titles follow succession; raises ancillary limit. |

### Names

| File | What it does |
| --- | --- |
| `historical_surnames.nut` | Once at a new campaign, writes historical surnames back through characterRecord.lastName for characters the engine renamed when descr_strat linked them to a father. |
| `local_unit_names.nut` | Shows units under the player faction's own name, e.g. 'Local Name (Common Name)', by writing UnitType.displayName during the human turn and restoring on unload. |

### World, history and victory

| File | What it does |
| --- | --- |
| `colonies_and_revolts.nut` | Colony / breakaway chain using dormant faction slots (dead_until_resurrected): when a crown holds enough of a zone, hand the slot those settlements, make it a client (vassal), raise an army, rename it; later revolts turn the slot against its crown and defect local generals. |
| `formable_nations.nut` | Formable nations as scripted unions (M2EX cannot create factions): when a faction holds every required region group, it is renamed in place (re-applied every load), juniors hand over their last towns, treasury grant, event counter formed_<id>. |
| `natural_wonders.nut` | The first time one of your family stands at a wonder (by region, settlement, tile or trait) the court hears of it, with a picture and an optional trait. Stock-map wonders as examples. |
| `world_annals.nut` | A dated year-book: rows go to the chronicle as their year comes, headlines and rows about your realm as notices; a row can test the map (who holds a region, by faction or faith, who still stands) and lapses if history went another way. Examples from the stock campaign's age, 1085-1291. |
| `historical_turning_points.nut` | Historical windows for crusades or jihads: the first outcome seen locks the window, the Pope may call one from targets the live map allows, and a follow-up card stays tied to that expedition. Example: the Fourth Crusade on the stock map. |
| `ruler_campaigns.nut` | A great ruler of the start must hold named regions (or a number of towns) by a year while he lives and rules; success pays and can set counters. Examples: Alfonso, Alexius, William on the stock map. |
| `starting_access.nut` | Open borders on the first turn between vassals and lords, listed pacts and (optionally) allies; never revokes anything. |
| `siege_reserves.nut` | A besieged town's barracks and ranges call out reserves by building level, only units its owner may field, disbanded after the siege. Stock chains and units as examples; starts in dry run. |
| `scripted_risings.nut` | A landless realm rises on a date in a named town: the town passes, a leader and a second commander take the field, war on the old lord, peace with friends; undone if anything fails. The example (the Asen brothers) needs a mod with that realm. |
| `union_offers.nut` | Timed offers between two realms in a window: propose and answer by card or AI rule, a second offer after a refusal, terms that ally, pay, set counters or change the receiver's faith. Example: the Golden Bull (Byzantium and Venice); a Krewo-style union in comments. |
| `story_events.nut` | Dated stories that test the map, as news or two-answer cards, run from a list of effects (money, unrest, troops, rebels, war, faith shifts, follow-ups, coin tosses); plus crusade calls, news when great cities change faith, and milestones. Original 1080 examples. |
| `dated_disasters.nut` | Dated localized disasters (example: an earthquake) with a rising per-quarter chance over a window, reload-safe saved rolls, damage by exposure tier, and a paid repair card. |
| `technology_spread.nut` | Faction-by-faction technology spread: per-round rolls boosted by homeland, neighbours, war, ports, required buildings; learning a tech grants units per faction (UnitType.setOwnership) and retires others; optional ocean attrition, contact, virgin-soil epidemics, colonial AI. |
| `inventions_charters_envoys.nut` | Adoption of known civil techniques town by town, ransom chronicle, overseas venture charters, refugees, foreign delegations. |
| `prestige_victories.nut` | Prestige victories on top of descr_win_conditions (the engine has no scripted 'you win'): hegemony share of a macro-region, holy cities, faith leadership, trade hubs, imperial crowns, endurance; paid once, trait on the leader, panel. |
| `civil_wars_and_pretenders.nut` | A disloyal general with a large army rises against his ruler in a borrowed dormant faction slot of the same faith, taking his army and disloyal governors' towns; the player is offered a buy-off card first. He wins the crown on taking the capital, is crushed with no towns, or splits the realm after ten years. Edit `SLOTS` for your own dormant slots. |
| `faction_revival.nut` | Brings a fallen faction back once: the player restores it as an ally from its old capital, or it rises by itself in a restless town. |
| `unions_by_agreement.nut` | Long-standing allies of one faith join their crowns by treaty. Towns, garrisons and lords pass over, and the realm may take a new name. |
| `realm_tidings_and_last_stands.nut` | News when a neighbour or ally rises, declines, or has its capital besieged or lost. A beaten AI realm makes one last stand. |
| `court_heir_and_council.nut` | Choose your heir, win over the lords or pardon the towns, and hear of new rulers abroad. |
| `armies_at_home_and_veteran_names.nut` | Field armies in their own land slowly refill their ranks for pay, for every realm, and veteran regiments earn a name. |
| `holy_cities.nut` | Piety, unrest and a call to win back a holy city when it changes hands. |
| `realm_ambitions.nut` | Mission-tree goals for the realm you play, built from each realm's own victory conditions: heartland, each claimed region, realm size, rivals, an ally, a full treasury, the great ambition. Rewards in florins and loyalty. |

### UI

| File | What it does |
| --- | --- |
| `script/dlva/panel_kit.nut` | The panel kit's code, the same for M2EX and REX. Loaded by each set's `00_panel_kit.nut`, which fills `::dlvaUIArt` first. |
| `script/ui/panel_kit_renderer.nut` | daRg renderer for the `::dlvaUI` panel kit: draws the recorded rectangles, images, text and hot spots each frame, and the declarative `view` screens, with tooltips and wheel scrolling. |
| `docs/load_modules_for_one_mod.md` | Why modules also run under other mods, and the check in `script/main.nut` that stops it. |
| `docs/ui_main_patch.md` | The three changes I make to the stock `ui/main.nut` (keepScene, labels on the campaign map, Labels Redone hook). |
| `02_options.nut` | Switches for optional scripts, saved with the campaign, on one panel page. Other scripts ask ::dlvaOptionOn("id"). |
| `minimap_zoom_on_load.nut` | Presses the minimap's own zoom-in button once when the campaign map loads. |
| `opening_book.nut` | A short book that opens once on the first turn of a new campaign: chapters on the world at the start (some only for chosen realms), and a notes page other modules can fill. Shown as scrolls without the panel kit. 1080 example text. |
| `realm_ledger.nut` | A sortable table of every town and a treasury page with this turn and last turn. Read-only. |

### Campaign script and data files

| File | What it does |
| --- | --- |
| `campaign_script/campaign_script_patterns.txt` | Eight campaign_script.txt blocks: AI betrayal dispositions, reveal the known world once, a historical death exactly once, unlock in a historical year, switch content on at start, alternating seasons, a player yes/no event with expiring answers, a debug census. |
| `data/descr_ex.template.txt` | `max_factions`, `client_status_enable`. |
| `data/descr_caps_ex.template.txt` | `fog_of_war_shroud`, `enable_file_toggles`, `sprite_format xml`. |
| `docs/edct-edan-edb-patterns.md` | The trait, trigger, ancillary and EDB shapes the modules pair with: hidden label traits, offices as ancillaries, HasAncType rule, event-counter and hidden-resource gates, script-placed buildings, descr_strat shapes. |
| `data/admiral_traits/` | Six admiral traits with their triggers and text (Sea Wolf, Navigator, Corsair, Honourable Captain, Cautious, Storm Survivor), next to the base game's own. Data only. |
| `docs/holy-war-traits.txt` | The four traits `faith_leaders_and_holy_wars.nut` gives and removes, and how a building reads its holy war counter. |

### Build and install tools (Python 3)

| File | What it does |
| --- | --- |
| `tools/quirrel_pitfalls.py` | Flags `base` as identifier or key, `.find(`, `delete`, `::campaign.`, writes to `UnitType.name`, calls above a local function's definition. |
| `tools/nut_lint.py` | Bracket balance outside strings/comments, unterminated strings, functions called but not defined. |
| `tools/build_upgrade_paths.py` | Drafts the PATHS table of `unit_upgrades.nut` from your unit and building files. Read-only. |
| `tools/freevars.py` | Rough free-variable check (Quirrel refuses unknown names at compile time). It catches `format`, `rand`, `min` and `max` used without a `require`. `--strict` accepts only `println`, `getroottable` and `require` as root names. |
| `tools/build_from_table.py` | Generate a module's data table from a human-edited pipe table, validated against the live descr_strat and descr_sm_factions, into a `.template.nut` with a `/*DATA*/` marker. |
| `tools/build_wincond.py` | Build descr_win_conditions.txt for every faction from an override table and the live map (tier defaults, nearby rival capitals, vassal-aware). |
| `tools/strat_move_settlements.py` | Move settlement blocks between factions in descr_strat, delete rebel garrisons, relocate characters. |
| `tools/replace_block.py` | Replace one `; TAG BEGIN` / `; TAG END` block in a text file, so several tools can own separate blocks of campaign_script.txt. |
| `tools/install_stage.py` | Hash-guarded install with backup, receipt, after-copy hash check and one-command rollback; refuses if the game is running or the live file changed since the stage was built. |
| `tools/rollback.bat.template` | One-command rollback for a script-module stage. |

### Reference

| File | What it does |
| --- | --- |
| `M2EX-NOTES.md` | Load model, language pitfalls, saving rules, the API I use, UI and data-file switches. |
| `CREDITS.md` | Where ideas came from and what is not included. |
