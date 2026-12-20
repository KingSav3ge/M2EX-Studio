// ============================================================================
// technology_spread.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Faction-by-faction technology spread: per-round rolls boosted by homeland, neighbours, war, ports,
// required buildings; learning a tech grants units per faction (UnitType.setOwnership) and retires
// others; optional ocean attrition, contact, virgin-soil epidemics, colonial AI.
//
// SETTINGS
//   TECHS table, spheres, regions (COAST, AMERICAS, homelands), unit grants, CFG switches. Grants are
//   not saved: re-applied on load from ::persistent.
//   CODE: one short code per technique. The script sets the event counter dt_<code>_<faction> to 1 on
//   learning and on every load, so recruit lines in export_descr_buildings.txt can ask for
//   "and event_counter dt_<code>_<faction> 1". Install the script before such lines.
//
// NEEDS
//   ::dlvaTechVolatile, ::dlvaUI, ::persistent.dlvaTech
//
//
// Technology - faction-by-faction spread of military and civil techniques,
// 1180-1550
// The tables below were generated from a hand-edited table; here you edit them directly.
//
// Each round every faction rolls for each tech of its sphere that has reached
// its earliest year: a base chance, more when it holds land in the tech's
// homeland, borders a faction that has it, is at war with one, or holds ports,
// and only when it has the building the tech needs. A faction that learns a
// tech may field its units (unit ownership, granted per faction) and loses the
// units the tech retires. Event counters are world-wide, so they are not used
// for this; gunpowder_discovered is still set once, when the first faction
// learns gunpowder, so the gunsmith buildings open.
//
// Also, each behind a switch in CFG:
//   ocean     fleets without oceanic navigation lose crew on the open Atlantic
//             (Norse route exempt above GEO.norseY);
//   contact   Old World stacks west of GEO.contactX mark nearby American peoples
//             as contacted; contact starts their adaptation clock;
//   epidemic  contact brings a virgin-soil epidemic that spreads to
//             neighbouring American regions and burns out after CFG.epiTurns;
//   colonial  AI sea powers with oceanic navigation aim naval invasions at
//             American landing regions.
//
// Screen: "Technology" button under "Victories", or sq ::dlva_tech_toggle().
// Console: sq ::dlva_tech_probe()   API check, logged;
//          sq ::dlva_tech_grant("castile", "tech_oceanic_navigation")
//          sq ::dlva_tech_force_turn()
// Log lines start with "[TECH]". Save state: ::persistent.dlvaTech.
// ============================================================================

// Turn counts in this file are written for 4 turns a year; T4(n) gives the same span of years at
// your campaign's own rate (from the descr_strat timescale; 2 when it cannot be read).
local function dlvaTpy() {
    try { local t = ::Campaign.current().timescale; if (t > 0) { local n = (1.0 / t + 0.5).tointeger(); if (n >= 1 && n <= 12) return n } } catch (e) {}
    return 2
}
local DLVA_TPY = dlvaTpy()
local function T4(n) { local v = (n * DLVA_TPY + 2) / 4; return v < 1 ? 1 : v }
local P = "[TECH] "
// random numbers: Quirrel keeps rand in the "math" module; fall back to ::rand, then a small LCG
local RNG = { f = null, s = 1180 }
try { RNG.f = require("math").rand } catch (e) {}
local function dlvaRnd() {
    if (RNG.f != null) { try { return RNG.f() } catch (e) { RNG.f = null } }
    try { return ::rand() } catch (e) {}
    RNG.s = (RNG.s * 1103515245 + 12345) & 0x7fffffff
    return RNG.s >> 8
}
local function log(m) { try { println(P + m) } catch (e) {} }
local function S(v) { try { return v == null ? "" : v.tostring() } catch (e) { return "" } }
local ui = { canvas = 0, open = false, font = null, title = null, toast = null, toastFrames = 0, pending = null, scroll = 0 }

// ---------------------------------------------------------------- settings
local CFG = {
    startYear = 1180, turnsPerYear = DLVA_TPY,
    ocean = true, oceanLoss = 0.5, norseLoss = 0.1,
    contact = true, contactRadius = 60,          // tiles
    epidemic = true, epiTurns = T4(12), epiSpread = 0.3, epiGarrisonLoss = 0.25,
    colonial = true, colonialCooldown = T4(20), colonialMoney = 8000,
    colonialFactions = ["castile", "portugal", "aragon", "leon", "navarre", "england", "france", "venice", "genoa", "almohads", "ottomans", "rum", "sicily"],
    eventPicture = "points",
}

