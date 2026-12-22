// A stand-in for the engine's ::game, ::events and ::persistent, for running converted scripts in tests.
::persistent <- {}
::H <- {  // what the script did, and the stand-in world
    log = [], cmds = [], console = [], handlers = {}, turn = 0, ecounters = {}, me = "england", factions = [] }
::events <- {
    function on(name, fn) {
        if (!(name in ::H.handlers)) ::H.handlers[name] <- []
        ::H.handlers[name].append(fn)
    }
}
::fire <- function(name, payload = null) {
    if (!(name in ::H.handlers)) return
    foreach (fn in ::H.handlers[name]) { if (payload == null) fn(); else fn(payload) }
}
::game <- {
    function log(m) { ::H.log.append(m) }
    function evaluateCondition(line) {
        local w = line.split(" ")
        if (w[0] == "I_TurnNumber") {
            local v = w[2].tointeger()
            if (w[1] == ">") return ::H.turn > v
            if (w[1] == "<") return ::H.turn < v
            if (w[1] == "=" || w[1] == "==") return ::H.turn == v
        }
        return false
    }
    function runScriptCommand(c, a) { ::H.cmds.append(c + " " + a); return true }
    function runConsoleCommand(v, a) { ::H.console.append(v + " " + a); return "" }
    function eventCounter(n) { return (n in ::H.ecounters) ? ::H.ecounters[n] : null }
    function setEventCounter(n, v) {
        ::H.ecounters[n] <- v
        return true
    }
    function localFaction() {
        foreach (f in ::H.factions)
            if (f.name == ::H.me)
                return f
        return null
    }
    function factionCount() { return ::H.factions.len() }
    function faction(i) { return ::H.factions[i] }
}
