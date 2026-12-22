// ============================================================================
// dlva/panels/opening_book.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// A short illustrated book that opens once, on the first turn of a new campaign: a few chapters on the
// world at the start date and what the coming age may hold, with Previous / Next and "Begin your reign".
// Chapters can be limited to some factions. Other modules may add a page of notes ("Your neighbours") by
// appending lines to ::openingBookNotes before the book opens. Without the panel kit the same text is shown
// as the game's own scrolls. Loading a save never opens it again; the console can.
//
// HOW TO USE IT
//   All the text is in BOOK and CHAPTERS. The engine code below names no faction, place or date. A chapter:
//     tab (button label), head (heading), paras = [[lines, text], ...] (lines = how many lines the paragraph
//     takes at the panel width, for spacing), factions = ["name", ...] (optional: only for these realms)
//   The example is written for the stock Medieval II 1080 campaign.
//
// NEEDS
//   ::dlvaUI (00_panel_kit, optional); reads and clears ::openingBookNotes and
//   ::dlvaAgeNote (the opening notes of ai_personalities.nut)
// ============================================================================

// ======================================================================== MODDER DATA
local BOOK = {
    MOD = null,                  // your mod folder name, or null to run under any mod
    LAST_TURN = 0,               // highest turn number that still counts as a new campaign
    NAME = "1080",               // short name on the launcher bar while the book is open
    TITLE = "The World in This Age",
    SUBTITLE = "Summer 1080, and the century to come",
    ICON = "tab_victories", TIP = "The world at the start of the campaign",
    NOTES_TAB = "Your neighbours"
}
local CHAPTERS = [
    { tab = "The World in 1080", head = "The world in the summer of 1080", paras = [
        [2, "It is the summer of 1080. Pope and emperor are at war over who may appoint bishops, and the quarrel has split the Empire in two."],
        [2, "Fourteen years ago the Normans took England. Their cousins hold Apulia and are finishing the conquest of Sicily."],
        [3, "In the east the empire of Constantinople has lost almost all of Anatolia to the Seljuk Turks since Manzikert. In Spain the taifa kings pay tribute to Castile, and look across the straits for help."]] },
    { tab = "The Century Ahead", head = "What the coming century held", paras = [
        [1, "This is how it went once. In your game, none of it is certain."],
        [2, "In 1085 Toledo fell to Castile. In 1086 the Almoravids crossed from Africa and beat the Castilians at Sagrajas."],
        [2, "In 1095 a pope at Clermont called the knights of the West to the East. Four years later they took Jerusalem."]] },
    { tab = "The Normans", head = "For the Normans of England", factions = ["england"], paras = [
        [2, "Your kingdom is newly won and the north is not yet quiet. Across the sea, the kings of Denmark still remember that England was once theirs."]] },
]
// ==================================================================== END MODDER DATA

local function log(m) { try { println("[OPENING] " + m) } catch (e) {} }
local S = { page = 0, notes = [], list = [], checked = false }
local function K() { return ::dlvaUI.kit }
local function playerName() { try { return ::game.localFaction().name } catch (e) { return "" } }
local function pick() {
    local me = playerName(), out = []
    foreach (c in CHAPTERS) if (!("factions" in c) || c.factions.indexof(me) != null) out.append(c)
    return out
}
local function modOk() {
    if (BOOK.MOD == null) return true
    try { return ::game.modName() == BOOK.MOD } catch (e) { return false }
}
// "yes" once, on the first turn(s) of a campaign that has not shown the book; "wait" while the
// campaign cannot be read yet; "no" otherwise.
local function fresh() {
    local t = 99
    try { t = ::Campaign.current().turnNumber; if (t == null) return "wait" } catch (e) { return "wait" }
    try {
        if ("openingBook" in ::persistent) return "no"
        if (t > BOOK.LAST_TURN) { ::persistent.openingBook <- { shown = 0 }; return "no" }
        ::persistent.openingBook <- { shown = 1 }
        return "yes"
    } catch (e) { log("persistent: " + e) }
    return "no"
}
local function check() {
    if (!modOk()) return "no"
    return fresh()
}
local function takeNotes() {
    local r = getroottable()
    foreach (k in ["openingBookNotes", "dlvaAgeNote"]) {          // dlvaAgeNote: set by ai_personalities.nut
        if (!(k in r)) continue
        foreach (line in r[k]) S.notes.append(line)
        r.$rawdelete(k)
    }
}

