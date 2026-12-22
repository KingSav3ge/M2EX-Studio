// ============================================================================
// dlva/panels/take_up_another_crown.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// The player may leave the present realm and rule one that has returned, formed a nation or newly risen, from a panel page or an offer card.
//
// SETTINGS
//   CFG wait (seasons between two changes). The page joins a panel called "realm": change parent
//   and icon to one of yours, or drop parent. Without the revival, formables or breakaway scripts
//   only the "newly risen" rule applies.
//
// NEEDS
//   ::dlvaInc (01_event_engine), ::dlvaUI.kit (00_panel_kit), ::dlvaOptionOn (02_options, when present);
//   reads ::persistent.dlvaForm (formable_nations) and the revival store (faction_revival) when present
//
// Take Up Another Crown - the player may leave the present realm and rule a realm
// that has returned, been formed or newly risen. Needs the event engine (::dlvaInc) and the panel kit
// (::dlvaUI.kit). Reads, if present, the saved state of the revival, formables
// and breakaway scripts; works without them.
//   Who can be taken up: a living realm with land and a ruler, which
//     - returned: restored or risen again (Faction Revival),
//     - formed: has formed a nation (formables),
//     - risen: has land now but had none when this script first ran (colonies,
//       revolts, dormant realms that woke up).
//   How: choose a realm on the Crowns page (under Realm), or accept the offer
//     that comes when one first appears. The hand-over happens at the end of
//     your turn: the dev-console verb "control" first, then the faction's
//     isPlayerControlled flags if the verb did nothing. The old realm passes to
//     the AI and keeps its family, lands and treaties.
//   Limit: one change of crown in CFG.wait seasons.
// Console: sq ::dlva_switch_status()   sq ::dlva_switch_to("leon")   (at turn end)
//          sq ::dlva_switch_now("leon")  (at once, for testing)   Log: "[SWITCH]".
// ============================================================================
local CFG = { wait = 8, frames = 60, rowH = 74 }
local function I() { return ::dlvaInc }
local function K() { return ::dlvaUI.kit }
local function wanted(id) { try { return ::dlvaOptionOn(id) } catch (e) { return true } }
local function log(m) { try { println("[SWITCH] " + m) } catch (e) {} }
local function st() { return I().store("switch", { based = false, start = {}, seen = {}, pending = "", lastQ = -99, arrived = "", history = [] }) }
local view = { note = "", good = true }
local cache = { age = 0, owner = -1, list = [] }

// Internal names: a key that stays the same in saves. fullName() is the name to show.
local function keyName(r) { try { return r.shortName + (r.lastName == null || r.lastName == "" ? "" : " " + r.lastName) } catch (e) { return "?" } }
local function fullName(r) {
    try {
        local a = r.displayFirstName, b = r.displayLastName
        if (a != null && a != "") return a + (b == null || b == "" ? "" : " " + b)
    } catch (e) {}
    return keyName(r).replace("_", " ")
}
local function byName(n) { foreach (f in I().factions()) { try { if (f.name == n) return f } catch (e) {} } return null }
local function ruler(f) { try { local r = f.leader; return r != null && r.isAlive ? r : null } catch (e) { return null } }
local function join(a) { local o = ""; foreach (i, x in a) o += (i > 0 ? ", " : "") + x; return o }
local function humans() { try { return ::Campaign.current().humanFactionCount } catch (e) { return -1 } }
local function waitLeft() { local n = st().lastQ + CFG.wait - I().quarter(); return n > 0 ? n : 0 }

// ---------------------------------------------------------------- who can be taken up
local function returned() { try { return I().store("revival", { fell = {}, asked = {}, back = {} }).back } catch (e) { return {} } }
local function formed() {
    local out = {}
    try { foreach (id, fn in ::persistent.dlvaForm.formed) out[fn] <- id } catch (e) {}
    return out
}
local function reason(f, back, made) {
    local s = st()
    if (f.name in back) return "Returned to its old seat"
    if (f.name in made) return "Formed a new nation"
    if (s.based && !(f.name in s.start)) return "Newly risen"
    return ""
}
local function open(f) {
    try { return f.name != "slave" && I().alive(f) && !I().isPlayer(f) && ruler(f) != null } catch (e) { return false }
}
local function crowns() {
    local out = [], back = returned(), made = formed()
    foreach (f in I().factions()) {
        if (!open(f)) continue
        local why = reason(f, back, made)
        if (why != "") out.append({ f = f, why = why })
    }
    out.sort(function(a, b) { return b.f.settlementCount <=> a.f.settlementCount })
    return out
}
local function kept(p) {
    if (cache.owner != p.id || cache.age-- <= 0) cache = { age = CFG.frames, owner = p.id, list = crowns() }
    return cache.list
}
// The first run records which realms hold land, so later arrivals count as risen.
local function baseline() {
    local s = st()
    if (s.based) return
    foreach (f in I().factions()) { try { if (I().alive(f)) s.start[f.name] <- true } catch (e) {} }
    s.based = true
    foreach (c in crowns()) s.seen[c.f.name] <- true
    log("baseline: " + s.start.len() + " realms hold land, " + s.seen.len() + " can already be taken up")
}

