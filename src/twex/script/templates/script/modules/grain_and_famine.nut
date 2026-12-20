// ============================================================================
// grain_and_famine.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Grain stores, shortage and famine stages judged against each town's own learned seasonal normal,
// paid relief, delivery contracts drawn at signing (reload-safe), displacement along protected routes.
//
// SETTINGS
//   Costs, caps, AI odds.
//
// NEEDS
//   ::dlvaInc
//
// Harvests are judged against each town's OWN normal for that season, learned
// over its first year (a northern town's usual poor winter is not a shortage);
// famine counts only when it is new (threat rises to 2+); AI towns take up a
// shortage at 13% per season.
// Runs for EVERY settlement; uses 01_event_engine for cards, receipts,
// promises and the chronicle.
//
//   - Seasonal stores: each town keeps a grain reserve (cap 1 + farming
//      level / 2, at most 3). A good autumn (for that town) adds one; a poor
//      autumn takes one if any is left.
//   - Crisis stages: two harvests well below the town's normal in the last
//      four seasons, or a NEW famine warning (threat 2+), open a SHORTAGE. An unresolved shortage that
//      meets famine threat 2+ becomes a FAMINE; it closes on recovery.
//   - Relief paid by crown or governor: buying grain costs 300-1500 florins
//      by town size; a town with a governor splits the cost with his household.
//   - Famine, displacement, recovery: rationing or a failed delivery during
//      famine sends 3% of the people along a protected route (a land frontier
//      to a town of the same owner, not under siege) to the best-fed
//      neighbour, or into the countryside if none qualifies.
//   Contracts: the delivery result is drawn when the contract is signed and
//   saved, so a reload cannot change it. Partial or failed deliveries open a
//   hearing that refunds part of the price. No new shortage after 1699-Q4;
//   running ones finish. Cooldown 10 seasons per town after it closes.
// Console: sq ::dlva_grain_probe("London_Province")   sq ::dlva_grain_force("London_Province")
// Log: "[GRAIN]".
// ============================================================================

// Turn counts in this file are written for 4 turns a year; T4(n) gives the same span of years at
// your campaign's own rate (from the descr_strat timescale; 2 when it cannot be read).
local function dlvaTpy() {
    try { local t = ::Campaign.current().timescale; if (t > 0) { local n = (1.0 / t + 0.5).tointeger(); if (n >= 1 && n <= 12) return n } } catch (e) {}
    return 2
}
local DLVA_TPY = dlvaTpy()
local function T4(n) { local v = (n * DLVA_TPY + 2) / 4; return v < 1 ? 1 : v }
local P = "[GRAIN] "
local function log(m) { try { println(P + m) } catch (e) {} }
local COOLDOWN = 10
local CHANCE_FULL = 60, CHANCE_PARTIAL = 25
local LEARN = T4(4)                        // turns of observation (a year) before a town can have a shortage
local PLAYER_RATE = 35                     // percent per eligible turn for the player's towns (was every time)
local AI_RATE = 13                         // percent per eligible season for AI-owned towns
local function I() { return ::dlvaInc }
local function st() { return I().store("grain", { towns = {}, forced = {} }) }
local function town(k) {
    local T = st().towns
    if (!(k in T)) T[k] <- { obs = [], norm = [-1, -1, -1, -1], seen = 0, lastFam = 0, reserve = 1, cool = -1, stage = "none", inc = "", cost = 0, result = "", due = -1, asked = -1, fid = -1 }
    local t = T[k]
    if (!("norm" in t)) { t.norm <- [-1, -1, -1, -1]; t.seen <- 0; t.lastFam <- 0; t.obs = [] }
    return t
}
local function capOf(r) { local f = 0; try { f = r.farmingLevel } catch (e) {} local c = 1 + f / 2; return c > 3 ? 3 : c }
local function costOf(s) { local p = 0; try { p = s.population } catch (e) {} local c = p / 20; return c < 300 ? 300 : (c > 1500 ? 1500 : c) }
local function governed(s) { try { return s.governor != null } catch (e) { return false } }
local function unrest(s, turns, pct) {
    try { s.turmoil = s.turmoil + turns } catch (e) {}
    if (pct > 0) try { s.population = s.population - s.population * pct / 100 } catch (e) {}
}
local function famineLevel(r) { try { return r.famineThreat } catch (e) { return 0 } }

