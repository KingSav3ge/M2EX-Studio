# Campaign simulation

`twex sim` plays a campaign forward from its `descr_strat.txt` without starting the game.
Since 0.6 it models the family, agents, diplomacy offers, religion and public order, the Pope
(M2EX) and the senate (REX), missions, buildings by name, mercenaries, fleets, hordes, emerging
factions, forts and the safe part of the campaign script, as well as money, growth, recruitment,
war and battles.

Speed: 30 turns of Deus Lo Vult: Ascendance (202 factions, 876 settlements) took about 9 seconds
with every part on and about 2.6 seconds with every part off; the 4-region test mods take a few
hundredths of a second.

## What it is, and isn't

It is a strategic model written for this tool. It does **not** run the engine's campaign AI,
its battles, its pathfinding or the campaign script as the engine does, and its numbers have not
yet been fitted to real campaigns. So:

- **Use it to compare**: this start against that one, before a change against after.
- **Don't use it to predict** how a real campaign will go.

Every result carries a `fidelity` line, a `parts` table (which parts ran, and why any could not)
and an `assumptions` list saying what was missing or simplified in that run. Pass them on when
you report results.

## The campaign AI (0.8.1, two readings since 0.8.2)

For M2EX, each faction's campaign AI label (its `ai_label` in `descr_strat.txt`, read from
`descr_campaign_ai_db_ex.xml`) changes the simulated campaign. Two parts read the labels; use one.

- `cai` (on by default): every turn the faction's label is asked, through TWEX's reading of the engine's
  rules (`ai/cai_eval.py`), what it decides about each faction it borders or fights and about the rebels
  beside it, in the situation the simulation is in (frontier strengths, armies, income, opinions, wars,
  allies, ceasefire and alliance clocks). New wars go to the highest invade priority; the kind of invasion
  sets the edge an army wants before it attacks; want_peace and want_ally lead to peace and warmer
  opinions; the defence decision changes how many units stay home. Its numbers are `SimConfig` `cai_*`.
- `cai_scale` (off by default; made for DLVA): each label is surveyed once over a spread of situations and
  compared with TWEX's `balanced` preset; the ratios scale the simulator's own war, peace, alliance and
  betrayal numbers, and labels that favour or spare religions steer whom a faction declares war on.
  Results are cached by the file's hash. It runs only with `cai` off:
  `--without cai --with cai_scale`.

Neither is the engine's AI, and neither follows labels switched by script (`link_faction_ai`): use them
to compare two AI files or presets with each other. `--without cai` turns the first off.

## What it reads

| File | Used for |
|---|---|
| `descr_strat.txt` | Dates, factions, money, king's purse, AI type, settlements and their buildings, armies, characters (family, generals, admirals and agents with their traits), `character_record` and `relative` lines, wars, alliances, protectorates, standings, forts, faction flags (`dead_until_emerged`, `re_emergent`, `dead_until_resurrected`), the script's name, cost multipliers |
| `descr_regions.txt` | Region colours, the people's faction, farm level, resources, religions (M2EX) |
| `map_regions.tga` | Which regions touch, the region under each army and character, the seas and which coasts face each other |
| `export_descr_unit.txt` | Soldiers, attack, defence, morale, cost, upkeep and owners of each unit; ships |
| `descr_sm_factions.txt` | Religion, culture, the papal faction, `spawned_on_event`, `shadowing`, `spawned_by`, `spawns_on_revolt`, horde lines, `prefers_naval_invasions`, `can_have_princess`, `has_family_tree` |
| `descr_religions.txt` | The religions (M2EX) |
| `descr_campaign_db.xml` | Family ages, conversion rates, religious and heresy unrest, revolt chance limits, agent and bribe chances, recruitment slots, agents per turn, when crusades and jihads may start, merchant income, naval losses |
| `export_descr_character_traits.txt` | What each trait level does (command, management, law, loyalty, influence, subterfuge, piety, fertility and so on), for the starting characters |
| `export_descr_buildings.txt` | Each chain's levels in order, their cost, turns, settlement level, city or castle, requirements and capabilities: recruit pools, agents, income, farms, growth, law and happiness, walls, religion, free upkeep, recruitment slots, the Pope's approval |
| `descr_mercenaries.txt` | Pools, their regions and units with cost, replenishment, maximum, years, religions and crusading |
| `descr_missions.txt` | The money paybacks, for the size of a council's reward |
| `campaign_script.txt` | Its safe part (below) |
| `descr_caps_ex.txt` | `outside_family_succession` and `ai_disband_when_broke`, the switches of Ian's engine patches |

