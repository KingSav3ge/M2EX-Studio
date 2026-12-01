# Stage 18 selection and desktop/plugin context

Source baseline: `c5da3ac70f87b3fff9c70ae619920e280b2c53b7`.
Proposal branch: `codex/selection-inspection`.

Python 3.12.14, NumPy 2.3.5, Pillow 13.0.0, PySide6-Essentials 6.12.0,
SciPy available; Linux with `QT_QPA_PLATFORM=offscreen`.

| Check | Result |
| --- | --- |
| Baseline full suite | 209 passed, 7 skipped, 34 subtests |
| New model and Qt selection tests | 23 passed, 5 subtests |
| Final full suite | 232 passed, 7 skipped, 39 subtests |
| `python run.py --check` | Stage 18, Python/dependencies/Qt available |
| `python -m compileall -q m2studio tests/test_inspection.py tests/test_selection_window.py` | Passed |
| `git diff --check` | Passed |
| Exported JSON vs integration and packaged plugin schema | Both passed (Draft 2020-12) |
| Published plugin 1.3.0 | Uploaded files read back; retained files match backup |

The same seven sample/native-DLVA fixture tests are skipped before and after
this change. The one warning is from the installed anyio pytest plugin's use
of a deprecated pytest internal alias.

`selection-stage18-tests.txt` is the full-suite log;
`selection-stage18-focused.txt` is the new tests' log.
`selection-stage18-preview.png` shows the real Qt window using the synthetic
32 x 24 two-province fixture from `tests/fixtures.py`. The associated
`selection-stage18-example.json` is the context exported from that window.
Neither is native DLVA data or evidence of a Windows/native-game run.

The plugin integrates an explicitly copied/attached selection snapshot and
the independent source-development workflow. No live editor-to-MCP transport
or remote edit/save execution was added. The App-backed Forge presentation,
OAuth binding, retained records and existing audience stay unchanged.

Windows startup, installed-mod inspection and a large native map still need
verification in the user's environment. No installed game files were changed.
