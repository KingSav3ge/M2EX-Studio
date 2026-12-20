# Local Codex installation

The TWEX MCP server is named `twex`. Invoke `$twex-setup` to check it.
The bundled command-line fallback is

`@@ROOT@@\twex.cmd`

For example, run it in PowerShell with

`& '@@ROOT_PS@@\twex.cmd' about`

The server and CLI use the private Python runtime in the same bundle.
The map tools also require NumPy and Pillow in that runtime. The setup
workflow reports whether `studio_open` is available.

## Hand edits

The Codex hook backs up eligible mod files before an `apply_patch` edit.
It blocks hand edits of `descr_strat.txt`, `battle_models.modeldb`,
`descr_font_db.txt` and `descr_font_db_ex.txt`
unless the mod root contains `.twex-codex-hand-edit.json` with the current
session ID and the exact mod-relative paths. Use TWEX's planned operations
where available. If a hand edit is necessary, explain why and obtain the
user's explicit approval before creating the record. Remove the record
after the approved edit. The hook reports the session ID in its denial.

The record has this shape

```json
{"session_id": "CURRENT_SESSION_ID", "paths": ["data/world/maps/base/descr_strat.txt"]}
```

Backups are stored in the mod's `.twex-agent-backups` directory, one folder
per session with an `edits.json` that lists each file the session edited or
created. `twex_history` lists the session with an id starting `agent-`, and
`twex_undo` with that id restores the files and removes the ones the session
created. Tell the user that id after hand edits.
The hook covers supported patch edits. Shell commands and other tools can
change files without invoking it, so keep the TWEX plan, save and undo
workflow for those operations.
