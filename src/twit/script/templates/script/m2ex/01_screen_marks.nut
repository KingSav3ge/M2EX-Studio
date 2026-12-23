// ============================================================================
// 01_screen_marks.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Small marks over the campaign screen, for any script:
//   ::dlvaMarks.card(id, function(unit) { return { text = "+", tip = ["30 men next turn"] } })
//       a mark in the corner of a unit's card, and lines shown while the mouse is on that card. null: no mark.
//       colour = 0xAARRGGBB is optional.
//   ::dlvaMarks.tile(id, function(tile, army) { return ["line", "line"] })
//       a box by the cursor while the player has an army selected and points at a map tile. null: no box.
// The functions are called often, so keep them quick, and they must only read.
//
// NEEDS
//   script/dlva/ui_registry.nut and script/ui/dlva (the UI framework), script/ui/dlva/marks.nut (the drawing).
//   The framework version must be the one from pull request 10 or later.
//   An engine with cardManager().unitCardRectFor and stratMap.hoveredTile. Without them nothing is drawn.
// Log: "[MARKS]".
// ============================================================================

local said = {}
local function log(m) { try { println("[MARKS] " + m) } catch (e) {} }
local function once(k, m) { if (!(k in said)) { said[k] <- true; log(m) } }
local M = { _cards = {}, _tiles = {} }

local function wake() {
    try {
        if (!("dlvaUIReg" in getroottable())) require("dlva.ui_registry")
        ::dlvaUIReg.window("marks", function(ctl) { return require("ui.dlva.marks")(ctl) }, M)
    } catch (e) { once("wake", "the UI framework is not there, no marks: " + e) }
}
M.card <- function(id, fn) { M._cards[id] <- fn; wake() }
M.tile <- function(id, fn) { M._tiles[id] <- fn; wake() }

// What to draw on the cards: [{ x, y, w, h, text, colour, tip }]
M.cards <- function(cm) {
    local out = []
    if (M._cards.len() == 0 || cm == null) return out
    try {
        if (cm.cardDragging) return out
        for (local i = 0; i < cm.unitCardCount; i++) {
            local u = cm.unitAt(i), r = u == null ? null : cm.unitCardRectFor(u)
            if (r == null) continue
            local shift = 0
            foreach (id, fn in M._cards) {
                local m = null
                try { m = fn(u) } catch (e) { once("card" + id, "card mark " + id + ": " + e) }
                if (m == null) continue
                out.append({ x = r[0], y = r[1], w = r[2], h = r[3], shift = shift, text = m.text, colour = m?.colour ?? 0xFFFFE680, tip = m?.tip ?? [] })
                shift++
            }
        }
    } catch (e) { once("cards", "unit cards: " + e) }
    return out
}
// The lines for the tile under the cursor, or [].
M.lines <- function(tile, army) {
    local out = []
    if (tile == null || army == null) return out
    foreach (id, fn in M._tiles) {
        try { local got = fn(tile, army); if (got != null) out.extend(got) }
        catch (e) { once("tile" + id, "tile box " + id + ": " + e) }
    }
    return out
}
::dlvaMarks <- M
log("loaded")
