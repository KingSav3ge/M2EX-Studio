"""Entry point for TWEX.exe (the window), when TWEX is frozen with PyInstaller."""
import sys

from twex.gui import main

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    sys.exit(main(args[0] if args else None))
