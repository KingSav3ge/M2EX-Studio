"""One faction's internal name changed everywhere: data files, texts, battle models, pictures and scripts.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX; no code, text or layout of RMCE is used.

A faction's name is also a word: milan is a town, england part of a unit's name. So a name changes only where a file
means the faction (a FactionType test, an ownership line, factions { }, a settlement's creator ...). Every other place
that has the word is left as it is and listed.
"""
from __future__ import annotations

from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple

from ..formats.text import TextDoc

NAME = re.compile(r"[a-z][a-z0-9_]*")
ENDS = (".txt", ".xml", ".nut", ".lua")
SKIP = {".twex", ".twex-agent-backups", ".git", "backup", "backups", "saves", "logs"}
# lines whose first word says that a faction, or a list of them, follows
LINES = {"faction", "faction:", "factions", "ownership", "era", "faction_creator", "home_faction", "outlive",
         "superfaction", "faction_relationships", "faction_standings", "core_attitudes", "faction_to_reinforce",
         "reinforcement", "relationship", "emergent_faction", "texture", "texture_no_move", "texture_attachments",
         "pbr_texture", "playable", "unlockable", "nonplayable"}
ARMY = {"army", "alliance"}                                         # in battle files only
LISTS = {"descr_strat.txt", "descr_win_conditions.txt", "descr_battle.txt"}    # lines that hold factions alone
EVENTS = re.compile(r"(?:counter|historic_event|declare_counter|label|event)$", re.I)     # an event's name follows
FIXED = {"romans_julii", "romans_brutii", "romans_scipii", "romans_senate", "egypt"}      # Rome's engine knows them
PLACES = ("ui/units/{f}/", "ui/unit_info/{f}/")
# pictures the game finds by the faction's name alone; a file that a data file names by its path keeps its name
PICTURES = (r"menu/symbols/fe_buttons_\d+/symbol\d+_{f}(?:_grey|_roll|_select)?",
            r"menu/symbols/(?:fe_symbols_80|fe_faction_units)/{f}",
            r"ui/captain banners/(?:dead/)?captain_(?:card|portrait)_{f}(?:_rebel)?",
            r"ui/faction_(?:symbols|icons)/{f}", r"world/maps/(?:campaign/[^/]+|base)/leader_pic_{f}",
            r"ui/(?:[^/]+/)*eventpics/introduction_{f}")
# the game's own files a mod may be relying on, read when the mod has no copy
GAME_FILES = ("descr_sm_factions.txt", "descr_names.txt", "export_descr_unit.txt", "export_descr_buildings.txt",
              "export_descr_character_traits.txt", "export_descr_ancillaries.txt", "export_descr_guilds.txt",
              "export_descr_sounds_prebattle.txt", "descr_model_strat.txt", "descr_character.txt",
              "descr_offmap_models.txt", "descr_lbc_db.txt", "descr_banners_new.xml",
              "descr_banners.txt", "descr_faction_movies.xml", "descr_movies_tracks.xml", "descr_sounds_db.xml",
              "descr_sounds_accents.txt", "descr_sounds_music_types.txt",
              "descr_missions.txt", "descr_faction_standing.txt", "descr_faction_groups.txt", "text/expanded.txt",
              "text/campaign_descriptions.txt")
MAP_FILES = ("descr_strat.txt", "descr_regions.txt", "descr_win_conditions.txt", "descr_events.txt",
             "campaign_script.txt", "descr_sounds_music_types.txt")
MODELS = "unit_models/battle_models.modeldb"


def _word(name: str, flags=re.I):
    """The name as a word of its own, not part of a path or a longer name."""
    return re.compile(r"(?<![\w./\\#-])" + re.escape(name) + r"(?![\w/\\-]|\.\w)", flags)


