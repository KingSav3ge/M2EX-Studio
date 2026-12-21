// ============================================================================
// settlement_lordships.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// A lordship ancillary per settlement given to its governor, renamed by culture/faith/size (Count of
// Paris, Emir of Aleppo); ruler and heir titles follow succession; raises ancillary limit.
//
// SETTINGS
//   Title words per culture/faith/size, EDAN records dlva_title_<settlement>, dlva_ruler_<faction>,
//   dlva_heir_<faction>. Pictures: one per title size and people, plus ARMS for places with their own.
//   The your_*.tga names are placeholders: no pictures come with this pack.
//
// NEEDS
//   ::dlvaTitlesVolatile, ::persistent.dlvaTitles
//
// settlement titles - every settlement has a lordship, dlva_title_<settlement>
// in export_descr_ancillaries (Type dlva_title, +1 Loyalty, +1 Law).
//  - Granted to the settlement's governor when no living lord of the owning
//    faction holds it. A lord keeps his title while his faction holds the
//    settlement, even when he rides out; he loses it when the settlement falls.
//  - The title's name follows the culture and faith of the faction in charge and
//    the size of the settlement: Lord / Count / Duke of Paris, Castellan of a
//    castle, Emir of Aleppo, Archon of Nicaea, Knyaz of Novgorod, Bek of Sarai,
//    Tlatoani of Texcoco, Curaca of Chan Chan ... The record is shared, but a
//    settlement's title has one holder at a time, so renaming it is safe. Names
//    are in-memory only and re-applied every load (nothing is written to files).
//  - Ruler and heir titles (dlva_ruler_<faction>, dlva_heir_<faction>, fixed
//    names such as King of England / Infante of Castile) follow the faction
//    leader and heir through every succession.
//  - Raises the ancillaries-per-character limit from 8 to 20 so titles do not
//    crowd out a lord's retinue.
// Console: sq ::dlva_titles_probe()   Log: "[TITLES]".   Save state: ::persistent.dlvaTitles
// ============================================================================

local P = "[TITLES] "
local function log(m) { try { println(P + m) } catch (e) {} }
local LIMIT = 20
local RELIGIONS = ["catholic", "orthodox", "islam", "judaism", "pagan", "heretic", "shia", "oriental",
                   "tengriism", "spirit", "sun", "protestant", "african", "ibadi", "nestorian", "hinduism", "buddhism"]

