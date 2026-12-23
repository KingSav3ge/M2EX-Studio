"""Several campaigns in one mod: list, copy, rename, and what the menu says of them.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX; no code, text or layout of RMCE is used.

Both engines start data/world/maps/campaign/<default campaign> from the main button, and list the folders under
data/world/maps/campaign/custom in the menu's list of custom campaigns; a folder directly under campaign that isn't
the default one is in no menu. A campaign without a map of its own uses maps/base, and one without its own region
names file uses the default campaign's. The list shows {<FOLDER>_TITLE} of campaign_descriptions.txt; the faction
texts are {<CAMPAIGN>_<FACTION>_TITLE} and _DESCR, where CAMPAIGN is the word after "campaign" in descr_strat.txt.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from ..formats.text import TextDoc
from ..mod import ModError
from .effects import spans

ROOT = "world/maps/campaign"
STRINGS = "campaign_descriptions.txt"
NAMES = "_regions_and_settlement_names.txt"
MADE = (".rwm", "unlocked.txt")                      # the engine makes these
NO_SCRIPT = b"script\r\n\r\nend_script\r\n"


def leaf(campaign: str) -> str:
    return campaign.replace("\\", "/").rsplit("/", 1)[-1]


def menu(campaign: str) -> str:
    c = campaign.lower()
    return "main" if c == "imperial_campaign" else "custom campaigns" if c.startswith("custom/") else "none"


def files_of(m, campaign: str) -> Dict[str, bytes]:
    """{path inside the campaign's folder: bytes} as the game sees it: the mod's files over its base's."""
    out: Dict[str, Tuple[str, Path]] = {}
    pre = f"data/{ROOT}/{campaign.lower()}/"
    for n in m.pack_names():
        if n.startswith(pre):
            p = m._from_pack(n[len("data/"):])
            if p:
                out[n[len(pre):]] = (n[len(pre):], p)
    for d in reversed(m.data_dirs):
        base = d / ROOT / campaign
        if base.is_dir():
            for p in base.rglob("*"):
                if p.is_file():
                    rel = p.relative_to(base).as_posix()
                    out[rel.lower()] = (rel, p)
    return {rel: p.read_bytes() for low, (rel, p) in sorted(out.items()) if not low.endswith(MADE)}


def token_line(d: TextDoc) -> Tuple[int, str]:
    """(line, word) of descr_strat.txt's "campaign <word>"."""
    for i, line in enumerate(d.lines):
        s = line.lstrip("\ufeff \t")
        if s and not s.startswith(";"):
            w = s.split(";")[0].split()
            if w[0].lower() == "campaign" and len(w) > 1:
                return i, w[1]
            break
    raise ModError("descr_strat.txt doesn't start with a campaign line")


def with_token(data: bytes, new: str) -> Tuple[bytes, str]:
    d = TextDoc.decode(data)
    i, old = token_line(d)
    d.lines[i] = re.sub(r"(campaign\s+)" + re.escape(old), lambda k: k.group(1) + new, d.lines[i], count=1, flags=re.I)
    return d.encode(), old


def strings(m) -> Tuple[List[Tuple[str, TextDoc]], bool]:
    """([(its place in the mod, the file)], whether the mod has its own)"""
    own = [q for q in (m.find(f"text/{STRINGS}", own=True), m.find(f"text/english/{STRINGS}", own=True)) if q]
    if own:
        return [(m.rel(q), TextDoc.read(q)) for q in own], True
    q = m.text_file(STRINGS)
    if q:
        return [(m.data_rel(q), TextDoc.read(q))], False
    return [(f"data/text/{STRINGS}", TextDoc.new([], utf16=True))], True


def value(d: TextDoc, at: Dict[str, Tuple[int, int]], key: str) -> Optional[str]:
    if key.lower() not in at:
        return None
    a, b = at[key.lower()]
    return "\n".join(x.strip() for x in "\n".join(d.lines[a:b]).split("}", 1)[1].split("\n")).strip()


def put(d: TextDoc, texts: Dict[str, str]) -> List[str]:
    """Set texts by key; returns the keys that changed. A line break is written as the files do, \\n."""
    at, done, new = spans(d), [], []
    jobs = []
    for key, text in texts.items():
        text = "\\n".join(text.replace("\r\n", "\n").split("\n"))
        if key.lower() in at:
            if value(d, at, key) != text:
                a, b = at[key.lower()]
                jobs.append((a, b, d.lines[a].split("}", 1)[0] + "}" + text))
                done.append(key)
        else:
            new.append(f"{{{key}}}{text}")
            done.append(key)
    for a, b, line in sorted(jobs, reverse=True):
        d.replace_span(a, b, [line])
    if new:
        d.append(new)
    return done


def faction_keys(token: str, factions: List[str]) -> Dict[str, str]:
    """{key: its part after the campaign's name}"""
    return {f"{token}_{f}_{x}".upper(): f"_{f}_{x}".upper() for f in factions for x in ("TITLE", "DESCR")}


def show(m, campaign: str, factions: List[str]) -> dict:
    from ..formats.text import read_text
    p = m.campaign_file(campaign, "descr_strat.txt")
    token = token_line(TextDoc.read(p))[1]
    rel, d = strings(m)[0][0]
    at = spans(d)
    about = m.find(f"{ROOT}/{campaign}/description.txt")
    maps = [d2 for d2 in m.data_dirs if (d2 / ROOT / campaign / "map_regions.tga").is_file()]
    have = [f for f in factions if f"{token}_{f}_title".lower() in at]
    return {"campaign": campaign, "name_in_strat": token, "menu": menu(campaign),
            "title": value(d, at, f"{leaf(campaign)}_TITLE"),
            "description": read_text(about).strip() if about else None,
            "own_map": bool(maps), "faction_texts": len(have), "texts_file": rel}


def new_name(m, name: str, old: str = "") -> str:
    """The folder of a new campaign: custom/<name>, checked."""
    name = name.strip().replace("\\", "/")
    name = name[7:] if name.lower().startswith("custom/") else name
    if not re.fullmatch(r"[A-Za-z0-9_]{3,40}", name):
        raise ValueError("a campaign's name is 3 to 40 letters, digits and _; what players read is its title")
    for c in m.campaigns():
        if leaf(c).lower() == name.lower() and c.lower() != old.lower():
            raise ValueError(f"the mod already has a campaign {c}")
    return f"custom/{name}"


def copy(m, source: str, name: str, title: str, description: Optional[str], script: bool, factions: List[str],
         move: bool = False):
    """({path: bytes or None}, what was done, whether the text file is the mod's own)"""
    new = new_name(m, name, source if move else "")
    src = files_of(m, source)
    strat = next((k for k in src if k.lower() == "descr_strat.txt"), None)
    if strat is None:
        raise ModError(f"campaign {source!r} has no descr_strat.txt")
    src[strat], token = with_token(src[strat], leaf(new))
    if not script:
        for k in list(src):
            if k.lower() == "campaign_script.txt":
                src[k] = NO_SCRIPT
    if description is not None:
        k = next((k for k in src if k.lower() == "description.txt"), "description.txt")
        src[k] = (description.strip() + "\r\n").encode("utf-8")
    files: Dict[str, Optional[bytes]] = {}
    if move:
        base = m.data_dirs[0] / ROOT / source
        files.update({m.rel(p): None for p in base.rglob("*") if p.is_file()})
    files.update({f"data/{ROOT}/{new}/{k}": v for k, v in src.items()})
    said = [f"data/{ROOT}/{new}: {len(src)} files from {source}", f"descr_strat.txt: campaign {token} is now {leaf(new)}"]
    if not script:
        said.append("campaign_script.txt: an empty script")
    # its own region names, when the source has them; the default campaign's serve every other
    if leaf(source).lower() != "imperial_campaign":
        for folder in ("text", "text/english"):
            q = m.find(f"{folder}/{leaf(source)}{NAMES}", own=True)
            if q:
                files[f"data/{folder}/{leaf(new)}{NAMES}"] = q.read_bytes()
                said.append(f"{leaf(new)}{NAMES}: copied")
                if move:
                    files[m.rel(q)] = None
    docs, own = strings(m)
    for rel, d in docs:
        at = spans(d)
        texts = {leaf(new).upper() + tail: got for key, tail in faction_keys(token, factions).items()
                 for got in [value(d, at, key)] if got is not None}
        was = value(d, at, f"{leaf(source)}_TITLE")
        texts[f"{leaf(new).upper()}_TITLE"] = title or was or leaf(new).replace("_", " ")
        if move:
            gone = [at[k.lower()] for k in [*faction_keys(token, factions), f"{leaf(source)}_TITLE"] if k.lower() in at]
            for a, b in sorted(set(gone), reverse=True):
                d.delete(a, b)
        done = put(d, texts)
        files[rel] = d.encode()
        said.append(f"{rel}: {len(done)} texts")
    return new, files, said, own


def users(m, campaign: str) -> List[str]:
    """Scripts and settings that name a campaign, for the person to look at."""
    word = re.compile(r"\b" + re.escape(leaf(campaign)) + r"\b", re.I)
    out = []
    for p in sorted(m.root.rglob("*")):
        if p.suffix.lower() in (".nut", ".lua", ".cfg", ".bat") and ".twex" not in p.parts and p.is_file():
            for n, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if word.search(line):
                    out.append(f"{m.rel(p)}:{n}: {line.strip()[:120]}")
    return out[:200]
