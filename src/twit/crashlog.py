"""One Markdown file with everything about a game start that went wrong, on the desktop.

When a mod started from TWIT fails or crashes, the evidence is spread over the
game folder: system.log.txt, reports/report-*.txt and its .dmp, the mod's .cfg.
This gathers them, with TWIT's own reading of them (triage: what to do first,
the last error, the likeliest causes), into one file a modder can read or send:

    <Desktop>/TWIT crash - <mod> - <date>-<time>.md

A start counts as failed when the game ended with a non-zero exit code, wrote a
crash report or dump after it started, or logged a fatal error after it started.
A game that was closed normally leaves nothing.

Nothing here writes into the mod or the game: the file goes on the desktop
(TWIT_CRASH_DIR names another folder).
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import List, Optional, Sequence

from . import gamelog
from .paths import env

#: the game's log is kept whole up to this, else its end
LOG_LIMIT = 4 * 1024 * 1024
CRASH_DIR_ENV = "TWIT_CRASH_DIR"


# -- where it goes -----------------------------------------------------------------------------------
def _windows_desktop() -> Optional[Path]:
    """The desktop as Windows knows it, which OneDrive may have moved."""
    try:
        import ctypes
        from ctypes import wintypes
        from uuid import UUID
        guid = UUID("{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}")     # FOLDERID_Desktop

        class GUID(ctypes.Structure):
            _fields_ = [("d1", wintypes.DWORD), ("d2", wintypes.WORD), ("d3", wintypes.WORD), ("d4", ctypes.c_ubyte * 8)]

        g = GUID(guid.fields[0], guid.fields[1], guid.fields[2],
                 (ctypes.c_ubyte * 8).from_buffer_copy(guid.bytes[8:]))
        out = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(out)) != 0:
            return None
        path = Path(out.value)
        ctypes.windll.ole32.CoTaskMemFree(out)
        return path
    except Exception:
        return None


def desktop() -> Path:
    """The folder crash files go in: TWIT_CRASH_DIR, else the desktop, else the home folder."""
    named = env("CRASH_DIR")
    if named:
        return Path(named)
    if sys.platform == "win32":
        got = _windows_desktop()
        if got is not None and got.is_dir():
            return got
    for p in (Path.home() / "Desktop", Path(os.environ.get("OneDrive", "")) / "Desktop"):
        if str(p) not in ("Desktop",) and p.is_dir():
            return p
    return Path.home()


# -- did it fail ---------------------------------------------------------------------------------------
def _newer(folder: Optional[Path], pattern: str, since: float) -> Optional[Path]:
    if folder is None or not folder.is_dir():
        return None
    got = [p for p in folder.glob(pattern) if p.stat().st_mtime >= since]
    return max(got, key=lambda p: p.stat().st_mtime) if got else None


def _fatal_since(log: Optional[Path], since: float) -> List[str]:
    if log is None or not log.is_file() or log.stat().st_mtime < since:
        return []
    probs = gamelog.summarize(gamelog.read_log(log), "fatal")
    return [p.message for p in probs if p.level == "fatal"]


def failure(s: gamelog.Setup, since: float, exit_code: Optional[int]) -> List[str]:
    """Why this start counts as failed; empty when it doesn't."""
    why = []
    if exit_code not in (0, None):
        why.append(f"the game ended with exit code {exit_code}" + (f" (0x{exit_code & 0xFFFFFFFF:08X})"
                                                                    if abs(exit_code) > 255 else ""))
    reports = s.reports() if s.game else None
    if _newer(reports, "report-*.txt", since):
        why.append("it wrote a crash report")
    if _newer(reports, "*.dmp", since):
        why.append("it wrote a crash dump")
    fatal = _fatal_since(s.log, since)
    if fatal:
        why.append(f"its log has {len(fatal)} fatal error(s), the first: {fatal[0][:160]}")
    return why


# -- the file ------------------------------------------------------------------------------------------
def _fence(text: str, lang: str = "") -> str:
    """A fenced block that the text can't close early."""
    longest = max([len(m) for m in re.findall(r"`+", text)] + [2])
    f = "`" * max(3, longest + 1)
    return f"{f}{lang}\n{text.rstrip()}\n{f}\n"


