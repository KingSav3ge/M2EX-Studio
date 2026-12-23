"""What the engine reads from the campaign AI files, and how.

Everything here was read from the M2EX engine source (KingSav3ge/m2tw,
branch 2022, @51f3291, src/game/ai/campaign_ai_db.cpp and .h,
ai_long_term_goal_director.cpp, env/string_recognition.cpp, world.cpp)
and written down in this project's words. The descriptions of the
decision fields follow the notes Creative Assembly left at the top of
descr_campaign_ai_db.xml, reworded.

How the engine reads descr_campaign_ai_db_ex.xml (M2EX reads only this
name; the retail descr_campaign_ai_db.xml is ignored, on purpose):

* Globals are child elements of <root> with one attribute: float, int or
  bool. Missing globals keep the engine's defaults (DEFAULTS below).
* Each <faction_ai_label name=...> holds <invasion_decisions> and
  <defend_decisions>, each a list of <decision_entry> with an optional
  <min_entry>, <max_entry> and <faction_attitude>.
* A field missing from min_entry means "no lower bound", from max_entry
  "no upper bound". An entry matches when min <= situation <= max for
  every field at once.
* Each turn, for every other faction, the defend list runs first and the
  invasion list second, on the same attitude. Entries are tried in order;
  the first that matches applies its attitude and stops the list unless
  it says continue="true". Priorities and points add up; everything else
  is overwritten.
* Values: a bool is true only for "true" (any case); anything else reads
  as false. Ints go through atoi ("1.5" is 1, "x" is 0); a negative
  number in a count field wraps to about four billion. Floats go through
  atof ("0.5f" is 0.5). An attribute the engine doesn't know is silently
  ignored - a misspelt field is simply not there.
* stance compares in the order Allied < Suspicious < Neutral < Hostile <
  AtWar; difficulty in the order very_easy < easy < medium < hard <
  very_hard < fair < extreme < hell; target_faction by position in
  descr_sm_factions.txt; target_religion by position in descr_religions.txt
  (a religion that file lacks switches the whole entry off).
"""
from __future__ import annotations

from typing import Dict, Tuple

# kind: float, int (signed), count (unsigned: negatives wrap), bool, stance, faction, religion, difficulty
# name -> (kind, description, M2EX addition)
FIELDS: Dict[str, Tuple[str, str, bool]] = {
    "frontline_balance": ("float", "our strength on the shared frontier against theirs (2.0 = twice theirs)", False),
    "military_balance": ("float", "our whole army against theirs", False),
    "production_balance": ("float", "our production strength against theirs", False),
    "military_balance_plus_enemies": ("float", "our whole army against theirs plus all of their enemies", False),
    "alliance_military_balance": ("float", "our army plus our allies' against theirs", False),
    "free_strength_balance": ("float", "our free (uncommitted) army against theirs", False),
    "faction_standing": ("float", "how much we like them (-1 to 1)", False),
    "target_global_standing": ("float", "how trustworthy the world thinks they are (-1 to 1)", False),
    "target_faction_standing": ("float", "how much they like us (-1 to 1)", False),
    "global_standing": ("float", "how trustworthy the world thinks we are (-1 to 1)", False),
    "target_num_enemies": ("count", "how many enemies they have", False),
    "num_enemies": ("count", "how many enemies we have", False),
    "num_busy_enemies": ("count", "our enemies that tie us down: at war, neighbouring, not rebels, with half our "
                                  "strength on the frontier or an army inside our regions", True),
    "has_alliance_against": ("bool", "we are in an alliance against them", False),
    "strongest_neighbour": ("bool", "they are our strongest neighbour", False),
    "most_desirable": ("bool", "they are our most desirable target", False),
    "enemy_excommunicated": ("bool", "they are excommunicated", False),
    "excommunicated": ("bool", "we are excommunicated", False),
    "target_human": ("bool", "they are a human player", False),
    "target_is_shadow": ("bool", "they are our shadow faction", False),
    "is_protectorate": ("bool", "they are our protectorate", False),
    "is_protectorate_of_catholic": ("bool", "they are a protectorate of a Catholic faction in good standing", False),
    "borders_all_our_regions": ("bool", "they border every group of our regions", False),
    "target_weakest_neighbour": ("bool", "we are their weakest neighbour", False),
    "has_ceasehostilities": ("bool", "the Pope has told us to cease hostilities against them", False),
    "is_neighbour": ("bool", "they border one of our regions", False),
    "trusted_ally": ("bool", "they are a trusted ally (see the trusted_ally_* globals)", False),
    "trusted_ally_enemy": ("bool", "they are an enemy of one of our trusted allies", False),
    "trusted_ally_protectorate": ("bool", "they are a protectorate of one of our trusted allies", False),
    "is_faction_to_outlive_target": ("bool", "we are a faction they must outlive to win", False),
    "is_target_faction_to_outlive": ("bool", "they are a faction we must outlive to win", False),
    "stance": ("stance", "our diplomatic stance with them", False),
    "target_faction": ("faction", "which faction they are", False),
    "target_religion": ("religion", "their religion", False),
    "num_turns_allied": ("count", "turns since we allied with them", False),
    "num_turns_ceasfire": ("int", "turns since our ceasefire with them, -1 for none (the engine spells it "
                                  "'ceasfire')", False),
    "turn_number": ("count", "the campaign turn, from 0", False),
    "num_settlements": ("count", "how many settlements we own", False),
    "rand": ("float", "a random number from 0 to 1, new each evaluation", False),
    "difficulty": ("difficulty", "the local player's campaign difficulty", False),
}

