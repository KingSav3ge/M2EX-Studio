# TWEX 0.8.1: two versions, both built on 0.8.0

Two TWEX 0.8.1s were made on 2026-12-20, one while tuning A World in Total War (AWiTW) and one while
checking Deus Lo Vult: Ascendance (DLVA). TWEX 0.8.2 merges them ([CHANGES-0.8.2.md](CHANGES-0.8.2.md)):
the AWiTW version's simulator part keeps the name `cai`, and the DLVA version's is `cai_scale`.

## The AWiTW version: campaign AI in the simulator, baselines

Asked by Ian while checking and tuning A World in Total War (AWiTW) with TWEX: "Run simulations for every
faction on every preset you create", and "accumulate test data based on the simulations to establish rough
medians that allow testing to be easier and us to develop the agent and TWEX further by seeing how the
simulation formulae differ from gameplay". Built on 0.8.0.

### The simulator plays the campaign AI (part `cai`)

Until 0.8.0 the simulator started wars with one flat chance for every faction, so a campaign AI preset changed
nothing in a simulation. With the new part `cai` (on by default; off when the mod has no
`descr_campaign_ai_db_ex.xml`, and for REX), each M2EX faction is asked every turn, through its label, what it
decides about every faction it borders or is at war with, and about the rebels beside it, the way the engine
walks the label (`ai/cai_eval.py`):

- the situation is measured from the simulated campaign: strength on the shared frontier (armies in the regions
  that touch, and armies inside the other's lands), whole armies, income, opinions both ways, wars, allies,
  the turn, towns, the ceasefire and alliance clocks;
- a new war goes to the target with the highest invade priority (after the label's globals); the chance per turn
  comes from the kind of invasion (immediate likelier than buildup) and grows with the priority;
- the kind of invasion against an enemy, and against the rebels with its priority, sets how big an edge an army
  wants before it attacks there;
- want_peace makes peace likelier when the other side's label agrees or it is losing; want_ally warms the
  faction's opinion, which the simulator's alliance offers follow; the defence decision changes how many units
  stay home.

The war chances, edges and the rest are the model's own (`SimConfig` `cai_*`), not the engine's code for carrying
decisions out. Script commands that switch labels (`link_faction_ai`) are not run: the result's assumptions say
so. Faction strengths are now counted in one pass a turn (same sums, faster).

### Baselines: test data from many campaigns (`twex sim baseline`, `twex_sim_baseline`)

`twex sim baseline MOD --runs 24 --turns 60 --checkpoints 10,20,30,45,60 --jobs 4 --label NAME --out B.json
--sheet B.csv` runs seeded campaigns side by side and keeps, for every faction, the median, quartiles and mean
at each checkpoint of towns, money, income, strength and units, and over the campaign its wars started, joined
and received, peace, alliances, conquests, towns lost, battles won and lost, peak size, the turn of its first war
and the turn it fell, survival, vassal and excommunication rates. Each baseline names the TWEX version, seeds,
the simulator's settings and the SHA-256 of the files it read. `--sheet` writes a CSV with the simulated medians
beside empty columns for numbers from a real campaign of the same start. `twex sim baseline-compare A B --key
regions` lists the factions that moved most. In the window: Simulate > Baselines. MCP: `twex_sim_baseline`,
`twex_sim_baseline_compare` (84 tools in all).

### Fixes

- `ex.counter_never_set`: a counter set by a historic event in `descr_events.txt` (`event historic NAME`, as
  Stainless Steel's gunpowder, councils and the Hanseatic League) is set; 8 false warnings on AWiTW.
- `ex.attribute_typo`: no "did you mean" for a word the unit already has (SS gives Peasants both `is_peasant` and
  its own `peasant`), nor for the opposite word (`start_skirmishing` is not a slip for `start_not_skirmishing`:
  following that advice would turn skirmishing off). 74 false warnings on AWiTW; DLVA's `peasant` and
  `start_skirmishing` findings from 0.8.0 are the same false alarm.
- Campaign AI globals are read as the engine reads them (C `atof`): M2EX's own file writes `-200.0f`, which
  stopped `cai_eval` with an error.
- Building levels written with commas (`levels a, b, c`, as in Stainless Steel) are read as the engine reads
  them; before, each name kept its comma and every level was reported as having no name.
- Two check messages named commands that don't exist (`twex ai cai-explain`, `twex ai bai-fill-difficulties`).

### The TWEX Agent 1.3.1

The tool map names the two baseline tools and the `cai` part. Nothing else changed.

### Tested

270 tests pass, 39 skipped (the window's tests need a display library this machine lacks). Baselines were run on
a test copy of AWiTW (its sources with the round-41 map snapshot): see the AWiTW thread's report. Not run on
Windows or against the game.


## The DLVA version: the simulator reads the campaign AI; three fixes found on DLVA

Made on 2026-12-20 while checking and tuning Deus Lo Vult: Ascendance (Ian: "Run simulations for every
faction on every preset you create", and keep the results as test data to compare the simulation with
real play).

### The simulator reads each faction's campaign AI label (part `cai` in this version, `cai_scale` since 0.8.2)

Before, `twex sim` used only a faction's military persona, so two campaign AI files gave the same
campaign. Now (`src/twex/sim/cai_bridge.py`), for M2EX:

- Each label in `descr_campaign_ai_db_ex.xml` is evaluated with TWEX's own reading of the engine's
  decision rules over neighbours in a spread of situations (stances, frontier and army balance,
  standing, enemies), against a computer-run target on medium.
- Shares taken from that (plans a war at peace, attacks at war, wants peace, wants an alliance, plans
  to attack an ally) are set against TWEX's `balanced` preset and scale the simulator's own numbers:
  `war_chance`, `war_ratio`, `attack_ratio`, `peace_chance` and readiness to sue for peace, the
  alliance chance and the chance of breaking one.
- Labels that name religions (`target_religion`) also give a preference per religion, used when a
  faction picks whom to declare war on.
- Results are cached by the file's hash in `~/.cache/twex/sim-cai` (or `$TWEX_CACHE`).
- The label a faction starts with is used throughout: labels switched by script are not followed. The
  factors are this tool's model and haven't been fitted to real campaigns; the run's `assumptions`
  say so. `--without cai` turns it off.

### Fixes

- `twex ai bai-set`: setting per-difficulty values under an element that held one value left the old
  value beside the new children (and blank lines). The old value is now replaced.
- `twex check` (`ex.counter_never_set`): historic events in `descr_events.txt` set the counter of their
  name, and a counter name written whole in a script's string counts as probably set by that script
  (scripts often pass names to their own helpers). On DLVA this took the false alarms from 41 to 31;
  the rest are real (never set) or deliberate locks.
- Known, not changed: the `engine_defaults` battle AI preset takes out the two settlement-assault
  formations the engine requires (`assault-gate/formation`, `reform/formation`); put them back after
  applying it (the DLVA presets do).

### Tests

`tests/test_sim_cai.py` (3 tests); `tests/test_sim_parts.py` expects `cai` off when a test mod has no
campaign AI file; `tests/test_gui.py` expects the new tick box. The whole suite passes on Linux with
PySide6 6.12.1 (620 tests, 20 skipped). Not run on Windows.

### Window

- The Simulate tab has a "Campaign AI personalities" tick box for the new part.
