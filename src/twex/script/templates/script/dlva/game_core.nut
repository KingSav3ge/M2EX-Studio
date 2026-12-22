// ============================================================================
// dlva/game_core.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// ::dlvaGame: the calls that differ between Medieval II and Rome, under one name, so a panel or feature is
// written once for both:
//   port, turnsPerYear(), isAlive(f), regard(a, b), setRegard(a, b, v), nudgeRegard(a, b, by),
//   unrestOf(town), setUnrest(town, n), addUnrest(town, n), protectorateTurns(vassal, lord),
//   creedOf(f) (faith in Medieval II, strongest belief or else culture in Rome), weightOf(record) (authority / influence), offMap(record)
//
// Medieval II's engine answers all of these itself. The rest of this file is for Rome: script-side state for
// the things its engine does not keep. The older REX modules reach it as ::dlvaRex. Members checked against REX's generated api.d.nut (engine source of 2026-12-17; every
// member used here is also in the 2026-12-04 build).
//
// SETTINGS (Rome)
//   UNREST_MODE: "governor" (default) or "building" - how script unrest shows in a town (see below).
//   UNREST_POINTS: the governor's unrest modifier while a settlement has unrest turns left.
//   UNREST_CHAIN / UNREST_LEVEL: the hidden EDB chain and level for building mode.
//
// NEEDS
//   ::persistent.dlvaRex (Rome)
//
// What it keeps (Rome):
//   unrest        turns of unrest per settlement. While turns are left, governor mode adds UNREST_POINTS to
//                 the governor's CharacterRecord.unrest (and takes it off again); building mode keeps
//                 UNREST_LEVEL standing (give its EDB level a negative order_bonus_fine). With no governor
//                 and no building mode the turns count down with no effect.
//   regard        a regard table per faction pair, -1.0 .. 1.0, seeded from the diplomatic state (allied
//                 0.6, suspicious 0.2, neutral 0, hostile -0.4, war -0.8). Writing it never changes a stance.
//   turns/year    measured from Campaign.year between turns; 2 until known.
//   status        Faction.status; if it reads null, alive means holding a settlement or a character.
//                 Writes are read back. Reviving a faction this way is untested in game.
//   purse         a per-faction stipend added to Faction.money at that faction's turn start (not booked as
//                 income, so netIncome does not show it).
//   protectorate  turns counted while FactionDiplomacy.isProtectorate holds.
//   recruitable   unit types from Settlement.recruitmentOption (agents left out).
//   faith         a faction's faith: the belief strongest across its towns when the mod has beliefs
//                 (descr_beliefs.txt), else its culture. setFaith keeps one in script; shiftFaith moves town shares.
//
// Console: sq ::dlva_rex_probe()      Log lines: "[REX]".  State: ::persistent.dlvaRex
// ============================================================================

local PORT = "medieval2"
try { PORT = ::scripting.port() } catch (e) { println("[GAME] scripting.port() failed, taking Medieval II: " + e) }

if (PORT != "romans") {
    local function clampTurmoil(st, v) { try { st.turmoil = v < 0 ? 0 : v; return true } catch (e) { return false } }
    local function unrest(st) { try { return st.turmoil } catch (e) { return 0 } }
    local function liking(a, b) { try { return a.standingTowards(b) } catch (e) { return null } }
    local function setLiking(a, b, v) { try { return a.setStandingTowards(b, v) != false } catch (e) { return false } }
    ::dlvaGame <- {
        port = PORT
        turnsPerYear = function() {
            try { local t = ::Campaign.current().timescale; if (t > 0) { local n = (1.0 / t + 0.5).tointeger(); if (n >= 1 && n <= 12) return n } } catch (e) {}
            return 2
        }
        isAlive = function(f) { try { return f != null && f.status == 0 } catch (e) { return false } }
        regard = liking
        setRegard = setLiking
        nudgeRegard = function(a, b, by) { local v = liking(a, b); return v == null ? false : setLiking(a, b, v + by) }
        unrestOf = unrest
        setUnrest = clampTurmoil
        addUnrest = function(st, n) { return clampTurmoil(st, unrest(st) + n) }
        protectorateTurns = function(vassal, lord) {
            try { local t = ::Campaign.current().diplomacyWith(vassal.id, lord.id).turnsAsProtectorate; return t == null ? 0 : t } catch (e) { return 0 }
        }
        creedOf = function(f) {
            try { local n = ::game.religionName(f.religionId); if (n != null && n != "") return n.tostring().tolower() } catch (e) {}
            try { local n = f.religionName; if (n != null) return n.tostring().tolower() } catch (e) {}
            return null
        }
        weightOf = function(r) { try { return r.authority } catch (e) { return 0 } }
        offMap = function(r) { try { return r.isOffMap() } catch (e) { return false } }
    }
    return ::dlvaGame
}

