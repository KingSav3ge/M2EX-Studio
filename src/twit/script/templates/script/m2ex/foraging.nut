// ============================================================================
// foraging.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence. Idea: Tato (M2EX Discord).
//
// Armies standing in the open in a region of a faction they are at war with live off the land. At the start of
// their owner's turn they bring in a share of that region's settlement income: more where the land is already
// devastated, less for a small army, and less each turn the same region is foraged in a row. The land's owner
// loses the gold, as far as he has it. The player, the AI and rebels all count; rebels only wear the land down.
// While the player has an army selected, a box by the cursor shows what it would forage on the land there.
//
// SETTINGS
//   CONFIG below. LIVE = false (the default) only writes to the log what would be paid.
//   The gold goes through the king's purse for one turn, so it is part of the income forecast.
//
// NEEDS
//   01_purse.nut, ::persistent.dlvaForaging. The box needs 01_screen_marks.nut and the UI framework.
// Console: sq ::dlva_foraging_status()   Log: "[FORAGE]".
// ============================================================================
// ======================================================================== MODDER DATA
local CONFIG = {
    LIVE = false,
    MOD = null,                 // your mod folder name; null runs under any mod
    SHARE = 0.10,               // of the income on the settlement's panel, for a full army on untouched land
    DEVASTATED_BONUS = 0.5,     // up to half as much again where all the farmland is devastated
    FULL_ARMY = 12,             // units; a smaller army brings in proportionally less
    MIN_UNITS = 3,              // smaller bands find nothing
    WEAR = 0.25,                // each turn in a row takes this much off
    REST = 4,                   // turns without foraging until a region is fresh again
    OWNER_PAYS = true,          // the land's owner loses what is foraged
    DESPOIL = 1,                // the army's own tile is devastated this much more (3 at most); 0 leaves it alone
    PREVIEW = true,             // the box by the cursor
    AI = true,
    PLAYER = true,
}
// ==================================================================== END MODDER DATA

local function log(m) { try { println("[FORAGE] " + m) } catch (e) {} }
local function active() {
    if (CONFIG.MOD == null) return true
    try { return ::game.modName() == CONFIG.MOD } catch (e) { return false }
}
local function isPlayer(f) { try { return f.isPlayerControlled == 1 || f.isPlayerControlled == true } catch (e) { return false } }
local function store() {
    if (!("dlvaForaging" in ::persistent)) ::persistent.dlvaForaging <- { land = {} }
    return ::persistent.dlvaForaging
}
local function turnNow() { try { return ::Campaign.current().turnNumber } catch (e) { return -1 } }
local function outside(a) {
    try { return !a.isNavy && a.transportingNavy == null && a.inSettlement() == null && a.inFort() == null } catch (e) { return false }
}
local function income(s) {
    try {
        local t = s.stats()
        if (t != null && t.netIncome > 0) return t.netIncome
    } catch (e) {}
    return 0
}
// How many turns in a row this region has been foraged, before this one.
local function worn(key, now) {
    local L = store().land
    if (!(key in L)) return 0
    return now - L[key].turn > CONFIG.REST ? 0 : L[key].row
}
// What the armies of one faction in one region bring in, and why.
local function yieldOf(r, units, now) {
    local out = { gold = 0, size = 1.0, waste = 0.0, row = worn("r" + r.id, now) }
    if (units < CONFIG.FULL_ARMY) out.size = units.tofloat() / CONFIG.FULL_ARMY
    try { if (r.fertileTileCount > 0) out.waste = r.devastatedTileCount.tofloat() / r.fertileTileCount } catch (e) {}
    if (out.waste > 1.0) out.waste = 1.0
    local tired = 1.0 - CONFIG.WEAR * out.row
    if (units >= CONFIG.MIN_UNITS && tired > 0.0)
        out.gold = (income(r.settlement) * CONFIG.SHARE * out.size * (1.0 + out.waste * CONFIG.DEVASTATED_BONUS) * tired).tointeger()
    return out
}
local function despoil(a) {
    if (CONFIG.DESPOIL <= 0) return
    try {
        local x = a?.tileX ?? a.leader.x, y = a?.tileY ?? a.leader.y, t = ::stratMap.tile(x, y), was = t.devastationLevel
        if (was < 3) t.setDevastationLevel(was + CONFIG.DESPOIL > 3 ? 3 : was + CONFIG.DESPOIL)
    } catch (e) { log("despoil: " + e) }
}
local function purse(f, gold) {
    try { if ("dlvaPurse" in getroottable()) ::dlvaPurse.put(f, "foraging", gold); else log("01_purse.nut is missing: nothing is paid") }
    catch (e) { log("pay: " + e) }
}

