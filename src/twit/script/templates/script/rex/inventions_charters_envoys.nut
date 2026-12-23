// ============================================================================
// inventions_charters_envoys.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Adoption of known civil techniques town by town, ransom chronicle, overseas venture charters,
// refugees, foreign delegations.
//
// SETTINGS
//   Thresholds, costs. Reads technology_spread state, exposes ::dlvaAdopted. "Is this region overseas?" asks
//   ::dlvaIsAmericas (technology_spread), never a map coordinate, so a redrawn map cannot break it.
//
// NEEDS
//   ::dlvaRex (00_core.nut)
//   ::dlvaAdopted, ::dlvaInc, ::persistent.dlvaTech
//
// Ventures, on top of 01_event_engine.
//   - Adoption: a faction that KNOWS a civil technique (technology_spread) still has
//      to adopt it town by town, where a large enough town can support it.
//        vertical windmills  farming level +1 in that region
//        movable type press  faster conversion to the ruler's faith there
//        stern-post rudder   that port's escort cost is halved (trade_war reads it)
//      Player: one card per technique per year for the largest unadopted town
//      (6,000+ people, 500 florins). AI: towns of 12,000+ adopt on their own.
//   - Custody and ransom: ransoms and releases done on the engine's own
//      screens are written to the chronicle, by whatever the event reports.
//   - Overseas charters: the first town an Old World power holds in the
//      Americas asks for a venture charter (low taxes for two years, or crown
//      rule with unrest). When two Old World powers of one faith both hold
//      towns there, they may agree a demarcation line (relations up).
//   - Hosting: when a town falls, refugees ask the player's neighbouring town
//      for refuge: accept (people +2%, a season of unrest, the refugees'
//      lord is grateful) or turn them away.
//   - Delegations: every three years a distant, friendly power may send an
//      envoy. It arrives two seasons later unless war has closed the way; on
//      arrival the player receives it (relations up, trade rights if none) or
//      sends it home.
// Console: sq ::dlva_ventures_probe()   Log: "[VENTURE]".
//
// REX SET
//   The printing press converts no one (Rome has no faiths); envoys compare faiths (belief,
//   else culture).
// ============================================================================

local P = "[VENTURE] "
local function log(m) { try { println(P + m) } catch (e) {} }
local ADOPT_COST = 500, ADOPT_MIN = 6000, AI_ADOPT_MIN = 12000
// The New World is decided by the region itself, never by a map coordinate.
local function inAmericas(r) { try { return ::dlvaIsAmericas(r.name) } catch (e) { return false } }
local NEW_WORLD = { mesoamerican = true, nativeindian = true }
local TECHS = [
    { id = "tech_vertical_windmills", label = "vertical windmills" },
    { id = "tech_movable_type_press", label = "the printing press" },
    { id = "tech_stern_post_rudder", label = "the stern-post rudder" }
]
local function I() { return ::dlvaInc }
local function st() { return I().store("ventures", { adopted = {}, farm = {}, owners = {}, venture = {}, line = {}, envoy = {}, lastEnvoy = -100 }) }
local function campaign() { try { return ::Campaign.current() } catch (e) { return null } }
local function dip(a, b) { try { return campaign().diplomacyWith(a, b) } catch (e) { return null } }
local function atWar(a, b) { local d = dip(a, b); try { return d != null && d.state == 600 } catch (e) { return false } }
local function knows(f, tid) {
    try { local h = ::persistent.dlvaTech.has; return f.name in h && tid in h[f.name] } catch (e) { return false }
}
local function cultureName(f) { try { return ::game.cultureName(f.cultureId) } catch (e) { return "" } }
local function isRebel(f) { try { return f.name == "slave" } catch (e) { return true } }
local function nudge(a, b, by) { try { local s = ::dlvaRex.regard(a, b); if (s != null) ::dlvaRex.setRegard(a, b, s + by) } catch (e) {} }

// Read by convoys_mercenaries_border_quarrels: has this region adopted a technique?
::dlvaAdopted <- function(regionId, tid) {
    try { local k = regionId.tostring(); return k in st().adopted && tid in st().adopted[k] } catch (e) { return false }
}

local function applyAdoption(s, r, tid) {
    local k = r.id.tostring(), A = st().adopted
    if (!(k in A)) A[k] <- {}
    if (tid in A[k]) return
    A[k][tid] <- I().quarter()
    if (tid == "tech_vertical_windmills") {
        local fl = 0
        try { fl = r.farmingLevel; r.farmingLevel = fl + 1 } catch (e) {}
        st().farm[k] <- fl + 1
    }
}

