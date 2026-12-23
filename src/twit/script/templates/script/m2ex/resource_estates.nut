// ============================================================================
// resource_estates.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence. Idea: Tato (M2EX Discord).
//
// Estates on the map's resources. Each resource gets a fort on its own tile or, where the engine refuses that,
// on a tile next to it. While troops stand in the fort, its holder is paid for the resource and for the upkeep
// of one unit there. Whoever takes the fort takes the estate, by the engine's own rules. A resource that can
// have a mine becomes an estate only once the mine is built.
//
// SETTINGS
//   CONFIG below. LIVE = false (the default) only writes to the log which estates it would build.
//   descr_campaign_db.xml: set destroy_empty_forts to false. Otherwise the game removes an empty fort after
//   destroy_empty_forts_turns, and this script builds it again only after REBUILD turns.
//   The AI holds and takes these forts by its own rules. It doesn't know they pay, so it may leave them empty.
//
// NEEDS
//   01_purse.nut, ::persistent.dlvaEstates
// Console: sq ::dlva_estates_status()   Log: "[ESTATES]".
// ============================================================================
// ======================================================================== MODDER DATA
local CONFIG = {
    LIVE = false,
    MOD = null,                 // your mod folder name; null runs under any mod
    RESOURCES = null,           // null for all, or names from Enum.ResourceType: ["gold", "silver", "iron", "wine"]
    REGIONS = null,             // null for all, or ["Region_Province", ...]
    ON_RESOURCE = true,         // try the resource's own tile first; false always builds next to it, so its model stays in view
    MAX_ESTATES = 60,           // on the whole map
    PER_TURN = 2,               // new estates for one faction each turn at most
    REBUILD = 10,               // turns before a fort that is gone, or a site that was refused, is tried again
    INCOME = 5,                 // florins for each point of the resource's trade value
    FREE_UNITS = 1,             // units whose upkeep is paid back; not used if the campaign has free upkeep in forts
    AI = true,
    PLAYER = true,
}
// ==================================================================== END MODDER DATA

local function log(m) { try { println("[ESTATES] " + m) } catch (e) {} }
local function active() {
    if (CONFIG.MOD == null) return true
    try { return ::game.modName() == CONFIG.MOD } catch (e) { return false }
}
local function isPlayer(f) { try { return f.isPlayerControlled == 1 || f.isPlayerControlled == true } catch (e) { return false } }
// forts: "x,y" of the fort = { x, y, rx, ry } with the resource's tile. wait: "rx,ry" = the turn to try again.
local function store() {
    if (!("dlvaEstates" in ::persistent)) ::persistent.dlvaEstates <- { forts = {}, wait = {} }
    return ::persistent.dlvaEstates
}
local function campaign() { return ::Campaign.current() }
local function has(list, v) { foreach (x in list) if (x == v) return true; return false }
local WANTED = { ids = null }
local function wanted(m) {
    if (CONFIG.RESOURCES == null) return true
    if (WANTED.ids == null) {
        WANTED.ids = []
        foreach (n in CONFIG.RESOURCES) {
            local id = ::Enum.ResourceType?[n]
            if (id == null) log("no resource called " + n); else WANTED.ids.append(id)
        }
    }
    return has(WANTED.ids, m.id)
}
local function fortAt(e) { local t = ::stratMap.tile(e.x, e.y); return t == null ? null : t.fort }
local AROUND = [[1, 0], [0, 1], [-1, 0], [0, -1], [1, 1], [-1, 1], [-1, -1], [1, -1]]

