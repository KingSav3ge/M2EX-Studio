// ============================================================================
// ai_activity_log.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Logs what the campaign AI does each round: towns taken, sieges and their age, idle armies, treasuries, turn times. Changes nothing.
//
// SETTINGS
//   DATA: rebels (your rebel faction), bands, town_stack, other_stats.
//
// AI watch - a read-only log of what the campaign AI is doing.
// It changes nothing: no orders, no money, no counters, nothing saved.
//
// Once per round, one line:
//   [AIWATCH] T5 1181 | rebel towns 338 (-3 +1) | took aragon 2, persians 1 | sieges 4 (age 0:3 2:1)
//             | idle field armies 23 (england 3, ...) | money ... | AI turns 41.2s, slowest x 1.9s
// Every 10 rounds, a longer summary: captures, the rebel trend, the longest sieges, idle armies,
// richest and poorest realms, slow turns and what the rebel push found.
//
// How it is read:
//   captures  the owner of every town is compared with the round before, so a town that changed hands
//             twice in one round counts once. "fell to rebels" is a revolt or a dead faction.
//   idle      a led land army outside any town or fort, not besieging, that has not moved for a turn
//             (Character.sedentaryTurns).
//   time      Campaign.millisecondCount, the strategy map's own clock: good for comparing factions, not
//             an exact wall-clock time. It must never feed a game decision.
// Idea credit: per-turn AI timing was inspired by A World in Total War, the AI activity log by Divide and Conquer (EUR).
// Console: sq ::dlva_aiwatch_now()   sq ::dlva_aiwatch_summary()   sq ::dlva_aiwatch_on(true|false)
// Script:  ::dlva_aiwatch_scan(faction) gives this turn's land-army scan (the rebel push and the war watch use it).
// ============================================================================

local format = require("string").format     // not a root name in M2EX
local PREFIX = "[AIWATCH] "
local function say(m) { println(PREFIX + m) }

local DATA = {
    rebels = "slave"
    summary_every = 10
    top = 10
    slow_ms = 1000
    old_siege = 3
    town_stack = 6
    bands = [[0, "debt"], [1000, "<1k"], [5000, "<5k"], [10000, "<10k"], [25000, "<25k"], [50000, "<50k"], [null, "50k+"]]
    other_stats = ["dlva_rebelpush_stats", "dlva_warwatch_stats"]
}

local w = { on = true, warned = {}, turn = null, owner = null, scan = {}, scan_turn = null, idle = {}, stacks = 0, money = {}, ms = {}, last = null, span = null }

local function fresh_span() { return { from = null, rounds = 0, rebels0 = null, took = {}, lost = 0, idle = {}, ms = {}, longest = {} } }
w.span = fresh_span()

// ---------------------------------------------------------------- helpers
local function warn_once(k, m) { if (k in w.warned) return; w.warned[k] <- true; say(m) }
local function get(o, k) {
    if (o == null) return null
    try { local v = o[k]; if (typeof v == "function") v = v.call(o); return v } catch (e) {}
    return null
}
local function num(v, d) { if (v == null) return d; try { return v.tofloat() } catch (e) {} return d }
local function whole(v) { return num(v, 0.0).tointeger() }
local function truthy(v) { return v == true || v == 1 }
local function fname(f) { local v = get(f, "name"); return typeof v == "string" && v.len() > 0 ? v : null }
local function is_player(f) { return truthy(get(f, "isPlayerControlled")) }
local function camp() {
    try { local c = ::Campaign.current(); if (c != null && truthy(get(c, "isOpen"))) return c } catch (e) {}
    return null
}
local function add(t, k, n) { if (k in t) t[k] += n; else t[k] <- n }
// [[key, value], ...] biggest first; equal values in name order, so the log reads the same each time
local function ranked(t) {
    local out = []
    foreach (k, v in t) out.append([k, v])
    out.sort(function(a, b) {
        if (a[1] != b[1]) return a[1] > b[1] ? -1 : 1
        return a[0] < b[0] ? -1 : (a[0] > b[0] ? 1 : 0)
    })
    return out
}
local function top_text(t, n) {
    local rows = ranked(t), s = ""
    foreach (i, r in rows) { if (i >= n) break; s += (i > 0 ? ", " : "") + r[0] + " " + r[1] }
    if (rows.len() > n) s += ", +" + (rows.len() - n) + " more"
    return s == "" ? "none" : s
}
local function total(t) { local n = 0; foreach (k, v in t) n += v; return n }
local function secs(ms) { return format("%.1fs", ms.tofloat() / 1000.0) }

