// ============================================================================
// ai_siege_and_invasion_watch.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Logs AI sieges that could be ended by assault, and which armies could gather against an invader. Gives no orders.
//
// SETTINGS
//   DATA: rebels, assault_age, the two ratios, swarm_tiles.
//
// NEEDS
//   ai_activity_log.nut (required)
//
// war watch - two judgements about AI wars, written to the log and nothing else.
// There is no live mode and no order in this file; it exists so the ideas can be judged first.
//
//   DRY assault   an AI army has besieged a town for MIN_AGE turns or more, the engine says it could assault
//                 (Army.canAssault), and its strength is ASSAULT_RATIO times the garrison's. When the odds are
//                 fine but canAssault says no, the line says so: that army is the one a siege-kit rule would help.
//   DRY swarm     an enemy army stands in an AI realm's own land. Enemy armies close together are counted as
//                 one. The line lists the realm's armies that could converge, nearest first, until together they
//                 have SWARM_RATIO times the enemy's strength, or says that they never would.
// Enemies are factions at war; rebels are left to the rebel push. The player's faction is never advised, but
// the player's armies count as enemies. Straight-line distance, no pathfinding.
// Idea credit: timed AI assaults and gathered defence were inspired by Divide and Conquer (EUR).
// Console: sq ::dlva_warwatch_on(true|false)   sq ::dlva_warwatch_stats()
// Log: "[WARWATCH]". Needs ai_activity_log.nut for the army scan.
// ============================================================================

local format = require("string").format     // not a root name in M2EX
local PREFIX = "[WARWATCH] "
local function say(m) { println(PREFIX + m) }

local DATA = {
    rebels = "slave"
    war_state = 600
    assault_age = 3
    assault_ratio = 1.5
    swarm_ratio = 1.5
    swarm_tiles = 40
    group_tiles = 3
    repeat_turns = 4
    per_turn = 3
}

local v = { on = true, warned = {}, told = {}, stats = {} }

local function warn_once(k, m) { if (k in v.warned) return; v.warned[k] <- true; say(m) }
local function get(o, k) {
    if (o == null) return null
    try { local x = o[k]; if (typeof x == "function") x = x.call(o); return x } catch (e) {}
    return null
}
local function num(x, d) { if (x == null) return d; try { return x.tofloat() } catch (e) {} return d }
local function whole(x) { return num(x, 0.0).tointeger() }
local function truthy(x) { return x == true || x == 1 }
local function fname(f) { local x = get(f, "name"); return typeof x == "string" && x.len() > 0 ? x : null }
local function count(k) { if (k in v.stats) v.stats[k]++; else v.stats[k] <- 1 }
local function camp() {
    try { local c = ::Campaign.current(); if (c != null && truthy(get(c, "isOpen"))) return c } catch (e) {}
    return null
}
local function far(x1, y1, x2, y2) {
    local dx = x1 > x2 ? x1 - x2 : x2 - x1, dy = y1 > y2 ? y1 - y2 : y2 - y1
    return dx > dy ? dx : dy
}
local function odds(ours, theirs) { return theirs <= 0 ? "undefended" : format("%.1f to 1", ours.tofloat() / theirs.tofloat()) }
// the same news is not repeated for REPEAT turns
local function fresh(key, turn) {
    if (key in v.told && turn < v.told[key]) return false
    v.told[key] <- turn + DATA.repeat_turns
    return true
}
local function at_war(c, f, other) {
    try { return c.diplomacyWith(get(f, "id"), get(other, "id")).state == DATA.war_state } catch (e) { warn_once("dip", "diplomacy not readable: " + e) }
    return false
}

// ---------------------------------------------------------------- sieges that could be ended
local function check_sieges(nm, turn, scan) {
    foreach (a in scan.field) {
        if (!a.sieging) continue
        local s = get(a.army, "besiegedSettlement"), age = whole(get(a.army, "siegeTurns"))
        if (s == null || age < DATA.assault_age) continue
        local g = get(s, "army"), gs = whole(get(g, "strength"))
        local key = "siege|" + nm + "|" + a.name + "|" + get(s, "name")
        if (a.strength <= 0 || a.strength < gs * DATA.assault_ratio) { if (fresh(key, turn)) count("long siege, poor odds"); continue }
        local can = null
        try { can = a.army.canAssault(s) } catch (e) { warn_once("can", "canAssault not readable: " + e) }
        if (!fresh(key, turn)) continue
        local text = nm + " " + a.name + " (" + a.units + " units) -> " + get(s, "name") + " (siege turn " + age + ", garrison " + whole(get(g, "unitCount")) +
                     " units strength " + gs + ", our strength " + a.strength + ", " + odds(a.strength, gs) + ")"
        if (can == true) { say("DRY would assault " + text); count("would assault") }
        else { say("DRY would assault, but the engine says it cannot yet (siege kit?) " + text); count("good odds, cannot assault") }
    }
}

