// ============================================================================
// dlva/panels/regional_cultures.nut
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
//   ::dlvaGame (dlva/game_core.nut)
//   ::dlvaUI
//
// Culture depth - the peoples of the realm  M2EX squi
// module in <game>\script\modules\. The tables below were generated;
// here you edit them directly.
//
// Each regional culture carries an ethos and up to three traditions,
// applied as building effects in its own regions (EDB, core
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
    try { return ::dlvaGame.turnsPerYear() } catch (e) {}
    return 2
}
local DLVA_TPY = dlvaTpy()
local function T4(n) { local v = (n * DLVA_TPY + 2) / 4; return v < 1 ? 1 : v }
local P = "[PEOPLES] "
local function log(m) { try { println(P + m) } catch (e) {} }
local function S(v) { try { return v == null ? "" : v.tostring() } catch (e) { return "" } }
local CFG = { clashTurns = T4(80), clashTurmoil = 1 }   // 20 years

// ======================================================================== MODDER DATA
// REGION_RC: region (as named in descr_regions.txt) -> the people who live there (a key of RC). A region with
// no row has no regional culture. The rows below use the base game's grand campaign.
local REGION_RC = {
    ["London_Province"] = "english",
    ["Nottingham_Province"] = "english",
    ["York_Province"] = "english",
    ["Dublin_Province"] = "celtic",
    ["Caernarvon_Province"] = "celtic",
    ["Inverness_Province"] = "celtic",
    ["Edinburgh_Province"] = "celtic",
    ["Oslo_Province"] = "norse",
    ["Stockholm_Province"] = "norse",
    ["Arhus_Province"] = "norse",
    ["Leon_Province"] = "castilian",
    ["Toledo_Province"] = "castilian",
    ["Pamplona_Province"] = "castilian",
    ["Zaragoza_Province"] = "castilian",
    ["Lisbon_Province"] = "castilian",
    ["Cordoba_Province"] = "andalusian",
    ["Granada_Province"] = "andalusian",
    ["Valencia_Province"] = "andalusian",
    ["Novgorod_Province"] = "rus",
    ["Smolensk_Province"] = "rus",
    ["Kiev_Province"] = "rus",
    ["Moscow_Province"] = "rus",
    ["Ryazan_Province"] = "rus",
    ["Constantinople_Province"] = "roman",
    ["Nicaea_Province"] = "roman",
    ["Thessalonica_Province"] = "roman",
    ["Corinth_Province"] = "roman",
    ["Smyrna_Province"] = "roman",
    ["Trebizond_Province"] = "roman",
    ["Antioch_Province"] = "levantine",
    ["Aleppo_Province"] = "levantine",
    ["Damascus_Province"] = "levantine",
    ["Acre_Province"] = "levantine",
    ["Jerusalem_Province"] = "levantine",
    ["Gaza_Province"] = "levantine",
    ["Tenochtitlan_Province"] = "nahua",
    ["Tlaxcala_Province"] = "nahua",
    ["Cholula_Province"] = "nahua",
    // Add your own rows in the same shape.
}
// RC: one row per people. family = the culture of descr_cultures.txt it belongs to (a ruler of that culture is at
// home there and sees no unrest); regiment = a unit of export_descr_unit.txt, named in the window; ethos,
// traditions and effects are the text shown. The script does not grant the effects: give them in
// export_descr_buildings.txt, gated on a hidden resource you place in the same regions.
local RC = {
    english = { name = "English", ethos = "Bureaucratic", traditions = "Chivalry, Castle keepers, Longbow competitions", effects = "law and order, cheaper stone building, seasoned archer recruits", regiment = "Longbowmen", family = "northern_european", desc = "Anglo-Norman lords over English shires, wool towns and the common law of the king's courts." },
    celtic = { name = "Gaelic and Brythonic", ethos = "Courtly", traditions = "Pastoralists, Monastic communities, Clan levies", effects = "contentment, healthier towns, stronger faith", regiment = "Irish Kerns", family = "northern_european", desc = "Clans of Ireland, Wales and the Highlands, ruled by kin, bards and old law, keen to raid." },
    norse = { name = "Norse", ethos = "Bellicose", traditions = "Seafarers, Things and assemblies, Coastal raiders", effects = "trade income, cheaper ships, seasoned infantry recruits", regiment = "Viking Raiders", family = "northern_european", desc = "Farmers, traders and raiders of the fjords and the Baltic shore, free men who speak at the thing." },
    castilian = { name = "Iberian Christian", ethos = "Stoic", traditions = "Frontier settlers, Military orders, Transhumance", effects = "faster growth, seasoned cavalry recruits, cheaper walls", regiment = "Jinetes", family = "southern_european", desc = "Frontier kingdoms of the north, pushing their herds and their charters south with every generation." },
    andalusian = { name = "Andalusian", ethos = "Courtly", traditions = "Irrigated gardens, Houses of learning, Silk and leather workers", effects = "farm income, trade income, contentment", regiment = "Granadine Jinetes", family = "middle_eastern", desc = "Cities of gardens, scholars and craftsmen, ruled by emirs who pay for peace or for African armies." },
    rus = { name = "Rus", ethos = "Communal", traditions = "River traders, Boyar councils, Forest clearers", effects = "trade income, law and order, faster growth", regiment = "Boyar Sons", family = "eastern_european", desc = "Princes and their retinues along the great rivers, with merchant towns that answer to their own assemblies." },
    roman = { name = "Roman", ethos = "Bureaucratic", traditions = "Imperial offices, Themes, Icon painters", effects = "law and order, tax income, stronger faith", regiment = "Varangian Guard", family = "greek", desc = "The Greek-speaking heirs of Rome: an emperor, a civil service and soldier-farmers on the land." },
    levantine = { name = "Levantine", ethos = "Egalitarian", traditions = "Caravan cities, Many faiths, Fortified hill towns", effects = "trade income, healthier towns, cheaper walls", regiment = "Mamluks", family = "middle_eastern", desc = "Old trading cities between desert and sea, used to many faiths and to a new master every century." },
    nahua = { name = "Nahua", ethos = "Spiritual", traditions = "Chinampa farming, Flower wars, Tribute lists", effects = "farm income, seasoned infantry recruits, stronger faith", regiment = "Jaguar Warriors", family = "mesoamerican", desc = "City states of the high valley, bound by tribute, markets and wars fought for captives." },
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
local function addTurmoil(st, n) { try { ::dlvaGame.addUnrest(st, n) } catch (e) {} }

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
        k.label(r.towns + (r.towns == 1 ? " town" : " towns"), x + cw - 330, cy + 6, 120, 26, 14, k.C.body, 1)
        k.label(home ? "at home under you" : (r.unsettled == 0 ? "settled under your rule" : r.unsettled + " restless, " + ((r.longest + 3) / 4) + " years more"),
            x + cw - 206, cy + 6, 196, 26, 12, home || r.unsettled == 0 ? k.C.good : k.C.warn, 1)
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

// Console commands and calls from other modules: a plain `function` is local to this file, so name them at the root.
::dlva_peoples_toggle <- dlva_peoples_toggle
::dlva_peoples_probe <- dlva_peoples_probe
