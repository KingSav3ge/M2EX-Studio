// ============================================================================
// nomad_horde.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Steppe factions that lose their last town become roaming hordes instead of dying, using the engine's own
// Barbarian Invasion horde code (FactionRecord.canHorde and the horde_* sizes, UnitType.canHorde). Limits: hordes per
// faction, turns per horde, no horde for the player unless allowed, an exclude list. Spawns a horde army if none is left
// in the field, and nudges an idle horde at the weakest town in reach.
//
// SETTINGS
//   DATA: rebels (the rebel faction name), factions, exclude (slots another script borrows), spawn_age, units (unit types a horde army is topped up with), flag_units (types no
//   settled faction owns; only these are flagged as horde units), horde sizes, max_rebirths, max_turns, nudge. start_dry true logs only.
//   For a permanent switch you may also add can_horde and horde_* lines to descr_sm_factions; this script does not need them.
//
// nomad horde - a steppe faction that loses its last town becomes a roaming horde instead of dying,
// then settles again when it takes a town. Built on the engine's own horde system (the Barbarian Invasion
// code that Medieval II still carries): this module switches it on per faction and adds limits and a nudge.
//
// What it does:
//   1. On every campaign load it sets the descr_sm_factions horde switch (FactionRecord.canHorde) and the horde
//      size for each faction in DATA.factions. It marks as horde units (UnitType.canHorde) only DATA.flag_units:
//      units that no faction outside DATA.factions owns. Flagging a unit that a settled faction (or the rebels) also
//      owns makes the engine log one "[fatal] unit_db.cpp ... horde unit has been assigned to a non-hording faction"
//      assert per owner, so shared units are never flagged. The engine keeps none of this in the save, so it is set
//      again on each load. Horde composition otherwise comes from the engine (descr_sm_factions horde_unit lines).
//   2. The engine does the rest: when such a faction loses its last settlement it turns into a horde
//      (Faction.isHorde), its strategy AI picks a target region, and the horde settles when it takes a town.
//   3. Limits: at most DATA.max_rebirths hordes per faction per campaign; a horde that has not settled after
//      DATA.max_turns turns loses the switch (the engine may then let the faction die); the player's faction
//      is left alone unless DATA.allow_player is true. Counts are kept in ::persistent, so they survive a save.
//   5. Spawn: if a faction turns horde with no led army in the field, one horde army is spawned once per horde at
//      its last town (Faction.spawnArmy + Army.createUnit, DATA.horde.min_units units from DATA.units it owns) and its
//      general made leader when the faction has none on the map. Factions in DATA.exclude are never made hordes.
//      Top-up: once per horde, a horde army smaller than DATA.horde.min_units gets units from DATA.units it owns
//      (Army.createUnit), so the horde keeps its size without flagging shared unit types.
//   At load it warns when a horde faction has no living family member besides its leader (it may die anyway).
//   4. Nudge: if a horde's main army has sat still for DATA.nudge.idle_turns turns, it is sent to besiege the
//      weakest town in reach that it clearly outnumbers, rebels first - the same calls as the rebel push
//      (Army.canBesiege, Army.besiegeSettlement). At most DATA.nudge.max_orders such orders a round.
// DATA.start_dry true: nothing is switched on and no order is given; it logs what it would do.
// Console: sq ::dlva_horde_dry(true|false)   sq ::dlva_horde_list()
// Log: "[HORDE]".
// Idea credit: nomad hordes as in Rome: Total War - Barbarian Invasion and the REX survey.
//
// NEEDS
//   ::dlvaRex (00_core.nut)
// ============================================================================

local PREFIX = "[HORDE] "
local function say(m) { println(PREFIX + m) }

local DATA = {
    rebels = "slave"
    start_dry = true
    allow_player = false
    factions = ["cumans", "mongols"]
    exclude = ["timurids"]
    units = ["Mongol Horse Archers", "Mongol Light Lancers"]
    horde = {
        min_units = 8
        max_units = 16
        min_named = 1
        max_percent = 80
        pop_per_unit = 250
        reduction = 4
    }
    spawn_age = 30
    max_rebirths = 2
    max_turns = 30
    nudge = {
        idle_turns = 2
        ratio = 1.5
        max_tiles = 80
        max_orders = 6
    }
    flag_units = []   // unit types no settled faction owns; only these are flagged as horde units
}

