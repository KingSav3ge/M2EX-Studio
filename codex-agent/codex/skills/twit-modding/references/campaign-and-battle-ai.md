# Campaign and battle AI

How the EX engines read their AI files, what goes wrong quietly, and which TWIT tool does each job.
Facts read from the M2EX engine source (branch 2022), written here in this project's words.

## Which files each engine reads

| | M2EX (Medieval II) | REX (Rome) |
|---|---|---|
| Campaign AI | `descr_campaign_ai_db_ex.xml` only. The retail `descr_campaign_ai_db.xml` is ignored on purpose: the engine's authors note that files written for retail make factions passive under the reworked campaign AI | No file: the engine's own rules |
| Per faction | `faction NAME, building_persona troop_persona [betrayal_persona]` and `ai_label LABEL` in descr_strat | the same faction line (no ai_label) |
| Battle AI settings | `config_ai_battle.xml` | none |
| Battle formations | `descr_formations_ai.txt` | `descr_formations_ai.txt` (Rome's vocabulary) |
| Other switches | `descr_ex.txt` (`twit_ai_descr_ex`) | `descr_ex.txt` |

Personas: building `balanced religious trader comfortable bureaucrat craftsman sailor fortified`
(an unknown word quietly becomes balanced; write `craftsman`, not the `craftsmen` the engine prints
in logs); troops on M2EX `smith mao genghis stalin napoleon henry caesar richard heinrich subotai
knud guy doge robert wyvadslaw vlad roger alfonso arslan tahar saladin tzar`, on REX the first
seven (an unknown word is an error and becomes smith); betrayal `loyal steadfast neutral
opportunist treacherous random` (optional).

## How a campaign AI label decides

Every turn, for each other faction, the engine builds a situation (frontline balance, stance,
standing, difficulty ...) and walks the faction's label: the `defend_decisions` list first, then
`invasion_decisions`, on one attitude. An entry matches when min <= situation <= max for every
field it names; a field left out has no bound. The first match applies its `faction_attitude` and
stops the list, unless it says `continue="true"`. Priorities and points add up; the rest is set.
After the lists, when the faction would start a new war, invade_priority changes by standing x
`invade_priority_fs_modifier`, their global standing x `invade_priority_gs_modifier`, plus the
assistance offset when an ally asked, then is clamped to `invade_priority_min`..`max`. A list with
no match leaves defend_normal / invade_none.

Traps (each one is a `twit_check` finding in group `ai`):
- A field the engine doesn't know is silently ignored (note its own spelling `num_turns_ceasfire`).
- A bool is true only for `true`; anything else is false. Ints go through atoi (`1.5` is 1);
  a negative count wraps to about four billion.
- `stance` compares Allied < Suspicious < Neutral < Hostile < AtWar; `difficulty` very_easy <
  easy < medium < hard < very_hard < fair < extreme < hell (`normal` is not a difficulty).
- `target_faction` compares by position in descr_sm_factions.txt: give the same name in min and
  max for one faction; on one side only it is a range of factions.
- A religion descr_religions.txt lacks switches the whole entry off.
- An entry hidden behind an earlier one that covers it and stops the list is never reached.
- A label named in descr_strat, `link_faction_ai`, `FactionAILabel` or a script's `aiLabel` but
  missing from the file falls back to `default`; `default` must exist.

M2EX's additions: `num_busy_enemies`, `is_faction_to_outlive_target`,
`is_target_faction_to_outlive` in min/max; `pts_invasion`, `pts_defense` in the attitude;
`merge_fort_priority_offset` global; three more difficulties. The engine's own file adds one
human-target row per difficulty.

## Battle AI settings

The engine reads `config_ai_battle.xml` one path at a time and uses its own default when the path
is missing, when the text doesn't convert, or when the element is a second copy. A switch is `1`
or `0` (`true` falls back), a whole-number setting has no decimal point (`15.0` falls back), a
number has no `f`. Some settings are read per difficulty (`.../max-engage-dist/hard`,
`.../retreat-counter/hard`, `gta/attack-battlegroup/formation/hard`): one value given without the
difficulty child does nothing. `twit_ai_bai_settings` lists every path the engine reads, with its
type and default; `twit_ai_bai_show` the value each one ends up with.

The `assault-gate/formation`, `reform/formation` and `attack-battlegroup/formation/<difficulty>`
settings name formations in descr_formations_ai.txt; the crossing `*-formation` settings name
formation purposes.

## Formations

One formation with an error stops the engine reading descr_formations_ai.txt: every formation
after it is never loaded. `supported_factions` limits a formation to some factions (each must be
in descr_sm_factions.txt, or the engine stops there too); that is how factions fight differently.
Rome has `testudo`, `heavy_chariots` and its own purposes; Medieval II has `monster`, `main_line`
and block rotations.

## TWIT tools

| Job | Tool |
|---|---|
| What is there and who uses it | `twit_ai_overview`, `twit_ai_cai_label` |
| What a label decides | `twit_ai_cai_explain` (one situation), `twit_ai_cai_survey` (a spread), `twit_ai_cai_compare` |
| Presets and personas | `twit_ai_presets`, `twit_ai_cai_build`, `twit_ai_assign` |
| Change a label | `twit_ai_cai_edit` (add, remove, move, set, scale, shift, target, rename), `twit_ai_cai_copy`, `twit_ai_cai_remove`, `twit_ai_cai_globals` |
| Start or rescue a file | `twit_ai_cai_new`, `twit_ai_cai_import_retail` |
| Share between mods | `twit_ai_profile_export`, `twit_ai_profile_import` (remap faction names) |
| Battle settings | `twit_ai_bai_settings`, `twit_ai_bai_show`, `twit_ai_bai_set` (values, preset, fill_difficulties) |
| Battle profiles | `twit_ai_bai_profile_export`, `twit_ai_bai_profile_apply` |
| Formations | `twit_ai_formations`, `twit_ai_formations_edit` |
| descr_ex switches | `twit_ai_descr_ex` |

What stays unproven offline: how a label plays (the situation numbers come from the running
campaign), and every battle setting. Give the user an in-game check for each change.
