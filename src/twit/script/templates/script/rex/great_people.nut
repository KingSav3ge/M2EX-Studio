// ============================================================================
// great_people.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Historical scholars, builders, poets, jurists, physicians, captains and mystics look for a patron in
// their own lifetimes. The ruler who holds their home region may take them in for a price and a yearly
// pension. They serve as an ancillary of the ruler, leave a court in debt, and leave a legacy at death.
//
// SETTINGS
//   PEOPLE (key, name, kind, years, faith of the courts, price, regions in order of choice, one line on who
//   they are), FAITHS (your religion names), KINDS and LEGACY, and the settings at the top.
//   For each person add a record dlva_gp_<key> to export_descr_ancillaries.txt, before the first Trigger and
//   with no trigger of its own, for example:
//       Ancillary dlva_gp_jazari
//           Type dlva_great_person
//           Transferable  0
//           Image your_picture.tga
//           Description dlva_gp_jazari_desc
//           EffectsDescription dlva_gp_jazari_effects_desc
//           Effect Construction  10
//   and the keys dlva_gp_jazari, dlva_gp_jazari_desc and dlva_gp_jazari_effects_desc to export_ancillaries.txt.
//
// NEEDS
//   ::dlvaRex (00_core.nut)
//   ::dlvaInc (01_event_engine); more than 8 ancillaries need a raised limit (settlement_lordships)
//
// Great People - scholars, builders, poets, jurists, physicians, captains
// and mystics look for a patron in their own lifetimes.
//
//   Offer    From the year a person is known, the ruler who holds their home
//            region may be asked to take them in. The price is paid once, and a
//            tenth of it again every winter as a pension.
//   Refusal  They try the next court on their road, then rest three years and
//            begin again. Two players of one map will not see the same courts.
//   Service  The person is an ancillary of the ruler and passes to the next
//            ruler. A court keeps three at most. A court in debt for a year, or
//            without land, loses them, and they go back on the road.
//   Legacy   At their death, if they served two years or more, they leave one
//            lasting thing behind, by kind (LEGACY below).
//
// Needs 01_event_engine.nut (clock, cards, news) and one record for each person in
// export_descr_ancillaries.txt, named dlva_gp_<key>, with no triggers.
// Console: sq ::dlva_people_probe()          state, and every name checked
//          sq ::dlva_people_force("jazari")  offer one person now (test saves only)
// Log: "[PEOPLE]".  State: ::persistent.dlvaInc.ns.people
//
// REX SET
//   Faith is the realm's strongest belief where the mod has beliefs (descr_beliefs.txt), else its
//   culture; faith keys in the data are those names. The mystic's faith boost needs beliefs.
// ============================================================================

local P = "[PEOPLE] "
local function log(m) { try { println(P + m) } catch (e) {} }

// ---------------------------------------------------------------- settings
local MAX_COURT = 3          // great people at one court
local FIRST_WAIT = 2         // quarters of peace at the start of a campaign
local ASK_GAP = 3            // quarters between two offers to the same realm
local OFFER_CHANCE = 30      // percent each quarter that a person who is free looks for a court
local REST = 12              // quarters of rest once every court has refused
local SERVED = 8             // quarters of service needed for a legacy
local DEBT = 4               // quarters in debt before they leave
local LIMIT = 20             // ancillaries one character can hold (set by settlement_lordships.nut)

// key, name, kind, from year, death year, faith of the courts, price, regions, who
local PEOPLE = [
    { key = "langton", name = "Stephen Langton", kind = "jurist", year = 1185, until = 1228, faith = "latin", price = 2500, regions = ["Ile_de_France_Province", "Kent_Province", "London_Province"],
      who = "master of the Paris schools, who teaches that kings too are under the law" },
    { key = "jazari", name = "Ismail al-Jazari", kind = "builder", year = 1180, until = 1206, faith = "muslim", price = 3500, regions = ["Diyarbakir_Province", "Mosul_Province"],
      who = "chief engineer at Amid, maker of water clocks, pumps and mechanical servants" }
    // Add your own rows in the same shape.
]

