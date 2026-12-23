// ============================================================================
// unions_by_agreement.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Long-standing allies of one faith join their crowns by treaty. Towns, garrisons and lords pass over, and
// the realm may take a new name.
//
// SETTINGS
//   UNIONS and CFG.
//
// NEEDS
//   ::dlvaRex (00_core.nut)
//   ::dlvaInc (01_event_engine); ::dlva_form_force (formable_nations) and the faction_revival store are used when present
//
// Unions by agreement - close allies can join their crowns without a war.
// Needs the event
// engine (::dlvaInc); uses ::dlva_form_force(id, faction) from the formable
// nations script for the new name and grant when it is present.
//   UNIONS: each row has the realms that may lead, the realms that may join, the
//   first year, and the name. A member may join when it shares the leader's faith,
//   has been his ally or vassal for CFG.bond quarters without a break, and the
//   leader is clearly larger and can pay.
//   Player as leader: a card asks whether to open the talks; the other court may
//   refuse. AI realms join on a small yearly chance. The player's own realm is
//   never asked to dissolve into another.
//   On union: towns, garrisons, lords and agents pass over, with some unrest.
// Console: sq ::dlva_union_status()   sq ::dlva_union_force("id", "member")   Log: "[UNION]".
//
// REX SET
//   Partners must share a faith: a belief where the mod has beliefs, else a culture.
// ============================================================================
local CFG = { bond = 20, lead = 2, flat = 3000, perTown = 2000, askEvery = 12, aiPct = 2, yesPct = 55, unrest = 2 }
local UNIONS = [
    { id = "leon_y_castilla", name = "Crown of Leon and Castile", form = "leon_y_castilla", from = 1200, lead = ["castile", "leon"], join = ["leon", "castile"] },
    { id = "aragon_navarre", name = "", form = "", from = 1230, lead = ["aragon"], join = ["navarre"] }
    // Add your own rows in the same shape.
]
local function I() { return ::dlvaInc }
local function wanted(id) { try { return ::dlvaOptionOn(id) } catch (e) { return true } }      // 02_options, when present
local function log(m) { try { println("[UNION] " + m) } catch (e) {} }
local function st() { return I().store("unions", { bond = {}, joined = {}, asked = {}, names = {} }) }
local function byName(n) { foreach (f in I().factions()) { try { if (f.name == n) return f } catch (e) {} } return null }
local function rename(f, text) {
    try { f.displayName = text; if (f.displayName == text) return true } catch (e) { log("rename: " + e) }
    try { if (::game.runScriptCommand("rename_faction", f.name + ", \"" + text + "\"")) return true } catch (e) { log("rename: " + e) }
    log(f.name + " could not be renamed")
    return false
}
local function bound(a, b) {
    try {
        local c = ::Campaign.current()
        if (c.checkStance(::Enum.DiplomaticRelation.alliance, a, b)) return true
        return c.diplomacyWith(b.id, a.id).isProtectorate == true
    } catch (e) { return false }
}
local function cost(m) { return CFG.flat + CFG.perTown * m.settlementCount }
local function fits(a, b) {           // a may lead b
    try { return ::dlvaRex.sameFaith(a, b) && a.settlementCount >= b.settlementCount * CFG.lead && bound(a, b) } catch (e) { return false }
}

