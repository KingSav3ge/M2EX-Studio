# M2EX Studio - handoff log

## 2026-12-13 — Claude — browser edition source (claude/web-edition)

Baseline: 8282263 (main). The hosted site's source couldn't be recovered for
this repository, so this is a new browser edition built from it.

- web/: a static page that runs m2studio in Pyodide 314.0.8 (from jsDelivr).
  Opens a chosen mod folder, shows every view, inspects tiles and provinces,
  runs Check map and its fixes, undoes, and downloads a ZIP of changed files
  with the originals. It never writes to the mod. See web/README.md.
- Not in it: painting, campaign and data editing, the Forge, the hosted tools.
  The hosted site is unchanged and nothing is published.
- Engine, for 32-bit Python without threads: connect.label's run lengths are
  now machine-sized (five river rules failed in the browser), and
  tga.encode_many doesn't start threads there. No change on a PC.
- Checked in the app's Chromium pane on the installed DLVA, read-only (3,400 x
  1,750, 54,358 files): opens in about 15 s. Check map matches the desktop
  engine rule for rule except mod.files and mod.unit_cards, which need the
  game's packs. 17 test modules also ran inside Pyodide; only the tests that
  need Qt or a subprocess failed.
- Not checked: the browser's own folder picker (files were handed to the page
  by script), other browsers, and a downloaded change in the game.

## 2026-12-12 — Claude — land from a picture without SciPy (claude/land-from-picture)

Baseline: 72cfced (claude/assistant-plugin; merge that first).

- generate.land_mask no longer imports SciPy, so land from a picture works
  on the library's Runtime Python, in Generate and in New map and campaign.
  The 3 x 3 smoothing is NumPy (_majority); islands use connect.label, which
  now takes corners=True (the default, sides only, is unchanged).
- Same results as SciPy on 1,500 random masks and at DLVA's heights size
  (6,801 x 3,081, about 2 s). tests/test_repair.py checks both by brute force.
- Verification: full suite 325 tests, no failures or errors, 12 skipped. The
  3 SciPy errors in earlier entries are gone.

## 2026-12-12 — Claude — assistant plugin source (claude/assistant-plugin)

Baseline: 3208f30 (main, PR #6).

- Added integration/assistant-plugin: the packaged Claude and Codex plugin,
  from the published 1.5.3 as Codex had it installed, numbered 1.5.4.
- 1.5.3 had lost the Claude server registrations (m2ex-studio and
  dlva-forge-snapshot), and its Claude and root manifests named the old
  Forge site. Both are put back as in 1.5.1. Codex still registers the
  Studio through Connect Codex.cmd only.
- tests/test_assistant_plugin.py checks the manifests agree, the skill names
  all the Studio's tools, the copied schemas and setup guide match, links
  resolve, and the snapshot server answers (needs Node).
- README.md is now a short introduction (what it does, setup, saving, the
  assistants, development). The manual moved to docs/GUIDE.md and the stage
  history and test records to docs/HISTORY.md. Put new feature detail in the
  guide, not the README. docs/studio.png is the real window on a generated
  test island.
- Found, not fixed: edit/generate.py land_mask imports SciPy, which the
  library's Runtime Python doesn't have, so land from a picture fails there
  (also in New map and campaign). It is what the 3 SciPy test errors are.
- Not published: installed copies are unchanged. For Codex: publish from this
  folder next time, so the Claude registrations are kept.

## 2026-12-03 — Claude — large maps and port placement (claude/large-maps)

Baseline: 06a000d (main, Stage 22 with PR #5).

- New map and campaign: sides 24 to 4,095 (the 2x+1 layers stay within
  8,191 pixels) and up to 4,096 provinces, in the dialog, New mod's starter
  map and the engine. Warnings past the proven sizes (4,080 a side, 1,874
  provinces, both DLVA on M2EX).
- Speed: exact grid-bucketed nearest/farthest searches, bincount k-means,
  one-sort tile grouping, lookup-table painting. Output is identical to
  main's for the same seed (compared on three sizes). DLVA size (3,400 x
  1,540, 1,900 provinces): 704 s -> 38 s build, 19 s save, 1.4 s Check map.
- Ports: generated ports went on water, so every one was fatal under Check
  map's marker.sea rule (302 at DLVA size). Now each goes on the province's
  own land tile beside open sea, nearest the settlement, not beside the
  settlement, never a tile whose removal would split the province; as in
  DLVA, where all 625 ports are on land with 1-2 water neighbours. DLVA-size
  result: 302 ports, Check map 0 fatal, 0 warnings.
- test_island_campaign now checks for fatal findings (it filtered
  "error", which Check map never reports) and that ports sit on coast land.
- Verification: full suite 318 tests, only the known baseline (3 SciPy
  errors, 3 DlvaFixture Steam-hash failures). Not tried in game.

## 2026-12-03 — Codex — rebase local integration onto Stage 22

Baseline: 130bf871ddac56bfb92932f4f0ef19b505a169c5 (current main, Stage 22).
Branch: codex/local-mcp-integration; updates PR #5. The prior Stage 21
integration ZIPs are superseded and must not be copied over Stage 22.

- Rebased the native Codex setup onto main, resolving README and HANDOFF
  conflicts by retaining the Stage 22 campaign documentation and history.
  session.py and campaign.py remain byte-identical to main. server.py retains
  all 35 tools; its only integration change is the save-plan/session guidance.
  run.py retains main and adds only the setup/check entrypoints.
- The diagnostic now requires the 20 map/core tools plus all 15 campaign tools,
  and tolerates later additive tools rather than enforcing an exact old count.
  Setup instructions and tests identify Stage 22 and 35 local tools. The
  published browser edition remains a separate Stage 21 engine; this source
  rebase does not claim to upgrade it.
- Added a real-stdio campaign regression: edit campaign settings, faction
  money, character age and a resource position, check the strat group, review,
  save only descr_strat.txt and restore original files byte for byte.
- Verification: 49 targeted tests passed, 3 subtests passed and 1 optional
  Codex-client test skipped by default. run.py --check and --check-codex
  passed on Linux; the latter reports 2.0.0-stage22 and 35 tools. New ZIPs
  contain Stage 22's campaign.py, session.py and tool table, replacing the
  stale downloads. Existing limitations on Windows host activation and
  native-game testing remain unchanged.

## 2.0.0-stage22 (2026-12-01, Claude)

- Ian asked for an assessment of the Studio, then "Campaign tools first":
  the browser and plugin versions had the map core only; the Campaign
  system came next.
- New `m2studio/mcp/campaign.py` (the Campaign, Characters and Objects tabs
  without a window, through `game.strat` and `edit.objects`, one MapDoc step
  each) and 15 tools in `server.py`: studio_campaign, studio_edit_campaign,
  studio_faction, studio_edit_faction, studio_add_faction,
  studio_remove_faction, studio_characters, studio_character,
  studio_edit_character, studio_add_character, studio_remove_character,
  studio_objects, studio_add_object, studio_move_object,
  studio_delete_object (35 tools in all).
- `studio_check`'s `only` silently ran nothing for an unknown name (`strat`
  matched no code); it now takes groups (`strat` = every `strat.*`) and
  refuses unknown names.
