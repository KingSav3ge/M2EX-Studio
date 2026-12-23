"""descr_sounds.txt and the files it brings in, read for what a mod needs to
know: which files are read, which events are defined, and every sample they
name.

How the engine reads them (from its source):

  * Words are read line by line; ';' starts a comment. ``include FILE`` and
    ``source FILE`` read another file from data/ at that point (``source``
    keeps the DEFAULT settings in force); a file that can't be opened stops
    the sound database from loading.
  * ``folder PATH`` at the top level sets the folder for the events after it;
    inside an event it changes the folder for the samples after it.
  * ``event NAME ...`` (or an ``event`` line inside a BANK: block) starts an
    event; every following line up to ``end`` is ``DEFAULT:``, ``group``,
    ``folder`` or a sample: the first word, a file under the folder. A sample
    with no extension gets ``.wav``. An event with no folder in force is an
    error that stops the event.
  * ``BANK: name`` opens a bank of unit, voice and accent events (the
    export_descr_sounds_*.txt files): ``accent``, ``class``, ``vocal`` and
    other nesting words hold ``event ... end`` blocks.
  * ``accent NAME`` then ``factions a, b`` sets a faction's accent; an unknown
    faction is an error. ``music_types_enum`` names the music types, and
    ``music_type NAME`` in descr_sounds_music_types.txt gives it ``regions`` and
    ``factions``.
  * A word the top level doesn't know stops the parser ("the sound script
    parser has broken").

Written for this project.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Callable, Dict, List, Optional, Set, Tuple

from ..formats.text import read_text

TOP_WORDS = {"event", "BANK:", "folder", "DEFAULT:", "rolloff_factor", "stratmap_rolloff_factor", "doppler_factor",
             "music_timeout", "music_retrigger", "music_fade_in", "music_fade_out", "music_fade_out_timeout",
             "chivalry_level", "dread_level", "include", "source", "#ifdef", "#ifndef", "#else", "#endif",
             "grid_cell_size", "do_unit_anim_switch", "unit_anim_switch", "unit_change_delay", "unit_start_delay",
             "unit_proximity_distance", "volume_cutoff", "priority_floor", "pitch_offset", "EAX",
             "unit_collide_threshold", "unit_under_attack_delay", "unit_warhorns_delay", "ducking_on",
             "ducking_fade_in", "ducking_fade_out", "ducking_amount", "do_unit_idle_probability",
             "unit_idle_probability_scale", "do_unit_ambient_probability", "unit_ambient_probability_scale",
             "required_samples_cutoff", "cam_cull_radius_unit", "cam_cull_radius_engine", "music_types_enum",
             "accent", "factions", "end"}
EVENT_WORDS = {"DEFAULT:", "group", "folder", "end", "lod", "solo"}
BANK_NEST = {"accent", "class", "vocal", "unit", "type", "culture", "faction", "engine", "weapon", "material",
             "mount", "category", "building", "terrain", "climate", "speed", "size", "anim", "group"}


@dataclass
class SampleRef:
    path: str                  # as the engine will look it up: folder/name, ".wav" added when there is none
    file: str
    line: int
    event: str


@dataclass
class SoundEvent:
    name: str
    file: str
    line: int
    samples: List[SampleRef] = field(default_factory=list)
    in_bank: str = ""


@dataclass
class SoundDB:
    files: List[str] = field(default_factory=list)            # read, in order
    missing_includes: List[Tuple[str, str, int]] = field(default_factory=list)   # (name, from file, line)
    events: List[SoundEvent] = field(default_factory=list)
    banks: List[Tuple[str, str, int]] = field(default_factory=list)
    accents: Dict[str, List[Tuple[str, str, int]]] = field(default_factory=dict)  # accent -> [(faction, file, line)]
    music_types: List[str] = field(default_factory=list)
    issues: List[Tuple[str, str, str, str, int]] = field(default_factory=list)    # (code, severity, msg, file, line)
    stopped: Optional[Tuple[str, int]] = None

    def samples(self) -> List[SampleRef]:
        return [s for e in self.events for s in e.samples]

    def issue(self, code, sev, msg, f, line):
        self.issues.append((code, sev, msg, f, line))


def _words(line: str) -> List[str]:
    return line.split(";", 1)[0].split()


def sample_path(folder: str, name: str) -> str:
    p = (folder.rstrip("/\\") + "/" + name).replace("\\", "/")
    tail = p.rsplit("/", 1)[-1]
    if "." not in tail:
        p += ".wav"
    return p


def read(find: Callable[[str], Optional[Path]], root: str = "descr_sounds.txt", max_files: int = 200) -> SoundDB:
    """Read descr_sounds.txt and what it includes. find(name) gives a file under data/ or None."""
    db = SoundDB()
    state = {"folder": None}
    seen: Set[str] = set()

    def one(name: str, from_file: str, from_line: int) -> bool:
        if len(db.files) >= max_files or name.lower() in seen:
            return True
        p = find(name)
        if p is None:
            if from_file:
                db.missing_includes.append((name, from_file, from_line))
            return False
        seen.add(name.lower())
        db.files.append(name)
        lines = read_text(p).splitlines()
        i = 0
        bank = ""
        depth_ev = None
        while i < len(lines):
            w = _words(lines[i])
            if not w:
                i += 1
                continue
            head = w[0]
            if head not in ("DEFAULT:", "BANK:") and head.endswith(":"):
                head = head[:-1]                          # the engine's words end at a ':' too
            if depth_ev is not None:                      # inside an event
                if head == "end":
                    db.events.append(depth_ev)
                    depth_ev = None
                elif head == "folder" and len(w) > 1:
                    state["ev_folder"] = " ".join(w[1:])
                elif head in EVENT_WORDS:
                    pass
                else:
                    folder = state.get("ev_folder") or state["folder"]
                    if not folder:
                        db.issue("sound.no_folder", "error", f"Event '{depth_ev.name}' names a sample ({head}) "
                                 "with no folder in force: the engine drops the whole event.", name, i + 1)
                    else:
                        depth_ev.samples.append(SampleRef(sample_path(folder, head), name, i + 1, depth_ev.name))
                i += 1
                continue
            if head == "event":
                ev_name = w[1] if len(w) > 1 and not _is_param(w[1]) else (bank or "(bank event)")
                depth_ev = SoundEvent(ev_name, name, i + 1, in_bank=bank)
                state["ev_folder"] = None
            elif head in ("include", "source") and len(w) > 1:
                inc = w[1]
                if not one(inc, name, i + 1):
                    db.issue("sound.include_missing", "fatal", f"'{head} {inc}': the file isn't in the mod or the "
                             "game, so the sound database doesn't load (no unit, voice or music sounds).", name, i + 1)
            elif head == "folder" and len(w) > 1:
                state["folder"] = " ".join(w[1:])
            elif head == "BANK:":
                bank = w[1] if len(w) > 1 else ""
                db.banks.append((bank, name, i + 1))
            elif head == "accent" and len(w) > 1 and not bank:
                acc = w[1]
                db.accents.setdefault(acc, [])
                j = i + 1
                while j < len(lines):
                    ww = _words(lines[j])
                    if ww and ww[0] == "factions":
                        for fct in re.split(r"[,\s]+", " ".join(ww[1:])):
                            if fct:
                                db.accents[acc].append((fct, name, j + 1))
                        j += 1
                        continue
                    if ww:
                        break
                    j += 1
                i = j
                continue
            elif head == "EAX" and not bank:                # a block of its own, up to "end"
                j = i + 1
                while j < len(lines) and (_words(lines[j])[:1] != ["end"]):
                    j += 1
                i = j + 1
                continue
            elif head == "music_types_enum":
                db.music_types += [x for x in re.split(r"[,\s]+", " ".join(w[1:])) if x]
            elif bank and (head in BANK_NEST or head.endswith(":")):
                pass                                       # nesting words of a bank
            elif bank:
                pass                                       # bank bodies have their own words; events are what matter
            elif head not in TOP_WORDS and not head.startswith("#"):
                db.issue("sound.parser_broken", "fatal", f"'{head}' isn't a word the sound parser knows at the top "
                         "level: the engine stops here and the sound database fails to load.", name, i + 1)
                db.stopped = (name, i + 1)
                return True
            i += 1
        if depth_ev is not None:
            db.issue("sound.event_unclosed", "error", f"Event '{depth_ev.name}' has no 'end' before the file ends.",
                     name, depth_ev.line)
            db.events.append(depth_ev)
        return True

    if not one(root, "", 0):
        db.issue("sound.no_descr_sounds", "note", f"There is no {root} in the mod or the base data.", root, 0)
    return db


def _is_param(word: str) -> bool:
    return word in ("3D", "1D", "2D", "streamed", "STREAMED", "mindist", "maxdist", "volume", "priority",
                    "probability", "minpitch", "maxpitch", "looped", "pref", "delay", "randomdelay") or \
        re.match(r"^-?[\d.]+$", word) is not None


def music_types(text: str) -> List[Tuple[str, List[str], List[str], int]]:
    """descr_sounds_music_types.txt: (music type, regions, factions, line)."""
    out: List[Tuple[str, List[str], List[str], int]] = []
    for n, raw in enumerate(text.splitlines(), 1):
        w = _words(raw)
        if not w:
            continue
        if w[0] == "music_type" and len(w) > 1:
            out.append((w[1], [], [], n))
        elif out and w[0] in ("regions", "factions"):
            names = [x for x in re.split(r"[,\s]+", " ".join(w[1:])) if x]
            (out[-1][1] if w[0] == "regions" else out[-1][2]).extend(names)
    return out


def voicelines(text: str) -> List[dict]:
    """unit_campaign_voicelines.txt: '<EDU type> = <set>' or 'character <label> = <set>' lines, with what the engine
    does with each."""
    out = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split(";", 1)[0].strip()
        if not line:
            continue
        if line.count("=") != 1:
            out.append({"line": n, "bad": "expected '<EDU type> = <set>' or 'character <label> = <set>' (one '=')"})
            continue
        left, right = (x.strip() for x in line.split("="))
        if not left or not right or any(c.isspace() for c in right):
            out.append({"line": n, "bad": "needs a unit type or 'character <label>' and one set name"})
            continue
        if left.startswith("character "):
            label = left[len("character "):].strip()
            if not label or any(c.isspace() for c in label):
                out.append({"line": n, "bad": "expected one character script label after 'character'"})
                continue
            out.append({"line": n, "character": label, "set": right})
        else:
            out.append({"line": n, "unit": left, "set": right})
    return out


# campaignVoice.defineSet, or M2EX's game.unitAudio module, which shares the registry and is often bound to a local
# (local audio = require("game.unitAudio"); audio.defineSet("name", [...]))
SET_RE = re.compile(r"\b[A-Za-z_]\w*\s*\.\s*defineSet\s*\(\s*\"([^\"]+)\"")
