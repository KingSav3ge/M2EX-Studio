// ============================================================================
// dlva/panels/prestige_victories.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Prestige victories on top of descr_win_conditions (the engine has no scripted 'you win'): hegemony
// share of a macro-region, holy cities, faith leadership, trade hubs, imperial crowns, endurance; paid
// once, trait on the leader, panel.
//
// SETTINGS
//   HEG/HUBS/CROWNS tables, CFG turns, trait names.
//
// NEEDS
//   ::dlvaGame (dlva/game_core.nut)
//   ::dlvaUI, ::dlvaVictoriesVolatile, ::persistent.dlvaFaiths, ::persistent.dlvaVictories
//
// Victories - prestige victories beyond descr_win_conditions.
// M2EX squi module: lives in <game>\script\modules\ and is required by
// script\main.nut once the campaign map is up. The
// tables below were generated from data files; here you edit them directly.
//
// The engine has no scripted "you win", so these are prestige victories: each is
// won once per faction, announced (popup for the player, news for all), paid
// once in florins, recorded in the save, and its title trait sits on whoever
// leads the faction now.
//
// Hegemony:   own HEG.share of the settlements of a macro-region (at least HEG.min).
// Holy cities: hold every holy city of your faith for CFG.holyTurns turns.
// Faith leadership: hold your faith's leader seat (faith_leaders_and_holy_wars module) for
//             CFG.faithTurns turns.
// Trade:      hold HUBS.min trade hubs and keep HUBS.money florins for HUBS.turns turns.
// Crowns:     hold every region of an imperial crown.
// Endurance:  still holding land in the year CFG.enduranceYear.
//
// Screen: the crown medallion on the right edge of the campaign map, or console
//         sq ::dlva_victories_toggle().  Probe: sq ::dlva_victories_probe()
// Log lines start with "[VICTORY]". Save state: ::persistent.dlvaVictories.
// ============================================================================

// Turn counts in this file are written for 4 turns a year; T4(n) gives the same span of years at
// your campaign's own rate (from the descr_strat timescale; 2 when it cannot be read).
local function dlvaTpy() {
    try { return ::dlvaGame.turnsPerYear() } catch (e) {}
    return 2
}
local DLVA_TPY = dlvaTpy()
local function T4(n) { local v = (n * DLVA_TPY + 2) / 4; return v < 1 ? 1 : v }
local P = "[VICTORY] "
local function log(m) { try { println(P + m) } catch (e) {} }
local function S(v) { try { return v == null ? "" : v.tostring() } catch (e) { return "" } }
local ui = { canvas = 0, open = false, tab = 0, font = null, title = null, toast = null, toastFrames = 0, pending = null, scroll = 0 }

// ---------------------------------------------------------------- settings
local CFG = {
    holyTurns = T4(8),          // 2 years
    faithTurns = T4(40),        // 10 years
    enduranceYear = 1300,       // "Survivor of the Age": still holding land in this year
    enduranceTurn = 480,        // used only when the campaign's year cannot be read
    eventPicture = "points",    // eventpics token for the popup
    reward = { hegemony = 5000, holy = 3000, faith = 4000, trade = 5000, crown = 8000, endurance = 2000 },
}

