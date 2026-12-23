// ============================================================================
// siege_aftermath_and_revolts.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Settlement aftermath on the incidents core: post-siege cards, market reopening, lasting damage,
// revolt stages, winter quarters. Every change is detected by comparing this quarter with the saved
// last quarter.
//
// SETTINGS
//   Costs, thresholds, wall chain names (core_building, castle).
//
// NEEDS
//   ::dlvaRex (00_core.nut)
//   ::dlvaInc, ::dlvaSettlementsDamage
//
// Settlements, on top of 01_event_engine.
//   - After a siege: a town that changes hands, or is relieved, gets one card.
//   - Market reopening: a captured town's market stays shut for a season
//      unless its new owner grants dues relief.
//   - Lasting damage: a town damaged three times in five years (siege
//      captures and earthquakes) has impaired fields until someone pays to repair.
//   - Local revolt stages: two low-order seasons open a case; it can calm,
//      be suppressed, or end in rebel rule and a later recapture.
//   - Winter quarters: in winter, a player field army standing in its own
//      land outside a town asks for paid billets.
// Every state change is detected by comparing this quarter with the saved
// last quarter, so it never depends on event payload fields.
// Console: sq ::dlva_settlements_probe()   Log: "[SETTLE]".
// ============================================================================

local P = "[SETTLE] "
local function log(m) { try { println(P + m) } catch (e) {} }
local WALL_CHAINS = ["core_building", "castle"]
local REPAIR_COST = 300
local DAMAGE_LIMIT = 3, DAMAGE_WINDOW = 20, FIELD_REPAIR_COST = 800
local LOW_ORDER = 50
local BILLET_COST = 100

local function I() { return ::dlvaInc }
local function st() {
    return I().store("settlements", { towns = {}, markets = {}, damage = {}, impaired = {}, revolts = {}, billets = {} })
}
local function walls(s) {
    foreach (c in WALL_CHAINS) { local b = null; try { b = s.buildingOfChain(c) } catch (e) {} if (b != null) return b }
    return null
}
local function isRebel(s) { try { return s.owner.name == "slave" } catch (e) { return false } }
local function regionKey(r) { try { return r.id.tostring() } catch (e) { return "-1" } }

// Lets dated_disasters (or any module) report damage: ::dlvaSettlementsDamage(regionId, why)
::dlvaSettlementsDamage <- function(regionId, why) {
    try {
        local d = st().damage, k = regionId.tostring()
        if (!(k in d)) d[k] <- []
        d[k].append(I().quarter())
        I().chronicle("Damage at " + I().townName(I().settlementOf(I().region(regionId))) + ": " + why, regionId)
    } catch (e) { log("damage report failed: " + e) }
}