// [village/town, large town/city, large city/huge city], image
local T = {
    latin      = [["Lord", "Count", "Duke"], ["your_latin_1.tga", "your_latin_2.tga", "your_latin_3.tga"]],
    nordic     = [["Lord", "Jarl", "Jarl"], ["your_nordic_1.tga", "your_nordic_2.tga", "your_nordic_3.tga"]],
    central    = [["Lord", "Castellan", "Voivode"], ["your_central_1.tga", "your_central_2.tga", "your_central_3.tga"]],
    south_slav = [["Zupan", "Zupan", "Knez"], ["your_south_slav_1.tga", "your_south_slav_2.tga", "your_south_slav_3.tga"]],
    rus        = [["Boyar", "Voivode", "Knyaz"], ["your_rus_1.tga", "your_rus_2.tga", "your_rus_3.tga"]],
    greek      = [["Archon", "Kephale", "Doux"], ["your_greek_1.tga", "your_greek_2.tga", "your_greek_3.tga"]],
    caucasus   = [["Aznauri", "Eristavi", "Eristavi"], ["your_caucasus_1.tga", "your_caucasus_2.tga", "your_caucasus_3.tga"]],
    armenian   = [["Paron", "Ishkhan", "Ishkhan"], ["your_armenian_1.tga", "your_armenian_2.tga", "your_armenian_3.tga"]],
    nubian     = [["Lord", "Eparch", "Eparch"], ["your_nubian_1.tga", "your_nubian_2.tga", "your_nubian_3.tga"]],
    ethiopian  = [["Shum", "Ras", "Ras"], ["your_ethiopian_1.tga", "your_ethiopian_2.tga", "your_ethiopian_3.tga"]],
    muslim     = [["Shaykh", "Wali", "Emir"], ["your_muslim_1.tga", "your_muslim_2.tga", "your_muslim_3.tga"]],
    indian     = [["Thakur", "Samanta", "Mahamandaleshvara"], ["your_indian_1.tga", "your_indian_2.tga", "your_indian_3.tga"]],
    maghreb    = [["Qaid", "Wali", "Emir"], ["your_maghreb_1.tga", "your_maghreb_2.tga", "your_maghreb_3.tga"]],
    turkic     = [["Bek", "Bek", "Emir"], ["your_turkic_1.tga", "your_turkic_2.tga", "your_turkic_3.tga"]],
    steppe     = [["Noyan", "Bek", "Khan"], ["your_steppe_1.tga", "your_steppe_2.tga", "your_steppe_3.tga"]],
    baltic     = [["Elder", "Kunigas", "Kunigas"], ["your_baltic_1.tga", "your_baltic_2.tga", "your_baltic_3.tga"]],
    sahel      = [["Dugutigi", "Farin", "Farba"], ["your_sahel_1.tga", "your_sahel_2.tga", "your_sahel_3.tga"]],
    african    = [["Chief", "Chief", "Lord"], ["your_african_1.tga", "your_african_2.tga", "your_african_3.tga"]],
    mexica     = [["Calpixqui", "Tlatoani", "Tlatoani"], ["your_mexica_1.tga", "your_mexica_2.tga", "your_mexica_3.tga"]],
    maya       = [["Batab", "Batab", "Halach Uinic"], ["your_maya_1.tga", "your_maya_2.tga", "your_maya_3.tga"]],
    andes      = [["Curaca", "Curaca", "Apu"], ["your_andes_1.tga", "your_andes_2.tga", "your_andes_3.tga"]],
    cacique    = [["Cacique", "Cacique", "Cacique"], ["your_cacique_1.tga", "your_cacique_2.tga", "your_cacique_3.tga"]],
    native     = [["Chief", "Chief", "Sachem"], ["your_native_1.tga", "your_native_2.tga", "your_native_3.tga"]],
    mound      = [["Chief", "Mico", "Great Sun"], ["your_mound_1.tga", "your_mound_2.tga", "your_mound_3.tga"]],
}
// Arms of a place, shown while a realm of one of these groups holds it.
local ARMS = {
    ["Adrianople"] = "your_arms_adrianople.tga",
    ["Ajaccio"] = "your_arms_ajaccio.tga",
    // Add your own rows in the same shape.
}
local ARMS_GROUPS = ["latin", "nordic", "central", "south_slav", "rus", "greek", "caucasus", "armenian"]
local BY_FACTION = {
    denmark = "nordic", norway = "nordic", sweden = "nordic", iceland = "nordic", kalmar_union = "nordic",
    serbia = "south_slav", duklja = "south_slav", bosnia = "south_slav",
    georgia = "caucasus", alania = "caucasus", cilicia = "armenian",
    makuria = "nubian", zagwe = "ethiopian",
    mayans = "maya", mayapan = "maya", cihuatan = "maya",
    wanka = "andes", cajamarca = "andes", chimor = "andes",
    cahokia = "mound", caddo_communities = "mound",
    rum = "turkic",
    karaman = "turkic",
    khwarezm = "turkic",
    saltuqids = "turkic",
    mengujekids = "turkic",
    inalids = "turkic",
    kerman_seljuks = "turkic",
    persians = "turkic",
    ahmadilis = "turkic",
    salghurids = "turkic",
    zengids_aleppo = "turkic",
    zengids_mosul = "turkic",
    sinjar = "turkic",
    ahlatshahs = "turkic",
    bulgaria = "south_slav",
    cundiboyacense_communities = "cacique",
    guayabo_communities = "cacique",
    ife = "african",
    benin = "african",
    igbo_ukwu_communities = "african",
    upemba_communities = "african",
    ntusi_communities = "african",
}

