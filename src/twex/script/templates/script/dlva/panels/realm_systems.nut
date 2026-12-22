// ============================================================================
// dlva/panels/realm_systems.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// The campaign systems of DLV: Battlefield Balanced (BB 4.36, by Taiji and the DLV team), rebuilt as an M2EX
// module with a panel. For the player's realm:
//   Economy   a per-turn bill (towns by size, armies and agents in foreign lands, defence spending, interest),
//             inflation when the treasury is too full, an economy score (-5 depression .. +5 boom) moved by
//             sector crises and booms that switch event counters your EDB can read, shares that earn interest
//             (and can be lost), loans from a bank or guild, a fee to move the capital.
//   State     government and military points from what the realm does, with four levels that switch event
//             counters (building gates in your EDB); AI realms see every gate open. Defence spending 1-5
//             switches its own counters and costs money each turn.
//   War       a troop limit by realm size (recruitment pools freeze when over), excommunicated realms lose
//             military-order units, crusade mercenaries go home after the crusade, rebels rise in unhappy
//             towns, home towns and the capital raise militia when besieged.
//   World     an optional great plague and its years of turmoil, trusted allies share sight of their towns,
//             AI money relief every so many turns.
//
// HOW TO USE IT
//   All the data is in the MODDER DATA block: CFG (costs, thresholds, turn counts), COUNTERS (the event counter
//   names it switches), SECTORS (building chains and their counters), LOAN_CHAINS, ORDER_UNITS, ORDER_FACTIONS,
//   REBEL_NAMES and PLAGUE. The engine below names no faction, unit, chain or counter of its own. The examples
//   use stock Medieval II building chains and unit names. The counters do nothing until your
//   export_descr_buildings.txt tests them (event_counter <name> 1); without that, the bill, the levels, the troop
//   limit and the rest still run. Turn counts are in turns: BB was balanced for 2 turns a year, like the stock
//   campaign; set CFG.billScale to 50 on a 4-turn year.
//
// NEEDS
//   ::dlvaGame (dlva/game_core.nut)
//   ::dlvaUI (00_panel_kit, optional), ::dlvaSiegeReservesOwns (siege_reserves.nut, when
//   present: towns it already reinforces raise no militia), ::persistent.dlvaRealm
//
// CREDIT
//   DLV: Battlefield Balanced by Taiji and the Deus Lo Vult team. The systems and their numbers are
//   theirs; this file is a new M2EX implementation of them. Keep this credit with any copy.
// ============================================================================

local MED = ::dlvaGame.port == "medieval2"     // crusades, excommunication and recruitment pools are Medieval II only

// ======================================================================== MODDER DATA
local CFG = {
    MOD = null,                       // your mod folder name (::game.modName()), or null to run under any mod
    START_YEAR = 1080,                // only used when Campaign.year cannot be read
    gateTiers = true,                 // levels switch the gate counters for the player (BB style); AI sees them open
    levels = [100, 300, 600, 1000],
    seedPerSettlement = 25, seedCap = 290,
    settlementCost = [0, 100, 200, 500, 1000, 2000],   // by settlement level 0 village .. 5 huge
    armyEnemyLands = 500, armyBesieging = 1000, armyBesiegingEnemy = 2000,
    spyCost = 500, envoyCost = 300,
    inflationHigh = 50000, inflationExtreme = 100000,
    share = 10000, shareFee = 1000, maxShares = 10,
    loan = 10000, loanFee = 1000, maxLoans = 10,
    capitalMoveFee = 10000,
    sectorGrace = 8,                  // no sector events in the first turns
    sectorChancePct = 100,            // percent of each sector's chance (BB: 2 turns a year; use 50 on a 4-turn year)
    capacityMargin = 10,
    rebelOrder = 70, rebelChance = 25, rebelCooldown = 12,
    militiaCooldown = 10,
    crusadeMercTurns = 4,
    aiReliefEvery = 40, aiReliefBelow = 20000, aiReliefPerSettlement = 4000, aiReliefCap = 40000,
    slaveRelief = 10000,
    billScale = 100                   // percent of BB's per-turn bill (BB: 2 turns a year; use 50 on a 4-turn year)
}
// Event counters switched for your EDB. gov and mil get 1..4 appended, defence 1..5.
local COUNTERS = { gov = "gov_level_", mil = "mil_level_", defence = "defence_level_" }
// pos / neg: counters set to 1 while the sector flourishes / is in crisis (null = none). p = chance in 100 a turn.
local SECTORS = [
    { id = "agri",    label = "Agriculture", chains = ["hinterland_farms"], p = 5,  turns = 6, fee = 0,    pos = "economy_boom_agriculture", neg = "economy_crisis_agriculture" },
    { id = "trade",   label = "Markets",     chains = ["market"], p = 10, turns = 6, fee = 1000, pos = "economy_boom_market", neg = "economy_crisis_market" },
    { id = "harbour", label = "Harbours",    chains = ["port", "castle_port"], p = 10, turns = 6, fee = 1000, pos = "economy_boom_harbour", neg = "economy_crisis_harbour" },
    { id = "mines",   label = "Mines",       chains = ["hinterland_mines", "hinterland_castle_mines"], p = 10, turns = 6, fee = 1000, pos = "economy_boom_mines", neg = "economy_crisis_mines" },
    { id = "roads",   label = "Roads",       chains = ["hinterland_roads", "hinterland_castle_roads"], p = 10, turns = 4, fee = 0, pos = null, neg = "economy_crisis_roads" }
]
local LOAN_CHAINS = ["bank", "guild_merchants_guild", "guild_templars_chapter_house"]   // any one of these lends money
local LOAN_TEXT = "a bank, a merchants' guild or a Templar chapter house"
// Units of the military orders that leave an excommunicated realm (descr_unit names), and realms that keep theirs.
local ORDER_UNITS = ["Knights Templar", "Knights Hospitaller", "Teutonic Knights", "Knights of Santiago"]
local ORDER_FACTIONS = []
local REBEL_NAMES = ["Rhesus", "Spartacus", "Satres", "Skilas", "Sautes", "Primus", "Secundus", "Pontius"]
// A great plague: from a year chosen once in [fromYear, fromYear + spread), ports catch it, neighbours fall out,
// troop limits drop for turmoilTurns, and at the end some warring AI neighbours make peace. enabled = false to skip.
local PLAGUE = { enabled = true, fromYear = 1346, spread = 4, portChance = 30, standingDrop = 0.4, turmoilTurns = 32,
    peaceChance = 50, sparedCultures = ["mesoamerican"], title = "The Black Death",
    text = "The Black Death has come: plague breaks out in {n} ports. For years the realm can support fewer troops and old rivals turn on each other.",
    endTitle = "The End of Days are over!", endText = "The time of terror is over. Exhausted, {n} pairs of warring neighbours make peace." }
