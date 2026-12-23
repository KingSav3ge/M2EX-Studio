// ============================================================================
// dlva/panels/court_heir_and_council.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Choose your heir, win over the lords or pardon the towns, and hear of new rulers abroad.
//
// SETTINGS
//   CFG prices and waiting time. The two pages join a panel called "realm": change parent and icon to one of yours, or drop parent.
//
// NEEDS
//   ::dlvaGame (dlva/game_core.nut)
//   ::dlvaInc (01_event_engine), ::dlvaOptionOn (02_options, when present), ::dlvaUI.kit (00_panel_kit)
//
// The Court - choose your heir, call the lords together, and hear of new rulers
// abroad.
// Needs the event engine (::dlvaInc) and the panel kit (::dlvaUI.kit).
//   Heir: any grown man of the ruling family can be named heir. The man passed over
//   loses loyalty. The choice can be changed again after CFG.wait quarters.
//   Abdication : a ruler of CFG.stepAge or more can step down for a grown heir.
//   The heir is crowned at once; the old ruler lives on with the Retired trait and
//   the realm gains a little calm. Once in CFG.stepWait quarters.
//   Council: two acts, each with its own price and waiting time.
//   Rulers: a notice when a neighbour or an ally has a new ruler.
// Console: sq ::dlva_court_status()   Log: "[COURT]".
// ============================================================================
local CFG = {
    frames = 60,
    wait = 8,           // quarters between two uses of the same act
    grown = 16,
    slight = 2,         // loyalty lost by the heir who is passed over
    feast = 250,        // florins for each lord at the council
    pardon = 300,       // florins for each restless town
    stepAge = 45,       // youngest ruler who may abdicate
    stepWait = 40       // quarters between two abdications
}
local MED = ::dlvaGame.port == "medieval2"
local function I() { return ::dlvaInc }
local function K() { return ::dlvaUI.kit }
local function wanted(id) { try { return ::dlvaOptionOn(id) } catch (e) { return true } }
local function log(m) { try { println("[COURT] " + m) } catch (e) {} }
local function st() { return I().store("court", { used = {}, rulers = {} }) }
local told = false
local function tell(m) { if (!told) { told = true; log(m) } }
local view = { note = "", good = true }
// The family scroll is long, so a list is read again only every CFG.frames frames, or at once after an act.
local cache = {}
local function kept(key, f, fn) {
    if (!(key in cache) || cache[key].owner != f.id || cache[key].age-- <= 0) cache[key] <- { owner = f.id, age = CFG.frames, list = fn(f) }
    return cache[key].list
}

local function allied(a, b) { try { return ::Campaign.current().checkStance(::Enum.DiplomaticRelation.alliance, a, b) } catch (e) { return false } }
// Internal names: a key that stays the same in saves. fullName() is the name to show.
local function keyName(r) { try { return r.shortName + (r.lastName == null || r.lastName == "" ? "" : " " + r.lastName) } catch (e) { return "?" } }
local function fullName(r) {
    try {
        local a = r.displayFirstName, b = r.displayLastName
        if (a != null && a != "") return a + (b == null || b == "" ? "" : " " + b)
    } catch (e) {}
    return keyName(r).replace("_", " ")
}
local function same(a, b) { try { return a != null && b != null && a.index == b.index } catch (e) { return false } }
local function heirOf(f) { try { return f.heir } catch (e) { return null } }
local function waitLeft(f, act) {
    local s = st().used, key = f.name + ":" + act
    if (!(key in s)) return 0
    local n = s[key] + CFG.wait - I().quarter()
    return n > 0 ? n : 0
}
local function spendTurn(f, act) { st().used[f.name + ":" + act] <- I().quarter() }

// ---------------------------------------------------------------- abdication
local function abdicateWhy(f) {
    local r = f.leader, h = heirOf(f)
    if (r == null || h == null) return "There is no heir to take the crown"
    try { if (h.age < CFG.grown || !h.isAlive || ::dlvaGame.offMap(h)) return "The heir is not ready to rule" } catch (e) { return "The heir is not ready to rule" }
    if (r.age < CFG.stepAge) return "Only a ruler of " + CFG.stepAge + " or more may step down"
    local s = st().used, key = f.name + ":abdicate"
    if (key in s && s[key] + CFG.stepWait > I().quarter()) return "A crown changed hands by abdication lately"
    return ""
}
local function abdicate(f) {
    if (abdicateWhy(f) != "") return
    local old = f.leader, h = heirOf(f)
    local ok = false
    try { ok = f.setLeader(h, true) } catch (e) { log("setLeader: " + e) }
    if (!ok || !same(f.leader, h)) { view.note = "The crown could not be passed on."; view.good = false; log("setLeader had no effect"); return }
    try { if (old.traitLevel("Not_Retired") > 0) old.removeTrait("Not_Retired") } catch (e) {}
    try { old.addTrait("Retired", 1) } catch (e) { log("retire: " + e) }
    try { local n = h.loyalty + 1; h.loyalty = n > 10 ? 10 : n } catch (e) {}
    try { local c = f.capital; if (c != null) { local u = ::dlvaGame.unrestOf(c); ::dlvaGame.setUnrest(c, u > 2 ? u - 2 : 0) } } catch (e) {}
    st().used[f.name + ":abdicate"] <- I().quarter()
    cache = {}
    view.note = fullName(old) + " has laid down the crown. " + fullName(h) + " now rules " + I().fname(f) + ", and the old ruler retires to his estates."; view.good = true
    I().chronicle(view.note)
    log(f.name + ": " + view.note)
}

