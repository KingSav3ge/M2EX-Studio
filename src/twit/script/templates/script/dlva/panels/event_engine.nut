// ============================================================================
// dlva/panels/event_engine.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Shared services for event modules: engine-clock quarters, once-per-save receipts, an accept/decline
// card queue (one player card at a time, AI answers at once), a chronicle, news routing and promises
// with due dates.
//
// SETTINGS
//   MOD folder gate, START year/season mapping (turn 0 = your start quarter), card picture names.
//   Register handlers by type name (persistent state cannot hold functions).
//
// NEEDS
//   ::dlvaGame (dlva/game_core.nut)
//   ::dlvaInc, ::dlvaIncVolatile, ::persistent.dlvaInc
//
// Incidents core - shared services for the event modules
// Loads before the others (its name sorts first).
//
//   Clock      quarter years from the turn counter : turn 0 = summer of the first year, each
//              turn adds 4 / turns-per-year (2 at 2 turns a year). Seasons 0 winter,
//              1 spring, 2 summer, 3 autumn; ::dlvaInc.covers(s) says if this turn spans s.
//   Receipts   ::dlvaInc.once(key) is true exactly once per save.
//   Cards      ::dlvaInc.ask(...) queues an accept/decline card. Only ONE player
//              card is outstanding at a time (choice counters are shared), at
//              most one is raised per quarter, and an unanswered card takes its
//              default at the next quarter. AI owners answer at once through
//              the handler's ai() function. Handlers are registered by type
//              name, because persistent state cannot hold functions.
//   Chronicle  dated record of what occurred, what was promised and
//              what was delivered; ::dlvaInc.chronicle(text, regionId).
//   News       ::dlvaInc.news(...) reaches the player when the
//              player is a party, or the place borders the player's land.
//              Everything else goes to the chronicle only.
//   Promises   debtor, creditor, term and fulfilment; keeping or
//              breaking one moves the creditor's standing towards the debtor.
//
// Every module runs its quarterly step from ::dlvaInc.onQuarter(fn), called
// once per new quarter (re-ending a turn after a reload never repeats it).
// Console: sq ::dlva_inc_probe()      Log lines: "[INC]".  State: ::persistent.dlvaInc
// ============================================================================

local P = "[INC] "
local MOD = null                         // your mod folder name (::game.modName()), or null to run under any mod
local CARDS = ::dlvaGame.port == "medieval2"   // accept / decline event cards are Medieval II only
local CARD_PIC = "POINTS"                  // choice picture; Medieval II counts POINTS_accepted / POINTS_declined
local LAST_Q = 1699 * 4 + 3
local START_YEAR = 1080                   // fallback only: the campaign's own startYear is read first
local START_SEASON = 2                   // 0 winter, 1 spring, 2 summer, 3 autumn: the season of turn 0 (stock: summer)
local NEWS_PER_TURN = 2                  // popups from ::dlvaInc.news each turn; the rest go to the chronicle
local QUEUE_MAX = 3                      // cards that may wait; older ones take their default
local function log(m) { try { println(P + m) } catch (e) {} }
local function S(v) { try { return v == null ? "null" : v.tostring() } catch (e) { return "?" } }

local RNG = { f = null, seed = 15485863 }
try { RNG.f = require("math").rand } catch (e) {}
local function roll100() {
    if (RNG.f != null) { try { return RNG.f() % 100 } catch (e) {} }
    RNG.seed = (RNG.seed * 1103515245 + 12345) & 0x7FFFFFFF
    return (RNG.seed >> 8) % 100
}

local function root() {
    local s = null
    try {
        if (!("dlvaInc" in ::persistent)) ::persistent.dlvaInc <- {}
        s = ::persistent.dlvaInc
    } catch (e) {
        if (!("dlvaIncVolatile" in getroottable())) ::dlvaIncVolatile <- {}
        s = ::dlvaIncVolatile
    }
    local def = { lastQ = -1, receipts = {}, queue = [], open = {}, chronicle = [], promises = {}, seq = 0, ns = {}, lastCardQ = -1, newsQ = -1, newsN = 0 }
    foreach (k, v in def) if (!(k in s)) s[k] <- v
    return s
}

