// ============================================================================
// dlva/panels/technology_spread.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Faction-by-faction technology spread: per-round rolls boosted by homeland, neighbours, war, ports,
// required buildings; learning a tech grants units per faction (UnitType.setOwnership) and retires
// others; optional ocean attrition, contact, virgin-soil epidemics, colonial AI.
//
// SETTINGS
//   TECHS table, spheres, regions (COAST, AMERICAS, homelands), unit grants, CFG switches. Grants are
//   not saved: re-applied on load from ::persistent.
//   CODE: one short code per technique. The script sets the event counter dt_<code>_<faction> to 1 on
//   learning and on every load, so recruit lines in export_descr_buildings.txt can ask for
//   "and event_counter dt_<code>_<faction> 1". Install the script before such lines.
//
// NEEDS
//   ::dlvaGame (dlva/game_core.nut)
//   ::dlvaTechVolatile, ::dlvaUI, ::persistent.dlvaTech
//
//
// Technology - faction-by-faction spread of military and civil techniques,
// from the campaign's first year on
// The tables below were generated from a hand-edited table; here you edit them directly.
//
// Each round every faction rolls for each tech of its sphere that has reached
// its earliest year: a base chance, more when it holds land in the tech's
// homeland, borders a faction that has it, is at war with one, or holds ports,
// and only when it has the building the tech needs. A faction that learns a
// tech may field its units (unit ownership, granted per faction) and loses the
// units the tech retires. Event counters are world-wide, so they are not used
// for this; gunpowder_discovered is still set once, when the first faction
// learns gunpowder, so the gunsmith buildings open.
//
// Also, each behind a switch in CFG:
//   ocean     fleets without oceanic navigation lose crew on the open Atlantic
//             (Norse route exempt above GEO.norseY);
//   contact   Old World stacks west of GEO.contactX mark nearby American peoples
//             as contacted; contact starts their adaptation clock;
//   epidemic  contact brings a virgin-soil epidemic that spreads to
//             neighbouring American regions and burns out after CFG.epiTurns;
//   colonial  AI sea powers with oceanic navigation aim naval invasions at
//             American landing regions.
//
// Screen: "Technology" button under "Victories", or sq ::dlva_tech_toggle().
// Console: sq ::dlva_tech_probe()   API check, logged;
//          sq ::dlva_tech_grant("spain", "tech_oceanic_navigation")
//          sq ::dlva_tech_force_turn()
// Log lines start with "[TECH]". Save state: ::persistent.dlvaTech.
// ============================================================================

// Turn counts in this file are written for 4 turns a year; T4(n) gives the same span of years at
// your campaign's own rate (from the descr_strat timescale; 2 when it cannot be read).
local function dlvaTpy() {
    try { return ::dlvaGame.turnsPerYear() } catch (e) {}
    return 2
}
local DLVA_TPY = dlvaTpy()
local function T4(n) { local v = (n * DLVA_TPY + 2) / 4; return v < 1 ? 1 : v }
local P = "[TECH] "
// random numbers: Quirrel keeps rand in the "math" module; fall back to ::rand, then a small LCG
local RNG = { f = null, s = 1180 }
try { RNG.f = require("math").rand } catch (e) {}
local function dlvaRnd() {
    if (RNG.f != null) { try { return RNG.f() } catch (e) { RNG.f = null } }
    try { return ::rand() } catch (e) {}
    RNG.s = (RNG.s * 1103515245 + 12345) & 0x7fffffff
    return RNG.s >> 8
}
local function log(m) { try { println(P + m) } catch (e) {} }
local function S(v) { try { return v == null ? "" : v.tostring() } catch (e) { return "" } }
// A sphere key as a name: "middle_eastern" reads "Middle eastern".
local function sphereName(key) {
    local t = S(key)
    if (t == "") return t
    local out = ""
    for (local i = 0; i < t.len(); i++) { local ch = t.slice(i, i + 1); out += ch == "_" ? " " : ch }
    return out.slice(0, 1).toupper() + out.slice(1)
}
local ui = { canvas = 0, open = false, font = null, title = null, toast = null, toastFrames = 0, pending = null, scroll = 0 }

// ---------------------------------------------------------------- settings
local CFG = {
    startYear = 1080, turnsPerYear = DLVA_TPY,   // used only when the campaign's year cannot be read
    ocean = true, oceanLoss = 0.5, norseLoss = 0.1,
    contact = true, contactRadius = 60,          // tiles
    epidemic = true, epiTurns = T4(12), epiSpread = 0.3, epiGarrisonLoss = 0.25,
    colonial = true, colonialCooldown = T4(20), colonialMoney = 8000,
    colonialFactions = ["spain", "portugal", "england", "france", "venice", "moors", "turks", "sicily"],
    eventPicture = "points",
}

