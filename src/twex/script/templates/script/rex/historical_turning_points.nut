// ============================================================================
// historical_turning_points.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Historical windows for crusades (or jihads). A window opens on a date, watches the live map, and the
// first outcome it sees locks it: the crusade went where history sent it, it went somewhere else, or it
// never formed. If no crusade has been called by the window's call date, the Pope (or the caliph) may call
// one, choosing among targets the live map allows. A follow-up can stay tied to that one expedition: when
// the crusade that sailed for Egypt takes a port there, its ally asks the new holder for a harbour charter.
//
// HOW TO USE IT
//   All the data is in WINDOWS. The engine code below names no faction, region or date. A window:
//     id, kind = "crusade" | "jihad"
//     open = [year, season], call = [year, season], close = [year, season]   (season 0 winter .. 3 autumn)
//     outcomes = [ { id, targets = ["Region", ...], needs = { holdsRegion = "Region" } (optional),
//                    title, text, counters = [["name", value]] }, ... ]
//                  the running crusade's target region decides the outcome; needs.holdsRegion must be held
//     dissolved = { title, text, counters }          when the window closes with no outcome
//     summon = { chance = 18, lastChance = 35, duration = 8,
//                picks = [ { outcome = "id", weight = 55, notFaiths = ["catholic"] }, { none = true, weight = 10 } ] }
//                  each turn from `call`, a roll may call one; a pick's target is the first region of that
//                  outcome whose holder is not of notFaiths
//     followUps = [ { outcome = "id", regions = [...], heldByFaiths = ["catholic"], ally = "Region whose holder asks",
//                     title, text, counters, allyMoney, holderMoney } ]
//                  once per window: when the expedition of that outcome takes one of the regions, the ally asks the
//                  holder (a card for a player, the AI says yes); yes sets the counters and pays the sums
//   The example is the Fourth Crusade on the stock Medieval II map (stock region and faction names).
//
// NEEDS
//   ::dlvaRex (00_core.nut)
//   ::dlvaInc (01_event_engine); card types "turn_followup:<window>"
//
// REX SET
//   No crusade or jihad turning points (Rome has neither).
// ============================================================================

// ======================================================================== MODDER DATA
local WINDOWS = [
    { id = "fourth_crusade", kind = "crusade",
      open = [1198, 0], call = [1202, 1], close = [1204, 0],
      outcomes = [
          { id = "constantinople", targets = ["Constantinople_Province"], needs = { holdsRegion = "Venice_Province" },
            title = "The crusade turns on Constantinople",
            text = "Bound to Venice by debts for its fleet, the crusade sails for Constantinople instead of the Holy Land.",
            counters = [["fourth_crusade_constantinople", 1]] },
          { id = "egypt", targets = ["Alexandria_Province", "Cairo_Province"],
            title = "The crusade sails for Egypt",
            text = "The crusade keeps to its plan and sails for Egypt, the key to Jerusalem.",
            counters = [["fourth_crusade_egypt", 1]] },
      ],
      dissolved = { title = "No crusade", text = "The Pope's call finds no army willing to sail. The planned expedition dissolves.",
                    counters = [["fourth_crusade_dissolved", 1]] },
      summon = { chance = 18, lastChance = 35, duration = 8,
                 picks = [ { outcome = "constantinople", weight = 55, notFaiths = ["catholic"] },
                           { outcome = "egypt", weight = 35, notFaiths = ["catholic"] },
                           { none = true, weight = 10 } ] },
      followUps = [
          { outcome = "egypt", regions = ["Alexandria_Province"], heldByFaiths = ["catholic"], ally = "Venice_Province",
            title = "A harbour quarter",
            text = "The crusade holds {town}. {ally}, whose ships carried it, asks for a quarter, a warehouse and a share of the harbour dues.\n\nAccept: grant the charter ({ally} pays for its rights).\nDecline: refuse.",
            counters = [["fourth_crusade_harbour_charter", 1]], allyMoney = -2000, holderMoney = 2000 },
      ] },
]
// ==================================================================== END MODDER DATA