// ---------------------------------------------------------------- the hand-over
local function hand(from, to) {
    local said = ""
    try { said = ::game.runConsoleCommand("control", to.name) } catch (e) { log("control: " + e) }
    if (said != null && said != "") log("control says: " + said)
    local how = "control"
    if (!I().isPlayer(to)) {
        how = "flags"
        try { to.isPlayerControlled = 1 } catch (e) { log("flag on: " + e) }
    }
    if (I().isPlayer(to) && I().isPlayer(from)) try { from.isPlayerControlled = 0 } catch (e) { log("flag off: " + e) }
    local ok = I().isPlayer(to) && !I().isPlayer(from)
    log((ok ? "handed " : "hand-over FAILED ") + from.name + " -> " + to.name + " by " + how + ", humans " + humans())
    return ok
}
local function switchNow(from, to) {
    if (from == null || to == null || from.id == to.id) return false
    if (!hand(from, to)) return false
    local s = st(), r = ruler(to)
    s.lastQ = I().quarter(); s.pending = ""; s.arrived = to.name
    s.history.append(I().label(s.lastQ) + " " + from.name + " -> " + to.name)
    cache.age = 0
    I().chronicle("The ruler of " + I().fname(from) + " gave up the crown and took up that of " + I().fname(to) +
        (r == null ? "." : ", under " + fullName(r) + "."))
    return true
}
// Called on the new realm's first turn: show it and say what happened.
local function welcome(f) {
    local s = st()
    if (s.arrived != f.name) return
    s.arrived = ""
    local seat = null, x = -1, y = -1
    try { seat = f.capital } catch (e) {}
    if (seat == null && f.settlementCount > 0) seat = f.settlement(0)
    if (seat != null) {
        local reg = I().region(seat.regionId)
        try { x = reg.settlementX; y = reg.settlementY; ::game.camera.jumpTo(x, y) } catch (e) { log("camera: " + e) }
    }
    local r = ruler(f)
    I().show("POINTS", "A new crown", "You now rule " + I().fname(f) + (r == null ? "." : " as " + fullName(r) + ".") +
        " Your former realm has passed to other hands and keeps its lands and treaties.", false, x, y, [f.id])
}
local function choose(name) {
    local p = I().player(), f = byName(name)
    if (p == null || f == null || !open(f)) { view.note = "That crown can no longer be taken up."; view.good = false; return }
    if (waitLeft() > 0) { view.note = "You changed crowns lately."; view.good = false; return }
    st().pending = name
    view.note = "At the end of this turn you will take up the crown of " + I().fname(f) + "."; view.good = true
    log("chosen: " + p.name + " -> " + name)
}

::events.on("FactionTurnEnd", function(e) {
    try {
        local s = st()
        if (s.pending == "" || !I().isPlayer(e.faction)) return
        local to = byName(s.pending)
        if (to == null || !open(to)) { log("cancelled, " + s.pending + " can no longer be taken up"); s.pending = ""; return }
        if (!switchNow(e.faction, to)) s.pending = ""
    } catch (err) { log("turn end: " + err) }
})
::events.on("FactionTurnStart", function(e) { try { if (I().isPlayer(e.faction)) welcome(e.faction) } catch (err) { log("turn start: " + err) } })

