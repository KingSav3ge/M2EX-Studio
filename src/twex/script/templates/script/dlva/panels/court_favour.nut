// ============================================================================
// dlva/panels/court_favour.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Great lords stand high or low with the crown (a Senate stand-in): war service, loyalty, gifts and the court's requests move the score; it moves loyalty and other scripts can read it.
//
// SETTINGS
//   CFG thresholds, prices and waits. The page joins a panel called "realm": change parent and icon, or drop parent.
//
// NEEDS
//   ::dlvaInc (01_event_engine), ::dlvaOptionOn (02_options, when present), ::dlvaUI.kit (00_panel_kit)
//
// Court Favour - the great lords of each realm stand high or low with the crown,
// in place of Rome's Senate. Needs the event engine (::dlvaInc) and the panel kit (::dlvaUI.kit).
//   Who: every grown man of the ruling family and every general, in every realm.
//   Score: 0 to 100, kept in the save. A new lord starts from his loyalty.
//   Each season: war service (men slain since last season) and steady loyalty raise
//     it, disloyalty lowers it, and every score drifts a little back towards the middle.
//   Effects: once a year a lord high in favour (CFG.high) gains one loyalty, a lord
//     low in favour (CFG.low) loses one.
//   The crown's request (player only): now and then the court asks the realm to take
//     a town on its border from rebels or an enemy within CFG.missionSeasons seasons.
//     Accept and succeed: every lord gains favour and the treasury is paid. Fail, or
//     refuse, and the lords think less of the crown.
//   Gifts: on the Favour page under Realm, a lord can be given a gift of land or gold,
//     once in CFG.giftWait seasons for each lord.
//   For other scripts: ::dlvaFavour.of(record), .realm(faction), .top(faction, n),
//     .add(record, n, why). The titles and offices scripts may read these.
// Console: sq ::dlva_favour_status()   Log: "[FAVOUR]".
// ============================================================================
local CFG = {
    frames = 60, rowH = 60,
    start = 30, perLoyal = 4,          // a new lord: start + perLoyal * loyalty
    high = 75, low = 25,
    killsPerPoint = 60, serviceMost = 5,
    missionSeasons = 8, missionEvery = 12, missionPay = 2500, missionGain = 10, missionLoss = 5, refuseLoss = 3,
    gift = 600, giftGain = 12, giftWait = 4
}
local function I() { return ::dlvaInc }
local function K() { return ::dlvaUI.kit }
local function wanted(id) { try { return ::dlvaOptionOn(id) } catch (e) { return true } }
local function log(m) { try { println("[FAVOUR] " + m) } catch (e) {} }
local function st() { return I().store("favour", { lords = {}, mission = {}, lastMissionQ = -99, lastYear = -1 }) }
local told = {}
local function tell(k, m) { if (!(k in told)) { told[k] <- true; log(m) } }
local view = { note = "", good = true }
local cache = { age = 0, owner = -1, list = [] }

local function clamp(n) { return n < 0 ? 0 : (n > 100 ? 100 : n) }
local function keyOf(f, r) { try { return f.name + "|" + r.shortName + "|" + r.birthYear + "|" + r.birthSeason } catch (e) { return "" } }
local function nameOf(r) { try { return r.displayName } catch (e) {} try { return r.shortName } catch (e) {} return "?" }
local function lord(r) {
    try {
        if (r == null || !r.isAlive || !r.isMale || r.isChild || r.age < 16) return false
        return r.isFamilyMember || r.character != null
    } catch (e) { return false }
}
local function lordsOf(f) {
    local out = []
    try {
        for (local i = 0; i < f.characterRecordCount; i++) {
            local r = f.characterRecord(i)
            if (lord(r)) out.append(r)
        }
    } catch (e) { tell("lords", "lords: " + e) }
    return out
}
local function entry(f, r) {
    local L = st().lords, k = keyOf(f, r)
    if (k == "") return null
    if (!(k in L)) {
        local loy = 5
        try { loy = r.loyalty } catch (e) {}
        local kills = 0
        try { kills = r.kills } catch (e) {}
        L[k] <- { score = clamp(CFG.start + CFG.perLoyal * loy), kills = kills, gift = -99, why = "" }
    }
    return L[k]
}
local function addTo(f, r, n, why) {
    local e = entry(f, r)
    if (e == null) return
    e.score = clamp(e.score + n)
    if (why != "") e.why = why
}