// ---------------------------------------------------------------- data
local GEO = { contactX = 1400, norseY = 1488, reformY = 1195 }
local PACE = { origin = 0.01, spread = 0.25 }
local TECHS = [
    { id = "tech_vertical_windmills", name = "Post and Vertical Windmills", year = 1185, spheres = ["europe"], origins = [], baseP = 0.006, neigh = 0.02, war = 0.0, port = 0.0, gates = [], contact = 0, unlocks = [], retires = [], desc = "Geared post windmills harness the wind on flatlands without fast rivers, and grain yields rise." },
    { id = "tech_counterweight_siege", name = "Counterweight Trebuchet", year = 1190, spheres = ["europe", "mena"], origins = ["levant", "balkans", "anatolia", "italy"], baseP = 0.005, neigh = 0.025, war = 0.03, port = 0.0, gates = [["siege", 0], ["castle_siege", 0]], contact = 0, unlocks = ["NE Trebuchet", "EE Trebuchet", "GR Trebuchet", "ME Trebuchet", "AS Trebuchet"], retires = ["NE Mangonel", "EE Mangonel", "GR Mangonel", "ME Mangonel"], desc = "Heavy counterweight arms hurl great stones against the highest curtain walls." },
    // Add your own rows in the same shape.
]
local SPHERE_OF = {
    abbasids = "mena",
    abenaki_communities = "woodland",
    // Add your own rows in the same shape.
}
local CONTACT_ACCESS = { africa_west = ["mena", "europe"], africa_east = ["mena"], africa_central = ["mena", "europe"] }
local MACRO_OF = {
    ["Abunis_Province"] = "steppe",
    ["Acre_Province"] = "levant",
    // Add your own rows in the same shape.
}
local ADJ = {
    ["Abaco_Lu_province"] = ["Florida_Cuba_Lu_province", "Potano_Lu_province"],
    ["Abalessa_Province"] = ["Byntha_Province", "Geva_Province", "Ghadames_Province", "Gira_Province", "Sabae_Africa_Province", "Thabudis_Province", "Uddita_Province", "Vellegia_Province"],
    // Add your own rows in the same shape.
}
local COAST = { ["Abaco_Lu_province"] = true, ["Acoma_Bikeyand_province"] = true, /* TEMPLATE-DATA: 653 more removed */ }
local AMERICAS = { ["Abaco_Lu_province"] = true, ["Acoma_Bikeyand_province"] = true, /* TEMPLATE-DATA: 312 more removed */ }
::dlvaIsAmericas <- function(regionName) { return regionName in AMERICAS }   // inventions_charters_envoys reads this
local RTILE = {
    ["Abaco_Lu_province"] = [1218, 612],
    ["Abalessa_Province"] = [2521, 626],
    // Add your own rows in the same shape.
}
local LANDING = ["Naucalpan_Milli_province", "Teotlal_Milli_province", "Pinar_Lu_province", "DLVA8_Sao_Francisco_Northern_Reach_Region", "Mayaimi_Lu_province", "Quirigua_Ha_province"]
local OCEAN = {
    [312] = [1677, 2214],
    [313] = [1674, 2214],
    // Add your own rows in the same shape.
}

// ---------------------------------------------------------------- state
local function store() {
    try {
        if (!("dlvaTech" in ::persistent)) ::persistent.dlvaTech <- {}
        local s = ::persistent.dlvaTech
        foreach (k in ["has", "contact", "epi", "first", "cool"]) if (!(k in s)) s[k] <- {}
        if (!("news" in s)) s.news <- []
        if (!("lastTurn" in s)) s.lastTurn <- -1
        return s
    } catch (e) { log("persistent unavailable: " + e) }
    if (!("dlvaTechVolatile" in getroottable())) ::dlvaTechVolatile <- { has = {}, contact = {}, epi = {}, first = {}, cool = {}, news = [], lastTurn = -1 }
    return ::dlvaTechVolatile
}
local function news(text) {
    local s = store()
    s.news.insert(0, text)
    while (s.news.len() > 60) s.news.pop()
    log(text)
}
local TECH = {}
foreach (t in TECHS) TECH[t.id] <- t

// ---------------------------------------------------------------- game access
local function turnNo() {
    try { return ::game.turnNumber() } catch (e) {}
    try { return ::Campaign.current().turnNumber } catch (e) {}
    return 0
}
local function yearNow() { return CFG.startYear + turnNo() / CFG.turnsPerYear }
local function factions() {
    local out = []
    try {
        local n = ::game.factionCount()
        for (local i = 0; i < n; i++) { local f = ::game.faction(i); if (f != null) out.append(f) }
    } catch (e) {}
    return out
}
local function fname(f) { try { return f.name } catch (e) { return null } }
local function fid(f) {
    try { return f.factionID } catch (e) {}
    try { return f.factionId } catch (e) {}
    try { return f.id } catch (e) {}
    return null
}
local function alive(f) {
    if (f == null) return false
    try { if (f.isDead) return false } catch (e) {}
    try { return f.settlementCount > 0 } catch (e) {}
    return true
}
local function isPlayer(f) { try { return f.isPlayerControlled == 1 || f.isPlayerControlled == true } catch (e) { return false } }
local function playerFaction() {
    try { local f = ::game.localFaction(); if (f != null) return f } catch (e) {}
    foreach (f in factions()) if (isPlayer(f)) return f
    return null
}
local function displayName(f) {
    local n = fname(f)
    try { local t = ::game.stratText(n.toupper()); if (t != null && t != "") return t } catch (e) {}
    return n
}
local function sphereOf(fn) { return (fn in SPHERE_OF) ? SPHERE_OF[fn] : null }
local function hasTech(fn, tid) { local h = store().has; return (fn in h) && (tid in h[fn]) }