// 16: move people along a protected route
local function displace(r, s, pct) {
    local moved = 0
    try { moved = s.population * pct / 100 } catch (e) { return }
    if (moved <= 0) return
    local own = I().ownerId(s), best = null, bestH = -1
    try {
        for (local i = 0; i < r.neighbourCount; i++) {
            local n = r.neighbour(i), nr = null
            try { nr = n.region } catch (e) {}
            if (nr == null) continue
            local ns = I().settlementOf(nr), ok = false
            try { ok = ns != null && I().ownerId(ns) == own && ns.siegeCount == 0 && n.crossingCount > 0 && !n.isBlocked } catch (e) {}
            if (!ok) continue
            local h = 1
            try { h = nr.harvestSuccess - nr.famineThreat } catch (e) {}
            if (h > bestH) { best = ns; bestH = h }
        }
    } catch (e) { log("route scan failed: " + e) }
    try { s.population = s.population - moved } catch (e) {}
    if (best != null) {
        try { best.population = best.population + moved } catch (e) {}
        I().news("Hungry families take the road", "" + moved + " people leave " + I().townName(s) + " for " + I().townName(best) + ".", [own], r.id)
    } else I().news("Hungry families take the road", "" + moved + " people leave " + I().townName(s) + " for the countryside.", [own], r.id)
}

local function close(k, t, why) {
    local q = I().quarter()
    t.stage = "none"; t.cool = q + COOLDOWN; t.result = ""; t.due = -1; t.cost = 0
    I().chronicle("Grain at " + I().townName(I().settlementOf(I().region(k.tointeger()))) + ": " + why + ".", k.tointeger())
}

local function outcome(k, what) {
    local t = town(k), r = I().region(k.tointeger()), s = I().settlementOf(r)
    if (s == null || !I().once(t.inc + ":" + what)) return
    local own = I().ownerId(s), name = I().townName(s), fam = famineLevel(r)
    if (what == "reserve") {
        t.reserve = t.reserve - 1
        I().news("The reserve is opened", "The council of " + name + " releases its stored grain. Reserve left: " + t.reserve + ".", [own], r.id)
        close(k, t, "reserve opened")
    } else if (what == "ration") {
        unrest(s, 1, 1)
        if (fam >= 2) displace(r, s, 3)
        I().news("Grain is rationed", name + " rations what remains in its market. The streets grow restless.", [own], r.id)
        close(k, t, "rationed")
    } else if (what == "full") {
        I().news("The grain ships arrive", "The contracted cargo reaches " + name + " in full. The shortage ends.", [own], r.id)
        close(k, t, "contract delivered in full")
    } else if (what == "partial" || what == "none") {
        unrest(s, what == "none" ? 2 : 1, what == "none" ? 3 : 1)
        if (what == "none" && fam >= 2) displace(r, s, 3)
        t.stage = "hearing"; t.due = I().quarter() + 1
        I().news(what == "none" ? "The grain never comes" : "Only part of the cargo arrives",
            (what == "none" ? "No cargo reaches " : "Half the contracted grain reaches ") + name + ". The council will hear the merchants next season.", [own], r.id)
    } else if (what == "hearing") {
        local back = t.result == "partial" ? t.cost / 4 : t.cost / 2
        local f = I().factionById(own)
        if (f != null) try { f.money = f.money + back } catch (e) {}
        I().news("The town hears the grain contract", "The merchants repay " + back + " florins to " + name + ".", [own], r.id)
        close(k, t, "hearing: " + back + " florins refunded")
    }
}

local function handlers() {
    I().handle("grain_shortage", {
        accept = function(d) {
            local t = town(d.key)
            if (t.stage != "asked") return
            local r = I().region(d.key.tointeger()), s = I().settlementOf(r), f = I().factionById(t.fid)
            if (s == null || f == null || I().ownerId(s) != t.fid || !I().once(t.inc + ":contract")) return
            local roll = I().roll100()
            t.result = roll < CHANCE_FULL ? "full" : (roll < CHANCE_FULL + CHANCE_PARTIAL ? "partial" : "none")
            t.cost = d.cost
            t.due = I().quarter() + 1 + I().roll100() % 2
            t.stage = "shipment"
            local paid = d.gov ? d.cost / 2 : d.cost
            try { f.money = f.money - paid } catch (e) {}
            local pid = I().promise("grain_contract", -1, t.fid, t.due, "Merchants deliver grain to " + I().townName(s) + " for " + d.cost + " florins" + (d.gov ? " (half paid by the governor's household)" : "") + ".")
            t.inc = t.inc + "|" + pid
            log(I().townName(s) + " contract signed, due " + I().label(t.due) + ", saved result " + t.result)
        },
        decline = function(d) {
            local t = town(d.key)
            if (t.stage != "asked") return
            outcome(d.key, t.reserve > 0 ? "reserve" : "ration")
        },
        ai = function(d) { local f = I().factionById(town(d.key).fid); try { return town(d.key).reserve == 0 && f.money > d.cost * 3 } catch (e) { return false } }
    })
}

