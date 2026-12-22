// ============================================================================
// dlva/battle_stats.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Post-battle kill statistics for both sides, shared by the M2EX and the REX set. When a battle ends
// (BattleFinished, or PostBattle for an auto-resolved one) it reads every side, army and unit from
// battle.recent() and keeps the result as a plain table. The DLVA UI shows the latest one in a
// "Battle report" window, opened by itself after a battle or from the map's context menu.
//
//   ::dlvaBattle.last          the latest report, or null
//   ::dlvaBattle.history       up to 10 reports, newest first
//   ::dlvaBattle.snapshot()    read the running battle now (returns the report, or null)
//   ::dlvaBattle.onReport(fn)  fn(report) after each new report
//   Whether the report opens by itself: ::dlvaUIReg.prefs.showBattleReport (default true).
//
// A report: { turn, type, autoResolved, sides = [{ index, result, success, factions, started, ended,
//   killed, lost, routed, prisoners, armies = [{ general, generalKills, units = [{ name, start, end,
//   killed, lost, routed, prisoners, xpGained, general }] }] }] }
//
// Log lines start with "[DLVAUI]".
// ============================================================================

if (!("dlvaBattle" in getroottable())) {
    local B = { last = null, history = [], _hooks = [], _afterFinished = false }
    local function log(m) { try { println("[DLVAUI] " + m) } catch (e) {} }
    local function g(o, k, fb = null) {
        if (o == null) return fb
        try { local v = o[k]; return v == null ? fb : v } catch (e) { return fb }
    }
    local function callOn(o, k, fb, ...) {
        if (o == null) return fb
        try { local f = o[k]; if (f == null) return fb; local v = f.acall([o].extend(vargv)); return v == null ? fb : v } catch (e) { return fb }
    }
    local TYPES = ["ambush", "failed ambush", "open field", "siege", "sally", "naval", "withdrawal", "meeting"]
    local RESULTS = { [-1] = "undecided", [0] = "defeat", [1] = "draw", [2] = "victory" }
    local SUCCESS = ["close", "average", "clear", "crushing"]

    // battle.current() is null once a battle has closed, which is when PostBattle runs, so read
    // battle.recent() first: the same record, still readable after the battle.
    local function current() {
        try { local b = ::battle.recent(); if (b != null) return b } catch (e) {}
        try { return ::battle.current() } catch (e) {}
        return null
    }
    local function turnNow() {
        try { local n = ::Campaign.current().turnNumber; if (n != null) return n } catch (e) {}
        try { local n = ::game.campaign().turnNumber; if (n != null) return n } catch (e) {}
        return -1   // not in a campaign
    }

    B.snapshot <- function() {
        local battle = current()
        if (battle == null) return null
        local rep = { turn = turnNow(), type = g(TYPES, g(battle, "conflictType", 2), "battle"),
            autoResolved = g(battle, "wasAutoResolved", false), sides = [] }
        local sides = g(battle, "sideCount", 0)
        for (local i = 0; i < sides; i++) {
            local side = callOn(battle, "side", null, i)
            if (side == null) continue
            local res = g(side, "result", -1)
            local out = { index = i, result = g(RESULTS, res, "undecided"), success = g(SUCCESS, g(side, "success", 0), ""),
                factions = [], started = g(side, "startingSoldiers", 0), ended = 0,
                fielded = 0, killed = 0, lost = 0, routed = 0, prisoners = 0, armies = [] }
            for (local f = 0; f < g(side, "factionCount", 0); f++) {
                local fac = callOn(side, "faction", null, f)
                if (fac != null) out.factions.append(g(fac, "displayName") ?? g(fac, "name", "?"))
            }
            local armies = g(side, "armyCount", 0)
            for (local a = 0; a < armies; a++) {
                local ba = callOn(side, "armyStats", null, a)
                if (ba == null) continue
                local gen = g(ba, "general")
                local rec = g(gen, "record")
                local army = { general = g(rec, "displayName") ?? g(rec, "fullName") ?? "", generalKills = g(ba, "generalKills", 0),
                    generalsKilled = g(ba, "generalsKilled", 0), units = [] }
                for (local u = 0; u < g(ba, "unitCount", 0); u++) {
                    local us = callOn(ba, "unitStats", null, u)
                    if (us == null) continue
                    local t = g(g(us, "unit"), "type")
                    local row = { name = g(t, "displayName") ?? g(t, "name", "?"), start = g(us, "soldiersStart", 0), end = g(us, "soldiersEnd", 0),
                        killed = g(us, "soldiersKilled", 0), lost = g(us, "soldiersLost", 0), routed = g(us, "soldiersRouted", 0),
                        prisoners = g(us, "prisonersCaught", 0), xpGained = g(us, "experienceGained", 0), general = g(us, "isGeneralUnit", 0) == 1 }
                    out.killed += row.killed
                    out.lost += row.lost
                    out.routed += row.routed
                    out.prisoners += row.prisoners
                    out.ended += row.end
                    out.fielded += row.start
                    army.units.append(row)
                }
                out.armies.append(army)
            }
            // The engine's own starting count leaves out generals and their officers; the units' figures do not.
            if (out.fielded > 0) out.started = out.fielded
            rep.sides.append(out)
        }
        return rep
    }

    B.onReport <- function(fn) { B._hooks.append(fn) }

    local function take(why) {
        // One report per battle: BattleFinished and then PostBattle both fire after a fought battle, while
        // an auto-resolved one may give only PostBattle. So PostBattle right after BattleFinished is skipped.
        if (why == "PostBattle" && B._afterFinished) { B._afterFinished = false; return }
        B._afterFinished = why == "BattleFinished"
        local rep = B.snapshot()
        if (rep == null || rep.sides.len() == 0) { log("battle report skipped (" + why + "): no battle to read"); return }
        B.last = rep
        B.history.insert(0, rep)
        if (B.history.len() > 10) B.history.resize(10)
        log("battle report taken (" + why + "): " + rep.sides.len() + " sides")
        foreach (i, fn in B._hooks) {
            try { fn(rep) } catch (e) { log("battle report hook " + i + ": " + e) }
        }
    }

    try { ::events.on("BattleFinished", function(...) { take("BattleFinished") }) } catch (e) { log("no BattleFinished hook: " + e) }
    try { ::events.on("PostBattle", function(...) { take("PostBattle") }) } catch (e) { log("no PostBattle hook: " + e) }

    ::dlvaBattle <- B
}
return ::dlvaBattle
