// ============================================================================
// goods_of_the_land.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Trade goods do something for the town that works them: fish speeds growth, wine eases unrest, luxuries and cloth pay dues, a working gold or silver mine strikes coin.
//
// SETTINGS
//   KIND (resource type by icon name to effect) and CFG amounts.
//
// NEEDS
//   ::dlvaRex (00_core.nut)
//   ::dlvaInc (01_event_engine), ::dlvaOptionOn (02_options, when present), ::dlvaUI.kit (00_panel_kit)
//
// Goods of the land - the trade goods of a region do something for the town that
// works them, beside their trade value. Needs the event engine (::dlvaInc); the Goods page needs the panel kit.
//   Grain has its own script (dlva_grain: stores, shortages and famine).
//   Each turn, for every town of every realm:
//     fish                     the town grows a little faster (CFG.fish per fish, of its people)
//     wine                     one turn of unrest from war or revolt ends sooner
//     silk, spices, dyes, sugar, chocolate, ivory, amber, tobacco
//                              luxury dues: CFG.luxury florins for each point of trade value,
//                              unless the town's trade is blocked
//     wool, cotton, textiles   cloth dues: CFG.cloth florins for each point of trade value
//     gold, silver             a mint: CFG.mint florins for each point of value, once the mine is built
//   The type of a good is read from its icon (resource_<type>.tga).
//   Page: Goods under Ledger (what your towns gave last turn). Option "goods".
// Console: sq ::dlva_goods_status()   Log: "[GOODS]".
// ============================================================================
local CFG = { fish = 0.003, fishMost = 2, luxury = 6, cloth = 3, mint = 5, frames = 60, rowH = 50 }
local KIND = {
    fish = "fish", wine = "wine",
    silk = "luxury", spices = "luxury", dyes = "luxury", sugar = "luxury", chocolate = "luxury", ivory = "luxury", amber = "luxury", tobacco = "luxury",
    wool = "cloth", cotton = "cloth", textiles = "cloth",
    gold = "mint", silver = "mint"
}
local function I() { return ::dlvaInc }
local function K() { return ::dlvaUI.kit }
local function wanted(id) { try { return ::dlvaOptionOn(id) } catch (e) { return true } }
local function log(m) { try { println("[GOODS] " + m) } catch (e) {} }
local told = {}
local function tell(k, m) { if (!(k in told)) { told[k] <- true; log(m) } }
local last = { towns = [], gold = 0, owner = -1, q = -1 }     // the player's towns last turn, for the page

local function typeOf(res) {
    try {
        local p = res.image.tolower(), a = p.indexof("resource_"), b = p.indexof(".tga")
        if (a != null && b != null && b > a + 9) return p.slice(a + 9, b)
    } catch (e) { tell("image", "icon: " + e) }
    return ""
}
// What one town's goods give this turn: { gold, grow, calm, names }.
local function yieldOf(s) {
    local out = { gold = 0, grow = 0, calm = false, names = [] }, fish = 0
    local n = 0
    try { n = s.resourceCount } catch (e) { return out }
    for (local i = 0; i < n; i++) {
        local res = null
        try { res = s.resource(i) } catch (e) {}
        if (res == null) continue
        local t = typeOf(res)
        if (!(t in KIND)) continue
        local kind = KIND[t], v = 0
        try { v = res.value } catch (e) {}
        if (kind == "fish") { if (fish < CFG.fishMost) { fish++; out.names.append(t) } }
        else if (kind == "wine") { out.calm = true; out.names.append(t) }
        else if (kind == "mint") { local built = false; try { built = res.mineBuilt } catch (e) {} if (built) { out.gold += v * CFG.mint; out.names.append(t + " (mint)") } }
        else {
            local blocked = false
            try { blocked = s.tradeBlocked } catch (e) {}
            if (!blocked) { out.gold += v * (kind == "luxury" ? CFG.luxury : CFG.cloth); out.names.append(t) }
        }
    }
    try { out.grow = (s.population * CFG.fish * fish).tointeger() } catch (e) {}
    return out
}
local function step(q) {
    if (!wanted("goods")) return
    local p = I().player(), mine = [], mineGold = 0
    foreach (f in I().factions()) {
        if (!I().alive(f)) continue
        local gold = 0, isP = p != null && f.id == p.id
        for (local i = 0; i < f.settlementCount; i++) {
            local s = f.settlement(i)
            if (s == null) continue
            local y = yieldOf(s)
            if (y.names.len() == 0) continue
            gold += y.gold
            if (y.grow > 0) try { s.population = s.population + y.grow } catch (e) { tell("pop", "population: " + e) }
            if (y.calm) try { if (::dlvaRex.unrestOf(s) > 0) ::dlvaRex.addUnrest(s, -1) } catch (e) { tell("calm", "turmoil: " + e) }
            if (isP) mine.append([I().townName(s), y])
        }
        if (gold > 0) try { f.money = f.money + gold } catch (e) { tell("money", "money: " + e) }
        if (isP) mineGold = gold
    }
    last.towns = mine; last.gold = mineGold; last.owner = p == null ? -1 : p.id; last.q = q
}
I().onQuarter(function(q) { try { step(q) } catch (e) { log("step: " + e) } })

