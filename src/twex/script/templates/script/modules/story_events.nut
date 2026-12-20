// ============================================================================
// story_events.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Dated story events that also test the live map. Each story fires once, inside its window, for one
// realm: as news, or as a card with two answers (an AI ruler answers by its ai rule). Answers run a list of
// effects: money, unrest, faith shifts, standing, war or peace, troops, a field army, rebels, a town handed
// over, an event counter, a flag, a coin toss, or a follow-up story some quarters later. Three smaller
// tables do the rest: crusade calls (a crusade starts if a holy place is held by the wrong faith), great
// cities (news when one changes faith), and milestones (a reward when the player gathers a set of regions
// the campaign did not start with).
//
// HOW TO USE IT
//   All the data is in STORIES, CRUSADE_CALLS, CITIES, GROUPS and MILESTONES. The engine names no faction,
//   region or unit. A story row:
//     id, faction, kind = "news" | "card", from / until = [year, season] (season 0 winter .. 3 autumn)
//     followUp = true: the story only fires when an effect { fx = "later" } schedules it
//     when = { holds = [regions], lacks = [regions], alive = [factions], dead = [factions],
//              flag = "key", flagIs = value, richOver = florins }      (all optional)
//     title, text, pic (event picture, default "POINTS"), region (map pin; {town} in text names its town)
//     then = [effects] (news),  accept = [effects], decline = [effects], ai = { chance = n } | { richOver = n }
//   Effects (a table with fx = ...). "faction" means the story's realm unless the effect names one with to:
//     { fx = "money", n }                       { fx = "unrest", region, n }
//     { fx = "faithShift", from, into, pct }    { fx = "standing", with = [factions], by }
//     { fx = "stance", with = faction, kind = "war" | "peace" | "alliance" }
//     { fx = "troops", units = [...], region }  join a garrison (the region if held, else the capital)
//     { fx = "army", region, who = [first, last], age, units = [...] }   (first unit is the general's)
//     { fx = "rebels", region, units = [...] }  rebels besiege the town (or riot, if no room)
//     { fx = "town", region, to = faction }     { fx = "counter", name, value }
//     { fx = "flag", key, value }               { fx = "later", story, quarters } or { ..., at = [year, season] }
//     { fx = "chance", pct, yes = [effects], no = [effects] }
//     { fx = "news", title, text, region, pic, all = true }   (all: the player hears it whoever he plays)
//   The examples are original stories for the stock 1080 campaign (Cnut's fleet, Robert Guiscard, the
//   Almoravids), with stock factions, regions and units. Run the probe once to see any name that is missing.
//
// NEEDS
//   ::dlvaInc (01_event_engine; cards are moved to the front of its queue)
// ============================================================================

