"""Settings functions for the command line (twex cfg ...), the MCP tools
(twex_cfg_*) and the window's Game settings tab.

Written for this project.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional

from .. import paths, save
from ..formats.text import TextDoc, read_text
from . import cfg as cf

# ready-made logging set-ups: channels the engine really logs under (checked against the catalogue)
PRESETS = {
    "scripts": ("Squirrel and campaign-script errors, saved script state", [("script_err", "debug"),
                                                                             ("script_persist", "info"),
                                                                             ("script_battle_log", "info")]),
    "sounds": ("why a sound or voice doesn't play", [("sound", "debug"), ("data_sound", "debug"),
                                                    ("data_sound_bank", "debug")]),
    "data": ("files the game can't find or can't read", [("data_missing", "debug"), ("data_invalid", "debug"),
                                                        ("data_log", "info")]),
    "campaign_ai": ("what the campaign AI decides", [("campaign_ai_log", "debug"), ("data_campaign_ai_db", "info"),
                                                     ("ai_ltgd", "info")]),
    "battle_ai": ("what the battle AI decides", [("ai_battle_*", "debug")]),
    "animation": ("animations and their events", [("animation", "debug"), ("anim_events", "info")]),
    "quiet": ("back to normal: errors only", [("*", "error")]),
}


def _game(game: Optional[str]) -> str:
    return "rex" if game in ("rex", "rtw", "rome") else "m2ex"


def cfg_find(mod, game=None) -> Optional[Path]:
    from ..gamelog import setup
    m = Path(mod)
    if m.is_file():
        return m
    s = setup(m, None, _game(game))
    return s.cfg


def cfg_read(path, game=None, game_folder=None) -> dict:
    """A .cfg (or a mod folder, for its .cfg): every setting it makes and what the engine does with each line."""
    p = cfg_find(path, game)
    if p is None:
        raise ValueError(f"no .cfg found for {path}: name the file, or make one with twex cfg new")
    g = _game(game)
    f = cf.parse(read_text(p), p)
    opts = cf.options(g)
    gf = Path(game_folder) if game_folder else (p.parent.parent.parent if p.parent.parent.name.lower() == "mods"
                                                else None)
    return {"file": str(p), "game": g,
            "settings": [{"line": l.line, "key": l.key, "value": l.value, "known": l.key in opts,
                          "default": (opts.get(l.key) or {}).get("default")} for l in f.lines],
            "findings": [{"code": c, "severity": s, "message": msg, "line": n} for c, s, msg, n in
                         cf.findings(f, g, gf)]}


def cfg_options(query: str = "", game=None, limit: int = 200) -> dict:
    """The settings the engine registers (name, kind, default), searched by any part of the name."""
    g = _game(game)
    q = query.lower()
    rows = [{"key": k, "kind": v.get("kind"), "type": v.get("type"), "default": v.get("default"),
             "alias_of": v.get("alias_of")} for k, v in sorted(cf.options(g).items()) if q in k.lower()]
    return {"game": g, "matching": len(rows), "settings": rows[:limit], "source": cf.catalogue().get("source")}


def cfg_set(path, values: Dict[str, Optional[str]], game=None, force: bool = False, do_save: bool = False) -> dict:
    """Set settings in a .cfg ({"section.key": value}; null removes the line). A key goes in its own section,
    added at the end when missing. Values the engine wouldn't take are refused unless force."""
    p = cfg_find(path, game)
    if p is None:
        raise ValueError(f"no .cfg found for {path}")
    g = _game(game)
    opts = cf.options(g)
    doc = TextDoc.read(p)
    said = []
    for key, val in values.items():
        opt = opts.get(key)
        if opt is None and not force:
            raise ValueError(f"the engine has no setting {key} (force to write it anyway)")
        if val is not None and opt and key not in cf.COMPOSING:
            why = cf.check_value(opt, str(val))
            if why and not force:
                raise ValueError(f"{key} {why}")
        section, _, name = key.rpartition(".")
        f = cf.parse("\n".join(doc.lines))
        hits = [l for l in f.lines if l.key == key]
        if key in cf.COMPOSING and val is not None:
            hits = [l for l in hits if l.value.split()[:1] == str(val).split()[:1]]
        if hits:
            if val is None:
                for h in reversed(hits):
                    doc.delete(h.line - 1, h.line)
                said.append(f"removed {key}")
            else:
                doc.set(hits[-1].line - 1, f"{name} = {val}")
                said.append(f"{key} = {val}")
            continue
        if val is None:
            continue
        # find the section, else add it
        sec_line = next((i for i, raw in enumerate(doc.lines) if raw.strip().lower() == f"[{section.lower()}]"), None)
        if sec_line is None:
            if doc.lines and doc.lines[-1].strip():
                doc.append([""])
            doc.append([f"[{section}]", f"{name} = {val}"])
        else:
            j = sec_line + 1
            while j < len(doc.lines) and not doc.lines[j].strip().startswith("["):
                j += 1
            while j > sec_line + 1 and not doc.lines[j - 1].strip():
                j -= 1
            doc.insert(j, [f"{name} = {val}"])
        said.append(f"{key} = {val}")
    root = p.parent
    plan = save.plan_files(root, {p.name: doc.encode()}, f"settings {p.name}", {p.name: "; ".join(said)})
    from ..actions import commit
    return commit(plan, do_save, {"changes": said})


