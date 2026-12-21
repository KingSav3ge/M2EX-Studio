// ============================================================================
// ai_rebel_push.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Sends one strong idle AI army at a weak neighbouring rebel town, and the nearest idle army against rebels in its own land. DATA.start_dry chooses dry run (log only) or live; at most one order per faction per turn and DATA.max_orders a round.
//
// SETTINGS
//   DATA: rebels, skip_resource, ratio, max_tiles, chance. ruler_state names a global function(faction name) returning a table; ruler_field is the key with the ruler type. Without one, chance_default is used.
//
// NEEDS
//   ::dlvaRex (00_core.nut)
//   ai_activity_log.nut (required); ai_personalities.nut (optional)
//
// rebel push - an AI realm sends one strong, idle field army at a weak rebel town next door,
// and sends its nearest idle army against rebels in its own land.
// DATA.start_dry sets how it starts: true = dry run (logs what it would do, gives no order), false = live.
// sq ::dlva_rebelpush_dry(true) is the off switch at any time; (false) turns it back on.
//
// At an AI faction's turn start:
//   1. The ruler's temperament (ai_personalities) sets the chance that he looks for a rebel town this turn.
//   2. Army: the strongest idle land army in the field (from ai_activity_log), never the faction leader or
//      heir, never a crusade, never a stack that is a town's garrison.
//   3. Target: the weakest rebel town in a region that borders one of the faction's own, within DATA.max_tiles,
//      not besieged, not marked wasteland. The army needs DATA.ratio times the garrison's strength.
//   4. One push at a time, then DATA.cooldown turns of rest. Large realms push less often.
//   5. At most one order per faction per turn (help or push), and at most DATA.max_orders live orders in one round.
//      Only armies outside every town and fort are used, so no garrison is ever drawn down.
// Help comes first: when rebels besiege one of its towns, or stand in its land, the nearest idle army strong
// enough answers. There is no roll for this, and an army that answers does not also push.
// Live, the orders are Army.attackArmy(rebels) for help and, for a push, Army.besiegeSettlement(town, false) after
// Army.canBesiege. Both are issue-and-return, and the engine's own AI may still redirect the army; a push is followed by name for DATA.follow turns.
// The player's faction and the rebels are skipped. Nothing is spawned, paid or saved.
// Idea credit: AI attacks on rebels were inspired by Divide and Conquer (EUR).
// Console: sq ::dlva_rebelpush_dry(true|false)   sq ::dlva_rebelpush_list()
// Log: "[REBELPUSH]". Needs ai_activity_log.nut for the army scan; without it this module does nothing.
//
// REX SET
//   Every rebel town counts (Rome has no crusade targets to skip).
// ============================================================================

local PREFIX = "[REBELPUSH] "
local function say(m) { println(PREFIX + m) }

local DATA = {
    rebels = "slave"
    start_dry = true      // true: log only until you switch it on
    max_orders = 20       // live orders per round, all factions together
    skip_resource = "wasteland"
    ruler_state = "dlva_reigns_state"
    ruler_field = "temp"
    ratio = 1.5
    max_tiles = 60
    min_units = 4
    cooldown = 4
    follow = 3
    big_realm = 15
    help_ratio = 1.2
    help_tiles = 40
    chance_default = 0.2
    chance = {
        conqueror = 0.6
        peacemaker = 0.04
    }
}

local p = { dry = DATA.start_dry != false, warned = {}, push = {}, rest = {}, stats = {}, told = {}, round = null, orders = 0 }

