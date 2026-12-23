"""Reading the settings every M2EX/REX build registers, from an engine
checkout: name, kind (switch, number, text ...), default and which game.
twit cfg catalogue --engine-source DIR writes a fresh copy into TWIT's
settings folder. Only facts are kept: no engine text.

Written for this project.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
from typing import Dict

OPT = re.compile(r'\(\s*"([a-z_0-9]+\.[A-Za-z_0-9.\-]+|i_like_crashing_my_game)"\s*,\s*(?:Core::)?'
                 r'(bool_switch|value|preference|alterable_switch|alterable_value)\s*(?:<\s*([^()]+?)\s*>)?\s*\(')
DEFAULT = re.compile(r"->\s*default_value\(\s*([^)]*?)\s*\)")
ALIAS = re.compile(r'->\s*alias\(\s*"([^"]+)"\s*\)')
LOG_CH = re.compile(r"OZ_(?:M?LOG|SCRIPT_LOG)_(?:TRACE|DEBUG|INFO|WARN|ERR|ERROR|ALWAYS|FATAL)\s*\(\s*([a-z_0-9]+)\s*\)")
SKIP = ("/tests/", "/test/", "/tools/", "/steam/sdk/")


def scan(engine_source) -> Dict[str, object]:
    root = Path(engine_source)
    opts: Dict[str, dict] = {}
    channels: Dict[str, set] = {}
    for sub, game in (("src/game", "m2ex"), ("src/game_rtw", "rex"), ("src/core", "both")):
        base = root / sub
        for dp, _dn, fn in os.walk(base):
            if any(s in dp.replace("\\", "/") + "/" for s in SKIP):
                continue
            for f in fn:
                if not f.endswith((".cpp", ".h", ".inl")):
                    continue
                try:
                    t = Path(dp, f).read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                for m in LOG_CH.finditer(t):
                    channels.setdefault(m.group(1), set()).add(game)
                if "RegisterOptions" not in t:
                    continue
                for m in OPT.finditer(t):
                    name, kind, typ = m.group(1), m.group(2), (m.group(3) or "").replace("std::", "")
                    tail = t[m.end():m.end() + 400]
                    nxt = OPT.search(tail)
                    tail = tail[:nxt.start()] if nxt else tail
                    d = DEFAULT.search(tail)
                    a = ALIAS.search(tail)
                    row = opts.setdefault(name, {"kind": kind, "type": typ or ("bool" if "switch" in kind else ""),
                                                 "games": []})
                    if d:
                        row["default"] = d.group(1).strip().strip('"')
                    if a:
                        row["alias"] = a.group(1)
                    if game not in row["games"]:
                        row["games"].append(game)
    for row in opts.values():
        if "both" in row["games"]:
            row["games"] = ["m2ex", "rex"]
    chans = {k: sorted({"m2ex", "rex"} if "both" in v else v) for k, v in channels.items()}
    return {"source": str(root), "options": dict(sorted(opts.items())), "log_channels": dict(sorted(chans.items()))}


def write(engine_source, dest) -> Path:
    data = scan(engine_source)
    p = Path(dest)
    p.write_text(json.dumps(data, indent=0), encoding="utf-8")
    return p
