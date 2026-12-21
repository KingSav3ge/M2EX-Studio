# Rome Remastered data, REX and M2EX

How TWEX treats Rome Remastered (RR) data, which RR lines the REX and M2EX engines read, and the rules
for scripts that run on both engines. The findings are from Feral's published guides and example mods
(github.com/FeralInteractive/romeremastered) and from reading the Pontus test builds (REX 4fb3cf725,
M2EX e00a81ef5, both from Dec 7 2026). None of it has been tried in Rome Remastered itself yet.

## How TWEX reads RR data
- RR data is game `rex` with an RR flag. `twex detect` gives `rome_remastered` and its reasons (descr_campaigns.txt,
  data_controlled_*.json, toggles/, feral_* files). `twex files catalogue --game rr` lists RR's own files.
- Read as RR reads them: descr_sm_factions.txt in JSON form (tags are the faction groups, `fgroup_*`), the EDU's
  `voice_indexes`, `rebalance_statblock` (a second stat set; readers use the first), `general_unit_upgrade "event"`,
  `infinite_ammo`, `inexhaustible`, 9 officers, descr_model_strat.txt's `no_variation`/`pbr_texture`/`ignore_registry`.
- Checked (`twex_check`): the EDB grammar (`tags { }`, `tag`, `alias NAME { requires ... display_string KEY }`,
  `classification`, `no_building_tagged`); data_controlled_features.json and data_controlled_variables.json (known
  names, types, variables whose feature is off); descr_campaigns.txt (menu, title, folder, the loyalty/religion/
  rebel merchants features). Faction groups count as faction names in EDB `factions { }` lists.
- Also checked: toggles/ (`toggle button states.txt`, each classic/remastered feature file; EDB `is_toggled` names
  must be a toggle feature), the feral_descr_movement_multipliers, grass_textures, grass_usage, tonemap_lut,
  reputations_and_relations and ai_personality files (names, numbers, order rules, cross-references), and
  descr_sm_resources.txt's JSON form (subtypes, tags; its names feed the descr_strat resource check). Codes: `rr.*`.
- Not read: descr_mission_modifiers.txt (Feral publishes no format for it).

## What the engines read of RR's lines (Pontus builds)
| Line or file | RR | Pontus REX | M2EX |
|---|---|---|---|
| EDU infinite_ammo, inexhaustible, general_unit_upgrade "event" | yes | yes | yes |
| EDU voice_indexes, rebalance_statblock (stops there: `ex.unit_line_rr`) | yes | no | no |
| EDB tags, tag, alias, classification, no_building_tagged, display_string | yes | yes | not known (`buildings.rr_grammar`) |
| EDB is_toggled, extra_recruitment_points, extra_construction_points | yes | no (`buildings.rr_only`) | not known |
| strat no_variation, pbr_texture (`strat.rr_line`) | yes | no | no |
| .json files, descr_campaigns.txt, faction groups file (`rr.file_not_read`) | yes | no | no |

## REX's campaign_script and RR scripts
REX already reads `for_each settlement|character in world`, `for_each ... in faction "local"`, `holding_while`,
hidden resources with `local`, `counter_operation`, `MajorEventActive`, `DiplomaticStanceFromFaction` and
and/or/not/&&/|| as joiners. `twex_check --only script` on REX data flags what it can't do:
- `script.rex_for_each_unit` (fatal): a parse error, so the whole script refuses to load. Count units another way.
- `script.rex_for_each_character_in_settlement`: REX reads `settlement` as a faction name and skips the loop.
- `script.rex_local_target`: no `local_settlement` / `local_character`; the command does nothing.
- `script.rex_destroy_unit`, `script.rex_message_prompt` (and ScriptPromptCallback): not in REX.
- `script.rex_condition_group`: no bracketed groups found; flatten into separate ifs that set a counter.
- `script.rex_create_unit_local_in_settlement_loop`: REX resolves `local` as a character first, falling back to the
  map-selected one, so the units go to the player's general (a REX bug).
These are limits of the Dec 4 stable and Pontus Dec 7 builds. The engine source fixes message_prompt,
destroy_unit and create_unit's local targets from Dec 10 2026, and bracketed conditions and for_each unit from
Dec 12; `twex_check` reads the REX.exe build date and leaves out what that build has fixed. From Dec 12 every other
RR token parses, but merchant/trade conditions, DistanceHome and the RR tutorial/agent-hub events do nothing.
A quick-fix copy comments out the load blockers and flattens the groups; everything marked "does nothing" needs a
REX change or a Squirrel module.

## Scripts for both engines: separate sets
- Keep one script set per engine (`script/m2ex`, `script/rex`), not one shared compat file. `00_compat.nut` only
  loads the set for the running engine. Each set uses its own engine's members.
- On REX: faith becomes culture (`::game.cultureName`); `raiseEvent(..., isChoice)` is M2EX-only, so a choice goes on
  a Decisions panel page; Rome has no labels and no regionsCaptured/Lost; `Faction.status` works (value 4 is
  M2-only); `Settlement.governor` is a Character (use `.record`).
- The shipped api.d.nut is the M2 generation. REX's own api.d.nut comes from a dev build of the engine. The engine
  source is private: never copy it, or files generated from it, into a mod, a repository or a report.