local function handlers() {
    I().handle("ven_adopt", {
        accept = function(d) {
            local r = I().region(d.region), s = I().settlementOf(r), f = I().factionById(d.fid)
            if (s == null || f == null || I().ownerId(s) != d.fid) return
            try { f.money = f.money - ADOPT_COST } catch (e) {}
            applyAdoption(s, r, d.tech)
            I().chronicle(I().townName(s) + " adopts " + d.label + ".", d.region)
        },
        decline = function(d) {},
        ai = function(d) { return true }
    })
    I().handle("ven_charter", {
        accept = function(d) {
            local s = I().settlementOf(I().region(d.region))
            if (s == null || I().ownerId(s) != d.fid || !inAmericas(I().region(d.region))) return
            try { s.taxLevel = 0 } catch (e) {}
            st().venture[d.fid.tostring()] <- { region = d.region, kind = "charter", until = I().quarter() + 8 }
            I().promise("venture_charter", d.fid, d.fid, I().quarter() + 8, "The venture at " + I().townName(s) + " pays low dues for two years under its charter.")
            I().chronicle(I().fname(I().factionById(d.fid)) + " charters a venture at " + I().townName(s) + ".", d.region)
        },
        decline = function(d) {
            local s = I().settlementOf(I().region(d.region))
            if (!inAmericas(I().region(d.region))) return
            if (s != null) try { ::dlvaRex.addUnrest(s, 1) } catch (e) {}
            st().venture[d.fid.tostring()] <- { region = d.region, kind = "crown", until = -1 }
            I().chronicle(I().fname(I().factionById(d.fid)) + " keeps " + I().townName(s) + " under direct crown rule.", d.region)
        },
        ai = function(d) { return true }
    })
    I().handle("ven_line", {
        accept = function(d) {
            local a = I().factionById(d.a), b = I().factionById(d.b)
            nudge(a, b, 0.2); nudge(b, a, 0.2)
            st().line[d.key] <- I().quarter()
            I().news("A line across the ocean", I().fname(a) + " and " + I().fname(b) + " agree a line dividing their claims in the New World. Other powers are not bound by it.", [d.a, d.b])
        },
        decline = function(d) { st().line[d.key] <- -1; I().chronicle(I().fname(I().factionById(d.a)) + " refused to divide the New World with " + I().fname(I().factionById(d.b)) + ".") },
        ai = function(d) { return I().roll100() < 60 }
    })
    I().handle("ven_refuge", {
        accept = function(d) {
            local s = I().settlementOf(I().region(d.host)), from = I().factionById(d.from), me = I().factionById(d.fid)
            if (s == null || I().ownerId(s) != d.fid) return
            try { s.population = s.population + s.population * 2 / 100; ::dlvaRex.addUnrest(s, 1) } catch (e) {}
            if (from != null && me != null) nudge(from, me, 0.15)
            I().chronicle(I().townName(s) + " takes in refugees from " + d.place + ".", d.host)
        },
        decline = function(d) { I().chronicle("Refugees from " + d.place + " were turned away.", d.host) },
        ai = function(d) { return false }
    })
    I().handle("ven_envoy", {
        accept = function(d) {
            local a = I().factionById(d.from), p = I().factionById(d.fid)
            nudge(a, p, 0.15); nudge(p, a, 0.15)
            local dd = dip(d.fid, d.from), trade = true
            try { trade = dd.hasTradeRights } catch (e) {}
            if (!trade) try { campaign().setStance(::Enum.DiplomaticRelation.trade, p, a) } catch (e) { log("trade stance failed: " + e) }
            I().chronicle("The envoys of " + I().fname(a) + " were received at the court of " + I().fname(p) + (trade ? "." : "; trade rights agreed."))
        },
        decline = function(d) {
            local a = I().factionById(d.from), p = I().factionById(d.fid)
            nudge(a, p, -0.05)
            I().chronicle("The envoys of " + I().fname(a) + " were sent home.")
        },
        ai = function(d) { return true }
    })
}

