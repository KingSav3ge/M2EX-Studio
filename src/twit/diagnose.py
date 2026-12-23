"""Where a crash most likely comes from: the last error before it, and the
likeliest parts of the mod, ranked, each with a quick test that tells it
apart from the others. Reads only.

The method follows Rovdyr's crash-debugging notes for A World in Total War
(Rovdyr740/World_In_Total_War, _dev/agents): read the log from the end, as
the last error before the crash usually names the culprit; map the message
to the files it points at (a unit to the unit list, models and recruitment;
a region or settlement to the region list, the campaign and the map
colours; a faction to the faction list, banners and strings; a crash on
battle loading to the models, textures and skeletons; a crash on campaign
loading to the map files, map.rwm and the campaign); confirm before
concluding; and when the cause isn't certain, give the top three with a
test to tell them apart. His notes carry no licence, so this is written in
this project's words.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple

from . import gamelog


@dataclass(frozen=True)
class Area:
    id: str
    title: str
    words: str                      # a pattern for log messages that point here
    crash: Tuple[str, ...]          # what the crash report says the game was doing
    files: Tuple[str, ...]
    groups: Tuple[str, ...]         # twit check rule groups that look at these files
    test: str


AREAS: Tuple[Area, ...] = (
    Area("units", "Units and recruitment",
         r"\bunits?\b|export_descr_unit|recruit|mercenar|unit type",
         ("UNIT",),
         ("export_descr_unit.txt", "unit_models/battle_models.modeldb", "export_descr_buildings.txt",
          "text/export_units.txt"),
         ("units", "buildings", "models"),
         "Run twit check MOD --only units buildings models. Then start a custom battle with the unit the log "
         "names: a unit problem shows there, a map problem doesn't."),
    Area("battle_models", "Battle models, textures and skeletons",
         r"modeldb|\.mesh|\.texture|skeleton|\.cas\b|anim|bone index|model",
         ("MODEL_DB", "BATTLE"),
         ("unit_models/battle_models.modeldb", "descr_skeleton.txt", "the .mesh and .texture files the models name"),
         ("models", "units"),
         "Does the campaign load and only a battle crash? Then it's the models: twit check MOD --only models, and "
         "fight a custom battle with the new units one at a time to find the one that stops it."),
    Area("campaign_map", "The campaign map",
         r"world_map|map_\w+\.tga|map\.rwm|descr_terrain|campaign map",
         ("WORLD_MAP", "SETTLEMENT::", "FACTION::init", "AI_GLOBAL"),
         ("world/maps/base/map_*.tga", "world/maps/base/map.rwm", "world/maps/campaign/*/descr_strat.txt"),
         ("map", "strat"),
         "Does it crash while the campaign loads, before the map shows? Delete map.rwm (twit fix MOD map.delete_rwm "
         "--save when it's older than the map) and start again: if it loads now, the compiled map was stale."),
    Area("regions", "Regions and settlements",
         r"region|settlement|descr_regions",
         ("SETTLEMENT::",),
         ("world/maps/base/descr_regions.txt", "world/maps/campaign/*/descr_strat.txt",
          "world/maps/base/map_regions.tga"),
         ("strat", "map", "refs"),
         "Run twit check MOD --only strat map refs: a region problem names the region in descr_regions.txt, "
         "descr_strat.txt or the colours of map_regions.tga."),
    Area("factions", "Factions",
         r"faction|descr_sm_factions|banner",
         ("FACTION::init",),
         ("descr_sm_factions.txt", "descr_banners.txt", "descr_names.txt", "text/expanded.txt"),
         ("factions", "strat"),
         "Run twit check MOD --only factions strat. If those are clean, start a custom battle with the faction the "
         "log names: its banners and names show there."),
    Area("script", "The campaign script",
         r"script",
         ("SCRIPT",),
         ("world/maps/campaign/*/campaign_script.txt", "script/*.nut"),
         ("script",),
         "On a copy of the mod, take the script line out of descr_strat.txt and start the campaign: if it loads now, "
         "the script is the cause."),
    Area("text", "Strings files",
         r"strings?\b|text/|\.strings\.bin|utf-?16",
         (),
         ("text/*.txt", "text/*.strings.bin"),
         ("files",),
         "Delete the mod's .strings.bin files (twit fix MOD text.delete_stale_bins --save) and start again; if "
         "names now show or the crash is gone, it was the strings."),
)

# twit check finding codes that belong to each area
CODES: Dict[str, str] = {
    "units": r"^(units\.(?!model)|buildings\.unit|strat\.unit|mercs\.unit|rebels\.unit)",
    "battle_models": r"^(modeldb\.|units\.model)",
    "campaign_map": r"^map\.(heights|rwm|unreadable|not_fetched|port)",
    "regions": r"^(regions\.|strat\.(region|settlement)|map\.(colour|region|settlement)|mercs\.region|win\.region)",
    "factions": r"^(factions\.|strat\.(faction|roster|clone)|win\.faction|senate\.)",
    "script": r"^script\.",
    "text": r"^(text\.|units\.name|regions\.display|buildings\.name)",
}

_ERROR = gamelog.LEVELS["error"]


def last_error(entries: List[gamelog.Entry]) -> Optional[dict]:
    """The last error (or worse) in the log; failing that, the last script warning."""
    pick = next((e for e in reversed(entries) if gamelog.LEVELS.get(e.level, 3) <= _ERROR), None)
    if pick is None:
        pick = next((e for e in reversed(entries)
                     if "script" in e.channel.lower() and gamelog.LEVELS.get(e.level, 3) <= gamelog.LEVELS["warning"]),
                    None)
    if pick is None:
        return None
    msg = " ".join([pick.text] + pick.more).strip()
    f, ln, _col = gamelog._file_ref(msg)
    out = {"time": pick.time, "channel": pick.channel, "level": pick.level, "message": msg[:300],
           "log_line": pick.line_no}
    if f:
        out["file"], out["line"] = f, ln
    return out


def suspects(last: Optional[dict], log_rep: Optional[dict], check_rep: Optional[dict], top: int = 3) -> List[dict]:
    """The likeliest areas, best first, with the evidence for each."""
    crash = (log_rep or {}).get("crash") or {}
    crash_text = " ".join(crash.get("summary", []))
    problems = [p for p in (log_rep or {}).get("problems", []) if gamelog.LEVELS.get(p["level"], 3) <= _ERROR]
    findings = [f for f in (check_rep or {}).get("findings", []) if f["severity"] in ("fatal", "error")]
    out = []
    for a in AREAS:
        rx = re.compile(a.words, re.I)
        score, why = 0, []
        if last and (rx.search(last["message"]) or rx.search(last.get("file", ""))):
            score += 4
            why.append(f"the last error before the end of the log points here: {last['message'][:160]}")
        if crash_text and any(k.lower() in crash_text.lower() for k in a.crash):
            score += 4
            why.append("the crash report says the game was " + next(
                (s.split("It was ", 1)[1].rstrip(".") for s in crash.get("summary", []) if s.startswith("It was ")),
                "in this part of the game"))
        hits = [p for p in problems if rx.search(p["message"]) or rx.search(p.get("file", ""))]
        if hits:
            score += min(3, len(hits))
            why.append(f"{len(hits)} error(s) in the log mention it, e.g. {hits[0]['message'][:120]}")
        own = [f for f in findings if re.match(CODES[a.id], f["code"])]
        if own:
            score += 2 + (len(own) > 5)
            why.append(f"twit check found {len(own)} fatal or error finding(s) here, e.g. {own[0]['code']}: "
                       f"{own[0]['message'][:120]}")
        if score:
            out.append({"area": a.id, "title": a.title, "score": score, "files": list(a.files),
                        "evidence": why, "test": a.test})
    out.sort(key=lambda d: -d["score"])
    return out[:top]


def diagnose(log_path: Optional[Path], log_rep: Optional[dict], check_rep: Optional[dict],
             cfg: Optional[Path] = None) -> dict:
    entries = gamelog.read_log(Path(log_path)) if log_path and Path(log_path).is_file() else []
    last = last_error(entries) if entries else None
    found = suspects(last, log_rep, check_rep)
    advice = []
    crashed = bool((log_rep or {}).get("crash"))
    log_errors = sum(n for lv, n in (log_rep or {}).get("counts", {}).items() if gamelog.LEVELS.get(lv, 3) <= _ERROR)
    if crashed and not log_errors:
        where = f"in {Path(cfg).name}" if cfg else "in the mod's .cfg"
        advice.append(f"The log has no errors to go on. Set the log to trace {where} (the [log] section: "
                      "level = * trace), run the game until it crashes again, then triage again. Set it back "
                      "afterwards: a trace log is large and slows the game.")
    if len(found) > 1 and found[0]["score"] - found[1]["score"] < 3:
        advice.append("The cause isn't certain: the tests below tell the likeliest parts apart.")
    elif found:
        advice.append(f"Likeliest: {found[0]['title'].lower()}. Confirm it with the test below before changing "
                      "anything.")
    return {"last_error": last, "suspects": found, "advice": advice,
            "method": "From Rovdyr's crash notes for A World in Total War: the last error before the crash, the files "
                      "it points at, confirmed before concluding, and the top three with a test when unsure."}
