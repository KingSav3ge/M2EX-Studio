// ############################################################################
// ui/dlva.nut - the DLVA UI framework: one daRg toolkit for M2EX and REX.
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
//   let dlva = require("ui.dlva")
//   let { theme, draw, widgets, game, settings, input, movie } = dlva
//
// Both engines ship two UI systems: SqUI (::UI) and daRg. This framework covers what both do, on top of
// daRg alone, so a screen is written once and runs on either game:
//   theme     colour tokens, fonts and sizes from the engine's art file (::dlvaUIArt.colours)
//   draw      shapes, text, images, nine-slice, vector canvas, progress bars, shaders, render targets,
//             blur and frosted glass, masks, clipping, transforms
//   widgets   layout, labels, buttons, checkboxes, toggles, radios, sliders, steppers, text input,
//             multi-line edit, scroll areas, popups, menus and menu bars, context menus, tooltips,
//             selects, list boxes, tables, trees, tabs, collapsing sections, windows, modals,
//             drag and drop, shortcuts
//   game      the game's own UI and map, behind one safe facade: UI context, native panels and scrolls,
//             tooltips, sprites, map modes, settlement labels, tile/screen conversion, hover info.
//             game.has(cap) says what this engine has (finance, missions, settlementLabels, ...)
//   settings  a settings page built from a table of items
//   input     what the player is holding, the clipboard, and a per-frame hook
//   movie     video inside a window
//
// The always-on services (map context menu, tooltip lines, settings window, dev overlay) live in
// ui/dlva/services.nut and are filled from gameplay modules through ::dlvaUIReg
// (script/dlva/ui_registry.nut). Map tints, map text and models: ::dlvaMap (script/dlva/map_layers.nut).
// ############################################################################

return {
  theme = require("ui.dlva.theme")
  draw = require("ui.dlva.draw")
  widgets = require("ui.dlva.widgets")
  game = require("ui.dlva.game")
  settings = require("ui.dlva.settings")
  input = require("ui.dlva.input")
  movie = require("ui.dlva.movie")
}
