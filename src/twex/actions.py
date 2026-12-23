"""What twex can do, as functions that take plain arguments and return plain
data. The command line and the MCP server both call these and nothing else,
so they cannot drift apart.

Anything that changes files follows one pattern: build a save plan, return
it, and write only when save is true. A save backs up every file it
replaces under <folder>/.twex/history and can be undone with undo().
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
import shutil
import time
from typing import List, Optional

from . import check as check_mod
from . import agents as agents_mod
from . import diagnose as diagnose_mod
from . import gamelog, modnew, runlog, save
from .check import fixes
from .edit import ops as ops_mod
from .engine import build as engine_build_mod
from .engine import detect as engine_detect
from .engine import install as engine_install_mod
from .engine import source as engine_source
from .games import GAMES, GameProfile, get_game
from .mod import Mod, ModError
from .script import api as script_api
from .script import convert as script_convert
from .script import plugin as script_plugin
from .script import vocab


def open_mod(mod, base_data=None) -> Mod:
    return Mod(Path(mod), Path(base_data) if base_data else None)


def game_of(mod: Mod, game: Optional[str] = None, campaign: Optional[str] = None) -> GameProfile:
    return mod.game(game, campaign)


# -- saving -------------------------------------------------------------------
def plan_dict(p: save.SavePlan) -> dict:
    """A plan as data. Each change carries ``lines``: the exact lines it adds and
    removes, by line number (twex.studio.edit.linediff), or a note for a binary file."""
    return {"summary": p.summary(), "label": p.label, "folder": str(p.root), "notes": list(p.notes),
            "changes": [{"file": c.rel, "action": c.action, "bytes": c.size, "why": c.why,
                         "lines": save.change_lines(p.root, c)} for c in p.changes]}


def commit(p: save.SavePlan, do_save: bool, extra: Optional[dict] = None) -> dict:
    """The plan, and the history entry when do_save. An empty plan saves nothing."""
    out = {"saved": False, "plan": plan_dict(p), **(extra or {})}
    if p.empty():
        out["note"] = "Nothing would change."
    elif do_save:
        entry = save.apply(p)
        out["saved"] = True
        out["history_entry"] = entry["id"]
        out["undo"] = f"twex undo {p.root} {entry['id']}"
    else:
        out["note"] = "A dry run: nothing was written. Run it again with save to write it (with a backup)."
    return out


def history(folder, limit: int = 30) -> dict:
    entries = save.history(Path(folder))[:limit]
    return {"folder": str(folder), "entries": [
        {"id": e["id"], "label": e.get("label", ""), "time": e.get("time", ""),
         "files": [f["rel"] for f in e.get("files", [])]} for e in entries]}


def stats(days: int = 30, mod=None, limit: int = 15) -> dict:
    """How TWEX's own runs went (ok, problems found, refused, crashed) and, for each checked mod,
    which issues are open, new and solved. From the log in TWEX's settings folder; see runlog.py."""
    return runlog.stats(days, mod, limit)


def undo(folder, entry: str, despite_conflicts: bool = False) -> dict:
    folder = Path(folder)
    conflicts = save.undo_conflicts(folder, entry)
    if conflicts and not despite_conflicts:
        if entry.startswith(save.AGENT_PREFIX):
            raise save.SaveError("A TWEX save wrote these after the agent's hand edits, so not undone: "
                                 + ", ".join(conflicts) + ". Undo the later save first, or pass despite_conflicts "
                                 "to put back the copies from before the hand edits (today's files are backed up first).")
        raise save.SaveError("Changed since that save, so not undone: " + ", ".join(conflicts)
                             + ". Pass despite_conflicts to undo anyway (today's files are backed up first).")
    done = save.undo_save(folder, entry)
    return {"undone": entry, "as_history_entry": done["id"], "files": [f["rel"] for f in done["files"]],
            "conflicts": conflicts}


def copy_mod(mod, dest) -> dict:
    """A working copy of a mod folder to try things on (history folders are left behind)."""
    src, dest = Path(mod).resolve(), Path(dest).resolve()
    if not src.is_dir():
        raise ValueError(f"{src} isn't a folder")
    if dest.exists() and any(dest.iterdir()):
        raise ValueError(f"{dest} already exists and isn't empty")
    if dest.is_relative_to(src):
        raise ValueError("the copy can't go inside the mod it copies")
    shutil.copytree(src, dest, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns(".twex", ".twex-agent-backups", ".m2ex-studio", ".git", "*.twex-tmp"))
    n = sum(1 for p in dest.rglob("*") if p.is_file())
    return {"copy": str(dest), "from": str(src), "files": n}


# -- checks ---------------------------------------------------------------------
def check(mod, base_data=None, campaign=None, game=None, only: Optional[List[str]] = None,
          limit: int = 300, baseline=None) -> dict:
    """The checks. With baseline (a known-good copy of the mod, such as the last version that
    started), each finding says whether the baseline has it too, and the report counts the new ones."""
    m = open_mod(mod, base_data)
    g = game_of(m, game, campaign)
    rep = check_mod.run(m, g, campaign, only)
    runlog.note_check(rep, base_data, only)
    if baseline:
        b = open_mod(baseline, base_data)
        compare_baseline(rep, check_mod.run(b, g, rep["campaign"], only), str(b.root))
        rep["findings"].sort(key=lambda f: f["in_baseline"])        # stable: the new ones first
    rep["shown"] = min(limit, len(rep["findings"])) if limit else len(rep["findings"])
    if limit:
        rep["findings"] = rep["findings"][:limit]
    rep["fixes"] = {code: {"findings": n, "does": fixes.FIXES[code][0]} for code, n in rep["fixes"].items()
                    if code in fixes.FIXES}
    return rep


_NUMBER = re.compile(r"\d+")


def _finding_key(f: dict) -> tuple:
    # line numbers, counts and coordinates move between versions of a mod
    return (f["code"], f.get("file", ""), _NUMBER.sub("#", f["message"]))


def compare_baseline(rep: dict, base: dict, folder: str) -> dict:
    """Mark each of rep's findings "in_baseline" true or false, and add rep["baseline"]: the
    counts of new findings by severity and the baseline's findings that are gone."""
    left = Counter(_finding_key(f) for f in base["findings"])
    for f in rep["findings"]:
        k = _finding_key(f)
        f["in_baseline"] = left[k] > 0
        if left[k]:
            left[k] -= 1
    gone = []                                   # the baseline's findings this version doesn't have
    for f in base["findings"]:
        k = _finding_key(f)
        if left[k] > 0:
            left[k] -= 1
            gone.append(f)
    new = {s: sum(1 for f in rep["findings"] if f["severity"] == s and not f["in_baseline"])
           for s in check_mod.SEVERITIES}
    rep["baseline"] = {"folder": folder, "new": new, "also_in_baseline": {
        s: rep["counts"][s] - new[s] for s in check_mod.SEVERITIES}, "gone": gone[:100], "gone_count": len(gone),
        "ok": new["fatal"] == 0 and new["error"] == 0}
    return rep


def _baseline(m: Mod, baseline):
    """(the baseline folder to use or None, a description when it is the mod's last good start)."""
    from . import goodcopy
    if baseline in ("none", "", False):
        return None, None
    if baseline:
        return baseline, None
    rec = goodcopy.info(m.root)
    if rec is None:
        return None, None
    return str(goodcopy.folder(m.root)), f"the last good start ({rec['time']}, {rec['why']})"


def mod_diff(old, new=None, base_data=None, campaign=None, limit: int = 200) -> dict:
    """What changed between two snapshots of a mod (such as the last version that started and
    today's): files, units, regions, settlements, factions and characters. Reads only. With old
    alone, old is the mod and it is compared with its last good start."""
    from . import goodcopy, snapdiff
    if new is None:
        if goodcopy.info(old) is None:
            raise ValueError(f"{old} has no last good start yet. Name the earlier copy to compare with, or "
                             "start the game from TWEX and reach the campaign map (or: twex last-good MOD --take).")
        new, old = old, goodcopy.folder(old)
    return snapdiff.diff(open_mod(old, base_data), open_mod(new, base_data), campaign, limit)


def last_good(mod, take: bool = False) -> dict:
    """The mod's last good start (a snapshot TWEX keeps when the game reaches the campaign map);
    with take, keep the mod as it is now as one."""
    from . import goodcopy
    m = open_mod(mod)
    if take:
        rec = goodcopy.take(m.root, "taken by hand")
        return {**goodcopy.summary(m.root), "taken": True, "note": f"Kept {rec['counts']['files']} file(s) "
                f"in the list, {rec['counts']['copied']} copied."}
    return goodcopy.summary(m.root)


