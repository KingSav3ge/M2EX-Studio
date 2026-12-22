// ============================================================================
// 00_panel_kit.nut (M2EX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Medieval II's look for the shared panel kit (::dlvaUI), then the kit itself. The defaults (colours, scroll names,
// icons, caps) are in script/dlva/panels/art.nut; change what you need here, below the clone. File name
// sorts first so later modules find ::dlvaUI.
//
// SETTINGS
//   dir: your art folder (data/ui_hd/dlva_panels/*.png is not included), or null for plain frames.
//
// NEEDS
//   script/dlva/panel_kit.nut, script/dlva/panels/art.nut, script/ui/panel_kit_renderer.nut, ::uiTools
// ============================================================================

::dlvaUIArt <- clone require("dlva.panels.art").m2ex
::dlvaUIArt.dir = "data/ui_hd/dlva_panels/"

require("dlva.panel_kit")