local P = "[HISTORY] "
local function log(m) { try { println(P + m) } catch (e) {} }
local function I() { return ::dlvaInc }
local function st() { return I().store("history", { locks = {}, expedition = {}, forced = {} }) }
local function campaign() { try { return ::Campaign.current() } catch (e) { return null } }
local function slot(w) { return null }     // Rome has no crusade or jihad: windows of those kinds never open
local function Q(p) { return p[0] * 4 + p[1] }
local function ownerOf(rn) { try { return I().settlementOf(I().region(rn)).owner } catch (e) { return null } }
local function faithName(f) { try { return ::game.cultureName(f.cultureId).tolower() } catch (e) { return "" } }
local function has(arr, v) { foreach (x in arr) if (x == v) return true; return false }
local function targetRegionName(c) { try { local t = c.target; return t == null ? "" : I().region(t.regionId).name } catch (e) { return "" } }
local function setCounters(list) {
    foreach (c in list) {
        try { ::game.setEventCounter(c[0], c[1]); continue } catch (e) {}
        try { ::game.runScriptCommand("set_event_counter", c[0] + " " + c[1]) } catch (e) { log("counter " + c[0] + " failed") }
    }
}
local function fill(text, reps) {
    foreach (k, v in reps) {
        local at = text.indexof(k)
        while (at != null) { text = text.slice(0, at) + v + text.slice(at + k.len()); at = text.indexof(k, at + v.len()) }
    }
    return text
}
local function outcomeOf(w, id) { foreach (o in w.outcomes) if (o.id == id) return o; return null }
local function lock(w, outcome, detail) {
    local S = st()
    if (w.id in S.locks) return false
    S.locks[w.id] <- { outcome = outcome, q = I().quarter(), detail = detail }
    log("lock " + w.id + " = " + outcome)
    return true
}
local function holdsOk(o) {
    if (!("needs" in o)) return true
    if ("holdsRegion" in o.needs && ownerOf(o.needs.holdsRegion) == null) return false
    return true
}
local function announce(title, text, regionId) {
    local p = I().player()
    I().news(title, text, p == null ? [] : [p.id], regionId)
}

// a card for each follow-up, registered once per window
local function handlers(w) {
    I().handle("turn_followup:" + w.id, {
        accept = function(d) {
            local fu = w.followUps[d.i], h = I().factionById(d.holder), a = I().factionById(d.ally)
            if ("counters" in fu) setCounters(fu.counters)
            if (a != null && "allyMoney" in fu) try { a.money = a.money + fu.allyMoney } catch (e) {}
            if (h != null && "holderMoney" in fu) try { h.money = h.money + fu.holderMoney } catch (e) {}
            I().news(fu.title, I().fname(h) + " grants " + I().fname(a) + " its request at " + d.place + ".", [d.holder, d.ally], d.region)
        },
        decline = function(d) { I().chronicle(I().fname(I().factionById(d.holder)) + " refused the request at " + d.place + ".", d.region) },
        ai = function(d) { return true }
    })
}

local function summon(w, q) {
    local c = slot(w)
    if (c == null || !("summon" in w)) return
    local S = st(), options = []
    foreach (pk in w.summon.picks) {
        if ("none" in pk) { options.append([null, pk.weight, null]); continue }
        local o = outcomeOf(w, pk.outcome)
        if (o == null || !holdsOk(o)) continue
        foreach (rn in o.targets) {
            local s = I().settlementOf(I().region(rn))
            if (s == null) continue
            if ("notFaiths" in pk && has(pk.notFaiths, faithName(s.owner))) continue
            options.append([o, pk.weight, s]); break
        }
    }
    local pick = null
    if (w.id in S.forced) { foreach (op in options) if ((op[0] == null && S.forced[w.id] == "none") || (op[0] != null && op[0].id == S.forced[w.id])) pick = op; S.forced.$rawdelete(w.id) }
    if (pick == null && options.len() > 0) {
        local total = 0
        foreach (op in options) total += op[1]
        local r = I().roll100() * total / 100, acc = 0
        foreach (op in options) { acc += op[1]; if (pick == null && r < acc) pick = op }
    }
    if (pick == null || pick[0] == null) {
        if (lock(w, "dissolved", "no " + w.kind + " was called")) {
            if ("dissolved" in w) { if ("counters" in w.dissolved) setCounters(w.dissolved.counters); announce(w.dissolved.title, w.dissolved.text, -1) }
        }
        return
    }
    try {
        if (c.start(pick[2], ("duration" in w.summon) ? w.summon.duration : 8, null)) log(w.id + ": called against " + I().townName(pick[2]))
        else log(w.id + ": start refused")
    } catch (e) { log(w.id + ": start failed: " + e) }
}