// ======================================================================== MODDER DATA
// The rows below are the base game's grand campaign (its factions, regions, buildings and units).
// GEO: contactX = Old World armies west of this tile column are in the New World; norseY = fleets north of this
// row sail the northern route (lower losses); set it above the map's height when you have no such route.
local GEO = { contactX = 40, norseY = 999, reformY = 999 }
local PACE = { origin = 0.01, spread = 0.25 }
// TECHS: year = earliest year; spheres = who can learn it; origins = homelands (MACRO_OF) where it is learned
// first; baseP / neigh / war / port = the yearly chance and what a neighbour who knows it, a war with one, and a
// port add; gates = [[building, level], ...] one of which the realm must have; unlocks / retires = units of
// export_descr_unit.txt the realm may field, or stops fielding, once it knows the technique. Only the trebuchet
// row changes recruitment here: the base game opens its own gunpowder units with the gunpowder_discovered event.
local TECHS = [
    { id = "tech_vertical_windmills", name = "Post and Vertical Windmills", year = 1185, spheres = ["europe"], origins = ["british_isles", "france"], baseP = 0.006, neigh = 0.02, war = 0.0, port = 0.0, gates = [], contact = 0, unlocks = [], retires = [], desc = "Geared post windmills harness the wind on flatlands without fast rivers, and grain yields rise." },
    { id = "tech_counterweight_siege", name = "Counterweight Trebuchet", year = 1190, spheres = ["europe", "mena"], origins = ["levant", "balkans", "anatolia", "italy"], baseP = 0.005, neigh = 0.025, war = 0.03, port = 0.0, gates = [["siege", 0], ["castle_siege", 0]], contact = 0, unlocks = ["NE Trebuchet", "EE Trebuchet", "GR Trebuchet", "ME Trebuchet", "AS Trebuchet"], retires = [], desc = "Heavy counterweight arms hurl great stones against the highest curtain walls." },
    { id = "tech_sternpost_rudder", name = "Sternpost Rudder and Cog", year = 1200, spheres = ["europe"], origins = ["scandinavia", "germany", "british_isles"], baseP = 0.005, neigh = 0.02, war = 0.0, port = 0.02, gates = [["port", 0], ["castle_port", 0]], contact = 0, unlocks = [], retires = [], desc = "A rudder hung on the sternpost steers deep, round ships that carry more grain, wool and men." },
    { id = "tech_paper_mills", name = "Paper Mills", year = 1150, spheres = ["mena", "europe"], origins = ["levant", "egypt", "iberia"], baseP = 0.004, neigh = 0.02, war = 0.0, port = 0.01, gates = [], contact = 0, unlocks = [], retires = [], desc = "Water-driven mills beat rags into paper, and chanceries and merchants keep cheaper records." },
    { id = "tech_plate_armour", name = "Plate Armour", year = 1330, spheres = ["europe"], origins = ["italy", "germany"], baseP = 0.004, neigh = 0.03, war = 0.03, port = 0.0, gates = [["smith", 0], ["castle_smith", 0]], contact = 0, unlocks = [], retires = [], desc = "Shaped steel plates replace mail on the men who can pay for them." },
    { id = "tech_gunpowder", name = "Gunpowder Artillery", year = 1320, spheres = ["europe", "mena"], origins = ["italy", "iberia", "anatolia", "levant"], baseP = 0.004, neigh = 0.03, war = 0.04, port = 0.0, gates = [["siege", 0], ["castle_siege", 0]], contact = 0, unlocks = [], retires = [], desc = "Saltpetre, sulphur and charcoal throw stone and iron shot from bound iron tubes." },
    { id = "tech_pike_squares", name = "Pike Squares", year = 1420, spheres = ["europe"], origins = ["germany", "italy", "iberia"], baseP = 0.004, neigh = 0.03, war = 0.04, port = 0.0, gates = [["barracks", 0], ["castle_barracks", 0]], contact = 0, unlocks = [], retires = [], desc = "Deep blocks of drilled pikemen hold the field against any charge of horse." },
    { id = "tech_printing", name = "The Printing Press", year = 1450, spheres = ["europe"], origins = ["germany"], baseP = 0.006, neigh = 0.04, war = 0.0, port = 0.01, gates = [], contact = 0, unlocks = [], retires = [], desc = "Movable metal type makes a hundred copies in the time a scribe makes one." },
    { id = "tech_oceanic_navigation", name = "Oceanic Navigation", year = 1420, spheres = ["europe", "mena"], origins = ["iberia"], baseP = 0.003, neigh = 0.02, war = 0.0, port = 0.03, gates = [["port", 0]], contact = 0, unlocks = [], retires = [], desc = "The caravel, the quadrant and the wind charts of the Atlantic open the ocean to those who dare it." },
    // Add your own rows in the same shape.
]
// SPHERE_OF: faction (descr_sm_factions.txt) -> sphere. A faction with no row learns nothing.
local SPHERE_OF = {
    england = "europe",
    france = "europe",
    hre = "europe",
    spain = "europe",
    venice = "europe",
    sicily = "europe",
    milan = "europe",
    scotland = "europe",
    byzantium = "europe",
    russia = "europe",
    denmark = "europe",
    portugal = "europe",
    poland = "europe",
    hungary = "europe",
    papal_states = "europe",
    normans = "europe",
    saxons = "europe",
    moors = "mena",
    turks = "mena",
    egypt = "mena",
    mongols = "mena",
    timurids = "mena",
    aztecs = "meso",
    // Add your own rows in the same shape.
}
// A sphere listed here can also learn the techniques of other spheres, but only after contact with them.
local CONTACT_ACCESS = { meso = ["europe"] }
// MACRO_OF: region -> homeland, for the origins of TECHS.
local MACRO_OF = {
    ["Inverness_Province"] = "british_isles",
    ["Edinburgh_Province"] = "british_isles",
    ["York_Province"] = "british_isles",
    ["Nottingham_Province"] = "british_isles",
    ["London_Province"] = "british_isles",
    ["Caernarvon_Province"] = "british_isles",
    ["Dublin_Province"] = "british_isles",
    ["Paris_Province"] = "france",
    ["Rheims_Province"] = "france",
    ["Caen_Province"] = "france",
    ["Rennes_Province"] = "france",
    ["Angers_Province"] = "france",
    ["Bordeaux_Province"] = "france",
    ["Toulouse_Province"] = "france",
    ["Marseille_Province"] = "france",
    ["Dijon_Province"] = "france",
    ["Metz_Province"] = "france",
    ["Bruges_Province"] = "france",
    ["Antwerp_Province"] = "france",
    ["Hamburg_Province"] = "germany",
    ["Magdeburg_Province"] = "germany",
    ["Frankfurt_Province"] = "germany",
    ["Nuremburg_Province"] = "germany",
    ["Hohenstauffen_Province"] = "germany",
    ["Innsbruck_Province"] = "germany",
    ["Bern_Province"] = "germany",
    ["Vienna_Province"] = "germany",
    ["Prague_Province"] = "germany",
    ["Breslau_Province"] = "germany",
    ["Stettin_Province"] = "germany",
    ["Milan_Province"] = "italy",
    ["Venice_Province"] = "italy",
    ["Genoa_Province"] = "italy",
    ["Bologna_Province"] = "italy",
    ["Florence_Province"] = "italy",
    ["Roman_Province"] = "italy",
    ["Naples_Province"] = "italy",
    ["Palermo_Province"] = "italy",
    ["Cagliari_Province"] = "italy",
    ["Ajaccio_Province"] = "italy",
    ["Leon_Province"] = "iberia",
    ["Toledo_Province"] = "iberia",
    ["Pamplona_Province"] = "iberia",
    ["Zaragoza_Province"] = "iberia",
    ["Lisbon_Province"] = "iberia",
    ["Cordoba_Province"] = "iberia",
    ["Valencia_Province"] = "iberia",
    ["Granada_Province"] = "iberia",
    ["Oslo_Province"] = "scandinavia",
    ["Stockholm_Province"] = "scandinavia",
    ["Arhus_Province"] = "scandinavia",
    ["Helsinki_Province"] = "scandinavia",
    ["Cracow_Province"] = "east_europe",
    ["Thorn_Province"] = "east_europe",
    ["Riga_Province"] = "east_europe",
    ["Vilnius_Province"] = "east_europe",
    ["Halych_Province"] = "east_europe",
    ["Budapest_Province"] = "east_europe",
    ["Zagreb_Province"] = "east_europe",
    ["Bran_Province"] = "east_europe",
    ["Iasi_Province"] = "east_europe",
    ["Bucharest_Province"] = "east_europe",
    ["Novgorod_Province"] = "rus",
    ["Moscow_Province"] = "rus",
    ["Smolensk_Province"] = "rus",
    ["Kiev_Province"] = "rus",
    ["Ryazan_Province"] = "rus",
    ["Volga-Bulgar_Province"] = "rus",
    ["Sarkel_Province"] = "rus",
    ["Caffa_Province"] = "rus",
    ["Constantinople_Province"] = "balkans",
    ["Thessalonica_Province"] = "balkans",
    ["Corinth_Province"] = "balkans",
    ["Durazzo_Province"] = "balkans",
    ["Sofia_Province"] = "balkans",
    ["Ragusa_Province"] = "balkans",
    ["Nicaea_Province"] = "anatolia",
    ["Smyrna_Province"] = "anatolia",
    ["Iconium_Province"] = "anatolia",
    ["Caesarea_Province"] = "anatolia",
    ["Trebizond_Province"] = "anatolia",
    ["Adana_Province"] = "anatolia",
    ["Tbilisi_Province"] = "anatolia",
    ["Yerevan_Province"] = "anatolia",
    ["Antioch_Province"] = "levant",
    ["Aleppo_Province"] = "levant",
    ["Edessa_Province"] = "levant",
    ["Damascus_Province"] = "levant",
    ["Acre_Province"] = "levant",
    ["Jerusalem_Province"] = "levant",
    ["Gaza_Province"] = "levant",
    ["Mosul_Province"] = "levant",
    ["Baghdad_Province"] = "levant",
    ["Jedda_Province"] = "levant",
    ["Cairo_Province"] = "egypt",
    ["Alexandria_Province"] = "egypt",
    ["Dongola_Province"] = "egypt",
    ["Marrakesh_Province"] = "maghreb",
    ["Algiers_Province"] = "maghreb",
    ["Tunis_Province"] = "maghreb",
    ["Tripoli_Province"] = "maghreb",
    ["Arguin_Province"] = "maghreb",
    ["Timbuktu_Province"] = "maghreb",
    ["Tenochtitlan_Province"] = "mexico",
    ["Tlaxcala_Province"] = "mexico",
    ["Cholula_Province"] = "mexico",
    // Add your own rows in the same shape.
}
// ADJ, COAST and RTILE below were drafted by tools/build_tech_geo.py from the campaign's map_regions.tga.
local ADJ = {
    ["Acre_Province"] = ["Antioch_Province", "Damascus_Province", "Jerusalem_Province"],
    ["Adana_Province"] = ["Antioch_Province", "Caesarea_Province", "Edessa_Province", "Iconium_Province", "Trebizond_Province", "Yerevan_Province"],
    ["Ajaccio_Province"] = [],
    ["Aleppo_Province"] = ["Antioch_Province", "Damascus_Province", "Edessa_Province", "Jedda_Province"],
    ["Alexandria_Province"] = ["Cairo_Province", "Gaza_Province", "Tripoli_Province"],
    ["Algiers_Province"] = ["Marrakesh_Province", "Timbuktu_Province", "Tripoli_Province", "Tunis_Province"],
    ["Angers_Province"] = ["Bordeaux_Province", "Caen_Province", "Dijon_Province", "Paris_Province", "Rennes_Province", "Toulouse_Province"],
    ["Antioch_Province"] = ["Acre_Province", "Adana_Province", "Aleppo_Province", "Damascus_Province", "Edessa_Province"],
    ["Antwerp_Province"] = ["Bruges_Province", "Frankfurt_Province", "Hamburg_Province", "Metz_Province"],
    ["Arguin_Province"] = ["Marrakesh_Province", "Timbuktu_Province"],
    ["Arhus_Province"] = ["Hamburg_Province"],
    ["Baghdad_Province"] = ["Jedda_Province", "Mosul_Province", "Yerevan_Province"],
    ["Bern_Province"] = ["Dijon_Province", "Hohenstauffen_Province", "Innsbruck_Province", "Metz_Province", "Milan_Province"],
    ["Bologna_Province"] = ["Florence_Province", "Milan_Province", "Naples_Province", "Roman_Province", "Venice_Province"],
    ["Bordeaux_Province"] = ["Angers_Province", "Pamplona_Province", "Rennes_Province", "Toulouse_Province", "Zaragoza_Province"],
    ["Bran_Province"] = ["Bucharest_Province", "Budapest_Province", "Cracow_Province", "Iasi_Province", "Sofia_Province"],
    ["Brazil"] = [],
    ["Breslau_Province"] = ["Cracow_Province", "Frankfurt_Province", "Magdeburg_Province", "Prague_Province"],
    ["Bruges_Province"] = ["Antwerp_Province", "Caen_Province", "Metz_Province", "Paris_Province", "Rheims_Province"],
    ["Bucharest_Province"] = ["Bran_Province", "Iasi_Province", "Sofia_Province"],
    ["Budapest_Province"] = ["Bran_Province", "Cracow_Province", "Prague_Province", "Sofia_Province", "Vienna_Province", "Zagreb_Province"],
    ["Caen_Province"] = ["Angers_Province", "Bruges_Province", "Paris_Province", "Rennes_Province"],
    ["Caernarvon_Province"] = ["London_Province", "Nottingham_Province", "York_Province"],
    ["Caesarea_Province"] = ["Adana_Province", "Iconium_Province", "Trebizond_Province"],
    ["Caffa_Province"] = ["Kiev_Province", "Sarkel_Province"],
    ["Cagliari_Province"] = [],
    ["Cairo_Province"] = ["Alexandria_Province", "Dongola_Province", "Gaza_Province", "Tripoli_Province"],
    ["Caribbean_Isles"] = [],
    ["Cholula_Province"] = ["Tenochtitlan_Province", "Tlaxcala_Province"],
    ["Constantinople_Province"] = ["Sofia_Province", "Thessalonica_Province"],
    ["Cordoba_Province"] = ["Granada_Province", "Leon_Province", "Lisbon_Province", "Toledo_Province", "Valencia_Province"],
    ["Corinth_Province"] = ["Thessalonica_Province"],
    ["Cracow_Province"] = ["Bran_Province", "Breslau_Province", "Budapest_Province", "Halych_Province", "Iasi_Province", "Magdeburg_Province", "Prague_Province", "Stettin_Province", "Thorn_Province"],
    ["Damascus_Province"] = ["Acre_Province", "Aleppo_Province", "Antioch_Province", "Jedda_Province", "Jerusalem_Province"],
    ["Dijon_Province"] = ["Angers_Province", "Bern_Province", "Marseille_Province", "Metz_Province", "Milan_Province", "Paris_Province", "Rheims_Province", "Toulouse_Province"],
    ["Dongola_Province"] = ["Cairo_Province", "Tripoli_Province"],
    ["Dublin_Province"] = [],
    ["Durazzo_Province"] = ["Ragusa_Province", "Thessalonica_Province", "Zagreb_Province"],
    ["Edessa_Province"] = ["Adana_Province", "Aleppo_Province", "Antioch_Province", "Jedda_Province", "Mosul_Province", "Yerevan_Province"],
    ["Edinburgh_Province"] = ["Inverness_Province", "York_Province"],
    ["Florence_Province"] = ["Bologna_Province", "Genoa_Province", "Milan_Province", "Roman_Province"],
    ["Frankfurt_Province"] = ["Antwerp_Province", "Breslau_Province", "Hamburg_Province", "Hohenstauffen_Province", "Magdeburg_Province", "Metz_Province", "Nuremburg_Province", "Prague_Province"],
    ["Gaza_Province"] = ["Alexandria_Province", "Cairo_Province", "Jedda_Province", "Jerusalem_Province"],
    ["Genoa_Province"] = ["Florence_Province", "Marseille_Province", "Milan_Province"],
    ["Granada_Province"] = ["Cordoba_Province"],
    ["Halych_Province"] = ["Cracow_Province", "Iasi_Province", "Kiev_Province", "Thorn_Province", "Vilnius_Province"],
    ["Hamburg_Province"] = ["Antwerp_Province", "Arhus_Province", "Frankfurt_Province", "Magdeburg_Province", "Stettin_Province"],
    ["Helsinki_Province"] = ["Novgorod_Province"],
    ["Hohenstauffen_Province"] = ["Bern_Province", "Frankfurt_Province", "Innsbruck_Province", "Metz_Province", "Nuremburg_Province"],
    ["Iasi_Province"] = ["Bran_Province", "Bucharest_Province", "Cracow_Province", "Halych_Province", "Kiev_Province"],
    ["Iconium_Province"] = ["Adana_Province", "Caesarea_Province", "Nicaea_Province", "Smyrna_Province", "Trebizond_Province"],
    ["Innsbruck_Province"] = ["Bern_Province", "Hohenstauffen_Province", "Milan_Province", "Nuremburg_Province", "Venice_Province", "Vienna_Province"],
    ["Inverness_Province"] = ["Edinburgh_Province"],
    ["Isle_of_Crete"] = [],
    ["Isle_of_Cyprus"] = [],
    ["Isle_of_Rhodes"] = [],
    ["Jedda_Province"] = ["Aleppo_Province", "Baghdad_Province", "Damascus_Province", "Edessa_Province", "Gaza_Province", "Jerusalem_Province", "Mosul_Province"],
    ["Jerusalem_Province"] = ["Acre_Province", "Damascus_Province", "Gaza_Province", "Jedda_Province"],
    ["Kiev_Province"] = ["Caffa_Province", "Halych_Province", "Iasi_Province", "Ryazan_Province", "Sarkel_Province", "Vilnius_Province"],
    ["Leon_Province"] = ["Cordoba_Province", "Lisbon_Province", "Toledo_Province"],
    ["Lisbon_Province"] = ["Cordoba_Province", "Leon_Province"],
    ["London_Province"] = ["Caernarvon_Province", "Nottingham_Province"],
    ["Magdeburg_Province"] = ["Breslau_Province", "Cracow_Province", "Frankfurt_Province", "Hamburg_Province", "Stettin_Province"],
    ["Marrakesh_Province"] = ["Algiers_Province", "Arguin_Province", "Timbuktu_Province"],
    ["Marseille_Province"] = ["Dijon_Province", "Genoa_Province", "Milan_Province", "Toulouse_Province"],
    ["Metz_Province"] = ["Antwerp_Province", "Bern_Province", "Bruges_Province", "Dijon_Province", "Frankfurt_Province", "Hohenstauffen_Province", "Rheims_Province"],
    ["Milan_Province"] = ["Bern_Province", "Bologna_Province", "Dijon_Province", "Florence_Province", "Genoa_Province", "Innsbruck_Province", "Marseille_Province", "Venice_Province"],
    ["Moscow_Province"] = ["Novgorod_Province", "Ryazan_Province", "Smolensk_Province", "Volga-Bulgar_Province"],
    ["Mosul_Province"] = ["Baghdad_Province", "Edessa_Province", "Jedda_Province", "Yerevan_Province"],
    ["Naples_Province"] = ["Bologna_Province", "Roman_Province"],
    ["Nicaea_Province"] = ["Iconium_Province", "Smyrna_Province", "Trebizond_Province"],
    ["North_America"] = [],
    ["Nottingham_Province"] = ["Caernarvon_Province", "London_Province", "York_Province"],
    ["Novgorod_Province"] = ["Helsinki_Province", "Moscow_Province", "Riga_Province", "Smolensk_Province", "Vilnius_Province"],
    ["Nuremburg_Province"] = ["Frankfurt_Province", "Hohenstauffen_Province", "Innsbruck_Province", "Prague_Province", "Vienna_Province"],
    ["Oslo_Province"] = ["Stockholm_Province"],
    ["Palermo_Province"] = [],
    ["Pamplona_Province"] = ["Bordeaux_Province", "Toledo_Province", "Zaragoza_Province"],
    ["Paris_Province"] = ["Angers_Province", "Bruges_Province", "Caen_Province", "Dijon_Province", "Rheims_Province"],
    ["Prague_Province"] = ["Breslau_Province", "Budapest_Province", "Cracow_Province", "Frankfurt_Province", "Nuremburg_Province", "Vienna_Province"],
    ["Ragusa_Province"] = ["Durazzo_Province", "Venice_Province", "Zagreb_Province"],
    ["Rennes_Province"] = ["Angers_Province", "Bordeaux_Province", "Caen_Province"],
    ["Rheims_Province"] = ["Bruges_Province", "Dijon_Province", "Metz_Province", "Paris_Province"],
    ["Riga_Province"] = ["Novgorod_Province", "Thorn_Province", "Vilnius_Province"],
    ["Roman_Province"] = ["Bologna_Province", "Florence_Province", "Naples_Province"],
    ["Ryazan_Province"] = ["Kiev_Province", "Moscow_Province", "Sarkel_Province", "Smolensk_Province", "Vilnius_Province", "Volga-Bulgar_Province"],
    ["Sarkel_Province"] = ["Caffa_Province", "Kiev_Province", "Ryazan_Province", "Tbilisi_Province", "Volga-Bulgar_Province"],
    ["Smolensk_Province"] = ["Moscow_Province", "Novgorod_Province", "Ryazan_Province", "Vilnius_Province"],
    ["Smyrna_Province"] = ["Iconium_Province", "Nicaea_Province"],
    ["Sofia_Province"] = ["Bran_Province", "Bucharest_Province", "Budapest_Province", "Constantinople_Province", "Thessalonica_Province", "Zagreb_Province"],
    ["Stettin_Province"] = ["Cracow_Province", "Hamburg_Province", "Magdeburg_Province", "Thorn_Province"],
    ["Stockholm_Province"] = ["Oslo_Province"],
    ["Tbilisi_Province"] = ["Sarkel_Province", "Trebizond_Province", "Yerevan_Province"],
    ["Tenochtitlan_Province"] = ["Cholula_Province"],
    ["Thessalonica_Province"] = ["Constantinople_Province", "Corinth_Province", "Durazzo_Province", "Sofia_Province", "Zagreb_Province"],
    ["Thorn_Province"] = ["Cracow_Province", "Halych_Province", "Riga_Province", "Stettin_Province", "Vilnius_Province"],
    ["Timbuktu_Province"] = ["Algiers_Province", "Arguin_Province", "Marrakesh_Province", "Tripoli_Province"],
    ["Tlaxcala_Province"] = ["Cholula_Province"],
    ["Toledo_Province"] = ["Cordoba_Province", "Leon_Province", "Pamplona_Province", "Valencia_Province", "Zaragoza_Province"],
    ["Toulouse_Province"] = ["Angers_Province", "Bordeaux_Province", "Dijon_Province", "Marseille_Province", "Zaragoza_Province"],
    ["Trebizond_Province"] = ["Adana_Province", "Caesarea_Province", "Iconium_Province", "Nicaea_Province", "Tbilisi_Province", "Yerevan_Province"],
    ["Tripoli_Province"] = ["Alexandria_Province", "Algiers_Province", "Cairo_Province", "Dongola_Province", "Timbuktu_Province", "Tunis_Province"],
    ["Tunis_Province"] = ["Algiers_Province", "Tripoli_Province"],
    ["Valencia_Province"] = ["Cordoba_Province", "Toledo_Province", "Zaragoza_Province"],
    ["Venice_Province"] = ["Bologna_Province", "Innsbruck_Province", "Milan_Province", "Ragusa_Province", "Vienna_Province", "Zagreb_Province"],
    ["Vienna_Province"] = ["Budapest_Province", "Innsbruck_Province", "Nuremburg_Province", "Prague_Province", "Venice_Province", "Zagreb_Province"],
    ["Vilnius_Province"] = ["Halych_Province", "Kiev_Province", "Novgorod_Province", "Riga_Province", "Ryazan_Province", "Smolensk_Province", "Thorn_Province"],
    ["Volga-Bulgar_Province"] = ["Moscow_Province", "Ryazan_Province", "Sarkel_Province"],
    ["Yerevan_Province"] = ["Adana_Province", "Baghdad_Province", "Edessa_Province", "Mosul_Province", "Tbilisi_Province", "Trebizond_Province"],
    ["York_Province"] = ["Caernarvon_Province", "Edinburgh_Province", "Nottingham_Province"],
    ["Zagreb_Province"] = ["Budapest_Province", "Durazzo_Province", "Ragusa_Province", "Sofia_Province", "Thessalonica_Province", "Venice_Province", "Vienna_Province"],
    ["Zaragoza_Province"] = ["Bordeaux_Province", "Pamplona_Province", "Toledo_Province", "Toulouse_Province", "Valencia_Province"],
}
local COAST = { ["Acre_Province"] = true, ["Adana_Province"] = true, ["Ajaccio_Province"] = true, ["Alexandria_Province"] = true, ["Algiers_Province"] = true, ["Antioch_Province"] = true, ["Antwerp_Province"] = true, ["Arguin_Province"] = true, ["Arhus_Province"] = true, ["Bologna_Province"] = true, ["Bordeaux_Province"] = true, ["Brazil"] = true, ["Bruges_Province"] = true, ["Bucharest_Province"] = true, ["Caen_Province"] = true, ["Caernarvon_Province"] = true, ["Caffa_Province"] = true, ["Cagliari_Province"] = true, ["Cairo_Province"] = true, ["Caribbean_Isles"] = true, ["Cholula_Province"] = true, ["Constantinople_Province"] = true, ["Cordoba_Province"] = true, ["Corinth_Province"] = true, ["Damascus_Province"] = true, ["Dongola_Province"] = true, ["Dublin_Province"] = true, ["Durazzo_Province"] = true, ["Edinburgh_Province"] = true, ["Florence_Province"] = true, ["Gaza_Province"] = true, ["Genoa_Province"] = true, ["Granada_Province"] = true, ["Hamburg_Province"] = true, ["Helsinki_Province"] = true, ["Iasi_Province"] = true, ["Iconium_Province"] = true, ["Inverness_Province"] = true, ["Isle_of_Crete"] = true, ["Isle_of_Cyprus"] = true, ["Isle_of_Rhodes"] = true, ["Jedda_Province"] = true, ["Jerusalem_Province"] = true, ["Kiev_Province"] = true, ["Leon_Province"] = true, ["Lisbon_Province"] = true, ["London_Province"] = true, ["Marrakesh_Province"] = true, ["Marseille_Province"] = true, ["Naples_Province"] = true, ["Nicaea_Province"] = true, ["North_America"] = true, ["Nottingham_Province"] = true, ["Novgorod_Province"] = true, ["Oslo_Province"] = true, ["Palermo_Province"] = true, ["Pamplona_Province"] = true, ["Ragusa_Province"] = true, ["Rennes_Province"] = true, ["Riga_Province"] = true, ["Roman_Province"] = true, ["Sarkel_Province"] = true, ["Smyrna_Province"] = true, ["Sofia_Province"] = true, ["Stettin_Province"] = true, ["Stockholm_Province"] = true, ["Tbilisi_Province"] = true, ["Tenochtitlan_Province"] = true, ["Thessalonica_Province"] = true, ["Thorn_Province"] = true, ["Timbuktu_Province"] = true, ["Tlaxcala_Province"] = true, ["Toledo_Province"] = true, ["Toulouse_Province"] = true, ["Trebizond_Province"] = true, ["Tripoli_Province"] = true, ["Tunis_Province"] = true, ["Valencia_Province"] = true, ["Venice_Province"] = true, ["Yerevan_Province"] = true, ["York_Province"] = true, ["Zaragoza_Province"] = true }
// The New World: regions whose peoples meet the Old World only when it arrives.
local AMERICAS = { ["Tenochtitlan_Province"] = true, ["Tlaxcala_Province"] = true, ["Cholula_Province"] = true,
    ["North_America"] = true, ["Caribbean_Isles"] = true, ["Brazil"] = true }