def fix(mod, codes: List[str], base_data=None, campaign=None, game=None, do_save: bool = False) -> dict:
    m = open_mod(mod, base_data)
    g = game_of(m, game, campaign)
    if campaign is None:
        try:
            campaign = m.default_campaign()
        except ModError:
            campaign = None
    if codes == ["all"]:
        codes = list(check_mod.run(m, g, campaign)["fixes"]) or []
        if not codes:
            return {"saved": False, "note": "twex check found nothing with an automatic fix.", "fixes": {}}
    p, did = fixes.plan(m, g, campaign, codes)
    return commit(p, do_save, {"fixes": did})


def list_fixes() -> dict:
    return {"fixes": {code: label for code, (label, _fn) in fixes.FIXES.items()}, "rule_groups": check_mod.groups()}


def triage(mod, base_data=None, campaign=None, game=None, log=None, baseline=None,
           since: Optional[float] = None) -> dict:
    """Everything known about a mod's state in one report: the checks, the
    game's last log if there is one, and what to do first. With baseline (the
    last version known to start), what to do first counts only the findings
    the baseline doesn't also have. Without one, the mod's last good start
    (goodcopy, kept when TWEX saw the game reach the campaign) is used if it has
    one; baseline "none" uses nothing. With since (a start time), only a crash
    report written after it counts."""
    m = open_mod(mod, base_data)
    g = game_of(m, game, campaign)
    baseline, baseline_from = _baseline(m, baseline)
    rep = check(mod, base_data, campaign, game, limit=60, baseline=baseline)
    setup = gamelog.setup(m.root, Path(base_data) if base_data and (Path(base_data) / g.exe).is_file() else None, g.id)
    log_path = Path(log) if log else setup.log
    log_rep = (gamelog.report(log_path, setup.reports() if setup.game else None, limit=30, since=since)
               if log_path else None)
    todo = []
    named = _where_unknown_names(m, log_rep)
    for u in named:
        if u["in_mod"]:
            where = ", ".join(f"{h['file']}:{h['line']}" for h in u["in_mod"][:3])
            base = {True: " The base game's files have it too, so check which engine build this mod needs.",
                    False: " The base game's files don't have it.",
                    None: ""}[u["in_base"]]
            todo.append(f"The game stopped on an unknown {u['what']} '{u['name']}', named at {where}.{base} "
                        "Put back that file's earlier copy (twex history, then twex undo) or change the name.")
    c = rep["counts"]
    bl = rep.get("baseline")
    if bl and baseline_from:
        bl["from"] = baseline_from
        todo.append(f"Compared with {baseline_from}. `twex mod-diff {m.root}` lists what changed since.")
    if bl:
        c = bl["new"]
        old = bl["also_in_baseline"]
        if old["fatal"] or old["error"]:
            todo.append(f"{old['fatal']} fatal finding(s) and {old['error']} error(s) are also in the baseline "
                        f"({bl['folder']}). If that version started, they are not what stops this one; "
                        "they are marked in_baseline and listed after the new ones.")
    if c["fatal"]:
        new = " new" if bl else ""
        todo.append(f"Fix the {c['fatal']}{new} fatal finding(s) first: the game won't load the campaign with them.")
    if rep["fixes"]:
        todo.append("Automatic fixes are available: twex fix MOD " + " ".join(rep["fixes"]) + " (a dry run until --save).")
    if c["error"]:
        todo.append(f"Then the {c['error']}{' new' if bl else ''} error(s): the game loads, but wrong.")
    if log_rep and log_rep.get("crash"):
        todo.append(("The game crashed on this start" if since is not None else "The game crashed last time")
                    + ": read the crash summary below.")
    if log_rep and log_rep.get("counts", {}).get("error"):
        todo.append("The game's own log has errors: each names its file and line where the game gave one.")
    # the last error, the likeliest parts of the mod and a test for each (from Rovdyr's crash notes)
    diag = diagnose_mod.diagnose(log_path, log_rep, rep, setup.cfg)
    if log_rep and (log_rep.get("crash") or log_rep.get("counts", {}).get("error")) and diag["suspects"]:
        top = diag["suspects"][0]
        todo.append(f"Likeliest cause: {top['title'].lower()}. Test: {top['test']}")
    todo += [a for a in diag["advice"] if a.startswith("The log has no errors")]
    if not todo:
        todo.append("Nothing found that would stop the mod. Run it, then triage again to read the game's log.")
    return {"mod": str(m.root), "game": g.id, "launch": " ".join(setup.command()) if setup.exe else
            " ".join(g.mod_command(m.root.name)), "setup_problems": setup.problems, "check": rep,
            "log": log_rep, "unknown_names": named, "diagnosis": diag, "do_first": todo}


def _where_unknown_names(m: Mod, log_rep: Optional[dict]) -> List[dict]:
    """For each engine name the log says it doesn't know (such as a font type), the mod's
    lines that name it, and whether the base game's files name it too."""
    if not log_rep or not log_rep.get("problems"):
        return []
    base = [m.data_dirs[-1]] if m.base_data and len(m.data_dirs) > 1 else []
    mod_dirs = [d for d in m.data_dirs if d not in base]
    out = []
    for what, name in gamelog.unknown_names(log_rep["problems"]):
        hits = [{"file": m.rel(f), "line": n, "text": t} for f, n, t in gamelog.find_name(mod_dirs, name)]
        out.append({"what": what, "name": name, "in_mod": hits,
                    "in_base": bool(gamelog.find_name(base, name, limit=1)) if base else None})
    return out


def play(mod, base_data=None, game=None, start: bool = False, watch: bool = True) -> dict:
    """How the game starts this mod (the engine's exe in the game folder, with the mod's .cfg or -mod:),
    and with start, start it. The game writes its log as it runs; read it afterwards with log_report
    or triage."""
    m = open_mod(mod, base_data)
    g = game_of(m, game)
    game_dir = Path(base_data) if base_data and (Path(base_data) / g.exe).is_file() else None
    s = gamelog.setup(m.root, game_dir, g.id)
    out = {"mod": str(m.root), "game": g.id, "command": s.command() if s.exe else None,
           "game_folder": str(s.game) if s.game else None, "cfg": str(s.cfg) if s.cfg else None,
           "log": str(s.log) if s.log else None, "problems": s.problems, "started": False}
    if start:
        if s.exe is None:
            raise ValueError(" ".join(s.problems) or f"No {g.exe} found for this mod.")
        if watch:
            from . import crashlog
            crashlog.start_watcher(m.root, base_data, game)    # it starts the game, and keeps the logs if it fails
            out["crash_file_folder"] = str(crashlog.desktop())
            out["note"] = ("If the game fails or crashes, TWEX writes one file with every log about it to "
                           + out["crash_file_folder"] + ".")
        else:
            gamelog.launch(s)
        out["started"] = True
    return out


def game_watch(mod, base_data=None, game=None) -> dict:
    """Start the game with the mod, wait for it to end, and if it failed or crashed write every log about it
    into one Markdown file on the desktop. play(start=True) runs this in the background."""
    from . import crashlog
    m = open_mod(mod, base_data)
    g = game_of(m, game)
    game_dir = Path(base_data) if base_data and (Path(base_data) / g.exe).is_file() else None
    s = gamelog.setup(m.root, game_dir, g.id)
    if s.exe is None:
        raise ValueError(" ".join(s.problems) or f"No {g.exe} found for this mod.")
    return crashlog.run_and_watch(m.root, s, base_data, game)


def log_report(log=None, mod=None, game=None, worst: str = "warning", limit: int = 100) -> dict:
    if log is None and mod is None:
        raise ValueError("give a log file, or a mod folder to find its game's log from")
    reports = None
    if log is None:
        m = open_mod(mod)
        s = gamelog.setup(m.root, None, game_of(m, game).id)
        log, reports = s.log, (s.reports() if s.game else None)
        if log is None:
            raise ValueError("; ".join(s.problems) or "the mod isn't in a game folder: name the log file")
    else:
        reports = Path(log).parent / "reports"
    return gamelog.report(Path(log), reports, worst, limit)


