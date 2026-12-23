// ============================================================================
// dlva/panels/faith_yearly_practices.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Gives every faith something of its own to do each year: a pilgrimage for the ruler, endowed monasteries
// and pious foundations that calm a town for twenty years, summer festivals at the sacred groves, a
// sacrifice that blesses the generals until spring, persecution by neighbours of another faith and the
// shelter that wards it off. The player acts from a "Faith" panel page; AI factions follow the same rules.
//
// HOW TO USE IT
//   This file is only data: a BOOK for 03_customs_engine.nut, which explains every key at its top. The groups
//   are faiths as named in descr_religions.txt. The active examples use the five stock Medieval II faiths
//   (catholic, orthodox, islam, pagan, heretic). MORE EXAMPLES below shows the other kinds of custom
//   (a loan, omens, a mission into an enemy's towns, income from foreign courts) for faiths a mod adds.
//   Trait names starting "Your_Trait_" are placeholders: add the traits to export_descr_character_traits.txt
//   (and their text to export_VnVs.txt), or remove the trait effects.
//
// NEEDS
//   ::dlvaCustoms (03_customs_engine.nut), ::dlvaInc; favour effects write
//   ::persistent.dlvaFaiths when faith_leaders_and_holy_wars.nut is loaded (and do nothing when it is not)
// ============================================================================

// ======================================================================== MODDER DATA
local BOOK = {
    id = "faithways",
    groupBy = "faith",
    page = { name = "Faith", title = "Ways of the Faith", subtitle = "The practices of your faith", order = 7, icon = "tab_realm",
        tip = "Faith: the yearly practices of your faith, and what you can do" },
    names = { catholic = "Catholic", orthodox = "Orthodox", islam = "Islam", pagan = "The Old Gods", heretic = "The Perfect" },
    customs = {
        catholic = [
            { id = "pilgrimage", name = "Pilgrimage", when = "button", button = "Go on pilgrimage", cost = 6000,
              text = "Your ruler may take the pilgrim's staff to Rome or Jerusalem. He returns known for his piety, and the Pope looks on your realm with favour.",
              needs = { leaderLacks = "Your_Trait_Pilgrim" }, tip = "Piety for your ruler, favour with the Pope.",
              effects = [ { fx = "trait", trait = "Your_Trait_Pilgrim", who = "leader" }, { fx = "favour", n = 2 } ],
              news = "{ruler} of {faction} returns from pilgrimage.", newsAll = true,
              ai = { chance = 3, rich = 3 } },
        ],
        orthodox = [
            { id = "monastery", name = "Monastic endowments", when = "button", button = "Endow a monastery", cost = 3000,
              text = "Endow a monastery in one of your towns. The monks calm the town and draw settlers to it every spring for twenty years.",
              town = { unmarked = "monastery", order = "worst" }, tip = "Goes to your most restless town that has none yet.",
              effects = [ { fx = "mark", key = "monastery", years = 20 }, { fx = "unrest", n = -2, at = "town" } ],
              news = "A monastery is endowed at {town}. The monks begin to clear the land.",
              ai = { chance = 4, rich = 3 } },
            { id = "monastery_spring", name = "The monasteries", when = "season", season = 1,
              text = "Every spring the endowed monasteries calm their towns and draw settlers.",
              effects = [ { fx = "unrest", n = -1, at = "marked:monastery" }, { fx = "grow", pct = 2, at = "marked:monastery" } ] },
        ],
        islam = [
            { id = "waqf", name = "Waqf", when = "button", button = "Endow a waqf", cost = 4000,
              text = "Endow a waqf, a pious foundation of mosques, schools and fountains, in one of your towns. Its unrest falls every spring for twenty years.",
              town = { unmarked = "waqf", order = "worst" }, tip = "Goes to your most restless town that has none yet.",
              effects = [ { fx = "mark", key = "waqf", years = 20 }, { fx = "unrest", n = -2, at = "town" } ],
              news = "A waqf is endowed at {town}: a mosque, a school and a fountain for the town.",
              ai = { chance = 4, rich = 3 } },
            { id = "waqf_spring", name = "The foundations", when = "season", season = 1,
              text = "Every spring the pious foundations calm their towns.",
              effects = [ { fx = "unrest", n = -1, at = "marked:waqf" } ] },
        ],
        pagan = [
            { id = "groves", name = "Sacred groves", when = "season", season = 2,
              text = "At midsummer the people gather at the sacred groves, and the villages grow.",
              effects = [ { fx = "grow", pct = 3, at = "small", maxLevel = 2 } ],
              news = "Midsummer fires burn in the sacred groves. The villages grow." },
            { id = "sacrifice", name = "Sacrifice to the thunder god", when = "button", button = "Make the sacrifice", cost = 2000, cooldown = 1,
              text = "A white horse is given to the thunder god in the sacred grove. Up to four commanders ride under his eye until spring.",
              effects = [ { fx = "trait", trait = "Your_Trait_ThunderBlessing", who = "generals", count = 4, lapse = true } ],
              news = "A white horse is given to the thunder god. {n} commanders ride under his eye until spring.",
              needs = { war = true }, ai = { chance = 30, rich = 3 } },
        ],
        heretic = [
            { id = "perfecti", name = "The Perfecti preach", when = "season", season = 1,
              text = "The Perfecti preach in your towns and the faithful multiply.",
              effects = [ { fx = "grow", pct = 2, at = "all" } ] },
            { id = "persecution", name = "Persecution", when = "chance", chance = 25, season = 3,
              text = "Catholic neighbours persecute the Perfecti. Shelter them, or a town suffers.",
              pick = { faiths = ["catholic"], range = 160 }, needs = { noWard = "shelter" },
              effects = [ { fx = "unrest", n = 3, at = "random", count = 1 } ],
              news = "{other} sends inquisitors among the Perfecti. A town of {faction} is in uproar." },
            { id = "shelter", name = "Shelter the Perfecti", when = "button", button = "Shelter the Perfecti", cost = 1500,
              text = "Hide the Perfecti in castles and farmhouses: no persecution this year.",
              needs = { noWard = "shelter" }, effects = [ { fx = "ward", key = "shelter", years = 1 } ],
              news = "The Perfecti are hidden. The persecutors will find no one this year.",
              ai = { chance = 20, rich = 3 } },
        ],
    }
}