::dlvaIsAmericas <- function(regionName) { return regionName in AMERICAS }   // inventions_charters_envoys reads this
local RTILE = {
    ["Acre_Province"] = [251, 57],
    ["Adana_Province"] = [246, 76],
    ["Ajaccio_Province"] = [131, 92],
    ["Aleppo_Province"] = [257, 73],
    ["Alexandria_Province"] = [230, 38],
    ["Algiers_Province"] = [103, 66],
    ["Angers_Province"] = [102, 126],
    ["Antioch_Province"] = [251, 73],
    ["Antwerp_Province"] = [120, 144],
    ["Arguin_Province"] = [31, 20],
    ["Arhus_Province"] = [141, 166],
    ["Baghdad_Province"] = [291, 70],
    ["Bern_Province"] = [129, 119],
    ["Bologna_Province"] = [143, 105],
    ["Bordeaux_Province"] = [97, 114],
    ["Bran_Province"] = [196, 114],
    ["Brazil"] = [7, 75],
    ["Breslau_Province"] = [163, 143],
    ["Bruges_Province"] = [115, 143],
    ["Bucharest_Province"] = [201, 109],
    ["Budapest_Province"] = [172, 122],
    ["Caen_Province"] = [104, 134],
    ["Caernarvon_Province"] = [94, 157],
    ["Caesarea_Province"] = [245, 85],
    ["Caffa_Province"] = [233, 117],
    ["Cagliari_Province"] = [132, 76],
    ["Cairo_Province"] = [235, 32],
    ["Caribbean_Isles"] = [23, 159],
    ["Cholula_Province"] = [2, 131],
    ["Constantinople_Province"] = [213, 92],
    ["Cordoba_Province"] = [71, 80],
    ["Corinth_Province"] = [191, 71],
    ["Cracow_Province"] = [174, 136],
    ["Damascus_Province"] = [259, 64],
    ["Dijon_Province"] = [121, 122],
    ["Dongola_Province"] = [228, 2],
    ["Dublin_Province"] = [90, 162],
    ["Durazzo_Province"] = [175, 87],
    ["Edessa_Province"] = [265, 80],
    ["Edinburgh_Province"] = [102, 174],
    ["Florence_Province"] = [142, 100],
    ["Frankfurt_Province"] = [138, 139],
    ["Gaza_Province"] = [249, 44],
    ["Genoa_Province"] = [133, 104],
    ["Granada_Province"] = [77, 73],
    ["Halych_Province"] = [192, 140],
    ["Hamburg_Province"] = [141, 154],
    ["Helsinki_Province"] = [188, 186],
    ["Hohenstauffen_Province"] = [132, 126],
    ["Iasi_Province"] = [205, 125],
    ["Iconium_Province"] = [232, 76],
    ["Innsbruck_Province"] = [143, 120],
    ["Inverness_Province"] = [99, 181],
    ["Isle_of_Crete"] = [202, 57],
    ["Isle_of_Cyprus"] = [241, 65],
    ["Isle_of_Rhodes"] = [214, 65],
    ["Jedda_Province"] = [268, 13],
    ["Jerusalem_Province"] = [254, 51],
    ["Kiev_Province"] = [217, 139],
    ["Leon_Province"] = [74, 104],
    ["Lisbon_Province"] = [55, 88],
    ["London_Province"] = [109, 147],
    ["Magdeburg_Province"] = [148, 147],
    ["Marrakesh_Province"] = [55, 54],
    ["Marseille_Province"] = [120, 99],
    ["Metz_Province"] = [125, 131],
    ["Milan_Province"] = [136, 111],
    ["Moscow_Province"] = [235, 169],
    ["Mosul_Province"] = [281, 79],
    ["Naples_Province"] = [157, 82],
    ["Nicaea_Province"] = [216, 88],
    ["North_America"] = [19, 175],
    ["Nottingham_Province"] = [107, 155],
    ["Novgorod_Province"] = [202, 179],
    ["Nuremburg_Province"] = [147, 132],
    ["Oslo_Province"] = [142, 187],
    ["Palermo_Province"] = [150, 70],
    ["Pamplona_Province"] = [90, 101],
    ["Paris_Province"] = [113, 131],
    ["Prague_Province"] = [157, 136],
    ["Ragusa_Province"] = [168, 95],
    ["Rennes_Province"] = [94, 130],
    ["Rheims_Province"] = [119, 133],
    ["Riga_Province"] = [181, 174],
    ["Roman_Province"] = [147, 90],
    ["Ryazan_Province"] = [244, 158],
    ["Sarkel_Province"] = [258, 134],
    ["Smolensk_Province"] = [212, 162],
    ["Smyrna_Province"] = [209, 73],
    ["Sofia_Province"] = [194, 99],
    ["Stettin_Province"] = [155, 155],
    ["Stockholm_Province"] = [167, 183],
    ["Tbilisi_Province"] = [278, 109],
    ["Tenochtitlan_Province"] = [3, 116],
    ["Thessalonica_Province"] = [190, 85],
    ["Thorn_Province"] = [169, 151],
    ["Timbuktu_Province"] = [68, 10],
    ["Tlaxcala_Province"] = [4, 146],
    ["Toledo_Province"] = [78, 90],
    ["Toulouse_Province"] = [105, 104],
    ["Trebizond_Province"] = [258, 104],
    ["Tripoli_Province"] = [150, 40],
    ["Tunis_Province"] = [136, 63],
    ["Valencia_Province"] = [92, 83],
    ["Venice_Province"] = [146, 108],
    ["Vienna_Province"] = [163, 124],
    ["Vilnius_Province"] = [189, 158],
    ["Volga-Bulgar_Province"] = [281, 163],
    ["Yerevan_Province"] = [278, 101],
    ["York_Province"] = [106, 164],
    ["Zagreb_Province"] = [160, 108],
    ["Zaragoza_Province"] = [93, 95],
}
// Where AI sea powers land first.
local LANDING = ["Caribbean_Isles", "North_America", "Brazil"]
// OCEAN: map row -> [first, last] column of open ocean on that row, where fleets without oceanic navigation lose
// crew. Empty here: the base game keeps the Atlantic closed itself until the world is known to be round.
local OCEAN = {}
// ==================================================================== END MODDER DATA