// ---------------------------------------------------------------- the Goods page
local function draw(a) {
    local k = K(), f = I().player()
    if (f == null) return
    k.label("Fish feeds growth, wine calms unrest, luxuries and cloth pay dues, and a working gold or silver mine strikes coin. Grain has its own stores.", a.x, a.y, a.w, 26, 15, k.C.muted, -1)
    if (!wanted("goods")) { k.label("Goods of the land are switched off in Options.", a.x, a.y + 30, a.w, 24, 15, k.C.warn, -1); return }
    if (last.owner != f.id || last.q < 0) { k.label("Your towns' goods are counted at the end of each turn.", a.x, a.y + 30, a.w, 24, 15, k.C.body, -1); return }
    k.label("Last turn your goods brought " + last.gold + " florins.", a.x, a.y + 30, a.w, 24, 16, k.C.gold, -1)
    local R = last.towns, top = a.y + 66, h = a.h - 66, rowH = CFG.rowH
    if (R.len() == 0) { k.label("None of your towns works these goods.", a.x, top, a.w, 28, 15, k.C.muted, -1); return }
    local first = k.scrolled("goods", a.x, top, a.w, h, R.len(), rowH)
    for (local n = first; n < R.len() && (n - first + 1) * rowH <= h; n++) {
        local r = R[n], y = top + (n - first) * rowH, g = r[1], names = ""
        foreach (i, x in g.names) names += (i == 0 ? "" : ", ") + x
        local what = (g.gold > 0 ? g.gold + " florins" : "") + (g.grow > 0 ? (g.gold > 0 ? ", " : "") + g.grow + " more people" : "") + (g.calm ? (g.gold > 0 || g.grow > 0 ? ", " : "") + "calmer" : "")
        k.card(a.x, y, a.w - 36, rowH - 6)
        k.text(r[0], a.x + 16, y + 12, 16, k.C.gold)
        k.label(names, a.x + 240, y + 12, a.w - 560, 22, 14, k.C.body, -1)
        k.label(what, a.x + a.w - 330, y + 12, 280, 22, 14, k.C.good, 1)
    }
}
try {
    K().register({ id = "goods", parent = "ledger", page = "Goods", name = "Goods", title = "Goods of the Land", subtitle = "What your towns' goods give", order = 30, icon = "tab_ledger",
        tip = "Goods: what fish, wine, luxuries, cloth and mints give your towns", draw = draw })
} catch (e) { log("panel kit unavailable: " + e) }

::dlva_goods_status <- function() {
    local f = I().player(), n = 0, gold = 0, kinds = {}
    if (f != null) for (local i = 0; i < f.settlementCount; i++) {
        local y = yieldOf(f.settlement(i))
        if (y.names.len() > 0) { n++; gold += y.gold; foreach (x in y.names) kinds[x] <- true }
    }
    local r = n + " towns with goods, " + gold + " florins a turn, kinds " + kinds.len()
    log(r); return r
}
log("loaded")
