"""The simulator's picture of a campaign, built from a mod's files."""
from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass, field
import math
from typing import Dict, List, Optional, Set, Tuple

from ..formats.strat import Campaign, pair
from ..formats.tga import TgaError, read_tga
from ..formats.text import read_text
from ..formats.units import UnitType
from ..games import GameProfile
from ..mod import Mod, ModError
from . import data as D
from .config import SimConfig

AGENTS_WITH_ARMIES = ("named character", "general")
AGENT_KINDS = ("spy", "assassin", "diplomat", "merchant", "priest", "princess", "heretic", "witch", "inquisitor")
#: agents each game's settlements can train when export_descr_buildings.txt doesn't say
DEFAULT_AGENTS = {"m2ex": ("spy", "assassin", "diplomat", "merchant", "priest"), "rex": ("spy", "assassin", "diplomat")}
MARKERS = {(0, 0, 0), (255, 255, 255)}


@dataclass
class Unit:
    type: str
    stats: UnitType
    soldiers: int
    full: int
    exp: int = 0
    merc: bool = False


@dataclass
class Character:
    id: int
    name: str
    faction: str
    kind: str                       # family, general, admiral, or an agent kind
    sex: str = "male"
    age: float = 30.0
    alive: bool = True
    role: str = ""                  # leader, heir or ""
    region: Optional[str] = None    # None: off the map (family at court, children)
    attrs: Dict[str, int] = field(default_factory=dict)
    spouse: Optional[int] = None
    father: Optional[int] = None
    children: int = 0

    def a(self, name: str) -> int:
        return self.attrs.get(name, 0)

    @property
    def family(self) -> bool:
        return self.kind == "family"


@dataclass
class Fleet:
    id: int
    faction: str
    sea: int                        # sea area (a connected body of water on the map)
    ships: List[Unit] = field(default_factory=list)
    admiral: Optional[int] = None


@dataclass
class RegionState:
    name: str
    settlement: str
    owner: str
    level: int = 0
    castle: bool = False
    population: int = 0
    farm_level: int = 0
    resources: int = 0
    buildings: int = 0
    neighbours: Set[str] = field(default_factory=set)
    forces: Dict[str, List[Unit]] = field(default_factory=dict)
    # the parts added in 0.6
    resource_names: Set[str] = field(default_factory=set)
    creator: str = ""               # the faction whose people live here (settlement faction_creator / descr_regions)
    culture: str = ""
    religions: Dict[str, float] = field(default_factory=dict)
    named: Dict[str, int] = field(default_factory=dict)      # building chain -> level index (export_descr_buildings)
    building: Optional[Tuple[str, int, int]] = None          # chain, level index, turns left
    pools: Dict[str, float] = field(default_factory=dict)    # unit type -> recruit-pool points (M2EX)
    chars: Dict[str, List[Character]] = field(default_factory=dict)
    sea_neighbours: Dict[str, int] = field(default_factory=dict)   # region -> sea area it is reached over
    seas: Set[int] = field(default_factory=set)
    fort: str = ""                  # faction that holds a fort here
    order: float = 1.0              # last turn's public order (1 = content)
    taken_turn: int = -100
    occupied: bool = False          # an enemy army stands in the region: no tax this turn


@dataclass
class FactionState:
    name: str
    money: int = 0
    kings_purse: int = 0
    ai_military: str = ""
    ai_label: str = ""            # descr_strat's ai_label (M2EX), for the part "cai"
    alive: bool = True
    eliminated_turn: Optional[int] = None
    income: int = 0               # last turn's, before upkeep
    upkeep: int = 0
    # the parts added in 0.6
    culture: str = ""
    religion: str = ""
    superfaction: str = ""
    flags: Set[str] = field(default_factory=set)   # dead_until_emerged, re_emergent, dead_until_resurrected ...
    court: List[Character] = field(default_factory=list)   # family off the map
    has_family: bool = False
    papal: float = 0.5
    excommunicated: bool = False
    senate: float = 0.5
    civil_war: bool = False
    horde: bool = False
    hordes_formed: int = 0
    capital: str = ""
    missions: List[dict] = field(default_factory=list)
    gone: str = ""                # why it left the campaign
    emerged_turn: Optional[int] = None
    was_alive: bool = False
    cai: Dict[str, float] = field(default_factory=dict)   # 0.8.1: campaign AI label factors
    cai_label: str = ""