local function build(f, m, region) {
    local spots = CONFIG.ON_RESOURCE ? [[0, 0]] : []
    spots.extend(AROUND)
    foreach (d in spots) {
        local x = m.x + d[0], y = m.y + d[1], t = ::stratMap.tile(x, y)
        if (t == null || t.regionId != region.id || t.settlement != null || t.fort != null || t.character != null) continue
        if ((d[0] != 0 || d[1] != 0) && t.resource != null) continue
        local fort = f.createFort(x, y, -1)
        if (fort != null) return fort
    }
    return null
}
local function found(f, now) {
    local S = store(), made = 0, sites = {}
    foreach (e in S.forts) sites[e.rx + "," + e.ry] <- true
    for (local i = 0; i < f.settlementCount && made < CONFIG.PER_TURN; i++) {
        local s = f.settlement(i), r = s == null ? null : ::stratMap.region(s.regionId)
        if (r == null || r.faction == null || r.faction.id != f.id) continue
        if (CONFIG.REGIONS != null && !has(CONFIG.REGIONS, r.name)) continue
        for (local j = 0; j < r.resourceCount && made < CONFIG.PER_TURN && S.forts.len() < CONFIG.MAX_ESTATES; j++) {
            local m = r.resource(j)
            if (m == null || !wanted(m) || (m.hasMine && !m.mineBuilt)) continue
            local key = m.x + "," + m.y
            if (key in sites || (key in S.wait && now < S.wait[key])) continue
            if (!CONFIG.LIVE) { S.wait[key] <- now + CONFIG.REBUILD; made++; log("dry run: " + f.name + " would get an estate at " + key + " in " + r.name); continue }
            local fort = build(f, m, r)
            if (fort == null) { S.wait[key] <- now + CONFIG.REBUILD; continue }
            S.forts[fort.x + "," + fort.y] <- { x = fort.x, y = fort.y, rx = m.x, ry = m.y }
            sites[key] <- true
            made++
            log(f.name + " has an estate at " + fort.x + "," + fort.y + " in " + r.name)
        }
    }
}
// Forts that are gone are forgotten, and their site rests for a while.
local function prune(now) {
    local S = store(), gone = []
    foreach (k, e in S.forts) if (fortAt(e) == null) gone.append(k)
    foreach (k in gone) {
        local e = S.forts[k]
        S.wait[e.rx + "," + e.ry] <- now + CONFIG.REBUILD
        S.forts.$rawdelete(k)
        log("the estate at " + k + " is gone")
    }
}
// What one estate pays its holder: { trade, upkeep }.
local function pays(e, fort) {
    local out = { trade = 0, upkeep = 0 }, a = fort.army
    if (a == null || a.unitCount == 0) return out
    local t = ::stratMap.tile(e.rx, e.ry), m = t == null ? null : t.resource
    if (m != null) out.trade = m.value * CONFIG.INCOME
    local free = 0
    try { free = campaign().freeUpkeepForts } catch (x) {}
    if (free > 0) return out
    local costs = []
    for (local i = 0; i < a.unitCount; i++) {
        local u = a.unit(i)
        if (u != null && u.general == null && !u.isMercenary) costs.append(u.type.upkeep)
    }
    costs.sort(@(p, q) q <=> p)
    foreach (i, c in costs) if (i < CONFIG.FREE_UNITS) out.upkeep += c
    return out
}

::events.on("FactionTurnStart", function(ev) {
    if (!active()) return
    local f = null
    try { f = ev.faction } catch (x) {}
    if (f == null || f.name == "slave") return
    local sum = 0
    try {
        if (isPlayer(f) ? CONFIG.PLAYER : CONFIG.AI) {
            local now = campaign().turnNumber
            prune(now)
            found(f, now)
            if (CONFIG.LIVE) foreach (e in store().forts) {
                local fort = fortAt(e)
                if (fort == null || fort.owner == null || fort.owner.id != f.id) continue
                local p = pays(e, fort)
                sum += p.trade + p.upkeep
            }
        }
    } catch (x) { log("turn: " + x) }
    try { if ("dlvaPurse" in getroottable()) ::dlvaPurse.put(f, "estates", sum); else if (sum > 0) log("01_purse.nut is missing: nothing is paid") }
    catch (x) { log("pay: " + x) }
})
::dlva_estates_status <- function() {
    local n = 0, held = 0
    foreach (k, e in store().forts) {
        local fort = fortAt(e)
        if (fort == null) continue
        local p = pays(e, fort)
        n++
        if (p.trade + p.upkeep > 0) held++
        log(k + ": " + (fort.owner == null ? "nobody" : fort.owner.name) + ", trade " + p.trade + ", upkeep back " + p.upkeep)
    }
    return n + " estates, " + held + " paying"
}
log("loaded" + (CONFIG.LIVE ? "" : " (dry run)"))
