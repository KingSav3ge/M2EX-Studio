"""Studio plugins: what a plugin is and where the Studio finds them.

A plugin is a folder with a ``plugin.json``::

    {"format": "m2ex-studio.plugin/1", "id": "forge", "name": "DLVA Forge",
     "version": "1.0.0", "api": 1, "description": "...",
     "module": "twit.studio.plugins.forge"}

Built-in plugins live in this package (``twit.studio/plugins/<id>/``) and name
their module. A plugin of your own goes in the ``plugins`` folder beside
``run.py`` (``plugins/<id>/plugin.json`` and ``plugins/<id>/plugin.py``).
The Studio never looks anywhere else. A plugin is Python that runs inside
the Studio with the same rights as the Studio, so only put plugins there
that you trust.

The module has a ``register(ctx)`` function; ``ctx`` is the Studio's side of
the bargain (see ``twit.studio.ui.pluginhost.StudioContext``): a plugin adds
its own tabs to the system rail and hears when a mod opens, the selection
changes or a save is made. This module has no Qt in it so it can be tested
on its own.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional

FORMAT = "m2ex-studio.plugin/1"
#: the plugin interface this Studio offers; a plugin asking for a newer one is refused
API = 1
MANIFEST = "plugin.json"
ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,31}$")
BUILTIN_DIR = Path(__file__).resolve().parent


class PluginError(Exception):
    pass


@dataclass
class PluginInfo:
    id: str
    name: str
    version: str
    api: int
    description: str = ""
    module: str = ""                  # built-in: an importable module
    folder: Optional[Path] = None
    builtin: bool = False
    #: why it couldn't be read or loaded; empty when fine
    problem: str = ""
    enabled: bool = True
    loaded: bool = False
    systems: List[str] = field(default_factory=list)

    @property
    def status(self) -> str:
        if self.problem:
            return f"not loaded: {self.problem}"
        if not self.enabled:
            return "switched off"
        return "loaded" if self.loaded else "not loaded"


def read_manifest(folder: Path, builtin: bool) -> PluginInfo:
    """A plugin's ``plugin.json``. Anything wrong comes back as ``problem``
    rather than an exception, so one bad plugin can't stop the Studio."""
    path = folder / MANIFEST
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return PluginInfo(folder.name, folder.name, "?", 0, folder=folder, builtin=builtin,
                          problem=f"{MANIFEST} can't be read: {exc}")
    if not isinstance(raw, dict):
        return PluginInfo(folder.name, folder.name, "?", 0, folder=folder, builtin=builtin,
                          problem=f"{MANIFEST} is not an object")
    pid = raw.get("id")
    info = PluginInfo(pid if isinstance(pid, str) else folder.name,
                      str(raw.get("name") or folder.name), str(raw.get("version") or "?"),
                      raw.get("api") if isinstance(raw.get("api"), int) else 0,
                      str(raw.get("description") or ""), str(raw.get("module") or ""),
                      folder, builtin)
    if raw.get("format") != FORMAT:
        info.problem = f"its format is not {FORMAT}"
    elif not isinstance(pid, str) or not ID_RE.match(pid):
        info.problem = "its id must be 2-32 lower-case letters, digits or _ and start with a letter"
    elif pid != folder.name:
        info.problem = f"its id ({pid}) is not its folder's name ({folder.name})"
    elif not 1 <= info.api <= API:
        info.problem = f"it needs plugin interface {info.api}; this Studio has {API}"
    elif builtin and not info.module.startswith("twit.studio.plugins."):
        info.problem = "a built-in plugin must name its module in twit.studio.plugins"
    elif not builtin and not (folder / "plugin.py").is_file():
        info.problem = "it has no plugin.py"
    return info


def discover(user_dir: Optional[Path] = None, disabled: Iterable[str] = ()) -> List[PluginInfo]:
    """Built-in plugins, then the user's, by id. A user plugin can't take a
    built-in's id."""
    off = set(disabled)
    found: Dict[str, PluginInfo] = {}
    roots = [(BUILTIN_DIR, True)]
    if user_dir is not None:
        roots.append((Path(user_dir), False))
    out: List[PluginInfo] = []
    for root, builtin in roots:
        if not root.is_dir():
            continue
        for folder in sorted(p for p in root.iterdir() if p.is_dir() and (p / MANIFEST).is_file()):
            info = read_manifest(folder, builtin)
            if not info.problem and info.id in found:
                info.problem = f"another plugin already has the id {info.id}"
            if not info.problem:
                found[info.id] = info
            info.enabled = info.id not in off
            out.append(info)
    return out