# -- agents for Claude Code ----------------------------------------------------------
def agents_list() -> dict:
    """The TWEX Agent TWEX ships: its lead agent and helpers."""
    return {"agent": "twex-agent", "version": agents_mod.version(), "lead": agents_mod.LEAD,
            "agents": agents_mod.available(),
            "install": "twex agents install PROJECT [--only NAME,...] --save  (agents and skill into PROJECT/.claude)",
            "plugin": "twex agents plugin FOLDER --save, then: claude plugin marketplace add FOLDER and "
                      "claude plugin install twex-agent@tidemarch-local (adds the commands, edit guard and TWEX's "
                      "MCP server)",
            "credit": "The TWEX Agent by KingSav3ge / Ian Cameron of T!DEMarch Studios; "
                      "nine of its helpers grew out of the agents Rovdyr (Rovdyr740) wrote for A World in Total War."}


def agents_install(dest, names: Optional[List[str]] = None, do_save: bool = False) -> dict:
    """Put the agents (all, or the named ones) in DEST/.claude/agents and their skill in
    DEST/.claude/skills/twex-modding, where Claude Code finds a project's agents and skills.
    A dry run until do_save; a file already there with other contents is replaced,
    with the old one kept in DEST's history."""
    dest = Path(dest)
    if not dest.is_dir():
        raise ValueError(f"{dest} is not a folder")
    files = agents_mod.files(names)
    p = save.plan_files(dest, files, "install agents")
    return commit(p, do_save, {"agents": sorted(Path(rel).stem for rel in files if rel.startswith(".claude/agents/")),
                               "skill": "twex-modding"})


def agents_plugin(dest, do_save: bool = False) -> dict:
    """Write the whole twex-agent folder (a local Claude Code marketplace with the plugin) into DEST.
    A dry run until do_save."""
    dest = Path(dest)
    if dest.exists() and not dest.is_dir():
        raise ValueError(f"{dest} is not a folder")
    p = save.plan_files(dest, agents_mod.plugin_files(), "write the twex-agent plugin")
    if do_save and not p.empty():
        dest.mkdir(parents=True, exist_ok=True)
    return commit(p, do_save, {"then": ["claude plugin marketplace add " + str(dest),
                                        "claude plugin install twex-agent@tidemarch-local"]})


# -- the campaign -----------------------------------------------------------------
def strat_edit(mod, ops: List[dict], base_data=None, campaign=None, game=None, adopt: bool = False,
               do_save: bool = False) -> dict:
    m = open_mod(mod, base_data)
    g = game_of(m, game, campaign)
    p, info = ops_mod.plan_ops(m, g, campaign, ops, adopt)
    return commit(p, do_save, info)


def strat_ops() -> dict:
    doc = ops_mod.__doc__ or ""
    examples = [line.strip() for line in doc.splitlines() if line.strip().startswith('{"op"')]
    return {"operations": list(ops_mod.OPS), "examples": examples}


# -- simulation compared ------------------------------------------------------------
def sim_diff(mod, against=None, overrides: Optional[dict] = None, base_data=None, campaign=None, game=None,
             turns: int = 50, runs: int = 20, seed: int = 0, config: Optional[dict] = None,
             adjacency: str = "auto", links=None) -> dict:
    """Two batches from the same seeds, and what moved between them per
    faction. The second batch is the same mod with overrides (a what-if), or
    another mod folder (a working copy against its original). Reads only."""
    from .sim import SimConfig, run_batch
    if (against is None) == (overrides is None):
        raise ValueError("give either overrides (a what-if on this mod) or against (another mod folder)")
    cfg = SimConfig.from_dict(config) if config else None
    kw = dict(campaign=campaign, game=game, turns=turns, seed=seed, cfg=cfg, adjacency=adjacency, links=links)
    before = run_batch(open_mod(mod, base_data), runs=runs, **kw)
    after = run_batch(open_mod(against or mod, base_data), runs=runs, overrides=overrides, **kw)
    a = {f["faction"]: f for f in before["factions"]}
    b = {f["faction"]: f for f in after["factions"]}
    keys = ("survival_rate", "lead_rate", "regions_mean", "strength_mean", "money_mean")
    rows = []
    for name in sorted(set(a) | set(b)):
        fa, fb = a.get(name), b.get(name)
        if fa is None or fb is None:
            rows.append({"faction": name, "only_in": "after" if fa is None else "before"})
            continue
        row = {"faction": name}
        for k in keys:
            row[k] = {"before": fa[k], "after": fb[k], "change": round(fb[k] - fa[k], 3)}
        if any(row[k]["change"] for k in keys):
            rows.append(row)
    rows.sort(key=lambda r: (0, 0) if "only_in" in r else (1, -abs(r["regions_mean"]["change"])))
    return {"tool": before["tool"], "kind": "campaign_simulation_diff", "fidelity": before["fidelity"],
            "game": before["game"], "before": str(mod), "after": str(against or mod),
            "overrides": overrides, "runs": runs, "turns": turns, "first_seed": seed,
            "factions_compared": len(set(a) | set(b)), "factions_moved": len(rows), "factions": rows,
            "reading": "Both batches use the same seeds, so differences come from the change and from the "
                       "different course the same dice then take. Small changes with few runs are noise: "
                       "raise runs before trusting a small difference."}


# -- new mod ----------------------------------------------------------------------
def new_mod(parent, name: str, game: str, base_data=None, from_campaign=None, script=None,
            script_kind: str = "module", do_save: bool = False) -> dict:
    g = get_game(game)
    p = modnew.plan_new(parent, name, g, Path(base_data) if base_data else None, from_campaign, script, script_kind)
    out = commit(p, do_save, {"mod": str(p.root), "game": g.id, "launch": " ".join(g.mod_command(name, cfg=True))})
    if not do_save and not any(p.root.iterdir() if p.root.is_dir() else []):
        try:
            p.root.rmdir()
        except OSError:
            pass
    return out


# -- scripting ----------------------------------------------------------------------
def script_vocab(kind: str, game: str, query: str = "", category: str = "", limit: int = 30) -> dict:
    return vocab.search(kind, get_game(game).id, query, category, limit)


def script_compare(kind: str = "events") -> dict:
    return vocab.compare(kind)


def script_api_search(query: str = "", owner: str = "", game: str = "", kind: str = "", limit: int = 40,
                      api_file: Optional[str] = None, engine_source: Optional[str] = None) -> dict:
    """api_file: a path, or m2ex / rex for the file that engine generates in engine_source."""
    api_file = script_api.resolve(api_file, engine_source)
    if not query and not owner:
        return script_api.summary(api_file)
    return script_api.search(query, owner, get_game(game).id if game else "", kind, limit, api_file)


def script_api_diff(a: Optional[str] = None, b: Optional[str] = None, engine_source: Optional[str] = None,
                    limit: int = 60) -> dict:
    """Two API files compared. Each is a path, "shipped", or m2ex / rex (from engine_source)."""
    return script_api.diff(script_api.resolve(a, engine_source), script_api.resolve(b, engine_source), limit)


def script_convert_file(src, source_profile: Optional[str] = None, target_profile: Optional[str] = None,
                        game: Optional[str] = None, out=None, mod=None, edb=None, resources=None,
                        optimize: bool = False, do_save: bool = False, writer: str = "twex") -> dict:
    """Convert a campaign script. With out the result goes to that file (not inside a mod); with mod it is
    planned into the mod, saved when do_save.

    Squirrel targets (m2ex-squirrel, rex-squirrel) go through TWEX's own writer (twex.script.s2s): output
    that runs on that engine's real script API, with its runtime inside the file. writer="original" keeps
    the Total War Script Converter's portable sketch and its compat table, which neither engine can load."""
    if game and not (source_profile and target_profile):
        s, t = script_convert.default_profiles(get_game(game))
        if s == "rtw-text" and not source_profile:
            from . import rr
            if rr.script_in_rr(src):
                s = "rr-text"           # a Rome Remastered script: its own commands and conditions
        source_profile, target_profile = source_profile or s, target_profile or t
    if not source_profile or not target_profile:
        raise ValueError("give the profiles (from, to), or the game to use its defaults; see twex script profiles")
    s2s_game = {"m2ex-squirrel": "m2ex", "rex-squirrel": "rex"}.get(target_profile)
    if s2s_game and writer != "original":
        return _script_convert_s2s(src, source_profile, target_profile, s2s_game, out, mod, edb, resources, do_save)
    res = script_convert.convert(src, source_profile, target_profile, edb, resources, optimize)
    rep = res["report"]
    out_info = {"from": res["from"], "to": res["to"], "report": rep, "lines": res["output"].count("\n")}
    if mod:
        m = open_mod(mod)
        stem = Path(src).stem.lower().replace(" ", "_")
        folder = "script/modules" if res["extension"] == ".nut" else "script"
        files = {f"{folder}/{stem}{res['extension']}": res["output"].encode("utf-8")}
        if res["compat"]:
            files[f"script/{res['compat']}"] = script_convert.compat_text(res["compat"])
        p = save.plan_files(m.root, files, f"convert {Path(src).name} to {res['to']}",
                            {rel: "converted campaign script" for rel in files})
        return commit(p, do_save, out_info)
    if out:
        target = Path(out).resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(res["output"], encoding="utf-8")
        out_info["written"] = str(target)
        if res["compat"]:
            out_info["also_needed"] = f"{res['compat']} (twex script compat --to {res['to']})"
    else:
        out_info["output"] = res["output"]
    return out_info


