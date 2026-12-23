# The TWIT Agent (twit-agent) 1.7.4

One Claude Code plugin that mods Medieval II on M2EX and Rome on REX end to end, through TWIT.
By KingSav3ge / Ian Cameron of T!DEMarch Studios. Free, under CC BY-NC-SA 4.0 plus source
availability (see `plugins/twit-agent/LICENSE.md` and `NOTICE.md` for credits).

TWIT ships this agent (since TWEX 0.7), so the copy inside TWIT and this folder are the same
version. `twit agents plugin FOLDER --save` writes this whole folder from TWIT.

## What's new in 1.7.4

- The edit guard reads each backup back before a hand edit and stops the edit when the backup isn't right. It compares the
  session's backup again before every later edit (TWIT 1.3.5).

## What was new in 1.7.3

- The agent, its helpers, commands and tools are called twit now, as TWEX became TWIT in 1.3.4. It is a new plugin to
  Claude Code: install twit-agent and uninstall twex-agent (see "Coming from twex-agent" below).

## What was new in 1.7.2

- The page on interface files (`ui-files.md`) no longer has the campaign HUD layout numbers that came with TWIT's old view;
  the Map page shows where each part sits (TWEX 1.3.3).

## What was new in 1.7.1

- Works with TWEX 1.3.1: `twex_stats` in the tool map (how TWEX's own runs went, and a mod's open and solved issues).
- What was added since 1.7.0 went out: the twex-script-converter agent, the changelog command, hypothesis-driven
  crash triage, and the references on Rome Remastered data, the engine source and working on DLVA. An installed
  1.7.0 only picks these up now that the number has changed.

## What was new in 1.7.0

- A chain of command, at Ian's request: **twex-modder** is the Foreman; five supervisors and the
  AI lead each run a set of helpers: **twex-campaign-supervisor**, **twex-armies-supervisor**,
  **twex-ai-tuner**, **twex-presentation-supervisor**, **twex-engine-supervisor** and
  **twex-quality-supervisor**. The tree is in twex-modder.md and in TWEX's README.
- Four new helpers: **twex-sound-designer**, **twex-texture-artist**, **twex-translator** and
  **twex-battle-designer**.
- The tool map follows TWEX 1.1's gap work (176 `twex_*` tools): sounds and sound packs,
  .texture files, languages, battles, saved games, releases and hotfixes, engine .cfg settings,
  crash dumps, the engine's file catalogue and its own tools.

## What was new in 1.6.0

- The tool map follows TWEX 1.1 (176 `twex_*` tools): battle models on a clip
  (`twex_anim_model_pose`), campaign map characters (`twex_anim_strat`), skeletons.dat written and
  verified against a real pack (`twex_anim_skelpack_*`, untested until that check is clean) and the
  Blender bridge (`twex_anim_blender_*`).
- twex-animator does all four; battle-animations.md covers them.

## What was new in 1.5.0

- The tool map follows TWEX 1.0.0 (124 `twex_*` tools): battle animations (`twex_anim_*`): .cas clips
  read, previewed and changed, the skeleton files read the way the engine reads them and edited a
  line at a time, the animation packs listed, unpacked and built, and M2EX's scripted clips.
- A new helper, **twex-animator**, and the reference battle-animations.md.

## What was new in 1.4.0

- The tool map follows TWEX 0.9.0 (108 `twex_*` tools): Ian's script templates and their checkers
  (`twex_script_templates`, `twex_script_lint`), the testing hub's test packs and feature scan
  (`twex_testpack_*`, `twex_feature_scan`), the Build Tool's engine modding (`twex_engine_add`,
  `twex_engine_mod_*`, `twex_engine_edit_data`, `twex_engine_trigger_add`), engine branches and remote
  builds (`twex_engine_branch_*`, `twex_engine_remote_build`), and `.strings.bin` writing
  (`twex_strings_build`).
- twex-script-author uses the shipped templates and `twex_script_lint`; twex-engine-builder adds to the
  engine on a branch and builds over SSH.

## What was new in 1.3.2

