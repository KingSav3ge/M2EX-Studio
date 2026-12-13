# M2EX Studio

A Windows desktop editor for Medieval II: Total War mods that run on M2EX.
Paint the campaign map, set up the campaign, edit units, buildings and
factions, check everything for problems, and save it with a backup you can
undo.

![M2EX Studio with a generated island open: paint tools on the left, the province map in the middle, the selected settlement's details on the right](docs/studio.png)

Current version: **2.0.0-stage22**

## What it does

- **Map painting:** regions, heights, ground types, climates and features,
  with brushes, shapes, a bucket and copy and paste. Settlements and ports are
  protected from stray strokes. Maps with signed heights (`map_heights.hgt`)
  are supported, as well as ordinary TGA ones.
- **New maps:** a whole new campaign on its own map, from a random island, a
  picture or the real world, up to 4,095 tiles a side and 4,096 provinces.
- **Generators:** ground types, climates, rivers, and real-world heights,
  climates and OpenStreetMap features.
- **Campaign:** start date and settings, factions, diplomacy, characters and
  armies, resources, forts and watchtowers.
- **Mod data:** units, buildings, traits, ancillaries, factions, interface
  pictures and text. Import units and factions from another mod, or start a
  new mod folder.
- **Check map:** finds what would crash the game, stop the mod loading or look
  wrong, and fixes many of those problems for you.
- **Run and read the log:** start the mod in M2EX, then see the game's errors
  grouped, with the common ones explained.
- **Assistant tools:** Claude and Codex can use the same engine to inspect,
  edit, check and save a mod.

The [user guide](docs/GUIDE.md) covers each of these in full.

## Getting started

### What you need

- Windows
- Python with NumPy and Pillow (run on Python 3.12 and 3.13)
- PySide6-Essentials, for the window

The launcher uses `..\..\Runtime\python\python.exe` if it exists, as it does in
the DLVA modding library, and otherwise the `python` on your PATH. On your own
Python, install the packages with:

```powershell
python -m pip install numpy pillow PySide6-Essentials
```

Don't use `pip --user`: the launcher ignores packages installed that way.
Without installing it, PySide6 can also come from a `vendor` folder, or from
wheel files in a `wheels` folder, beside `run.py`.

### Open a mod

1. Double-click **M2EX Studio.cmd**.
2. Choose **File > Open mod...** and pick the mod's folder, the one with `data`
   inside it.
3. Pick a system on the left: Paint, Provinces, Campaign, Check and so on.
4. Choose **Review and save** to see every file that would change before
   anything is written.

The last mod you used opens again next time. If the Studio doesn't start, this
reports what it found and, given a mod folder, reads its map:

```powershell
python run.py --check "C:\path\to\mod"
```

## Your files are safe

- Edits stay in memory until you choose **Review and save**.
- Each file a save replaces is first copied to `.m2ex-studio\history` inside the
  mod. **History > Undo selected save** puts the files back.
- Only files that changed are written. Text keeps its encoding and line
  endings, and map images keep their format.

Try it on a copy of your mod first. The automated tests cover the editor and
the files it writes; they don't show that a mod loads or plays, so test your
changes in the game.

## Use it with Claude or Codex

The Studio can run without its window, as a local tool server with 35
`studio_*` tools. Use it on a mod only when the window has no unsaved work on
the same mod.

- **Codex:** double-click **Connect Codex.cmd**, then restart Codex. See
  [Codex setup](integration/CODEX.md).
- **Claude Code:** the [assistant plugin](integration/assistant-plugin/README.md)
  starts the tools. It needs `M2EX_STUDIO_HOME` set to this folder and
  `M2EX_STUDIO_PYTHON` set to your Python.
- **Anything else that speaks MCP:** run `python run.py --mcp`.

The [guide](docs/GUIDE.md#the-studio-as-a-plugin) lists the tools.

## Use it in a browser

Double-click **M2EX Studio (browser).cmd** to view a map, run Check map and
download its fixes without Qt. It runs this same engine, and can't write to
your mod. It doesn't paint or edit the campaign yet. See
[the browser edition](web/README.md).

## Development

| Folder | What's in it |
|---|---|
| `m2studio/formats` | Reading and writing the game's file formats |
| `m2studio/game` | What those files mean: provinces, campaign, factions, units |
| `m2studio/edit` | The open map, undo, painting, generators, importing, saving |
| `m2studio/check` | Check map's rules and fixes |
| `m2studio/ui` | The window |
| `m2studio/mcp` | The tools for Claude and Codex |
| `m2studio/plugins` | Built-in plugins (the DLVA Forge) |
| `web` | The browser edition |
| `integration` | Assistant plugin, Codex setup and shared file formats |
| `tests` | Automated tests, which write only to temporary copies |

Run the tests with:

```powershell
python -m unittest discover -s tests
```

The window tests need PySide6 installed where Python can import it. Set `M2EX_SAMPLE_MOD` to a mod folder to run the real-file
tests too.

NumPy, Pillow (HPND) and PySide6 (LGPL-3.0) are used as installed; none
are included here.

## More

- [User guide](docs/GUIDE.md): every feature in detail
- [Version history and test records](docs/HISTORY.md)
- [Handoff log](HANDOFF.md): development notes, newest first
- [Connecting the Studio and the assistants](integration/README.md)