def _read(path: Path, limit: int = LOG_LIMIT) -> str:
    data = path.read_bytes()
    cut = len(data) > limit
    text = data[-limit:].decode("utf-8", errors="replace")
    if cut:
        text = text.split("\n", 1)[-1]
        return f"[the first {len(data) - limit:,} bytes are left out; the file is {len(data):,} bytes]\n" + text
    return text


def _when(t: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))


def write(mod_root, s: gamelog.Setup, since: float, exit_code: Optional[int], reasons: Sequence[str],
          base_data=None, game: Optional[str] = None, extra: Sequence[str] = (), folder=None,
          started: Optional[float] = None, ended: Optional[float] = None,
          previous_log: Optional[Path] = None) -> Path:
    """Write the Markdown file and return its path.

    since is the cut-off for files that belong to this start (a little before it began);
    started and ended are when the game really started and stopped, when known."""
    mod_root = Path(mod_root)
    ended_known = ended is not None
    ended = ended if ended_known else time.time()
    out: List[str] = [f"# TWIT crash report: {mod_root.name}", "",
                      "Everything about this start in one file: TWIT's reading of it first, then the game's own "
                      "files. Send the whole file when you ask for help.", "",
                      "| | |", "|---|---|",
                      f"| Mod | `{mod_root}` |",
                      f"| Game | {s.game_id.upper()}, `{s.game}` |",
                      f"| Command | `{' '.join(s.command()) if s.exe else '(none)'}` |",
                      f"| Started | {_when(started if started is not None else since)} |",
                      f"| Ended | {_when(ended)}{'' if ended_known else ' (when this file was written)'} |",
                      f"| Exit code | {exit_code if exit_code is not None else 'unknown'} |",
                      f"| Why this file | {'; '.join(reasons) or 'asked for'} |"]
    if previous_log is not None:
        out.append(f"| Previous log | `{previous_log}` (the game's log from before this start) |")
    out.append("")
    out += list(extra)

    # TWIT's reading: triage over the mod and this log
    try:
        from . import actions
        from .readable import _text_triage
        tri = actions.triage(mod_root, base_data, game=game, log=str(s.log) if s.log else None, since=since)
        out += ["## What to do first", ""] + [f"- {t}" for t in tri["do_first"]] + [""]
        out += ["## TWIT's triage", "", _fence(_text_triage(tri))]
    except Exception as exc:                            # a broken mod mustn't lose the rest of the file
        out += ["## TWIT's triage", "", f"Triage couldn't run: {type(exc).__name__}: {exc}", ""]

    reports = s.reports() if s.game else None
    rep = _newer(reports, "report-*.txt", since)
    out += ["## Crash report", ""]
    if rep is not None:
        out += [f"`{rep}`", "", _fence(_read(rep))]
    else:
        out += ["The game wrote no crash report for this start.", ""]

    dmp = _newer(reports, "*.dmp", since)
    out += ["## Crash dump", ""]
    if dmp is not None:
        try:
            from . import dump
            out += [f"`{dmp}` (the file itself is not copied in)", "", _fence("\n".join(dump.summary(dump.read(dmp))))]
        except Exception as exc:
            out += [f"`{dmp}`: couldn't be read ({exc}).", ""]
    else:
        out += ["The game wrote no crash dump for this start.", ""]

    out += ["## The mod's .cfg", ""]
    if s.cfg is not None and s.cfg.is_file():
        out += [f"`{s.cfg}`", "", _fence(_read(s.cfg), "ini")]
    else:
        out += ["The mod has no .cfg of its own; the game started it with `--features.mod`.", ""]

    out += ["## The game's log", ""]
    if s.log is not None and s.log.is_file():
        stale = s.log.stat().st_mtime < since
        out += [f"`{s.log}`" + (" (older than this start: the game didn't write to it)" if stale else ""), "",
                _fence(_read(s.log))]
    else:
        out += ["There is no system.log.txt beside the game's exe.", ""]

    folder = Path(folder) if folder else desktop()
    folder.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^\w.\- ]+", "_", mod_root.name) or "mod"
    path = folder / f"TWIT crash - {name} - {time.strftime('%Y%m%d-%H%M%S', time.localtime(ended))}.md"
    n = 2
    while path.exists():
        path = path.with_name(path.stem.rsplit(" (", 1)[0] + f" ({n}).md")
        n += 1
    path.write_text("\n".join(out), encoding="utf-8")
    return path


