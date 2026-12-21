// ============================================================================
// realm_tidings_and_last_stands.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// News when a neighbour or ally rises, declines, or has its capital besieged or lost. A beaten AI realm
// makes one last stand.
//
// SETTINGS
//   CFG only. It has no faction data.
//
// NEEDS
//   ::dlvaInc (01_event_engine)
//
// Tidings and last stands. Needs the event engine (::dlvaInc).
//   Tidings: the player hears when a neighbour or ally grows fast, shrinks fast, or
//     has its capital besieged or lost. At most CFG.perQuarter notices a quarter,
//     capitals first; the rest go to the chronicle only.
//   Last stand: once per realm, an AI realm that has lost most of its land and is
//     down to two towns raises its remaining men at its capital, from the troops
//     that town can recruit.
// Console: sq ::dlva_tidings_status()   Log: "[TIDINGS]".
// ============================================================================
local CFG = { span = 8, rise = 4, fall = 3, perQuarter = 2, standTowns = 2, standPeak = 5, standUnits = 5 }
local function I() { return ::dlvaInc }
local function wanted(id) { try { return ::dlvaOptionOn(id) } catch (e) { return true } }      // 02_options, when present
local function log(m) { try { println("[TIDINGS] " + m) } catch (e) {} }
local function st() { return I().store("tidings", { mark = {}, peak = {}, seat = {}, siege = {}, stood = {} }) }
local function allied(a, b) { try { return ::Campaign.current().checkStance(::Enum.DiplomaticRelation.alliance, a, b) } catch (e) { return false } }
local function stand(f, seat) {
    local types = [], n = 0
    for (local i = 0; i < seat.recruitPoolCount; i++) {
        local p = seat.recruitPool(i), t = p == null ? null : ::units.at(p.unitTypeIndex)
        if (t == null || t.category == ::Enum.UnitCategory.ship || t.category == ::Enum.UnitCategory.siege || t.generalUnit || !t.hasOwnership(f.id)) continue
        types.append(t)
    }
    if (types.len() == 0) return 0
    local a = seat.army
    if (a == null) a = seat.createGarrisonArmy()
    if (a == null) return 0
    for (local k = 0; k < CFG.standUnits && a.unitCount < 20; k++) if (a.createUnitOfType(types[k % types.len()], 1, 0, 0, -1) != null) n++
    return n
}
local function step(q) {
    local S = st(), p = I().player(), first = [], second = []
    if (p == null) return
    foreach (f in I().factions()) {
        local n = f.name
        if (n == "slave") continue
        if (!I().alive(f)) { foreach (t in [S.mark, S.peak, S.seat, S.siege]) if (n in t) t.$rawdelete(n); continue }
        local towns = f.settlementCount, seat = f.capital, mine = f.id == p.id
        local near = !mine && (allied(p, f) || p.isNeighbourFaction(f))
        if (!(n in S.peak) || towns > S.peak[n]) S.peak[n] <- towns
        if (seat != null) {
            local id = seat.regionId
            if (n in S.seat && S.seat[n] != id) {
                local old = I().settlementOf(I().region(S.seat[n])), o = old == null ? null : old.owner
                if (o != null && o.id != f.id && near) first.append(["A capital has fallen", I().fname(f) + " has lost its capital, " + I().townName(old) + ", to " + I().fname(o) + ".", S.seat[n]])
            }
            S.seat[n] <- id
            if (seat.siegeCount > 0) {
                if (!(n in S.siege) && near) first.append(["A capital besieged", I().townName(seat) + ", the capital of " + I().fname(f) + ", is under siege.", id])
                S.siege[n] <- q
            } else if (n in S.siege) S.siege.$rawdelete(n)
            if (wanted("last_stands") && !mine && !I().isPlayer(f) && !(n in S.stood) && towns <= CFG.standTowns && S.peak[n] >= CFG.standPeak) {
                local got = 0
                try { got = stand(f, seat) } catch (e) { log("last stand: " + e) }
                if (got > 0) {
                    S.stood[n] <- q
                    log(n + " makes a last stand with " + got + " units")
                    if (near) first.append(["A last stand", "With almost all its land gone, " + I().fname(f) + " has called every man to " + I().townName(seat) + ".", id])
                }
            }
        }
        if (!(n in S.mark)) { S.mark[n] <- [q, towns]; continue }
        local was = S.mark[n][1], turn = 0
        if (towns - was >= CFG.rise && towns * 2 >= was * 3) turn = 1
        else if (was - towns >= CFG.fall && towns * 3 <= was * 2) turn = -1
        if (turn != 0 && near) second.append([turn > 0 ? "A rising power" : "A realm in decline",
            I().fname(f) + (turn > 0 ? " has grown from " : " has shrunk from ") + was + " towns to " + towns + " in a few years.", seat == null ? -1 : seat.regionId])
        if (turn != 0 || q - S.mark[n][0] >= CFG.span) S.mark[n] <- [q, towns]
    }
    first.extend(second)
    foreach (i, m in first) {
        if (i < CFG.perQuarter && wanted("tidings")) I().news(m[0], m[1], [p.id], m[2])
        else I().chronicle(m[1], m[2])
    }
}
I().onQuarter(function(q) { try { step(q) } catch (e) { log("step: " + e) } })
::dlva_tidings_status <- function() { local r = st().mark.len() + " realms watched, " + st().stood.len() + " last stands"; log(r); return r }
log("loaded")
