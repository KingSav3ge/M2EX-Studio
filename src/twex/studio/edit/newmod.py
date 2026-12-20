"""A new mod folder from scratch.

Builds the folder layout an M2TW / M2EX mod keeps under ``data`` and the
standard files with their proper names, grouped so you choose how much of
it you want. Each file is a copy of the same file from a mod you name, else
the base game's own copy (its loose data folder, then its packs; a compiled
``.strings.bin`` comes out as the ``.txt`` a mod keeps), else an empty
placeholder (a comment line; a strings file gets the ``¬`` line and UTF-16
the game expects). A blank all-sea map of the size you ask
for can be added so the Studio can open the mod at once, and a launcher
(``<name>.bat`` and ``<name>.cfg``) to start it with M2EX.

An empty file is not the same as a missing one: with a mod running, the game
reads the mod's copy of a file *instead of* its own, so an empty
``descr_sm_factions.txt`` means a game with no factions. Files you aren't
ready to write are best left out (the game then uses its own) or copied
from a working mod.

Created as one reviewed save inside the new folder, so History can take it
back (folders it made are removed when they are empty again).
"""
from __future__ import annotations

import codecs
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..formats import tga
from ..formats.text import TextDoc
from ..game import vocab
from ..game.terrain import LAYER, Terrain, layer_size
from .mapdoc import BASE_REL, CAMPAIGN_REL, StudioError
from .newmap import MAX_SIDE
from .save import FileChange, SavePlan

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]{0,63}$")

CULTURES = ("northern_european", "southern_european", "eastern_european", "middle_eastern",
            "greek", "mesoamerican")

FOLDERS: Tuple[str, ...] = (
    "animations", "banners", "banners/textures", "battlefield", "blockset", "cursors", "fmv", "fmv/event",
    "fmv/faction", "fonts", "loading_screen", "loading_screen/symbols", "menu", "models",
    "models_effects", "models_engine", "models_missile", "models_strat", "models_strat/textures",
    "models_terrain_blocks", "models_vegetation", "overlaytextures", "scripts", "settlements",
    "siege_engines", "sounds", "sounds/music", "sounds/SFX", "sounds/Voice", "terrain",
    "terrain/aerial_map", "terrain/aerial_map/ground_types", "text", "ui", "ui/ancillaries",
    "ui/faction_symbols", "ui/resources", "ui/units", "ui/units/mercs", "ui/unit_info",
    "ui/unit_info/merc", "unit_models", "unit_models/_units", "unit_models/_generals_and_captains",
    "unit_models/attachmentsets", "unit_models/mounts", "unit_sprites", "vegetation", "world",
    "world/maps", BASE_REL.as_posix(), CAMPAIGN_REL.as_posix(), (CAMPAIGN_REL / "imperial_campaign").as_posix(),
) + tuple(f"ui/{c}/{sub}" for c in CULTURES for sub in ("buildings", "portraits/portraits"))