# name -> (kind, how it applies, description)
ATTITUDE: Dict[str, Tuple[str, str, str]] = {
    "defense": ("defend", "set", "how to defend against them"),
    "defend_priority": ("int", "add", "defence priority (the engine adds it up but doesn't use it yet)"),
    "invade": ("invade", "set", "how to invade them"),
    "invade_priority": ("int", "add", "how much we want to invade them; the highest wins the new-war slot"),
    "at_war": ("bool", "set", "we are at war with them"),
    "want_peace": ("bool", "set", "we want peace with them"),
    "want_ally": ("bool", "set", "we want an alliance with them"),
    "want_be_protect": ("bool", "set", "we want to become their protectorate"),
    "want_offer_protect": ("bool", "set", "we want to offer them protectorate status"),
    "force_invade": ("bool", "set", "invade them now"),
    "alliance_against": ("int", "add", "how much we want an alliance against them"),
    "pts_desire": ("int", "add", "how much we want their land"),
    "pts_alliance": ("int", "add", "how much we want to be their ally"),
    "pts_invasion": ("int", "add", "invasion points (M2EX reads them)"),
    "pts_defense": ("int", "add", "defence points (M2EX reads them)"),
    "can_force_invade": ("bool", "set", "naval or forced invasion settings may override this decision"),
    "continue": ("bool", "flow", "keep trying the entries after this one"),
}

GLOBALS: Dict[str, Tuple[str, object, str]] = {
    "trusted_ally_fs_threshold": ("float", 0.5, "how much we must like a faction for it to be a trusted ally"),
    "trusted_ally_target_fs_threshold": ("float", 0.5, "how much an AI faction must like us"),
    "trusted_ally_target_human_fs_threshold": ("float", 0.0, "how much a human faction must like us"),
    "trusted_ally_gs_threshold": ("float", -1.0, "how trustworthy we must be"),
    "trusted_ally_target_gs_threshold": ("float", -0.1, "how trustworthy they must be"),
    "trusted_ally_enemy_auto_war": ("bool", False, "go to war with a trusted ally's enemies automatically"),
    "use_cheat_overrides": ("bool", True, "the forced peace with AI and forced attacks on humans of retail"),
    "invade_priority_fs_modifier": ("float", -400.0, "invade priority += standing towards them x this "
                                                     "(negative: more war on disliked factions)"),
    "invade_priority_gs_modifier": ("float", 0.0, "invade priority += their global standing x this"),
    "invade_priority_assistance_offset": ("int", 200, "added when an ally asked us to attack them"),
    "invade_priority_min": ("int", 50, "lowest invade priority after the changes above"),
    "invade_priority_max": ("int", 1000, "highest invade priority after the changes above"),
    "merge_fort_priority_offset": ("int", 0, "M2EX: added to the priority of merging armies into forts"),
}

STANCES = ("Allied", "Suspicious", "Neutral", "Hostile", "AtWar")       # in the engine's order
DIFFICULTIES = ("very_easy", "easy", "medium", "hard", "very_hard", "fair", "extreme", "hell")
RETAIL_DIFFICULTIES = ("easy", "medium", "hard", "very_hard")
DEFENCE = ("defend_minimal", "defend_normal", "defend_raid", "defend_frontline", "defend_fortified", "defend_deep")
INVASION = ("invade_buildup", "invade_immediate", "invade_raids", "invade_opportunistic", "invade_start",
            "invade_none")

