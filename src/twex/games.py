"""The two engines, kept apart wherever their formats or rules differ.

Numbers here are the tool's defaults for the campaign simulator, not values
read from the engine. A mod can override any of them through a sim config.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple


@dataclass(frozen=True)
class GameProfile:
    id: str                      # "m2ex" or "rex"
    title: str
    base_game: str
    steam_appid: int
    exe: str
    rebel_faction: str = "slave"
    #: descr_regions.txt records end with a religions line
    regions_have_religions: bool = False
    #: years that pass per turn when descr_strat.txt doesn't say
    default_years_per_turn: float = 0.5
    #: recruiting takes the soldiers out of the settlement's population
    recruits_drain_population: bool = False
    #: descr_strat.txt can mark a settlement as a castle
    has_castles: bool = False
    #: the original game's limits; the EX engines lift some (max_factions in descr_ex.txt)
    vanilla_faction_limit: int = 31
    vanilla_building_tree_limit: int = 128
    # -- the engine side: names as in the engine repository's build.py and
    # util/deploy_to_steam.py (table first drawn up in Warrior_Queen's M2TW Build Tool)
    build_key: str = ""          # what build.py calls the game: m2 or rtw
    solution: str = ""
    data_root: str = ""          # the game's data tree in the engine repository
    release_dir: str = ""
    archive: str = ""
    steam_folder: str = ""
    archive_ext: str = ".pack"   # the game's own archives
    #: where a mod folder sits, relative to the game folder ("" = in it)
    mod_home: str = ""
    #: the campaign-script converter's profile for this game's text scripts, and its Squirrel target
    script_profile: str = ""
    squirrel_profile: str = ""
    #: docs/scripting/generated/<this>/ in the engine repository
    api_docs: str = ""

    def mod_command(self, mod: str, cfg: bool = False) -> list:
        """The command that starts a mod, run from the game folder."""
        if self.id == "m2ex":
            return [self.exe, f"@mods\\{mod}\\{mod}.cfg"] if cfg else [self.exe, f"--features.mod=mods/{mod}"]
        return [self.exe, f"-mod:{mod}"]

    #: settlement levels as written in descr_strat.txt, with the population
    #: a settlement needs to reach each one
    settlement_levels: Tuple[Tuple[str, int], ...] = (
        ("village", 0), ("town", 400), ("large_town", 2000), ("city", 6000),
        ("large_city", 12000), ("huge_city", 24000))


M2EX = GameProfile(
    id="m2ex", title="M2EX", base_game="Medieval II: Total War", steam_appid=4700,
    exe="M2EX.exe", regions_have_religions=True, default_years_per_turn=2.0,
    recruits_drain_population=False, has_castles=True,
    vanilla_faction_limit=31, vanilla_building_tree_limit=128,
    build_key="m2", solution="medieval2.sln", data_root="data_m2tw", release_dir="release",
    archive="M2EX.7z", steam_folder="Medieval II Total War", archive_ext=".pack", mod_home="mods",
    script_profile="m2tw-text", squirrel_profile="m2ex-squirrel", api_docs="m2")

REX = GameProfile(
    id="rex", title="REX", base_game="Rome: Total War", steam_appid=4760,
    exe="REX.exe", regions_have_religions=False, default_years_per_turn=0.5,
    recruits_drain_population=True, has_castles=False,
    vanilla_faction_limit=21, vanilla_building_tree_limit=64,
    build_key="rtw", solution="romans.sln", data_root="data_rtw", release_dir="release_rtw",
    archive="REX.7z", steam_folder="Rome Total War Gold", archive_ext=".pak", mod_home="",
    script_profile="rtw-text", squirrel_profile="rex-squirrel", api_docs="rtw")

GAMES: Dict[str, GameProfile] = {"m2ex": M2EX, "rex": REX}
ALIASES = {"m2": "m2ex", "m2tw": "m2ex", "medieval2": "m2ex", "rtw": "rex", "rome": "rex", "romans": "rex"}


def get_game(name: str) -> GameProfile:
    key = ALIASES.get(name.lower(), name.lower())
    if key not in GAMES:
        raise ValueError(f"unknown game {name!r}: use m2ex or rex")
    return GAMES[key]
