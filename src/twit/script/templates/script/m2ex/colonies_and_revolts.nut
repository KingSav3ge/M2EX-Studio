// ============================================================================
// colonies_and_revolts.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Colony / breakaway chain using dormant faction slots (dead_until_resurrected): when a crown holds
// enough of a zone, hand the slot those settlements, make it a client (vassal), raise an army, rename
// it; later revolts turn the slot against its crown and defect local generals.
//
// SETTINGS
//   EVENTS table (zone regions, year, minHeld, chance, slot faction, display name). Slots must exist in
//   descr_sm_factions and descr_strat as dormant factions.
//
// NEEDS
//   ::dlvaBreakVolatile, ::persistent.dlvaBreak
//
// Colonial chain - conquest, colony vassals, then post-colonial revolts
//  The engine cannot create factions, so each new realm is a
// dormant faction slot (descr_strat dead_until_resurrected) that this module
// brings in by handing it the colony's settlements and raising it an army.
// The tables below were generated from a hand-edited table; here you edit them directly.
//
// Once per round (on the player's turn start), for each event not yet fired:
//   when the year has come and one Old World crown (or one of its colonies) holds at
//   least minHeld regions of the zone, roll chance% (100 = certain):
//   colony:      the crown's zone settlements go to the slot, which becomes its
//                client (vassal), named for the crown (British America, New
//                France...); the crown's generals in the zone stay its own.
//   revolt:      every zone settlement held by an Old World crown or colony
//                goes to the slot, which is at war with each former holder; their
//                generals standing in the zone (not leaders or heirs) defect.
//   Either way the new realm gets a general with an army beside its first city,
//   its display name, and a popup for the player if the player is involved.
// Console: sq ::dlva_break_status()   sq ::dlva_break_force("usa")
// Log lines start with "[BREAK]". Save state: ::persistent.dlvaBreak.
// ============================================================================

// Turn counts in this file are written for 4 turns a year; T4(n) gives the same span of years at
// your campaign's own rate (from the descr_strat timescale; 2 when it cannot be read).
local function dlvaTpy() {
    try { local t = ::Campaign.current().timescale; if (t > 0) { local n = (1.0 / t + 0.5).tointeger(); if (n >= 1 && n <= 12) return n } } catch (e) {}
    return 2
}
local DLVA_TPY = dlvaTpy()
local function T4(n) { local v = (n * DLVA_TPY + 2) / 4; return v < 1 ? 1 : v }
local P = "[BREAK] "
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
local CFG = { startYear = 1180, turnsPerYear = DLVA_TPY, eventPicture = "points", generalAge = 35 }