local function campaign() { try { return ::Campaign.current() } catch (e) { return null } }
// The clock is built on the turn counter, because the engine's season number does not always run forward.
local function tpy() {
    try { return ::dlvaGame.turnsPerYear() } catch (e) {}
    return 2
}
local function qpt() { local n = 4 / tpy(); return n < 1 ? 1 : n }
local function turnNo() {
    try { local n = ::game.turnNumber(); if (n != null) return n.tointeger() } catch (e) {}
    try { return campaign().turnNumber.tointeger() } catch (e) {}
    return -1
}
// the start year is read from the campaign (descr_strat start_date) so the calendar is
// right for any mod; START_YEAR is only the fallback. The season stays START_SEASON, because the engine's
// season numbering did not run forward reliably (see above).
local function startQ() {
    try { local y = campaign().startYear; if (y != null && y > 0) return y.tointeger() * 4 + START_SEASON } catch (e) {}
    return START_YEAR * 4 + START_SEASON
}
local function quarter() {
    if (campaign() == null) return -1
    local n = turnNo()
    return n < 0 ? -1 : startQ() + n * qpt()
}
local SEASONS = ["winter", "spring", "summer", "autumn"]
// winter is shown under the year it began in (winter 1080 = the turn after summer 1080)
local function label(q) { return q < 0 ? "-" : (q % 4 == 0 ? S(q / 4 - 1) : S(q / 4)) + " " + SEASONS[q % 4] }
local function covers(s) { local q = quarter(); if (q < 0) return false; return ((s - q % 4 + 4) % 4) < qpt() }
local function isPlayer(f) { try { return f != null && (f.isPlayerControlled == 1 || f.isPlayerControlled == true) } catch (e) { return false } }
local function factions() {
    local out = []
    try { local n = ::game.factionCount(); for (local i = 0; i < n; i++) { local f = ::game.faction(i); if (f != null) out.append(f) } } catch (e) {}
    return out
}
local function factionById(id) {
    foreach (f in factions()) { try { if (f.id == id) return f } catch (e) {} }
    return null
}
local function player() {
    try { local f = ::game.localFaction(); if (f != null) return f } catch (e) {}
    foreach (f in factions()) if (isPlayer(f)) return f
    return null
}
local function alive(f) { try { return f != null && ::dlvaGame.isAlive(f) && f.settlementCount > 0 } catch (e) { return false } }
local function counter(name) { try { local v = ::game.eventCounter(name); return v == null ? 0 : v } catch (e) { return 0 } }

local CACHE = { q = -2, regions = null, byName = null }
local function regions() {
    local q = quarter()
    if (CACHE.regions == null || CACHE.q != q) {
        CACHE.q = q; CACHE.regions = []; CACHE.byName = {}
        try {
            local n = ::stratMap.regionCount()
            for (local i = 0; i < n; i++) {
                local r = ::stratMap.region(i)
                if (r == null) continue
                CACHE.regions.append(r)
                try { CACHE.byName[r.name] <- r } catch (e) {}
            }
        } catch (e) { log("region scan failed: " + e) }
    }
    return CACHE.regions
}
local function region(nameOrId) {
    if (typeof nameOrId == "integer") { try { return ::stratMap.region(nameOrId) } catch (e) { return null } }
    regions()
    return nameOrId in CACHE.byName ? CACHE.byName[nameOrId] : null
}
local function settlementOf(r) { if (r == null) return null; try { return r.settlement } catch (e) { return null } }
local function townName(st) { try { return st.displayName } catch (e) {} try { return st.name } catch (e) {} return "?" }
local function ownerId(st) { try { return st.owner.id } catch (e) { return -1 } }
local function fname(f) { try { return f.displayName } catch (e) {} try { return f.name } catch (e) {} return "?" }