def _script_convert_s2s(src, source_profile: str, target_profile: str, game: str, out, mod, edb, resources,
                        do_save: bool) -> dict:
    from .script import s2s
    dialect = source_profile if source_profile in s2s.SOURCES else None
    if source_profile and dialect is None:
        raise ValueError(f"TWEX's Squirrel writer reads {', '.join(s2s.SOURCES)}, not {source_profile}")
    res = s2s.convert(src, game, dialect, edb, resources)
    rep = res["report"]
    out_info = {"from": rep["dialect"], "to": target_profile, "writer": "twex", "report": rep,
                "lines": res["output"].count("\n"),
                "next": "remove the text script from the mod (or both run), then load a campaign and read the "
                        "[" + rep["namespace"] + "] lines in the log"}
    stem = Path(src).stem.lower().replace(" ", "_")
    if mod:
        m = open_mod(mod)
        # A mod with the compat loader keeps each engine's scripts in script/<engine>; otherwise script/modules.
        folder = f"script/{game}" if (m.root / "script" / "modules" / "00_compat.nut").is_file() else "script/modules"
        rel = f"{folder}/{stem}.nut"
        p = save.plan_files(m.root, {rel: res["output"].encode("utf-8")},
                            f"convert {Path(src).name} for {game.upper()}", {rel: "converted campaign script"})
        return commit(p, do_save, out_info)
    if out:
        target = Path(out).resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(res["output"], encoding="utf-8")
        out_info["written"] = str(target)
    else:
        out_info["output"] = res["output"]
    return out_info


def script_new(mod, name: str, kind: str = "module", game=None, do_save: bool = False) -> dict:
    m = open_mod(mod)
    g = game_of(m, game)
    files = script_plugin.files(name, g, kind)
    clash = [rel for rel in files if (m.root / rel).exists()]
    if clash:
        raise ValueError(f"already in the mod: {', '.join(clash)}")
    p = save.plan_files(m.root, files, f"new script {name}", {rel: f"Squirrel {kind}" for rel in files})
    return commit(p, do_save)


def script_templates(query: str = "", game: str = "m2ex") -> dict:
    """KingSav3ge's M2EX Script Templates shipped with TWEX (MIT): each with what it does and what it needs.
    game picks the set: m2ex (Medieval II) or rex (Rome)."""
    from .script import templates
    return templates.listing(query, game)


def script_template(name: str, source: bool = False, game: str = "m2ex") -> dict:
    """One template (its settings and the templates it needs), or one of the templates' documents by name."""
    from .script import templates
    if name in templates.DOCS:
        return templates.doc(name)
    return templates.show(name, source, game)


def script_template_add(folder, names: List[str], with_optional: bool = False, do_save: bool = False,
                        game: str = "m2ex", settings: Optional[Dict[str, Dict[str, object]]] = None) -> dict:
    """Add templates of one set (game: m2ex or rex), and every template they need, to FOLDER/script/<set>,
    with the loader in FOLDER/script/modules (FOLDER is the game folder: the game loads modules from
    there). A dry run until do_save; a file already there with other contents is replaced, with a backup.
    settings: {template: {setting: value}}, filled in on the way (see script_settings)."""
    from .script import templates, settings as st
    folder = Path(folder)
    if not folder.is_dir():
        raise ValueError(f"{folder} is not a folder")
    g = templates._set(game)
    files = templates.files_for(names, with_optional, g)
    mods = templates.closure(names, with_optional, g)
    asked = [templates._resolve(n, g) for n in names]
    filled = {}
    for name, values in (settings or {}).items():
        n = templates._resolve(name, g)
        rel = templates.catalogue(g)[n]["shared_file"] or f"script/{g}/{n}.nut"
        if rel not in files:
            raise ValueError(f"{n} isn't among the templates being added")
        text, said = st.change(files[rel].decode("utf-8"), values)
        files[rel], filled[n] = text.encode("utf-8"), said
    p = save.plan_files(folder, files, f"add {g} script templates: " + ", ".join(asked),
                        {rel: ("the loader that picks the set" if rel == templates.LOADER else
                               "asked for" if Path(rel).stem in asked else
                               "needed by the templates asked for") for rel in files})
    return commit(p, do_save, {"game": g, "modules": mods, "settings": filled, "notes": templates.notes_for(names, with_optional, folder, g),
                               "check_with": f"twex script lint {folder / 'script' / g}"})


def script_settings(folder, name: str, values: Optional[Dict[str, object]] = None, do_save: bool = False,
                    game: str = "m2ex") -> dict:
    """The settings at the top of a script as fields: a template's name, for the copy in the game folder or, when it isn't
    there, as it is shipped; or any .nut under the folder. values {setting: value} changes them, and nothing else, in the
    copy in the folder."""
    from .script import settings as st, templates
    folder = Path(folder) if folder else None
    if name.lower().endswith(".nut"):
        rel, own = name.replace("\\", "/"), None
        if folder and Path(name).is_absolute():
            try:
                rel = Path(name).resolve().relative_to(folder.resolve()).as_posix()
            except ValueError:
                raise ValueError(f"{name} isn't in {folder}")
    else:
        g = templates._set(game)
        n = templates._resolve(name, g)
        rel = templates.catalogue(g)[n]["shared_file"] or f"script/{g}/{n}.nut"
        own = templates.ROOT / rel
    here = folder / rel if folder else None
    there = here is not None and here.is_file()
    if not there and (own is None or values):
        raise ValueError(f"{rel} isn't in {folder or 'a folder'}" + ("; add the template first, with its settings if you like"
                                                                    if own else ""))
    data = (here if there else own).read_bytes()
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError(f"{rel} isn't UTF-8 text")
    if not values:
        rows = st.rows(text)
        return {"file": rel, "from": str(folder) if there else "the template as it is shipped",
                "says": templates._header(text).get("settings", ""), "settings": rows,
                "note": "" if rows else "It has no settings table that TWEX can show as fields; its data is further down in the file."}
    new, said = st.change(text, values)
    p = save.plan_files(folder, {rel: new.encode("utf-8")} if said else {}, f"settings of {Path(rel).stem}", {rel: "; ".join(said)})
    return commit(p, do_save, {"file": rel, "said": said, "check_with": f"twex script lint {here}"})


def script_lint(path, checks: Optional[List[str]] = None, strict: bool = False, limit: int = 200) -> dict:
    """The M2EX Script Templates' three Squirrel checkers (pitfalls, lint, freevars) on a .nut or a folder."""
    from .script import nutcheck
    return nutcheck.check_path(path, tuple(checks) if checks else nutcheck.CHECKS, strict, limit)


def script_check(mod, game=None, api_file: Optional[str] = None, engine_source: Optional[str] = None) -> dict:
    """The mod's own .nut files against the API file: members that are Medieval II only, in a REX mod."""
    api_file = script_api.resolve(api_file, engine_source)
    m = open_mod(mod)
    g = game_of(m, game)
    found = []
    files = sorted(m.root.glob("script/**/*.nut")) + sorted(m.data.glob("**/*.nut"))
    for q in files:
        for hit in script_api.check_script(q.read_text(encoding="utf-8", errors="replace"), g.id, api_file):
            found.append({"file": m.rel(q), **hit})
    return {"mod": str(m.root), "game": g.id, "files": len(files), "findings": found,
            "note": "Reads names, not types: a light check. The engine's own analyser against the live "
                    "bindings is the full one."}


