// ============================================================================
// 01_purse.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Pays a realm through its king's purse, so the money shows in the income forecast (the number in brackets)
// and is paid once, with the rest of the turn's income. Several scripts can share it: each names its own source.
//
//   ::dlvaPurse.put(faction, "foraging", 120)   this source now pays 120 a turn, until it is put to something else
//   ::dlvaPurse.put(faction, "foraging", 0)     and now nothing
//   ::dlvaPurse.of(faction, "foraging")         what the source pays now
//   ::dlvaPurse.total(faction)                  what all sources pay together
//
// Call put at the faction's own FactionTurnStart. Don't add the same money to Faction.money as well: it would be
// paid twice.
//
// NEEDS
//   ::persistent.dlvaPurse. Medieval II only: Rome has no king's purse.
// Console: sq ::dlva_purse_sources()   Log: "[PURSES]".
// ============================================================================

local function log(m) { try { println("[PURSES] " + m) } catch (e) {} }
local function store() {
    if (!("dlvaPurse" in ::persistent)) ::persistent.dlvaPurse <- {}
    return ::persistent.dlvaPurse
}
local function of(f, source) {
    local S = store(), k = "f" + f.id
    return k in S && source in S[k] ? S[k][source] : 0
}
local function total(f) {
    local S = store(), k = "f" + f.id, n = 0
    if (k in S) foreach (v in S[k]) n += v
    return n
}
// The engine works the turn's income out before FactionTurnStart, and again only when something else changes it.
// So the difference goes into the forecast by hand. A later rebuild reads the purse and finds the same sum.
// projectedIncome is written without the games but read with them taken off: writing back what was read shows
// how much that is.
local function forecast(f, delta) {
    local seen = f.projectedIncome
    f.projectedIncome = seen
    local games = seen - f.projectedIncome
    f.projectedIncome = seen + games + delta
}
local function put(f, source, amount) {
    amount = amount.tointeger()
    local delta = amount - of(f, source)
    if (delta == 0) return
    f.kingsPurse = f.kingsPurse + delta
    local S = store(), k = "f" + f.id
    if (!(k in S)) S[k] <- {}
    if (amount == 0) S[k].$rawdelete(source)
    else S[k][source] <- amount
    try { forecast(f, delta) } catch (e) { log("forecast: " + e) }
}
::dlvaPurse <- { put = put, of = of, total = total }
::dlva_purse_sources <- function() {
    local n = 0
    foreach (k, t in store()) foreach (source, v in t) { n++; log(k + " " + source + ": " + v) }
    return n + " payments"
}
log("loaded")
