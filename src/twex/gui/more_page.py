"""Four pages of the window for what 1.1.0 added, built from one table of
forms: Sounds, textures and text; Battles and release; Settings,
crashes and engine tools; Saves. Each form is a box with its fields and a button;
results go to the main window's results pane, and anything that writes is a
preview the window's Save button writes (with a backup).

Written for this project.
"""
from __future__ import annotations

import json
from typing import Callable, Dict, List, Tuple

from PySide6.QtWidgets import QCheckBox, QComboBox, QFormLayout, QLineEdit, QTabWidget, QWidget

from .. import actions
from .battlemap_page import BattleMapPages
from .saves_page import SavePages

# kind: dir, file, save, text, choice:a|b|c, check, json, int
F = Tuple[str, str, str, str]          # (key, label, kind, default)


def _opt(d: dict, k: str, default=None):
    v = d.get(k)
    return default if v in ("", None) else v


def _numbers(v: dict, keys) -> dict:
    out = {}
    for k in keys:
        if v.get(k):
            try:
                out[k] = float(v[k].replace(",", "."))
            except ValueError:
                raise ValueError(f"{v[k]} isn't a number") from None
    return out


def _trim(v: dict) -> dict:
    return {"path": v["path"], "out": _opt(v, "out"), **_numbers(v, ("start", "end", "fade_in", "fade_out"))}


def _change(v: dict) -> dict:
    n = _numbers(v, ("width", "height", "scale", "near", "hue", "saturation", "brightness", "contrast"))
    n.update({k: int(n[k]) for k in ("width", "height") if k in n})
    return {"path": v["path"], "out": _opt(v, "out"), "to": "" if v["to"] == "same kind" else v["to"], "fit": v["fit"], "tint": v["tint"],
            "swap": v["swap"], "match": v["match"], **n}


def _both(fn, kw: dict):
    return lambda: fn(**kw), lambda: fn(do_save=True, **kw)


