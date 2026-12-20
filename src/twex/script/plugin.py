"""Starting a Squirrel script for a mod.

How the engines load scripts (docs/scripting/README.md in the engine source):

  * The base game ships script/manifest.nut and script/main.nut. Its main
    requires every .nut under script/modules once, on the first campaign
    map or battle frame. Files resolve through the mod overlay, so a mod
    that puts script/modules/<name>.nut in its folder gets it loaded with
    no manifest of its own. This is kind "module".
  * A mod can also be a plugin of its own: script/manifest.nut (name, entry,
    apiVersion) and its entry file, which is read from the mod's folder
    only. Base loads first, then the mod. This is kind "plugin".

Both return file contents for a save plan; nothing is written here.
"""
from __future__ import annotations

import re
from typing import Dict

from ..games import GameProfile

NAME = re.compile(r"^[a-z][a-z0-9_]{0,40}$")


def _module(name: str, game: GameProfile) -> str:
    return f"""// {name}.nut - a {game.title} script module.
// Loaded by the base game's script/main.nut on the first campaign map or battle frame.
// Look names up with: twex script api <word> --game {game.id}

local state = {{ turns = 0 }}

::events.on("campaignMapLoaded", function(...) {{
    println("{name}: campaign map loaded")
}})

return state
"""


def files(name: str, game: GameProfile, kind: str = "module") -> Dict[str, bytes]:
    if not NAME.match(name or ""):
        raise ValueError("a script name is lower-case letters, digits and _, starting with a letter")
    if kind not in ("module", "plugin"):
        raise ValueError("kind is module or plugin")
    out: Dict[str, str] = {}
    if kind == "module":
        out[f"script/modules/{name}.nut"] = _module(name, game)
    else:
        out["script/manifest.nut"] = (f"// The plugin manifest: name, entry script and API version.\n"
                                      f"return {{\n    name = \"{name}\"\n    entry = \"{name}_main\"\n    apiVersion = 1\n}}\n")
        out[f"script/{name}_main.nut"] = (f"// {name}'s entry point. Read from this mod's folder only; the base game's\n"
                                          f"// own entry has already run.\n\n"
                                          f"println(\"{name}: plugin loaded\")\n\n"
                                          f"::events.on(\"campaignMapLoaded\", function(...) {{\n"
                                          f"    println(\"{name}: campaign map loaded\")\n}})\n")
    return {rel: text.encode("utf-8") for rel, text in out.items()}