def port_report(mod, to: str, base_data=None, campaign=None, game=None, engine_source: Optional[str] = None,
                limit: int = 40) -> dict:
    """What a mod uses that the other engine lacks: events and conditions in
    its campaign script, Squirrel API members in its .nut files, and campaign
    lines the other game doesn't read. A list of work, not a converter."""
    from collections import Counter
    from .formats import moddata
    from .formats.text import clean_lines, read_text
    m = open_mod(mod, base_data)
    src = game_of(m, game, campaign)
    dst = get_game(to)
    if dst.id == src.id:
        raise ValueError(f"the mod is already for {src.title}; name the other engine")
    out: dict = {"mod": str(m.root), "from": src.id, "to": dst.id, "sections": {}, "notes": []}

    def section(name, counter: Counter, what: str):
        items = [{"name": n, "uses": k} for n, k in counter.most_common(limit or None)]
        out["sections"][name] = {"what": what, "distinct": len(counter), "uses": sum(counter.values()), "items": items}

    try:
        campaign = campaign or m.default_campaign()
    except ModError:
        campaign = None
    script = m.campaign_file(campaign, "campaign_script.txt") if campaign else None
    if script is not None:
        text = read_text(script)
        for kind, parse, known in (("events", moddata.parse_script_events, vocab.events(dst.id)),
                                   ("conditions", moddata.parse_script_conditions, vocab.conditions(dst.id))):
            mine = vocab.events(src.id) if kind == "events" else vocab.conditions(src.id)
            section(f"script_{kind}", Counter(n for n, _l in parse(text) if n in mine and n not in known),
                    f"{kind} the campaign script uses that {dst.title} doesn't have")
    else:
        out["notes"].append("No campaign_script.txt in the mod: its events and conditions were not compared.")

    nuts = sorted(m.root.glob("script/**/*.nut")) + sorted(m.data.glob("**/*.nut"))
    if nuts:
        try:
            target_api = script_api.load(script_api.resolve(dst.id, engine_source))
            source_api = script_api.load(script_api.resolve(src.id, engine_source))
            have = {name for c in target_api.values() for name in c.members}
            lost: dict = {}
            for c in source_api.values():
                for name in c.members:
                    if name not in have:
                        lost.setdefault(name, set()).add(c.name)
            used: Counter = Counter()
            import re
            for q in nuts:
                for line in q.read_text(encoding="utf-8", errors="replace").splitlines():
                    code = line.split("//")[0]
                    for before, name in re.findall(r"(\w*)\.(\w+)", code):
                        owners = lost.get(name)
                        if not owners:
                            continue
                        # a member of a table or enum (animations.register, Enum.X.y) counts only when
                        # written after that table's name; a member of an object counts by its name
                        tables = {o for o in owners if o[:1].islower() or o.startswith("Enum.")}
                        if owners - tables or before in {o.split(".")[-1] for o in tables}:
                            used[name] += 1
            section("squirrel_api", used, f"API member names in {len(nuts)} .nut file(s) that {dst.title}'s own "
                    f"API file has on no class (from the two engines' generated files)")
        except ValueError:
            used = Counter()
            if dst.id == "rex":
                for q in nuts:
                    for hit in script_api.check_script(q.read_text(encoding="utf-8", errors="replace"), "rex"):
                        used[hit["member"]] += 1
                section("squirrel_api", used, f"API members in {len(nuts)} .nut file(s) that the shipped API file "
                        f"marks Medieval II only")
            out["notes"].append("The engines' own API files were not available (give engine_source or set "
                                "TWEX_ENGINE_SOURCE), so the Squirrel comparison used the marks in the shipped file"
                                + ("." if dst.id == "rex" else ", which only cover Medieval II to Rome."))
    else:
        out["notes"].append("No .nut files in the mod (an M2EX mod's modules may be in the game's script folder).")

    strat = m.campaign_file(campaign, "descr_strat.txt") if campaign else None
    if strat is not None:
        lines: Counter = Counter()
        for _n, s in clean_lines(read_text(strat)):
            w = s.replace(",", " ").split()
            if src.id == "m2ex":
                if w[0] == "settlement" and "castle" in w[1:2]:
                    lines["settlement castle (Rome has no castles)"] += 1
                elif w[0] in ("faction_standings", "denari_kings_purse", "ai_label", "timescale", "marian_reforms_disabled"):
                    lines[w[0]] += 1
                elif w[0] == "faction_relationships" and len(w) > 2 and not w[2].lstrip("-").replace(".", "").isdigit():
                    lines[f"faction_relationships {w[2]} (Rome uses numbers)"] += 1
            else:
                if w[0] in ("superfaction", "core_attitudes", "landmark", "land_bridge_toggle", "brigand_spawn_value",
                            "pirate_spawn_value", "options", "road_level"):
                    lines[w[0]] += 1
                elif w[0] == "faction_relationships" and len(w) > 2 and w[2].lstrip("-").replace(".", "").isdigit():
                    lines["faction_relationships with numbers (Medieval II uses at_war_with / allied_to)"] += 1
        section("campaign_lines", lines, f"descr_strat.txt lines written {src.title}'s way")
    out["total_uses"] = sum(s["uses"] for s in out["sections"].values())
    return out


# -- archives -----------------------------------------------------------------------
def _match(names, pattern: str):
    import fnmatch
    if not pattern:
        return list(names)
    pats = [p.strip().lower() for p in pattern.split(",") if p.strip()]
    return [n for n in names if any(fnmatch.fnmatch(n, p) or fnmatch.fnmatch(n.rsplit("/", 1)[-1], p) for p in pats)]


def archive_list(archive, match: str = "", limit: int = 200) -> dict:
    """What is in a .pack (Medieval II) or .pak (Rome): names, sizes, how each is stored."""
    from .formats.archive import Archive
    a = Archive(archive)
    names = _match(a.names(), match)
    codecs: dict = {}
    for e in a.entries.values():
        codecs[e.codec] = codecs.get(e.codec, 0) + 1
    shown = names[:limit] if limit else names
    return {"archive": str(a.path), "kind": a.kind, "files": len(a.entries), "matched": len(names),
            "bytes": sum(e.size for e in a.entries.values()), "stored_as": codecs,
            "items": [{"name": n, "bytes": a.entries[n].size} for n in shown]}


def archive_extract(archives: List[str], dest, match: str = "", do_save: bool = False) -> dict:
    """Unpack files from one or more archives into a folder, for use as base
    data. Nothing existing is ever replaced: a file already in dest (from an
    earlier archive in the list, or from before) is kept and counted as
    skipped, so list the archives in the order the game should prefer them.
    Without save it reports what would be written."""
    from .formats.archive import Archive, ArchiveError
    dest = Path(dest).expanduser().resolve()
    if dest.exists() and not dest.is_dir():
        raise ValueError(f"{dest} is a file")
    planned: dict = {}
    per = []
    skipped = 0
    failed = []
    total = 0
    for arc in archives:
        a = Archive(arc)
        names = _match(a.names(), match)
        took = 0
        for n in names:
            parts = n.split("/")
            if ".." in parts or n.startswith("/") or ":" in n:
                failed.append(f"{a.path.name}: {n}: not a path inside the folder")
                continue
            if n in planned or (dest / n).exists():
                skipped += 1
                continue
            planned[n] = a
            took += 1
            total += a.entries[n].size
        per.append({"archive": str(a.path), "kind": a.kind, "matched": len(names), "taken": took})
    out = {"dest": str(dest), "archives": per, "files": len(planned), "bytes": total, "skipped_existing": skipped,
           "saved": False}
    if do_save:
        written = 0
        for n, a in planned.items():
            try:
                data = a.read(n)
            except ArchiveError as e:
                failed.append(f"{a.path.name}: {n}: {e}")
                continue
            q = dest / n
            q.parent.mkdir(parents=True, exist_ok=True)
            q.write_bytes(data)
            written += 1
        out.update(saved=True, written=written)
    else:
        out["note"] = "A dry run: nothing was written. Run it again with save to unpack."
    out["failed"] = failed
    return out


# -- the engine ----------------------------------------------------------------------
# -- engine additions and data edits (from the M2TW Build Tool's m2tw-modding) ---------------------
def _draft(d):
    if isinstance(d, (str, Path)):
        d = json.loads(Path(d).read_text(encoding="utf-8"))
    if not isinstance(d, dict):
        raise ValueError("a draft is a JSON object")
    return d


def engine_mod_catalog(kind: str, port: str = "m2ex", search: str = "", context: str = "", limit: int = 30) -> dict:
    from .engine import modding
    return modding.catalog(kind, port, search, context, limit)


