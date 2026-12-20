"""The M2EX Script Templates, shipped with TWEX: list them, read one, and add them
to a game or mod folder with the modules they need.

The templates are KingSav3ge / Ian Cameron's (https://github.com/KingSav3ge/M2EX-Script-Templates,
MIT licence), copied unchanged into src/twex/script/templates (SOURCE.txt has the commit). This
module is written for TWEX: it reads each template's header (what it does, SETTINGS, NEEDS) and
works out which other templates it needs from the root names they define (``::dlvaInc <-`` in
01_event_engine.nut, and so on).

Where they go: M2EX loads every ``<game>/script/modules/*.nut`` under every mod, in name order
(the templates' README and M2EX-NOTES.md). So ``add`` writes into ``FOLDER/script/modules``, where
FOLDER is the game folder, and says so; docs/load_modules_for_one_mod.md shows the check in
script/main.nut that keeps them to one mod. A template that uses the panel kit also needs
script/ui/panel_kit_renderer.nut and the small change in docs/ui_main_patch.md, which ``add``
names but does not make (it changes the game's own ui/main.nut).
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import re
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent / "templates"
MODULES = ROOT / "script" / "modules"
RENDERER = "script/ui/panel_kit_renderer.nut"
_DEF = re.compile(r"^[ \t]*(?:::|getroottable\(\)\.)([A-Za-z_]\w*)\s*<-", re.M)
_REF = re.compile(r"::([A-Za-z_]\w*)")
OPTIONAL_WORDS = ("optional", "when present", "if present")


class TemplateError(ValueError):
    pass


def _header(text: str) -> Dict[str, str]:
    """The comment block at the top: its sections (the first paragraph is what it does)."""
    lines = []
    for ln in text.splitlines():
        if not ln.startswith("//"):
            if lines:
                break
            continue
        lines.append(ln[2:].strip(" ="))
    sections, cur, buf = {}, "about", []
    body = lines[2:] if len(lines) > 2 else lines        # skip the rule and the file name
    for ln in body:
        head = ln.strip()
        if head in ("SETTINGS", "NEEDS") or re.fullmatch(r"[A-Z][A-Z ]{3,}", head or "x"):
            sections[cur] = " ".join(buf).strip()
            cur, buf = head.lower(), []
            continue
        if ln.startswith("By ") and cur == "about" and not buf:
            continue
        if not head and cur == "about" and buf:
            sections[cur] = " ".join(buf).strip()
            cur, buf = "more", []
            continue
        buf.append(head)
    sections[cur] = " ".join(buf).strip()
    return {k: re.sub(r"\s+", " ", v) for k, v in sections.items() if v}


@lru_cache(maxsize=1)
def catalogue() -> Dict[str, dict]:
    if not MODULES.is_dir():
        raise TemplateError("the script templates aren't installed with this TWEX")
    files = {p.stem: p for p in sorted(MODULES.glob("*.nut"))}
    texts = {k: p.read_text(encoding="utf-8") for k, p in files.items()}
    providers = {}
    for name, text in texts.items():
        for d in _DEF.findall(text):
            providers.setdefault(d, name)
    out = {}
    for name, text in texts.items():
        h = _header(text)
        needs, optional = [], []
        for seg in re.split(r",(?![^()]*\))", h.get("needs", "")):
            opt = any(w in seg.lower() for w in OPTIONAL_WORDS)
            for ref in _REF.findall(seg):
                prov = providers.get(ref)
                if prov and prov != name:
                    (optional if opt else needs).append(prov)
        code = "\n".join(x.split("//")[0] for x in text.splitlines())
        for ref in set(_REF.findall(code)):
            prov = providers.get(ref)
            if prov and prov != name and prov not in needs and prov not in optional:
                optional.append(prov)
        uses_ui = "dlvaUI" in code
        out[name] = {
            "name": name, "file": f"script/modules/{name}.nut",
            "about": h.get("about", ""), "settings": h.get("settings", ""), "needs_text": h.get("needs", ""),
            "needs": sorted(set(needs)), "optional": sorted(set(optional) - set(needs)),
            "provides": sorted(d for d in _DEF.findall(text) if not d.startswith("dlva_")),
            "panel_kit": uses_ui, "dry_run_first": "start_dry" in text or "dry_run" in text,
            "lines": text.count("\n") + 1,
        }
    return out


def listing(query: str = "") -> dict:
    cat = catalogue()
    q = query.lower().strip()
    rows = [{k: v[k] for k in ("name", "about", "needs", "optional", "dry_run_first")}
            for v in cat.values() if not q or q in v["name"].lower() or q in v["about"].lower()]
    return {"templates": rows, "count": len(rows), "of": len(cat),
            "by": "KingSav3ge / Ian Cameron (T!DEMARCH Studios), M2EX Script Templates, MIT licence",
            "read_next": ["twex script template NAME  (one template, with its settings and what it needs)",
                          "twex script template-add GAME_FOLDER NAME  (a dry run until --save)"]}


def _resolve(name: str) -> str:
    cat = catalogue()
    n = name.strip()
    n = n[:-4] if n.endswith(".nut") else n
    if n in cat:
        return n
    hits = [k for k in cat if n.lower() in k.lower()]
    if len(hits) == 1:
        return hits[0]
    raise TemplateError(f"no template {name!r}" + (f"; did you mean {', '.join(hits[:6])}?" if hits else
                                                   "; twex script templates lists them"))


def show(name: str, source: bool = False) -> dict:
    n = _resolve(name)
    info = dict(catalogue()[n])
    if source:
        info["source"] = (MODULES / f"{n}.nut").read_text(encoding="utf-8")
    return info


def closure(names: List[str], with_optional: bool = False) -> List[str]:
    cat = catalogue()
    todo = [_resolve(x) for x in names]
    seen: List[str] = []
    while todo:
        n = todo.pop(0)
        if n in seen:
            continue
        seen.append(n)
        todo += cat[n]["needs"] + (cat[n]["optional"] if with_optional else [])
    return sorted(seen)


def files_for(names: List[str], with_optional: bool = False) -> Dict[str, bytes]:
    """Every file adding these templates writes: the modules, what they need, and the panel kit's renderer."""
    mods = closure(names, with_optional)
    files = {f"script/modules/{n}.nut": (MODULES / f"{n}.nut").read_bytes() for n in mods}
    if "00_panel_kit" in mods:
        files[RENDERER] = (ROOT / RENDERER).read_bytes()
    return files