// ======================================================================== MODDER DATA
// Region names are those of descr_regions.txt. The rows below are the base game's grand campaign.
// Hegemony: a realm that owns HEG.share of a macro-region's regions (and at least HEG.min) wins its title.
local HEG = { share = 0.75, min = 4 }
local MACRO = {
    british_isles = { name = "British Isles", title = "King of the Isles", regions = ["Inverness_Province", "Edinburgh_Province", "York_Province", "Nottingham_Province", "London_Province", "Caernarvon_Province", "Dublin_Province"] },
    iberia = { name = "Iberia", title = "Lord of all Spain", regions = ["Leon_Province", "Toledo_Province", "Pamplona_Province", "Zaragoza_Province", "Lisbon_Province", "Cordoba_Province", "Valencia_Province", "Granada_Province"] },
    italy = { name = "Italy", title = "King of Italy", regions = ["Milan_Province", "Venice_Province", "Genoa_Province", "Bologna_Province", "Florence_Province", "Roman_Province", "Naples_Province", "Palermo_Province", "Cagliari_Province", "Ajaccio_Province"] },
    levant = { name = "the Levant", title = "Lord of the Levant", regions = ["Antioch_Province", "Aleppo_Province", "Edessa_Province", "Damascus_Province", "Acre_Province", "Jerusalem_Province", "Gaza_Province"] },
    // Add your own rows in the same shape.
}
// Crowns: hold every region of a row to take its title.
local CROWNS = {
    roman_restoration = { title = "Restorer of the Roman Empire", regions = ["Roman_Province", "Constantinople_Province"] },
    emperor_west = { title = "Emperor of the West", regions = ["Roman_Province", "Frankfurt_Province", "Milan_Province"] },
    caliphate_restored = { title = "Restorer of the Caliphate", regions = ["Baghdad_Province", "Cairo_Province", "Damascus_Province", "Jedda_Province"] },
    north_sea = { title = "Emperor of the North Sea", regions = ["London_Province", "Arhus_Province", "Oslo_Province"] },
    two_seas = { title = "Lord of the Two Seas", regions = ["Venice_Province", "Constantinople_Province", "Alexandria_Province"] },
    all_rus = { title = "Tsar of all the Rus", regions = ["Kiev_Province", "Novgorod_Province", "Moscow_Province"] },
    imperator_hispaniae = { title = "Imperator totius Hispaniae", regions = ["Toledo_Province", "Leon_Province", "Zaragoza_Province", "Lisbon_Province", "Cordoba_Province"] },
    maghreb_caliph = { title = "Caliph of the West", regions = ["Marrakesh_Province", "Algiers_Province", "Tunis_Province", "Cordoba_Province"] },
    outremer = { title = "King of Jerusalem and Egypt", regions = ["Jerusalem_Province", "Acre_Province", "Cairo_Province", "Alexandria_Province"] },
}
// Trade: hold HUBS.min of these trading cities with HUBS.money florins for HUBS.turns turns.
local HUBS = { min = 6, money = 40000, turns = 8, regions = ["Constantinople_Province", "Alexandria_Province", "Venice_Province", "Genoa_Province", "Acre_Province", "Caffa_Province", "Bruges_Province", "Antwerp_Province", "London_Province", "Hamburg_Province", "Novgorod_Province", "Baghdad_Province", "Cairo_Province", "Tunis_Province", "Palermo_Province", "Lisbon_Province"] }
// Holy cities by faith (the names of descr_religions.txt). Keep it the same as the holy lists of
// faith_leaders_and_holy_wars.nut if you use that panel too.
local HOLY = {
    catholic = ["Jerusalem_Province", "Roman_Province", "Antioch_Province", "Alexandria_Province"],
    islam = ["Jedda_Province", "Jerusalem_Province", "Damascus_Province"],
    orthodox = ["Constantinople_Province", "Jerusalem_Province", "Antioch_Province", "Alexandria_Province"],
    pagan = ["Tenochtitlan_Province", "Cholula_Province"],
}