// ---------------------------------------------------------------- state
local function store() {
    try {
        if (!("dlvaTech" in ::persistent)) ::persistent.dlvaTech <- {}
        local s = ::persistent.dlvaTech
        foreach (k in ["has", "contact", "epi", "first", "cool"]) if (!(k in s)) s[k] <- {}
        if (!("news" in s)) s.news <- []
        if (!("lastTurn" in s)) s.lastTurn <- -1
        return s
    } catch (e) { log("persistent unavailable: " + e) }
    if (!("dlvaTechVolatile" in getroottable())) ::dlvaTechVolatile <- { has = {}, contact = {}, epi = {}, first = {}, cool = {}, news = [], lastTurn = -1 }
    return ::dlvaTechVolatile
}
local function news(text) {
    local s = store()
    s.news.insert(0, text)
    while (s.news.len() > 60) s.news.pop()
    log(text)
}
local TECH = {}
foreach (t in TECHS) TECH[t.id] <- t

// ---------------------------------------------------------------- game access
local function turnNo() {
    try { return ::game.turnNumber() } catch (e) {}
    try { return ::Campaign.current().turnNumber } catch (e) {}
    return 0
}
local function yearNow() {
    try { local y = ::Campaign.current().year; if (y != null && y > 0) return y.tointeger() } catch (e) {}
    return CFG.startYear + turnNo() / CFG.turnsPerYear
}
local function firstYear() {
    try { local y = ::Campaign.current().startYear; if (y != null && y > 0) return y.tointeger() } catch (e) {}
    return CFG.startYear
}
local function factions() {
    local out = []
    try {
        local n = ::game.factionCount()
        for (local i = 0; i < n; i++) { local f = ::game.faction(i); if (f != null) out.append(f) }
    } catch (e) {}
    return out
}
local function fname(f) { try { return f.name } catch (e) { return null } }
local function fid(f) {
    try { return f.factionID } catch (e) {}
    try { return f.factionId } catch (e) {}
    try { return f.id } catch (e) {}
    return null
}
local function alive(f) {
    if (f == null) return false
    try { if (f.isDead) return false } catch (e) {}
    try { return f.settlementCount > 0 } catch (e) {}
    return true
}
local function isPlayer(f) { try { return f.isPlayerControlled == 1 || f.isPlayerControlled == true } catch (e) { return false } }
local function playerFaction() {
    try { local f = ::game.localFaction(); if (f != null) return f } catch (e) {}
    foreach (f in factions()) if (isPlayer(f)) return f
    return null
}
local function displayName(f) {
    local n = fname(f)
    try { local t = f.displayName; if (t != null && t != "") return t } catch (e) {}
    try { local t = ::game.stratText(n.toupper()); if (t != null && t != "") return t } catch (e) {}
    return n
}
local function sphereOf(fn) { return (fn in SPHERE_OF) ? SPHERE_OF[fn] : null }
local function hasTech(fn, tid) { local h = store().has; return (fn in h) && (tid in h[fn]) }

