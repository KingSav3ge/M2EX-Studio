// ============================================================================
// realm_plague.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence. Idea: emperorofthegreatunknown (M2EX Discord).
//
// Strikes one faction with the plague: every settlement it holds and, if you like, every character on the map.
// Does nothing until it is called, from the console or from another script:
//   sq ::dlva_plague_realm("france")          settlements and characters
//   sq ::dlva_plague_realm("france", false)   settlements only
//   sq ::dlva_plague_lift("france")           ends it in the settlements
// The engine spreads the plague and ends it as usual. A sick character cannot be cured by script: he recovers
// or dies in the engine's own time.
// Log: "[PLAGUE]".
// ============================================================================

local function log(m) { try { println("[PLAGUE] " + m) } catch (e) {} }
local function realm(name) {
    try {
        for (local i = 0; i < ::game.factionCount(); i++) {
            local f = ::game.faction(i)
            if (f != null && f.name == name) return f
        }
    } catch (e) { log("factions: " + e) }
    return null
}
local function towns(f, sick) {
    local n = 0
    for (local i = 0; i < f.settlementCount; i++) {
        try {
            local s = f.settlement(i)
            if (s == null || s.plagued == sick) continue
            if (sick) { s.plagueTurns = 0; s.plagueDeaths = 0 }
            s.plagued = sick
            if (s.plagued == sick) n++
        } catch (e) { log("settlement: " + e) }
    }
    return n
}
::dlva_plague_realm <- function(name, characters = true) {
    local f = realm(name)
    if (f == null) return "no faction called " + name
    local n = towns(f, true), c = 0
    if (characters) for (local i = 0; i < f.characterCount; i++) {
        try {
            local k = f.character(i)
            if (k == null || k.hasPlague) continue
            k.hasPlague = true
            if (k.hasPlague) c++
        } catch (e) { log("character: " + e) }
    }
    local t = name + ": plague in " + n + " settlements, " + c + " characters sick"
    log(t)
    return t
}
::dlva_plague_lift <- function(name) {
    local f = realm(name)
    if (f == null) return "no faction called " + name
    local t = name + ": plague ended in " + towns(f, false) + " settlements"
    log(t)
    return t
}
log("loaded")
