"""What each data form knows about its file: the lines an entry has, in the order the engine reads them, what they
mean, and in which game.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Some ideas for the forms come from Mylae's M2TW Mod Editor, https://m2tw-editor.base44.app (ideas only).
Written for TWEX; no code, text or layout of either is used.

It carries on the approach of twex.studio.edit.dataschema (units, buildings, traits, ancillaries): a Field per
line. A line no field describes is kept as it is and shown as such; it is never dropped or moved.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Tuple

from ..studio.edit.dataschema import Field

M2, REX, BOTH = ("m2ex",), ("rex",), ("m2ex", "rex")
LEVELS = ("village", "moot_and_bailey", "town", "wooden_castle", "large_town", "castle", "city", "fortress",
          "large_city", "citadel", "huge_city")


@dataclass(frozen=True)
class F(Field):
    """A Field, with how its value is laid out:

    ""        one value                          comma    parts between commas
    words     parts between spaces or commas     list     any number of words
    merc      a mercenary's unit line            rebel    a rebel's unit line
    flag      no value: being there says yes
    """
    layout: str = ""
    games: Tuple[str, ...] = BOTH
    classes: Tuple[str, ...] = ()               # mounts: only for these classes
    refers: str = ""                            # what the value names: units, regions, ...


@dataclass(frozen=True)
class Form:
    key: str
    label: str
    file: str
    header: str                                 # regex; group 1 is the entry's name
    head: str                                   # how a new header line is written, {} for the name
    about: str
    fields: Tuple[F, ...]
    games: Tuple[str, ...] = BOTH
    campaign: bool = False                      # in the campaign's folder rather than data/
    until: str = ""                             # regex: the entries end here (guilds: the triggers)
    ordered: bool = True                        # the engine reads the lines in this order only
    used: Tuple[Tuple[str, str], ...] = field(default=())    # (file, regex with {} for the name) that use an entry
    braces: bool = False                        # a new entry has { } around its lines


XYZ = ("x (side)", "y (up)", "z (forward)")
_RIDERS = F("rider_offset", "Where a rider sits, from the root node of the mount. One line for each rider.", XYZ, (3,),
            (0, 1, 2), repeat=True, layout="comma")
_HORSE, _ELE, _CART = ("horse", "camel"), ("elephant",), ("chariot", "scorpion_cart")

MOUNTS = Form(
    "mounts", "Mounts", "descr_mount.txt", r"^type\s+(.+?)\s*$", "type\t\t\t\t{}",
    "The horses, camels, elephants and chariots that units ride.", (
        F("class", "Kind of mount; it decides which lines follow.", choices=_HORSE + _ELE + _CART, required=True),
        F("model", "Battle model, from the mod's battle models. The engine also takes a models block here."),
        F("models", "A block of several battle models for one mount: a skeleton line, then the models."),
        F("radius", "Size of the space the mount takes up, front to back.", numeric=(0,), required=True),
        F("x_radius", "Size of that space side to side, when it isn't round.", numeric=(0,)),
        F("y_offset", "Moves that space forward or back. Medieval II wants it after x_radius.", numeric=(0,), games=M2),
        F("height", "Height of the mount.", numeric=(0,), required=True),
        F("mass", "Weight in a charge or a push. Higher: throws men further.", numeric=(0,), required=True),
        F("banner_height", "How far above the mount banners are drawn.", numeric=(0,), required=True),
        F("bouyancy_offset", "How deep the mount sits in water. The name is spelt this way in the game.", numeric=(0,),
          required=True),
        F("water_trail_effect", "Effect drawn when it goes through water."),
        F("clamp_riders", "Riders tilt with the mount. The word alone means yes.", choices=("true", "false", "0", "1")),
        F("root_node_height", "Height of the model's root node above the ground.", numeric=(0,), required=True,
          classes=_HORSE + _ELE),
        F("rider_offset", _RIDERS.help, XYZ, (3,), (0, 1, 2), required=True, layout="comma", classes=_HORSE),
        F("attack_delay", "Seconds between its attacks.", numeric=(0,), required=True, classes=_ELE),
        F("dead_radius", "Size of the space its body blocks when dead.", numeric=(0,), required=True, classes=_ELE),
        F("tusk_z", "How far in front of the middle the tusks are.", numeric=(0,), required=True, classes=_ELE),
        F("tusk_radius", "Reach of the tusks.", numeric=(0,), required=True, classes=_ELE),
        F("driver_offset", "Where a driver sits; a model line follows it.", XYZ, (3,), (0, 1, 2), layout="comma",
          classes=_ELE + _CART),
        F("driver_model", "The driver's battle model, or null."),
        F("general_offset", "Where a general sits.", XYZ, (3,), (0, 1, 2), layout="comma", classes=_ELE),
        F("axle_width", "Width of the axle.", numeric=(0,), classes=_CART),
        F("wheel_radius", "Size of the wheels.", numeric=(0,), classes=_CART),
        F("pivot_offset", "Where the cart turns.", XYZ, (3,), (0, 1, 2), layout="comma", classes=_CART),
        F("pole_length", "Length of the pole.", numeric=(0,), classes=_CART),
        F("pole_pivot", "Where the pole joins the cart.", XYZ, (3,), (0, 1, 2), layout="comma", classes=_CART),
        F("pole_connect", "Height at which the pole meets the horses.", numeric=(0,), classes=_CART),
        F("harness_connect", "Height at which the harness meets the horses.", numeric=(0,), classes=_CART),
        F("attack_delay", "Seconds between the scythes' attacks.", numeric=(0,), classes=("chariot",)),
        F("scythe_radius", "Reach of the scythes.", numeric=(0,), classes=("chariot",)),
        F("revs_per_attack", "Turns of the wheel for each attack of the scythes.", numeric=(0,), classes=("chariot",)),
        F("horse_type", "The mount that pulls it, from this file.", classes=_CART, refers="mounts"),
        F("horses", "How many horses pull it.", numeric=(0,), classes=_CART),
        F("horse_offset", "Where a horse stands. One line for each horse.", ("x", "y"), (2,), (0, 1), repeat=True,
          layout="comma", classes=_CART),
        F("riders", "How many riders there are. As many rider_offset lines follow.", numeric=(0,), required=True,
          classes=_ELE + ("chariot",)),
        F("rider_offset", _RIDERS.help, XYZ, (3,), (0, 1, 2), repeat=True, required=True, layout="comma",
          classes=_ELE + ("chariot",)),
        F("texture", "A faction's texture for the cart.", ("faction", "file"), repeat=True, classes=_CART),
        F("lods", "How many levels of detail the cart's model has.", numeric=(0,), classes=_CART),
        F("lod", "A model and the distance up to which it is used.", ("model", "distance"), repeat=True, layout="comma",
          classes=_CART),
        F("scorpion_offset", "Where the bolt thrower stands.", XYZ, (3,), (0, 1, 2), layout="comma",
          classes=("scorpion_cart",)),
        F("scorpion_height", "Height of the bolt thrower.", numeric=(0,), classes=("scorpion_cart",)),
        F("scorpion_forward_length", "How far the bolt thrower reaches forward.", numeric=(0,),
          classes=("scorpion_cart",)),
        F("scorpion_reload_ticks", "How long it takes to reload.", numeric=(0,), classes=("scorpion_cart",)),
    ), used=(("export_descr_unit.txt", r"^mount\s+{}\s*$"), ("descr_mount.txt", r"^horse_type\s+{}\s*$")))

MERCENARIES = Form(
    "mercenaries", "Mercenaries", "descr_mercenaries.txt", r"^pool\s+([^\s;]+)", "pool {}",
    "Pools of mercenaries, and the regions that share each pool.", (
        F("regions", "The regions that share this pool. A region belongs to one pool.", required=True, layout="list",
          refers="regions"),
        F("unit", "A unit for hire: exp, armour and weapon_lvl it starts with; cost; replenish (least - most added "
          "each turn); max in the pool; initial number; years it can be hired; religions; crusading or events (Medieval "
          "II), restrict to a faction (Rome).", repeat=True, layout="merc", refers="units"),
    ), campaign=True)

REBELS = Form(
    "rebels", "Rebels", "descr_rebel_factions.txt", r"^rebel_type\s+([^\s;]+)", "rebel_type\t\t\t{}",
    "Who rises in a region: descr_regions.txt names one of these for each region.", (
        F("category", "When this kind appears.", choices=("brigands", "pirates", "peasant_revolt", "gladiator_revolt"),
          required=True),
        F("chance", "How likely this kind is against the others.", numeric=(0,), required=True),
        F("description", "Key of the name shown, in text/rebel_faction_descr.txt.", required=True,
          refers="rebel_text"),
        F("unit", "A unit the army is made from; soldiers, armour, weapon_lvl and exp can follow a comma. 20 at most, "
          "and the rebels (slave) must own the unit.", required=True, repeat=True, layout="rebel", refers="units"),
    ), used=(("descr_regions.txt", r"^{}\s*$"),))

_EVENTS = ("historic", "counter", "plague", "volcano", "emergent_faction", "earthquake", "flood", "riot", "horde",
           "dustbowl", "locusts", "famine", "storm", "fire")
EVENTS = Form(
    "events", "Events", "descr_events.txt", r"^event\s+(\S+(?:\s+\S+)?)", "event\t{}",
    "Dated events of the campaign. An entry's name is its kind and its label: historic gunpowder_discovered.", (
        F("date", "Years after the campaign's start; with a second number, some time between the two (then summer or "
          "winter may follow).", ("year", "until", "season"), (1, 2, 3), (0, 1), required=True, layout="words"),
        F("winter", "The event comes in winter.", games=REX, layout="flag"),
        F("position", "Map tile where it happens. A plague, volcano or other disaster needs exactly one tile for each "
          "place.", ("x", "y"), (2,), (0, 1), repeat=True, layout="words"),
        F("region", "Region where it happens.", repeat=True, refers="regions"),
        F("scale", "Size of the disaster.", numeric=(0,)),
        F("movie", "Film shown with the event.", games=M2),
        F("factions", "Who gets the message: { all, } or factions and cultures, each with a comma, in { }.", games=M2),
    ), campaign=True, used=(("descr_mercenaries.txt", r"^unit\s.*\sevents\s*\{{[^}}]*\b{}\b"),))

DISASTERS = Form(
    "disasters", "Disasters", "descr_disasters.txt", r"^event\s+([^\s;]+)", "event\t\t{}",
    "Disasters that strike at random. Without a position, region or climate the engine picks from the whole map.", (
        F("frequency", "How often it comes, in years.", numeric=(0,), required=True),
        F("winter", "Only in winter.", choices=("true", "false")),
        F("summer", "Only in summer.", choices=("true", "false")),
        F("warning", "A warning comes a year before.", choices=("true", "false")),
        F("position", "A map tile where it can strike.", ("x", "y"), (2,), (0, 1), repeat=True, layout="words"),
        F("region", "A region where it can strike.", repeat=True),
        F("climate", "A climate where it can strike.", repeat=True),
        F("min_scale", "Smallest size, 1 to 6 tiles.", numeric=(0,)),
        F("max_scale", "Largest size, 1 to 6 tiles.", numeric=(0,)),
    ), campaign=True)

RELIGIONS = Form(
    "religions", "Religions", "descr_religions.txt", r"^(religions|religion\s+[^\s;]+)\s*$", "religion {}",
    "The religions of Medieval II. The entry religions lists them; each has an entry with its picture. Rome keeps its "
    "beliefs in descr_beliefs.txt, which has no form yet.", (
        F("religion", "A religion's name, in the list.", repeat=True),
        F("pip_path", "Its small picture, under data."),
    ), games=M2, braces=True, ordered=False,
    used=(("descr_sm_factions.txt", r"^religion\s+{}\s*$"), ("descr_regions.txt", r"\b{}\s+\d+"),
          ("descr_mercenaries.txt", r"\breligions\s*\{{[^}}]*\b{}\b"),
          ("export_descr_buildings.txt", r"\breligion\s+{}\b")))

_BASE = ("model", "ground")
_AGENT = ("card", "info picture", "second card", "cost", "turns", "people", "AI priority")


def _agent(name: str) -> F:
    return F(name, f"The {name}: its pictures in data/ui/<culture>/agents, cost, turns to train, people it takes from "
             "the settlement.", _AGENT, (6, 7), (3, 4, 5, 6), required=True, layout="words")


CULTURES = Form(
    "cultures", "Cultures", "descr_cultures.txt", r"^culture\s+([^\s;]+)", "culture\t\t\t\t{}",
    "How each culture's settlements, forts and ports look on the map, and what its agents cost.", (
        F("portrait_mapping", "The culture whose portraits it uses.", refers="cultures"),
        F("package_mapping", "The culture whose battlefield settlements it uses.", refers="cultures", games=M2),
        F("rebel_standard_index", "Which rebel banner it uses.", numeric=(0,)),
        *(F(f"{lv}/{k}", h, _BASE if k != "card" else (), layout="comma" if k != "card" else "", repeat=k == "wall")
          for lv in LEVELS for k, h in (
              ("normal", "The settlement's model on the map, then the ground under it."),
              ("wall", "The model of its walls on the map, one line for each level of wall."),
              ("card", "Read past by the engine: the picture is found by its name."))),
        F("fort", "A fort's model, then the ground under it.", _BASE, layout="comma"),
        F("fort_cost", "Price of a fort.", numeric=(0,)),
        F("fort_wall", "The model of a fort's walls."),
        F("fishing_village", "The model of a port before it is built, then the ground under it.", _BASE,
          layout="comma"),
        F("port_land", "The land side of a port, one line for each level; a port_sea line must follow each.", _BASE,
          repeat=True, layout="comma"),
        F("port_sea", "The sea side of a port.", _BASE, repeat=True, layout="comma"),
        F("watchtower", "A watchtower's model, then the ground under it.", _BASE, layout="comma"),
        F("watchtower_cost", "Price of a watchtower.", numeric=(0,)),
        *(_agent(a) for a in ("spy", "assassin", "diplomat", "admiral")),
        *(F(a, _agent(a).help, _AGENT, (6, 7), (3, 4, 5, 6), layout="words", games=M2)
          for a in ("merchant", "priest")),
    ), used=(("descr_sm_factions.txt", r"^culture\s+{}\s*$"),
             ("descr_cultures.txt", r"^(?:portrait|package)_mapping\s+{}\s*$")))

RESOURCES = Form(
    "resources", "Resources", "descr_sm_resources.txt", r"^type\s+([^\s;]+)", "type\t\t\t\t{}",
    "The trade goods that lie on the campaign map.", (
        F("trade_value", "Worth in trade. 0: can't be traded.", numeric=(0,), required=True),
        F("item", "Its model on the map.", required=True),
        F("icon", "Its picture, from the mod's folder.", required=True),
        F("has_mine", "A mine can be dug on it.", layout="flag"),
        F("is_slave", "It is the slaves resource.", layout="flag"),
        F("localised_name", "Text key of its name."),
        F("localised_tooltip", "Text key of its tooltip."),
    ), used=(("descr_strat.txt", r"^resource\s+{}\s*,"),
             ("export_descr_buildings.txt", r"\bresource\s+{}\b")))

GUILDS = Form(
    "guilds", "Guilds", "export_descr_guilds.txt", r"^Guild\s+([^\s;]+)", "Guild {}",
    "The guilds that ask for a house in a settlement. The triggers after them, which give the points, stay as they "
    "are.", (
        F("building", "Its building, from export_descr_buildings.txt.", required=True, refers="buildings"),
        F("exclude", "Guilds that can't be in the same settlement.", layout="list", refers="guilds"),
        F("levels", "Points for a guild house, a master's house and the headquarters.",
          ("house", "master", "headquarters"), (1, 2, 3), (0, 1, 2), layout="words"),
        F("resource", "Points for a resource in the region: number, then the resource.", ("points", "resource"), (1, 2),
          (0,), repeat=True, layout="words"),
    ), games=M2, until=r"^Trigger\s", used=(("export_descr_guilds.txt", r"^(?:exclude\s.*\b{0}\b|Guild\s+\w+\s+{0}\b)"),))

NAMES = Form(
    "names", "Names", "descr_names.txt", r"^faction:\s*(.+?)\s*$", "faction: {}",
    "The names each faction's people can have. Medieval II also needs each one in text/names.txt.", (
        F("characters", "A man's first name.", repeat=True),
        F("surnames", "A family name.", repeat=True),
        F("women", "A woman's name.", repeat=True),
        F("settlements", "Not used by the engine's lists of people.", repeat=True),
    ), ordered=False)

FORMS: Dict[str, Form] = {f.key: f for f in (MERCENARIES, REBELS, EVENTS, RELIGIONS, CULTURES, MOUNTS, RESOURCES,
                                             NAMES, GUILDS, DISASTERS)}
SECTIONED = ("names",)                          # entries made of headed lists of names
MERC_KEYS = ("exp", "armour", "weapon_lvl", "cost", "replenish", "max", "initial", "restrict", "start_year",
             "end_year", "religions", "crusading", "events")
MERC_NEEDED = ("exp", "cost", "replenish", "max", "initial")
REBEL_KEYS = ("soldiers", "armour", "weapon_lvl", "exp")
EVENT_KINDS = _EVENTS