::events.on("FactionTurnStart", function(e) {
    if (!active()) return
    local f = null
    try { f = e.faction } catch (x) {}
    if (f == null) return
    local rebels = f.name == "slave"
    // last turn's foraging has been paid by now
    if (!rebels && (!CONFIG.LIVE || (isPlayer(f) ? !CONFIG.PLAYER : !CONFIG.AI))) {
        purse(f, 0)
        if (CONFIG.LIVE) return
    }
    if (!rebels && (isPlayer(f) ? !CONFIG.PLAYER : !CONFIG.AI)) return
    local now = turnNow(), here = {}, sum = 0
    if (now < 0) return
    for (local i = 0; i < f.armyCount; i++) {
        try {
            local a = f.army(i)
            if (a == null || !outside(a)) continue
            local r = ::stratMap.region(a.regionId), o = r == null ? null : r.faction
            if (o == null || o.id == f.id || o.name == "slave" || !a.isEnemyToFaction(o)) continue
            if (!(r.id in here)) here[r.id] <- { region = r, units = 0, armies = [] }
            here[r.id].units += a.unitCount
            here[r.id].armies.append(a)
        } catch (x) { log("army: " + x) }
    }
    foreach (id, h in here) {
        if (h.units < CONFIG.MIN_UNITS) continue
        local y = yieldOf(h.region, h.units, now), gold = y.gold, key = "r" + id, row = y.row
        if (CONFIG.LIVE) {
            local L = store().land
            // several factions may forage one region in the same turn: that is still one turn of wear
            if (!(key in L) || L[key].turn != now) L[key] <- { turn = now, row = row + 1 }
            foreach (a in h.armies) despoil(a)
            if (!rebels && gold > 0) {
                sum += gold
                if (CONFIG.OWNER_PAYS) try {
                    local o = h.region.faction, has = o.money
                    if (has > 0) o.money = has > gold ? has - gold : 0
                } catch (x) { log("owner: " + x) }
            }
        }
        if (!rebels) log((CONFIG.LIVE ? "" : "dry run: ") + f.name + " forages " + h.region.name + ": " + gold + " (" + h.units + " units, " + row + " turns running)")
    }
    if (CONFIG.LIVE && !rebels) purse(f, sum)
})

// The box: what the selected army would bring in if it stood on the tile when its next turn starts.
local function pct(x) { return (x * 100 + 0.5).tointeger() + "%" }
local function preview(tile, a) {
    local r = ::stratMap.region(tile.regionId)
    if (r == null || r.isSea || r.settlement == null) return null
    local o = r.faction, f = a.faction
    if (o == null || f == null || o.id == f.id || a.isNavy) return null
    local head = "Foraging in " + r.settlement.displayName
    if (o.name == "slave" || !a.isEnemyToFaction(o)) return [head, "Not possible: you are not at war with the owner."]
    if (tile.settlement != null || tile.fort != null) return [head, "Not possible inside a settlement or fort."]
    if (a.unitCount < CONFIG.MIN_UNITS) return [head, "Not possible: at least " + CONFIG.MIN_UNITS + " units are needed."]
    local y = yieldOf(r, a.unitCount, turnNow() + 1)
    return [head, "Florins next turn: " + y.gold, "Army size: " + pct(y.size) + " of a full army", "Devastated farmland: " + pct(y.waste),
        y.row == 0 ? "Not foraged lately" : "Foraged " + y.row + (y.row == 1 ? " turn" : " turns") + " in a row"]
}
if (CONFIG.LIVE && CONFIG.PREVIEW && "dlvaMarks" in getroottable()) ::dlvaMarks.tile("foraging", @(tile, a) active() ? preview(tile, a) : null)
::dlva_foraging_status <- function() {
    local n = 0, now = turnNow()
    foreach (k, v in store().land) if (now - v.turn <= CONFIG.REST) { n++; log(k + ": " + v.row + " turns, last on turn " + v.turn) }
    return n + " regions worn by foraging"
}
log("loaded" + (CONFIG.LIVE ? "" : " (dry run)"))
