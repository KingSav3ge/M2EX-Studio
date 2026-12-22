// ============================================================================
// dlva/panels/realm_ambitions.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Mission-tree goals for the realm you play, built from each realm's own victory conditions: heartland, each claimed region, realm size, rivals, an ally, a full treasury, the great ambition. Rewards in florins and loyalty.
//
// SETTINGS
//   The AMB table (one row per realm, stock examples given) and the CFG rewards.
//
// NEEDS
//   ::dlvaInc (01_event_engine), ::dlvaOptionOn (02_options, when present), ::dlvaUI.kit (00_panel_kit)
//
// Ambitions - a chain of goals for the realm you play, in the manner of mission
// trees.
// Needs the event engine (::dlvaInc) and the panel kit (::dlvaUI.kit).
//   The chain is built from the realm's own victory conditions, so every realm has
//   one and it follows that realm's history:
//     Secure the heartland   hold the short-campaign regions
//     Claim <town>           each further long-campaign region (after the heartland)
//     A realm of N towns     two steps towards the long-campaign count
//     Humble <rival>         the rival is gone, or you hold three times its towns
//     A friend abroad        an alliance with a realm that is not your vassal
//     A full treasury        CFG.treasury florins in hand
//     The great ambition     every claim held at once
//   Realms without victory conditions get the general goals only.
//   A goal already met when the campaign begins is marked so and pays nothing.
//   Rewards: florins, and for some goals a point of loyalty for every lord.
//   Checked once a turn for the player only. Page: Ambitions under Realm.
// Console: sq ::dlva_ambitions_status()   Log: "[AMBITION]".
// ============================================================================
local CFG = {
    frames = 60, rowH = 66,
    heart = 2000, claim = 1500, realm1 = 3000, realm2 = 6000, rival = 2500, friend = 1000, great = 10000,
    treasury = 15000, rivalTimes = 3
}
local function I() { return ::dlvaInc }
local function K() { return ::dlvaUI.kit }
local function wanted(id) { try { return ::dlvaOptionOn(id) } catch (e) { return true } }
local function log(m) { try { println("[AMBITION] " + m) } catch (e) {} }
local function st() { return I().store("ambitions", { done = {}, start = {}, seen = {} }) }

// ======================================================================== MODDER DATA
// faction = { heart = [regions to hold first], claims = [further regions], take = towns in all, rivals = [factions] }
// The examples use stock Medieval II factions and regions. A realm with no row gets the general goals only.
local AMB = {
    england = { heart = ["London_Province", "York_Province"], claims = ["Jerusalem_Province"], take = 45, rivals = ["scotland"] },
    spain = { heart = ["Leon_Province", "Toledo_Province"], claims = ["Lisbon_Province", "Jerusalem_Province"], take = 45, rivals = ["moors"] },
    byzantium = { heart = ["Constantinople_Province", "Nicaea_Province"], claims = ["Smyrna_Province", "Antioch_Province", "Jerusalem_Province"], take = 45, rivals = ["turks"] }
}
// ==================================================================== END MODDER DATA

// A realm's row, or null when it has none or names a region this map does not have (another mod's map).
local function rowOf(name) {
    if (!(name in AMB)) return null
    local d = AMB[name]
    foreach (keys in [d.heart, d.claims]) foreach (k in keys) if (I().region(k) == null) return null
    return d
}
local function byName(n) { foreach (f in I().factions()) { try { if (f.name == n) return f } catch (e) {} } return null }
local function holds(f, key) { local s = I().settlementOf(I().region(key)); return s != null && I().ownerId(s) == f.id }
local function town(key) { local s = I().settlementOf(I().region(key)); return s == null ? key : I().townName(s) }
local function list(keys) {
    local t = ""
    foreach (i, k in keys) t += (i == 0 ? "" : (i == keys.len() - 1 ? " and " : ", ")) + town(k)
    return t
}
local function held(f, keys) { local n = 0; foreach (k in keys) if (holds(f, k)) n++; return n }
local function allied(f) {
    foreach (o in I().factions()) {
        try {
            if (o.id == f.id || !I().alive(o) || o.protectorId == f.id) continue
            if (::Campaign.current().checkStance(::Enum.DiplomaticRelation.alliance, f, o)) return true
        } catch (e) {}
    }
    return false
}
local function lordsLoyal(f) {
    for (local i = 0; i < f.characterRecordCount; i++) {
        local r = f.characterRecord(i)
        try { if (r != null && r.isAlive && r.isMale && !r.isChild && r.loyalty < 10) r.loyalty = r.loyalty + 1 } catch (e) {}
    }
}

