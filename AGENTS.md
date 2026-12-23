# twit: quick guide for assistants

Use the MCP tools (`twit mcp`) or the CLI. Both return JSON and call the same functions.

## Rules

- **Writes need save.** Tools that change files return a plan unless `save` is true (`--save`
  on the CLI). Show the plan, then save. Every save is backed up; `twit undo FOLDER ENTRY` takes
  it back.
- **Work on a copy** (`twit copy MOD DEST`) unless the user named the mod to change.
- **Base game in archives?** Medieval II keeps its files in `data/packs/*.pack`. Unpack the
  text once (`archive extract BASE GAME/data/packs/*.pack --match "*.txt,*.xml" --save`) and
  pass that folder as base data.
- **Give base data.** `MOD` is the folder with `data` inside. A mod holds only what it changes:
  pass `--base-data GAME` so references into the game's files are followed. `check` lists
  `files_not_found`; rules for those files did not run, so don't report such a mod as clean.
- **M2EX and REX differ.** Pass `--game m2ex|rex` when detection returns an empty game.
  `twit games` shows the differences, including how each starts a mod.
- **The simulator is a model, not the engine.** Read `parts` and `assumptions` in every result,
  compare runs with each other, and use `sim batch` for balance questions. `--without fleets,family`
  switches parts off.
- Exit codes: 0 done, 1 a problem with the mod (or findings of error and above), 2 bad
  arguments. Errors are JSON on stderr.

## Commands

```
twit check MOD --base-data GAME [--only strat factions units models buildings refs map script files ai lighting texture] [--baseline GOOD_COPY]
twit triage MOD --base-data GAME [--log system.log.txt] [--baseline GOOD_COPY|none]
twit mod-diff GOOD_COPY MOD [--base-data GAME]   # what changed: files, units, regions, settlements, factions
twit mod-diff MOD                             # since its last good start
twit last-good MOD [--take]                   # the snapshot kept when a start reached the campaign map
twit fix MOD all [--save]                     twit fix MOD --list
twit stats [MOD] [--days N]                    # how TWIT's runs went; each mod's open, new and solved issues
twit history FOLDER                           twit undo FOLDER ENTRY
twit campaign MOD                             twit detect MOD
twit strat ops                                twit strat edit MOD '<json ops>' [--adopt] [--save]
twit new mod PARENT NAME --game m2ex|rex [--base-data GAME --from-campaign NAME] [--script NAME] [--save]
twit script events|conditions [WORD] --game G twit script compare [events|conditions]
twit script api [WORD] [--class C] [--api-file PATH|m2ex|rex --engine-source DIR]
twit script api-diff A [B]                    # each: a path, shipped, m2ex or rex
twit script convert SRC --game G [--out FILE | --mod MOD --save]
twit script new MOD NAME [--kind module|plugin] [--save]      twit script check MOD
twit engine doctor | source DIR | plan DIR [--game G --config C --package] | status GAME | install PACKAGE GAME [--save]
twit agents list | plugin FOLDER [--save]     twit agents install PROJECT [--only NAMES] [--save]
twit log system.log.txt                       twit sim run|batch MOD [--turns N --runs N --overrides JSON]
twit sim diff MOD --against COPY | --overrides JSON           twit port-report MOD --to m2ex|rex
twit archive list FILE [--match "*.txt"]      twit archive extract DEST FILE... [--match PATTERNS] [--save]
twit archive build FOLDER OUT [--format pack3|pack4|pak0|pak1 --prefix data --store] [--save]
twit archive strings FILE.strings.bin [--out FILE.txt] [--save]
twit archive strings-build FILE.txt [--style auto|hashed|enumerated] [--save]
twit script templates [WORD] | template NAME [--source] | template-add GAME NAMES [--save] | lint PATH
twit features MOD [--used]                    twit testpack new|check|list|install|report ...
twit engine mod-catalog|mod-validate|mod-render|mod-apply ...   # event drafts (the Build Tool's modding)
twit engine add condition|edb-condition|script-command|squirrel-api|event DRAFT --repo BARE --branch B [--save]
twit engine edit-data MOD PATCH [--save]      twit engine trigger-add DRAFT MOD [--save]
twit engine branches|branch-repo|branch-new|branch-checkout ... [--run]
twit engine remote-build SOURCE user@host [--branch B --config C] [--run]   twit engine vm-check
twit test-load GAME [--game G --case menu,campaign,battle --mod mods/MOD --runner wine] [--run]
twit engine build DIR [--method build.py|msbuild ...] [--run]
twit ui sprites|layout FILE                   twit ui set-sprites|set-layout FILE '<json edits>' [--save]
twit map info|tools|render|check|signed-check MOD ...
twit map edit MOD '[{"tool": "studio_paint", ...}, ...]' [--save]
twit ai overview|label|explain|survey|compare|presets MOD ...   # campaign AI: read and compare (docs/AI.md)
twit ai build|assign|edit|copy|remove|globals|new|import-retail|profile-export|profile-import MOD ... [--save]
twit ai bai-settings | bai|bai-set|bai-profile-export|bai-profile-apply|formations|formations-edit|descr-ex MOD ... [--save]
twit anim overview|types|type|find|slots|pack|pack-skeleton|script MOD ...   # battle animations (docs/ANIMATION.md)
twit anim cas|pose|compare CLIP.cas            twit anim cas-edit CLIP.cas '<json ops>' [--save]
twit anim edit MOD '<json ops>' | fix-options MOD | unpack FOLDER DEST | pack-build MOD [--save]
```

