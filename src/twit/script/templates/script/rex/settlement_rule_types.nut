// ============================================================================
// settlement_rule_types.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Form of rule per settlement (native / settlers / royal governor) kept as a building chain the script
// places; capture asks the human ruler, AI chooses by rule. Idea from EB II, no EB code.
//
// SETTINGS
//   Building chain/level names (dlva_admin, dlva_admin_castle), effects in EDB, the choice rule.
//
// NEEDS
//   ::dlvaRex (00_core.nut)
//   ::dlvaInc
//
// Province administration - every settlement is held under one form of
// rule, kept in the buildings dlva_admin (cities) / dlva_admin_castle (castles):
//   native   "Native Rule"     +1 law, +1 happiness, extra levies of the
//                              region's own troops
//   settlers "Settlers"        +1 growth, +1 farming; 2% of the people turn
//                              to the ruler's faith each quarter
//   governor "Royal Governor"  +2 law, +1 trade
// The levels can't be built by hand; this module places them.
//  - Campaign start: each settlement gets governor where most people share the
//    ruler's faith and the town is large (level 3+), settlers where they share
//    it in smaller places, native rule where they don't. Rebels: native rule.
//  - A settlement that changes hands loses its old administration. AI rulers
//    pick by the same rule. A human ruler gets native rule at once and a card:
//    "Send settlers?" - if declined, "Appoint a royal governor?" - if declined,
//    native rule stays.
//  - A missing building (city/castle conversion) is put back each quarter.
// Idea from Europa Barbarorum II's government buildings.
// Console: sq ::dlva_province_probe()   Log: "[PROVINCE]".
//
// REX SET
//   No castle levels and no faith drift (Rome has neither).
// ============================================================================

local P = "[PROVINCE] "
local function log(m) { try { println(P + m) } catch (e) {} }
local function I() { return ::dlvaInc }
local function st() { return I().store("province", { init = false, owner = {}, branch = {} }) }
local LEVEL = { native = "admin_native", settlers = "admin_settlers", governor = "admin_governor" }
local NAME = { native = "native rule", settlers = "settlers", governor = "a royal governor" }
local CHAINS = ["dlva_admin", "dlva_admin_castle"]
local DRIFT = 0.02

local function key(s) { try { return "r" + s.regionId } catch (e) { return null } }
local function levelFor(s, b) { return LEVEL[b] }      // Rome has no castles, so no _c levels
local function has(s, b) { try { return s.hasBuildingLevel(levelFor(s, b), true) } catch (e) { return false } }
local function fname(f) { try { return f.name } catch (e) { return "" } }

local function place(s, b) {
    foreach (c in CHAINS) try { s.destroyBuilding(c, false) } catch (e) {}
    local made = null
    try { made = s.createBuilding(levelFor(s, b)) } catch (e) { log("createBuilding " + levelFor(s, b) + ": " + e) }
    if (made == null) { log("could not place " + levelFor(s, b) + " in " + I().townName(s)); return false }
    st().branch[key(s)] <- b
    return true
}

local function aiPick(f, s) {
    if (fname(f) == "slave") return "native"
    local same = false, lvl = 0
    // Rome has no faiths: a town built by the owner's own culture counts as settled by it
    try { local b = ::Campaign.current().factionById(s.planFactionId); same = b != null && b.cultureId == f.cultureId } catch (e) {}
    try { lvl = s.level } catch (e) {}
    if (!same) return "native"
    return lvl >= 3 ? "governor" : "settlers"
}

local function find(fid, rid) {
    local f = I().factionById(fid)
    if (f == null) return null
    try { for (local i = 0; i < f.settlementCount; i++) { local s = f.settlement(i); if (s != null && s.regionId == rid) return s } } catch (e) {}
    return null
}

local function choose(d, b) {
    local s = find(d.f, d.r)
    if (s == null) return
    if (place(s, b)) I().chronicle(I().townName(s) + " is now held under " + NAME[b] + ".", d.r)
}

local function handlers() {
    I().handle("prov_settlers", {
        accept = function(d) { choose(d, "settlers") },
        decline = function(d) {
            I().ask("prov_governor", d.f, "A royal governor for " + d.n + "?",
                "Should a crown official govern " + d.n + " directly?\n\n" +
                "Accept: Royal Governor - +2 law, +1 trade.\n" +
                "Decline: keep Native Rule - +1 law, +1 happiness, and the local lords raise extra levies of their own troops for us.", d)
        },
        ai = function(d) { return false }
    })
    I().handle("prov_governor", {
        accept = function(d) { choose(d, "governor") },
        decline = function(d) { },
        ai = function(d) { return false }
    })
}

local function conquered(f, s) {
    local k = key(s)
    if (!I().isPlayer(f)) { place(s, aiPick(f, s)); return }
    place(s, "native")
    local n = I().townName(s)
    I().ask("prov_settlers", f.id, "How shall " + n + " be ruled?",
        n + " is ours. For now its own lords keep their seats under Native Rule.\n\n" +
        "Accept: send Settlers - +1 growth, +1 farming, and the people slowly turn to our faith, but the local lords' extra levies are lost.\n" +
        "Decline: consider other arrangements (a royal governor, or keeping native rule).",
        { f = f.id, r = s.regionId, n = n })
}

local function drift(f, s) {}       // Rome has no faiths to drift

local function step(q) {
    local S = st(), first = !S.init, placed = 0, changed = 0
    foreach (f in I().factions()) {
        local fid = -1; try { fid = f.id } catch (e) { continue }
        local n = 0; try { n = f.settlementCount } catch (e) {}
        for (local i = 0; i < n; i++) {
            local s = null; try { s = f.settlement(i) } catch (e) {}
            if (s == null) continue
            local k = key(s)
            if (k == null) continue
            if (first || !(k in S.owner)) {
                S.owner[k] <- fid
                if (place(s, aiPick(f, s))) placed++
                continue
            }
            if (S.owner[k] != fid) {
                S.owner[k] <- fid
                changed++
                conquered(f, s)
                continue
            }
            local b = k in S.branch ? S.branch[k] : "native"
            if (!has(s, b)) place(s, b)
            if (b == "settlers") drift(f, s)
        }
    }
    S.init = true
    if (placed > 0 || changed > 0) log("quarter " + I().label(q) + ": placed " + placed + ", changed hands " + changed)
}

local BOOT = { done = false }
local function boot() {
    if (BOOT.done || !("dlvaInc" in getroottable())) return
    BOOT.done = true
    handlers()
    I().onQuarter(step)
    log("registered")
}
boot()
::events.on("campaignTick", function(...) { if (!BOOT.done) try { boot() } catch (e) { log("boot failed: " + e) } })
::dlva_province_probe <- function() {
    local S = st(), c = { native = 0, settlers = 0, governor = 0 }
    foreach (k, b in S.branch) if (b in c) c[b] = c[b] + 1
    log("init " + S.init + "; native " + c.native + ", settlers " + c.settlers + ", governor " + c.governor)
}
::dlva_province_set <- function(regionId, branch) {
    foreach (f in I().factions()) {
        local s = null; try { s = find(f.id, regionId) } catch (e) {}
        if (s != null && (branch in LEVEL)) { log("set " + regionId + " -> " + branch + ": " + place(s, branch)); return }
    }
    log("no settlement in region " + regionId + " or bad branch (native/settlers/governor)")
}
log("loaded")
