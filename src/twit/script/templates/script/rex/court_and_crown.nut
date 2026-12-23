// ============================================================================
// court_and_crown.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Court mechanics on the incidents core: regency for under-age rulers, commander allegiance demands,
// estates charter when taxes are high and order falls, local worship rights, a foreign patron subsidy
// for a losing player.
//
// SETTINGS
//   REGENT_AGE, costs, thresholds, which mechanics run. Needs 01_event_engine.
//
// NEEDS
//   ::dlvaRex (00_core.nut)
//   ::dlvaInc
//
// Crown, on top of 01_event_engine.
//   - Regency: a ruler under 16 rules through a guardian (the eldest adult
//      male of the house with the best command). The regency ends at 16, or
//      when the guardian dies. Recorded and announced; no forced transfer.
//   - Commander allegiance: a general with command 5+ and loyalty 3 or less
//      asks for his promised reward. Pay (loyalty +2) or refuse (loyalty -1).
//   - Estates: a realm taxing hard (half its towns high or worse) while
//      order falls meets a demand for a charter. Granting it caps taxes at
//      normal for two years (a promise, checked when due).
//   - Religious policy: a town where the ruler's faith is under half the
//      people asks for local worship rights. Grant (calmer, slower
//      conversion) or enforce (faster conversion, unrest).
//   - Patron: a player at war who has lost more battles than won is offered
//      a subsidy by a friendly neighbour of the same faith, on condition the
//      war goes on for two years (a promise).
// Console: sq ::dlva_crown_probe()   Log: "[CROWN]".
//
// REX SET
//   Local worship cards need beliefs (descr_beliefs.txt) and change only unrest, as Rome has no
//   conversion rate. Commanders are found by full name, as Rome's records
//   carry no labels. A patron must share the player's faith
//   (belief, else culture); unrest
//   and regard go through ::dlvaRex.
// ============================================================================

local P = "[CROWN] "
local function log(m) { try { println(P + m) } catch (e) {} }
local REGENT_AGE = 16
local REWARD_COST = 500
local PATRON_GIFT = 1500
local function I() { return ::dlvaInc }
local function st() { return I().store("crown", { regency = {}, commanders = {}, estates = {}, worship = {}, patrons = {} }) }
local function campaign() { try { return ::Campaign.current() } catch (e) { return null } }
local function dip(a, b) { try { return campaign().diplomacyWith(a, b) } catch (e) { return null } }
local function atWar(a, b) { local d = dip(a, b); try { return d != null && d.state == 600 } catch (e) { return false } }
local function leaderRecord(f) { try { local c = f.leader; return c == null ? null : c.record } catch (e) {} try { return f.leader } catch (e) {} return null }
// recName() is the internal name: it stays the same, so it is the key kept in saves. shownName() is for messages.
local function recName(r) { try { return r.fullName } catch (e) { return "?" } }
local function shownName(r) {
    try {
        local a = r.displayFirstName, b = r.displayLastName
        if (a != null && a != "") return a + (b == null || b == "" ? "" : " " + b)
    } catch (e) {}
    return recName(r).replace("_", " ")
}
// Rome's character records carry no script labels: find the commander again by his full name
local function recordByName(f, name) {
    try { for (local i = 0; i < f.characterRecordCount; i++) { local r = f.characterRecord(i); if (r != null && r.fullName == name) return r } } catch (e) {}
    return null
}