- The tool map follows TWEX 0.8.2: the simulator has two readings of the campaign AI, the part `cai` (on by
  default) and `cai_scale` (off; `--with cai_scale --without cai`); `--with` switches on parts that are off
  by default.

## What was new in 1.3.1

- The tool map follows TWEX 0.8.1: `twex_sim_baseline` and `twex_sim_baseline_compare` (`sim baseline`,
  `sim baseline-compare`) keep and compare simulation baselines as test data, and the simulator's new part `cai`
  lets M2EX factions go to war by their campaign AI labels.

## What's new in 1.3.0

- A new name: the M2EX agent is now the TWIT Agent (`twit-agent`), and its lead and helpers are
  `twit-*`. Install it fresh; the old `m2ex-agent` plugin can be removed.
- AI work has a team of three: **twit-ai-tuner** now leads **twit-cai-designer** (campaign AI)
  and **twit-bai-designer** (battle AI), and the battle side takes its notes from the campaign
  side, so each faction's armies fight as befits that faction.
- Seven more specialists, one for each TWIT system that had none: **twit-engine-settings** (the
  engine switch files), **twit-unit-features** (dismounting, spacing, several models per unit,
  replenishment), **twit-senate-designer** (REX senates and event counters), **twit-sim-analyst**
  (the campaign simulator), **twit-ui-designer** (interface files), **twit-release-packager**
  (archives, new mods, load tests, hotfix folders) and **twit-porter** (M2EX and REX).
- A new reference, `engine-additions.md`, on what M2EX and REX added to the game's files.
- The tool map follows TWEX 0.8.1 (84 `twit_*` tools: 0.8.0's 14 new `twit_ex_*` tools and 0.8.1's two `twit_sim_baseline*` tools).

## What was new in 1.2.0

- A twelfth specialist, **twex-ai-tuner**, for campaign AI and battle AI: it reads, checks, tests,
  builds, assigns and shares AI behaviour through TWEX 0.7's 24 `twex_ai_*` tools.
- A new reference, `campaign-and-battle-ai.md`: which AI files each engine reads, how a campaign
  AI label decides, the battle settings that quietly fall back to the engine's defaults, and
  formations per faction.
- The tool map follows TWEX 0.7 (68 `twex_*` tools), with a recipe for "the AI is passive".

## What was new in 1.1.0

- The tool map follows TWEX 0.6: the map editor's 35 `studio_*` tools (M2EX Studio's editor,
  inside TWEX since 0.5) for map pixels, heights, provinces, armies, resources, forts and
  diplomacy; running builds (`twex_engine_build`) and load tests (`twex_load_test`); building
  archives and reading `.strings.bin`; Rome's sprite sheets and menu layouts (`twex_ui_*`); the
  simulator's new parts and `--without`; and the agent's own `twex_agents_*` tools.
- `twex-coverage.md` lists only what TWEX 0.6 still doesn't do, and `TWEX-FEEDBACK.md` marks what
  0.5 and 0.6 covered.
- TWEX's tests now fail if this agent names a tool or command TWEX doesn't have, or misses one it
  has (`tests/test_agent_sync.py`).

## What's in this folder

```
.claude-plugin/marketplace.json   a local "marketplace" so Claude Code can install the plugin
plugins/twit-agent/               the plugin
  agents/twit-modder.md           the Foreman: plans the job, drives TWIT, delegates, reports
  agents/twit-*.md                32 more: five supervisors (campaign, armies, presentation,
                                  engine, quality), the AI lead (ai-tuner) and 26 helpers:
                                  cartographer, strat-planner, senate-designer, sim-analyst,
                                  unit-balancer, unit-features, roster-merger, modeldb-surgeon,
                                  animator, texture-artist, battle-designer, cai-designer,
                                  bai-designer, art-director, ui-designer, sound-designer,
                                  text-localizer, translator, engine-builder, engine-settings,
                                  script-author, script-converter, porter, validator, crash-debugger,
                                  release-packager
  skills/twit-modding/            the knowledge: SKILL.md (rules, TWIT tool map, recipes) and
                                  18 references (data files, campaign and map, units and modeldb,
                                  Squirrel scripting, the API map, script conversion, engine
                                  builds, testing, UI files, AWiTW lessons, community scripts,
                                  campaign and battle AI, engine additions, engine source,
                                  battle animations, Rome Remastered and REX, working on
                                  DLVA, TWIT coverage)
  commands/                       /twit-agent:setup, check, triage, new-mod, script, changelog
  hooks/                          edit guard: backs up mod files before hand edits, and asks
                                  before hand edits of descr_strat.txt, battle_models.modeldb
                                  and the font lists; `twit undo agent-...` takes them back
  tools/selftest.py               checks TWIT, the MCP server and the guard on your machine
managed-agent/                    the same agent for the Claude Platform (Console), see its README
TWEX-FEEDBACK.md                  TWIT gaps and bugs found while building and testing this
```