- tests/test_mcp_campaign.py (10). On Windows with the Studio's Qt: 307
  tests, the 3 SciPy errors and 3 DlvaFixture failures apart. The fixture
  pins the installed mod's map_heights.hgt as of 2026-11-29 (69c3427e...);
  the Steam copy now has 92d96fab..., so it no longer applies (not a
  Studio fault; earlier records were Linux runs that skipped it).
- Tried on a disposable copy (DLVA-regions plus the repo's
  authoring/current-source36 imperial_campaign; 93 factions, 1,616
  characters): reads under 0.03 s; faction money and both-way standings,
  a character edit, a new character at its faction's first settlement, a
  resource move; plan, save (descr_strat.txt plus the names file the copy
  lacks), undo save. Check's strat rules there: 4 fatal (ireland and
  brittany settlements in regions the current descr_regions.txt doesn't
  have: ne_ireland_region, central_ireland_region, Cornouaille_Leon_Province,
  Tregor_Penthievre_Rance_Province) - that snapshot predates the current
  province names; check the live imperial campaign before acting.
- Assessment record: the desktop Studio opens the DLVA source map (4080 x
  2040, 1874 provinces, signed) in 2.1 s; Check map there: 8 fatal (3 orphan
  port pixels at 3105,522 1478,1071 1208,1132; 5 units with accent Native
  missing from descr_sounds_accents.txt). Still desktop-only: Generate, real
  world, Map tools, Mod data editors and imports, new mod, Run, Plugins.
- Next: Codex can build these 15 operations into the browser edition's
  "Studio operations" (same engine); then Map tools or Mod data.

## 2026-12-02 — Codex — native Codex registration

Baseline: 9f3ed6bbccaaf528b26bc9bc6b04f24423ea8a30 (main, Stage 21).
Branch: codex/local-mcp-integration. Scope: run.py setup/check entrypoints,
m2studio/mcp/codex_setup.py, server initialization guidance, two Windows setup
launchers, integration documentation and tests. Preserve Claude's engine,
desktop UI and user configuration/mod data. No website/PC relay is claimed.

- Connect Codex.cmd registers the selected installation in Codex's native
  config.toml, bypassing the unverified assistant-plugin mcpServers mechanism.
  Runs a real process check before writing. Absolute Python/run.py paths,
  UTF-8 mode, explicit Studio settings, startup/tool timeouts, atomic config
  write, byte-preserving backup, idempotency and guarded marked-block updates.
- Check Codex.cmd / run.py --check-codex verifies 20 tools, identity and initial
  status, optionally opening a named mod read-only with temporary settings.
  No Qt dependency and no extra network service. Conflicting registrations and
  invalid TOML are refused. Python 3.11+ or an existing tomli is needed to merge.
- Hosted plugin skills are updated separately to distinguish native desktop
  registration, browser operations and Forge tools; App identity/config stays.
- Verification: 38 targeted tests passed (setup, native MCP protocol, selection,
  Forge inbox), plus 3 subtests. run.py --check passed on Linux with Python
  3.12.14, NumPy 2.3.5, Pillow 13 and Qt installed. Codex CLI
  0.172.0-alpha.2 accepted the exact generated command/args/env/timeouts via
  `codex mcp get --json` with a command-line configuration override.
- Opt-in real Codex app-server test was attempted. This cloud's read-only
  /home/agent/.codex profile prevented startup (installation_id write), before
  MCP discovery. No model request was made. Studio's real subprocess tests
  passed; full Codex-host activation is not claimed. Windows desktop activation,
  full DLVA map and native-game runs remain unverified.

## 2.0.0-stage21 (2026-12-01, Claude)

- Ian: "The M2EX Mod Studio Website and Plugin are supposed to be browser
  and plugin versions of the Standalone Mod Studio." Asked which first; Ian
  chose the plugin version.
- New `m2studio/mcp/`: `session.py` (the Studio without a window: open,
  status, inspect, provinces, palette, paint/make sea/make land/heights via
  edit.paint, edit_province as the Province panel, check/fix via
  check.rules/fixes, undo/redo, plan_save/save/history/undo_save via
  edit.save, forge_inbox) and `server.py` (MCP over stdio, JSON-RPC 2.0,
  standard library only; 20 `studio_*` tools with read-only/destructive
  hints; refusals come back as tool errors). `run.py --mcp`.
- Assistant plugin 1.5.0 prepared (Documents/DLVA/work/
  m2ex-studio-forge-plugin-20261201): `.mcp.json` starting
  `${M2EX_STUDIO_PYTHON:-python} -E -s -B ${M2EX_STUDIO_HOME}/run.py --mcp`,
  `mcpServers` in all three manifests, Studio skill section "Use the Studio
  itself", and the old "do not replace the desktop interface with a browser
  port" line replaced by Ian's direction. Not published. Whether Codex
  reads `mcpServers` from a plugin manifest is not verified.