# (method, page, tab, title, note, fields, uses_mod, function(values, mod args) -> fn or (fn, save fn))
FORMS: List[tuple] = [
    # -- sounds ---------------------------------------------------------------------------------------------
    ("do_sound_overview", 0, "Sounds", "Overview", "Which route the game takes for sound events (events.dat or "
     "descr_sounds.txt), the files and packs it reads, and how many samples are nowhere. Give the game folder as "
     "Base data to look in the game's own packs.", [], True,
     lambda v, a: lambda: actions.sound_overview(a["mod"], a["base_data"], a["game"])),
    ("do_sound_events", 0, "Sounds", "Events", "Sound events whose name or sample contains the text.",
     [("query", "Name contains", "text", "")], True,
     lambda v, a: lambda: actions.sound_events(a["mod"], v["query"], a["base_data"], a["game"])),
    ("do_sound_event", 0, "Sounds", "One event", "Every sample of one event and where each comes from.",
     [("name", "Event", "text", "")], True,
     lambda v, a: lambda: actions.sound_event(a["mod"], v["name"], a["base_data"], a["game"])),
    ("do_sound_find", 0, "Sounds", "Who plays a sample", "Which events play a sample (any part of its path).",
     [("sample", "Sample", "text", "")], True,
     lambda v, a: lambda: actions.sound_find(a["mod"], v["sample"], a["base_data"], a["game"])),
    ("do_sound_voicelines", 0, "Sounds", "Campaign voice lines", "unit_campaign_voicelines.txt and the voice sets the "
     "mod's scripts define.", [], True,
     lambda v, a: lambda: actions.sound_voicelines(a["mod"], a["base_data"], a["game"])),
    ("do_sound_pack_list", 0, "Sounds", "Look in a pack", "A sample pack (Music.idx, SFX.idx, Voice.idx) or a folder "
     "of them.", [("path", "Pack or folder", "file", ""), ("match", "Paths containing", "text", "")], False,
     lambda v, a: lambda: actions.sound_pack_list(v["path"], v["match"])),
    ("do_sound_unpack", 0, "Sounds", "Unpack a pack", "Samples out of a pack into a folder, each at its path.",
     [("path", "Pack", "file", ""), ("dest", "Into folder", "dir", ""), ("match", "Paths containing", "text", "")],
     False, lambda v, a: (lambda: actions.sound_pack_extract(v["path"], v["dest"], v["match"]),
                          lambda: actions.sound_pack_extract(v["path"], v["dest"], v["match"], do_save=True))),
    ("do_sound_pack_build", 0, "Sounds", "Build the mod's pack", "The mod's own Music, SFX or Voice pack from the loose "
     "samples under data/sounds/<pack>.", [("pack", "Pack", "choice:Music|SFX|Voice", "SFX")], True,
     lambda v, a: (lambda: actions.sound_pack_build(a["mod"], v["pack"], None, a["base_data"], a["game"]),
                   lambda: actions.sound_pack_build(a["mod"], v["pack"], None, a["base_data"], a["game"],
                                                    do_save=True))),
    ("do_sound_trim", 0, "Sounds", "Cut a sound", "Keeps what lies between two times of a .wav or .mp3; an mp3 isn't encoded again. "
     "Without times it says how long the sound is. Fades are for plain .wav files.",
     [("path", "Sound", "file", ""), ("start", "From second", "text", ""), ("end", "To second (below 0: from the end)", "text", ""),
      ("fade_in", "Fade in, seconds", "text", ""), ("fade_out", "Fade out, seconds", "text", ""),
      ("out", "Save as (optional, else in its place)", "save", "")], False, lambda v, a: _both(actions.sound_trim, _trim(v))),
    # -- textures -------------------------------------------------------------------------------------------
    ("do_texture_info", 0, "Textures", "Look at a texture", "A .texture's header and picture, or a .dds or .tga.",
     [("path", "File", "file", "")], False, lambda v, a: lambda: actions.texture_info(v["path"])),
    ("do_texture_to_texture", 0, "Textures", ".dds to .texture", "One file or a folder; x.dds and x.tga.dds become "
     "x.texture beside them.", [("path", "File or folder", "file", ""), ("out", "Into folder (optional)", "dir", "")],
     False, lambda v, a: (lambda: actions.texture_to_texture(v["path"], _opt(v, "out")),
                          lambda: actions.texture_to_texture(v["path"], _opt(v, "out"), do_save=True))),
    ("do_texture_to_dds", 0, "Textures", ".texture to .dds", "The picture inside each .texture.",
     [("path", "File or folder", "file", ""), ("out", "Into folder (optional)", "dir", "")], False,
     lambda v, a: (lambda: actions.texture_to_dds(v["path"], _opt(v, "out")),
                   lambda: actions.texture_to_dds(v["path"], _opt(v, "out"), do_save=True))),
    ("do_texture_change", 0, "Textures", "Resize, recolour or convert", "One picture or a folder of them: .texture, .dds, .tga, .png, "
     ".jpg. Fill in only what should change. Pictures are changed in place, with a backup, unless you give another folder.",
     [("path", "Picture or folder", "file", ""), ("out", "Into folder (optional)", "dir", ""),
      ("to", "Make it a", "choice:same kind|texture|dds|tga|png|jpg", ""), ("width", "Width", "text", ""), ("height", "Height", "text", ""),
      ("scale", "Or times (0.5 is half)", "text", ""), ("fit", "If the shape changes", "choice:stretch|crop|pad", ""),
      ("tint", "All in one colour, such as #8A2B1C", "text", ""), ("swap", "One colour for another, #from #to", "text", ""),
      ("near", "How near counts (40)", "text", ""), ("hue", "Turn the colours, degrees", "text", ""),
      ("saturation", "Colour strength (1)", "text", ""), ("brightness", "Brightness (1)", "text", ""),
      ("contrast", "Contrast (1)", "text", ""), ("match", "Only names with", "text", "")], False,
     lambda v, a: _both(actions.texture_change, _change(v))),
    ("do_texture_scan", 0, "Textures", "Scan a folder", "Every .texture and .dds under a folder, with what the engine "
     "has to work around.", [("path", "Folder", "dir", "")], False, lambda v, a: lambda: actions.texture_scan(v["path"])),
    # -- languages ------------------------------------------------------------------------------------------
    ("do_lang_overview", 0, "Languages", "Overview", "The languages the mod ships and how much of English each has.",
     [], True, lambda v, a: lambda: actions.lang_overview(a["mod"], a["base_data"])),
    ("do_lang_compare", 0, "Languages", "Compare with English", "Keys missing (they show in English), extra, empty, "
     "duplicated, and placeholders that differ.", [("language", "Language", "text", "french"),
                                                    ("file", "One file (optional)", "text", "")], True,
     lambda v, a: lambda: actions.lang_compare(a["mod"], v["language"], v["file"], a["base_data"])),
    ("do_lang_export", 0, "Languages", "Sheet for translators", "A CSV with file, key, English and the translation.",
     [("language", "Language", "text", "french"), ("out", "Save as", "save", ""), ("only_missing", "Only missing",
                                                                                     "check", "")], True,
     lambda v, a: (lambda: actions.lang_export(a["mod"], v["language"], v["out"], bool(v["only_missing"]),
                                               a["base_data"]),
                   lambda: actions.lang_export(a["mod"], v["language"], v["out"], bool(v["only_missing"]),
                                               a["base_data"], do_save=True))),
    ("do_lang_import", 0, "Languages", "Read a filled-in sheet", "Into data/text/<language>/, line by line.",
     [("language", "Language", "text", "french"), ("sheet", "Sheet", "file", "")], True,
     lambda v, a: (lambda: actions.lang_import(a["mod"], v["language"], v["sheet"], a["base_data"]),
                   lambda: actions.lang_import(a["mod"], v["language"], v["sheet"], a["base_data"], do_save=True))),
    # -- battles --------------------------------------------------------------------------------------------
    ("do_battles_list", 1, "Battles", "Historical and custom battles", "Every descr_battle.txt with its factions.",
     [], True, lambda v, a: lambda: actions.battles_list(a["mod"], a["base_data"])),
    ("do_battles_categories", 1, "Battles", "Custom and multiplayer categories", "descr_custom_battle_categories.txt "
     "as the engine reads it; every multiplayer player needs the same file.", [], True,
     lambda v, a: lambda: actions.battles_categories(a["mod"], a["base_data"])),
    ("do_battles_categories_edit", 1, "Battles", "Change the categories", "Operations as JSON, for example "
     "[{\"op\": \"add_category\", \"name\": \"no_guns\", \"label\": \"CB_NO_GUNS\", \"units\": [\"Hand Gunners\"], "
     "\"inverse\": true}].", [("ops", "Operations", "json", "[]")], True,
     lambda v, a: (lambda: actions.battles_categories_edit(a["mod"], json.loads(v["ops"]), a["base_data"]),
                   lambda: actions.battles_categories_edit(a["mod"], json.loads(v["ops"]), a["base_data"],
                                                           do_save=True))),
    # -- saves ----------------------------------------------------------------------------------------------
    ("do_saves_info", 3, "Header and list", "One save", "Its header, which TWEX reads itself: mod, campaign, fully written, loads in this engine build.",
     [("path", "Save", "file", "")], False, lambda v, a: lambda: actions.saves_info(v["path"])),
    ("do_saves_list", 3, "Header and list", "A saves folder", "Every save, by mod and campaign, newest first.",
     [("folder", "Folder", "dir", ""), ("mod", "Only this mod", "text", "")], False,
     lambda v, a: lambda: actions.saves_list(v["folder"], v["mod"])),
    # -- release --------------------------------------------------------------------------------------------
    ("do_release_diff", 1, "Release", "What changed", "Two versions of the mod: what changed, and whether it needs a "
     "new campaign or a saved game picks it up.", [("old", "Old version", "dir", ""), ("new", "New version", "dir", "")],
     False, lambda v, a: lambda: actions.release_diff(v["old"], v["new"])),
    ("do_release_hotfix", 1, "Release", "Hotfix zip", "Only what changed, with DELETE.txt and a README that says "
     "whether saves carry on.", [("old", "Old version", "dir", ""), ("new", "New version", "dir", ""),
                                 ("out", "Save zip as", "save", ""),
                                 ("only", "Only", "choice:|save_ok|new_campaign", "")], False,
     lambda v, a: (lambda: actions.release_hotfix(v["old"], v["new"], v["out"], v["only"]),
                   lambda: actions.release_hotfix(v["old"], v["new"], v["out"], v["only"], do_save=True))),
    ("do_release_package", 1, "Release", "Release zip", "The whole mod, development files left out, with a manifest.",
     [("out", "Save zip as", "save", "")], True,
     lambda v, a: (lambda: actions.release_package(a["mod"], v["out"]),
                   lambda: actions.release_package(a["mod"], v["out"], do_save=True))),
    ("do_release_manifest", 1, "Release", "Manifest", "Every release file with its size and SHA-256.", [], True,
     lambda v, a: (lambda: actions.release_manifest(a["mod"]),
                   lambda: actions.release_manifest(a["mod"], do_save=True))),
    ("do_release_verify", 1, "Release", "Check an install", "An installed mod against its manifest.", [], True,
     lambda v, a: lambda: actions.release_verify(a["mod"])),
    # -- settings -------------------------------------------------------------------------------------------
    ("do_cfg_read", 2, "Game settings", "Read the .cfg", "The mod's .cfg (or one you pick) and what the engine does "
     "with each line.", [("path", "A .cfg (optional)", "file", "")], True,
     lambda v, a: lambda: actions.cfg_read(_opt(v, "path") or a["mod"], a["game"])),
    ("do_cfg_options", 2, "Game settings", "Every setting", "The settings the engine has.",
     [("query", "Name contains", "text", "")], False, lambda v, a: lambda: actions.cfg_options(v["query"], a.get("game"))),
    ("do_cfg_set", 2, "Game settings", "Change settings", "JSON, for example {\"video.windowed\": true}; null removes.",
     [("path", "A .cfg (optional)", "file", ""), ("values", "Settings", "json", "{}")], True,
     lambda v, a: (lambda: actions.cfg_set(_opt(v, "path") or a["mod"], json.loads(v["values"]), a["game"]),
                   lambda: actions.cfg_set(_opt(v, "path") or a["mod"], json.loads(v["values"]), a["game"],
                                           do_save=True))),
    ("do_cfg_presets", 2, "Game settings", "Logging set-ups", "The ready-made logging set-ups.", [], False,
     lambda v, a: lambda: actions.cfg_presets()),
    ("do_cfg_preset", 2, "Game settings", "Switch on a logging set-up", "scripts, sounds, data, campaign_ai, "
     "battle_ai, animation; quiet puts it back.",
     [("preset", "Set-up", "choice:scripts|sounds|data|campaign_ai|battle_ai|animation|quiet", "scripts")], True,
     lambda v, a: (lambda: actions.cfg_preset(a["mod"], v["preset"], a["game"]),
                   lambda: actions.cfg_preset(a["mod"], v["preset"], a["game"], do_save=True))),
    ("do_cfg_new", 2, "Game settings", "A .cfg for the mod", "[features] mod and errors-only logging.", [], True,
     lambda v, a: (lambda: actions.cfg_new(a["mod"], a["game"]),
                   lambda: actions.cfg_new(a["mod"], a["game"], do_save=True))),
    ("do_cfg_catalogue", 2, "Game settings", "Read settings from an engine", "From an engine checkout, so checks "
     "follow your build.", [("engine", "Engine checkout", "dir", "")], False,
     lambda v, a: (lambda: actions.cfg_catalogue(v["engine"]), lambda: actions.cfg_catalogue(v["engine"], True))),
    # -- TWEX's own runs ------------------------------------------------------------------------------------
    ("do_stats", 2, "TWEX's runs", "Successes, failures and issues", "How TWEX's own runs went (from this window, the "
     "command line and AI assistants), the last failures, and each checked mod's open, new and solved issues. The log "
     "stays on this computer.", [("days", "Days back (0: all)", "int", "30"),
                                 ("only_mod", "Only the mod at the top", "check", "")], False,
     lambda v, a: lambda: actions.stats(int(v["days"] or 30), a.get("mod") if v["only_mod"] else None)),
    # -- crash dumps ----------------------------------------------------------------------------------------
    ("do_crash_dump", 2, "Crash dumps", "Read a crash dump", "The exception and the module it happened in. Leave it "
     "empty to read the newest dump of the mod's game.", [("path", "A .dmp (optional)", "file", "")], False,
     lambda v, a: lambda: actions.crash_dump(_opt(v, "path"), None if _opt(v, "path") else a.get("mod"))),
    # -- engine files and tools -----------------------------------------------------------------------------
    ("do_files_catalogue", 2, "Engine files", "Every file the engine reads", "By game, with what TWEX does with each.",
     [("query", "Name contains", "text", "")], False,
     lambda v, a: lambda: actions.files_catalogue(a.get("game") or "", v["query"])),
    ("do_files_mod", 2, "Engine files", "The mod's files", "Files it overrides, and files the engine never reads.",
     [], True, lambda v, a: lambda: actions.files_mod(a["mod"], a["base_data"], a["game"])),
    ("do_files_refs", 2, "Engine files", "Paths that aren't there", "Paths the mod's files name (.world, .cas, "
     ".texture …) that are nowhere.", [("file", "One file (optional)", "text", "")], True,
     lambda v, a: lambda: actions.files_refs(a["mod"], a["base_data"], a["game"], v["file"])),
    ("do_files_rescan", 2, "Engine files", "Read file names from an engine", "From an engine checkout.",
     [("engine", "Engine checkout", "dir", "")], False,
     lambda v, a: (lambda: actions.files_rescan(v["engine"]), lambda: actions.files_rescan(v["engine"], True))),
    ("do_tools_list", 2, "Engine tools", "The engine's tools", "Editors, UI unpack and pack, database rebuilds.", [],
     False, lambda v, a: lambda: actions.tools_list(a.get("game") or "m2ex")),
    ("do_tools_run", 2, "Engine tools", "Run a tool", "Plan the command; tick Start to start it in the game folder.",
     [("game_folder", "Game folder", "dir", ""), ("tool", "Tool", "choice:" + "|".join(
         __import__("twex.engine.tools", fromlist=["TOOLS"]).TOOLS), "campaign_editor"),
      ("arg", "Argument", "text", ""), ("mod", "Mod (mods/x)", "text", ""), ("start", "Start it", "check", "")],
     False, lambda v, a: lambda: actions.tools_run(v["game_folder"], v["tool"], v["arg"], v["mod"],
                                                    a.get("game") or "m2ex", run=bool(v["start"]))),
    ("do_tools_converters", 2, "Engine tools", "Model and texture converters", "The engine's REX-to-M2EX converters.",
     [("engine", "Engine checkout", "dir", "")], False, lambda v, a: lambda: actions.tools_converters(v["engine"])),
]
PAGES = ("Sounds, textures and text", "Battles and release", "Settings, crashes and engine tools", "Saves")
PAGE_INTROS = (
    "Sounds, music and voices (the events, the samples, the packs); .texture files; the mod's other languages.",
    "Historical, custom and multiplayer battles; releases, hotfixes and which "
    "changes need a new campaign.",
    "The game's .cfg settings and logging set-ups; crash dumps; every file the engine reads; the engine's own "
    "tools.",
    "Campaign saves: which mod and build made one, and with your own copy of Med2 Save Parser by Myarta / Grommit what "
    "is in it, what changed between two, and an edited copy.")


