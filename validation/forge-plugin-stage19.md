# Stage 19: the Forge as a Studio plugin, and the Forge inbox

Baseline: `7d5b7d7` (stage 18, committed unchanged on `claude/forge-plugin`;
its parent is `c5da3ac70f87b3fff9c70ae619920e280b2c53b7`).

Windows 11, the modding library's Python 3.12 (`Runtime/python`),
PySide6 from `vendor`, `QT_QPA_PLATFORM=offscreen`; no SciPy.

| Check | Result |
| --- | --- |
| Baseline full suite (stage 18, this machine) | 239 run: 233 pass, 3 skipped, 3 errors (no SciPy) |
| Final full suite | 280 run: 274 pass, 3 skipped, 3 errors (the same, no SciPy) |
| New tests | test_plugins 7, test_forge 22, test_forge_inbox 12: all pass |
| Real hosted Forge snapshot (`FORGE_SNAPSHOT`, exported 2026-11-14T22:52:48Z) | 391 board rows and 366 registry rows imported |
| Forge 0.6.0 map companion (`FORGE_COMPANION`, Node 26.13.1) | `plan` and `apply-copy` accepted a Studio-exported map changeset; its edited TGA's SHA-256 equals the changeset's output |
| `run.py --forge-inbox` (subprocess, temp config) | dry run writes nothing; `--apply` saves with a History entry |
| `python -m compileall -q m2studio tests run.py` | Passed |

`forge-plugin-stage19-tests.txt` is the full verbose log.

What this shows: the Studio reads and writes the Forge's two changeset
formats the way the Forge's own companion does, takes Codex's records in,
applies changesets only to unchanged files and always through its own
backup, History and undo.

Not shown: a changeset made in the hosted Forge's browser editors (the
companion carries the same validation code, but no browser export was
available); Codex writing a package; interactive Windows use; a DLVA-sized
map through the inbox; anything in the game.
