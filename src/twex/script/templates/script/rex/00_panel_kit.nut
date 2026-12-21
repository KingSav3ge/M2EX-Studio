// ============================================================================
// 00_panel_kit.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Rome's art, scroll names, icons and caps for the shared panel kit (::dlvaUI), then the kit itself
// from script/dlva/panel_kit.nut. The kit's code is the same for both games: only this table differs
// between script/rex and script/m2ex. File name sorts first so later modules find ::dlvaUI.
//
// SETTINGS
//   Everything in ::dlvaUIArt below: the art folder, colours, window size, the scrolls that hide the
//   launcher bar, the culture icons and the bar's shelf. Art: data/ui_hd/dlva_panels/*.png (not
//   included; supply your own). Pair the kit with script/ui/panel_kit_renderer.nut.
//
// NEEDS
//   script/dlva/panel_kit.nut, script/ui/panel_kit_renderer.nut, ::uiTools
// ============================================================================

::dlvaUIArt <- {
    engine = "rex"
    dir = "data/ui_hd/dlva_panels/"
    colours = { body = [245, 230, 200], gold = [246, 204, 131], muted = [205, 186, 153], dim = [162, 143, 116],
                good = [185, 221, 141], bad = [245, 153, 127], warn = [249, 195, 115], ink = [32, 23, 15] }
    window = { w = 1136, h = 792 }
    // Rome's large scrolls (element names from the engine's RTW UI element list). The launcher bar gives
    // way while one is open, unless a kit screen is.
    scrolls = ["combined_overview_scroll", "combined_listview_scroll", "diplomacy_scroll", "trade_summary_scroll",
        "family_tree_scroll", "faction_ranking_scroll", "faction_events_scroll", "own_settlement_info_scroll",
        "enemy_settlement_info_scroll", "advanced_settlement_info_scroll", "building_browser_scroll", "building_info_scroll",
        "unit_info_scroll", "agent_info_scroll", "fort_info_scroll", "landmark_info_scroll", "field_construction_scroll",
        "exchange_scroll", "seige_scroll", "help_scroll"]
    // kit.iconFor(culture): the culture's medallion (::game.cultureName). Rome has no faiths, so
    // kit.faithIcon answers the fallback.
    icons = { roman = "culture_roman", greek = "culture_greek", carthaginian = "culture_carthaginian",
        barbarian = "culture_barbarian", eastern = "culture_eastern", egyptian = "culture_egyptian" }
    fallbackIcon = "tab_realm"
    // How screens sit on the bar: name, icon, tip, page = the label of its page button, parent = open as a page of it.
    shelf = {}
    // What Rome's UI has (kit.has("finance")). No finance or missions scroll, no script settlement labels.
    caps = { faiths = false, cultures = true, finance = false, missions = false, settlementLabels = false, nativeRadarToggle = false }
}

require("dlva.panel_kit")