local P = "[REX] "
local UNREST_MODE = "governor"
local UNREST_POINTS = 3
local UNREST_CHAIN = "dlva_unrest"
local UNREST_LEVEL = "dlva_unrest_1"
local SEED = { [0] = 0.6, [100] = 0.2, [200] = 0.0, [400] = -0.4, [600] = -0.8 }
local function log(m) { try { println(P + m) } catch (e) {} }

local function root() {
    local s = null
    try {
        if (!("dlvaRex" in ::persistent)) ::persistent.dlvaRex <- {}
        s = ::persistent.dlvaRex
    } catch (e) {
        if (!("dlvaRexVolatile" in getroottable())) ::dlvaRexVolatile <- {}
        s = ::dlvaRexVolatile
    }
    local def = { unrest = {}, regard = {}, purse = {}, prot = {}, protTurn = -1, yearAt = null, tpy = 0, faith = {} }
    foreach (k, v in def) if (!(k in s)) s[k] <- v
    return s
}

local function campaign() { try { return ::Campaign.current() } catch (e) { return null } }
local function turnNo() { try { return campaign().turnNumber.tointeger() } catch (e) { return -1 } }
local function factions() {
    local out = []
    try { local n = ::game.factionCount(); for (local i = 0; i < n; i++) { local f = ::game.faction(i); if (f != null) out.append(f) } } catch (e) {}
    return out
}
local function factionById(id) { try { return campaign().factionById(id) } catch (e) {} foreach (f in factions()) try { if (f.id == id) return f } catch (e) {} return null }
local function pairKey(a, b) { return a.id + ":" + b.id }

// ---- calendar --------------------------------------------------------------
local function turnsPerYear() {
    local s = root()
    return s.tpy >= 1 && s.tpy <= 12 ? s.tpy : 2
}
local function measureYear() {
    local s = root(), c = campaign(), t = turnNo()
    if (c == null || t < 0) return
    local y = null; try { y = c.year.tofloat() } catch (e) { return }
    local a = s.yearAt
    if (a != null && t > a.t) {
        local dy = y - a.y
        if (dy > 0.0) { local n = ((t - a.t) / dy + 0.5).tointeger(); if (n >= 1 && n <= 12) s.tpy = n }
    }
    if (a == null || t != a.t) s.yearAt = { t = t, y = y }
}

// ---- faction status ----------------------------------------------------------
local function statusOf(f) {
    if (f == null) return 2
    local v = null; try { v = f.status } catch (e) {}
    if (v != null) return v.tointeger()
    try { if (!f.valid) return 2 } catch (e) {}
    try { return (f.settlementCount > 0 || f.characterCount > 0) ? 0 : 2 } catch (e) { return 2 }
}
// Faction.status is writable on Rome; 4 (dead until emerged) is Medieval II only.
// The write is read back, so a refused write answers false.
local function setStatus(f, v) {
    if (f == null || v == null) return false
    if (v == 4) return false      // dead until emerged is Medieval II only
    try { f.status = v; return f.status == v } catch (e) { log("status: " + e) }
    return false
}

// ---- standing ----------------------------------------------------------------
local function seed(a, b) {
    try { local d = campaign().diplomacyWith(a.id, b.id); if (d != null && (d.state in SEED)) return SEED[d.state] } catch (e) {}
    return 0.0
}
local function clamp(v) { return v > 1.0 ? 1.0 : (v < -1.0 ? -1.0 : v) }
local function regard(a, b) {
    if (a == null || b == null) return null
    local s = root(), k = pairKey(a, b)
    if (!(k in s.regard)) s.regard[k] <- seed(a, b)
    return s.regard[k]
}
local function setRegard(a, b, v) {
    if (a == null || b == null || v == null) return false
    local s = root(), k = pairKey(a, b)
    s.regard[k] <- clamp(v.tofloat())
    return true
}
local function nudgeRegard(a, b, by) { local v = regard(a, b); return v == null ? false : setRegard(a, b, v + by) }

