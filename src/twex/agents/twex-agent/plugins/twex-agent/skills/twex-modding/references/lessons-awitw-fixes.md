# Lessons from the AWiTW 0.9.2 fixes (19 Dec 2026)

Each: what broke, how it was found, the fix, how it was checked, then the rule.

1. **"March to War does nothing."** The launcher closed as soon as it asked M2EX to start,
   so a game that died at once left no trace. Fix: wait up to 20 s, report an early exit with
   the tail of `system.log.txt` (only a log written since this start), log every step to
   `logs/launcher.log`. *Rule: a launcher must never fail silently; show the log tail.*
2. **The game would not start: key file layout.** 0.9.2 appended the Modernized key set
   *after* the `mappings` section of `data/text/descr_shortcuts.txt`. Found because a player
   renamed the file and the game started. Fix: put the set among the other key sets, before
   the mappings; the launcher repairs installed copies (with a `.before_fix.bak`). Checked:
   build output and both launchers' repairs byte-identical; a second run changes nothing.
   *Rule: section order in engine text files matters; a player's workaround points at the file.*
3. **Menu still lacked the set.** The game saves only the first two key sets into the mod's
   `preferences\keys.dat`, and Options > Controls lists what that file holds. Fix: add the
   third set to `keys.dat` too (parsed in full, re-checked after writing, skipped if odd).
   *Rule: the engine may read a generated cache, not your text file; fix both.*
4. **Review found two launcher bugs.** A second press started a second M2EX; an old backup
   could overwrite a newer mod version's file. Fix: one start at a time; restore only when the
   current file is exactly what the launcher left. *Rule: review every wave; repairs must be
   repeatable and must not undo newer data.*
5. **Wrong-region units (Adrianople).** Plausible cause: 68 hidden resources against a
   64-slot limit. Real cause: the launcher's area-of-recruitment-off option. Found by a
   checker that lists which units a region offers and why. The limit check became a warning
   (limit unverified for M2EX); tags were still cut to 63 (event counters for armour lessons,
   tag codes for special places). *Rule: prove the cause before fixing; keep checks for
   unverified limits as warnings.*
6. **Spain got a Siberian town.** A colony's waiting islet was never handed back after
   landing, so a union passed it on. Fix: a turn-start script gives it to the rebels, which
   also repairs running campaigns; console check `sq ::wtwOutposts()`. *Rule: temporary
   scripted state needs a cleanup path, and fixes should heal existing saves where they can.*
7. **Merchant "target position is invalid".** 625 of 2,369 resources sat on tiles no
   character may stand on. Fix: a tool moves each to the nearest standable tile in the same
   region; delete `map.rwm`; new campaign. *Rule: data generators must follow the engine's
   placement rules; check generated data against them.*
8. **Princess marriage crash: not solved.** No log from right after the crash. A checker was
   written instead of guessing. *Rule: no log, no conclusion; ask for the log at trace level.*
9. **Release split.** Fixes that work on a running campaign went to 0.9.2.1; ones that
   need a new campaign (tags, resources, `map.rwm`) went to 0.9.2.2, which also holds all of
   0.9.2.1. *Rule: label every fix "running save OK" or "new campaign"; the label decides the branch.*
10. **Honest test status.** Every commit says what ran (Mono `mcs -langversion:5`, a stand-in
    M2EX, byte compares) and what did not (Windows `csc`, Windows, the game). *Rule: never
    write "fixed" for something not run in the game; say "not tried in game".*
11. **Package drift.** The loose launcher folder's exe differs from the one zipped; the keys.dat
    patch is `0006` in the 0.9.2.1 bundle but `0007` in 0.9.2.2, with different context;
    patch hashes differ by header (`PATCH 1/5` vs `1/8`). *Rule: ship from one built
    folder, hash what you ship, name patches by content, and use the series made for the target
    branch.*
12. **Player instructions.** Each INSTALL.txt: what it fixes, cause, numbered steps with a
    backup rename, a check, undo, a no-launcher path, and that an unsigned exe may be flagged
    by antivirus. *Rule: every hotfix ships its own undo.*

## Sources and credit
Ian's/our own work: AWiTW 0.9.2 fix patches (commit messages), INSTALL.txt and README.txt of
the 0.9.2.1 / 0.9.2.2 hotfix packages, `check_marriage.py`, `check_recruitment.py`,
`keys_dat.py`. AWiTW itself is Rovdyr's mod (Rovdyr740/World_In_Total_War). Adapted and summarised.