// ==================================================================== END MODDER DATA

local function tpyNow() {
    try { return ::dlvaGame.turnsPerYear() } catch (e) {}
    return 2
}
local ORDER_SET = {}
foreach (n in ORDER_UNITS) ORDER_SET[n] <- true
local NEW_WORLD = {}
foreach (n in PLAGUE.sparedCultures) NEW_WORLD[n] <- true
local function modOk() {
    if (CFG.MOD == null) return true
    try { return ::game.modName() == CFG.MOD } catch (e) { return false }
}
local function fillN(t, n) { local i = t.indexof("{n}"); return i == null ? t : t.slice(0, i) + n + t.slice(i + 3) }
// random numbers: Quirrel keeps rand in the "math" module; fall back to a small LCG
local RNG = { f = null, seed = 12345 }
try { RNG.f = require("math").rand } catch (e) {}
local function RAND() {
    if (RNG.f != null) try { return RNG.f() } catch (e) {}
    RNG.seed = (RNG.seed * 1103515245 + 12345) & 0x7FFFFFFF
    return RNG.seed >> 8
}
local P = "[REALM] "
local function log(m) { try { println(P + m) } catch (e) {} }
local function S(v) { try { return v == null ? "null" : v.tostring() } catch (e) { return "?" } }
local ECON_NAMES = { [-5] = "Depression", [-4] = "Deep slump", [-3] = "Slump", [-2] = "Weak", [-1] = "Sluggish", [0] = "Steady",
    [1] = "Healthy", [2] = "Growing", [3] = "Thriving", [4] = "Boom", [5] = "Overheating boom" }

// ---------------------------------------------------------------- state
local function store() {
    local s = null
    try {
        if (!("dlvaRealm" in ::persistent)) ::persistent.dlvaRealm <- {}
        s = ::persistent.dlvaRealm
    } catch (e) {
        if (!("dlvaRealmVolatile" in getroottable())) ::dlvaRealmVolatile <- {}
        s = ::dlvaRealmVolatile
    }
    local def = { init = false, lastTurn = -1, gov = 0, mil = 0, govL = 0, milL = 0, econ = 0, sectors = {}, shares = 0, loans = 0,
        defence = 2, inflation = 1, margin = CFG.capacityMargin, lv = {}, bw = 0, bl = 0, bc = 0, cap = -1, owned = {},
        startOwner = {}, siegeCd = {}, rebelCd = {}, merc = {}, crusOn = false, crusEnd = -1, bdYear = 0, bdTurn = -1,
        turmoilEnd = -1, turmoilDone = false, bill = {}, news = [], capacity = 0, usage = 0, frozen = false }
    foreach (k, v in def) if (!(k in s)) s[k] <- v
    foreach (sc in SECTORS) if (!(sc.id in s.sectors)) s.sectors[sc.id] <- { st = 0, t = 0 }
    return s
}
local function news(text, popup = false, title = "The Realm") {
    local s = store()
    s.news.insert(0, text)
    while (s.news.len() > 40) s.news.pop()
    log(text)
    if (popup) try { ::game.showHistoricEvent("points", title, text) } catch (e) { log("popup failed: " + e) }
}

// ---------------------------------------------------------------- game access
local function campaign() { try { return ::Campaign.current() } catch (e) { return null } }
local function turnNow() {
    try { return ::Campaign.current().turnNumber } catch (e) {}
    try { return ::game.turnNumber() } catch (e) {}
    return 0
}
local function yearNow() {
    try { return ::Campaign.current().year.tointeger() } catch (e) {}
    return CFG.START_YEAR + turnNow() / tpyNow()
}
local function factions() {
    local out = []
    try { local n = ::game.factionCount(); for (local i = 0; i < n; i++) { local f = ::game.faction(i); if (f != null) out.append(f) } } catch (e) {}
    return out
}
local function fname(f) { try { return f.name } catch (e) { return null } }
local function isPlayer(f) { try { return f.isPlayerControlled == 1 || f.isPlayerControlled == true } catch (e) { return false } }
local function playerFaction() {
    try { local f = ::game.localFaction(); if (f != null) return f } catch (e) {}
    foreach (f in factions()) if (isPlayer(f)) return f
    return null
}
local function alive(f) { try { return f.valid && ::dlvaGame.isAlive(f) && f.settlementCount > 0 } catch (e) { return false } }
local function money(f) { try { return f.money } catch (e) { return 0 } }
local function addMoney(f, n) {
    if (n == 0 || f == null) return
    try { f.money = f.money + n; return } catch (e) {}
    try { local m = ::game.runConsoleCommand("add_money", fname(f) + " " + n); log("add_money " + n + ": " + (m == null ? "" : m)) } catch (e) { log("add_money failed: " + e) }
}
// Reads the live counter first, so a campaign_script write in between is never missed.
local function setCounter(name, v) {
    try { if (::game.eventCounter(name) == v) return } catch (e) {}
    local ok = false
    try { ok = ::game.setEventCounter(name, v) } catch (e) {}
    if (!ok) try { ok = ::game.runScriptCommand("set_event_counter", name + " " + v) } catch (e) {}
}
local function factionById(id) {
    foreach (f in factions()) try { if (f.id == id) return f } catch (e) {}
    return null
}
local function religionName(f) {
    try { return ::dlvaGame.creedOf(f) } catch (e) {}
    return ""
}
local function cultureName(f) { try { return ::game.cultureName(f.cultureId) } catch (e) { return "" } }
local function settlements(f) {
    local out = []
    try { for (local i = 0; i < f.settlementCount; i++) { local st = f.settlement(i); if (st != null) out.append(st) } } catch (e) {}
    return out
}
local function armies(f) {
    local out = []
    try { for (local i = 0; i < f.armyCount; i++) { local a = f.army(i); if (a != null) out.append(a) } } catch (e) {}
    return out
}
local function units(a) {
    local out = []
    try { for (local i = 0; i < a.unitCount; i++) { local u = a.unit(i); if (u != null) out.append(u) } } catch (e) {}
    return out
}
local function chainAny(st, chains) {
    foreach (c in chains) try { if (st.buildingOfChain(c) != null) return true } catch (e) {}
    return false
}
local function realmHas(f, chains) { foreach (st in settlements(f)) if (chainAny(st, chains)) return true; return false }
local function rnd(pct) { return (RAND() % 100) < pct }
local function stName(st) {
    try { local t = ::game.stratText(st.name); if (t != null && t != "") return t } catch (e) {}
    try { return st.displayName } catch (e) {}
    try { return st.name } catch (e) {}
    return "?"
}
local function enumv(group, name, fallback) { try { return ::Enum[group][name] } catch (e) { return fallback } }

