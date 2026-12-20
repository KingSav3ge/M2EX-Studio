"""twex check, rule group "cfg": the mod's .cfg as the engine reads it.

Written for this project.
"""
from __future__ import annotations

from ..formats.text import read_text
from . import cfg as cf


def run(c) -> None:
    from ..gamelog import setup
    gid = "rex" if c.game.id == "rex" else "m2ex"
    s = setup(c.mod.root, None, gid)
    p = s.cfg
    if p is None:
        cfgs = sorted(c.mod.root.glob("*.cfg"))
        p = cfgs[0] if cfgs else None
    if p is None:
        return
    f = cf.parse(read_text(p), p)
    for code, sev, msg, line in cf.findings(f, gid, s.game):
        c.add(code, sev, msg, p, line)