def notes_for(names: List[str], with_optional: bool = False, folder: Optional[Path] = None) -> List[str]:
    mods = closure(names, with_optional)
    cat = catalogue()
    notes = ["M2EX loads every script/modules/*.nut in the game folder under every mod, in name order. Give the "
             "modules your own prefix and add the check in docs/load_modules_for_one_mod.md (twex script template "
             "load_modules) to keep them to your mod.",
             "Fill in each module's data table near its top with your own factions, regions and units, and rename "
             "the dlva_ prefix, its ::persistent names and console commands so two mods never share saved data.",
             "Check them before you start the game: twex script lint FOLDER/script/modules. A module that doesn't "
             "compile shows as 'script: MOD FAILED [modules.NAME]' in system.log.txt."]
    if "00_panel_kit" in mods:
        notes.append("The panel kit also needs the small change to the game's ui/main.nut in docs/ui_main_patch.md "
                     "(twex script template ui_main_patch shows it); TWEX doesn't make that change for you.")
    dry = [n for n in mods if cat[n]["dry_run_first"]]
    if dry:
        notes.append("These start in dry run (they only log what they would do until you switch them on): "
                     + ", ".join(dry) + ".")
    missing = sorted({o for n in mods for o in cat[n]["optional"]} - set(mods))
    if missing:
        notes.append("Optional, not added (add them by name or with --with-optional): " + ", ".join(missing) + ".")
    if folder is not None and (Path(folder) / "data").is_dir() and not any(Path(folder).glob("*.exe")) \
            and Path(folder).parent.name.lower() == "mods":
        notes.append(f"{folder} looks like a mod folder. The stock script/main.nut loads modules from the game "
                     "folder's script/modules; a mod's own script folder is read only by a plugin manifest "
                     "(script/manifest.nut).")
    return notes


DOCS = {
    "load_modules": "docs/load_modules_for_one_mod.md", "ui_main_patch": "docs/ui_main_patch.md",
    "edct_patterns": "docs/edct-edan-edb-patterns.md", "holy_war_traits": "docs/holy-war-traits.txt",
    "campaign_script_patterns": "campaign_script/campaign_script_patterns.txt",
    "notes": "M2EX-NOTES.md", "guide": "M2EX Squirrel scripting guide.md",
    "descr_ex": "data/descr_ex.template.txt", "descr_caps_ex": "data/descr_caps_ex.template.txt",
    "credits": "CREDITS.md",
}


def doc(name: str) -> dict:
    rel = DOCS.get(name)
    if not rel:
        raise TemplateError(f"no document {name!r}; one of {', '.join(sorted(DOCS))}")
    return {"name": name, "file": rel, "text": (ROOT / rel).read_text(encoding="utf-8")}