// ---------------------------------------------------------------- unit points (BB UnitTrained table)
local function unitPoints(u) {
    try { if (u.general != null) return 0 } catch (e) {}
    local t = null; try { t = u.type } catch (e) {}
    if (t == null) return 1
    local cat = -1, cls = -1
    try { cat = t.category } catch (e) {}
    try { cls = t.unitClass } catch (e) {}
    local C = function(n, d) { return enumv("UnitClass", n, d) }
    if (cat == enumv("UnitCategory", "infantry", 0)) {
        if (cls == C("spearmen", 4) || cls == C("missile", 2)) return 1
        return 2
    }
    if (cat == enumv("UnitCategory", "cavalry", 1)) {
        if (cls == C("heavy", 0)) return 4
        if (cls == C("skirmish", 3)) return 3
        return 2
    }
    return 1
}
local function realmUsage(f) {
    local n = 0
    foreach (a in armies(f)) foreach (u in units(a)) n += unitPoints(u)
    return n
}
local function realmSize(f) {
    local n = 0
    foreach (st in settlements(f)) { local l = 0; try { l = st.level } catch (e) {} n += 5 * (l + 1) }
    return n
}
local function capacity(f) {
    local s = store(), size = realmSize(f)
    local c = size + s.margin
    c = c * (10 + (s.defence - 2)) / 10          // defence 1: -10%, 3: +10%, 4: +20%, 5: +30%
    if (s.turmoilEnd > turnNow()) c -= 10 * (1 + size / 100 < 5 ? 1 + size / 100 : 5)
    return c
}

// ---------------------------------------------------------------- government and military
local function level(points) { local l = 0; foreach (t in CFG.levels) if (points >= t) l++; return l }
local function applyGates(f) {
    local s = store()
    local player = isPlayer(f)
    for (local i = 1; i <= 4; i++) {
        setCounter(COUNTERS.gov + i, (!CFG.gateTiers || !player || s.govL >= i) ? 1 : 0)
        setCounter(COUNTERS.mil + i, (!CFG.gateTiers || !player || s.milL >= i) ? 1 : 0)
    }
    if (player) for (local d = 1; d <= 5; d++) setCounter(COUNTERS.defence + d, s.defence == d ? 1 : 0)
}
local function addPoints(kind, n, why) {
    if (n == 0) return
    local s = store()
    if (kind == "gov") { s.gov += n; if (s.gov < 0) s.gov = 0 } else { s.mil += n; if (s.mil < 0) s.mil = 0 }
    if (why != null && n >= 5) log(kind + " +" + n + " " + why)
}
local function checkLevels(f) {
    local s = store()
    local gl = level(s.gov), ml = level(s.mil)
    if (gl > s.govL) { s.govL = gl; news("Government level " + gl + ": your administration earns new trust (" + s.gov + " points).", true, "Government advances") }
    if (ml > s.milL) { s.milL = ml; news("Military level " + ml + ": your captains have learned their trade (" + s.mil + " points).", true, "Military advances") }
    applyGates(f)
}

// Diffs since the realm's last turn: upgrades, buildings, captures, battles, destroyed foes, crusade targets.
local function scoreTurn(f) {
    local s = store(), lv = {}, owned = {}, bc = 0, captured = 0
    foreach (st in settlements(f)) {
        local rid = "r" + st.regionId, l = 0
        try { l = st.level } catch (e) {}
        try { bc += st.buildingCount } catch (e) {}
        lv[rid] <- l
        owned[rid] <- true
        if (rid in s.lv) { if (l > s.lv[rid]) addPoints("gov", 8 * (l - s.lv[rid]), "upgrade " + stName(st)) }
        else if (s.init) {
            captured++
            addPoints("mil", [1, 3, 4, 5, 6, 10][l < 6 ? l : 5], "took " + stName(st))
            addPoints("gov", 2, null)
            try {
                local prev = factionById(st.previousOwnerId)
                if (prev != null && !alive(prev) && fname(prev) != "slave") { addPoints("mil", 15, "destroyed " + fname(prev)); news("The last stronghold of " + S(prev.displayName) + " has fallen to us.") }
            } catch (e) {}
            try { if (st.takenByCrusade != null) addPoints("mil", 10, "crusade target") } catch (e) {}
        }
    }
    foreach (rid, v in s.owned) if (!(rid in owned)) addPoints("gov", -5, "lost " + rid)
    if (s.init && bc > s.bc) addPoints("gov", bc - s.bc < 5 ? bc - s.bc : 5, null)
    local bw = 0, bl = 0
    try { bw = f.battlesWon; bl = f.battlesLost } catch (e) {}
    if (s.init) { if (bw > s.bw) addPoints("mil", 3 * (bw - s.bw), "battles won"); if (bl > s.bl) addPoints("mil", bl - s.bl, null) }
    // governance: governors at work, low defence spending, a heavy treasury
    local gov = 0
    foreach (st in settlements(f)) try { if (st.governor != null) gov++ } catch (e) {}
    addPoints("gov", gov < 5 ? gov : 5, null)
    if (s.defence == 1) addPoints("gov", 3, null)
    local m = money(f)
    if (m >= CFG.inflationExtreme) addPoints("gov", 2, null); else if (m >= CFG.inflationHigh) addPoints("gov", 1, null)
    s.lv = lv; s.owned = owned; s.bc = bc; s.bw = bw; s.bl = bl
}

// ---------------------------------------------------------------- costs
local function fieldCost(f) {
    local total = 0, armiesOut = 0, agents = 0
    local T = function(n, d) { return enumv("CharacterType", n, d) }
    try {
        for (local i = 0; i < f.characterCount; i++) {
            local c = f.character(i)
            if (c == null) continue
            local ty = -1, enemy = false, besieging = false
            try { ty = c.typeId } catch (e) {}
            try { enemy = c.inEnemyTerritory } catch (e) {}
            if (ty == T("namedCharacter", 7) || ty == T("general", 6)) {
                local a = null; try { a = c.army } catch (e) {}
                if (a == null) continue
                try { besieging = a.besiegedSettlement != null || a.besiegedFort != null } catch (e) {}
                if (besieging) { total += enemy ? CFG.armyBesiegingEnemy : CFG.armyBesieging; armiesOut++ }
                else if (enemy) { total += CFG.armyEnemyLands; armiesOut++ }
            } else if (enemy) {
                if (ty == T("spy", 1) || ty == T("assassin", 2)) { total += CFG.spyCost; agents++ }
                else if (ty == T("diplomat", 3) || ty == T("priest", 9) || ty == T("princess", 5)) { total += CFG.envoyCost; agents++ }
            }
        }
    } catch (e) { log("field cost: " + e) }
    return [total, armiesOut, agents]
}
local function defenceCost(usage, lvl) {
    local over = usage > 50 ? usage - 50 : 0
    local c = over * (100 + 10 * (lvl - 1)) / 10 + 500 * (lvl - 1)
    c = c * CFG.billScale / 100
    return (c + 125) / 250 * 250
}
local function rate() { return (store().econ + 5) * 2 * CFG.billScale / 100 }   // percent per turn on a share or a loan (scaled like the bill)

