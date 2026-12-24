# The window and the launcher

**1.3.1:** the "Settings, crashes and engine tools" page has a **TWIT's runs** tab: how TWIT's own runs went
(ok, problems, refused, crashed), the last failures, and each checked mod's open, new and solved issues.

**1.1.0:** the Animations page's Clips tab has a **Model** row (a unit's `.mesh` or a campaign `.cas`
model drawn moving with the bones), and three new tabs: **Campaign map** (descr_model_strat.txt
characters, their map slots, a preview on the idle clip), **Skeleton pack** (verify TWIT's
skeletons.dat writer against a real pack, write the mod's pack - untested - and read every field)
and **Blender** (the add-on, a clip out, a clip back). Picture: [a model on a clip](images/window-anim-model.png).

**1.0.0:** a new page, **Animations** ([docs/ANIMATION.md](ANIMATION.md), `gui/anim_page.py`), with five
tabs. Skeletons: the route the game reads its animations by, every skeleton type with where it comes
from and the models using it (double-click one to see it as the engine reads it), who plays a `.cas`,
the slot words, and Check animations. Clips: open a `.cas` to see its keys, bones and problems, and
its bones drawn as a stick figure from the front, side or top, with a frame slider and Play at the
game's 20 frames a second; compare two clips' bones; retime by speed or length, trim, fix an odd key
count, close a loop, reverse, or any operation as JSON, to the same file or a new one. Skeleton files:
edits to `descr_skeleton.txt`, `descr_skeleton_ex.txt` and `descr_engine_skeleton.txt` as operations,
and the option-order fix. Packs: list, one packed type, unpack, build the mod's clip pack. Scripted
(M2EX): `animations.register` definitions, checked and written. Picture: [the Animations page](images/window-anim.png).

**0.5.0:** the tabs became pages chosen from a rail on the left, each with a title and a
sentence on what it is for; the type is larger (at least 10.5 pt) and results are formatted
(`gui/look.py`). The **Map** page holds M2EX Studio's editor whole (`gui/map_page.py`): it is
built the first time the page is shown and opens the top row's mod; it keeps its own menus,
toolbar, Review and save, and undo, and its saves land in the same `.twex/history` as TWIT's.
The shared Results pane hides on that page. Closing TWIT with unsaved map edits asks to save,
discard or cancel. The **Interface** page edits Rome's `.sd.xml` and `.lnt` files
(`gui/ui_page.py`). Pictures (this page's were all taken when TWIT was called TWEX), taken on Linux with no screen: [the Map page](images/window-map.png), [Check and fix](images/window-check.png).
The map editor's settings and your own plugins are in TWIT's settings
folder (`%APPDATA%\TWIT`, or `TWIT_CONFIG`). The launcher now installs numpy and Pillow with
PySide6 (`.[gui]`), and sets itself up again by itself because `pyproject.toml` changed.

**0.7.0:** two new pages, **Campaign AI** and **Battle AI** ([docs/AI.md](AI.md)). Campaign
AI lists every label and who uses it, shows one label's decisions, explains what it decides in a
situation you set, surveys and compares labels and presets, builds a label from a preset with
your settings, gives factions a label and personas, and writes or brings in profiles. Battle AI
shows the value the engine ends up with for every `config_ai_battle.xml` setting, sets values or a
preset, fills in missing difficulties, edits `descr_formations_ai.txt`, and lists the
`descr_ex.txt` settings that change the AI. Pictures: [Campaign AI](images/window-cai.png),
[Battle AI](images/window-bai.png).

TWIT is for people as much as for AI. Since 0.4.0 a modder can open it by double-click on
Windows, with no command prompt, and every tool the command line has is in the window.

## Two ways to start it

| | `TWIT.bat` | `TWIT.exe` (built with PyInstaller) |
|---|---|---|
| Who it suits | You, and anyone who has Python 3.10+ | Modders who have never installed Python |
| What you hand out | The TWIT folder (source and all) | The installer or the portable zip from [Releases](https://github.com/KingSav3ge/TWIT-EMT/releases/latest) |
| First start | Sets up `.venv` in the TWIT folder and installs PySide6, numpy and Pillow (a few minutes, needs the internet once) | Nothing to set up |
| Later starts | Opens at once | Opens at once |
| Code changes | Take effect at once (TWIT is installed editable) | Need a new build |
| AI clients (MCP) | `.venv\Scripts\python.exe -m twit mcp` | `twit-cli.exe mcp`, beside `TWIT.exe` |

Both, because they answer different needs: the `.bat` needs nothing built and keeps working
copies live while TWIT is developed, and the `.exe` is what goes to people who only want to mod.
The window's **AI and agents** page shows the exact MCP lines for whichever one is running.

### TWIT.bat

`TWIT.bat` finds Python (the `py` launcher first, then `python`), and runs
`launcher\twit_launch.py`, which uses only Python's own library:

- **First run**, or after `pyproject.toml` changes (a new TWIT version), or after the folder
  moves: it makes `.venv`, runs `pip install -e ".[gui]"` in it, and writes a stamp. pip's
  output goes to `twit-setup.log` in the TWIT folder.
- **Every run**: it starts the window with `pythonw.exe` (no console) and closes its own window.
- If Python isn't found it says so and offers to open the python.org download page.
- If set-up fails it leaves the console open with the reason; the usual one is no internet.

Nothing is installed for the rest of the computer: delete the TWIT folder and it is gone.

```
TWIT.bat                     open the window
TWIT.bat "C:\path\to\mod"    open it on a mod (or drop the mod folder on TWIT.bat)
TWIT.bat --repair            set up again from nothing
TWIT.bat --cli ARGS...       the command line: TWIT.bat --cli --text check "C:\path\to\mod"
TWIT.bat --mcp               the MCP server on stdin/stdout
```

### TWIT.exe

Most people get it from [Releases](https://github.com/KingSav3ge/TWIT-EMT/releases/latest): `TWIT-VERSION-Setup.exe`
installs it for you alone, without administrator rights, with a Start menu shortcut and an uninstaller that removes only
what Setup put there; `TWIT-VERSION-Portable.zip` runs from any folder.

To build both yourself, run `packaging\build_exe.bat` on a Windows PC with Python 3.10+ and
[NSIS 3](https://nsis.sourceforge.io/) (`--no-installer` does without NSIS). It makes its own build environment
(`.venv-build`) and runs `packaging\build_release.py`, which puts the installer, the zip and `SHA256SUMS.txt` in
`dist\release`. The program itself is the folder `dist\TWIT` with:

- `TWIT.exe`: the window, without a console.
- `twit-cli.exe`: the command line and the MCP server (`twit-cli.exe --text check MOD`, `twit-cli.exe mcp`). It isn't called
  `twit.exe` because Windows ignores case, so that would be `TWIT.exe` itself.
- `_internal\`: Python, Qt and TWIT's data files.
- `README.md`, `CHANGELOG.md`, `LICENSE.md`, `NOTICE.md`, `docs\`, and the licences of Qt, Python and the libraries in `licenses\`.

The spec has no icon yet: put a `.ico` in `packaging/` and name it in `icon=` to give `TWIT.exe` one.
Windows SmartScreen may warn about an unsigned `.exe` downloaded from the internet; that goes
away only with a code-signing certificate.

## The window

Pick the mod in the top row (Browse…, or Recent), and the game or parent mod as **Base data**
when the mod isn't inside the game. Campaign and Game can stay empty: TWIT works them out.
TWIT remembers these, and the last ten mods, between runs.

Each tab gathers the tools for one job; see the table in the README. Results come back as
readable text (the same text as `twit --text`); tick **Show the raw data** for the JSON, and
**Save report…** to keep a result as text or JSON.

Anything that writes is a preview first. Save is offered only for the plan on screen, asks
before writing, backs up every file it replaces, and the History tab undoes it. Two tools are
the exception, as on the command line: **Make the copy** writes a new folder (after a
question), and **Save it as a file…** in script conversion writes the file you choose
(never inside the mod). Unpacking archives never replaces a file that is already there.

Long jobs (a batch of simulations, unpacking archives) run while the window stays usable;
the tabs grey out and a bar in the corner moves until the result is in.

New in 0.9: **Script templates** (KingSav3ge's templates in a table, M2EX or REX set; pick rows to fill the
names, preview adding them with what they need to a game folder; check Squirrel scripts), **Test packs**
(make, check, install with undo, which the installed build can run, the report; the feature scan) and
**Engine edits** (four tabs: events for a mod, additions to the engine committed to a branch, data edits
and trait triggers, branches and builds on a Windows machine over SSH; each edits a JSON draft that starts
with a working example). Branch and remote-build buttons show the commands; tick **Run it** to carry them
out. The Archives page compresses the archives it builds and compiles `.txt` into `.strings.bin`.

**Start the game with it** runs the engine's exe from the game folder: `M2EX.exe` with the
mod's `.cfg` (or `--features.mod=`) for M2EX, `REX.exe -mod:NAME` for REX. **How it starts**
shows that command without running it. After the game closes, **Triage the mod** reads its
log.

## What was and wasn't tested

- The window: every tab's tools, tool by tool, without a screen (`tests/test_gui_tools.py`),
  and a test that fails when a command exists that the window doesn't reach.
- The launcher's logic (`tests/test_launcher.py`), and a real first run and second run on
  Linux: set-up, then the window opened through it.
- `packaging/twit.spec` built on Linux with PyInstaller 6; the built programs listed events,
  converted a script, listed agents, checked and simulated a mod, answered the MCP server's
  tool list, and opened the window.
- **Not yet run on Windows:** `TWIT.bat`, `build_exe.bat` and the Windows `TWIT.exe`. The first
  Windows run is the real test; if something fails, `twit-setup.log` and the console say where.
