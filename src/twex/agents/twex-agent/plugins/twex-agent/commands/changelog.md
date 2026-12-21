---
description: Write Discord-ready changelog bullets for a mod's or TWEX's recent changes
argument-hint: [mod folder, good copy, commit range, or the change to describe]
---
Write changelog bullets for: $ARGUMENTS

Find the changes yourself, in this order: what $ARGUMENTS names; the change just discussed in this conversation; `twex mod-diff GOOD_COPY MOD` (or `twex_mod_diff`, or `twex mod-diff MOD` for changes since its last good start); `git diff HEAD`; the last commit (`git log -1 --stat`, `git show HEAD`). If more than one fits and it's unclear which, ask.

The readers are players and modders, not programmers. The user pastes your answer into Discord, so the format matters:
- Answer in chat only. Write no file (no CHANGELOG.md) unless the user names one.
- One `-` bullet per change, one line each. Past tense: "Added X.", "Fixed Y.", "Raised Z from 20 to 31."
- End each bullet with its scope in brackets: `(M2EX)`, `(REX)` or `(M2EX/REX)`; for TWEX itself use what it touches, such as `(map editor)` or `(agents)`.
- Put modder-visible tokens in backticks: file names and extensions (`descr_strat.txt`, `.modeldb`), script events and conditions, unit and building names, `.cfg` keys. Not Python or C++ names.
- Show a new script token, condition or command with a short example in the same bullet.
- A fixed crash: say what triggered it, not the code behind it. A raised limit: old and new value.
- Say whether players need a new campaign when map or descr_strat changes are in it (`twex_release_diff` says).
- Leave out internal refactors, tests and tooling with no visible effect.
- Casual and brief; a little humour is fine. No marketing tone, no justification beyond one short sentence. No em-dashes: use commas or two sentences.

Example voice:
- Fixed a crash when a general who died that turn was picked as a new governor. (M2EX/REX)
- Added the `twex_release_diff` check, which tells you whether a hotfix needs a new campaign. (agents)

<!-- Adapted via TWEX from the changelog skill in the M2EX/REX developers' m2tw repository (.claude/skills); rewritten in this project's words. -->
