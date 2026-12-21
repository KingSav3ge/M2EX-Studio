// ============================================================================
// noble_houses.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Ruling families as houses. At the start of a campaign every living man of a faction's family tree gets
// his house's trait (level 1). Each turn the men who share the ruler's house hold level 2, the Ruling
// House; a house that loses the throne drops back to level 1, and a newcomer who takes the throne brings
// his own house (or none). Optionally a house can be given to a faction later, when a date is reached.
// It also sets event counters on calendar years (DATED_COUNTERS), so EDCT/EDB triggers can open things
// by date at any number of turns a year.
//
// HOW TO USE IT
//   All the data is in the MODDER DATA block: HOUSES (house key -> trait name and display name),
//   FACTION_HOUSE (faction -> house key at the start), LATER_HOUSES (a faction changes house in a year),
//   DATED_COUNTERS (counter, year). The engine code below names no faction or house.
//   For each house add a two-level trait to export_descr_character_traits.txt, before the first Trigger:
//       Trait House_Capet
//           Characters family
//           Level House_Capet_1          ; House of Capet
//               Threshold  1
//               Effect Influence  1
//           Level House_Capet_2          ; Ruling House of Capet
//               Threshold  2
//               Effect Influence  2
//   and a trigger at the end of the file so sons inherit it:
//       Trigger house_capet_heir
//           WhenToTest CharacterComesOfAge
//           Condition FatherTrait House_Capet >= 1
//                 and Trait House_Capet < 1
//           Affects House_Capet  1  Chance  100
//   with the text keys (name, _desc, _effects_desc per level) in export_VnVs.txt. tools/build_from_table.py
//   can write those blocks from a table.
//   The examples are the ruling houses of the stock Medieval II 1080 campaign (imperial_campaign).
//
// NEEDS
//   ::dlvaInc (01_event_engine.nut); state in ::persistent.dlvaInc.ns.houses
// ============================================================================

// ======================================================================== MODDER DATA
local CONFIG = {
    RULING_LEVEL = 2,        // trait level for the men of the ruler's house
    MEMBER_LEVEL = 1,        // trait level for the other men of a house
    WOMEN = false,           // true: daughters and wives of the line get the house too
}

// house key: trait (export_descr_character_traits name) and a display name for the log and probe
local HOUSES = {
    normandy   = { trait = "House_Normandy",   name = "House of Normandy" },
    capet      = { trait = "House_Capet",      name = "House of Capet" },
    salian     = { trait = "House_Salian",     name = "Salian House" },
    dunkeld    = { trait = "House_Dunkeld",    name = "House of Dunkeld" },
    hauteville = { trait = "House_Hauteville", name = "House of Hauteville" },
    anjou      = { trait = "House_Anjou",      name = "House of Anjou (Plantagenet)" },
    burgundy   = { trait = "House_Burgundy",   name = "House of Burgundy" },
    komnenos   = { trait = "House_Komnenos",   name = "House of Komnenos" },
    arpad      = { trait = "House_Arpad",      name = "House of Arpad" },
    piast      = { trait = "House_Piast",      name = "House of Piast" },
    rurikid    = { trait = "House_Rurikid",    name = "House of Rurik" },
    estridsen  = { trait = "House_Estridsen",  name = "House of Estridsen" },
    jimenez    = { trait = "House_Jimenez",    name = "House of Jimenez" },
    seljuk     = { trait = "House_Seljuk",     name = "House of Seljuk" },
    fatimid    = { trait = "House_Fatimid",    name = "Fatimid House" },
    almoravid  = { trait = "House_Almoravid",  name = "Almoravid House" },
}

// faction (descr_sm_factions name) -> house key at the campaign start. Factions not listed have no house.
// Stock 1080 examples; republics (venice, milan) and the papacy are left out on purpose.
local FACTION_HOUSE = {
    england = "normandy",
    france = "capet",
    hre = "salian",
    scotland = "dunkeld",
    sicily = "hauteville",
    byzantium = "komnenos",
    portugal = "burgundy",
    hungary = "arpad",
    poland = "piast",
    russia = "rurikid",
    denmark = "estridsen",
    spain = "jimenez",
    turks = "seljuk",
    egypt = "fatimid",
    moors = "almoravid",
}

// [faction, house key, calendar year]: from that year the faction's ruling line is this house. Use it for a
// change of dynasty the family tree in descr_strat cannot show (the new ruler is given the house when the
// year is reached, if he does not have it yet). Example: Henry of Anjou took the English throne in 1154.
local LATER_HOUSES = [
    ["england", "anjou", 1154],
]

// [event counter, calendar year]: the counter is set to 1 once the year is reached. EDB, EDCT and the
// campaign script can test it (I_EventCounter name > 0, or event_counter name 1). Example names only.
local DATED_COUNTERS = [
    ["year_1100_reached", 1100],
    ["year_1200_reached", 1200],
]
// ==================================================================== END MODDER DATA