// ---------------------------------------------------------------- public API
::dlvaFavour <- {
    function of(r) { try { local e = entry(r.faction, r); return e == null ? 50 : e.score } catch (e) { return 50 } },
    function realm(f) {
        local list = lordsOf(f), sum = 0
        if (list.len() == 0) return 50
        foreach (r in list) { local e = entry(f, r); sum += e == null ? 50 : e.score }
        return sum / list.len()
    },
    function top(f, n) {
        local list = lordsOf(f)
        list.sort(function(a, b) { return ::dlvaFavour.of(b) <=> ::dlvaFavour.of(a) })
        return list.len() > n ? list.slice(0, n) : list
    },
    function add(r, n, why = "") { try { addTo(r.faction, r, n, why) } catch (e) { tell("api", "add: " + e) } }
}

// ---------------------------------------------------------------- the seasons
local function season(f, yearTurn) {
    foreach (r in lordsOf(f)) {
        local e = entry(f, r)
        if (e == null) continue
        local kills = 0, loy = 5
        try { kills = r.kills } catch (x) {}
        try { loy = r.loyalty } catch (x) {}
        local service = (kills - e.kills) / CFG.killsPerPoint
        e.kills = kills
        if (service > CFG.serviceMost) service = CFG.serviceMost
        if (service > 0) { e.score = clamp(e.score + service); e.why = "War service" }
        if (loy >= 7) e.score = clamp(e.score + 1)
        else if (loy <= 3) { e.score = clamp(e.score - 2); e.why = "Disloyal" }
        if (e.score > 50) e.score--
        else if (e.score < 50) e.score++
        if (!yearTurn) continue
        try {
            if (e.score >= CFG.high && loy < 10) r.loyalty = loy + 1
            else if (e.score <= CFG.low && loy > 0) r.loyalty = loy - 1
        } catch (x) { tell("loyalty", "loyalty: " + x) }
    }
}
// Forget lords who have died, so the save does not grow without end.
local function prune() {
    local L = st().lords, live = {}
    foreach (f in I().factions()) { if (I().alive(f)) foreach (r in lordsOf(f)) live[keyOf(f, r)] <- true }
    local gone = []
    foreach (k, v in L) if (!(k in live)) gone.append(k)
    foreach (k in gone) L.$rawdelete(k)
}

// ---------------------------------------------------------------- the crown's request
local function atWar(a, b) { try { return ::Campaign.current().checkStance(::Enum.DiplomaticRelation.war, a, b) } catch (e) { return false } }
local function target(p) {
    local out = []
    try {
        for (local i = 0; i < p.neighbourRegionCount; i++) {
            local s = I().settlementOf(I().region(p.neighbourRegionId(i)))
            if (s == null) continue
            local o = s.owner
            if (o == null || o.id == p.id) continue
            if (o.name == "slave" || atWar(p, o)) out.append(s)
        }
    } catch (e) { tell("target", "target: " + e) }
    if (out.len() == 0) return null
    return out[I().roll100() % out.len()]
}
local function allLords(f, n, why) { foreach (r in lordsOf(f)) addTo(f, r, n, why) }
I().handle("favour_mission", {
    accept = function(d) {
        st().mission = { fid = d.fid, region = d.region, town = d.town, dueQ = I().quarter() + CFG.missionSeasons }
        I().chronicle("The crown has promised the court to take " + d.town + " within " + CFG.missionSeasons + " seasons.")
    },
    decline = function(d) {
        local f = I().factionById(d.fid)
        if (f != null) allLords(f, -CFG.refuseLoss, "The crown refused the court")
    },
    ai = function(d) { return false }
})
local function missions(p) {
    local s = st(), m = s.mission, q = I().quarter()
    if ("fid" in m) {
        if (m.fid != p.id) { s.mission = {}; return }
        local town = I().settlementOf(I().region(m.region))
        if (town != null && I().ownerId(town) == p.id) {
            allLords(p, CFG.missionGain, "The crown kept its word")
            p.money = p.money + CFG.missionPay
            I().news("The court is pleased", "You have taken " + m.town + " as the court asked. Your lords stand higher with the crown, and " + CFG.missionPay + " florins come in gifts.", [p.id], m.region)
            s.mission = {}
        } else if (q > m.dueQ) {
            allLords(p, -CFG.missionLoss, "The crown failed the court")
            I().news("The court is disappointed", m.town + " was not taken in time. Your lords think less of the crown.", [p.id], m.region)
            s.mission = {}
        }
        return
    }
    if (!wanted("court_requests") || q - s.lastMissionQ < CFG.missionEvery) return
    local t = target(p)
    if (t == null) return
    s.lastMissionQ = q
    local name = I().townName(t)
    I().ask("favour_mission", p.id, "The court asks for " + name,
        "Your lords press the crown to take " + name + " within " + CFG.missionSeasons + " seasons.\n\nAccept: if " + name + " is yours in time, every lord gains " +
        CFG.missionGain + " favour and the treasury gains " + CFG.missionPay + " florins. If not, every lord loses " + CFG.missionLoss + ".\nDecline: every lord loses " + CFG.refuseLoss + " favour.",
        { fid = p.id, region = t.regionId, town = name })
}

