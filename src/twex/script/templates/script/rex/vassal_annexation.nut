// ============================================================================
// vassal_annexation.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// A lord can take a long-loyal vassal into his own realm: years of homage, its trust and its size decide, its lords may refuse; AI lords take in small vassals now and then.
//
// SETTINGS
//   CFG years, standing, prices and chances. The page joins a panel called "realm": change parent and icon, or drop parent.
//
// NEEDS
//   ::dlvaRex (00_core.nut)
//   ::dlvaInc (01_event_engine), ::dlvaOptionOn (02_options, when present), ::dlvaUI.kit (00_panel_kit)
//
// Annexation of vassals - a lord can fold a long-loyal vassal into his own realm.
//
// Needs the event engine (::dlvaInc) and the panel kit (::dlvaUI.kit).
//   Vassal: a realm whose protector is the lord (Faction.protectorId).
//   Ready: a vassal for CFG.years years, thinking well enough of its lord
//     (standing CFG.standing or more), and with at most half the lord's towns.
//   Player: the Vassals page under Realm lists every vassal, what is still missing,
//     the price and the chance. Its lords may refuse; then the vassal thinks less of
//     you and you can ask again after CFG.wait seasons.
//   AI: a lord with a vassal of one or two towns held for CFG.aiYears years may take
//     it in, at a small chance each year (option "ai_annex"). The player's own realm
//     is never annexed.
//   On annexation: towns, garrisons, lords and agents pass to the lord, with some unrest.
// Console: sq ::dlva_annex_status()   sq ::dlva_annex_force("vassal")   Log: "[ANNEX]".
//
// REX SET
//   Turns as a protectorate are counted by 00_core.nut from the time it is installed. Shared culture
//   stands in for shared faith.
// ============================================================================
local CFG = {
    frames = 60, rowH = 92,
    years = 10, standing = 0.25,
    flat = 2000, perTown = 1500,
    chance = 40, perStanding = 50, perYear = 3, sameFaith = 15, otherFaith = 15, most = 95,
    refused = 0.15, wait = 8, unrest = 3,
    aiYears = 20, aiTowns = 2, aiPct = 2
}
local function I() { return ::dlvaInc }
local function K() { return ::dlvaUI.kit }
local function wanted(id) { try { return ::dlvaOptionOn(id) } catch (e) { return true } }
local function log(m) { try { println("[ANNEX] " + m) } catch (e) {} }
local function st() { return I().store("annex", { since = {}, asked = {}, taken = {}, lastYear = -1 }) }
local view = { note = "", good = true }
local cache = { age = 0, owner = -1, list = [] }

local function byName(n) { foreach (f in I().factions()) { try { if (f.name == n) return f } catch (e) {} } return null }
local function years(q) { return q / 4 }
// How long v has been the vassal of lord, in quarters. The engine's own count where it has one,
// else from the first season this script saw the bond.
local function heldQ(v, lord) {
    local S = st().since, key = v.name + ">" + lord.name, q = I().quarter(), n = -1
    if (!(key in S)) S[key] <- q
    try { local t = ::dlvaRex.protectorateTurns(v, lord); if (t != null && t > 0) n = t * I().qpt() } catch (e) {}
    local own = q - S[key]
    return n > own ? n : own
}
local function standing(v, lord) { try { return ::dlvaRex.regard(v, lord) } catch (e) { return 0.0 } }
local function vassalsOf(lord) {
    local out = []
    foreach (f in I().factions()) {
        try { if (f.id != lord.id && I().alive(f) && f.protectorId == lord.id) out.append(f) } catch (e) {}
    }
    return out
}
local function cost(v) { return CFG.flat + CFG.perTown * v.settlementCount }
local function chance(v, lord) {
    local n = CFG.chance + (standing(v, lord) * CFG.perStanding).tointeger() + CFG.perYear * (years(heldQ(v, lord)) - CFG.years)
    try { n += v.cultureId == lord.cultureId ? CFG.sameFaith : -CFG.otherFaith } catch (e) {}     // shared culture stands in for shared faith
    return n < 5 ? 5 : (n > CFG.most ? CFG.most : n)
}
local function waitLeft(v, lord) {
    local S = st().asked, key = v.name + ">" + lord.name
    if (!(key in S)) return 0
    local n = S[key] + CFG.wait - I().quarter()
    return n > 0 ? n : 0
}
// Why v cannot be annexed now ("" when it can).
local function why(v, lord) {
    if (I().isPlayer(v)) return "Your own realm"
    local y = years(heldQ(v, lord))
    if (y < CFG.years) return "A vassal for " + y + " of " + CFG.years + " years"
    if (standing(v, lord) < CFG.standing) return "Its lords do not trust you enough"
    if (v.settlementCount * 2 > lord.settlementCount) return "Too large beside your realm"
    local w = waitLeft(v, lord)
    if (w > 0) return "They refused lately. Again in " + w + " seasons"
    if (lord.money < cost(v)) return "Not enough gold"
    return ""
}