def engine_mod_validate(draft, ports=None, fmt: Optional[str] = None) -> dict:
    from .engine import modding
    d = _draft(draft)
    ps = modding.draft_ports(d, ports)
    errors, warnings, norm = modding.validate(d, ps, fmt)
    return {"ok": not errors, "ports": ps, "errors": errors, "warnings": warnings, "draft": norm}


def engine_mod_render(draft, fmt: str = "campaign", port=None) -> dict:
    from .engine import modding
    d = _draft(draft)
    p = modding.single_port(d, port)
    errors, warnings, norm = modding.validate(d, [p], fmt)
    if errors:
        return {"ok": False, "errors": errors, "warnings": warnings}
    return {"ok": True, "port": p, "format": fmt, "warnings": warnings, "content": modding.render(norm, fmt, p)}


def engine_mod_apply(draft, mod, fmt: str = "campaign", port=None, campaign: str = "imperial_campaign",
                     do_save: bool = False) -> dict:
    """Validate an event draft, generate its campaign-script, Squirrel or Lua output and plan it into the mod
    (the Build Tool's deploy: an include file plus a managed include_script line, or a plugin module plus a
    managed require line). A dry run until do_save."""
    from .engine import modding
    d = _draft(draft)
    p = modding.single_port(d, port)
    errors, warnings, norm = modding.validate(d, [p], fmt)
    if errors:
        return {"ok": False, "saved": False, "errors": errors, "warnings": warnings}
    root = Path(mod)
    files, more = modding.deploy(norm, root, fmt, p, campaign)
    plan = save.plan_files(root, files, f"event {norm['name']} ({fmt})")
    return commit(plan, do_save, {"ok": True, "port": p, "format": fmt, "warnings": warnings + more,
                                  "then": "twex test-load GAME --mod mods/MOD --case campaign --run checks it loads"})


def engine_mod_edit_data(mod, patch, campaign: str = "imperial_campaign", do_save: bool = False) -> dict:
    """The Build Tool's edit-data: explicit replace / insert_before / insert_after / append / ensure_line /
    create / replace_bytes operations on a mod's files, all checked before anything is planned. A dry run until
    do_save; saved through TWEX's history, so twex undo takes it back."""
    from .engine import modding
    data = _draft(patch) if not isinstance(patch, list) else patch
    if isinstance(data, dict):
        ops, campaign = data.get("operations"), str(data.get("campaign", campaign))
    else:
        ops = data
    files, res = modding.edit_data_files(Path(mod), ops, campaign)
    plan = save.plan_files(Path(mod), files, "edit data")
    return commit(plan, do_save, {"changes": res.changes, "warnings": res.warnings})


def engine_mod_trigger(draft, mod, port: str = "m2ex", allow_unknown_events: bool = False,
                       allow_unknown_conditions: bool = False, do_save: bool = False) -> dict:
    """Append a trait or ancillary trigger to the mod's export_descr_character_traits.txt or
    export_descr_ancillaries.txt, checked against the port's events and conditions. A dry run until do_save."""
    from .engine import modding
    from .vendor.m2tw_modding.trigger_data import render_trigger_block
    d = _draft(draft)
    ps = modding.parse_ports(port)
    errors, warnings = modding.check_trigger(d, ps, allow_unknown_events, allow_unknown_conditions)
    if errors:
        return {"ok": False, "saved": False, "errors": errors, "warnings": warnings}
    files, more, spec = modding.trigger_files(d, Path(mod))
    plan = save.plan_files(Path(mod), files, f"trigger {spec['name']}")
    return commit(plan, do_save, {"ok": True, "warnings": warnings + list(more), "block": render_trigger_block(d)})


def engine_mod_add(kind: str, draft, repo=None, branch: str = "", ports=None, remote_only: bool = False,
                   source_url: str = "", do_save: bool = False) -> dict:
    """An engine addition (condition, edb-condition, script-command, squirrel-api) or, with kind event, a
    native-hook event: checked and rendered; with do_save committed to BRANCH in the bare branch repository
    REPO (never pushed). Build the branch afterwards (twex engine branch-checkout, then twex engine build)."""
    from .engine import modding
    d = _draft(draft)
    ps = modding.draft_ports(d, ports)
    if kind == "event":
        errors, warnings, norm = modding.validate(d, ps)
        if norm.get("kind") != "native" or norm.get("trigger_source") != "native_hook":
            errors.append("inserting into the engine needs kind native and trigger_source native_hook; other "
                          "events go into a mod with twex engine mod apply")
        out = {"ok": not errors, "kind": kind, "ports": ps, "errors": errors, "warnings": warnings,
               "name": norm.get("name")}
    else:
        pre = modding.preview_addition(kind, d, ps)
        out = {"ok": not pre["errors"], "kind": kind, "ports": ps, "errors": pre["errors"], "warnings": [],
               "name": pre["name"], "snippets": pre["snippets"]}
    out["saved"] = False
    if not out["ok"]:
        return out
    if not do_save:
        out["note"] = ("A dry run: nothing was committed. With save (and repo and branch) it is committed to the "
                       "branch in the bare branch repository; nothing is pushed.")
        out["dry_run"] = bool(repo and branch)
        return out
    if not repo or not branch:
        raise ValueError("give repo (the bare branch repository) and branch to commit to")
    if kind == "event":
        res = modding.insert_event(norm, repo, branch, ps, remote_only, source_url)
    else:
        res = modding.commit_addition(kind, d, repo, branch, ps, remote_only, source_url)
    out.update(saved=True, branch=res.branch, commit=res.commit, files=[str(f) for f in res.files],
               then=[f"twex engine branch-checkout {repo} {branch} FOLDER --run",
                     "twex engine build FOLDER --run (Windows with Visual Studio)"])
    return out


def engine_branches(repo) -> dict:
    from .engine import branches
    return branches.status(repo)


def engine_branch_repo(repo, source: str, run: bool = False) -> dict:
    from .engine import branches
    return branches.make_repo(repo, source, run)


def engine_branch_new(repo, name: str, start: str = "origin/2022", run: bool = False) -> dict:
    from .engine import branches
    return branches.make_branch(repo, name, start, run)


def engine_branch_checkout(repo, branch: str, dest, run: bool = False) -> dict:
    from .engine import branches
    return branches.checkout(repo, branch, dest, run)


def engine_remote_build(source, host: str, branch: str = "", config: str = "Release", game: str = "all",
                        remote_dir: str = "C:/twex-build", out=None, port: Optional[int] = None,
                        method: str = "build.py", run: bool = False) -> dict:
    from .engine import branches
    return branches.remote_build(source, host, branch, config, game, remote_dir, out, port, method, run)


def engine_vm_check() -> dict:
    from .engine import branches
    return branches.vm_check()


# -- test packs and the feature scan (from Warrior_Queen's REX/M2EX testing hub) ----------------------
def feature_scan(mod, catalog: Optional[str] = None, used_only: bool = False) -> dict:
    """Which catalogued REX/M2EX features a mod names (the testing hub's scanner and catalogue)."""
    from .engine import testpacks
    out = testpacks.scan_features(mod, catalog)
    if used_only:
        out["features"] = [f for f in out["features"] if f["used"]]
    return out


def testpack_new(folder, pack_id: str, engine: str, install: str = "overlay", features: Optional[List[str]] = None,
                 tests: Optional[List[dict]] = None, target_hint: str = "", do_save: bool = False) -> dict:
    """Start a test pack in FOLDER/<id> in the testing hub's format (dry run until do_save)."""
    from .engine import testpacks
    folder = Path(folder)
    files = testpacks.new_pack_files(pack_id, engine, install, features, tests, target_hint)
    p = save.plan_files(folder, files, f"new test pack {pack_id}")
    return commit(p, do_save, {"pack": str(folder / pack_id),
                               "next": [f"put the pack's files under {pack_id}/{install}/",
                                        f"twex testpack check {folder / pack_id}"]})


def testpack_check(pack) -> dict:
    from .engine import testpacks
    return testpacks.validate(pack)


def testpack_list(folder, game_dir=None, matrix: Optional[str] = None) -> dict:
    from .engine import testpacks
    return testpacks.list_packs(folder, game_dir, matrix)