local function campaign() { try { return ::Campaign.current() } catch (e) { return null } }
local function fname(f) { try { return f.name } catch (e) { return "" } }
local function cultureOf(f) {
    local id = null
    try { id = f.cultureId } catch (e) {}
    if (id == null) try { id = f.record.cultureId } catch (e) {}
    if (id == null) return ""
    try { return ::game.cultureName(id).tolower() } catch (e) { return "" }
}
local function faithOf(f) {
    local id = -1
    try { id = f.religionId } catch (e) {}
    try { local n = ::game.religionName(id); if (n != null && n != "") return n.tolower() } catch (e) {}
    return (id >= 0 && id < RELIGIONS.len()) ? RELIGIONS[id] : ""
}
local function groupOf(f) {
    local n = fname(f)
    if (n in BY_FACTION) return BY_FACTION[n]
    local c = cultureOf(f), r = faithOf(f)
    if (r == "islam" || r == "shia" || r == "ibadi") {
        if (c == "steppe") return "turkic"
        if (c == "north_african") return "maghreb"
        if (c == "african") return "sahel"
        return "muslim"
    }
    if (r == "hinduism") return "indian"
    if (c == "steppe") return "steppe"
    if (c == "african") return "sahel"
    if (c == "east_african") return r == "oriental" ? "ethiopian" : "african"
    if (c == "greek") return (r == "orthodox") ? "greek" : (r == "oriental" ? "armenian" : "latin")
    if (c == "eastern_european") return r == "orthodox" ? "rus" : (r == "pagan" ? "baltic" : "central")
    if (c == "middle_eastern") return (r == "orthodox" || r == "oriental" || r == "nestorian") ? "armenian" : "latin"
    if (c == "mesoamerican") return r == "spirit" ? "cacique" : "mexica"
    if (c == "nativeindian") return "native"
    return "latin"
}
local function tier(s) { local l = 0; try { l = s.level } catch (e) {} return l >= 4 ? 2 : (l >= 2 ? 1 : 0) }
local function sname(s) { try { local d = s.displayName; if (d != null && d != "") return d } catch (e) {} try { return s.name } catch (e) { return "?" } }
local function titleWord(f, s) {
    local g = groupOf(f), t = tier(s), w = T[g][0][t]
    local castle = false
    try { castle = s.isCastle } catch (e) {}
    if (castle && g == "latin" && t < 2) w = "Castellan"
    local img = T[g][1][t], d = sname(s)
    if (d in ARMS && ARMS_GROUPS.indexof(g) != null) img = ARMS[d]
    return [w, img]
}

local function st() {
    local s = null
    try { if (!("dlvaTitles" in ::persistent)) ::persistent.dlvaTitles <- {}; s = ::persistent.dlvaTitles }
    catch (e) { if (!("dlvaTitlesVolatile" in getroottable())) ::dlvaTitlesVolatile <- {}; s = ::dlvaTitlesVolatile }
    if (!("holders" in s)) s.holders <- {}
    return s
}
local function rec(key) { try { return ::vnv.ancillary(key) } catch (e) { return null } }

// Rename one settlement's title for its present owner.
local function rename(s) {
    local f = null
    try { f = s.owner } catch (e) {}
    if (f == null) return
    local key = "dlva_title_" + s.name, a = rec(key)
    if (a == null) return
    local w = titleWord(f, s), n = sname(s)
    try { a.displayName = w[0] + " of " + n } catch (e) {}
    try { a.imagePath = "data/ui/ancillaries/" + w[1] } catch (e) {}
    try { a.description = "The " + w[0] + " of " + n + " holds the settlement and its lands in his liege's name, answering for its rents, its justice and its walls." } catch (e) {}
}
local function renameAll() {
    local c = campaign(); if (c == null) return
    local n = 0
    try { for (local i = 0; i < c.settlementCount; i++) { local s = c.settlement(i); if (s != null) { rename(s); n++ } } } catch (e) { log("renameAll: " + e) }
    log("named " + n + " titles")
}

local function isAliveRec(r) { try { return r != null && r.isAlive } catch (e) { return false } }

