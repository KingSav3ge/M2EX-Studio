// ============================================================================
// local_unit_names.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Shows units under the player faction's own name, e.g. 'Local Name (Common Name)', by writing
// UnitType.displayName during the human turn and restoring on unload.
//
// SETTINGS
//   LN table faction -> {unit type: display name}. Never write UnitType.name (that is the EDU key the
//   save stores; renaming it broke save loading).
//
// local unit names - shows every unit under the PLAYER faction's own name,
// with the common name in brackets, e.g. "Gueteurs de la Ville (Town Militia)".
//
// M2EX keeps one displayed name per unit type, so during the human faction's
// turn this module writes UnitType.displayName for every type the player owns, from
// the table below. Never write UnitType.name: it is the EDU type key the save
// stores, and changing it stops saves from loading.
// Nothing is written to the mod's files or the save; remove
// the file and the old names come back on the next load. Signature units have
// their own records and text entries and are not touched here.
//
// Pattern copied from the engine's shipped modules/recruit_order.nut.
// Log lines start with "[DLVA-NAMES]".
// ============================================================================
local PREFIX = "[DLVA-NAMES] "
local function ln_log(m) { println(PREFIX + m) }

local LN = {
    "abbasids": { "Arab_Cavalry": "Fursan al-'Arab (Arab Cavalry)", "Desert_Archers": "Rumat al-Badiya (Desert Archers)", "Desert_Cavalry": "Khayyala al-Badiya (Desert Cavalry)", "Dismounted_Arab_Cavalry": "Rajjala al-'Arab (Arab Infantry)", "Dismounted_Ghulams": "Ghilman Mushat (Dismounted Ghulams)", "Ghulams": "Ghilman al-Khalifa (Ghulams)", "Hashishim": "Fida'iyyun (Hashashim)", "Kurdish_Javelinmen": "Akrad Zarraqun (Kurdish Javelinmen)", "ME_Archer_Militia": "Rumat al-Ahdath (Archer Militia)", "ME_Ballista": "Qaws al-Ziyar (Ballista)", "ME_Bodyguard": "Hashiyat al-Khalifa (Bodyguard)", "ME_Bombard": "Midfa' Kabir (Bombard)", "ME_Cannon": "Midfa' (Cannon)", "ME_Catapult": "'Arrada (Catapult)", "ME_Grand_Bombard": "Midfa' Kabir (Grand Bombard)", "ME_Halberd_Militia": "Ahdath bil-Hirab (Halberd Militia)", "ME_Mangonel": "'Arrada (Mangonel)", "ME_Peasant_Archers": "Rumat al-Qura (Peasant Archers)", "ME_Peasants": "Fallahun (Peasants)", "ME_Spear_Militia": "Rimah al-Ahdath (Spear Militia)", "ME_Trebuchet": "Manjaniq (Trebuchet)", "Mamluk_Archers": "Rumat al-Mamalik (Mamluk Archers)", "Mamluks": "Mamalik (Mamluks)", "Muslim_Swordsmen": "Mubarizun (Muslim Swordsmen)", "Naffatun": "Naffatun (Naffatun)", "Saracen_Militia": "'Ayyarun Baghdad (Saracen Militia)", "Tabardariyya": "Tabardariyya (Tabardariyya)" },
    "abenaki_communities": { "Aztec_Bodyguard": "Sachem's Guard (Bodyguard)", "DLVA_Americas_Bowmen": "Abenaki Bowmen (Bowmen)", "DLVA_Americas_Dart_Throwers": "Abenaki Dart Throwers (Dart Throwers)", "DLVA_Americas_Levy": "Abenaki Levy (Village Levy)", "DLVA_Americas_Spearmen": "Abenaki Spearmen (Spear Warriors)", "DLVA_Americas_Veterans": "Abenaki Veterans (Veteran Warriors)", "DLVA_Americas_Warriors": "Abenaki Club Warriors (Club Warriors)" , "DLVA_Reg_Chichimec_Spearmen": "Forest Spearmen (Spear Warriors)", "DLVA_Reg_Holkan_Spearmen": "Palisade Defenders (Spear Warriors)", "DLVA_Reg_Island_Bowmen": "Woodland Bowmen (Bowmen)", "DLVA_Reg_Macana_Warriors": "Mourning War Party (Club Warriors)", "DLVA_Reg_Otomi_Warriors": "Longhouse Veterans (Veteran Warriors)", },
    // Add your own rows in the same shape.
}

