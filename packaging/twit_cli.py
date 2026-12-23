"""Entry point for twit.exe (the command line and the MCP server), when TWIT is frozen with PyInstaller."""
import sys

from twit.cli import main

if __name__ == "__main__":
    sys.exit(main())
