"""What TWIT's own runs did: a small log on this computer, and the issues each mod's checks found.

Every command, MCP tool call and window action adds one line to
<settings folder>/run-log/runs.jsonl: when, which tool, how it ended, how long
it took, the mod folder, and the error's text if it failed. Arguments aren't
kept, nothing goes inside a mod, and nothing is sent anywhere. TWIT_RUN_LOG=0
turns it off; deleting the folder clears it.

How a run ended:
  ok         it did what was asked
  problems   it worked, and what it looked at has fatal findings or errors
  refused    TWIT said no with a reason (a missing file, a wrong argument)
  crashed    an error TWIT didn't expect: a bug in TWIT

A full check (all rule groups) also updates the mod's issue list, so stats()
can say which findings are new, still there, solved, or back. A check with
other base data, another campaign or another game has a list of its own,
because it can find other things. When TWIT itself changed version between
two checks, findings that went are counted apart: the mod may be the same and
TWIT's rules better.

Only code run through recorded() writes; calling twit.actions from Python
doesn't. A log that can't be written never stops the run it is about.

Written for this project.
"""
from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
import contextvars
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import time
from typing import Callable, Dict, List, Optional

from . import __version__
from .paths import config_dir, env

OUTCOMES = ("ok", "problems", "refused", "crashed")
MAX_BYTES = 4_000_000          # runs.jsonl moves to runs.1.jsonl at this size; one older file is kept
MAX_ERROR = 400
KEEP_SOLVED = 500              # solved issues kept per list
_SEVERITIES = ("fatal", "error", "warning", "note")
_NUMBER = re.compile(r"\d+")
_run: contextvars.ContextVar = contextvars.ContextVar("twit_run", default=None)


def enabled() -> bool:
    return env("RUN_LOG", "1").strip().lower() not in ("0", "no", "off", "false")


def folder() -> Path:
    return config_dir() / "run-log"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _refusals() -> tuple:
    from .formats.archive import ArchiveError
    from .mod import ModError
    from .save import SaveError
    return (ModError, SaveError, ArchiveError, ValueError, OSError)


def outcome_of(error: BaseException) -> str:
    return "refused" if isinstance(error, _refusals()) else "crashed"


def error_text(error: BaseException) -> str:
    text = str(error)
    if outcome_of(error) == "crashed":
        text = f"{type(error).__name__}: {text}" if text else type(error).__name__
    return text


def _counts(result) -> Optional[Dict[str, int]]:
    """The finding counts of a check, or of the check inside a triage."""
    if not isinstance(result, dict):
        return None
    c = result.get("counts")
    if not (isinstance(c, dict) and "fatal" in c) and isinstance(result.get("check"), dict):
        c = result["check"].get("counts")
    if isinstance(c, dict) and isinstance(c.get("fatal"), int) and isinstance(c.get("error"), int):
        return {s: c.get(s, 0) for s in _SEVERITIES}
    return None


class Run:
    """The run going on. Call result() with what it returned, or fail() when it says it failed."""

    def __init__(self, via: str, tool: str, mod=None):
        self.rec = {"time": _now(), "via": via, "tool": tool, "outcome": "ok"}
        if mod:
            self.rec["mod"] = _mod_key(mod)
        self._start = time.monotonic()

    def result(self, data, code: int = 0) -> None:
        counts = _counts(data)
        if counts:
            self.rec["findings"] = counts
        if code == 1 or (counts and (counts["fatal"] or counts["error"])):
            self.rec["outcome"] = "problems"
        if isinstance(data, dict) and data.get("saved") is True:
            self.rec["saved"] = True

    def fail(self, outcome: str, text: str) -> None:
        self.rec["outcome"] = outcome
        self.rec["error"] = text[:MAX_ERROR]

    def _write(self) -> None:
        self.rec["ms"] = round((time.monotonic() - self._start) * 1000)
        self.rec["version"] = __version__
        path = folder() / "runs.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_file() and path.stat().st_size > MAX_BYTES:
            os.replace(path, path.with_name("runs.1.jsonl"))
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(self.rec, ensure_ascii=False) + "\n")