// The chain for realm f: an array of goals { id, name, what, after, gold, loyal, test(f), progress(f) }.
local chains = {}
local function chain(fac) {
    if (fac.name in chains) return chains[fac.name]
    local d = rowOf(fac.name)
    if (d == null) d = { heart = [], claims = [], take = 0, rivals = [] }
    local S = st()
    if (!(fac.name in S.start)) S.start[fac.name] <- fac.settlementCount
    local start = S.start[fac.name], out = [], root = d.heart.len() > 0 ? ["heart"] : []
    if (d.heart.len() > 0) {
        local keys = d.heart
        out.append({ id = "heart", name = "Secure the heartland", what = "Hold " + list(keys) + ".", after = [], gold = CFG.heart, loyal = true,
            test = @(x) held(x, keys) == keys.len(), progress = @(y) held(y, keys) + " of " + keys.len() + " held" })
    }
    local claimIds = []
    foreach (k in d.claims) {
        local key = k
        claimIds.append("claim:" + key)
        out.append({ id = "claim:" + key, name = "Claim " + town(key), what = "Take and hold " + town(key) + ".", after = root, gold = CFG.claim, loyal = false,
            test = @(x) holds(x, key), progress = @(y) holds(y, key) ? "held" : "not held" })
    }
    local n1 = d.take > 0 ? d.take / 4 : start + 2, n2 = d.take > 0 ? d.take / 2 : start * 2 + 3
    if (n1 < start + 3) n1 = start + 3
    if (n2 < n1 + 5) n2 = n1 + 5
    out.append({ id = "realm1", name = "A realm of " + n1 + " towns", what = "Rule " + n1 + " towns at once.", after = root, gold = CFG.realm1, loyal = false,
        test = @(x) x.settlementCount >= n1, progress = @(y) y.settlementCount + " of " + n1 + " towns" })
    out.append({ id = "realm2", name = "A realm of " + n2 + " towns", what = "Rule " + n2 + " towns at once.", after = ["realm1"], gold = CFG.realm2, loyal = true,
        test = @(x) x.settlementCount >= n2, progress = @(y) y.settlementCount + " of " + n2 + " towns" })
    foreach (rn in d.rivals) {
        local rname = rn, rf = byName(rn)
        local shown = rf == null ? rn : I().fname(rf)
        out.append({ id = "rival:" + rname, name = "Humble " + shown, what = "See " + shown + " fall, or hold " + CFG.rivalTimes + " times as many towns.", after = root, gold = CFG.rival, loyal = true,
            test = function(x) { local r = byName(rname); return r == null || !I().alive(r) || x.settlementCount >= CFG.rivalTimes * r.settlementCount },
            progress = function(y) { local r = byName(rname); return r == null || !I().alive(r) ? "fallen" : "they hold " + r.settlementCount + ", you " + y.settlementCount } })
    }
    out.append({ id = "friend", name = "A friend abroad", what = "Make an alliance with a realm that is not your vassal.", after = [], gold = CFG.friend, loyal = false,
        test = @(x) allied(x), progress = @(y) allied(y) ? "allied" : "no ally" })
    out.append({ id = "treasury", name = "A full treasury", what = "Hold " + CFG.treasury + " florins at once. Every lord gains a point of loyalty.", after = [], gold = 0, loyal = true,
        test = @(x) x.money >= CFG.treasury, progress = @(y) y.money + " of " + CFG.treasury })
    if (claimIds.len() > 0) {
        local keys = d.claims
        out.append({ id = "great", name = "The great ambition", what = "Hold every claim at once: " + list(keys) + ".", after = claimIds, gold = CFG.great, loyal = true,
            test = @(x) held(x, keys) == keys.len(), progress = @(y) held(y, keys) + " of " + keys.len() + " held" })
    }
    chains[fac.name] <- out
    return out
}
local function doneOf(f) { local S = st().done; if (!(f.name in S)) S[f.name] <- {}; return S[f.name] }
local function open(f, g) {
    local D = doneOf(f)
    foreach (a in g.after) if (!(a in D)) return false
    return true
}
local function fulfil(f, g, quiet) {
    doneOf(f)[g.id] <- quiet ? "start" : I().quarter()
    if (quiet) return
    if (g.gold > 0) f.money = f.money + g.gold
    if (g.loyal) lordsLoyal(f)
    local pay = (g.gold > 0 ? g.gold + " florins" : "") + (g.loyal ? (g.gold > 0 ? " and " : "") + "a point of loyalty from every lord" : "")
    I().news("An ambition fulfilled", g.name + ". " + g.what + "\n\nThe crown is rewarded with " + pay + ".", [f.id])
    I().chronicle(I().fname(f) + " fulfils an ambition: " + g.name + ".")
    log(f.name + ": " + g.id)
}
local function step(q) {
    local f = I().player()
    if (f == null || !I().alive(f) || !wanted("ambitions")) return
    local S = st(), first = !(f.name in S.seen), n = 0
    S.seen[f.name] <- true
    foreach (g in chain(f)) {
        if (g.id in doneOf(f) || !open(f, g)) continue
        local ok = false
        try { ok = g.test(f) } catch (e) { log(g.id + ": " + e) }
        if (!ok) continue
        if (!first && n >= 2) continue        // at most two rewards a turn; the rest follow
        fulfil(f, g, first)
        if (!first) n++
    }
}
I().onQuarter(function(q) { try { step(q) } catch (e) { log("step: " + e) } })

