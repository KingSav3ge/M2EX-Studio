"""Start the bundled TWIT server over standard input and output."""
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
# The Windows bundle ships TWIT in TWIT/src; in the TWIT-EMT repository it is ../src.
SRC = ROOT / "TWIT" / "src"
sys.path.insert(0, str(SRC if SRC.is_dir() else ROOT.parent / "src"))
from twit.mcp.server import serve

if __name__ == "__main__":
    raise SystemExit(serve())
