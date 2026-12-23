# Testing mod and engine changes

## The matrix approach (REX/M2EX Feature Testing Hub)
- `matrix.json` lists **builds** (commit, engines, date, label, feature tags) and **packs**.
  The public hub keeps packs private; only the framework and build list are public.
- A pack lives at `mods/<engine>/<pack-id>/pack.json`: `id`, `engine`, `status`,
  `install` (`overlay` = copy into an existing mod; `modfolder` = a complete mod),
  `requires_build_features`, and `tests` (each a `name` and an `expected` result).
- Statuses: `passed`, `failed`, `needs-test`, `planned`, `blocked`. Report results as
  PASS / FAIL / PARTIAL / BLOCKED (could not run).
- **Passed** needs all of: the exact engine build hash, the pack id, the expected pass
  condition, a readable `system.log.txt`, and a screenshot where the result is visual.
  Compile-only results belong in build notes, not the matrix.
- `rex_testhub check --game-dir DIR` (or `python tools/rex_check.py --game-dir DIR`) reads the
  exe's build stamp and lists packs whose required features that build has.
  `twit engine status GAME` does the same stamp read with the hub's matrix.
- Privacy: redact user names, home paths, machine names and IPs; never post `.dmp` files or
  game data publicly.

## Levels of evidence (say which one you reached; never round up)
1. **Offline check**: `twit check`/`twit triage` with `--base-data`, project validators,
   the hub's `rex_data_lint.py` (REX/RTW data) and `rex_feature_scan`. A check that lists
   `files_not_found` did not run every rule.