// ---------------------------------------------------------------- data (generated)
local NATIVE = {abenaki_communities = true, ancestral_anishinaabe_communities = true, ancestral_innu_communities = true, ancestral_pawnee_communities = true, ancestral_pueblo_communities = true, ancestral_wichita_communities = true, apachean = true, caddo_communities = true, cahokia = true, cajamarca = true, chichimeca = true, chimor = true, cholula = true, cihuatan = true, cree_communities = true, culhuacan = true, cundiboyacense_communities = true, etowah = true, iroquoian_communities = true, marajoara_chiefdoms = true, mayans = true, mayapan = true, mexica = true, mikmaq_communities = true, miskito = true, mixtec = true, moundville = true, norse_greenland = true, northern_plains_communities = true, ottawa_valley_communities = true, santarem = true, sierra_nevada_communities = true, sinu_san_jorge_chiefdoms = true, taino_chiefdoms = true, tarascans = true, timucua_communities = true, tlaxcalans = true, tututepec = true, upper_mississippi_communities = true, utes = true, wanka = true, zapotecs = true}
local BREAKAWAYS = [
    {
        id = "new_spain",
        faction = "new_spain",
        name = "Viceroyalty of New Spain",
        kind = "colony",
        minYear = 1450,
        minHeld = 4,
        chance = 100,
        aiOnly = false,
        units = ["NE Late Bodyguard", "Conquistadores", "Arquebusiers", "Pike Militia", "Town Militia"],
        general = "Antonio de Mendoza",
        desc = "The conquered lands of Mexico are organised as a colony, ruled in the crown's name.",
        tiles = [[712, 1010, 470, 802], [1009, 1166, 470, 610]],
        regions = ["Aguateca_Witz_province", "Amaxac_Tlalli_province", "Chiapan_Milli_province", "Cuauh_Milli_province", "DLVA8_Assiniboine_Interior_North_District_Region", "DLVA8_Lanai_Region", "El_Meco_Luum_province", "Guaxabana_Wilds_province", "Hohokam_Bikeyand_province", "Holmul_Kax_province", "Huehuetoca_Milli_province", "Humaya_Riverlands_province", "Kohunlich_Peten_province", "Kwakina_Bikeyand_province", "Laguna_Bikeyand_province", "Los_Reyes_Jurhihiiti_province", "Malinaltenanco_Milli_province", "Manitou_Bikeyand_province", "Matlat_Milli_province", "Moncaes_region", "Nantan_Bikeyand_province", "Naranjo_Peten_province", "Ocuillan_Milli_province", "Oraibi_Bikeyand_province", "Pecos_Wilds_Bikeyand_province", "Picuris_Bikeyand_province", "Quirigua_Ha_province", "Region_315_province", "Region_319_province", "Region_349_province", "Region_400_province", "Region_469_province", "Region_472_province", "Region_481_province", "Region_604_province", "Region_640_province", "Region_784_province", "Sahuayo_Cutzani_province", "Santo_Domingo_Bikeyand_province", "Taos_Bikeyand_province", "Teotlal_Milli_province", "Tepecuacuilco_Milli_province", "Tetzco_Milli_province", "Tilantongo_Milli_province", "Tlahuic_Milli_province", "Tononto_Bikeyand_province", "Totonac_Milli_province", "Tshisgaye_Bikeyand_province", "Xaltocan_Milli_province", "Xilotepec_Milli_province", "Xixime_Canyons_province"],
        names = {["castile"] = "Viceroyalty of New Spain", ["leon"] = "Viceroyalty of New Spain", ["aragon"] = "Viceroyalty of New Spain", ["portugal"] = "Portuguese Mexico", ["england"] = "British Mexico", ["france"] = "New France in Mexico", ["*"] = "Colony of Mexico"},
    },
    { id = "peru", faction = "peru", name = "Viceroyalty of Peru", kind = "colony", minYear = 1450, minHeld = 3, chance = 100, aiOnly = false, units = ["NE Late Bodyguard", "Conquistadores", "Arquebusiers", "Pike Militia", "Town Militia"], general = "Francisco Pizarro", desc = "The Andean conquests are organised as a colony, governed from the coast.",
      tiles = [[1222, 1492, -208, 175]],
      regions = ["Chimor_Province", "DLVA8_Huallaga_Basin_Region", "DLVA8_Huallaga_Basin_West_District_Region", "DLVA8_Javari_Basin_Region", "DLVA8_Jurua_Basin_Region", "DLVA8_Jutai_Basin_Region", "DLVA8_Lower_Negro_Region", "DLVA8_Lower_Purus_Region", "DLVA8_Ucayali_Basin_Region", "DLVA8_Upper_Solimoes_Region"],
      names = {["castile"] = "Viceroyalty of Peru", ["leon"] = "Viceroyalty of Peru", ["aragon"] = "Viceroyalty of Peru", ["portugal"] = "Portuguese Peru", ["england"] = "British Peru", ["*"] = "Colony of Peru"} },
    // Add your own rows in the same shape.
]

local function store() {
    try {
        if (!("dlvaBreak" in ::persistent)) ::persistent.dlvaBreak <- {}
        local s = ::persistent.dlvaBreak
        if (!("fired" in s)) s.fired <- {}       // event id -> { master, turn }
        if (!("names" in s)) s.names <- {}       // faction id -> display name
        if (!("lastTurn" in s)) s.lastTurn <- -1
        return s
    } catch (e) { log("persistent unavailable: " + e) }
    if (!("dlvaBreakVolatile" in getroottable())) ::dlvaBreakVolatile <- { fired = {}, names = {}, lastTurn = -1 }
    return ::dlvaBreakVolatile
}
local BYID = {}
foreach (b in BREAKAWAYS) BYID[b.id] <- b
local SLOT = {}
foreach (b in BREAKAWAYS) SLOT[b.faction] <- true

