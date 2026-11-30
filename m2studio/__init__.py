"""M2EX Studio - an editor for Medieval II: Total War mods running on M2EX.

Written from the ground up. It reads and writes the game's own files with its
own code (Python, numpy, Pillow and Qt; nothing else):

  formats/  file encodings: TGA images, map_heights.hgt, text files and their encodings
  game/     what the game's files mean: terrain, regions, names, campaign file
  edit/     changing them: the in-memory map, strokes and undo, saving with
            backups and a history that can undo a save
  check/    rules a map has to keep to
  ui/       the window
"""

__version__ = "2.0.0-stage18"
APP_NAME = "M2EX Studio"
