"""Does the game load the mod? Start it with no one watching and wait for the
log to say it reached the menu, the campaign map or a battle.

Ported from the M2TW Build Tool by Warrior_Queen
(https://github.com/unlimited-fun-ship-it/m2tw-build-tool, commit 4f1bc8d,
launcher/m2tw-game-load-test and windows/lib/GameLoadTests.ps1), under its
CC BY-NC-SA 4.0 plus source-availability licence. Modified for TWIT: written
in Python for both Windows and Linux in one place; the game is started
directly on Windows and through a runner command you give elsewhere (Wine or
Proton; the tool's Xvfb display and Proton prefix handling are not ported);
the mod may be a folder path; the plan is shown unless run is true.

What counts, as the Build Tool decided it:

    menu       'phase ProcessInit -> DataBuild' and 'FrameStats' in system.log.txt,
               and the game still running 10 seconds after it started
    campaign   'phase DataBuild -> CampaignStart'
    battle     'Conflict Phase'

A marker counts only from a log written after this start (the log of an
earlier run stays in the folder until the game overwrites it), and only
while the game is still running. The game exiting first, or no marker in
time (menu 90 s, campaign and battle 150 s), is a fail. After a pass the
game gets 2 seconds, then the processes this test started are stopped
(never any other copy of the game). "[core.assert] [error] DATA:" lines
appear even when a load works, so they are not judged.

Arguments, as the Build Tool passes them:

    REX    -ne -nm -screen_res:1024,768 -mod:<mod or data>  [-strat:<campaign> | -battle:<battle> -ai]
    M2EX   --video.windowed [--features.mod=<mod>]  [--misc.bypass_to_strategy=<campaign>
                                                     | --debug.bypass_to_battle=<battle> --ai.debug]

Never -na / --audio.disabled: it trips a sound assert in the engines.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import signal
import subprocess
import time
from typing import Callable, List, Optional, Sequence

CASES = ("menu", "campaign", "battle")
TIMEOUTS = {"menu": 90.0, "campaign": 150.0, "battle": 150.0}
MENU_SETTLE = 10.0
PASS_GRACE = 2.0
POLL = 0.5
BATTLES = {"rex": "custom/Battle_of_Asculum", "m2ex": "custom/agincourt"}
EXES = {"rex": "REX.exe", "m2ex": "M2EX.exe"}
LOG_NAME = "system.log.txt"


class LoadTestError(ValueError):
    pass


def marker(case: str, text: str) -> str:
    """The marker text found for a case, or ''."""
    if case == "menu":
        return "phase ProcessInit -> DataBuild + FrameStats" if (
            "phase ProcessInit -> DataBuild" in text and "FrameStats" in text) else ""
    if case == "campaign":
        return "phase DataBuild -> CampaignStart" if "phase DataBuild -> CampaignStart" in text else ""
    if case == "battle":
        return "Conflict Phase" if "Conflict Phase" in text else ""
    raise LoadTestError(f"unknown case {case!r}; one of {', '.join(CASES)}")


def mod_argument(game_dir: Path, mod: Optional[str]) -> Optional[str]:
    """The mod as the engine wants it: a path from the game folder, with forward slashes."""
    if not mod:
        return None
    p = Path(mod)
    if p.is_absolute():
        try:
            return p.resolve().relative_to(Path(game_dir).resolve()).as_posix()
        except ValueError:
            raise LoadTestError(f"{mod} is not inside the game folder {game_dir}; the engine finds a mod "
                                "from the game folder (for example mods/my_mod).")
    return p.as_posix()


def engine_args(game: str, case: str, mod: Optional[str] = None, campaign: str = "imperial_campaign",
                battle: Optional[str] = None) -> List[str]:
    battle = battle or BATTLES[game]
    if game == "rex":
        args = ["-ne", "-nm", "-screen_res:1024,768", f"-mod:{mod or 'data'}"]
        if case == "campaign":
            args.append(f"-strat:{campaign}")
        elif case == "battle":
            args += [f"-battle:{battle}", "-ai"]
        return args
    args = ["--video.windowed"]
    if mod:
        args.append(f"--features.mod={mod}")
    if case == "campaign":
        args.append(f"--misc.bypass_to_strategy={campaign}")
    elif case == "battle":
        args += [f"--debug.bypass_to_battle={battle}", "--ai.debug"]
    return args


def plan(game_dir, game: str = "m2ex", cases: Sequence[str] = ("menu",), mod: Optional[str] = None,
         campaign: str = "imperial_campaign", battle: Optional[str] = None,
         runner: Optional[Sequence[str]] = None, timeout: Optional[float] = None) -> dict:
    """What a load test would start, for each case, without starting anything."""
    game_dir = Path(game_dir)
    if game not in EXES:
        raise LoadTestError(f"unknown game {game!r}; m2ex or rex")
    bad = [c for c in cases if c not in CASES]
    if bad:
        raise LoadTestError(f"unknown case {', '.join(bad)}; choose from {', '.join(CASES)}")
    exe = game_dir / EXES[game]
    problems = []
    if not exe.is_file():
        problems.append(f"No {EXES[game]} in {game_dir}.")
    if os.name != "nt" and not runner:
        problems.append("Not on Windows: give a runner, the command that starts a Windows program here "
                        "(for example wine), or run the test on Windows.")
    m = mod_argument(game_dir, mod)
    rows = []
    for c in cases:
        cmd = list(runner or []) + [str(exe)] + engine_args(game, c, m, campaign, battle)
        rows.append({"case": c, "command": cmd, "timeout": float(timeout or TIMEOUTS[c]),
                     "passes_when": marker_rule(c)})
    return {"game": game, "game_folder": str(game_dir), "mod": m, "cases": rows, "problems": problems,
            "log": str(game_dir / LOG_NAME)}


def marker_rule(case: str) -> str:
    return {"menu": "the log shows 'phase ProcessInit -> DataBuild' and 'FrameStats' and the game is still "
                    "running 10 s after it started",
            "campaign": "the log shows 'phase DataBuild -> CampaignStart' while the game runs",
            "battle": "the log shows 'Conflict Phase' while the game runs"}[case]


def _start(cmd: List[str], cwd: Path, console: Path) -> subprocess.Popen:
    out = open(console, "wb")
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        kw["start_new_session"] = True
    try:
        return subprocess.Popen(cmd, cwd=str(cwd), stdout=out, stderr=subprocess.STDOUT, **kw)
    finally:
        out.close()


def _stop(p: subprocess.Popen) -> None:
    """Stop the game this test started, and whatever it started (never other copies of the game)."""
    if p.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    else:
        try:
            os.killpg(p.pid, signal.SIGTERM)
        except OSError:
            p.terminate()
    try:
        p.wait(timeout=10)
    except subprocess.TimeoutExpired:
        if os.name != "nt":
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                p.kill()
        else:
            p.kill()
        p.wait(timeout=10)


def _fresh_text(log: Path, since_ns: int) -> str:
    try:
        st = log.stat()
    except OSError:
        return ""
    if st.st_mtime_ns < since_ns:
        return ""
    try:
        return log.read_bytes().decode("utf-8", "replace")
    except OSError:
        return ""


def run_case(game_dir: Path, game: str, case: str, cmd: List[str], timeout: float, out_dir: Path,
             settle: float = MENU_SETTLE, grace: float = PASS_GRACE, poll: float = POLL,
             clock: Callable[[], float] = time.monotonic) -> dict:
    log = game_dir / LOG_NAME
    console = out_dir / f"{game}-{case}-console.log"
    copy = out_dir / f"{game}-{case}-system.log.txt"
    since = time.time_ns() - 1_000_000                    # 1 ms early: file times can be coarser than the clock
    start = clock()
    proc = _start(cmd, game_dir, console)
    found, status, detail, code = "", "", "", None
    while True:
        elapsed = clock() - start
        alive = proc.poll() is None
        found = marker(case, _fresh_text(log, since))
        if found and alive and not (case == "menu" and elapsed < settle):
            status, detail = "pass", f"marker '{found}' and the game was running after {elapsed:.1f} s"
            break
        if not alive:
            code = proc.returncode
            status, detail = "fail", f"the game exited before the {case} marker (exit code {code})"
            break
        if elapsed >= timeout:
            status, detail = "fail", f"no {case} marker after {timeout:.0f} s"
            break
        time.sleep(poll)
    if status == "pass":
        time.sleep(grace)
    duration = round(clock() - start, 1)
    _stop(proc)
    if proc.returncode is not None and code is None and status != "pass":
        code = proc.returncode
    if log.is_file():
        shutil.copyfile(log, copy)
    tail = ""
    if status == "fail" and log.is_file():
        tail = "\n".join(log.read_bytes().decode("utf-8", "replace").replace("\r", "").splitlines()[-40:])
    return {"game": game, "case": case, "status": status, "marker": found, "duration_seconds": duration,
            "exit_code": code, "console_log": str(console), "system_log": str(copy) if copy.is_file() else None,
            "detail": detail, "last_log_lines": tail}


def load_test(game_dir, game: str = "m2ex", cases: Sequence[str] = ("menu",), mod: Optional[str] = None,
              campaign: str = "imperial_campaign", battle: Optional[str] = None,
              runner: Optional[Sequence[str]] = None, timeout: Optional[float] = None,
              out_dir=None, run: bool = False, settle: float = MENU_SETTLE, grace: float = PASS_GRACE,
              poll: float = POLL) -> dict:
    """The plan, or with run, each case's result. Results and copies of the game's
    log go in out_dir (default: TWIT's settings folder, game-tests/<time>);
    nothing is written into the game or the mod."""
    p = plan(game_dir, game, cases, mod, campaign, battle, runner, timeout)
    if not run:
        p["note"] = ("Nothing was started. Run it again with run (twit test-load ... --run) to start the game "
                     "once per case; each start is stopped when it passes, fails or times out.")
        return p
    if p["problems"]:
        raise LoadTestError(" ".join(p["problems"]))
    game_dir = Path(game_dir)
    if out_dir is None:
        from ..paths import config_dir
        out_dir = config_dir() / "game-tests" / time.strftime("%Y%m%d-%H%M%S")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    log = game_dir / LOG_NAME
    if log.is_file():                                   # the log as it was, for comparison after a failed start
        shutil.copyfile(log, out_dir / f"{game}-before-system.log.txt")
    rows = [run_case(game_dir, game, r["case"], r["command"], r["timeout"], out_dir, settle, grace, poll)
            for r in p["cases"]]
    p.update({"results": rows, "out_dir": str(out_dir),
              "passed": sum(r["status"] == "pass" for r in rows),
              "failed": sum(r["status"] != "pass" for r in rows)})
    return p
