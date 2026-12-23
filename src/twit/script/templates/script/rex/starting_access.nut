// ============================================================================
// starting_access.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Open borders at the start of a campaign. descr_strat can make two realms allies, or vassal and lord, but
// has no line for military access. On the first turn(s) this script grants it, both ways, between
//   - every vassal and its lord, read from the campaign itself (CONFIG.VASSALS), and
//   - the pairs listed in PACTS,
// and, optionally, between every pair of allies (CONFIG.ALLIES). Realms at war are skipped, access that
// already exists is left alone and nothing is ever revoked, so diplomacy takes over afterwards.
// Trade rights are left out on purpose: Campaign.setStance(trade) toggles, and the engine does not report
// trade rights set at the start, so a script could cancel them by accident.
//
// HOW TO USE IT
//   All the data is in CONFIG and PACTS. The engine code below names no faction. The examples are two pacts
//   of 1080 between stock Medieval II factions.
// ============================================================================

// ======================================================================== MODDER DATA
local CONFIG = {
    LAST_TURN = 1,       // highest turn number that still counts as the start
    VASSALS = true,      // open borders between every vassal and its lord
    ALLIES = false,      // open borders between every pair of allies too
    MOD = null,          // your mod folder name to run only under it, e.g. "YOUR_MOD_FOLDER"; null runs under any
}
// [faction, faction]: open borders both ways at the start
local PACTS = [
    ["sicily", "papal_states"],     // 1080: at Ceprano Robert Guiscard swore fealty to Pope Gregory
    ["venice", "byzantium"],        // 1082: Venice's fleet against the Normans, for trading rights in the Empire
]
// ==================================================================== END MODDER DATA

local WAR = 600         // FactionDiplomacy.state while at war
local ALLIED = 0        // FactionDiplomacy.state while allied
local P = "[ACCESS] "
local function log(m) { try { println(P + m) } catch (e) {} }
local function camp() { try { return ::Campaign.current() } catch (e) { return null } }
local function byName(n) { try { return camp().factionByName(n) } catch (e) { return null } }
local function inPlay(f) { try { return f != null && f.settlementCount > 0 && f.name != "slave" } catch (e) { return false } }
local function look(a, b) { try { return camp().diplomacyWith(a.id, b.id) } catch (e) { return null } }
local function atWar(a, b) { local d = look(a, b); try { return d != null && d.state == WAR } catch (e) { return false } }
local function flag(d, k) { try { return d != null && d[k] == true } catch (e) { return false } }
local function allied(d) { try { return d != null && d.state == ALLIED } catch (e) { return false } }

local function grant(a, b) {
    try {
        if (a.hasMilitaryAccess(b)) return 0
        a.setMilitaryAccess(b, true)
        if (a.hasMilitaryAccess(b)) return 1        // counted only when it can be read back
        log(a.name + " into " + b.name + ": the engine refused")
    } catch (e) { log("grant failed: " + e) }
    return 0
}
local function pact(a, b) {
    if (!inPlay(a) || !inPlay(b) || atWar(a, b)) return 0
    return grant(a, b) + grant(b, a)
}
local function realms() {
    local out = [], n = 0
    try { n = ::game.factionCount() } catch (e) {}
    for (local i = 0; i < n; i++) { try { local f = ::game.faction(i); if (inPlay(f)) out.append(f) } catch (e) {} }
    return out
}
local function applyAll() {
    local all = realms(), ties = 0, made = 0
    foreach (a in all) foreach (b in all) {
        if (a.id >= b.id) continue
        local d = look(a, b), e = look(b, a)
        local tie = (CONFIG.VASSALS && (flag(d, "isProtectorate") || flag(e, "isProtectorate"))) || (CONFIG.ALLIES && (allied(d) || allied(e)))
        if (!tie) continue
        ties++
        made += pact(a, b)
    }
    foreach (p in PACTS) made += pact(byName(p[0]), byName(p[1]))
    log(ties + " ties and " + PACTS.len() + " pacts read, " + made + " grants made")
}

local RUN = { turn = -1 }
::events.on("FactionTurnStart", function(e) {
    if (CONFIG.MOD != null) { try { if (::game.modName() != CONFIG.MOD) return } catch (x) { return } }
    local t = -1
    try { t = camp().turnNumber } catch (x) { return }
    if (t == RUN.turn) return
    RUN.turn = t
    if (t <= CONFIG.LAST_TURN) try { applyAll() } catch (x) { log("failed: " + x) }
})
// Console: sq ::dlva_access_probe()
::dlva_access_probe <- function() {
    foreach (p in PACTS) {
        local a = byName(p[0]), b = byName(p[1])
        try { log(p[0] + " / " + p[1] + ": " + a.hasMilitaryAccess(b) + " / " + b.hasMilitaryAccess(a)) } catch (e) { log(p[0] + " / " + p[1] + ": not in play") }
    }
    return "see system.log.txt"
}
log("loaded")
