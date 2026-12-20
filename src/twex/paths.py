"""Where TWEX keeps its own settings and caches (never inside a mod).

TWEX_CONFIG names another folder (tests, a second profile). Otherwise it is
%APPDATA%\\TWEX on Windows and ~/.config/TWEX elsewhere.
"""
from __future__ import annotations

import os
from pathlib import Path


def config_dir() -> Path:
    env = os.environ.get("TWEX_CONFIG")
    if env:
        return Path(env)
    if os.name == "nt" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "TWEX"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "TWEX"


def map_settings() -> Path:
    """The map editor's settings (recent mods, last place, paint options)."""
    return config_dir() / "map-editor.json"


def plugins_dir() -> Path:
    """Where the map editor looks for your own plugins: plugins/<id>/plugin.json."""
    return config_dir() / "plugins"