// region scan: owner per region, region handle per name, settlements per faction
local MAP = { owner = {}, handle = {}, byFaction = {}, setts = {} }
local function scanMap() {
    local owner = {}, handle = {}, byF = {}, setts = {}
    try {
        local n = ::stratMap.regionCount()
        for (local i = 0; i < n; i++) {
            local r = ::stratMap.region(i)
            if (r == null) continue
            local nm = null; try { nm = r.name } catch (e) {}
            if (nm == null) continue
            handle[nm] <- r
            local s = null; try { s = r.settlement } catch (e) {}
            if (s == null) try { s = r.settlementAt(0) } catch (e) {}
            local o = null; if (s != null) try { o = fname(s.owner) } catch (e) {}
            owner[nm] <- o
            if (o != null) {
                if (!(o in byF)) { byF[o] <- []; setts[o] <- [] }
                byF[o].append(nm); if (s != null) setts[o].append(s)
            }
        }
    } catch (e) { log("region scan failed: " + e) }
    MAP.owner = owner; MAP.handle = handle; MAP.byFaction = byF; MAP.setts = setts
}
local function regionsOf(fn) { return (fn in MAP.byFaction) ? MAP.byFaction[fn] : [] }
local function neighbours(fn) {
    local out = {}
    foreach (r in regionsOf(fn)) if (r in ADJ) foreach (q in ADJ[r]) {
        local o = (q in MAP.owner) ? MAP.owner[q] : null
        if (o != null && o != fn && o != "slave") out[o] <- true
    }
    return out
}
local function hasPort(fn) { foreach (r in regionsOf(fn)) if (r in COAST) return true; return false }
local function holdsOrigin(fn, t) {
    if (t.origins.len() == 0) return false
    foreach (r in regionsOf(fn)) if ((r in MACRO_OF) && t.origins.indexof(MACRO_OF[r]) != null) return true
    return false
}