local function step(q) {
    local s = st(), year = q / 4, yearTurn = year != s.lastYear
    s.lastYear = year
    foreach (f in I().factions()) {
        if (f.name == "slave" || !I().alive(f)) continue
        try { season(f, yearTurn) } catch (e) { tell("season" + f.name, "season " + f.name + ": " + e) }
    }
    if (yearTurn) prune()
    local p = I().player()
    if (p != null) try { missions(p) } catch (e) { log("missions: " + e) }
    cache.age = 0
}
I().onQuarter(function(q) { try { step(q) } catch (e) { log("step: " + e) } })

// ---------------------------------------------------------------- the Favour page
local function give(f, r) {
    local e = entry(f, r)
    if (e == null || f.money < CFG.gift || I().quarter() - e.gift < CFG.giftWait) return
    f.money = f.money - CFG.gift
    e.gift = I().quarter()
    addTo(f, r, CFG.giftGain, "A gift from the crown")
    cache.age = 0
    view.note = nameOf(r) + " has received a gift and stands higher with the crown."; view.good = true
}
local function word(n) { return n >= CFG.high ? "In high favour" : (n <= CFG.low ? "Out of favour" : (n >= 50 ? "Well regarded" : "Coolly regarded")) }
local function draw(a) {
    local k = K(), p = I().player(), s = st()
    if (p == null) return
    if (cache.owner != p.id || cache.age-- <= 0) { local l = lordsOf(p); l.sort(function(x, y) { return ::dlvaFavour.of(y) <=> ::dlvaFavour.of(x) }); cache = { age = CFG.frames, owner = p.id, list = l } }
    local list = cache.list
    k.label("Your lords stand at " + ::dlvaFavour.realm(p) + " in the favour of the crown. Above " + CFG.high + " a lord grows more loyal each year; below " + CFG.low + " he grows less.",
        a.x, a.y, a.w, 26, 15, k.C.body, -1)
    local m = s.mission, line = ("fid" in m) ? "The court waits for " + m.town + ", " + (m.dueQ - I().quarter()) + " seasons left." : "The court has no request of the crown at present."
    k.label(line, a.x, a.y + 28, a.w, 24, 14, k.C.muted, -1)
    local top = a.y + 58
    if (view.note != "") { k.label(view.note, a.x, top, a.w, 24, 15, view.good ? k.C.good : k.C.warn, -1); top += 28 }
    local h = a.y + a.h - top
    if (list.len() == 0) { k.label("Your realm has no grown lords.", a.x, top, a.w, 28, 15, k.C.muted, -1); return }
    local first = k.scrolled("favourlords", a.x, top, a.w, h, list.len(), CFG.rowH)
    for (local n = first; n < list.len() && (n - first + 1) * CFG.rowH <= h; n++) {
        local r = list[n], y = top + (n - first) * CFG.rowH
        if (!r.valid) continue
        local e = entry(p, r)
        if (e == null) continue
        local wait = CFG.giftWait - (I().quarter() - e.gift), ok = wait <= 0 && p.money >= CFG.gift
        k.card(a.x, y, a.w - 36, CFG.rowH - 6, e.score >= CFG.high)
        k.text(nameOf(r) + ", " + r.age + ": " + e.score + ", " + word(e.score), a.x + 14, y + 6, 16, e.score >= CFG.high ? k.C.gold : (e.score <= CFG.low ? k.C.warn : k.C.body))
        k.text("Loyalty " + r.loyalty + (e.why == "" ? "" : ". Lately: " + e.why), a.x + 14, y + 30, 14, k.C.muted)
        local who = r
        if (k.button("Gift, " + CFG.gift, a.x + a.w - 196, y + 10, 146, 34, ok, wait > 0 ? "Again in " + wait + " seasons" : null, false, "favourgift" + n))
            k.pending.append(function() { give(p, who) })
    }
}
try {
    K().register({ id = "favour", parent = "realm", page = "Favour", name = "Favour", title = "Favour at Court", subtitle = "How your lords stand with the crown", order = 15, icon = "tab_realm",
        tip = "Favour: how your lords stand with the crown, and the court's requests", draw = draw })
} catch (e) { log("panel kit unavailable: " + e) }

::dlva_favour_status <- function() {
    local p = I().player(), s = st()
    local r = (p == null ? "no player" : p.name + " favour " + ::dlvaFavour.realm(p) + ", " + lordsOf(p).len() + " lords") + "; " + s.lords.len() + " lords known; mission " + (("town" in s.mission) ? s.mission.town : "none")
    log(r); return r
}
log("loaded")
