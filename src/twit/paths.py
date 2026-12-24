"""Where TWIT keeps its own settings and caches (never inside a mod).

TWIT_CONFIG names another folder (tests, a second profile). Otherwise it is
%APPDATA%\\TWIT on Windows and ~/.config/TWIT elsewhere.

TWIT was called TWEX up to 1.3.3. Every TWIT_* environment variable still
answers to its old TWEX_* name, and the first time TWIT needs its own folder it
copies the settings, run log and plugins out of the old TWEX one. The old folder
is only read: TWEX 2.0 is another program and uses that name.
"""
from __future__ import annotations

import os
import sys
import shutil
from pathlib import Path
from typing import Optional

REMADE = ("pack-cache", "builds", "game-tests", "logs")     # large, and made again when needed: not copied


def env(name: str, default: Optional[str] = None) -> Optional[str]:
    """The environment variable TWIT_<name>, or TWEX_<name> as it was called up to 1.3.3."""
    for prefix in ("TWIT_", "TWEX_"):
        got = os.environ.get(prefix + name)
        if got is not None:
            return got
    return default


def carried_over(new: Path, old: Path) -> Path:
    """new, filled once from the old TWEX folder if new isn't there yet."""
    if new.exists() or not old.is_dir():
        return new
    part = new.with_name(f"{new.name}.{os.getpid()}.part")
    try:
        shutil.copytree(old, part, ignore=lambda folder, names: [n for n in names if n in REMADE]
                        if Path(folder) == old else [])
        part.rename(new)
    except (OSError, shutil.Error):         # unreadable, or another TWIT was first: start with what is there
        shutil.rmtree(part, ignore_errors=True)
    return new


def config_dir() -> Path:
    named = env("CONFIG")
    if named:
        return Path(named)
    if os.name == "nt" and os.environ.get("APPDATA"):
        base = Path(os.environ["APPDATA"])
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return carried_over(base / "TWIT", base / "TWEX")


def map_settings() -> Path:
    """The map editor's settings (recent mods, last place, paint options)."""
    return config_dir() / "map-editor.json"


def plugins_dir() -> Path:
    """Where the map editor looks for your own plugins: plugins/<id>/plugin.json."""
    return config_dir() / "plugins"


def frozen() -> bool:
    """Running from the built TWIT (TWIT.exe or twit-cli.exe), which has no Python of its own to call."""
    return bool(getattr(sys, "frozen", False))


def cli_exe() -> Path:
    """The built TWIT's command line, beside TWIT.exe. Windows ignores case, so it can't be called twit.exe."""
    return Path(sys.executable).with_name("twit-cli.exe" if os.name == "nt" else "twit-cli")
