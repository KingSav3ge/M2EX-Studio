# Stage 20: the Forge inbox reads the hosted Forge's own downloads

Baseline: `50378e0e90ab6b45c58d804f937d90cc706b0840` (stage 19).
Windows 11, the modding library's Python 3.12, PySide6 from `vendor`,
`QT_QPA_PLATFORM=offscreen`; no SciPy.

| Check | Result |
| --- | --- |
| Full suite | 290 run: 284 pass, 3 skipped (no sample mod), 3 errors (no SciPy, as before) |
| New tests (`test_forge_files.py`) | 10 pass |
| Real hosted Forge snapshot and Forge 0.6.0 map companion | Both pass (as in stage 19) |
| Real Forge handoff export (web app 0.6.1, read in the browser, not saved) | 397 board lines and 8 gate lines all in the shapes the parser expects; 397 distinct derived ids |

`forge-exports-stage20-tests.txt` is the full log.

The samples in the tests copy the Forge's shapes with made-up content.
The Python import was not run on the real 1.3 MB handoff file, because that
would have meant saving Ian's records to disk without asking.