// ======================================================================== MODDER DATA
local STORIES = [
    { id = "cnut_fleet", faction = "england", kind = "card", from = [1085, 1], until = [1086, 1],
      when = { holds = ["London_Province"], alive = ["denmark"] }, region = "London_Province",
      title = "The Danish fleet",
      text = "King Cnut of Denmark claims England as heir of the old Danish kings, and a great fleet is said to be gathering in the Limfjord.\n\nAccept: hire troops and quarter them on the shires (3,000 florins).\nDecline: trust to the sea and the weather.",
      accept = [{ fx = "money", n = -3000 }, { fx = "troops", region = "London_Province", units = ["Town Militia", "Spear Militia", "Peasant Archers"] },
                { fx = "later", story = "cnut_dies", quarters = 2 }],
      decline = [{ fx = "chance", pct = 40, yes = [{ fx = "later", story = "danes_land", quarters = 2 }], no = [{ fx = "later", story = "cnut_dies", quarters = 2 }] }],
      ai = { richOver = 6000 } },
    { id = "cnut_dies", faction = "england", kind = "news", followUp = true, from = [1085, 0], until = [1090, 0],
      title = "The fleet never sails",
      text = "Cnut's levies grew tired of waiting, and in Odense the king has been killed by his own men. The Danish threat is over.",
      then = [] },
    { id = "danes_land", faction = "england", kind = "news", followUp = true, from = [1085, 0], until = [1090, 0],
      region = "York_Province", title = "Danes in the north",
      text = "A Danish host has come ashore in the north, and the old Danelaw has risen to join it. Rebels are camped outside {town}.",
      then = [{ fx = "rebels", region = "York_Province", units = ["Spear Militia", "Spear Militia", "Peasant Archers"] }, { fx = "unrest", region = "York_Province", n = 3 }] },
    { id = "guiscard", faction = "byzantium", kind = "card", from = [1081, 1], until = [1082, 3],
      when = { holds = ["Constantinople_Province"], alive = ["sicily"] }, region = "Constantinople_Province",
      title = "The Normans of Apulia",
      text = "Robert Guiscard has crossed the Adriatic with his knights and means to march on {town}. The treasury is empty.\n\nAccept: melt down the church plate to pay for the war (4,000 florins, but the clergy and the city will not forgive it soon).\nDecline: leave the churches alone and fight with what you have.",
      accept = [{ fx = "money", n = 4000 }, { fx = "unrest", region = "Constantinople_Province", n = 3 }, { fx = "flag", key = "plate", value = 1 },
                { fx = "later", story = "guiscard_dies", at = [1085, 2] }],
      decline = [{ fx = "standing", with = ["sicily"], by = -0.2 }, { fx = "later", story = "guiscard_dies", at = [1085, 2] }],
      ai = { chance = 70 } },
    { id = "guiscard_dies", faction = "byzantium", kind = "news", followUp = true, from = [1081, 0], until = [1090, 0],
      title = "Death on Cephalonia",
      text = "Robert Guiscard has died of fever on Cephalonia. His sons quarrel over Apulia and the Norman army goes home.",
      then = [{ fx = "stance", with = "sicily", kind = "peace" }] },
    { id = "almoravids", faction = "spain", kind = "news", from = [1086, 1], until = [1087, 0],
      when = { alive = ["moors"] }, title = "The Almoravids cross",
      text = "Yusuf ibn Tashfin has crossed from Africa at the call of the taifa kings. Christian Spain should expect a harder war.",
      then = [{ fx = "standing", with = ["moors"], by = -0.3 }] },
]
// A crusade starts against target if its owner's faith is in heldByFaiths, no crusade is running, and caller lives.
local CRUSADE_CALLS = [
    { id = "kings", target = "Jerusalem_Province", from = [1188, 1], until = [1190, 2], heldByFaiths = ["islam"], caller = "papal_states",
      title = "The kings take the cross", text = "The emperor and the kings of France and England swear to win back Jerusalem.", pic = "POINTS" },
]
// Faith of the owner -> group. A city's news goes out when the group of its owner changes.
local GROUPS = { catholic = "latin", orthodox = "eastern", islam = "muslim", pagan = "other", heretic = "other" }
local CITIES = [
    { region = "Constantinople_Province", latin = ["The Queen of Cities has fallen to the Latins", "POINTS"],
      muslim = ["The walls of Theodosius are breached, and the call to prayer is heard from Hagia Sophia", "POINTS"],
      eastern = ["The Greek liturgy is sung again in Hagia Sophia", "POINTS"] },
    { region = "Jerusalem_Province", latin = ["The cross stands again over the Holy Sepulchre", "POINTS"],
      muslim = ["The crescent stands again over the Dome of the Rock", "POINTS"],
      eastern = ["The Eastern churches keep the Holy Sepulchre", "POINTS"] },
    { region = "Toledo_Province", latin = ["The old Visigothic capital is Christian again", "POINTS"],
      muslim = ["Toledo returns to the rule of Islam", "POINTS"] },
]
// Player only. near = tell the player when he holds that many (0 = never). Starting holdings never count.
local MILESTONES = [
    { id = "anatolia", who = ["byzantium"], near = 2, gold = 8000, units = ["Byzantine Spearmen"], pic = "POINTS",
      title = "The coast of Asia restored", text = "From Nicaea to Antioch the old themes are Roman again.",
      regions = ["Nicaea_Province", "Smyrna_Province", "Antioch_Province"] },
    { id = "hispania", who = ["spain", "portugal"], near = 0, gold = 6000, units = [], pic = "POINTS",
      title = "The western kingdoms joined", text = "Leon, Toledo and Lisbon answer to one crown.",
      regions = ["Leon_Province", "Toledo_Province", "Lisbon_Province"] },
]
// ==================================================================== END MODDER DATA

