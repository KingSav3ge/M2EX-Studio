// ============================================================================
// dlva/ui_registry.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// The gameplay side of the DLVA UI framework, shared by the M2EX and the REX set: lists that
// gameplay modules fill before the interface scene exists, and that script/ui/dlva/services.nut
// reads every frame. It survives the scene being rebuilt (a resolution change).
//
//   ::dlvaUIReg.mapMenu(function(ctx) { return [{ label = "Inspect", onClick = @() ... }] })
//       Entries for the campaign map's context menu (middle click; prefs.mapMenuKey2 adds a key).
//       ctx = { settlement, fort, character, army } under the cursor (any may be null). Return null
//       or [] to add nothing. Items are menu items: { label, onClick, checked, shortcut, disabled,
//       items (a submenu) } or { separator = true }.
//   ::dlvaUIReg.tooltip(function(ctx) { return "extra line" })
//       Adds to the game's own tooltip: ctx = { text (the native tooltip's text), rect, settlement,
//       fort, character, army }. Return null to add nothing, a string, or an array of strings.
//   ::dlvaUIReg.settings({ id, title, store, items = [...] })
//       A settings page built from a table (see settings in services.nut). `store` is the table
//       the values live in (e.g. a ::persistent table) and is written as the player changes them.
//   ::dlvaUIReg.window(key, function(ctl) -> component, ctl = null, layer = "over")
//       A daRg window or overlay of your own; the same as ::uiTools.<key> = { module, ctl }, without a
//       module file of its own.
//   ::dlvaUIReg.dev = true turns on the dev overlay (tile inspector, frame rate; prefs.devKey toggles it).
//   ::dlvaUIReg.openPanel(kind, obj) / closePanel(): the framework's own settlement, army, mercenary and
//       battle report panels (see script/ui/dlva/scrolls.nut); there once the interface scene is up.
//   ::dlvaUIReg.prefs: the keys above, plus nativeScrolls ("keep", "follow", "replace") and showBattleReport.
//
// Log lines start with "[DLVAUI]".
// ============================================================================

if (!("dlvaUIReg" in getroottable())) {
    local R = {
        _mapMenu = [], _tooltips = [], _settings = [], _windows = {},
        dev = false,
        prefs = { mapMenuKey = "MMB", mapMenuKey2 = null, devKey = "F10", nativeScrolls = "keep", showBattleReport = true }
    }
    local function log(m) { try { println("[DLVAUI] " + m) } catch (e) {} }
    R.mapMenu <- function(fn) { R._mapMenu.append(fn); return R._mapMenu.len() }
    R.tooltip <- function(fn) { R._tooltips.append(fn); return R._tooltips.len() }
    R.settings <- function(page) {
        foreach (i, p in R._settings) if (p.id == page.id) { R._settings[i] = page; return }
        R._settings.append(page)
        log("settings page registered: " + page.id)
    }
    R.window <- function(key, build, ctl = null, layer = "over") { R._windows[key] <- { build = build, ctl = ctl, layer = layer } }
    R.unwindow <- function(key) { if (key in R._windows) R._windows.$rawdelete(key) }
    ::dlvaUIReg <- R

    try {
        if (!("uiTools" in getroottable())) ::uiTools <- {}
        ::uiTools.dlvaServices <- { module = "ui.dlva.services", ctl = R }
        log("services registered")
    } catch (e) { log("uiTools unavailable: " + e) }
    try { require("game.ui").hud.keepScene(true) } catch (e) { log("keepScene failed: " + e) }
}
