// ============================================================================
// dated_disasters.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Dated localized disasters (example: an earthquake) with a rising per-quarter chance over a window,
// reload-safe saved rolls, damage by exposure tier, and a paid repair card.
//
// SETTINGS
//   SHOCKS rows (date, window, tiers of settlements, damage), MOD gate.
//
// NEEDS
//   ::dlvaRex (00_core.nut)
//   ::dlvaSettlementsDamage, ::dlvaShocksVolatile, ::persistent.dlvaShocks
//
// Dated disasters that strike one place. The example entry: the Levant
// earthquake of 20 May 1202. Later dated shocks are new rows in SHOCKS.
//
// Clock: the engine's own (Campaign.year / season; winter Q1, spring Q2,
// summer Q3, autumn Q4). Turn 0 = 1180-Q3. One check per quarter.
//
// Occurrence : the window opens 20 quarters before
// the historical quarter. Per-quarter chance 4%, 7%, 10%, 13%, 16% for each
// year-band (4 checks each), then 60% in the historical quarter = 95.24% over
// the window. The roll is saved per quarter, so a reload cannot re-roll it.
// If it never fires, the window expires and nothing happens.
//
// Exposure: shaking follows geography, not ownership. Each exposed settlement
// has a tier. Severe: walls (core_building or castle chain) drop to 50%
// health, population -5%, 2 turns of unrest. Moderate: walls to 80%,
// population -2%, 1 turn of unrest. Each settlement is hit once (receipt).
//
// Response, per owning faction, once: the player gets one accept/decline card
// to pay for immediate repairs (REPAIR_COST per severe, half per moderate
// town); accept restores those walls to 100% at once, decline leaves them to
// the ordinary repair queue. An AI owner pays when it holds 3x the cost.
// No answer by next quarter = decline. Rebels never pay.
//
// Console (sq ...): ::dlva_shocks_probe()          state to system.log
//                   ::dlva_shocks_force("levant_1202")  fire on next check
//                   ::dlva_shocks_tick()           run the quarterly check now
// Log lines start with "[SHOCKS]". Save state: ::persistent.dlvaShocks.
// ============================================================================

local P = "[SHOCKS] "
local LIVE = true
local MOD = "YOUR_MOD_FOLDER"
local PIC = "disaster_earthquake"
local CHOICE = "disaster_earthquake"      // choice counter key: disaster_earthquake_accepted / _declined
local REPAIR_COST = 400
local LAST_Q = 1699 * 4 + 3               // no new authored occurrence after 1699-Q4
local WALL_CHAINS = ["core_building", "castle"]

local SHOCKS = [
    { id = "levant_1202", year = 1202, season = 1,   // 20 May 1202 = spring = Q2
      title = "The earth shakes in the Levant",
      body = "A great earthquake runs along the Jordan rift from Syria to Palestine. Walls and towers fall in the coastal cities and the inland towns.",
      exposure = [
        ["Acre_Province", 2], ["Sidon_Province", 2], ["Tripolis_Syria_Province", 2], ["Tartus_Province", 2],
        ["Damascus_Province", 2], ["Hama_Province", 2],
        ["Homs_Province", 1], ["Jerusalem_Province", 1]   // Nablus area
      ] }
]
local BANDS = [4, 7, 10, 13, 16]
local PEAK = 60

local function log(m) { try { println(P + m) } catch (e) {} }
local function S(v) { try { return v == null ? "null" : v.tostring() } catch (e) { return "?" } }
local RNG = { f = null, seed = 104729 }
try { RNG.f = require("math").rand } catch (e) {}
local function roll100() {
    if (RNG.f != null) { try { return RNG.f() % 100 } catch (e) {} }
    RNG.seed = (RNG.seed * 1103515245 + 12345) & 0x7FFFFFFF
    return (RNG.seed >> 8) % 100
}

// ---------------------------------------------------------------- state (no nulls in persistent)
local function store() {
    local s = null
    try {
        if (!("dlvaShocks" in ::persistent)) ::persistent.dlvaShocks <- {}
        s = ::persistent.dlvaShocks
    } catch (e) {
        if (!("dlvaShocksVolatile" in getroottable())) ::dlvaShocksVolatile <- {}
        s = ::dlvaShocksVolatile
    }
    local def = { lastQ = -1, rolls = {}, done = {}, forced = {}, receipts = {}, asks = {}, history = [] }
    foreach (k, v in def) if (!(k in s)) s[k] <- v
    return s
}
local function note(text) {
    local s = store()
    s.history.insert(0, text)
    while (s.history.len() > 30) s.history.pop()
    log(text)
}