- tests/test_mcp.py (7): a whole session over the real protocol in a
  subprocess (open, inspect, paint, plan, check, save, history, undo save),
  refusals, markers, province edits, signed heights, palettes, Forge inbox.
- Next: the browser version on the same engine (Pyodide in the page), for
  Codex to host at the M2EX Mod Studio site.

## 2.0.0-stage20 (2026-12-01, Claude)

- Ian: the published plugin zip (1.4.0, same skills as prepared in stage
  19) and the Forge site https://m2exms.ianbcam.chatgpt.site/ (web app
  0.6.1, whose Studio panel points at the stage 19 inbox) "for further
  work on the Studio and the plugin"; then chose "Read Forge downloads".
- Read the site signed in. Its record exports: Export handoff Markdown
  (`dlva_export_handoff`), `dlva_list_work_items` ({items: id, title, area,
  status, priority, notes, baseline_sha, revision (can be 0), updated_at})
  and `dlva_release_readiness` ({ready, baseline_consistent, gates: id,
  title, command, status passed|failed|blocked|reported|not_run, evidence,
  baseline_sha, revision}). Formats were read through the site's read-only
  tools; no file was downloaded.
- New `plugins/forge/forgefiles.py`; inbox reads `.md` handoffs and the two
  JSON results. Items without ids are matched by title or get
  `forge-<slug>`; a real id later takes over a same-titled `forge-` item.
  `Workspace.check_item` split from `save_item`. Checks gain "archive
  integrity", outcomes gain "reported". Revision 0 accepted. Validation
  matching ignores spacing in the evidence.
- The real handoff (397 items, 8 gates) was checked in the browser for the
  same line shapes and for distinct derived ids; the Python import of the
  real file was not run.
- tests/test_forge_files.py (10). 290 tests: 284 pass, 3 skipped, the same
  3 SciPy errors; real snapshot and Forge companion checks passed.

## 2.0.0-stage19 (2026-11-29, Claude)

- Ian: "the forge needs to be rebuilt with the M2EX Studio as the template
  ... The Forge needs to be the M2EX Studio's plugin", then: "turning the
  Forge into the Studio so that when Codex used the forge, it's able to
  port the work directly into the studio."
- Baseline: stage 18 committed unchanged on `claude/forge-plugin` as
  7d5b7d7 (it was overlaid but uncommitted on c5da3ac). Inputs:
  M2EX-Studio-2.0.0-stage18.zip (= the overlaid tree),
  DLVA Development Forge.zip (assistant plugin 1.3.0),
  tools/M2EX-Studio.zip (an older install copy; read only).
- Plugin system: `m2studio/plugins/__init__.py` (manifest
  `m2ex-studio.plugin/1`, discovery of built-in and `plugins/` folders, API
  1) and `ui/pluginhost.py` (StudioContext: add_system/add_part, on_doc,
  on_selection, on_saved, selection_context, settings, data_dir,
  save_files through save.apply with backup/History; PluginHost isolates a
  failing plugin; PluginsPage). Window: plugins load after the Studio's
  systems, before the last place is restored; SelectionPanel.changed
  signal; doc/save hooks.
- Forge plugin `m2studio/plugins/forge/`: workspace.py
  (`m2ex-forge.workspace/1` in config/plugins/forge; revision-checked
  items; validations by check; registry; received log; sources studio /
  snapshot / forge), snapshot.py (hosted snapshot schema 1, keeps Studio
  changes), native.py (Python port of the Forge companion's
  dlva-editor-changeset/1 checks incl. field replay), mapchange.py
  (dlva-map-pixel-changeset/1 in and out, Forge TGA encoder, Forge region
  rules), inbox.py (`m2ex-forge.inbox/1` packages, bare changesets,
  snapshots; receipts; headless apply), handoff.py, ui.py (Inbox with
  QFileSystemWatcher, Board, Factions, Validation, Changesets, Handoff).
- run.py `--forge-inbox [MOD] [--campaign NAME] [--apply]`;
  `M2EX_STUDIO_CONFIG` overrides the config folder.
- integration/forge-inbox.schema.json. Assistant plugin 1.4.0 (skills only;
  App binding unchanged) prepared in
  Documents/DLVA/work/m2ex-studio-forge-plugin-20261129, not published.
- Tests: test_plugins (7), test_forge (22), test_forge_inbox (12);
  test_systems expects the Forge and Plugins tabs. 280 tests: 274 pass,
  3 skipped (no sample mod), the same 3 scipy errors. With FORGE_SNAPSHOT
  (the bundled 2026-11-14 snapshot: 391 items, 366 factions) and
  FORGE_COMPANION (Forge 0.6.0 companion, Node 26) both external tests ran
  and passed: the companion's plan and apply-copy accepted a Studio export
  and its output SHA matched.
- Not verified: a changeset exported by the hosted Forge's own browser
  editors (none available here; the companion is the same code); Codex
  actually writing to the inbox; Windows interactive use; DLVA-sized maps
  through the inbox; any game run.

## 2.0.0-stage18 (2026-11-29, Codex)

- Request: clicking a selection should show what it is. Retain the independent
  Windows desktop editor and integrate the existing assistant plugin.
- Baseline: c5da3ac70f87b3fff9c70ae619920e280b2c53b7 (stage 17).
  Source proposal: `codex/selection-inspection`; it is not an installed update.
- New `edit/inspection.py` describes tiles, provinces, objects and characters
  without editing them. Settlement/port pixels resolve via marker ownership;
  signed heights come from HGT with no TGA fallback on an unreadable HGT.
- New `ui/inspection.py` shows a persistent Selection summary above the
  province editor. Map/list/keyboard selections reveal the dock and scroll
  to the details; sea clears the old province highlight. View changes and
  undo refresh values. Campaign lists block selection signals while rebuilding.
- Explicit **Copy for assistant / Export selection...** provides
  `m2ex-studio.selection/1` JSON. See `integration/README.md` and its schema.
  The existing plugin was updated separately to 1.3.0 with a Studio skill
  and the same schema; published files were read back and compared. This is
  user-shared context, not remote editor control. Retained Forge App binding,
  presentation, connection, records and audience were not replaced.
