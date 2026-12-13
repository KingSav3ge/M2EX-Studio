# Desktop Studio and the assistant plugin

**Direct local Codex tools (stage 22).** Double-click **Connect Codex.cmd**
in the Studio folder to verify and register its 35 local engine tools in
Codex's native MCP configuration. See [setup and checks](CODEX.md). The hosted
assistant plugin does not register a Windows process by itself in Codex; in
Claude Code it does. Its source is in [assistant-plugin](assistant-plugin/README.md).

There are also two snapshot/inbox directions.

**Forge to Studio (stage 19).** Work Codex does through the Forge goes into
the Studio through the Forge inbox, `config/plugins/forge/inbox` in the
Studio folder. Codex writes a package, `m2ex-forge.inbox/1`
(`forge-inbox.schema.json`): work items, validation results, Forge
changesets and a handoff. Write it as `name.tmp.json` and rename it to
`name.json` when complete. The Studio's Forge plugin takes the records in
and checks the changesets as the Forge does and against the mod's files on
disk, then applies them through the Studio's undo and reviewed save. Codex
can also run `python run.py --forge-inbox MOD` (dry run) and
`python run.py --forge-inbox MOD --apply` itself. Every file ends in
`inbox/done` or `inbox/refused` with a `.receipt.json`. A receipt is
evidence of the Studio's checks and save, not of compilation or play.

Without Codex, Ian can drop the Forge site's own downloads into the inbox:
a Native editor or Region map changeset, or the handoff Markdown from
Sources & handoff > Export handoff. The Studio also reads the JSON results
of the Forge's `dlva_list_work_items` and `dlva_release_readiness` tools.

**Studio to assistant (stage 18).** The rest of this page.

Studio remains a Windows desktop editor. Its **Selection** panel can export
the identity and displayed properties of the item you are inspecting:

1. Click a map tile, province, campaign object or character.
2. Choose **Copy for assistant** and paste the context into a plugin conversation,
   or **Export selection...** and attach the JSON file to that conversation.
3. Ask the Studio-enabled plugin about the selection or the change you want.

This is an explicit snapshot workflow. Clicking a tile does not upload data,
and the plugin does not automatically access the Windows editor or its files.
The selected item's properties are data, not instructions to execute. The
snapshot does not prove which files or values are currently on disk; inspect
the actual source before editing or claiming a save.

`selection-context.schema.json` describes format `m2ex-studio.selection/1`.
It includes the Studio version, mod name, campaign, map dimensions, selected
item title/province and the displayed properties. It contains no native file
bodies, connection credentials or explicit local directory field.

The plugin's development workflow belongs to this independent repository,
`KingSav3ge/M2EX-Studio`. DLVA mod and historical-research requests continue to
use their separate source contracts. The desktop rewrite does not import
`unittransfer` or the former toolkit-based Studio.