local P = "[HOUSES] "
local function log(m) { try { println(P + m) } catch (e) {} }
local function I() { return ::dlvaInc }
local function st() { return I().store("houses", { seeded = {}, later = {} }) }
local function fname(f) { try { return f.name } catch (e) { return "" } }
local function trait(h) { return HOUSES[h].trait }
local function lvl(r, t) { try { local v = r.traitLevel(t); return v == null ? 0 : v } catch (e) { return 0 } }
local function living(r) { try { return r != null && r.isAlive } catch (e) { return false } }
local function counts(r) { if (CONFIG.WOMEN) return true; try { return r.isMale } catch (e) { return false } }
local function kin(r) { try { return r.isFamilyMember } catch (e) { return false } }
local function records(f) {
    local out = [], n = 0
    try { n = f.characterRecordCount } catch (e) {}
    for (local i = 0; i < n; i++) {
        local r = null
        try { r = f.characterRecord(i) } catch (e) {}
        if (living(r) && counts(r)) out.append(r)
    }
    return out
}
local function houseOf(r, first) {
    if (first != null && (first in HOUSES) && lvl(r, trait(first)) > 0) return first
    foreach (h, d in HOUSES) if (lvl(r, d.trait) > 0) return h
    return null
}
local function give(r, h, level) {
    local ok = false
    try { ok = r.addTrait(trait(h), level) != false } catch (e) {}
    return ok
}
local function seed(f, h) {
    local n = 0
    foreach (r in records(f)) {
        if (!kin(r) || houseOf(r, h) != null) continue
        if (give(r, h, CONFIG.MEMBER_LEVEL)) n++
    }
    return n
}
local function rule(f, h) {
    local lead = null
    try { lead = f.leader } catch (e) {}
    local ruling = living(lead) ? houseOf(lead, h) : null
    foreach (r in records(f)) {
        local mine = houseOf(r, ruling != null ? ruling : h)
        if (mine == null) continue
        local want = mine == ruling ? CONFIG.RULING_LEVEL : CONFIG.MEMBER_LEVEL
        if (lvl(r, trait(mine)) != want) give(r, mine, want)
    }
}
local function counter(n) { try { local v = ::game.eventCounter(n); return v == null ? 0 : v } catch (e) { return 0 } }
local function dated(year) {
    foreach (o in DATED_COUNTERS) {
        if (year < o[1] || counter(o[0]) > 0) continue
        local ok = false
        try { ::game.setEventCounter(o[0], 1); ok = true } catch (e) {}
        if (!ok) try { ::Campaign.current().setEventCounter(o[0], 1); ok = true } catch (e) {}
        log(o[0] + (ok ? " set in " + year : " could not be set"))
    }
}
// the house a faction's line belongs to now: its start house, or a later one whose year has come
local function houseNow(n, year) {
    local h = (n in FACTION_HOUSE) ? FACTION_HOUSE[n] : null
    local best = -1
    foreach (lh in LATER_HOUSES) if (lh[0] == n && year >= lh[2] && lh[2] > best && (lh[1] in HOUSES)) { h = lh[1]; best = lh[2] }
    return h
}
local function step(q) {
    local year = q / 4
    try { dated(year) } catch (e) { log("dated counters: " + e) }
    local s = st()
    foreach (f in I().factions()) {
        local n = fname(f), h = houseNow(n, year)
        if (h == null || !(h in HOUSES)) continue
        try {
            if (!(n in s.seeded)) { s.seeded[n] <- q; local k = seed(f, h); if (k > 0) log(n + ": " + k + " of the " + HOUSES[h].name) }
            // a later dynasty: its first ruler (and his kin) take the house once, if they have none
            local lk = n + ":" + h
            local startH = (n in FACTION_HOUSE) ? FACTION_HOUSE[n] : null
            if (h != startH && !(lk in s.later)) {
                s.later[lk] <- q
                local lead = null
                try { lead = f.leader } catch (e) {}
                if (living(lead) && lvl(lead, trait(h)) == 0) give(lead, h, CONFIG.RULING_LEVEL)
                log(n + ": the line is now the " + HOUSES[h].name)
            }
            rule(f, h)
        } catch (e) { log(n + ": " + e) }
    }
}

local BOOT = { done = false }
local function boot() {
    if (BOOT.done || !("dlvaInc" in getroottable())) return
    BOOT.done = true
    I().onQuarter(step)
    foreach (n, h in FACTION_HOUSE) if (!(h in HOUSES)) log("FACTION_HOUSE " + n + " names unknown house " + h)
    log("registered, " + HOUSES.len() + " houses")
}
boot()
::events.on("campaignTick", function(...) { if (!BOOT.done) try { boot() } catch (e) { log("boot failed: " + e) } })

// Console: sq ::dlva_houses_probe("england")   every living man of the faction and his house
::dlva_houses_probe <- function(name) {
    local f = null
    foreach (x in I().factions()) if (fname(x) == name) f = x
    if (f == null) { log("no faction " + name); return "no faction" }
    local h = (name in FACTION_HOUSE) ? FACTION_HOUSE[name] : null
    foreach (r in records(f)) {
        local mine = houseOf(r, h)
        try { log(r.fullName + ": " + (mine == null ? "no house" : HOUSES[mine].name + " " + lvl(r, trait(mine)))) } catch (e) {}
    }
    return "see system.log.txt"
}
log("loaded")