- Verification: 232 passed, 7 external-fixture tests skipped, 39 subtests;
  baseline was 209 passed / 7 skipped. All 23 new tests pass, including real
  Qt map/list clicks, marker ownership, read-only selection, context copy/export,
  view/undo refresh, signed heights and stale-item clearing. Startup diagnostics,
  compileall and diff checks pass. Snapshot validates against both schemas.
  See `validation/selection-stage18.md`, logs and the synthetic Qt screenshot.
- Limits: Linux Qt offscreen only; no Windows installation or native M2EX run.
  The native DLVA raster fixture is unavailable here (LFS pointer files are
  not native data). No large native-map performance claim is made.
- Next: review/merge the source proposal, overlay the source ZIP on the
  installed independent `M2EX-Studio` while preserving config/vendor/wheels,
  then check Windows clicks and signed-height inspection on a disposable map.

## 2.0.0-stage17 (2026-11-29, Claude)

- Ian: "the current U.I for the Studio [is] very clunky. Each system needs
  it's own tab ... Some systems can be nested under others."
- ui/systems.py: SystemTabs (a rail of systems plus a QStackedWidget; a
  system with parts gets a QTabWidget; places are paths like
  "campaign/objects": show / place / set_label / paths; the place is kept
  in settings["place"]) and ActionPage (buttons bound to the menu's
  QActions; they follow action.changed, and a tooltip with " - off: "
  explains why one is disabled).
- Window: Paint, Provinces (List, New and delete), Campaign (Settings,
  Objects, Characters, Factions), Check, Generate (From the map, Real
  world), Map tools, Mod data (Units and buildings, From another mod,
  Interface, Files), Run, History (Saves, Undo steps:
  panels.UndoStepsPanel). The old self.tabs is gone. The Province dock
  stays on the right. MapCanvas.sizeHint (900x700) plus resizeDocks stop
  the side panels taking the map's room.
- Paint panel: sections Layers / Heights / Copy and paste (SECTIONS,
  show_section, _section_changed and _sync_section keep the tab, the layer
  and the tool in step; _last_layer).
- tests/test_systems.py (8). 216 tests; the same 3 scipy errors.
- Screenshots offscreen need QT_QPA_FONTDIR=C:/Windows/Fonts, otherwise the
  text draws as boxes.

## 2.0.0-stage16 (2026-11-29, Claude)

- Ian: make the Studio DLVA's signed-height (map_heights.hgt) editor, keep
  TGA-only mods working. formats/hgt.py (decode/encode/read/write, strict:
  header, dims vs (2W+1)x(2H+1), length, finite). MapDoc.signed
  (SignedHeights: samples south-west order, digest), signed_mode /
  signed_usable / signed_view (north-up view) / signed_tiles / signed_at /
  signed_index, put_signed + SignedEdit (bit-exact undo/redo, unsaved()).
  put/put_layer on "heights" raise SIGNED_REFUSAL in signed mode (also when
  the HGT is unreadable: no fallback).
- paint.signed_safe (sample > 0; all incident tiles land on the TGA water
  table, no marker, no features pixel), signed_heights (the six ops in game
  units, floor 1.0 / max_land_height), set_signed_samples (all or nothing),
  signed_height_at. edit/candidate.py reads the CANDIDATE.json HGT section
  and refuses stale old values. Paste skips heights in signed mode.
- UI: paint panel signed rows (QDoubleSpinBox), water/land tools and
  land_under off; window disables legacy height generators and resize;
  hover readout signed; render.signed_colours + canvas badge; fixes
  heights_black/crossings off.
- save: HGT FileChange, rwm delete, guard kept, undo_plan treats .hgt as a
  map file, apply_checked + check_signed_provider (recorded as
  signed_check in save.json; window shows a failure). run.py
  --signed-check / --signed-candidate.
- tests/test_signed_heights.py, test_signed_window.py, dlva_fixture.py
  (real fixture on a temp copy of the installed map files; skipped when
  absent): 78 edits -> 30ff3d29..., undo -> 69c3427e..., TGA and ground
  unchanged. 208 tests; the 3 scipy errors are older.
- Not done: signed versions of make sea / make land / the height
  generators / resize; the water table still comes from the TGA (the brushes
  require both to agree that a point is land). Native check is Benni's
  (work/m2ex-studio-signed-heights-20261129/NATIVE-CHECKLIST.md).

## 2.0.0-stage15 (2026-11-23, Claude)