## Why this shape

- **One lead agent plus specialists**, because a modding job crosses many files and each kind of
  file has its own traps. The lead keeps the whole job and the safety rules; specialists get the
  long reads (a full check, a crash, the map, the modeldb) without filling the lead's context.
  The nine data specialists follow Rovdyr's AWiTW method as TWIT already rewrote it; script
  author and engine builder are new.
- **One knowledge skill with references**, loaded when needed, so the always-on cost stays small
  (about 2,900 tokens per session for the whole plugin; `claude plugin details
  twit-agent@tidemarch-local` gives the current figure) and the knowledge can be reused by the
  Console agent as an uploaded skill.
- **TWIT as the MCP server**, so every change goes through TWIT's plan, save-with-backup and undo.
  The guard hook covers the hand edits TWIT can't make yet.
- **The map editor comes with TWIT**: TWIT's MCP server also serves M2EX Studio's `studio_*`
  tools when numpy and Pillow are installed, and the agent uses them for map pixels, heights,
  provinces, armies, resources and forts. It replaces the separate M2EX Studio plugin.

## Install on Windows

You need Claude Code and TWIT 1.3.5 or later.

1. **TWIT.** Unzip TWIT somewhere permanent, for example `C:\Tools\TWIT`, and double-click
   `TWIT.bat` once. The first run makes TWIT's own Python in `C:\Tools\TWIT\.venv`. Close the
   window when it opens.
2. **Tell the plugin where TWIT's Python is.** In PowerShell:
   ```powershell
   [Environment]::SetEnvironmentVariable("TWIT_PYTHON", "C:\Tools\TWIT\.venv\Scripts\python.exe", "User")
   ```
   Then close and reopen your terminals. (If you installed TWIT with pip into your main Python
   instead, you can skip this: the plugin falls back to `python`.)
3. **Unzip this plugin** somewhere permanent, for example `C:\Tools\twit-agent`.
4. **Self-test** (changes nothing outside a temporary folder):
   ```powershell
   & $env:TWIT_PYTHON C:\Tools\twit-agent\plugins\twit-agent\tools\selftest.py
   ```
   It should end with "All checks passed."
5. **Install the plugin in Claude Code:**
   ```powershell
   claude plugin marketplace add C:\Tools\twit-agent
   claude plugin install twit-agent@tidemarch-local
   ```
   Restart Claude Code. `/mcp` should list `plugin:twit-agent:twit` with 221 tools (186 `twit_*`,
   and 35 `studio_*` when numpy and Pillow are installed, as TWIT.bat does), and
   `/twit-agent:setup` checks everything from inside Claude Code.
   To try it without installing, start one session with
   `claude --plugin-dir C:\Tools\twit-agent\plugins\twit-agent`.

### Coming from twex-agent

The plugin was twex-agent up to 1.7.2, and Claude Code sees twit-agent as another plugin. Set `TWIT_PYTHON` (step 2;
the plugin's MCP server doesn't read the old `TWEX_PYTHON`), then:

```powershell
claude plugin uninstall twex-agent@tidemarch-local
claude plugin marketplace remove tidemarch-local
claude plugin marketplace add C:\Tools\twit-agent
claude plugin install twit-agent@tidemarch-local
```

To update later, replace the folder and run `claude plugin update twit-agent@tidemarch-local`.

## Use it

- Run a whole session as the agent, from your mod or repository folder:
  `claude --agent twit-agent:twit-modder`