// ---------------------------------------------------------------- probed APIs (logged once; a missing one switches its feature off)
local API = { probed = false, units = null, unitBy = null, own = null, ownFail = 0, war = null, gate = null, counter = null }
local FIDX = { map = {} }   // faction name -> faction object, per scan
local function unitRegistry() {
    foreach (path in [@() ::units, @() ::game.registries.units, @() ::game.registries.unitTypes, @() ::registries.units, @() ::registries.unitTypes, @() ::UnitType, @() ::game.unitTypes]) {
        try { local r = path(); if (r != null) return r } catch (e) {}
    }
    return null
}
local function findUnit(name) {
    local reg = API.units
    if (reg == null) return null
    if (API.unitBy != null) { try { return API.unitBy(reg, name) } catch (e) { return null } }
    foreach (k, fnc in {
        byName = @(r, n) r.byName(n), find = @(r, n) r.find(n), get = @(r, n) r.get(n), named = @(r, n) r.named(n),
        lookup = @(r, n) r.lookup(n), at = @(r, n) r.at(r.indexOf(n)), byIndex = @(r, n) r.byIndex(r.indexOf(n)) }) {
        try { local u = fnc(reg, name); if (u != null) { API.unitBy = fnc; log("unit lookup: " + k); return u } } catch (e) {}
    }
    return null
}
local function ownsUnit(u, f) {
    foreach (fnc in [@(u, f) u.hasOwnership(fid(f)), @(u, f) u.hasOwnership(f), @(u, f) u.hasOwnership(fname(f))]) {
        try { local v = fnc(u, f); if (v != null) return v == true || v == 1 } catch (e) {}
    }
    return null
}
local function setOwn(u, f, on) {
    // the documented call takes the faction id; a call only counts once hasOwnership reads the change back
    local ways = [["byId", @(u, f, on) u.setOwnership(fid(f), on)], ["byFaction", @(u, f, on) u.setOwnership(f, on)], ["byName", @(u, f, on) u.setOwnership(fname(f), on)]]
    foreach (way in ways) {
        if (API.own != null && API.own != way[0]) continue
        try { way[1](u, f, on) } catch (e) { continue }
        if (ownsUnit(u, f) == on) {
            if (API.own == null) { API.own = way[0]; log("unit ownership: setOwnership " + way[0] + ", read back ok") }
            return true
        }
    }
    API.ownFail++
    return false
}
local function atWar(a, b) {
    if (API.war == false) return false
    local fb = (b in FIDX.map) ? FIDX.map[b] : null
    local fa = (a in FIDX.map) ? FIDX.map[a] : null
    if (fa == null || fb == null) return false
    foreach (k, fnc in {
        aiFaction = @(x, y) x.aiFaction.atWar(fid(y)), aiFactionObj = @(x, y) x.aiFaction.atWar(y),
        isAtWar = @(x, y) x.isAtWar(y), atWarWith = @(x, y) x.atWarWith(y), campaign = @(x, y) ::Campaign.current().atWar(x, y) }) {
        if (API.war != null && API.war != k) continue
        try { local v = fnc(fa, fb); if (v != null) { if (API.war == null) { API.war = k; log("war test: " + k) } return v == true || v == 1 } } catch (e) {}
    }
    if (API.war == null) { API.war = false; log("war test unavailable: war bonus off") }
    return false
}
local function hasGate(fn, t) {
    if (t.gates.len() == 0 || API.gate == false) return true
    local setts = (fn in MAP.setts) ? MAP.setts[fn] : []
    foreach (s in setts) foreach (g in t.gates) {
        foreach (k, fnc in {
            ofChain = function(s, c, lv) { local b = s.buildingOfChain(c); if (b == null) return false; local l = 0; try { l = b.level } catch (e) { try { l = b.levelIndex } catch (e2) {} } return l >= lv },
            hasLevel = function(s, c, lv) { return s.hasBuildingLevel(c, lv) } }) {
            if (API.gate != null && API.gate != k) continue
            try { local v = fnc(s, g[0], g[1]); if (API.gate == null) { API.gate = k; log("building gate: " + k) } if (v) return true } catch (e) {}
        }
    }
    if (API.gate == null && setts.len() > 0) { API.gate = false; log("building gate test unavailable: gates off") ; return true }
    return false
}
local function setCounter(name, v) {
    foreach (fnc in [@() ::game.setEventCounter(name, v), @() ::game.runScriptCommand("set_event_counter", name + " " + v)]) {
        try { if (fnc() != false) return true } catch (e) {}
    }
    log("could not set counter " + name)
    return false
}

// ---------------------------------------------------------------- unit ownership
// original owners are read from the unit records once per session (records are rebuilt from the files on load)
local OWN = { orig = {}, applied = false }
local MANAGED = {}
foreach (t in TECHS) { foreach (u in t.unlocks) { if (!(u in MANAGED)) MANAGED[u] <- { by = [], ret = [] }; MANAGED[u].by.append(t.id) }
                       foreach (u in t.retires) { if (!(u in MANAGED)) MANAGED[u] <- { by = [], ret = [] }; MANAGED[u].ret.append(t.id) } }
local function wants(fn, u) {
    local m = MANAGED[u]
    // a tech outside this faction's sphere can never be learned, so it must not lock the unit
    local reach = false, sph = sphereOf(fn)
    if (sph != null) foreach (tid in m.by) if (TECH[tid].spheres.indexof(sph) != null) reach = true
    if (reach) { local ok = false; foreach (tid in m.by) if (hasTech(fn, tid)) ok = true; if (!ok) return false }
    foreach (tid in m.ret) if (hasTech(fn, tid)) return false
    return true
}
// the units of a list that the files give this realm, under their shown names
local function listFor(fn, units) {
    local o = ""
    foreach (u in units) {
        if ((u in OWN.orig) ? !(fn in OWN.orig[u]) : (u.indexof("DLVA ") == 0)) continue
        local nm = u, rec = findUnit(u)
        if (rec != null) try { if (rec.displayName != null && rec.displayName != "") nm = rec.displayName } catch (e) {}
        o += (o == "" ? "" : ", ") + nm
    }
    return o
}
local function applyOwnership(onlyFaction = null) {
    if (API.units == null) return
    local fs = factions(), changed = 0
    foreach (u, m in MANAGED) {
        local rec = findUnit(u)
        if (rec == null) continue
        if (!(u in OWN.orig)) {
            local o = {}
            foreach (f in fs) { local v = ownsUnit(rec, f); if (v) o[fname(f)] <- true }
            OWN.orig[u] <- o
        }
        foreach (f in fs) {
            local fn = fname(f)
            if (fn == null || fn == "slave" || !(fn in OWN.orig[u])) continue      // never hand a unit to a faction the files never gave it
            if (onlyFaction != null && fn != onlyFaction) continue
            local want = wants(fn, u)
            local now = ownsUnit(rec, f)
            if (now != want) { if (setOwn(rec, f, want)) changed++ }
        }
    }
    if (API.ownFail > 0) { log("ownership changes that did NOT take: " + API.ownFail); API.ownFail = 0 }
    if (changed > 0) log("ownership changes: " + changed + (onlyFaction != null ? (" for " + onlyFaction) : ""))
}

// ---------------------------------------------------------------- tech counters for the building file
// export_descr_buildings.txt gates recruit lines on dt_<code>_<faction> = 1 (one counter per realm and technique).
// A technique without a code here opens no units. Set on learning and again on every load.
local CODE = {
    // One short codefor each technique that opens or retires units
    tech_counterweight_siege = "trebuchet"
}
local function techCounter(fn, tid) {
    if (!(tid in CODE)) return true
    local name = "dt_" + CODE[tid] + "_" + fn
    try { if (::game.eventCounter(name) == 1) return true } catch (e) {}
    if (!setCounter(name, 1)) return false
    try { return ::game.eventCounter(name) == 1 } catch (e) { return false }
}
local function techCounters() {
    local held = 0, bad = 0
    foreach (fn, list in store().has) foreach (tid, _ in list) if (tid in CODE) { held++; if (!techCounter(fn, tid)) bad++ }
    log("tech counters: " + held + " held, " + bad + " not readable")
}
// Do long counter names survive? Sets the longest one for a moment and looks for a cut-off twin.
local function testCounterNames() {
    local a = "dt_example_a_faction_with_a_very_long_name", twin = "dt_example_a_faction_with_a_very_long_namz", was = 0
    try { local v = ::game.eventCounter(a); was = v == null ? 0 : v } catch (e) {}
    setCounter(a, 1)
    local got = null, other = null
    try { got = ::game.eventCounter(a); other = ::game.eventCounter(twin) } catch (e) { log("counter name test: " + e) }
    setCounter(a, was)
    local back = null; try { back = ::game.eventCounter(a) } catch (e) {}
    local ok = got == 1 && (other == null || other == 0) && (back == null ? 0 : back) == was
    log("counter name test, 42 characters: " + (ok ? "ok" : "FAILED") + " (set " + S(got) + ", twin " + S(other) + ", back " + S(back) + ")")
}