local function warn_once(k, m) { if (k in p.warned) return; p.warned[k] <- true; say(m) }
local function get(o, k) {
    if (o == null) return null
    try { local v = o[k]; if (typeof v == "function") v = v.call(o); return v } catch (e) {}
    return null
}
local function num(v, d) { if (v == null) return d; try { return v.tofloat() } catch (e) {} return d }
local function whole(v) { return num(v, 0.0).tointeger() }
local function truthy(v) { return v == true || v == 1 }
local function fname(f) { local v = get(f, "name"); return typeof v == "string" && v.len() > 0 ? v : null }
local function count(k) { if (k in p.stats) p.stats[k]++; else p.stats[k] <- 1 }
local function camp() {
    try { local c = ::Campaign.current(); if (c != null && truthy(get(c, "isOpen"))) return c } catch (e) {}
    return null
}
// the turn goes first in the text, so it is mixed well; the same realm in the same turn always rolls the same number, so a reload cannot change it
local function roll(s) {
    local h = 7
    foreach (ch in s) h = (h * 31 + ch) % 1000003
    return (h % 10000).tofloat() / 10000.0
}
local function far(x1, y1, x2, y2) {
    local dx = x1 > x2 ? x1 - x2 : x2 - x1, dy = y1 > y2 ? y1 - y2 : y2 - y1
    return dx > dy ? dx : dy
}
local function is_rebel(s) { return fname(get(s, "owner")) == DATA.rebels }
local function region(id) { try { return ::stratMap.region(id) } catch (e) { warn_once("region", "regions not readable: " + e) } return null }
local function temperament(nm) {
    local root = getroottable()
    if (!(DATA.ruler_state in root)) { warn_once("reign", "no ruler state function; every ruler uses the default chance"); return null }
    local st = null
    try { st = root[DATA.ruler_state](nm) } catch (e) { warn_once("reign2", "reign state: " + e) }
    return get(st, DATA.ruler_field)
}
local function chance_for(nm, towns) {
    local t = temperament(nm), c = t != null && t in DATA.chance ? DATA.chance[t] : DATA.chance_default
    if (towns >= DATA.big_realm * 2) c = c * 0.25
    else if (towns >= DATA.big_realm) c = c * 0.5
    return c
}

// rebel towns in regions with a passable land border to this faction: [{ id, s, name, units, strength, x, y }]
local function rebel_neighbours(f, towns) {
    local seen = {}, out = []
    for (local i = 0; i < towns; i++) {
        local s = null
        try { s = f.settlement(i) } catch (e) { continue }
        local r = s == null ? null : region(get(s, "regionId"))
        local n = whole(get(r, "neighbourCount"))
        for (local j = 0; j < n; j++) {
            local b = null
            try { b = r.neighbour(j) } catch (e) { continue }
            local id = get(b, "regionId")
            if (id == null || id in seen) continue
            if (truthy(get(b, "isBlocked")) || whole(get(b, "crossingCount")) == 0) continue
            seen[id] <- true
            local nr = region(id), t = get(nr, "settlement")
            if (t == null || !is_rebel(t) || whole(get(t, "siegeCount")) > 0) continue
            local waste = false
            try { waste = nr.hasHiddenResource(DATA.skip_resource) } catch (e) {}
            if (waste) continue
            local g = get(t, "army")
            out.append({ id = id, s = t, name = get(t, "name"), units = whole(get(g, "unitCount")), strength = whole(get(g, "strength")),
                         x = whole(get(t, "tileX")), y = whole(get(t, "tileY")) })
        }
    }
    return out
}
local function usable(a) {
    if (a.units < DATA.min_units || a.strength <= 0) return false
    if (get(a.army, "inSettlement") != null || get(a.army, "inFort") != null) return false   // never a garrison
    local rec = get(a.character, "record")
    if (truthy(get(rec, "isLeader")) || truthy(get(rec, "isHeir"))) return false
    return true
}
local function best_army(list, name) {
    local top = null
    foreach (a in list) {
        if (name == null ? !a.idle : a.name != name) continue
        if (!usable(a)) continue
        if (top == null || a.strength > top.strength) top = a
    }
    return top
}
// the weakest garrison first, the nearer town when two are equal
local function best_target(a, towns) {
    local top = null, near = false
    foreach (t in towns) {
        local d = far(a.x, a.y, t.x, t.y)
        if (d > DATA.max_tiles) continue
        near = true
        if (a.strength < t.strength * DATA.ratio) continue
        if (top == null || t.strength < top.t.strength || (t.strength == top.t.strength && d < top.d)) top = { t = t, d = d }
    }
    return top != null ? top : (near ? "too strong" : "too far")
}
local function describe(nm, a, t, d) {
    return nm + " " + a.name + " (" + a.units + " units) -> " + t.name + " (garrison " + t.units + " units strength " + t.strength +
           ", our strength " + a.strength + ", " + d + " tiles)"
}
// live only: the round's order budget (DATA.max_orders)
local function budget(turn) {
    if (p.round != turn) { p.round = turn; p.orders = 0 }
    if (p.orders >= DATA.max_orders) { count("round budget spent"); return false }
    return true
}
local function spent() { p.orders++ }
local function order(nm, a, t, d) {
    local ok = false
    try { ok = a.army.canBesiege(t.s) == true } catch (e) { warn_once("can", "canBesiege failed: " + e); return false }
    if (!ok) { count("engine refused"); say("REFUSED canBesiege " + describe(nm, a, t, d)); return false }
    try { ok = a.army.besiegeSettlement(t.s, false) == true } catch (e) { warn_once("bes", "besiegeSettlement failed: " + e); return false }
    spent()
    say((ok ? "PUSH " : "REFUSED order ") + describe(nm, a, t, d))
    count(ok ? "ordered" : "engine refused")
    return ok
}
local function stop_push(nm, turn) {
    if (nm in p.push) { try { p.push.rawdelete(nm) } catch (e) { p.push[nm] = null } }
    p.rest[nm] <- turn + DATA.cooldown
}
// a live push from an earlier turn: taken, besieged, repeated or given up
local function follow(f, nm, turn, scan) {
    local pu = p.push[nm], r = region(pu.id), s = get(r, "settlement")
    local owner = fname(get(s, "owner"))
    if (owner != DATA.rebels) { say("DONE " + nm + ": " + pu.town + " now held by " + owner); count(owner == nm ? "taken" : "lost the race"); stop_push(nm, turn); return }
    if (whole(get(s, "siegeCount")) > 0) { if (!pu.siege) { pu.siege = true; count("sieges begun"); say("SIEGE " + nm + ": " + pu.town) } return }
    local a = best_army(scan.field, pu.army)
    if (turn - pu.turn >= DATA.follow || pu.siege || a == null) { say("GAVE UP " + nm + ": " + pu.town + (a == null ? " (army gone)" : "")); count("given up"); stop_push(nm, turn); return }
    local g = get(s, "army")
    local t = { id = pu.id, s = s, name = pu.town, units = whole(get(g, "unitCount")), strength = whole(get(g, "strength")), x = whole(get(s, "tileX")), y = whole(get(s, "tileY")) }
    if (a.strength < t.strength * DATA.ratio) { say("GAVE UP " + nm + ": " + pu.town + " is now too strong"); count("given up"); stop_push(nm, turn); return }
    if (!budget(turn)) return
    if (!order(nm, a, t, far(a.x, a.y, t.x, t.y))) stop_push(nm, turn)
}

