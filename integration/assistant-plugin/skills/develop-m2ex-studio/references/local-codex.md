# Connect the local Studio engine to Codex

Use the **Stage 22** package or this rebased branch. The earlier Stage 21
Codex ZIPs are superseded: copying their complete source over Stage 22 would
remove the campaign tools. Do not install those older archives over a newer
Studio checkout; merge newer source work rather than replacing it.

This connects Codex desktop/CLI running on the same PC as Studio to the
existing Stage 22 engine, including its campaign tools. It does not depend on Codex discovering
`mcpServers` in an assistant-plugin manifest. It does not connect the hosted
website to Windows or share an unsaved Qt window's document.

## Windows setup

1. Put this source update in `tools\M2EX-Studio`, retaining the existing
   `config`, `vendor`, `wheels` and mod folders. If there are newer local source
   edits, use the separate complete source ZIP in `tools\M2EX-Studio-Codex`
   instead. Both locations find `..\..\Runtime\python\python.exe`.
2. Double-click **Connect Codex.cmd**. It uses the library's Python, falling
   back to `python` on PATH. NumPy and Pillow must already be available to that
   Python. Configuration merging needs Python 3.11+ (or an existing `tomli`
   installation on older Python); setup installs no dependencies.
3. Setup first launches the real MCP process and verifies its identity, all 35
   tools and unopened session. Only then does it add `m2ex-studio` to
   `%USERPROFILE%\.codex\config.toml`, or the configured `CODEX_HOME` location.
   It backs up an existing file, preserves its other settings, and writes
   atomically. Running again is harmless. A conflicting manually registered
   `m2ex-studio` is refused rather than overwritten. Review it with
   `codex mcp get m2ex-studio` and remove that entry if you intend to replace it.
4. Restart Codex or start a new session. In Codex's MCP settings, find
   **m2ex-studio**. Ask: **Use the local m2ex-studio server to run studio_status
   and list the provinces in this disposable mod: [full folder path].**
   A `studio_status` result should identify `2.0.0-stage22`; before opening a
   mod it reports `open: false`. Tools may be displayed with a server prefix.

You can also use the existing launcher from a terminal:

```bat
"M2EX Studio.cmd" --setup-codex
"Check Codex.cmd" "C:\path\to\disposable mod"
```

**Check Codex.cmd** runs the diagnostic without installing anything. Its
optional mod argument opens that mod read-only. It uses temporary Studio
settings and never saves or edits the mod. A successful diagnostic proves
the Python server, not Codex desktop activation.

The registration launches Python directly with an absolute `run.py` path,
UTF-8 mode and isolated Python environment flags. It does not launch a batch
file that can pause on errors. It records the actual interpreter, including
a virtualenv path, so later PATH changes do not pick a different Python.
It sets `M2EX_STUDIO_CONFIG` explicitly to the selected Studio's settings.
No environment variables need to be set manually. No HTTP port, account key
or public local-file endpoint is created.

## Other installations and configuration review

Run the same commands with the Python that already runs Studio:

```sh
python run.py --setup-codex
python run.py --check-codex /path/to/disposable-mod
python run.py --setup-codex --print-config
python run.py --setup-codex --config /path/to/codex/config.toml
```

`--print-config` only prints the proposed TOML. `--config` selects a particular
Codex profile file. Restart Codex after changing a registration. If Studio moves,
run setup from the new location; it replaces only its marked block and keeps a
backup. If Codex is configured through a managed policy, follow that policy;
setup cannot override administrator restrictions. The configured timeouts are
120 seconds to start and 300 seconds per tool, allowing larger maps time to load.

To disconnect, use `codex mcp remove m2ex-studio` or remove the marked Studio
block in the MCP configuration. This does not remove Studio, mods or save history.

## Editing workflow

The MCP process owns a separate document. Save/close unsaved desktop Studio
work before asking Codex to edit the same mod. Begin with a disposable copy.

1. `studio_open`, then `studio_status` and `studio_inspect_tile` identify the
   actual mod, campaign, dimensions and selected tile. North-up tile coordinates
   differ from the game's south-up coordinates.
2. Edits (`studio_paint`, `studio_heights`, `studio_edit_province`, fixes) stay
   in that process's memory and can be undone/redone. Signed HGT and marker
   protections remain those of the original Studio engine.
3. Run `studio_check` and **studio_plan_save**. Review every file in the plan
   before `studio_save`. Saves go through native backups and History.
4. `studio_history` identifies the save. `studio_undo_save` restores it through
   the native inverse, refusing conflicting later file changes.

Closing/restarting the MCP process loses unsaved edits. Reopen the desktop mod
after a tool save to see it there. A save proves native file processing, not a
successful game compilation, campaign launch or gameplay session.

## Verification

`tests/test_codex_setup.py` checks preservation, backups, repeat setup,
relocation, conflicting/invalid TOML, Unicode/Windows paths, virtualenv Python,
and the real server diagnostic. `tests/test_codex_campaign.py` runs campaign,
faction, character and object edits through real stdio, reviewed save and
byte-exact inverse to prevent a return to the Stage 21 tool set.
Existing `tests/test_mcp.py` exercises native
inspection, painting, validation, signed heights, saving and byte-exact inverse.

`tests/test_codex_client.py` is an opt-in acceptance test against an installed
Codex app-server. It discovers all 35 tools and exercises open, inspect, paint,
check, plan, save, history and undo-save on a synthetic disposable mod. It makes
no model request. Run it with `M2EX_CODEX_CLIENT` pointing to Codex. It requires
the experimental `mcpServer/tool/call` app-server API and a writable Codex runtime
profile. A cloud profile mounted read-only can prevent Codex startup even though
Studio's own protocol checks pass. Windows desktop activation and a full DLVA
map must be checked on the PC; they are not inferred from Linux tests.
