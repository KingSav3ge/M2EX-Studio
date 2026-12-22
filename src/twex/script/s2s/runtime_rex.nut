// ---- TWEX S2S runtime, REX (Rome) -------------------------------------------------------
// Written into every script TWEX converts for REX, so the script needs no other file. The M2EX
// copy is separate (runtime_m2ex.nut) and is shipped beside this one, never shared.
//
// What it stands on (engine source, src/game/scripting/sq/SqGame.cpp, built into REX by romans.vcxproj):
//   ::events.on(name, fn)                the monitors; throws on an unknown event name
//   ::game.evaluateCondition(line)       one campaign-script condition. Inside a Squirrel handler
//                                        there is NO event trigger in scope, so only conditions that
//                                        need no trigger (I_TurnNumber, RandomPercent ...) answer
//                                        right. The converter writes the others in Squirrel.
//   ::game.runScriptCommand(cmd, args)   one campaign-script command, through the engine's own parser
//   ::game.runConsoleCommand(verb, args) console_command
//   ::game.eventCounter / setEventCounter  event counters (saved by the game)
// Script counters (declare_counter) are kept here, in ::persistent, because the engine's counter
// commands need a running text script's scope and assert without one.
local S = { NS = "@NS@", vol = {}, warned = {}, g = null, game = "rex" }
S.log <- function(m) { try { ::game.log("[" + S.NS + "] " + m) } catch (x) {} }
S.once <- function(key, m) { if (!(key in S.warned)) { S.warned[key] <- true; S.log(m) } }
S.root <- function() {
    local r = null
    try {
        if (!(S.NS in ::persistent)) ::persistent[S.NS] <- {}
        r = ::persistent[S.NS]
    } catch (x) { r = S.vol }
    if (!("counters" in r)) r.counters <- {}
    if (!("ended" in r)) r.ended <- {}
    if (!("step" in r)) r.step <- 0
    if (!("stopped" in r)) r.stopped <- false
    return r
}
// ---- script counters
S.declare <- function(n) { local c = S.root().counters; if (!(n in c)) c[n] <- 0 }
S.counter <- function(n) { local c = S.root().counters; return (n in c) ? c[n] : 0 }
S.setc <- function(n, v) { S.root().counters[n] <- v.tointeger() }
S.incc <- function(n, v) { S.setc(n, S.counter(n) + v) }
S.val <- function(v) { return (typeof v == "string") ? S.counter(v) : v }
S.op <- function(a, op, b) {
    a = S.val(a); b = S.val(b)
    if (op == "+") return a + b
    if (op == "-") return a - b
    if (op == "*") return a * b
    if (op == "/") return b == 0 ? 0 : a / b
    if (op == "%") return b == 0 ? 0 : a % b
    if (op == "min") return a < b ? a : b
    if (op == "max") return a > b ? a : b
    S.once("op" + op, "unknown counter operation " + op)
    return a
}
// ---- event counters
S.ecounter <- function(n) { local v = null; try { v = ::game.eventCounter(n) } catch (x) {} return v == null ? 0 : v }
S.esetc <- function(n, v) { try { ::game.setEventCounter(n, v.tointeger()) } catch (x) { S.log("setEventCounter " + n + ": " + x) } }
// ---- comparisons and conditions
S.cmp <- function(a, op, b) {
    if (a == null) a = 0
    if (typeof a == "bool") a = a ? 1 : 0
    if (op == "=" || op == "==") return a == b
    if (op == "!=" || op == "<>") return a != b
    if (op == "<") return a < b
    if (op == "<=") return a <= b
    if (op == ">") return a > b
    if (op == ">=") return a >= b
    S.once("cmp" + op, "unknown comparison " + op)
    return false
}
S.cond <- function(line) {
    try { return ::game.evaluateCondition(line) == true } catch (x) { S.once("c" + line, "condition failed: " + line + ": " + x) }
    return false
}
// A condition that reads the event (the faction, character ...) and that the converter has no
// Squirrel form for. A build with the engine's trigger-scope change (::game.evaluateConditionAt)
// answers it right: inside a handler through evaluateCondition, inside a for_each loop against the
// loop's settlement or character. An older build answers it with no trigger: false, nearly always.
S.hasAt <- false
try { S.hasAt = "evaluateConditionAt" in ::game } catch (x) {}
S.condT <- function(e, line) {
    local loop = S.get(e, "loop")
    if (S.hasAt && loop != null) {
        try {
            if (loop == "settlement") return ::game.evaluateConditionAt(line, e.settlement) == true
            if (loop == "character") return ::game.evaluateConditionFor(line, e.character) == true
        } catch (x) { S.once("t" + line, "condition failed: " + line + ": " + x); return false }
    }
    if (!S.hasAt) S.once("t" + line, "this build gives a Squirrel script no event trigger, so this reads false: " + line)
    return S.cond(line)
}
// ---- reading the event (a payload object, or a table a for_each loop makes)
S.get <- function(e, k) {
    if (e == null) return null
    try { return e[k] } catch (x) { return null }
}
S.rec <- function(e) {
    local r = S.get(e, "characterRecord")
    if (r != null) return r
    local c = S.get(e, "character")
    return c != null ? c.record : null
}
S.chr <- function(e) {
    local c = S.get(e, "character")
    if (c != null) return c
    local r = S.get(e, "characterRecord")
    return r != null ? r.character : null
}
S.set <- function(e) { return S.get(e, "settlement") }
S.fac <- function(e) {
    local f = S.get(e, "faction")
    if (f != null) return f
    local r = S.rec(e)
    if (r != null) return r.faction
    local s = S.set(e)
    return s != null ? s.owner : null
}
S.isLocal <- function(f) {
    if (f == null) return false
    local l = null
    try { l = ::game.localFaction() } catch (x) {}
    return l != null && l.name == f.name
}
S.trait <- function(r, name) {
    if (r == null) return 0
    local v = r.traitLevel(name)
    return v == null ? 0 : v
}
S.anc <- function(r, name) { return r != null && r.hasAncillary(name) == true }
S.region <- function(e) {
    local s = S.set(e)
    local id = s != null ? s.regionId : S.get(e, "regionId")
    if (id == null) {
        local c = S.chr(e)
        if (c != null) try { id = ::game.tileRegionId(c.x, c.y) } catch (x) {}
    }
    if (id == null) return null
    try { return ::stratMap.region(id) } catch (x) { return null }
}
S.hidden <- function(e, name) { local r = S.region(e); return r != null && r.hasHiddenResource(name) == true }
// The name a `local` argument stands for: the event's (or the loop's) settlement or faction.
S.sname <- function(e) {
    local s = S.set(e)
    if (s == null) throw "no settlement in scope for local"
    return s.name
}
S.fname <- function(e) {
    local f = S.fac(e)
    if (f == null) throw "no faction in scope for local"
    return f.name
}
// ---- commands
S.cmd <- function(tok, args) {
    if (typeof args == "function") {
        try { args = args() } catch (x) { S.once("k" + tok, tok + " skipped: " + x); return false }
    }
    local ok = false
    try { ok = ::game.runScriptCommand(tok, args) == true } catch (x) { S.log(tok + " failed: " + x); return false }
    if (!ok) S.once("k" + tok + args, "command refused: " + tok + " " + args)
    return ok
}
// A command whose `local` the converter couldn't fill in. In a loop, on a build with the engine's
// trigger-scope change, it runs against the loop's settlement or character.
S.cmdIn <- function(e, tok, args) {
    local loop = S.get(e, "loop")
    if (S.hasAt && loop != null) {
        local ok = false
        try {
            if (loop == "settlement") ok = ::game.runScriptCommandAt(tok, args, e.settlement) == true
            else if (loop == "character") ok = ::game.runScriptCommandFor(tok, args, e.character) == true
            else return S.cmd(tok, args)
        } catch (x) { S.log(tok + " failed: " + x); return false }
        if (!ok) S.once("k" + tok + args, "command refused: " + tok + " " + args)
        return ok
    }
    return S.cmd(tok, args)
}
S.console <- function(verb, args) {
    try { ::game.runConsoleCommand(verb, args) } catch (x) { S.log("console " + verb + " failed: " + x) }
}
// ---- for_each
S.factions <- function() {
    local out = []
    try { for (local i = 0; i < ::game.factionCount(); i++) { local f = ::game.faction(i); if (f != null) out.append(f) } } catch (x) { S.log("factions: " + x) }
    return out
}
S.namedFaction <- function(name) {
    if (name == "local") { try { return ::game.localFaction() } catch (x) { return null } }
    foreach (f in S.factions()) if (f.name == name) return f
    return null
}
S.settlements <- function(f) {
    local out = []
    local fs = f != null ? [f] : S.factions()
    foreach (x in fs) { for (local i = 0; i < x.settlementCount; i++) { local s = x.settlement(i); if (s != null) out.append(s) } }
    return out
}
S.characters <- function(f) {
    local out = []
    local fs = f != null ? [f] : S.factions()
    foreach (x in fs) { for (local i = 0; i < x.characterCount; i++) { local c = x.character(i); if (c != null) out.append(c) } }
    return out
}
S.scope <- function(kind, it) {
    if (kind == "faction") return { loop = kind, faction = it, settlement = null, character = null, characterRecord = null }
    if (kind == "settlement") return { loop = kind, faction = it.owner, settlement = it, character = null, characterRecord = null }
    return { loop = kind, faction = it.record != null ? it.record.faction : null, settlement = null, character = it,
             characterRecord = it.record }
}
// ---- monitors and the script body
S.monitor <- function(id, ev, fn) {
    if (id in S.root().ended) return
    ::events.on(ev, function(e = null) {
        local r = S.root()
        if (r.stopped || (id in r.ended)) return
        try { fn(e) } catch (x) { S.log("monitor " + id + " (" + ev + ") failed: " + x) }
    })
}
S.end <- function(id) { S.root().ended[id] <- true }
S.stop <- function() { S.root().stopped = true; S.g = null }
S.todo <- function(i) { return i > S.root().step }
S.done <- function(i) { local r = S.root(); if (i > r.step) r.step = i }
S.tick <- function() {
    if (S.g == null || S.g.getstatus() != "suspended") return
    try { resume S.g } catch (x) { S.log("script stopped: " + x); S.g = null }
}
S.run <- function(body) {
    if (S.root().stopped) return
    S.g = body()
    S.tick()
    ::events.on("campaignTick", function(...) { S.tick() })
}
// ---- end of runtime ------------------------------------------------------------------------------