// ---------------------------------------------------------------- 21 + 17
local function handlers() {
    I().handle("settle_after_siege", {
        accept = function(d) {
            local s = I().settlementOf(I().region(d.region)), f = I().factionById(d.fid)
            if (s == null || f == null || I().ownerId(s) != d.fid) return
            try { f.money = f.money - REPAIR_COST } catch (e) {}
            local b = walls(s)
            if (b != null) try { b.health = 100 } catch (e) {}
            try { if (::dlvaRex.unrestOf(s) > 0) ::dlvaRex.addUnrest(s, -1) } catch (e) {}
            I().chronicle(I().fname(f) + " paid for urgent repairs at " + I().townName(s) + ".", d.region)
        },
        decline = function(d) {
            local s = I().settlementOf(I().region(d.region))
            if (s == null || I().ownerId(s) != d.fid) return
            try { ::dlvaRex.addUnrest(s, 1) } catch (e) {}
            I().chronicle("The garrison of " + I().townName(s) + " was given emergency powers; the townsfolk resent it.", d.region)
        },
        ai = function(d) { local f = I().factionById(d.fid); try { return f.money > REPAIR_COST * 4 } catch (e) { return false } }
    })
    I().handle("settle_market", {
        accept = function(d) {
            local s = I().settlementOf(I().region(d.region))
            if (s == null || I().ownerId(s) != d.fid) return
            try { s.tradeBlocked = false; s.taxLevel = 0 } catch (e) {}
            st().markets[d.region.tostring()] <- { until = I().quarter() + 2, relief = true, fid = d.fid }
            I().chronicle("Dues relief reopened the market of " + I().townName(s) + " for two seasons of low taxes.", d.region)
        },
        decline = function(d) {
            st().markets[d.region.tostring()] <- { until = I().quarter() + 1, relief = false, fid = d.fid }
            I().chronicle("The market of " + I().townName(I().settlementOf(I().region(d.region))) + " stays shut until order returns.", d.region)
        },
        ai = function(d) { return I().roll100() < 50 }
    })
    // ------------------------------------------------------------ 23
    I().handle("settle_fields", {
        accept = function(d) {
            local r = I().region(d.region), f = I().factionById(d.fid)
            if (r == null || f == null) return
            try { f.money = f.money - FIELD_REPAIR_COST } catch (e) {}
            local k = d.region.tostring(), im = st().impaired
            if (k in im) { try { r.farmingLevel = im[k].farming } catch (e) {} im.$rawdelete(k) }
            st().damage[k] <- []
            I().chronicle("Fields, ditches and bridges around " + I().townName(I().settlementOf(r)) + " were repaired.", d.region)
        },
        decline = function(d) {},
        ai = function(d) { local f = I().factionById(d.fid); try { return f.money > FIELD_REPAIR_COST * 3 } catch (e) { return false } }
    })
    // ------------------------------------------------------------ 25
    I().handle("settle_revolt", {
        accept = function(d) {
            local s = I().settlementOf(I().region(d.region))
            if (s == null || I().ownerId(s) != d.fid) return
            try { s.taxLevel = 0 } catch (e) {}
            local rv = st().revolts, k = d.region.tostring()
            if (k in rv) { rv[k].stage = "pause"; rv[k].until = I().quarter() + 4 }
            I().promise("revolt_terms", d.fid, d.fid, I().quarter() + 4, "Low taxes for a year at " + I().townName(s) + " to end the rising.")
            I().chronicle("Negotiated pause at " + I().townName(s) + ": taxes lowered for a year.", d.region)
        },
        decline = function(d) {
            local s = I().settlementOf(I().region(d.region))
            if (s == null || I().ownerId(s) != d.fid) return
            try { ::dlvaRex.addUnrest(s, 1) } catch (e) {}
            local rv = st().revolts, k = d.region.tostring()
            if (k in rv) rv[k].stage = "suppressed"
            I().chronicle("The rising at " + I().townName(s) + " was put down by force.", d.region)
        },
        ai = function(d) { return I().roll100() < 60 }
    })
    // ------------------------------------------------------------ 19
    I().handle("settle_billets", {
        accept = function(d) {
            local f = I().factionById(d.fid)
            try { f.money = f.money - BILLET_COST * d.armies } catch (e) {}
            I().chronicle(I().fname(f) + " paid winter billets for " + d.armies + " armies.")
        },
        decline = function(d) {
            foreach (rid in d.regions) {
                local s = I().settlementOf(I().region(rid))
                if (s != null && I().ownerId(s) == d.fid) try { ::dlvaRex.addUnrest(s, 1) } catch (e) {}
            }
            I().chronicle("Troops took winter quarters without pay; the towns they lodged in are angry.")
        },
        ai = function(d) { return true }
    })
}