def testpack_install(pack, dest, do_save: bool = False) -> dict:
    """Copy a pack's overlay into a mod (or its modfolder into a new folder), as a save plan: what it
    replaces goes to DEST/.twex/history and twex undo takes the pack out again."""
    from .engine import testpacks
    pack, dest = Path(pack), Path(dest)
    files = testpacks.install_files(pack, dest)
    p = save.plan_files(dest, files, f"install test pack {pack.name}", {k: f"from {pack.name}" for k in files})
    return commit(p, do_save, {"pack": pack.name, "into": str(dest),
                               "then": "Start the mod, follow the pack's tests, then twex testpack report."})


def testpack_report(pack, game_dir=None, result: str = "", results: Optional[dict] = None, notes: str = "",
                    matrix: Optional[str] = None) -> dict:
    from .engine import testpacks
    return testpacks.report(pack, game_dir, result, results, notes, matrix)


def games() -> dict:
    return engine_build_mod.targets()


def engine_source_check(source) -> dict:
    return engine_source.validate(source)


def engine_plan(source, game: str = "all", config: str = "Release", package: bool = False, steam: bool = False,
                first_time: bool = False, method: str = "build.py") -> dict:
    return engine_build_mod.plan(source, game, config, package, steam, first_time, method)


def engine_doctor() -> dict:
    return engine_build_mod.doctor()


def engine_status(game_dir, matrix: Optional[str] = None) -> dict:
    return engine_detect.status(game_dir, matrix)


def engine_install(package, game_dir, data: bool = False, do_save: bool = False) -> dict:
    p = engine_install_mod.plan_install(package, game_dir, data)
    return commit(p, do_save)


def engine_build(source, game: str = "all", config: str = "Release", package: bool = False, steam: bool = False,
                 first_time: bool = False, method: str = "build.py", run: bool = False, log=None) -> dict:
    """The build plan, and with run, carry it out (Windows with Visual Studio only). The compiler's
    output goes to log (default: TWEX's settings folder, builds/<time>.log)."""
    p = engine_build_mod.plan(source, game, config, package, steam, first_time, method)
    if not run:
        p["note"] = "Nothing was run. Run it again with run (twex engine build ... --run) to build."
        return p
    import time
    from .paths import config_dir
    log = Path(log) if log else config_dir() / "builds" / time.strftime("%Y%m%d-%H%M%S.log")
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "wb") as f:
        p["result"] = engine_build_mod.run(p, log=f)
    p["log"] = str(log)
    return p


def load_test(game_dir, game: str = "m2ex", cases: Optional[List[str]] = None, mod: Optional[str] = None,
              campaign: str = "imperial_campaign", battle: Optional[str] = None, runner: Optional[List[str]] = None,
              timeout: Optional[float] = None, out_dir=None, run: bool = False) -> dict:
    """Start the game with no one watching and judge whether it reached the menu, the campaign map or
    a battle, from its log (the M2TW Build Tool's test). Without run, the plan only."""
    from .engine import loadtest
    began = time.time() - 2
    out = loadtest.load_test(game_dir, game, cases or ["menu"], mod, campaign, battle, runner, timeout,
                             out_dir, run)
    if run and out.get("failed") and mod:
        out["crash_file"] = _load_test_crash_file(Path(game_dir), game, mod, out, began)
    return out


def _load_test_crash_file(game_dir: Path, game: str, mod: str, out: dict, since: float) -> Optional[str]:
    """One file on the desktop with every log about the failed cases (the game's log is the last case's)."""
    from . import crashlog
    root = game_dir / mod.replace("\\", "/")
    if not root.is_dir():
        return None
    s = gamelog.setup(root, game_dir, game)
    rows = ["## The load test", "", "| Case | Result | Detail |", "|---|---|---|"]
    rows += [f"| {r.get('case')} | {r.get('status')} | {str(r.get('detail', '')).replace('|', '/')[:300]} |"
             for r in out.get("results", [])]
    rows += ["", f"Each case's own copy of the log is in `{out.get('out_dir')}`.", ""]
    why = [f"{out['failed']} of {len(out.get('results', []))} load test case(s) failed"]
    try:
        return str(crashlog.write(root, s, since, None, why, game_dir, game, extra=rows))
    except OSError:
        return None


# -- building archives, compiled text ---------------------------------------------
def archive_build(folder, out, fmt: str = "pack3", prefix: str = "", match: str = "", do_save: bool = False,
                  compress: bool = True) -> dict:
    """Put a folder's files into a new .pack or .pak (dry run until do_save). The archive is written
    with a backup of any file it replaces, in the out file's folder's .twex/history. compress: LZO1X
    blocks in a pack3 (as the game's own packs), zstd in a pack4 when Python has it; a .pak is stored."""
    from .formats import packwrite
    files = packwrite.gather(folder, prefix, match.split(",") if match else ())
    data = packwrite.build(files, fmt, compress)
    out = Path(out)
    how = ("LZO1X compressed blocks" if fmt == "pack3" else
           "zstd" if fmt == "pack4" and packwrite.zstd_available() else "stored") if compress else "stored"
    if fmt.startswith("pak"):
        how = "stored (Rome's .pak has no compression)"
    p = save.plan_files(out.parent, {out.name: data}, f"build {out.name}",
                        {out.name: f"{len(files)} files from {folder} as {fmt}, {how}"})
    names = sorted(files)
    raw = sum(len(v) for v in files.values())
    res = {"archive": str(out), "format": fmt, "files": len(names), "bytes": len(data),
           "bytes_of_files": raw, "compression": how, "first_names": names[:40],
           "caution": "No archive built by TWEX has been loaded by the game yet: try it on a copy before you "
                      "ship it, and prefer the engine's pack.exe for a release."}
    if fmt == "pack4" and compress and not packwrite.zstd_available():
        res["note_zstd"] = ("Stored uncompressed: zstd needs Python 3.14 or the zstandard package "
                            "(pip install zstandard).")
    return commit(p, do_save, res)


def strings_bin(path, out=None, do_save: bool = False) -> dict:
    """Read a compiled .strings.bin (how the base game ships its text) and, with out, plan the
    .txt a mod keeps (UTF-16, the game's {tag}value lines). Reading only; .strings.bin is not written."""
    from .studio.formats import stringsbin   # stdlib only, from M2EX Studio
    entries = stringsbin.read(Path(path).read_bytes())
    res = {"file": str(path), "entries": len(entries),
           "first": [{"tag": t, "text": v} for t, v in entries[:60]]}
    if out:
        out = Path(out)
        data = stringsbin.to_txt(entries, f"from {Path(path).name} by TWEX")
        p = save.plan_files(out.parent, {out.name: data}, f"text from {Path(path).name}",
                            {out.name: f"{len(entries)} strings as UTF-16 text"})
        return commit(p, do_save, res)
    return res


def strings_build(txt, out=None, style: str = "auto", game: str = "m2ex", do_save: bool = False) -> dict:
    """Compile a mod's strings .txt into the .txt.strings.bin the engine also reads (dry run until
    do_save). out defaults to TXT.strings.bin beside it. style: auto (enumerated for the five
    tables the engine reads by position, hashed otherwise), hashed or enumerated."""
    from .formats import strings as st
    txt = Path(txt)
    entries = st.parse_txt(st.decode_txt(txt.read_bytes()))
    out = Path(out) if out else txt.with_name(txt.name + ".strings.bin")
    code = {"auto": st.style_for(out.name, game), "hashed": st.HASHED, "enumerated": st.ENUMERATED}.get(style)
    if code is None:
        raise ValueError("style is auto, hashed or enumerated")
    data = st.write_bin(entries, code)
    p = save.plan_files(out.parent, {out.name: data}, f"compile {txt.name}",
                        {out.name: f"{len(entries)} strings, {'enumerated' if code == 1 else 'hashed'}"})
    notes = ["The engine reads a .strings.bin only where the same folder has no .txt of that name; keep the "
             ".txt out of the shipped mod if the .bin is to be used, and delete the .bin when you change the .txt "
             "(twex check reports a .bin older than its .txt)."]
    if code == st.ENUMERATED:
        notes.append("This table is read by position: the n-th value goes to the n-th tag of the game's own list, "
                     "so the .txt must keep every tag of the original file in its order.")
    return commit(p, do_save, {"file": str(txt), "out": str(out), "entries": len(entries),
                               "style": "enumerated" if code == st.ENUMERATED else "hashed",
                               "first": [{"tag": t, "text": v} for t, v in entries[:20]], "notes": notes})


# -- Rome's interface files ------------------------------------------------------------
def ui_sprites(path) -> dict:
    from .formats import uifiles
    if Path(path).suffix.lower() in (".sd", ".rsd"):
        from .formats import spritebin
        return spritebin.summary(spritebin.read_file(path), path)
    return uifiles.read_sprites(path)


