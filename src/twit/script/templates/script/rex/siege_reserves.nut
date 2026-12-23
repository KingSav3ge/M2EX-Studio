// ============================================================================
// siege_reserves.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Building reserves. When a settlement is besieged, its recruitment buildings call out extra defenders:
// each level of a chain (barracks, castle barracks, ranges) names the units it can raise, up to a cap.
// The reserves cannot leave the town, and they are disbanded when the siege ends. A unit is raised only if
// the owner may field that type (UnitType.hasOwnership), so one table works for every faction.
//
// HOW TO USE IT
//   All the data is in CONFIG and RESERVES. The engine code below names no faction, region or unit.
//     RESERVES = [ { chain = "barracks", levels = { town_watch = [SLOT, ...], ... } }, ... ]
//     A SLOT is a unit name, or a list of alternatives: the first one the owner may field is raised.
//     Each level raises its first slot, then the second, and so on, across all chains, until CONFIG.CAP.
//   The examples are the stock Medieval II chains and levels (export_descr_buildings) and stock units.
//   Starts in dry run (CONFIG.LIVE = false): it only writes to the log what it would raise.
//
// NEEDS
//   ::persistent.dlvaSiegeReserves; exposes ::dlvaSiegeReservesOwns(settlement)
// ============================================================================

// ======================================================================== MODDER DATA
local CONFIG = {
    LIVE = false,              // false: dry run, log only
    MOD = "YOUR_MOD_FOLDER",   // your mod folder name; null runs under any mod
    CAP = 3,                   // reserves raised per siege at most
    MAX_UNITS = 20,            // a stack never goes over this
    PLAYER = true,             // the player's towns raise reserves
    AI = true,                 // AI towns raise reserves
    REGIONS = null,            // null for every town, or ["Region_Province", ...] to limit it to these
    FACTIONS = null,           // null for every owner, or ["faction", ...]
    TAG = "Reserve",           // reserves are named "<TAG> <town> <id>" so they can be found again
}

// Slot alternatives cover the stock factions: militia for the Catholic kingdoms, Italian and Byzantine
// spearmen, Saracen and Moorish militia, and each culture's archers.
local SPEAR = ["Spear Militia", "Sergeant Spearmen", "Byzantine Spearmen", "Saracen Militia", "Urban Militia"]
local TOWN = ["Town Militia", "Spear Militia", "Sergeant Spearmen", "Byzantine Spearmen", "Saracen Militia", "Urban Militia"]
local BOWS = ["Archer Militia", "Crossbow Militia", "Pavise Crossbow Militia", "Peasant Archers", "Turkish Archers", "Desert Archers"]
local CROSSBOWS = ["Crossbowmen", "Crossbow Militia", "Pavise Crossbow Militia", "Peasant Crossbowmen", "Desert Archers", "Turkish Archers"]

local RESERVES = [
    { chain = "barracks", levels = {
        town_watch = [TOWN], town_guard = [TOWN, BOWS], city_watch = [TOWN, BOWS],
        militia_drill_square = [SPEAR, BOWS], militia_barracks = [SPEAR, BOWS],
        army_barracks = [SPEAR, BOWS], royal_armoury = [SPEAR, BOWS] } },
    { chain = "castle_barracks", levels = {
        mustering_hall = [SPEAR], garrison_quarters = [SPEAR], drill_square = [SPEAR],
        barracks = [SPEAR], armoury = [SPEAR] } },
    { chain = "missiles", levels = {
        bowyer = [], practice_range = [CROSSBOWS], archery_range = [CROSSBOWS], marksmans_range = [CROSSBOWS] } },
]
// ==================================================================== END MODDER DATA

