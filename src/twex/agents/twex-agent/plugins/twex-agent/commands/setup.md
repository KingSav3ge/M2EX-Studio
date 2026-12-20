---
description: Check that TWEX and the twex-agent tools are reachable, and say what to fix if not
---
Check this plugin's setup and report in plain words, one line per item, what works and what to fix:

1. Call `twex_about` (full name `mcp__plugin_twex-agent_twex__twex_about`). If it answers, give the TWEX version. If the tool is missing, run `twex about` and `python -m twex about` in the shell and report which works. If none works, explain: TWEX must be installed (run TWEX.bat once, or `pip install` the TWEX folder), and the `TWEX_PYTHON` environment variable must point at the Python that has it (for TWEX.bat: `<TWEX folder>\.venv\Scripts\python.exe`), then Claude Code restarted.
2. Call `twex_engine_doctor` and summarise whether this machine can build the engines.
3. Say whether the map editor's `studio_*` tools are present (`mcp__plugin_twex-agent_twex__studio_open` and the rest). TWEX 0.5 and later serves them itself when numpy and Pillow are installed in TWEX's Python (`pip install "twex-studio[map]"`; TWEX.bat installs them). Ian's own M2EX Studio plugin can serve the same names from his PC. They are needed only for map and campaign-object work.
4. Say whether the plugin's edit guard ran this session (it needs the same Python; it is optional).
Change nothing.