def ui_sd_to_xml(path, out=None, root=None, do_save: bool = False) -> dict:
    """A binary sprite sheet (Medieval II's .sd, Rome's .rsd) as the version-7 .sd.xml the EX engines read."""
    from .formats import spritebin, uifiles
    path = Path(path).resolve()
    sheet = spritebin.read_file(path)
    dest = Path(out).resolve() if out else path.with_name(path.stem + ".sd.xml")
    root = Path(root).resolve() if root else uifiles.find_mod_root(dest)
    if not dest.is_relative_to(root):
        root = dest.parent
    rel = dest.relative_to(root).as_posix()
    p = save.plan_files(root, {rel: spritebin.to_xml(sheet).encode("utf-8")}, f"sprites from {path.name}",
                        {rel: f"{len(sheet.sprites)} sprites on {len(sheet.pages)} page(s) from {path.name}"})
    return commit(p, do_save, {"file": str(path), "out": str(dest), "format": f".{sheet.kind} version {sheet.version}",
                               "pages": len(sheet.pages), "sprites": len(sheet.sprites),
                               "problems": spritebin.problems(sheet)})


def ui_layout(path) -> dict:
    from .formats import uifiles
    return uifiles.read_layout(path)


def _ui_plan(path, data: bytes, said: List[str], root, label: str):
    from .formats import uifiles
    path = Path(path).resolve()
    root = Path(root).resolve() if root else uifiles.find_mod_root(path)
    rel = path.relative_to(root).as_posix()
    return save.plan_files(root, {rel: data}, label, {rel: "; ".join(said[:6]) + ("..." if len(said) > 6 else "")})


def ui_edit_sprites(path, edits: List[dict], root=None, do_save: bool = False) -> dict:
    """Move or resize sprites on a sprite sheet (.sd.xml): only their numbers change."""
    from .formats import uifiles
    data, said = uifiles.edit_sprites(path, edits)
    return commit(_ui_plan(path, data, said, root, f"sprites in {Path(path).name}"), do_save, {"changes": said})


def ui_edit_layout(path, edits: List[dict], root=None, do_save: bool = False) -> dict:
    """Move or resize UI pieces in a menu layout (.lnt): only their numbers change."""
    from .formats import uifiles
    data, said = uifiles.edit_layout(path, edits)
    return commit(_ui_plan(path, data, said, root, f"layout {Path(path).name}"), do_save, {"changes": said})


def about_games() -> dict:
    return {g.id: {"title": g.title, "base_game": g.base_game, "exe": g.exe, "mod_home": g.mod_home or "(game folder)",
                   "start_a_mod": " ".join(g.mod_command("<mod>")), "archives": g.archive_ext,
                   "has_castles": g.has_castles, "regions_have_religions": g.regions_have_religions,
                   "vanilla_faction_limit": g.vanilla_faction_limit} for g in GAMES.values()}


# -- campaign and battle AI (twex/ai) -------------------------------------------------------
from .ai.api import (ai_assign, ai_bai_profile_apply, ai_bai_profile_export, ai_bai_set,  # noqa: E402,F401
                     ai_bai_settings, ai_bai_show, ai_cai_build, ai_cai_compare, ai_cai_copy, ai_cai_edit,
                     ai_cai_explain, ai_cai_globals, ai_cai_import_retail, ai_cai_label, ai_cai_new,
                     ai_cai_presets, ai_cai_remove, ai_cai_survey, ai_descr_ex, ai_formations,
                     ai_formations_edit, ai_overview, ai_profile_export, ai_profile_import)


# -- what the EX engines added (twex/ex) ----------------------------------------------------
from .ex.api import (ex_api, ex_api_events, ex_api_sync, ex_catalogue, ex_counters, ex_eop,  # noqa: E402,F401
                     ex_build_check, ex_builds, ex_eop_convert, ex_facts, ex_facts_scan, ex_limits, ex_pools,
                     ex_script_check, ex_senate, ex_senate_edit, ex_switch_new, ex_switch_set, ex_switches,
                     ex_units, ex_units_edit)


# -- battle animations (twex/anim) ---------------------------------------------------------
from .anim.api import (anim_cas_compare, anim_cas_edit, anim_cas_info, anim_cas_pose, anim_find,  # noqa: E402,F401
                       anim_names, anim_overview, anim_pack_build, anim_pack_list, anim_pack_skeleton,
                       anim_pack_unpack, anim_script, anim_skeleton_edit, anim_slots, anim_type, anim_types)
from .anim.api_more import (anim_blender_addon, anim_blender_export, anim_blender_import,  # noqa: E402,F401
                            anim_model_info, anim_model_pose, anim_models, anim_skelpack_build, anim_skelpack_read,
                            anim_skelpack_verify, anim_strat, anim_strat_model)


# -- 1.1.0: sounds, textures, languages, battles, saves, releases, settings, crash dumps, the engine's files and
#    tools (twex/sound, texture, lang, battles, saves, release, settings, dump, files, engine/tools) ----------------
from .sound.api import (sound_event, sound_events, sound_find, sound_overview, sound_pack_build,  # noqa: E402,F401
                        sound_pack_extract, sound_pack_list, sound_voicelines)
from .texture.api import info as texture_info, scan as texture_scan  # noqa: E402,F401
from .sound.trim import sound_trim  # noqa: E402,F401
from .texture.change import change as texture_change  # noqa: E402,F401
from .battles.iwte import iwte_bring, iwte_open, iwte_status, iwte_view, iwte_works  # noqa: E402,F401
from .battles.worldfiles import battles_maps  # noqa: E402,F401
from .texture.api import to_dds as texture_to_dds, to_texture as texture_to_texture  # noqa: E402,F401
from .lang.api import lang_compare, lang_export, lang_import, lang_overview  # noqa: E402,F401
from .battles.api import battles_categories, battles_categories_edit, battles_list  # noqa: E402,F401
from .saves import saves_info, saves_list  # noqa: E402,F401
from .savetool import (savetool_status as saves_tool, saves_antitraits, saves_compare, saves_edit, saves_show,  # noqa: E402,F401
                       saves_viewer)
from .release.api import (release_diff, release_hotfix, release_manifest, release_package,  # noqa: E402,F401
                          release_verify)
from .settings.api import (cfg_catalogue, cfg_new, cfg_options, cfg_preset, cfg_presets, cfg_read,  # noqa: E402,F401
                           cfg_set)
from .files.api import files_catalogue, files_mod, files_refs, files_rescan  # noqa: E402,F401
from .engine.tools import model_converters as tools_converters, tools_list, tools_run  # noqa: E402,F401
from .campaign.api import (campaigns_list, campaigns_new, campaigns_rename, campaigns_text, earth_fit, earth_picture, portraits_list,  # noqa: E402,F401
                           effects_text, faction_emblem, faction_rename, family_edit, family_show, forms_edit, forms_show,
                           map_resize, radar_draw, regions_merge, rules_set, rules_show, settlements_edit, settlements_show)  # noqa: E402,F401


def _models(name, module="models"):
    def f(*a, **k):
        from importlib import import_module      # needs NumPy, so only when it is used
        return getattr(import_module(f".campaign.{module}", __package__), name)(*a, **k)
    f.__name__ = name
    return f


models_show, models_cards, models_mix = _models("models_show"), _models("models_cards"), _models("models_mix")
models_sprites = _models("models_sprites", "sprites")
testpack_kit = _models("kits", "testkit")
places_show, places_set, places_clear, places_bridge, map3d_picture = (
    _models(n, "places") for n in ("places_show", "places_set", "places_clear", "places_bridge", "map3d_picture"))


def crash_dump(path=None, mod=None, game=None) -> dict:
    """A crash minidump (.dmp): the exception, the module and offset it happened in, the loaded modules. Give the
    file, or a mod in a game folder for the newest dump in the game's reports folder."""
    from . import dump
    if path is None:
        if mod is None:
            raise ValueError("give a .dmp file, or a mod folder to find the game's newest dump from")
        m = open_mod(mod)
        s = gamelog.setup(m.root, None, game_of(m, game).id)
        d = s.reports() if s.game else None
        got = sorted(d.glob("*.dmp"), key=lambda p: p.stat().st_mtime) if d and d.is_dir() else []
        if not got:
            raise ValueError("no .dmp in the game's reports folder")
        path = got[-1]
    return dump.read(path)