// ---------------------------------------------------------------- handlers
local function handlers() {
    I().handle("crown_reward", {
        accept = function(d) {
            local f = I().factionById(d.fid)
            try { f.money = f.money - REWARD_COST } catch (e) {}
            local r = null
            r = recordByName(f, d.name)
            if (r != null) try { r.loyalty = r.loyalty + 2 } catch (e) {}
            I().chronicle(I().fname(f) + " paid " + d.name + " his reward.")
        },
        decline = function(d) {
            local f = I().factionById(d.fid), r = null
            r = recordByName(f, d.name)
            if (r != null) try { if (r.loyalty > 0) r.loyalty = r.loyalty - 1 } catch (e) {}
            I().chronicle(I().fname(f) + " refused " + d.name + " his reward; he will remember it.")
        },
        ai = function(d) { local f = I().factionById(d.fid); try { return f.money > REWARD_COST * 4 } catch (e) { return false } }
    })
    I().handle("crown_charter", {
        accept = function(d) {
            local f = I().factionById(d.fid)
            for (local i = 0; i < f.settlementCount; i++) { local s = f.settlement(i); try { if (s.taxLevel > 1) s.taxLevel = 1; if (::dlvaRex.unrestOf(s) > 0) ::dlvaRex.addUnrest(s, -1) } catch (e) {} }
            local pid = I().promise("estate_charter", d.fid, d.fid, I().quarter() + 8, I().fname(f) + " grants its estates a charter: no tax above normal for two years.")
            st().estates[d.fid.tostring()] <- { promise = pid, until = I().quarter() + 8, q = I().quarter() }
        },
        decline = function(d) {
            local f = I().factionById(d.fid), towns = []
            for (local i = 0; i < f.settlementCount; i++) towns.append(f.settlement(i))
            towns.sort(function(a, b) { local x = 0, y = 0; try { x = a.population; y = b.population } catch (e) {} return y <=> x })
            for (local i = 0; i < towns.len() && i < 3; i++) try { ::dlvaRex.addUnrest(towns[i], 2) } catch (e) {}
            st().estates[d.fid.tostring()] <- { promise = "", until = I().quarter() + 8, q = I().quarter() }
            I().chronicle(I().fname(f) + " rejected the estates' demands. Its largest towns are in uproar.")
        },
        ai = function(d) { return I().roll100() < 50 }
    })
    I().handle("crown_worship", {
        accept = function(d) {
            local s = I().settlementOf(I().region(d.region))
            if (s == null || I().ownerId(s) != d.fid) return
            try { if (::dlvaRex.unrestOf(s) > 0) ::dlvaRex.addUnrest(s, -1) } catch (e) {}
            st().worship[d.region.tostring()] <- { policy = "rights", q = I().quarter(), fid = d.fid }
            I().chronicle("Local worship rights were granted at " + I().townName(s) + ".", d.region)
        },
        decline = function(d) {
            local s = I().settlementOf(I().region(d.region))
            if (s == null || I().ownerId(s) != d.fid) return
            try { ::dlvaRex.addUnrest(s, 1) } catch (e) {}
            st().worship[d.region.tostring()] <- { policy = "enforced", q = I().quarter(), fid = d.fid }
            I().chronicle("The ruler's faith is enforced at " + I().townName(s) + ".", d.region)
        },
        ai = function(d) { return I().roll100() < 65 }
    })
    I().handle("crown_patron", {
        accept = function(d) {
            local f = I().factionById(d.fid), pt = I().factionById(d.patron)
            try { f.money = f.money + PATRON_GIFT } catch (e) {}
            try { pt.money = pt.money - PATRON_GIFT } catch (e) {}
            local pid = I().promise("patron_war", d.fid, d.patron, I().quarter() + 8, I().fname(pt) + " pays " + PATRON_GIFT + " florins; " + I().fname(f) + " keeps fighting " + I().fname(I().factionById(d.enemy)) + " for two years.")
            st().patrons[pid] <- { fid = d.fid, enemy = d.enemy }
        },
        decline = function(d) { I().chronicle(I().fname(I().factionById(d.fid)) + " declined a patron's subsidy.") },
        ai = function(d) { return true }
    })
}