// ---------------------------------------------------------------- offers
I().handle("switch", {
    accept = function(d) { choose(d.name) },
    decline = function(d) {},
    ai = function(d) { return false }
})
local function offers(q) {
    baseline()
    local s = st(), p = I().player()
    if (p == null) return
    local asked = false
    foreach (c in crowns()) {
        local f = c.f
        if (f.name in s.seen) continue
        // a realm is only marked as offered once it really is offered (or offers are off),
        // so one held back by the wait, a pending change or another offer this season is asked later.
        if (!wanted("crown_offers")) { s.seen[f.name] <- true; continue }
        if (asked || s.pending != "" || waitLeft() > 0) continue
        s.seen[f.name] <- true
        asked = true
        local r = ruler(f)
        I().ask("switch", p.id, "Take up the crown of " + I().fname(f) + "?",
            I().fname(f) + (c.why == "Newly risen" ? " has risen" : " stands again") + (r == null ? "" : " under " + fullName(r)) + ", with " + f.settlementCount + " towns. (" + c.why + ".)\n\n" +
            "Accept: at the end of this turn you rule " + I().fname(f) + ", and " + I().fname(p) + " passes to other hands.\nDecline: nothing changes. The Crowns page under Realm keeps the choice open.",
            { name = f.name })
    }
}
I().onQuarter(function(q) { try { offers(q) } catch (e) { log("offers: " + e) } })

// ---------------------------------------------------------------- the Crowns page
local function draw(a) {
    local k = K(), p = I().player(), s = st()
    if (p == null) return
    baseline()
    local left = waitLeft(), list = kept(p)
    k.label("You rule " + I().fname(p) + ". A realm that has returned, been formed or newly risen can be taken up in its place.", a.x, a.y, a.w, 26, 16, k.C.body, -1)
    k.label(left > 0 ? "You changed crowns lately. You can change again in " + left + " seasons."
                     : "The change happens at the end of your turn. Your present realm then passes to other hands. One change in " + CFG.wait + " seasons.",
        a.x, a.y + 28, a.w, 24, 14, k.C.muted, -1)
    local top = a.y + 60
    if (s.pending != "") {
        local to = byName(s.pending)
        k.card(a.x, top, a.w, 50, true)
        k.text("At the end of this turn you take up the crown of " + (to == null ? s.pending : I().fname(to)) + ".", a.x + 14, top + 14, 16, k.C.gold)
        if (k.button("Stay", a.x + a.w - 136, top + 8, 120, 34, true, "Keep your present realm", false, "switchstay"))
            k.pending.append(function() { st().pending = ""; view.note = "You keep your present crown."; view.good = true })
        top += 58
    } else if (view.note != "") { k.label(view.note, a.x, top, a.w, 24, 15, view.good ? k.C.good : k.C.warn, -1); top += 30 }
    local h = a.y + a.h - top
    if (list.len() == 0) { k.label("No returned, formed or newly risen realm stands at present.", a.x, top, a.w, 28, 15, k.C.muted, -1); return }
    local first = k.scrolled("switchcrowns", a.x, top, a.w, h, list.len(), CFG.rowH)
    for (local n = first; n < list.len() && (n - first + 1) * CFG.rowH <= h; n++) {
        local c = list[n], f = c.f, y = top + (n - first) * CFG.rowH, r = ruler(f), mine = s.pending == f.name
        k.card(a.x, y, a.w - 36, CFG.rowH - 6, mine)
        k.text(I().fname(f) + ": " + c.why, a.x + 14, y + 7, 17, mine ? k.C.gold : k.C.body)
        k.text((r == null ? "No ruler" : fullName(r) + ", " + r.age) + ". " + f.settlementCount + " towns, " + f.money + " florins in the treasury.", a.x + 14, y + 33, 14, k.C.muted)
        local name = f.name
        if (!mine && k.button("Take up", a.x + a.w - 186, y + 15, 136, 36, left == 0 && s.pending == "", null, false, "switch" + n))
            k.pending.append(function() { choose(name) })
    }
}
try {
    K().register({ id = "crowns", parent = "realm", page = "Crowns", name = "Crowns", title = "Another Crown", subtitle = "Rule a realm that has returned or risen", order = 14, icon = "tab_realm",
        tip = "Crowns: leave your realm and rule one that has returned, been formed or newly risen", draw = draw })
} catch (e) { log("panel kit unavailable: " + e) }

// ---------------------------------------------------------------- console
::dlva_switch_status <- function() {
    local s = st(), names = []
    foreach (c in crowns()) names.append(c.f.name + " (" + c.why + ")")
    local r = "can take up: " + ((names.len() == 0 ? "none" : join(names))) + "; pending " + (s.pending == "" ? "none" : s.pending) +
        "; wait " + waitLeft() + "; changes " + s.history.len()
    log(r); return r
}
// Testing: schedule a change to any living realm, whatever the rules say.
::dlva_switch_to <- function(name) {
    local f = byName(name)
    if (f == null || !I().alive(f)) { log("no living realm " + name); return false }
    st().pending = name; log("forced for turn end: " + name); return true
}
::dlva_switch_now <- function(name) { return switchNow(I().player(), byName(name)) }
log("loaded")
