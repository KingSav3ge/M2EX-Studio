// ############################################################################
// ui/dlva/game.nut - what the DLVA UI framework asks the game, in one place, for M2EX and REX.
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// The engines spread these calls over three surfaces: the old ::UI toolkit (map projection, the
// game's panel slots, cinematic mode, the UI context), ::ui / game.ui (the game's own scrolls and
// cards) and game.ui's hud (the HD HUD's data). This file wraps all of them, so a screen never calls
// ::UI directly. If the engine moves a call (or drops ::UI), only this file changes.
//
// Every call is safe: a call the running engine lacks answers the default given, never throws.
// caps says what this game has (from ::dlvaUIArt.caps): game.has("finance").
// ############################################################################

let { sw, sh } = require("daRg")

let gameUi = (function() {
  try {
    return require("game.ui")
  }
  catch (_e) {
    return null
  }
})()
let hud = gameUi?.hud

function root(name) {
  try {
    return getroottable()?[name]
  }
  catch (_e) {
    return null
  }
}
let squi = @() root("UI")
let nativeUi = @() gameUi ?? root("ui")

// Call obj[name](...) when it exists; otherwise answer `fallback`.
function ask(obj, name, fallback, ...) {
  if (obj == null)
    return fallback
  try {
    let fn = obj?[name]
    if (fn == null)
      return fallback
    return fn.acall([obj].extend(vargv)) ?? fallback
  }
  catch (_e) {
    return fallback
  }
}

// A game hook: game.ui's own table first (ui.map / ui.screen / ui.panels, where the engine has them),
// else the old ::UI toolkit's function of the same job, else the fallback.
function hook(group, name, squiName, fallback, ...) {
  let tbl = (function() {
    try {
      return nativeUi()?[group]
    }
    catch (_e) {
      return null
    }
  })()
  if (tbl?[name] != null)
    return ask.acall([null, tbl, name, fallback].extend(vargv))
  return ask.acall([null, squi(), squiName, fallback].extend(vargv))
}

// The game's art for this kit: a mod's ::dlvaUIArt, else the engine's own (ui/art.nut's `kit` table).
function art() {
  let a = root("dlvaUIArt")
  if (a != null)
    return a
  try {
    return require("ui.art")?.kit
  }
  catch (_e) {
    return null
  }
}
let engine = @() art()?.engine ?? (ask(root("scripting"), "port", "") == "romans" ? "rex" : "m2ex")
let has = @(cap) (art()?.caps?[cap] ?? false) == true

// ---------------------------------------------------------------- where the UI is
// hud.screen(): "campaign", "battle" or "none" (classic UI, menus).
let screen = @() ask(hud, "screen", "none")
let campaignMap = @() ask(hud, "campaignMap", screen() == "campaign")
// One Enum.UiContext bit (test with &): campaignLive, battleLive, noGame ...
let context = @() hook("screen", "context", "context", campaignMap() ? 16 : 0)
let contextIs = function(group) {
  let bit = root("Enum")?.UiContext?[group]
  return bit != null && (context() & bit) != 0
}
let movieMode = @() hook("screen", "movieMode", "movieMode", false)
let letterbox = @() hook("screen", "letterbox", "letterbox", 0)
let screenSize = @() [sw(100), sh(100)]
let dpiScale = @() ask(squi(), "dpiScale", 1.0)
let keepScene = @(keep = true) ask(hud, "keepScene", false, keep)

// ---------------------------------------------------------------- the map
// Tile -> [x, y, onScreen] in screen px.
let tileToScreen = @(x, y) hook("map", "tileToScreen", "tileToScreen", [0, 0, false], x, y)
let settlementLabelScale = @() ask(squi(), "settlementLabelScale", 1.0)
// Point the map's cursor at a tile, or click what stands on it (button 0 left, 1 right).
let hoverTile = @(x, y) hook("map", "hoverTile", "hoverTile", null, x, y)
let clickTile = @(x, y, rightButton = false, doubleClick = false) hook("map", "clickTile", "clickStratItem", null, x, y, rightButton ? 1 : 0, doubleClick)
// What the cursor is over on the campaign map: { settlement, fort, character, army } (each may be null).
function hovered() {
  let cm = ask(nativeUi(), "cardManager", null)
  if (cm == null)
    return { settlement = null, fort = null, character = null, army = null }
  let pick = function(k) { try { return cm?[k] } catch (_e) { return null } }
  return { settlement = pick("hoveredSettlement"), fort = pick("hoveredFort"), character = pick("hoveredCharacter"), army = pick("hoveredArmy") }
}
// What the player has selected: { settlement, enemySettlement, fort, enemyFort, character, enemyCharacter }.
function selected() {
  let cm = ask(nativeUi(), "cardManager", null)
  let pick = function(k) { try { return cm?[k] } catch (_e) { return null } }
  return { settlement = pick("selectedSettlement"), enemySettlement = pick("selectedEnemySettlement"),
    fort = pick("selectedFort"), enemyFort = pick("selectedEnemyFort"),
    character = pick("selectedCharacter"), enemyCharacter = pick("selectedEnemyCharacter") }
}
// Frames per second over the last 120 frames (ui.time.fps), or null where the engine has no frame clock.
let fps = function() {
  try {
    return ask(nativeUi()?.time, "fps", null)
  }
  catch (_e) {
    return null
  }
}
// The map tile under the cursor: [x, y], or null.
let hoveredTile = @() hook("map", "hoveredTile", "hoveredTile", null)
let cursorOverGameUi = @() hook("screen", "cursorOverGameUi", "cursorOverGameUi", false)

