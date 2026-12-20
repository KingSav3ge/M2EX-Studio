// ============================================================================
// unit_upgrades.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Veterans standing in a town that can recruit the better unit are re-equipped for gold and chevrons.
// Regiments can be named. AI realms use the same rules.
//
// SETTINGS
//   PATHS (tools/build_upgrade_paths.py drafts it from your unit and building files), CFG and the mod folder
//   name.
//
// NEEDS
//   ::dlvaInc (01_event_engine), ::dlvaUI.kit (00_panel_kit)
//
// Unit Upgrades - veterans can be re-equipped as better troops, and regiments can
// be named.
// Needs the event engine (::dlvaInc) and the panel kit (::dlvaUI.kit).
//   A unit qualifies when it stands in one of your towns, the town has at least one
//   of the better unit ready to recruit, the realm may field it, the men have enough
//   chevrons, and you can pay: the difference in recruitment cost plus a fee.
//   It keeps its losses, spends the chevrons, and uses up one unit from the town's pool.
//   AI realms follow the same rules at a low rate.
// PATHS: unit = [[better unit, chevrons needed], ...], nearest step first. Drafted from
// export_descr_unit by tools/build_upgrades.py; edit freely.
// Console: sq ::dlva_upgrades_status()   Log: "[UPGRADE]".
// ============================================================================
local MOD = "YOUR_MOD_FOLDER"     // AI upgrades run under this mod only
local CFG = { fee = 0.2, least = 150, shown = 3, aiFrom = 1184, aiPct = 25, aiMax = 2, aiReserve = 4 }
local PATHS = {
    ["Mailed Knights"] = [["Feudal Knights", 2], ["Norman Knights", 2], ["DLVA france Feudal Knights", 2], ["DLVA antioch Feudal Knights", 2], ["DLVA papal_states Feudal Knights", 2], ["Broken Lances", 2], ["Knights of Tripoli", 2], ["English Knights", 4], ["Chivalric Knights", 4], ["Portuguese Knights", 4], ["Constable of Jerusalem", 4], ["DLVA montferrat Chivalric Knights", 4], ["Ritterbruder", 4], ["Imperial Knights", 4], ["TO Bodyguard", 6], ["Famiglia Ducale", 6], ["Gendarmes", 6]],
    ["Feudal Knights"] = [["Knights of Tripoli", 2], ["E Chivalric Knights", 2], ["English Knights", 2], ["Chivalric Knights", 2], ["Portuguese Knights", 2], ["Constable of Jerusalem", 2], ["Ritterbruder", 2], ["Imperial Knights", 4], ["TO Bodyguard", 4], ["Famiglia Ducale", 4], ["Gendarmes", 4], ["Royal Banderium", 6], ["DLVA burgundy Gendarmes", 6], ["Gothic Knights", 6]]
    // Add your own rows in the same shape.
}
local function I() { return ::dlvaInc }
local function wanted(id) { try { return ::dlvaOptionOn(id) } catch (e) { return true } }      // 02_options, when present
local function K() { return ::dlvaUI.kit }
local function log(m) { try { println("[UPGRADE] " + m) } catch (e) {} }
local function st() { return I().store("upgrades", { done = 0, ai = 0 }) }
local function typeName(u) { try { return u.type.name } catch (e) { return "" } }
local function shown(t) { try { return t.displayName } catch (e) { return "?" } }
local warned = false
local function ready(s, t) {          // how many of a unit type the town could recruit now
    try {
        for (local i = 0; i < s.recruitPoolCount; i++) {
            local p = s.recruitPool(i)
            if (p != null && p.unitTypeIndex == t.index) return p.available
        }
    } catch (e) { if (!warned) { warned = true; log("pool: " + e) } }
    return 0
}
local function price(from, to) {
    local n = to.recruitCost - from.recruitCost
    if (n < 0) n = 0
    n = (n + to.recruitCost * CFG.fee).tointeger()
    return n < CFG.least ? CFG.least : n
}
// Every step open to this unit in principle: [{ t, need, cost, why }], why = "" when it can be done now.
local function choices(f, s, u) {
    local out = [], from = u.type, n = typeName(u)
    if (!(n in PATHS)) return out
    foreach (p in PATHS[n]) {
        if (out.len() >= CFG.shown) break
        local t = ::units.get(p[0])
        if (t == null || !t.hasOwnership(f.id)) continue
        local c = price(from, t), why = ""
        if (s == null) why = "Must stand in one of your towns"
        else if (s.siegeCount > 0) why = "The town is besieged"
        else if (ready(s, t) < 1) why = "This town has none ready to recruit"
        else if (u.experience < p[1]) why = "Needs " + p[1] + " chevrons"
        else if (f.money < c) why = "Not enough gold"
        out.append({ t = t, need = p[1], cost = c, why = why })
    }
    return out
}
local function upgrade(f, s, u, c) {
    local old = u.type, men = u.soldiers, xp = u.experience
    try { u.type = c.t } catch (e) { log("retype: " + e); return false }
    if (typeName(u) != c.t.name) { log(old.name + " could not become " + c.t.name); return false }
    try { if (men > u.soldiersMax) men = u.soldiersMax; if (u.soldiers != men) u.soldiers = men } catch (e) { log("men: " + e) }
    try { u.experience = xp - c.need } catch (e) { log("chevrons: " + e) }
    f.money = f.money - c.cost
    try { s.setRecruitPool(c.t.index, ready(s, c.t) - 1.0) } catch (e) { log("pool: " + e) }
    return true
}
local function eligible(u) {
    try { return u.general == null && !u.isMercenary && !u.isDead && u.soldiers > 0 } catch (e) { return false }
}