// ---------------------------------------------------------------- the Ambitions page
local cache = { age = 0, owner = -1, rows = [] }
local function rows(f) {
    local D = doneOf(f), out = [], tail = []
    foreach (g in chain(f)) {
        local state = g.id in D ? (D[g.id] == "start" ? "start" : "done") : (open(f, g) ? "open" : "locked"), p = ""
        if (state == "open") try { p = g.progress(f) } catch (e) {}
        local r = { g = g, state = state, p = p }
        if (state == "open") out.append(r); else tail.append(r)
    }
    foreach (r in tail) if (r.state == "locked") out.append(r)
    foreach (r in tail) if (r.state != "locked") out.append(r)
    return out
}
local function draw(a) {
    local k = K(), f = I().player()
    if (f == null) return
    if (cache.owner != f.id || cache.age-- <= 0) { cache.owner = f.id; cache.age = CFG.frames; cache.rows = rows(f) }
    local R = cache.rows, D = doneOf(f), made = 0
    foreach (r in R) if (r.state == "done") made++
    k.label("Goals your court has set for " + I().fname(f) + ". Each is rewarded once, when it is met at the end of a turn. " + made + " fulfilled so far.", a.x, a.y, a.w, 26, 15, k.C.muted, -1)
    if (!wanted("ambitions")) k.label("Ambitions are switched off in Options.", a.x, a.y + 28, a.w, 24, 15, k.C.warn, -1)
    local top = a.y + 60, h = a.h - 60, rowH = CFG.rowH
    local first = k.scrolled("ambitions", a.x, top, a.w, h, R.len(), rowH)
    for (local n = first; n < R.len() && (n - first + 1) * rowH <= h; n++) {
        local r = R[n], g = r.g, y = top + (n - first) * rowH
        local tag = r.state == "done" ? "Fulfilled" : (r.state == "start" ? "Held from the start" : (r.state == "locked" ? "Locked" : r.p))
        k.card(a.x, y, a.w - 36, rowH - 6, r.state == "open")
        k.text(g.name, a.x + 16, y + 7, 17, r.state == "open" ? k.C.gold : k.C.muted)
        local after = ""
        if (r.state == "locked") foreach (x in g.after) if (!(x in D)) { foreach (o in chain(f)) if (o.id == x) after = "First: " + o.name; break }
        k.label(after != "" ? after : g.what, a.x + 16, y + 33, a.w - 330, 24, 14, k.C.body, -1)
        k.label(tag, a.x + a.w - 330, y + 8, 280, 24, 15, r.state == "done" ? k.C.good : (r.state == "open" ? k.C.body : k.C.muted), 1)
        local pay = (g.gold > 0 ? g.gold + " florins" : "") + (g.loyal ? (g.gold > 0 ? ", " : "") + "loyalty" : "")
        k.label(pay, a.x + a.w - 330, y + 33, 280, 24, 14, k.C.muted, 1)
    }
}
try {
    K().register({ id = "ambitions", parent = "realm", page = "Ambitions", name = "Ambitions", title = "Ambitions", subtitle = "The goals of the crown", order = 17, icon = "tab_realm",
        tip = "Ambitions: the goals your court has set, and their rewards", draw = draw })
} catch (e) { log("panel kit unavailable: " + e) }

::dlva_ambitions_status <- function() {
    local f = I().player()
    if (f == null) { log("no player"); return "no player" }
    local c = chain(f), D = doneOf(f), o = 0
    foreach (g in c) if (!(g.id in D) && open(f, g)) o++
    local r = f.name + ": " + c.len() + " goals, " + D.len() + " met, " + o + " open; " + AMB.len() + " realms have chains"
    log(r); return r
}
log("loaded")
