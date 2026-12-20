# TWEX 0.5.0: the map editor, an easier window, and Warrior_Queen's tools

## The map editor (from M2EX Studio)

- **M2EX Studio's whole editor is now part of TWEX** (`src/twex/studio`, from KingSav3ge/M2EX-Studio
  at commit 8282263, version 2.0.0-stage22). Everything it does comes with it: painting regions,
  heights (TGA and signed `.hgt`), ground types, climates and features with brushes, shapes, a
  bucket and copy and paste; new provinces; moving settlements and ports; new maps (random island,
  picture, real world); generators and real-world heights, climates and OpenStreetMap features; the
  campaign's settings, factions, diplomacy, characters, armies, resources, forts and watchtowers;
  units, buildings, traits, ancillaries, factions, interface pictures, text and the HUD; importing
  units and factions from another mod; Check map with fixes; running the mod and reading its log;
  the save history; the DLVA Forge plugin and your own plugins.
- **The window's Map page** holds it: the map in the middle, its tools down the left, the selected
  tile on the right, with its own menus and toolbar. It opens the mod named in TWEX's top row.
- **One history.** The editor's saves go to the mod's `.twex/history` (M2EX Studio used
  `.m2ex-studio/history`), so TWEX's History page and `twex undo` can take a map save back, and
  the editor's History can take back a TWEX save. Saves M2EX Studio made before stay in
  `.m2ex-studio/history`, where M2EX Studio can still undo them.
- **`twex map ...`**: `info`, `tools`, `edit` (the editor's tools run as data on one open map,
  a dry run until `--save`), `render` (a PNG of any view), `check`, `signed-check`,
  `signed-candidate`, `forge-inbox`, `mcp` and `window` (the commands of M2EX Studio's `run.py`).
- **`twex mcp`** now also offers the editor's 35 `studio_*` tools, with M2EX Studio's names, so its
  skills work against TWEX.
- Settings, your own plugins and plugin data live in TWEX's settings folder: `%APPDATA%\TWEX`
  (`map-editor.json`, `plugins\`, `plugin-data\`), or the folder `TWEX_CONFIG` names. The Forge's
  inbox is `plugin-data\forge\inbox` there.
- The map editor needs numpy and Pillow. `pip install "twex-studio[gui]"` (and so `TWEX.bat`)
  installs them; `[map]` installs them without the window.

## An easier window to read

- Pages down the left in place of eleven tabs, each with a title and a sentence on what it is for.
- Larger type (at least 10.5 pt), more room around groups and buttons.
- Results formatted: the first line as a heading, findings coloured by how serious they are,
  section names in bold. The colours follow Windows' light or dark mode.
- "Play and crashes" is now "Play and test"; new **Interface** page.

## From Warrior_Queen's tools

- **Test that it loads** (`twex test-load`, Play and test page, `twex_load_test`): the M2TW Build
  Tool's unattended game-load test in Python. It starts the game once per case (menu, campaign,
  battle) with the tool's arguments, and passes when `system.log.txt` shows the tool's marker while
  the game still runs; a log from before the start doesn't count. It stops only the processes it
  started, and keeps copies of the logs in TWEX's settings folder. On Windows it starts the exe;
  elsewhere give a runner such as `wine`. Shows the plan until `--run`.
- **Run a build** (`twex engine build --run`, Engine page's Build now, `twex_engine_build`), and a
  second build method, `msbuild`: the Build Tool's sequence (NvTriStrip, BaseClasses, then the full
  build, with vcpkg's folder named). MSBuild is found through vswhere when it isn't on PATH.
- **Rome's interface files** (`twex ui ...`, Interface page, `twex_ui_*`): sprite sheets (`.sd.xml`)
  and menu layouts (`.lnt`), from Warrior_Queen's UI editor. A table of sprites or menu pieces to
  change, with the sprite cut from its picture, or the menu's pieces drawn as boxes, beside it.
  Only the numbers that change are rewritten in the file; sprites and pieces off their page are
  reported.

## Archives

- **Build archives** (`twex archive build`, Archives page, `twex_archive_build`): `.pack` v3 in the
  game's own layout, `.pack` v4, Rome's `.pak` (PAK0 and PAK1). Files are stored uncompressed. None
  of Warrior_Queen's repositories writes archives, so this is new; every format reads back through
  TWEX's reader, and v3 through M2EX Studio's too. No built archive has been loaded by the game yet.
- **A fix to reading `.pack` v3.** 0.4.0 read v3 with a layout taken from the engine notes. M2EX
  Studio reads the game's real packs (its author ran it on the real `localized.pack` and
  `data_4.pack`) with a different layout: a 24-byte header, where each record starts, the block
  sizes, then the records. TWEX now reads that layout first and falls back to 0.4.0's.
- **Compiled text** (`twex archive strings`, `twex_strings_bin`): read a `.strings.bin` and turn it
  into the UTF-16 `.txt` a mod keeps, with M2EX Studio's reader. Writing `.strings.bin` is not done.

## Tests

531 tests (17 skipped: DLVA sample files, python-lzo, zstd). New: `tests/studio/` (M2EX Studio's
own 308 tests, pointed at `twex.studio`), `tests/test_050.py` and `tests/test_gui_050.py`.

## Not tested

Nothing here has run on Windows or against the real games: the Map page inside TWEX's window
(M2EX Studio's editor itself has), the load test with the real `M2EX.exe` or `REX.exe`, a real
build, a built archive in the game, Rome's real `.sd.xml` and `.lnt` files.