// ---- unrest ------------------------------------------------------------------
local function sKey(st) { try { return st.name } catch (e) { return null } }
local function recKey(r) { try { return r.faction.id + "|" + r.fullName } catch (e) { return null } }
local function findRecord(key) {
    if (key == null) return null
    local bar = key.indexof("|"); if (bar == null) return null
    local f = factionById(key.slice(0, bar).tointeger()), name = key.slice(bar + 1)
    if (f == null) return null
    try { for (local i = 0; i < f.characterRecordCount; i++) { local r = f.characterRecord(i); if (r != null && r.fullName == name) return r } } catch (e) {}
    return null
}
// put the settlement's visible effect in line with its turns left
local function applyUnrest(st) {
    local k = sKey(st); if (k == null) return
    local s = root(), u = k in s.unrest ? s.unrest[k] : null
    local want = (u != null && u.turns > 0) ? UNREST_POINTS : 0
    if (UNREST_MODE == "building") {
        try {
            if (want > 0 && !st.hasBuildingLevel(UNREST_LEVEL)) st.createBuilding(UNREST_LEVEL)
            else if (want == 0 && st.hasBuildingLevel(UNREST_LEVEL)) st.destroyBuilding(UNREST_CHAIN, false)
        } catch (e) { log("unrest building: " + e) }
    } else {
        local gov = null; try { gov = st.governor.record } catch (e) {}     // governor is the on-map Character
        local gk = gov == null ? null : recKey(gov)
        if (u != null && u.applied != 0 && u.rec != gk) {     // the governor changed: take it off the old one
            local old = findRecord(u.rec)
            try { if (old != null) old.unrest = old.unrest - u.applied } catch (e) {}
            u.applied = 0; u.rec = null
        }
        local have = u == null ? 0 : u.applied
        if (gov != null && want != have) {
            try { gov.unrest = gov.unrest + (want - have); if (u != null) { u.applied = want; u.rec = gk } } catch (e) { log("unrest governor: " + e) }
        }
    }
    if (u != null && u.turns <= 0 && u.applied == 0) s.unrest.$rawdelete(k)
}
local function unrestOf(st) {
    if (st == null) return 0
    local k = sKey(st), s = root()
    return (k != null && (k in s.unrest)) ? s.unrest[k].turns : 0
}
local function setUnrest(st, v) {
    if (st == null) return false
    if (v < 0) v = 0
    local k = sKey(st); if (k == null) return false
    local s = root()
    if (!(k in s.unrest)) s.unrest[k] <- { turns = 0, applied = 0, rec = null }
    s.unrest[k].turns = v
    applyUnrest(st)
    return true
}
local function addUnrest(st, n) { return setUnrest(st, unrestOf(st) + n) }

// ---- king's purse --------------------------------------------------------------
local function kingsPurse(f) {
    if (f == null) return 0
    local s = root(); return f.name in s.purse ? s.purse[f.name] : 0
}
local function setKingsPurse(f, v) {
    if (f == null) return false
    root().purse[f.name] <- v < 0 ? 0 : v
    return true
}

// ---- protectorates -------------------------------------------------------------
local function countProtectorates() {
    local s = root(), t = turnNo()
    if (t < 0 || t == s.protTurn) return
    s.protTurn = t
    local fs = factions(), c = campaign(), next = {}
    foreach (a in fs) foreach (b in fs) {
        if (a.id == b.id) continue
        try {
            local d = c.diplomacyWith(a.id, b.id)
            if (d != null && d.isProtectorate) { local k = pairKey(a, b); next[k] <- (k in s.prot ? s.prot[k] : 0) + 1 }
        } catch (e) {}
    }
    s.prot = next
}
local function protectorateTurns(vassal, lord) {
    if (vassal == null || lord == null) return 0
    local s = root(), k = pairKey(vassal, lord)
    return k in s.prot ? s.prot[k] : 0
}

// ---- what a town can raise -----------------------------------------------------------
// Unit types the settlement can recruit now: its live recruitment options, agents left out.
// Rome has no recruitment pools.
local function recruitableTypes(st) {
    local out = []
    if (st == null) return out
    local n = 0
    try { n = st.recruitmentOptions().count.tointeger() } catch (e) { return out }
    for (local i = 0; i < n; i++) {
        try {
            local o = st.recruitmentOption(i)
            if (o == null || o.unitType == null) continue
            local agent = -1; try { agent = o.agentType == null ? -1 : o.agentType } catch (e) {}
            if (agent < 0) out.append(o.unitType)
        } catch (e) {}
    }
    return out
}