// Rome has no accept/decline event cards (raiseEvent's isChoice is Medieval II only). There a choice is shown as a
// notice, and the player answers it on the Decisions page of the panel, or in the console with ::dlva_card.
local ANSWER_HINT = "\n\nAnswer under Decisions in the panel (or in the console: sq ::dlva_card(true) / sq ::dlva_card(false))."
local function show(pic, title, body, choice, x, y, ids) {
    if (choice && !CARDS) body += ANSWER_HINT
    try { if (campaign().raiseEvent(pic, title, body, choice && CARDS, x, y, ids)) return true } catch (e) { log("raiseEvent failed: " + e) }
    if (!choice || !CARDS) try { ::game.showHistoricEvent(pic, title, body); return true } catch (e) { log("notice failed: " + e) }
    return false
}

// ---------------------------------------------------------------- public API
::dlvaInc <- {
    LAST_Q = LAST_Q,
    handlers = {},
    quarterFns = [],
    log = log,
    S = S,
    roll100 = roll100,
    quarter = quarter,
    label = label,
    tpy = tpy,
    qpt = qpt,
    covers = covers,
    isPlayer = isPlayer,
    factions = factions,
    factionById = factionById,
    player = player,
    alive = alive,
    regions = regions,
    region = region,
    settlementOf = settlementOf,
    townName = townName,
    ownerId = ownerId,
    fname = fname,
    show = show,
    // A module's own persistent table (no nulls, no functions).
    function store(name, defaults) {
        local r = root()
        if (!(name in r.ns)) r.ns[name] <- {}
        local t = r.ns[name]
        foreach (k, v in defaults) if (!(k in t)) t[k] <- v
        return t
    },
    function once(key) {
        local r = root()
        if (key in r.receipts) return false
        r.receipts[key] <- quarter()
        return true
    },
    function done(key) { return key in root().receipts },
    function nextId(prefix) { local r = root(); r.seq = r.seq + 1; return prefix + "-" + r.seq },
    function chronicle(text, regionId = -1) {
        local r = root()
        r.chronicle.insert(0, { q = quarter(), text = text, region = regionId })
        while (r.chronicle.len() > 300) r.chronicle.pop()
        log("chronicle " + label(quarter()) + ": " + text)
    },
    // Mechanic 5. parties: array of faction ids. regionId -1 when placeless.
    function news(title, text, parties, regionId = -1, pic = "POINTS") {
        ::dlvaInc.chronicle(text, regionId)
        local p = player()
        if (p == null) return
        local reach = false
        foreach (id in parties) if (id == p.id) reach = true
        local x = -1, y = -1
        if (regionId >= 0) {
            local r = region(regionId)
            try { x = r.settlementX; y = r.settlementY } catch (e) {}
        }
        // a neighbour's own news stays in the chronicle (it was most of the popups),
        // and no more than NEWS_PER_TURN notices show in one turn.
        if (!reach) return
        local rt = root(), q = quarter()
        if (rt.newsQ != q) { rt.newsQ = q; rt.newsN = 0 }
        if (rt.newsN >= NEWS_PER_TURN) return
        rt.newsN = rt.newsN + 1
        show(pic, title, text, false, x, y, [p.id])
    },
    // Mechanic 10. Returns the promise id.
    function promise(kind, debtor, creditor, dueQ, terms) {
        local id = ::dlvaInc.nextId("promise")
        root().promises[id] <- { kind = kind, debtor = debtor, creditor = creditor, madeQ = quarter(), dueQ = dueQ, terms = terms, state = "open" }
        ::dlvaInc.chronicle("Promise (" + kind + "): " + terms + " Due " + label(dueQ) + ".")
        return id
    },
    function settlePromise(id, kept) {
        local r = root()
        if (!(id in r.promises)) return
        local pr = r.promises[id]
        if (pr.state != "open" || !::dlvaInc.once("promise:" + id)) return
        pr.state = kept ? "kept" : "broken"
        local c = factionById(pr.creditor), d = factionById(pr.debtor)
        if (c != null && d != null && pr.creditor != pr.debtor) {
            try { local s = ::dlvaGame.regard(c, d); if (s != null) ::dlvaGame.setRegard(c, d, s + (kept ? 0.1 : -0.2)) } catch (e) {}
        }
        ::dlvaInc.chronicle("Promise " + (kept ? "kept" : "broken") + ": " + pr.terms)
    },
    function promisesOf(kind) {
        local out = []
        foreach (id, pr in root().promises) if (pr.kind == kind && pr.state == "open") out.append(id)
        return out
    },
    function promiseData(id) { local r = root(); return id in r.promises ? r.promises[id] : null },
    // Register a card type: { accept = function(data), decline = function(data), ai = function(data) -> bool }
    function handle(type, h) { ::dlvaInc.handlers[type] <- h },
    // Queue a card for a faction. data: a plain table (no nulls).
    function ask(type, fid, title, body, data) {
        local f = factionById(fid)
        if (f == null) return
        local h = type in ::dlvaInc.handlers ? ::dlvaInc.handlers[type] : null
        if (h == null) { log("no handler for " + type); return }
        if (!isPlayer(f)) {
            local yes = false
            try { yes = h.ai(data) } catch (e) { log(type + " ai failed: " + e) }
            try { if (yes) h.accept(data); else h.decline(data) } catch (e) { log(type + " ai outcome failed: " + e) }
            return
        }
        root().queue.append({ type = type, fid = fid, title = title, body = body, data = data, q = quarter() })
    },
    function onQuarter(fn) { ::dlvaInc.quarterFns.append(fn) }
}

