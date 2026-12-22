// ============================================================================
// civil_wars_and_pretenders.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Civil Wars and Pretenders - a disloyal great lord with a large army may rise
// against his ruler and claim the crown. Needs the event engine (01_event_engine).
//
// The engine cannot create factions, so a rising borrows a dormant faction slot of
// the same faith (descr_strat dead_until_resurrected, see SLOTS) for as long as it lasts.
//
//   Rising:   once a quarter, a general (not the ruler or heir) of a realm with at least
//             CFG.minTowns towns may rise when his loyalty is at most CFG.maxLoyalty, he
//             commands at least CFG.minUnits units in the field, and his realm has had no
//             civil war for CFG.coolQuarters. Chance CFG.pct% (more when loyalty is 0).
//             He takes his army, the nearest town of his realm (never the capital) and the
//             towns of governors as disloyal as he is (at most a third of the realm). He is
//             proclaimed lord of the rising, at war with his old ruler.
//   Your own realm: you get a card first. Pay him off (CFG.bribePerUnit gold a unit; his
//             loyalty rises) or refuse and face the rising. AI rulers pay when they can, half the time.
//   Outcome:  the pretender WINS when he holds the old capital, or more towns than the
//             ruler: every town and lord of the rising returns to the old realm and he
//             becomes its ruler (as Andronikos Komnenos in 1182-83). He is CRUSHED when
//             the rising has no town left. After CFG.splitQuarters with neither, the realm
//             is split for good and the rising rules its towns as a realm of its own.
//   Limits:   at most CFG.maxActive risings in the world and one new one a quarter.
//             Switch: Options page, "Civil wars" (::dlvaOptionOn("civil_wars")).
// Console: sq ::dlva_pretender_status()   sq ::dlva_pretender_force("byzantine_empire")
// Log lines start with "[PRETENDER]". State: ::persistent via ::dlvaInc.store("pretenders").
//
// NEEDS
//   ::dlvaRex (00_core.nut)
//
// REX SET
//   Untested in game: a rising wakes a dormant slot through Faction.status. REX's API allows the write,
//   but Rome campaigns may have no dead_until_resurrected slots to borrow. A refused write ends the rising.
//   Faith checks use the culture name.
// ============================================================================

local CFG = {
    startQuarter = 4,      // no rising in the first year
    minTowns = 5,          // realm size before it can split
    maxLoyalty = 2,        // CharacterRecord.loyalty at or below this
    minUnits = 12,         // units under the general, in the field
    pct = 3,               // chance a quarter for each such general
    pctAtZero = 6,         // chance when his loyalty is 0
    coolQuarters = 48,     // twelve years between civil wars in one realm
    splitQuarters = 40,    // ten years until a stalemate becomes a lasting split
    maxActive = 2,
    nearTiles = 12,        // his own town must lie this close
    shareMax = 3,          // the rising takes at most 1/shareMax of the realm's towns
    bribePerUnit = 150,
    loyaltyBought = 3,
    purse = 4000
}
// Dormant slots by faith of the realm that splits. Each is used only while dead, by one
// rising at a time. "until" = last year a slot may be borrowed (later stories claim it).
local SLOTS = {
    catholic = [["barons_alliance", 9999], ["haiti", 1700], ["north_america_colony", 1430], ["west_indies_colony", 1430],
                ["new_granada", 1430], ["brazil_colony", 1430], ["peru", 1430], ["new_spain", 1430]],
    orthodox = [["moscow", 9999], ["russia", 9999]],
    islam = [["karaman", 9999], ["timurids", 9999]],
    shia = [["karaman", 9999], ["timurids", 9999]]
}
local SLOTSET = {}
foreach (k, l in SLOTS) foreach (s in l) SLOTSET[s[0]] <- true

local function I() { return ::dlvaInc }
local function wanted() { try { return ::dlvaOptionOn("civil_wars") } catch (e) { return true } }
local function log(m) { try { println("[PRETENDER] " + m) } catch (e) {} }
local function S(v) { try { return v == null ? "" : v.tostring() } catch (e) { return "" } }
// active: slot -> { parent, who, capRegion, q, towns }; cool: realm -> quarter; slotNames: slot -> display name
local function st() { return I().store("pretenders", { active = {}, cool = {}, slotNames = {}, last = -1, offered = {} }) }