// ---------------------------------------------------------------- state
local function store() {
    try {
        if (!("dlvaVictories" in ::persistent)) ::persistent.dlvaVictories <- { won = {}, streak = {}, lastTurn = -1, news = [] }
        local s = ::persistent.dlvaVictories
        foreach (k in ["won", "streak"]) if (!(k in s)) s[k] <- {}
        if (!("news" in s)) s.news <- []
        if (!("lastTurn" in s)) s.lastTurn <- -1
        return s
    } catch (e) { log("persistent unavailable: " + e) }
    if (!("dlvaVictoriesVolatile" in getroottable())) ::dlvaVictoriesVolatile <- { won = {}, streak = {}, lastTurn = -1, news = [] }
    return ::dlvaVictoriesVolatile
}
// The campaign's year, and the year it began; null / the first year seen when the engine cannot say.
local function yearNow() {
    try { local y = ::Campaign.current().year; if (y != null && y > 0) return y.tointeger() } catch (e) {}
    return null
}
local function startYear() {
    try { local y = ::Campaign.current().startYear; if (y != null && y > 0) return y.tointeger() } catch (e) {}
    local s = store()
    if (!("year0" in s)) { local y = yearNow(); if (y == null) return 0; s.year0 <- y }
    return s.year0
}
local function news(text) {
    local s = store()
    s.news.insert(0, text)
    while (s.news.len() > 40) s.news.pop()
    log(text)
}

// ---------------------------------------------------------------- game access
function dlva_victories_turn() {
    try { return ::game.turnNumber() } catch (e) {}
    try { return ::Campaign.current().turnNumber } catch (e) {}
    return 0
}
local function factions() {
    local out = []
    try {
        local n = ::game.factionCount()
        for (local i = 0; i < n; i++) { local f = ::game.faction(i); if (f != null) out.append(f) }
    } catch (e) {}
    return out
}
local function fname(f) { try { return f.name } catch (e) { return null } }
local function alive(f) {
    if (f == null) return false
    try { if (!f.valid) return false } catch (e) {}
    try { if (f.isDead) return false } catch (e) {}
    try { return f.settlementCount > 0 } catch (e) {}
    return true
}
local function isPlayer(f) { try { return f.isPlayerControlled == 1 || f.isPlayerControlled == true } catch (e) { return false } }
local function faithOf(f) {
    if (f == null) return null
    { local n = ::dlvaGame.creedOf(f); if (n != null) return n }   // the faith on Medieval II; the belief, else the culture, on Rome
    return null
}
local function playerFaction() {
    try { local f = ::game.localFaction(); if (f != null) return f } catch (e) {}
    foreach (f in factions()) if (isPlayer(f)) return f
    return null
}
local function displayName(f) {
    local n = fname(f)
    try { local t = f.displayName; if (t != null && t != "") return t } catch (e) {}
    try { local t = ::game.stratText(n.toupper()); if (t != null && t != "") return t } catch (e) {}
    return n
}
local function shownName(n) { foreach (f in factions()) if (fname(f) == n) return displayName(f); return n }
local function money(f) { try { return f.money } catch (e) { return 0 } }
local function console(verb, rest) {
    // The console answers with text, never true or false: log it. Callers confirm the result in the game state.
    try { local m = ::game.runConsoleCommand(verb, rest); if (m != null && m != "") log(verb + " " + rest + ": " + m); return true } catch (e) {}
    try { return ::game.runScriptCommand("console_command", verb + " " + rest) != false } catch (e) {}
    return false
}
local function addMoney(f, amount) {
    try { local n = f.money + amount; f.money = n; if (f.money == n) return } catch (e) {}
    console("add_money", fname(f) + " " + amount)
}

// region name -> owner name, rebuilt once per turn
local OWN = { map = {} }   // table field, so closures see the rebuilt map
local function scanOwners() {
    local owners = {}
    try {
        local n = ::stratMap.regionCount()
        for (local i = 0; i < n; i++) {
            local r = ::stratMap.region(i)
            if (r == null) continue
            local nm = null, o = null
            try { nm = r.name } catch (e) {}
            if (nm == null) continue
            local s = null
            try { s = r.settlement } catch (e) {}
            if (s == null) try { s = r.settlementAt(0) } catch (e) {}
            if (s != null) try { o = s.owner } catch (e) {}
            if (o == null) try { o = r.faction } catch (e) {}
            owners[nm] <- fname(o)
        }
    } catch (e) { log("region scan failed: " + e) }
    OWN.map = owners
}
local function ownerOf(region) { return (region in OWN.map) ? OWN.map[region] : null }
local function countHeld(list, fn) { local c = 0; foreach (r in list) if (ownerOf(r) == fn) c++; return c }

