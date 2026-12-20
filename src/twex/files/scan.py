"""Reading the data file names from an engine checkout (see the package notes).
Written for this project."""
from __future__ import annotations

import os
from pathlib import Path
import re
from typing import Dict, List

PAT = re.compile(r'"[A-Za-z0-9_%./\\-]*?\b((?:descr|export|config|unit|battle|campaign|names|rebel|radar)'
                 r'[A-Za-z0-9_]*\.(?:txt|xml|db))"')


def scan(engine_source) -> dict:
    root = Path(engine_source)
    found: Dict[str, set] = {}
    for sub, game in (("src/game", "m2ex"), ("src/game_rtw", "rex"), ("src/core", "both")):
        for dp, _dn, fn in os.walk(root / sub):
            for f in fn:
                if not f.endswith((".cpp", ".h", ".hpp", ".inl")):
                    continue
                try:
                    t = Path(dp, f).read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                for m in PAT.finditer(t):
                    if "%" not in m.group(1):
                        found.setdefault(m.group(1), set()).add(game)
    for g, d in (("m2ex", "data_m2tw"), ("rex", "data_rtw")):
        for dp, _dn, fn in os.walk(root / d):
            for f in fn:
                if f.lower().endswith((".txt", ".xml")) and re.match(r"(descr|export|config|unit)_", f.lower()):
                    found.setdefault(f, set()).add(g)
    files: Dict[str, List[str]] = {}
    for k, gs in found.items():
        files[k] = sorted({"m2ex", "rex"} if "both" in gs else gs)
    return {"source": str(root), "files": dict(sorted(files.items()))}