// ---------------------------------------------------------------- learning
local POWDER = ["tech_gunpowder"]
local function counterNow(name) { try { local v = ::game.eventCounter(name); return v == null ? 0 : v } catch (e) { return -1 } }
local function worldCounters() {
    local s = store(), on = false
    foreach (tid in POWDER) if (tid in s.first) on = true
    if (on && counterNow("gunpowder_discovered") == 0) { if (setCounter("gunpowder_discovered", 1)) log("gunpowder_discovered restored") }
    if (("americas_contact_adaptation" in s.first) && counterNow("dlva_americas_contact") == 0) setCounter("dlva_americas_contact", 1)
}
local function learn(f, tid, why) {
    local fn = fname(f), s = store(), t = TECH[tid]
    if (!(fn in s.has)) s.has[fn] <- {}
    if (tid in s.has[fn]) return
    s.has[fn][tid] <- turnNo()
    if (!techCounter(fn, tid)) log("tech counter for " + tid + " of " + fn + " could not be confirmed")
    if (!(tid in s.first)) {
        s.first[tid] <- fn
        news(yearNow() + ": " + displayName(f) + " is the first to master " + t.name + ".")
        if (POWDER.indexof(tid) != null) setCounter("gunpowder_discovered", 1)
        if (tid == "americas_contact_adaptation") setCounter("dlva_americas_contact", 1)   // Native American horse/gun buildings
    }
    applyOwnership(fn)
    local me = playerFaction(), mfn = fname(me)
    local content = t.unlocks.len() + t.retires.len() > 0
    if (fn == mfn) {
        local body = t.desc
        local opened = listFor(fn, t.unlocks), closed = listFor(fn, t.retires)
        if (opened != "") body += "\n\nNow available: " + opened + "."
        if (closed != "") body += "\nNo longer raised: " + closed + "."
        if (!content) body += "\n\n(The buildings and units of this technique are still being made.)"
        try { if ("showHistoricEvent" in ::game) ::game.showHistoricEvent(CFG.eventPicture, t.name, body) } catch (e) { log("popup failed: " + e) }
        try { ::dlvaUI.kit.toast("New technique: " + t.name, 600) } catch (e) {}
    } else if (mfn != null && (fn in neighbours(mfn))) {
        news(yearNow() + ": our neighbour " + displayName(f) + " has learned " + t.name + " (" + why + ").")
    }
}
local function eligible(fn, t) {
    local sp = sphereOf(fn)
    if (sp == null) return null
    if (t.spheres.indexof(sp) != null) return "full"
    if ((sp in CONTACT_ACCESS)) foreach (x in CONTACT_ACCESS[sp]) if (t.spheres.indexof(x) != null) return "contact"
    return null
}
local function chance(fn, t, explain = null) {
    local e = eligible(fn, t)
    if (e == null || yearNow() < t.year) return 0.0
    if (t.contact > 0) {
        local c = store().contact
        if (!(fn in c) || turnNo() - c[fn] < T4(t.contact)) return 0.0
    }
    if (!hasGate(fn, t)) return 0.0
    local p = e == "full" ? t.baseP : 0.0
    if (holdsOrigin(fn, t) && p < PACE.origin) p = PACE.origin
    local nb = neighbours(fn), nHas = false, wHas = false
    foreach (o, _ in nb) if (hasTech(o, t.id)) { nHas = true; if (t.war > 0 && atWar(fn, o)) wHas = true }
    if (nHas) p += PACE.spread * t.neigh
    if (wHas) p += PACE.spread * t.war
    if (t.port > 0 && hasPort(fn)) p += PACE.spread * t.port
    return p * 4.0 / CFG.turnsPerYear     // chances were set per quarter year; keep the pace per year
}
local function roll(p) { if (p <= 0) return false; return (dlvaRnd() % 10000) < (p * 10000).tointeger() }   // RAND_MAX may be 32767

// ---------------------------------------------------------------- contact, epidemic, ocean, colonial
local function stacksOf(f) {
    local out = []
    try { for (local i = 0; i < f.armyCount; i++) { local a = f.army(i); if (a != null) out.append(a) } } catch (e) {}
    return out
}
local function stackXY(a) {
    foreach (fnc in [@(a) [a.x, a.y], @(a) [a.character.x, a.character.y], @(a) [a.general.x, a.general.y], @(a) [a.leader.x, a.leader.y]]) {
        try { local p = fnc(a); if (p[0] != null) return p } catch (e) {}
    }
    return null
}
local function isFleet(a) {
    try { return a.isNavy == true || a.isNavy == 1 } catch (e) {}
    try { return a.isFleet == true } catch (e) {}
    try { return a.isAdmiral == true } catch (e) {}
    return false
}
local function onOcean(x, y) {
    if (!(y in OCEAN)) return false
    local r = OCEAN[y]
    for (local i = 0; i + 1 < r.len(); i += 2) if (x >= r[i] && x < r[i + 1]) return true
    return false
}
local function thin(a, frac) {
    local n = 0
    try { n = a.unitCount } catch (e) { try { n = a.numOfUnits } catch (e2) {} }
    for (local i = 0; i < n; i++) {
        try {
            local u = a.unit(i)
            local c = u.soldiers                      // Unit.soldiers (soldierCountStratMap does not exist)
            local k = (c * (1.0 - frac)).tointeger(); if (k < 1) k = 1
            u.soldiers = k
        } catch (e) {}
    }
}
local function indigenous(fn) { local s = sphereOf(fn); return s == "woodland" || s == "meso" || s == "andes" }
local function outbreak(region) {
    local s = store()
    if (region in s.epi) return
    s.epi[region] <- CFG.epiTurns
    local h = (region in MAP.handle) ? MAP.handle[region] : null
    local sett = null; if (h != null) try { sett = h.settlement } catch (e) {}
    if (sett != null) {
        try { local g = sett.army; if (g != null) thin(g, CFG.epiGarrisonLoss) } catch (e) {}   // fix: Settlement.army (no .garrison)
        try { sett.plagued = true } catch (e) {}      // fix: Settlement.plagued; there is no plagueDuration (the epi counter times it)
    }
    try { if (h != null) h.setHiddenResource("virgin_soil", true) } catch (e) {}
    local o = (region in MAP.owner) ? MAP.owner[region] : null
    news(yearNow() + ": a strange sickness strikes " + region + (o != null ? (" (" + o + ")") : "") + ".")
}
local function contactCheck(f) {
    if (!CFG.contact) return
    local fn = fname(f)
    if (indigenous(fn) || fn == "slave") return
    foreach (a in stacksOf(f)) {
        local p = stackXY(a)
        if (p == null || p[0] >= GEO.contactX) continue
        foreach (r, xy in RTILE) {
            if (!(r in AMERICAS)) continue
            local dx = xy[0] - p[0], dy = xy[1] - p[1]
            if (dx * dx + dy * dy > CFG.contactRadius * CFG.contactRadius) continue
            local o = (r in MAP.owner) ? MAP.owner[r] : null
            if (o == null || !indigenous(o)) continue
            local c = store().contact
            if (!(o in c)) { c[o] <- turnNo(); news(yearNow() + ": strangers from the sea reach the lands of " + o + ".") }
            if (CFG.epidemic) outbreak(r)
        }
    }
}
local function epidemicStep() {
    if (!CFG.epidemic) return
    local s = store(), next = []
    foreach (r, left in s.epi) {
        if (left <= 0) continue
        s.epi[r] = left - 1
        if (left - 1 == 0) { try { MAP.handle[r].setHiddenResource("virgin_soil", false) } catch (e) {} continue }
        if (r in ADJ) foreach (q in ADJ[r]) {
            local o = (q in MAP.owner) ? MAP.owner[q] : null
            if (o != null && indigenous(o) && !(q in s.epi) && roll(CFG.epiSpread)) next.append(q)
        }
    }
    foreach (q in next) outbreak(q)
}
local function oceanCheck(f) {
    if (!CFG.ocean) return
    local fn = fname(f)
    if (hasTech(fn, "tech_oceanic_navigation")) return
    local norse = sphereOf(fn) == "europe"
    foreach (a in stacksOf(f)) {
        if (!isFleet(a)) continue
        local p = stackXY(a)
        if (p == null || !onOcean(p[0], p[1])) continue
        local loss = (norse && p[1] >= GEO.norseY) ? CFG.norseLoss : CFG.oceanLoss
        thin(a, loss)
        if (isPlayer(f)) { try { ::dlvaUI.kit.toast("Open-ocean storms batter our fleet: our hulls are not built for the deep sea.", 600) } catch (e) {} }
    }
}
local function colonialStep(f) {
    if (!CFG.colonial || isPlayer(f)) return
    local fn = fname(f)
    if (CFG.colonialFactions.indexof(fn) == null || !hasTech(fn, "tech_oceanic_navigation")) return
    local s = store()
    local cd = (fn in s.cool) ? s.cool[fn] : 0
    if (cd > 0) { s.cool[fn] = cd - 1; return }
    local money = 0; try { money = f.money } catch (e) {}
    if (money < CFG.colonialMoney) return
    local pick = null
    foreach (r in regionsOf(fn)) if (r in AMERICAS) pick = r          // reinforce a colony first
    if (pick == null) foreach (r in LANDING) { local o = (r in MAP.owner) ? MAP.owner[r] : null; if (o == null || indigenous(o) || o == "slave") { pick = r; break } }
    if (pick == null) return
    local rid = null
    try { rid = MAP.handle[pick].regionID } catch (e) { try { rid = MAP.handle[pick].index } catch (e2) {} }
    if (rid == null) return
    // Faction.ai.ltgd.navalTargetRegionId (aiFaction.LTGD.navalTargetRegionID does not exist,
    // so every attempt failed and switched colonial expeditions off for the session)
    try { f.ai.ltgd.navalTargetRegionId = rid; s.cool[fn] <- CFG.colonialCooldown; log(fn + " aims a naval expedition at " + pick) } catch (e) { log("colonial target failed: " + e); CFG.colonial = false }
}

