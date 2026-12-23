"""The M2EX Script Templates, shipped with TWIT: list them, read one, and add them
to a game or mod folder with the modules they need.

The templates are KingSav3ge / Ian Cameron's (https://github.com/KingSav3ge/M2EX-Script-Templates,
MIT licence), copied unchanged into src/twit/script/templates (SOURCE.txt has the commit). This
module is written for TWIT: it reads each template's header (what it does, SETTINGS, NEEDS) and
works out which other templates it needs from the root names they define (``::dlvaInc <-`` in
01_event_engine.nut, and so on).

There are two sets, each written for its own engine: ``script/m2ex`` (M2EX, Medieval II) and
``script/rex`` (REX, Rome). ``script/modules/00_compat.nut`` is a loader: the game loads every
``<game>/script/modules/*.nut`` under every mod, and the loader asks ``::scripting.port()`` which
game is running and requires every module of that game's set. So ``add`` writes the modules into
``FOLDER/script/<set>`` and the loader into ``FOLDER/script/modules``, where FOLDER is the game
folder. The loader's MOD setting keeps them to one mod. A template that uses the panel kit also
needs script/dlva/panel_kit.nut (the kit's shared code), script/ui/panel_kit_renderer.nut and the rest of
the DLVA UI framework the kit loads (script/dlva/*.nut, script/ui/dlva.nut, script/ui/dlva/*.nut); on M2EX it
may also need the change in docs/ui_main_patch.md,
which ``add`` names but does not make (it changes the game's own ui/main.nut).
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import re
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent / "templates"
SETS = {"m2ex": ROOT / "script" / "m2ex", "rex": ROOT / "script" / "rex"}
MODULES = SETS["m2ex"]
LOADER = "script/modules/00_compat.nut"
RENDERER = "script/ui/panel_kit_renderer.nut"
KIT_CORE = "script/dlva/panel_kit.nut"        # the panel kit's code, shared by both sets



def framework_files() -> List[str]:
    """The DLVA UI framework the panel kit loads, besides the kit core and the renderer: the gameplay side
    (script/dlva: registry, map layers, data models, battle reports, game_core, and the modules written once
    for both games in script/dlva/panels) and the daRg side (script/ui/dlva)."""
    out = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "script" / "dlva").rglob("*.nut"))
    out += [p.relative_to(ROOT).as_posix() for p in [ROOT / "script" / "ui" / "dlva.nut"] if p.is_file()]
    out += sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "script" / "ui" / "dlva").glob("*.nut"))
    return [f for f in out if f != KIT_CORE]


GAME_NAMES = {"m2ex": "M2EX (Medieval II)", "rex": "REX (Rome)"}
_DEF = re.compile(r"^[ \t]*(?:::|getroottable\(\)\.)([A-Za-z_]\w*)\s*<-", re.M)
_REF = re.compile(r"::([A-Za-z_]\w*)")
OPTIONAL_WORDS = ("optional", "when present", "if present")
# A module written once for both games is a stub in each set: require("dlva.game_core") and
# require("dlva.panels.NAME"), with the code, the header and the data in script/dlva/panels/NAME.nut.
_SHARED = re.compile(r'require\("dlva\.panels\.(\w+)"\)')


def _shared_file(stub: str) -> Optional[Path]:
    m = _SHARED.search(stub)
    f = ROOT / "script" / "dlva" / "panels" / f"{m.group(1)}.nut" if m else None
    return f if f is not None and f.is_file() else None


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


def _set(game: str) -> str:
    g = (game or "m2ex").strip().lower()
    if g not in SETS:
        raise TemplateError(f"no template set for {game!r}; m2ex or rex")
    return g


@lru_cache(maxsize=2)
def catalogue(game: str = "m2ex") -> Dict[str, dict]:
    g = _set(game)
    folder = SETS[g]
    if not folder.is_dir():
        raise TemplateError("the script templates aren't installed with this TWIT")
    files = {p.stem: p for p in sorted(folder.glob("*.nut"))}
    texts, shared = {}, {}
    for k, p in files.items():
        text = p.read_text(encoding="utf-8")
        sf = _shared_file(text)
        if sf is not None:                 # read the shared file's header and code as this module's
            shared[k] = sf.relative_to(ROOT).as_posix()
            text = sf.read_text(encoding="utf-8") + "\n" + text
        texts[k] = text
    providers = {}
    for name, text in texts.items():
        for d in _DEF.findall(text):
            providers.setdefault(d, name)
    # 00_panel_kit only sets the art and loads the shared kit (script/dlva/panel_kit.nut), which defines
    # ::dlvaUI: count what the core defines as 00_panel_kit's
    # ::dlvaUI, and the framework files the core loads define ::dlvaUIReg, ::dlvaMap, ::dlvaModel and
    # ::dlvaBattle: count all of them as 00_panel_kit's
    if "00_panel_kit" in texts:
        for rel in [KIT_CORE] + framework_files():
            f = ROOT / rel
            if f.is_file():
                for d in _DEF.findall(f.read_text(encoding="utf-8")):
                    providers.setdefault(d, "00_panel_kit")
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
        core = name in shared or 'require("dlva.game_core")' in text
        if core and "00_panel_kit" in texts and name != "00_panel_kit":
            needs.append("00_panel_kit")   # the shared file and dlva.game_core ship with the UI framework
        uses_ui = "dlvaUI" in code or name in shared
        out[name] = {
            "name": name, "game": g, "file": f"script/{g}/{name}.nut", "shared_file": shared.get(name),
            "about": h.get("about", ""), "settings": h.get("settings", ""), "needs_text": h.get("needs", ""),
            "needs": sorted(set(needs)), "optional": sorted(set(optional) - set(needs)),
            "provides": sorted({d for d, prov in providers.items() if prov == name and not d.startswith("dlva_")}),
            "panel_kit": uses_ui, "dry_run_first": "start_dry" in text or "dry_run" in text,
            "lines": text.count("\n") + 1,
        }
    return out


def listing(query: str = "", game: str = "m2ex") -> dict:
    g = _set(game)
    cat = catalogue(g)
    q = query.lower().strip()
    rows = [{k: v[k] for k in ("name", "about", "needs", "optional", "dry_run_first")}
            for v in cat.values() if not q or q in v["name"].lower() or q in v["about"].lower()]
    return {"templates": rows, "count": len(rows), "of": len(cat), "game": g, "set": GAME_NAMES[g],
            "by": "KingSav3ge / Ian Cameron (T!DEMARCH Studios), M2EX Script Templates, MIT licence",
            "read_next": ["twit script template NAME  (one template, with its settings and what it needs)",
                          "twit script template-add GAME_FOLDER NAME  (a dry run until --save)",
                          "--game rex for the REX (Rome) set"]}


def _resolve(name: str, game: str = "m2ex") -> str:
    cat = catalogue(_set(game))
    n = name.strip()
    n = n[:-4] if n.endswith(".nut") else n
    if n in cat:
        return n
    hits = [k for k in cat if n.lower() in k.lower()]
    if len(hits) == 1:
        return hits[0]
    other = "rex" if _set(game) == "m2ex" else "m2ex"
    elsewhere = n in catalogue(other)
    raise TemplateError(f"no template {name!r} in the {GAME_NAMES[_set(game)]} set" +
                        (f"; did you mean {', '.join(hits[:6])}?" if hits else
                         f"; it is only in the {GAME_NAMES[other]} set" if elsewhere else
                         "; twit script templates lists them"))


def show(name: str, source: bool = False, game: str = "m2ex") -> dict:
    g = _set(game)
    n = _resolve(name, g)
    info = dict(catalogue(g)[n])
    if source:
        info["source"] = (SETS[g] / f"{n}.nut").read_text(encoding="utf-8")
        if info.get("shared_file"):        # the stub only loads it: show the shared code too
            info["source"] += f"\n// ---- {info['shared_file']}\n" + (ROOT / info["shared_file"]).read_text(encoding="utf-8")
    return info


def closure(names: List[str], with_optional: bool = False, game: str = "m2ex") -> List[str]:
    g = _set(game)
    cat = catalogue(g)
    todo = [_resolve(x, g) for x in names]
    seen: List[str] = []
    while todo:
        n = todo.pop(0)
        if n in seen:
            continue
        seen.append(n)
        todo += cat[n]["needs"] + (cat[n]["optional"] if with_optional else [])
    return sorted(seen)


def files_for(names: List[str], with_optional: bool = False, game: str = "m2ex") -> Dict[str, bytes]:
    """Every file adding these templates writes: the modules, what they need, the loader, and the panel
    kit's renderer."""
    g = _set(game)
    mods = closure(names, with_optional, g)
    files = {f"script/{g}/{n}.nut": (SETS[g] / f"{n}.nut").read_bytes() for n in mods}
    files[LOADER] = (ROOT / LOADER).read_bytes()
    if "00_panel_kit" in mods:
        files[RENDERER] = (ROOT / RENDERER).read_bytes()
        files[KIT_CORE] = (ROOT / KIT_CORE).read_bytes()
        cat = catalogue(g)
        wanted = {cat[n]["shared_file"] for n in mods if cat[n].get("shared_file")}
        for rel in framework_files():
            # of the modules written once for both games, only the ones being added (and the bundle's art)
            if rel.startswith("script/dlva/panels/") and rel not in wanted and rel != "script/dlva/panels/art.nut":
                continue
            files[rel] = (ROOT / rel).read_bytes()
    return files


