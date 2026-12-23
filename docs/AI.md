# Campaign AI and battle AI in TWIT

TWEX 0.7 reads, checks and edits the files that steer the AI in M2EX and REX, and lets you build
AI for factions from presets, compare it, and carry it between mods as profiles. Everything here
is in the window (the **Campaign AI** and **Battle AI** pages), on the command line (`twit ai`)
and in the MCP server (the `twit_ai_*` tools). As everywhere in TWIT, anything that writes is a
dry run until you save, backs up every file it replaces, and can be undone from History.

What the engine does with each file was read from the M2EX engine source (Pannoniae/m2tw, commit
51f3291). TWIT names files and functions where it helps and copies no engine code.

## Which files each game reads

| File | M2EX | REX | What it steers |
|---|---|---|---|
| `data/descr_campaign_ai_db_ex.xml` | **Yes**: the only campaign AI file it reads | no | Each faction's campaign AI label: when it defends, whom it invades and how hard |
| `data/descr_campaign_ai_db.xml` (the retail name) | **Ignored on purpose** | no | Nothing. A mod that only has this file runs the engine's own AI database |
| `descr_strat.txt`: `ai_label` and the personas | label and personas | personas only | Which label a faction uses; its building and troop personas, and REX's betrayal persona |
| `config_ai_battle.xml` | Yes | no (Rome has no such file) | The battle AI's distances, timings, formations and tactics, per difficulty where the engine asks for that |
| `data/descr_formations_ai.txt` | Yes | Yes (each game with its own words) | The formations the battle AI draws up |
| `descr_ex.txt` | Yes, its AI keys | Yes, its AI keys | Dismounting, naval recruitment, siege surrender, protectorate invasions, and (REX) superfaction size |

REX keeps its campaign AI in the engine: there is no label file, so in REX TWIT works with the
personas in `descr_strat.txt` and the `descr_ex.txt` keys only. Medieval II's AI files in a REX
mod are reported as files REX doesn't read.

## How the M2EX campaign AI decides

For each other faction, every turn, the engine takes the faction's label and goes through its
`defend_decisions` and then its `invasion_decisions`. An entry applies when the situation is
within its `min_entry` and `max_entry` for every field it names (a field it doesn't name doesn't
limit it). The first entry that applies sets the attitude and the search stops there, unless the
entry has `continue="true"`, in which case later entries can add to it. Whole-number attitude
fields (`defend_priority`, `invade_priority`, `alliance_against`, `pts_*`) add up across entries;
the others are replaced. If nothing applies, the faction defends normally and doesn't invade.
After that, when it isn't already at war and has picked an invasion, the label's globals add the
two factions' strengths and clamp the priority.

So the order of entries matters as much as their contents. An entry that applies in every
situation stops everything below it from ever being read. `twit ai label` lists those entries,
and the check `ai.cai_never_reached` reports them.

The engine's own spellings are kept: `num_turns_ceasfire` (sic), difficulties `very_easy` to
`hell` (there is no `normal`; `medium` is the middle one), stances `Allied`, `Suspicious`,
`Neutral`, `Hostile`, `AtWar`. A value the engine can't read becomes `false` or `0` without a
message, and TWIT reports it.

## Seeing what a label does

- **Overview** (`twit ai overview`): the files the engine reads, every label, which factions use
  it (from `descr_strat.txt` and the campaign script), and each faction's personas.
- **Label** (`twit ai label MOD NAME`): its decisions in order, and those that can never be
  reached.
- **Explain** (`twit ai explain MOD NAME --situation '{"stance":"Hostile","target_human":true}'`):
  what it decides in one situation, entry by entry, with which entries matched and why.
- **Survey** (`twit ai survey`): how it behaves across 1,728 situations (eight fields at a few
  values each): how often it invades, at which priority, how often it turns on allies.
- **Compare** (`twit ai compare MOD --a '{"label":"x"}' --b '{"preset":"defensive"}'`): where two
  labels, presets, profiles, or labels from two mods decide differently.

## Building AI for factions

### Presets

A preset is a starting point: a set of settings that TWIT turns into a full label with defend and
invasion ladders, and personas to match. The nine presets are `balanced`, `expansionist`,
`defensive`, `opportunist`, `loyal_ally`, `zealot`, `merchant`, `horde` and `minor_power`
(`twit ai presets` shows them all).

Every preset can be tuned with these settings:

| Setting | Default | What it changes |
|---|---|---|
| `aggression` | 0.5 | How readily the faction starts and presses wars |
| `caution` | 0.5 | How much stronger it wants to be on the frontier before attacking |
| `opportunism` | 0.5 | How much it goes after neighbours already busy in other wars |
| `loyalty` | 0.7 | The chance each turn that it leaves an ally alone |
| `peace_seeking` | 0.5 | How soon it asks for peace when a war goes badly |
| `human_pressure` | 0.5 | How hard it plans attacks on a human player as difficulty rises |
| `rebels` | 0.6 | How eager it is to take rebel settlements |
| `max_wars` | 1 | How many wars it may already be in when it picks a new one |
| `early_peace_turns` | 5 | Turns at the start with no new wars except on rebels |
| `naval` | true | Naval and forced invasions may override a decision |
| `seek_protection` | false | Asks to become a protectorate when a war is hopeless |
| `hostile_religions` | none | Religions it is keener to attack (names from `descr_religions.txt`) |
| `zeal` | 0 | How much keener it is to attack those religions |
| `stalemate_peace` | 0 | (0.8.1) The chance each turn that it asks for peace in a war where neither side has the edge on the frontier |

