// ============================================================================
// dlva/panels.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// The panel bundle for Medieval II and Rome, behind one switch: the panel kit and its launcher bar, the
// ledger and treasury, the realm and its state, the heir and council, favour at court, ambitions, vassals,
// goods, changing crowns and options. Off, it loads nothing at all.
//
// These are features as well as screens: the realm pays upkeep, lords gain favour, goods give income. Leave
// one out with skip in script/dlva/panels_config.nut.
//
// SETTINGS
//   The switch: "ui_panels on" in the mod's data/descr_caps_ex.txt. Everything else: script/dlva/panels_config.nut
//   and script/dlva/panels/art.nut. An engine without this file in its base scripts: require("dlva.panels") from
//   your own module.
//
// Console: sq ::dlva_panels_status()      Log lines: "[PANELS]".
// ============================================================================

local P = "[PANELS] "
local function log(m) { try { println(P + m) } catch (e) {} }

// In load order. The first three hold no game data and serve the rest, so skip does not apply to them.
local CORE = ["event_engine", "options", "customs_engine"]
local PANELS = ["realm_ledger", "realm_systems", "court_heir_and_council", "court_favour", "realm_ambitions",
    "vassal_annexation", "goods_of_the_land", "take_up_another_crown"]
local EXTRA = ["culture_mechanics", "regional_cultures", "prestige_victories", "technology_spread", "opening_book",
    "ruler_campaigns", "unit_upgrades", "faith_leaders_and_holy_wars", "faith_yearly_practices"]
local MEDIEVAL = ["unit_upgrades", "faith_leaders_and_holy_wars", "faith_yearly_practices"]

local STATE = { on = false, why = "", loaded = [], failed = [] }
local CFG = { enabled = null, skip = [], extra = [] }
try { foreach (k, v in require("dlva.panels_config")) CFG[k] <- v } catch (e) { log("panels_config: " + e) }

local function switchedOn() {
    if (CFG.enabled != null) { STATE.why = "panels_config.nut"; return CFG.enabled == true }
    try { local on = ::game.uiPanels() == true; STATE.why = "descr_caps_ex.txt"; return on } catch (e) {}
    STATE.why = "this engine has no ui_panels setting and panels_config.nut does not set one"
    return false
}
local function load(name) {
    try { require("dlva.panels." + name); STATE.loaded.append(name) }
    catch (e) { STATE.failed.append(name); log("FAILED [" + name + "]: " + e) }
}

STATE.on = switchedOn()
if (STATE.on) {
    local rome = false
    try { rome = ::scripting.port() == "romans" } catch (e) {}
    try {
        if (!("dlvaUIArt" in getroottable())) ::dlvaUIArt <- clone require("dlva.panels.art")[rome ? "rex" : "m2ex"]
        require("dlva.panel_kit")
        require("dlva.game_core")
        foreach (n in CORE) load(n)
        foreach (n in PANELS) if (CFG.skip.indexof(n) == null && !(rome && MEDIEVAL.indexof(n) != null)) load(n)
        foreach (n in CFG.extra) {
            if (EXTRA.indexof(n) == null) log("extra: there is no panel called " + n)
            else if (rome && MEDIEVAL.indexof(n) != null) log("extra: " + n + " is for Medieval II only")
            else load(n)
        }
    } catch (e) { log("could not start: " + e) }
    log("on (" + STATE.why + "): " + STATE.loaded.len() + " parts loaded, " + STATE.failed.len() + " failed")
} else log("off (" + STATE.why + ")")

::dlva_panels_status <- function() {
    log((STATE.on ? "on" : "off") + ", set by " + STATE.why)
    foreach (n in STATE.loaded) log("  loaded " + n)
    foreach (n in STATE.failed) log("  failed " + n)
}
return STATE
