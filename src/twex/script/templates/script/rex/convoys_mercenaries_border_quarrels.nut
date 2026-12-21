// ============================================================================
// convoys_mercenaries_border_quarrels.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Convoys for blockaded ports, mercenary arrears, frontier incidents between neighbours, port charters
// that survive succession only if honoured.
//
// SETTINGS
//   Costs, chance. Exposes ::dlvaGrantCharter for other modules. Needs 01_event_engine.
//
// NEEDS
//   ::dlvaRex (00_core.nut)
//   ::dlvaAdopted, ::dlvaGrantCharter, ::dlvaInc
//
// Trade and War, on top of 01_event_engine.
//   - Convoys: a player port under blockade (trade blocked) can hire escorts
//      (half price where the stern-post rudder is adopted, inventions_charters_envoys)
//      to reopen its trade for the season, or suspend traffic.
//   - Mercenary contracts: when the player's treasury is in debt and
//      mercenary companies are owed, pay the arrears (cost per company) or
//      release the companies that cannot be paid.
//   - Frontier incidents: two neighbours at peace but not allied sometimes
//      quarrel over a ford or toll. The player can agree a patrol line
//      (standing up on both sides) or assert the claim (standing down).
//   - Port rights: charters granted by other modules (::dlvaGrantCharter)
//      survive a change of ruler only if the new ruler honours them.
// Console: sq ::dlva_trade_war_probe()   Log: "[TRADEWAR]".
// ============================================================================

local P = "[TRADEWAR] "
local function log(m) { try { println(P + m) } catch (e) {} }
local ESCORT_COST = 250
local ARREARS_PER_COMPANY = 150
local FRONTIER_CHANCE = 4                 // percent per quarter, player only
local CHARTER_DUES = 100                  // florins a quarter from holder to port owner
local function I() { return ::dlvaInc }
local function st() { return I().store("tradewar", { escorts = {}, charters = {}, lastFrontier = -100 }) }
local function campaign() { try { return ::Campaign.current() } catch (e) { return null } }
local function dip(a, b) { try { return campaign().diplomacyWith(a, b) } catch (e) { return null } }
local function stance(a, b) { local d = dip(a, b); try { return d == null ? -1 : d.state } catch (e) { return -1 } }
local function escortCost(regionId) {
    try { if ("dlvaAdopted" in getroottable() && ::dlvaAdopted(regionId, "tech_stern_post_rudder")) return ESCORT_COST / 2 } catch (e) {}
    return ESCORT_COST
}
local function nudge(a, b, by) {
    local fa = I().factionById(a), fb = I().factionById(b)
    try { local s = ::dlvaRex.regard(fa, fb); if (s != null) ::dlvaRex.setRegard(fa, fb, s + by) } catch (e) {}
}

// 28: other modules call this. holder gets rights at the port in regionId.
::dlvaGrantCharter <- function(regionId, holderId, terms) {
    local s = I().settlementOf(I().region(regionId))
    st().charters[regionId.tostring()] <- { holder = holderId, grantor = I().ownerId(s), terms = terms, q = I().quarter() }
    I().chronicle("Charter at " + I().townName(s) + ": " + terms, regionId)
}

local function handlers() {
    I().handle("tw_escort", {
        accept = function(d) {
            local f = I().factionById(d.fid), s = I().settlementOf(I().region(d.region))
            try { f.money = f.money - escortCost(d.region) } catch (e) {}
            st().escorts[d.region.tostring()] <- I().quarter() + 1
            try { s.tradeBlocked = false } catch (e) {}
            I().chronicle("Escorts hired to bring convoys into " + I().townName(s) + ".", d.region)
        },
        decline = function(d) { I().chronicle("Traffic to " + I().townName(I().settlementOf(I().region(d.region))) + " is suspended while the blockade lasts.", d.region) },
        ai = function(d) { return true }
    })
    I().handle("tw_arrears", {
        accept = function(d) {
            local f = I().factionById(d.fid)
            try { f.money = f.money - ARREARS_PER_COMPANY * d.count } catch (e) {}
            I().chronicle(I().fname(f) + " paid arrears to " + d.count + " mercenary companies.")
        },
        decline = function(d) {
            local f = I().factionById(d.fid), gone = 0
            try {
                for (local i = 0; i < f.armyCount; i++) {
                    local a = f.army(i), kill = []
                    if (a == null) continue
                    for (local u = 0; u < a.unitCount; u++) { local un = a.unit(u); try { if (un.isMercenary && un.general == null) kill.append(un) } catch (e) {} }
                    foreach (un in kill) { if (gone >= d.count) break; try { if (un.kill()) gone++ } catch (e) {} }
                }
            } catch (e) { log("release failed: " + e) }
            I().chronicle(I().fname(f) + " released " + gone + " unpaid mercenary companies.")
        },
        ai = function(d) { return false }
    })
    I().handle("tw_frontier", {
        accept = function(d) {
            nudge(d.fid, d.other, 0.1); nudge(d.other, d.fid, 0.1)
            I().chronicle(I().fname(I().factionById(d.fid)) + " and " + I().fname(I().factionById(d.other)) + " agreed a patrol line near " + d.place + ".", d.region)
        },
        decline = function(d) {
            nudge(d.other, d.fid, -0.15)
            I().chronicle(I().fname(I().factionById(d.fid)) + " asserted its claim near " + d.place + "; " + I().fname(I().factionById(d.other)) + " is offended.", d.region)
        },
        ai = function(d) { return true }
    })
    I().handle("tw_charter", {
        accept = function(d) {
            local c = st().charters
            if (d.key in c) { c[d.key].grantor = d.fid; c[d.key].q = I().quarter() }
            nudge(d.holder, d.fid, 0.1)
            I().chronicle(I().fname(I().factionById(d.fid)) + " honours the charter at " + d.place + ".")
        },
        decline = function(d) {
            local c = st().charters
            if (d.key in c) c.$rawdelete(d.key)
            nudge(d.holder, d.fid, -0.2)
            I().chronicle(I().fname(I().factionById(d.fid)) + " lets the charter at " + d.place + " lapse.")
        },
        ai = function(d) { local h = I().factionById(d.holder), o = I().factionById(d.fid); try { return ::dlvaRex.regard(o, h) > 0 } catch (e) { return false } }
    })
}