local function log(s) { try { println("[RESERVES] " + s) } catch (e) {} }
local function active() {
    if (CONFIG.MOD == null) return true
    try { return ::game.modName() == CONFIG.MOD } catch (e) { return false }
}
local function has(arr, v) { foreach (x in arr) if (x == v) return true; return false }
local function isPlayer(f) { try { return f.isPlayerControlled == 1 || f.isPlayerControlled == true } catch (e) { return false } }
local function settlementAt(x, y) {
    try { local t = ::stratMap.tile(x, y); return t == null ? null : t.settlement } catch (e) { return null }
}
local function regionName(st) { try { return ::stratMap.region(st.regionId).name } catch (e) { return "" } }
local function eligible(st) {
    if (st == null) return false
    local o = null
    try { o = st.owner } catch (e) {}
    if (o == null || o.name == "slave") return false
    if (isPlayer(o) ? !CONFIG.PLAYER : !CONFIG.AI) return false
    if (CONFIG.REGIONS != null && !has(CONFIG.REGIONS, regionName(st))) return false
    if (CONFIG.FACTIONS != null && !has(CONFIG.FACTIONS, o.name)) return false
    return true
}
local function fields(name, fid) {
    try { local t = ::units.get(name); return t != null && t.hasOwnership(fid) } catch (e) { return false }
}
local function choose(slotDef, fid) {
    if (typeof slotDef == "string") return fields(slotDef, fid) ? slotDef : null
    foreach (n in slotDef) if (fields(n, fid)) return n
    return null
}
local function plan(st, count) {
    local out = [], groups = [], fid = st.owner.id
    foreach (r in RESERVES) {
        local b = null
        try { b = st.buildingOfChain(r.chain) } catch (e) {}
        if (b == null) continue
        local hp = 100, lv = ""
        try { hp = b.health; lv = b.levelName } catch (e) { continue }
        if (hp == 100 && lv in r.levels) groups.append(r.levels[lv])
    }
    for (local i = 0; i < 4; ++i) {
        foreach (g in groups) {
            if (out.len() >= CONFIG.CAP || count + out.len() >= CONFIG.MAX_UNITS) return out
            if (i < g.len()) { local u = choose(g[i], fid); if (u != null) out.append(u) }
        }
    }
    return out
}
local function entries() {
    try {
        if (!("dlvaSiegeReserves" in ::persistent)) ::persistent.dlvaSiegeReserves <- {}
        return ::persistent.dlvaSiegeReserves
    } catch (e) {}
    if (!("dlvaSiegeReservesVolatile" in getroottable())) ::dlvaSiegeReservesVolatile <- {}
    return ::dlvaSiegeReservesVolatile
}
local function raise(x, y) {
    if (!active()) return
    local st = settlementAt(x, y)
    if (!eligible(st)) return
    local a = st.army
    local desired = plan(st, a != null ? a.unitCount : 0)
    local report = ""
    foreach (name in desired) report += (report == "" ? "" : ", ") + name
    log(st.name + ": " + (report == "" ? "no reserves" : report) + (CONFIG.LIVE ? "" : " (dry run)"))
    if (!CONFIG.LIVE || desired.len() == 0) return
    local e = entries()
    if (st.name in e) return
    local record = { units = [], turn = ::Campaign.current().turnNumber, ownerId = st.owner.id, ended = false, x = x, y = y }
    e[st.name] <- record
    if (a == null) try { a = st.createGarrisonArmy() } catch (x2) {}
    if (a == null || a.faction == null || a.faction.id != record.ownerId) return
    foreach (name in desired) {
        if (a.unitCount >= CONFIG.MAX_UNITS) break
        local u = a.createUnit(name, 0, 0, 0, -1)
        if (u == null) continue
        local tag = CONFIG.TAG + " " + st.name + " " + u.id
        local tracked = false
        try {
            u.name = tag
            u.movePoints = 0
            if (u.name == tag && u.id > 0 && u.general == null) {
                record.units.append({ id = u.id, name = tag, kind = name })
                tracked = true
            }
        } catch (err) { log("reserve identity error: " + err) }
        if (!tracked && u.valid && u.general == null) u.kill()
    }
}
local function endSiege(x, y) {
    if (!CONFIG.LIVE || !active()) return
    local st = settlementAt(x, y), e = entries()
    if (st != null && st.name in e) e[st.name].ended = true
}
local function maintenance() {
    if (!CONFIG.LIVE || !active() || !::Campaign.current().isOpen) return
    local inBattle = false
    try { inBattle = ("Battle" in getroottable()) && ::Battle.current() != null } catch (e) {}
    if (inBattle) return
    local e = entries(), drop = []
    foreach (key, r in e) {
        local st = settlementAt(r.x, r.y)
        local keep = !r.ended && st != null && st.name == key && st.owner != null && st.owner.id == r.ownerId && st.siegeCount > 0
        local n = ::game.factionCount()
        for (local fi = 0; fi < n; ++fi) {
            local f = ::game.faction(fi)
            if (f == null) continue
            local kill = []
            for (local ai = 0; ai < f.armyCount; ++ai) {
                local a = f.army(ai)
                if (a == null) continue
                for (local ui = 0; ui < a.unitCount; ++ui) {
                    local u = a.unit(ui)
                    if (u == null || !u.valid || u.general != null || u.type == null) continue
                    foreach (identity in r.units) {
                        if (u.id != identity.id || u.name != identity.name || u.type.name != identity.kind) continue
                        if (keep && a.tileX == r.x && a.tileY == r.y && f.id == r.ownerId) u.movePoints = 0
                        else kill.append(u)
                        break
                    }
                }
            }
            foreach (u in kill) if (u.valid && u.general == null) {
                if (!u.kill()) log("could not remove reserve " + u.id)
            }
        }
        if (!keep && ::Campaign.current().turnNumber != r.turn) drop.append(key)
    }
    foreach (k in drop) e.$rawdelete(k)
}
::dlvaSiegeReservesOwns <- function(st) {
    if (!CONFIG.LIVE || !active() || st == null) return false
    return st.name in entries()
}
local ticks = 0
::events.on("startSiege", function(x, y) { try { raise(x, y) } catch (e) { log("startSiege failed: " + e) } })
::events.on("endSiege", function(x, y) { try { endSiege(x, y) } catch (e) { log("endSiege failed: " + e) } })
::events.on("campaignTick", function(...) {
    if (!CONFIG.LIVE) return
    if (++ticks % 30 != 0) return
    try { maintenance() } catch (e) { log("clean-up failed: " + e) }
})
// Console: sq ::dlva_reserves_plan("London")   what a town would raise now (any owner, siege or not)
::dlva_reserves_plan <- function(name) {
    local st = null
    try { st = ::stratMap.findSettlement(name) } catch (e) {}
    if (st == null) return "no settlement " + name
    local out = ""
    foreach (u in plan(st, 0)) out += (out == "" ? "" : ", ") + u
    return out == "" ? "nothing" : out
}
log("loaded" + (CONFIG.LIVE ? "" : " (dry run)"))