local P = "[STORY] "
local function log(m) { try { println(P + m) } catch (e) {} }
local function I() { return ::dlvaInc }
local function st() { return I().store("stories", { due = {}, cityFaith = {}, flags = {}, baseline = {} }) }
local function campaign() { try { return ::Campaign.current() } catch (e) { return null } }
local function Q(p) { return p[0] * 4 + p[1] }
local NEVER = 999999

local function byName(n) { foreach (f in I().factions()) { try { if (f.name == n) return f } catch (e) {} } return null }
local function live(n) { local f = byName(n); return f != null && I().alive(f) ? f : null }
local function town(rn) { return I().settlementOf(I().region(rn)) }
local function ownerOf(rn) { local s = town(rn); if (s == null) return null; try { return s.owner } catch (e) { return null } }
local function holds(f, rn) { local o = ownerOf(rn); try { return f != null && o != null && o.id == f.id } catch (e) { return false } }
local function label(rn) { local s = town(rn); return s == null ? rn : I().townName(s) }
local function rid(rn) { local s = town(rn); try { return s == null ? -1 : s.regionId } catch (e) { return -1 } }
local function faith(f) { try { return ::game.religionName(f.religionId).tolower() } catch (e) { return "" } }
local function group(f) { local n = faith(f); return n in GROUPS ? GROUPS[n] : "other" }
local function isSlave(f) { try { return f != null && f.name == "slave" } catch (e) { return false } }
local function money(f) { try { return f.money } catch (e) { return 0 } }
local function pay(f, n) { if (f != null) { try { f.money = f.money + n } catch (e) { log("money failed: " + e) } } }
local function storyOf(id) { foreach (s in STORIES) if (s.id == id) return s; return null }
local function opt(t, k, d) { return k in t ? t[k] : d }
local function fill(t, rn) {
    local i = t.indexof("{town}")
    while (i != null) { local v = rn == "" ? "" : label(rn); t = t.slice(0, i) + v + t.slice(i + 6); i = t.indexof("{town}", i + v.len()) }
    return t
}
local function stand(a, b, by) {
    if (a == null || b == null) return
    foreach (pair in [[a, b], [b, a]]) {
        try {
            local s = pair[0].standingTowards(pair[1])
            if (s == null) continue
            s = s + by
            pair[0].setStandingTowards(pair[1], s > 1.0 ? 1.0 : (s < -1.0 ? -1.0 : s))
        } catch (e) {}
    }
}
local function stance(a, b, kind) {
    try {
        local R = ::Enum.DiplomaticRelation
        return campaign().setStance(kind == "war" ? R.war : (kind == "alliance" ? R.alliance : R.peace), a, b)
    } catch (e) { log("stance " + kind + " failed: " + e) }
    return false
}
local function unrest(rn, n) { local s = town(rn); if (s != null) { try { s.turmoil = s.turmoil + n } catch (e) {} } }
local function shiftFaith(f, from, to, pct) {
    local a = -1, b = -1
    try { a = ::game.religionId(from); b = ::game.religionId(to) } catch (e) {}
    if (a < 0 || b < 0) return
    for (local i = 0; i < f.settlementCount; i++) {
        try {
            local s = f.settlement(i), x = s.religion(a), y = s.religion(b)
            if (x != null && y != null && x > 0) s.setReligion(b, y + x * pct / 100.0)
        } catch (e) {}
    }
}
local function capitalOf(f) {
    try { if (f.capital != null) return f.capital } catch (e) {}
    try { return f.settlement(0) } catch (e) {}
    return null
}
local function troops(f, rn, list) {
    local s = rn != "" && holds(f, rn) ? town(rn) : capitalOf(f), n = 0, a = null
    if (s == null) return 0
    try { a = s.army } catch (e) {}
    if (a == null) { try { a = s.createGarrisonArmy() } catch (e) { log("garrison failed: " + e) } }
    if (a == null) return 0
    foreach (u in list) { try { if (a.createUnit(u, 1, 0, 0, -1) != null) n++ } catch (e) { log("unit " + u + " failed: " + e) } }
    log(n + " of " + list.len() + " units joined at " + I().townName(s))
    return n
}
local RING = [[2, 0], [-2, 0], [0, 2], [0, -2], [2, 2], [-2, -2], [2, -2], [-2, 2], [1, 0], [-1, 0], [0, 1], [0, -1],
              [3, 0], [-3, 0], [0, 3], [0, -3], [3, 3], [-3, -3], [3, -3], [-3, 3], [4, 0], [-4, 0], [0, 4], [0, -4]]