// The launcher bar lists every registered screen, so this one is only registered while it is open.
local function remove() {
    local k = K()
    foreach (i, t in k.tabs) if (t.id == "opening_book") { k.tabs.remove(i); break }
    if (k.open == "opening_book") k.open = null
}
local function draw(a) {
    local k = K(), n = S.list.len() + (S.notes.len() > 0 ? 1 : 0)
    if (S.page >= n) S.page = 0
    for (local i = 0; i < n; i++)
        if (k.button(i < S.list.len() ? S.list[i].tab : BOOK.NOTES_TAB, a.x, a.y + i * 40, 224, 34, true, null, i == S.page, "ch" + i)) S.page = i
    local x = a.x + 248, y = a.y + 46
    if (S.page < S.list.len()) {
        local c = S.list[S.page]
        k.text(c.head, x, a.y, 28, k.C.gold, true)
        // one flowing text: the paragraphs wrap by themselves, so a long one cannot run into the next
        local body = ""
        foreach (p in c.paras) body += (body == "" ? "" : "\n\n") + p[1]
        k.para(body, x, y, 800, a.h - 46 - 60, 18)
    } else {
        k.text(BOOK.NOTES_TAB, x, a.y, 28, k.C.gold, true)
        k.feed("opening_notes", S.notes, x, y, 820, 524)
    }
    local by = a.y + 593
    if (k.button("Previous", x, by, 130, 36, S.page > 0)) S.page--
    if (k.button("Next", x + 144, by, 130, 36, S.page < n - 1)) S.page++
    if (k.button("Begin your reign", a.x + a.w - 190, by, 190, 36)) k.pending.append(function() { remove() })
}
local function show() {
    S.page = 0
    S.list = pick()
    K().register({ id = "opening_book", name = BOOK.NAME, title = BOOK.TITLE, subtitle = BOOK.SUBTITLE,
        order = 0, icon = BOOK.ICON, tip = BOOK.TIP, draw = draw })
    K().open = "opening_book"
}
// Without the panel kit the same text goes out as the game's own scrolls (last first, so the first is on top).
local function plain() {
    local list = pick()
    for (local i = list.len() - 1; i >= 0; i--) {
        local body = ""
        foreach (p in list[i].paras) body += (body == "" ? "" : "\n\n") + p[1]
        try { ::game.showHistoricEvent("historic_event", list[i].head, body) } catch (e) { log("scroll failed: " + e) }
    }
}
local function open() {
    takeNotes()
    try { show(); return true } catch (e) { log("panel failed: " + e) }
    plain()
    return false
}
// Console: sq ::dlva_opening_book()   open it again at any time
::dlva_opening_book <- function() { return open() ? "open" : "shown as scrolls" }

// Frames only run on the campaign map, so the book opens once the map is up.
try {
    ::dlvaUI.onFrame(function() {
        if (!S.checked) {
            local v = check()
            if (v == "wait") return
            S.checked = true
            if (v == "yes") { log("new campaign, " + pick().len() + " chapters"); open() }
        } else if (K().open != "opening_book") {
            foreach (t in K().tabs) if (t.id == "opening_book") { remove(); break }     // closed, or another screen opened
        }
    })
    log("ready")
} catch (e) {
    log("no panel kit: " + e)
    try {
        ::events.on("campaignTick", function(...) {
            if (S.checked) return
            local v = check()
            if (v == "wait") return
            S.checked = true
            if (v == "yes") { takeNotes(); plain() }
        })
    } catch (x) { log("no events: " + x) }
}