local function byName(n) { foreach (f in I().factions()) { try { if (f.name == n) return f } catch (e) {} } return null }
local function faithOf(f) { try { return ::game.cultureName(f.cultureId).tolower() } catch (e) { return "" } }
local function year() { return 1180 + I().quarter() / 4 }
local function towns(f) {
    local out = []
    try { for (local i = 0; i < f.settlementCount; i++) { local s = f.settlement(i); if (s != null) out.append(s) } } catch (e) {}
    return out
}
local function chars(f) {
    local out = []
    try { for (local i = 0; i < f.characterCount; i++) { local c = f.character(i); if (c != null) out.append(c) } } catch (e) {}
    return out
}
local function isDormant(f) { try { return ::dlvaRex.statusOf(f) != 0 && f.settlementCount == 0 && f.characterCount == 0 } catch (e) { return false } }
local function nameOf(rec) {
    local a = "", b = ""
    try { a = rec.shortName } catch (e) {}
    try { b = rec.lastName == null ? "" : rec.lastName } catch (e) {}
    local n = (a + (b != "" ? " " + b : ""))
    local out = ""
    foreach (ch in n) out += ch == '_' ? " " : ch.tochar()
    return out
}
local function dist2(ax, ay, bx, by) { local dx = ax - bx, dy = ay - by; return dx * dx + dy * dy }
local function relate(a, b, word) {
    try { return ::Campaign.current().setStance(::Enum.DiplomaticRelation[word], a, b) != false } catch (e) { log(word + ": " + e) }
    return false
}
local function rename(f, text) {
    try { f.displayName = text; if (f.displayName == text) return true } catch (e) {}
    try { if (::game.runScriptCommand("rename_faction", f.name + ", \"" + text + "\"") != false) return true } catch (e) {}
    log("rename " + S(f.name) + " failed")
    return false
}
local function give(s, f) {
    try { s.changeOwner(f, false) } catch (e) { log("changeOwner: " + e) }
    try { if (s.owner.id == f.id) return true } catch (e) {}
    try { s.owner = f } catch (e) {}
    try { return s.owner.id == f.id } catch (e) { return false }
}
local function freeSlot(parent) {
    local faith = faithOf(parent)
    if (!(faith in SLOTS)) return null
    local y = year()
    foreach (sl in SLOTS[faith]) {
        if (y > sl[1] || (sl[0] in st().active)) continue
        local f = byName(sl[0])
        if (f != null && isDormant(f)) return f
    }
    return null
}
local function busy(fname) {
    foreach (slot, a in st().active) if (a.parent == fname) return true
    return false
}
local function isCandidate(c) {
    try {
        if (!c.isGeneral() || c.settlement != null || c.army == null) return false
        local r = c.record
        if (r.isLeader() || r.isHeir() || !r.isMale) return false
        return c.army.unitCount >= CFG.minUnits && r.loyalty <= CFG.maxLoyalty
    } catch (e) { return false }
}
local function realmOk(f, ignoreCool) {
    try {
        if (f.name == "slave" || ::dlvaRex.statusOf(f) != 0 || (f.name in SLOTSET) || busy(f.name)) return false
        if (f.settlementCount < CFG.minTowns || freeSlot(f) == null) return false
        if (!ignoreCool && (f.name in st().cool) && I().quarter() - st().cool[f.name] < CFG.coolQuarters) return false
        return true
    } catch (e) { return false }
}
local function findGeneral(f, who) {
    foreach (c in chars(f)) { try { if (nameOf(c.record) == who && c.isGeneral()) return c } catch (e) {} }
    return null
}

