// ============================================================================
// ai_solvency.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// An AI realm deep in debt stands down the troops it cannot pay, at home, mercenaries and green troops first; hopeless debt is written down once it earns again.
//
// SETTINGS
//   CFG floor, margin, share, most, keep and writeOff; MOD (your mod folder name).
//
// NEEDS
//   ::dlvaInc (01_event_engine), ::dlvaOptionOn (02_options, when present)
//
// Solvency - an AI realm deep in debt stands down troops it cannot pay.
// Needs the event
// engine (::dlvaInc); switch "ai_solvency" in 02_options (on by default).
//   Once a quarter, for every AI realm (never the player's) whose treasury is below
//   CFG.floor and whose last full turn lost money:
//   - It works out how much the realm must save to earn CFG.margin a turn again,
//     using last turn's books (Faction.economyAt(1)), and how many units that is
//     at the realm's average upkeep per unit.
//   - It stands down that many units, at most CFG.share of the realm's units and
//     CFG.most in one quarter: hired mercenaries first, then the least
//     experienced, then the dearest. Only units in the realm's own land are
//     chosen; a garrison keeps CFG.keep units; generals and their guards stay;
//     armies at a siege, besieged towns and fleets are left alone.
//   - Debt deeper than CFG.writeOff is written off, once the realm earns again,
//     so that a realm can recover within a reign rather than never.
// Console: sq ::dlva_solvency_status()   Log: "[SOLVENCY]".
// ============================================================================
local MOD = "YOUR_MOD_FOLDER"
local CFG = {
    floor = -2000,      // act only below this treasury
    margin = 300,       // what a realm should earn a turn after the cuts
    share = 0.15,       // most of a realm's units stood down in one quarter
    most = 20,
    keep = 2,           // units a garrison always keeps
    writeOff = 20000    // debt beyond this is forgiven once the realm earns again
}
local IN = ["farmingIncome", "taxesIncome", "tradeIncome", "miningIncome", "kingsPurseIncome", "merchantIncome", "tributesIncome",
            "diplomacyIncome", "lootingIncome", "missionIncome", "constructionIncome"]
local OUT = ["upkeepExpense", "wagesExpense", "tributesExpense", "diplomacyExpense", "entertainmentExpense", "disasterExpense"]
local function I() { return ::dlvaInc }
local function wanted(id) { try { return ::dlvaOptionOn(id) } catch (e) { return true } }
local function log(m) { try { println("[SOLVENCY] " + m) } catch (e) {} }
local function st() { return I().store("solvency", { cut = 0, forgiven = 0, last = "" }) }
local told = false
local function tell(m) { if (!told) { told = true; log(m) } }
local function num(t, k) { try { local v = t[k]; return v == null ? 0 : v.tointeger() } catch (e) { return 0 } }

// Last full turn's books: [net, upkeep]. Falls back to this turn's net income.
local function books(f) {
    local e = null
    try { e = f.economyAt(1) } catch (err) { tell("economyAt: " + err) }
    if (e == null) { try { return [f.netIncome, 0] } catch (err) { return [0, 0] } }
    local net = 0
    foreach (k in IN) net += num(e, k)
    foreach (k in OUT) net -= num(e, k)
    return [net, num(e, "upkeepExpense")]
}
local function home(f, a) {
    try {
        if (a.isNavy || a.besiegedSettlement != null || a.besiegedFort != null || a.transportingNavy != null) return false
        local s = a.inSettlement()
        if (s != null) return s.siegeCount == 0 && I().ownerId(s) == f.id
        return I().ownerId(I().settlementOf(I().region(a.regionId))) == f.id
    } catch (e) { tell("army: " + e); return false }
}
local function spare(u) { try { return u != null && u.general == null && !u.isDead && u.soldiers > 0 } catch (e) { return false } }
// Every unit the realm could stand down, with its sort key.
local function candidates(f) {
    local out = [], total = 0
    for (local i = 0; i < f.armyCount; i++) {
        local a = f.army(i)
        if (a == null) continue
        try { total += a.unitCount } catch (e) {}
        if (!home(f, a)) continue
        local list = []
        for (local j = 0; j < a.unitCount; j++) {
            local u = a.unit(j)
            if (!spare(u)) continue
            local merc = false, cost = 0
            try { merc = u.isMercenary } catch (e) {}
            try { cost = u.type.recruitCost } catch (e) {}
            list.append({ u = u, key = (merc ? 0 : 100000) + u.experience * 10000 - cost })
        }
        list.sort(@(x, y) x.key <=> y.key)
        if (a.inSettlement() != null) {
            local more = a.unitCount - CFG.keep         // a garrison keeps its last CFG.keep units, the steadiest
            if (more <= 0) continue
            if (list.len() > more) list = list.slice(0, more)
        }
        out.extend(list)
    }
    out.sort(@(x, y) x.key <=> y.key)
    return [out, total]
}
local function settle(f) {
    if (f.money >= CFG.floor) return 0
    local b = books(f), net = b[0], upkeep = b[1]
    if (net >= CFG.margin) {
        if (f.money < -CFG.writeOff) {
            local was = f.money
            f.money = -CFG.writeOff
            st().forgiven += -CFG.writeOff - was
            log(f.name + ": debt of " + (-was) + " cut to " + CFG.writeOff + " (earns " + net + " a turn)")
        }
        return 0
    }
    local c = candidates(f), list = c[0], total = c[1]
    if (list.len() == 0 || total <= 0 || upkeep <= 0) { log(f.name + ": " + f.money + " florins, loses " + (-net) + " a turn, nothing at home to stand down"); return 0 }
    local avg = upkeep.tofloat() / total, need = (CFG.margin - net) / avg
    local n = need.tointeger() + 1, cap = (total * CFG.share).tointeger()
    if (cap < 1) cap = 1
    if (n > cap) n = cap
    if (n > CFG.most) n = CFG.most
    if (n > list.len()) n = list.len()
    local done = 0
    for (local i = 0; i < n; i++) { try { if (list[i].u.kill()) done++ } catch (e) { tell("kill: " + e) } }
    log(f.name + ": " + f.money + " florins, loses " + (-net) + " a turn on " + upkeep + " upkeep; stood down " + done + " of " + total + " units")
    return done
}
local function step(q) {
    if (::game.modName() != MOD || !wanted("ai_solvency")) return
    local S = st(), all = 0, realms = 0, debts = []
    foreach (f in I().factions()) {
        if (f.name == "slave" || I().isPlayer(f) || !I().alive(f)) continue
        try {
            if (f.money < CFG.floor) debts.append(f.name + " " + f.money)
            local n = settle(f)
            if (n > 0) { all += n; realms++ }
        } catch (e) { tell("realm " + f.name + ": " + e) }
    }
    S.cut += all
    S.last = I().label(q) + ": " + debts.len() + " realms below " + CFG.floor + ", " + all + " units stood down in " + realms
    log(S.last)
}
I().onQuarter(function(q) { try { step(q) } catch (e) { log("step: " + e) } })
::dlva_solvency_status <- function() {
    local s = st(), r = s.last + "; in all " + s.cut + " units stood down, " + s.forgiven + " florins of debt forgiven"
    log(r); return r
}
log("loaded")