// ---------------------------------------------------------------- game access
local function active() { try { return ::game.modName() == MOD } catch (e) { return true } }
local function campaign() { try { return ::Campaign.current() } catch (e) { return null } }
// the shared turn-counter clock of 01_event_engine
local function quarterNow() { try { return ::dlvaInc.quarter() } catch (e) { return -1 } }
local function qLabel(q) { try { return ::dlvaInc.label(q) } catch (e) {} return q < 0 ? "-" : S(q / 4) + "-Q" + S(q % 4 + 1) }
local function isPlayer(f) { try { return f.isPlayerControlled == 1 || f.isPlayerControlled == true } catch (e) { return false } }
local function counter(name) { try { local v = ::game.eventCounter(name); return v == null ? 0 : v } catch (e) { return 0 } }
local REGIONS = { map = null }
local function regionByName(name) {
    if (REGIONS.map == null) {
        REGIONS.map = {}
        try {
            local n = ::stratMap.regionCount()
            for (local i = 0; i < n; i++) { local r = ::stratMap.region(i); if (r != null) REGIONS.map[r.name] <- i }
        } catch (e) { log("region scan failed: " + e) }
    }
    if (!(name in REGIONS.map)) return null
    try { return ::stratMap.region(REGIONS.map[name]) } catch (e) { return null }
}
local function settlementOf(r) { if (r == null) return null; try { return r.settlement } catch (e) { return null } }
local function townName(st) { try { return st.displayName } catch (e) {} try { return st.name } catch (e) {} return "?" }
local function factionById(id) {
    try {
        local n = ::game.factionCount()
        for (local i = 0; i < n; i++) { local f = ::game.faction(i); if (f != null && f.id == id) return f }
    } catch (e) {}
    return null
}
local function walls(st) {
    foreach (c in WALL_CHAINS) { local b = null; try { b = st.buildingOfChain(c) } catch (e) {} if (b != null) return b }
    return null
}
local function receipt(key) {
    local s = store()
    if (key in s.receipts) return false
    s.receipts[key] <- quarterNow()
    return true
}

// ---------------------------------------------------------------- occurrence
local function chanceFor(sh, q) {
    local peak = sh.year * 4 + sh.season
    local d = peak - q                     // quarters before the historical quarter
    local step = 1
    try { step = ::dlvaInc.qpt() } catch (e) {}
    if (d <= 0 && d > -step) return PEAK   // the turn that spans the historical quarter
    if (d < 0 || d > 20) return -1         // outside the window
    local p = BANDS[(20 - d) / 4 < 5 ? (20 - d) / 4 : 4]
    // one roll now stands for `step` quarters; keep the chance over the window the same
    local miss = 1.0
    for (local i = 0; i < step; i++) miss = miss * (100 - p) / 100.0
    return (100.0 - miss * 100.0 + 0.5).tointeger()
}

local function strike(sh, q) {
    local s = store()
    s.done[sh.id] <- q
    local owners = {}                       // faction id -> { severe = n, moderate = n, towns = [] }
    local lines = ""
    foreach (ex in sh.exposure) {
        local r = regionByName(ex[0]), st = settlementOf(r)
        if (st == null) { log(sh.id + ": exposure region " + ex[0] + " not found"); continue }
        if (!receipt(sh.id + ":" + ex[0])) continue
        local tier = ex[1], b = walls(st)
        local hp = tier >= 2 ? 50 : 80
        if (b != null) try { if (b.health > hp) b.health = hp } catch (e) { log("wall damage failed: " + e) }
        try { st.population = st.population - st.population * (tier >= 2 ? 5 : 2) / 100 } catch (e) { log("population failed: " + e) }
        try { ::dlvaRex.addUnrest(st, (tier >= 2 ? 2 : 1)) } catch (e) { log("turmoil failed: " + e) }
        try { if ("dlvaSettlementsDamage" in getroottable()) ::dlvaSettlementsDamage(r.id, sh.title) } catch (e) {}
        lines += "\n" + townName(st) + (tier >= 2 ? ": walls broken, many dead" : ": walls cracked, some dead")
        local oid = -1
        try { oid = st.owner.id } catch (e) {}
        if (oid >= 0) {
            local key = oid.tostring()
            if (!(key in owners)) owners[key] <- { severe = 0, moderate = 0, towns = [] }
            if (tier >= 2) owners[key].severe++; else owners[key].moderate++
            owners[key].towns.append(ex[0])
        }
    }
    note(qLabel(q) + " " + sh.id + " struck" + lines)
    try { campaign().raiseEvent(PIC, sh.title, sh.body + "\n" + lines, false, -1, -1) } catch (e) {
        try { ::game.showHistoricEvent(PIC, sh.title, sh.body + "\n" + lines) } catch (x) { log("notice failed: " + x) }
    }
    // Responses: one per owning faction.
    foreach (key, o in owners) {
        local f = factionById(key.tointeger())
        if (f == null) continue
        local fname = ""
        try { fname = f.name } catch (e) {}
        if (fname == "slave") continue
        local cost = REPAIR_COST * o.severe + REPAIR_COST / 2 * o.moderate
        s.asks[sh.id + ":" + key] <- { shock = sh.id, fid = key.tointeger(), cost = cost, towns = o.towns, q = q,
            stage = isPlayer(f) ? "asked" : "ai", acc = counter(CHOICE + "_accepted"), dec = counter(CHOICE + "_declined") }
        if (isPlayer(f)) {
            try { campaign().raiseEvent(CHOICE, "Repair the broken walls?",
                "Your towns struck by the earthquake can be repaired at once for " + cost + " florins.\n\nAccept: pay and restore their walls now.\nDecline: leave the repairs to the ordinary building queue.",
                true, -1, -1, [f.id]) } catch (e) { log("repair card failed: " + e) }
        }
    }
}