// ---------------------------------------------------------------- economy
// No sector events in the first SECTOR_GRACE turns, the chance per sector is scaled to 4 turns
// a year (BB balanced it for 2), and at most one new sector event per turn.
local function sectorStep(f) {
    local s = store()
    local fresh = turnNow() < CFG.sectorGrace, fired = false
    foreach (sc in SECTORS) {
        local st = s.sectors[sc.id]
        if (st.st == 3) { st.st = 0; continue }                 // one quiet turn after an event
        if (st.st == 1 || st.st == 2) {
            st.t++
            if (st.t >= sc.turns) {
                s.econ += st.st == 1 ? 1 : -1
                if (sc.neg != null) setCounter(sc.neg, 0)
                if (sc.pos != null) setCounter(sc.pos, 0)
                news(sc.label + ": things are back to normal.")
                st.st = 3; st.t = 0
            }
            continue
        }
        if (!realmHas(f, sc.chains) || fresh || fired) continue
        local p = sc.p * CFG.sectorChancePct / 100
        if (rnd(p)) {
            fired = true
            st.st = 1; st.t = 0; s.econ--
            if (sc.neg != null) setCounter(sc.neg, 1)
            if (sc.fee > 0) addMoney(f, -sc.fee)
            news(sc.label + " are in crisis" + (sc.fee > 0 ? " (" + sc.fee + " florins lost)" : "") + ". Income from them falls for " + sc.turns + " turns.", true, sc.label + " in crisis")
        } else if (sc.pos != null && rnd(p)) {
            fired = true
            st.st = 2; st.t = 0; s.econ++
            setCounter(sc.pos, 1)
            news(sc.label + " are flourishing. Income from them rises for " + sc.turns + " turns.", true, sc.label + " flourishing")
        }
    }
    if (s.econ > 5) s.econ = 5
    if (s.econ < -5) s.econ = -5
}
local function treasuryStep(f) {
    local s = store(), bill = {}
    local m = money(f)
    local inf = m >= CFG.inflationExtreme ? 3 : (m >= CFG.inflationHigh ? 2 : 1)
    if (inf != s.inflation) {
        if (inf == 1) news("Prices are stable again.", true, "No inflation")
        else if (inf == 2) news("Money floods the realm: high inflation doubles settlement and field costs. Bring the treasury under " + CFG.inflationHigh + ".", true, "High inflation")
        else news("Inflation is exploding: settlement and field costs triple. Bring the treasury under " + CFG.inflationExtreme + ".", true, "Extreme inflation")
        s.inflation = inf
    }
    local sc = 0
    foreach (st in settlements(f)) { local l = 0; try { l = st.level } catch (e) {} sc += CFG.settlementCost[l < 6 ? l : 5] }
    local fc = fieldCost(f)
    s.usage = realmUsage(f)
    local dc = defenceCost(s.usage, s.defence)
    local interest = s.loans * CFG.loan * rate() / 100
    local returns = s.shares * CFG.share * rate() / 100
    bill.settlements <- sc * inf * CFG.billScale / 100
    bill.field <- fc[0] * inf * CFG.billScale / 100
    bill.armiesOut <- fc[1]
    bill.agentsOut <- fc[2]
    bill.defence <- dc
    bill.interest <- interest
    bill.returns <- returns
    bill.inflation <- inf
    bill.total <- returns - bill.settlements - bill.field - dc - interest
    addMoney(f, bill.total)
    s.bill = bill
    log("bill " + bill.total + " (settlements -" + bill.settlements + ", field -" + bill.field + ", defence -" + dc + ", interest -" + interest + ", returns +" + returns + ")")
    // total loss of the depot: 5%, 10% in a boom or a depression
    if (s.shares > 0 && rnd(s.econ >= 4 || s.econ <= -4 ? 10 : 5)) {
        news("Your banker has fled with the whole depot of " + (s.shares * CFG.share) + " florins.", true, "Total loss of your depot!")
        s.shares = 0
    }
}

// ---------------------------------------------------------------- unit limit
local function limitStep(f) {
    local s = store()
    s.capacity = capacity(f)
    if (s.usage == 0) s.usage = realmUsage(f)
    local over = s.usage > s.capacity
    if (over != s.frozen) news(over ? (MED ? "The realm cannot support more troops: recruitment pools stop refilling until the army shrinks or the realm grows."
        : "The realm cannot support more troops: raise no more until the army shrinks or the realm grows.") : "The realm can support new troops again.", over, "Unit limit")
    s.frozen = over
    if (MED) foreach (st in settlements(f)) try { st.recruitPoolFrozen = over } catch (e) {}   // Rome has no pools: there the limit only warns
}