- Ian: "work on the unintegrated features" (the assessment's sections 2-5).
- Checks (modrules): mod.faction_names (VANILLA_FACTIONS + line shapes:
  FactionType, relationship, faction..., XML <Faction>/Faction=/<name>/
  faction name=; sound files fatal), mod.movies (descr_movies_tracks.xml,
  each campaign's descr_faction_movies.xml; skipped when neither packs nor
  game data can be seen), mod.projectiles, character types in
  mod.duplicate (ModData.FILES["characters"]), classification in
  mod.building_values. DLVA's current prebattle file no longer names milan
  (Ian changed it 21 Nov); banners name "Normans" (warn).
- Factions: the strat part is run on a copy (campaign_part(doc, spec, sf))
  and written in the same plan; refused while the strat has unsaved
  changes; the dialog asks to save first and reviews with reopen=True.
  Result.campaign is now always None. New: _sounds_db, _movies,
  _menu_pictures, symbol copy, _titles (leader_title/heir_title), _from_zero
  (template ""), edit tab AI/ai_label/denari via CampaignSettings, "From
  another mod" tab calling window.import_faction.
- gamelog: grouping by file/sprite/quoted name (_key), examples per problem,
  HARMLESS list, more HINTS (from Ian's log). RunDialog polls the log every
  3 s while the game runs, a harmless toggle, FileView at the line.
- repair.widen_spot before the depth-0 fallback; generate.climates_by_latitude
  + LatitudeDialog (Generate > Climates by latitude).
- Removed vocab.height_is_water, terrain.sample_point (unused). Not done:
  mounted-engine class/variant checks (descr_mounted_engine is RTW/EOP, DLVA
  has none). tests/conftest.py closes Qt widgets at session end: the exit
  segfault is gone (4 runs of 4).
- 174 tests.

## 2.0.0-stage14 (2026-11-23, Claude)

- FynnTW/ModdingTool (github, AGPL-3.0; read for which checks it makes, no
  code taken): its value lists (weapon/tech/damage/sound types, voices,
  armour sounds, formations, attack attributes, discipline, training) and
  soldier/extras/animal ranges -> dataschema.unit_value_problems, used by the
  unit editor and rule mod.unit_values (also empty unit names). New rules
  mod.building_values (material, settlement_min), mod.unused (battle models
  and mounts nothing names; notes). mod.duplicate also covers mounts,
  engines, traits, ancillaries. Its 500-unit limit is left out: DLVA has 504
  units and runs on M2EX. DLVA and Americas give no unit value findings
  (one false positive, a second formation "square", fixed by allowing it).
- MapBuilder (Ian's tools/MapBuilder v0.5.10.20, free use): edit/repair.py
  (settlements, ports, unknown ground/feature colours, specks) as fixes
  settlement_place, port_extra, ground_nearest, feature_none, speck_join,
  linked from the marker/ground/feature findings. generate.land_mask
  (colour/auto Otsu/border/brightness/mask, invert, cleanup, min island) in
  heights_from_picture and NewMapSpec; scale_land_heights;
  rivers_from_heights (priority flood, D4 drainage, tree built from mouths
  with the no-touch rule; min_drain default land/1000). Generate menu:
  Scale land heights, Rivers from the heights. New map: rivers option and
  land detection. Not brought over: its own region growing and erosion
  generator (the Studio has its own), CSV project files and deployment
  backups (the Studio's save history covers those).
- DLVA: the port fix clears the two double ports; no settlement, ground,
  feature or speck repairs needed.
- 167 tests.

## 2.0.0-stage13 (2026-11-23, Claude)

- Ian chose four: faction editor, launch and watch, FynnTW tool's checks,
  MapBuilder features. This stage does the first two.
- edit/factions.py: `plan_new_faction(doc, NewFaction)` -> Result(plan,
  notes, warnings, campaign); `campaign_part` adds the strat side (roster,
  section with the template's ai_label, capital via set_owner, leader/heir
  at the capital marker with the template leader's bodyguard, diplomacy
  copy). `plan_edit_faction`, `info`, `name_lists`. ModelDb.replace_many
  (one reparse). Triggers copied only when every FactionType test names the
  template (no `not`). ui/factions.py FactionsDialog (Mod > Factions).
- edit/gamelog.py: log parse (multi-line messages, `at` stacks), summarize
  (assertions merged into the error they repeat, numbers ignored in
  repeats), HINTS, read_crash/crash_summary with CRASH_PLACES, setup()
  (exe, cfg by name or [features] mod, [log] to), launch, newest_report,
  mod_file (case-insensitive). ui/gamerun.py RunDialog (F9).
- newmod launcher .bat now `@mods\<name>\<name>.cfg` (M2EX docs: plain
  --features.mod skips the .cfg).
- Ian's own log (13 Nov, DLVA): data/export_descr_sounds_prebattle.txt line
  156 names `milan` -> the whole sound database fails ("continuing without
  sound"); double port (world_map.cpp 8851); campaign script names hre,
  milan, byzantium, moors, turks (975 times each); missing fmv logos.bik and
  intro movies; four sub_faction lines for non-slave characters. Crash
  reports of 2 Nov are from DLVA_R9_RuntimeTest (SETTLEMENT::first_round_init
  and AI_GLOBAL_PRODUCTION at campaign start).
- 157 tests.

## 2.0.0-stage12 (2026-11-23, Claude)

- First run on Windows (Ian's screen recording, stage11): launches, opens
  DLVA, Check map 3.1 s (16 fatal / 387 warn / 256 note), Fix problems
  (river crossing) works, Campaign tab works.
- Wrong lesson corrected: DLVA's last descr_regions record "Wasteland /
  wasteland / 122 201 141" is M2EX's short wasteland form (docs-site
  modders/wasteland_regions.md), not truncated. `Region.wasteland`; parser
  reads the short form; region.record, marker.no_settlement,
  region.settlement_twice and loc.missing skip wastelands. DLVA has 7.
- UI: paint colour list no horizontal scroll (ElideMiddle, tooltip);
  province panel combos blank with nothing picked; campaign: brigand/pirate/
  fort spin boxes -1 = "not set" (not written), RTW flags hidden unless used
  or "Show Rome: Total War's campaign switches" ticked; roster column fits;
  diplomacy standing "not set".
- 149 tests.

## 2.0.0-stage11 (2026-11-23, Claude)

- Ian: screen placement "can be done in the legacy campaign editor
  (RTW-M2TW Campaign editor)" - tools/LegacyCampaignEditor, which is RMCE
  (github Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor, PolyForm
  Perimeter; personal non-competing use allowed). Its module hudlayout
  (read from the PyInstaller exe's bytecode with Python 3.12) composes the
  campaign HUD with the engine's places (from the M2EX engine source):
  1024 x 768 layout stretched to the screen; panels side by side by sprite
  width; HUD top = 768 - STRAT_HUD_LEFT height (587 default), radar/cards/
  buttons offset by that; buttons at fixed boxes, sprites stretched. Its
  "place and size" is the sprite's box on its sheet, as ours.
- New `edit/hudlayout.py` (own code, the facts) + "Campaign HUD" tab
  (HudView hover/click, replace/recolour/on-sheet, left-panel height,
  screen stretch, PNG). Tabs now: Pictures, Interface sprites, Campaign HUD,
  Faction looks, Text, On screen.
- Not done: RMCE's Rome HUD (tabs sized by text); battle HUD; dragging a
  screenshot over the HUD to compare.
- 147 tests.

## 2.0.0-stage10 (2026-11-23, Claude)

- Ian asked for UI changes to the mod (chose all four: pictures, sprite
  sheets, UI text, faction looks) and "the location of UI assets on the
  screen".
- Screen positions: M2TW's are engine-fixed; M2EX's docs (descr_toggles_ex,
  scripting) show no layout file - only the UI section (classic/hd default,
  enabled) and script commands (disable_ui/enable_ui/hide_ui/ui_flash_start
  on the campaign element ids). So "On screen" = disable_ui block in
  campaign_script.txt + M2EX interface style. `m2studio/data/
  ui_elements_strat.txt` is M2EX's copy of the game's campaign element list.
- New: `edit/uiassets.py` (categories, pictures listing, load/fit/encode TGA,
  recolour, plans replace/copy_in/revert/recolour), `edit/sprites.py`
  (sd.xml parse, set_rect line edit, page_path ui/<culture>/interface then
  ui/, crop, paint/recolour on one or every culture's page),
  `edit/factionlook.py`, `edit/uitext.py` (text files incl. packed
  strings.bin), `edit/uiscreen.py`, `ui/uitools.py` (InterfaceDialog) +
  Mod > Interface.
- DDS pictures: read and shown, but not written (Pillow here can't save
  DDS); replacing one says so.
- ROCSS: strategy 366 sprites/10 pages, shared 394/7, battle 161/6; DLVA has
  no sd.xml of its own (uses the game's).
- 146 tests.

## 2.0.0-stage9 (2026-11-23, Claude)

- "When clicking on a selection, it should show what that selection is":
  `edit/describe.py` (Description: title, lines, picture) for units, models,
  looks, buildings, levels, ancillaries/traits, pictures; `level_title`
  falls back to the per-culture key when the plain one is a placeholder.
- `ui/create.py`: DetailsPane (picture + text; small pictures enlarged up to
  3x; `.texture` decoded from the DDS inside), wired to every list in the
  Create window (copied unit/building/ancillary/trait, model, look, card,
  info picture, building picture, recruit level, target faction/culture/
  religion). `ui/dataedit.py`: the same pane in the editors (the entry, a
  line's referenced model/trait/ancillary/picture, recruit rows, levels).
- `DataSession` strings: trailing `¬` comment lines no longer count as part
  of an entry's text.
- Checked with real DLVA pictures (cards, a building picture, an ancillary).
  Noted: DLVA's ui/units now has folders for kyiv, lithuania etc. - the card
  folder renames from the audit look done.
- 136 tests.

## 2.0.0-stage8 (2026-11-21, Claude)

- `edit/create.py`: Target (everyone/factions/cultures/religions) and
  `resolve()` -> (owners, factions, cultures) - religions become their
  factions (from descr_sm_factions); Assets (unit cards, info pictures,
  ancillary pictures, building pictures, models, texture sets - mod, game
  data and packs); `plan_unit`, `plan_building`, `plan_character`
  (ancillaries/traits) returning one SavePlan via DataSessions.
- Looks: `ModelDb.replace()` rewrites one entry in place; a unit's look adds
  texture (and attachment) sets for the target factions to its model.
- Building pictures: `ui/<culture>/buildings/#<culture>_<level>.tga` and
  `..._constructed.tga` (confirmed in DLVA's ui); ancillary pictures flat in
  `ui/ancillaries/`.
- `ModData.read_any`, `list_files`, `faction_info`.
- `ui/create.py` (CreateDialog, TargetPicker, AssetPicker with previews via
  Pillow) + Mod > Create.
- On DLVA (in the sandbox, no ui folder): a religion-orthodox unit variant
  (10 factions), a northern_european barracks variant (7 levels), an
  orthodox ancillary with 10 triggers planned in under 0.5 s.
- Unverified in game: `FactionType` as a trigger condition for giving
  ancillaries/traits (DLVA's own triggers use it); new building types and
  the engine's building limit (DLVA already has 120).
- 135 tests.

## 2.0.0-stage7 (2026-11-21, Claude)

- Data editors: `edit/dataedit.py` (DataSession: entries as blocks, line
  edits that keep spacing/comments, whole-entry text, new/duplicate/rename/
  delete, text-table get/set, undo/redo snapshots, uses search, building
  levels and recruit pools) + `edit/dataschema.py` (fields with value
  labels/counts/numeric positions learnt from DLVA and Americas, templates,
  string keys, per-entry checks) + `ui/dataedit.py` (DataEditor window) +
  Mod > Edit units/buildings/traits/ancillaries. `review_plan` gained
  `on_done`, and every save now drops `doc._moddata` so checks re-read.
  Editors are modeless; opening another mod closes them (each asks first).
- DMB: descr_model_battle.txt is RTW's file. "Text<->binary model moves"
  were dropped as not a real need. Instead the modeldb is preferred
  everywhere (`ModData.has_modeldb`, `text_models`, `model_names`),
  `mod.models` checks modeldb skeletons and texture factions, new note rule
  `mod.dmb`.
- Packs: `ModPacks` (a mod's own packs/*.pack, names `mods/<mod>/data/...`)
  and `PackChain`; `GamePacks.for_mod` returns own-then-game.
  `ModData.own_packs`, `ModData.source(rel)` (loose or own packs; Path or
  bytes). Import copies from the source's packs and skips files the game
  has. Tried on the real Americas: modeldb 722, EDU 459, own packs read.
- Mod > Missing files report (`modrules.missing_files_report`).
- Overpass: `osm.MIRRORS` tried in turn. Elevation download verified for
  real; Overpass unreachable from the sandbox (proxy), still untried.
- DLVA findings from the editors (for the mod, not the tool): FastAgent4
  lacks {Swift4_desc}/{Swift4_effects_desc}; Tlaxcalan Mercenaries etc. use
  accent Native (not in descr_sounds_accents); Norse Swordsmen and
  Norse Swordsmen_2 share a dictionary; odd stat values "1 :level 7"
  (Hasham), "1.5  6" (Aspatak Sergeants), "1.5 :level 4" (Svenner);
  103 modeldb models with textures for normans/timu/turkey/knights_templar.
- 127 tests.
- Next: run on Windows; maybe batch edits across many units (e.g. scale
  costs), and editors for descr_sm_factions / descr_mercenaries.

## 2.0.0-stage6 (2026-11-21, Claude)

- `formats/pack.py`: own reader for the game's packs (header, record
  offsets, block sizes, records `offset first_block size packed name`; 64 KiB
  LZO1X blocks, raw when packed == size) with its own LZO1X decoder.
  `GamePacks(game_root)` / `.for_mod(data_dir)`: `has`, `where`, `read`
  (tries `data/` + rel). Read all 48 files of the real localized.pack and a
  300-file sample of data_4.pack (5,870 entries).
- `formats/stringsbin.py`: vanilla's compiled `.txt.strings.bin` -> the
  UTF-16 `{tag}value` text a mod keeps.
- `ModData.packs`, `ModData.where(rel)` -> "mod" / "game" / "pack" / None
  (case-insensitive, cached listings, `x.tga.dds` accepted).
- `mod.unit_cards` now counts a picture found in the faction folder, the
  mercs/merc fallback, an EOP `card_pic_dir`/`info_pic_dir` pin, the game's
  data or its packs. New rule `mod.files`: files named by the models (modeldb
  or DMB), descr_model_strat, descr_banners_new.xml and descr_sm_factions
  symbols/logos that exist nowhere; a note instead when the packs can't be
  read. On DLVA in the sandbox only data_4 and localized were present, so
  its counts here (4,743 of 6,507 model files; all 64 symbols) are NOT
  meaningful - run it on the PC with all five packs.
- New mod folder: "Fill files from the base game" (default on): source mod,
  else game loose data, else packs (strings.bin converted), else placeholder.
- Import: a model whose name is already here is compared (meshes,
  skeletons, scale, shared factions' textures); a different one comes in as
  `<name>_<srcmod>` and the copied EDU soldier/officer/armour_ug_models and
  descr_mount `model` lines are rewritten. DLVA vs ROCSS: 359 shared names,
  76 the same, 283 different (131 skeletons, 106 meshes, 46 textures).
  Unit and mount blocks are now appended after the models are settled.
- Sprite pages: `<stem>_000.texture` style pages are copied with the .spr.
- Fixture mod now has the two textures its models name. 115 tests.
- Next: run `mod.files` and Unit card folders on the real DLVA on Windows
  with all packs; text<->binary model moves; maybe let mod.files list every
  missing file to a report file.

## 2.0.0-stage5 (2026-11-21, Claude)

- `formats/modeldb.py`: own reader for binary battle_models.modeldb (length-
  prefixed token stream; blank entry or padded first entry; attachment sprite
  `0`). Keeps each entry's text span; `append()` adds entries verbatim and
  rewrites only the count; `serialize()` for renamed/filtered/padded entries.
  Parses DLVA (996, no blank) and ROCSS (1,496 + blank) to EOF, byte-identical,
  and every entry re-serializes to the same fields.
- Unit import between binary modeldbs (texture sets for factions not here
  dropped with their files), mounts (descr_mount block + mount model), sprite
  pages beside .spr files. Tested ROCSS "French Feudal Knights" into a DLVA
  copy: 2 models appended, 16 model files + card + info picture, Check map
  clean for the unit. Text<->binary model moves still not done.
- `game/cards.py` + rule `mod.unit_cards` + Mod > Unit card folders (copy
  pictures into faction-named folders from a chosen/suggested folder,
  optionally filling from mercs/any). ROCSS showed the convention: 74/74
  factions have a folder named exactly after them.
- File > New mod folder (`edit/newmod.py`, `ui/newmod.py`): folder layout +
  grouped standard files (placeholders or copied from a named mod), blank
  starter map, .bat/.cfg launcher. SavePlan gained `mkdir`/`rmdir`
  (undo removes made folders deepest first, only if empty). Ownership `all`
  is now accepted (ROCSS uses it).
- 108 tests.
- Next: run Unit card folders on the real DLVA on Windows (the sandbox only
  had a partial listing of its ui folder); text<->binary model moves; read
  the game's packs index so missing-file checks can tell vanilla files from
  truly missing ones.

## 2.0.0-stage4 (2026-11-21, Claude)

- Everything left on the stage-3 "not yet" list is now built in.
- Whole-mod checks (`game/moddata.py`, `check/modrules.py`) and import of
  units / factions from another mod (`edit/modimport.py`, `ui/importer.py`):
  the CampaignCompiler / Complete Kingdoms jobs, as reviewable SavePlans.
- Characters tab (`ui/characters.py`, strat CharacterSpec / add / replace /
  remove character, add / remove faction).
- Mercenary, event and terrain-texture rules (`game/mercs.py`,
  `check/camprules.py`).
- OpenStreetMap (`edit/osm.py`): Overpass query with cache and a pluggable
  asker; rivers walked to the engine's rules; cliffs, volcanoes, forests,
  wetlands. Rotated boxes (`Box.rotation`, turn in lon / Mercator-degree
  space about the centre).
- New map and campaign (`edit/newmap.py`, `ui/newmap.py`): builds on a
  throwaway staging mod so the existing generators run unchanged; warped
  Voronoi provinces kept in one piece; writes a campaign with its **own map
  folder**. MapDoc now has `map_dir` / `own_map`; `ModFolder.map_dir`,
  `map_file` (per-file fallback to base, as the engine does) and `sharing`;
  save, resize, bundle, box and history's map.rwm rule follow the map folder.
- Speed: `MapDoc.put_layer` for generators; `_absorb` takes a box; RLE
  encoder without sorts (byte-identical, proven on random and real layers);
  `tga.encode_many` two at a time; crossing rule gathers windows instead of
  summed-area tables of the whole map.
- Access to the game's mods folder was declined in this session, so stage 4
  was tested on synthetic mod data (tests/fixtures.py) plus the earlier
  sample and big maps. Overpass and elevation downloads untested (no
  internet in the sandbox).
- Run against the real DLVA (staged read-only from the Steam mods folder).
  Its system.log confirmed Check map's two double ports and six unknown
  trigger factions. Fixed: modeldb names with apostrophes, NamesFile.get
  rebuilding the whole table per call (Check map 25 s -> 2.6 s on DLVA), a
  truncated last region record read as a province, per-province flood for
  triumph/farming (now batched; farming > 7 a note), region.no_pixels now a
  warning (M2EX counted 1,619 regions from the map and loaded). New:
  region.settlement_twice, mod.trigger_factions, game data fallback
  (ModData.find), data/text <-> data/text/english twin writes on save and
  import (TextDoc.version for caches).
- 98 tests.
- Next: on Windows - open DLVA, run Check map (whole-mod rules on real data
  will be the real test), try a new island campaign in game, try OSM rivers
  on a real box.

## 2.0.0-stage3 (2026-11-21, Claude)

- Map menu (`edit/mapops.py`): delete province across every campaign
  (other campaigns' strat/lookup loaded on demand as `strat@<c>` texts so
  they undo and save normally); resize as a SavePlan (pads with the map's
  sea, crops, shifts every strat coordinate, refuses cut-offs); bundle zip.
- Unsaved-change tracking now follows the undo history (undo back to the
  saved point = saved), instead of per-layer dirty flags.
- Objects (`edit/objects.py`, `ui/objects.py`): add/move/delete with
  map-click modes; scatter with spacing, settlement clearance, province
  scope and seed (numpy permutation).
- Campaign tab (`game/strat.py` CampaignSettings, `ui/campaign.py`).
- Real world (`edit/realworld.py`): Mercator box like the old tools, read
  of Mylae's bbox_coords.txt, Terrarium heights (http with cache), Koppen
  from GeoTIFF via Pillow tags 33550/33922. Download untested (sandbox has
  no internet) - first thing to try on Windows.
- Fixed: border overlay drew marker neighbours as borders.
- 67 tests.
- Next: try on Windows with DLVA; then new map/campaign, OSM features,
  faction/character editing, mercenary and event checks.

## 2.0.0-stage2 (2026-11-21, Claude)

- Check map (`m2studio/check/rules.py`): map, record, marker, colour, river,
  ford/crossing, height and descr_strat rules plus names; whole-grid numpy,
  rivers by per-label bincounts (0.5 s for every river on the big map). On
  the EUREX sample it matches 0.8.0's findings exactly (incl. its 9
  strat.parse lines) and adds strat.object_position for forts/watchtowers.
  Found and fixed on the way: a port whose land side is its own settlement
  pixel now goes to that settlement's province (was an orphan).
- Fixes (`check/fixes.py`) are document edits (one undo step each):
  heights_black, ford_none, crossing_smooth (own cosine-falloff levelling),
  object_position (nearest land within 256 tiles).
- Generators (`edit/generate.py`): compute off-thread, apply as one step:
  ground from heights (+keep, +sea by distance), climates from ground (name
  hints), adjust heights, heights from picture (keep coast / picture decides).
- 55 tests. Not yet run on Windows.
- Next: stage 3 - Map menu (delete province, resize, bundle), objects
  editing and scatter, campaign settings/diplomacy, real-world tools and
  Koppen (needs a GeoTIFF reader of our own), new map. Mercenary/event checks.

## 2.0.0-stage1 (2026-11-20, Claude)

Ian asked for the tool to be rewritten from the ground up as original code:
new engine and new window, keeping only 0.8.0's feature list and tests as the
spec, delivered in stages with 0.8.0 kept usable until each stage matches it.

- Written fresh; imports nothing from `unittransfer` or 0.8.0 `studio`. The old
  engine was read only for file-format facts (layer table, block rule, colour
  tables, sea rule, marker ownership and dock rules, record shapes).
- New where the old approach was not reused: a TGA writer that reproduces the
  game's run-length packets exactly (incl. its "129 = repeat 128 + raw 1"
  habit); a line-preserving text model; connected areas by run labelling with
  sorted-search overlap and pointer-jumping (replacing row/column sweeps);
  one undo model for pixels and text (a new province or recolour is written
  to the files at once and undone as one step, so there is no "pending"
  state); history stored inside the mod (`.m2ex-studio/history`), undo of a
  save is itself a save.
- Delivered to `tools\M2EX-Studio`; 0.8.0 in `tools\M2EX-Mod-Studio` untouched.
  The launcher borrows 0.8.0's `vendor` Qt.
- Checks: 39 tests on Linux; benchmark in `validation/`. Not run on Windows.

### Next
1. Run on Windows: `run.py --check` on DLVA, then the window; watch first-open
   time on the 3400 x 1540 map and stroke feel.
2. Stage 2: validator (map checks with jump-to), then generators.
3. Stage 3: Map menu (delete province, resize, bundle), objects editing and
   scatter, campaign settings/diplomacy, Koppen, real-world tools.

## 2026-11-29 — Codex — selection inspection (claim)

Status: claimed as an isolated source proposal; no installed mod or Forge changed.
Baseline: c5da3ac70f87b3fff9c70ae619920e280b2c53b7
Branch: codex/selection-inspection
Scope: m2studio/edit/inspection.py, m2studio/ui/inspection.py,
m2studio/ui/window.py, m2studio/ui/panels.py, m2studio/ui/objects.py,
m2studio/ui/characters.py, m2studio/__init__.py, tests/test_inspection.py,
tests/test_selection_window.py, README.md, HANDOFF.md, validation/selection-*.

Ian requested that clicking a selection show what it is in the independent
Studio. Implement visible read-only map/layer and campaign-item details while
preserving the province editor, painting modes and signed-height protections.
The existing Forge replacement authorization is retained; a native Qt window
is not itself a hosted browser/MCP implementation. No cloud replacement is
claimed by this desktop selection change.

Scope extension: Ian chose "Keep the desktop editor and integrate the plugin".
Add an explicit selection-context JSON copy/export workflow and a corresponding
skill in the existing Forge plugin. Application source remains in the Studio
repository; hosted Forge records, Site audience and OAuth connection stay as
they are. Additional paths: integration/, tests/test_inspection.py and
tests/test_selection_window.py. The plugin update is staged separately from
this public source repository; it does not contain local credentials or mod data.