local function step(q) {
    local S = st(), p = I().player()
    // 13: keep windmill farming levels in place (writes may not be saved)
    foreach (k, lvl in S.farm) { local r = I().region(k.tointeger()); try { if (r.farmingLevel < lvl) r.farmingLevel = lvl } catch (e) {} }
    foreach (f in I().factions()) {
        if (!I().alive(f) || isRebel(f)) continue
        foreach (t in TECHS) {
            if (!knows(f, t.id)) continue
            local best = null, bestPop = -1
            for (local i = 0; i < f.settlementCount; i++) {
                local s = f.settlement(i), pop = 0, rk = ""
                try { pop = s.population; rk = s.regionId.tostring() } catch (e) {}
                if (rk in S.adopted && t.id in S.adopted[rk]) continue
                if (t.id == "tech_stern_post_rudder") { local port = null; try { port = s.buildingOfChain("port") } catch (e) {} if (port == null) continue }
                if (pop > bestPop) { best = s; bestPop = pop }
            }
            if (best == null) continue
            if (I().isPlayer(f)) {
                if (bestPop >= ADOPT_MIN && I().once("adopt:" + f.id + ":" + t.id + ":" + (q / 4)))
                    I().ask("ven_adopt", f.id, "Adopt " + t.label + " at " + I().townName(best) + "?",
                        "Your realm knows " + t.label + ", but " + I().townName(best) + " has not taken it up.\n\nAccept: fund its adoption for " + ADOPT_COST + " florins.\nDecline: not this year.",
                        { fid = f.id, region = best.regionId, tech = t.id, label = t.label })
            } else if (bestPop >= AI_ADOPT_MIN && I().roll100() < 10) {
                applyAdoption(best, I().region(best.regionId), t.id)
                I().chronicle(I().townName(best) + " adopts " + t.label + ".", best.regionId)
            }
        }
    }
    // 29 + 30: ownership changes
    local holders = {}
    // forget any venture an older save chartered in the home continent
    local stale = []
    foreach (fk, v in S.venture) { local vr = I().region(v.region); if (vr == null || !inAmericas(vr)) stale.append(fk) }
    foreach (fk in stale) S.venture.$rawdelete(fk)
    foreach (r in I().regions()) {
        local s = I().settlementOf(r)
        if (s == null) continue
        local k = r.id.tostring(), own = I().ownerId(s), f = null
        try { f = s.owner } catch (e) {}
        local oldWorld = f != null && !isRebel(f) && !(cultureName(f) in NEW_WORLD)
        if (oldWorld && inAmericas(r)) {
            local fk = own.tostring()
            if (!(fk in holders)) holders[fk] <- f
            // a first holding is one taken during the campaign, not land held since the start
            if (!(fk in S.venture) && k in S.owners && S.owners[k] != own && I().once("venture2:" + fk))
                I().ask("ven_charter", own, "A charter for " + I().townName(s),
                    "Your first holding across the ocean needs a government. The merchants who carried the venture ask for a charter.\n\nAccept: charter the venture (low taxes for two years).\nDecline: keep it under the crown (unrest).",
                    { fid = own, region = r.id })
        }
        if (k in S.owners && S.owners[k] != own && own >= 0 && S.owners[k] >= 0 && p != null && I().once("refuge:" + k + ":" + q)) {
            // 30: a player town on this region's border may host refugees
            local host = null
            try {
                for (local i = 0; i < r.neighbourCount && host == null; i++) {
                    local nr = r.neighbour(i).region, ns = I().settlementOf(nr)
                    if (ns != null && I().ownerId(ns) == p.id && own != p.id) host = ns
                }
            } catch (e) {}
            if (host != null) I().ask("ven_refuge", p.id, "Refugees at " + I().townName(host),
                "Families flee " + I().townName(s) + " after its fall and ask " + I().townName(host) + " for refuge.\n\nAccept: take them in (more people, a season of unrest; their old lord is grateful).\nDecline: turn them away.",
                { fid = p.id, host = host.regionId, from = S.owners[k], place = I().townName(s) })
        }
        S.owners[k] <- own
    }
    // 29: demarcation between two Old World holders of one faith
    local list = []
    foreach (fk, f in holders) list.append(f)
    for (local i = 0; i < list.len(); i++) for (local j = i + 1; j < list.len(); j++) {
        local a = list[i], b = list[j], same = false
        try { same = ::dlvaRex.sameFaith(a, b) } catch (e) {}
        local key = a.id < b.id ? "" + a.id + "_" + b.id : "" + b.id + "_" + a.id
        if (!same || key in S.line || atWar(a.id, b.id) || !I().once("line:" + key)) continue
        local asker = I().isPlayer(b) ? b : a, other = asker == a ? b : a
        I().ask("ven_line", asker.id, "Divide the New World?",
            I().fname(other) + " proposes a line across the ocean: lands west of it for one crown, east for the other.\n\nAccept: agree the line (relations improve).\nDecline: refuse.",
            { a = asker.id, b = other.id, key = key })
    }
    // 31: delegations to the player
    if (p == null || !I().alive(p)) return
    foreach (k, e in S.envoy) {
        if (e.stage != "travel" || q < e.arrive) continue
        local from = I().factionById(e.from)
        if (from == null || !I().alive(from) || atWar(e.from, p.id)) { e.stage = "closed"; I().chronicle("An envoy from " + I().fname(from) + " never arrived."); continue }
        if (e.blocked) { e.stage = "closed"; I().news("An envoy turns back", "The envoys of " + I().fname(from) + " turned back: war closed their road.", [p.id]); continue }
        e.stage = "arrived"
        I().ask("ven_envoy", p.id, "Envoys from " + I().fname(from),
            "A delegation from " + I().fname(from) + " has reached your court under safe conduct.\n\nAccept: receive them (relations improve; trade rights if you have none).\nDecline: send them home.",
            { fid = p.id, from = e.from })
    }
    foreach (k, e in S.envoy) if (e.stage == "travel") {
        // The way closes if the envoy's realm goes to war with anyone the player borders.
        foreach (f in I().factions()) { local nb = false; try { nb = p.isNeighbourFaction(f) } catch (x) {} if (nb && atWar(e.from, f.id)) e.blocked = true }
    }
    if (q - S.lastEnvoy >= 12 && I().roll100() < 25) {
        local picks = []
        foreach (f in I().factions()) {
            if (!I().alive(f) || isRebel(f) || f.id == p.id || atWar(f.id, p.id)) continue
            local nb = true, sd = 0.0
            try { nb = p.isNeighbourFaction(f); sd = ::dlvaRex.regard(f, p) } catch (e) {}
            if (!nb && sd != null && sd > 0.2) picks.append(f)
        }
        if (picks.len() > 0) {
            local f = picks[I().roll100() % picks.len()]
            S.lastEnvoy = q
            S.envoy[I().nextId("envoy")] <- { from = f.id, stage = "travel", arrive = q + 2, blocked = false }
            I().news("An envoy sets out", "A delegation from " + I().fname(f) + " is on its way to your court.", [p.id])
        }
    }
}