// region scan: owner per region, region handle per name, settlements per faction
local MAP = { owner = {}, handle = {}, byFaction = {}, setts = {} }
local function scanMap() {
    local owner = {}, handle = {}, byF = {}, setts = {}
    try {
        local n = ::stratMap.regionCount()
        for (local i = 0; i < n; i++) {
            local r = ::stratMap.region(i)
            if (r == null) continue
            local nm = null; try { nm = r.name } catch (e) {}
            if (nm == null) continue
            handle[nm] <- r
            local s = null; try { s = r.settlement } catch (e) {}
            if (s == null) try { s = r.settlementAt(0) } catch (e) {}
            local o = null; if (s != null) try { o = fname(s.owner) } catch (e) {}
            owner[nm] <- o
            if (o != null) {
                if (!(o in byF)) { byF[o] <- []; setts[o] <- [] }
                byF[o].append(nm); if (s != null) setts[o].append(s)
            }
        }
    } catch (e) { log("region scan failed: " + e) }
    MAP.owner = owner; MAP.handle = handle; MAP.byFaction = byF; MAP.setts = setts
}
local function regionsOf(fn) { return (fn in MAP.byFaction) ? MAP.byFaction[fn] : [] }
local function neighbours(fn) {
    local out = {}
    foreach (r in regionsOf(fn)) if (r in ADJ) foreach (q in ADJ[r]) {
        local o = (q in MAP.owner) ? MAP.owner[q] : null
        if (o != null && o != fn && o != "slave") out[o] <- true
    }
    return out
}
local function hasPort(fn) { foreach (r in regionsOf(fn)) if (r in COAST) return true; return false }
local function holdsOrigin(fn, t) {
    if (t.origins.len() == 0) return false
    foreach (r in regionsOf(fn)) if ((r in MACRO_OF) && t.origins.indexof(MACRO_OF[r]) != null) return true
    return false
}

// ---------------------------------------------------------------- probed APIs (logged once; a missing one switches its feature off)
local API = { probed = false, units = null, unitBy = null, own = null, ownFail = 0, war = null, gate = null, counter = null }
local FIDX = { map = {} }   // faction name -> faction object, per scan
local function unitRegistry() {
    foreach (path in [@() ::units, @() ::game.registries.units, @() ::game.registries.unitTypes, @() ::registries.units, @() ::registries.unitTypes, @() ::UnitType, @() ::game.unitTypes]) {
        try { local r = path(); if (r != null) return r } catch (e) {}
    }
    return null
}
local function findUnit(name) {
    local reg = API.units
    if (reg == null) return null
    if (API.unitBy != null) { try { return API.unitBy(reg, name) } catch (e) { return null } }
    foreach (k, fnc in {
        byName = @(r, n) r.byName(n), find = @(r, n) r.find(n), get = @(r, n) r.get(n), named = @(r, n) r.named(n),
        lookup = @(r, n) r.lookup(n), at = @(r, n) r.at(r.indexOf(n)), byIndex = @(r, n) r.byIndex(r.indexOf(n)) }) {
        try { local u = fnc(reg, name); if (u != null) { API.unitBy = fnc; log("unit lookup: " + k); return u } } catch (e) {}
    }
    return null
}
local function ownsUnit(u, f) {
    foreach (fnc in [@(u, f) u.hasOwnership(fid(f)), @(u, f) u.hasOwnership(f), @(u, f) u.hasOwnership(fname(f))]) {
        try { local v = fnc(u, f); if (v != null) return v == true || v == 1 } catch (e) {}
    }
    return null
}
local function setOwn(u, f, on) {
    // the documented call takes the faction id; a call only counts once hasOwnership reads the change back
    local ways = [["byId", @(u, f, on) u.setOwnership(fid(f), on)], ["byFaction", @(u, f, on) u.setOwnership(f, on)], ["byName", @(u, f, on) u.setOwnership(fname(f), on)]]
    foreach (way in ways) {
        if (API.own != null && API.own != way[0]) continue
        try { way[1](u, f, on) } catch (e) { continue }
        if (ownsUnit(u, f) == on) {
            if (API.own == null) { API.own = way[0]; log("unit ownership: setOwnership " + way[0] + ", read back ok") }
            return true
        }
    }
    API.ownFail++
    return false
}
local function atWar(a, b) {
    if (API.war == false) return false
    local fb = (b in FIDX.map) ? FIDX.map[b] : null
    local fa = (a in FIDX.map) ? FIDX.map[a] : null
    if (fa == null || fb == null) return false
    foreach (k, fnc in {
        aiFaction = @(x, y) x.aiFaction.atWar(fid(y)), aiFactionObj = @(x, y) x.aiFaction.atWar(y),
        isAtWar = @(x, y) x.isAtWar(y), atWarWith = @(x, y) x.atWarWith(y), campaign = @(x, y) ::Campaign.current().atWar(x, y) }) {
        if (API.war != null && API.war != k) continue
        try { local v = fnc(fa, fb); if (v != null) { if (API.war == null) { API.war = k; log("war test: " + k) } return v == true || v == 1 } } catch (e) {}
    }
    if (API.war == null) { API.war = false; log("war test unavailable: war bonus off") }
    return false
}
local function hasGate(fn, t) {
    if (t.gates.len() == 0 || API.gate == false) return true
    local setts = (fn in MAP.setts) ? MAP.setts[fn] : []
    foreach (s in setts) foreach (g in t.gates) {
        foreach (k, fnc in {
            ofChain = function(s, c, lv) { local b = s.buildingOfChain(c); if (b == null) return false; local l = 0; try { l = b.level } catch (e) { try { l = b.levelIndex } catch (e2) {} } return l >= lv },
            hasLevel = function(s, c, lv) { return s.hasBuildingLevel(c, lv) } }) {
            if (API.gate != null && API.gate != k) continue
            try { local v = fnc(s, g[0], g[1]); if (API.gate == null) { API.gate = k; log("building gate: " + k) } if (v) return true } catch (e) {}
        }
    }
    if (API.gate == null && setts.len() > 0) { API.gate = false; log("building gate test unavailable: gates off") ; return true }
    return false
}
local function setCounter(name, v) {
    foreach (fnc in [@() ::game.setEventCounter(name, v), @() ::game.runScriptCommand("set_event_counter", name + " " + v)]) {
        try { if (fnc() != false) return true } catch (e) {}
    }
    log("could not set counter " + name)
    return false
}

