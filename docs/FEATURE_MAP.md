# Feature map: what each source does, and where they overlap

Read from the reference clones on 2026-12-19. "Studio" is M2EX Studio 2.0.0-stage22 by
KingSav3ge / Ian Cameron. "Build Tool" is the M2TW Build Tool v0.0030.0025 by Warrior_Queen.

## The sources

| Source | What it is | Language | Games | Licence |
|---|---|---|---|---|
| M2EX Studio | Desktop editor for a mod's map, campaign and data, with checks, safe saving and 35 MCP tools | Python (NumPy, Pillow, PySide6) | M2EX only | none stated |
| M2TW Build Tool | Builds REX and M2EX from the engine source, installs builds, tests that the game loads, and generates engine and script changes | Bash, PowerShell, Python (PyQt5) | REX and M2EX | CC BY-NC-SA 4.0 + source |
| M2EX Script Templates | Squirrel modules in two sets (74 for M2EX, 61 for REX; modules written once for both games live in script/dlva/panels) with a loader that picks the set, three script checkers, data templates and a scripting guide | Squirrel, Python | M2EX, REX | MIT |
| Total War Script Converter | Converts campaign text scripts between dialects and to Squirrel or Lua, through one shared form | Python, C++ | RTW, REX, Rome Remastered, M2TW, M2EX | CC BY-NC-SA 4.0 + source |
| REX Squirrel guide | HTML scripting guide | HTML | REX | CC BY-NC-SA 4.0 + source |
| UI editor | Experimental editor for the campaign HUD layout | Python (PyQt5) | REX and M2EX | CC BY-NC-SA 4.0 + source |
| Pannoniae/rex | The public REX/M2EX documentation site, the script reference lists for both games, one example mod | Markdown | REX and M2EX | none stated |
| Pannoniae/m2tw | The engine source | C++ | REX and M2EX | **not available**: see below |

**Pannoniae/m2tw could not be cloned.** It answers "not found" both anonymously and with this
session's GitHub account, and the Build Tool's own README calls it a private repository that
needs a sign-in with read access. Pannoniae/rex, the public documentation repository, was cloned
in its place. Everything in this map about the engine source comes from the Build Tool's
documentation, not from the source itself.

