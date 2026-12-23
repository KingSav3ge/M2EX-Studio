---
description: Check that TWIT and the twit-agent tools are reachable, and say what to fix if not
---
Check this plugin's setup and report in plain words, one line per item, what works and what to fix:

1. Call `twit_about` (full name `mcp__plugin_twit-agent_twit__twit_about`). If it answers, give the TWIT version. If the tool is missing, run `twit about` and `python -m twit about` in the shell and report which works. If none works, explain: TWIT must be installed (run TWIT.bat once, or `pip install` the TWIT folder), and the `TWIT_PYTHON` environment variable must point at the Python that has it (for TWIT.bat: `<TWIT folder>\.venv\Scripts\python.exe`), then Claude Code restarted.
2. Call `twit_engine_doctor` and summarise whether this machine can build the engines.
3. Say whether the map editor's `studio_*` tools are present (`mcp__plugin_twit-agent_twit__studio_open` and the rest). TWEX 0.5 and later serves them itself when numpy and Pillow are installed in TWIT's Python (`pip install "twit-studio[map]"`; TWIT.bat installs them). They are needed only for map and campaign-object work.
4. Say whether the plugin's edit guard ran this session (it needs the same Python; it is optional).
Change nothing.
