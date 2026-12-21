// ============================================================================
// armies_at_home_and_veteran_names.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Field armies in their own land slowly refill their ranks for pay, for every realm, and veteran regiments earn a name.
//
// SETTINGS
//   CFG share, floor and chevrons, and MOD (your mod folder name).
//
// NEEDS
//   ::dlvaInc (01_event_engine), ::dlvaOptionOn (02_options, when present)
//
// The Host - armies in their own land slowly refill their ranks, and veteran
// regiments earn a name. Needs the event engine (::dlvaInc); switches from 02_options.
//   Refill: once a quarter, a field army standing in a region of its own realm, not
//   besieging and not a fleet, gets back a small share of its full strength. Every
//   man is paid for at his unit's recruitment price. Mercenaries and bodyguards get none.
//   The same rule and price hold for the AI.
//   Names: a player regiment that reaches CFG.chevrons without a name is named after
//   the region it stands in. Names given in the Regiments panel are never touched.
// Console: sq ::dlva_host_status()   Log: "[HOST]".
// ============================================================================
local MOD = "YOUR_MOD_FOLDER"
local CFG = {
    share = 0.08,       // part of a unit's full strength that can return each quarter
    keep = 1000,        // the treasury is never taken below this
    chevrons = 6,       // experience at which a regiment earns its name
    namesPerQuarter = 2 // no more than this many new names each quarter
}
local function I() { return ::dlvaInc }
local function wanted(id) { try { return ::dlvaOptionOn(id) } catch (e) { return true } }
local function log(m) { try { println("[HOST] " + m) } catch (e) {} }
local function st() { return I().store("host", { men = 0, paid = 0, named = 0 }) }
local told = false
local function tell(m) { if (!told) { told = true; log(m) } }
local function line(u) { try { return u != null && u.general == null && !u.isMercenary && !u.isDead && u.soldiers > 0 } catch (e) { return false } }
local function atHome(f, a) {
    if (a.isNavy || a.inSettlement() != null || a.besiegedSettlement != null || a.besiegedFort != null || a.transportingNavy != null) return false
    return I().ownerId(I().settlementOf(I().region(a.regionId))) == f.id
}
local function refill(f, a) {
    local men = 0, cost = 0
    for (local i = 0; i < a.unitCount; i++) {
        local u = a.unit(i)
        if (!line(u)) continue
        local full = u.soldiersMax, had = u.soldiers
        if (full <= 0 || had >= full) continue
        local n = (full * CFG.share).tointeger()
        if (n < 1) n = 1
        if (n > full - had) n = full - had
        local c = u.type.recruitCost * n / full
        if (f.money - c < CFG.keep) break
        u.soldiers = had + n
        local got = u.soldiers - had
        if (got <= 0) { tell("the engine did not add men to " + u.type.name); continue }
        c = u.type.recruitCost * got / full
        f.money = f.money - c
        men += got; cost += c
    }
    return [men, cost]
}
local function honour(a) {
    local out = [], s = I().settlementOf(I().region(a.regionId))
    if (s == null) return out
    for (local i = 0; i < a.unitCount; i++) {
        local u = a.unit(i)
        if (!line(u) || u.experience < CFG.chevrons || u.name != "") continue
        u.name = "Veterans of " + I().townName(s)
        if (u.name != "") out.append([u.type.displayName, u.name, s.regionId])
        break                       // one regiment of an army at a time
    }
    return out
}
local function step(q) {
    if (::game.modName() != MOD) return
    local S = st(), p = I().player(), all = 0, spent = 0
    foreach (f in I().factions()) {
        if (f.name == "slave" || !I().alive(f)) continue
        local mine = I().isPlayer(f), men = 0, paid = 0, names = []
        for (local i = 0; i < f.armyCount; i++) {
            local a = f.army(i)
            if (a == null) continue
            try {
                if (wanted("refill") && atHome(f, a)) { local r = refill(f, a); men += r[0]; paid += r[1] }
                if (mine && wanted("honours") && !a.isNavy && names.len() < CFG.namesPerQuarter) names.extend(honour(a))
            } catch (e) { tell("army: " + e) }
        }
        all += men; spent += paid
        if (mine && men > 0) I().chronicle(men + " men joined the armies in your own land, for " + paid + " florins.")
        foreach (n in names) { S.named++; I().news("A regiment earns its name", "The " + n[0] + " have fought long and well. From now on they are called the " + n[1] + ".", [f.id], n[2]) }
    }
    S.men += all; S.paid += spent
    log(all + " men returned to the ranks for " + spent + " florins")
}
I().onQuarter(function(q) { try { step(q) } catch (e) { log("step: " + e) } })
::dlva_host_status <- function() { local s = st(), r = s.men + " men returned for " + s.paid + " florins, " + s.named + " regiments named"; log(r); return r }
log("loaded")
