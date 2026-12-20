// ============================================================================
// union_offers.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Timed historical offers between two realms (after the Krewo compact, and the timed offers of the Kingdoms
// Teutonic campaign). Inside its window one realm may propose (player: a card; AI: a chance each quarter,
// and always in the last quarter). The other answers (player: a card; AI: aiAccept in 100). Accepted, the
// terms take effect: an alliance, standing, money, event counters, and if you wish a change of faith with
// part of the people following. Refused, a second offer may come retryYears later, until the final date.
// After a refusal the proposer may still be offered a plain alliance. Every outcome is locked once and saved.
//
// HOW TO USE IT
//   All the data is in OFFERS. The engine code below names no faction or faith. A row:
//     id, proposer, receiver (descr_sm_factions names)
//     open, last, close, final = [year, season]: proposals from open; AI proposes for sure at last; no first
//       offer after close; no second offer after final   (season 0 winter, 1 spring, 2 summer, 3 autumn)
//     retryYears, aiProposePct, aiAccept, aiFallback (0 = no alliance-only offer after a refusal)
//     needs = { proposerFaiths = [...], receiverFaiths = [...], notAtWar = true }   (all optional)
//     terms = { ally = true, standing = 0.3, toReceiver = florins, toProposer = florins,
//               faith = "catholic", convertFrom = "pagan", convertPct = 75,  counters = [["name", 1]] }
//     The faith in terms is taken by the receiver; if the receiver already has it the offer is moot.
//     text = { propose = [title, body], answer = [title, body], yes = [title, text], no = [title, text],
//              apart = [title, text], fallback = [title, body] }   (fallback only when aiFallback > 0)
//   The live example is from the stock 1080 campaign: Byzantium asks Venice for a fleet against the Normans
//   (the Golden Bull of 1082). A commented example shows a conversion union like Krewo, for a mod that has
//   Lithuania.
//
// NEEDS
//   ::dlvaInc (01_event_engine)
// ============================================================================

// ======================================================================== MODDER DATA
local OFFERS = [
    { id = "golden_bull", proposer = "byzantium", receiver = "venice",
      open = [1081, 1], last = [1082, 1], close = [1082, 3], final = [1085, 3],
      retryYears = 2, aiProposePct = 40, aiAccept = 80, aiFallback = 0,
      needs = { notAtWar = true },
      terms = { ally = true, standing = 0.3, toReceiver = 3000, toProposer = 0, counters = [["golden_bull_signed", 1]] },
      text = {
        propose = ["A fleet against the Normans", "The Normans of Apulia have crossed the Adriatic and laid siege to Dyrrachium. Venice has the only fleet that can stop them, and it will want trade privileges in return.\n\nAccept: send envoys to Venice (Venice will answer).\nDecline: fight on alone for now."],
        answer = ["The emperor asks for ships", "The emperor offers Venetian merchants free trade across the empire, a quarter of their own in Constantinople and a gift of gold, if Venice sends its fleet against the Normans.\n\nAccept: ally with the empire and take 3,000 florins.\nDecline: keep the fleet at home."],
        yes = ["The Golden Bull", "Venice and the empire are allied. Venetian galleys sail against the Normans, and Venetian merchants trade free of tolls from Dyrrachium to Constantinople."],
        no = ["Venice keeps its fleet home", "The doge declines the emperor's offer for now."],
        apart = ["No pact with Venice", "Venice and the empire go their own ways."] } },
    // A conversion union (needs a mod with lithuania and the pagan faith):
    // { id = "krewo", proposer = "poland", receiver = "lithuania",
    //   open = [1380, 2], last = [1387, 0], close = [1387, 2], final = [1400, 3],
    //   retryYears = 3, aiProposePct = 25, aiAccept = 67, aiFallback = 50,
    //   needs = { proposerFaiths = ["catholic"], receiverFaiths = ["pagan"], notAtWar = true },
    //   terms = { ally = true, standing = 0.3, faith = "catholic", convertFrom = "pagan", convertPct = 75, counters = [["lithuania_baptised", 1]] },
    //   text = { propose = ["A crown for the Grand Duke", "..."], answer = ["Poland offers its crown", "..."],
    //            yes = ["The Union of Krewo", "..."], no = ["Lithuania refuses baptism", "..."],
    //            apart = ["Lithuania keeps the old gods", "..."], fallback = ["An alliance without baptism", "..."] } },
]
// ==================================================================== END MODDER DATA

