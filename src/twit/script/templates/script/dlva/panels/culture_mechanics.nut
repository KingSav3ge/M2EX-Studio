// ============================================================================
// dlva/panels/culture_mechanics.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// "Ways of Your People": living customs for each faction culture. Tournaments that win renown for your
// generals; rich cities that ask for a charter; merchant fleets; boyars who expect gifts from a new ruler;
// the intrigues of an imperial court and peace bought with gold; slave-soldier regiments that may rise;
// land grants for governors; tribute from subject towns and the 52-year New Fire. The player acts from a
// "Culture" panel page and answers cards; AI factions follow the same rules.
//
// HOW TO USE IT
//   This file is only data: a BOOK for 03_customs_engine.nut, which explains every key at its top. The groups
//   are cultures as named in descr_cultures.txt. The active examples use the six stock Medieval II cultures
//   (northern_european, southern_european, eastern_european, greek, middle_eastern, mesoamerican), stock
//   factions and stock units. MORE EXAMPLES below shows customs for cultures a mod adds (tribute demanded by
//   steppe riders, kin who join a war, caravan trade, praise songs that grow with conquest).
//   Trait names starting "Your_Trait_" are placeholders: add the traits to export_descr_character_traits.txt
//   (and their text to export_VnVs.txt), or remove the trait effects.
//
// NEEDS
//   ::dlvaCustoms (03_customs_engine.nut), ::dlvaInc (cards go through its queue)
// ============================================================================

// ======================================================================== MODDER DATA
local BOOK = {
    id = "cultures",
    groupBy = "culture",
    page = { name = "Culture", title = "Ways of Your People", subtitle = "Cultural traditions and news", order = 5, icon = "tab_realm",
        tip = "Culture: the ways of your people" },
    names = { northern_european = "Northern European", southern_european = "Southern European", eastern_european = "Eastern European",
        greek = "Greek", middle_eastern = "Middle Eastern", mesoamerican = "Mesoamerican" },
    customs = {
        northern_european = [
            { id = "tournament", name = "Tournaments", when = "button", button = "Host a tournament", cost = 3000, cooldown = 4,
              text = "Host a tournament at your capital. Up to four of your generals win renown in the lists, and the capital forgets its grievances.",
              effects = [ { fx = "trait", trait = "Your_Trait_Tourney", who = "generals", count = 4 }, { fx = "calm", at = "capital" } ],
              news = "{faction} holds a tournament. {n} knights win renown in the lists.",
              ai = { chance = 6, rich = 5 } },
        ],
        southern_european = [
            { id = "fleets", name = "Merchant fleets", when = "season", season = 1,
              text = "Every port sends out merchant fleets, and the chartered communes pay their dues each year.",
              effects = [ { fx = "money", n = 80, per = "port" } ], news = "Merchant fleets bring in {gold} florins." },
            { id = "commune_dues", name = "Communes", when = "season", season = 1,
              text = "Chartered communes pay their dues each year.",
              effects = [ { fx = "money", n = 200, per = "marked:charter" } ] },
            { id = "charter", name = "A charter of liberties", when = "ask", chance = 12, cooldown = 2,
              text = "A rich city asks for a charter. Grant it for a yearly income at the price of a little unrest, or refuse and face the city's anger.",
              askText = "{town} asks for a charter of liberties. Grant it?",
              town = { minPop = 12000, notCapital = true, unmarked = "charter", order = "largest" },
              effects = [ { fx = "mark", key = "charter" }, { fx = "unrest", n = 1, at = "town" } ],
              news = "{town} receives its charter. The commune will pay its dues each year.",
              decline = { effects = [ { fx = "unrest", n = 4, at = "town" } ], news = "{town} is refused a charter. The streets are angry." },
              ai = { yes = 60 } },
        ],
        eastern_european = [
            { id = "boyars", name = "The boyars", when = "ask", askWhen = "newRuler", costPerTown = 400, costMax = 6000,
              text = "When a new ruler takes the throne the boyars expect gifts; refuse and three towns stir.",
              askText = "The boyars expect gifts from the new ruler. Pay them?",
              news = "The boyars accept the gifts and kiss the new ruler's hand.",
              decline = { effects = [ { fx = "unrest", n = 3, at = "random", count = 3 } ], news = "The boyars are refused. {n} towns stir against the new ruler." },
              ai = { yes = "rich" } },
            { id = "frontier", name = "The frontier", when = "season", season = 1,
              text = "Settlers flow into small frontier villages, which grow faster.",
              effects = [ { fx = "grow", pct = 6, at = "small", maxLevel = 1, maxPop = 2500 } ] },
        ],
        greek = [
            { id = "court", name = "The imperial court", when = "chance", chance = 100, cooldown = 10,
              text = "Every ten years the court stirs: a purple-born heir, or a schemer among your generals.",
              roll = [ { weight = 1, effects = [ { fx = "trait", trait = "Your_Trait_PurpleBorn", who = "heir" } ], news = "The court hails the heir of {faction} as born in the purple." },
                       { weight = 1, effects = [ { fx = "trait", trait = "Your_Trait_Schemer", who = "courtier" } ], news = "Whispers at the court of {faction}: a general schemes for the throne." } ] },
            { id = "gold_peace", name = "Gold diplomacy", when = "button", button = "Buy peace", cost = 4000,
              text = "Gold and silk buy peace from an enemy.", pick = { war = true },
              effects = [ { fx = "money", on = "other", n = 4000 }, { fx = "stance", stance = "neutral" } ],
              news = "{faction} pays {gold} florins in gold and silk; {other} makes peace.",
              ai = { chance = 8, rich = 2 } },
        ],
        middle_eastern = [
            { id = "slave_soldiers", name = "Slave soldiers", when = "button", button = "Buy a regiment", cost = 2500,
              text = "Buy slave-soldier regiments at your capital; a realm that leans on too many may see them rise.",
              needs = { factions = ["egypt", "turks"] },
              effects = [ { fx = "unit", unit = { egypt = "Mamluks", turks = "Quapukulu" }, at = "capital" }, { fx = "tally", key = "slave_soldiers", add = 1 } ],
              news = "A regiment of slave soldiers is bought for the capital.",
              ai = { chance = 5, rich = 5 } },
            { id = "rising", name = "The regiments rise", when = "chance", chance = 3,
              text = "Too many slave-soldier regiments, and they rise in the capital.",
              needs = { tallyOver = { key = "slave_soldiers", perTowns = 0.5, plus = 1 } },
              effects = [ { fx = "unrest", n = 6, at = "capital" }, { fx = "tally", key = "slave_soldiers", keepPct = 50 } ],
              news = "The slave soldiers of {faction} rise in the capital and must be bought back." },
            { id = "iqta", name = "Iqta", when = "season", season = 1,
              text = "Governors hold land grants: income for the realm, and the grant marks the holder.",
              effects = [ { fx = "trait", trait = "Your_Trait_LandGrant", who = "governors" }, { fx = "money", n = 80, per = "governor" } ],
              news = "Land-grant holders send in {gold} florins." },
        ],
        mesoamerican = [
            { id = "tribute", name = "Tribute", when = "season", season = 1,
              text = "Subject towns pay tribute every year.",
              effects = [ { fx = "money", n = 70, per = "subject" } ], news = "Subject towns send tribute: {gold} florins." },
            { id = "new_fire", name = "The New Fire", when = "years", season = 1, everyYears = 52, fromYear = 1091,
              text = "Every 52 years the New Fire is drilled: joy if it catches, dread if the omens fail.",
              roll = [ { weight = 70, effects = [ { fx = "calm", at = "all" }, { fx = "grow", pct = 5, at = "all" } ],
                         news = "The New Fire catches. The world will last another 52 years: {faction} rejoices." },
                       { weight = 30, effects = [ { fx = "unrest", n = 3, at = "all" } ],
                         news = "The New Fire is slow to catch. Dread spreads through the towns of {faction}." } ] },
        ],
    }
}

