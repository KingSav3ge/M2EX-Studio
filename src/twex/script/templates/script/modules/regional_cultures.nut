// ============================================================================
// regional_cultures.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Regional cultures on top of faction cultures: per-region culture tags, ethos/traditions (applied as
// EDB effects gated on hidden resources), a cultural regiment, and culture-clash unrest for foreign
// rulers. Has a panel page.
//
// SETTINGS
//   REGION_RC (region -> regional culture), culture data, CFG.clashTurns. EDB side uses hidden resources
//   per region (rcg_/rcs_ tags) because regional counters do not exist.
//
// NEEDS
//   ::dlvaUI
//
// Culture depth - the peoples of the realm  M2EX squi
// module in <game>\script\modules\. The tables below were generated;
// here you edit them directly.
//
// Each of the 77 regional cultures carries an ethos and up to three traditions
// (from CK3), applied as building effects in its own regions (EDB, core
// buildings, gated on the region's rcg/rcs tags), and a cultural regiment
// recruited there by realms that own the unit.
// Culture clash: once a year a town of a regional culture that sits outside the
// ruling realm's culture family gets a turn of unrest, until it has been held
// CFG.clashTurns turns (20 years).
// Screen: "Peoples of the Realm" page of the panel kit.
// Console: sq ::dlva_peoples_toggle()  sq ::dlva_peoples_probe()
// Log lines start with "[PEOPLES]".
// ============================================================================

// Turn counts in this file are written for 4 turns a year; T4(n) gives the same span of years at
// your campaign's own rate (from the descr_strat timescale; 2 when it cannot be read).
local function dlvaTpy() {
    try { local t = ::Campaign.current().timescale; if (t > 0) { local n = (1.0 / t + 0.5).tointeger(); if (n >= 1 && n <= 12) return n } } catch (e) {}
    return 2
}
local DLVA_TPY = dlvaTpy()
local function T4(n) { local v = (n * DLVA_TPY + 2) / 4; return v < 1 ? 1 : v }
local P = "[PEOPLES] "
local function log(m) { try { println(P + m) } catch (e) {} }
local function S(v) { try { return v == null ? "" : v.tostring() } catch (e) { return "" } }
local CFG = { clashTurns = T4(80), clashTurmoil = 1 }   // 20 years

local REGION_RC = {
    ["Abaco_Lu_province"] = "caribbean",
    ["Abalessa_Province"] = "tuareg",
    // Add your own rows in the same shape.
}
local RC = {
    english = { name = "English", ethos = "Bureaucratic", traditions = "Chivalry, Castle keepers, Longbow competitions", effects = "law and order, seasoned cavalry recruits, cheaper stone building, seasoned archer recruits", regiment = "Longbowmen", family = "northern_european", desc = "Anglo-Norman lords over English shires, wool towns and the common law of the king's courts." },
    celtic = { name = "Gaelic and Brythonic", ethos = "Courtly", traditions = "Pastoralists, Maritime mercantilism, Monastic communities", effects = "contentment, healthier towns, trade income, stronger faith", regiment = "Irish Kerns", family = "northern_european", desc = "Clans of Ireland, Wales and the Highlands, ruled by kin, bards and old law, keen to raid." },
    // Add your own rows in the same shape.
}

local state = { lastTurn = -1, regionName = {} }
local function turn() {
    try { return ::game.turnNumber() } catch (e) {}
    try { return ::Campaign.current().turnNumber } catch (e) {}
    return 0
}
local function factions() {
    local out = []
    try { local n = ::game.factionCount(); for (local i = 0; i < n; i++) { local f = ::game.faction(i); if (f != null) out.append(f) } } catch (e) {}
    return out
}
local function fname(f) { try { return f.name } catch (e) { return null } }
local function isPlayer(f) { try { return f.isPlayerControlled == 1 || f.isPlayerControlled == true } catch (e) { return false } }
local function playerFaction() {
    try { local f = ::game.localFaction(); if (f != null) return f } catch (e) {}
    foreach (f in factions()) if (isPlayer(f)) return f
    return null
}
local function cultureOf(f) {
    local id = null
    try { id = f.cultureId } catch (e) {}
    if (id == null) try { id = f.record.cultureId } catch (e) {}
    if (id == null) return null
    try { return ::game.cultureName(id).tolower() } catch (e) { return null }
}
local function settlements(f) {
    local out = []
    try { for (local i = 0; i < f.settlementCount; i++) { local s = f.settlement(i); if (s != null) out.append(s) } } catch (e) {}
    return out
}
local function rcOf(st) {
    local id = null; try { id = st.regionId } catch (e) { return null }
    if (!(id in state.regionName)) { local n = null; try { n = ::stratMap.region(id).name } catch (e) {} state.regionName[id] <- n }
    local n = state.regionName[id]
    return (n != null && n in REGION_RC) ? REGION_RC[n] : null
}
local function held(st) { try { return st.turnsOwned } catch (e) { return 0 } }
local function addTurmoil(st, n) { try { st.turmoil = st.turmoil + n } catch (e) {} }