// ---------------------------------------------------------------- one faction's land armies
// { field = [row], towns = [row] } for the faction's current turn; towns holds the larger led stacks inside towns.
// row = { name, units, strength, x, y, idle, sieging, army, character }
// The army references are only good while this faction's turn start is being handled; nobody may keep them.
local function row_of(a, c, idle, sieging) {
    local nm = get(get(c, "record"), "fullName")
    return { name = nm == null ? "captain" : nm, units = whole(get(a, "unitCount")), strength = whole(get(a, "strength")),
             x = whole(get(c, "x")), y = whole(get(c, "y")), idle = idle, sieging = sieging, army = a, character = c }
}
local function scan_faction(f) {
    local out = { field = [], towns = [] }
    local n = whole(get(f, "armyCount"))
    for (local i = 0; i < n; i++) {
        local a = null
        try { a = f.army(i) } catch (e) { warn_once("army", "armies not readable: " + e); break }
        if (a == null || truthy(get(a, "isNavy"))) continue
        local c = get(a, "leader")
        if (c == null) continue                                   // an unled garrison
        if (get(a, "transportingNavy") != null) continue          // at sea
        if (get(a, "siege") != null) { out.field.append(row_of(a, c, false, true)); continue }
        if (get(a, "inSettlement") != null) {
            if (whole(get(a, "unitCount")) >= DATA.town_stack) out.towns.append(row_of(a, c, false, false))
            continue
        }
        if (get(a, "inFort") != null) continue
        local still = get(c, "sedentaryTurns")
        if (still == null) warn_once("still", "sedentaryTurns not readable; no army will count as idle")
        out.field.append(row_of(a, c, num(still, 0.0) >= 1.0, false))
    }
    return out
}
local function scan_of(f) {
    local nm = fname(f), turn = whole(get(camp(), "turnNumber"))
    if (nm == null) return null
    if (w.scan_turn != turn) { w.scan = {}; w.scan_turn = turn }
    if (!(nm in w.scan)) w.scan[nm] <- scan_faction(f)
    return w.scan[nm]
}