local function fieldArmy(f, rn, who, age, family, units) {
    local s = town(rn)
    if (f == null || s == null || units.len() == 0) return null
    local idx = -1, sub = 0, ctype = 7, army = null
    try { idx = ::units.indexOf(units[0]) } catch (e) {}
    if (idx == null || idx < 0) { log("no unit " + units[0]); return null }
    try { ctype = ::Enum.CharacterType.namedCharacter } catch (e) {}
    if (isSlave(f)) { try { if (s.subFactionId >= 0) sub = s.subFactionId } catch (e) {} }
    foreach (d in RING) {
        if (army != null) break
        local x = s.tileX + d[0], y = s.tileY + d[1]
        try { if (!::game.isTileFree(x, y) || ::game.tileRegionId(x, y) != s.regionId) continue } catch (e) { continue }
        try { army = f.spawnArmy(who[0], who[1], ctype, "", "", x, y, age, family, sub, idx, 2, 0, 0, -1) } catch (e) { log("army failed: " + e) }
    }
    if (army == null) { log("no army could be placed at " + label(rn)); return null }
    for (local i = 1; i < units.len(); i++) { try { army.createUnit(units[i], 1, 0, 0, -1) } catch (e) { log("unit " + units[i] + " failed: " + e) } }
    return army
}
local function rebels(rn, units) {
    local a = fieldArmy(byName("slave"), rn, ["Primus", ""], 40, false, units)
    if (a == null) { unrest(rn, 4); return false }        // no room for an army: the town riots instead
    try { a.besiegeSettlement(town(rn), false) } catch (e) { log("siege order failed: " + e) }
    return true
}
local function setCounter(name, v) {
    try { if (::game.setEventCounter(name, v) != false) return } catch (e) {}
    try { ::game.runScriptCommand("set_event_counter", name + " " + v) } catch (e) { log("counter " + name + " failed") }
}

// ---------------------------------------------------------------- telling
local function tell(f, title, text, rn = "", pic = "POINTS", everyone = false) {
    local ids = []
    if (everyone) { local p = I().player(); if (p != null) ids.append(p.id) }
    if (f != null) ids.append(f.id)
    I().news(title, fill(text, rn), ids, rn == "" ? -1 : rid(rn), pic)
}
// A story card is dated, so it goes ahead of the everyday cards already waiting.
local function card(type, f, title, body, data) {
    data.fid <- f.id
    I().ask(type, f.id, title, body, data)
    if (!I().isPlayer(f)) return
    try {
        local q = ::persistent.dlvaInc.queue
        if (q.len() > 1 && q[q.len() - 1].type == type) q.insert(0, q.pop())
    } catch (e) { log("card order: " + e) }
}

// ---------------------------------------------------------------- effects
local run = null
run = function(f, list) {
    foreach (x in list) {
        try {
            local to = ("to" in x) && x.fx != "town" ? byName(x.to) : f, k = x.fx
            if (k == "money") pay(to, x.n)
            else if (k == "unrest") unrest(x.region, x.n)
            else if (k == "faithShift") { if (f != null) shiftFaith(f, x.from, x.into, x.pct) }
            else if (k == "standing") { foreach (n in x.with) stand(f, live(n), x.by) }
            else if (k == "stance") { local o = live(x.with); if (o != null && f != null) stance(f, o, x.kind) }
            else if (k == "troops") troops(to, opt(x, "region", ""), x.units)
            else if (k == "army") fieldArmy(to, x.region, x.who, opt(x, "age", 30), false, x.units)
            else if (k == "rebels") rebels(x.region, x.units)
            else if (k == "town") { local s = town(x.region), w = byName(x.to); if (s != null && w != null) s.changeOwner(w, true) }
            else if (k == "counter") setCounter(x.name, x.value)
            else if (k == "flag") st().flags[x.key] <- x.value
            else if (k == "later") st().due[x.story] <- ("at" in x ? Q(x.at) : I().quarter() + x.quarters)
            else if (k == "chance") run(f, I().roll100() < x.pct ? opt(x, "yes", []) : opt(x, "no", []))
            else if (k == "news") tell(f, x.title, x.text, opt(x, "region", ""), opt(x, "pic", "POINTS"), opt(x, "all", false))
            else log("unknown effect " + k)
        } catch (e) { log("effect " + x.fx + " failed: " + e) }
    }
}