A file that is missing turns its part off, and the result says so in `parts`.

## Where the games differ

REX: numeric relationships (600 is war, 100 or less is treated as allied), `superfaction`,
character lines without a sex, two turns a year, recruits taken from the population, no
religions (culture stands in for religion in public order), the senate, no Pope, and recruiting
with `recruit` lines and no pools. M2EX: `timescale`, king's purse, castles, `at_war_with` and
`allied_to`, `protectorate_of` and `client_of` read as vassals, religions, the Pope, crusades and
jihads, recruit pools, princesses, priests and merchants, and hordes only for factions marked
`spawned_on_event`. Rome's factions with horde lines can horde when they lose their last city.

## A turn

Before the first turn, factions marked to emerge later, and factions with no land, sleep; a
faction with an army, no land and horde lines marches as a horde; the script's opening lines run;
every family gets a leader and an heir.

At the start of each round the mercenary pools refill and the fleets on each sea may fight. Then
each living faction, in the file's order:

1. **The script**: monitors on FactionTurnStart and PreFactionTurnStart for this faction.
2. **Family**: everyone ages (half a year a turn) and may die; children come of age and join the
   armies; grown daughters become princesses; men marry, wives bear children; a small family adopts
   its best general. A dead leader's heir takes over and a new heir is chosen. With no family left
   the faction falls, unless `outside_family_succession` is on, when its best general founds a new
   house.
3. **Money**: tax from population, farms, trade (less when an enemy fleet blockades the port),
   buildings and their capabilities, the governor's management, trade rights, the king's purse and
   a vassal's tribute, less upkeep (less the buildings' free upkeep). A faction in debt whose army
   costs more than it earns disbands units: the dearest first, or with `ai_disband_when_broke`, three
   a turn at most, mercenaries first, keeping the last two in a settlement.
4. **Religion and order**: each settlement's people turn towards the owner's religion (the
   owner's rate from `descr_campaign_db.xml`, more with temples, priests and a governor). Public order
   comes from law and happiness buildings, the garrison and the governor, less squalor, distance from
   the capital, people of another religion (or culture, in Rome), heresy, excommunication, a recent
   conquest and an enemy army in the region. An unruly settlement may revolt: a faction waiting to
   emerge there takes it, or the rebels do. Rebels may also gather in an unruly region.
5. **Growth and building**: population grows; a settlement upgrades when it can pay. With the
   buildings file, each settlement builds one level at a time, choosing by what it pays for and what
   the faction needs (income, order, walls in war, temples); without it, buildings are a count.
6. **Recruiting**: with the buildings file, from the units the settlement's buildings recruit, using
   M2EX's recruit pools; without it, from the faction's roster by settlement level. Ships on the
   coast while the navy is small; mercenaries from the pools of its regions when at war; agents.
7. **War, peace and offers**: a faction may declare war on a weak neighbour (not on an ally, a vassal
   or overlord, a fellow member of its superfaction before civil war, or the Pope while in good
   standing); its allies may join the defender. One offer a turn, more with diplomats: peace, an
   alliance, trade rights, or submission as a vassal to a much stronger enemy. Attitudes drift with
   war, alliance, trade and religion. Allies can fall out.
8. **Agents**: spies scout enemy settlements (a better attack next turn) and stir unrest; assassins
   try for enemy characters; diplomats help offers and bribe rebel settlements; merchants bring
   money; priests and inquisitors convert; heretics and witches spread heresy; princesses marry into
   another faction's family (better relations, perhaps an alliance) or into their own faction's best
   general.
9. **Armies**: first, the army in a region an enemy occupies fights it. Then each army attacks the
   neighbouring enemy settlement where its odds are best, if they meet its AI type's threshold. Odds
   count the commander's command, a spy's scouting, a crusade, and a landing's penalty. With ships that
   no enemy fleet outmatches, armies cross the sea to the coasts the map links. With nothing to attack
   an army marches towards the border. A horde attacks the weakest settlement next to it and settles
   when it takes one.
10. **Missions**: from the council, the Pope or the senate: take a named neighbouring settlement in
    ten turns for money (and standing).
11. **The script**: monitors on FactionTurnEnd.

After every faction has moved: the Pope's round (standing drifts; excommunication and pardon;
crusades from the turn `descr_campaign_db.xml` names, with the Catholic factions near the target
joining), jihads (an imam of enough piety calls one), the senate's round (a member holding too much
of its superfaction's land starts a civil war), and the rebels.

