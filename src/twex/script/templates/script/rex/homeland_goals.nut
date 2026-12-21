// ============================================================================
// homeland_goals.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Gives small or out-of-the-way realms a reason to look after their home town. Each listed realm has a home
// region with two rules: a seasonal return (a little money once a year, in its season, when the home meets
// the rule; AI and player alike) and a one-time goal (a larger sum, player only, with a notice). A rule can
// ask for working buildings of given chains (health 75 or more), a garrison of so many units, a reserve of
// florins in the treasury, trade rights with one of a list of partners, and (goal only) a year from which it
// counts. Nothing is paid while the home is lost or under siege.
//
// HOW TO USE IT
//   All the data is in PROFILES, keyed by descr_sm_factions name. The engine names no faction or region. A row:
//     home = "Region_Province"
//     annual = { title, season (0 winter .. 3 autumn), reward, buildings = [chains], garrison, reserve, partners }
//     goal   = { title, reward, buildings, garrison, reserve, partners, year }      (any rule may be left out)
//   Building chains are the names after "building" in export_descr_buildings.txt. The examples use stock
//   1080 realms, regions and chains.
//
// NEEDS
//   ::dlvaInc (01_event_engine, optional: season and year); ::persistent.dlvaHomelands
// ============================================================================

// ======================================================================== MODDER DATA
local MOD = null     // your mod folder name (::game.modName()), or null to run under any mod
local PROFILES = {
    venice = {
        home = "Venice_Province",
        annual = { title = "The Rialto fair", season = 2, reward = 200, buildings = ["market"], partners = ["byzantium"] },
        goal = { title = "Queen of the Adriatic", reward = 800, buildings = ["market", "port"], garrison = 4 }
    },
    egypt = {
        home = "Cairo_Province",
        annual = { title = "The Nile flood", season = 3, reward = 180, buildings = ["hinterland_farms"] },
        goal = { title = "The granaries of Egypt", reward = 700, buildings = ["hinterland_farms", "market"], reserve = 5000 }
    },
    byzantium = {
        home = "Constantinople_Province",
        annual = { title = "The city's tolls", season = 1, reward = 220, buildings = ["market"], garrison = 4 },
        goal = { title = "Guard the Queen of Cities", reward = 900, garrison = 8, year = 1090 }
    }
}
// ==================================================================== END MODDER DATA

local function log(m) { try { ::println("[HOMELANDS] " + m) } catch (e) {} }
local REG = { byName = null }
local function regionNamed(name) {
    if (REG.byName == null) {
        REG.byName = {}
        try {
            local n = ::stratMap.regionCount()
            for (local i = 0; i < n; i++) { local r = ::stratMap.region(i); if (r != null) REG.byName[r.name] <- r }
        } catch (e) { log("region scan failed: " + e) }
    }
    return name in REG.byName ? REG.byName[name] : null
}
local function homeOf(profile, faction) {
    local r = regionNamed(profile.home)
    if (r == null) return null
    local s = null
    try { s = r.settlement } catch (e) { return null }
    try { return s != null && s.owner != null && s.owner.id == faction.id ? s : null } catch (e) { return null }
}
local function hasPartner(campaign, faction, partners) {
    foreach (name in partners) {
        try {
            local partner = campaign.factionByName(name)
            if (partner == null || partner.settlementCount == 0) continue
            local d = campaign.diplomacyWith(faction.id, partner.id)
            if (d != null && d.hasTradeRights) return true
        } catch (e) {}
    }
    return false
}
local function qualifies(rule, campaign, faction, home) {
    if ("buildings" in rule) foreach (chain in rule.buildings) {
        local b = null
        try { b = home.buildingOfChain(chain) } catch (e) { return false }
        if (b == null || b.health < 75) return false
    }
    if ("garrison" in rule) { try { if (home.army == null || home.army.unitCount < rule.garrison) return false } catch (e) { return false } }
    if ("reserve" in rule && faction.money < rule.reserve) return false
    if ("partners" in rule && !hasPartner(campaign, faction, rule.partners)) return false
    return true
}
local function credit(faction, amount) {
    local before = faction.money
    faction.money = before + amount
    return faction.money == before + amount
}
local function notice(rule, summary) {
    try { ::game.showHistoricEvent("points", rule.title, summary + " +" + rule.reward + " florins.") } catch (e) { log("notice failed: " + e) }
}
local function yearNow(campaign) {
    try { return ::dlvaInc.quarter() / 4 } catch (e) {}
    try { return campaign.year.tointeger() } catch (e) {}
    return null
}
local function inSeason(campaign, season) {
    try { return ::dlvaInc.covers(season) } catch (e) {}
    try { return campaign.season == season } catch (e) {}
    return false
}
local function updateFaction(faction) {
    if (faction == null || !(faction.name in PROFILES)) return
    local profile = PROFILES[faction.name], campaign = ::Campaign.current()
    local year = yearNow(campaign)
    if (campaign == null || year == null) return
    local home = homeOf(profile, faction)
    if (home == null || home.siegeCount > 0) return
    if (!("dlvaHomelands" in ::persistent)) ::persistent.dlvaHomelands <- {}
    local records = ::persistent.dlvaHomelands
    if (!(faction.name in records)) records[faction.name] <- { lastYear = -1, completed = 0 }
    local record = records[faction.name], player = false
    try { player = faction.isPlayerControlled == true || faction.isPlayerControlled == 1 } catch (e) {}
    if ("goal" in profile) {
        local goal = profile.goal
        if (player && record.completed == 0 && (!("year" in goal) || year >= goal.year) &&
            qualifies(goal, campaign, faction, home) && credit(faction, goal.reward)) {
            record.completed = 1
            notice(goal, "Home objective complete.")
        }
    }
    if ("annual" in profile) {
        local annual = profile.annual
        if (record.lastYear < year && inSeason(campaign, annual.season) &&
            qualifies(annual, campaign, faction, home) && credit(faction, annual.reward)) {
            record.lastYear = year
            if (player) notice(annual, "Seasonal return.")
        }
    }
}
::events.on("unloadCampaign", function(...) { REG.byName = null })   // region handles do not survive a reload
local function modOk() {
    if (MOD == null) return true
    try { return ::game.modName() == MOD } catch (e) { return false }
}
if (modOk()) {
    ::events.on("FactionTurnStart", function(event) {
        try { updateFaction(event.faction) } catch (e) { log("faction turn failed: " + e) }
    })
}
// Console: sq ::dlva_homelands_probe()   every home region checked
::dlva_homelands_probe <- function() {
    REG.byName = null
    local bad = 0
    foreach (name, p in PROFILES) {
        if (regionNamed(p.home) == null) { bad++; log("NOT FOUND region " + p.home + " (" + name + ")") }
        try { if (::Campaign.current().factionByName(name) == null) { bad++; log("NOT FOUND faction " + name) } } catch (e) {}
    }
    try { foreach (k, v in ::persistent.dlvaHomelands) log(k + ": last year paid " + v.lastYear + ", goal " + (v.completed == 1 ? "done" : "open")) } catch (e) {}
    return bad + " bad names"
}
log("loaded")
