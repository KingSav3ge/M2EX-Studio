// ============================================================================
// scripted_risings.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// A realm that starts with no land rises on a date, in a named town, as it did in history. Within its
// window, while the town is held by one of the lords you list and is not under siege, the realm takes the
// town (and any other listed towns the same lord holds that are not his capital), a leader takes the field
// with an army, a second commander may follow, war is declared on the old lord and peace made with friends.
// It rises at once in the first quarter it can, otherwise with retryPct each quarter until the window ends.
// Nothing changes if the army cannot be placed or the town will not pass over: it is undone and tried later.
//
// HOW TO USE IT
//   All the data is in RISINGS. The engine code below names no faction, region, unit or person. A row:
//     id, faction (descr_sm_factions name; start it dead_until_resurrected with no settlements)
//     home = "Region_Province" (the town it rises in), also = ["Region_Province", ...] (taken too, if the
//       same lord holds them and they are not his capital)
//     from = [year, season], until = [year, season]   (season 0 winter, 1 spring, 2 summer, 3 autumn)
//     lords = ["faction", ...]   who may hold the town for the rising to start ("slave" = rebels);
//             leave it out to allow anyone but the realm itself
//     retryPct, purse (treasury after the rising), faith (optional, the realm's faith after rising)
//     leader = [first name, last name, age], army = [unit names]   (descr_unit names)
//     second = { who = [first, last, age], units = [...] }   (optional)
//     war = true (declare war on the old lord unless he is a rebel), friends = ["faction", ...]
//     title, text   (text may use {town}, {lord} and {list} for every town taken)
//   The example is NOT in the stock 1080 campaign, which has no realm waiting to rise: it is written for a
//   mod that adds a landless "bulgaria" and a "Tarnovo_Province" region. Base-game unit names are used.
//
// NEEDS
//   ::dlvaRex (00_core.nut)
//   ::dlvaInc (01_event_engine); ::dlvaOptionOn (02_options) when present
//
// REX SET
//   Untested in game: a rising by a dead faction writes Faction.status, which REX's API allows.
//   No faith change (Rome has no faiths).
// ============================================================================

// ======================================================================== MODDER DATA
local RISINGS = [
    { id = "asen", faction = "bulgaria", home = "Tarnovo_Province", also = ["Varna_Province"],
      from = [1185, 3], until = [1189, 3], retryPct = 25, purse = 6000, faith = "orthodox",
      lords = ["byzantium", "slave"],
      leader = ["Petar", "Asen", 35], army = ["Spear Militia", "Spear Militia", "Javelinmen", "Peasant Archers", "Peasant Archers"],
      second = { who = ["Ivan", "Asen", 30], units = ["Javelinmen", "Peasant Archers"] },
      war = true, friends = ["cumans"],
      title = "The Asen rising",
      text = "The brothers Petar and Ivan Asen have raised the Bulgarians and Vlachs against {lord}. {list} now answer to them, and Bulgaria has a tsar again." },
]
// ==================================================================== END MODDER DATA

local function I() { return ::dlvaInc }
local function log(m) { try { println("[RISING] " + m) } catch (e) {} }
local function wanted(id) { try { return ::dlvaOptionOn(id) } catch (e) { return true } }
local function st() { return I().store("risings", { done = {}, tried = {} }) }
local function Q(p) { return p[0] * 4 + p[1] }
local function byName(n) { foreach (f in I().factions()) { try { if (f.name == n) return f } catch (e) {} } return null }
local function landless(f) { try { return f != null && f.settlementCount == 0 } catch (e) { return false } }
local function town(rn) { return I().settlementOf(I().region(rn)) }
local function relate(a, b, word) {
    try { return ::Campaign.current().setStance(::Enum.DiplomaticRelation[word], a, b) } catch (e) { log(word + " failed: " + e) }
    return false
}
local RING = [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [-1, -1], [1, -1], [-1, 1], [2, 0], [-2, 0], [0, 2], [0, -2],
              [2, 2], [-2, -2], [2, -2], [-2, 2], [3, 0], [-3, 0], [0, 3], [0, -3], [3, 3], [-3, -3]]
