// ============================================================================
// formable_nations.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Formable nations as scripted unions (M2EX cannot create factions): when a faction holds every
// required region group, it is renamed in place (re-applied every load), juniors hand over their last
// towns, treasury grant, event counter formed_<id>.
//
// SETTINGS
//   FORMABLES rows (id, name, formers, after, groups of regions, absorb list, absorbMax, money).
//   tools/build_from_table.py can build the table for you.
//
// NEEDS
//   ::dlvaFormVolatile, ::persistent.dlvaForm
//
// Formable nations - scripted unions, since Medieval II cannot create a
// new faction mid-campaign
// The tables below were generated from a hand-edited table; here you edit them directly.
//
// At the start of each faction's turn, every formable it may form is checked:
// when it holds every region of every required group, it forms the nation:
//   - it keeps its faction id (family, traits, victory goals, vassals all stay)
//     and is renamed on the map; the rename is re-applied on every load;
//   - the listed junior crowns hand over their last settlements (only when
//     they are down to "absorbMax" or fewer; their royal family stays theirs);
//   - the treasury gets the formation grant;
//   - event counter formed_<id> is set to 1 (world-wide) for campaign scripts;
//   - the player gets a popup; everyone gets a news line in the log.
// Each formable forms once per campaign.
//
// Console: sq ::dlva_form_status()            progress of the player's faction
//          sq ::dlva_form_force("spain", "castile")
//          sq ::dlva_form_probe()             API check, logged
// Other modules show formed names through ::dlva_form_name(factionId).
// Log lines start with "[FORM]". Save state: ::persistent.dlvaForm.
// ============================================================================

// Turn counts in this file are written for 4 turns a year; T4(n) gives the same span of years at
// your campaign's own rate (from the descr_strat timescale; 2 when it cannot be read).
local function dlvaTpy() {
    try { local t = ::Campaign.current().timescale; if (t > 0) { local n = (1.0 / t + 0.5).tointeger(); if (n >= 1 && n <= 12) return n } } catch (e) {}
    return 2
}
local DLVA_TPY = dlvaTpy()
local function T4(n) { local v = (n * DLVA_TPY + 2) / 4; return v < 1 ? 1 : v }
local P = "[FORM] "
local function log(m) { try { println(P + m) } catch (e) {} }
local function S(v) { try { return v == null ? "" : v.tostring() } catch (e) { return "" } }
local CFG = { eventPicture = "points", minTurn = T4(4) }   // nothing forms in the first year (start-map ownership never counts)

// ---------------------------------------------------------------- data (generated)
local FORMABLES = [
    { id = "leon_y_castilla", name = "Crown of Leon and Castile", short = "Leon y Castilla", formers = ["castile", "leon"], after = "", groups = [{ label = "Leon", regions = ["Leon_Province", "Oviedo_Province", "Nemetobriga_Province", "Corunna_Province"] }, { label = "Castile", regions = ["Toledo_Province", "Ciudad_Real_Province", "Soria_Province", "Segida_Province", "Burgos_Province"] }], absorb = ["castile", "leon"], absorbMax = 6, money = 5000, desc = "The crowns of Leon and Castile are joined under one king, as they were for good in 1230." },
    { id = "spain", name = "Kingdom of Spain", short = "Spain", formers = ["@leon_y_castilla"], after = "leon_y_castilla", groups = [{ label = "Navarre", regions = ["Pamplona_Province", "Vitoria_Province"] }, { label = "Andalusia", regions = ["Seville_Province", "Cordoba_Province", "Jaen_Province", "Granada_Province", "Malaga_Province", "Almeria_Province", "Cartagena_Province"] }, { label = "Aragon", regions = ["Zaragoza_Province", "Huesca_Province", "Barcelona_Province", "Teruel_Province"] }], absorb = ["navarre", "aragon"], absorbMax = 6, money = 10000, desc = "From the Pyrenees to Granada the Iberian crowns answer to one monarch: the Kingdom of Spain is born." },
    // Add your own rows in the same shape.
]

// ---------------------------------------------------------------- state
local function store() {
    try {
        if (!("dlvaForm" in ::persistent)) ::persistent.dlvaForm <- {}
        local s = ::persistent.dlvaForm
        if (!("formed" in s)) s.formed <- {}     // formable id -> faction id
        if (!("names" in s)) s.names <- {}       // faction id -> display name
        return s
    } catch (e) { log("persistent unavailable: " + e) }
    if (!("dlvaFormVolatile" in getroottable())) ::dlvaFormVolatile <- { formed = {}, names = {} }
    return ::dlvaFormVolatile
}
local BYID = {}
foreach (f in FORMABLES) BYID[f.id] <- f