## The map editor (studio_* tools)

M2EX Studio's editor is part of TWIT (`twit.studio`). Over MCP its tools keep the Studio's
names (`studio_open`, `studio_paint`, `studio_plan_save`, `studio_save`, ...), so notes written
for M2EX Studio, which TWIT replaces, still apply. Open one mod with
`studio_open`; edits are undo steps in memory; `studio_plan_save` lists the files; `studio_save`
writes them with a backup in the mod's `.twex/history`, which `twit_undo` also takes back. On the
command line, `twit map edit` runs the same tools as data and saves once with `--save`. Don't edit
a mod with these while a person has unsaved work on it in TWIT's Map page.

- **Load tests and builds run programs.** `test-load` and `engine build` show the plan; only
  pass `--run` (`run: true`) when the user asked for a test or a build.

## Typical jobs

- **"Why won't my mod load?"** `triage` (it compares with the mod's last good start when TWIT kept one, or
  `--baseline` names the last version that started: findings it has too are marked and left out of
  what to do first; `mod-diff MOD` lists what changed since), fix the fatal findings first, `fix all` for the ones
  with a fix code, then the rest by hand at the file and line given. For a crash, start from
  `diagnosis.last_error`, then `diagnosis.suspects`: run each one's test before changing anything.
- **"Set up agents for a mod project."** `agents install PROJECT` shows the plan, `--save` writes
  the TWIT Agent's `.claude/agents/twit-*.md` (the lead, `twit-modder`, and its helpers) and its
  skill in `.claude/skills/twit-modding`. For its commands and edit guard, `agents plugin FOLDER
  --save` writes the whole plugin to add to Claude Code.
- **"Change the campaign."** `strat ops` for the operations, `strat edit` without save to see
  the plan, then with save. A result that would not read cleanly is refused whole.
- **"Did my change unbalance it?"** Edit a copy, then `sim diff MOD --against COPY --runs 50`.
- **"Start a mod."** `new mod` with `--from-campaign`, then `check` with the same base data.
- **"Does REX have this?" / "What would porting take?"** `port-report MOD --to rex`, `script compare`, `script api-diff m2ex rex` with an engine
  source checkout (or TWIT_ENGINE_SOURCE set).
- **"Does it still load?"** `test-load GAME --mod mods/MOD --case menu,campaign --run` on the
  user's machine, when they asked; read each result's `detail` and `last_log_lines`.
- **Engine work.** `engine source` and `engine plan` list what a build needs and the commands;
  they run nothing; `engine build --run` builds. The engines build on Windows with MSVC only. The engine source is private:
  never copy it into a mod, this repository or a report.