// ---------------------------------------------------------------- stories
local function whenOk(s, f) {
    if (!("when" in s)) return true
    local w = s.when
    foreach (rn in opt(w, "holds", [])) if (!holds(f, rn)) return false
    foreach (rn in opt(w, "lacks", [])) if (holds(f, rn)) return false
    foreach (n in opt(w, "alive", [])) if (live(n) == null) return false
    foreach (n in opt(w, "dead", [])) if (live(n) != null) return false
    if ("flag" in w) {
        if (!(w.flag in st().flags)) return false
        if ("flagIs" in w && st().flags[w.flag] != w.flagIs) return false
    }
    if ("richOver" in w && money(f) < w.richOver) return false
    return true
}
local function fire(s, f) {
    local rn = opt(s, "region", ""), pic = opt(s, "pic", "POINTS")
    if (s.kind == "card") card("story:" + s.id, f, s.title, fill(s.text, rn), {})
    else { tell(f, s.title, s.text, rn, pic); run(f, opt(s, "then", [])) }
    log(s.id + " fired for " + f.name)
}
local function stories(q) {
    local D = st().due
    foreach (s in STORIES) {
        local f = live(s.faction)
        if (f == null || I().done("story:" + s.id)) continue
        if (opt(s, "followUp", false)) {
            if (!(s.id in D) || D[s.id] == NEVER || q < D[s.id]) continue
            D[s.id] = NEVER
            if (whenOk(s, f) && I().once("story:" + s.id)) fire(s, f)
            continue
        }
        if (q < Q(s.from) || q > Q(s.until) || !whenOk(s, f)) continue
        if (I().once("story:" + s.id)) fire(s, f)
    }
}
local function handlers() {
    foreach (s in STORIES) {
        if (s.kind != "card") continue
        local me = s
        I().handle("story:" + me.id, {
            accept = function(d) { run(I().factionById(d.fid), opt(me, "accept", [])) },
            decline = function(d) { run(I().factionById(d.fid), opt(me, "decline", [])) },
            ai = function(d) {
                local a = opt(me, "ai", { chance = 50 })
                if ("richOver" in a) return money(I().factionById(d.fid)) > a.richOver
                return I().roll100() < opt(a, "chance", 50)
            }
        })
    }
}

// ---------------------------------------------------------------- crusades, cities, milestones
local function crusades(q) {
    local c = null
    try { c = campaign().crusade } catch (e) {}
    if (c == null) return
    foreach (k in CRUSADE_CALLS) {
        if (q < Q(k.from) || q > Q(k.until) || I().done("story:" + k.id)) continue
        local o = ownerOf(k.target), t = town(k.target)
        if (o == null || t == null || k.heldByFaiths.indexof(faith(o)) == null || live(k.caller) == null) continue
        local idle = false
        try { idle = c.target == null } catch (e) {}
        if (!idle) continue
        local ok = false
        try { ok = c.start(t, 8, null) } catch (e) { log("crusade refused: " + e) }
        if (ok && I().once("story:" + k.id)) tell(null, k.title, k.text, k.target, opt(k, "pic", "POINTS"), true)
    }
}
local function cities(q) {
    local seen = st().cityFaith
    foreach (c in CITIES) {
        local o = ownerOf(c.region)
        if (o == null || isSlave(o)) continue
        local g = group(o)
        if (!(c.region in seen)) { seen[c.region] <- g; continue }
        if (seen[c.region] == g) continue
        seen[c.region] = g
        if (!(g in c)) continue
        tell(null, label(c.region) + " changes hands", c[g][0] + ". The city now answers to " + I().fname(o) + ".", c.region, c[g][1], true)
    }
}
local function milestones(q) {
    local p = I().player()
    if (p == null || !I().alive(p)) return
    local B = st().baseline
    foreach (m in MILESTONES) {
        if (m.who.indexof(p.name) == null) continue
        local n = 0, key = p.name + ":" + m.id
        foreach (rn in m.regions) if (holds(p, rn)) n++
        if (!(key in B)) B[key] <- n
        if (n == m.regions.len() && B[key] < n && I().once("mile:" + key)) {
            pay(p, m.gold)
            if (m.units.len() > 0) troops(p, "", m.units)
            tell(p, m.title, m.text + "\n\nYour lords send " + m.gold + " florins" + (m.units.len() > 0 ? " and fresh troops." : "."), "", m.pic)
        } else if (m.near > 0 && n >= m.near && B[key] < m.near && n < m.regions.len() && I().once("near:" + key)) {
            local left = ""
            foreach (rn in m.regions) if (!holds(p, rn)) left += (left == "" ? "" : ", ") + label(rn)
            tell(p, "Within reach", "You hold " + n + " of the " + m.regions.len() + " cities needed for this goal: " + m.title + ".\n\nStill to take: " + left + ".", "", m.pic)
        }
    }
}