// ---------------------------------------------------------------- the heir
local function candidates(f) {
    local out = []
    for (local i = 0; i < f.characterRecordCount; i++) {
        local r = f.characterRecord(i)
        try {
            if (r == null || !r.isAlive || !r.isMale || r.isChild || !r.isFamilyMember || r.age < CFG.grown) continue
            if (r.isLeader() || ::dlvaGame.offMap(r)) continue
            out.append(r)
        } catch (e) { tell("record: " + e) }
    }
    out.sort(function(a, b) { return (b.command + ::dlvaGame.weightOf(b) + b.management) <=> (a.command + ::dlvaGame.weightOf(a) + a.management) })
    return out
}
local function choose(f, r) {
    local old = heirOf(f)
    if (waitLeft(f, "heir") > 0 || !r.valid || !r.isAlive || same(old, r)) return
    r.setAsHeir(true)
    if (!same(heirOf(f), r)) { view.note = "The choice could not be made."; view.good = false; log("setAsHeir had no effect"); return }
    if (old != null) try { local n = old.loyalty - CFG.slight; old.loyalty = n < 0 ? 0 : n } catch (e) { tell("loyalty: " + e) }
    spendTurn(f, "heir")
    cache = {}
    view.note = fullName(r) + " is now heir to " + I().fname(f) + "."; view.good = true
    I().chronicle(view.note + (old == null ? "" : " " + fullName(old) + " was passed over."))
}
local function drawHeir(a) {
    local k = K(), f = I().player()
    if (f == null) return
    local now = heirOf(f), list = kept("heirs", f, candidates), left = waitLeft(f, "heir")
    k.label(now == null ? "Your realm has no heir." : fullName(now) + " is heir to the realm.", a.x, a.y, a.w, 28, 18, k.C.gold, -1)
    k.label(left > 0 ? "You named an heir lately. You can choose again in " + left + " seasons."
                     : "Naming another heir costs the man passed over " + CFG.slight + " loyalty. You can then choose again after " + CFG.wait + " seasons.",
        a.x, a.y + 30, a.w, 24, 14, k.C.muted, -1)
    if (view.note != "") k.label(view.note, a.x, a.y + 56, a.w, 24, 15, view.good ? k.C.good : k.C.warn, -1)
    // abdication
    local no = abdicateWhy(f)
    k.card(a.x, a.y + 88, a.w, 62)
    k.text("Step down for your heir", a.x + 16, a.y + 96, 17, k.C.gold)
    k.text(no != "" ? no : "The heir is crowned now. The old ruler keeps his life and retires to his estates.", a.x + 16, a.y + 121, 14, no == "" ? k.C.body : k.C.muted)
    if (k.button("Abdicate", a.x + a.w - 166, a.y + 100, 150, 38, no == "", "Pass the crown to your heir while you live", false, "abdicate")) k.pending.append(function() { abdicate(f) })
    local top = a.y + 162, h = a.h - 162, rowH = 58
    if (list.len() == 0) { k.label("There is no grown man of the family to choose.", a.x, top, a.w, 28, 15, k.C.muted, -1); return }
    local first = k.scrolled("courtheirs", a.x, top, a.w, h, list.len(), rowH)
    for (local n = first; n < list.len() && (n - first + 1) * rowH <= h; n++) {
        if (!list[n].valid) continue
        local r = list[n], y = top + (n - first) * rowH, chosen = same(now, r)
        k.card(a.x, y, a.w - 36, rowH - 6, chosen)
        k.text(fullName(r) + ", " + r.age, a.x + 14, y + 6, 17, chosen ? k.C.gold : k.C.body)
        k.text("Command " + r.command + (MED ? ", authority " : ", influence ") + ::dlvaGame.weightOf(r) + ", management " + r.management + (MED ? ", piety " + r.piety : "") + ", loyalty " + r.loyalty, a.x + 14, y + 29, 14, k.C.muted)
        if (chosen) k.label("Heir", a.x + a.w - 190, y, 140, rowH - 6, 16, k.C.gold, 0)
        else if (k.button("Name as heir", a.x + a.w - 190, y + 9, 140, 34, left == 0, null, false, "heir" + n)) k.pending.append(function() { choose(f, r) })
    }
}

