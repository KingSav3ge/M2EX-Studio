# TWEX 0.9.0: the gaps filled

Asked by Ian on 2026-12-20 ("Build them into TWEX"): build in what TWEX 0.8.2's README listed under
"What is not here yet", from the tools those rows named. Every row that could be done without a Windows
PC is now covered. The TWEX Agent is 1.4.0 to match.

## Archives and compiled text

- **Compressed archives.** `archive build` (and `twex_archive_build`) now LZO1X-compresses each 64 KiB block
  of a Medieval II `.pack`, as the game's own packs are, and keeps a block stored when compressing gains
  nothing. The encoder is new (`formats/lzo.py`), written from the LZO1X format the decoders read; every
  block is decoded again before it goes in, and the tests check its output against both of TWEX's decoders
  and the reference minilzo library (python-lzo). A `.pack` v4 gets zstd when Python has it (3.14, or the
  zstandard package), else it is stored; Rome's `.pak` has no compression. `--store` (or `compress: false`)
  writes the 0.8 way. On text the archives come out at about half their old size or less (13% to 47% on the folders of
  text TWEX itself ships); pack.exe's encoder may do somewhat better.
- **Writing `.strings.bin`.** `archive strings-build` (`twex_strings_build`, the Archives page) compiles a
  mod's strings `.txt` into the `.txt.strings.bin` the engine also reads. Written from the engine's own
  string table reader (read for facts): version 0x08000002 with tag and value per entry, or 0x08000001 (by
  position) for the five tables the engine reads that way (shared, tooltips, battle, strat, battle_ed). The
  `.txt` is read the way the engine reads it (`{tag}value`, `¬` and `#` comments, `\n` escapes). The engine
  reads a `.bin` only where the same folder has no `.txt` of that name; the result says so.

## Checks that read the game's packs

`Mod` (and so `check`, `triage`, the simulator and every reader) now finds a file the mod and base data
don't have loose in the archives the game reads: the mod's own `packs` folder, then the game's `packs`
(the base data folder's, or the game the mod sits in under `mods`). Each such file is unpacked once into
TWEX's settings folder (`pack-cache`) and read from there. Findings show it as `(pack data_0.pack) data/...`,
and `check` lists them under `read_from_packs`. `TWEX_PACKS=0` switches it off. The packs are read with
M2EX Studio's pack reader, as the Map page reads them.

## Ian's M2EX Script Templates, and their three checkers

- The 67 templates (with the panel kit's renderer, the docs, campaign script patterns and data templates)
  ship in `src/twex/script/templates`, copied unchanged from KingSav3ge/M2EX-Script-Templates (MIT, commit
  5a7cadd). `script templates` lists them with what each does and which others it needs (worked out from
  their NEEDS lines and the root names each defines); `script template NAME` shows one (or a document:
  load_modules, ui_main_patch, edct_patterns, notes, guide, ...); `script template-add GAME NAMES` plans
  them and everything they need into `GAME/script/modules`, with the renderer when the panel kit is in,
  and says what is left to do (data tables, prefixes, the ui/main.nut change, which start in dry run).
- `script lint PATH` runs the three checkers (pitfalls, lint, freevars), ported from the templates' tools
  as functions. On all 68 shipped `.nut` files the ported pitfalls and freevars report exactly what the
  originals report. Run on the templates themselves they point at six lines worth a look (two
  `hasSeaAccess`, three `::campaign.`, one `.find(`), all inside guarded or fallback code.
- MCP: `twex_script_templates`, `twex_script_template`, `twex_script_template_add`, `twex_script_lint`.
  Window: the new **Script templates** page.

## Test packs and the feature scan (Warrior_Queen's testing hub)

- `testpack new|check|list|install|report` work with packs in the hub's `pack.json` format: make one (overlay
  or modfolder), check it (fields, the folder its install mode needs, files that look like game assets), list
  the packs under a folder and, with `--game-dir`, which the installed build can run (every feature a pack
  needs is among the build matrix's features for that build), install it into a mod as a save plan (undo
  takes it out; the hub's installer left `.bak` files), and fill in the hub's test-report form as text to
  paste. Nothing is sent anywhere.
- `features MOD` is the hub's feature scanner rewritten in Python with the same rules and its catalogue
  (`vendor/data/features.tsv`, carried unchanged).
- MCP: `twex_testpack_new`, `_check`, `_list`, `_install`, `_report`, `twex_feature_scan`. Window: the new
  **Test packs** page.

## The M2TW Build Tool's engine modding, branches and remote builds

- The Build Tool's engine-modding modules are carried unchanged in `vendor/m2tw_modding` (fourteen files,
  commit 4f1bc8d) and TWEX's `engine/modding.py` restates its `m2tw-modding` command line around them.
- `engine mod-catalog|mod-validate|mod-render|mod-apply`: event drafts checked against both games'
  vocabularies and turned into campaign script, Squirrel or Lua; `mod-apply` puts them in a mod.
- `engine edit-data` (exact data edits) and `engine trigger-add` (trait and ancillary triggers).
- `engine add condition|edb-condition|script-command|squirrel-api|event`: an addition to the engine
  source, shown first; with `--save` committed to a branch of the bare branch repository (never pushed).
  Tried on Ian's engine fork at 51f3291: all five kinds committed cleanly to a local test branch (in a
  scratch copy, deleted afterwards; nothing pushed). Building the branch still needs Windows with Visual Studio.
- Everything that writes into a mod goes through TWEX's save plan: the Build Tool's code runs on a scratch
  copy of the files it reads, and TWEX plans what it wrote, so it is a dry run until save, backs up into
  `.twex/history` and undoes, instead of the Build Tool's own `.m2tw-build-manager/backups`.
- `engine branches|branch-repo|branch-new|branch-checkout`: the branch repository and its branches as git
  commands, shown, then run with `--run`.
- `engine remote-build SOURCE HOST`: the Build Tool's VM pipeline as a plan over SSH: bundle the branch,
  copy it to the Windows machine, unpack it, `py build.py ... --build --pack` (or MSBuild through TWEX
  there), copy `REX.7z` / `M2EX.7z` back and hash them. `engine vm-check` says which VM managers and SSH tools
  the computer has. TWEX never makes or starts a virtual machine.
- MCP: 13 `twex_engine_*` tools. Window: the new **Engine edits** page.

## Also

- 108 `twex_*` MCP tools (84 in 0.8.2). The window has three more pages; the Archives page has the
  compression switch and the `.strings.bin` compiler.
- The TWEX Agent 1.4.0: the tool map covers every new tool and command; twex-script-author uses the
  shipped templates and `twex_script_lint`; twex-engine-builder adds to the engine on a branch and
  builds over SSH; `twex-coverage.md` drops the rows this release closes.

## Still not here

- The Rome HUD mock-up: the HUD's places are fixed inside the game's exe. Warrior_Queen's UI editor.
- Making or starting the Windows build VM, and merging branches: the Build Tool (`m2tw-vm-setup.sh`,
  Branches tab).
- Running several test packs in one batch: the hub's `rex_testhub batch`.

## Tested

659 tests pass, 18 skipped, on Linux with PySide6 6.12.1 (window tests included); 32 are new in
`tests/test_090.py`. Not run on Windows, against a real game archive written by TWEX, or in the game.
`remote-build` has been planned in the tests, not run against a Windows machine.