// ---------------------------------------------------------------- war
local function excommunicationStep(f) {
    local ex = false
    try { ex = f.isExcommunicated } catch (e) {}
    if (!ex || ORDER_FACTIONS.indexof(fname(f)) != null) return
    local gone = 0
    foreach (a in armies(f)) foreach (u in units(a)) {
        local n = null; try { n = u.type.name } catch (e) {}
        if (n != null && (n in ORDER_SET)) { try { u.soldiers = 0; gone++ } catch (e) {} }
    }
    if (gone > 0 && isPlayer(f)) news("Excommunicated: " + gone + " units of the military orders have left your service.", true, "The orders leave you")
}
local function crusadeStep(f) {
    local s = store(), c = null
    try { c = ::Campaign.current().crusade } catch (e) {}
    if (c == null) return
    local on = false; try { on = c.target != null } catch (e) {}
    local fn = fname(f)
    if (on) {
        if (!(fn in s.merc)) s.merc[fn] <- []
        foreach (a in armies(f)) foreach (u in units(a)) {
            local m = false, cr = false, id = 0
            try { m = u.isMercenary; cr = u.isCrusading; id = u.id } catch (e) {}
            if (m && cr && id != 0 && s.merc[fn].indexof(id) == null) s.merc[fn].append(id)
        }
        return
    }
    if (!(fn in s.merc) || s.merc[fn].len() == 0) return
    if (s.crusEnd < 0 || turnNow() - s.crusEnd < CFG.crusadeMercTurns) return
    local ids = {}; foreach (i in s.merc[fn]) ids[i] <- true
    local gone = 0
    foreach (a in armies(f)) foreach (u in units(a)) {
        local id = 0; try { id = u.id } catch (e) {}
        if (id in ids) { try { u.soldiers = 0; gone++ } catch (e) {} }
    }
    s.merc[fn] = []
    if (gone > 0 && isPlayer(f)) news(gone + " crusade mercenaries have gone home now the crusade is over.", true, "Crusaders go home")
}
local function crusadeWatch() {
    local s = store(), c = null
    try { c = ::Campaign.current().crusade } catch (e) {}
    local on = false; try { on = c != null && c.target != null } catch (e) {}
    if (s.crusOn && !on) s.crusEnd = turnNow()
    s.crusOn = on
}
local function slave() { foreach (f in factions()) if (fname(f) == "slave") return f; return null }
local function garrisonTypes(st) {
    local out = []
    local a = null; try { a = st.army } catch (e) {}
    if (a != null) foreach (u in units(a)) { local n = null; try { if (u.general == null) n = u.type.name } catch (e) {} if (n != null && out.indexof(n) == null) out.append(n) }
    return out
}
local function rebelStep(f) {
    local s = store(), sl = slave(), t = turnNow()
    if (sl == null) return
    foreach (st in settlements(f)) {
        local lvl = 0, order = 100, sieged = 0
        try { lvl = st.level; order = st.publicOrderLastTurn; sieged = st.siegeCount } catch (e) { continue }
        if (lvl < 2 || order >= CFG.rebelOrder || sieged > 0) continue
        local key = "r" + st.regionId
        if ((key in s.rebelCd) && t - s.rebelCd[key] < CFG.rebelCooldown) continue
        if (!rnd(CFG.rebelChance)) continue
        local types = garrisonTypes(st)
        if (types.len() == 0) continue
        local x = st.tileX, y = st.tileY, army = null, sub = 0
        try { if (st.subFactionId >= 0) sub = st.subFactionId } catch (e) {}
        local idx = -1; try { idx = ::units.indexOf(types[0]) } catch (e) {}
        foreach (d in [[2, 0], [-2, 0], [0, 2], [0, -2], [2, 2], [-2, -2], [2, -2], [-2, 2], [1, 0], [0, 1]]) {
            if (army != null) break
            try { if (!::game.isTileFree(x + d[0], y + d[1])) continue } catch (e) {}
            try { army = sl.spawnArmy(REBEL_NAMES[RAND() % REBEL_NAMES.len()], "", enumv("CharacterType", "namedCharacter", 7), "", "", x + d[0], y + d[1], 30 + RAND() % 15, false, sub, idx, 3, 0, 0, -1) } catch (e) { log("rebel spawn: " + e) }
        }
        if (army == null) continue
        local n = 3 + lvl
        for (local i = 0; i < n; i++) try { army.createUnit(types[i % types.len()], 2 + RAND() % 2, 0, 0, -1) } catch (e) {}
        try { army.besiegeSettlement(st, false) } catch (e) { log("rebel siege: " + e) }
        s.rebelCd[key] <- t
        news("Discontent boils over: rebels rise and besiege " + stName(st) + ".", true, "Rebellion")
    }
}
local function militiaStep(f) {
    local s = store(), t = turnNow(), fn = fname(f)
    local cap = null; try { cap = f.capital } catch (e) {}
    foreach (st in settlements(f)) {
        if ("dlvaSiegeReservesOwns" in getroottable() && ::dlvaSiegeReservesOwns(st)) continue
        local sieged = 0; try { sieged = st.siegeCount } catch (e) {}
        if (sieged <= 0) continue
        local key = "r" + st.regionId
        if ((key in s.siegeCd) && t - s.siegeCd[key] < CFG.militiaCooldown) continue
        local isCap = false; try { isCap = cap != null && cap.regionId == st.regionId } catch (e) {}
        local home = (key in s.startOwner) && s.startOwner[key] == fn
        if (!isCap && !home) continue
        local types = garrisonTypes(st)
        if (types.len() == 0) continue
        local a = null; try { a = st.army } catch (e) {}
        if (a == null) try { a = st.createGarrisonArmy() } catch (e) {}
        if (a == null) continue
        local n = isCap ? 6 : 4, made = 0
        for (local i = 0; i < n; i++) try { if (a.createUnit(types[i % types.len()], 2, 0, 0, -1) != null) made++ } catch (e) {}
        s.siegeCd[key] <- t
        if (made > 0 && isPlayer(f)) news("The people of " + stName(st) + " take up arms against the besiegers: " + made + " units of militia.", true, "The town rises")
    }
}

// ---------------------------------------------------------------- world
local function neighboursAtWar(a, b) {
    try { return ::Campaign.current().checkStance(enumv("DiplomaticRelation", "war", 4), a, b) } catch (e) {}
    return false
}
local function blackDeath() {
    local s = store(), y = yearNow(), t = turnNow()
    if (!PLAGUE.enabled) return
    if (s.bdYear == 0) s.bdYear = PLAGUE.fromYear + RAND() % (PLAGUE.spread > 0 ? PLAGUE.spread : 1)
    if (s.bdTurn >= 0 || y < s.bdYear) return
    s.bdTurn = t
    s.turmoilEnd = t + PLAGUE.turmoilTurns
    local hit = 0, all = factions()
    foreach (f in all) {
        if (!alive(f) || (cultureName(f) in NEW_WORLD)) continue
        foreach (st in settlements(f)) {
            local port = false; try { port = st.hasPort } catch (e) {}
            if (port && rnd(PLAGUE.portChance)) try { st.plagued = true; hit++ } catch (e) {}
        }
    }
    // the end of days: neighbours turn on each other
    foreach (a in all) {
        if (!alive(a) || isPlayer(a) || (cultureName(a) in NEW_WORLD)) continue
        foreach (b in all) {
            if (a == b || !alive(b) || fname(b) == "slave") continue
            local nb = false; try { nb = a.isNeighbourFaction(b) } catch (e) {}
            if (!nb) continue
            try { local v = ::dlvaGame.regard(a, b); if (v != null && v > -PLAGUE.standingDrop) ::dlvaGame.setRegard(a, b, v - PLAGUE.standingDrop) } catch (e) {}
        }
    }
    news(fillN(PLAGUE.text, hit), true, PLAGUE.title)
}
local function turmoilEnd() {
    local s = store()
    if (s.turmoilDone || s.turmoilEnd < 0 || turnNow() < s.turmoilEnd) return
    s.turmoilDone = true
    local all = factions(), made = 0
    foreach (a in all) {
        if (!alive(a) || isPlayer(a) || fname(a) == "slave") continue
        foreach (b in all) {
            if (a.id >= b.id || !alive(b) || isPlayer(b) || fname(b) == "slave") continue
            local nb = false; try { nb = a.isNeighbourFaction(b) } catch (e) {}
            if (!nb || !neighboursAtWar(a, b) || !rnd(PLAGUE.peaceChance)) continue
            try { if (::Campaign.current().setStance(enumv("DiplomaticRelation", "peace", 1), a, b)) made++ } catch (e) {}
        }
    }
    news(fillN(PLAGUE.endText, made), true, PLAGUE.endTitle)
}
local function trustedAllies(me) {
    local c = campaign(), seen = 0
    if (c == null || me == null) return
    foreach (f in factions()) {
        if (f == me || !alive(f)) continue
        local allied = false, standing = 0.0
        try { allied = c.checkStance(enumv("DiplomaticRelation", "alliance", 0), f, me) } catch (e) {}
        if (!allied) continue
        try { standing = ::dlvaGame.regard(f, me) } catch (e) {}
        if (standing <= 0.4) continue
        foreach (st in settlements(f)) {
            local x = st.tileX, y = st.tileY
            for (local dx = -3; dx <= 3; dx++) for (local dy = -3; dy <= 3; dy++) try { me.revealTile(x + dx, y + dy) } catch (e) {}
            seen++
        }
    }
    store().allyTowns <- seen
}
local function aiRelief(f) {
    local t = turnNow()
    if (fname(f) == "slave") { if (money(f) < 0) addMoney(f, CFG.slaveRelief); return }
    if (t == 0 || t % CFG.aiReliefEvery != 0 || money(f) >= CFG.aiReliefBelow) return
    local g = CFG.aiReliefPerSettlement * f.settlementCount
    addMoney(f, g < CFG.aiReliefCap ? g : CFG.aiReliefCap)
}