local STEPS = [["stories", stories], ["crusades", crusades], ["cities", cities], ["milestones", milestones]]
local BOOT = { done = false }
local function boot() {
    if (BOOT.done || !("dlvaInc" in getroottable())) return
    BOOT.done = true
    handlers()
    I().onQuarter(function(q) { foreach (s in STEPS) { try { s[1](q) } catch (e) { log(s[0] + " failed: " + e) } } })
    log("registered, " + STORIES.len() + " stories")
}
boot()
::events.on("campaignTick", function(...) { if (!BOOT.done) try { boot() } catch (e) { log("boot failed: " + e) } })

// Console: sq ::dlva_stories_probe()      every name checked, and the state
//          sq ::dlva_stories_force("cnut_fleet")   fire one story now (throwaway saves only)
::dlva_stories_probe <- function() {
    local bad = 0, regs = [], facs = [], units = []
    local function eff(list) {
        foreach (x in list) {
            if ("region" in x) regs.append(x.region)
            if ("units" in x) foreach (u in x.units) units.append(u)
            if ("yes" in x) eff(x.yes)
            if ("no" in x) eff(x.no)
            if (x.fx == "later" && storyOf(x.story) == null) { bad++; log("no story " + x.story) }
        }
    }
    foreach (s in STORIES) {
        facs.append(s.faction)
        if ("region" in s) regs.append(s.region)
        if ("when" in s) { foreach (k in ["holds", "lacks"]) foreach (r in opt(s.when, k, [])) regs.append(r); foreach (k in ["alive", "dead"]) foreach (n in opt(s.when, k, [])) facs.append(n) }
        foreach (k in ["then", "accept", "decline"]) eff(opt(s, k, []))
    }
    foreach (k in CRUSADE_CALLS) { regs.append(k.target); facs.append(k.caller) }
    foreach (c in CITIES) regs.append(c.region)
    foreach (m in MILESTONES) { foreach (r in m.regions) regs.append(r); foreach (u in m.units) units.append(u) }
    foreach (n in facs) if (byName(n) == null) { bad++; log("NOT FOUND faction " + n) }
    foreach (r in regs) if (town(r) == null) { bad++; log("NOT FOUND town for region " + r) }
    foreach (u in units) { local i = -1; try { i = ::units.indexOf(u) } catch (e) {} if (i == null || i < 0) { bad++; log("NOT FOUND unit " + u) } }
    foreach (k, v in st().flags) log("flag " + k + " = " + v)
    foreach (k, v in st().due) if (v != NEVER) log("waiting " + k + " until " + I().label(v))
    local out = bad + " bad names; now " + I().label(I().quarter())
    log(out)
    return out
}
::dlva_stories_force <- function(id) {
    local s = storyOf(id)
    if (s == null) return "no such story"
    local f = byName(s.faction)
    if (f == null) return "no faction " + s.faction
    fire(s, f)
    return s.kind == "card" && I().isPlayer(f) ? "queued: end the turn" : "fired, see system.log.txt"
}
log("loaded")
