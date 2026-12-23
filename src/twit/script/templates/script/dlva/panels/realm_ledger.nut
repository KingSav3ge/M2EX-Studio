// ============================================================================
// dlva/panels/realm_ledger.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// A sortable table of every town and a treasury page with this turn and last turn. Read-only.
//
// SETTINGS
//   COLS, IN and OUT. Supply an icon named tab_ledger, or change the icon field.
//
// NEEDS
//   ::dlvaInc (01_event_engine), ::dlvaUI.kit (00_panel_kit)
//
// Realm Ledger - every town of the realm in one sortable table, and the treasury's
// income and costs for this turn and the last. Read-only: it changes nothing.
//
// Needs the panel kit (::dlvaUI.kit).
//   Press a column heading to sort, press it again to reverse. Press a town to go there.
// Console: sq ::dlva_ledger_status()   Log: "[LEDGER]".
// ============================================================================
local function K() { return ::dlvaUI.kit }
local function log(m) { try { println("[LEDGER] " + m) } catch (e) {} }
local function me() { try { return ::dlvaInc.player() } catch (e) { return null } }
local TAX = ["Low", "Normal", "High", "Very high"]
// key, heading, width, tip
local COLS = [
    ["name", "Town", 236, "Sort by name"],
    ["people", "People", 100, "Sort by population"],
    ["growth", "Growth", 92, "Population growth this turn, in percent"],
    ["order", "Order", 84, "Public order. Below 70 a town is close to revolt."],
    ["tax", "Tax", 92, "Tax level"],
    ["income", "Income", 100, "What the town earns this turn after its local costs"],
    ["men", "Garrison", 100, "Soldiers inside the walls"],
    ["upkeep", "Upkeep", 92, "Full upkeep of the garrison, before any free upkeep"],
    ["lord", "Governor", 130, "Who governs the town"]
]
local REFRESH = 90      // frames between readings: stats() is too dear to ask every frame
local view = { key = "income", down = true, rows = [], age = 0, owner = -1, told = false }

local function read(f) {
    local out = []
    for (local i = 0; i < f.settlementCount; i++) {
        local s = f.settlement(i)
        if (s == null) continue
        local r = { town = s, name = "?", people = 0, growth = 0.0, order = 0, tax = 0, income = 0, men = 0, upkeep = 0, lord = "", siege = false, capital = false }
        try { r.name = ::dlvaInc.townName(s); r.people = s.population; r.tax = s.taxLevel; r.siege = s.siegeCount > 0; r.capital = s.isCapital } catch (e) {}
        try { local n = s.stats(); if (n != null) { r.growth = n.populationGrowth; r.order = n.publicOrder; r.income = n.netIncome } }
        catch (e) { if (!view.told) { view.told = true; log("town figures: " + e) } }
        try {
            local a = s.army
            if (a != null) for (local j = 0; j < a.unitCount; j++) { local u = a.unit(j); if (u != null) { r.men += u.soldiers; r.upkeep += u.type.upkeep } }
        } catch (e) { if (!view.told) { view.told = true; log("garrison: " + e) } }
        try { local g = s.governor; if (g != null) r.lord = g.record.shortName } catch (e) {}
        out.append(r)
    }
    return out
}
local function order() {
    local key = view.key, way = view.down ? -1 : 1
    view.rows.sort(function(a, b) { local c = a[key] <=> b[key]; return c == 0 ? a.name <=> b.name : c * way })
}
local function refresh(f) {
    if (view.owner == f.id && view.age-- > 0) return
    view.owner = f.id; view.age = REFRESH
    view.rows = read(f)
    order()
}
local function one(v) {            // one decimal, with its sign
    local n = (v * 10 + (v < 0 ? -0.5 : 0.5)).tointeger(), m = n < 0 ? -n : n
    return (n < 0 ? "-" : "+") + (m / 10) + "." + (m % 10)
}
local function drawTowns(a) {
    local k = K(), f = me()
    if (f == null) return
    refresh(f)
    local rows = view.rows, people = 0, income = 0, men = 0, low = 0
    foreach (r in rows) { people += r.people; income += r.income; men += r.men; if (r.order < 70) low++ }
    k.label(rows.len() + " towns, " + people + " people, " + income + " florins a turn, " + men + " men in garrison" + (low > 0 ? ", " + low + " close to revolt" : ""),
        a.x, a.y, a.w, 26, 16, low > 0 ? k.C.warn : k.C.body, -1)
    local y = a.y + 34, x = a.x
    foreach (c in COLS) {
        local key = c[0]
        if (k.button(c[1], x, y, c[2] - 4, 30, true, c[3], view.key == key, "col" + key)) k.pending.append(function() {
            if (view.key == key) view.down = !view.down
            else { view.key = key; view.down = key != "name" && key != "lord" && key != "order" }
            order()
        })
        x += c[2]
    }
    y += 36
    local rowH = 32, h = a.y + a.h - y, first = k.scrolled("ledger", a.x, y, a.w, h, rows.len(), rowH)
    for (local n = first; n < rows.len() && (n - first + 1) * rowH <= h; n++) {
        local r = rows[n], yy = y + (n - first) * rowH, hit = k.hover(a.x, yy, a.w - 36, rowH - 3)
        k.card(a.x, yy, a.w - 36, rowH - 3, hit.hovered)
        local cells = [
            [r.name + (r.capital ? " (capital)" : "") + (r.siege ? ", besieged" : ""), r.siege ? k.C.bad : (r.capital ? k.C.gold : k.C.body)],
            ["" + r.people, k.C.body],
            [one(r.growth), r.growth < 0 ? k.C.bad : k.C.good],
            ["" + r.order, r.order < 70 ? k.C.bad : (r.order < 85 ? k.C.warn : k.C.good)],
            [r.tax >= 0 && r.tax < TAX.len() ? TAX[r.tax] : "-", k.C.muted],
            ["" + r.income, r.income < 0 ? k.C.bad : k.C.body],
            ["" + r.men, r.men == 0 ? k.C.warn : k.C.body],
            ["" + r.upkeep, k.C.muted],
            [r.lord == "" ? "none" : r.lord, r.lord == "" ? k.C.dim : k.C.body]
        ]
        local cx = a.x
        foreach (i, c in cells) { k.label(c[0], cx + 8, yy, COLS[i][2] - 12, rowH - 3, 14, c[1], i == 0 ? -1 : 0); cx += COLS[i][2] }
        if (hit.clicked) { local t = r.town; k.pending.append(function() { if (t.valid && ::stratMap.moveCamera(t.tileX, t.tileY)) K().close() }) }
    }
}