local BOOT = { done = false }
local function boot() {
    if (BOOT.done || !("dlvaInc" in getroottable())) return
    BOOT.done = true
    handlers()
    I().onQuarter(step)
    log("registered")
}
boot()
::events.on("campaignTick", function(...) { if (!BOOT.done) try { boot() } catch (e) { log("boot failed: " + e) } })

// 22: ransoms recorded from the engine's own screens
local function ransomNote(kind, e) {
    try {
        if (!("dlvaInc" in getroottable())) return
        local who = "", what = ""
        try { who = I().fname(e.faction) } catch (x) {}
        try { what = e.character.record.fullName } catch (x) {}
        I().chronicle(kind + (who != "" ? " (" + who + ")" : "") + (what != "" ? ": " + what : "") + ".")
    } catch (x) { log("ransom note failed: " + x) }
}
foreach (ev in [["GeneralPrisonersRansomedCaptor", "Prisoners ransomed to their lord"], ["GeneralPrisonersRansomedCaptive", "A general's men were ransomed"],
        ["CapturedCharacterRansomed", "A captive was ransomed"], ["FactionLeaderPrisonersRansomedCaptor", "A ruler ransomed prisoners"],
        ["FactionLeaderPrisonersRansomedCaptive", "A ruler's men were ransomed"]]) {
    local kind = ev[1]
    try { ::events.on(ev[0], function(e) { ransomNote(kind, e) }) } catch (x) { log("no event " + ev[0]) }
}

::dlva_ventures_probe <- function() {
    local S = st()
    foreach (k, v in S.adopted) foreach (t, q in v) log("adopted region " + k + " " + t + " at " + I().label(q))
    foreach (k, v in S.venture) log("venture faction " + k + " " + v.kind)
    foreach (k, v in S.envoy) log("envoy " + k + " from " + v.from + " stage " + v.stage)
}
log("loaded")
