// ============================================================================
// dlva/models.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Plain data for the DLVA UI framework's panels, shared by the M2EX and the REX set. Each call reads a live
// game object once and returns an ordinary table, so a panel can draw it, keep it, or compare it with the
// last one without touching the engine again. A member the engine does not have reads as null, never an error.
//
//   ::dlvaModel.settlement(s)     name, owner, level, population, growth, order, income, tax, plague,
//                                 governor, buildings, garrison, queues, faith (M2EX) or culture (REX)
//   ::dlvaModel.army(a)           faction, general, units (name, men, experience, upgrades, mercenary), strength
//   ::dlvaModel.unit(u)           one unit, as in army().units
//   ::dlvaModel.mercenaries(x)    the mercenary pool of a region, a settlement or a region id: what can be hired
//   ::dlvaModel.character(c)      name, type, faction
//   ::dlvaModel.faction(f)        id, name, display name, money, culture
//
// Log lines start with "[DLVAUI]".
// ============================================================================

if (!("dlvaModel" in getroottable())) {
    local M = {}
    local function g(o, k, fb = null) {
        if (o == null) return fb
        try { local v = o[k]; return v == null ? fb : v } catch (e) { return fb }
    }
    local function callOn(o, k, fb, ...) {
        if (o == null) return fb
        try { local f = o[k]; if (f == null) return fb; local v = f.acall([o].extend(vargv)); return v == null ? fb : v } catch (e) { return fb }
    }
    local function engineName() {
        try { return ::dlvaUIArt.engine } catch (e) {}
        try { return ::scripting.port() == "romans" ? "rex" : "m2ex" } catch (e) {}
        return ""
    }

    M.faction <- function(f) {
        if (f == null) return null
        local culture = null
        try { culture = ::game.cultureName(g(f, "cultureId", -1)) } catch (e) {}
        return { id = g(f, "id", -1), name = g(f, "name", ""), displayName = g(f, "displayName", g(f, "name", "")),
            money = g(f, "money"), isPlayer = g(f, "isPlayerControlled", false), culture = culture }
    }

    M.character <- function(c) {
        if (c == null) return null
        local r = g(c, "record")
        local name = g(r, "displayName") ?? g(r, "fullName") ?? g(r, "shortName") ?? g(c, "typeName", "")
        return { name = name, type = g(c, "typeName", ""), faction = M.faction(g(c, "faction")),
            age = g(r, "age"), x = g(c, "x"), y = g(c, "y") }
    }

    M.unit <- function(u) {
        if (u == null) return null
        local t = g(u, "type")
        return { name = g(t, "displayName") ?? g(t, "name", "?"), typeName = g(t, "name", ""),
            card = g(t, "cardImage"), men = g(u, "soldiers", 0), maxMen = g(u, "soldiersMax", 0),
            experience = g(u, "experience", 0), armour = g(u, "armourLevel", 0), weapon = g(u, "weaponLevel", 0),
            mercenary = g(u, "isMercenary", false), general = g(u, "general") != null, upkeep = g(t, "upkeep") }
    }

    M.army <- function(a) {
        if (a == null) return null
        local units = []
        local men = 0
        local n = g(a, "unitCount", 0)
        for (local i = 0; i < n; i++) {
            local u = M.unit(callOn(a, "unit", null, i))
            if (u == null) continue
            men += u.men
            units.append(u)
        }
        return { faction = M.faction(g(a, "faction")), general = M.character(g(a, "leader")), units = units,
            men = men, strength = g(a, "strength"), isNavy = g(a, "isNavy", false),
            inSettlement = callOn(a, "inSettlement", false), tileX = g(a, "tileX"), tileY = g(a, "tileY") }
    }

    // M2EX: the share of each faith in the settlement. REX: the owner's culture (Rome has no faiths
    // unless the mod ships descr_beliefs).
    local function faith(s) {
        local out = []
        local count = 0
        try { count = ::game.religionCount() } catch (e) {}
        for (local i = 0; i < count; i++) {
            local share = callOn(s, "religion", null, i)
            if (share == null || share <= 0.0) continue
            local name = "" + i
            try { name = ::game.religionName(i) } catch (e) {}
            out.append({ id = i, name = name, share = share })
        }
        out.sort(@(a, b) b.share <=> a.share)
        return out
    }

    // "wooden_wall" -> "Wooden wall", for the few things the game has no shown name for.
    local function plain(id) {
        local t = id.replace("_", " ")
        return t == "" ? t : t.slice(0, 1).toupper() + t.slice(1)
    }
    local TAX = ["Low", "Normal", "High", "Very high"]

    M.settlement <- function(s) {
        if (s == null || !g(s, "valid", true)) return null
        local st = callOn(s, "stats", null)
        local buildings = []
        local n = g(s, "buildingCount", 0)
        for (local i = 0; i < n; i++) {
            local b = callOn(s, "building", null, i)
            if (b == null) continue
            local lv = g(b, "level", 0), kind = g(b, "type"), title = null, line = null
            try { title = ::buildings.levelText(::buildings.level(kind, lv), g(b, "factionId", -1), 0) } catch (e) {}
            try { line = ::buildings.displayName(kind) } catch (e) {}
            local levelId = g(b, "levelName", ""), chainId = g(b, "chainName", "")
            buildings.append({ chain = chainId, level = lv, levelName = levelId, health = g(b, "health", 100),
                title = title == null || title == "" ? plain(levelId) : title,
                chainTitle = line == null || line == "" ? plain(chainId) : line })
        }
        local region = null
        try { region = ::stratMap.region(g(s, "regionId", -1)) } catch (e) {}
        local owner = M.faction(g(s, "owner"))
        return {
            name = g(s, "displayName") ?? g(s, "name", ""), id = g(s, "name", ""), region = g(region, "displayName") ?? g(region, "name", ""),
            regionId = g(s, "regionId", -1), owner = owner, level = g(s, "level", 0), isCastle = g(s, "isCastle", false),
            isCapital = g(s, "isCapital", false), population = g(s, "population", 0),
            growth = g(st, "populationGrowth"), order = g(st, "publicOrder"), income = g(st, "netIncome"),
            tax = g(s, "taxLevel"), taxName = g(TAX, g(s, "taxLevel", -1)), turmoil = g(s, "turmoil", 0), plagued = g(s, "plagued", false),
            governor = M.character(g(s, "governor")), governorYears = g(s, "governorYearsInPost", 0),
            buildings = buildings, garrison = M.army(g(s, "army")),
            constructionQueue = g(s, "constructionQueueCount", 0), recruitmentQueue = g(s, "recruitmentQueueCount", 0),
            hasPort = g(s, "hasPort", false), sieges = g(s, "siegeCount", 0),
            faith = engineName() == "rex" ? [] : faith(s), culture = owner?.culture,
            stats = st, tileX = g(s, "tileX"), tileY = g(s, "tileY")
        }
    }

    // A region, a settlement, or a region id.
    M.mercenaries <- function(x) {
        local region = x
        if (typeof x == "integer") { try { region = ::stratMap.region(x) } catch (e) { region = null } }
        else if (g(x, "mercenaryPool") == null && g(x, "regionId") != null) { try { region = ::stratMap.region(x.regionId) } catch (e) { region = null } }
        local pool = g(region, "mercenaryPool")
        local out = { pool = g(pool, "name", ""), region = g(region, "displayName") ?? g(region, "name", ""), units = [] }
        local n = g(pool, "unitCount", 0)
        for (local i = 0; i < n; i++) {
            local e = callOn(pool, "unit", null, i)
            if (e == null) continue
            local t = g(e, "unitType")
            out.units.append({ name = g(t, "displayName") ?? g(t, "name", "?"), typeName = g(t, "name", ""), card = g(t, "cardImage"),
                available = g(e, "available", 0.0), cost = g(e, "cost", 0), experience = g(e, "experience", 0),
                max = g(e, "maxUnits", 0), replenishMin = g(e, "replenishMin", 0.0), replenishMax = g(e, "replenishMax", 0.0),
                upkeep = g(t, "upkeep"), soldiers = g(t, "soldierCount") })
        }
        return out
    }

    ::dlvaModel <- M
}
return ::dlvaModel