// ---------------------------------------------------------------- AI realms
local function aiTurn(f) {
    local left = CFG.aiMax
    for (local i = 0; i < f.settlementCount && left > 0; i++) {
        local s = f.settlement(i), a = s.army
        if (a == null || s.siegeCount > 0) continue
        for (local j = 0; j < a.unitCount && left > 0; j++) {
            local u = a.unit(j)
            if (u == null || u.experience < 2 || !eligible(u) || I().roll100() >= CFG.aiPct) continue
            foreach (c in choices(f, s, u)) {
                if (c.why != "" || f.money < c.cost * CFG.aiReserve) continue
                local was = typeName(u)
                if (upgrade(f, s, u, c)) { left--; st().ai++; log(f.name + ": " + was + " -> " + c.t.name) }
                break
            }
        }
    }
}
::events.on("FactionTurnStart", function(e) {
    try {
        if (::game.modName() != MOD) return
        local f = e.faction
        if (f == null || I().isPlayer(f) || f.name == "slave" || !I().alive(f) || I().quarter() < CFG.aiFrom * 4) return
        if (wanted("ai_upgrades")) aiTurn(f)
    } catch (x) { log("ai: " + x) }
})

// ---------------------------------------------------------------- the panel
local view = { army = null, town = null, pick = 0, styles = 0, note = "" }
local function look(me) {
    local cm = null
    try { cm = ::ui.cardManager() } catch (e) { return }
    local s = null, a = null
    try { s = cm.selectedSettlement } catch (e) {}
    if (s != null) a = s.army
    else {
        local c = null
        try { c = cm.selectedCharacter } catch (e) {}
        if (c != null) { try { a = c.army } catch (e) {} if (a != null) s = a.inSettlement() }
    }
    if (a == null) return             // nothing selected: keep the last one
    try { if (a.faction.id != me.id || a.isNavy) return } catch (e) { return }
    if (view.army == null || !view.army.valid || view.army.index != a.index) { view.pick = 0; view.note = "" }
    view.army = a; view.town = s
}
// Regiment names to choose from; each press of the button moves to the next.
local function names(u) {
    local where = view.town != null ? I().townName(view.town) : "the Marches", t = shown(u.type)
    return ["The " + where + " Regiment", "Old Guard of " + where, "First " + t + " of " + where, "The Lord's Own " + t, ""]
}
local function draw(a) {
    local k = K(), me = I().player()
    if (me == null) return
    look(me)
    if (view.army == null || !view.army.valid) {
        k.label("Select one of your towns or armies on the map, then open this screen.", a.x, a.y, a.w, 30, 16, k.C.muted, -1)
        return
    }
    local list = []
    for (local i = 0; i < view.army.unitCount; i++) { local u = view.army.unit(i); if (u != null && eligible(u)) list.append(u) }
    k.label(view.town != null ? "The garrison of " + I().townName(view.town) : "An army in the field", a.x, a.y, a.w - 260, 30, 18, k.C.gold, -1)
    k.label("Treasury " + me.money, a.x + a.w - 250, a.y, 250, 30, 15, k.C.muted, 1)
    if (list.len() == 0) { k.label("No troops here can be upgraded.", a.x, a.y + 44, a.w, 30, 15, k.C.muted, -1); return }
    if (view.pick >= list.len()) view.pick = 0
    local lw = 430, top = a.y + 42, rowH = 46, h = a.h - 42
    local first = k.scrolled("regiments", a.x, top, lw, h, list.len(), rowH)
    for (local r = first; r < list.len() && (r - first + 1) * rowH <= h; r++) {
        local u = list[r], yy = top + (r - first) * rowH, hit = k.hover(a.x, yy, lw - 34, rowH - 5)
        k.card(a.x, yy, lw - 34, rowH - 5, hit.hovered || r == view.pick)
        k.text(u.name != "" ? u.name : shown(u.type), a.x + 10, yy + 4, 15, r == view.pick ? k.C.gold : null)
        k.text(u.soldiers + " of " + u.soldiersMax + " men, " + u.experience + " chevrons", a.x + 10, yy + 22, 13, k.C.muted)
        if (hit.clicked) { local n = r; k.pending.append(function() { view.pick = n; view.note = "" }) }
    }
    local u = list[view.pick], x = a.x + lw + 16, w = a.w - lw - 16, y = top
    k.label(shown(u.type), x, y, w, 30, 20, k.C.gold, -1, true); y += 36
    local opts = choices(me, view.town, u)
    if (opts.len() == 0) { k.label("This unit has no better form in your realm yet.", x, y, w, 26, 15, k.C.muted, -1); y += 34 }
    foreach (no, c in opts) {
        k.card(x, y, w, 84)
        k.text(shown(c.t), x + 12, y + 8, 17)
        k.text(c.cost + " florins and " + c.need + " chevrons", x + 12, y + 32, 14, k.C.muted)
        k.text(c.why == "" ? "Ready" : c.why, x + 12, y + 54, 14, c.why == "" ? k.C.good : k.C.warn)
        if (k.button("Upgrade", x + w - 142, y + 24, 128, 36, c.why == "", null, false, "up" + no)) {
            local pickU = u, pickC = c, town = view.town
            k.pending.append(function() {
                if (!pickU.valid || !town.valid) return
                local was = shown(pickU.type), good = false
                foreach (n in choices(me, town, pickU)) if (n.t.index == pickC.t.index && n.why == "") good = upgrade(me, town, pickU, n)
                if (good) st().done++
                view.note = good ? was + " are now " + shown(pickC.t) + "." : "The upgrade could not be made. Nothing was spent."
            })
        }
        y += 92
    }
    y += 8
    k.label("Regiment name: " + (u.name == "" ? "none" : u.name), x, y, w - 150, 34, 15, k.C.body, -1)
    if (k.button("Change name", x + w - 142, y, 128, 34, true, "Each press offers another name. The last choice clears it.")) {
        local pickU = u
        k.pending.append(function() {
            if (!pickU.valid) return
            local all = names(pickU)
            pickU.name = all[view.styles % all.len()]
            view.styles++
        })
    }
    y += 46
    if (view.note != "") k.para(view.note, x, y, w, 44, 15, k.C.good)
}
try {
    K().register({ id = "regiments", name = "Regiments", title = "Regiments", subtitle = "Upgrade and name your veterans", order = 8, icon = "tab_realm",
        tip = "Regiments: turn veterans into better troops and give them a name", draw = draw })
} catch (e) { log("panel kit unavailable: " + e) }
::dlva_upgrades_status <- function() { local r = PATHS.len() + " units with paths; " + st().done + " player and " + st().ai + " AI upgrades"; log(r); return r }
log("loaded: " + PATHS.len() + " units with paths")
