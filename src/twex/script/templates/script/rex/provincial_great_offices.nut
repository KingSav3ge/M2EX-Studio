// ============================================================================
// provincial_great_offices.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Great provincial offices (Duke of X, Strategos of Y) held for the faction that holds the key city,
// given to the lord governing it, named by culture group.
//
// SETTINGS
//   PROV rows [key settlement, province name], title names per group, EDAN records
//   dlva_province_<settlement>.
//
// provincial great offices - one great office per historic province, held
// for the faction that holds the province's key city (idea from Europa Barbarorum
// II's Strategeia and Rector Provinciae offices).
// Records are dlva_province_<key settlement> (Type settlement_rule_types). Each faction
// turn: an office whose key city the faction has lost is taken back; a vacant
// office goes to the lord governing the key city (not the ruler or heir). Its
// name follows the holder's culture group: Duke of Normandy, Strategos of
// Macedonia, Wali of Lower Egypt, Atabeg of Jazira, Knyaz of Smolensk ...
// EDCT: a Chancellor holding a great office may rise to Lord Palatine.
// Console: sq ::dlva_provinces_probe("england")   Log: "[PROVINCES]".
// ============================================================================

local P = "[PROVINCES] "
local function log(m) { try { println(P + m) } catch (e) {} }
local LIMIT = 20
local PROV = [
    ["York", "Northumbria"],
    ["Winchester", "Wessex"],
    // Add your own rows in the same shape.
]
local WORD = {
    african = "Lord",
    andes = "Apu",
    armenian = "Ishkhan",
    baltic = "Kunigas",
    cacique = "Cacique",
    caucasus = "Eristavi",
    central = "Voivode",
    ethiopian = "Ras",
    greek = "Strategos",
    latin = "Duke",
    maghreb = "Wali",
    maya = "Halach Uinic",
    mexica = "Tlatoani",
    mound = "Great Sun",
    muslim = "Wali",
    native = "Sachem",
    nordic = "Jarl",
    nubian = "Eparch",
    rus = "Knyaz",
    sahel = "Farba",
    south_slav = "Knez",
    steppe = "Noyan",
    turkic = "Atabeg"
}
local FACTION_GROUP = {
    england = "latin",
    france = "latin",
    // Add your own rows in the same shape.
}

local function campaign() { try { return ::Campaign.current() } catch (e) { return null } }
local function rec(key) { try { return ::vnv.ancillary(key) } catch (e) { return null } }
local function alive(r) { try { return r != null && r.isAlive } catch (e) { return false } }
local function fidOf(f) { try { return f.id } catch (e) { return -1 } }
local function title(fn, prov) {
    local g = (fn in FACTION_GROUP) ? FACTION_GROUP[fn] : "latin"
    return ((g in WORD) ? WORD[g] : "Duke") + " of " + prov
}
local function rename(anc, fn, prov) {
    local a = rec(anc)
    if (a == null) return
    local t = title(fn, prov)
    try { if (a.displayName != t) a.displayName = t } catch (e) {}
}

local function factionTurn(f) {
    local c = campaign(); if (c == null) return
    local fid = fidOf(f), fn = ""
    try { fn = f.name } catch (e) {}
    try { if (fid == c.slaveFactionId) return } catch (e) {}
    foreach (p in PROV) {
        local key = p[0], prov = p[1], anc = "dlva_province_" + p[0]
        local s = null
        try { s = c.settlementByName(key) } catch (e) {}
        if (s == null) continue
        local owns = false
        try { owns = s.owner.id == fid } catch (e) {}
        local holder = null
        try { holder = f.findAncillaryHolder(anc) } catch (e) {}
        if (!owns) {
            if (holder != null) try { holder.removeAncillary(rec(anc)) } catch (e) {}
            continue
        }
        if (alive(holder)) { rename(anc, fn, prov); continue }
        local g = null
        try { g = s.governor } catch (e) {}
        if (g == null) continue
        local r = null
        try { r = g.record } catch (e) {}
        if (!alive(r)) continue
        local top = false
        try { top = r.isLeader() || r.isHeir() } catch (e) {}
        if (top) continue
        local cnt = 0
        try { cnt = r.ancillaryCount } catch (e) {}
        if (cnt >= LIMIT) continue
        rename(anc, fn, prov)
        try { r.addAncillary(anc) } catch (e) {}
    }
}

::events.on("FactionTurnStart", function(e) {
    local f = null
    try { f = e.faction } catch (x) {}
    if (f != null) try { factionTurn(f) } catch (x) { log("turn: " + x) }
})
::dlva_provinces_probe <- function(name) {
    local c = campaign(); if (c == null) return
    local f = c.factionByName(name); if (f == null) { log("no faction " + name); return }
    foreach (p in PROV) {
        local s = null, h = null
        try { s = c.settlementByName(p[0]) } catch (e) {}
        try { if (s == null || s.owner.id != fidOf(f)) continue } catch (e) { continue }
        try { h = f.findAncillaryHolder("dlva_province_" + p[0]) } catch (e) {}
        try { log(title(name, p[1]) + " -> " + (h == null ? "vacant" : h.fullName)) } catch (e) {}
    }
}
log("loaded")