// ---------------------------------------------------------------- card queue
local function resolveOpen(accepted) {
    local r = root(), o = r.open
    if (!("type" in o)) return
    r.open = {}
    local h = o.type in ::dlvaInc.handlers ? ::dlvaInc.handlers[o.type] : null
    if (h == null) return
    if (!::dlvaInc.once("card:" + o.id)) return
    try { if (accepted) h.accept(o.data); else h.decline(o.data) } catch (e) { log(o.type + " outcome failed: " + e) }
}
local function pumpCards(newQuarter) {
    local r = root(), q = quarter()
    if ("type" in r.open) {
        if (CARDS) {
            if (counter(CARD_PIC + "_accepted") > r.open.acc) { resolveOpen(true); return }
            if (counter(CARD_PIC + "_declined") > r.open.dec) { resolveOpen(false); return }
        }
        // or answered through ::dlva_card or, in Rome, the Decisions page; a card left open past its quarter is declined
        if (newQuarter && q > r.open.q) { log("card " + r.open.type + " unanswered, default decline"); resolveOpen(false) }
        if ("type" in r.open) return
    }
    if (r.queue.len() == 0 || r.lastCardQ == q) return
    // Drop cards that have waited four quarters: their default applies.
    while (r.queue.len() > 0 && q - r.queue[0].q > 4) {
        local c = r.queue.remove(0)
        local h = c.type in ::dlvaInc.handlers ? ::dlvaInc.handlers[c.type] : null
        if (h != null) try { h.decline(c.data) } catch (e) { log(c.type + " expiry failed: " + e) }
    }
    // no more than QUEUE_MAX cards wait; the oldest take their default.
    while (r.queue.len() > QUEUE_MAX) {
        local c = r.queue.remove(0)
        local h = c.type in ::dlvaInc.handlers ? ::dlvaInc.handlers[c.type] : null
        if (h != null) try { h.decline(c.data) } catch (e) { log(c.type + " overflow failed: " + e) }
    }
    if (r.queue.len() == 0) return
    local c = r.queue.remove(0)
    local f = factionById(c.fid)
    if (f == null || !isPlayer(f)) return
    r.open = { id = ::dlvaInc.nextId("card"), type = c.type, data = c.data, q = q, title = c.title, body = c.body,
        acc = CARDS ? counter(CARD_PIC + "_accepted") : 0, dec = CARDS ? counter(CARD_PIC + "_declined") : 0 }
    r.lastCardQ = q
    show(CARD_PIC, c.title, c.body, true, -1, -1, [c.fid])
    log("card raised: " + c.type + " (" + r.queue.len() + " waiting)")
}