- Or, in any Claude Code session, ask: "Use the twit-modder agent to ..."
- Or a command: `/twit-agent:triage <mod> <game folder> <log>`, `/twit-agent:check <mod> <game>`,
  `/twit-agent:new-mod ...`, `/twit-agent:script <mod> <what it should do>`,
  `/twit-agent:changelog [mod or change]` (Discord-ready release bullets).

Always give it the base game folder (or text unpacked from the game's `.pack` files): a mod only
holds what it changes, and TWIT can't follow the rest without it.

## What was tested, and what wasn't

Tested for 1.3.0 (Linux, TWEX 0.8.0 from its work folder): `tools/selftest.py` passes, and
TWEX's test suite, including `tests/test_agent_sync.py`, passes. The new helpers' jobs were run
through TWEX's `twex_ex_*` tools on a copy of DLVA, not by the agents in Claude Code.

Tested for 1.2.0 (Linux, TWEX 0.7.0 from its work folder): `tools/selftest.py` passes (103 tools
served), and TWEX's test suite, including `tests/test_agent_sync.py`, passes. The ai-tuner's
jobs were run through TWEX's `twex_ai_*` tools on a copy of DLVA, not by the agent in Claude Code.

Tested for 1.1.0 (Linux, TWEX 0.6.1 from the zip): `tools/selftest.py` passes (79 tools served,
every `twex_*` and `studio_*` tool the plugin names is served), and TWEX's test suite, including
`tests/test_agent_sync.py`, passes. The sample jobs below were not run again.

Tested for 1.0.0 (Linux, TWEX 0.4.0 installed from the zip):
- `claude plugin validate` passes for the marketplace and the plugin; the plugin installs from
  the marketplace; Claude Code lists 12 agents, 6 skills and commands, the hook and the `twex`
  MCP server, and expands `TWEX_PYTHON` in its command.
- `tools/selftest.py`: the MCP server starts as the plugin starts it, serves 35 tools, every
  `twex_*` tool the agents and skill name exists; the guard asks before a hand edit of
  `descr_strat.txt`, backs up `export_descr_unit.txt` before an edit and leaves other files alone.
- Three sample jobs on a small M2EX test mod, run by a Claude model following the agent's prompt
  and skill with TWEX's command line: a crash triage (found both planted faults, quoted the log
  and data lines, fixed them, checked clean, said "not yet run in game"); a campaign variant
  (planned with `new mod` and `strat edit`, rehearsed in a scratch folder, showed the diff and
  stopped for a yes); a Squirrel module (every member looked up, Ian's pitfall and lint tools
  clean, honest about what only a launch can prove). Their notes improved the prompts and became
  TWEX-FEEDBACK.md.
- A read-only check of Deus Lo Vult: Ascendance (KingSav3ge/Deus-Lo-Vult at 839c9d4, the
  2026-12-15 live snapshot), with no game or log: the agent compared it with the 12 December
  snapshot that reached a campaign and ranked the east-crop map layers as the likeliest start
  blocker (8 sliver regions left by a 3200-column crop), then 202 factions and the two-season
  clock, each with a test. Nothing in the repo was changed. That run added the "no log"
  recipe and the DLVA rows in TWEX-FEEDBACK.md.
- Aster's plague.nut and bugaj's General Titles scripts: both pass TWEX's script check and Ian's
  three lint tools; they are now worked examples in `references/community-scripts.md`.

Not tested:
- On Windows, and inside a real Claude Code session with the MCP tools connected (Claude Code
  can't sign in inside the test container, so the sample jobs used TWEX's command line, which
  returns the same results).
- Anything in the game: no Medieval II install was available.
- The Console version (`managed-agent/`): its file parses, but it was not applied.

## Keeping it in step with TWIT

When TWIT adds, renames or removes a command or MCP tool, update the tool map in
`skills/twit-modding/SKILL.md` (and `twit-coverage.md` when a gap closes) in the same change, and
bump this plugin's version in `plugin.json` and `marketplace.json` with TWIT's. TWIT's
`tests/test_agent_sync.py` fails until the tool map, the commands and the versions agree. The
agent still checks `twit_about` at the start of each job.