// ---- faiths ---------------------------------------------------------------------------
// Rome's faiths are Barbarian Invasion's beliefs (descr_beliefs.txt), on only when the mod ships that file.
// The engine keeps a share of each belief per town (Settlement.religion / setReligion) and the town's
// strongest belief (stats().majorityReligionId). It keeps no faith per faction, so a faction's faith here is
// the belief strongest across its towns, unless a script set one with setFaith. Belief names come from the
// engine once ::game.religionCount/religionName answer on Rome; until then from the mod's descr_beliefs.txt,
// read with the io library (a loose file only: one inside a packed archive is not found). Without beliefs,
// every faith call answers with the faction's culture name instead (descr_cultures.txt).
local BELIEF = { names = null }
local function readBeliefFile() {
    local out = [], txt = null, dirs = []
    try { local m = ::game.modPath(); if (m != null && m != "") dirs.append(m.tostring()) } catch (e) {}
    dirs.append(".")
    local io = null
    try { io = require("io") } catch (e) { log("beliefs: no io library (" + e + ")"); return out }
    foreach (d in dirs) {
        local path = d + "/data/descr_beliefs.txt"
        try {
            local f = io.file(path, "rb")
            txt = f.readblob(f.len()).as_string()
            f.close()
            break
        } catch (e) {}
    }
    if (txt == null) return out
    // 7 lines a belief: its tag, three pip images (.tga) and three text keys (upper case). Comments start with ;
    local lines = [], cur = ""
    foreach (ch in txt) {                                   // split by line without relying on string library names
        if (ch == '\n' || ch == '\r') { lines.append(cur); cur = "" }
        else cur += ch.tochar()
    }
    lines.append(cur)
    foreach (raw in lines) {
        local ln = raw, c = ln.indexof(";")
        if (c != null) ln = ln.slice(0, c)
        local i = 0, j = ln.len()
        while (i < j && (ln[i] == ' ' || ln[i] == '\t')) i++
        while (j > i && (ln[j - 1] == ' ' || ln[j - 1] == '\t')) j--
        ln = ln.slice(i, j)
        if (ln == "" || ln.indexof(".") != null || ln.indexof("/") != null || ln.indexof("\\") != null) continue
        if (ln.toupper() == ln) continue                      // a text key
        out.append(ln.tolower())
    }
    return out
}
local function beliefNames() {
    if (BELIEF.names != null) return BELIEF.names
    local out = [], n = 0
    try { n = ::game.religionCount().tointeger() } catch (e) {}
    for (local i = 0; i < n; i++) {
        local nm = ""
        try { nm = ::game.religionName(i) } catch (e) {}
        out.append(nm == null || nm == "" ? "belief" + i : nm.tostring().tolower())
    }
    if (out.len() == 0) out = readBeliefFile()
    BELIEF.names = out
    local list = ""
    foreach (n in out) list += (list == "" ? "" : ", ") + n
    log("beliefs: " + (out.len() == 0 ? "none (faiths follow culture)" : out.len() + " (" + list + ")"))
    return out
}
local function hasBeliefs() { return beliefNames().len() > 0 }
local function beliefIndex(name) {
    if (name == null) return -1
    local i = beliefNames().indexof(name.tostring().tolower())
    return i == null ? -1 : i
}
local function beliefName(i) { local b = beliefNames(); return i != null && i >= 0 && i < b.len() ? b[i] : "" }
local function cultureOf(f) { try { local n = ::game.cultureName(f.cultureId); return n == null ? "" : n.tostring().tolower() } catch (e) { return "" } }
local function townBelief(st) {
    if (st == null || !hasBeliefs()) return -1
    try { local i = st.stats().majorityReligionId; return i == null ? -1 : i.tointeger() } catch (e) { return -1 }
}
local function townFaith(st) {
    if (!hasBeliefs()) { try { return cultureOf(st.owner) } catch (e) { return "" } }
    return beliefName(townBelief(st))
}
local function townShare(st, name) {
    local i = beliefIndex(name)
    if (st == null || i < 0) return 0.0
    try { local v = st.religion(i); return v == null ? 0.0 : v.tofloat() } catch (e) { return 0.0 }
}
local FAITH_TURN = { t = -2, of = {} }
local function faithOf(f) {
    if (f == null) return ""
    if (!hasBeliefs()) return cultureOf(f)
    local k = f.name
    if (k in root().faith) return root().faith[k]
    local t = turnNo()
    if (FAITH_TURN.t != t) { FAITH_TURN.t = t; FAITH_TURN.of = {} }
    if (k in FAITH_TURN.of) return FAITH_TURN.of[k]
    local sums = array(beliefNames().len(), 0.0)
    try {
        for (local i = 0; i < f.settlementCount; i++) {
            local st = f.settlement(i), pop = 1.0
            try { pop = st.population.tofloat() } catch (e) {}
            for (local b = 0; b < sums.len(); b++) { local v = null; try { v = st.religion(b) } catch (e) {} if (v != null) sums[b] += v * pop }
        }
    } catch (e) {}
    local best = -1, top = 0.0
    foreach (b, v in sums) if (v > top) { top = v; best = b }
    local out = best < 0 ? cultureOf(f) : beliefName(best)
    FAITH_TURN.of[k] <- out
    return out
}
local function sameFaith(a, b) { local x = faithOf(a); return x != "" && x == faithOf(b) }
// The faction's faith from now on (kept in script: Rome has no faction faith). null forgets it again.
local function setFaith(f, name) {
    if (f == null || !hasBeliefs()) return false
    if (name == null) { if (f.name in root().faith) root().faith.$rawdelete(f.name); return true }
    if (beliefIndex(name) < 0) return false
    root().faith[f.name] <- name.tostring().tolower()
    FAITH_TURN.t = -2
    return true
}
// Move pct percent of each town's `from` share (every other belief when from is null) to `to`.
local function shiftFaith(f, from, to, pct) {
    local b = beliefIndex(to), a = from == null ? -1 : beliefIndex(from), n = 0
    if (f == null || b < 0 || pct == null || pct <= 0) return 0
    try {
        for (local i = 0; i < f.settlementCount; i++) {
            local st = f.settlement(i), y = null, x = 0.0
            try { y = st.religion(b) } catch (e) {}
            if (y == null) continue
            if (a >= 0) { try { x = st.religion(a) } catch (e) {} }
            else x = 1.0 - y
            if (x == null || x <= 0) continue
            local v = y + x * pct / 100.0
            try { if (st.setReligion(b, v > 1.0 ? 1.0 : v) != false) n++ } catch (e) {}
        }
    } catch (e) { log("faith shift: " + e) }
    FAITH_TURN.t = -2
    return n
}