# descr_strat.txt: "faction NAME, building_persona troop_persona [betrayal_persona]"
BUILDING_PERSONAS = ("balanced", "religious", "trader", "comfortable", "bureaucrat", "craftsman", "sailor",
                     "fortified")
TROOP_PERSONAS = {"m2ex": ("smith", "mao", "genghis", "stalin", "napoleon", "henry", "caesar", "richard",
                           "heinrich", "subotai", "knud", "guy", "doge", "robert", "wyvadslaw", "vlad", "roger",
                           "alfonso", "arslan", "tahar", "saladin", "tzar"),
                  "rex": ("smith", "mao", "genghis", "stalin", "napoleon", "henry", "caesar")}
BETRAYAL_PERSONAS = ("loyal", "steadfast", "neutral", "opportunist", "treacherous", "random")

PERSONA_NOTES = {
    "building": "how the AI spends on buildings. An unknown word silently becomes balanced. Note: the engine "
                "accepts 'craftsman' but writes 'craftsmen' in logs; 'craftsmen' in descr_strat is unknown "
                "and becomes balanced.",
    "troops": "how the AI recruits. An unknown word is an engine error and becomes smith.",
    "betrayal": "M2EX and REX: an optional third word, how readily the faction breaks alliances. Unknown is an "
                "engine error.",
}

# descr_ex.txt keys the engines read that change what the campaign or battle AI does:
# key -> (kind, default, note, games that use it)
DESCR_EX_AI = {
    "superfaction_min_regions": ("int", 7, "regions a superfaction member must have before the AI may attack it "
                                            "(0: no limit)", ("rex",)),
    "protectorate_invasions_enable": ("bool", False, "protectorates run their invasion decisions too", ("m2ex", "rex")),
    "ai_dismount_field": ("bool", True, "a defending AI army short on infantry dismounts some cavalry", ("m2ex", "rex")),
    "ai_dismount_min_armour": ("int", 0, "only units whose dismounted form has at least this armour", ("m2ex", "rex")),
    "ai_dismount_infantry_share": ("float", 0.4, "only when infantry is below this share of the army", ("m2ex", "rex")),
    "ai_dismount_max_share": ("float", 0.5, "at most this share of the eligible units", ("m2ex", "rex")),
    "ai_naval_recruitment_weight": ("float", 1.0, "how strongly AI settlements favour ships when recruiting", ("m2ex", "rex")),
    "siege_surrender": ("bool", False, "besieged settlements and forts may give up", ("m2ex", "rex")),
    "siege_surrender_odds": ("float", 4.0, "odds at which surrender becomes possible", ("m2ex", "rex")),
    "siege_surrender_odds_certain": ("float", 10.0, "odds at which the chance is highest", ("m2ex", "rex")),
    "siege_surrender_max_chance": ("float", 0.8, "highest chance of surrender per check", ("m2ex", "rex")),
    "siege_surrender_relief_radius": ("int", 10, "a friendly army this close counts as relief", ("m2ex", "rex")),
    "siege_surrender_wall_bonus": ("float", 0.5, "how much walls count for the garrison", ("m2ex", "rex")),
}


def rank(kind: str, value: str, order: Dict[str, int] = None):
    """A comparable number for a field's value, the way the engine compares it (None when it can't be)."""
    if kind == "stance":
        return STANCES.index(value) if value in STANCES else None
    if kind == "difficulty":
        v = value.lower()
        return DIFFICULTIES.index(v) if v in DIFFICULTIES else None
    if kind in ("faction", "religion"):
        return (order or {}).get(value)
    if kind == "bool":
        return 1 if value.strip().lower() == "true" else 0
    if kind == "float":
        return atof(value)
    if kind == "int":
        return atoi(value)
    if kind == "count":
        v = atoi(value)
        return v if v >= 0 else v + 2 ** 32
    return None


def atoi(s: str) -> int:
    """C atoi: leading whitespace, a sign and digits; anything else ends it."""
    import re
    m = re.match(r"\s*([+-]?\d+)", s)
    return int(m.group(1)) if m else 0


def atof(s: str) -> float:
    import re
    m = re.match(r"\s*([+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?)", s)
    return float(m.group(1)) if m else 0.0