local function stepWindow(w, q) {
    local S = st(), c = slot(w)
    if (!(w.id in S.locks) && q >= Q(w.open)) {
        local tn = c == null ? "" : targetRegionName(c), hit = null
        foreach (o in w.outcomes) if (tn != "" && has(o.targets, tn) && holdsOk(o)) hit = o
        if (hit != null) {
            if (lock(w, hit.id, w.kind + " against " + tn)) {
                local start = 0
                try { start = c.startTurn } catch (e) {}
                S.expedition[w.id] <- { route = hit.id, start = start }
                if ("counters" in hit) setCounters(hit.counters)
                announce(hit.title, hit.text, -1)
            }
        } else if (q > Q(w.close)) {
            if (lock(w, "dissolved", "window closed")) {
                if ("dissolved" in w && "counters" in w.dissolved) setCounters(w.dissolved.counters)
                I().chronicle("The window " + w.id + " has passed.")
            }
        } else if (tn == "" && q >= Q(w.call) && I().once(w.id + "_call:" + q)) {
            local chance = q >= Q(w.close) - 1 ? w.summon.lastChance : w.summon.chance
            if ((w.id in S.forced) || I().roll100() < chance) summon(w, q)
        }
    }
    // follow-ups tied to this window's expedition
    if (!(w.id in S.expedition) || !("followUps" in w)) return
    local ex = S.expedition[w.id]
    if (!("route" in ex)) return
    foreach (i, fu in w.followUps) {
        if (fu.outcome != ex.route || I().done(w.id + "_followup:" + i)) continue
        foreach (rn in fu.regions) {
            local s = I().settlementOf(I().region(rn))
            if (s == null || !has(fu.heldByFaiths, faithName(s.owner))) continue
            local ally = ownerOf(fu.ally)
            if (ally == null || ally.id == s.owner.id) continue
            if (!I().once(w.id + "_followup:" + i)) break
            local reps = { ["{town}"] = I().townName(s), ["{ally}"] = I().fname(ally) }
            I().ask("turn_followup:" + w.id, s.owner.id, fu.title, fill(fu.text, reps),
                { i = i, holder = s.owner.id, ally = ally.id, region = s.regionId, place = I().townName(s) })
            break
        }
    }
    // the expedition ends when the crusade does
    local ended = false
    try { ended = c != null && c.target == null } catch (e) {}
    if (ended && I().once(w.id + "_expedition_end")) {
        S.expedition[w.id] <- { ended = true }
        I().chronicle("The " + w.kind + " of " + w.id + " has ended.")
    }
}

local BOOT = { done = false }
local function boot() {
    if (BOOT.done || !("dlvaInc" in getroottable())) return
    BOOT.done = true
    foreach (w in WINDOWS) if ("followUps" in w) handlers(w)
    I().onQuarter(function(q) { foreach (w in WINDOWS) try { stepWindow(w, q) } catch (e) { log(w.id + ": " + e) } })
    log("registered, " + WINDOWS.len() + " windows")
}
boot()
::events.on("campaignTick", function(...) { if (!BOOT.done) try { boot() } catch (e) { log("boot failed: " + e) } })

// Console: sq ::dlva_history_probe()                         locks, the running target and expeditions
//          sq ::dlva_history_force("fourth_crusade", "egypt")  the next call in that window picks this outcome
::dlva_history_probe <- function() {
    foreach (k, v in st().locks) log("lock " + k + " = " + v.outcome + " at " + I().label(v.q) + " (" + v.detail + ")")
    foreach (w in WINDOWS) {
        local c = slot(w)
        log(w.id + ": " + w.kind + " target " + (c == null ? "-" : targetRegionName(c)) + ", expedition " + ((w.id in st().expedition && "route" in st().expedition[w.id]) ? st().expedition[w.id].route : "none"))
        foreach (o in w.outcomes) foreach (rn in o.targets) if (I().region(rn) == null) log("  NOT FOUND region " + rn)
    }
    return "see system.log.txt"
}
::dlva_history_force <- function(id, outcome) { st().forced[id] <- outcome; return "next call in " + id + " will choose " + outcome }
log("loaded")
