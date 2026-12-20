# TWEX 0.4.0: a launcher and a window for people

TWEX is now usable by people as well as by AI: double-click to open it on Windows, and every
tool is in the window.

## New

- **Name.** The tool is now *Total War Expanded: Engine & Mod Build Tool* (TWEX), in the code
  (`twex.PROJECT`), the command line, the MCP server, the window, README, NOTICE and LICENSE.
- **`TWEX.bat`**: double-click to open the window. The first run sets up TWEX's own Python
  environment in `.venv` (`launcher/twex_launch.py`, standard library only); later runs open
  at once. Also `--repair`, `--cli ...` and `--mcp`, and a mod folder dropped on it.
- **`packaging/`**: a PyInstaller spec and `build_exe.bat` that make `dist\TWEX\TWEX.exe`
  (the window) and `twex.exe` (command line and MCP server) for people without Python.
- **The window, rewritten** (`src/twex/gui/window.py`): eleven tabs that reach every command,
  with folder and file pickers, forms in place of JSON (the campaign edit builder, check groups,
  fix ticks, simulator options), readable results with the raw data one tick away, Save
  report, Recent mods, settings remembered between runs, and long jobs off the window's
  thread. The preview, save-with-backup and undo flow is unchanged.
- **`twex play MOD [--start]`** (`actions.play`): how the game starts a mod, and starting it.
- **`twex-window`**: a console-less entry point for the window after `pip install`.
- **`src/twex/readable.py`**: the readable text for every result, moved out of `cli.py` (the
  CLI still has the same `_text_*` names) and a `render()` that picks the layout from the data.

## Tests

`tests/test_gui_tools.py` (every window tool, and a test that every CLI command has a place in
the window) and `tests/test_launcher.py`. The earlier window tests now run instead of skipping
when Qt's system libraries are present.

## Where the old name is still used

- The Python distribution is still called `twex-studio` (`pip install twex-studio`,
  `pyproject.toml`'s `name`), so existing installs upgrade in place. The command stays `twex`.
- `HANDOFF.md`, `CHANGES-rovdyr-agents.md` and the docs that record what was done with
  0.3.0 (`docs/WALKTHROUGH.md`, `docs/FIELD_NOTES.md`, `docs/FEATURE_MAP.md`, `docs/PLAN.md`)
  keep their wording, because they describe that version.
- "M2EX Studio" in the credits is a different project (KingSav3ge's map editor) and stays.
