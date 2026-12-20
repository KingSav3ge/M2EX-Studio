"""Entry point for twex.exe (the command line and the MCP server), when TWEX is frozen with PyInstaller."""
import sys

from twex.cli import main

if __name__ == "__main__":
    sys.exit(main())
