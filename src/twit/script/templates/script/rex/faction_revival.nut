// ============================================================================
// faction_revival.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Brings a fallen faction back once: the player restores it as an ally from its old capital, or it rises by
// itself in a restless town.
//
// SETTINGS
//   HOMES (old capital region and field units), CFG prices and delays, and the faith groups in kin().
//
// NEEDS
//   ::dlvaRex (00_core.nut)
//   ::dlvaInc (01_event_engine)
//
// Faction Revival - fallen realms can return. Needs the event engine (::dlvaInc).
//   Restore: the player holds the old capital of a dead realm of a kindred faith.
//     A card offers to restore it for a price: the town is handed back, a new lord
//     and a small army appear, and the realm returns as an ally.
//   Exile:   a dead realm may rise by itself when its old capital is held by a
//     restless: rebel held, in turmoil, or of low order under another faith. It must not
//     be besieged or be a capital. At most one exile returns per quarter.
//   Limits:  each realm returns once, never sooner than CFG.waitQuarters after its fall.
// HOMES: faction = [old capital region, field units...]; generated from descr_strat
// and export_descr_buildings. Realms that start without land are not listed.
// Console: sq ::dlva_revival_status()   sq ::dlva_revival_force("leon")   Log: "[REVIVE]".
//
// REX SET
//   Untested in game: a revival writes Faction.status, which REX's API allows. A refused write is undone.
//   Kinship is by the realm's belief, else its culture.
// ============================================================================
local CFG = { price = 8000, purse = 5000, waitQuarters = 8, askEvery = 8, exilePct = 2, turmoil = 4, order = 80, lordAge = 28 }
local HOMES = {
    antioch = ["Antioch_Province", "Sergeant Spearmen", "Sergeant Spearmen", "Sergeant Spearmen", "Sergeant Spearmen", "Peasant Archers", "Peasant Archers", "Seljuk Auxiliary", "Seljuk Auxiliary"],
    aragon = ["Zaragoza_Province", "Swordsmen Militia", "Swordsmen Militia", "Swordsmen Militia", "Swordsmen Militia", "DLVA aragon Crossbow Militia", "DLVA aragon Crossbow Militia", "Merchant Cavalry Militia", "Merchant Cavalry Militia"]
    // Add your own rows in the same shape.
}
local function I() { return ::dlvaInc }
local function wanted(id) { try { return ::dlvaOptionOn(id) } catch (e) { return true } }      // 02_options, when present
local function log(m) { try { println("[REVIVE] " + m) } catch (e) {} }
local function st() { return I().store("revival", { fell = {}, asked = {}, back = {} }) }
local function byName(n) { foreach (f in I().factions()) { try { if (f.name == n) return f } catch (e) {} } return null }
local function dead(f) { try { return f != null && f.settlementCount == 0 && f.characterCount == 0 } catch (e) { return false } }
local MUSLIM = { islam = true, shia = true, ibadi = true }
local CHRISTIAN = { catholic = true, orthodox = true, oriental = true, nestorian = true, protestant = true }
local function kin(f) {
    local n = ""
    try { n = ::dlvaRex.faithOf(f) } catch (e) {}
    return n in MUSLIM ? "muslim" : (n in CHRISTIAN ? "christian" : n)
}
local function isSlave(f) { try { return f.name == "slave" } catch (e) { return false } }
local function relate(a, b, word) {
    try { return ::Campaign.current().setStance(::Enum.DiplomaticRelation[word], a, b) } catch (e) { log(word + " failed: " + e) }
    return false
}
local RING = [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [-1, -1], [1, -1], [-1, 1], [2, 0], [-2, 0], [0, 2], [0, -2], [2, 2], [-2, -2], [3, 0], [-3, 0], [0, 3], [0, -3]]
// A free tile of the town's own region, or null.
local function freeTile(s) {
    foreach (d in RING) {
        local x = s.tileX + d[0], y = s.tileY + d[1]
        try { if (::game.isTileFree(x, y) && ::game.tileRegionId(x, y) == s.regionId) return [x, y] } catch (e) {}
    }
    return null
}
local function lordName(f) {          // a name from the realm's own dead, so it is always in its name list
    local out = null
    try {
        for (local i = 0; i < f.characterRecordCount && i < 60; i++) {
            local r = f.characterRecord(i)
            if (r != null && r.isMale && r.shortName != "") { out = [r.shortName, r.lastName == null ? "" : r.lastName]; if (I().roll100() < 30) break }
        }
    } catch (e) { log("name search: " + e) }
    return out
}
local function revive(f, s, patron) {
    local home = HOMES[f.name], tile = freeTile(s), who = lordName(f), guard = -1, ctype = 7, old = null, was = 2
    try { guard = ::units.generalUnit(f.id, false).index } catch (e) {}
    if (tile == null || who == null || guard < 0) { log(f.name + " cannot return now: no free tile, name or bodyguard"); return false }
    try { ctype = ::Enum.CharacterType.namedCharacter } catch (e) {}
    try { old = s.owner } catch (e) {}
    was = ::dlvaRex.statusOf(f)
    if (!::dlvaRex.setStatus(f, 0)) { log(f.name + ": status write refused, nothing changed"); return false }
    local army = null
    try { army = f.spawnArmy(who[0], who[1], ctype, "", "", tile[0], tile[1], CFG.lordAge, true, 0, guard, 2, 0, 0, -1) } catch (e) { log("army: " + e) }
    if (army == null) { ::dlvaRex.setStatus(f, was); log(f.name + ": no army, nothing changed"); return false }
    local given = false
    try { given = s.changeOwner(f, false) != false && s.owner.id == f.id } catch (e) { log("town: " + e) }
    if (!given) {                     // undo: leave no landless ghost behind
        try { army.leader.kill() } catch (e) {}
        ::dlvaRex.setStatus(f, was)
        log(f.name + ": town not handed over, undone")
        return false
    }
    for (local i = 1; i < home.len(); i++) { try { army.createUnit(home[i], 1, 0, 0, -1) } catch (e) { log(home[i] + ": " + e) } }
    try { if (army.leader != null) f.setLeader(army.leader.record, true) } catch (e) { log("leader: " + e) }
    try { f.money = CFG.purse } catch (e) {}
    st().back[f.name] <- I().quarter()
    if (patron != null) {
        relate(f, patron, "peace"); relate(f, patron, "alliance")
        try { ::dlvaRex.setRegard(f, patron, 0.8); ::dlvaRex.setRegard(patron, f, 0.6) } catch (e) {}
    } else if (old != null && !isSlave(old)) relate(f, old, "war")
    local text = I().fname(f) + " lives again. " + who[0] + " has been acclaimed lord at " + I().townName(s) +
        (patron != null ? (", restored by " + I().fname(patron) + ".") : ", and the exiles have come home under arms.")
    local ids = [f.id]
    if (patron != null) ids.append(patron.id)
    if (old != null) ids.append(old.id)
    I().news("A fallen realm returns", text, ids, s.regionId)
    log(text)
    return true
}
// The town, when this realm is dead and may return; else null.
local function ready(name, q) {
    local S = st()
    if (name in S.back || !(name in S.fell) || q - S.fell[name] < CFG.waitQuarters) return null
    local s = I().settlementOf(I().region(HOMES[name][0]))
    if (s == null) return null
    try { if (s.siegeCount > 0 || s.isCapital) return null } catch (e) { return null }
    return s
}
I().handle("revival", {
    function accept(d) {
        local f = byName(d.name), p = I().factionById(d.fid), s = ready(d.name, I().quarter())
        if (f == null || p == null || s == null || I().ownerId(s) != p.id || !dead(f)) return
        if (p.money < CFG.price) { I().news("The treasury is short", "There is not enough gold to restore " + I().fname(f) + ".", [p.id]); return }
        if (revive(f, s, p)) p.money = p.money - CFG.price
        else I().news("The restoration fails", "No lord of " + I().fname(f) + " could be found to take up the crown. Your gold is not spent.", [p.id])
    },
    function decline(d) {},
    function ai(d) { return false }
})
local function step(q) {
    local S = st(), p = I().player(), asked = false, risen = false
    foreach (name, home in HOMES) {
        if (name in S.back) continue
        local f = byName(name)
        if (f == null || !dead(f)) { if (name in S.fell) S.fell.$rawdelete(name); continue }
        if (!(name in S.fell)) { S.fell[name] <- q; continue }
        local s = ready(name, q)
        if (s == null) continue
        local o = s.owner
        if (p != null && o.id == p.id && kin(o) == kin(f)) {
            if (asked || p.money < CFG.price || (name in S.asked && q - S.asked[name] < CFG.askEvery)) continue
            S.asked[name] <- q; asked = true
            I().ask("revival", p.id, "Restore " + I().fname(f) + "?",
                "You hold " + I().townName(s) + ", once the seat of " + I().fname(f) + ". Its last followers ask you to raise a lord of the old house.\n\nAccept: pay " + CFG.price +
                " florins and give up the town. The realm returns as your ally.\nDecline: keep the town.", { name = name, fid = p.id })
            continue
        }
        local angry = false
        try { angry = isSlave(o) || ::dlvaRex.unrestOf(s) >= CFG.turmoil || (kin(o) != kin(f) && s.publicOrderLastTurn < CFG.order) } catch (e) {}
        if (angry && !risen && wanted("exiles") && I().roll100() < CFG.exilePct) risen = revive(f, s, null)
    }
}
I().onQuarter(function(q) { try { step(q) } catch (e) { log("step: " + e) } })
::dlva_revival_status <- function() {
    local out = ""
    foreach (n, q in st().fell) out += n + " fell " + I().label(q) + (n in st().back ? ", returned" : "") + "\n"
    log(out); return out
}
::dlva_revival_force <- function(name) {
    local f = byName(name)
    if (!(name in HOMES) || !dead(f)) return "not a fallen realm"
    local s = I().settlementOf(I().region(HOMES[name][0]))
    return s != null && revive(f, s, null) ? "returned" : "failed, see the log"
}
log("loaded: " + HOMES.len() + " realms")