// ---------------------------------------------------------------- turn
local function worldStep() {
    local s = store(), t = turnNo()
    if (s.lastTurn == t) return
    s.lastTurn = t
    scanMap()
    local fs = factions(), idx = {}
    foreach (f in fs) { local fn = fname(f); if (fn != null) idx[fn] <- f }
    FIDX.map = idx
    foreach (f in fs) {
        if (!alive(f)) continue
        local fn = fname(f)
        if (fn == null || fn == "slave" || sphereOf(fn) == null) continue
        foreach (te in TECHS) {
            if (hasTech(fn, te.id)) continue
            try { if (roll(chance(fn, te))) learn(f, te.id, "spread") } catch (e) { log("roll " + fn + " " + te.id + ": " + e) }
        }
    }
    epidemicStep()
}
local function factionStep(f) {
    if (f == null || !alive(f)) return
    try { contactCheck(f) } catch (e) { log("contact: " + e) }
    try { oceanCheck(f) } catch (e) { log("ocean: " + e) }
    try { colonialStep(f) } catch (e) { log("colonial: " + e) }
}
local function probe() {
    API.units = unitRegistry()
    log("unit registry: " + (API.units == null ? "NOT FOUND - unit gating off" : "found"))
    if (API.units != null) {
        local u = findUnit("NE Trebuchet")
        log("unit lookup NE Trebuchet: " + (u == null ? "FAILED - unit gating off" : "ok"))
        if (u == null) API.units = null
        else { local me = playerFaction(); log("hasOwnership(player): " + S(me == null ? null : ownsUnit(u, me))) }
    }
    API.probed = true
}
local function onLoad() {
    try {
        if (!API.probed) probe()
        scanMap()
        applyOwnership()
        worldCounters()
        testCounterNames()
        techCounters()
        log("loaded: " + TECHS.len() + " techs; " + store().has.len() + " factions with techs")
    } catch (e) { log("load: " + e) }
}
::events.on("campaignMapLoaded", @(...) onLoad())
::events.on("FactionTurnStart", function(e) {
    local f = null; try { f = e.faction } catch (x) {}
    if (!API.probed) onLoad()
    try { if (f == null || isPlayer(f)) { worldStep(); worldCounters() } } catch (x) { log("world: " + x) }
    factionStep(f)
})
function dlva_tech_probe() { API.probed = false; API.unitBy = null; API.own = null; API.war = null; API.gate = null; probe(); return "see [TECH] lines in the log" }
function dlva_tech_force_turn() { store().lastTurn = -1; worldStep(); return "ok" }
function dlva_tech_grant(fn, tid) {
    scanMap()
    foreach (f in factions()) if (fname(f) == fn) { learn(f, tid, "console"); return "granted" }
    return "no such faction"
}

// ---------------------------------------------------------------- screen (Religious War kit, ::dlvaUI.kit)
if (!("tab" in ui)) ui.tab <- 0
local function K() { return ::dlvaUI.kit }
local function act(fn) { try { K().pending.append(fn) } catch (e) { try { fn() } catch (x) { log("action failed: " + x) } } }
local ERAS = [ { name = "High Middle Ages", to = 1250 }, { name = "Late Middle Ages", to = 1400 }, { name = "Age of Discovery", to = 9999 } ]
if (!("era" in ui)) ui.era <- 0
if (!("selected" in ui)) ui.selected <- {}
local function rows(me) {
    local fn = fname(me), out = [], y = yearNow()
    foreach (t in TECHS) {
        local e = eligible(fn, t)
        if (e == null) continue
        local has = hasTech(fn, t.id), val = "", p = 0.0, state = 0
        if (has) { val = "Learned " + (firstYear() + store().has[fn][t.id] / CFG.turnsPerYear); state = 0 }
        else if (y < t.year) { val = "Not before " + t.year; state = 2 }
        else {
            p = chance(fn, t); state = 1
            val = p <= 0 ? "Needs " + (t.contact > 0 ? "contact" : (t.gates.len() > 0 ? "a " + t.gates[0][0] + " building" : "a neighbour who knows it"))
                         : (((p * 1000 + 0.5).tointeger() / 10.0).tostring() + "% a turn")
        }
        local first = (t.id in store().first) ? store().first[t.id] : null
        local tip = t.name + " (" + t.year + "). " + t.desc
        local opened = listFor(fn, t.unlocks), closed = listFor(fn, t.retires)
        if (opened != "") tip += " Brings: " + opened + "."
        if (closed != "") tip += " Retires: " + closed + "."
        if (t.unlocks.len() + t.retires.len() == 0) tip += " (Its buildings and units are still being made.)"
        if (first != null) tip += " First learned by " + first + "."
        if (e != "full") tip += " Your sphere learns this only from neighbours."
        out.append({ id = t.id, has = has, state = state, name = t.name, value = val, p = p, year = t.year, detail = tip })
    }
    out.sort(function(a, b) { return a.year <=> b.year })
    return out
}
local function drawTechniques(a, me) {
    local k = K(), all = rows(me), tabs = []
    local list = [], heading = "", from = 0
    foreach (ei, era in ERAS) {
        tabs.append(era.name)
        if (ei == ui.era) {
            local learned = 0
            foreach (r in all) {
                if (r.year < from || r.year >= era.to) continue
                list.append(r)
                if (r.has) learned++
            }
            local years = from == 0 ? "Before " + era.to : (ei == ERAS.len() - 1 ? "From " + from : from + "-" + (era.to - 1))
            heading = years + "   |   " + learned + " of " + list.len() + " learned"
        }
        from = era.to
    }
    local got = k.tabRow(tabs, a.x, a.y, ui.era, (a.w - 16) / 3, 32)
    if (got >= 0 && got != ui.era) act(function() { ui.era = got })
    k.label(heading, a.x, a.y + 42, a.w, 24, 15, k.C.muted, -1)

    local top = a.y + 76, h = a.h - 76, w = (a.w * 0.56).tointeger(), rowH = 66
    if (list.len() == 0) {
        k.label("No techniques for your sphere in this era.", a.x, top, a.w, 32, 16, k.C.muted, -1)
        return
    }
    local first = k.scrolled("tech_era" + ui.era, a.x, top, w, h, list.len(), rowH)
    local chosen = null
    foreach (r in list)
        if (ui.era in ui.selected && r.id == ui.selected[ui.era]) { chosen = r; break }
    if (chosen == null) chosen = list[first]

    for (local i = first; i < list.len() && (i - first + 1) * rowH <= h; i++) {
        local r = list[i], y = top + (i - first) * rowH, rw = w - 34
        local hit = ::dlvaUI.hitRect(a.x, y, rw, rowH - 6, null, r.id)
        if (hit.clicked) { local id = r.id, era = ui.era; act(function() { ui.selected[era] <- id }) }
        k.card(a.x, y, rw, rowH - 6, r.id == chosen.id || hit.hovered)
        local col = r.has ? k.C.good : (r.state == 2 ? k.C.dim : (r.p <= 0 ? k.C.warn : k.C.muted))
        k.label(r.name, a.x + 14, y + 4, rw - 100, 27, 17, k.C.body, -1, true)
        k.label(r.year, a.x + rw - 80, y + 4, 65, 27, 14, k.C.muted, 1)
        k.label(r.value, a.x + 14, y + 32, rw - 28, 21, 14, col, -1)
    }

    local dx = a.x + w + 14, dw = a.w - w - 14
    k.card(dx, top, dw, h)
    k.image("tab_tech", dx + 16, top + 12, 44, 44)
    k.label(chosen.has ? "Learned" : "Technique", dx + 70, top + 15, dw - 84, 20, 14, chosen.has ? k.C.good : k.C.gold, -1)
    k.label(chosen.value, dx + 70, top + 36, dw - 84, 20, 15, k.C.body, -1)
    k.rule(dx + 16, top + 63, dw - 32)
    k.para(chosen.detail, dx + 18, top + 87, dw - 36, h - 104, 16)
}
local function drawChronicle(a) {
    local k = K(), s = store()
    k.card(a.x, a.y, a.w, a.h)
    k.label("News of the world", a.x, a.y + 8, a.w, 30, 18, k.C.gold, 0, true)
    k.rule(a.x + 200, a.y + 40, a.w - 400)
    k.feed("tech_news", s.news, a.x + 16, a.y + 56, a.w - 32, a.h - 68)
}
local function drawScreen(a) {
    local k = K()
    local me = playerFaction(), fn = fname(me)
    if (me == null) { k.label("No player faction.", a.x, a.y, a.w, 30, 15, k.C.muted, -1); return }
    local got = k.tabRow(["Techniques", "Chronicle"], a.x, a.y, ui.tab, 200, 34,
        ["Browse your sphere's techniques by era. Select one to see what it unlocks.", "Who learned what, and when"])
    if (got >= 0) act(function() { ui.tab = got })
    k.label("The year " + yearNow() + "   Sphere: " + sphereName(sphereOf(fn)), a.x + 420, a.y, a.w - 420, 34, 14, k.C.muted, 1)
    local b = { x = a.x, y = a.y + 50, w = a.w, h = a.h - 50 }
    if (ui.tab == 1) drawChronicle(b)
    else drawTechniques(b, me)
}
try {
    ::dlvaUI.kit.register({ id = "tech", name = "Technology", title = "Technology", subtitle = "Discoveries, requirements, and unlocks", order = 3, icon = "tab_tech",
        tip = "Technology: techniques of your sphere, their chances and what they bring", draw = drawScreen })
} catch (e) { log("panel kit unavailable: " + e) }
function dlva_tech_toggle() { try { return ::dlvaUI.kit.toggle("tech") } catch (e) { return false } }

// Console commands and calls from other modules: a plain `function` is local to this file, so name them at the root.
::dlva_tech_probe <- dlva_tech_probe
::dlva_tech_force_turn <- dlva_tech_force_turn
::dlva_tech_grant <- dlva_tech_grant
::dlva_tech_toggle <- dlva_tech_toggle