// ---------------------------------------------------------------- unit ownership
// original owners are read from the unit records once per session (records are rebuilt from the files on load)
local OWN = { orig = {}, applied = false }
local MANAGED = {}
foreach (t in TECHS) { foreach (u in t.unlocks) { if (!(u in MANAGED)) MANAGED[u] <- { by = [], ret = [] }; MANAGED[u].by.append(t.id) }
                       foreach (u in t.retires) { if (!(u in MANAGED)) MANAGED[u] <- { by = [], ret = [] }; MANAGED[u].ret.append(t.id) } }
local function wants(fn, u) {
    local m = MANAGED[u]
    // a tech outside this faction's sphere can never be learned, so it must not lock the unit
    local reach = false, sph = sphereOf(fn)
    if (sph != null) foreach (tid in m.by) if (TECH[tid].spheres.indexof(sph) != null) reach = true
    if (reach) { local ok = false; foreach (tid in m.by) if (hasTech(fn, tid)) ok = true; if (!ok) return false }
    foreach (tid in m.ret) if (hasTech(fn, tid)) return false
    return true
}
// the units of a list that the files give this realm, under their shown names
local function listFor(fn, units) {
    local o = ""
    foreach (u in units) {
        if ((u in OWN.orig) ? !(fn in OWN.orig[u]) : (u.indexof("DLVA ") == 0)) continue
        local nm = u, rec = findUnit(u)
        if (rec != null) try { if (rec.displayName != null && rec.displayName != "") nm = rec.displayName } catch (e) {}
        o += (o == "" ? "" : ", ") + nm
    }
    return o
}
local function applyOwnership(onlyFaction = null) {
    if (API.units == null) return
    local fs = factions(), changed = 0
    foreach (u, m in MANAGED) {
        local rec = findUnit(u)
        if (rec == null) continue
        if (!(u in OWN.orig)) {
            local o = {}
            foreach (f in fs) { local v = ownsUnit(rec, f); if (v) o[fname(f)] <- true }
            OWN.orig[u] <- o
        }
        foreach (f in fs) {
            local fn = fname(f)
            if (fn == null || fn == "slave" || !(fn in OWN.orig[u])) continue      // never hand a unit to a faction the files never gave it
            if (onlyFaction != null && fn != onlyFaction) continue
            local want = wants(fn, u)
            local now = ownsUnit(rec, f)
            if (now != want) { if (setOwn(rec, f, want)) changed++ }
        }
    }
    if (API.ownFail > 0) { log("ownership changes that did NOT take: " + API.ownFail); API.ownFail = 0 }
    if (changed > 0) log("ownership changes: " + changed + (onlyFaction != null ? (" for " + onlyFaction) : ""))
}

// ---------------------------------------------------------------- tech counters for the building file
// export_descr_buildings.txt gates recruit lines on dt_<code>_<faction> = 1 (one counter per realm and technique).
// A technique without a code here opens no units. Set on learning and again on every load.
local CODE = {
    // One short codefor each technique that opens or retires units
    tech_counterweight_siege = "trebuchet"
}
local function techCounter(fn, tid) {
    if (!(tid in CODE)) return true
    local name = "dt_" + CODE[tid] + "_" + fn
    try { if (::game.eventCounter(name) == 1) return true } catch (e) {}
    if (!setCounter(name, 1)) return false
    try { return ::game.eventCounter(name) == 1 } catch (e) { return false }
}
local function techCounters() {
    local held = 0, bad = 0
    foreach (fn, list in store().has) foreach (tid, _ in list) if (tid in CODE) { held++; if (!techCounter(fn, tid)) bad++ }
    log("tech counters: " + held + " held, " + bad + " not readable")
}
// Do long counter names survive? Sets the longest one for a moment and looks for a cut-off twin.
local function testCounterNames() {
    local a = "dt_example_a_faction_with_a_very_long_name", twin = "dt_example_a_faction_with_a_very_long_namz", was = 0
    try { local v = ::game.eventCounter(a); was = v == null ? 0 : v } catch (e) {}
    setCounter(a, 1)
    local got = null, other = null
    try { got = ::game.eventCounter(a); other = ::game.eventCounter(twin) } catch (e) { log("counter name test: " + e) }
    setCounter(a, was)
    local back = null; try { back = ::game.eventCounter(a) } catch (e) {}
    local ok = got == 1 && (other == null || other == 0) && (back == null ? 0 : back) == was
    log("counter name test, 42 characters: " + (ok ? "ok" : "FAILED") + " (set " + S(got) + ", twin " + S(other) + ", back " + S(back) + ")")
}

