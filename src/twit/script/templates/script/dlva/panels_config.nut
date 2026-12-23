// ============================================================================
// dlva/panels_config.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Which panels the bundle (script/dlva/panels.nut) loads. Ship your own copy at this path to change it.
//
//   enabled   null: the mod's data/descr_caps_ex.txt decides ("ui_panels on"; off when the line is missing)
//             true / false: this file decides, for an engine that does not know ui_panels yet
//   skip      panels to leave out, by file name in script/dlva/panels: ["realm_systems", "court_favour"]
//   extra     panels that need your own tables. They ship with a few example rows, so fill the MODDER DATA
//             in your copy of the file first, then name it here:
//               both games   "culture_mechanics", "regional_cultures", "prestige_victories",
//                            "technology_spread", "opening_book", "ruler_campaigns"
//               Medieval II  "unit_upgrades", "faith_leaders_and_holy_wars", "faith_yearly_practices"
// ============================================================================

return {
    enabled = null
    skip = []
    extra = []
}
