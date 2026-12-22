// ============================================================================
// dlva/panels/art.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Each game's look for the panel kit: colours, window size, the scrolls that hide the launcher bar, icons
// and caps. script/dlva/panels.nut uses this. To use your own art, ship a copy of this file at the same path
// with dir = your art folder (data/ui_hd/<folder>/, file names as in dlva/panel_kit.nut).
// ============================================================================

return {
    m2ex = {
        engine = "m2ex"
        dir = null          // no art files: plain frames and icons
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
        // sprite = the game's own button picture for it (data/ui/strategy.sd.xml); none: its initial on a blank button.
        shelf = {
            opening_book = { sprite = "INFO_SCROLL_BUTTON_IMAGE" },
            faiths = { name = "Faith", page = "Faiths of the World", sprite = "CARDINALS_BUTTON_IMAGE" },
            faithways = { parent = "faiths", page = "Ways of the Faith" },
            victories = { sprite = "SENATE_OFFICES_BUTTON_IMAGE" },
            tech = { sprite = "BUILDING_BROWSER_BUTTON_IMAGE" },
            realm = { sprite = "SET_FACTION_HEIR_BUTTON_IMAGE" },
            cultures = { sprite = "FAMILY_TREE_BUTTON_IMAGE" },
            peoples = { sprite = "MARRIAGE_MISSION_BUTTON_IMAGE" },
            regiments = { sprite = "GENERALS_BODYGAURD_BUTTON_IMAGE" },
            ledger = { sprite = "FACTION_STATS_BUTTON_IMAGE" }
        }
        // The launcher bar: a ledge on the campaign HUD made of the HUD's own art. top = clear rows above the
        // HUD art, band = the sprite the ledge is cut from, lip = the rows of moulding along that sprite's top (the
        // buttons are centred in the field under it; a Kingdoms skin such as Crusades has 8), ring / disc =
        // the round button's pieces (data/ui/shared.sd.xml), size = button size. side = "left" (over the radar) or
        // "right"; clear = [outer, inner] HUD px left free at the ledge's ends: here the message column at the screen
        // edge and the missions button at the inner end. over = how far that button reaches past the HUD part;
        // windows stay clear of it. On the right the faction shield and the hourglass stand above the HUD.
        // corner = "top" puts the bar in the top-right corner instead.
        dock = { top = 6, band = "STRAT_HUD_MIDDLE", lip = 2, ring = "BUTTON_OUTER_RING_LGE", disc = "BLANK_BUTTON_IMAGE", size = 42,
            side = "left", clear = [48, 47], over = 16 }
        // What Medieval II's UI has that Rome's does not (kit.has("finance")).
        caps = { faiths = true, cultures = false, finance = true, missions = true, settlementLabels = true, nativeRadarToggle = true }
    }

    rex = {
        engine = "rex"
        dir = null          // no art files: plain frames and icons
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
        // sprite = the game's own button picture for it (data/ui/strategy.sd.xml); none: its initial on a blank button.
        shelf = {
            opening_book = { sprite = "INFO_SCROLL_BUTTON_IMAGE" },
            victories = { sprite = "SENATE_OFFICES_BUTTON_IMAGE" },
            tech = { sprite = "BUILDING_BROWSER_BUTTON_IMAGE" },
            realm = { sprite = "FAMILY_TREE_BUTTON_IMAGE" },
            cultures = { sprite = "SET_CAPITAL_BUTTON_IMAGE" },
            peoples = { sprite = "SHOW_ADVICE_BUTTON_IMAGE" },
            ledger = { sprite = "EVENTS_LOG_BUTTON_IMAGE" }
        }
        // The launcher bar: a ledge on the campaign HUD made of the HUD's own art (see the m2ex table).
        dock = { top = 0, band = "STRAT_HUD_MIDDLE", lip = 13, ring = "BUTTON_OUTER_RING_LGE", disc = "BLANK_BUTTON_IMAGE", size = 42,
            side = "left", clear = [48, 0], over = 0 }
        // What Rome's UI has (kit.has("finance")). No finance or missions scroll, no script settlement labels.
        caps = { faiths = false, cultures = true, finance = false, missions = false, settlementLabels = false, nativeRadarToggle = false }
    }
}