// ---------------------------------------------------------------- turn
local function firstRun(me) {
    local s = store()
    foreach (f in factions()) foreach (st in settlements(f)) try { s.startOwner["r" + st.regionId] <- fname(f) } catch (e) {}
    local n = 0; try { n = me.settlementCount } catch (e) {}
    s.gov = n * CFG.seedPerSettlement < CFG.seedCap ? n * CFG.seedPerSettlement : CFG.seedCap
    s.mil = s.gov
    s.govL = level(s.gov); s.milL = level(s.mil)
    local use = realmUsage(me), size = realmSize(me)
    s.margin = use - size + CFG.capacityMargin > CFG.capacityMargin ? use - size + CFG.capacityMargin : CFG.capacityMargin
    try { s.cap = me.capital.regionId } catch (e) {}
    if (!("firstTurn" in s)) s.firstTurn <- turnNow()
    scoreTurn(me)
    s.init = true
    log("first run: " + n + " settlements, points " + s.gov + "/" + s.mil + ", units " + use + ", size " + size + ", margin " + s.margin)
}
local function playerTurn(me) {
    local s = store(), t = turnNow()
    if (s.lastTurn == t) return
    s.lastTurn = t
    if (!s.init) firstRun(me)
    else scoreTurn(me)
    // capital moved while the old one is still ours
    local cap = -1; try { cap = me.capital.regionId } catch (e) {}
    if (cap != s.cap) log("capital region " + s.cap + " -> " + cap)
    // the engine may settle the capital during the opening turns: no fee for the first two
    local settled = ("firstTurn" in s) && t > s.firstTurn + 1
    if (settled && s.cap >= 0 && cap >= 0 && cap != s.cap && (("r" + s.cap) in s.owned)) {
        addMoney(me, -CFG.capitalMoveFee)
        news("The court moves to a new capital at a cost of " + CFG.capitalMoveFee + " florins.", true, "A new capital")
    }
    s.cap = cap
    if (MED) crusadeWatch()
    foreach (step in MED ? [sectorStep, treasuryStep, limitStep, excommunicationStep, crusadeStep, rebelStep, militiaStep]
        : [sectorStep, treasuryStep, limitStep, rebelStep, militiaStep]) try { step(me) } catch (e) { log("step failed: " + e) }
    try { blackDeath() } catch (e) { log("black death: " + e) }
    try { turmoilEnd() } catch (e) { log("turmoil end: " + e) }
    try { trustedAllies(me) } catch (e) { log("allies: " + e) }
    checkLevels(me)
}
local function aiTurn(f) {
    applyGates(f)
    foreach (step in MED ? [excommunicationStep, crusadeStep, militiaStep, aiRelief] : [militiaStep, aiRelief]) try { step(f) } catch (e) { log("ai step failed for " + S(fname(f)) + ": " + e) }
}
::events.on("FactionTurnStart", function(e) {
    if (!modOk()) return
    local f = null; try { f = e.faction } catch (x) {}
    if (f == null) return
    try { if (isPlayer(f)) playerTurn(f); else aiTurn(f) } catch (x) { log("turn: " + x) }
})
::events.on("campaignMapLoaded", function(...) {
    if (!modOk()) return
    local me = playerFaction(), cur = null
    try { cur = ::Campaign.current().currentFaction } catch (e) {}
    if (me != null && (cur == null || cur.id == me.id)) try { applyGates(me) } catch (e) {}
})

// ---------------------------------------------------------------- actions (screen and console)
local function act(what) {
    local s = store(), me = playerFaction()
    if (me == null) return "no player faction"
    if (what == "invest") {
        if (s.shares >= CFG.maxShares) return "the depot is full"
        if (money(me) < CFG.share + CFG.shareFee) return "not enough money"
        addMoney(me, -(CFG.share + CFG.shareFee)); s.shares++; addPoints("gov", 1, null)
        news("Invested " + CFG.share + " florins (" + CFG.shareFee + " fee). Depot: " + s.shares * CFG.share + ".")
    } else if (what == "sell") {
        if (s.shares == 0) return "nothing to sell"
        local back = s.shares * (CFG.share - CFG.shareFee)
        addMoney(me, back); news("Sold the depot for " + back + " florins."); s.shares = 0
    } else if (what == "borrow") {
        if (s.loans >= CFG.maxLoans) return "credit line exhausted"
        if (!realmHas(me, LOAN_CHAINS)) return "needs " + LOAN_TEXT
        addMoney(me, CFG.loan - CFG.loanFee); s.loans++
        news("Borrowed " + CFG.loan + " florins (" + CFG.loanFee + " fee). Credit: " + s.loans * CFG.loan + ".")
    } else if (what == "repay") {
        if (s.loans == 0) return "no credit"
        local due = s.loans * (CFG.loan + CFG.loanFee)
        if (money(me) < due) return "not enough money"
        addMoney(me, -due); s.loans = 0; news("Repaid the whole credit: " + due + " florins.")
    } else if (what.len() == 2 && what[0] == 'd') {
        local l = what.slice(1).tointeger()
        if (l < 1 || l > 5) return "bad level"
        s.defence = l; applyGates(me); news("Defence spending set to level " + l + ".")
    } else return "unknown action"
    return "ok"
}
::dlva_realm_act <- function(what) { return act(what) }
::dlva_realm_force_turn <- function() { store().lastTurn = -1; local me = playerFaction(); if (me != null) playerTurn(me); return "ok" }
::dlva_realm_probe <- function() {
    local s = store(), me = playerFaction()
    log("turn " + turnNow() + " year " + yearNow() + " player " + S(fname(me)) + " init " + S(s.init))
    log("gov " + s.gov + " L" + s.govL + "  mil " + s.mil + " L" + s.milL + "  econ " + s.econ + "  shares " + s.shares + "  loans " + s.loans + "  defence " + s.defence)
    if (me != null) log("usage " + realmUsage(me) + " size " + realmSize(me) + " capacity " + capacity(me) + " margin " + s.margin + " frozen " + S(s.frozen))
    foreach (k, v in s.bill) log("  bill " + k + " " + S(v))
    foreach (sc in SECTORS) log("  sector " + sc.id + " state " + s.sectors[sc.id].st + " t " + s.sectors[sc.id].t)
    log("black death year " + s.bdYear + " struck turn " + s.bdTurn + " turmoil to " + s.turmoilEnd)
    return "see [REALM] lines in the log"
}