// ---------------------------------------------------------------- game access
local function factions() {
    local out = []
    try {
        local n = ::game.factionCount()
        for (local i = 0; i < n; i++) { local f = ::game.faction(i); if (f != null) out.append(f) }
    } catch (e) {}
    return out
}
local function fname(f) { try { return f.name } catch (e) { return null } }
local function byName(fn) { foreach (f in factions()) if (fname(f) == fn) return f; return null }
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
local function baseName(fn) {
    try { local t = ::game.stratText(fn.toupper()); if (t != null && t != "") return t } catch (e) {}
    return fn
}
function dlva_form_name(fn) { local n = store().names; return (fn in n) ? n[fn] : null }
local function shownName(fn) { local x = dlva_form_name(fn); return x != null ? x : baseName(fn) }
local function console(verb, rest) {
    // The console answers with text, never true or false: log it. Callers confirm the result in the game state.
    try { local m = ::game.runConsoleCommand(verb, rest); if (m != null && m != "") log(verb + " " + rest + ": " + m); return true } catch (e) {}
    try { return ::game.runScriptCommand("console_command", verb + " " + rest) != false } catch (e) {}
    return false
}
local function setCounter(name, v) {
    foreach (fnc in [@() ::campaign.setEventCounter(name, v), @() ::Campaign.current().setEventCounter(name, v), @() ::game.setEventCounter(name, v), @() ::game.runScriptCommand("set_event_counter", name + " " + v)]) {
        try { if (fnc() != false) return true } catch (e) {}
    }
    log("could not set counter " + name)
    return false
}

// region name -> owner id, and settlements per faction
local MAP = { owner = {}, setts = {} }
local function scanMap() {
    local owner = {}, setts = {}
    try {
        local n = ::stratMap.regionCount()
        for (local i = 0; i < n; i++) {
            local r = ::stratMap.region(i)
            if (r == null) continue
            local nm = null; try { nm = r.name } catch (e) {}
            if (nm == null) continue
            local s = null; try { s = r.settlement } catch (e) {}
            if (s == null) try { s = r.settlementAt(0) } catch (e) {}
            local o = null; if (s != null) try { o = fname(s.owner) } catch (e) {}
            owner[nm] <- o
            if (o != null && s != null) { if (!(o in setts)) setts[o] <- []; setts[o].append(s) }
        }
    } catch (e) { log("region scan failed: " + e) }
    MAP.owner = owner; MAP.setts = setts
}

// rename: M2EX factionStruct name setter, else the rename_faction script/console command ("quoted" = literal text)
local API = { rename = null, give = null, probed = false }
local function rename(f, text) {
    local fn = fname(f)
    local ways = [
        // displayName is the engine's own setter. The script form needs a comma, and both commands report a refusal
        // in their return value instead of throwing, so check it.
        ["displayName", function() { f.displayName = text; if (f.displayName != text) throw "not kept" }],
        ["script rename_faction", function() { if (::game.runScriptCommand("rename_faction", fn + ", \"" + text + "\"") == false) throw "refused" }],
        ["console rename_faction", function() { local m = ::game.runConsoleCommand("rename_faction", fn + " \"" + text + "\""); if (m != null && m.tostring().indexof("rename_faction:") != null) throw m }]]
    foreach (w in ways) {
        if (API.rename != null && API.rename != w[0]) continue
        try { w[1](); if (API.rename == null) { API.rename = w[0]; log("rename via " + w[0]) } return true } catch (e) {}
    }
    log("rename of " + fn + " failed: no rename path")
    return false
}
local function give(s, f) {
    local sn = null; try { sn = s.name } catch (e) {}
    local ways = [
        ["changeOwner", function() { s.changeOwner(f, false); if (fname(s.owner) != fname(f)) throw "not handed over" }],
        ["give_settlement", function() { if (sn == null || !console("give_settlement", fname(f) + " " + sn) || fname(s.owner) != fname(f)) throw "not handed over" }]]
    foreach (w in ways) {
        if (API.give != null && API.give != w[0]) continue
        try { w[1](); if (API.give == null) { API.give = w[0]; log("settlement transfer via " + w[0]) } return true } catch (e) {}
    }
    log("transfer of " + S(sn) + " failed")
    return false
}