// ---------------------------------------------------------------- game access
local function turnNo() {
    try { return ::game.turnNumber() } catch (e) {}
    try { return ::Campaign.current().turnNumber } catch (e) {}
    return 0
}
local function yearNow() { return CFG.startYear + turnNo() / CFG.turnsPerYear }
local function factions() {
    local out = []
    try { local n = ::game.factionCount(); for (local i = 0; i < n; i++) { local f = ::game.faction(i); if (f != null) out.append(f) } } catch (e) {}
    return out
}
local function fname(f) { try { return f.name } catch (e) { return null } }
local function byName(fn) { foreach (f in factions()) if (fname(f) == fn) return f; return null }
local function isPlayer(f) { try { return f.isPlayerControlled == 1 || f.isPlayerControlled == true } catch (e) { return false } }
local function baseName(fn) {
    try { if ("dlva_form_name" in getroottable()) { local x = ::dlva_form_name(fn); if (x != null) return x } } catch (e) {}
    try { local t = ::game.stratText(fn.toupper()); if (t != null && t != "") return t } catch (e) {}
    return fn
}
local function console(verb, rest) {
    // The console answers with text, never true or false: log it. Callers confirm the result in the game state.
    try { local m = ::game.runConsoleCommand(verb, rest); if (m != null && m != "") log(verb + " " + rest + ": " + m); return true } catch (e) {}
    try { return ::game.runScriptCommand("console_command", verb + " " + rest) != false } catch (e) {}
    return false
}
local function oldWorld(fn) { return fn != null && fn != "slave" && !(fn in NATIVE) }

// region -> owner, settlement handle
local MAP = { owner = {}, sett = {} }
local function scanMap() {
    local owner = {}, sett = {}
    try {
        local n = ::stratMap.regionCount()
        for (local i = 0; i < n; i++) {
            local r = ::stratMap.region(i); if (r == null) continue
            local nm = null; try { nm = r.name } catch (e) {}
            if (nm == null) continue
            local s = null; try { s = r.settlement } catch (e) {}
            if (s == null) try { s = r.settlementAt(0) } catch (e) {}
            local o = null; if (s != null) try { o = fname(s.owner) } catch (e) {}
            owner[nm] <- o; if (s != null) sett[nm] <- s
        }
    } catch (e) { log("region scan failed: " + e) }
    MAP.owner = owner; MAP.sett = sett
}