Battles are strength against strength, with walls (and the buildings' wall capabilities), a fort,
a levy from the population, the commanders and luck. A beaten commander may die; a winning one may
grow in command. The winner takes the settlement and its buildings may suffer; the loser's
characters flee to a neighbouring settlement of theirs or to court. A faction with no land and no
horde is out.

Rebels hold what they have and don't attack.

## The campaign script

The model runs the part of `campaign_script.txt` it can follow, and counts the rest:

- **Run**: top-level `set_ai_personality`, `add_money`, `increment_kings_purse` and
  `set_kings_purse`; `monitor_event` blocks on FactionTurnStart, PreFactionTurnStart or
  FactionTurnEnd whose conditions are only `FactionType`, `FactionReligion`, `I_TurnNumber`
  compared with a number, `RandomPercent < N` and `not FactionIsLocal`, with the actions `add_money`
  (also as `console_command add_money`), `increment_kings_purse`, `set_kings_purse`,
  `console_command diplomatic_stance`, `spawn_army` (an emerging faction's army, placed on the map)
  and `historic_event` (counted), and `terminate_monitor`.
- **Skipped, and counted in the assumptions**: blocks that need a player (`FactionIsLocal`,
  `I_LocalFaction`, buttons, panels and selections), blocks with any other condition or event,
  `if` and `while` blocks, counters, and blocks whose actions change nothing the model tracks.
- **Not run at all**: M2EX's and REX's Squirrel scripts (`.nut`); the result counts them.
- **Not read**: `descr_events.txt` (historic events, disasters), trait and ancillary triggers,
  `descr_faction_standing.txt`.

## Not modelled

- Pope elections, cardinals and the College; inquisitors' trials; heretics' own spread.
- Ancillaries, trait triggers (a commander gains command by winning, a governor management by
  governing, instead), the family tree's names and portraits.
- Agents' movement (they act on settlements next to their faction's lands), bribing armies,
  sabotage, denouncing; merchants on resource tiles and their acquisition.
- Ships carrying a set number of men, naval invasions' landing places, pirates, fleets moving between
  seas; trade routes (trade is per resource, with blockades).
- Plague, disasters and historic events; forts built during the campaign, watchtowers, sieges that
  last several turns, ransom and prisoners, sacking money.
- Requirements in `export_descr_buildings.txt` other than factions or cultures, resources,
  `region_religion`, `building_present` and `is_player`: those (event counters, for example) read as
  not met, and the result says how many different ones there were.
- Recruitment requirements and building choices that depend on religion use each settlement's
  religion when first read and when the settlement changes hands or builds.

## Parts

Each part can be switched off, to see what it does or to run faster:

```
twex --text sim run MOD --turns 60 --without fleets,family
twex sim batch MOD --runs 100 --config '{"parts": {"pope": false}}'
```

The parts: `family`, `agents`, `diplomacy`, `religion`, `unrest`, `pope`, `senate`, `missions`,
`buildings`, `mercenaries`, `fleets`, `hordes`, `emergence`, `forts`, `script`. In the window, the
Simulation page has a box for each.

## What a result holds

`ranking` has, for each faction: regions, money, units, soldiers, strength, income, upkeep, family,
agents, ships, and where they apply the share of its people of its own religion, public order, papal
standing and excommunication, senate standing and civil war, its overlord, whether it is a horde,
why it left the campaign (`gone`) and when it emerged. A batch adds the means of these and how often
a faction emerged, was excommunicated or ended as a horde. Events are logged by type (`birth`,
`death`, `marriage`, `adoption`, `new_leader`, `new_house`, `assassination`, `bribe`, `revolt`,
`brigands`, `emerged`, `horde`, `horde_settles`, `alliance`, `trade_rights`, `vassal`, `annexed`,
`joins_war`, `excommunicated`, `crusade`, `jihad`, `civil_war`, `mission`, `built`, `ship`,
`sea_battle`, `mercenaries`, `script` and the rest).

## Running it

```
twex --text sim run MOD --turns 60 --seed 1
twex --text sim batch MOD --turns 60 --runs 100
```

The same seed gives the same campaign. `batch` uses seeds `--seed`, `--seed` + 1 and so on,
and reports for each faction how often it survives, how often it ends with the most regions,
and its mean, least and most regions.

`--timeline` adds every faction's numbers for every turn. `--out file.json` saves the result
(it refuses a path inside the mod).

### Missing files

A mod that uses the game's own map or units needs `--base-data GAME_FOLDER`. Without
`map_regions.tga` the run stops, unless you give the links yourself
(`--links '[["Etruria", "Umbria"]]'`) or accept `--adjacency complete`, where every region is
next to every other and only strength counts (and fleets are off). Without
`export_descr_unit.txt` every unit is the same generic unit.

### Trying a change without editing the mod

```
twex sim batch MOD --runs 100 --overrides '{
  "factions":  {"france": {"money": 20000, "ai_military": "napoleon", "papal_standing": 0.1}},
  "regions":   {"Paris_Province": {"population": 8000, "level": 3, "religions": {"catholic": 60, "heretic": 40}}},
  "relations": [["england", "france", "war"]]
}'
```

Factions can also set `religion` and `excommunicated`. Run the batch with and without the
override and compare the two tables, or use `twex sim diff`.

### Settings

`twex sim config` prints every setting with its default. Change any with
`--config '{"war_chance": 0.1}'` or `--config @settings.json`. They are the model's own
numbers, there to be tuned once real campaigns are available to tune them against. Where the
mod's `descr_campaign_db.xml` has the engine's own number for something, that number is used.

## What the Deus Lo Vult: Ascendance test showed

Run on the 15 December 2026 snapshot of DLVA (with a map converted from the repository's
`map_regions.native.png`, as the repository's `.tga` is a Git LFS file), every part ran. Three
things a reader should know when reading results:

- Factions whose recruit pools and buildings limit what they can spend keep large treasuries;
  `money_mean` shows that, not wealth the game would show.
- Catholic factions that fight each other often (the Holy Roman Empire, Hungary) are often
  excommunicated.
- Revolts are common in the first turns, when conquered and mixed-religion settlements are many.

## From Python

```python
from twex.mod import Mod
from twex.sim import simulate, run_batch, SimConfig

mod = Mod("path/to/mod", base_data="path/to/game")
one = simulate(mod, turns=60, seed=1, timeline=True)
many = run_batch(mod, runs=100, turns=60, cfg=SimConfig.from_dict({"parts": {"fleets": False}}))
```

## What comes next

See Step 6 of the [plan](PLAN.md): checking the model against headless runs of the real game,
fitting its numbers, the rest of the campaign script, and a mode that plays the campaign in the
engine itself.