// ---------------------------------------------------------------- the treasury
local IN = [["taxesIncome", "Taxes"], ["farmingIncome", "Farms"], ["tradeIncome", "Trade"], ["merchantIncome", "Merchants"], ["miningIncome", "Mines"],
    ["kingsPurseIncome", "Crown lands"], ["tributesIncome", "Tribute received"], ["diplomacyIncome", "Diplomacy"], ["missionIncome", "Missions"],
    ["lootingIncome", "Plunder"], ["constructionIncome", "Buildings sold"]]
local OUT = [["upkeepExpense", "Army upkeep"], ["wagesExpense", "Wages"], ["recruitmentExpenseBuildings", "Recruitment"], ["recruitmentExpenseMercs", "Mercenaries"],
    ["constructionExpenseBuildings", "Building"], ["constructionExpenseField", "Forts and towers"], ["tributesExpense", "Tribute paid"], ["diplomacyExpense", "Diplomacy"],
    ["entertainmentExpense", "Entertainment"], ["disasterExpense", "Disasters"]]
local function amount(t, key) { if (t == null || !(key in t) || t[key] == null) return 0; local v = t[key].tointeger(); return v < 0 ? -v : v }
local function column(k, title, list, now, was, x, y, w, good) {
    local a = 0, b = 0
    k.label(title, x, y, w - 220, 30, 20, k.C.gold, -1, true)
    k.label("This turn", x + w - 220, y, 100, 30, 14, k.C.muted, 1); k.label("Last turn", x + w - 110, y, 100, 30, 14, k.C.muted, 1)
    y += 36
    foreach (r in list) {
        local n = amount(now, r[0]), o = amount(was, r[0])
        a += n; b += o
        if (n == 0 && o == 0) continue
        k.label(r[1], x + 6, y, w - 230, 28, 15, k.C.body, -1)
        k.label("" + n, x + w - 220, y, 100, 28, 15, k.C.body, 1); k.label("" + o, x + w - 110, y, 100, 28, 15, k.C.muted, 1)
        y += 30
    }
    k.rule(x, y + 4, w); y += 24
    k.label("Total", x + 6, y, w - 230, 30, 17, good, -1)
    k.label("" + a, x + w - 220, y, 100, 30, 17, good, 1); k.label("" + b, x + w - 110, y, 100, 30, 17, good, 1)
    return [a, b]
}
local function drawTreasury(a) {
    local k = K(), f = me(), now = null, was = null
    if (f == null) return
    try { now = f.economyAt(0); was = f.economyAt(1) } catch (e) { if (!view.told) { view.told = true; log("treasury: " + e) } }
    local w = (a.w - 40) / 2
    k.label("The treasury holds " + f.money + " florins.", a.x, a.y, a.w, 30, 18, f.money < 0 ? k.C.bad : k.C.body, -1)
    local i = column(k, "Income", IN, now, was, a.x, a.y + 44, w, k.C.good), o = column(k, "Costs", OUT, now, was, a.x + w + 40, a.y + 44, w, k.C.bad)
    local net = i[1] - o[1]
    k.label("Last turn the realm " + (net < 0 ? "lost " + (-net) : "gained " + net) + " florins. The game books this turn's figures as they happen.",
        a.x, a.y + a.h - 34, a.w, 28, 15, net < 0 ? k.C.warn : k.C.muted, -1)
}
try {
    K().register({ id = "ledger", page = "Towns", name = "Ledger", title = "Realm Ledger", subtitle = "All your towns at a glance", order = 9, icon = "tab_ledger",
        tip = "Ledger: compare your towns, read the treasury and set options", draw = drawTowns })
    K().register({ id = "treasury", parent = "ledger", page = "Treasury", name = "Treasury", title = "The Treasury", subtitle = "Income and costs", order = 10, icon = "tab_ledger",
        tip = "Treasury: where the gold comes from and where it goes", draw = drawTreasury })
} catch (e) { log("panel kit unavailable: " + e) }
::dlva_ledger_status <- function() { local f = me(), r = f == null ? "no player" : read(f).len() + " towns read"; log(r); return r }
log("loaded")