// ---------------------------------------------------------------- the union itself
local function lords(m, lead) {       // everyone who can serve a new king
    local list = [], n = 0
    for (local i = 0; i < m.characterCount; i++) { local c = m.character(i); if (c != null) list.append(c) }
    foreach (c in list) {
        try {
            if (!c.valid || c.markedForDeath || c.typeName == "princess") continue
            if (c.switchFaction(lead, true, true)) n++
        } catch (e) { log("lord: " + e) }
    }
    return n
}
local function handOver(s, lead) {    // garrisons are sent away by a change of owner, so raise the same men again
    local men = []
    try {
        local a = s.army
        if (a != null && a.leader == null) for (local i = 0; i < a.unitCount; i++) {
            local u = a.unit(i)
            if (u != null) men.append([u.type, u.experience, u.armourLevel, u.weaponLevel, u.soldiers])
        }
    } catch (e) { log("garrison: " + e) }
    try { if (s.changeOwner(lead, true) == false || s.owner.id != lead.id) return false } catch (e) { log("town: " + e); return false }
    try {
        ::dlvaRex.addUnrest(s, CFG.unrest)
        local a = s.army
        if (a == null) a = s.createGarrisonArmy()
        if (a != null && a.unitCount == 0) foreach (x in men) a.createUnitOfType(x[0], x[1], x[2], x[3], x[4])
    } catch (e) { log("garrison: " + e) }
    return true
}
local function unite(row, lead, m, pay) {
    local towns = [], moved = 0, bill = cost(m), was = I().fname(m), where = -1
    for (local i = 0; i < m.settlementCount; i++) towns.append(m.settlement(i))
    if (towns.len() == 0) return false
    try { where = towns[0].regionId } catch (e) {}
    foreach (k, s in towns) {
        if (k == towns.len() - 1) lords(m, lead)      // before the last town goes: a realm without land is gone
        if (handOver(s, lead)) moved++
    }
    if (moved == 0) { log(m.name + ": no town changed hands"); return false }
    if (pay) lead.money = lead.money - bill
    st().joined[m.name] <- lead.name
    try { I().store("revival", { fell = {}, asked = {}, back = {} }).back[m.name] <- I().quarter() } catch (e) {}   // joined, not fallen
    local whole = true
    foreach (n in row.join) if (n != lead.name && !(n in st().joined && st().joined[n] == lead.name) && I().alive(byName(n))) whole = false
    local title = ""
    if (whole && row.name != "") {
        local made = false
        if (row.form != "" && "dlva_form_force" in getroottable()) { try { made = ::dlva_form_force(row.form, lead.name) == "formed" } catch (e) { log("formable: " + e) } }
        if (!made && rename(lead, row.name)) { made = true; st().names[lead.name] <- row.name }
        if (made) title = " They rule now as the " + row.name + "."
    }
    local text = was + " has joined its crown to " + I().fname(lead) + " by treaty. " + moved + " towns and their lords swear to one ruler." + title
    I().news("Two crowns joined", text, [lead.id], where)
    log(text)
    return true
}
local function find(id) { foreach (r in UNIONS) if (r.id == id) return r; return null }

I().handle("union", {
    function accept(d) {
        local row = find(d.row), a = I().factionById(d.fid), m = byName(d.member)
        if (row == null || !I().alive(a) || !I().alive(m) || !fits(a, m)) return
        if (a.money < cost(m)) { I().news("The treasury is short", "There is not enough gold to settle a union with " + I().fname(m) + ".", [a.id]); return }
        local yes = CFG.yesPct
        try { yes += (::dlvaRex.regard(m, a) * 40).tointeger() } catch (e) {}
        if (I().roll100() < yes) {
            if (!unite(row, a, m, true)) I().news("The union fails", "The treaty with " + I().fname(m) + " could not be carried out. Your gold is not spent.", [a.id])
        } else I().news("The union is refused", "The lords of " + I().fname(m) + " will not give up their own crown. They remain your allies, and you may ask again in a few years.", [a.id])
    },
    function decline(d) {},
    function ai(d) { return false }
})
local function step(q) {
    local S = st(), year = q / 4, p = I().player(), asked = false, done = false
    foreach (row in UNIONS) foreach (ln in row.lead) {
        local a = byName(ln)
        if (!I().alive(a)) continue
        foreach (mn in row.join) {
            if (mn == ln) continue
            local m = byName(mn), key = ln + ":" + mn
            if (!I().alive(m) || !bound(a, m)) { if (key in S.bond) S.bond.$rawdelete(key); continue }
            if (!(key in S.bond)) S.bond[key] <- q
            if (year < row.from || q - S.bond[key] < CFG.bond || I().isPlayer(m) || !fits(a, m) || a.money < cost(m)) continue
            if (I().isPlayer(a)) {
                if (asked || (key in S.asked && q - S.asked[key] < CFG.askEvery)) continue
                S.asked[key] <- q; asked = true
                I().ask("union", a.id, "Join crowns with " + I().fname(m) + "?",
                    I().fname(m) + " has stood beside you for years and shares your faith. Your council believes its lords would accept one ruler.\n\nAccept: offer " + cost(m) +
                    " florins for a union. They may refuse, and then you keep your gold.\nDecline: stay allies.", { row = row.id, fid = a.id, member = mn })
            } else if (!done && wanted("ai_unions") && I().roll100() < CFG.aiPct) done = unite(row, a, m, true)
        }
    }
}
I().onQuarter(function(q) { try { step(q) } catch (e) { log("step: " + e) } })
::events.on("campaignMapLoaded", function(...) {
    try { foreach (n, text in st().names) { local f = byName(n); if (f != null) rename(f, text) } } catch (e) { log("load: " + e) }
})
::dlva_union_status <- function() {
    local out = "", q = I().quarter()
    foreach (k, since in st().bond) out += k + " bound since " + I().label(since) + "\n"
    foreach (m, l in st().joined) out += m + " joined " + l + "\n"
    log(out); return out
}
::dlva_union_force <- function(id, member) {
    local row = find(id), m = byName(member)
    if (row == null || !I().alive(m)) return "no such union or member"
    foreach (n in row.lead) { local a = byName(n); if (n != member && I().alive(a)) return unite(row, a, m, false) ? "joined" : "failed, see the log" }
    return "no living leader"
}
log("loaded: " + UNIONS.len() + " unions")