class Rename:
    def __init__(self, old: str, new: str, factions: List[str], campaigns: List[str], script_keys: bool = False):
        self.old, self.new, self.script_keys = old, new, script_keys
        self.any, self.exact = _word(old), _word(old, 0)
        self.longer = sorted({f.lower() for f in factions if f.lower() != old and old in f.lower()}, key=len,
                             reverse=True)
        self.campaigns = [c.upper() for c in campaigns]
        self.left: List[dict] = []

    # -- one file ---------------------------------------------------------------------------
    def text(self, rel: str, doc: TextDoc) -> int:
        """Change the file's lines; returns how many changed."""
        low, name = rel.lower(), rel.lower().rsplit("/", 1)[-1]
        if "/text/" in low:
            return self._strings(doc, name)
        if name.endswith(".xml"):
            do = self._xml(name)
        elif name.endswith((".nut", ".lua")):
            do = self._nut
        elif name == "descr_regions.txt":
            return self._regions(rel, doc)
        elif "script" in name or any(re.match(r"\s*(?:monitor_event|declare_counter|script)\b", x) for x in doc.lines):
            do = self._script
        else:
            do = self._data(name)
        n = 0
        for i, raw in enumerate(list(doc.lines)):
            if self.old not in raw.lower():
                continue
            body, sep, comment = self._split(raw, name)
            got = do(body)
            if got != body:
                doc.set(i, got + sep + comment)
                n += 1
            self._look(rel, i, got)
        return n

    @staticmethod
    def _split(raw: str, name: str) -> Tuple[str, str, str]:
        if name.endswith(".xml"):
            return raw, "", ""
        if name.endswith((".nut", ".lua")):
            m = re.search(r"(?:^|\s)(?://|--(?=\s))", raw)
            return (raw[:m.start()], "", raw[m.start():]) if m else (raw, "", "")
        return raw.partition(";")

    def _look(self, rel: str, i: int, body: str) -> None:
        if self.exact.search(body):
            self.left.append({"file": rel, "line": i + 1, "text": " ".join(body.split())[:120]})

    def _put(self, m) -> str:
        was = m.group(0)
        return self.new.upper() if was.isupper() else self.new.title() if was[:1].isupper() else self.new

    def _data(self, name: str):
        battle = "battle" in name or "template" in name

        def do(body: str) -> str:
            body = re.sub(r"factions\s*\{[^}]*\}?", lambda m: self.any.sub(self.new, m.group(0)), body, flags=re.I)
            w = body.split()
            first = w[0].lower().rstrip(",") if w else ""
            if first in LINES or battle and first in ARMY:
                at = body.index(w[0]) + len(w[0])
                if first in ("faction", "faction:") or first.startswith(("texture", "pbr_")):    # only the first word
                    rest = re.sub(r"(shadow(?:ing|ed_by)\s+)(\w+)", lambda m: m.group(1) + self.any.sub(self.new, m.group(2)),
                                  body[at:])
                    return body[:at] + re.sub(r"^\s*\w+", lambda m: self.any.sub(self.new, m.group(0)), rest)
                return body[:at] + self.any.sub(self.new, body[at:])
            if name in LISTS and re.fullmatch(r"\s*[a-z][a-z0-9_]*\s*,?\s*", body) and self.exact.search(body):
                return self.exact.sub(self.new, body)
            return self._after(body)
        return do

    def _after(self, body: str) -> str:
        """After a word with faction in it: FactionType england, sub_faction england, GeneralFoughtFaction england;
        and in a condition's counts and owners: I_NumberOfSettlements england, I_SettlementOwner London = england."""
        body = re.sub(r"(\bI_NumberOf\w+\s+|\bI_SettlementOwner\s+\S+\s*=\s*)" + re.escape(self.old) + r"\b",
                      lambda m: m.group(1) + self.new, body)
        body = re.sub(r"(\bCombat_V_Faction_)" + re.escape(self.old) + r"\b", lambda m: m.group(1) + self.new.title(), body,
                      flags=re.I)
        return re.sub(r"(\b\w*faction\w*\s+)(\w+)(?![\w/\\.])", lambda m: m.group(1) + (
            self.new if m.group(2).lower() == self.old else m.group(2)), body, flags=re.I)

    def _script(self, body: str) -> str:
        def one(m):
            before = body[:m.start()].split()
            return m.group(0) if before and EVENTS.search(before[-1]) else self.new
        return self.exact.sub(one, self._after(body))

    def _nut(self, body: str) -> str:
        body = re.sub(r'(["\'])' + re.escape(self.old) + r"\1", lambda m: m.group(1) + self.new + m.group(1), body)
        if self.script_keys:
            body = re.sub(r"(^\s*|[{,]\s*)" + re.escape(self.old) + r"(\s*=(?!=))",
                          lambda m: m.group(1) + self.new + m.group(2), body)
        return body

    def _xml(self, name: str):
        o = re.escape(self.old)
        pats = [r"(\b\w*faction\w*\s*=\s*[\"']\s*)(" + o + r")(?=\s*[\"'])", r"(<\w*faction\w*>\s*)(" + o + r")(?=\s*<)",
                r"(<faction\s+name\s*=\s*[\"']\s*)(" + o + r")(?=\s*[\"'])"]
        if name == "descr_faction_movies.xml":
            pats.append(r"(<name>\s*)(" + o + r")(?=\s*<)")
        pats = [re.compile(p, re.I) for p in pats]

        def do(body: str) -> str:
            for p in pats:
                body = p.sub(lambda m: m.group(1) + (self.new.title() if m.group(2)[:1].isupper() else self.new), body)
            return body
        return do

    def _regions(self, rel: str, doc: TextDoc) -> int:
        from ..formats.regions import parse_regions
        n = 0
        for r in parse_regions(doc.text):
            if r.creator.lower() != self.old:
                continue
            at, seen = r.line, 0                     # r.line is the name's own line, counted from 1
            while seen < 2:
                s = doc.lines[at].partition(";")[0].strip()
                seen += bool(s) and not s.lower().startswith("legion:")
                at += 1
            body, sep, comment = doc.lines[at - 1].partition(";")
            doc.set(at - 1, self.any.sub(self.new, body) + sep + comment)
            n += 1
        for i, raw in enumerate(doc.lines):
            self._look(rel, i, raw.partition(";")[0])
        return n

    # -- text keys and file names ---------------------------------------------------------------
    def _mine(self, part: str) -> Optional[str]:
        """part with the name in it changed, when the name there is this faction's and not a longer one's."""
        low = part.lower()
        for f in self.longer:
            if re.search(r"(?<![a-z0-9])" + re.escape(f) + r"(?![a-z0-9])", low):
                return None
        rx = re.compile(r"(?<![A-Za-z0-9])" + re.escape(self.old) + r"(?![A-Za-z0-9])", re.I)
        return rx.sub(self._put, part, count=1) if rx.search(part) else None

    def _strings(self, doc: TextDoc, name: str) -> int:
        up, n = re.escape(self.old.upper()), 0
        pats = [rf"(?i:EMT_{up}_\w+)", rf"(?i:{up}_(?:STRENGTH|WEAKNESS|UNIT))"]
        pats += [rf"(?i:{re.escape(c)}_{up}_\w+)" for c in self.campaigns]
        if name == "expanded.txt":                  # elsewhere {MILAN} can be a town or a person
            pats.append(up)
        keys = re.compile("|".join(pats))
        have = {m.group(1).strip().upper() for m in (re.match(r"\s*\{([^}]*)\}", x) for x in doc.lines) if m}
        for i, raw in enumerate(list(doc.lines)):
            m = re.match(r"(\s*\{)([^}]*)(\}.*)$", raw, re.S)
            if m and keys.fullmatch(m.group(2).strip()):
                key = self._mine(m.group(2))
                if key and key.strip().upper() not in have:
                    doc.set(i, m.group(1) + key + m.group(3))
                    n += 1
        return n

    def file_name(self, rel: str) -> Optional[str]:
        """The path (under data) of a picture of this faction under its new name."""
        low = rel.lower()
        for p in PLACES:
            here = p.format(f=self.old)
            if low.startswith(here):
                return p.format(f=self.new) + rel[len(here):]
        for p in PICTURES:
            m = re.fullmatch(p.replace("{f}", "(" + re.escape(self.old) + ")") + r"\.(?:tga|dds|tga\.dds)", low)
            if m:
                a, b = m.span(1)
                return rel[:a] + (self.new.upper() if rel[a:b].isupper() else self.new) + rel[b:]
        return None

    def modeldb(self, data: bytes) -> Tuple[bytes, int]:
        """battle_models.modeldb writes each word as its length and itself."""
        n, new = self.old.encode(), self.new.encode()
        return re.subn(rb"(?<!\S)%d %s(?=\s)" % (len(n), re.escape(n)), b"%d %s" % (len(new), new), data, flags=re.I)


def text_files(root: Path) -> List[Path]:
    """The mod's own data and script files that can name a faction."""
    out = []
    for top in ("data", "script", "scripts"):
        for p in (root / top).rglob("*") if (root / top).is_dir() else ():
            if p.suffix.lower() in ENDS and not SKIP & {x.lower() for x in p.relative_to(root).parts[:-1]} and p.is_file():
                out.append(p)
    return sorted(out)


def has_word(data: bytes, name: str) -> bool:
    low = data.lower()
    return name.encode() in low or name.encode("utf-16-le") in low