local NOT = {}
foreach (n in DATA.exclude) NOT[n] <- true
local FAC = {}
foreach (n in DATA.factions) if (!(n in NOT)) FAC[n] <- true

local p = { dry = DATA.start_dry != false, warned = {}, units0 = {}, rec0 = {}, round = null, orders = 0, seen = {} }

local function warn_once(k, m) { if (k in p.warned) return; p.warned[k] <- true; say(m) }
local function get(o, k) {
    if (o == null) return null
    try { local v = o[k]; if (typeof v == "function") v = v.call(o); return v } catch (e) {}
    return null
}
local function put(o, k, v) {
    if (o == null) return false
    try { o[k] = v; return true } catch (e) { warn_once("put" + k, "cannot set " + k + ": " + e) }
    return false
}
local function num(v, d) { if (v == null) return d; try { return v.tofloat() } catch (e) {} return d }
local function whole(v) { return num(v, 0.0).tointeger() }
local function truthy(v) { return v == true || v == 1 }
local function fname(f) { local v = get(f, "name"); return typeof v == "string" && v.len() > 0 ? v : null }
local function camp() {
    try { local c = ::Campaign.current(); if (c != null && truthy(get(c, "isOpen"))) return c } catch (e) {}
    return null
}
local function far(x1, y1, x2, y2) {
    local dx = x1 > x2 ? x1 - x2 : x2 - x1, dy = y1 > y2 ? y1 - y2 : y2 - y1
    return dx > dy ? dx : dy
}
// saved per-faction state: { rebirths, since, horde, expired }
local function book() {
    try {
        if (!("dlvaHorde" in ::persistent)) ::persistent.dlvaHorde <- {}
        return ::persistent.dlvaHorde
    } catch (e) { warn_once("persist", "::persistent not available; counts reset on reload: " + e) }
    if (!("mem" in p)) p.mem <- {}
    return p.mem
}
local function state(nm) {
    local b = book()
    if (!(nm in b)) b[nm] <- { rebirths = 0, since = -1, horde = false, expired = false, spawned = -1, topped = -1, x = -1, y = -1, rid = -1 }
    local s = b[nm]
    foreach (k in ["spawned", "topped", "x", "y", "rid"]) if (!(k in s)) s[k] <- -1   // older saves
    return s
}
local function record_of(f) {
    local id = get(f, "id")
    if (id == null) return null
    try { return ::game.factionRecord(id) } catch (e) { warn_once("rec", "faction records not readable: " + e) }
    return null
}
local function wanted(f, nm) {
    if (p.dry) return false
    if (truthy(get(f, "isPlayerControlled")) && !DATA.allow_player) return false
    local s = state(nm)
    return !s.expired && s.rebirths < DATA.max_rebirths
}

// 1. switches: set on every load, restored to the data-file values when the module is switched to dry run
local function apply() {
    local c = camp()
    if (c == null) return
    local on = 0, off = 0
    foreach (u in DATA.flag_units) {
        local t = null
        try { t = ::units.get(u) } catch (e) {}
        if (t == null) { warn_once("unit" + u, "unit type not found: " + u); continue }
        if (!(u in p.units0)) p.units0[u] <- truthy(get(t, "canHorde"))
        put(t, "canHorde", p.dry ? p.units0[u] : true)
    }
    foreach (nm, _ in FAC) {
        local f = null
        try { f = c.factionByName(nm) } catch (e) {}
        local r = record_of(f)
        if (r == null) continue
        if (!(nm in p.rec0)) p.rec0[nm] <- { canHorde = truthy(get(r, "canHorde")) }
        local w = wanted(f, nm)
        if (w) {
            put(r, "canHorde", true)
            put(r, "hordeMinUnits", DATA.horde.min_units); put(r, "hordeMaxUnits", DATA.horde.max_units)
            put(r, "hordeMinNamedCharacters", DATA.horde.min_named); put(r, "hordeMaxPercentStack", DATA.horde.max_percent)
            put(r, "hordePopPerUnit", DATA.horde.pop_per_unit); put(r, "hordeReductionPerHorde", DATA.horde.reduction)
            on++
        } else {
            put(r, "canHorde", p.dry ? p.rec0[nm].canHorde : false)
            off++
        }
    }
    say((p.dry ? "dry run: " : "") + "horde switch on for " + on + " factions, off for " + off + ", " + DATA.flag_units.len() + " flagged horde unit types, " + DATA.units.len() + " top-up unit types")
}