// ---------------------------------------------------------------- the rising
local function rise(parent, c, why) {
    local slot = freeSlot(parent)
    if (slot == null) return "no dormant slot of the same faith"
    local rec = c.record, who = nameOf(rec)
    local all = towns(parent), cap = null
    try { cap = parent.capital } catch (e) {}
    local capRegion = -1; try { capRegion = cap.regionId } catch (e) {}
    // A town that changes owner takes everyone inside with it. If the ruler or heir is visiting, he would
    // land in the rising's faction and both realms could die without a leader. So never take the capital
    // or a town where the ruler or heir stands, and refuse the rising if the capital is not known.
    if (capRegion < 0) return "no capital known, no rising"
    local royal = {}, crown = []
    foreach (k in chars(parent)) {
        try {
            if (!(k.record.isLeader() || k.record.isHeir())) continue
            crown.append(k.record)
            local ks = k.settlement
            if (ks != null) royal[ks.regionId] <- true
            foreach (s in all) { try { if (s.tileX == k.x && s.tileY == k.y) royal[s.regionId] <- true } catch (e) {} }
        } catch (e) {}
    }
    local function barred(s) {
        try { return s.isCapital || s.regionId == capRegion || (s.regionId in royal) || s.siegeCount > 0 } catch (e) { return true }
    }
    // his town: the nearest that is not barred
    local mine = null, best = CFG.nearTiles * CFG.nearTiles + 1
    foreach (s in all) {
        try {
            if (barred(s)) continue
            local d = dist2(s.tileX, s.tileY, c.x, c.y)
            if (d < best) { best = d; mine = s }
        } catch (e) {}
    }
    if (mine == null) return "no town of his realm near " + who
    local take = [mine], limit = all.len() / CFG.shareMax
    foreach (s in all) {
        if (take.len() >= limit) break
        try {
            if (barred(s) || s.regionId == mine.regionId || s.governor == null) continue
            local g = s.governor.record
            if (!g.isLeader() && !g.isHeir() && g.loyalty <= CFG.maxLoyalty) take.append(s)
        } catch (e) {}
    }
    local was = ::dlvaRex.statusOf(slot)
    if (!::dlvaRex.setStatus(slot, 0)) { log("status: the write was refused"); return "slot refused" }
    local moved = false
    try { moved = c.switchFaction(slot, true, true) != false && c.faction.id == slot.id } catch (e) { log("switchFaction: " + e) }
    if (!moved) { ::dlvaRex.setStatus(slot, was); return who + " could not change sides, nothing happened" }
    local got = 0, govs = []
    foreach (s in take) {
        local g = null; try { g = s.governor } catch (e) {}
        if (give(s, slot)) {
            got++
            if (g != null) govs.append(g)
        }
    }
    if (got == 0) {                   // undo: no landless ghost
        try { c.switchFaction(parent, true, true) } catch (e) {}
        ::dlvaRex.setStatus(slot, was)
        return "no town changed hands, " + who + " stays loyal"
    }
    // If the old realm lost its ruler or heir in the move anyway, undo the whole rising.
    local lost = false
    foreach (r in crown) { try { if (r.faction.id != parent.id) lost = true } catch (e) {} }
    try { if (parent.leader == null) lost = true } catch (e) {}
    if (lost) {
        foreach (s in take) give(s, parent)
        foreach (k in chars(slot)) { try { k.switchFaction(parent, true, true) } catch (e) {} }
        ::dlvaRex.setStatus(slot, was)
        log("rising of " + who + " undone: the realm's ruler or heir was caught in it")
        return "undone"
    }
    foreach (g in govs) { try { if (g.valid && g.faction.id == parent.id) g.switchFaction(slot, true, true) } catch (e) {} }
    try { slot.setLeader(rec, true) } catch (e) { log("leader: " + e) }
    try { slot.money = CFG.purse } catch (e) {}
    local title = "Rising of " + who
    rename(slot, title)
    relate(slot, parent, "war")
    st().slotNames[slot.name] <- title
    st().active[slot.name] <- { parent = parent.name, who = who, capRegion = capRegion, q = I().quarter() }
    st().cool[parent.name] <- I().quarter()
    local text = who + " has risen against " + I().fname(parent) + " (" + why + ") and claims the crown. " +
        got + (got == 1 ? " town" : " towns") + ", led by " + I().townName(mine) + ", declare for him."
    I().news("Civil war", text, [parent.id, slot.id], mine.regionId)
    log(text + " [slot " + slot.name + "]")
    return "risen"
}

// ---------------------------------------------------------------- your own realm: a card first
I().handle("pretender", {
    accept = function(d) {
        local f = byName(d.realm); if (f == null) return
        local c = findGeneral(f, d.who); if (c == null) return
        if (f.money < d.price) { I().news("The treasury is short", "There is not enough gold to buy off " + d.who + ".", [f.id]); log(rise(f, c, "unpaid")); return }
        try { f.money = f.money - d.price; c.record.loyalty = c.record.loyalty + CFG.loyaltyBought } catch (e) { log("bribe: " + e) }
        try { st().cool[f.name] <- I().quarter() } catch (e) {}
        I().news("A lord bought off", d.who + " takes " + d.price + " gold and swears his oath again.", [f.id])
    },
    decline = function(d) {
        local f = byName(d.realm); if (f == null) return
        local c = findGeneral(f, d.who)
        if (c == null || !isCandidate(c) || !realmOk(f, true)) return
        log(rise(f, c, "refused terms"))
    },
    ai = function(d) { local f = byName(d.realm); try { return f.money >= d.price * 2 && I().roll100() < 50 } catch (e) { return false } }
})