// ---------------------------------------------------------------- screen (Religious War kit, ::dlvaUI.kit)
local ui = { tab = 0 }
local function K() { return ::dlvaUI.kit }
local function later(fn) { try { K().pending.append(fn) } catch (e) { try { fn() } catch (x) { log("action failed: " + x) } } }
local function doAct(what) {
    later(function() {
        local r = act(what)
        if (r != "ok") try { K().toast("The Realm: " + r + ".", 240) } catch (e) {}
    })
}
local function levelFrac(points) {
    local lo = 0, hi = CFG.levels[0]
    foreach (i, t in CFG.levels) { if (points >= t) { lo = t; hi = i + 1 < CFG.levels.len() ? CFG.levels[i + 1] : t } }
    local f = hi > lo ? (points - lo).tofloat() / (hi - lo) : 1.0
    return [f > 1.0 ? 1.0 : f, hi]
}
local function statLine(k, label, value, x, y, w, col = null) {
    local labelW = (w * 0.58).tointeger()
    k.label(label, x, y, labelW, 24, 15, k.C.muted, -1)
    k.label(value, x + labelW + 8, y, w - labelW - 8, 24, 15, col == null ? k.C.body : col, 1)
}
local function drawTreasury(a, s, me) {
    local k = K(), x = a.x, y = a.y, w = a.w, h = a.h
    local m = money(me), b = s.bill, cw = (w - 16) / 2
    // left: purse and last bill
    k.card(x, y, cw, h)
    k.label("The Purse", x, y + 8, cw, 30, 20, k.C.gold, 0, true)
    k.rule(x + 30, y + 40, cw - 60)
    local yy = y + 56, lx = x + 24, lw = cw - 48
    statLine(k, "Gold", m + " florins", lx, yy, lw, k.C.gold); yy += 28
    statLine(k, "Inflation", (["", "none", "high: costs x2", "extreme: costs x3"])[s.inflation], lx, yy, lw, s.inflation > 1 ? k.C.warn : k.C.body); yy += 28
    statLine(k, "Economy", ECON_NAMES[s.econ] + " (" + s.econ + ")", lx, yy, lw, s.econ < 0 ? k.C.bad : (s.econ > 2 ? k.C.good : k.C.body)); yy += 24
    k.bar(lx, yy, lw, 14, (s.econ + 5) / 10.0, s.econ < 0 ? k.C.bad : k.C.good)
    k.hover(lx, yy, lw, 14, "The economy runs from -5 (depression) to +5 (boom). Interest on shares and loans is " + rate() + "% a turn.")
    yy += 30
    k.text("Last turn's bill", lx, yy, 16, k.C.gold, true); yy += 28
    if ("total" in b) {
        statLine(k, "Settlements", "-" + b.settlements, lx, yy, lw); yy += 24
        statLine(k, "Armies and agents abroad (" + b.armiesOut + " / " + b.agentsOut + ")", "-" + b.field, lx, yy, lw); yy += 24
        statLine(k, "Defence spending", "-" + b.defence, lx, yy, lw); yy += 24
        statLine(k, "Interest on credit", "-" + b.interest, lx, yy, lw); yy += 24
        statLine(k, "Returns on the depot", "+" + b.returns, lx, yy, lw, k.C.good); yy += 24
        k.rule(lx, yy + 2, lw); yy += 18
        statLine(k, "Total", (b.total >= 0 ? "+" : "") + b.total, lx, yy, lw, b.total < 0 ? k.C.bad : k.C.good)
    } else k.para("No bill yet: the realm's costs are paid at the start of each turn.", lx, yy, lw, 60, 14, k.C.muted)
    // right: depot, credit, sectors
    local rx = x + cw + 16
    k.card(rx, y, cw, h)
    k.label("Bankers and Merchants", rx, y + 8, cw, 30, 20, k.C.gold, 0, true)
    k.rule(rx + 30, y + 40, cw - 60)
    yy = y + 56; lx = rx + 24
    statLine(k, "Depot", (s.shares * CFG.share) + "  (" + s.shares + " of " + CFG.maxShares + " shares)", lx, yy, lw); yy += 32
    local bw = (lw - 12) / 2
    if (k.button("Invest " + CFG.share, lx, yy, bw, 34, s.shares < CFG.maxShares && m >= CFG.share + CFG.shareFee,
            "Buy a share for " + CFG.share + " plus a " + CFG.shareFee + " fee. It earns " + rate() + "% a turn but can be lost in a crash.")) doAct("invest")
    if (k.button("Sell depot", lx + bw + 12, yy, bw, 34, s.shares > 0, "Sell every share for " + (CFG.share - CFG.shareFee) + " each.")) doAct("sell")
    yy += 48
    statLine(k, "Credit", (s.loans * CFG.loan) + "  (" + s.loans + " of " + CFG.maxLoans + " loans)", lx, yy, lw, s.loans > 0 ? k.C.warn : k.C.body); yy += 32
    if (k.button("Borrow " + CFG.loan, lx, yy, bw, 34, s.loans < CFG.maxLoans,
            "Borrow " + CFG.loan + " (" + CFG.loanFee + " fee) at " + rate() + "% a turn. Needs " + LOAN_TEXT + ".")) doAct("borrow")
    if (k.button("Repay all", lx + bw + 12, yy, bw, 34, s.loans > 0, "Repay " + (s.loans * (CFG.loan + CFG.loanFee)) + " florins.")) doAct("repay")
    yy += 52
    k.text("Sectors of the economy", lx, yy, 16, k.C.gold, true); yy += 28
    foreach (sc in SECTORS) {
        local st = s.sectors[sc.id], word = (["quiet", "in crisis", "flourishing", "recovering"])[st.st]
        if (st.st == 1 || st.st == 2) word += ", " + (sc.turns - st.t) + " turns left"
        statLine(k, sc.label, word, lx, yy, lw, st.st == 1 ? k.C.bad : (st.st == 2 ? k.C.good : k.C.muted)); yy += 24
    }
}
local function drawState(a, s, me) {
    local k = K(), x = a.x, y = a.y, w = a.w, h = a.h, cw = (w - 16) / 2
    foreach (i, d in [{ name = "Government", pts = s.gov, lvl = s.govL, tip = "Government points come from buildings, governors, conquests and sound finances. Level 4 opens great markets and merchants' quarters." },
                     { name = "Military", pts = s.mil, lvl = s.milL, tip = "Military points come from battles, sieges and conquests. Level 3 opens castle barracks, level 4 armouries." }]) {
        local cx = x + i * (cw + 16)
        local hit = k.hover(cx, y, cw, 150, d.tip)
        k.card(cx, y, cw, 150, hit.hovered)
        k.label(d.name, cx, y + 8, cw, 30, 20, k.C.gold, 0, true)
        k.label("Level " + d.lvl, cx, y + 42, cw, 34, 26, k.C.body, 0, true)
        local lf = levelFrac(d.pts)
        k.bar(cx + 24, y + 86, cw - 48, 20, lf[0], k.C.gold)
        k.label(d.pts + " points" + (d.lvl < CFG.levels.len() ? ", next level at " + lf[1] : ", highest level"), cx, y + 112, cw, 24, 13, k.C.muted, 0)
    }
    local yy = y + 170
    k.card(x, yy, w, h - 170)
    k.label("Defence spending", x, yy + 8, w, 30, 20, k.C.gold, 0, true)
    k.label("Level " + s.defence + ", " + defenceCost(s.usage, s.defence) + " florins a turn", x, yy + 40, w, 24, 15, k.C.body, 0)
    local TIPS = ["Level 1: thrift. +3 government a turn, but 10% fewer troops.", "Level 2: ordinary upkeep of walls and garrisons.",
                  "Level 3: +1 free upkeep and +1 recruitment slot at walls and castles, 10% more troops.",
                  "Level 4: +2 free upkeep and +1 slot, 20% more troops.", "Level 5: +3 free upkeep and +2 slots, 30% more troops."]
    local bw = 150, bx = x + (w - (bw * 5 + 12 * 4)) / 2
    for (local l = 1; l <= 5; l++) {
        local L = l
        if (k.button("Level " + l, bx + (l - 1) * (bw + 12), yy + 76, bw, 38, true, TIPS[l - 1] + " Costs " + defenceCost(s.usage, l) + " a turn.", s.defence == l) && s.defence != l) doAct("d" + L)
    }
    k.para(TIPS[s.defence - 1], x + 60, yy + 130, w - 120, 50, 14, k.C.muted)
    if (s.turmoilEnd > turnNow()) k.label(PLAGUE.title + ": " + (s.turmoilEnd - turnNow()) + " turns left", x, yy + 186, w, 24, 15, k.C.bad, 0)
}
local function drawArmy(a, s, me) {
    local k = K(), x = a.x, y = a.y, w = a.w, h = a.h, cw = (w - 16) / 2
    k.card(x, y, cw, 200)
    k.label("Troops under arms", x, y + 8, cw, 30, 20, k.C.gold, 0, true)
    k.label(s.usage + " of " + s.capacity, x, y + 44, cw, 40, 30, s.frozen ? k.C.bad : k.C.body, 0, true)
    k.bar(x + 24, y + 96, cw - 48, 22, s.capacity > 0 ? s.usage.tofloat() / s.capacity : 0.0, s.frozen ? k.C.bad : k.C.gold)
    k.hover(x + 24, y + 96, cw - 48, 22, "Capacity grows with your settlements: 5 points for each level of each town. Over the limit, recruitment freezes.")
    k.para(s.frozen ? "The realm cannot feed more troops: recruitment is frozen until you are under the limit." : "Recruitment is open.", x + 24, y + 132, cw - 48, 60, 14, s.frozen ? k.C.bad : k.C.muted)
    local rx = x + cw + 16
    k.card(rx, y, cw, 200)
    k.label("Allies and the world", rx, y + 8, cw, 30, 20, k.C.gold, 0, true)
    local yy = y + 50
    k.para(("allyTowns" in s && s.allyTowns > 0) ? "Trusted allies share sight of " + s.allyTowns + " towns." : "No ally trusts you enough to share sight of their towns.", rx + 24, yy, cw - 48, 44, 14, k.C.body); yy += 50
    k.para(s.turmoilEnd > turnNow() ? PLAGUE.title + ": " + (s.turmoilEnd - turnNow()) + " turns of turmoil left." : "The world is free of plague, for now.", rx + 24, yy, cw - 48, 44, 14, k.C.body)
    // news
    local ny = y + 216, nh = h - 216
    k.card(x, ny, w, nh)
    k.label("News of the realm", x, ny + 6, w, 30, 18, k.C.gold, 0, true)
    k.feed("realm_news", s.news, x + 16, ny + 42, w - 32, nh - 54)
}
local function drawScreen(a) {
    local k = K(), s = store(), me = playerFaction()
    if (me == null) { k.label("No player faction.", a.x, a.y, a.w, 30, 15, k.C.muted, -1); return }
    local got = k.tabRow(["Treasury", "State", "Army"], a.x, a.y, ui.tab, 200, 34,
        ["Gold, the bill, investments, loans and the economy", "Government and military levels, defence spending", "Troop limit, allies, and the realm's news"])
    if (got >= 0) later(function() { ui.tab = got })
    k.label("The year " + yearNow(), a.x + 640, a.y, a.w - 640, 34, 14, k.C.muted, 1)
    local b = { x = a.x, y = a.y + 50, w = a.w, h = a.h - 50 }
    if (ui.tab == 0) drawTreasury(b, s, me)
    else if (ui.tab == 1) drawState(b, s, me)
    else drawArmy(b, s, me)
}
try {
    ::dlvaUI.kit.register({ id = "realm", name = "Realm", title = "The Realm", subtitle = "Treasury, government, and military capacity", order = 4, icon = "tab_realm",
        tip = "Realm: treasury, government and military, defence spending, troop limit", draw = drawScreen })
} catch (e) { log("panel kit unavailable: " + e) }
::dlva_realm_toggle <- function() { try { return ::dlvaUI.kit.toggle("realm") } catch (e) { return false } }
log("loaded")