Two more of Warrior_Queen's repositories were reviewed afterwards; see
[the last section](#squirrel-api-documentation-and-the-testing-hub).

## Feature by feature

"Both" in the Overlap column means the two main sources each do it and the code has to be
merged, not just moved.

| Area | M2EX Studio | M2TW Build Tool | Others | Overlap | In twex 0.2.0 ([0.3.0 below](#where-twex-030-stands)) |
|---|---|---|---|---|---|
| **Engine source: fetch, branch, build** | no | Yes: Linux pipeline through a Windows VM, and a Windows-only manager; five MSVC configurations; packages REX.7z and M2EX.7z | | none | no |
| **Install a build into a game copy** | no | Yes, with dry run, disk-space check and retention | | none | no |
| **Find the game folders** | Uses a fixed layout beside the library | Yes: detects installs | | Both, differently | no |
| **Run the game and read the log** | Yes: start the mod in M2EX, group `system.log.txt` errors and explain common ones, read crash reports | Yes: headless menu, campaign and battle load tests through Proton and Xvfb (and on Windows), pass or fail from log markers | | **Both**: one starts and explains, one automates and judges | no |
| **Engine modding: events, conditions, commands** | no | Yes: `m2tw-modding` catalog, validate, render, insert into a branch, apply; add condition, EDB condition, script command, Squirrel API, trigger | REX repo: reference lists of events, conditions and commands for both games | none | no |
| **Engine vocabulary** | A small word list for its checks | Yes: 12,000-line vocabulary generated from the engine source, for both ports | REX repo lists | Both, different depth | no |
| **Campaign script and Squirrel** | Checks that the script file exists | Renders campaign-script and plugin output from event drafts | Converter (text to Squirrel and Lua); Script Templates (74 M2EX and 61 REX modules, 3 checkers); two guides | Three sources, no shared core | no |
| **Map: paint regions, heights, ground, climates, features** | Yes, with brushes, shapes, undo | no | | none | no |
| **Map: new map from an island, a picture or the real world** | Yes, up to 4,095 tiles a side and 4,096 provinces | no | | none | no |
| **Map: generators (ground, climates, rivers, OpenStreetMap)** | Yes | no | | none | no |
| **Campaign: `descr_strat.txt` editing** | Yes: settings, factions, diplomacy, characters, armies, objects; edits only the lines concerned | no | REX docs describe the REX-only lines | none | Reads both games' files; the Studio's editor ported and extended to REX, as a library |
| **Mod data: units, buildings, traits, ancillaries, factions, text** | Yes: schema-driven editing, import units and factions from another mod | `edit-data` applies explicit edits; `add trigger` appends trait and ancillary triggers | Script Templates: data templates and table-to-file builders | **Both** | Reads `export_descr_unit.txt` |
| **New mod folder from nothing** | Yes, with a starter map, reading base files out of the game's packs | no | | none | no |
| **Checks** | Yes: about 60 rules over map, regions, strat, mod data, mercenaries, with automatic fixes | Validates event drafts before any write | Script Templates: `nut_lint`, `freevars`, `quirrel_pitfalls` | Different subjects, same idea | no |
| **Safe saving** | Yes: review, backup to `.m2ex-studio/history`, undo a save, keeps encodings and line endings | Validate first, failure changes nothing; branch inserts commit locally and never push | | **Both**, compatible rules | The Studio's save plan, history and undo ported; no command writes yet |
| **File formats** | TGA, HGT, `.pack`, `battle_models.modeldb`, `.strings.bin`, game text | none of its own | Converter: script grammar; UI editor: `sd` XML | none | Own TGA, strat, regions, units readers |
| **UI and HUD** | Yes: HUD layout, UI pictures, text, screens | no | UI editor: campaign HUD layout | **Studio and UI editor** | no |
| **MCP server** | Yes: 35 `studio_*` tools, one open mod per session | no | | none | 6 read-only tools |
| **Headless CLI with JSON** | `run.py --check` and `--mcp` only | Yes: `m2tw-modding`, JSON by default, exit codes | Converter and checkers are CLIs | **Both**, different styles | Yes |
| **GUI** | PySide6 window | PyQt5 Build Manager, and a PowerShell manager | Converter: Dear ImGui; UI editor: PyQt5 | **Three toolkits** | no |
| **Plugins** | Yes: plugin host, the DLVA Forge built in | no | | none | no |
| **REX support** | no | Yes | Converter, UI editor, guide | The largest gap in the Studio | Yes, from the start |
| **Campaign simulation** | no | no | Script Templates has an AI activity log for real campaigns | none: new | **Yes** |
| **Tests** | 325 unit tests | Shell and PowerShell suites, GUI smoke | Converter: parity tests between Python and C++ | separate | 61 unit tests |

## What the overlap means for the merge

1. **Running the game** is the one place both main tools do the same job from different ends.
   Merge into one launcher: the Build Tool's headless runs and log markers, the Studio's log
   grouping and explanations. This is also the path to checking the simulator against the game.
2. **Saving** rules agree. Adopt the Studio's save plan and history for every writer, including
   the Build Tool's `edit-data` and `deploy`, and keep the Build Tool's exit codes.
3. **Mod data edits** exist twice. The Studio's schema-driven editor becomes the one writer;
   the Build Tool's draft-and-apply commands become callers of it.
4. **Scripting** is spread over three projects with no shared model. The converter's shared form
   is the natural centre; the checkers and templates attach to it.
5. **REX** is missing from the Studio and present everywhere else. Every Studio module needs a
   REX pass, not only a port: region records, `descr_strat.txt` lines, packs, unit files and
   the model database all differ.
6. **Three GUI toolkits.** Choose one (PySide6, as the Studio's window is the largest and LGPL)
   and rebuild the Build Manager's screens in it over time.
7. **Vocabulary**: the Build Tool's generated vocabulary and the REX repository's reference
   lists should feed one catalogue, used by checks, script tools and the simulator alike.

## Squirrel API documentation and the testing hub

Both are Warrior_Queen's, under the same CC BY-NC-SA 4.0 plus source terms, reviewed 2026-12-19.

### squirrel-api-documentation

| What's in it | Use for this project |
|---|---|
| `api.d.nut`, 9,135 lines: the engine's Squirrel API as Quirrel source with empty bodies, generated by the engine itself (`--generate-script-docs`). 86 classes and about 950 functions, each property with its type and read-only or read/write, each function with parameters and return type, and notes such as "Medieval II only" (165 of them) | **The best machine-readable source found for the scripting API.** Parse it into the vocabulary catalogue (Step 4.4). It lets `twex script check` flag unknown members, wrong argument counts, writes to read-only properties and M2EX-only members used in a REX script, none of which the three existing checkers can do |
| `app.js`, `index.html`, `style.css`: a static site that parses that file in the browser and shows it as documentation | The parser's block rules are simple enough to port to Python. The site itself can be linked, or reused as the GUI's API reference panel |

Limits: one snapshot, with no engine commit named in the file, and no README. The file says it
is not a full check; the engine's own analyser against live bindings is. The catalogue must
record which engine build each API file came from, and regenerating it belongs in the engine
track once the source is reachable.

### rex-m2ex-testing-hub

| What's in it | Use for this project |
|---|---|
| `rex_data_lint.py` (323 lines): reference checks for RTW/REX data. Campaign sections, header factions against `descr_sm_factions.txt`, strat references, regions, duplicate ownership, unit ownership, faction entries in character, banner and name files, senate superfactions, `descr_ex max_factions`, clone factions, slave block order, missing textures. JSON output, a base folder behind the mod | **The REX half of Check map.** The Studio's rules are M2EX only; this is the same kind of check for REX and already takes a mod plus a base folder as twex does. Port the rules into Step 2 beside the Studio's, one shared finding format |
| `rex_check.py` and `rex_testhub.cpp`: read the build hash out of `REX.exe` or `M2EX.exe` (the crash reporter's watermark, with `system.log.txt` as fallback) and match it to a build matrix | `twex engine status`: which build is installed. Needed by every log report, test result and simulator calibration run, so results name the build they came from |
| `matrix.json`, `pack.json` format: test packs as overlays or whole mod folders, each needing named build features, with expected results | The format for the plan's "reproducible test packs". Adopt it unchanged so packs work in both tools. The packs themselves are private and were not seen |
| `install_pack.py`: copies an overlay into a mod folder, with backups | Overlaps the Build Tool's `deploy` and the Studio's save history. A third writer: route it through the one save plan |
| `rex_feature_scan` and `features.tsv`: 85 catalogued script commands and features, scanned for in a mod | The start of the plan's porting report and "engine change impact": which engine features a mod uses |
| `rr_scripting_gap.py` and its report: Rome Remastered's documented commands, conditions, events and console commands against what the engine source has (0 commands, 15 conditions, 53 events missing at the commit it read) | A second vocabulary source, and the model for a REX against M2EX gap report. It needs the private engine source to regenerate |
| Issue forms, privacy rules, disclaimer | The privacy rules (no game data, no personal paths in logs) should apply to any log or report twex bundles |

Limits: REX-first (the M2EX packs are on its roadmap), the packs are private, and the Feral
documentation indexes under `docs/feral` are snapshots of third-party material that its
licence does not cover, so they are a reference to link, not text to copy.

### What changes in the plan

- Step 2 gains a second source: the Studio's rules for M2EX, `rex_data_lint` for REX.
- Step 4 gains build detection from the exe, and the test-pack format.
- Step 5 gains the API file as the base of a real Squirrel checker.

## Where twex 0.3.0 stands

The last column of the table above is as it was at 0.2.0. Since then:

| Area | In twex 0.3.0 | Still with its source |
|---|---|---|
| Engine source: fetch, branch, build | Source check, build plan, doctor; nothing is run | Fetch, branches, the VM pipeline, running the build: Build Tool |
| Install a build | From an unpacked package, as a save plan with undo; wrong-game refusal | `.7z` unpacking, disk-space check, retention: Build Tool |
| Find the game folders | `engine status` on a folder you name: engines, build commit, mods | Detecting installs: Build Tool |
| Run the game and read the log | The Studio's log and crash reader, for both games; `log`, `triage`, with the last error and the likeliest causes (Rovdyr's method) | Starting the game, headless load tests: Studio, Build Tool |
| Engine modding | no | Build Tool's `m2tw-modding` |
| Engine vocabulary | Events and conditions per engine, searchable and compared | Commands; the REX reference lists |
| Campaign script and Squirrel | Converter, API search and comparison, new module or plugin, a light REX check | The three checkers and the M2EX and REX template sets: Script Templates |
| Map painting, new maps, generators | no | Studio |
| `descr_strat.txt` editing | 15 operations for both games, by command and MCP tool | Armies, campaign objects: Studio |
| Mod data editors | Read for checking only | Studio; Build Tool's `edit-data` |
| New mod folder | Both games, with a campaign and a script | Starter map, files out of packs: Studio |
| Checks | About 95 codes over campaign, factions, units, battle models, buildings, the region map and the heights map's size, references, strings, script, files; 6 fixes | Heights contents and other map layers, and their fixes: Studio. Banners, textures: testing hub |
| Safe saving | Every writer goes through one save plan, history and undo | The map-document half: Studio |
| File formats | Text, strat, regions, units, TGA reading, mod data references, `.pack` v3/v4 and `.pak` reading | HGT, model database, `.strings.bin`, writing packs: Studio |
| UI and HUD | no | Studio; UI editor |
| MCP server | 35 tools, 10 of them able to write behind `save` | The Studio's 35 map tools |
| Headless CLI with JSON | Yes, for everything | |
| GUI | A first PySide6 window: check, campaign, simulation, scripting, engine, history, About | The Studio's map window; the Build Manager |
| REX support | Every feature, tested beside M2EX | |
| Tests | 169 | |
| Campaign and battle AI (0.7) | Both games: reads, checks and edits `descr_campaign_ai_db_ex.xml` (M2EX) and the personas in `descr_strat.txt` (both), `config_ai_battle.xml` and `descr_formations_ai.txt`; explains, surveys and compares labels; presets and profiles to share between mods; see [AI.md](AI.md) | How presets play in a real campaign: not measured |
| Engine additions (0.8) | Both games: the switch files read as the engine's parsers read them, with safe edits; M2EX/REX unit lines (dismounting, spacing, soldiers blocks, replenishment); REX senates; event counters, pools and capability words; scripts against the engine's current Squirrel and Lua API; see [EX.md](EX.md) | How a switch or unit change plays: not tested in game |
| Battle animations (1.0) | `.cas` clips read, previewed and changed; descr_skeleton.txt, descr_skeleton_ex.txt and descr_engine_skeleton.txt read as the engine reads them and edited; the packs listed, unpacked and built; models', monsters' and scripts' skeletons checked (`twex/anim`, `anim ...`, `twex_anim_*`, the Animations page, `check --only anim`) | (1.1 closes these, below) |
| Battle animations (1.1) | a clip on the unit's .mesh model (skinned as the engine does); campaign map characters (descr_model_strat.txt, map slots, .cas model geometry, checks); skeletons.dat written, verified against a real pack and read (`anim/mesh.py`, `casgeo.py`, `strat.py`, `skelpack.py`, `bridge.py`, `anim models|model|model-pose|strat|strat-model|skelpack-*|blender-*`); the Blender add-on | skeletons.dat writing untested until verified on the game's own pack; textures on the model; new motion is made in Blender |
| Assistant agents | The TWEX Agent (twex-agent by KingSav3ge / Ian Cameron): a lead agent and twenty-two helpers (an AI helper since 0.7; since 0.8 a campaign AI and a battle AI designer under it, and seven more; since 1.0 an animator), its skill, commands and edit guard, installed with `agents install` or written out whole with `agents plugin`; `tests/test_agent_sync.py` keeps its tool map in step with TWEX's commands and tools | |

**The engine repository** was reached after this map was first written, through the owner's
private fork, one file at a time: documentation, `build.py`, the data trees' text files and the
generated script API. `src/` was not read.
