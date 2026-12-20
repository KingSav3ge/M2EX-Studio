"""TWEX's map editor: M2EX Studio, an editor for Medieval II: Total War mods
running on M2EX, by KingSav3ge / Ian Cameron of T!DEMarch Studios
(https://github.com/KingSav3ge/M2EX-Studio, commit 8282263, 2026-12-12),
ported into TWEX with its author's agreement. Modified for TWEX: the package
is twex.studio; saves share TWEX's history (<mod>/.twex/history); settings,
plugins and plugin data live in TWEX's settings folder (twex.paths); the
Codex set-up helper is left out (TWEX's window gives the MCP lines); run.py's
commands are `twex map ...` (studio/cli.py); the window can sit inside
TWEX's own window (TWEX's Map page). See NOTICE.md.

What follows is the Studio's own description.

Written from the ground up. It reads and writes the game's own files with its
own code (Python, numpy, Pillow and Qt; nothing else):

  formats/  file encodings: TGA images, map_heights.hgt, text files and their encodings
  game/     what the game's files mean: terrain, regions, names, campaign file
  edit/     changing them: the in-memory map, strokes and undo, saving with
            backups and a history that can undo a save
  check/    rules a map has to keep to
  ui/       the window
"""

__version__ = "2.0.0-stage22"
APP_NAME = "M2EX Studio"