local FAITHS = {
    latin = ["catholic", "protestant"],
    eastern = ["orthodox", "oriental", "nestorian"],
    muslim = ["islam", "shia", "ibadi"]
}
local KINDS = {
    poet = { noun = "poet", gives = "The ruler gains popularity and chivalry.", leaves = "Realms of your faith will think better of you." },
    scholar = { noun = "scholar", gives = "The ruler gains law, and agents cost less to train.", leaves = "Students will settle in your capital." },
    jurist = { noun = "jurist", gives = "The ruler gains law and loyalty.", leaves = "Unrest will ease in your towns." },
    physician = { noun = "physician", gives = "The ruler gains health, and more of his wounded recover.", leaves = "Your largest towns will grow." },
    builder = { noun = "master builder", gives = "Building costs less, and the ruler gains popularity.", leaves = "The finished works will repay twice their price." },
    captain = { noun = "captain", gives = "The ruler gains command, and his troops morale.", leaves = "The garrison of your capital will be better soldiers." },
    admiral = { noun = "admiral", gives = "The ruler gains naval command and trade.", leaves = "Your harbours will pay twice his price." },
    mystic = { noun = "teacher of the faith", gives = "The ruler gains piety and popularity.", leaves = "More people of your capital will share your faith." }
}

// ---------------------------------------------------------------- helpers
local function I() { return ::dlvaInc }
local function st() { return I().store("people", { court = {}, road = {}, rest = {}, gone = {}, asked = {}, lastAsk = {}, start = -1 }) }
local function person(key) { foreach (p in PEOPLE) if (p.key == key) return p; return null }
local function rec(key) { try { return ::vnv.ancillary("dlva_gp_" + key) } catch (e) { return null } }
local function ownerOf(rn) { try { return I().settlementOf(I().region(rn)).owner } catch (e) { return null } }
local function ridOf(rn) { try { return I().settlementOf(I().region(rn)).regionId } catch (e) { return -1 } }
local function isSlave(f) { try { return f.name == "slave" } catch (e) { return true } }
local function faith(f) { try { return ::dlvaRex.faithOf(f) } catch (e) { return "" } }
local function serves(p, f) { return p.faith == "any" || FAITHS[p.faith].indexof(faith(f)) != null }
local function money(f) { try { return f.money } catch (e) { return 0 } }
local function pay(f, n) { try { f.money = f.money + n } catch (e) { log("money: " + e) } }
local function capitalOf(f) {
    try { if (f.capital != null) return f.capital } catch (e) {}
    try { return f.settlement(0) } catch (e) {}
    return null
}
local function courtSize(fid) { local n = 0; foreach (k, c in st().court) if (c.fid == fid) n++; return n }
local function drop(t, k) { if (k in t) t.$rawdelete(k) }
local function living(r) { try { return r != null && r.isAlive } catch (e) { return false } }
local function same(a, b) { try { return a != null && b != null && a.index == b.index && a.fullName == b.fullName } catch (e) { return false } }
local function holderOf(f, key) { try { return f.findAncillaryHolder("dlva_gp_" + key) } catch (e) { return null } }
local function dismiss(f, key) {
    local h = f == null ? null : holderOf(f, key)
    if (h != null) { try { h.removeAncillary(rec(key)) } catch (e) { log("remove " + key + ": " + e) } }
}
// The person stands beside the ruler, or beside the heir while the ruler has no room.
local function attend(f, key) {
    local h = holderOf(f, key)
    local who = []
    try { who.append(f.leader) } catch (e) {}
    try { who.append(f.heir) } catch (e) {}
    if (living(h)) { foreach (w in who) if (same(h, w)) return true }
    foreach (w in who) {
        if (!living(w)) continue
        local room = false
        try { room = w.ancillaryCount < LIMIT } catch (e) {}
        if (!room) continue
        if (h != null) dismiss(f, key)
        try { if (w.addAncillary("dlva_gp_" + key)) return true } catch (e) { log("grant " + key + ": " + e) }
    }
    return false
}

