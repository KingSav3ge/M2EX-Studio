"""Which animation names an engine checkout accepts, found in its source.

descr_skeleton.txt names each clip by a slot word ("stand_a_idle",
"attack_centre_mid_a_slashrl_success" ...). A word the engine doesn't know
stops the whole file from loading. The words, and the order of the slots
that a packed skeleton (skeletons.dat) stores one path per, are in the
engine source:

* Medieval II / M2EX: the ``enum ANIM`` in src/game/display/skeleton.h up to
  LEGACY_ANIMATION_COUNT gives the slot order; the ``XX(ENUM, "word", ...)``
  lines of src/game/display/anim_helper.h give each slot its word.
* Rome / REX: the ``phrase_compare("word", anim_name)`` tests in
  anim_from_string (src/game_rtw/env/string_recognition.cpp).
* Siege engines (descr_engine_skeleton.txt): the word list in each game's
  engine_skeleton.cpp.

TWEX ships the result for the engine it was written against
(data/anim_names.json, a list of words and counts); `twex anim names
--engine-source` scans a newer checkout. No engine code is copied.

Written for this project.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Dict, List

ENGINE_COMMIT = "51f32919834f5323f91e1d911188d9a16a9dc30b"
SHIPPED = Path(__file__).with_name("data") / "anim_names.json"

_COMMENT_LINE = re.compile(r"//[^\n]*")
_COMMENT_BLOCK = re.compile(r"/\*.*?\*/", re.S)
_XX = re.compile(r'^\s*XX\(\s*(ANIM_\w+)\s*,\s*"([^"]+)"', re.M)


def _strip(text: str) -> str:
    return _COMMENT_LINE.sub("", _COMMENT_BLOCK.sub("", text))


def _enum_slots(text: str, start: str, stop: str) -> List[List[str]]:
    """The values of one enum up to (not including) stop, each with the names
    that have that value, worked out as the compiler does: a name takes the
    next number unless it is set (NAME = OTHER or NAME = 12)."""
    i = text.find(start)
    if i < 0:
        return []
    body = _strip(text[i:text.find("}", i)])
    values: Dict[str, int] = {}
    by_value: Dict[int, List[str]] = {}
    nxt = 0
    for part in body[body.find("{") + 1:].split(","):
        part = part.strip()
        if not part or part.startswith("#"):
            continue
        name, _, rhs = (x.strip() for x in part.partition("="))
        if not re.fullmatch(r"\w+", name):
            continue
        if rhs:
            rhs = rhs.strip()
            v = int(rhs, 0) if re.fullmatch(r"\d+|0x[0-9a-fA-F]+", rhs) else values.get(rhs)
            if v is None:
                continue
        else:
            v = nxt
        if name == stop:
            return [by_value.get(k, []) for k in range(v)]
        values[name] = v
        by_value.setdefault(v, []).append(name)
        nxt = v + 1
    return [by_value[k] for k in sorted(by_value)]


def _m2(root: Path) -> dict:
    skel = (root / "src/game/display/skeleton.h").read_text(encoding="utf-8", errors="replace")
    helper = (root / "src/game/display/anim_helper.h").read_text(encoding="utf-8", errors="replace")
    words = {}
    for enum, word in _XX.findall(helper):
        words.setdefault(enum, word)
    slots = []
    for names in _enum_slots(skel, "enum ANIM : int", "LEGACY_ANIMATION_COUNT"):
        named = [n for n in names if n in words]
        slots.append([named[0] if named else (names[-1] if names else ""), words.get(named[0], "") if named else ""])
    return {"slots": slots, "words": sorted(set(words.values())), "packed_slots": len(slots)}


def _rtw(root: Path) -> dict:
    sr = (root / "src/game_rtw/env/string_recognition.cpp").read_text(encoding="utf-8", errors="replace")
    i = sr.find("ANIM anim_from_string(const char* anim_name)")
    body = sr[i:sr.find("\n}", i)] if i >= 0 else ""
    words = re.findall(r'phrase_compare\(\s*"([^"]+)"\s*,\s*anim_name\s*\)', _strip(body))
    return {"words": sorted(set(words))}


def _engine_words(path: Path) -> List[str]:
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    i = text.find("m_anim_tokens")
    if i < 0:
        return []
    block = _strip(text[i:text.find("};", i)])
    return re.findall(r'"([^"]+)"', block)


def scan(engine_root) -> Dict[str, dict]:
    root = Path(engine_root)
    if not (root / "src" / "game").is_dir():
        raise ValueError(f"{engine_root}: no src/game folder; give the engine checkout")
    m2, rtw = _m2(root), _rtw(root)
    return {
        "from": "engine source",
        "engine_commit": _commit(root),
        "m2ex": {"battle": m2, "engine": _engine_words(root / "src/game/display/engine_skeleton.cpp")},
        "rex": {"battle": rtw, "engine": _engine_words(root / "src/game_rtw/display/engine_skeleton.cpp")},
    }


def _commit(root: Path) -> str:
    head = root / ".git" / "HEAD"
    try:
        ref = head.read_text().strip()
        if ref.startswith("ref:"):
            return (root / ".git" / ref[5:]).read_text().strip()
        return ref
    except OSError:
        return ""


_CACHE: Dict[str, dict] = {}


def load() -> dict:
    """The saved scan (the user's, from a newer engine) or the shipped one."""
    if "cat" not in _CACHE:
        from ..paths import config_dir as settings_dir
        saved = settings_dir() / "anim_names.json"
        src = saved if saved.is_file() else SHIPPED
        _CACHE["cat"] = json.loads(src.read_text(encoding="utf-8"))
    return _CACHE["cat"]


def saved_path() -> Path:
    from ..paths import config_dir as settings_dir
    return settings_dir() / "anim_names.json"


def clear_cache() -> None:
    _CACHE.clear()


def words(game: str, kind: str = "battle") -> List[str]:
    g = "rex" if game in ("rex", "rtw", "rome") else "m2ex"
    cat = load()[g]
    if kind == "engine":
        return list(cat["engine"])
    return list(cat["battle"]["words"])


def slots(game: str = "m2ex") -> List[List[str]]:
    return list(load()["m2ex"]["battle"]["slots"]) if game != "rex" else []


if __name__ == "__main__":     # python -m twex.anim.engine_scan CHECKOUT
    import sys
    print(json.dumps(scan(sys.argv[1]), indent=1))