// ---------------------------------------------------------------- awards
local function wonTable(fn) { local s = store(); if (!(fn in s.won)) s.won[fn] <- {}; return s.won[fn] }
local function hasWon(fn, key) { return key in wonTable(fn) }
local function streak(fn, key, ok) {
    local s = store(), k = fn + "|" + key
    if (!ok) { if (k in s.streak) s.streak.$rawdelete(k); return 0 }
    s.streak[k] <- ((k in s.streak) ? s.streak[k] : 0) + 1
    return s.streak[k]
}
// Titles a realm already holds when the campaign begins are inherited: recorded (and their traits
// given) without florins, popups or chronicle lines, so turn 1 is not a shower of victories.
local SEED = { on = false, names = {} }
local function award(f, key, kind, title, body) {
    local fn = fname(f)
    if (fn == null || hasWon(fn, key)) return
    if (SEED.on) {
        wonTable(fn)[key] <- { kind = kind, title = title, turn = dlva_victories_turn(), inherited = true }
        if (!(fn in SEED.names)) SEED.names[fn] <- []
        SEED.names[fn].append(title)
        return
    }
    wonTable(fn)[key] <- { kind = kind, title = title, turn = dlva_victories_turn() }
    local amount = (kind in CFG.reward) ? CFG.reward[kind] : 0
    if (amount > 0) addMoney(f, amount)
    news(displayName(f) + ": " + title + ".")
    if (isPlayer(f)) {
        local text = body + (amount > 0 ? ("\n\nThe treasury receives " + amount + " florins.") : "")
        local shown = false
        try { if ("showHistoricEvent" in ::game) shown = ::game.showHistoricEvent(CFG.eventPicture, title, text) } catch (e) { log("popup failed: " + e) }
        try { ::dlvaUI.kit.toast("Victory: " + title, 600) } catch (e) {}
    }
}

// trait per kind on the current faction leader; level by number of wins of that kind
local TRAIT = { hegemony = "DLVA_Hegemon", holy = "DLVA_HolyCitiesKeeper", faith = "DLVA_FaithSteward",
                trade = "DLVA_MerchantPrince", crown = "DLVA_ImperialCrown", endurance = "DLVA_Enduring" }
local TRAIT_MAX = { hegemony = 3, holy = 1, faith = 1, trade = 1, crown = 2, endurance = 1 }
local function setTrait(rec, trait, level) {
    if (rec == null) return
    local cur = 0
    try { cur = rec.traitLevel(trait) } catch (e) {}
    if (cur == level) return
    try {
        if (level <= 0) rec.removeTrait(trait)
        else rec.addTrait(trait, level)
    } catch (e) { log("trait " + trait + " " + level + " failed: " + e) }
}
local function applyTraits(f) {
    local fn = fname(f), counts = {}
    foreach (k, v in wonTable(fn)) counts[v.kind] <- ((v.kind in counts) ? counts[v.kind] : 0) + 1
    local leaderRec = null
    try { leaderRec = f.leader } catch (e) {}
    try {
        for (local i = 0; i < f.characterRecordCount; i++) {
            local rec = f.characterRecord(i)
            if (rec == null) continue
            try { if (!rec.valid) continue } catch (e) {}
            local isL = false
            try { isL = rec.isLeader() == true } catch (e) { try { isL = leaderRec != null && rec.index == leaderRec.index } catch (e2) {} }   // isFactionLeader does not exist
            foreach (kind, trait in TRAIT) {
                local n = (kind in counts) ? counts[kind] : 0
                local lvl = 0
                if (isL && n > 0) {
                    if (kind == "hegemony") lvl = n >= 4 ? 3 : (n >= 2 ? 2 : 1)
                    else if (kind == "crown") lvl = n >= 2 ? 2 : 1
                    else lvl = 1
                    if (lvl > TRAIT_MAX[kind]) lvl = TRAIT_MAX[kind]
                }
                setTrait(rec, trait, lvl)
            }
        }
    } catch (e) { log("traits for " + fn + " failed: " + e) }
}