// rebels besieging one of the faction's towns, or standing in its land: [{ a, name, units, strength, x, y, place, siege }]
local function rebel_threats(f, towns) {
    local out = []
    for (local i = 0; i < towns; i++) {
        local s = null
        try { s = f.settlement(i) } catch (e) { continue }
        local r = s == null ? null : region(get(s, "regionId"))
        local n = whole(get(r, "armyCount"))
        for (local j = 0; j < n; j++) {
            local a = null
            try { a = r.army(j) } catch (e) { continue }
            if (a == null || fname(get(a, "faction")) != DATA.rebels || truthy(get(a, "isNavy"))) continue
            if (get(a, "inSettlement") != null && get(a, "siege") == null) continue
            if (get(a, "inFort") != null) continue
            out.append({ a = a, units = whole(get(a, "unitCount")), strength = whole(get(a, "strength")), x = whole(get(a, "tileX")), y = whole(get(a, "tileY")),
                         place = get(s, "name"), siege = get(a, "siege") != null })
        }
    }
    return out
}
// true when an army was sent (or would be)
local function help(f, nm, towns, turn, scan) {
    local top = null, best = null, dist = 0, seen = rebel_threats(f, towns)
    foreach (t in seen) {
        local who = null, d = 0
        foreach (a in scan.field) {
            if (!a.idle || !usable(a) || a.strength < t.strength * DATA.help_ratio) continue
            local k = far(a.x, a.y, t.x, t.y)
            if (k <= DATA.help_tiles && (who == null || k < d)) { who = a; d = k }
        }
        if (who == null) continue
        if (top == null || (t.siege && !top.siege) || (t.siege == top.siege && d < dist)) { top = t; best = who; dist = d }
    }
    if (top == null) { if (seen.len() > 0) count("rebels in the land, no army able to answer"); return false }
    local text = nm + " " + best.name + " (" + best.units + " units) -> rebels " + (top.siege ? "besieging " : "near ") + top.place + " (" + top.units +
                 " units strength " + top.strength + ", our strength " + best.strength + ", " + dist + " tiles)"
    if (p.dry) {
        local key = nm + "|" + top.place
        if (!(key in p.told) || turn >= p.told[key]) { p.told[key] <- turn + DATA.cooldown; say("DRY help " + text); count("dry help") }
        return true
    }
    if (!budget(turn)) return true
    local ok = 0
    try { ok = whole(best.army.attackArmy(top.a)) } catch (e) { warn_once("att", "attackArmy failed: " + e); return false }
    spent()
    say((ok == 1 ? "HELP " : "REFUSED help ") + text)
    count(ok == 1 ? "help ordered" : "engine refused")
    return ok == 1
}