// ---------------------------------------------------------------- learning
local POWDER = ["tech_early_gunpowder", "tech_eu_gunpowder_bombards"]
local function counterNow(name) { try { local v = ::game.eventCounter(name); return v == null ? 0 : v } catch (e) { return -1 } }
local function worldCounters() {
    local s = store(), on = false
    foreach (tid in POWDER) if (tid in s.first) on = true
    if (on && counterNow("gunpowder_discovered") == 0) { if (setCounter("gunpowder_discovered", 1)) log("gunpowder_discovered restored") }
    if (("americas_contact_adaptation" in s.first) && counterNow("dlva_americas_contact") == 0) setCounter("dlva_americas_contact", 1)
}
local function learn(f, tid, why) {
    local fn = fname(f), s = store(), t = TECH[tid]
    if (!(fn in s.has)) s.has[fn] <- {}
    if (tid in s.has[fn]) return
    s.has[fn][tid] <- turnNo()
    if (!techCounter(fn, tid)) log("tech counter for " + tid + " of " + fn + " could not be confirmed")
    if (!(tid in s.first)) {
        s.first[tid] <- fn
        news(yearNow() + ": " + displayName(f) + " is the first to master " + t.name + ".")
        if (POWDER.indexof(tid) != null) setCounter("gunpowder_discovered", 1)
        if (tid == "americas_contact_adaptation") setCounter("dlva_americas_contact", 1)   // Native American horse/gun buildings
    }
    applyOwnership(fn)
    local me = playerFaction(), mfn = fname(me)
    local content = t.unlocks.len() + t.retires.len() > 0
    if (fn == mfn) {
        local body = t.desc
        local opened = listFor(fn, t.unlocks), closed = listFor(fn, t.retires)
        if (opened != "") body += "\n\nNow available: " + opened + "."
        if (closed != "") body += "\nNo longer raised: " + closed + "."
        if (!content) body += "\n\n(The buildings and units of this technique are still being made.)"
        try { if ("showHistoricEvent" in ::game) ::game.showHistoricEvent(CFG.eventPicture, t.name, body) } catch (e) { log("popup failed: " + e) }
        try { ::dlvaUI.kit.toast("New technique: " + t.name, 600) } catch (e) {}
    } else if (mfn != null && (fn in neighbours(mfn))) {
        news(yearNow() + ": our neighbour " + displayName(f) + " has learned " + t.name + " (" + why + ").")
    }
}
local function eligible(fn, t) {
    local sp = sphereOf(fn)
    if (sp == null) return null
    if (t.spheres.indexof(sp) != null) return "full"
    if ((sp in CONTACT_ACCESS)) foreach (x in CONTACT_ACCESS[sp]) if (t.spheres.indexof(x) != null) return "contact"
    return null
}
local function chance(fn, t, explain = null) {
    local e = eligible(fn, t)
    if (e == null || yearNow() < t.year) return 0.0
    if (t.contact > 0) {
        local c = store().contact
        if (!(fn in c) || turnNo() - c[fn] < T4(t.contact)) return 0.0
    }
    if (!hasGate(fn, t)) return 0.0
    local p = e == "full" ? t.baseP : 0.0
    if (holdsOrigin(fn, t) && p < PACE.origin) p = PACE.origin
    local nb = neighbours(fn), nHas = false, wHas = false
    foreach (o, _ in nb) if (hasTech(o, t.id)) { nHas = true; if (t.war > 0 && atWar(fn, o)) wHas = true }
    if (nHas) p += PACE.spread * t.neigh
    if (wHas) p += PACE.spread * t.war
    if (t.port > 0 && hasPort(fn)) p += PACE.spread * t.port
    return p * 4.0 / CFG.turnsPerYear     // chances were set per quarter year; keep the pace per year
}
local function roll(p) { if (p <= 0) return false; return (dlvaRnd() % 10000) < (p * 10000).tointeger() }   // RAND_MAX may be 32767