// ---------------------------------------------------------------- the council
local function lords(f) {
    local out = []
    for (local i = 0; i < f.characterRecordCount; i++) {
        local r = f.characterRecord(i)
        try { if (r != null && r.isAlive && r.isMale && !r.isChild && !r.isLeader() && r.character != null && r.character.army != null && r.character.bodyguard != null && r.loyalty < 10) out.append(r) } catch (e) { tell("lord: " + e) }
    }
    return out
}
local function restless(f) {
    local out = []
    for (local i = 0; i < f.settlementCount; i++) { local s = f.settlement(i); try { if (s != null && ::dlvaGame.unrestOf(s) > 0) out.append(s) } catch (e) { tell("town: " + e) } }
    return out
}
local function winOver(f) {
    local n = 0
    foreach (r in lords(f)) {
        try { r.loyalty = r.loyalty + 1; n++ } catch (e) { tell("loyalty: " + e) }
    }
    return n
}
local function calm(f) {
    local n = 0
    foreach (s in restless(f)) {
        try { local u = ::dlvaGame.unrestOf(s); ::dlvaGame.setUnrest(s, u > 3 ? u - 3 : 0); n++ } catch (e) { tell("turmoil: " + e) }
    }
    return n
}
local ACTS = [
    { id = "feast", name = "Call the lords to council", what = "Every lord with a command gains one loyalty.", none = "No lord needs winning over",
      who = lords, each = CFG.feast, unit = " lords",
      run = winOver },
    { id = "pardon", name = "Proclaim a general pardon", what = "Unrest left by war and revolt ends three turns sooner in every town.", none = "No town is in turmoil",
      who = restless, each = CFG.pardon, unit = " towns",
      run = calm }
]
local function act(f, c) {
    local cost = c.who(f).len() * c.each
    if (cost <= 0 || f.money < cost || waitLeft(f, c.id) > 0) return
    local n = c.run(f)
    cache = {}
    if (n == 0) { view.note = "Nothing came of it, and nothing was spent."; view.good = false; return }
    f.money = f.money - n * c.each
    spendTurn(f, c.id)
    view.note = c.name + ": " + n + c.unit + ", for " + (n * c.each) + " florins."; view.good = true
    I().chronicle(view.note)
}
local function drawCouncil(a) {
    local k = K(), f = I().player(), y = a.y
    if (f == null) return
    k.label("The treasury holds " + f.money + " florins. Each act can be used once in " + CFG.wait + " seasons.", a.x, y, a.w, 28, 16, k.C.body, -1)
    y += 40
    foreach (c in ACTS) {
        local n = kept(c.id, f, c.who).len(), cost = n * c.each, left = waitLeft(f, c.id), it = c
        local why = left > 0 ? "Again in " + left + " seasons" : (n == 0 ? c.none : (f.money < cost ? "Not enough gold" : ""))
        k.card(a.x, y, a.w, 104)
        k.text(c.name, a.x + 16, y + 12, 19, k.C.gold)
        k.text(c.what, a.x + 16, y + 42, 15, k.C.body)
        k.text(why != "" ? why : n + c.unit + ", " + cost + " florins", a.x + 16, y + 68, 15, why == "" ? k.C.good : k.C.warn)
        if (k.button("Proclaim", a.x + a.w - 166, y + 33, 150, 38, why == "", null, false, "act" + c.id)) k.pending.append(function() { act(f, it) })
        y += 116
    }
    if (view.note != "") k.para(view.note, a.x, y + 6, a.w, 48, 15, view.good ? k.C.good : k.C.warn)
}

// ---------------------------------------------------------------- rulers abroad
local function rulers(q) {
    local S = st().rulers, p = I().player(), told2 = 0
    if (p == null) return
    foreach (f in I().factions()) {
        if (f.name == "slave" || !I().alive(f)) continue
        local r = f.leader           // already the character record, not the map character
        if (r == null) continue
        local key = keyName(r) + "|" + r.birthYear, was = f.name in S ? S[f.name] : ""
        if (was == key) continue
        S[f.name] <- key
        if (was == "" || f.id == p.id || !wanted("rulers")) continue
        if (told2 < 2 && (allied(p, f) || p.isNeighbourFaction(f))) {
            told2++
            local seat = f.capital
            I().news("A new ruler", fullName(r) + " now rules " + I().fname(f) + " in place of " + was.slice(0, was.indexof("|")).replace("_", " ") + ".", [p.id], seat == null ? -1 : seat.regionId)
        }
    }
}
I().onQuarter(function(q) { try { rulers(q) } catch (e) { log("rulers: " + e) } })
try {
    K().register({ id = "heir", parent = "realm", page = "Heir", name = "Heir", title = "The Succession", subtitle = "Choose who follows the ruler", order = 12, icon = "tab_realm",
        tip = "Heir: choose who follows your ruler", draw = drawHeir })
    K().register({ id = "council", parent = "realm", page = "Council", name = "Council", title = "The Council", subtitle = "Acts of the crown", order = 13, icon = "tab_realm",
        tip = "Council: win over the lords or pardon the towns", draw = drawCouncil })
} catch (e) { log("panel kit unavailable: " + e) }
::dlva_court_status <- function() {
    local f = I().player(), r = f == null ? "no player" : candidates(f).len() + " possible heirs, " + lords(f).len() + " lords, " + restless(f).len() + " restless towns, " + st().rulers.len() + " rulers known"
    log(r); return r
}
log("loaded")