// ---------------------------------------------------------------- checks
local function checkFaction(f, t) {
    local fn = fname(f)
    // hegemony
    foreach (key, m in MACRO) {
        local held = countHeld(m.regions, fn)
        local need = (m.regions.len() * HEG.share + 0.999).tointeger()
        if (need < HEG.min) need = HEG.min
        if (need > m.regions.len()) need = m.regions.len()
        if (held >= need)
            award(f, "heg_" + key, "hegemony", m.title + " (" + m.name + ")",
                  "Your banners fly over " + held + " of the " + m.regions.len() + " settlements of " + m.name + ". Chroniclers now name your ruler " + m.title + ".")
    }
    // holy cities of your faith
    local faith = faithOf(f)
    if (faith != null && (faith in HOLY)) {
        local list = HOLY[faith]
        local all = list.len() > 0 && countHeld(list, fn) == list.len()
        if (streak(fn, "holy", all) >= CFG.holyTurns)
            award(f, "holy_" + faith, "holy", "Keeper of the Holy Cities",
                  "Every holy city of your faith has stood under your protection for " + CFG.holyTurns + " turns. Pilgrims bless your name.")
    }
    // faith leadership (faith_leaders_and_holy_wars module)
    local lead = false
    try {
        local fs = ::persistent.dlvaFaiths
        if (faith != null && (faith in fs.leaders) && fs.leaders[faith].faction == fn) lead = true
    } catch (e) {}
    if (streak(fn, "faith", lead) >= CFG.faithTurns)
        award(f, "faith_" + S(faith), "faith", "Steward of the Faith",
              "For ten years your realm has held the leading seat of your faith. Its office and its faithful are bound to your house.")
    // trade
    local hubs = countHeld(HUBS.regions, fn)
    local rich = hubs >= HUBS.min && money(f) >= HUBS.money
    if (streak(fn, "trade", rich) >= HUBS.turns)
        award(f, "trade", "trade", "Master of the Trade Routes",
              "You hold " + hubs + " of the great trading cities and your treasury overflows. Merchants from three continents bargain in your coin.")
    // crowns
    foreach (key, c in CROWNS) {
        if (c.regions.len() > 0 && countHeld(c.regions, fn) == c.regions.len())
            award(f, "crown_" + key, "crown", c.title,
                  "Every seat of this crown is yours. Your ruler takes the style " + c.title + ".")
    }
    // endurance
    local yr = yearNow()
    if (yr != null ? yr >= CFG.enduranceYear : t >= CFG.enduranceTurn)
        award(f, "endurance", "endurance", "Survivor of the Age",
              "The year " + CFG.enduranceYear + " finds your realm still standing, when so many others have fallen.")
}

local function onTurn() {
    local s = store(), t = dlva_victories_turn()
    if (s.lastTurn == t) return
    s.lastTurn = t
    scanOwners()
    SEED.on = !("seeded" in s); SEED.names = {}
    foreach (f in factions()) {
        if (!alive(f)) continue
        local fn = fname(f)
        if (fn == null || fn == "slave") continue
        try { checkFaction(f, t); applyTraits(f) } catch (e) { log("check " + S(fn) + " failed: " + e) }
    }
    if (SEED.on) {
        s.seeded <- t; SEED.on = false
        local n = 0; foreach (fn, l in SEED.names) n += l.len()
        log("inherited at the start: " + n + " titles held by " + SEED.names.len() + " realms")
        local me = playerFaction()
        if (me != null && (fname(me) in SEED.names)) {
            local l = SEED.names[fname(me)], line = ""
            foreach (i, x in l) line += (i > 0 ? ", " : "") + x
            news(displayName(me) + " begins the age holding: " + line + ".")
        }
    }
}
::events.on("FactionTurnStart", function(e) { try { if (isPlayer(e.faction)) onTurn() } catch (x) { onTurn() } })
::events.on("turnChanged", @(...) onTurn())