// ---------------------------------------------------------------- the annexation itself
local function lords(v, lord) {
    local list = [], n = 0
    for (local i = 0; i < v.characterCount; i++) { local c = v.character(i); if (c != null) list.append(c) }
    foreach (c in list) {
        try {
            if (!c.valid || c.markedForDeath || c.typeName == "princess") continue
            if (c.switchFaction(lord, true, true)) n++
        } catch (e) { log("lord: " + e) }
    }
    return n
}
local function handOver(s, lord) {    // a change of owner sends the garrison away, so raise the same men again
    local men = []
    try {
        local a = s.army
        if (a != null && a.leader == null) for (local i = 0; i < a.unitCount; i++) {
            local u = a.unit(i)
            if (u != null) men.append([u.type, u.experience, u.armourLevel, u.weaponLevel, u.soldiers])
        }
    } catch (e) { log("garrison: " + e) }
    try { if (s.changeOwner(lord, true) == false || s.owner.id != lord.id) return false } catch (e) { log("town: " + e); return false }
    try {
        ::dlvaRex.addUnrest(s, CFG.unrest)
        local a = s.army
        if (a == null) a = s.createGarrisonArmy()
        if (a != null && a.unitCount == 0) foreach (x in men) a.createUnitOfType(x[0], x[1], x[2], x[3], x[4])
    } catch (e) { log("garrison: " + e) }
    return true
}
local function annex(v, lord, pay) {
    local towns = [], moved = 0, bill = cost(v), was = I().fname(v), where = -1
    for (local i = 0; i < v.settlementCount; i++) towns.append(v.settlement(i))
    if (towns.len() == 0) return false
    try { where = towns[0].regionId } catch (e) {}
    foreach (k, s in towns) {
        if (k == towns.len() - 1) lords(v, lord)      // before the last town goes: a realm without land is gone
        if (handOver(s, lord)) moved++
    }
    if (moved == 0) { log(v.name + ": no town changed hands"); return false }
    if (pay) lord.money = lord.money - bill
    st().taken[v.name] <- lord.name
    try { I().store("revival", { fell = {}, asked = {}, back = {} }).back[v.name] <- I().quarter() } catch (e) {}   // taken in, not fallen
    local text = was + " is a vassal no longer: its lords have sworn directly to " + I().fname(lord) + ". " + moved + (moved == 1 ? " town passes" : " towns pass") + " into the realm."
    I().news("A vassal annexed", text, [lord.id], where)
    log(text)
    cache.age = 0
    return true
}
local function ask(v, lord) {
    if (why(v, lord) != "") return
    st().asked[v.name + ">" + lord.name] <- I().quarter()
    if (I().roll100() < chance(v, lord)) {
        if (annex(v, lord, true)) { view.note = I().fname(v) + " is now part of your realm."; view.good = true }
        else { view.note = "The annexation could not be carried out. Your gold is not spent."; view.good = false }
        return
    }
    if (!::dlvaRex.nudgeRegard(v, lord, -CFG.refused)) log("standing: not written")
    view.note = "The lords of " + I().fname(v) + " refuse to give up their own crown. They think less of you for asking."; view.good = false
    I().chronicle(view.note)
    cache.age = 0
}