local function settleAsk(id, a, pay) {
    if (!receipt("ask:" + id)) { a.stage = "closed"; return }
    local f = factionById(a.fid)
    a.stage = "closed"
    if (!pay || f == null) { note(id + ": repairs left to the queue"); return }
    try { f.money = f.money - a.cost } catch (e) { log("money failed: " + e); return }
    foreach (rn in a.towns) {
        local st = settlementOf(regionByName(rn)), b = st == null ? null : walls(st)
        local oid = -1
        try { oid = st.owner.id } catch (e) {}
        if (b != null && oid == a.fid) try { b.health = 100 } catch (e) { log("repair failed: " + e) }
    }
    note(id + ": " + a.cost + " florins paid, walls repaired")
}

local function readChoices() {
    if (!LIVE || !active()) return
    local s = store(), q = quarterNow()
    foreach (id, a in s.asks) {
        if (a.stage == "ai") {
            local f = factionById(a.fid), m = 0
            try { m = f.money } catch (e) {}
            settleAsk(id, a, m >= a.cost * 3)
        } else if (a.stage == "asked") {
            if (counter(CHOICE + "_accepted") > a.acc) settleAsk(id, a, true)
            else if (counter(CHOICE + "_declined") > a.dec) settleAsk(id, a, false)
            else if (q > a.q) settleAsk(id, a, false)
        }
    }
}

local function quarterly() {
    if (!LIVE || !active()) return
    local c = campaign()
    if (c == null) return
    try { if (!c.isOpen) return } catch (e) {}
    local s = store(), q = quarterNow()
    if (q < 0 || q == s.lastQ) return
    s.lastQ = q
    REGIONS.map = null
    readChoices()
    if (q > LAST_Q) return
    foreach (sh in SHOCKS) {
        if (sh.id in s.done) continue
        local forced = sh.id in s.forced
        local ch = chanceFor(sh, q)
        if (!forced && ch < 0) {
            if (q > sh.year * 4 + sh.season && !((sh.id + ":expired") in s.rolls)) { s.rolls[sh.id + ":expired"] <- q; note(sh.id + " window closed without an occurrence") }
            continue
        }
        local key = sh.id + ":" + q
        if (!(key in s.rolls)) s.rolls[key] <- roll100()     // saved: a reload cannot re-roll this quarter
        if (forced || s.rolls[key] < ch) {
            if (forced) s.forced.$rawdelete(sh.id)
            strike(sh, q)
        } else log(qLabel(q) + " " + sh.id + " roll " + s.rolls[key] + " vs " + ch + "%: no occurrence")
    }
}

// ---------------------------------------------------------------- hooks
local ticks = 0
::events.on("turnChanged", function(...) { try { quarterly() } catch (e) { log("turn failed: " + e) } })
::events.on("FactionTurnStart", function(e) { try { if (isPlayer(e.faction)) quarterly() } catch (x) { log("turn start failed: " + x) } })
::events.on("campaignTick", function(...) {
    if (++ticks % 30 != 0) return
    try { readChoices() } catch (e) { log("choice check failed: " + e) }
})

// ---------------------------------------------------------------- console helpers
::dlva_shocks_probe <- function() {
    local s = store(), q = quarterNow()
    log("now " + qLabel(q))
    foreach (sh in SHOCKS) log("  " + sh.id + (sh.id in s.done ? " struck " + qLabel(s.done[sh.id]) : " pending, chance this quarter " + S(chanceFor(sh, q))))
    foreach (id, a in s.asks) log("  ask " + id + " stage " + a.stage + " cost " + a.cost)
    foreach (k, v in s.receipts) log("  receipt " + k + " at " + qLabel(v))
    foreach (h in s.history) log("  " + h)
}
::dlva_shocks_force <- function(id) {
    store().forced[id] <- true
    store().lastQ = -1
    log(id + " forced; call ::dlva_shocks_tick() to run the check now")
}
::dlva_shocks_tick <- function() { store().lastQ = -1; quarterly() }

log("loaded" + (LIVE ? "" : " (dry run)"))