// ---------------------------------------------------------------- contact, epidemic, ocean, colonial
local function stacksOf(f) {
    local out = []
    try { for (local i = 0; i < f.armyCount; i++) { local a = f.army(i); if (a != null) out.append(a) } } catch (e) {}
    return out
}
local function stackXY(a) {
    foreach (fnc in [@(a) [a.x, a.y], @(a) [a.character.x, a.character.y], @(a) [a.general.x, a.general.y], @(a) [a.leader.x, a.leader.y]]) {
        try { local p = fnc(a); if (p[0] != null) return p } catch (e) {}
    }
    return null
}
local function isFleet(a) {
    try { return a.isNavy == true || a.isNavy == 1 } catch (e) {}
    try { return a.isFleet == true } catch (e) {}
    try { return a.isAdmiral == true } catch (e) {}
    return false
}
local function onOcean(x, y) {
    if (!(y in OCEAN)) return false
    local r = OCEAN[y]
    for (local i = 0; i + 1 < r.len(); i += 2) if (x >= r[i] && x < r[i + 1]) return true
    return false
}
local function thin(a, frac) {
    local n = 0
    try { n = a.unitCount } catch (e) { try { n = a.numOfUnits } catch (e2) {} }
    for (local i = 0; i < n; i++) {
        try {
            local u = a.unit(i)
            local c = u.soldiers                      // Unit.soldiers (soldierCountStratMap does not exist)
            local k = (c * (1.0 - frac)).tointeger(); if (k < 1) k = 1
            u.soldiers = k
        } catch (e) {}
    }
}
local function indigenous(fn) { local s = sphereOf(fn); return s == "woodland" || s == "meso" || s == "andes" }
local function outbreak(region) {
    local s = store()
    if (region in s.epi) return
    s.epi[region] <- CFG.epiTurns
    local h = (region in MAP.handle) ? MAP.handle[region] : null
    local sett = null; if (h != null) try { sett = h.settlement } catch (e) {}
    if (sett != null) {
        try { local g = sett.army; if (g != null) thin(g, CFG.epiGarrisonLoss) } catch (e) {}   // fix: Settlement.army (no .garrison)
        try { sett.plagued = true } catch (e) {}      // fix: Settlement.plagued; there is no plagueDuration (the epi counter times it)
    }
    try { if (h != null) h.setHiddenResource("virgin_soil", true) } catch (e) {}
    local o = (region in MAP.owner) ? MAP.owner[region] : null
    news(yearNow() + ": a strange sickness strikes " + region + (o != null ? (" (" + o + ")") : "") + ".")
}
local function contactCheck(f) {
    if (!CFG.contact) return
    local fn = fname(f)
    if (indigenous(fn) || fn == "slave") return
    foreach (a in stacksOf(f)) {
        local p = stackXY(a)
        if (p == null || p[0] >= GEO.contactX) continue
        foreach (r, xy in RTILE) {
            if (!(r in AMERICAS)) continue
            local dx = xy[0] - p[0], dy = xy[1] - p[1]
            if (dx * dx + dy * dy > CFG.contactRadius * CFG.contactRadius) continue
            local o = (r in MAP.owner) ? MAP.owner[r] : null
            if (o == null || !indigenous(o)) continue
            local c = store().contact
            if (!(o in c)) { c[o] <- turnNo(); news(yearNow() + ": strangers from the sea reach the lands of " + o + ".") }
            if (CFG.epidemic) outbreak(r)
        }
    }
}
local function epidemicStep() {
    if (!CFG.epidemic) return
    local s = store(), next = []
    foreach (r, left in s.epi) {
        if (left <= 0) continue
        s.epi[r] = left - 1
        if (left - 1 == 0) { try { MAP.handle[r].setHiddenResource("virgin_soil", false) } catch (e) {} continue }
        if (r in ADJ) foreach (q in ADJ[r]) {
            local o = (q in MAP.owner) ? MAP.owner[q] : null
            if (o != null && indigenous(o) && !(q in s.epi) && roll(CFG.epiSpread)) next.append(q)
        }
    }
    foreach (q in next) outbreak(q)
}
local function oceanCheck(f) {
    if (!CFG.ocean) return
    local fn = fname(f)
    if (hasTech(fn, "tech_oceanic_navigation")) return
    local norse = sphereOf(fn) == "europe"
    foreach (a in stacksOf(f)) {
        if (!isFleet(a)) continue
        local p = stackXY(a)
        if (p == null || !onOcean(p[0], p[1])) continue
        local loss = (norse && p[1] >= GEO.norseY) ? CFG.norseLoss : CFG.oceanLoss
        thin(a, loss)
        if (isPlayer(f)) { try { ::dlvaUI.kit.toast("Open-ocean storms batter our fleet: our hulls are not built for the deep sea.", 600) } catch (e) {} }
    }
}
local function colonialStep(f) {
    if (!CFG.colonial || isPlayer(f)) return
    local fn = fname(f)
    if (CFG.colonialFactions.indexof(fn) == null || !hasTech(fn, "tech_oceanic_navigation")) return
    local s = store()
    local cd = (fn in s.cool) ? s.cool[fn] : 0
    if (cd > 0) { s.cool[fn] = cd - 1; return }
    local money = 0; try { money = f.money } catch (e) {}
    if (money < CFG.colonialMoney) return
    local pick = null
    foreach (r in regionsOf(fn)) if (r in AMERICAS) pick = r          // reinforce a colony first
    if (pick == null) foreach (r in LANDING) { local o = (r in MAP.owner) ? MAP.owner[r] : null; if (o == null || indigenous(o) || o == "slave") { pick = r; break } }
    if (pick == null) return
    local rid = null
    try { rid = MAP.handle[pick].regionID } catch (e) { try { rid = MAP.handle[pick].index } catch (e2) {} }
    if (rid == null) return
    // Faction.ai.ltgd.navalTargetRegionId (aiFaction.LTGD.navalTargetRegionID does not exist,
    // so every attempt failed and switched colonial expeditions off for the session)
    try { f.ai.ltgd.navalTargetRegionId = rid; s.cool[fn] <- CFG.colonialCooldown; log(fn + " aims a naval expedition at " + pick) } catch (e) { log("colonial target failed: " + e); CFG.colonial = false }
}