// ---------------------------------------------------------------- the AI
local function step(q) {
    local S = st(), y = q / 4
    foreach (lord in I().factions()) {
        if (!I().alive(lord)) continue
        foreach (v in vassalsOf(lord)) heldQ(v, lord)          // start the count for every bond
    }
    if (y == S.lastYear) return
    S.lastYear = y
    if (!wanted("ai_annex")) return
    foreach (lord in I().factions()) {
        if (!I().alive(lord) || I().isPlayer(lord) || lord.name == "slave") continue
        foreach (v in vassalsOf(lord)) {
            if (I().isPlayer(v) || v.settlementCount > CFG.aiTowns || years(heldQ(v, lord)) < CFG.aiYears) continue
            if (standing(v, lord) < CFG.standing || v.settlementCount * 2 > lord.settlementCount) continue
            if (I().roll100() < CFG.aiPct && annex(v, lord, false)) return      // at most one a year
        }
    }
}
I().onQuarter(function(q) { try { step(q) } catch (e) { log("step: " + e) } })

// ---------------------------------------------------------------- the Vassals page
local function draw(a) {
    local k = K(), f = I().player()
    if (f == null) return
    if (cache.owner != f.id || cache.age-- <= 0) { cache.owner = f.id; cache.age = CFG.frames; cache.list = vassalsOf(f) }
    local list = cache.list
    k.label("A vassal of " + CFG.years + " years that trusts you may be taken into your realm. Its towns, lords and garrisons become yours.", a.x, a.y, a.w, 26, 15, k.C.muted, -1)
    if (view.note != "") k.label(view.note, a.x, a.y + 30, a.w, 24, 15, view.good ? k.C.good : k.C.warn, -1)
    local top = a.y + 64, h = a.h - 64, rowH = CFG.rowH
    if (list.len() == 0) { k.label("You have no vassals.", a.x, top, a.w, 28, 16, k.C.muted, -1); return }
    local first = k.scrolled("annexlist", a.x, top, a.w, h, list.len(), rowH)
    for (local n = first; n < list.len() && (n - first + 1) * rowH <= h; n++) {
        local v = list[n]
        if (!I().alive(v)) continue
        local y = top + (n - first) * rowH, no = why(v, f), it = v
        k.card(a.x, y, a.w - 36, rowH - 8)
        k.text(I().fname(v), a.x + 16, y + 8, 18, k.C.gold)
        k.text(v.settlementCount + (v.settlementCount == 1 ? " town" : " towns") + ", a vassal for " + years(heldQ(v, f)) + " years, standing " + (standing(v, f) * 100).tointeger(), a.x + 16, y + 34, 14, k.C.body)
        k.text(no != "" ? no : "Price " + cost(v) + " florins, chance " + chance(v, f) + " in 100", a.x + 16, y + 56, 14, no == "" ? k.C.good : k.C.warn)
        if (k.button("Annex", a.x + a.w - 200, y + 22, 140, 38, no == "", "Ask its lords to swear to you directly", false, "annex" + n)) k.pending.append(function() { ask(it, f) })
    }
}
try {
    K().register({ id = "vassals", parent = "realm", page = "Vassals", name = "Vassals", title = "The Vassals", subtitle = "Realms that owe you homage", order = 16, icon = "tab_realm",
        tip = "Vassals: take a long-loyal vassal into your realm", draw = draw })
} catch (e) { log("panel kit unavailable: " + e) }

::dlva_annex_status <- function() {
    local txt = "", n = 0, f = I().player()
    if (f != null) foreach (v in vassalsOf(f)) { local w = why(v, f); n++; txt += (n > 1 ? ", " : "") + v.name + ": " + (w == "" ? "ready, " + chance(v, f) + "%" : w) }
    local r = (f == null ? "no player" : n + " vassals: " + txt) + "; annexed " + st().taken.len()
    log(r); return r
}
::dlva_annex_force <- function(name) {
    local v = byName(name), f = I().player()
    if (v == null || f == null || v.protectorId != f.id) return "not your vassal"
    return annex(v, f, false) ? "annexed" : "failed"
}
log("loaded")