def notes_for(names: List[str], with_optional: bool = False, folder: Optional[Path] = None,
              game: str = "m2ex") -> List[str]:
    g = _set(game)
    mods = closure(names, with_optional, g)
    cat = catalogue(g)
    notes = [f"The modules go in script/{g}, the {GAME_NAMES[g]} set. The game loads only script/modules/*.nut, under "
             "every mod: there script/modules/00_compat.nut (the loader) asks the engine which game is running and "
             f"loads that game's set. Set MOD at the top of 00_compat.nut to your mod's folder name to keep them to "
             "your mod. Keep no other template in script/modules.",
             "Fill in each module's data table near its top with your own factions, regions and units, and rename "
             "the dlva_ prefix, its ::persistent names and console commands so two mods never share saved data.",
             f"Check them before you start the game: twit script lint FOLDER/script/{g}. A module that doesn't "
             f"compile shows as '[COMPAT] MOD FAILED [{g}.NAME]' in system.log.txt."]
    if g == "rex":
        notes.append("The REX set's example data rows are still the Medieval II ones: replace them with names from "
                     "your Rome campaign. Faith keys in the data are culture names (descr_cultures.txt) on Rome.")
    if "00_panel_kit" in mods:
        notes.append("The panel kit asks for the interface scene itself. On M2EX it may also need the small change "
                     "to the game's ui/main.nut in docs/ui_main_patch.md (twit script template ui_main_patch shows "
                     "it); TWIT doesn't make that change for you.")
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