// ---------------------------------------------------------------- outcomes
local function settle() {
    local A = st().active, ended = []
    foreach (slotName, a in A) {
        local slot = byName(slotName), parent = byName(a.parent)
        local sTowns = slot == null ? [] : towns(slot), pTowns = parent == null ? [] : towns(parent)
        if (slot == null || sTowns.len() == 0) {
            if (parent != null) I().news("A rising crushed", "The rising of " + a.who + " against " + I().fname(parent) + " is over.", [parent.id])
            log("crushed: " + a.who); ended.append(slotName); continue
        }
        local heldCap = false
        foreach (s in sTowns) { try { if (s.regionId == a.capRegion) heldCap = true } catch (e) {} }
        if (parent != null && (heldCap || pTowns.len() < sTowns.len() || ::dlvaRex.statusOf(parent) != 0)) {
            // the pretender wins: the rising folds back into the old realm under him
            local lord = findGeneral(slot, a.who)
            if (::dlvaRex.statusOf(parent) != 0) ::dlvaRex.setStatus(parent, 0)
            foreach (s in sTowns) give(s, parent)
            foreach (c in chars(slot)) { try { c.switchFaction(parent, true, true) } catch (e) {} }
            if (lord != null) try { parent.setLeader(lord.record, true) } catch (e) { log("crown: " + e) }
            local text = a.who + " has won the civil war and rules " + I().fname(parent) + "."
            I().news("A new ruler by the sword", text, [parent.id], -1)
            log(text); ended.append(slotName); continue
        }
        if (I().quarter() - a.q >= CFG.splitQuarters) {
            if (parent != null) relate(slot, parent, "peace")
            local text = "Neither side could win. " + a.who + " keeps his towns, and the realm of " + (parent == null ? a.parent : I().fname(parent)) + " is split."
            I().news("A realm divided", text, parent == null ? [slot.id] : [parent.id, slot.id], -1)
            log(text); ended.append(slotName)
        }
    }
    foreach (n in ended) A.$rawdelete(n)
}

local function step(q) {
    if (q < CFG.startQuarter || st().last == q) return
    st().last = q
    try { settle() } catch (e) { log("settle: " + e) }
    if (!wanted() || st().active.len() >= CFG.maxActive) return
    local p = I().player()
    foreach (f in I().factions()) {
        if (!realmOk(f, false)) continue
        foreach (c in chars(f)) {
            if (!isCandidate(c)) continue
            local pct = 0; try { pct = c.record.loyalty <= 0 ? CFG.pctAtZero : CFG.pct } catch (e) {}
            if (I().roll100() >= pct) continue
            local who = nameOf(c.record), price = c.army.unitCount * CFG.bribePerUnit
            if (p != null && f.id == p.id) {
                I().ask("pretender", f.id, who + " threatens to rise",
                    who + " leads " + c.army.unitCount + " units and no longer trusts your rule. His friends say he can be kept loyal.\n\n" +
                    "Accept: pay " + price + " gold and he renews his oath.\nDecline: he rises and claims your crown, with any towns that side with him.",
                    { realm = f.name, who = who, price = price })
                return
            }
            local yes = false
            try { yes = f.money >= price * 2 && I().roll100() < 50 } catch (e) {}
            if (yes) { try { f.money = f.money - price; c.record.loyalty = c.record.loyalty + CFG.loyaltyBought; st().cool[f.name] <- q } catch (e) {} log(who + " bought off by " + f.name); return }
            log(rise(f, c, "disloyal"))
            return
        }
    }
}
I().onQuarter(function(q) { try { step(q) } catch (e) { log("step: " + e) } })
::events.on("campaignMapLoaded", function(...) {
    try { foreach (n, t in st().slotNames) { if (n in st().active) { local f = byName(n); if (f != null) rename(f, t) } } } catch (e) {}
    log("loaded: " + st().active.len() + " risings under way")
})

function dlva_pretender_status() {
    local out = "", n = 0
    foreach (slotName, a in st().active) out += "rising of " + a.who + " vs " + a.parent + " in " + slotName + " since " + I().label(a.q) + "\n"
    foreach (f in I().factions()) {
        local ok = false; try { ok = ::dlvaRex.isAlive(f) && f.settlementCount >= CFG.minTowns } catch (e) {}
        if (!ok) continue
        foreach (c in chars(f)) if (isCandidate(c)) { n++; if (n <= 20) out += f.name + ": " + nameOf(c.record) + " loyalty " + S(c.record.loyalty) + ", " + S(c.army.unitCount) + " units\n" }
    }
    out += n + " generals could rise now"
    log(out); return out
}
function dlva_pretender_force(realm) {
    local f = byName(realm); if (f == null) return "no such realm"
    if (!realmOk(f, true)) return "realm cannot split now (size, slot or a rising under way)"
    local pick = null, low = 99
    foreach (c in chars(f)) {
        try { if (!c.isGeneral() || c.settlement != null || c.army == null || c.record.isLeader() || c.record.isHeir()) continue
              if (c.record.loyalty < low) { low = c.record.loyalty; pick = c } } catch (e) {}
    }
    if (pick == null) return "no general in the field"
    return rise(f, pick, "console")
}

// A plain function is local to this file: put these on the root table for the console and other scripts.
::dlva_pretender_status <- dlva_pretender_status
::dlva_pretender_force <- dlva_pretender_force