// family members alive besides the leader, read from the records (wives and children are not family members)
local function kin(f) {
    local n = 0, all = whole(get(f, "characterRecordCount"))
    for (local i = 0; i < all && i < 400; i++) {
        local r = null
        try { r = f.characterRecord(i) } catch (e) { break }
        if (r != null && truthy(get(r, "isAlive")) && truthy(get(r, "isFamilyMember")) && !(function() { try { return r.isLeader() } catch (e) { return false } })()) n++
    }
    return n
}
local function check_family() {
    local c = camp()
    if (c == null) return
    foreach (nm, _ in FAC) {
        local f = null
        try { f = c.factionByName(nm) } catch (e) {}
        if (f == null || ::dlvaRex.statusOf(f) >= 2) continue
        if (kin(f) == 0) warn_once("kin" + nm, "WARNING " + nm + ": no family member besides the leader; it may die instead of becoming a horde")
    }
}
// remember where the faction last held a town, for the spawn fallback
local function remember(f, s) {
    local cap = get(f, "capital")
    if (cap == null) return
    s.x = whole(get(cap, "tileX")); s.y = whole(get(cap, "tileY")); s.rid = whole(get(cap, "regionId"))
}
local RING = [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [-1, -1], [1, -1], [-1, 1], [2, 0], [-2, 0], [0, 2], [0, -2], [2, 2], [-2, -2], [3, 0], [-3, 0], [0, 3], [0, -3]]
local function free_tile(s) {
    foreach (d in RING) {
        local x = s.x + d[0], y = s.y + d[1]
        try { if (::game.isTileFree(x, y) && (s.rid < 0 || ::game.tileRegionId(x, y) == s.rid)) return [x, y] } catch (e) {}
    }
    foreach (d in RING) { local x = s.x + d[0] * 2, y = s.y + d[1] * 2; try { if (::game.isTileFree(x, y)) return [x, y] } catch (e) {} }
    return null
}
local function a_name(f) {          // a name from the faction's own records, so it is in its name list
    local n = whole(get(f, "characterRecordCount"))
    for (local i = n - 1; i >= 0 && i >= n - 80; i--) {
        local r = null
        try { r = f.characterRecord(i) } catch (e) { break }
        local a = get(r, "shortName")
        if (r != null && truthy(get(r, "isMale")) && typeof a == "string" && a != "") { local b = get(r, "lastName"); return [a, b == null ? "" : b] }
    }
    return null
}
local function owned_units(f) {
    local own = [], id = get(f, "id")
    foreach (u in DATA.units) { local t = null; try { t = ::units.get(u) } catch (e) {} try { if (t != null && t.hasOwnership(id)) own.append(u) } catch (e) {} }
    return own
}
local function fill(army, own, made) {
    for (local i = 0; own.len() > 0 && made < DATA.horde.min_units && i < DATA.horde.min_units * 2; i++) {
        try { if (army.createUnit(own[i % own.len()], 1, 0, 0, -1) != null) made++ } catch (e) { warn_once("cu", "createUnit failed: " + e); break }
    }
    return made
}
local main_army = null
local function spawn(f, nm, s, turn) {
    if (s.spawned == s.rebirths || s.x < 0) return
    s.spawned = s.rebirths       // once per horde, even if it fails
    local tile = free_tile(s), who = a_name(f), guard = -1, ctype = 7
    try { guard = ::units.generalUnit(get(f, "id"), false).index } catch (e) {}
    try { ctype = ::Enum.CharacterType.namedCharacter } catch (e) {}
    if (tile == null || who == null || guard < 0) { say("SPAWN failed " + nm + ": no free tile, name or bodyguard"); return }
    if (p.dry) { say("DRY spawn " + nm + ": would raise a horde army at " + tile[0] + "," + tile[1]); return }
    local army = null
    try { army = f.spawnArmy(who[0], who[1], ctype, "", "", tile[0], tile[1], DATA.spawn_age, true, 0, guard, 1, 0, 0, -1) } catch (e) { say("SPAWN failed " + nm + ": " + e); return }
    if (army == null) { say("SPAWN failed " + nm + ": engine gave no army"); return }
    local made = fill(army, owned_units(f), 1)
    local lead = get(f, "leader")
    if (lead == null || get(lead, "character") == null) { try { f.setLeader(army.leader.record, true) } catch (e) { warn_once("lead", "setLeader failed: " + e) } }
    say("SPAWN " + nm + ": " + who[0] + " " + who[1] + " with " + made + " units at " + tile[0] + "," + tile[1] + " (T" + turn + ")")
}