class MorePages(BattleMapPages, SavePages):
    """Mixed into MainWindow."""

    def _more_tab(self, page: int) -> QWidget:
        from .window import PathField, _box, _note, _row, _scroll
        if not hasattr(self, "_more_fields"):
            self._more_fields: Dict[str, Dict[str, object]] = {}
        tabs = QTabWidget()
        by_tab: Dict[str, list] = {}
        for form in FORMS:
            if form[1] == page:
                by_tab.setdefault(form[2], []).append(form)
        for tab, forms in by_tab.items():
            boxes = []
            for meth, _p, _t, title, note, fields, uses_mod, _fn in forms:
                widgets: Dict[str, object] = {}
                lay = QFormLayout()
                for key, label, kind, default in fields:
                    if kind in ("dir", "file", "save"):
                        w = PathField(kind)
                        w.setText(default)
                    elif kind.startswith("choice:"):
                        w = QComboBox()
                        w.addItems(kind[7:].split("|"))
                        if default:
                            w.setCurrentText(default)
                    elif kind == "check":
                        w = QCheckBox()
                    else:
                        w = QLineEdit(default)
                    widgets[key] = w
                    lay.addRow(label, w)
                self._more_fields[meth] = widgets
                boxes.append(_box(title, _note(note + (" Uses the mod at the top." if uses_mod else "")), lay,
                                  _row(self._button("Go", getattr(self, meth)))))
            tabs.addTab(_scroll(*boxes), tab)
        if page == 1:
            tabs.insertTab(1, self._battlemap_tab(), "Battle maps")
        if page == 3:
            return self._saves_tab(tabs)
        return tabs

    def _more_values(self, meth: str) -> dict:
        out = {}
        for k, w in self._more_fields.get(meth, {}).items():
            if isinstance(w, QComboBox):
                out[k] = w.currentText()
            elif isinstance(w, QCheckBox):
                out[k] = w.isChecked()
            else:
                out[k] = w.text().strip()
        return out

    def _more_run(self, meth: str):
        form = next(f for f in FORMS if f[0] == meth)

        def build():
            vals = self._more_values(meth)
            if form[6]:
                a = self.args(False)
            else:
                a = {"mod": self.mod.text().strip() or None, "base_data": self.base.text().strip() or None,
                     "game": None if self.game.currentText() == "auto" else self.game.currentText()}
            for key, label, kind, _d in form[5]:
                if kind in ("dir", "file") and "optional" not in label and not vals.get(key):
                    raise ValueError(f"Fill in {label} first.")
            return form[7](vals, a)
        return self.act(build, name=meth[3:])


def _make(meth: str) -> Callable:
    def go(self):
        return self._more_run(meth)
    go.__name__ = meth
    return go


for _f in FORMS:
    setattr(MorePages, _f[0], _make(_f[0]))
