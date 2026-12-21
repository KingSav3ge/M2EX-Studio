// ============================================================================
// small_realm_income.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Income floor for tiny realms via Faction.kingsPurse (own purse + stipend), re-applied each quarter
// and on load.
//
// SETTINGS
//   STIPEND by settlement count. Rebel faction name (slave).
//
// NEEDS
//   ::dlvaRex (00_core.nut)
//   ::dlvaInc
//
// small-realm purse - a royal income floor for realms of one to three
// settlements, so a one-town kingdom can keep its lord's household in the field.
//   1 settlement: +600 a turn   2: +400   3: +200   4 or more: nothing.
// Applied as Faction.kingsPurse = the realm's own purse + the stipend, re-applied
// every quarter and on load (the realm's own purse is remembered the first time).
// Rebels are excluded. Console: sq ::dlva_purse_probe()   Log: "[PURSE]".
//
// REX SET
//   Rome has no king's purse: 00_core.nut adds the stipend to the treasury at the faction's turn start,
//   so it is not shown as income.
// ============================================================================

local P = "[PURSE] "
local function log(m) { try { println(P + m) } catch (e) {} }
local function I() { return ::dlvaInc }
local function st() { return I().store("purse", { own = {}, given = {} }) }
local STIPEND = [0, 600, 400, 200]

local function apply() {
    local S = st(), n = 0
    foreach (f in I().factions()) {
        local name = "", towns = 0, cur = 0
        try { name = f.name; towns = f.settlementCount; cur = ::dlvaRex.purseOf(f) } catch (e) { continue }
        if (name == "slave" || name == "") continue
        local k = "f" + f.id
        local given = k in S.given ? S.given[k] : 0
        if (!(k in S.own)) S.own[k] <- cur - given
        local want = towns >= 1 && towns < STIPEND.len() ? STIPEND[towns] : 0
        if (want == given && cur == S.own[k] + given) continue
        try { if (!::dlvaRex.setKingsPurse(f, S.own[k] + want)) throw "refused"; S.given[k] <- want; n++ } catch (e) { log("set failed for " + name + ": " + e) }
    }
    if (n > 0) log("purse set for " + n + " realms")
}

local BOOT = { done = false }
local function boot() {
    if (BOOT.done || !("dlvaInc" in getroottable())) return
    BOOT.done = true
    I().onQuarter(function(q) { apply() })
    try { apply() } catch (e) { log("first apply: " + e) }
    log("registered")
}
boot()
::events.on("campaignTick", function(...) { if (!BOOT.done) try { boot() } catch (e) { log("boot failed: " + e) } })
::dlva_purse_probe <- function() {
    local S = st()
    foreach (f in I().factions()) {
        local k = "f" + f.id
        if (k in S.given && S.given[k] > 0) try { log(f.name + ": towns " + f.settlementCount + ", purse " + ::dlvaRex.purseOf(f) + " (+" + S.given[k] + ")") } catch (e) {}
    }
}
log("loaded")