local function top_up(f, nm, s, turn) {
    if (s.topped == s.rebirths) return
    local a = main_army(f)
    if (a == null || a.units >= DATA.horde.min_units) return
    s.topped = s.rebirths        // once per horde
    if (p.dry) { say("DRY top-up " + nm + ": " + a.name + " has " + a.units + " units, would fill to " + DATA.horde.min_units); return }
    local made = fill(a.army, owned_units(f), a.units)
    say("TOP-UP " + nm + ": " + a.name + " " + a.units + " -> " + made + " units (T" + turn + ")")
}

// 4. the nudge: the weakest town in reach that this army outnumbers, rebels first
local function target_for(nm, a) {
    local top = null, n = 0
    try { n = ::stratMap.regionCount() } catch (e) { warn_once("regions", "regions not readable: " + e); return null }
    for (local i = 0; i < n; i++) {
        local r = null
        try { r = ::stratMap.region(i) } catch (e) { continue }
        local s = get(r, "settlement")
        if (s == null) continue
        local owner = fname(get(s, "owner"))
        if (owner == null || owner == nm || whole(get(s, "siegeCount")) > 0) continue
        local d = far(a.x, a.y, whole(get(s, "tileX")), whole(get(s, "tileY")))
        if (d > DATA.nudge.max_tiles) continue
        local g = get(s, "army"), st = whole(get(g, "strength"))
        if (a.strength < st * DATA.nudge.ratio) continue
        local rebel = owner == DATA.rebels
        if (top == null || (rebel && !top.rebel) || (rebel == top.rebel && (st < top.st || (st == top.st && d < top.d))))
            top = { s = s, name = get(s, "name"), owner = owner, st = st, d = d, rebel = rebel }
    }
    return top
}
main_army = function(f) {
    local top = null, n = whole(get(f, "armyCount"))
    for (local i = 0; i < n; i++) {
        local a = null
        try { a = f.army(i) } catch (e) { break }
        if (a == null || truthy(get(a, "isNavy")) || get(a, "transportingNavy") != null || get(a, "siege") != null) continue
        local c = get(a, "leader")
        if (c == null || get(a, "inSettlement") != null) continue
        local st = whole(get(a, "strength"))
        if (top == null || st > top.strength)
            top = { army = a, name = get(get(c, "record"), "fullName"), strength = st, units = whole(get(a, "unitCount")),
                    x = whole(get(c, "x")), y = whole(get(c, "y")), still = whole(get(c, "sedentaryTurns")) }
    }
    return top
}
local function nudge(f, nm, turn) {
    if (truthy(get(f, "isPlayerControlled"))) return
    local a = main_army(f)
    if (a == null || a.still < DATA.nudge.idle_turns) return
    local t = target_for(nm, a)
    if (t == null) { say(nm + ": horde army " + a.name + " has no town in reach it can take"); return }
    local text = nm + " " + a.name + " (" + a.units + " units, strength " + a.strength + ") -> " + t.name + " of " + t.owner +
                 " (garrison strength " + t.st + ", " + t.d + " tiles)"
    if (p.dry) { say("DRY nudge " + text); return }
    if (p.round != turn) { p.round = turn; p.orders = 0 }
    if (p.orders >= DATA.nudge.max_orders) return
    local ok = false
    try { ok = a.army.canBesiege(t.s) == true } catch (e) { warn_once("can", "canBesiege failed: " + e); return }
    if (!ok) { say("REFUSED canBesiege " + text); return }
    try { ok = a.army.besiegeSettlement(t.s, false) == true } catch (e) { warn_once("bes", "besiegeSettlement failed: " + e); return }
    p.orders++
    say((ok ? "NUDGE " : "REFUSED order ") + text)
}