#: group -> (label, description, files under data/)
GROUPS: Dict[str, Tuple[str, str, Tuple[str, ...]]] = {
    "core": ("Factions, units, buildings and characters",
             "What every overhaul edits first.",
             ("descr_sm_factions.txt", "descr_cultures.txt", "descr_religions.txt", "descr_religions_lookup.txt",
              "descr_names.txt", "descr_names_lookup.txt", "descr_character.txt", "descr_model_strat.txt",
              "descr_mount.txt", "descr_rebel_factions.txt", "descr_sm_resources.txt", "descr_climates.txt",
              "descr_sounds_accents.txt", "descr_banners_new.xml", "descr_offmap_models.txt", "descr_ex.txt",
              "export_descr_unit.txt", "export_descr_buildings.txt", "export_descr_character_traits.txt",
              "export_descr_ancillaries.txt", "export_descr_guilds.txt")),
    "campaign_rules": ("Campaign rules",
                       "Settlements, diplomacy, missions, AI and the M2EX campaign settings.",
                       ("descr_campaign_db.xml", "descr_settlement_mechanics.xml", "descr_diplomacy.xml",
                        "descr_faction_standing.txt", "descr_missions.txt", "descr_hero_abilities.xml",
                        "descr_campaign_ai_db_ex.xml", "descr_caps_ex.txt", "descr_standards.txt",
                        "descr_ship.txt", "descr_event_images.txt", "descr_transition_screen.txt",
                        "descr_quotes_lookup.txt")),
    "battle": ("Battles and effects",
               "Projectiles, engines, formations, walls and the effects that go with them.",
               ("descr_projectile.txt", "descr_engines.txt", "descr_engine_skeleton.txt",
                "descr_mounted_engines.txt", "descr_formations_ai.txt", "descr_formations.txt", "descr_walls.txt",
                "descr_battlefield_roads.xml", "battle_config.xml", "config_ai_battle.xml", "descr_lbc_db.txt",
                "descr_area_effects.xml", "descr_effect_impacts.txt", "descr_artillery_effects.txt",
                "descr_arrow_trail_effects.txt", "descr_boiling_oil.txt", "descr_burning_men_effect.txt",
                "descr_flaming_projectiles.txt", "descr_muzzle_flash.txt", "descr_torch_fire.txt",
                "descr_engine_torch_effects.txt", "descr_particle.txt", "descr_oil_effect.txt",
                "descr_building_battle.txt", "descr_battle_map_movement_modifiers.txt",
                "descr_structure_effects.txt", "descr_effects.txt", "descr_event_effects.txt",
                "descr_skeleton.txt")),
    "look": ("Look, interface and world",
             "Cursors, colours, water, vegetation, lighting, terrain textures and weather.",
             ("cursor_definition.xml", "descr_cursor_actions_battle_classic.txt", "descr_ui_colour_db.txt",
              "descr_vegetation.txt", "descr_water.txt", "descr_water_ex.txt", "descr_water_effects_ex.txt",
              "descr_strategy_lighting_ex.txt", "descr_aerial_map_ground_types.txt", "weather_db.xml",
              "descr_animals.txt", "custom_locations.txt", "descr_pathfinding.txt")),
    "sound": ("Sound and movies",
              "The sound scripts and the movie list.",
              ("descr_sounds.txt", "descr_sounds_db.xml", "descr_sounds_advice.txt",
               "descr_sounds_battle_events.txt", "descr_sounds_engine.txt", "descr_sounds_enviro.txt",
               "descr_sounds_events.txt", "descr_sounds_generic.txt", "descr_sounds_interface.txt",
               "descr_sounds_music.txt", "descr_sounds_narration.txt", "descr_sounds_prebattle.txt",
               "descr_sounds_stratmap.txt", "descr_sounds_stratmap_voice.txt", "descr_sounds_structures.txt",
               "descr_sounds_units.txt", "descr_sounds_units_ambient.txt", "descr_sounds_units_anims.txt",
               "descr_sounds_units_celebrate.txt", "descr_sounds_units_charge.txt",
               "descr_sounds_units_collide.txt", "descr_sounds_units_confirm.txt",
               "descr_sounds_units_fight.txt", "descr_sounds_units_fire.txt", "descr_sounds_units_idle.txt",
               "descr_sounds_units_march.txt", "descr_sounds_units_reform.txt",
               "descr_sounds_units_retreat.txt", "descr_sounds_units_run.txt", "descr_sounds_units_taunt.txt",
               "descr_sounds_units_voice.txt", "descr_sounds_weapons.txt", "export_descr_sounds_advice.txt",
               "export_descr_sounds_narration.txt", "export_descr_sounds_prebattle.txt",
               "export_descr_sounds_soldier_voice.txt", "export_descr_sounds_stratmap_voice.txt",
               "export_descr_sounds_units_battle_events.txt", "export_descr_sounds_units_voice.txt",
               "descr_movies_tracks.xml")),
    "enums": ("Advice and lookup lists",
              "Advisor scripts and the enumeration files the game builds its lookups from.",
              ("export_descr_advice.txt", "export_descr_advice_enums.txt", "export_descr_ancillary_enums.txt",
               "export_descr_buildings_enums.txt", "export_descr_vnvs_enums.txt")),
    "text": ("Text (names shown in the game)",
             "The strings files in data/text, UTF-16 with the ¬ line.",
             tuple(f"text/{n}.txt" for n in (
                 "campaign_descriptions", "expanded", "export_units", "export_buildings", "export_ancillaries",
                 "export_vnvs", "export_advice", "imperial_campaign_regions_and_settlement_names", "menu_english",
                 "names", "shared", "strat", "tooltips", "battle", "building_battle", "battle_descriptions",
                 "climates", "credits", "diplomacy", "event_strings", "event_titles", "historic_events", "quotes",
                 "religions", "rebel_faction_descr", "missions", "factionintrosubtitles",
                 "cursor_action_tooltips"))),
    "campaign": ("The campaign and its map",
                 "imperial_campaign's files and the base map's text files.",
                 tuple((CAMPAIGN_REL / "imperial_campaign" / n).as_posix() for n in (
                     "descr_strat.txt", "descr_regions_and_settlement_name_lookup.txt", "descr_events.txt",
                     "descr_mercenaries.txt", "descr_win_conditions.txt", "campaign_script.txt",
                     "descr_faction_movies.xml")) +
                 tuple((BASE_REL / n).as_posix() for n in ("descr_regions.txt", "descr_disasters.txt"))),
}
DEFAULT_GROUPS = ("core", "text", "campaign")
#: files always written with real values, never empty: the map can't open without them
TERRAIN_REL = (BASE_REL / "descr_terrain.txt").as_posix()