// ---------------------------------------------------------------- the game's own panels
// Rects [x, y, w, h] of the game's open scrolls and menus, to keep out of their way.
let dialogRects = @() hook("screen", "dialogRects", "dialogRects", [])
// Which panel slot the game holds: -1 none, 0 left, 1 right, 2 both.
let panelSide = @() hook("panels", "side", "gamePanelSide", -1)
let panelCount = @() hook("panels", "count", "gamePanelCount", 0)
// Close the game's scrolls as opening one of its own would (store = remember to bring back).
let closePanels = @(store = true) hook("panels", "close", "gamePanelsClose", null, store)
let restorePanels = @() hook("panels", "restore", "gamePanelsRestore", null)
// A named element of the game's UI (ui.dump() lists them), or null when it is not open.
let element = @(name) ask(nativeUi(), "element", null, name)
let isOpen = function(name) {
  let e = element(name)
  try { return e != null && e.valid == true && e.width > 0 } catch (_e) { return false }
}
// The first of `names` that is open, or "".
function openScroll(names) {
  foreach (n in names)
    if (isOpen(n))
      return n
  return ""
}
// Raise the game's own scrolls.
let showSettlement = @(s) ask(nativeUi(), "showSettlement", false, s)
let showCharacter = @(c) ask(nativeUi(), "showCharacter", false, c)
let showFaction = @() ask(nativeUi(), "showFaction", false)
let showRecruitment = @(s) ask(nativeUi(), "showRecruitment", false, s)
let showConstruction = @(s) ask(nativeUi(), "showConstruction", false, s)
let showFinance = @() has("finance") ? ask(nativeUi(), "showFinance", false) : false
let showMissions = @() has("missions") ? ask(nativeUi(), "showMissions", false) : false
let toggleList = @(kind) ask(nativeUi(), "toggleList", false, kind)
let canEndTurn = @() ask(nativeUi(), "canEndTurn", false)
let endTurn = @() ask(nativeUi(), "endTurn", false)
let settlementScroll = @() ask(nativeUi(), "settlementScroll", null)
let characterScrollCharacter = @() ask(nativeUi(), "characterScrollCharacter", null)

// ---------------------------------------------------------------- tooltips
// Show text in the game's own tooltip box ("" hides it).
let tooltip = @(text) ask(hud, "tooltip", null, text ?? "")
let nativeTooltipText = @() ask(nativeUi(), "tooltipText", "")
let nativeTooltipVisible = @() ask(nativeUi(), "tooltipVisible", false)
let nativeTooltipRect = @() ask(nativeUi(), "tooltipRect", null)

// ---------------------------------------------------------------- art and text
// A native sprite by page and name: { picture, width, height } or null. The names differ between the
// games; keep them in each game's ::dlvaUIArt.
let sprite = @(page, name) ask(gameUi, "sprite", null, page, name)
// An entry of the running game's battle.txt, translated.
let battleText = @(key, arg = "") ask(hud, "battleText", "", key, arg)
function playSound(name) {
  try { require("game.sound").playSound(name) } catch (_e) {}
}

// ---------------------------------------------------------------- the HD HUD's data
let campaignStatus = @() ask(hud, "campaignStatus", null)
let mapMode = @() ask(hud, "mapMode", "")
let mapModes = @() ask(hud, "mapModes", [])
let setMapMode = @(id) ask(hud, "setMapMode", false, id)
let mapModeLegend = @() ask(hud, "mapModeLegend", null)
let mapModeHover = @() ask(hud, "mapModeHover", "")
let settlementLabels = @() has("settlementLabels") ? ask(hud, "settlementLabelSnapshot", []) : []

return {
  hud, gameUi, ask, hook, art, root, engine, has,
  screen, campaignMap, context, contextIs, movieMode, letterbox, screenSize, dpiScale, keepScene,
  tileToScreen, settlementLabelScale, hoverTile, clickTile, hovered, selected, hoveredTile, cursorOverGameUi, fps,
  dialogRects, panelSide, panelCount, closePanels, restorePanels, element, isOpen, openScroll,
  showSettlement, showCharacter, showFaction, showRecruitment, showConstruction, showFinance, showMissions,
  toggleList, canEndTurn, endTurn, settlementScroll, characterScrollCharacter,
  tooltip, nativeTooltipText, nativeTooltipVisible, nativeTooltipRect,
  sprite, battleText, playSound,
  campaignStatus, mapMode, mapModes, setMapMode, mapModeLegend, mapModeHover, settlementLabels
}
