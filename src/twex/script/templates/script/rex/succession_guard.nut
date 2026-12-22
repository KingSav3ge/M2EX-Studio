// ============================================================================
// succession_guard.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Keeps a faction alive while it still has a grown lord in its family. At each faction's turn start it names
// an heir if there is none, and crowns the best living lord if there is no living leader. The engine refuses a
// leader or heir who is not a family member, so only family members are considered. Close relatives of the
// leader come before distant ones. An heir chosen by the player or the engine is never replaced, but a distant
// one this script named gives way once a close relative is grown.
// Last resort: when a leader of 50 or more has no grown lord under 60 to follow him, a kinsman of 20 is
// raised beside the capital, with the leader's surname and a first name the realm already uses.
//
// SETTINGS
//   the faction names skipped in check(), the ages and weights in best(), and the KINSMAN table
//   (on = false turns the last resort off).
//   There is no mod gate, so it runs under every mod you start with this engine. Add one if you do not want that.
//
// succession - a realm does not fall while it still has a grown lord.
// The engine only falls back on the late leader's close family, so a realm can die while a
// grown lord is still alive elsewhere in the family.
//   - no living leader: the best living lord is crowned (Faction.setLeader).
//   - no living heir: the best living lord is named heir (setAsHeir).
//   - nobody to follow an ageing leader: when he is 50 or older and has no grown lord
//     under 60 left, a young kinsman (20) joins the court beside the capital. This has to
//     happen while the leader lives, because the engine ends the realm the moment he dies.
//     A son who will soon come of age is waited for. At most once every 20 turns.
// A heir the player or the engine has already chosen is never replaced.
// Best = blood of the leader first, then the one nearest 35 years old.
// Rebels and the Papacy (which elects its popes) are left alone.
// Console: sq ::dlva_succession_probe()   Log: "[HEIR]".
//
// NEEDS
//   ::dlvaRex (00_core.nut)
// ============================================================================

local P = "[HEIR] "
local function log(m) { try { println(P + m) } catch (e) {} }
local function nameOf(r) { try { return r.fullName } catch (e) { return "?" } }
local function fname(f) { try { return f.name } catch (e) { return "" } }

local function lives(r) {
    if (r == null) return false
    try { if (!r.isAlive || !r.isMale || r.isChild) return false } catch (e) { return false }
    local c = null
    try { c = r.character } catch (e) {}
    if (c == null) return false
    try { if (c.markedForDeath) return false } catch (e) {}
    return true
}
// A leader or heir may be off the map (captive, travelling), so only death counts against him.
local function holds(r) {
    if (r == null) return false
    try { if (!r.isAlive) return false } catch (e) { return false }
    local c = null
    try { c = r.character } catch (e) {}
    if (c != null) try { if (c.markedForDeath) return false } catch (e) {}
    return true
}
local function same(a, b) { try { return a != null && b != null && a.index == b.index && a.fullName == b.fullName } catch (e) { return false } }
local function isNamed(c) {
    try { return c.isGeneral() && c.typeName.tolower().indexof("named") != null } catch (e) { return false }
}
// The engine refuses a leader or heir who is not a family member (and logs an error).
local function family(r) { try { return r.isFamilyMember ? true : false } catch (e) { return false } }
// Son 4, grandson 3, brother 2, nephew or son-in-law 1, anyone else 0.
local function kin(r, L) {
    if (L == null) return 0
    local p = null, g = null, lp = null
    try { p = r.parent } catch (e) {}
    if (same(p, L)) return 4
    try { if (p != null) g = p.parent } catch (e) {}
    if (same(g, L)) return 3
    try { lp = L.parent } catch (e) {}
    if (same(p, lp)) return 2
    if (same(g, lp)) return 1
    try { if (r.spouse != null && same(r.spouse.parent, L)) return 1 } catch (e) {}
    return 0
}
local function best(f, L, skip) {
    local out = null, top = -100000, n = 0
    try { n = f.characterCount } catch (e) {}
    for (local i = 0; i < n; i++) {
        local c = null, r = null
        try { c = f.character(i) } catch (e) {}
        if (c == null || !isNamed(c)) continue
        try { r = c.record } catch (e) {}
        if (!lives(r) || !family(r) || same(r, skip)) continue
        local age = 99
        try { age = r.age } catch (e) {}
        if (age < 16) continue
        local gap = age > 35 ? age - 35 : 35 - age
        local score = kin(r, L) * 1000 - gap
        if (score > top) { top = score; out = r }
    }
    return out
}

// ---------------------------------------------------------------- the last resort
local KINSMAN = { on = true, leaderAge = 50, tooOld = 60, age = 20, waitForSonFrom = 12, lastChance = 70, pauseTurns = 20 }
local AROUND = [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [-1, -1], [1, -1], [-1, 1], [2, 0], [-2, 0], [0, 2], [0, -2]]
local VOLATILE = {}
local function memory() {
    try {
        if (!("dlvaKinsmen" in ::persistent)) ::persistent.dlvaKinsmen <- {}
        return ::persistent.dlvaKinsmen
    } catch (e) { return VOLATILE }
}
// The heirs this script named itself, so that a relative who comes of age can take an outsider's place.
local OURS = {}
local function named() {
    try {
        if (!("dlvaNamedHeirs" in ::persistent)) ::persistent.dlvaNamedHeirs <- {}
        return ::persistent.dlvaNamedHeirs
    } catch (e) { return OURS }
}
local function turnNow() { try { return ::Campaign.current().turnNumber } catch (e) { return 0 } }

