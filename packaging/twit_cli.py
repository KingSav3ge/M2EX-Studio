"""Entry point for twit-cli.exe (the command line and the MCP server), when TWIT is frozen with PyInstaller.

The TWIT Agent's plugin starts TWIT as `python -m twit mcp` and its edit guard as `python guard.py`. This
program answers to both in Python's place, so the plugin works on a PC without Python. It runs no other scripts.
"""
from pathlib import Path
import runpy
import sys

from twit.cli import main

PLUGIN_SCRIPTS = {"guard.py", "selftest.py"}


def run(args):
    if args[:2] == ["-m", "twit"]:
        args = args[2:]
    elif args and Path(args[0]).name in PLUGIN_SCRIPTS and Path(args[0]).is_file():
        sys.argv = list(args)
        runpy.run_path(args[0], run_name="__main__")
        return 0
    return main(args)


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