// ---------------------------------------------------------------- progress for the screen
local function frac(a, b) { if (b <= 0) return 1.0; local v = a.tofloat() / b; return v > 1 ? 1.0 : (v < 0 ? 0.0 : v) }
local function progress(f) {
    local fn = fname(f), rows = []
    foreach (key, m in MACRO) {
        local held = countHeld(m.regions, fn)
        if (held == 0 && !hasWon(fn, "heg_" + key)) continue
        local need = (m.regions.len() * HEG.share + 0.999).tointeger()
        if (need < HEG.min) need = HEG.min
        if (need > m.regions.len()) need = m.regions.len()
        rows.append({ won = hasWon(fn, "heg_" + key), kind = "hegemony", label = m.title, sub = "Hold most of " + m.name,
                      value = held + " / " + need + " settlements", frac = frac(held, need), sort = need - held,
                      tip = "Hegemony: hold " + need + " of the " + m.regions.len() + " settlements of " + m.name + ". Reward " + CFG.reward.hegemony + " florins." })
    }
    foreach (key, c in CROWNS) {
        local held = countHeld(c.regions, fn)
        if (held == 0 && !hasWon(fn, "crown_" + key)) continue
        rows.append({ won = hasWon(fn, "crown_" + key), kind = "crown", label = c.title, sub = "Hold every seat of the crown",
                      value = held + " / " + c.regions.len() + " seats", frac = frac(held, c.regions.len()), sort = c.regions.len() - held,
                      tip = "Crown: hold all " + c.regions.len() + " seats. Reward " + CFG.reward.crown + " florins." })
    }
    local faith = faithOf(f), st = store().streak
    if (faith != null && (faith in HOLY)) {
        local k = fn + "|holy", held = countHeld(HOLY[faith], fn), turns = (k in st) ? st[k] : 0
        rows.append({ won = hasWon(fn, "holy_" + faith), kind = "holy", faith = faith, label = "Keeper of the Holy Cities", sub = "Hold every holy city of your faith",
                      value = held + " / " + HOLY[faith].len() + " cities, " + turns + " / " + CFG.holyTurns + " turns",
                      frac = held < HOLY[faith].len() ? frac(held, HOLY[faith].len()) * 0.5 : 0.5 + frac(turns, CFG.holyTurns) * 0.5, sort = 50,
                      tip = "Hold all " + HOLY[faith].len() + " holy cities for " + CFG.holyTurns + " turns in a row. Reward " + CFG.reward.holy + " florins." })
    }
    local kf = fn + "|faith", kt = fn + "|trade"
    local ft = (kf in st) ? st[kf] : 0, tt = (kt in st) ? st[kt] : 0, hubs = countHeld(HUBS.regions, fn), cash = money(f)
    rows.append({ won = hasWon(fn, "faith_" + S(faith)), kind = "faith", faith = faith, label = "Steward of the Faith", sub = "Lead your faith for ten years",
                  value = ft + " / " + CFG.faithTurns + " turns as faith leader", frac = frac(ft, CFG.faithTurns), sort = 60,
                  tip = "Hold your faith's leading seat for " + CFG.faithTurns + " turns in a row. Reward " + CFG.reward.faith + " florins." })
    rows.append({ won = hasWon(fn, "trade"), kind = "trade", label = "Master of the Trade Routes", sub = "Hold the great markets with a full treasury",
                  value = hubs + " / " + HUBS.min + " hubs, " + cash + " / " + HUBS.money + " florins, " + tt + " / " + HUBS.turns + " turns",
                  frac = (frac(hubs, HUBS.min) + frac(cash, HUBS.money) + frac(tt, HUBS.turns)) / 3.0, sort = 61,
                  tip = "Hold " + HUBS.min + " trading cities with " + HUBS.money + " florins for " + HUBS.turns + " turns. Reward " + CFG.reward.trade + " florins." })
    local now = dlva_victories_turn()
    local yr = yearNow(), y0 = startYear()
    rows.append({ won = hasWon(fn, "endurance"), kind = "endurance", label = "Survivor of the Age", sub = "Still stand in the year " + CFG.enduranceYear,
                  value = yr != null ? "year " + yr + " / " + CFG.enduranceYear : "turn " + now + " / " + CFG.enduranceTurn,
                  frac = yr != null ? frac(yr - y0, CFG.enduranceYear - y0) : frac(now, CFG.enduranceTurn), sort = 99,
                  tip = "Hold land until the year " + CFG.enduranceYear + ". Reward " + CFG.reward.endurance + " florins." })
    rows.sort(function(a, b) { if (a.won != b.won) return a.won ? -1 : 1; return a.sort <=> b.sort })
    return rows
}