local ln_real = {}      // type index -> original displayed name
local ln_faction = null // faction the names are applied for

local function ln_faction_name(f) {
    if (f == null) return null
    foreach (k in ["name", "internalName"]) {
        try { local v = f[k]; if (typeof v == "string" && v.len() > 0) return v } catch (e) {}
    }
    try { return f.record.name } catch (e) {}
    return null
}

local function ln_campaign() {
    try { local c = ::Campaign.current(); if (c != null && c.isOpen) return c } catch (e) {}
    return null
}

// M2EX has no root campaign table: the campaign is ::Campaign.current().
local function ln_player() {
    local c = ln_campaign()
    if (c == null) return null
    try { local f = c.playerFaction(0); if (f != null) return f } catch (e) {}
    try {
        local id = ::game.localFactionId(), n = ::game.factionCount()
        for (local i = 0; i < n; i++) { local f = ::game.faction(i); if (f != null && f.id == id) return f }
    } catch (e) {}
    return null
}

// Only act inside your own mod: the file may sit in the game-wide script folder.
local function ln_is_dlva() {
    local c = ln_campaign()
    if (c == null) return false
    try { if (c.factionByName("zengids_mosul") != null) return true } catch (e) {}
    try {
        local n = ::game.factionCount()
        for (local i = 0; i < n; i++) { local f = ::game.faction(i); if (f != null && f.name == "zengids_mosul") return true }
    } catch (e) {}
    return false
}

local function ln_restore() {
    foreach (i, v in ln_real) {
        try { local t = ::units.at(i); if (t != null) t.displayName = v } catch (e) {}
    }
    ln_real = {}
    ln_faction = null
}

local function ln_apply(fname) {
    if (fname == null || !(fname in LN)) return
    if (ln_faction == fname) return
    ln_restore()
    local map = LN[fname]
    local n = 0, done = 0
    try { n = ::units.count() } catch (e) { ln_log("unit types cannot be read: " + e); return }
    for (local i = 0; i < n; i++) {
        local t = null
        try { t = ::units.at(i) } catch (e) {}
        if (t == null) continue
        local d = null
        try { d = t.dictionary } catch (e) {}
        if (d == null || !(d in map)) continue
        try {
            if (!(i in ln_real)) ln_real[i] <- t.displayName
            t.displayName = map[d]
            done++
        } catch (e) { ln_log("type " + i + ": " + e) }
    }
    ln_faction = fname
    ln_log("local names for " + fname + ": " + done + " unit types")
}

local function ln_apply_player() {
    if (!ln_is_dlva()) { ln_log("not a DLVA campaign, or no campaign open; local names off"); return }
    local f = ln_player()
    if (f == null) { ln_log("player faction not found; local names off"); return }
    ln_apply(ln_faction_name(f))
}

local function ln_listen(name, handler) {
    try { ::events.on(name, handler) } catch (e) { ln_log("events.on(" + name + ") failed: " + e) }
}
ln_listen("campaignMapLoaded", @(...) ln_apply_player())
ln_listen("FactionTurnStart", function(e) {
    try { if (e.faction.isPlayerControlled == 1 || e.faction.isPlayerControlled == true) ln_apply(ln_faction_name(e.faction)) } catch (err) {}
})
ln_listen("unloadCampaign", @(...) ln_restore())
getroottable().dlva_names_off <- ln_restore
getroottable().dlva_names_for <- @(f) ln_apply(f)
ln_log("module loaded")
ln_apply_player()
