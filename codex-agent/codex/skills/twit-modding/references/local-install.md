# Local Codex installation

The TWIT MCP server is named `twit`. Invoke `$twit-setup` to check it.
The bundled command-line fallback is

`@@ROOT@@\twit.cmd`

For example, run it in PowerShell with

`& '@@ROOT_PS@@\twit.cmd' about`

The server and CLI use the private Python runtime in the same bundle.
The map tools also require NumPy and Pillow in that runtime. The setup
workflow reports whether `studio_open` is available.

## Hand edits

The Codex hook backs up eligible mod files before an `apply_patch` edit.
It blocks hand edits of `descr_strat.txt`, `battle_models.modeldb`,
`descr_font_db.txt` and `descr_font_db_ex.txt`
unless the mod root contains `.twex-codex-hand-edit.json` with the current
session ID and the exact mod-relative paths. Use TWIT's planned operations
where available. If a hand edit is necessary, explain why and obtain the
user's explicit approval before creating the record. Remove the record
after the approved edit. The hook reports the session ID in its denial.

The record has this shape

```json
{"session_id": "CURRENT_SESSION_ID", "paths": ["data/world/maps/base/descr_strat.txt"]}
```

Backups are stored in the mod's `.twex-agent-backups` directory, one folder
per session with an `edits.json` that lists each file the session edited or
created. `twit_history` lists the session with an id starting `agent-`, and
`twit_undo` with that id restores the files and removes the ones the session
created. Tell the user that id after hand edits.
The hook covers supported patch edits. Shell commands and other tools can
change files without invoking it, so keep the TWIT plan, save and undo
workflow for those operations.
