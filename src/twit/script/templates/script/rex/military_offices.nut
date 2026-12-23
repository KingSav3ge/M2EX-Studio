// ============================================================================
// military_offices.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Three military offices per faction (commander, marshal, admiral) as ancillaries named by culture
// group; vacancies go to the best general by command/career.
//
// SETTINGS
//   FACTION_GROUP map, GROUPS, ancillary record names dlva_office_<office>_<group> in EDAN. Raises
//   ancillary limit (setAncillaryLimit, max 127).
//
// military offices - three offices in every faction, one holder each:
//   commander  supreme command of the host (Constable, Megas Domestikos,
//              Amir al-Jaysh, Atabeg al-Asakir, Orlok, Tlacochcalcatl ...)
//   marshal    second in the host (Marshal, Protostrator, Isfahsalar, Subashi,
//              Noyan, Tlacatecatl ...)
//   admiral    master of the fleet (Admiral, Megas Doux, Amir al-Bahr ...)
// Records are dlva_office_<office>_<group> in export_descr_ancillaries; the name
// comes from the faction's culture group (table below, built from descr_sm_factions).
// A holder keeps his office while he lives; a vacancy goes on the faction's turn to
// the best general by Command and career (commander, then marshal; generals on the
// military path first, governors last; the ruler and heir are not appointed) and to the best admiral by Naval Command. Offices given in descr_strat
// are respected. Uses the ancillary limit set by settlement_lordships.nut.
// Console: sq ::dlva_offices_probe("england")   Log: "[OFFICES]".
// ============================================================================

local P = "[OFFICES] "
local function log(m) { try { println(P + m) } catch (e) {} }
local LIMIT = 20
local OFFICES = ["commander", "marshal", "admiral"]
local GROUPS = ["latin", "nordic", "central", "south_slav", "rus", "greek", "caucasus", "armenian", "nubian", "ethiopian", "muslim", "maghreb", "turkic", "steppe", "baltic", "sahel", "african", "mexica", "maya", "andes", "cacique", "native", "mound"]
local FACTION_GROUP = {
    england = "latin",
    france = "latin",
    // Add your own rows in the same shape.
}

local function campaign() { try { return ::Campaign.current() } catch (e) { return null } }
local function fname(f) { try { return f.name } catch (e) { return "" } }
local function rec(key) { try { return ::vnv.ancillary(key) } catch (e) { return null } }
local function alive(r) { try { return r != null && r.isAlive } catch (e) { return false } }
local function sameRec(a, b) { try { return a != null && b != null && a.index == b.index && a.fullName == b.fullName } catch (e) { return false } }
local function key(o, g) { return "dlva_office_" + o + "_" + g }

local function candidates(f) {
    local gens = [], adms = []
    local n = 0
    try { n = f.characterCount } catch (e) {}
    for (local i = 0; i < n; i++) {
        local c = null
        try { c = f.character(i) } catch (e) {}
        if (c == null) continue
        local r = null
        try { r = c.record } catch (e) {}
        if (!alive(r)) continue
        local child = false
        try { child = r.isChild } catch (e) {}
        if (child) continue
        local t = ""
        try { t = c.typeName } catch (e) {}
        if (t == "admiral") { adms.append(r); continue }
        local g = false
        try { g = c.isGeneral() } catch (e) {}
        if (!g) continue
        local top = false
        try { top = r.isLeader() || r.isHeir() } catch (e) {}
        if (!top) gens.append(r)
    }
    return [gens, adms]
}
// Careers: generals on the military path are preferred (+2, +1 per rank), lords on the
// governor path are passed over (-3) unless nobody else is fit.
local function tl(r, t) { try { local v = r.traitLevel(t); return v == null ? 0 : v } catch (e) { return 0 } }
local function score(r, naval) {
    local s = 0
    try { s = naval ? r.navalCommand : r.command } catch (e) {}
    if (naval) return s
    local pg = tl(r, "Path_General"), pv = tl(r, "Path_Governor")
    if (pg > 0) s += 2 + pg
    if (pv > 0) s -= 3
    return s
}
local function best(list, naval, taken) {
    local b = null, bs = -999
    foreach (r in list) {
        local skip = false
        foreach (t in taken) if (sameRec(r, t)) skip = true
        if (skip) continue
        local cnt = 0
        try { cnt = r.ancillaryCount } catch (e) {}
        if (cnt >= LIMIT) continue
        local s = score(r, naval)
        if (s > bs) { b = r; bs = s }
    }
    return b
}

local function factionTurn(f) {
    local n = fname(f)
    if (!(n in FACTION_GROUP)) return
    local g = FACTION_GROUP[n], cand = null, holders = {}
    foreach (o in OFFICES) {
        // swap offices of another group (a change of faith or culture, or an old
        // descr_strat name) for this group's office, on the same holder
        local k = key(o, g)
        foreach (og in GROUPS) {
            if (og == g) continue
            local h = null
            try { h = f.findAncillaryHolder(key(o, og)) } catch (e) {}
            if (h == null) continue
            try { h.removeAncillary(rec(key(o, og))) } catch (e) {}
            local cur = null
            try { cur = f.findAncillaryHolder(k) } catch (e) {}
            if (alive(h) && cur == null && rec(k) != null) try { h.addAncillary(k) } catch (e) {}
        }
        if (rec(k) == null) continue
        local h = null
        try { h = f.findAncillaryHolder(k) } catch (e) {}
        if (alive(h)) { holders[o] <- h; continue }
        if (h != null) try { h.removeAncillary(rec(k)) } catch (e) {}
        if (cand == null) cand = candidates(f)
        local taken = []
        foreach (x, v in holders) taken.append(v)
        local pick = best(o == "admiral" ? cand[1] : cand[0], o == "admiral", taken)
        if (pick != null) { local ok = false; try { ok = pick.addAncillary(k) } catch (e) {} if (ok) holders[o] <- pick }
    }
}

::events.on("FactionTurnStart", function(e) {
    local f = null
    try { f = e.faction } catch (x) {}
    if (f != null) try { factionTurn(f) } catch (x) { log("turn: " + x) }
})
::dlva_offices_probe <- function(name) {
    local c = campaign(); if (c == null) return
    local f = c.factionByName(name); if (f == null || !(name in FACTION_GROUP)) { log("no faction " + name); return }
    foreach (o in OFFICES) {
        local k = key(o, FACTION_GROUP[name]), h = null
        try { h = f.findAncillaryHolder(k) } catch (e) {}
        local a = rec(k)
        try { log(o + ": " + (a == null ? k : a.displayName) + " -> " + (h == null ? "vacant" : h.fullName)) } catch (e) {}
    }
}
log("loaded")