// MORE EXAMPLES, for cultures a mod adds (copy an entry into BOOK.customs under your culture's name):
//   Tribute demand:  { id = "tribute_demand", name = "Tribute", when = "ask", askOther = true, chance = 100, cooldown = 2,
//                      text = "...", askText = "{faction} demands 400 florins in tribute. Pay?",
//                      pick = { weaker = true, war = false, notSameGroup = true, range = 140 },
//                      effects = [ { fx = "pay", n = 400, from = "other", to = "self" } ], news = "{other} pays tribute to {faction}.",
//                      decline = { effects = [ { fx = "stance", stance = "war" } ], news = "{other} refuses tribute. {faction} rides to war." },
//                      ai = { yes = 50 } }
//   Kin join a war:  { id = "confederacy", name = "Confederacies", when = "always", text = "...",
//                      effects = [ { fx = "kinJoinWar", chance = 25, range = 150 } ] }
//   Caravan trade:   { id = "caravans", name = "Caravans", when = "season", season = 2, text = "...",
//                      partners = { cultures = ["your_other_culture"], peace = true, max = 5 },
//                      effects = [ { fx = "money", n = 250, per = "partner" } ], news = "Caravans bring {gold} florins." }
//   Praise songs:    { id = "praise", name = "Praise songs", when = "always", text = "...",
//                      effects = [ { fx = "reignTrait", trait = "Your_Trait_Fame", steps = [2, 5, 10] } ] }
//   A ruler's deed:  { id = "hajj", name = "The Hajj", when = "button", button = "Make the Hajj", cost = 15000, text = "...",
//                      needs = { faiths = ["islam"], leaderLacks = "Your_Trait_Hajji" }, newsAll = true,
//                      effects = [ { fx = "trait", trait = "Your_Trait_Hajji", who = "leader" }, { fx = "favour", n = 3 } ],
//                      news = "{ruler} of {faction} makes the Hajj.", ai = { chance = 3, rich = 2 } }
//   Volunteers:      { id = "volunteers", name = "Volunteers", when = "chance", chance = 6, cooldown = 3, needs = { war = true },
//                      text = "...", effects = [ { fx = "unit", unit = { your_faction = "Your Unit" }, at = "random" } ],
//                      news = "Volunteers come to fight for {faction}." }
// ==================================================================== END MODDER DATA

local P = "[CULTURE] "
local function log(m) { try { println(P + m) } catch (e) {} }
local BOOT = { done = false }
local function boot() {
    if (BOOT.done || !("dlvaCustoms" in getroottable()) || !("dlvaInc" in getroottable())) return
    BOOT.done = true
    ::dlvaCustoms.register(BOOK)
}
try { boot() } catch (e) { log("boot failed: " + e) }
::events.on("campaignTick", function(...) { if (!BOOT.done) try { boot() } catch (e) { log("boot failed: " + e) } })
// Console: sq ::dlva_customs_probe("cultures")    sq ::dlva_cultures_toggle()
::dlva_cultures_toggle <- function() { try { return ::dlvaUI.kit.toggle("cultures") } catch (e) { return false } }
log("loaded")