local function quarterly() {
    local c = campaign()
    if (c == null) return
    try { if (!c.isOpen) return } catch (e) {}
    try { if (MOD != null && ::game.modName() != MOD) return } catch (e) {}
    local r = root(), q = quarter()
    if (q < 0 || q == r.lastQ) return
    r.lastQ = q
    CACHE.regions = null
    foreach (fn in ::dlvaInc.quarterFns) { try { fn(q) } catch (e) { log("module step failed: " + e) } }
    pumpCards(true)
}

// region handles die when the world is torn down; reloading a save of the same
// turn kept the dead ones (same quarter), so every region lookup read null until the next turn.
local function dropCache(...) { CACHE.q = -2; CACHE.regions = null; CACHE.byName = null }
::events.on("unloadCampaign", dropCache)
::events.on("campaignMapLoaded", dropCache)

local ticks = 0
::events.on("turnChanged", function(...) { try { quarterly() } catch (e) { log("turn failed: " + e) } })
::events.on("FactionTurnStart", function(e) { try { if (isPlayer(e.faction)) quarterly() } catch (x) { log("turn start failed: " + x) } })
::events.on("campaignTick", function(...) {
    if (++ticks % 30 != 0) return
    try { pumpCards(false) } catch (e) { log("card check failed: " + e) }
})

::dlva_inc_probe <- function() {
    local r = root()
    log("now " + label(quarter()) + " open card " + ("type" in r.open ? r.open.type : "none") + ", queued " + r.queue.len() + ", receipts " + r.receipts.len())
    foreach (id, pr in r.promises) log("  " + id + " " + pr.kind + " " + pr.state + " due " + label(pr.dueQ) + ": " + pr.terms)
    local n = 0
    foreach (e in r.chronicle) { if (++n > 25) break; log("  " + label(e.q) + " " + e.text) }
}
::dlva_inc_tick <- function() { root().lastQ = -1; quarterly() }

// The player's answer to the open card: sq ::dlva_card(true) accepts, sq ::dlva_card(false) declines.
::dlva_card <- function(yes) {
    local o = root().open
    if (!("type" in o)) { log("no card is open"); return false }
    log("card " + o.type + (yes ? " accepted" : " declined"))
    resolveOpen(yes == true)
    return true
}
local function drawDecisions(a) {
    local k = ::dlvaUI.kit, o = root().open, y = a.y
    if (!("type" in o)) {
        k.label("No decision waits for you. " + root().queue.len() + " more in the queue.", a.x, y, a.w, 28, 15, k.C.muted, -1)
        return
    }
    k.text(("title" in o) ? o.title : o.type, a.x, y, 20, k.C.gold, true)
    k.para(("body" in o) ? o.body : "", a.x, y + 36, a.w, a.h - 110, 14, k.C.body)
    local by = a.y + a.h - 50
    if (k.button("Accept", a.x, by, 140, 38, true, "Accept this offer", false, "card_yes")) k.pending.append(function() { ::dlva_card(true) })
    if (k.button("Decline", a.x + 156, by, 140, 38, true, "Decline this offer", false, "card_no")) k.pending.append(function() { ::dlva_card(false) })
}
if (!CARDS) try {
    ::dlvaUI.kit.register({ id = "decisions", parent = "ledger", page = "Decisions", name = "Decisions", title = "Decisions",
        subtitle = "Offers and requests waiting for your answer", order = 10, icon = "tab_ledger",
        tip = "Decisions: answer the offer that is waiting", draw = drawDecisions })
} catch (e) { log("panel kit unavailable: " + e) }

log("loaded")
