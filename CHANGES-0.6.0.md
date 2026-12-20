# TWEX 0.6.0: the campaign simulator's missing parts, and the M2EX modding agent

## The campaign simulator

The parts 0.5.0 left out are modelled now, each from the mod's own files where it has them
([docs/CAMPAIGN_SIM.md](docs/CAMPAIGN_SIM.md) has the details):

- **Family and traits**: leaders, heirs, family members off the map (`character_record`, `relative`),
  ageing, deaths, marriages, births, children coming of age, princesses, adoption and succession.
  Ages come from `descr_campaign_db.xml`, trait effects from `export_descr_character_traits.txt`.
  Commanders' command counts in battle, governors' management in income, and a faction whose family
  dies out falls, unless `outside_family_succession` (Ian's succession patch) is on in
  `descr_caps_ex.txt`, when a general founds a new house.
- **Agents**: spies, assassins, diplomats (and bribes), merchants, priests and inquisitors, heretics
  and witches, princesses; trained where the buildings allow, at most as many a turn as
  `descr_campaign_db.xml` says, with its own chances.
- **Diplomacy offers**: peace, alliances, trade rights, vassals (and `protectorate_of` / `client_of`
  read from descr_strat), allies joining wars, broken alliances, attitudes that drift.
- **Religion and public order**: conversion, religious and heresy unrest, culture (Rome), distance,
  squalor, garrisons, governors, law and happiness buildings; revolts and rebels gathering.
- **The Pope** (M2EX): papal standing, excommunication and pardon, crusades (and jihads), papal
  missions. **The senate** (REX): superfactions keep the peace until a civil war, senate missions.
- **Missions** from the council, the Pope and the senate, with rewards from `descr_missions.txt`.
- **Buildings by name** from `export_descr_buildings.txt`: construction with costs, turns and
  requirements; income, farms, growth, order, walls, religion and free upkeep from capabilities;
  recruitment from the buildings with M2EX's recruit pools.
- **Mercenaries** from `descr_mercenaries.txt`, with years, religions and crusading.
- **Fleets**: seas and the coasts across them read from `map_regions.tga`, fleets from admirals,
  ships built, sea battles, blockades, armies crossing where their ships hold the sea.
- **Hordes** and **emerging factions** (`dead_until_emerged`, `re_emergent`, `shadowing`,
  `spawned_by`, `spawns_on_revolt`, a script's `spawn_army`).
- **Forts** from descr_strat.
- **The campaign script's safe part**: personalities, money, king's purse, diplomatic stances,
  `spawn_army` and dated, faction and religion monitors; the rest is counted and skipped.
- `ai_disband_when_broke` (Ian's debt patch) changes how a broke faction disbands.
- Characters standing on a settlement's marker now count as in that settlement's region.
- Results carry a `parts` table, and new columns per faction (family, agents, ships, own religion,
  order, papal standing, excommunication, senate standing, civil war, overlord, horde, why it left,
  when it emerged); batches add their means and rates.
- Switch parts off with `--without fleets,family`, `{"parts": {...}}` in the settings, or the new
  boxes on the window's Simulation page. Overrides can also set a faction's religion, papal standing
  and excommunication, and a region's religions.
- Speed: 30 turns of Deus Lo Vult: Ascendance in about 9 seconds with every part on.

## The M2EX modding agent replaces the nine agents

- **The Ultimate M2EX Modding & Tooling Agent** (m2ex-agent 1.0.0, by KingSav3ge / Ian Cameron of
  T!DEMarch Studios) is shipped whole in `src/twex/agents/m2ex-agent`, as he made it: the lead agent
  `m2ex-modder` and eleven helpers (validator, crash debugger, cartographer, strat planner, roster
  merger, modeldb surgeon, unit balancer, text localizer, art director, script author, engine
  builder), the `m2ex-modding` skill and references, commands, the edit guard, the self-test and
  the Console version. The nine `twex-*` agents are gone; nine of its helpers grew out of them.
- `twex agents install PROJECT` writes the agents to `PROJECT/.claude/agents` and the skill to
  `PROJECT/.claude/skills/m2ex-modding`. New: `twex agents plugin FOLDER` writes the whole plugin
  folder (a local marketplace) for `claude plugin marketplace add FOLDER`. MCP: `twex_agents_plugin`.
  The window's AI and agents page lists the lead first and can write the plugin.
- The plugin's own self-test passes against this TWEX (its MCP tools, `twex_about`, the guard).

## Tests

546 tests pass on Linux with PySide6 (18 skipped: they need files only a game install or a real archive has). New:
`tests/test_sim_parts.py` and its test mods `tests/fixtures_sim.py`; a test against Deus Lo Vult:
Ascendance runs when `TWEX_DLVA` and `TWEX_DLVA_BASE` name its folders.

## Not tested

- Anything on Windows, and against the real game: the simulator is a model, its new numbers are
  the model's own and not fitted to campaigns.
- The M2EX agent inside a real Claude Code session.
- DLVA's map: the repository's `map_regions.tga` is a Git LFS file this test couldn't fetch, so
  the test used `map_regions.native.png` converted to TGA. Its positions don't line up with the
  15 December descr_strat, so DLVA's armies started at their faction's first settlement.