// ---------------------------------------------------------------- screen (Religious War kit, ::dlvaUI.kit)
local function K() { return ::dlvaUI.kit }
local function act(fn) { try { K().pending.append(fn) } catch (e) { try { fn() } catch (x) { log("action failed: " + x) } } }
local function iconFor(r) {
    local k = K()
    if (r.kind == "holy" || r.kind == "faith") return k.faithIcon(("faith" in r) ? r.faith : null)
    if (r.kind == "trade") return "tab_realm"
    return "tab_victories"
}
local function drawMine(a, me) {
    local k = K(), x = a.x, y = a.y, w = a.w, h = a.h
    local rows = progress(me), won = 0
    foreach (r in rows) if (r.won) won++
    k.label(won + " of " + rows.len() + " objectives won", x + w - 360, y - 46, 360, 34, 16, won > 0 ? k.C.good : k.C.muted, 1)
    local rowH = 76
    local first = k.scrolled("vic_mine", x, y, w, h, rows.len(), rowH)
    for (local i = first; i < rows.len() && (i - first + 1) * rowH <= h; i++) {
        local r = rows[i], ry = y + (i - first) * rowH, rw = w - 34
        local hit = k.hover(x, ry, rw, rowH - 8, r.tip)
        k.card(x, ry, rw, rowH - 8, hit.hovered)
        k.image(iconFor(r), x + 8, ry + 6, 56, 56, r.won ? 0xFFFFFFFF : 0xFFB8AC98)
        k.label(r.label, x + 76, ry + 6, rw - 476, 28, 19, r.won ? k.C.gold : k.C.body, -1, true)
        k.label(r.sub, x + 76, ry + 36, rw - 476, 22, 14, k.C.muted, -1)
        if (r.won) {
            k.label("WON", x + rw - 380, ry + 6, 360, 28, 18, k.C.good, 1, true)
            k.bar(x + rw - 380, ry + 38, 360, 18, 1.0, k.C.good)
        } else {
            k.label(r.value, x + rw - 380, ry + 8, 360, 24, 13, k.C.body, 1)
            k.bar(x + rw - 380, ry + 38, 360, 18, r.frac, r.frac >= 0.75 ? k.C.warn : k.C.gold)
        }
    }
}
local function drawWorld(a) {
    local k = K(), x = a.x, y = a.y, w = a.w, h = a.h, s = store()
    local lw = w - 340
    k.text("Victories won", x, y, 18, k.C.gold, true)
    local list = []
    foreach (fn, tbl in s.won) {
        local titles = []
        foreach (kk, v in tbl) titles.append(v.title)
        if (titles.len() > 0) list.append({ fn = fn, titles = titles })
    }
    list.sort(function(p, q) { return q.titles.len() <=> p.titles.len() })
    if (list.len() == 0) k.para("No one has won a prestige victory yet. The age is young.", x, y + 34, lw, 40, 15, k.C.muted)
    local rowH = 84, top = y + 32, lh = h - 32
    local first = k.scrolled("vic_world", x, top, lw, lh, list.len(), rowH)
    for (local i = first; i < list.len() && (i - first + 1) * rowH <= lh; i++) {
        local e = list[i], ry = top + (i - first) * rowH, rw = lw - 34
        local line = ""; foreach (j, t in e.titles) line += (j > 0 ? ", " : "") + t
        local hit = k.hover(x, ry, rw, rowH - 8, line)
        k.card(x, ry, rw, rowH - 8, hit.hovered)
        k.image("tab_victories", x + 8, ry + 14, 44, 44)
        k.label(shownName(e.fn), x + 62, ry + 4, rw - 230, 26, 17, k.C.gold, -1, true)
        k.label(e.titles.len() + (e.titles.len() == 1 ? " victory" : " victories"), x + rw - 160, ry + 4, 150, 26, 13, k.C.muted, 1)
        k.para(line, x + 62, ry + 31, rw - 74, 39, 14)
    }
    local nx = x + lw + 16, nw = w - lw - 16
    k.card(nx, y, nw, h)
    k.label("Chronicle", nx, y + 8, nw, 30, 18, k.C.gold, 0, true)
    k.rule(nx + 20, y + 40, nw - 40)
    k.feed("vic_news", s.news, nx + 12, y + 60, nw - 24, h - 72)
}
local function drawScreen(a) {
    local k = K()
    local got = k.tabRow(["Your Realm", "The World"], a.x, a.y, ui.tab, 200, 34,
        ["Every victory in reach and how near you are", "Who has won what, and the chronicle"])
    if (got >= 0) act(function() { ui.tab = got })
    local b = { x = a.x, y = a.y + 50, w = a.w, h = a.h - 50 }
    if (ui.tab == 0) { local me = playerFaction(); if (me != null) drawMine(b, me) }
    else drawWorld(b)
}
try {
    ::dlvaUI.kit.register({ id = "victories", name = "Victories", title = "Victories of the Age", subtitle = "Prestige objectives and campaign achievements", order = 2, icon = "tab_victories",
        tip = "Victories: hegemonies, crowns, holy cities, trade and survival", draw = drawScreen })
} catch (e) { log("panel kit unavailable: " + e) }