local function step(q) {
    local S = st(), p = I().player()
    // 28: charters, for every port
    local keys = []
    foreach (k, c in S.charters) keys.append(k)
    foreach (k in keys) {
        if (!(k in S.charters)) continue
        local c = S.charters[k]
        local r = I().region(k.tointeger()), s = I().settlementOf(r), own = I().ownerId(s)
        if (s == null) continue
        if (own != c.grantor) {
            if (I().once("charterchg:" + k + ":" + q)) I().ask("tw_charter", own, "A charter at " + I().townName(s),
                I().fname(I().factionById(c.holder)) + " holds rights at " + I().townName(s) + " granted by its previous ruler: " + c.terms + "\n\nAccept: honour them (dues continue).\nDecline: let them lapse (the holder is offended).",
                { fid = own, holder = c.holder, key = k, place = I().townName(s) })
        } else if (I().once("charterdues:" + k + ":" + q)) {
            local h = I().factionById(c.holder), o = I().factionById(own)
            if (h != null && o != null && h.id != o.id) { try { h.money = h.money - CHARTER_DUES; o.money = o.money + CHARTER_DUES } catch (e) {} }
        }
    }
    if (p == null || !I().alive(p)) return
    // 18: blockaded player ports
    for (local i = 0; i < p.settlementCount; i++) {
        local s = p.settlement(i), blocked = false, rk = ""
        try { blocked = s.tradeBlocked; rk = s.regionId.tostring() } catch (e) {}
        if (rk in S.escorts) { if (q >= S.escorts[rk]) S.escorts.$rawdelete(rk); else { try { s.tradeBlocked = false } catch (e) {} continue } }
        if (blocked && I().once("escort:" + rk + ":" + q))
            I().ask("tw_escort", p.id, "Convoys for " + I().townName(s),
                "Enemy ships keep merchants out of " + I().townName(s) + ".\n\nAccept: hire escorts for " + escortCost(s.regionId) + " florins (trade reopens for the season).\nDecline: suspend traffic.",
                { fid = p.id, region = s.regionId })
    }
    // 20: unpaid mercenaries
    local m = 0
    try { m = p.money } catch (e) {}
    if (m < 0 && I().once("arrears:" + q)) {
        local n = 0
        try {
            for (local i = 0; i < p.armyCount; i++) { local a = p.army(i); if (a == null) continue; for (local u = 0; u < a.unitCount; u++) try { if (a.unit(u).isMercenary) n++ } catch (e) {} }
        } catch (e) {}
        if (n > 0) I().ask("tw_arrears", p.id, "The companies want their pay",
            "Your treasury is empty and " + n + " mercenary companies are owed.\n\nAccept: pay arrears of " + (ARREARS_PER_COMPANY * n) + " florins (deeper debt).\nDecline: release the companies.",
            { fid = p.id, count = n })
    }
    // 26: frontier incidents
    if (q - S.lastFrontier >= 6 && I().roll100() < FRONTIER_CHANCE) {
        local picks = []
        foreach (f in I().factions()) {
            if (!I().alive(f) || f.id == p.id) continue
            local nm = ""
            try { nm = f.name } catch (e) {}
            local sv = stance(p.id, f.id)
            local nb = false
            try { nb = p.isNeighbourFaction(f) } catch (e) {}
            if (nm != "slave" && nb && (sv == 100 || sv == 200)) picks.append(f)
        }
        if (picks.len() > 0) {
            local o = picks[I().roll100() % picks.len()]
            local place = "the border", rid = -1
            try { rid = o.settlement(0).regionId; place = I().townName(o.settlement(0)) } catch (e) {}
            S.lastFrontier = q
            I().ask("tw_frontier", p.id, "A quarrel on the frontier",
                "Herders and toll-keepers from " + I().fname(o) + " dispute a ford near " + place + " with your people.\n\nAccept: agree a joint patrol line (relations improve).\nDecline: assert your claim (" + I().fname(o) + " is offended).",
                { fid = p.id, other = o.id, place = place, region = rid })
        }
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
::dlva_trade_war_probe <- function() {
    foreach (k, c in st().charters) log("charter region " + k + " holder " + c.holder + " grantor " + c.grantor + ": " + c.terms)
    foreach (k, v in st().escorts) log("escort region " + k + " until " + I().label(v))
}
log("loaded")