// ---------------------------------------------------------------- culture clash
local function onTurn() {
    local t = turn()
    if (state.lastTurn == t) return
    state.lastTurn = t
    if (t % 4 != 0 || t == 0) return
    try {
        local me = playerFaction(), mine = 0
        foreach (f in factions()) {
            local n = fname(f); if (n == null || n == "slave") continue
            local c = cultureOf(f); if (c == null) continue
            foreach (st in settlements(f)) {
                local rc = rcOf(st); if (rc == null || RC[rc].family == c) continue
                if (held(st) >= CFG.clashTurns) continue
                addTurmoil(st, CFG.clashTurmoil)
                if (me != null && fname(me) == n) mine++
            }
        }
        if (mine > 0) try { ::dlvaUI.kit.toast(mine + " towns of other peoples resent your rule this year.", 500) } catch (e) {}
    } catch (e) { log("turn failed: " + e) }
}
::events.on("FactionTurnStart", function(e) { try { if (isPlayer(e.faction)) onTurn() } catch (x) { onTurn() } })
::events.on("turnChanged", @(...) onTurn())

// ---------------------------------------------------------------- screen
local ui = { rows = null, rowsTurn = -1 }
local function K() { return ::dlvaUI.kit }
local function buildRows(me) {
    local c = cultureOf(me), by = {}
    foreach (st in settlements(me)) {
        local rc = rcOf(st); if (rc == null) continue
        if (!(rc in by)) by[rc] <- { rc = rc, towns = 0, unsettled = 0, longest = 0 }
        local r = by[rc]; r.towns++
        local h = held(st)
        if (RC[rc].family != c && h < CFG.clashTurns) { r.unsettled++; local left = CFG.clashTurns - h; if (left > r.longest) r.longest = left }
    }
    local out = []
    foreach (rc, r in by) out.append(r)
    out.sort(@(a, b) b.towns <=> a.towns)
    return out
}
local function drawScreen(a) {
    local k = K(), me = playerFaction()
    if (me == null) { k.label("No player faction.", a.x, a.y, a.w, 30, 15, k.C.muted, -1); return }
    if (ui.rows == null || ui.rowsTurn != turn()) { ui.rows = buildRows(me); ui.rowsTurn = turn() }
    local x = a.x, y = a.y, w = a.w, h = a.h, c = cultureOf(me)
    k.text("The peoples of your realm", x, y, 19, k.C.gold, true)
    k.para("Each people keeps its own ways in its own lands: an ethos and traditions that shape its towns, and a regiment raised from its sons. Peoples outside your culture resent your rule until you have held their towns for twenty years.",
        x, y + 30, w, 48, 13, k.C.muted)
    local top = y + 86, rowH = 118, listH = h - 90
    if (ui.rows.len() == 0) { k.para("You rule no settled lands.", x, top, w, 30, 14, k.C.muted); return }
    local first = k.scrolled("peoples", x, top, w, listH, ui.rows.len(), rowH)
    for (local i = first; i < ui.rows.len() && (i - first + 1) * rowH <= listH; i++) {
        local r = ui.rows[i], d = RC[r.rc], cy = top + (i - first) * rowH, cw = w - 34
        local home = d.family == c
        k.card(x, cy, cw, rowH - 8, false)
        k.label(d.name, x + 14, cy + 6, 340, 26, 17, k.C.gold, -1, true)
        k.label(r.towns + (r.towns == 1 ? " town" : " towns"), x + cw - 260, cy + 6, 120, 26, 14, k.C.body, 1)
        k.label(home ? "at home under you" : (r.unsettled == 0 ? "settled under your rule" : r.unsettled + " restless, " + ((r.longest + 3) / 4) + " years more"),
            x + cw - 136, cy + 6, 126, 26, 12, home || r.unsettled == 0 ? k.C.good : k.C.warn, 1)
        if (("desc" in d) && d.desc != "") k.label(d.desc, x + 14, cy + 32, cw - 28, 22, 13, k.C.muted, -1)
        k.label(d.ethos + (d.traditions != "" ? ".  " + d.traditions : ""), x + 14, cy + 56, cw - 28, 22, 13, k.C.body, -1)
        k.label("Brings " + d.effects + (d.regiment != "" ? ".  Regiment: " + d.regiment : ""), x + 14, cy + 80, cw - 28, 22, 12, k.C.muted, -1)
    }
}
try {
    ::dlvaUI.kit.register({ id = "peoples", name = "Peoples", title = "Peoples of the Realm", subtitle = "Regional peoples, traditions, and mood", order = 6, icon = "tab_realm",
        tip = "The regional peoples you rule, their traditions and their mood", draw = drawScreen })
} catch (e) { log("panel kit unavailable: " + e) }

function dlva_peoples_toggle() { try { return ::dlvaUI.kit.toggle("peoples") } catch (e) { return false } }
function dlva_peoples_probe() {
    local me = playerFaction()
    log("player " + S(fname(me)) + " culture " + S(cultureOf(me)))
    foreach (r in buildRows(me)) log(r.rc + ": " + r.towns + " towns, " + r.unsettled + " restless")
    return "see system.log.txt"
}
log("loaded")
