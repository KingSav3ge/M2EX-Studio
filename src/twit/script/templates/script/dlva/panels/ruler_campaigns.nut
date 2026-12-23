// ============================================================================
// dlva/panels/ruler_campaigns.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// For a few realms, the great ruler of the start must live to see his work done (after Rome's
// "Alexander lives" goal). Player only. When you play a realm listed in CAMPAIGNS and its ruler at the start
// is the named man, a notice sets out his campaign: the places to hold (or how many towns) and the year to
// hold them by. Won while he lives and still rules: a sum for the treasury, optional event counters (for a
// trait or a building) and a line in the chronicle. If he dies, loses the crown, or the year passes first,
// the campaign is lost and the game goes on. A row whose realm is not in play, or whose ruler is someone
// else, never starts.
//
// HOW TO USE IT
//   All the data is in CAMPAIGNS. The engine code below names no faction, region or person. A row:
//     id, faction (descr_sm_factions name), ruler (part of the ruler's name, as descr_strat spells it)
//     by = last calendar year, money = florins on success, title (his title on success), text (the goal)
//     hold = ["Region_Province", ...]   every region must be held;  or  count = n towns
//     counters = [["name", value], ...] set on success (optional)
//   The examples are three rulers of the stock Medieval II 1080 campaign, with stock region names.
//
// NEEDS
//   ::dlvaInc (01_event_engine), ::dlvaUI (a toast, when present)
// ============================================================================

// ======================================================================== MODDER DATA
local CAMPAIGNS = [
    { id = "alfonso", faction = "spain", ruler = "Alfonso", by = 1090, money = 6000, title = "Emperor of All Spain",
      hold = ["Leon_Province", "Toledo_Province"],
      text = "Alfonso would take Toledo, the old royal city of the Visigoths, and rule as emperor of all Spain." },
    { id = "alexius", faction = "byzantium", ruler = "Alexius", by = 1100, money = 8000, title = "Restorer of the Empire",
      hold = ["Constantinople_Province", "Nicaea_Province", "Smyrna_Province"],
      text = "Alexius would win back Nicaea and the coast of Asia from the Turks before he dies." },
    { id = "william", faction = "england", ruler = "William", by = 1087, money = 5000, title = "Conqueror",
      count = 6, counters = [["campaign_william_won", 1]],
      text = "William would hold six towns, from Normandy to the North, while he lives." },
]
// ==================================================================== END MODDER DATA

local function I() { return ::dlvaInc }
local function log(m) { try { println("[LIVES] " + m) } catch (e) {} }
local function st() { return I().store("lives", { runs = {} }) }   // id -> { key, state, name }
local function nameOf(r) { try { return r.displayName } catch (e) {} try { return r.shortName } catch (e) {} return "?" }
local function keyOf(r) { try { return r.shortName + "|" + r.birthYear + "|" + r.birthSeason } catch (e) { return "" } }
local function leader(f) { try { local r = f.leader; return r != null && r.isAlive ? r : null } catch (e) { return null } }
local function named(r, part) {
    foreach (k in ["displayName", "shortName", "fullName"]) { try { local v = r[k]; if (v != null && v.tostring().indexof(part) != null) return true } catch (e) {} }
    return false
}
local function holds(f, c) {
    if ("count" in c) { try { return f.settlementCount >= c.count } catch (e) { return false } }
    foreach (k in c.hold) if (I().ownerId(I().settlementOf(I().region(k))) != f.id) return false
    return true
}
local function goal(c) {
    if ("count" in c) return c.count + " towns"
    local out = ""
    foreach (i, k in c.hold) {
        local s = I().settlementOf(I().region(k))
        out += (i == 0 ? "" : (i == c.hold.len() - 1 ? " and " : ", ")) + (s == null ? k : I().townName(s))
    }
    return out
}
local function setCounters(list) {
    foreach (c in list) {
        try { ::game.setEventCounter(c[0], c[1]); continue } catch (e) {}
        try { ::game.runScriptCommand("set_event_counter", c[0] + " " + c[1]) } catch (e) { log("counter " + c[0] + " failed") }
    }
}
local function finish(f, c, run, won, why) {
    run.state = won ? "won" : "lost"
    local who = run.name
    if (won) {
        try { f.money = f.money + c.money } catch (e) {}
        if ("counters" in c) setCounters(c.counters)
        I().show("POINTS", c.title, who + " has lived to see it done: " + goal(c) + " are held. " + c.money + " florins come to the treasury.", false, -1, -1, [f.id])
        I().chronicle(who + " of " + I().fname(f) + " is hailed " + c.title + ".")
        try { ::dlvaUI.kit.toast("Victory: " + c.title, 600) } catch (e) {}
    } else {
        I().show("POINTS", "The campaign of " + who + " is over", why + " The great design is left unfinished, but the realm goes on.", false, -1, -1, [f.id])
        I().chronicle("The campaign of " + who + " ended unfinished: " + why)
    }
    log(c.id + " " + run.state + (why == "" ? "" : ": " + why))
}
local function step(q) {
    local p = I().player()
    if (p == null) return
    local S = st().runs, year = q / 4
    foreach (c in CAMPAIGNS) {
        if (c.faction != p.name) continue
        if (!(c.id in S)) {
            local r = leader(p)
            if (r == null || !named(r, c.ruler) || year > c.by) { S[c.id] <- { key = "", state = "never", name = "" }; continue }
            S[c.id] <- { key = keyOf(r), state = "open", name = nameOf(r) }
            I().show("POINTS", "The campaign of " + nameOf(r), c.text + "\n\nHold " + goal(c) + " by " + c.by + " while " + nameOf(r) + " lives and rules. " +
                "If he dies first, the campaign is lost, though the realm goes on.", false, -1, -1, [p.id])
            log(c.id + " started for " + nameOf(r))
            continue
        }
        local run = S[c.id]
        if (run.state != "open") continue
        local r = leader(p)
        if (r == null || keyOf(r) != run.key) { finish(p, c, run, false, run.name + " no longer rules."); continue }
        if (holds(p, c)) { finish(p, c, run, true, ""); continue }
        if (year > c.by) finish(p, c, run, false, "The year " + c.by + " has passed.")
    }
}
local BOOT = { done = false }
local function boot() {
    if (BOOT.done || !("dlvaInc" in getroottable())) return
    BOOT.done = true
    I().onQuarter(function(q) { try { step(q) } catch (e) { log("step: " + e) } })
    log("registered, " + CAMPAIGNS.len() + " campaigns")
}
boot()
::events.on("campaignTick", function(...) { if (!BOOT.done) try { boot() } catch (e) { log("boot failed: " + e) } })

// Console: sq ::dlva_lives_status()
::dlva_lives_status <- function() {
    local out = ""
    foreach (id, run in st().runs) out += id + " " + run.state + (run.name == "" ? "" : " (" + run.name + ")") + "; "
    if (out == "") out = "no campaign started"
    foreach (c in CAMPAIGNS) if ("hold" in c) foreach (k in c.hold) if (I().region(k) == null) log("NOT FOUND region " + k + " (" + c.id + ")")
    log(out); return out
}
log("loaded")