// ---------------------------------------------------------------- turn
local function worldStep() {
    local s = store(), t = turnNo()
    if (s.lastTurn == t) return
    s.lastTurn = t
    scanMap()
    local fs = factions(), idx = {}
    foreach (f in fs) { local fn = fname(f); if (fn != null) idx[fn] <- f }
    FIDX.map = idx
    foreach (f in fs) {
        if (!alive(f)) continue
        local fn = fname(f)
        if (fn == null || fn == "slave" || sphereOf(fn) == null) continue
        foreach (te in TECHS) {
            if (hasTech(fn, te.id)) continue
            try { if (roll(chance(fn, te))) learn(f, te.id, "spread") } catch (e) { log("roll " + fn + " " + te.id + ": " + e) }
        }
    }
    epidemicStep()
}
local function factionStep(f) {
    if (f == null || !alive(f)) return
    try { contactCheck(f) } catch (e) { log("contact: " + e) }
    try { oceanCheck(f) } catch (e) { log("ocean: " + e) }
    try { colonialStep(f) } catch (e) { log("colonial: " + e) }
}
local function probe() {
    API.units = unitRegistry()
    log("unit registry: " + (API.units == null ? "NOT FOUND - unit gating off" : "found"))
    if (API.units != null) {
        local u = findUnit("NE Trebuchet")
        log("unit lookup NE Trebuchet: " + (u == null ? "FAILED - unit gating off" : "ok"))
        if (u == null) API.units = null
        else { local me = playerFaction(); log("hasOwnership(player): " + S(me == null ? null : ownsUnit(u, me))) }
    }
    API.probed = true
}
local function onLoad() {
    try {
        if (!API.probed) probe()
        scanMap()
        applyOwnership()
        worldCounters()
        testCounterNames()
        techCounters()
        log("loaded: " + TECHS.len() + " techs; " + store().has.len() + " factions with techs")
    } catch (e) { log("load: " + e) }
}
::events.on("campaignMapLoaded", @(...) onLoad())
::events.on("FactionTurnStart", function(e) {
    local f = null; try { f = e.faction } catch (x) {}
    if (!API.probed) onLoad()
    try { if (f == null || isPlayer(f)) { worldStep(); worldCounters() } } catch (x) { log("world: " + x) }
    factionStep(f)
})
function dlva_tech_probe() { API.probed = false; API.unitBy = null; API.own = null; API.war = null; API.gate = null; probe(); return "see [TECH] lines in the log" }
function dlva_tech_force_turn() { store().lastTurn = -1; worldStep(); return "ok" }
function dlva_tech_grant(fn, tid) {
    scanMap()
    foreach (f in factions()) if (fname(f) == fn) { learn(f, tid, "console"); return "granted" }
    return "no such faction"
}