// One faction's turn: strip titles to lost settlements, grant vacant titles to governors.
local function factionTurn(f) {
    local fid = -1
    try { fid = f.id } catch (e) { try { fid = f.index } catch (x) {} }
    try { local c = campaign(); if (c != null && fid == c.slaveFactionId) return } catch (e) {}
    local H = st().holders, c = campaign()
    foreach (key, hf in clone H) {
        if (hf != fid) continue
        local sn = key.slice(11), s = null
        try { s = c.settlementByName(sn) } catch (e) {}
        local lost = true
        try { lost = s == null || s.owner.id != fid } catch (e) {}
        local holder = null
        try { holder = f.findAncillaryHolder(key) } catch (e) {}
        if (lost) {
            if (holder != null) try { holder.removeAncillary(rec(key)) } catch (e) {}
            H.$rawdelete(key)
        } else if (!isAliveRec(holder)) H.$rawdelete(key)
    }
    local n = 0
    try { n = f.settlementCount } catch (e) {}
    for (local i = 0; i < n; i++) {
        local s = null
        try { s = f.settlement(i) } catch (e) {}
        if (s == null) continue
        rename(s)
        local key = "dlva_title_" + s.name
        if (rec(key) == null || key in H) continue
        local pre = null
        try { pre = f.findAncillaryHolder(key) } catch (e) {}
        if (isAliveRec(pre)) { H[key] <- fid; continue }   // a lord who started with it (descr_strat)
        local g = null
        try { g = s.governor } catch (e) {}
        if (g == null) continue
        local ok = false
        try { ok = g.isGeneral() } catch (e) {}
        if (!ok) continue
        local r = null
        try { r = g.record } catch (e) {}
        if (r == null) continue
        local cnt = 0
        try { cnt = r.ancillaryCount } catch (e) {}
        if (cnt >= LIMIT) continue
        local got = false
        try { got = r.addAncillary(key) } catch (e) {}
        if (got) H[key] <- fid
    }
}

// Ruler and heir titles: dlva_ruler_<faction> on the leader, dlva_heir_<faction> on the heir.
local function sameRec(a, b) { try { return a != null && b != null && a.index == b.index && a.fullName == b.fullName } catch (e) { return false } }
local function keepOn(f, key, who) {
    if (rec(key) == null) return
    local holder = null
    try { holder = f.findAncillaryHolder(key) } catch (e) {}
    if (holder != null && !sameRec(holder, who)) try { holder.removeAncillary(rec(key)) } catch (e) {}
    if (who == null || sameRec(holder, who)) return
    local cnt = 0
    try { cnt = who.ancillaryCount } catch (e) {}
    if (cnt < LIMIT) try { who.addAncillary(key) } catch (e) {}
}
local function courtTitles(f) {
    local n = fname(f), L = null, Hr = null
    if (n == "" || n == "slave") return   // rebels hold no court titles (no dlva_ruler_slave record)
    try { L = f.leader } catch (e) {}
    try { Hr = f.heir } catch (e) {}
    keepOn(f, "dlva_ruler_" + n, L)
    keepOn(f, "dlva_heir_" + n, sameRec(Hr, L) ? null : Hr)
}

local BOOT = { done = false }
local function boot() {
    if (BOOT.done || campaign() == null) return
    try { if (!campaign().isOpen) return } catch (e) {}
    BOOT.done = true
    try { ::game.setAncillaryLimit(LIMIT) } catch (e) { log("setAncillaryLimit: " + e) }
    renameAll()
    log("registered")
}
::events.on("campaignTick", function(...) { if (!BOOT.done) try { boot() } catch (e) { log("boot failed: " + e) } })
::events.on("campaignMapLoaded", function(...) { BOOT.done = false; try { boot() } catch (e) { log("boot failed: " + e) } })
::events.on("FactionTurnStart", function(e) {
    local f = null
    try { f = e.faction } catch (x) {}
    if (f != null) try { factionTurn(f) } catch (x) { log("turn: " + x) }
    if (f != null) try { courtTitles(f) } catch (x) { log("court: " + x) }
})
::dlva_titles_probe <- function() {
    local H = st().holders, n = 0
    foreach (k, v in H) n++
    log(n + " titles held")
    local c = campaign()
    if (c != null) for (local i = 0; i < c.settlementCount && i < 12; i++) {
        local s = c.settlement(i), a = rec("dlva_title_" + s.name)
        try { log(s.name + " -> " + (a == null ? "no record" : a.displayName) + (("dlva_title_" + s.name) in H ? " (held)" : "")) } catch (e) {}
    }
}
try { boot() } catch (e) {}
log("loaded")
