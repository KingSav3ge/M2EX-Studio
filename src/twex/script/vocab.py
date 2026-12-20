"""The engines' event and condition names, per game.

The list is modding_vocab.json from the M2TW Build Tool by Warrior_Queen
(https://github.com/unlimited-fun-ship-it/m2tw-build-tool, gui/m2tw_build_manager),
generated there from the engine source for both ports and kept here
unchanged under src/twex/vendor/data. It records the engine commit it was
made from; a newer engine may know more names, so checks that use it report
warnings, not errors.
"""
from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
from typing import Dict, List, Optional

VOCAB_FILE = Path(__file__).resolve().parents[1] / "vendor" / "data" / "modding_vocab.json"


@lru_cache(maxsize=1)
def _load() -> dict:
    if not VOCAB_FILE.is_file():
        return {"ports": [], "generated_from": {}}
    return json.loads(VOCAB_FILE.read_text(encoding="utf-8"))


def source() -> dict:
    """Which engine commit the vocabulary was generated from."""
    return dict(_load().get("generated_from", {}))


def _port(game: str) -> dict:
    for p in _load().get("ports", []):
        if p.get("key") == game:
            return p
    return {}


def events(game: str) -> Dict[str, dict]:
    return {e["name"]: e for e in _port(game).get("events", [])}


def conditions(game: str) -> Dict[str, dict]:
    return {c["name"]: c for c in _port(game).get("conditions", [])}


def search(kind: str, game: str, query: str = "", category: str = "", limit: int = 30) -> dict:
    """Events or conditions of one game whose name, label or description holds the query."""
    if kind not in ("events", "conditions"):
        raise ValueError("kind is events or conditions")
    items = list((events if kind == "events" else conditions)(game).values())
    q = query.lower()
    hits = [i for i in items
            if (not q or q in i["name"].lower() or q in i.get("label", "").lower() or q in i.get("description", "").lower())
            and (not category or i.get("category", "").lower() == category.lower())]
    other = "rex" if game == "m2ex" else "m2ex"
    other_names = set((events if kind == "events" else conditions)(other))
    shown = hits[:limit] if limit else hits
    return {"game": game, "kind": kind, "total": len(items), "matched": len(hits),
            "categories": sorted({i.get("category", "") for i in items}),
            "generated_from": source(),
            "items": [{**i, "also_in_" + other: i["name"] in other_names} for i in shown]}


def compare(kind: str = "events") -> dict:
    """What one engine has that the other lacks: the start of a porting report."""
    get = events if kind == "events" else conditions
    m2, rex = set(get("m2ex")), set(get("rex"))
    return {"kind": kind, "both": len(m2 & rex), "m2ex_only": sorted(m2 - rex), "rex_only": sorted(rex - m2),
            "generated_from": source()}


def known_event(game: str, name: str) -> Optional[bool]:
    ev = events(game)
    return (name in ev) if ev else None


def categories(game: str) -> List[str]:
    return sorted({e.get("category", "") for e in events(game).values()})