// ---------------------------------------------------------------- engine actions (each probes its paths, logs the one that works)
local API = { rename = null, give = null, dip = null, spawn = null, chars = null }
local function tryWays(slot, ways, what) {
    foreach (w in ways) {
        if (API[slot] != null && API[slot] != w[0]) continue
        try { w[1](); if (API[slot] == null) { API[slot] = w[0]; log(what + " via " + w[0]) } return true } catch (e) {}
    }
    log(what + " failed on every path")
    return false
}
local function rename(f, text) {
    local fn = fname(f)
    return tryWays("rename", [
        // displayName is the engine's own setter. The script form needs a comma, and both commands report a refusal
        // in their return value instead of throwing, so check it.
        ["displayName", function() { f.displayName = text; if (f.displayName != text) throw "not kept" }],
        ["script rename_faction", function() { if (::game.runScriptCommand("rename_faction", fn + ", \"" + text + "\"") == false) throw "refused" }],
        ["console rename_faction", function() { local m = ::game.runConsoleCommand("rename_faction", fn + " \"" + text + "\""); if (m != null && m.tostring().indexof("rename_faction:") != null) throw m }]], "rename " + fn)
}
local function give(s, f) {
    local sn = null; try { sn = s.name } catch (e) {}
    return tryWays("give", [
        ["changeOwner", function() { s.changeOwner(f, false); if (fname(s.owner) != fname(f)) throw "not handed over" }],
        ["give_settlement", function() { if (sn == null || !console("give_settlement", fname(f) + " " + sn) || fname(s.owner) != fname(f)) throw "not handed over" }]], "transfer " + S(sn))
}
local function stance(a, b, kind) {   // kind: war | client_of | allied | neutral
    local fa = fname(a), fb = fname(b)
    return tryWays("dip", [
        ["setStance", function() {
            local c = ::Campaign.current(), R = ::Enum.DiplomaticRelation
            if (kind == "client_of") {        // a becomes b's vassal
                c.setStance(R.suzerain, b, a)
                if (c.diplomacyWith(a.id, b.id).isProtectorate == true) return
                if (c.diplomacyWith(b.id, a.id).isProtectorate == true) c.setStance(R.peace, b, a)
                c.setStance(R.suzerain, a, b)
                if (c.diplomacyWith(a.id, b.id).isProtectorate != true) throw "no vassal bond"
                return
            }
            local r = kind == "war" ? R.war : (kind == "allied" ? R.alliance : R.peace)
            if (c.setStance(r, a, b) == false) throw "refused"
        }],
        ["console diplomatic_stance", function() { if (!console("diplomatic_stance", fa + " " + fb + " " + kind)) throw "no console" }]], "stance " + fa + " " + kind + " " + fb)
}
local function charsOf(f) {
    local out = []
    foreach (w in [
        ["characters", function() { foreach (c in f.characters) out.append(c) }],
        ["characterCount/character", function() { for (local i = 0; i < f.characterCount; i++) out.append(f.character(i)) }],
        ["numOfCharacters/getCharacter", function() { for (local i = 0; i < f.numOfCharacters; i++) out.append(f.getCharacter(i)) }]]) {
        if (API.chars != null && API.chars != w[0]) continue
        try { out.clear(); w[1](); if (API.chars == null) { API.chars = w[0]; log("character list via " + w[0]) } return out } catch (e) {}
    }
    return []
}
local function inZone(b, x, y) {
    foreach (z in b.tiles) if (x >= z[0] && x <= z[1] && y >= z[2] && y <= z[3]) return true
    return false
}
local function spawnArmy(f, b, x, y) {
    local fn = fname(f)
    local units = ""
    for (local i = 1; i < b.units.len(); i++) units += "unit\t\t" + b.units[i] + "\t\texp 1 armour 0 weapon_lvl 0\n"
    local block = "faction " + fn + "\ncharacter\t" + b.general + ", named character, age " + CFG.generalAge + ", x " + x + ", y " + y + ", family\n" +
                  "unit\t\t" + b.units[0] + "\t\texp 2 armour 0 weapon_lvl 0\n" + units + "end"
    return tryWays("spawn", [
        ["script spawn_army", function() { if (::game.runScriptCommand("spawn_army", "\n" + block) == false) throw "refused" }],
        ["spawnArmy(type,x,y,bodyguard)", function() { if (f.spawnArmy("named character", x, y, b.units[0]) == null) throw "null" }],
        ["spawnArmy(x,y,bodyguard)", function() { if (f.spawnArmy(x, y, b.units[0]) == null) throw "null" }]], "army for " + fn)
}