@contextmanager
def recorded(via: str, tool: str, mod=None):
    """Record one run. An error raised inside is written down and raised on."""
    run = Run(via, tool, mod)
    if not enabled():
        yield run
        return
    token = _run.set(run)
    try:
        yield run
    except Exception as e:
        run.fail(outcome_of(e), error_text(e))
        raise
    finally:
        _run.reset(token)
        try:
            run._write()
        except Exception:               # the log is a convenience: it must never break the run
            pass


def call(via: str, tool: str, fn: Callable[[], object], mod=None):
    """Call fn as a recorded run and return what it returns."""
    with recorded(via, tool, mod) as run:
        out = fn()
        run.result(out)
        return out


# -- the issues of each mod ---------------------------------------------------------------------------
def _mod_key(mod) -> str:
    try:
        return str(Path(mod).resolve())
    except (OSError, TypeError, ValueError):
        return str(mod)


def _issue_key(f: dict) -> str:
    # line numbers and counts move between versions of a mod, so they don't make a finding another one
    return "|".join((f["code"], f.get("file") or "", _NUMBER.sub("#", f["message"])))


def _issues_path(mod: str, rep: dict, base_data) -> Path:
    base = _mod_key(base_data) if base_data else ""
    ident = "|".join((mod, rep.get("game") or "", rep.get("campaign") or "", base))
    if os.name == "nt":
        ident = ident.lower()
    return folder() / "issues" / (hashlib.sha256(ident.encode("utf-8")).hexdigest()[:20] + ".json")


def note_check(rep: dict, base_data=None, only=None) -> None:
    """Bring the mod's issue list up to date with a full check's findings (all of them, before any
    limit). Does nothing outside a recorded run, or when only some rule groups ran."""
    if _run.get() is None or only:
        return
    try:
        _note_check(rep, base_data)
    except Exception:                   # as above: never break the check
        pass


