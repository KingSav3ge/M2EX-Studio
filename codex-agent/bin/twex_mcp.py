"""Start the bundled TWEX server over standard input and output."""
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
# The Windows bundle ships TWEX in TWEX/src; in the TWEX-EMBT repository it is ../src.
SRC = ROOT / "TWEX" / "src"
sys.path.insert(0, str(SRC if SRC.is_dir() else ROOT.parent / "src"))
from twex.mcp.server import serve

if __name__ == "__main__":
    raise SystemExit(serve())