def cfg_preset(path, preset: str, game=None, do_save: bool = False) -> dict:
    """Switch on a ready-made logging set-up (scripts, sounds, data, campaign_ai, battle_ai, animation; quiet puts
    it back): log.level lines for the channels that problem shows in."""
    if preset not in PRESETS:
        raise ValueError(f"preset is one of {', '.join(PRESETS)}")
    about, rows = PRESETS[preset]
    out = cfg_read(path, game)
    current = [s for s in out["settings"] if s["key"] == "log.level"]
    if preset == "quiet":
        # remove every log.level line, then set errors only
        p = cfg_find(path, game)
        doc = TextDoc.read(p)
        f = cf.parse("\n".join(doc.lines))
        for l in reversed([l for l in f.lines if l.key == "log.level"]):
            doc.delete(l.line - 1, l.line)
        tmp = doc.encode()
        plan_root = p.parent
        doc2 = TextDoc.decode(tmp, p)
        lines = list(doc2.lines)
        sec = next((i for i, r in enumerate(lines) if r.strip().lower() == "[log]"), None)
        if sec is None:
            doc2.append(["", "[log]", "level = * error"])
        else:
            doc2.insert(sec + 1, ["level = * error"])
        plan = save.plan_files(plan_root, {p.name: doc2.encode()}, f"logging {preset}",
                               {p.name: f"removed {len(current)} log.level lines; errors only"})
        from ..actions import commit
        return commit(plan, do_save, {"preset": preset, "about": about})
    p = cfg_find(path, game)
    doc = TextDoc.read(p)
    f = cf.parse("\n".join(doc.lines))
    have = {l.value.split()[0]: l for l in f.lines if l.key == "log.level" and l.value.split()}
    for ch, lv in rows:
        if ch in have:
            doc.set(have[ch].line - 1, f"level = {ch} {lv}")
        else:
            sec = next((i for i, r in enumerate(doc.lines) if r.strip().lower() == "[log]"), None)
            if sec is None:
                doc.append(["", "[log]"])
                sec = len(doc.lines) - 1
            doc.insert(sec + 1, [f"level = {ch} {lv}"])
            f = cf.parse("\n".join(doc.lines))
            have = {l.value.split()[0]: l for l in f.lines if l.key == "log.level" and l.value.split()}
    plan = save.plan_files(p.parent, {p.name: doc.encode()}, f"logging {preset}",
                           {p.name: ", ".join(f"{c} {lv}" for c, lv in rows)})
    plan.notes.append("Read system.log.txt beside the game's exe after a run (twex log). Put it back with the "
                      "preset quiet when you're done: debug logging slows the game.")
    from ..actions import commit
    return commit(plan, do_save, {"preset": preset, "about": about})


def cfg_presets() -> dict:
    return {"presets": [{"name": k, "for": v[0], "lines": [f"level = {c} {lv}" for c, lv in v[1]]}
                        for k, v in PRESETS.items()]}


def cfg_new(mod, game=None, do_save: bool = False) -> dict:
    """A .cfg for a mod in <game>/mods/<mod>, named after the folder: [features] mod, [log] errors only, the
    game's own preferences left to the game. Dry run until do_save."""
    m = Path(mod)
    name = m.name
    if (m / f"{name}.cfg").exists():
        return {"dry_run": not do_save, "file": str(m / f"{name}.cfg"), "plan": {"changes": []},
                "note": f"{name}.cfg is there already, so nothing was written. Use cfg set or cfg preset to change it."}
    lines = ["# Settings for " + name + ", read by the game when started with @mods\\" + name + "\\" + name + ".cfg",
             "[features]", f"mod = mods/{name}", "", "[log]", "level = * error"]
    if _game(game) == "rex":
        lines[0] = "# REX takes its mod from -mod: on the command line; this file holds the shared settings."
    plan = save.plan_files(m, {f"{name}.cfg": TextDoc.new(lines).encode()}, "new .cfg", {f"{name}.cfg": "new"})
    from ..actions import commit
    return commit(plan, do_save, {"file": str(m / f"{name}.cfg")})


def cfg_catalogue(engine_source, do_save: bool = False) -> dict:
    """Read the settings from an engine checkout into TWEX's settings folder (cfg_options.json), so checks follow
    your build. Dry run until do_save."""
    from . import engine_scan
    data = engine_scan.scan(engine_source)
    dest = paths.config_dir() / "cfg_options.json"
    out = {"dry_run": not do_save, "file": str(dest), "options": len(data["options"]),
           "log_channels": len(data["log_channels"])}
    if do_save:
        dest.parent.mkdir(parents=True, exist_ok=True)
        import json
        dest.write_text(json.dumps(data, indent=0), encoding="utf-8")
        cf._CAT.clear()
        out["saved"] = True
    return out
