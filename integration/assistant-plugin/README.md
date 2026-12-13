# M2EX Mod Studio plugin

The hosted plugin opens the Stage 21 browser editor and retains the live DLVA
Forge research/work tools. Imported native files stay in the browser session.
In Codex the plugin does not start Python on Ian's Windows PC; in Claude Code
it does (below).

## Claude Code on the PC

`.claude-plugin/plugin.json` starts two local tool servers:

- `m2ex-studio`: the Studio's own engine (`run.py --mcp`, 35 `studio_*`
  tools). Set `M2EX_STUDIO_HOME` (the Studio folder) and
  `M2EX_STUDIO_PYTHON` (its Python) on the computer.
- `dlva-forge-snapshot`: five read-only `dlva_*` tools over the bundled Forge
  snapshot, or a newer one named by `DLVA_FORGE_SNAPSHOT` or found at
  `handoffs/forge/snapshot.json` in or above the working folder. Needs Node 18
  or later. It is not the live Forge and saves nothing.

## Direct Codex integration on the PC

Install the Studio Codex source update, double-click **Connect Codex.cmd** in
the Studio folder, and restart Codex. This verifies the real 35-tool Stage 22 MCP server
and registers its absolute Python/run.py command in Codex's native config.toml.
Existing settings are preserved and backed up. **Check Codex.cmd** checks the
server without installing or changing mod files. See
[local setup](skills/develop-m2ex-studio/references/local-codex.md).

The local engine session, desktop window and browser session are separate.
Use studio_status to verify activation in a new local Codex session, and
studio_plan_save before studio_save. A browser checkpoint is virtual and must
be exported; a local tool save writes through native backup and History.
The website does not gain local-file access from installing this plugin.

## Packaged skills and support

- develop-m2ex-studio: Studio development, browser editing, selected-item
  context, local Codex setup and the native Forge inbox.
- develop-dlva: DLVA research/development, work tracking and assistant handoffs.
- Forge snapshot and snapshot server support files: dated, read-only research
  data. Only Claude registers the server; neither describes the current live
  board.

The hosted App/MCP binding, identity, audience, existing skills and retained
Forge data are preserved.

## This source

This folder in `KingSav3ge/M2EX-Studio` is the plugin's source. It is 1.5.3,
with the Claude server registrations 1.5.3 had dropped put back, as 1.5.4.
Changing it here does not publish it or update an installed copy. Keep the
version the same in `plugin.json`, `.claude-plugin/plugin.json` and
`.codex-plugin/plugin.json`. The schemas and `local-codex.md` are copies of
the files in `integration/`; `tests/test_assistant_plugin.py` checks they
match, and that the skill names every `studio_*` tool. The `develop-dlva`
skill and Forge snapshot come from the DLVA project and are dated copies.

## Verification boundaries

Native setup/protocol tests cover registration preservation and the engine's
inspection/edit/check/save/inverse workflow on disposable synthetic data.
Windows desktop activation and full DLVA-sized editing must be checked on
Ian's PC. The browser and plugin are not at full Qt-editor feature parity.