::dlvaRex <- {
    turnsPerYear = turnsPerYear
    statusOf = statusOf
    isAlive = @(f) statusOf(f) == 0
    setStatus = setStatus
    regard = regard
    setRegard = setRegard
    nudgeRegard = nudgeRegard
    unrestOf = unrestOf
    setUnrest = setUnrest
    addUnrest = addUnrest
    purseOf = kingsPurse
    setKingsPurse = setKingsPurse
    protectorateTurns = protectorateTurns
    recruitableTypes = recruitableTypes
    port = PORT
    hasBeliefs = hasBeliefs
    beliefNames = beliefNames
    beliefIndex = beliefIndex
    faithOf = faithOf
    faithName = faithOf
    townFaith = townFaith
    townShare = townShare
    sameFaith = sameFaith
    setFaith = setFaith
    shiftFaith = shiftFaith
    creedOf = function(f) { local n = faithOf(f); return n == "" ? null : n }
    weightOf = function(r) { try { return r.influence } catch (e) { return 0 } }
    offMap = @(r) false     // Rome has no off-map records
}
::dlvaGame <- ::dlvaRex

::events.on("FactionTurnStart", function(e) {
    local f = null; try { f = e.faction } catch (x) {}
    try { measureYear(); countProtectorates() } catch (x) { log("round: " + x) }
    if (f == null) return
    local s = root()
    try { if ((f.name in s.purse) && s.purse[f.name] > 0) f.money = f.money + s.purse[f.name] } catch (x) { log("purse: " + x) }
    try {
        for (local i = 0; i < f.settlementCount; i++) {
            local st = f.settlement(i), k = sKey(st)
            if (k == null || !(k in s.unrest)) continue
            if (s.unrest[k].turns > 0) s.unrest[k].turns--
            applyUnrest(st)
        }
    } catch (x) { log("unrest: " + x) }
})

::dlva_rex_probe <- function() {
    local s = root()
    log("turns per year " + turnsPerYear() + ", unrest mode " + UNREST_MODE)
    log("unrest " + s.unrest.len() + ", regard pairs " + s.regard.len() + ", purses " + s.purse.len() + ", protectorates " + s.prot.len())
}
return ::dlvaGame
