"""Entry point for TWIT.exe (the window), when TWIT is frozen with PyInstaller."""
import sys

from twit.gui import main

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    sys.exit(main(args[0] if args else None))