@dataclass
class World:
    game: GameProfile
    campaign: str
    start_year: float
    start_season: str
    end_year: Optional[float]
    years_per_turn: float
    unit_cost_mult: float
    unit_upkeep_mult: float
    building_cost_mult: float
    factions: Dict[str, FactionState]
    regions: Dict[str, RegionState]
    relations: Dict[Tuple[str, str], str]
    unit_types: Dict[str, UnitType]
    rosters: Dict[str, List[UnitType]]
    assumptions: List[str] = field(default_factory=list)
    # the parts added in 0.6
    info: Dict[str, D.FactionInfo] = field(default_factory=dict)
    religion_names: List[str] = field(default_factory=list)
    db: Dict[str, object] = field(default_factory=dict)        # descr_campaign_db.xml
    caps: Dict[str, str] = field(default_factory=dict)         # descr_caps_ex.txt
    traits: Dict[str, D.TraitDef] = field(default_factory=dict)
    chains: Dict[str, D.BuildingChain] = field(default_factory=dict)
    merc_pools: List[dict] = field(default_factory=list)
    region_pools: Dict[str, List[int]] = field(default_factory=dict)
    mission_reward: int = 0
    script: Optional[D.ScriptReading] = None
    script_files: List[str] = field(default_factory=list)      # Squirrel files found (not run)
    characters: Dict[int, Character] = field(default_factory=dict)
    fleets: List[Fleet] = field(default_factory=list)
    ship_rosters: Dict[str, List[UnitType]] = field(default_factory=dict)
    attitude: Dict[Tuple[str, str], float] = field(default_factory=dict)   # a's view of b, -1 .. 1
    trade: Set[Tuple[str, str]] = field(default_factory=set)
    vassals: Dict[str, str] = field(default_factory=dict)      # subject -> overlord
    war_since: Dict[Tuple[str, str], int] = field(default_factory=dict)
    pope: str = ""                                             # the papal faction, if any
    parts: Dict[str, str] = field(default_factory=dict)        # part -> "on", "off" or why it can't run
    grid_info: Optional["Shared"] = None
    next_id: int = 1
    # the campaign AI (part "cai"): faction -> its label as plain data, the label file's globals, name orders
    labels: Dict[str, dict] = field(default_factory=dict)
    cai_globals: Dict[str, object] = field(default_factory=dict)
    cai_orders: object = None
    cai_file: str = ""

    @property
    def rebels(self) -> str:
        return self.game.rebel_faction

    def relation(self, a: str, b: str) -> str:
        if a == b:
            return "self"
        if self.rebels in (a, b):
            return "war"
        return self.relations.get(pair(a, b), "neutral")

    def owned(self, faction: str) -> List[RegionState]:
        return [r for r in self.regions.values() if r.owner == faction]

    def on(self, part: str) -> bool:
        return self.parts.get(part, "").startswith("on")

    def db_num(self, key: str, default: float) -> float:
        v = self.db.get(key)
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else default

    def new_id(self) -> int:
        self.next_id += 1
        return self.next_id - 1


class Shared(dict):
    """The map grid and sea lookups, shared by the copies of a world in a batch."""

    def __deepcopy__(self, memo):
        return self


# -- the map -------------------------------------------------------------------------
def adjacency_from_map(path, colours: Dict[Tuple[int, int, int], str]):
    """Which regions touch on land, and the region under each tile, from map_regions.tga."""
    links, grid, w, h, _ = read_map(path, colours)
    return links, grid, w, h


def read_map(path, colours: Dict[Tuple[int, int, int], str]):
    img = read_tga(path)
    w, h, rgb = img.width, img.height, img.rgb
    index = {bytes(c): n for c, n in colours.items()}
    grid: List[Optional[str]] = [None] * (w * h)
    other: Counter = Counter()
    for i in range(w * h):
        c = rgb[i * 3:i * 3 + 3]
        g = index.get(c)
        grid[i] = g
        if g is None:
            other[c] += 1
    links: Set[Tuple[str, str]] = set()
    for y in range(h):
        row = y * w
        for x in range(w):
            a = grid[row + x]
            if a is None:
                continue
            if x + 1 < w:
                b = grid[row + x + 1]
                if b is not None and b != a:
                    links.add(pair(a, b))
            if y + 1 < h:
                b = grid[row + w + x]
                if b is not None and b != a:
                    links.add(pair(a, b))
    sea = None
    for c, _n in other.most_common():
        if tuple(c) not in MARKERS:
            sea = c
            break
    return links, grid, w, h, {"rgb": rgb, "sea": sea}


