// ============================================================================
// field_replenishment.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence. Idea: Tato (M2EX Discord).
//
// Worn units take in new men at the start of their owner's turn: more inside one of his settlements, less
// elsewhere in his own land, none abroad. How many follows the share of the people who hold the realm's faith
// and the town's public order. A "+" on the unit's card shows who will get men next turn, with the reasons
// while the mouse is on it.
//
// SETTINGS
//   CONFIG below. LIVE = false (the default) only writes to the log what would be done.
//   Use one refill only: leave unit_replenish_rate (descr_ex.txt) at 0 and switch off "refill" in
//   armies_at_home_and_veteran_names.nut, or units are refilled twice.
//
// NEEDS
//   The "+" needs 01_screen_marks.nut and the UI framework; the refill works without them.
// Console: sq ::dlva_refill_status()   Log: "[REFILL]".
// ============================================================================
// ======================================================================== MODDER DATA
local CONFIG = {
    LIVE = false,
    MOD = null,                 // your mod folder name; null runs under any mod
    IN_TOWN = 0.10,             // part of a unit's full strength each turn, inside an own settlement
    OWN_LAND = 0.05,            // elsewhere in an own region, own forts included
    FAITH = 0.5,                // how much of that hangs on the faith: 0.5 = half of it where nobody shares it
    ORDER = 0.5,                // the same for public order
    FULL_ORDER = 100,           // public order at which nothing is lost
    COST = 1.0,                 // part of the recruitment price paid for each man; 0 makes them free
    KEEP = 0,                   // the treasury is never taken below this
    AI = true,
    PLAYER = true,
    REBELS = false,
}
// ==================================================================== END MODDER DATA

local function log(m) { try { println("[REFILL] " + m) } catch (e) {} }
local LAST = { men = 0, gold = 0 }
local function active() {
    if (CONFIG.MOD == null) return true
    try { return ::game.modName() == CONFIG.MOD } catch (e) { return false }
}
local function isPlayer(f) { try { return f.isPlayerControlled == 1 || f.isPlayerControlled == true } catch (e) { return false } }
local function part(x) { return x < 0.0 ? 0.0 : (x > 1.0 ? 1.0 : x) }

// Where the army stands: { rate, town, faith, order }, or null where nobody joins it.
local function place(a) {
    local f = a.faction
    if (f == null || a.isNavy || a.transportingNavy != null || a.besiegedSettlement != null || a.besiegedFort != null) return null
    local r = ::stratMap.region(a.regionId), s = r == null ? null : r.settlement
    if (s == null || r.faction == null || r.faction.id != f.id) return null
    local inside = a.inSettlement(), fort = a.inFort()
    if ((inside != null && inside.siegeCount > 0) || (fort != null && fort.siegeCount > 0)) return null
    if (inside != null) s = inside
    local faith = 1.0, order = 1.0
    try { local share = f.religionId < 0 ? null : s.religion(f.religionId); if (share != null) faith = part(share.tofloat()) } catch (e) {}
    try { order = part(s.publicOrderLastTurn.tofloat() / CONFIG.FULL_ORDER) } catch (e) {}
    local rate = (inside != null ? CONFIG.IN_TOWN : CONFIG.OWN_LAND) * (1.0 - CONFIG.FAITH * (1.0 - faith)) * (1.0 - CONFIG.ORDER * (1.0 - order))
    return { rate = rate, town = inside != null, faith = faith, order = order }
}
// Bodyguards refill by themselves, and mercenaries are nobody's subjects.
local function men(u, rate) {
    if (u == null || u.general != null || u.isMercenary || u.soldiers <= 0) return 0
    local full = u.soldiersMax, gone = full - u.soldiers
    if (gone <= 0 || rate <= 0.0) return 0
    local n = (full * rate + 0.5).tointeger()
    if (n < 1) n = 1
    return n > gone ? gone : n
}
local function price(u, n) { return (u.type.recruitCost.tofloat() * CONFIG.COST * n / u.soldiersMax + 0.5).tointeger() }

::events.on("FactionTurnStart", function(e) {
    if (!active()) return
    local f = null
    try { f = e.faction } catch (x) {}
    if (f == null) return
    if (f.name == "slave" ? !CONFIG.REBELS : (isPlayer(f) ? !CONFIG.PLAYER : !CONFIG.AI)) return
    local all = 0, gold = 0
    for (local i = 0; i < f.armyCount; i++) {
        try {
            local a = f.army(i), p = a == null ? null : place(a)
            if (p == null) continue
            for (local j = 0; j < a.unitCount; j++) {
                local u = a.unit(j), n = men(u, p.rate)
                if (n == 0) continue
                local had = u.soldiers, c = price(u, n)
                if (c > 0 && f.money - (CONFIG.LIVE ? 0 : gold) - c < CONFIG.KEEP) continue
                if (CONFIG.LIVE) {
                    u.soldiers = had + n
                    n = u.soldiers - had
                    if (n <= 0) continue
                    c = price(u, n)
                    if (c > 0) f.money = f.money - c
                }
                all += n; gold += c
            }
        } catch (x) { log("army: " + x) }
    }
    if (isPlayer(f)) { LAST.men = all; LAST.gold = gold }
    if (all > 0) log((CONFIG.LIVE ? "" : "dry run: ") + f.name + ": " + all + " men join for " + gold)
})

// The mark on the card: what the unit would get if its army stays where it is.
local function pct(x) { return (x * 100 + 0.5).tointeger() + "%" }
local function mark(u) {
    local a = u.army, f = a == null ? null : a.faction
    if (f == null || !isPlayer(f)) return null
    if (u.soldiers >= u.soldiersMax) return null
    local p = place(a), n = p == null ? 0 : men(u, p.rate)
    if (n == 0) return null
    local c = price(u, n)
    if (c > 0 && f.money - c < CONFIG.KEEP) return { text = "+", colour = 0xFF909090, tip = ["No new men: they would cost " + c + " florins."] }
    local tip = [n + (n == 1 ? " man joins" : " men join") + " next turn" + (c > 0 ? " for " + c + " florins" : ""),
        (p.town ? "Inside your settlement: " + pct(CONFIG.IN_TOWN) : "In your own land: " + pct(CONFIG.OWN_LAND)) + " of full strength at best",
        "People of your faith: " + pct(p.faith)]
    if (p.order < 1.0) tip.append("Lowered by poor public order")
    return { text = "+", colour = 0xFF7CFC7C, tip = tip }
}
if (CONFIG.LIVE && CONFIG.PLAYER && "dlvaMarks" in getroottable()) ::dlvaMarks.card("refill", @(u) active() ? mark(u) : null)
::dlva_refill_status <- function() {
    local t = "last turn: " + LAST.men + (CONFIG.LIVE ? " men joined you for " : " men would have joined you (dry run) for ") + LAST.gold + " florins"
    log(t)
    return t
}
log("loaded" + (CONFIG.LIVE ? "" : " (dry run)"))