// ---------------------------------------------------------------- legacies
local function grow(s, pct) { try { s.population = s.population + s.population * pct / 100; return true } catch (e) { return false } }
local LEGACY = {
    scholar = function(p, f) { grow(capitalOf(f), 5); return "Students still come to " + I().townName(capitalOf(f)) + " for the books left there." },
    jurist = function(p, f) {
        for (local i = 0; i < f.settlementCount; i++) { try { local s = f.settlement(i); local u = ::dlvaRex.unrestOf(s); if (u > 0) ::dlvaRex.setUnrest(s, u > 2 ? u - 2 : 0) } catch (e) {} }
        return "The judgments are copied in every town, and quarrels end sooner."
    },
    physician = function(p, f) {
        local towns = []
        for (local i = 0; i < f.settlementCount; i++) { try { towns.append(f.settlement(i)) } catch (e) {} }
        towns.sort(@(a, b) b.population <=> a.population)
        for (local i = 0; i < towns.len() && i < 5; i++) grow(towns[i], 3)
        return "The pupils keep the hospitals open, and fewer people die young."
    },
    builder = function(p, f) { pay(f, p.price * 2); return "The finished works draw visitors and gifts worth " + (p.price * 2) + " florins." },
    admiral = function(p, f) { pay(f, p.price * 2); return "The sea lanes stay safe a while longer, worth " + (p.price * 2) + " florins to the harbours." },
    poet = function(p, f) {
        local mine = faith(f)
        foreach (o in I().factions()) {
            try {
                if (o.id == f.id || !I().alive(o) || faith(o) != mine) continue
                local s = ::dlvaRex.regard(o, f)
                if (s != null) ::dlvaRex.setRegard(o, f, s + 0.05 > 1.0 ? 1.0 : s + 0.05)
            } catch (e) {}
        }
        return "The verses are sung at other courts, with your name in them."
    },
    captain = function(p, f) {
        local a = null, n = 0
        try { a = capitalOf(f).army } catch (e) {}
        if (a != null) {
            for (local i = 0; i < a.unitCount; i++) { try { local u = a.unit(i); if (u.experience < 9) { u.experience = u.experience + 1; n++ } } catch (e) {} }
        }
        log(n + " units trained")
        return "The veterans drill the garrison of the capital as they were drilled."
    },
    mystic = function(p, f) {
        // needs beliefs (descr_beliefs.txt): the realm's faith gains 5 points in the capital
        try { local s = capitalOf(f), r = ::dlvaRex.beliefIndex(::dlvaRex.faithOf(f)), v = r < 0 ? null : s.religion(r); if (v != null) s.setReligion(r, v + 0.05 > 1.0 ? 1.0 : v + 0.05) } catch (e) { log("faith: " + e) }
        return "Pilgrims come to the grave, and the faithful of the capital are more numerous."
    }
}

// ---------------------------------------------------------------- comings and goings
local function leave(key, c, f, why) {
    local p = person(key), s = st()
    dismiss(f, key)
    drop(s.court, key)
    s.road[key] <- (key in s.road ? s.road[key] : 0) + 1
    s.rest[key] <- I().quarter() + 4
    if (f != null && why != "") I().news(p.name + " leaves", p.name + " has left the court of " + I().fname(f) + ". " + why, [f.id])
}
local function passing(p, c, f, q) {
    local s = st(), text = p.name + ", " + p.who + ", is dead."
    dismiss(f, p.key)
    drop(s.court, p.key)
    s.gone[p.key] <- q
    if (q - c.since >= SERVED) { try { text = text + " " + LEGACY[p.kind](p, f) } catch (e) { log("legacy " + p.key + ": " + e) } }
    I().news("Death of " + p.name, text, [f.id], ridOf(p.regions[0]))
}
local function welcome(p, f) {
    local s = st(), q = I().quarter()
    pay(f, -p.price)
    s.court[p.key] <- { fid = f.id, since = q, debt = 0 }
    if (!attend(f, p.key)) log(p.key + " waits for a place beside the ruler")
    I().news(p.name + " at court", p.name + ", " + p.who + ", has entered the service of " + I().fname(f) + ".", [f.id], ridOf(p.regions[0]))
}
local function refuse(key) {
    local s = st(), p = person(key)
    drop(s.asked, key)
    s.road[key] <- (key in s.road ? s.road[key] : 0) + 1
    if (s.road[key] % p.regions.len() == 0) s.rest[key] <- I().quarter() + REST
}
local function offer(p, f) {
    local s = st(), q = I().quarter(), k = KINDS[p.kind]
    s.asked[p.key] <- q
    s.lastAsk["f" + f.id] <- q
    I().ask("dlva_people", f.id, p.name + " seeks a patron",
        p.name + ", " + p.who + ", would enter your service as a " + k.noun + ".\n\nPrice: " + p.price + " florins now, and " + (p.price / 10) + " each winter.\n" +
        k.gives + "\nLegacy, after two years or more of service: " + k.leaves + "\n\nRefuse, and they will try another court.", { key = p.key, fid = f.id })
}
local HANDLER = {
    accept = function(d) {
        local p = person(d.key), f = I().factionById(d.fid), s = st()
        if (p == null || d.key in s.court || d.key in s.gone) return
        if (f == null || !I().alive(f) || I().quarter() / 4 >= p.until || courtSize(d.fid) >= MAX_COURT) { refuse(d.key); return }
        if (money(f) < p.price) {
            refuse(d.key)
            I().news("An empty treasury", p.name + " waited for the money, saw that there was none, and left.", [f.id])
            return
        }
        drop(s.asked, d.key)
        welcome(p, f)
    },
    decline = function(d) { local s = st(); if (!(d.key in s.court) && !(d.key in s.gone)) refuse(d.key) },
    ai = function(d) { local p = person(d.key), f = I().factionById(d.fid); return money(f) > p.price * 4 && I().roll100() < 60 }
}