// ---------------------------------------------------------------- console helpers
function dlva_victories_toggle() { try { return ::dlvaUI.kit.toggle("victories") } catch (e) { return false } }
function dlva_victories_probe() {
    scanOwners()
    local missing = 0
    foreach (key, m in MACRO) foreach (r in m.regions) if (!(r in OWN.map)) { missing++; if (missing < 20) log("macro " + key + ": region " + r + " NOT FOUND") }
    foreach (key, c in CROWNS) foreach (r in c.regions) if (!(r in OWN.map)) log("crown " + key + ": region " + r + " NOT FOUND")
    foreach (r in HUBS.regions) if (!(r in OWN.map)) log("hub " + r + " NOT FOUND")
    log("regions scanned " + OWN.map.len() + ", macro regions missing " + missing)
    local me = playerFaction()
    if (me != null) foreach (row in progress(me)) log((row.won ? "WON " : "") + row.label + ": " + row.value)
    return "see system.log.txt"
}
function dlva_victories_force_turn() { store().lastTurn = -1; onTurn() }
log("loaded")

// Console commands and calls from other modules: a plain `function` is local to this file, so name them at the root.
::dlva_victories_turn <- dlva_victories_turn
::dlva_victories_toggle <- dlva_victories_toggle
::dlva_victories_probe <- dlva_victories_probe
::dlva_victories_force_turn <- dlva_victories_force_turn