// MORE EXAMPLES, for faiths a mod adds (copy an entry into BOOK.customs under your faith's name):
//   Bankers' loan:      { id = "loan", name = "The community's bankers", when = "button", button = "Borrow 10000 florins",
//                         text = "...", effects = [ { fx = "loan", amount = 10000, repay = 12500, years = 5 } ],
//                         news = "The bankers lend {gold} florins.", ai = { chance = 20, rich = 0 } }
//   Spring omens:       { id = "omens", name = "Omens of the sky", when = "season", season = 1, text = "...",
//                         roll = [ { weight = 60, effects = [ { fx = "trait", trait = "Your_Trait_SkyFavour", who = "leader", lapse = true },
//                                                         { fx = "unrest", n = -2, at = "all" } ], news = "The shamans read a fair sky." },
//                                  { weight = 40, effects = [ { fx = "unrest", n = 1, at = "all" } ], news = "The shamans read an ill omen." } ] }
//   Mission to a foe:   { id = "mission", name = "Missionaries", when = "button", button = "Send missionaries", cost = 2500, cooldown = 3,
//                         text = "...", pick = { war = true }, effects = [ { fx = "unrest", on = "other", n = 3, at = "random", count = 2 } ],
//                         news = "Missionaries turn the people of {other} against their rulers.", ai = { chance = 5, rich = 3 } }
//   Foreign courts:     { id = "physicians", name = "Physicians and scribes", when = "season", season = 2, text = "...",
//                         partners = { notFaiths = ["catholic", "orthodox"], peace = true, range = 170, max = 5 },
//                         effects = [ { fx = "money", n = 150, per = "partner" } ], news = "Foreign courts send {gold} florins." }
//   Printing presses:   { id = "presses", name = "The printing press", when = "season", season = 1, text = "...",
//                         effects = [ { fx = "money", n = 60, per = "large:8000" } ], news = "The presses pay {gold} florins." }
//   Festival offering:  { id = "festival", name = "Festival", when = "season", season = 2, costPerTown = 50, text = "...",
//                         effects = [ { fx = "unrest", n = -2, at = "all" } ], news = "The festival fills every town ({n})." }
//   New ruler blessed:  { id = "ancestors", name = "The ancestors", when = "newRuler", text = "...",
//                         effects = [ { fx = "unrest", n = -2, at = "all" } ], news = "The ancestors bless {ruler}." }
// ==================================================================== END MODDER DATA

local P = "[FAITHWAYS] "
local function log(m) { try { println(P + m) } catch (e) {} }
local BOOT = { done = false }
local function boot() {
    if (BOOT.done || !("dlvaCustoms" in getroottable()) || !("dlvaInc" in getroottable())) return
    BOOT.done = true
    ::dlvaCustoms.register(BOOK)
}
try { boot() } catch (e) { log("boot failed: " + e) }
::events.on("campaignTick", function(...) { if (!BOOT.done) try { boot() } catch (e) { log("boot failed: " + e) } })
// Console: sq ::dlva_customs_probe("faithways")    sq ::dlva_faithways_toggle()
::dlva_faithways_toggle <- function() { try { return ::dlvaUI.kit.toggle("faithways") } catch (e) { return false } }
log("loaded")