def after_run(mod_root, s: gamelog.Setup, since: float, exit_code: Optional[int], base_data=None,
              game: Optional[str] = None, folder=None, started: Optional[float] = None,
              ended: Optional[float] = None, previous_log: Optional[Path] = None) -> Optional[Path]:
    """The file for a start that failed, or None when it didn't."""
    why = failure(s, since, exit_code)
    return write(mod_root, s, since, exit_code, why, base_data, game, folder=folder, started=started,
                 ended=ended, previous_log=previous_log) if why else None


# -- watching a start in the background -------------------------------------------------------------------
def watcher_command(mod_root, base_data=None, game: Optional[str] = None) -> List[str]:
    """How to start `twit game-watch`, which starts the game, waits for it, and writes the file if it failed."""
    if getattr(sys, "frozen", False):                   # TWIT.exe / twit.exe from PyInstaller
        exe = Path(sys.executable).with_name("twit.exe")
        cmd = [str(exe if exe.is_file() else sys.executable)]
    else:
        cmd = [sys.executable, "-m", "twit"]
    cmd += ["game-watch", str(mod_root)]
    if base_data:
        cmd += ["--base-data", str(base_data)]
    if game:
        cmd += ["--game", game]
    return cmd


def start_watcher(mod_root, base_data=None, game: Optional[str] = None) -> subprocess.Popen:
    """Start the watcher on its own, so it outlives the command or window that started it."""
    kw: dict = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if sys.platform == "win32":
        kw["creationflags"] = 0x00000008 | 0x00000200 | 0x08000000   # DETACHED, NEW_PROCESS_GROUP, NO_WINDOW
    else:
        kw["start_new_session"] = True
    env = dict(os.environ)
    src = str(Path(__file__).resolve().parent.parent)
    env["PYTHONPATH"] = src + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    return subprocess.Popen(watcher_command(mod_root, base_data, game), env=env, **kw)


def run_and_watch(mod_root, s: gamelog.Setup, base_data=None, game: Optional[str] = None, folder=None,
                  poll: float = 3.0) -> dict:
    """Start the game, wait for it to end, and write the file if it failed. Once the log shows the
    campaign starting, the mod is kept as its last good start (goodcopy), even if it crashes later."""
    from . import goodcopy
    started = time.time()
    since = started - 2                                 # file times can lag the clock a little
    proc = gamelog.launch(s)
    good = None
    while True:
        try:
            code = proc.wait(timeout=poll)
            break
        except subprocess.TimeoutExpired:
            pass
        if good is None and goodcopy.reached_campaign(s.log, since):
            good = _keep_good(goodcopy, mod_root, s)
    ended = time.time()
    if good is None and goodcopy.reached_campaign(s.log, since):
        good = _keep_good(goodcopy, mod_root, s)
    kept = getattr(proc, "previous_log", None)
    path = after_run(mod_root, s, since, code, base_data, game, folder=folder, started=started, ended=ended,
                     previous_log=kept)
    return {"exit_code": code, "failed": path is not None, "crash_file": str(path) if path else None,
            "previous_log": str(kept) if kept else None, "last_good": good}


def _keep_good(goodcopy, mod_root, s: gamelog.Setup) -> str:
    """The snapshot's time, or why it couldn't be kept (a full disk mustn't stop the watcher)."""
    try:
        return goodcopy.take(mod_root, "the game reached the campaign map", s.game_id)["time"]
    except Exception as exc:
        return f"not kept: {type(exc).__name__}: {exc}"