// 2-3. watch each horde faction at its turn start
local function on_turn(f) {
    local c = camp(), nm = fname(f)
    if (c == null || nm == null || !(nm in FAC)) return
    local turn = whole(get(c, "turnNumber")), s = state(nm)
    local horde = truthy(get(f, "isHorde")), towns = whole(get(f, "settlementCount")), status = ::dlvaRex.statusOf(f)
    if (status >= 2) { if (!(nm in p.seen)) { p.seen[nm] <- true; say(nm + ": faction is dead (status " + status + ")") } return }
    if (horde && !s.horde) {
        s.horde = true; s.since = turn; s.rebirths++
        say("FORMED " + nm + ": horde " + s.rebirths + " of " + DATA.max_rebirths + " at T" + turn + ", " + whole(get(f, "armyCount")) +
            " armies, " + whole(get(f, "characterCount")) + " characters")
    } else if (!horde && s.horde) {
        s.horde = false
        local cap = get(get(f, "capital"), "name")
        say("SETTLED " + nm + " at T" + turn + " after " + (turn - s.since) + " turns" + (cap != null ? ", capital " + cap : "") + ", " + towns + " towns")
        if (s.rebirths >= DATA.max_rebirths) apply()   // that was the last horde allowed: switch off for next time
    }
    if (!horde) { if (towns > 0) remember(f, s); return }
    if (towns == 0 && main_army(f) == null) spawn(f, nm, s, turn)
    else if (towns == 0) top_up(f, nm, s, turn)
    if (!s.expired && turn - s.since >= DATA.max_turns) {
        s.expired = true
        say("EXPIRED " + nm + ": still a horde after " + DATA.max_turns + " turns; horde switch off")
        apply()
        return
    }
    if (towns == 0) nudge(f, nm, turn)
}

local function listen(name, handler) { try { ::events.on(name, handler) } catch (e) { say("events.on(" + name + ") failed: " + e) } }
listen("campaignMapLoaded", function(...) { try { apply(); check_family() } catch (err) { warn_once("apply", "apply: " + err) } })
listen("unloadCampaign", function(...) { p.seen = {}; p.round = null; p.orders = 0 })
listen("FactionTurnStart", function(e) {
    try { on_turn(get(e, "faction")) } catch (err) { warn_once("turn", "turn: " + err) }
})

getroottable().dlva_horde_dry <- function(on) {
    p.dry = on != false
    apply()
    say("dry run " + (p.dry ? "on" : "off"))
}
getroottable().dlva_horde_list <- function() {
    local b = book()
    foreach (nm, _ in FAC) {
        local s = nm in b ? b[nm] : null
        say(nm + ": " + (s == null ? "no horde yet" : (s.horde ? "HORDE since T" + s.since : "settled") + ", hordes " + s.rebirths + "/" + DATA.max_rebirths + (s.expired ? ", expired" : "")))
    }
}
say("module loaded (v2): dry run " + (p.dry ? "on" : "off") + ", " + FAC.len() + " factions, " + DATA.max_rebirths + " hordes each, " + DATA.max_turns + " turns")
if (camp() != null) { try { apply(); check_family() } catch (err) { warn_once("apply", "apply: " + err) } }