// ---------------------------------------------------------------- rules
local function formerOk(fo, fn) {
    foreach (x in fo.formers) {
        if (x.len() > 0 && x[0] == '@') { local id = x.slice(1); if ((id in store().formed) && store().formed[id] == fn) return true }
        else if (x == "*" || x == fn) return true
    }
    return false
}
local function missing(fo, fn) {
    local out = []
    foreach (g in fo.groups) {
        local miss = []
        foreach (r in g.regions) if (!(r in MAP.owner) || MAP.owner[r] != fn) miss.append(r)
        if (miss.len() > 0) out.append([g.label, miss, g.regions.len()])
    }
    return out
}
local function eligible(fo, fn) {
    if (fo.id in store().formed) return false
    if (!formerOk(fo, fn)) return false
    if (fo.after != "" && (!(fo.after in store().formed) || store().formed[fo.after] != fn)) return false
    return true
}
local function form(f, fo, why) {
    local fn = fname(f)
    local before = shownName(fn)
    store().formed[fo.id] <- fn
    store().names[fn] <- fo.name
    rename(f, fo.name)
    local taken = 0
    foreach (jn in fo.absorb) {
        if (jn == fn) continue
        local ss = (jn in MAP.setts) ? MAP.setts[jn] : []
        if (ss.len() == 0 || ss.len() > fo.absorbMax) continue
        foreach (s in ss) if (give(s, f)) taken++
    }
    if (fo.money > 0) try { f.money = f.money + fo.money } catch (e) { log("grant: " + e); console("add_money", fn + " " + fo.money) }
    setCounter("formed_" + fo.id, 1)
    local line = before + " forms the " + fo.name + (taken > 0 ? (" and takes in " + taken + " settlements") : "") + " (" + why + ")."
    log(line)
    try { if ("dlva_news" in getroottable()) ::dlva_news(line) } catch (e) {}
    if (isPlayer(f)) {
        local body = fo.desc + (taken > 0 ? ("\n\n" + taken + " settlements of the old crowns now answer to you.") : "") +
                     (fo.money > 0 ? ("\n\nThe treasury receives " + fo.money + " florins.") : "")
        try { if ("showHistoricEvent" in ::game) ::game.showHistoricEvent(CFG.eventPicture, fo.name, body) } catch (e) { log("popup failed: " + e) }
    }
    scanMap()
}
local function turnNo() {
    try { return ::game.turnNumber() } catch (e) {}
    try { return ::Campaign.current().turnNumber } catch (e) {}
    return 0
}
local function check(f) {
    if (f == null || !alive(f) || turnNo() < CFG.minTurn) return
    local fn = fname(f)
    if (fn == null || fn == "slave") return
    foreach (fo in FORMABLES) {
        if (!eligible(fo, fn)) continue
        if (missing(fo, fn).len() == 0) form(f, fo, "conquest")
    }
}
local function reapply() {
    foreach (fn, nm in store().names) { local f = byName(fn); if (f != null) rename(f, nm) }
}
local function onLoad() {
    try { scanMap(); reapply(); API.probed = true; log("loaded: " + FORMABLES.len() + " formables, " + store().formed.len() + " formed") } catch (e) { log("load: " + e) }
}
::events.on("campaignMapLoaded", @(...) onLoad())
::events.on("FactionTurnStart", function(e) {
    local f = null; try { f = e.faction } catch (x) {}
    if (!API.probed) onLoad()
    try { scanMap(); check(f) } catch (x) { log("check: " + x) }
})

// ---------------------------------------------------------------- console
function dlva_form_status() {
    scanMap()
    local me = playerFaction(); local fn = fname(me)
    local lines = []
    foreach (fo in FORMABLES) {
        if (fo.id in store().formed) { lines.append(fo.name + ": formed by " + shownName(store().formed[fo.id])); continue }
        if (fn == null || !formerOk(fo, fn)) { lines.append(fo.name + ": not for you"); continue }
        if (fo.after != "" && !((fo.after in store().formed) && store().formed[fo.after] == fn)) { lines.append(fo.name + ": first form " + BYID[fo.after].name); continue }
        local m = missing(fo, fn)
        local parts = []
        foreach (g in m) parts.append(g[0] + " " + (g[2] - g[1].len()) + "/" + g[2])
        local j = ""; foreach (i, x in parts) j += (i > 0 ? ", " : "") + x
        lines.append(fo.name + ": " + (m.len() == 0 ? "ready" : ("still need " + j)))
    }
    local out = ""; foreach (l in lines) { log(l); out += l + "\n" }
    return out
}
function dlva_form_force(id, fn) {
    scanMap()
    if (!(id in BYID)) return "no such formable"
    local f = byName(fn); if (f == null) return "no such faction"
    form(f, BYID[id], "console"); return "formed"
}
function dlva_form_probe() { API.rename = null; API.give = null; local me = playerFaction(); log("player " + S(fname(me)) + "; formed " + store().formed.len()); return "see [FORM] lines" }

// A plain function is local to this file: put these on the root table for the console and other scripts.
::dlva_form_name <- dlva_form_name
::dlva_form_status <- dlva_form_status
::dlva_form_force <- dlva_form_force
::dlva_form_probe <- dlva_form_probe
