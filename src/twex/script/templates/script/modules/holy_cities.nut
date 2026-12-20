// ============================================================================
// holy_cities.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// When a city some faith holds holy changes hands: piety for a faithful taker,
// unrest when the faithful lose it, and a call to the player to win it back.
//
// SETTINGS
//   CFG. It listens to a faiths script that exposes ::dlvaFaithsApi.onHolyCity(fn);
//   swap in your own holy-city watcher if you have none.
//
// NEEDS
//   ::dlvaInc (01_event_engine), ::dlvaFaithsApi (faiths), ::dlvaFavour (court_favour, optional)
//
// Holy Cities - what happens when a city some faith holds holy changes hands.
// Needs the event
// engine (::dlvaInc) and the faiths script's shared view (::dlvaFaithsApi.onHolyCity).
//   Taken by a realm of a faith that holds it holy: that realm's ruler gains piety.
//   Lost by such a realm to one of another faith: the town falls into unrest, and if
//   you share the faith that lost it (and did not take it yourself) the faith calls
//   you to win it back: accept, and taking it within CFG.seasons seasons gives your
//   ruler piety and, with the court favour script, every lord favour; failing costs
//   your ruler piety. One call at a time, and a city calls again only after
//   CFG.recall seasons.
//   Every change goes to the chronicle. Notices go only to the realms involved,
//   through the engine's capped news, and the call itself is one card.
//   The faiths script fires each change once per faith; a city holy to several faiths
//   is unsettled once per turn, not once per faith.
// Option id: holy_cities (on unless switched off).
// Console: sq ::dlva_holy_cities_status()   Log: "[HOLYCITY]".
// ============================================================================
local CFG = { unrest = 4, pietyGain = 1, seasons = 8, recall = 8, oathPiety = 2, oathFavour = 5, failPiety = 1 }
local function I() { return ::dlvaInc }
local function log(m) { try { println("[HOLYCITY] " + m) } catch (e) {} }
local function wanted() { try { return ::dlvaOptionOn("holy_cities") } catch (e) { return true } }
local function st() { return I().store("holycities", { oath = {}, lastCall = {}, shaken = {}, changes = 0 }) }
local function api() { return ("dlvaFaithsApi" in getroottable()) ? ::dlvaFaithsApi : null }
local function faithOf(f) { try { return ::game.religionName(f.religionId).tostring().tolower() } catch (e) { return "" } }
local function byName(n) { if (n == "") return null; foreach (f in I().factions()) if (f.name == n) return f; return null }
local function town(r) { return I().settlementOf(I().region(r)) }
local function townName(r) { local s = town(r); return s == null ? r : I().townName(s) }
local function regionId(r) { try { return I().region(r).id } catch (e) { return -1 } }
local function faithName(faith) { local a = api(); try { return a == null ? faith : a.nameOf(faith) } catch (e) { return faith } }
local function piety(f, n) {
    try { local r = f.leader; if (r != null) { local p = r.piety + n; r.piety = p < 0 ? 0 : (p > 10 ? 10 : p) } } catch (e) { log("piety: " + e) }
}
local function ids(list) { local o = []; foreach (f in list) if (f != null) o.append(f.id); return o }

I().handle("holy_call", {
    accept = function(d) {
        st().oath = { fid = d.fid, region = d.region, faith = d.faith, dueQ = I().quarter() + CFG.seasons }
        I().chronicle(d.realm + " swears to win back " + d.town + " for the " + d.faithName + " faith.", d.rid)
    },
    decline = function(d) { I().chronicle(d.realm + " lets the call to win back " + d.town + " go unanswered.", d.rid) },
    ai = function(d) { return false }
})

local function changed(r, faith, was, now) {
    if (!wanted()) return
    local s = st(), q = I().quarter(), oldF = byName(was), newF = byName(now), name = townName(r), rid = regionId(r)
    s.changes++
    local gained = newF != null && faithOf(newF) == faith, lost = oldF != null && faithOf(oldF) == faith && !gained
    if (gained) {
        piety(newF, CFG.pietyGain)
        I().news(name + " Is Held by the Faithful", I().fname(newF) + " now holds " + name + ", a city holy to the " + faithName(faith) + " faith.", ids([newF, oldF]), rid)
    }
    if (!lost) return
    local key = r + "@" + q
    if (!(key in s.shaken)) {
        s.shaken = {}
        s.shaken[key] <- true
        local t = town(r)
        try { if (t != null) t.turmoil = t.turmoil + CFG.unrest } catch (e) { log("unrest: " + e) }
        I().news(name + " Has Fallen", name + ", holy to the " + faithName(faith) + " faith, has passed from " + I().fname(oldF) + " to " + (newF == null ? "no lord" : I().fname(newF)) + ". Its people are restless.", ids([newF, oldF]), rid)
    }
    local p = I().player()
    if (p == null || faithOf(p) != faith || (newF != null && newF.id == p.id) || ("fid" in s.oath)) return
    if ((r in s.lastCall) && q - s.lastCall[r] < CFG.recall) return
    s.lastCall[r] <- q
    local caller = faithName(faith) + " faith"
    try { local a = api(), lf = a.leaderOf(faith), ti = a.titleOf(faith); if (lf != null && ti != null) caller = "The " + ti + " of " + I().fname(byName(lf)) }
    catch (e) {}
    I().ask("holy_call", p.id, "A Call to Win Back " + name,
        caller + " calls the faithful to win back " + name + ".\n\nAccept: if " + name + " is yours within " + CFG.seasons + " seasons, your ruler gains " + CFG.oathPiety +
        " piety and your lords stand higher at court. If not, your ruler loses " + CFG.failPiety + " piety.\nDecline: nothing is lost but the chance.",
        { fid = p.id, region = r, faith = faith, faithName = faithName(faith), town = name, realm = I().fname(p), rid = rid })
}

local function keepOath(q) {
    local s = st(), o = s.oath
    if (!("fid" in o)) return
    local p = I().player()
    if (p == null || p.id != o.fid) { s.oath = {}; return }
    local name = townName(o.region), rid = regionId(o.region)
    if (I().ownerId(town(o.region)) == p.id) {
        piety(p, CFG.oathPiety)
        try { if ("dlvaFavour" in getroottable()) for (local i = 0; i < p.characterRecordCount; i++) ::dlvaFavour.add(p.characterRecord(i), CFG.oathFavour, "Kept the holy oath") } catch (e) {}
        I().news("The Oath Is Kept", name + " is won back for the " + faithName(o.faith) + " faith. Your ruler's piety and your lords' standing rise.", [p.id], rid)
        s.oath = {}
    } else if (q > o.dueQ) {
        piety(p, -CFG.failPiety)
        I().news("The Oath Is Broken", name + " was not won back in time. The faithful murmur against your ruler.", [p.id], rid)
        s.oath = {}
    }
}

local hooked = false
local function hook() {
    if (hooked) return
    local a = api()
    if (a == null || !("onHolyCity" in a)) return
    a.onHolyCity(function(r, faith, was, now) { try { changed(r, faith, was, now) } catch (e) { log("change: " + e) } })
    hooked = true
    log("listening to the faiths script")
}
hook()
::events.on("FactionTurnStart", function(e) { try { hook() } catch (x) {} })
I().onQuarter(function(q) { try { hook(); keepOath(q) } catch (e) { log("step: " + e) } })
::dlva_holy_cities_status <- function() {
    local s = st(), r = (hooked ? "listening" : "NOT listening (no ::dlvaFaithsApi)") + ", " + s.changes + " changes seen, oath " + (("region" in s.oath) ? s.oath.region : "none")
    log(r); return r
}
log("loaded")