// ---------------------------------------------------------------- the event
local function holders(b) {
    local cnt = {}
    foreach (r in b.regions) {
        local o = (r in MAP.owner) ? MAP.owner[r] : null
        if (!oldWorld(o) || o == b.faction) continue
        cnt[o] <- ((o in cnt) ? cnt[o] : 0) + 1
    }
    return cnt
}
local function fire(b, why) {
    local cnt = holders(b)
    local master = null, best = 0
    foreach (o, n in cnt) if (n > best) { best = n; master = o }
    if (master == null) return "no colonial holder in the zone"
    local nf = byName(b.faction), mf = byName(master)
    if (nf == null) return "slot " + b.faction + " missing"
    local takeFrom = {}
    if (b.kind == "colony") takeFrom[master] <- true
    else foreach (o, n in cnt) takeFrom[o] <- true
    local first = null, taken = 0
    foreach (r in b.regions) {
        local o = (r in MAP.owner) ? MAP.owner[r] : null
        if (o == null || !(o in takeFrom) || !(r in MAP.sett)) continue
        if (give(MAP.sett[r], nf)) { taken++; if (first == null) first = MAP.sett[r] }
    }
    if (taken == 0) return "no settlement changed hands"
    store().fired[b.id] <- { master = master, turn = turnNo() }
    local title = b.name
    if (b.kind == "colony") title = (master in b.names) ? b.names[master] : (("*" in b.names) ? b.names["*"] : b.name)
    store().names[b.faction] <- title
    rename(nf, title)
    local defected = 0
    if (b.kind == "revolt") {
        foreach (o, _ in takeFrom) {
            local of = byName(o); if (of == null) continue
            stance(nf, of, "war")
            foreach (c in charsOf(of)) {
                try {
                    local rec = c.record
                    if (rec.isLeader() || rec.isHeir()) continue
                    if (!inZone(b, c.x, c.y)) continue
                    if (c.switchFaction(nf, true, true)) defected++
                } catch (e) {}
            }
        }
    } else if (mf != null) stance(nf, mf, "client_of")
    if (first != null) {
        local x = 0, y = 0; try { x = first.tileX; y = first.tileY } catch (e) {}
        local placed = false
        foreach (d in [[1, 0], [0, 1], [-1, 0], [0, -1], [1, 1], [-1, -1], [2, 0], [0, 2]]) if (!placed) placed = spawnArmy(nf, b, x + d[0], y + d[1])
    }
    local line = title + " (" + why + "): " + taken + " settlements from " + baseName(master) + (defected > 0 ? (", " + defected + " generals defect") : "")
    log(line)
    try { if ("dlva_news" in getroottable()) ::dlva_news(line) } catch (e) {}
    local me = null; foreach (f in factions()) if (isPlayer(f)) me = fname(f)
    if (me != null && (me in takeFrom)) {
        local body = b.desc + "\n\n" + taken + " of your settlements now answer to the " + title + "." +
                     (b.kind == "revolt" ? "\n\nThey are at war with you." : "\n\nIt rules them as your vassal.")
        try { if ("showHistoricEvent" in ::game) ::game.showHistoricEvent(CFG.eventPicture, title, body) } catch (e) { log("popup failed: " + e) }
    }
    scanMap()
    return "fired"
}
local function roundStep() {
    local s = store(); local t = turnNo()
    if (s.lastTurn == t) return
    s.lastTurn = t
    scanMap()
    local me = null; foreach (f in factions()) if (isPlayer(f)) me = fname(f)
    foreach (b in BREAKAWAYS) {
        if ((b.id in s.fired) || yearNow() < b.minYear) continue
        local cnt = holders(b), master = null, best = 0
        foreach (o, n in cnt) if (n > best) { best = n; master = o }
        if (master == null || best < b.minHeld) continue
        if (b.aiOnly && master == me) continue
        if ((dlvaRnd() % 100) < b.chance) try { fire(b, "year " + yearNow()) } catch (e) { log("fire " + b.id + ": " + e) }
    }
}
local function onLoad() {
    try { foreach (fn, nm in store().names) { local f = byName(fn); if (f != null) rename(f, nm) } log("loaded: " + BREAKAWAYS.len() + " breakaways, " + store().fired.len() + " fired") } catch (e) { log("load: " + e) }
}
::events.on("campaignMapLoaded", @(...) onLoad())
::events.on("FactionTurnStart", function(e) {
    local f = null; try { f = e.faction } catch (x) {}
    try { if (f == null || isPlayer(f)) roundStep() } catch (x) { log("round: " + x) }
})

function dlva_break_status() {
    scanMap()
    local out = ""
    foreach (b in BREAKAWAYS) {
        local l = b.name + ": "
        if (b.id in store().fired) l += "happened (from " + baseName(store().fired[b.id].master) + ")"
        else {
            local cnt = holders(b), master = null, best = 0
            foreach (o, n in cnt) if (n > best) { best = n; master = o }
            l += "from " + b.minYear + "; " + (master == null ? "no colonial holder" : (baseName(master) + " holds " + best + "/" + b.minHeld))
        }
        log(l); out += l + "\n"
    }
    return out
}
function dlva_break_force(id) { scanMap(); if (!(id in BYID)) return "no such event"; return fire(BYID[id], "console") }

// A plain function is local to this file: put these on the root table for the console and other scripts.
::dlva_break_status <- dlva_break_status
::dlva_break_force <- dlva_break_force