local function step(q) {
    local S = st()
    foreach (r in I().regions()) {
        local s = I().settlementOf(r)
        if (s == null) continue
        local k = r.id.tostring(), own = I().ownerId(s)
        if (own < 0) continue
        local t = town(k), h = 1, fam = famineLevel(r), season = q % 4
        try { h = r.harvestSuccess } catch (e) {}
        // Judge against this town's own normal for the season (x10, moving average).
        local b = t.norm[season]
        local poorNow = b >= 0 && h * 10 <= b - 8
        local goodNow = b >= 0 && h * 10 >= b + 8
        t.norm[season] = b < 0 ? h * 10 : (b * 3 + h * 10) / 4
        t.seen++
        t.obs.insert(0, poorNow ? 1 : 0)
        while (t.obs.len() > 4) t.obs.pop()
        local newFamine = fam >= 2 && t.lastFam < 2
        t.lastFam = fam
        // 15: autumn stores
        if (I().covers(3)) {
            local cap = capOf(r)
            if ((goodNow || h >= 2) && t.reserve < cap) t.reserve++
            else if (poorNow && t.reserve > 0) t.reserve--
        }
        // authority lost
        if (t.stage != "none" && t.fid != own) { close(k, t, "authority lost"); continue }
        // running stages
        if (t.stage == "asked" && q > t.asked) { local d = { key = k, cost = 0, gov = false }; I().handlers.grain_shortage.decline(d); continue }
        if (t.stage == "shipment" && q >= t.due) {
            local pid = t.inc.indexof("|") == null ? "" : t.inc.slice(t.inc.indexof("|") + 1)
            if (pid != "") I().settlePromise(pid, t.result == "full")
            outcome(k, t.result); continue
        }
        if (t.stage == "hearing" && q >= t.due) { outcome(k, "hearing"); continue }
        // 4: famine stage escalation (notice once per incident)
        if ((t.stage == "asked" || t.stage == "shipment") && fam >= 2 && I().once(t.inc + ":famine"))
            I().news("Famine", "Shortage has become famine at " + I().townName(s) + ".", [own], r.id)
        // open a shortage
        if (t.stage != "none" || q > I().LAST_Q) continue
        local forced = k in S.forced
        local poor = 0
        foreach (o in t.obs) poor += o
        if (!forced && (q < t.cool || t.seen <= LEARN || !(poor >= 2 || newFamine))) continue
        local mine = I().isPlayer(I().factionById(own))
        if (!forced && I().roll100() >= (mine ? PLAYER_RATE : AI_RATE)) continue
        // one open shortage at a time for the player
        if (!forced && mine) { local busy = false; foreach (ok, ot in S.towns) if (ot.stage != "none" && ot.fid == own) busy = true; if (busy) continue }
        if (forced) S.forced.$rawdelete(k)
        t.stage = "asked"; t.asked = q; t.fid = own
        t.inc = "grain-" + k + "-" + q
        local cost = costOf(s), gov = governed(s)
        local fallback = t.reserve > 0 ? "open the town reserve (" + t.reserve + " left)" : "ration the market (the reserve is empty)"
        I().chronicle("Grain runs low at " + I().townName(s) + ".", r.id)
        I().ask("grain_shortage", own, "The grain stores run low at " + I().townName(s),
            "Village growers and the bakers of " + I().townName(s) + " ask how much grain the council can release.\n\n" +
            "Accept: contract grain from merchants for " + cost + " florins" + (gov ? ", half paid by the governor's household" : "") + ". Relief comes only if the ships arrive, in one or two seasons.\n\n" +
            "Decline: " + fallback + ".", { key = k, cost = cost, gov = gov })
    }
}

local BOOT = { done = false }
local function boot() {
    if (BOOT.done || !("dlvaInc" in getroottable())) return
    BOOT.done = true
    handlers()
    I().onQuarter(step)
    log("registered")
}
boot()
::events.on("campaignTick", function(...) { if (!BOOT.done) try { boot() } catch (e) { log("boot failed: " + e) } })

local function keyOf(name) { local r = I().region(name); try { return r.id.tostring() } catch (e) { return "" } }
::dlva_grain_probe <- function(regionName) {
    local k = keyOf(regionName)
    if (k == "") { log("no region " + regionName); return }
    local t = town(k)
    log(regionName + ": stage " + t.stage + " reserve " + t.reserve + " result " + t.result + " due " + I().label(t.due) + " cooldown " + I().label(t.cool) + " harvests " + t.obs.len())
}
::dlva_grain_force <- function(regionName) {
    local k = keyOf(regionName)
    if (k == "") { log("no region " + regionName); return }
    st().forced[k] <- true
    log(regionName + " shortage forced; call ::dlva_inc_tick()")
}
::dlva_grain_force_result <- function(regionName, res) {
    local k = keyOf(regionName), t = town(k)
    if (t.stage != "shipment") { log("no signed contract at " + regionName); return }
    t.result = res; t.due = I().quarter()
    log(regionName + " result set to " + res + ", due now; call ::dlva_inc_tick()")
}
log("loaded")