// ---------------------------------------------------------------- the whole map, once a round
local function read_map(c) {
    local out = { owner = {}, rebels = 0, ages = {}, sieges = [] }
    local slave = get(c, "slaveFactionId"), n = 0
    try { n = ::stratMap.regionCount() } catch (e) { warn_once("map", "regions not readable: " + e); return null }
    for (local i = 0; i < n; i++) {
        local r = null
        try { r = ::stratMap.region(i) } catch (e) { continue }
        local s = get(r, "settlement")
        if (s == null) continue
        local o = get(s, "owner"), on = fname(o)
        if (on == null) continue
        local rebel = on == DATA.rebels || (slave != null && get(o, "id") == slave)
        out.owner[i] <- rebel ? DATA.rebels : on
        if (rebel) out.rebels++
        local k = whole(get(s, "siegeCount")), age = -1, by = null
        for (local j = 0; j < k; j++) {
            local a = null
            try { a = s.siege(j) } catch (e) { continue }
            local t = whole(get(a, "siegeTurns"))
            if (a != null && t > age) { age = t; by = fname(get(a, "faction")) }
        }
        if (age >= 0) { add(out.ages, age, 1); out.sieges.append([get(s, "name"), by, age]) }
    }
    return out
}
local function compare(old, now) {
    local took = {}, won = 0, lost = 0
    foreach (id, on in now) {
        if (!(id in old) || old[id] == on) continue
        if (on == DATA.rebels) lost++
        else { add(took, on, 1); if (old[id] == DATA.rebels) won++ }
    }
    return { took = took, won = won, lost = lost }
}
local function band_text(money) {
    local counts = []
    foreach (b in DATA.bands) counts.append(0)
    foreach (nm, m in money) foreach (i, b in DATA.bands) if (b[0] == null || m < b[0]) { counts[i]++; break }
    local s = ""
    foreach (i, b in DATA.bands) if (counts[i] > 0) s += (s == "" ? "" : ", ") + b[1] + " " + counts[i]
    return s == "" ? "none" : s
}
local function age_text(ages) {
    local keys = [], s = ""
    foreach (k, v in ages) keys.append(k)
    keys.sort(@(a, b) a - b)
    foreach (k in keys) s += (s == "" ? "" : " ") + k + ":" + ages[k]
    return s
}
local function time_text(ms, slow) {
    local sum = total(ms)
    if (sum <= 0) return "AI turns not timed"
    local rows = ranked(ms), s = "AI turns " + secs(sum) + ", slowest " + rows[0][0] + " " + secs(rows[0][1])
    if (slow) {
        local n = 0
        foreach (r in rows) if (r[1] >= DATA.slow_ms) n++
        if (n > 1) s += " (" + n + " over " + secs(DATA.slow_ms) + ")"
    }
    return s
}

// ---------------------------------------------------------------- the longer summary
local function long_summary(now) {
    local sp = w.span
    if (sp.rounds == 0) { say("SUMMARY no full round recorded yet"); return }
    say("SUMMARY T" + sp.from + " to T" + w.turn + ", " + sp.rounds + " rounds")
    say("SUMMARY rebel towns " + sp.rebels0 + " -> " + now.rebels + "; towns that fell to rebels " + sp.lost)
    say("SUMMARY towns taken " + total(sp.took) + ": " + top_text(sp.took, DATA.top * 2))
    local long = {}
    foreach (k, v in sp.longest) if (v >= DATA.old_siege) long[k] <- v
    say("SUMMARY longest sieges (turns): " + top_text(long, DATA.top))
    say("SUMMARY idle field armies, total army-turns " + total(sp.idle) + ": " + top_text(sp.idle, DATA.top * 2))
    local rows = ranked(w.money), rich = "", poor = ""
    for (local i = 0; i < rows.len() && i < 5; i++) {
        rich += (i > 0 ? ", " : "") + rows[i][0] + " " + rows[i][1]
        local p = rows[rows.len() - 1 - i]
        poor += (i > 0 ? ", " : "") + p[0] + " " + p[1]
    }
    say("SUMMARY richest: " + rich + " | poorest: " + poor)
    say("SUMMARY " + time_text(sp.ms, false))
    local root = getroottable()
    foreach (fn in DATA.other_stats) if (fn in root) { try { say("SUMMARY " + root[fn]()) } catch (e) { warn_once(fn, fn + ": " + e) } }
}