// ---------------------------------------------------------------- screen (Religious War kit, ::dlvaUI.kit)
if (!("tab" in ui)) ui.tab <- 0
local function K() { return ::dlvaUI.kit }
local function act(fn) { try { K().pending.append(fn) } catch (e) { try { fn() } catch (x) { log("action failed: " + x) } } }
local ERAS = [ { name = "High Middle Ages", to = 1250 }, { name = "Late Middle Ages", to = 1400 }, { name = "Age of Discovery", to = 9999 } ]
if (!("era" in ui)) ui.era <- 0
if (!("selected" in ui)) ui.selected <- {}
local function rows(me) {
    local fn = fname(me), out = [], y = yearNow()
    foreach (t in TECHS) {
        local e = eligible(fn, t)
        if (e == null) continue
        local has = hasTech(fn, t.id), val = "", p = 0.0, state = 0
        if (has) { val = "Learned " + (CFG.startYear + store().has[fn][t.id] / CFG.turnsPerYear); state = 0 }
        else if (y < t.year) { val = "Not before " + t.year; state = 2 }
        else {
            p = chance(fn, t); state = 1
            val = p <= 0 ? "Needs " + (t.contact > 0 ? "contact" : (t.gates.len() > 0 ? "a " + t.gates[0][0] + " building" : "a neighbour who knows it"))
                         : (((p * 1000 + 0.5).tointeger() / 10.0).tostring() + "% a turn")
        }
        local first = (t.id in store().first) ? store().first[t.id] : null
        local tip = t.name + " (" + t.year + "). " + t.desc
        local opened = listFor(fn, t.unlocks), closed = listFor(fn, t.retires)
        if (opened != "") tip += " Brings: " + opened + "."
        if (closed != "") tip += " Retires: " + closed + "."
        if (t.unlocks.len() + t.retires.len() == 0) tip += " (Its buildings and units are still being made.)"
        if (first != null) tip += " First learned by " + first + "."
        if (e != "full") tip += " Your sphere learns this only from neighbours."
        out.append({ id = t.id, has = has, state = state, name = t.name, value = val, p = p, year = t.year, detail = tip })
    }
    out.sort(function(a, b) { return a.year <=> b.year })
    return out
}
local function drawTechniques(a, me) {
    local k = K(), all = rows(me), tabs = []
    local list = [], heading = "", from = 0
    foreach (ei, era in ERAS) {
        tabs.append(era.name)
        if (ei == ui.era) {
            local learned = 0
            foreach (r in all) {
                if (r.year < from || r.year >= era.to) continue
                list.append(r)
                if (r.has) learned++
            }
            local years = from == 0 ? "Before " + era.to : (ei == ERAS.len() - 1 ? "From " + from : from + "-" + (era.to - 1))
            heading = years + "   |   " + learned + " of " + list.len() + " learned"
        }
        from = era.to
    }
    local got = k.tabRow(tabs, a.x, a.y, ui.era, (a.w - 16) / 3, 32)
    if (got >= 0 && got != ui.era) act(function() { ui.era = got })
    k.label(heading, a.x, a.y + 42, a.w, 24, 15, k.C.muted, -1)

    local top = a.y + 76, h = a.h - 76, w = (a.w * 0.56).tointeger(), rowH = 66
    if (list.len() == 0) {
        k.label("No techniques for your sphere in this era.", a.x, top, a.w, 32, 16, k.C.muted, -1)
        return
    }
    local first = k.scrolled("tech_era" + ui.era, a.x, top, w, h, list.len(), rowH)
    local chosen = null
    foreach (r in list)
        if (ui.era in ui.selected && r.id == ui.selected[ui.era]) { chosen = r; break }
    if (chosen == null) chosen = list[first]

    for (local i = first; i < list.len() && (i - first + 1) * rowH <= h; i++) {
        local r = list[i], y = top + (i - first) * rowH, rw = w - 34
        local hit = ::dlvaUI.hitRect(a.x, y, rw, rowH - 6, null, r.id)
        if (hit.clicked) { local id = r.id, era = ui.era; act(function() { ui.selected[era] <- id }) }
        k.card(a.x, y, rw, rowH - 6, r.id == chosen.id || hit.hovered)
        local col = r.has ? k.C.good : (r.state == 2 ? k.C.dim : (r.p <= 0 ? k.C.warn : k.C.muted))
        k.label(r.name, a.x + 14, y + 4, rw - 100, 27, 17, k.C.body, -1, true)
        k.label(r.year, a.x + rw - 80, y + 4, 65, 27, 14, k.C.muted, 1)
        k.label(r.value, a.x + 14, y + 32, rw - 28, 21, 14, col, -1)
    }

    local dx = a.x + w + 14, dw = a.w - w - 14
    k.card(dx, top, dw, h)
    k.image("tab_tech", dx + 16, top + 12, 44, 44)
    k.label(chosen.has ? "Learned" : "Technique", dx + 70, top + 15, dw - 84, 20, 14, chosen.has ? k.C.good : k.C.gold, -1)
    k.label(chosen.value, dx + 70, top + 36, dw - 84, 20, 15, k.C.body, -1)
    k.rule(dx + 16, top + 63, dw - 32)
    k.para(chosen.detail, dx + 18, top + 87, dw - 36, h - 104, 16)
}
local function drawChronicle(a) {
    local k = K(), s = store()
    k.card(a.x, a.y, a.w, a.h)
    k.label("News of the world", a.x, a.y + 8, a.w, 30, 18, k.C.gold, 0, true)
    k.rule(a.x + 200, a.y + 40, a.w - 400)
    k.feed("tech_news", s.news, a.x + 16, a.y + 56, a.w - 32, a.h - 68)
}
local function drawScreen(a) {
    local k = K()
    local me = playerFaction(), fn = fname(me)
    if (me == null) { k.label("No player faction.", a.x, a.y, a.w, 30, 15, k.C.muted, -1); return }
    local got = k.tabRow(["Techniques", "Chronicle"], a.x, a.y, ui.tab, 200, 34,
        ["Browse your sphere's techniques by era. Select one to see what it unlocks.", "Who learned what, and when"])
    if (got >= 0) act(function() { ui.tab = got })
    k.label("The year " + yearNow() + "   Sphere: " + S(sphereOf(fn)), a.x + 420, a.y, a.w - 420, 34, 14, k.C.muted, 1)
    local b = { x = a.x, y = a.y + 50, w = a.w, h = a.h - 50 }
    if (ui.tab == 1) drawChronicle(b)
    else drawTechniques(b, me)
}
try {
    ::dlvaUI.kit.register({ id = "tech", name = "Technology", title = "Technology", subtitle = "Discoveries, requirements, and unlocks", order = 3, icon = "tab_tech",
        tip = "Technology: techniques of your sphere, their chances and what they bring", draw = drawScreen })
} catch (e) { log("panel kit unavailable: " + e) }
function dlva_tech_toggle() { try { return ::dlvaUI.kit.toggle("tech") } catch (e) { return false } }