@dataclass
class NewModSpec:
    parent: Path                      # the game's mods folder, usually
    name: str
    groups: Sequence[str] = DEFAULT_GROUPS
    source: Optional[Path] = None     # copy files from this mod where it has them
    starter_map: bool = True
    width: int = 120
    height: int = 90
    launcher: bool = True
    from_game: bool = True            # fill from the base game's data and packs where it has the file


@dataclass
class NewModPlan:
    plan: SavePlan
    notes: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def root(self) -> Path:
        return self.plan.root


def check(spec: NewModSpec) -> List[str]:
    out = []
    if not NAME_RE.match(spec.name or ""):
        out.append("The mod's name becomes its folder name: letters, digits, _ and -, starting with a "
                   "letter or digit.")
    root = Path(spec.parent) / (spec.name or "")
    if not Path(spec.parent).is_dir():
        out.append(f"{spec.parent} isn't a folder.")
    elif spec.name and root.exists() and any(root.iterdir()):
        out.append(f"{root} already exists and isn't empty.")
    unknown = [g for g in spec.groups if g not in GROUPS]
    if unknown:
        out.append(f"Unknown file groups: {', '.join(unknown)}.")
    if spec.starter_map and not (24 <= spec.width <= MAX_SIDE and 24 <= spec.height <= MAX_SIDE):
        out.append(f"The starter map must be 24 to {MAX_SIDE:,} tiles on each side.")
    if spec.source is not None and not (Path(spec.source) / "data").is_dir():
        out.append(f"{spec.source} has no data folder to copy from.")
    return out


def placeholder(rel: str) -> bytes:
    """An empty file in the shape its kind needs."""
    name = Path(rel).name
    note = f"{name} - created empty by M2EX Studio. While this file is empty the game reads it instead of its own copy."
    if rel.startswith("text/"):
        return codecs.BOM_UTF16_LE + f"¬ {note}\r\n".encode("utf-16-le")
    if rel.endswith(".xml"):
        return f'<?xml version="1.0"?>\r\n<!-- {note} -->\r\n'.encode("latin-1")
    return f";  {note}\r\n".encode("latin-1")


def _find_ci(base: Path, rel: str) -> Optional[Path]:
    p = base / rel
    if p.is_file():
        return p
    cur = base
    for part in Path(rel).parts:
        if not cur.is_dir():
            return None
        low = part.lower()
        cur = next((c for c in cur.iterdir() if c.name.lower() == low), None)
        if cur is None:
            return None
    return cur if cur.is_file() else None


def _blank_map(w: int, h: int) -> Dict[str, bytes]:
    sea_regions = (41, 140, 233)
    first = {"regions": sea_regions, "heights": (0, 0, 253), "ground_types": vocab.GROUND["ocean"].rgb,
             "climates": (0, 0, 0), "features": (0, 0, 0), "fog": (255, 255, 255),
             "trade_routes": (0, 0, 0), "roughness": (0, 0, 0)}
    out = {}
    for code, rgb in first.items():
        spec = LAYER[code]
        size = layer_size(spec.rule, w, h)
        a = np.empty((size[1], size[0], 3), np.uint8)
        a[:] = rgb
        out[(BASE_REL / spec.file).as_posix()] = tga.encode(a, tga.TgaLayout())
    return out


def _terrain(w: int, h: int, source: Optional[Path]) -> bytes:
    if source is not None:
        p = _find_ci(Path(source) / "data", TERRAIN_REL)
        if p is not None:
            t = Terrain.read(p)
            t.set("width", w)
            t.set("height", h)
            return t.text().encode()
    # the values vanilla ships
    return Terrain(w, h, -3122.256, 7511.272, 50.0, 200.0, 0.5, 22.0, 56.0).text().encode()


def _from_game(rel: str, game_data: Optional[Path], packs) -> Optional[bytes]:
    """The base game's copy of ``rel``: its loose data folder (where M2EX keeps
    its own files), then its packs; a text file the packs hold only compiled
    comes out as the .txt a mod keeps."""
    if game_data is not None:
        f = _find_ci(game_data, rel)
        if f is not None:
            return f.read_bytes()
    if packs is None:
        return None
    try:
        data = packs.read(rel)
        if data is not None:
            return data
        if rel.startswith("text/") and rel.endswith(".txt"):
            binary = packs.read(rel + ".strings.bin")
            if binary is not None:
                from ..formats import stringsbin
                return stringsbin.to_txt(stringsbin.read(binary), "from the base game")
    except Exception:                      # a pack that won't read: fall back to a placeholder
        return None
    return None