local function log(m) { try { println("[OFFERS] " + m) } catch (e) {} }
local function I() { return ::dlvaInc }
local function st() { return I().store("offers", { locks = {}, offers = {}, nextQ = {}, forced = {} }) }
local function campaign() { try { return ::Campaign.current() } catch (e) { return null } }
local function Q(p) { return p[0] * 4 + p[1] }
local WAITING = 999999
local function byName(n) { foreach (f in I().factions()) { try { if (f.name == n) return f } catch (e) {} } return null }
local function faith(f) { try { return ::game.religionName(f.religionId).tolower() } catch (e) { return "" } }
local function atWar(a, b) { try { return campaign().diplomacyWith(a.id, b.id).state == 600 } catch (e) { return false } }
local function rowOf(id) { foreach (o in OFFERS) if (o.id == id) return o; return null }
local function need(o, k) { return ("needs" in o) && (k in o.needs) ? o.needs[k] : null }
local function term(o, k) { return ("terms" in o) && (k in o.terms) ? o.terms[k] : null }
local function txt(o, k) { return ("text" in o) && (k in o.text) ? o.text[k] : [o.id, ""] }

local function lock(o, outcome, detail) {
    local S = st()
    if (o.id in S.locks) return false
    S.locks[o.id] <- { outcome = outcome, q = I().quarter(), detail = detail }
    log("lock " + o.id + " = " + outcome + " (" + detail + ")")
    return true
}
local function standUp(a, b, by) {
    foreach (pair in [[a, b], [b, a]]) {
        try { local s = pair[0].standingTowards(pair[1]); if (s != null) pair[0].setStandingTowards(pair[1], s + by > 1.0 ? 1.0 : s + by) } catch (e) {}
    }
}
local function ally(a, b) {
    try { return campaign().setStance(::Enum.DiplomaticRelation.alliance, a, b) } catch (e) { log("setStance failed: " + e) }
    return false
}
local function counter(name, v) {
    try { if (::game.setEventCounter(name, v) != false) return true } catch (e) {}
    try { return ::game.runScriptCommand("set_event_counter", name + " " + v) } catch (e) {}
    return false
}
local function pay(f, n) { if (f != null && n != null && n != 0) { try { f.money = f.money + n } catch (e) { log("money: " + e) } } }
local function convert(f, to, from, pct) {
    local done = false
    try { done = ::game.runScriptCommand("set_religion", f.name + " " + to) } catch (e) {}
    if (!done) { try { f.religionId = ::game.religionId(to); done = true } catch (e) { log("religion change failed: " + e) } }
    if (from == null || pct == null || pct <= 0) return done
    local a = -1, b = -1
    try { a = ::game.religionId(from); b = ::game.religionId(to) } catch (e) {}
    if (a < 0 || b < 0) return done
    for (local i = 0; i < f.settlementCount; i++) {
        try {
            local s = f.settlement(i), x = s.religion(a), y = s.religion(b)
            if (x != null && y != null) s.setReligion(b, y + x * pct / 100.0)
        } catch (e) {}
    }
    log(f.name + " faith " + (done ? "changed" : "NOT changed") + " to " + to)
    return done
}
local function parties(d) { return [d.rec, d.pro] }

