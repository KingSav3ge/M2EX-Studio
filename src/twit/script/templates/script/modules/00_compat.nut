// ============================================================================
// 00_compat.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// The loader. It finds out which engine is running and loads that engine's own script set:
//   M2EX (Medieval II)  ->  every module in script/m2ex
//   REX (Rome)          ->  every module in script/rex
// The two sets are written separately for their games and shipped side by side. This file holds no game
// logic and no stand-ins: it only picks the set.
//
// Install: script/modules/00_compat.nut (this file), script/m2ex/, script/rex/, script/dlva/ and script/ui/.
// The game's main.nut loads everything in script/modules; this is the only file that goes there.
//
// SETTINGS
//   ENGINE: "auto" (default), "m2ex" or "rex". Set it by hand only if auto ever picks the wrong set.
//   MOD: "" (default) loads under every mod. Set it to your mod's folder name and the set loads only while
//        ::game.modName() answers that, so your scripts stay out of other people's mods.
//
// How it decides: ::scripting.port() answers "medieval2" or "romans". REX's API says to branch on it
// rather than on which members happen to exist.
//
// Log lines: "[COMPAT]". A module that fails shows as "[COMPAT] MOD FAILED [rex.<name>]: <error>".
// Console: sq ::dlva_compat_probe()
// ============================================================================

local P = "[COMPAT] "
local ENGINE = "auto"
local MOD = ""
local SETS = { medieval2 = "m2ex", romans = "rex" }
local function log(m) { try { println(P + m) } catch (e) {} }

local function pick() {
    if (ENGINE == "m2ex" || ENGINE == "rex") return ENGINE
    local port = null
    try { port = ::scripting.port() } catch (e) { log("scripting.port() failed: " + e) }
    if (port != null && (port in SETS)) return SETS[port]
    log("unknown engine " + port + ": loading nothing (set ENGINE at the top of 00_compat.nut)")
    return null
}

local STATE = { set = null, loaded = [], failed = [] }
local function load(set) {
    local names = []
    try { names = ::scripting.listModules(set) } catch (e) { log("cannot list script/" + set + ": " + e); return }
    names.sort()                    // listModules already sorts; kept so load order never depends on it
    foreach (n in names) {
        try { require(n); STATE.loaded.append(n) }
        catch (e) { STATE.failed.append(n); log("MOD FAILED [" + n + "]: " + e) }
    }
    log(set + ": " + STATE.loaded.len() + " modules loaded, " + STATE.failed.len() + " failed")
}

local function ourMod() {
    if (MOD == "") return true
    try { return ::game.modName() == MOD } catch (e) { log("game.modName() failed: " + e); return true }
}

if (ourMod()) {
    STATE.set = pick()
    if (STATE.set != null) load(STATE.set)
} else log("not loading: running mod is not " + MOD)

::dlva_compat_probe <- function() {
    local port = null
    try { port = ::scripting.port() } catch (e) {}
    log("port " + port + ", setting " + ENGINE + ", set " + STATE.set)
    log("loaded " + STATE.loaded.len() + ", failed " + STATE.failed.len())
    foreach (n in STATE.failed) log("  failed: " + n)
}