def launcher(name: str) -> Dict[str, bytes]:
    bat = (f'@echo off\r\nrem Starts {name} with M2EX. The mod folder sits in the game\'s mods folder.\r\n'
           f'cd /d "%~dp0..\\.."\r\nstart "" "M2EX.exe" "@mods\\{name}\\{name}.cfg"\r\n')
    cfg = (f"# {name} - M2EX settings\r\n[features]\r\nmod = mods/{name}\r\neditor = false\r\n\r\n"
           f"[io]\r\nfile_first = true\r\n\r\n[log]\r\nto = mods/{name}/system.log.txt\r\nlevel = * error\r\n")
    return {f"{name}.bat": bat.encode("latin-1"), f"{name}.cfg": cfg.encode("latin-1")}


def plan(spec: NewModSpec) -> NewModPlan:
    problems = check(spec)
    if problems:
        raise StudioError(" ".join(problems))
    root = Path(spec.parent) / spec.name
    p = SavePlan(root, f"new mod {spec.name}")
    np_ = NewModPlan(p)
    # every folder named, with the folders above it, so undoing removes them all
    wanted = set()
    for f in FOLDERS:
        parts = f"data/{f}".split("/")
        for k in range(1, len(parts) + 1):
            wanted.add("/".join(parts[:k]))
    for g in spec.groups:
        for rel in GROUPS[g][2]:
            parts = f"data/{rel}".split("/")[:-1]
            for k in range(1, len(parts) + 1):
                wanted.add("/".join(parts[:k]))
    for f in sorted(wanted, key=lambda x: (x.count("/"), x.lower())):
        p.changes.append(FileChange(f, "mkdir", None, "the mod's data folder" if f == "data" else "standard folder"))
    src_data = Path(spec.source) / "data" if spec.source else None
    game_root = Path(spec.parent).parent if Path(spec.parent).name.lower() == "mods" else None
    game_data = game_root / "data" if game_root is not None and (game_root / "data").is_dir() else None
    packs = None
    if spec.from_game and game_root is not None and (game_root / "packs").is_dir():
        from ..formats.pack import GamePacks
        packs = GamePacks(game_root)
    copied = empty = from_game = 0
    for g in spec.groups:
        for rel in GROUPS[g][2]:
            f = _find_ci(src_data, rel) if src_data is not None else None
            data = None
            if f is not None:
                data, why = f.read_bytes(), f"copied from {Path(spec.source).name}"
                copied += 1
            elif spec.from_game:
                data = _from_game(rel, game_data, packs)
                if data is not None:
                    why = "the base game's own copy"
                    from_game += 1
            if data is None:
                data, why = placeholder(rel), "empty placeholder"
                empty += 1
            p.changes.append(FileChange(f"data/{rel}", "create", data, why))
    if spec.starter_map:
        p.changes.append(FileChange(f"data/{TERRAIN_REL}", "create", _terrain(spec.width, spec.height, spec.source),
                                    "map size and terrain values"))
        for rel, data in _blank_map(spec.width, spec.height).items():
            p.changes.append(FileChange(f"data/{rel}", "create", data, "blank starter map (all sea)"))
        if "campaign" not in spec.groups:
            p.changes.append(FileChange(f"data/{(BASE_REL / 'descr_regions.txt').as_posix()}", "create",
                                        placeholder("descr_regions.txt"), "no provinces yet"))
        np_.notes.append(f"A blank {spec.width} x {spec.height} map, all sea, so the Studio can open the mod; "
                         f"paint it, or use Generate, then make provinces.")
    if spec.launcher:
        for rel, data in launcher(spec.name).items():
            p.changes.append(FileChange(rel, "create", data, "starts the mod with M2EX"))
        np_.notes.append(f"{spec.name}.bat starts the game with this mod (it expects the folder to sit in the "
                         f"game's mods folder); {spec.name}.cfg holds M2EX settings for it.")
    np_.notes.append(f"{len(wanted)} folders; {copied} file(s) copied from {Path(spec.source).name if spec.source else 'a mod'}, "
                     f"{from_game} the base game's own, {empty} empty placeholder(s).")
    if spec.from_game and game_root is None:
        np_.warnings.append("The base game's files couldn't be used: the new mod isn't going into a game's mods folder.")
    if empty:
        np_.warnings.append(f"{empty} file(s) are empty placeholders. The game reads a mod's file instead of its "
                            f"own, so it won't start until the important ones (factions, units, cultures, the "
                            f"campaign) hold real entries. Delete a placeholder you don't need and the game uses "
                            f"its own copy again.")
    return np_
