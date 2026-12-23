# Engine additions: what M2EX and REX added to the files

M2EX (Medieval II) and REX (Rome) read more than the original games did. TWEX 0.8 reads these
additions the way the engine's own parsers do (`twit_ex_*`). Its knowledge comes from the engine
source, refreshed at commit 8a9870b (21 Dec 2026; `scroll_hd` is gone from descr_ex.txt since 51f3291);
`twit_ex_catalogue` with engine_source reads a newer engine again. Which installed builds lack a
switch, unit line or capability: `twit_ex_builds` and `twit_ex_build_check`, see
[engine-source.md](engine-source.md).

## The switch files

- `descr_caps_ex.txt`: what the engine loads and from where (model_battle_source, geography,
  recruitment slots, trade fleets, resources, horse_rework, file toggles ...). Read once at start.
- `descr_ex.txt`: gameplay switches (building downgrade and sidegrade, culture conversion,
  population from recruiting, naval queues, siege surrender, field replenishment, bribery,
  family ages, AI switches ...).
- Each line is `key value`. A key the engine doesn't read, a key in the wrong file or for the
  other game, a word it doesn't accept or a number outside its range is skipped or clamped
  without a message in game. `twit_ex_switches` shows, for each line, `mod_sets` and
  `engine_uses`, and why they differ.
- Bools: most read true only for the word `true`; `yes`, `on` and `1` read as false. A few are on
  unless the word is `false`. Some keys take words (enabled/disabled, all/locked).
- Keys marked needs_patch are read only by an engine built with Ian's patches.
- Cross-file needs `twit_check --only ex` reports: `model_battle_source text` needs
  `descr_model_battle.txt`; `default_recruitment_slots 0` needs recruitment_slots in buildings;
  `trade_fleet_source capability` needs trade_fleet capabilities; `resource_role_source data_only`
  needs has_mine flags; `enable_file_toggles` is needed for descr_toggles_ex.txt to apply.

## Unit lines (export_descr_unit.txt)

- The engine reads a unit's lines in a fixed order. A line out of order or unknown stops the
  unit there; the next required line then fails. `twit_ex_units_edit` places lines correctly.
- Dismounting (Medieval II only): the unit is cavalry, its mount's class is horse, it has the
  `can_dismount` attribute, and `horse_rework` is not 0. The on-foot lines (dismount_model and
  the stat lines) follow the mount line.
- Spacing: `spacing_factor`, and `status_spacing` (8 values), `fatigue_spacing` (6),
  `morale_spacing` (7).
- Several models per unit: a `soldiers` block replaces the `soldier` line and `armour_ug_models`;
  the skeleton model comes first and every model must share its bone layout.
- `replenish_rate` 0-100 for replenishment outside towns (with the descr_ex.txt switch on).
- New attributes and `hardy_0`..`hardy_123`; `twit_ex_units` lists attributes the engine ignores
  and probable typos (`peasant` for `is_peasant`).
- Limits from the release notes, not seen in the source: 245 hit points, 600 men, 9 officers.

## REX senates (descr_senate_ex.txt)

Brace blocks: `senate NAME { ... }` with settings, superfactions, offices (each with slot,
requirements, rewards), reward_pools, unit lists and mission tables. Every office slot must be
classic (quaestor, aedile, praetor, consul, censor, pontifex_maximus) or declared; requires_tenure
must name an office of the same senate. `twit_ex_senate` reads and checks it; `twit_ex_senate_edit`
changes blocks by path.

## Event counters, pools and capabilities

- A counter is set by `set_event_counter`, `inc_event_counter`, `historic_event`,
  `generate_random_counter` (campaign script) or Squirrel's `game.setEventCounter`; read by
  `event_counter` in requirements, `requires_event` in senates and `game.eventCounter`.
  `twit_ex_counters` shows a counter read but never set (the condition never comes true). Names
  built in scripts from a prefix count as probably set.
- `twit_ex_pools` checks recruit_pool lines and capability words used by the other game.

## The script API

`twit_ex_api_sync` copies the engine's generated API (Squirrel `api.d.nut` and Lua `eop.lua`, for
each game) into TWIT's user folder; `twit_ex_api` and `twit_ex_api_events` search it, and
`twit_ex_script_check` flags `::events.on` names the engine throws on and members it doesn't have.
Without a sync TWIT uses its older shipped API file for M2EX and has none for REX.
