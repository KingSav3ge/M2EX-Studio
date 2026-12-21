// ============================================================================
// 00_panel_kit.nut (M2EX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Medieval II's art, scroll names, icons and caps for the shared panel kit (::dlvaUI), then the kit
// itself from script/dlva/panel_kit.nut. The kit's code is the same for both games: only this table
// differs between script/m2ex and script/rex. File name sorts first so later modules find ::dlvaUI.
//
// SETTINGS
//   Everything in ::dlvaUIArt below: the art folder, colours, window size, the scrolls that hide the
//   launcher bar, the faith icons and the bar's shelf. Art: data/ui_hd/dlva_panels/*.png (not
//   included; supply your own). Pair the kit with script/ui/panel_kit_renderer.nut.
//
// NEEDS
//   script/dlva/panel_kit.nut, script/ui/panel_kit_renderer.nut, ::uiTools
// ============================================================================

::dlvaUIArt <- {
    engine = "m2ex"
    dir = "data/ui_hd/dlva_panels/"
    colours = { body = [245, 230, 200], gold = [246, 204, 131], muted = [205, 186, 153], dim = [162, 143, 116],
                good = [185, 221, 141], bad = [245, 153, 127], warn = [249, 195, 115], ink = [32, 23, 15] }
    window = { w = 1136, h = 792 }
    // The game's large scrolls. The launcher bar gives way while one is open, unless a kit screen is.
    scrolls = ["faction_summary_scroll", "combined_overview_scroll", "combined_listview_scroll", "diplomacy_overview_scroll",
        "diplomacy_scroll", "pope_overview_scroll", "college_of_cardinals_scroll", "finance_scroll", "trade_summary_scroll",
        "family_tree_scroll", "faction_ranking_scroll", "faction_events_scroll", "missions_scroll", "own_settlement_info_scroll",
        "enemy_settlement_info_scroll", "advanced_settlement_info_scroll", "building_browser_scroll", "building_info_scroll",
        "unit_info_scroll", "own_army_info_scroll", "enemy_army_info_scroll", "own_garrison_info_scroll", "own_navy_info_scroll",
        "own_named_character_info_scroll", "enemy_character_info_scroll", "own_agent_info_scroll", "agent_info_scroll",
        "fort_info_scroll", "landmark_info_scroll", "field_construction_scroll", "help_scroll"]
    // kit.iconFor(faith) / kit.faithIcon(faith): the faith's medallion.
    icons = { catholic = "faith_catholic", protestant = "faith_catholic", heretic = "faith_catholic",
        orthodox = "faith_orthodox", oriental = "faith_oriental", nestorian = "faith_oriental",
        islam = "faith_islam", shia = "faith_islam", ibadi = "faith_islam", judaism = "faith_judaism",
        tengriism = "faith_tengriism", pagan = "faith_pagan", sun = "faith_pagan", african = "faith_spirit", spirit = "faith_spirit",
        buddhism = "faith_dharmic", hinduism = "faith_dharmic", dharmic = "faith_dharmic" }
    fallbackIcon = "faith_spirit"
    // How screens sit on the bar: name, icon, tip, page = the label of its page button, parent = open as a page of it.
    shelf = {
        faiths = { name = "Faith", page = "Faiths of the World" },
        faithways = { parent = "faiths", page = "Ways of the Faith" }
    }
    // What Medieval II's UI has that Rome's does not (kit.has("finance")).
    caps = { faiths = true, cultures = false, finance = true, missions = true, settlementLabels = true, nativeRadarToggle = true }
}

require("dlva.panel_kit")