// ---------------------------------------------------------------- quarterly
local function step(q) {
    local S = st(), p = I().player()
    foreach (f in I().factions()) {
        if (!I().alive(f)) continue
        local fk = f.id.tostring(), fnm = ""
        try { fnm = f.name } catch (e) {}
        if (fnm == "slave") continue
        // 7: regency
        local lr = leaderRecord(f)
        if (lr != null) {
            local age = 99
            try { age = lr.age } catch (e) {}
            local rg = fk in S.regency ? S.regency[fk] : null
            if (age < REGENT_AGE && rg == null) {
                local best = null, bestCmd = -1
                for (local i = 0; i < f.characterCount; i++) {
                    local c = f.character(i), r = null
                    try { r = c.record } catch (e) {}
                    if (r == null || r == lr) continue
                    try { if (r.isMale && !r.isChild && r.age >= REGENT_AGE && r.command > bestCmd) { best = r; bestCmd = r.command } } catch (e) {}
                }
                local gname = best == null ? "the council" : recName(best)
                S.regency[fk] <- { ruler = recName(lr), guardian = gname, q = q }
                I().news("A regency", I().fname(f) + " is ruled for the young " + shownName(lr) + " by " + gname.replace("_", " ") + " until he comes of age.", [f.id])
            } else if (rg != null) {
                local over = age >= REGENT_AGE || recName(lr) != rg.ruler
                if (!over && rg.guardian != "the council") {
                    local alive = false
                    for (local i = 0; i < f.characterCount; i++) { try { if (recName(f.character(i).record) == rg.guardian) alive = true } catch (e) {} }
                    if (!alive) { I().news("The regent is gone", rg.guardian.replace("_", " ") + " no longer guards the young ruler of " + I().fname(f) + "; the council governs.", [f.id]); rg.guardian = "the council" }
                }
                if (over) { I().news("The regency ends", shownName(lr) + " now rules " + I().fname(f) + " in his own name.", [f.id]); S.regency.$rawdelete(fk) }
            }
        }
        // 8: commanders (player only, one per quarter, each general once per two years)
        if (I().isPlayer(f)) {
            for (local i = 0; i < f.characterCount; i++) {
                local c = f.character(i), r = null
                try { r = c.record } catch (e) {}
                if (r == null || r == lr) continue
                local cmd = 0, loy = 10, hasArmy = false
                try { cmd = r.command; loy = r.loyalty; hasArmy = c.army != null } catch (e) {}
                if (!hasArmy || cmd < 5 || loy > 3) continue
                local nm = recName(r)
                if (nm in S.commanders && q - S.commanders[nm] < 8) continue
                S.commanders[nm] <- q
                I().ask("crown_reward", f.id, "A commander asks for his reward",
                    shownName(r) + " has led your armies well and says the reward he was promised is overdue.\n\nAccept: pay " + REWARD_COST + " florins (loyalty +2).\nDecline: refuse (loyalty -1).",
                    { fid = f.id, name = nm })
                break
            }
        }
        // 9: estates
        if (!(fk in S.estates) || q >= S.estates[fk].until) {
            if (fk in S.estates && S.estates[fk].promise != "") {
                local hard = 0
                for (local i = 0; i < f.settlementCount; i++) try { if (f.settlement(i).taxLevel > 1) hard++ } catch (e) {}
                I().settlePromise(S.estates[fk].promise, hard == 0)
                S.estates.$rawdelete(fk)
            } else if (fk in S.estates) S.estates.$rawdelete(fk)
            local n = f.settlementCount, hard = 0, low = 0
            for (local i = 0; i < n; i++) { local s = f.settlement(i); try { if (s.taxLevel >= 2) hard++; if (s.publicOrderLastTurn < 70) low++ } catch (e) {} }
            if (n >= 4 && hard * 2 >= n && low * 3 >= n && I().once("estates:" + fk + ":" + (q / 8))) {
                I().ask("crown_charter", f.id, "The estates present their grievances",
                    "Nobles, clergy and towns of " + I().fname(f) + " protest the heavy taxes and demand a charter.\n\nAccept: grant it (no tax above normal for two years).\nDecline: reject it (uproar in your three largest towns).",
                    { fid = f.id })
            }
        } else if (S.estates[fk].promise != "") {
            // A broken charter is broken the moment taxes rise.
            local hard = 0
            for (local i = 0; i < f.settlementCount; i++) try { if (f.settlement(i).taxLevel > 1) hard++ } catch (e) {}
            if (hard > 0) { I().settlePromise(S.estates[fk].promise, false); S.estates[fk].promise = ""; I().news("The charter is broken", I().fname(f) + " has raised taxes despite its charter.", [f.id]) }
        }
        // 12: worship (one town per faction per year)
        if (I().once("worship:" + fk + ":" + (q / 4))) {
            local rel = -1
            try { rel = ::dlvaRex.beliefIndex(::dlvaRex.faithOf(f)) } catch (e) {}     // needs beliefs (descr_beliefs.txt)
            if (rel >= 0) {
                for (local i = 0; i < f.settlementCount; i++) {
                    local s = f.settlement(i), share = 1.0, rk = ""
                    try { share = s.religion(rel); rk = s.regionId.tostring() } catch (e) {}
                    if (share == null || share >= 0.5 || rk in S.worship) continue
                    I().ask("crown_worship", f.id, "Local worship at " + I().townName(s),
                        "Most people of " + I().townName(s) + " do not share your faith. Their clergy ask to keep their own worship.\n\nAccept: grant local rights (calmer).\nDecline: enforce your faith (unrest).",
                        { fid = f.id, region = s.regionId })
                    break
                }
            }
        }
    }
    // 27: patrons for the player
    if (p != null && I().alive(p)) {
        foreach (e in I().factions()) {
            if (!I().alive(e) || e.id == p.id || !atWar(p.id, e.id)) continue
            local stats = null
            try { stats = p.battleStatsVs(e.id) } catch (x) {}
            if (stats == null) continue
            local lost = 0, won = 0
            try { lost = stats.battlesLost; won = stats.battlesWon } catch (x) {}
            if (lost <= won || lost < 2) continue
            if (!I().once("patron:" + p.id + ":" + e.id + ":" + (q / 8))) continue
            local best = null, bestStanding = 0.3
            foreach (c in I().factions()) {
                if (!I().alive(c) || c.id == p.id || c.id == e.id) continue
                local same = false, sd = 0.0, nb = false
                try { same = ::dlvaRex.sameFaith(c, p); sd = ::dlvaRex.regard(c, p); nb = c.isNeighbourFaction(p) } catch (x) {}
                if (same && nb && sd != null && sd > bestStanding && !atWar(c.id, p.id)) { local m = 0; try { m = c.money } catch (x) {} if (m > PATRON_GIFT * 3) { best = c; bestStanding = sd } }
            }
            if (best != null) {
                I().ask("crown_patron", p.id, "A patron offers support",
                    I().fname(best) + " offers " + PATRON_GIFT + " florins for your war against " + I().fname(e) + ", if you keep fighting for two years.\n\nAccept: take the money (a promise).\nDecline: refuse.",
                    { fid = p.id, patron = best.id, enemy = e.id })
            }
            break
        }
        foreach (pid in I().promisesOf("patron_war")) {
            local pr = I().promiseData(pid)
            if (pr == null || q < pr.dueQ) continue
            local info = pid in st().patrons ? st().patrons[pid] : null
            I().settlePromise(pid, info == null ? true : (atWar(info.fid, info.enemy) || !I().alive(I().factionById(info.enemy))))
        }
        // Early peace breaks the patron's terms at once.
        foreach (pid in I().promisesOf("patron_war")) {
            local info = pid in st().patrons ? st().patrons[pid] : null
            if (info != null && I().alive(I().factionById(info.enemy)) && !atWar(info.fid, info.enemy)) I().settlePromise(pid, false)
        }
    }
}

// ---------------------------------------------------------------- boot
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
::dlva_crown_probe <- function() {
    local S = st()
    foreach (k, v in S.regency) log("regency faction " + k + ": " + v.ruler + " guarded by " + v.guardian)
    foreach (k, v in S.estates) log("estates faction " + k + " until " + I().label(v.until))
    foreach (k, v in S.worship) log("worship region " + k + " " + v.policy)
}
log("loaded")