local function freeTile(s, skip) {
    foreach (d in RING) {
        local x = s.tileX + d[0], y = s.tileY + d[1]
        if (skip != null && skip[0] == x && skip[1] == y) continue
        try { if (::game.isTileFree(x, y) && ::game.tileRegionId(x, y) == s.regionId) return [x, y] } catch (e) {}
    }
    return null
}
local function lordOk(r, s) {
    try {
        local o = s.owner.name
        if (o == r.faction) return false
        if ("lords" in r && r.lords.indexof(o) == null) return false
        if (s.siegeCount > 0) return false
        if (o != "slave" && s.isCapital) return false
        return true
    } catch (e) { return false }
}
// The home town, when the realm may rise there now; else null.
local function ready(r) {
    local f = byName(r.faction), s = town(r.home)
    if (f == null || !landless(f) || s == null || !lordOk(r, s)) return null
    return s
}
local function spawn(f, who, units, tile, guard, ctype) {
    local army = null
    try { army = f.spawnArmy(who[0], who[1], ctype, "", "", tile[0], tile[1], who[2], true, 0, guard, 2, 0, 0, -1) } catch (e) { log("army " + who[0] + ": " + e) }
    if (army != null) foreach (u in units) { try { army.createUnit(u, 1, 0, 0, -1) } catch (e) { log(u + ": " + e) } }
    return army
}
local function joinList(list) {
    local out = ""
    foreach (i, n in list) out += (i == 0 ? "" : (i == list.len() - 1 ? " and " : ", ")) + n
    return out
}
local function fill(t, place, lord, list) {
    foreach (k, v in { ["{town}"] = place, ["{lord}"] = lord, ["{list}"] = list }) {
        local i = t.indexof(k)
        while (i != null) { t = t.slice(0, i) + v + t.slice(i + k.len()); i = t.indexof(k, i + v.len()) }
    }
    return t
}
local function rise(r) {
    local f = byName(r.faction), s = ready(r)
    if (s == null) return false
    local old = s.owner, tile = freeTile(s, null), guard = -1, ctype = 7, was = 2
    try { guard = ::units.generalUnit(f.id, false).index } catch (e) {}
    if (tile == null || guard < 0) { log(r.id + ": no free tile or bodyguard, waiting"); return false }
    try { ctype = ::Enum.CharacterType.namedCharacter } catch (e) {}
    was = ::dlvaRex.statusOf(f)
    if (!::dlvaRex.setStatus(f, 0)) { log(r.id + ": status write refused, nothing changed"); return false }
    local army = spawn(f, r.leader, r.army, tile, guard, ctype)
    if (army == null) { ::dlvaRex.setStatus(f, was); log(r.id + ": no army, nothing changed"); return false }
    local given = false
    try { given = s.changeOwner(f, false) != false && s.owner.id == f.id } catch (e) { log("town: " + e) }
    if (!given) {
        try { army.leader.kill() } catch (e) {}
        ::dlvaRex.setStatus(f, was)
        log(r.id + ": town not handed over, undone")
        return false
    }
    try { if (army.leader != null) f.setLeader(army.leader.record, true) } catch (e) { log("leader: " + e) }
    if ("second" in r) { local t2 = freeTile(s, tile); if (t2 != null) spawn(f, r.second.who, r.second.units, t2, guard, ctype) }
    local taken = [I().townName(s)]
    if ("also" in r) foreach (rn in r.also) {
        local o = town(rn)
        try {
            if (o != null && o.owner.id == old.id && !o.isCapital && o.siegeCount == 0 && o.changeOwner(f, false) != false) taken.append(I().townName(o))
        } catch (e) { log(rn + ": " + e) }
    }
    if ("purse" in r) { try { f.money = r.purse } catch (e) {} }
    if (("war" in r) && r.war && old.name != "slave") relate(f, old, "war")
    if ("friends" in r) foreach (n in r.friends) {
        local c = byName(n)
        if (c == null || landless(c)) continue
        relate(f, c, "peace")
        try { ::dlvaRex.setRegard(f, c, 0.6); ::dlvaRex.setRegard(c, f, 0.6) } catch (e) {}
    }
    st().done[r.id] <- I().quarter()
    local text = fill(r.text, taken[0], old.name == "slave" ? "their masters" : I().fname(old), joinList(taken))
    I().news(r.title, text, [f.id, old.id], s.regionId)
    log(r.id + ": " + text)
    return true
}
local function step(q) {
    local S = st()
    foreach (r in RISINGS) {
        try {
            if (r.id in S.done || q < Q(r.from) || q > Q(r.until) || !wanted(r.id)) continue
            if (ready(r) == null) continue
            local first = !(r.id in S.tried)
            S.tried[r.id] <- q
            if (first || I().roll100() < r.retryPct) rise(r)
        } catch (e) { log(r.id + ": " + e) }
    }
}
local BOOT = { done = false }
local function boot() {
    if (BOOT.done || !("dlvaInc" in getroottable())) return
    BOOT.done = true
    I().onQuarter(step)
    log("registered, " + RISINGS.len() + " risings")
}
boot()
::events.on("campaignTick", function(...) { if (!BOOT.done) try { boot() } catch (e) { log("boot failed: " + e) } })

// Console: sq ::dlva_risings_status()     sq ::dlva_rising_force("asen")   (throwaway saves only)
::dlva_risings_status <- function() {
    local out = ""
    foreach (r in RISINGS) {
        local s = town(r.home), o = "?"
        try { o = s.owner.name } catch (e) {}
        if (byName(r.faction) == null) log("NOT FOUND faction " + r.faction)
        local names = [r.home]
        if ("also" in r) foreach (rn in r.also) names.append(rn)
        foreach (rn in names) if (I().region(rn) == null) log("NOT FOUND region " + rn)
        out += r.id + ": risen " + (r.id in st().done) + ", town held by " + o + ", ready " + (ready(r) != null) + "; "
    }
    out += "quarter " + I().label(I().quarter())
    log(out); return out
}
::dlva_rising_force <- function(id) {
    foreach (r in RISINGS) if (r.id == id) return rise(r) ? "risen" : "failed, see the log"
    return "no such rising"
}
log("loaded")