// ---------------------------------------------------------------- closing a round
local function round_line(c, now, took) {
    local s = "T" + w.turn + " " + whole(get(c, "year")) + " | rebel towns " + now.rebels
    if (took == null) s += " (first reading)"
    else s += " (-" + took.won + " +" + took.lost + ") | took " + top_text(took.took, DATA.top)
    s += " | sieges " + now.sieges.len()
    if (now.sieges.len() > 0) {
        s += " (age " + age_text(now.ages) + ")"
        local old = ""
        foreach (x in now.sieges) if (x[2] >= DATA.old_siege) old += (old == "" ? "" : ", ") + x[0] + " by " + x[1] + " " + x[2]
        if (old != "") s += " old: " + old
    }
    if (w.money.len() > 0) {
        s += " | idle field armies " + total(w.idle) + " (" + top_text(w.idle, DATA.top) + "), town stacks " + w.stacks
        s += " | money " + band_text(w.money) + " | " + time_text(w.ms, true)
    }
    say(s)
}
local function close_round(c, turn) {
    local now = read_map(c)
    if (now == null) return
    local took = w.owner == null ? null : compare(w.owner, now.owner)
    w.turn = turn
    round_line(c, now, took)
    local sp = w.span
    if (sp.from == null) { sp.from = turn; sp.rebels0 = now.rebels }
    if (took != null) {
        sp.rounds++
        sp.lost += took.lost
        foreach (k, v in took.took) add(sp.took, k, v)
        foreach (k, v in w.idle) add(sp.idle, k, v)
        foreach (k, v in w.ms) add(sp.ms, k, v)
        foreach (x in now.sieges) { local k = x[0] + " by " + x[1]; if (!(k in sp.longest) || sp.longest[k] < x[2]) sp.longest[k] <- x[2] }
        if (sp.rounds >= DATA.summary_every) {
            long_summary(now)
            w.span = fresh_span()
            w.span.from = turn
            w.span.rebels0 = now.rebels
        }
    }
    w.owner = now.owner
    w.idle = {}; w.stacks = 0; w.money = {}; w.ms = {}
}

// ---------------------------------------------------------------- events
local function reset() {
    w.turn = null; w.owner = null; w.scan = {}; w.idle = {}; w.stacks = 0; w.money = {}; w.ms = {}; w.last = null; w.span = fresh_span()
}
local function stop_clock(c) {
    local t = get(c, "millisecondCount")
    if (w.last != null && t != null) { local d = whole(t) - w.last.at; if (d >= 0) add(w.ms, w.last.name, d) }
    w.last = null
    return t
}
local function on_turn(f) {
    local c = camp(), nm = fname(f)
    if (c == null || nm == null) return
    local t = stop_clock(c)
    local turn = whole(get(c, "turnNumber"))
    if (w.turn == null || turn != w.turn) close_round(c, turn)
    if (is_player(f) || nm == DATA.rebels) return
    local sc = scan_of(f), idle = 0
    foreach (a in sc.field) if (a.idle) idle++
    if (idle > 0) w.idle[nm] <- idle
    w.stacks += sc.towns.len()
    w.money[nm] <- whole(get(f, "money"))
    if (t != null) w.last = { name = nm, at = whole(t) }
}
local function listen(name, handler) { try { ::events.on(name, handler) } catch (e) { say("events.on(" + name + ") failed: " + e) } }
listen("unloadCampaign", function(...) { reset() })
listen("FactionTurnStart", function(e) {
    if (!w.on) return
    try { on_turn(get(e, "faction")) } catch (err) { warn_once("turn", "turn: " + err) }
})
// the army references die with the turn, and the scan must not outlive them
listen("FactionTurnEnd", function(e) {
    w.scan = {}
    if (!w.on) return
    try { local c = camp(); if (c != null) stop_clock(c) } catch (err) { warn_once("end", "turn end: " + err) }
})

getroottable().dlva_aiwatch_scan <- function(f) {
    try { return scan_of(f) } catch (e) { warn_once("scan", "scan: " + e) }
    return null
}
getroottable().dlva_aiwatch_now <- function() {
    local c = camp(), now = c == null ? null : read_map(c)
    if (now == null) { say("no campaign open"); return }
    if (w.turn == null) w.turn = whole(get(c, "turnNumber"))
    round_line(c, now, w.owner == null ? null : compare(w.owner, now.owner))
}
getroottable().dlva_aiwatch_summary <- function() {
    local c = camp(), now = c == null ? null : read_map(c)
    if (now == null) { say("no campaign open"); return }
    long_summary(now)
}
getroottable().dlva_aiwatch_on <- function(on) { w.on = on == true; if (!w.on) reset(); say("log " + (w.on ? "on" : "off")) }
say("module loaded (v1): read-only, summary every " + DATA.summary_every + " rounds")
