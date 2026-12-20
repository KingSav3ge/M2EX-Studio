"""Opens TWEX (Total War Extended: Engine & Mod Building Tool) without a command prompt.

TWEX.bat runs this with whatever Python 3.10+ it finds. It uses only Python's
own library, because TWEX isn't installed yet when it first runs.

  First run:   makes a private Python environment in .venv beside this folder,
               installs TWEX and PySide6 into it (needs the internet once), then
               opens the window. Everything goes in that one folder: nothing is
               installed for the rest of the computer.
  Later runs:  open the window at once. When pyproject.toml changes (a new TWEX
               version) or the folder has moved, it sets up again first.

  TWEX.bat                     open the window
  TWEX.bat MOD_FOLDER          open it on a mod (or drop the mod folder on TWEX.bat)
  TWEX.bat --repair            set up again from nothing, then open the window
  TWEX.bat --cli ARGS...       run the command line instead, e.g. --cli --text check MOD
  TWEX.bat --mcp               run the MCP server on stdin/stdout, for an AI client
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import List, Optional, Sequence

LAUNCHER_VERSION = "1"
MIN_PYTHON = (3, 10)
WINDOWS = os.name == "nt"
STAMP_NAME = "twex-installed.txt"
LOG_NAME = "twex-setup.log"
WINDOW_LOG = "twex-window.log"


def app_root() -> Path:
    """The TWEX folder: the one with pyproject.toml, above launcher/."""
    return Path(__file__).resolve().parent.parent


def venv_dir(root: Path) -> Path:
    return root / ".venv"


def venv_python(venv: Path, windowed: bool = False) -> Path:
    if WINDOWS:
        return venv / "Scripts" / ("pythonw.exe" if windowed else "python.exe")
    return venv / "bin" / "python"


def stamp(root: Path) -> str:
    """What the environment was set up for: this launcher, this Python, this folder and pyproject.toml.
    When any of them changes, the environment is set up again."""
    h = hashlib.sha256()
    h.update(LAUNCHER_VERSION.encode())
    h.update(("%d.%d" % sys.version_info[:2]).encode())
    h.update(str(root).lower().encode() if WINDOWS else str(root).encode())
    h.update((root / "pyproject.toml").read_bytes())
    return h.hexdigest()


def needs_setup(root: Path) -> Optional[str]:
    """Why the environment must be (re)made, or None when it is ready."""
    venv = venv_dir(root)
    if not venv_python(venv).is_file():
        return "first run: setting up TWEX's own Python environment"
    mark = venv / STAMP_NAME
    if not mark.is_file():
        return "the last setup didn't finish: setting up again"
    if mark.read_text(encoding="utf-8").strip() != stamp(root):
        return "TWEX changed, or its folder moved: setting up again"
    return None


def setup_commands(root: Path) -> List[List[str]]:
    """The installs setup runs inside the new environment, in order."""
    py = str(venv_python(venv_dir(root)))
    return [[py, "-m", "pip", "install", "--upgrade", "pip"],
            [py, "-m", "pip", "install", "-e", f"{root}[gui]"]]


def setup(root: Path, out=print, run=subprocess.run) -> None:
    """Make .venv and install TWEX with the window into it. Raises RuntimeError with a readable reason."""
    import venv as venv_mod
    venv = venv_dir(root)
    if venv.exists():
        shutil.rmtree(venv)
    out(f"Making {venv} ...")
    venv_mod.EnvBuilder(with_pip=True, clear=True).create(str(venv))
    log = root / LOG_NAME
    with log.open("w", encoding="utf-8") as fh:
        for cmd in setup_commands(root):
            out("Running: " + " ".join(cmd))
            fh.write("$ " + " ".join(cmd) + "\n")
            fh.flush()
            got = run(cmd, stdout=fh, stderr=subprocess.STDOUT, cwd=str(root))
            if got.returncode:
                raise RuntimeError(f"That install failed (exit code {got.returncode}). {log} has pip's own "
                                   "words. Most often it is no internet connection: connect and run TWEX.bat again.")
    (venv / STAMP_NAME).write_text(stamp(root), encoding="utf-8")
    out("TWEX is set up.")


def window_command(root: Path, mod: Optional[str]) -> List[str]:
    cmd = [str(venv_python(venv_dir(root), windowed=True)), "-m", "twex", "gui"]
    return cmd + [mod] if mod else cmd


def cli_command(root: Path, args: Sequence[str]) -> List[str]:
    return [str(venv_python(venv_dir(root))), "-m", "twex", *args]


def open_window(root: Path, mod: Optional[str], wait: float = 3.0) -> Optional[str]:
    """Start the window on its own, so this console can close. If it closes again within a few
    seconds with an error, return what it said (from twex-window.log)."""
    kw: dict = {"cwd": str(root), "close_fds": True}
    if WINDOWS:
        kw["creationflags"] = 0x00000008 | 0x00000200      # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    log = root / WINDOW_LOG
    with log.open("w", encoding="utf-8") as err:
        proc = subprocess.Popen(window_command(root, mod), stdin=subprocess.DEVNULL, stdout=err, stderr=err, **kw)
    try:
        code = proc.wait(timeout=wait)
    except subprocess.TimeoutExpired:
        return None                                       # still open: all is well
    if code == 0:
        return None
    said = log.read_text(encoding="utf-8", errors="replace").strip()
    return f"The window closed at once (exit code {code}).\n{said[-3000:] or '(it said nothing)'}"


def main(argv: Optional[Sequence[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if sys.version_info < MIN_PYTHON:
        print("TWEX needs Python %d.%d or newer; this is %d.%d. Install a newer Python from python.org and run "
              "TWEX.bat again." % (MIN_PYTHON + sys.version_info[:2]))
        return 1
    root = app_root()
    if not (root / "pyproject.toml").is_file():
        print(f"TWEX.bat has to stay in the TWEX folder (the one with pyproject.toml); {root} isn't it.")
        return 1
    repair = "--repair" in argv
    argv = [a for a in argv if a != "--repair"]
    why = "repair asked for: setting up again" if repair else needs_setup(root)
    if why:
        print(f"TWEX: {why}. This takes a few minutes and needs the internet once.")
        try:
            setup(root)
        except (OSError, RuntimeError, subprocess.SubprocessError) as e:
            print(f"\nSetup didn't finish: {e}")
            return 1
    if argv and argv[0] == "--cli":
        return subprocess.call(cli_command(root, argv[1:]), cwd=os.getcwd())
    if argv and argv[0] == "--mcp":
        return subprocess.call(cli_command(root, ["mcp"]))
    mod = argv[0] if argv else None
    if mod and not Path(mod).is_dir():
        print(f"{mod} isn't a folder: opening TWEX without a mod.")
        mod = None
    failed = open_window(root, str(Path(mod).resolve()) if mod else None)
    if failed:
        print(failed)
        print("\nTry TWEX.bat --repair to set TWEX up again.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