// ---------------------------------------------------------------- invaders and who could meet them
local function invaders(c, f) {
    local out = [], war = {}, n = whole(get(f, "settlementCount"))
    for (local i = 0; i < n; i++) {
        local s = null, r = null
        try { s = f.settlement(i); r = ::stratMap.region(get(s, "regionId")) } catch (e) { continue }
        local k = whole(get(r, "armyCount"))
        for (local j = 0; j < k; j++) {
            local a = null
            try { a = r.army(j) } catch (e) { continue }
            local o = get(a, "faction"), on = fname(o)
            if (on == null || on == DATA.rebels || on == fname(f) || truthy(get(a, "isNavy")) || get(a, "inFort") != null) continue
            if (!(on in war)) war[on] <- at_war(c, f, o)
            if (!war[on] || whole(get(a, "strength")) <= 0) continue
            local l = get(get(a, "leader"), "record"), ln = get(l, "fullName")
            out.append({ who = on, name = ln == null ? "a captain" : ln, units = whole(get(a, "unitCount")), strength = whole(get(a, "strength")),
                         x = whole(get(a, "tileX")), y = whole(get(a, "tileY")), place = get(s, "name"), siege = get(a, "siege") != null, used = false })
        }
    }
    return out
}
local function check_invaders(c, f, nm, turn, scan) {
    local list = invaders(c, f), shown = 0
    if (list.len() == 0) return
    list.sort(@(a, b) b.strength <=> a.strength)                 // the strongest army leads its group
    foreach (e in list) {
        if (e.used) continue
        e.used = true
        local es = e.strength, eu = e.units, armies = 1
        foreach (o in list) if (!o.used && far(e.x, e.y, o.x, o.y) <= DATA.group_tiles) { o.used = true; es += o.strength; eu += o.units; armies++ }
        if (!fresh("inv|" + nm + "|" + e.who + "|" + e.place, turn)) continue
        count("invasions seen")
        if (shown >= DATA.per_turn) continue
        shown++
        local near = []
        foreach (a in scan.field) { local d = far(a.x, a.y, e.x, e.y); if (!a.sieging && a.strength > 0 && d <= DATA.swarm_tiles) near.append([d, a, ""]) }
        foreach (a in scan.towns) { local d = far(a.x, a.y, e.x, e.y); if (a.strength > 0 && d <= DATA.swarm_tiles) near.append([d, a, " in town"]) }
        near.sort(@(a, b) a[0] <=> b[0])
        local sum = 0, names = ""
        foreach (x in near) {
            if (sum >= es * DATA.swarm_ratio) break
            sum += x[1].strength
            names += (names == "" ? "" : ", ") + x[1].name + x[2] + " (" + x[1].units + " units strength " + x[1].strength + ", " + x[0] + " tiles)"
        }
        local enough = sum >= es * DATA.swarm_ratio
        say("DRY swarm " + nm + " vs " + e.who + " " + e.name + (armies > 1 ? " and " + (armies - 1) + " more" : "") + (e.siege ? " besieging " : " near ") + e.place +
            " (" + eu + " units strength " + es + "): " + (names == "" ? "no army within " + DATA.swarm_tiles + " tiles"
            : (enough ? "would gather " : "too weak even together: ") + names + "; " + odds(sum, es)))
        count(names == "" ? "nobody near" : (enough ? "would gather" : "too weak together"))
    }
}

local function on_turn(f) {
    local c = camp(), nm = fname(f)
    if (c == null || nm == null || nm == DATA.rebels || truthy(get(f, "isPlayerControlled"))) return
    local root = getroottable()
    if (!("dlva_aiwatch_scan" in root)) { warn_once("watch", "ai_activity_log.nut not found; the war watch is off"); return }
    local scan = root.dlva_aiwatch_scan(f)
    if (scan == null) return
    local turn = whole(get(c, "turnNumber"))
    check_sieges(nm, turn, scan)
    check_invaders(c, f, nm, turn, scan)
}
local function listen(name, handler) { try { ::events.on(name, handler) } catch (e) { say("events.on(" + name + ") failed: " + e) } }
listen("unloadCampaign", function(...) { v.told = {}; v.stats = {} })
listen("FactionTurnStart", function(e) {
    if (!v.on) return
    try { on_turn(get(e, "faction")) } catch (err) { warn_once("turn", "turn: " + err) }
})
getroottable().dlva_warwatch_on <- function(on) { v.on = on == true; say("log " + (v.on ? "on" : "off")) }
getroottable().dlva_warwatch_stats <- function() {
    local keys = [], s = ""
    foreach (k, n in v.stats) keys.append(k)
    keys.sort()
    foreach (k in keys) s += (s == "" ? "" : ", ") + k + " " + v.stats[k]
    return "war watch (since load): " + (s == "" ? "nothing yet" : s)
}
say("module loaded (v1): log only, gives no orders")
