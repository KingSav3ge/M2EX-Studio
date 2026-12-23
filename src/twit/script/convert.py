"""Campaign text scripts to Squirrel, Lua or another text dialect.

This calls the Total War Script Converter by Warrior_Queen
(https://github.com/unlimited-fun-ship-it/totalwar-script-converter), whose
Python reference implementation is kept unchanged in
src/twit/vendor/twscript. Its profiles: rtw-text, rtw-bi-text,
rtw-alex-text, rex-text, rr-text (Rome Remastered), m2tw-text as sources;
rex-squirrel, m2ex-squirrel, lua and the text dialects as targets.

Nothing is written here: convert returns the converted text and the
converter's report (what it could not map is listed, not dropped), and the
caller saves it where it belongs.
"""
from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
from typing import List, Optional

from ..games import GameProfile

VENDOR = Path(__file__).resolve().parents[1] / "vendor" / "twscript"


def _converter():
    if not (VENDOR / "twscript_convert.py").is_file():
        raise ValueError(f"the script converter isn't installed at {VENDOR}")
    if str(VENDOR) not in sys.path:
        sys.path.insert(0, str(VENDOR))
    import twscript_convert
    return twscript_convert


def profiles() -> List[dict]:
    _converter()
    from twscript_profile import load_profiles
    return [{"id": p.id, "label": p.label, "family": p.family, "source": bool(p.parse), "target": bool(p.emit),
             "status": p.status} for p in sorted(load_profiles().values(), key=lambda p: p.id)]


def default_profiles(game: GameProfile) -> tuple:
    return game.script_profile, game.squirrel_profile


def convert(src, source_profile: str, target_profile: str, edb: Optional[str] = None,
            resources: Optional[str] = None, optimize: bool = False, source_lines: bool = False) -> dict:
    """Convert one script file. Returns {"output": text, "report": {...}, "compat": file name}."""
    tc = _converter()
    src = Path(src)
    if not src.is_file():
        raise ValueError(f"no script at {src}")
    known = {p["id"] for p in profiles()}
    for name in (source_profile, target_profile):
        if name not in known:
            raise ValueError(f"no profile {name}; profiles: {', '.join(sorted(known))}")
    with tempfile.TemporaryDirectory() as tmp:
        dst = os.path.join(tmp, "out")
        try:
            report = tc.convert_between(str(src), dst, source_profile, target_profile, edb=edb,
                                        resources=resources, optimize=optimize, source_lines=source_lines)
        except tc.ConversionError as e:
            raise ValueError(str(e))
        except Exception as e:          # the converter's own parse errors
            if type(e).__name__ == "ParseError":
                raise ValueError(f"{src.name}: {e}")
            raise
        output = Path(dst).read_text(encoding="utf-8")
    family = next(p["family"] for p in profiles() if p["id"] == target_profile)
    compat = {"squirrel": "campaign_script_compat.nut", "lua": "campaign_script_compat.lua"}.get(family)
    ext = {"squirrel": ".nut", "lua": ".lua"}.get(family, ".txt")
    return {"source": str(src), "from": source_profile, "to": target_profile, "extension": ext,
            "compat": compat, "report": report, "output": output}


def compat_text(name: str) -> bytes:
    """The compatibility table a converted Squirrel or Lua script calls through."""
    return (VENDOR / name).read_bytes()
