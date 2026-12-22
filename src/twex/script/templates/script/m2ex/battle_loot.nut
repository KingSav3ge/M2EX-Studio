// ============================================================================
// battle_loot.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence. Idea: Tato (M2EX Discord).
//
// After a won battle each surviving unit may improve its weapons or armour from captured gear. The chance
// rises with how decisive the victory was and with the unit's experience. Every faction plays by the same rule.
//
// SETTINGS
//   CONFIG below. LIVE = false (the default) only writes to the log what would be given.
//   The engine limits how far a unit can be upgraded, so a unit already at its best is passed over.
//
// Console: sq ::dlva_loot_status()   Log: "[LOOT]".
// ============================================================================
// ======================================================================== MODDER DATA
local CONFIG = {
    LIVE = false,
    MOD = null,                 // your mod folder name; null runs under any mod
    CHANCE = { close = 3, average = 6, clear = 10, crushing = 20 },   // percent for each unit
    PER_CHEVRON = 1,            // percent more for each point of experience (0-9)
    ARMOUR_SHARE = 50,          // of 100 finds, how many are armour; the rest are weapons
    MAX_PER_BATTLE = 4,         // units improved in one battle at most
    AI = true,                  // AI armies loot too
    REBELS = false,
}
// ==================================================================== END MODDER DATA

local ORDER = ["crushing", "clear", "average", "close"]
local rand = null
try { rand = require("math").rand } catch (e) {}
local DONE = { battles = 0, given = 0 }
local function log(m) { try { println("[LOOT] " + m) } catch (e) {} }
local function active() {
    if (CONFIG.MOD == null) return true
    try { return ::game.modName() == CONFIG.MOD } catch (e) { return false }
}
local function roll(pct) { return rand != null && rand() % 100 < pct }
local function isPlayer(f) { try { return f.isPlayerControlled == 1 || f.isPlayerControlled == true } catch (e) { return false } }
// The battle conditions answer for the general whose PostBattle event is running.
local function won() { try { return ::game.evaluateCondition("WonBattle") } catch (e) { return false } }
local function victory() {
    foreach (w in ORDER) { try { if (::game.evaluateCondition("BattleSuccess = " + w)) return w } catch (e) {} }
    return "close"
}
// Raise one level and read it back: the engine refuses a level the unit cannot have.
local function raise(u, what) {
    try {
        local was = u[what]
        u[what] = was + 1
        return u[what] > was
    } catch (e) { return false }
}

::events.on("PostBattle", function(e) {
    if (!active()) return
    local army = null, f = null
    try { army = e.characterRecord.character.army; f = army.faction } catch (x) { return }
    if (army == null || f == null) return
    try { if (army.isNavy) return } catch (x) {}
    if (f.name == "slave" ? !CONFIG.REBELS : (!isPlayer(f) && !CONFIG.AI)) return
    if (!won()) return
    local how = victory(), given = 0
    DONE.battles++
    for (local i = 0; i < army.unitCount && given < CONFIG.MAX_PER_BATTLE; i++) {
        local u = army.unit(i)
        if (u == null) continue
        local pct = CONFIG.CHANCE[how]
        try { pct += u.experience * CONFIG.PER_CHEVRON } catch (x) {}
        if (!roll(pct)) continue
        local first = roll(CONFIG.ARMOUR_SHARE) ? "armourLevel" : "weaponLevel"
        local other = first == "armourLevel" ? "weaponLevel" : "armourLevel"
        local name = "?"
        try { name = u.type.name } catch (x) {}
        if (!CONFIG.LIVE) { given++; log("dry run: " + f.name + ", " + name + " would gain " + first + " (" + how + " victory)"); continue }
        local got = raise(u, first) ? first : (raise(u, other) ? other : null)
        if (got == null) continue
        given++
        log(f.name + ", " + name + " gains " + got + " (" + how + " victory)")
    }
    DONE.given += given
})
::dlva_loot_status <- function() {
    local t = DONE.battles + " battles won, " + DONE.given + (CONFIG.LIVE ? " units improved" : " units would have improved (dry run)") + " this session"
    log(t)
    return t
}
log("loaded" + (CONFIG.LIVE ? "" : " (dry run)"))