2. **Editor load**: the files open in an editor (TWIT's Map page or `studio_open`, M2EX Studio). Proves the files parse
   for that tool, not for the engine.
3. **Map compile**: with `map.rwm` deleted, the game rebuilds it on the next campaign load
   (slower first load). Needed after region, resource or map changes.
4. **Faction select**: front end reached and the campaign's faction list shows the factions.
   (The headless *main menu* marker, `phase ProcessInit -> DataBuild` then `FrameStats`,
   proves only the menu; no source gives a faction-select marker.)
5. **Campaign start**: log shows `phase DataBuild -> CampaignStart`.
6. **Battle**: log shows `Conflict Phase`.
7. **End turn**: the AI turns run and the player's next turn starts.
8. **Save/reload**: save, reload, end a turn again. Many bugs show only here.

The Build Tool's headless tests (`m2tw-latest-build --test-menu|--test-campaign|--test-battle|--test-all`,
Windows `M2TW-Build-Manager.cmd -TestAll`) and TWIT's port of them (`twit test-load GAME --case
menu,campaign,battle --mod mods/MOD --run`, MCP `twit_load_test` with `run`) prove levels 4-6 at
most: they check load markers, not that your event fired. TWIT's version passes a case only when
the log written after its own start shows the marker while the game still runs, stops only the
processes it started, and keeps copies of the logs; off Windows it needs a runner such as `wine`.
It has not yet run against a real `M2EX.exe` or `REX.exe`.

## Logs
- `system.log.txt`: in the game folder by default; it is **rewritten at every start**, so copy
  it before the next launch. A mod's `.cfg` may send it elsewhere (`[log]` `to = ...`; AWiTW's
  is `mods\<mod>\logs\system.log.txt`). One Build Tool tutorial says the name is now fixed and
  `log.to` ignored: unverified, so look in both places.
- Turn it up for a thin log: in the mod's `.cfg`, `[log]` section, `level = * trace`. Set it
  back after (large, slow). TWIT's new-mod template uses `level = * error`. A filter that hides
  `game.script` makes script `log` lines vanish while the event still fires.
- Crash reports: `reports\report-*.txt` (plus a `.dmp`) in the game folder.
- Launcher logs where the mod has one (AWiTW: `logs\launcher.log`).
- Script switches: M2EX `--script.selftest` / REX `-script_selftest` (self-test, then exit);
  `--script.disable` / `-script_disable` for a no-script baseline. Console: `script_status`,
  `script_reload`.
- Read: `twit log FILE` / `twit_log` (grouped, file and line); `twit triage` /
  `twit_triage` adds the last error before a crash and three ranked suspects, each with a test.

## Reproduce first
Write down: engine + build hash, mod version/branch, campaign, faction, turn, exact steps,
other mods active, new campaign or old save. Reproduce once on a clean copy before changing
anything. A player's workaround (e.g. renaming a file makes the game start) is evidence: it
names the file.

## Bisect a crash by halves (general method)
1. Keep the repro and the evidence level fixed.
2. Split the suspects in half: half the changed files (put back the base game's copy), half
   the commits (`git bisect` in the mod repo), or half the script modules.
3. Test. Keep the half that still crashes; repeat until one file, block or line is left.
4. Confirm by putting just that piece back on a clean copy. With two suspects left, test each
   alone. TWIT's suspects list gives a test per suspect for the first cut.

## Hypotheses, not causes
Until a check confirms it, a suspect is a hypothesis. For each, give a confidence (low, medium,
high) and one cheap check that would prove it wrong: a line to read, a name to grep, a value to
compare. Run the checks, cheapest first; the first suspect that survives is the cause, with the
evidence that promoted it. If none survives, say "I don't know", list what was ruled out and
what evidence would settle it (a trace log, a save, a smaller repro). Never dress a guess as a
verdict.

## Engine-side patterns a crash can show
From the M2EX developers' own crash-triage notes (m2tw repo, Dec 2026). They point at the
engine build, or at data that trips a known engine weakness; check them before longer hunts.
- **Crash before anything is logged** (empty `system.log.txt`, often with a popup): a build
  that needs AVX2 on a CPU without it. Ask for the CPU and try a build without AVX2.
- **Crash as the campaign or a custom battle starts**, with tile, region or climate lookups in
  the report: something placed outside the map or on an invalid tile. Run `twit check` (the
  `strat.*` position rules) and fix with `studio_fix`.
- **An index of 4294967295 (0xFFFFFFFF)** in the report: a "none" value (-1) used as an index,
  usually a name the engine did not find (a faction, unit or type). Grep for the name that does
  not match.
- **A read at address 0** in an accessor: something referenced but never set up, such as a
  missing record or entry.
- **Crash while a save loads**: a save from another mod version or engine build;
  `twit_saves_info` shows which made it.
- **33 or more factions and per-faction glitches**: a known engine-side weakness in older
  builds. Check the build with `twit engine status GAME` and report it with the build date;
  data edits will not fix it.
A fix to one engine's files or scripts: check the other engine's twin (M2EX and REX keep
separate scripts) and fix it too, or say why it is exempt.

## After a fix: regression checks
- Re-run the offline checks; the diff should touch only the lines meant (`diff`).
- Re-run the original repro at the level it failed, then the levels above it, ending with
  save/reload/end turn.
- A repair that rewrites files must be safe to run twice (second run changes nothing) and must
  not overwrite a newer file with an old backup.
- Shared engine code: test both REX and M2EX.
- State plainly what was not run (no game here, no Windows build, not in game).

## Packaging and verifying a hotfix
- One folder per fix, numbered; each with an INSTALL.txt: what it fixes, the cause, numbered
  install steps, how to check it worked, how to undo, and whether it needs a **new campaign**.
- Keep player files (drop into an install) apart from build sources and patches.
- Patches: `git format-patch` series on the branch they belong to; apply with
  `git am <folder>\*.patch`. A series exported for another branch differs; don't mix series.
- Verify the zip before handing over: `unzip -l` (only the intended files), SHA-256 of each
  file against the build output, and no stale copies (a loose folder can drift from the zip).
  Engine packages: SHA-256, `7z t` integrity, commit stamp, app id, `.xdb` present.
- Give the hash of what was shipped in the notes; mark untested parts as test builds.

## Sources and credit
Adapted and summarised from: REX/M2EX Feature Testing Hub (README, MATRIX, matrix.json,
docs/TEST_PACK_FORMAT, docs/PRIVACY, tools docs, issue form) and M2TW Build Tool (README,
engine-modding tutorials 05, 06, 08), both by unlimited-fun-ship-it (Warrior_Queen),
CC BY-NC-SA 4.0 + source availability; TWIT `gamelog.py`, `diagnose.py`, `modnew.py` and the
AWiTW 0.9.2 hotfix packages (Ian's/our own work).
