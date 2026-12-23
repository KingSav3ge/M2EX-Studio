## Codex integration

Use the `twit` MCP server. Codex prefixes its tool names with the server name.
If the server is unavailable, invoke `$twit-setup` and use the local CLI
launcher described in [local-install.md](references/local-install.md).
The `twit agents install` and `twit agents plugin` commands generate Claude
resources. This Codex installation already provides its own skills and agents.

For delegated work, use the installed `twit-modder` lead and the named
`twit-*` specialists when the user requests delegation or the task warrants
the workflow described by the lead. Keep edits coordinated in one owner.
Use the hook's backup for hand edits. If a critical hand edit is necessary,
explain the reason and obtain the user's explicit approval before creating
the exact session approval record described in local-install.md.