// ---------------------------------------------------------------- quarterly
local function step(q) {
    local S = st()
    foreach (r in I().regions()) {
        local s = I().settlementOf(r)
        if (s == null) continue
        local k = regionKey(r), rid = r.id
        local own = I().ownerId(s), sieged = 0, order = 100
        try { sieged = s.siegeCount } catch (e) {}
        try { order = s.publicOrderLastTurn } catch (e) {}
        if (!(k in S.towns)) { S.towns[k] <- { o = own, sg = sieged, low = 0 }; continue }
        local t = S.towns[k]
        // 21: capture or relief
        if (own != t.o && own >= 0 && t.o >= 0) {
            local id = "cap:" + k + ":" + q
            if (I().once(id)) {
              if (!isRebel(s)) {
                I().news("A town changes hands", I().townName(s) + " has passed to " + I().fname(s.owner) + ".", [own, t.o], rid)
                I().ask("settle_after_siege", own, "The town after its capture",
                    I().townName(s) + " is yours, but its walls are broken and its people afraid.\n\nAccept: pay " + REPAIR_COST + " florins for urgent repairs.\nDecline: give the garrison emergency powers (more unrest).",
                    { region = rid, fid = own })
                ::dlvaSettlementsDamage(rid, "taken by force")
                // 17: market shut for the season
                try { s.tradeBlocked = true } catch (e) {}
                S.markets[k] <- { until = q + 1, relief = false, fid = own }
                I().ask("settle_market", own, "Reopen the market?",
                    "The merchants of " + I().townName(s) + " will not return without guarantees.\n\nAccept: grant dues relief (low taxes for two seasons) and reopen now.\nDecline: keep the market shut for a season.",
                    { region = rid, fid = own })
              }
                // 25: rebels took it from a lord, or a lord took it back
                if (k in S.revolts) {
                    local rv = S.revolts[k]
                    if (isRebel(s)) { rv.stage = "rival"; I().chronicle("Rebels hold " + I().townName(s) + ".", rid) }
                    else if (rv.stage == "rival") { I().chronicle("The rising at " + I().townName(s) + " ends with the town retaken.", rid); S.revolts.$rawdelete(k) }
                }
            }
        } else if (own == t.o && t.sg > 0 && sieged == 0 && I().once("relief:" + k + ":" + q)) {
            I().news("A siege is lifted", "The siege of " + I().townName(s) + " is over. The town holds.", [own], rid)
        }
        // 17: keep the market shut until its date
        if (k in S.markets) {
            local m = S.markets[k]
            if (q >= m.until || own != m.fid) {
                if (!m.relief) try { s.tradeBlocked = false } catch (e) {}
                S.markets.$rawdelete(k)
            } else if (!m.relief) try { s.tradeBlocked = true } catch (e) {}
        }
        // 23: lasting damage
        if (k in S.damage) {
            local recent = []
            foreach (dq in S.damage[k]) if (q - dq <= DAMAGE_WINDOW) recent.append(dq)
            S.damage[k] = recent
            if (recent.len() >= DAMAGE_LIMIT && !(k in S.impaired)) {
                local fl = 0
                try { fl = r.farmingLevel } catch (e) {}
                S.impaired[k] <- { farming = fl, q = q }
                try { if (fl > 0) r.farmingLevel = fl - 1 } catch (e) {}
                I().news("Lasting damage", "Repeated war and disaster have wrecked the fields and bridges around " + I().townName(s) + ". Farming suffers until they are repaired.", [own], rid)
            }
        }
        if (k in S.impaired && own >= 0 && I().once("fields:" + k + ":" + (q / 4))) {
            I().ask("settle_fields", own, "Repair the fields?",
                "The land around " + I().townName(s) + " is still impaired.\n\nAccept: pay " + FIELD_REPAIR_COST + " florins to restore it.\nDecline: leave it for now (asked again next year).",
                { region = rid, fid = own })
        }
        // 25: revolt stages
        t.low = order < LOW_ORDER ? t.low + 1 : 0
        if (t.low >= 2 && !(k in S.revolts) && own >= 0) {
            if (!isRebel(s)) {
                S.revolts[k] <- { stage = "mobilized", q = q, until = -1, fid = own }
                I().news("A rising", "Townsfolk and villagers around " + I().townName(s) + " take up arms against their lord.", [own], rid)
                I().ask("settle_revolt", own, "A rising at " + I().townName(s),
                    "The people of " + I().townName(s) + " have mobilized.\n\nAccept: negotiate (low taxes for a year).\nDecline: suppress it (more unrest now).",
                    { region = rid, fid = own })
            }
        }
        if (k in S.revolts) {
            local rv = S.revolts[k]
            if (rv.stage == "pause" && q >= rv.until) {
                local kept = true
                try { kept = s.taxLevel <= 1 } catch (e) {}
                foreach (pid in I().promisesOf("revolt_terms")) { local pr = I().promiseData(pid); if (pr != null && pr.debtor == rv.fid) I().settlePromise(pid, kept) }
                if (kept) { I().chronicle("The rising at " + I().townName(s) + " has ended on its terms.", rid); S.revolts.$rawdelete(k) }
                else { rv.stage = "mobilized"; try { ::dlvaRex.addUnrest(s, 2) } catch (e) {} I().news("The rising resumes", "Taxes rose again at " + I().townName(s) + " and the rising has resumed.", [own], rid) }
            } else if (rv.stage == "suppressed" && order >= LOW_ORDER) S.revolts.$rawdelete(k)
        }
        t.o = own; t.sg = sieged
    }
    // 19: winter quarters (winter = season 0)
    if (q % 4 == 0) {
        local p = I().player()
        if (p != null && I().once("billets:" + q)) {
            local n = 0, rids = []
            try {
                for (local i = 0; i < p.armyCount; i++) {
                    local a = p.army(i)
                    if (a == null) continue
                    local isGarrison = false, ok = false
                    try { isGarrison = a.isNavy || a.leader == null || a.inSettlement() != null || a.inFort() != null } catch (e) { isGarrison = true }
                    try { local tile = ::stratMap.tile(a.tileX, a.tileY); ok = tile != null && tile.settlement == null && I().region(a.regionId) != null && I().ownerId(I().settlementOf(I().region(a.regionId))) == p.id } catch (e) {}
                    if (!isGarrison && ok) { n++; rids.append(a.regionId) }
                }
            } catch (e) { log("army scan failed: " + e) }
            if (n > 0) I().ask("settle_billets", p.id, "The cost of winter billets",
                "Your quartermasters ask houses and grain for " + n + " armies wintering in your own land.\n\nAccept: pay " + (BILLET_COST * n) + " florins.\nDecline: lodge them unpaid (unrest where they stay).",
                { fid = p.id, armies = n, regions = rids })
        }
    }
}

// ---------------------------------------------------------------- boot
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

::dlva_settlements_probe <- function() {
    local S = st()
    foreach (k, v in S.revolts) log("revolt region " + k + " stage " + v.stage)
    foreach (k, v in S.impaired) log("impaired region " + k + " since " + I().label(v.q))
    foreach (k, v in S.markets) log("market region " + k + " shut until " + I().label(v.until) + " relief " + v.relief)
}
log("loaded")
