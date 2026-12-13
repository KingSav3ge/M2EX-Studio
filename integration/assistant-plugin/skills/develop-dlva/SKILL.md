---
name: develop-dlva
description: "Develop Deus Lo Vult: Ascendance (DLVA), the Medieval II: Total War / M2EX mod in KingSav3ge/Deus-Lo-Vult. Use for repository changes, campaign and map work, historical factions, AI personalities, systems integration, runtime diagnosis, validation, release handoffs, and cooperative Codex and Claude development: claiming work, picking up the other assistant's handoff, or handing work back."
---

# Develop Deus Lo Vult: Ascendance

For the **M2EX Studio desktop application itself**, use the sibling
[Develop M2EX Studio](../develop-m2ex-studio/SKILL.md) skill. Its independent
source is `KingSav3ge/M2EX-Studio`; the DLVA mod repository, imported Forge
snapshot and former `unittransfer`-based Studio are separate sources. For an
attached `m2ex-studio.selection/1` JSON snapshot, use that Studio skill to
inspect the selected item before choosing a native DLVA workstream here.
When Forge work (work items, validation results, handoffs, Native or Region
map changesets) should reach Ian's mod files, send it to the Studio's Forge
inbox as that skill describes; the Studio checks and applies it with its own
backup and undo. Do not write the native files directly instead.

Work from an identified current source. Carry the requested change through implementation, appropriate checks, and a concrete handoff. Forge is Ian's private personal M2EX modding workbench, with DLVA as its first project. Its board tracks work/evidence; its bounded Native and Region map editors stage selected native-file and pixel changes. It does not directly edit the mod repository, active shared library or execute M2EX.

DLVA is developed by Codex and Claude taking turns, one writer per area at a time. When running as Codex, read [agent-cooperation.md](references/agent-cooperation.md) before editing or accepting a handoff. When running as Claude, read [codex-cooperation.md](references/codex-cooperation.md) before the first action. The two files are counterparts and share one claim and handoff protocol. Forge records do not automatically synchronize chats, wake agents or grant Claude access.

For current native editing scope and save boundaries, read [native-editor.md](references/native-editor.md). Do not describe unsupported features as implemented or transplant restricted third-party editor code.

## Establish the source

1. Read the live repository's README, `repository-manifest.json`, `CURRENT-BUILD.json`, and relevant handoff or instructions. Inspect local `AGENTS.md` when operating in a checkout. Use connected GitHub tools when local network access is unavailable; do not claim a clone or file change that did not happen.
2. Verify branch existence and record the selected source commit. Check local changes and preserve them. Use an isolated branch or worktree where appropriate; do not reset, replace, or force-push the user's work or the other assistant's work.
3. If available, use this plugin's `dlva_project_brief` and `dlva_open_workspace` to inspect the stored baseline and current board. In Claude these tools are provided by the plugin's local snapshot server (their full names contain `dlva-forge-snapshot`): they are read-only and answer from the Forge snapshot export, not the live Forge. Use them, state the export time each result reports, and never present a result as the current board. If no `dlva_` tools are present at all, say so, read the Forge snapshot Codex publishes in the repository at `handoffs/forge/snapshot.json`, or the copy bundled with this plugin ([forge-snapshot.md](references/forge-snapshot.md), [forge-snapshot.json](references/forge-snapshot.json)) when the repository cannot be reached, as described in [codex-cooperation.md](references/codex-cooperation.md), work from the repository records, and never report a Forge read or save that did not happen. Treat the imported snapshot as dated context. Resolve conflicts with live repository evidence before editing.
4. Read [project-contract.md](references/project-contract.md) for the imported source contract, file roles, runtime limits, and verification entrypoints. Recheck temporally changing details rather than repeating this reference as current truth.

## Select the workstream

- **Map and geography:** inspect the native rasters, current region crosswalk, metadata contracts, and runtime amendments as one set. Detect LFS pointers before binary processing. Preserve pixel and coordinate conventions, marker types, river routing, IDs, and signed height representation. Review intended changes against an explicit before/after contract.
- **Factions and history:** search the stored registry with `dlva_search_factions`; retrieve full records with `dlva_get_faction`. From the snapshot server these return index fields only, so take the full record and sources from the repository's `historical-registry/` and `HISTORICAL-FACTION-REGISTRY.csv`. Without any `dlva_` tools, look the faction up in the snapshot file's `faction_registry` index instead. Preserve stable research IDs and field-level review. When Ian authorizes native internal/display faction standardization, use an explicit cross-file migration and reference validation; do not silently substitute aliases or assume engine support. Separate political entities, composite crowns, constituent territories, geographic editing identities, native faction slots, and scenario ownership. Year filters are approximate inclusive intervals, not proof of precise date validity. Research with primary sources and retain citations, uncertainty, predecessor/successor relationships, and territorial caveats. Legacy temperament text is unverified and is not a validated personality design.
- **AI personalities:** verify actor-to-profile mappings, dated phases, fallbacks, and behavioral rationale against actual files. Preserve established character and faction distinctions. Keep historical inference explicit.
- **Systems and campaign design:** inspect dependency gates, accepted definitions, script dialect, runtime overlays, and fixture/bookmark policy. Keep provisional designs distinguishable from native integration and observed behavior. Determine actual engine support before relying on a limit or feature.
- **Runtime and QA:** identify the installed build and exact reproduction, keep a backup, collect the first relevant log or crash evidence, and narrow one suspected cause at a time. A compiled map or faction-selection menu does not establish campaign playability. Do not alter executables or install unreviewed donor assets as a routine fix.

## Implement and verify

Use repository tools and actual file formats. Inspect the commands before running them on a new source layout. Record the baseline commit, changed files, and material assumptions. Preserve accepted integrations and provenance.

Run the checks appropriate to the change. In the known consolidated layout, entrypoints include `tools/verify_current.py`, `tools/verify_runtime_map.py`, `verify_download.py`, and `tools/package_current.py`; read their current usage first. Do not run an older V8 migration against a newer map set.

Keep offline validation, editor verification, map compilation, faction selection, campaign start, battle, movement/end turn, and save/reload as distinct outcomes. Record a test using `dlva_record_validation` only with a stated outcome, reviewable evidence, and the exact tested baseline. This tool records a result; it does not run a test. A release requires all relevant checks on the same build, with caveats retained.

## Coordinate and deliver

Use `dlva_list_work_items` and `dlva_save_work_item` when tracking the user's requested work in the workspace. The snapshot server offers `dlva_list_work_items` but no way to save: `dlva_save_work_item`, `dlva_record_validation` and `dlva_export_handoff` exist only on the live Forge. When they are absent, list any needed board or validation change in the handoff for Codex to record; the snapshot is never edited to record one. Pass the revision read from the record; resolve conflicts by rereading. These operations create workspace records, not GitHub issues. Other workstream chats do not synchronize automatically. Apply the claim, handoff verification and evidence rules in the cooperation file for the assistant in use: [agent-cooperation.md](references/agent-cooperation.md) as Codex, [codex-cooperation.md](references/codex-cooperation.md) as Claude. End every session that changed or decided something by updating the claim and writing both the repository handoff entry and the short copyable summary for Ian to carry.

Use `dlva_export_handoff` for a portable development summary when it is available. Include source identity, changes, validation evidence, unresolved issues, and exact next steps. Package only the intended mod outputs, verify archive contents and hashes, and preserve a source receipt. Do not label source-ready, editor-ready, or runtime-observed work as a playable release.

Make the completed result concrete and reviewable before any final permission step that is actually required. Report environment failures separately from code or edit authorization. Do not keep asking for confirmation on reversible work already authorized by the task.