local function hasSuccessor(f, L) {
    local n = 0
    try { n = f.characterCount } catch (e) {}
    for (local i = 0; i < n; i++) {
        local c = null, r = null
        try { c = f.character(i) } catch (e) {}
        if (c == null || !isNamed(c)) continue
        try { r = c.record } catch (e) {}
        if (!lives(r) || !family(r) || same(r, L)) continue
        try { if (r.age >= 16 && r.age < KINSMAN.tooOld) return true } catch (e) {}
    }
    return false
}
local function hasGrowingSon(L) {
    local n = 0
    try { n = L.childCount } catch (e) {}
    for (local i = 0; i < n; i++) {
        try {
            local k = L.child(i)
            if (k != null && k.isAlive && k.isMale && k.age >= KINSMAN.waitForSonFrom) return true
        } catch (e) {}
    }
    return false
}
// A first name the realm already uses, so the game knows how to write it.
local function firstName(f, L) {
    local pool = [], n = 0
    try { n = f.characterRecordCount } catch (e) {}
    for (local i = 0; i < n; i++) {
        try {
            local r = f.characterRecord(i)
            if (r != null && r.isMale && r.shortName != "" && r.shortName != L.shortName && pool.indexof(r.shortName) == null) pool.append(r.shortName)
        } catch (e) {}
    }
    if (pool.len() > 0) return pool[turnNow() % pool.len()]
    try { return L.shortName } catch (e) { return "" }
}
local function bodyguardOf(L) {
    try { return ::units.indexOf(L.character.bodyguard.type.name) } catch (e) { return -1 }
}
local function callKinsman(f, L) {
    if (!KINSMAN.on || L == null) return null
    local n = fname(f), age = 0
    try { age = L.age } catch (e) { return null }
    if (age < KINSMAN.leaderAge || hasSuccessor(f, L)) return null
    if (age < KINSMAN.lastChance && hasGrowingSon(L)) return null
    local mem = memory(), now = turnNow()
    if ((n in mem) && now >= mem[n] && now - mem[n] < KINSMAN.pauseTurns) return null
    local cap = null, unit = bodyguardOf(L), first = firstName(f, L), last = ""
    try { cap = f.capital } catch (e) {}
    try { last = L.lastName } catch (e) {}
    if (cap == null || unit < 0 || first == "") { log(n + ": no young kinsman, capital, bodyguard or name missing"); return null }
    local x = 0, y = 0, kind = null
    try { x = cap.tileX; y = cap.tileY; kind = ::Enum.CharacterType.namedCharacter } catch (e) { log(n + ": kinsman: " + e); return null }
    local army = null
    foreach (d in AROUND) {
        if (army != null) break
        try { if (!::game.isTileFree(x + d[0], y + d[1])) continue } catch (e) {}
        try { army = f.spawnArmy(first, last, kind, "", "", x + d[0], y + d[1], KINSMAN.age, true, -1, unit, 1, 0, 0, -1) } catch (e) { log(n + ": spawnArmy failed: " + e); return null }
    }
    local r = null
    try { r = army.leader.record } catch (e) {}
    if (r == null) { log(n + ": no room for a young kinsman near the capital"); return null }
    mem[n] <- now
    log(n + ": " + nameOf(L) + " (" + age + ") had nobody to follow him, " + nameOf(r) + " joins the court")
    try { if (f.isPlayerControlled) ::game.showHistoricEvent("points", "A young kinsman", "Our ruler grows old with no grown lord to follow him. A young kinsman has come to court and is ready to serve the realm.") } catch (e) { log("message failed: " + e) }
    return r
}

local function check(f) {
    local n = fname(f)
    if (n == "" || n == "slave" || n == "papal_states") return
    try { if (!::dlvaRex.isAlive(f) || f.settlementCount < 1) return } catch (e) { return }
    local L = null, H = null
    try { L = f.leader } catch (e) {}
    try { H = f.heir } catch (e) {}
    if (!holds(L)) {
        local pick = lives(H) && family(H) ? H : best(f, L, null)
        if (pick == null) { log(n + ": no leader and no grown family member left"); return }
        local ok = false
        try { ok = f.setLeader(pick, true) } catch (e) { log(n + ": setLeader failed: " + e) }
        log(n + ": no living leader, crowned " + nameOf(pick) + " -> " + ok)
        if (!ok) return
        L = pick
        H = null
        try { H = f.heir } catch (e) {}
    }
    callKinsman(f, L)
    local next = best(f, L, L)
    if (next == null) return
    if (holds(H) && !same(H, L)) {
        local mine = named()
        if (!(n in mine) || mine[n] != nameOf(H) || kin(H, L) > 0 || kin(next, L) == 0) return
        log(n + ": " + nameOf(next) + " is of the ruler's blood and replaces " + nameOf(H))
    }
    try { next.setAsHeir(true); named()[n] <- nameOf(next); log(n + ": named heir " + nameOf(next)) } catch (e) { log(n + ": setAsHeir failed: " + e) }
}

::events.on("FactionTurnStart", function(e) {
    local f = null
    try { f = e.faction } catch (x) {}
    if (f != null) try { check(f) } catch (x) { log("turn: " + x) }
})
::dlva_succession_probe <- function() {
    local n = 0
    try { n = ::game.factionCount() } catch (e) {}
    for (local i = 0; i < n; i++) {
        local f = null
        try { f = ::game.faction(i) } catch (e) {}
        if (f == null) continue
        local L = null, H = null
        try { L = f.leader } catch (e) {}
        try { H = f.heir } catch (e) {}
        if (holds(L) && !holds(H)) log(fname(f) + ": " + nameOf(L) + " has no heir, best lord " + nameOf(best(f, L, L)))
    }
}
log("loaded")