def region_at(grid, w: int, h: int, x: int, y: int, regions, radius: int = 3) -> Optional[str]:
    """The region under a descr_strat position (y counts up from the bottom). A
    settlement or port marker has no region colour, so the nearest tiles decide."""
    if grid is None:
        return None
    for rad in range(radius + 1):
        seen: Counter = Counter()
        for dy in range(-rad, rad + 1):
            for dx in range(-rad, rad + 1):
                if rad and max(abs(dx), abs(dy)) != rad:
                    continue
                X, Y = x + dx, y + dy
                if 0 <= X < w and 0 <= Y < h:
                    g = grid[(h - 1 - Y) * w + X]
                    if g in regions:
                        seen[g] += 1
        if seen:
            return sorted(seen.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    return None


def _around(i: int, W: int, H: int):
    x, y = i % W, i // W
    if x:
        yield i - 1
    if x + 1 < W:
        yield i + 1
    if y:
        yield i - W
    if y + 1 < H:
        yield i + W


def sea_graph(grid, w: int, h: int, extra: dict, regions: Dict[str, RegionState], cfg: SimConfig):
    """Sea areas, the regions on each one's coast, and which coasts lie within
    reach of each other by sea. Read from map_regions.tga at 1/k scale on big
    maps. Returns (links {(a, b): sea}, cell size k, sea cell lookup)."""
    sea_rgb = extra.get("sea")
    if sea_rgb is None:
        return {}, 1, None
    rgb = extra["rgb"]
    k = max(1, math.ceil(max(w, h) / cfg.sea_grid_max))
    W, H = (w + k - 1) // k, (h + k - 1) // k
    names = sorted(regions)
    idx = {n: i for i, n in enumerate(names)}
    cell = [-2] * (W * H)                     # -2 neither, -1 sea, >= 0 region index
    for Y in range(H):
        y = min(h - 1, Y * k + k // 2)
        for X in range(W):
            x = min(w - 1, X * k + k // 2)
            i = y * w + x
            g = grid[i]
            if g is not None:
                cell[Y * W + X] = idx.get(g, -2)
            elif rgb[i * 3:i * 3 + 3] == sea_rgb:
                cell[Y * W + X] = -1
    # sea areas
    area = [-1] * (W * H)
    n_areas = 0
    for start in range(W * H):
        if cell[start] != -1 or area[start] != -1:
            continue
        area[start] = n_areas
        q = deque([start])
        while q:
            i = q.popleft()
            for j in _around(i, W, H):
                if cell[j] == -1 and area[j] == -1:
                    area[j] = n_areas
                    q.append(j)
        n_areas += 1
    # each sea cell's nearest coast, and where two coasts' waters meet
    reach = max(1, int(cfg.sea_range * max(w, h) / k))
    owner = [-1] * (W * H)
    dist = [0] * (W * H)
    q = deque()
    for i in range(W * H):
        if cell[i] != -1:
            continue
        for j in _around(i, W, H):
            if cell[j] >= 0:
                if owner[i] == -1 or cell[j] < owner[i]:
                    owner[i] = cell[j]
                regions[names[cell[j]]].seas.add(area[i])
        if owner[i] != -1:
            q.append(i)
    best: Dict[Tuple[int, int], int] = {}
    while q:
        i = q.popleft()
        for j in _around(i, W, H):
            if cell[j] != -1:
                continue
            if owner[j] == -1:
                if dist[i] + 1 <= reach:
                    owner[j], dist[j] = owner[i], dist[i] + 1
                    q.append(j)
            elif owner[j] != owner[i]:
                a, b = sorted((owner[i], owner[j]))
                d = dist[i] + dist[j] + 1
                if d <= reach and d < best.get((a, b), 1 << 30):
                    best[(a, b)] = d
    links = {}
    for (a, b), _d in best.items():
        ra, rb = regions[names[a]], regions[names[b]]
        common = ra.seas & rb.seas
        if common:
            links[(names[a], names[b])] = min(common)
    return links, k, (cell, area, W, H)


def sea_at(lookup, k: int, w: int, h: int, x: int, y: int, radius: int = 6) -> Optional[int]:
    """The sea area under (or nearest to) a descr_strat position."""
    if lookup is None:
        return None
    _cell, area, W, H = lookup
    X, Y = x // k, (h - 1 - y) // k
    for rad in range(radius + 1):
        for dy in range(-rad, rad + 1):
            for dx in range(-rad, rad + 1):
                xx, yy = X + dx, Y + dy
                if 0 <= xx < W and 0 <= yy < H and area[yy * W + xx] >= 0:
                    return area[yy * W + xx]
    return None


def _generic(cfg: SimConfig) -> UnitType:
    g = cfg.generic_unit
    return UnitType(type="(generic unit)", soldiers=g["soldiers"], attack=g["attack"], charge=g["charge"],
                    armour=g["armour"], defence=g["defence"], shield=g["shield"], hit_points=g["hit_points"],
                    morale=g["morale"], cost=g["cost"], upkeep=g["upkeep"], owners=["all"])


def _read(mod: Mod, name: str, campaign: Optional[str] = None):
    p = mod.campaign_file(campaign, name) if campaign else mod.data_file(name)
    return (read_text(p), p) if p else (None, None)


def char_attrs(world: World, traits_line: str) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for name, points in D.parse_character_traits(traits_line).items():
        t = world.traits.get(name)
        if t:
            for k, v in t.effects(points).items():
                out[k] = out.get(k, 0) + v
    return out


def build_world(mod: Mod, campaign: Optional[str] = None, game: Optional[str] = None,
                cfg: Optional[SimConfig] = None, adjacency: str = "auto",
                links: Optional[List[List[str]]] = None) -> World:
    """Read a mod into a World.

    adjacency: "auto" reads map_regions.tga and fails without it; "complete"
    treats every region as next to every other (a last resort, and said so in
    the result). links, a list of [region, region] pairs, replaces both.
    """
    cfg = cfg or SimConfig()
    campaign = campaign or mod.default_campaign()
    profile = mod.game(game, campaign)
    strat: Campaign = mod.strat(campaign)
    notes: List[str] = []
    if strat.game_guess and strat.game_guess != profile.id:
        notes.append(f"descr_strat.txt reads as {strat.game_guess} but the run is for {profile.id}")

    unit_types = mod.units()
    generic = _generic(cfg)
    if not unit_types:
        notes.append("no export_descr_unit.txt found: every unit uses the generic unit's values")

    level_names = [n for n, _ in profile.settlement_levels]
    region_info = {r.name: r for r in mod.regions(campaign)}
    if not region_info:
        notes.append("no descr_regions.txt found: regions come from descr_strat.txt alone, without farms or resources")

    # -- the other files -------------------------------------------------------------
    text, _p = _read(mod, "descr_sm_factions.txt")
    info = D.parse_sm_factions(text) if text else {}
    text, _p = _read(mod, "descr_religions.txt")
    religion_names = D.parse_religions(text) if text else []
    text, _p = _read(mod, "descr_campaign_db.xml")
    db = D.parse_campaign_db(text) if text else {}
    text, _p = _read(mod, "descr_caps_ex.txt")
    caps = D.parse_caps(text) if text else {}
    text, _p = _read(mod, "export_descr_character_traits.txt")
    traits = D.parse_traits(text) if text else {}
    text, _p = _read(mod, "export_descr_buildings.txt")
    chains = D.parse_buildings(text) if text else {}
    text, _p = _read(mod, "descr_mercenaries.txt", campaign)
    mercs = D.parse_mercenaries(text) if text else []
    text, _p = _read(mod, "descr_missions.txt")
    money = sorted(D.parse_mission_money(text)) if text else []
    script = None
    if strat.script:
        p = mod.campaign_file(campaign, strat.script.replace("\\", "/").split("/")[-1]) or mod.find(strat.script)
        if p:
            script = D.parse_campaign_script(read_text(p))
    squirrel = []
    for d in mod.data_dirs[:1]:
        for folder in (d / "script", d.parent / "script"):
            if folder.is_dir():
                squirrel += sorted(str(p.relative_to(folder)) for p in folder.rglob("*.nut"))

    factions: Dict[str, FactionState] = {}
    regions: Dict[str, RegionState] = {}
    for f in strat.factions:
        fi = info.get(f.name.lower())
        factions[f.name] = FactionState(
            name=f.name, money=f.denari, kings_purse=f.kings_purse, ai_military=f.ai_military.lower(),
            ai_label=(f.ai_label or "").strip(),
            culture=fi.culture if fi else "", religion=fi.religion if fi else "", superfaction=f.superfaction.lower(),
            flags={x.split()[0].lower() for x in f.flags})
        for s in f.settlements:
            if s.region in regions:
                notes.append(f"region {s.region} has two settlements in descr_strat.txt: the first is used")
                continue
            ri = region_info.get(s.region)
            if region_info and ri is None:
                notes.append(f"settlement region {s.region} is not in descr_regions.txt")
            level = level_names.index(s.level) if s.level in level_names else 0
            if s.level not in level_names:
                notes.append(f"unknown settlement level {s.level!r} in {s.region}: treated as {level_names[0]}")
            creator = (s.creator or (ri.creator if ri else "") or f.name).lower()
            ci = info.get(creator)
            regions[s.region] = RegionState(
                name=s.region, settlement=ri.settlement if ri else s.region, owner=f.name, level=level,
                castle=s.castle, population=s.population, buildings=len(s.buildings),
                farm_level=ri.farm_level if ri else 0, resources=len(ri.resources) if ri else 0,
                resource_names={x.lower() for x in ri.resources} if ri else set(),
                creator=creator, culture=ci.culture if ci else (fi.culture if fi else ""),
                religions=D.parse_region_religions(ri.religions) if ri else {})
            r = regions[s.region]
            for chain, lvl in s.buildings:
                ch = chains.get(chain.lower())
                if ch:
                    names = [lv.name for lv in ch.levels]
                    if lvl.lower() in names:
                        r.named[ch.name] = max(r.named.get(ch.name, -1), names.index(lvl.lower()))
    if profile.rebel_faction not in factions:
        factions[profile.rebel_faction] = FactionState(name=profile.rebel_faction)
    unowned = [n for n in region_info if n not in regions]
    if unowned:
        notes.append(f"{len(unowned)} regions in descr_regions.txt have no settlement in descr_strat.txt and are left out")

    # adjacency and the tile grid
    grid = None
    extra: dict = {}
    width = height = 0
    if links is not None:
        pairs = {pair(a, b) for a, b in links}
        notes.append("region links were supplied by the caller")
    else:
        map_path = mod.campaign_file(campaign, "map_regions.tga") if region_info else None
        if map_path:
            try:
                pairs, grid, width, height, extra = read_map(map_path, {r.rgb: r.name for r in region_info.values()})
            except TgaError as e:
                raise ModError(str(e))
            notes.append("regions touch where their colours touch in map_regions.tga")
        elif adjacency == "complete":
            names = sorted(regions)
            pairs = {(a, b) for i, a in enumerate(names) for b in names[i + 1:]}
            notes.append("no map_regions.tga: every region is treated as next to every other, so results show "
                         "strength only, not geography")
        else:
            raise ModError("no map_regions.tga (with its descr_regions.txt) found for this campaign. Pass a base "
                           "data folder that has them, supply region links, or use adjacency 'complete'.")
    for a, b in pairs:
        if a in regions and b in regions:
            regions[a].neighbours.add(b)
            regions[b].neighbours.add(a)

    world = World(game=profile, campaign=strat.name or campaign,
                  start_year=strat.start_year if strat.start_year is not None else 0.0,
                  start_season=strat.start_season, end_year=strat.end_year, years_per_turn=1.0,
                  unit_cost_mult=strat.multipliers.get("unit_cost_multiplier", 1.0),
                  unit_upkeep_mult=strat.multipliers.get("unit_upkeep_multiplier", 1.0),
                  building_cost_mult=strat.multipliers.get("building_cost_multiplier", 1.0),
                  factions=factions, regions=regions, relations=dict(strat.relations), unit_types=unit_types,
                  rosters={}, info=info, religion_names=religion_names, db=db, caps=caps, traits=traits,
                  chains=chains, script=script, script_files=squirrel)
    for name, on in cfg.parts.items():
        world.parts[name] = "on" if on else "off"
    _read_labels(world, mod, profile, notes)

    # -- characters --------------------------------------------------------------------
    unknown_units: Set[str] = set()
    off_map = 0
    fleets_raw: List[tuple] = []
    by_name: Dict[Tuple[str, str], Character] = {}

    def stand(where: str, faction: str, units) -> None:
        stack = regions[where].forces.setdefault(faction, [])
        for u in units:
            stt = unit_types.get(u.type)
            if stt is None:
                if unit_types:
                    unknown_units.add(u.type)
                stt = generic
            if stt.is_ship:
                continue
            men = u.soldiers if u.soldiers is not None else max(1, round(stt.soldiers * cfg.unit_scale))
            stack.append(Unit(type=u.type, stats=stt, soldiers=men, full=men, exp=u.exp))
        if not stack:
            del regions[where].forces[faction]

    for f in strat.factions:
        for s in f.settlements:
            if s.garrison and s.region in regions and regions[s.region].owner == f.name:
                stand(s.region, f.name, s.garrison)
        st = factions[f.name]
        home = f.settlements[0].region if f.settlements and f.settlements[0].region in regions else None
        st.capital = home or ""
        fi = info.get(f.name.lower())
        for ch in f.characters:
            where = region_at(grid, width, height, ch.x, ch.y, regions) if grid is not None else None
            if where is None:
                if grid is not None and ch.kind in AGENTS_WITH_ARMIES and ch.units:
                    off_map += 1
                where = home
            kind = {"named character": "family"}.get(ch.kind, ch.kind)
            if kind not in ("family", "general", "admiral") + AGENT_KINDS:
                kind = "general"
            c = Character(id=world.new_id(), name=ch.name, faction=f.name, kind=kind,
                          sex=ch.sex or ("female" if kind in ("princess", "witch") else "male"),
                          age=float(ch.age if ch.age is not None else 30), role=ch.role, region=where,
                          attrs=char_attrs(world, ch.traits))
            world.characters[c.id] = c
            by_name.setdefault((f.name, ch.name.lower()), c)
            if kind == "admiral":
                ships = []
                for u in ch.units:
                    stt = unit_types.get(u.type) or generic
                    men = u.soldiers if u.soldiers is not None else max(1, round(stt.soldiers * cfg.unit_scale))
                    ships.append(Unit(type=u.type, stats=stt, soldiers=men, full=men, exp=u.exp))
                fleets_raw.append((f.name, ch.x, ch.y, ships, c))
                c.region = None
                continue
            if where is not None:
                regions[where].chars.setdefault(f.name, []).append(c)
            else:
                c.region = None
                st.court.append(c)
            if ch.kind not in AGENTS_WITH_ARMIES or not ch.units or where is None:
                continue
            stand(where, f.name, ch.units)
        for rec in f.records:
            if not rec.alive:
                continue
            c = Character(id=world.new_id(), name=rec.name, faction=f.name, kind="family", sex=rec.sex or "male",
                          age=float(rec.age if rec.age is not None else 20), region=None)
            world.characters[c.id] = c
            st.court.append(c)
            by_name.setdefault((f.name, rec.name.lower()), c)
        for rel in f.relatives:
            father = by_name.get((f.name, rel[0].lower()))
            wife = by_name.get((f.name, rel[1].lower())) if len(rel) > 1 else None
            if father and wife:
                father.spouse, wife.spouse = wife.id, father.id
            for child in rel[2:]:
                c = by_name.get((f.name, child.lower()))
                if c and father:
                    c.father = father.id
                    father.children += 1
        st.has_family = any(c.family for c in world.characters.values() if c.faction == f.name) and \
            (fi.has_family_tree if fi else True)
    if unknown_units:
        notes.append(f"{len(unknown_units)} unit types in descr_strat.txt are not in export_descr_unit.txt and use "
                     "generic values: " + ", ".join(sorted(unknown_units)[:8]))
    if off_map:
        notes.append(f"{off_map} armies stand on a tile outside any settled region (sea, a marker or an unsettled "
                     "region) and start at their faction's first settlement")
    if grid is None:
        notes.append("armies start at their faction's first settlement, as there is no map to place them on")

    # -- rosters -------------------------------------------------------------------------
    rosters: Dict[str, List[UnitType]] = {}
    ships: Dict[str, List[UnitType]] = {}
    for name in factions:
        fi = info.get(name.lower())
        tags = {name.lower(), "all"} | ({fi.culture} if fi and fi.culture else set())
        own = [u for u in unit_types.values()
               if u.cost > 0 and tags & set(u.owners) and "general_unit" not in u.attributes]
        rosters[name] = sorted((u for u in own if not u.is_ship), key=lambda u: u.cost) or [generic]
        ships[name] = sorted((u for u in own if u.is_ship), key=lambda u: u.cost)
    world.rosters, world.ship_rosters = rosters, ships

    if strat.timescale is None and strat.turns_per_year is None:
        notes.append(f"descr_strat.txt sets no timescale: {profile.default_years_per_turn} years pass per turn")
    world.years_per_turn = (1.0 / strat.turns_per_year if strat.turns_per_year
                            else strat.timescale if strat.timescale else profile.default_years_per_turn)

    _setup_parts(world, strat, cfg, notes, grid, width, height, extra, fleets_raw, mercs, money)
    if world.on("cai_scale"):
        if world.on("cai"):
            world.parts["cai_scale"] = "off: the part cai decides wars and peace from the labels (turn cai off to use this)"
        else:
            from .cai_bridge import apply as _cai_apply
            _cai_apply(world, strat, mod, notes)
    world.assumptions = notes + [f"descr_strat.txt: {p}" for p in strat.problems[:10]]
    return world


def _setup_parts(world: World, strat: Campaign, cfg: SimConfig, notes: List[str], grid, width, height, extra,
                 fleets_raw, mercs, money) -> None:
    w, parts = world, world.parts
    regions, factions = w.regions, w.factions
    m2 = w.game.id == "m2ex"

    def off(part: str, why: str) -> None:
        if parts.get(part) == "on":
            parts[part] = "off: " + why

    # family and traits
    if not any(f.has_family for f in factions.values()):
        off("family", "no named characters in descr_strat.txt")
    if w.traits:
        notes.append("traits are read from descr_strat.txt and export_descr_character_traits.txt; trait triggers are "
                     "not run: commanders gain command by winning battles and governors management by governing")
    elif any(c.kind != "family" or c.region for c in w.characters.values()):
        notes.append("no export_descr_character_traits.txt: characters start with no trait effects")
    # religion
    if m2:
        for r in regions.values():
            if not r.religions:
                r.religions = {factions[r.owner].religion or "none": 1.0}
        if not any(f.religion for f in factions.values()):
            off("religion", "no religions in descr_sm_factions.txt")
    else:
        for r in regions.values():
            r.religions = {}
        if parts.get("religion") == "on":
            parts["religion"] = "on (culture only: Rome has no religions)"
    # pope
    pope = next((n for n, fi in w.info.items() if fi.special == "papal_faction"), "")
    w.pope = next((f for f in factions if f.lower() == pope), "")
    if not m2:
        off("pope", "Rome has no pope")
    elif not w.pope:
        off("pope", "no papal_faction in descr_sm_factions.txt")
    else:
        prel = factions[w.pope].religion
        for (a, b, num, key) in strat.attitudes:
            if key == "faction_standings" and a == w.pope and b in factions:
                factions[b].papal = max(0.0, min(1.0, (num + 1) / 2))
        for f in factions.values():
            if f.religion != prel:
                f.papal = 0.0
    # campaign AI labels
    if not w.labels:
        off("cai", "no descr_campaign_ai_db_ex.xml labels" if m2 else "Rome keeps its campaign AI in the engine")
    # senate
    supers = {f.superfaction for f in factions.values() if f.superfaction}
    if m2 or not supers:
        off("senate", "no superfaction in descr_strat.txt" if not m2 else "Medieval II has no senate")
    # attitude and vassals
    for (a, b, num, key) in strat.attitudes:
        if a in factions and b in factions:
            val = num if key == "faction_standings" else 1.0 - num / 300.0
            w.attitude[(a, b)] = max(-1.0, min(1.0, val))
    for sub, over in strat.vassals.items():
        if sub in factions and over in factions:
            w.vassals[sub] = over
    # forts
    for fort in strat.forts:
        g = region_at(grid, width, height, fort.x, fort.y, regions) if grid is not None else None
        if g and fort.faction in factions:
            regions[g].fort = fort.faction
    if strat.forts and grid is None:
        notes.append("forts are left out: there is no map to place them on")
    # buildings by name
    if not w.chains:
        off("buildings", "no export_descr_buildings.txt")
    # mercenaries
    if not mercs:
        off("mercenaries", "no descr_mercenaries.txt")
    for pool in mercs:
        entries = [{"e": e, "n": float(e.initial)} for e in pool.units]
        w.merc_pools.append({"name": pool.name, "units": entries})
        for rname in pool.regions:
            w.region_pools.setdefault(rname, []).append(len(w.merc_pools) - 1)
    w.mission_reward = money[len(money) // 2] if money else 0
    # hordes
    if not any(fi.horde.get("min_units", 0) > 0 for fi in w.info.values()):
        off("hordes", "no horde lines in descr_sm_factions.txt")
    # fleets
    if grid is not None:
        w.grid_info = Shared(grid=grid, w=width, h=height)
    if grid is None:
        off("fleets", "no map to find the seas on")
    elif parts.get("fleets") == "on":
        links, k, lookup = sea_graph(grid, width, height, extra, regions, cfg)
        w.grid_info.update(k=k, lookup=lookup)
        for (a, b), sea in links.items():
            regions[a].sea_neighbours[b] = sea
            regions[b].sea_neighbours[a] = sea
        notes.append(f"fleets: {len(links)} sea crossings between coasts within {cfg.sea_range:.0%} of the map's "
                     "width" + (f", the seas read from the map at 1/{k} scale" if k > 1 else ""))
        for fac, x, y, units, adm in fleets_raw:
            sea = sea_at(lookup, k, width, height, x, y)
            if sea is None:
                coast = [r for r in regions.values() if r.owner == fac and r.seas]
                sea = min(coast[0].seas) if coast else None
            if sea is None or not units:
                continue
            w.fleets.append(Fleet(id=w.new_id(), faction=fac, sea=sea, ships=units, admiral=adm.id))
    # campaign script
    if w.script is None:
        off("script", "no campaign script" if not strat.script else f"{strat.script} not found")
        if strat.script:
            notes.append(f"the campaign script ({strat.script}) is named in descr_strat.txt but not found, so none "
                         "of it is run: its spawns, money and events are missing")
    else:
        sc = w.script
        notes.append(f"campaign script: {len(sc.monitors)} monitors and {len(sc.start)} opening lines are run; "
                     f"{sc.player_only} blocks that need a player, {sc.not_understood} with conditions the model "
                     f"can't test and {sc.no_effect} that change nothing the model tracks are skipped")
    if w.script_files:
        notes.append(f"{len(w.script_files)} Squirrel script files (.nut) are not run")
    # caps
    if D.truthy(w.caps.get("outside_family_succession")):
        notes.append("descr_caps_ex.txt: outside_family_succession is on, so a general can take the crown")
    if D.truthy(w.caps.get("ai_disband_when_broke")):
        notes.append("descr_caps_ex.txt: ai_disband_when_broke is on, so a broke faction disbands up to three "
                     "units a turn, mercenaries first")
    if not w.db:
        notes.append("no descr_campaign_db.xml: family ages, conversion, revolt and agent chances use the model's "
                     "defaults")
    off_parts = [f"{k} ({v[5:]})" for k, v in parts.items() if v.startswith("off: ")]
    if off_parts:
        notes.append("parts that can't run for this mod: " + ", ".join(off_parts))
    switched = [k for k, v in parts.items() if v == "off"]
    if switched:
        notes.append("parts switched off in the settings: " + ", ".join(switched))


def _read_labels(world: World, mod: Mod, profile: GameProfile, notes: List[str]) -> None:
    """Each faction's campaign AI label from descr_campaign_ai_db_ex.xml (M2EX reads only that file)."""
    if profile.id != "m2ex" or world.parts.get("cai") != "on":
        return
    from ..ai import cai, cai_eval
    p = mod.find("descr_campaign_ai_db_ex.xml")
    if not p:
        return
    try:
        db = cai.read(p)
    except Exception as ex:          # a file the engine would also stumble on: say so, run without
        notes.append(f"descr_campaign_ai_db_ex.xml could not be read ({ex}): wars use the flat war chance")
        return
    names = {lb.name: lb for lb in db.labels}
    if not names:
        return
    dicts: Dict[str, dict] = {}
    world.cai_globals = {k: g.value for k, g in db.globals.items()}
    text, _p = _read(mod, "descr_sm_factions.txt")
    rtext, _p = _read(mod, "descr_religions.txt")
    world.cai_orders = cai_eval.Orders(cai.faction_order(text), cai.religion_order(rtext))
    world.cai_file = mod.rel(p)
    missing: Dict[str, List[str]] = {}
    for f in world.factions.values():
        lab = f.ai_label or "default"
        if lab not in names:
            missing.setdefault(lab, []).append(f.name)
            lab = "default" if "default" in names else None
        if lab is None:
            continue
        if lab not in dicts:
            dicts[lab] = cai.label_dict(names[lab])
        world.labels[f.name] = dicts[lab]
    used = sorted(set(f.ai_label or "default" for f in world.factions.values()))
    notes.append(f"campaign AI: {len(world.labels)} factions decide wars by their label in "
                 f"descr_campaign_ai_db_ex.xml ({', '.join(used[:8])}{' ...' if len(used) > 8 else ''}); "
                 "script commands that switch labels (link_faction_ai) are not run")
    for lab, facs in sorted(missing.items()):
        notes.append(f"campaign AI: label {lab} (given to {', '.join(facs[:4])}) is not in the file: default used")