The presets and their numbers are TWIT's own: they follow the rules the engine applies, but how
each one plays over a real campaign hasn't been measured yet. Survey and compare show how they
differ in decisions, not how they do in a game.

### Building and giving a label

```
twit ai build MOD england_ai --preset expansionist --knobs '{"caution":0.3}' --factions england
```

builds the label, puts it in `descr_campaign_ai_db_ex.xml` and gives it to England in
`descr_strat.txt` with the preset's personas (`--no-personas` keeps England's). `--rules` adds
per-faction rules at the top of the label: `rival` (attack readily), `prey` (attack when it can),
`friend` (leave alone) and `ignore` (no plans either way), each with a weight. Add `--save` to
write it. Every generated entry carries a `TWIT:` comment saying what it is for.

`twit ai assign MOD france,hre --label careful --preset defensive` gives factions a label and/or
personas without building anything. In REX it sets only the personas, mapping troop personas to
Rome's seven.

### Changing a label by hand

`twit ai edit MOD NAME OPS` takes a list of operations: `add`, `remove` or `move` an entry, `set`
a field on one, `scale` or `shift` every invasion priority (optionally only where a condition
holds), add a `target` rule for one faction, or `rename` the label. It answers with what the
change does to the label's behaviour across the survey situations, and refuses an edit that
would leave an entry the engine can't read. `copy`, `remove` and `globals` do what they say;
`import-retail` puts a mod's `descr_campaign_ai_db.xml` under the name M2EX reads; `new` starts a
file with the engine's default globals and a `default` label built from a preset.

### Profiles: sharing AI between mods

A CAI profile (`twit.cai-profile/1`, a JSON file) is one label with its notes, optionally the
personas of a faction and the label's globals. Export it from one mod and import it into another:

```
twit ai profile-export MOD_A asc_horde horde.json --personas-of mongols --save
twit ai profile-import MOD_B horde.json --as steppe_ai --remap '{"mongols":"cumans"}' --assign cumans --save
```

Faction names in the profile's rules must exist in the new mod: map them with `--remap`, or leave
those entries out with `--drop-unknown`. `--apply-globals` also takes the profile's globals.
Profiles can be compared like labels (`{"profile": "horde.json"}`).

## Battle AI

`twit ai bai-settings` lists the 253 settings the M2EX engine reads from `config_ai_battle.xml`,
with their engine defaults. `twit ai bai MOD` shows the value the engine actually ends up with for
each one, and why:

- The engine reads each value strictly. A whole number written `15.0`, a fraction written `0.5f`
  or a yes/no written other than `1` or `0` is not read, and the default applies.
- Many settings are read once per difficulty (`.../very_easy` to `.../hell`). A single value where
  the engine expects one per difficulty is ignored.
- The engine reads the first element at each path, so repeats do nothing.
- Settings the engine doesn't read at all (most often retail names that M2EX renamed) are
  listed, with the name it does read when TWIT can tell.

`twit ai bai-set MOD --values '{"gta/defend-line/formed-percentage": 75}'` sets values (null puts a
setting back to the engine's default); `--preset` takes one of `engine_defaults`, `balanced`,
`aggressive`, `cautious` and `siege_defender`, tuned with `aggression`, `missile_patience`,
`siege_defence` and `cohesion`; `--fill-difficulties medium` copies one difficulty's value to the
difficulties the file leaves out. BAI profiles (`twit.bai-profile/1`) carry settings between mods
with `bai-profile-export` and `bai-profile-apply`. The battle presets' numbers are TWIT's own too.

### Formations

`twit ai formations MOD` reads `descr_formations_ai.txt` the way the engine does. The engine
stops reading the file at the first error in a formation, so every formation after it is lost;
TWIT shows where that happens and which formations are lost. `formations-edit` sets a formation's
factions, priority and purposes, copies one under a new name, or removes one, and refuses a change
that would make the engine stop reading. The battle AI settings that name formations are checked
against the file.

## The checks

`twit check MOD --only ai` (or the Check page) runs the AI rules: the file name M2EX reads, labels
that are missing or never used, the default label, unknown fields and values, entries that can
never be reached, min above max, faction ranges; personas the engine doesn't know (an unknown
building persona silently becomes `balanced`); every battle AI value the engine can't read or
won't read; missing difficulties; formations that stop the file or that a setting names but the
file lacks. Unknown labels referenced from the campaign script are reported too.

## What wasn't tested

- Nothing here has been run on Windows or in the game. The rules come from the engine source and
  were tested on synthetic files and on Deus Lo Vult: Ascendance (a read-only copy).
- How presets and battle settings play in a real campaign or battle is not known yet.
- REX was tested on synthetic files only.