def _note_check(rep: dict, base_data) -> None:
    mod = _mod_key(rep["mod"])
    path = _issues_path(mod, rep, base_data)
    try:
        book = _book(path)
    except (OSError, ValueError):
        book = {"issues": {}, "checks": 0}
    first = not book["checks"]
    now, known = _now(), book["issues"]
    same_twit = book.get("version") == __version__
    found: Counter = Counter()
    seen: Dict[str, dict] = {}
    for f in rep["findings"]:
        k = _issue_key(f)
        found[k] += 1
        seen.setdefault(k, f)
    new = back = 0
    for k, f in seen.items():
        it = known.get(k)
        if it is None:
            it = known[k] = {"code": f["code"], "first": now}
            new += 1
        elif it["status"] != "open":
            it["came_back"] = it.get("came_back", 0) + 1
            it.pop("gone", None)
            back += 1
        it.update(status="open", severity=f["severity"], message=f["message"], file=f.get("file") or "",
                  line=f.get("line"), count=found[k], last=now)
    solved = cleared = 0
    if not rep.get("rules_failed"):     # a rule that broke found nothing: that solves nothing
        for k, it in known.items():
            if it["status"] == "open" and k not in seen:
                it["status"] = "solved" if same_twit else "cleared_by_twit"
                it["gone"] = now
                solved += same_twit
                cleared += not same_twit
    gone = sorted((k for k, it in known.items() if it["status"] != "open"), key=lambda k: known[k]["gone"],
                  reverse=True)
    for k in gone[KEEP_SOLVED:]:
        del known[k]
    totals = book.setdefault("totals", {"solved": 0, "cleared_by_twit": 0})
    totals["solved"] += solved
    totals["cleared_by_twit"] += cleared
    book.update(mod=mod, game=rep.get("game"), campaign=rep.get("campaign"),
                base_data=_mod_key(base_data) if base_data else None, version=__version__, checked=now,
                checks=book["checks"] + 1, last_change={"new": 0 if first else new, "back": back, "solved": solved,
                                                        "cleared_by_twit": cleared, "first_check": first})
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(book, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


# -- reading it back ----------------------------------------------------------------------------------
def _book(path: Path) -> dict:
    """A mod's issues file. Up to 1.3.3 its last words were cleared_by_twex."""
    return json.loads(path.read_text(encoding="utf-8").replace('"cleared_by_twex"', '"cleared_by_twit"'))


def _runs() -> List[dict]:
    out = []
    for name in ("runs.1.jsonl", "runs.jsonl"):
        try:
            text = (folder() / name).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in text.split("\n"):
            try:
                r = json.loads(line)
            except ValueError:
                continue                # a line cut short by a crash or a full disk
            if isinstance(r, dict) and r.get("outcome") in OUTCOMES and "time" in r and "tool" in r:
                out.append(r)
    return out


def _same(a: str, b: str) -> bool:
    return a.lower() == b.lower() if os.name == "nt" else a == b


def stats(days: int = 30, mod=None, limit: int = 15) -> dict:
    """TWIT's runs in the last days (0: all that are kept) and each checked mod's issues. mod keeps to
    one mod folder. Reads only."""
    if days < 0 or limit < 0:
        raise ValueError("days and limit are 0 or more (days 0 is everything kept)")
    want = _mod_key(mod) if mod else None
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds") if days else ""
    runs = [r for r in _runs() if r["time"] >= since and (not want or _same(r.get("mod", ""), want))]
    tools: Dict[str, dict] = {}
    for r in runs:
        t = tools.setdefault(r["tool"], {"tool": r["tool"], "runs": 0, **{o: 0 for o in OUTCOMES}, "ms": 0})
        t["runs"] += 1
        t[r["outcome"]] += 1
        t["ms"] += r.get("ms", 0)
    for t in tools.values():
        t["average_seconds"] = round(t.pop("ms") / t["runs"] / 1000, 2)
    by = Counter(r["outcome"] for r in runs)
    failed = [r for r in runs if r["outcome"] in ("refused", "crashed")][::-1][:limit]
    mods = []
    for p in sorted((folder() / "issues").glob("*.json")):
        try:
            book = _book(p)
            if not want or _same(book["mod"], want):
                mods.append(_mod_stats(book, limit))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    mods.sort(key=lambda m: m["checked"], reverse=True)
    out = {"kind": "run_stats", "days": days, "mod": want, "runs": len(runs), "outcomes": {o: by[o] for o in OUTCOMES},
           "from": dict(Counter(r.get("via", "") for r in runs)),
           "tools": sorted(tools.values(), key=lambda t: (-t["crashed"], -t["runs"], t["tool"])),
           "failures": [{k: r[k] for k in ("time", "tool", "via", "outcome", "error", "mod") if k in r}
                        for r in failed],
           "mods": mods, "log_folder": str(folder()), "recording": enabled(), "notes": []}
    if not enabled():
        out["notes"].append("TWIT_RUN_LOG is off, so runs aren't being recorded.")
    if not runs:
        out["notes"].append("No runs are recorded for this yet.")
    if not mods:
        out["notes"].append("No full check is recorded yet, so there are no issues to follow. Run twit check MOD.")
    return out


def _mod_stats(book: dict, limit: int) -> dict:
    items = list(book["issues"].values())
    rank = {s: i for i, s in enumerate(_SEVERITIES)}
    live = sorted((i for i in items if i["status"] == "open"), key=lambda i: (rank.get(i["severity"], 9), i["code"]))
    gone = sorted((i for i in items if i["status"] == "solved"), key=lambda i: i["gone"], reverse=True)
    n: Counter = Counter()
    for i in live:
        n[i["severity"]] += i.get("count", 1)

    def short(i: dict, *extra) -> dict:
        return {k: i[k] for k in ("severity", "code", "message", "file", "line", "count", "first", *extra)
                if i.get(k) not in (None, "")}
    return {"mod": book["mod"], "game": book["game"], "campaign": book["campaign"], "base_data": book["base_data"],
            "checked": book["checked"], "checks": book["checks"], "twit": book["version"],
            "open": {s: n[s] for s in _SEVERITIES}, "since_the_check_before": book["last_change"],
            "solved_in_all": book["totals"]["solved"], "cleared_by_twit_updates": book["totals"]["cleared_by_twit"],
            "worst_open": [short(i) for i in live[:limit]], "last_solved": [short(i, "gone") for i in gone[:limit]]}