local function on_turn(f) {
    local c = camp(), nm = fname(f)
    if (c == null || nm == null || nm == DATA.rebels || truthy(get(f, "isPlayerControlled"))) return
    local root = getroottable()
    if (!("dlva_aiwatch_scan" in root)) { warn_once("watch", "ai_activity_log.nut not found; the rebel push is off"); return }
    local towns = whole(get(f, "settlementCount"))
    if (towns < 1) return
    local turn = whole(get(c, "turnNumber"))
    local scan = root.dlva_aiwatch_scan(f)
    if (scan == null) return
    if (nm in p.push && p.push[nm] != null) { follow(f, nm, turn, scan); return }
    if (scan.field.len() > 0 && help(f, nm, towns, turn, scan)) return
    if (nm in p.rest && turn < p.rest[nm]) return
    if (roll(turn + "|rebels|" + nm) >= chance_for(nm, towns)) return
    count("looked")
    local near = rebel_neighbours(f, towns)
    if (near.len() == 0) { count("no rebel neighbour"); return }
    local a = best_army(scan.field, null)
    if (a == null) { count(scan.towns.len() > 0 ? "no idle field army, stacks in towns" : "no idle field army"); return }
    local hit = best_target(a, near)
    if (typeof hit == "string") { count(hit); return }
    if (p.dry) {
        say("DRY push " + describe(nm, a, hit.t, hit.d))
        count("dry pushes")
        p.rest[nm] <- turn + DATA.cooldown
        return
    }
    if (!budget(turn)) return
    if (order(nm, a, hit.t, hit.d)) p.push[nm] <- { id = hit.t.id, town = hit.t.name, army = a.name, turn = turn, siege = false }
    else p.rest[nm] <- turn + DATA.cooldown
}

local function listen(name, handler) { try { ::events.on(name, handler) } catch (e) { say("events.on(" + name + ") failed: " + e) } }
listen("unloadCampaign", function(...) { p.push = {}; p.rest = {}; p.stats = {}; p.told = {} })
listen("FactionTurnStart", function(e) {
    try { on_turn(get(e, "faction")) } catch (err) { warn_once("turn", "turn: " + err) }
})

getroottable().dlva_rebelpush_dry <- function(on) {
    p.dry = on != false
    if (p.dry) p.push = {}
    say("dry run " + (p.dry ? "on" : "off"))
}
getroottable().dlva_rebelpush_stats <- function() {
    local keys = [], s = ""
    foreach (k, v in p.stats) keys.append(k)
    keys.sort()
    foreach (k in keys) s += (s == "" ? "" : ", ") + k + " " + p.stats[k]
    return "rebel push (" + (p.dry ? "dry run" : "live") + ", since load): " + (s == "" ? "nothing yet" : s)
}
getroottable().dlva_rebelpush_list <- function() {
    say(getroottable().dlva_rebelpush_stats())
    foreach (nm, x in p.push) if (x != null) say(nm + ": " + x.army + " -> " + x.town + " since T" + x.turn)
}
say("module loaded (v2): dry run " + (p.dry ? "on" : "off") + ", ratio " + DATA.ratio + ", help ratio " + DATA.help_ratio + ", reach " + DATA.max_tiles + " tiles, " + DATA.max_orders + " orders a round")