local function refused(o, d, byReceiver) {
    local S = st()
    S.offers[o.id] <- (o.id in S.offers ? S.offers[o.id] : 0) + 1
    local q = I().quarter()
    if (S.offers[o.id] >= 2 || q + o.retryYears * 4 > Q(o.final)) {
        if (lock(o, "apart", byReceiver ? "refused twice" : "never offered twice")) I().news(txt(o, "apart")[0], txt(o, "apart")[1], parties(d))
        return
    }
    S.nextQ[o.id] <- q + o.retryYears * 4
    if (byReceiver) I().news(txt(o, "no")[0], txt(o, "no")[1], parties(d))
    else I().chronicle(I().fname(I().factionById(d.pro)) + " made no offer to " + I().fname(I().factionById(d.rec)) + ".")
}
local function handlers(o) {
    I().handle("offer_propose:" + o.id, {
        accept = function(d) {
            if (I().factionById(d.rec) == null) return
            I().ask("offer_answer:" + o.id, d.rec, txt(o, "answer")[0], txt(o, "answer")[1], d)
        },
        decline = function(d) { refused(o, d, false) },
        ai = function(d) { return true }
    })
    I().handle("offer_answer:" + o.id, {
        accept = function(d) {
            local rec = I().factionById(d.rec), pro = I().factionById(d.pro)
            if (rec == null || pro == null || !lock(o, "agreed", "the offer was accepted")) return
            if (term(o, "faith") != null) convert(rec, term(o, "faith"), term(o, "convertFrom"), term(o, "convertPct"))
            if (term(o, "ally") == true) ally(pro, rec)
            if (term(o, "standing") != null) standUp(pro, rec, term(o, "standing"))
            pay(rec, term(o, "toReceiver")); pay(pro, term(o, "toProposer"))
            if (term(o, "counters") != null) foreach (c in term(o, "counters")) counter(c[0], c[1])
            I().news(txt(o, "yes")[0], txt(o, "yes")[1], parties(d))
        },
        decline = function(d) {
            local rec = I().factionById(d.rec), pro = I().factionById(d.pro)
            refused(o, d, true)
            if (o.aiFallback > 0 && pro != null && rec != null && !atWar(pro, rec))
                I().ask("offer_fallback:" + o.id, d.pro, txt(o, "fallback")[0], txt(o, "fallback")[1], d)
        },
        ai = function(d) { return I().roll100() < o.aiAccept }
    })
    I().handle("offer_fallback:" + o.id, {
        accept = function(d) {
            local rec = I().factionById(d.rec), pro = I().factionById(d.pro)
            if (rec == null || pro == null) return
            ally(pro, rec)
            I().chronicle(I().fname(pro) + " and " + I().fname(rec) + " agree an alliance of arms only.")
        },
        decline = function(d) {},
        ai = function(d) { return I().roll100() < o.aiFallback }
    })
}
local function propose(o, rec, pro) {
    local S = st(), n = o.id in S.offers ? S.offers[o.id] : 0
    if (!I().once("offer:" + o.id + ":" + n + ":" + I().quarter())) return
    S.nextQ[o.id] <- WAITING
    I().ask("offer_propose:" + o.id, pro.id, txt(o, "propose")[0], txt(o, "propose")[1], { rec = rec.id, pro = pro.id })
    log(o.id + ": offer " + (n + 1) + " made")
}
local function stepOne(o, q) {
    local S = st()
    if (o.id in S.locks || q < Q(o.open)) return
    local rec = byName(o.receiver), pro = byName(o.proposer)
    local ready = rec != null && pro != null && I().alive(rec) && I().alive(pro)
    local n = o.id in S.offers ? S.offers[o.id] : 0, next = o.id in S.nextQ ? S.nextQ[o.id] : -1
    if (term(o, "faith") != null && rec != null && I().alive(rec) && faith(rec) == term(o, "faith")) { lock(o, "moot", "the receiver already has that faith"); return }
    local ok = ready
    if (ok && need(o, "proposerFaiths") != null && need(o, "proposerFaiths").indexof(faith(pro)) == null) ok = false
    if (ok && need(o, "receiverFaiths") != null && need(o, "receiverFaiths").indexof(faith(rec)) == null) ok = false
    if (ok && need(o, "notAtWar") == true && atWar(pro, rec)) ok = false
    if (!ok) {
        if (q > Q(o.close) && n == 0 && lock(o, "apart", "no offer could be made in the window")) I().chronicle(txt(o, "apart")[1])
        return
    }
    if (n == 0 && next < 0) {
        if (q > Q(o.close)) { lock(o, "apart", "no offer in the window"); return }
        local forced = o.id in S.forced
        if (forced || q >= Q(o.last) || I().roll100() < o.aiProposePct) { if (forced) S.forced.$rawdelete(o.id); propose(o, rec, pro) }
        return
    }
    if (next >= 0 && next != WAITING && q >= next) {
        if (q > Q(o.final)) { lock(o, "apart", "the second offer never came"); return }
        propose(o, rec, pro)
    }
}
local BOOT = { done = false }
local function boot() {
    if (BOOT.done || !("dlvaInc" in getroottable())) return
    BOOT.done = true
    foreach (o in OFFERS) handlers(o)
    I().onQuarter(function(q) { foreach (o in OFFERS) { try { stepOne(o, q) } catch (e) { log(o.id + ": " + e) } } })
    log("registered, " + OFFERS.len() + " offers")
}
boot()
::events.on("campaignTick", function(...) { if (!BOOT.done) try { boot() } catch (e) { log("boot failed: " + e) } })

// Console: sq ::dlva_offers_probe()     sq ::dlva_offer_force("golden_bull")
::dlva_offers_probe <- function() {
    local S = st()
    foreach (o in OFFERS) {
        foreach (n in [o.proposer, o.receiver]) if (byName(n) == null) log("NOT FOUND faction " + n)
        local l = o.id in S.locks ? S.locks[o.id].outcome + " at " + I().label(S.locks[o.id].q) : "open"
        log(o.id + ": " + l + ", offers " + (o.id in S.offers ? S.offers[o.id] : 0))
    }
    return "see system.log.txt"
}
::dlva_offer_force <- function(id) {
    if (rowOf(id) == null) return "no such offer"
    st().forced[id] <- 1
    return "the next quarter inside the window proposes"
}
log("loaded")