// ---------------------------------------------------------------- each quarter
local function courts(q) {
    local s = st(), keys = []
    foreach (k, c in s.court) keys.append(k)
    foreach (k in keys) {
        local c = s.court[k], p = person(k), f = I().factionById(c.fid)
        if (p == null) { drop(s.court, k); continue }
        if (f == null || !I().alive(f)) { leave(k, c, f, ""); continue }
        if (q / 4 >= p.until) { passing(p, c, f, q); continue }
        if (q % 4 == 0 && q > c.since) pay(f, -(p.price / 10))
        c.debt = money(f) < 0 ? c.debt + 1 : 0
        if (c.debt >= DEBT) { leave(k, c, f, "Nobody at a court in debt had been paid for a year."); continue }
        attend(f, k)
    }
}
local function seekers(q) {
    local s = st()
    foreach (p in PEOPLE) {
        local k = p.key
        if (k in s.gone || k in s.court) continue
        if (q / 4 < p.year) continue
        if (q / 4 >= p.until) { s.gone[k] <- q; drop(s.asked, k); continue }
        if (k in s.asked) { if (q - s.asked[k] > 8) drop(s.asked, k); continue }      // a lost card
        if (k in s.rest) { if (q < s.rest[k]) continue; drop(s.rest, k) }
        if (I().roll100() >= OFFER_CHANCE) continue
        local at = k in s.road ? s.road[k] : 0, f = ownerOf(p.regions[at % p.regions.len()])
        if (f == null || isSlave(f) || !I().alive(f) || !serves(p, f) || courtSize(f.id) >= MAX_COURT) { refuse(k); continue }
        local fk = "f" + f.id
        if (fk in s.lastAsk && q - s.lastAsk[fk] < ASK_GAP) continue
        offer(p, f)
    }
}
local function step(q) {
    local s = st()
    if (s.start < 0) s.start = q
    courts(q)
    if (q - s.start >= FIRST_WAIT) seekers(q)
}

local BOOT = { done = false }
local function boot() {
    if (BOOT.done || !("dlvaInc" in getroottable())) return
    BOOT.done = true
    I().handle("dlva_people", HANDLER)
    I().onQuarter(step)
    log("registered, " + PEOPLE.len() + " people")
}
boot()
::events.on("campaignTick", function(...) { if (!BOOT.done) try { boot() } catch (e) { log("boot failed: " + e) } })

::dlva_people_probe <- function() {
    local bad = 0, s = st()
    foreach (p in PEOPLE) {
        if (rec(p.key) == null) { bad++; log("no ancillary record for " + p.key) }
        foreach (r in p.regions) if (ownerOf(r) == null) { bad++; log("no town for region " + r) }
    }
    foreach (k, c in s.court) { local f = I().factionById(c.fid); log(person(k).name + " serves " + I().fname(f) + " since " + I().label(c.since) + (living(holderOf(f, k)) ? "" : " (no holder)")) }
    foreach (k, q in s.asked) log(person(k).name + " has been offered since " + I().label(q))
    local out = bad + " bad names; " + s.court.len() + " at court, " + s.gone.len() + " dead"
    log(out)
    return out
}
::dlva_people_force <- function(key) {
    local p = person(key), f = I().player(), s = st()
    if (p == null || f == null) return "no such person"
    if (key in s.court) return p.name + " already has a patron"
    offer(p, f)
    return "queued: end the turn"
}
log("loaded")
