// ============================================================================
// waymarks_and_refitting.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Mountain passes, pilgrim roads and faith marches as hidden region resources for buildings; dated works by event counter; frontier posts show the land around; worn units refit at home way stations.
//
// SETTINGS
//   The pass and pilgrim region lists, CFG building names and watch ranges. The three hidden resource
//   names must be on the hidden_resources line of export_descr_buildings.txt.
//
// NEEDS
//   ::dlvaInc (01_event_engine)
//
// Waymarks - passes, marches, pilgrim roads and regional refitting.
//
// To reuse it, change the tables under "data" and the building names under CFG.
//
// 1. Region tags. Buildings can ask for a hidden resource. The engine lets a
//    script switch one on for a region but does not save it, so this module
//    sets three on every load and every quarter; descr_regions.txt is not
//    touched:
//      dlva_pass     mountain passes and gates (fixed list)
//      dlva_pilgrim  pilgrim roads and shrines (fixed list)
//      dlva_march    land borders with a realm of another faith (worked out)
//    The three names must be on the hidden_resources line of
//    export_descr_buildings.txt.
// 2. Dated works. Sets event counters from a given year, for buildings whose
//    craft did not exist in 1180.
// 3. Watch range. The human player's frontier posts show the land around.
// 4. Regional refitting. A worn unit standing in its own realm's region, where
//    the town has a way station or frontier fort, gets some men back each
//    quarter, but only if that town can raise the same unit itself. Never in
//    a siege, at sea, or in a region the realm does not hold.
//
// Needs 01_event_engine (::dlvaInc) for the quarter clock.
// Console: sq ::dlva_waymarks_probe()      Log lines start with "[WAY]".
// ============================================================================

local P = "[WAY] "
local function log(m) { try { println(P + m) } catch (e) {} }

local CFG = {
    refit = 0.10,                       // share of full strength given back each quarter
    watch = { dlva_march_post = 8, dlva_march_fort = 14, dlva_pass_post = 8, dlva_pass_fort = 14 },   // tiles
    marchesAt1180 = 152,                // borders counted on the 1180 start map; only compared in the log
    frontier = "frontier_post", way = "waystation",
    refitLevels = ["dlva_post_station", "dlva_pilgrim_hospice", "dlva_monastery_hospice", "dlva_pilgrim_ribat", "dlva_shrine_camp", "dlva_great_caravanserai", "dlva_tambo", "dlva_march_fort", "dlva_pass_fort"],
}

// ---------------------------------------------------------------- data
local PASSES = [
    "Chur_Province", "Trent_Province", "Turin_Province", "Sisteron_Province", "Nice_Province", "Zurich_Province",
    "Salzburg_Province", "Klagenfurt_Province", "Pamplona_Province", "Huesca_Province", "Barcelona_Province", "Derbent_Province",
    "Tbilisi_Province", "Sukhumi_Province", "Kutaisi_Province", "Telavi_Province", "Sofia_Province", "Nis_Province",
    "Plovdiv_Province", "Tarnovo_Province", "Ohrid_Province", "Ras_Province", "Lamia_Province", "Alba_Iulia_Province",
    "Cluj_Province", "Suceava_Province", "Trencin_Province", "Craiova_Province", "Anazarbus_Province", "Kermanshah_Province",
    "Hamadan_Province", "Herat_Province",
    "Tyrol_Province", "Viennois_Province",
    "Sozopolis_Province",
]
local PILGRIM = [
    "Kent_Province", "London_Province", "Corunna_Province", "Nemetobriga_Province", "Leon_Province", "Burgos_Province",
    "Pamplona_Province", "Huesca_Province", "Gascony_Province", "Poitou_Province", "Toulouse_Province", "Auvergne_Province",
    "Nivernais_Province", "Languedoc_Province", "Ile_de_France_Province", "Lyonnais_Province", "Turin_Province", "Pisa_Province",
    "Siena_Province", "Rome_Province", "Iguvium_Province", "Benevento_Province", "Bari_Province", "Brindisi_Province",
    "Venice_Province", "Trier_Province", "Jerusalem_Province", "Acre_Province", "Antioch_Province", "Constantinople_Province",
    "Thessalonica_Province", "Raithu_Province", "Oviedo_Province", "Segida_Province", "New_Province10", "Saintonge_Province",
    "Agde_Province", "Coimbra_Province", "Braga_Province", "England_Province", "Hampshire_Province", "Norfolk_Province",
    "Cheruscium_Province", "DLVA8_EA_Northern_Scandinavia_09_Region", "Hedmark_Province", "Uppland_Province", "Asciburgium_Province", "New_Province20",
    "Chur_Province", "Passau_Province", "Coridorgis_Province", "Gyor_Province", "Belgrade_Province", "Nis_Province",
    "Sofia_Province", "Plovdiv_Province", "Adrianople_Province", "Sidon_Province", "Tripolis_Syria_Province", "Amathous_Province",
    "Rhodes_Province", "Vicus_Venedae_Province", "Novgorod_Province", "Tbilisi_Province", "Olane_Province", "Lalibela_Province",
    "Axum_Province", "Mecca_Province", "Medina_Province", "Damascus_Province", "Karak_Province", "Tabuk_Province",
    "Al_Ula_Province", "Cairo_Province", "Suez_Province", "Thebes_Egypt_Province", "Alexandria_Province", "Barce_Province",
    "Tripoli_Africa_Province", "Kairouan_Province", "Volubilis_Province", "Baghdad_Province", "Hilla_Province", "Salma_Province",
    "Hamadan_Province", "Kermanshah_Province", "Ray1_Province", "Zabid_Province", "Sanaa_Province", "Taif_Province",
    "Suakin_Province", "Tus_Province", "Qom_Province", "Nishapur_Province", "Nigira_Province", "DLVA8_EA_Upper_Guinea_02_Region",
    "DLVA8R_Ife_Core_Region",
    "Somerset_Province", "Deheubarth_Province", "Galloway_Province", "Artois_Province", "Liege_Province", "Tyrol_Province", "Vienna_Province", "Orleanais_Province", "Labourd_Province", "Cantabria_Province",
]
local DATED = [["dlva_gw_cloth", 1200], ["dlva_gw_press", 1460], ["dlva_gw_physic", 1545]]

// ---------------------------------------------------------------- helpers
local function regions() {
    local out = []
    try { local n = ::stratMap.regionCount(); for (local i = 0; i < n; i++) { local r = ::stratMap.region(i); if (r != null) out.append(r) } } catch (e) { log("region scan: " + e) }
    return out
}
local function seatOf(r) { try { return r.settlement } catch (e) { return null } }
local function ownerOf(r) { local s = seatOf(r); if (s == null) return null; try { return s.owner } catch (e) { return null } }
local function setTag(r, tag, on) {
    try { if (r.hasHiddenResource(tag) != on) return r.setHiddenResource(tag, on) ? 1 : -1 } catch (e) { return -1 }
    return 0
}
local function levelOf(s, chain) { try { local b = s.buildingOfChain(chain); return b == null ? "" : b.levelName } catch (e) { return "" } }
local function isPlayer(f) { try { return f.isPlayerControlled == 1 || f.isPlayerControlled == true } catch (e) { return false } }

// ---------------------------------------------------------------- 1. tags
local LAST = { pass = 0, pilgrim = 0, march = 0, failed = 0, missing = "" }
local function bordersOtherFaith(r) {
    local o = ownerOf(r)
    if (o == null) return false
    try {
        if (o.name == "slave") return false
        for (local i = 0; i < r.neighbourCount; i++) {
            local q = r.neighbour(i)
            if (q == null || q.isBlocked || q.crossingCount < 1) continue
            local p = ownerOf(q.region)
            if (p != null && p.name != "slave" && p.id != o.id && p.religionId != o.religionId) return true
        }
    } catch (e) {}
    return false
}
local function tagRegions() {
    local seen = {}
    LAST.pass = 0; LAST.pilgrim = 0; LAST.march = 0; LAST.failed = 0; LAST.missing = ""
    foreach (r in regions()) {
        local nm = null
        try { nm = r.name } catch (e) { continue }
        seen[nm] <- true
        local pass = PASSES.indexof(nm) != null, pilgrim = PILGRIM.indexof(nm) != null, march = bordersOtherFaith(r)
        if (pass) LAST.pass++
        if (pilgrim) LAST.pilgrim++
        if (march) LAST.march++
        if (setTag(r, "dlva_pass", pass) < 0) LAST.failed++
        if (setTag(r, "dlva_pilgrim", pilgrim) < 0) LAST.failed++
        if (setTag(r, "dlva_march", march) < 0) LAST.failed++
    }
    foreach (l in [PASSES, PILGRIM]) foreach (n in l) if (!(n in seen)) LAST.missing += n + " "
}

// ---------------------------------------------------------------- 2. dated works
local function datedWorks() {
    local y = 0
    try { y = ::Campaign.current().year.tointeger() } catch (e) { return }
    if (y < 1000) y += 1180             // the campaign counts years from 0 = 1180
    foreach (d in DATED) if (y >= d[1]) {
        try { local v = ::game.eventCounter(d[0]); if (v == null || v == 0) { ::game.setEventCounter(d[0], 1); log(d[0] + " open") } } catch (e) { log("counter " + d[0] + ": " + e) }
    }
}

// ---------------------------------------------------------------- 3. watch range
local function watch(f) {
    local n = 0
    try { n = f.settlementCount } catch (e) { return }
    for (local i = 0; i < n; i++) try {
        local s = f.settlement(i), lv = levelOf(s, CFG.frontier)
        if (!(lv in CFG.watch)) continue
        local d = CFG.watch[lv], cx = s.tileX, cy = s.tileY
        for (local dy = -d; dy <= d; dy++) for (local dx = -d; dx <= d; dx++)
            if (dx * dx + dy * dy <= d * d) try { f.revealTile(cx + dx, cy + dy) } catch (e) {}
    } catch (e) {}
}

// ---------------------------------------------------------------- 4. regional refitting
local KEY = { k = null, said = false }
local function raisable(s) {
    // unit record indexes this town can raise: one entry per active recruit line
    local out = {}
    try {
        for (local i = 0; i < s.recruitCapabilityCount; i++) {
            local t = s.recruitCapability(i)
            if (t == null) continue
            if (KEY.k == null) {
                foreach (k in ["unitTypeIndex", "unitIndex", "unitType", "typeIndex", "unit"]) if (KEY.k == null && (k in t) && typeof t[k] == "integer") KEY.k = k
                if (KEY.k == null) {
                    if (!KEY.said) { KEY.said = true; local ks = ""; foreach (k, v in t) ks += k + " "; log("refitting off; recruit line fields: " + ks) }
                    return out
                }
            }
            out[t[KEY.k]] <- true
        }
    } catch (e) {}
    return out
}
local function townRefits(rid, f) {
    local s = seatOf(::stratMap.region(rid))
    if (s == null || s.owner.id != f.id || s.siegeCount > 0) return null
    if (CFG.refitLevels.indexof(levelOf(s, CFG.way)) == null && CFG.refitLevels.indexof(levelOf(s, CFG.frontier)) == null) return null
    return raisable(s)
}
local function refit(f) {
    local men = 0, cache = {}, n = 0
    try { if (f.name == "slave") return 0; n = f.armyCount } catch (e) { return 0 }
    for (local i = 0; i < n; i++) try {
        local a = f.army(i)
        if (a == null || a.isNavy || a.transportingNavy != null || a.siege != null || a.besiegedSettlement != null) continue
        local rid = a.regionId
        if (!(rid in cache)) cache[rid] <- townRefits(rid, f)
        local can = cache[rid]
        if (can == null || can.len() == 0) continue
        for (local j = 0; j < a.unitCount; j++) {
            local u = a.unit(j)
            if (u == null || u.general != null || u.isMercenary) continue
            local now = u.soldiers, full = u.soldiersMax
            if (now < 1 || now >= full || !(u.type.index in can)) continue
            local more = (full * CFG.refit).tointeger()
            if (more < 1) more = 1
            if (now + more > full) more = full - now
            u.soldiers = now + more
            men += more
        }
    } catch (e) {}
    return men
}

// ---------------------------------------------------------------- clock
local function quarterly(q) {
    tagRegions()
    datedWorks()
    local men = 0
    foreach (f in ::dlvaInc.factions()) { men += refit(f); if (isPlayer(f)) watch(f) }
    log("passes " + LAST.pass + ", pilgrim regions " + LAST.pilgrim + ", marches " + LAST.march + ", tags refused " + LAST.failed + ", men refitted " + men)
    if (LAST.missing != "") log("regions not on the map: " + LAST.missing)
}
local BOOT = { done = false, tagged = false }
local function boot() {
    if (!BOOT.done && ("dlvaInc" in getroottable())) { BOOT.done = true; ::dlvaInc.onQuarter(quarterly); log("registered") }
    if (BOOT.done && !BOOT.tagged && regions().len() > 0) { BOOT.tagged = true; tagRegions(); datedWorks(); log("first run: marches " + LAST.march + " (1180 start map: " + CFG.marchesAt1180 + "), passes " + LAST.pass + "/" + PASSES.len() + ", pilgrim regions " + LAST.pilgrim + "/" + PILGRIM.len() + ", tags refused " + LAST.failed) }   // tags are not saved: set them again on load
}
try { boot() } catch (e) { log("boot: " + e) }
::events.on("GameReloaded", function(...) { BOOT.tagged = false })
::events.on("campaignTick", function(...) { if (!BOOT.done || !BOOT.tagged) try { boot() } catch (e) { log("boot: " + e) } })
::dlva_waymarks_probe <- function() {
    tagRegions()
    log("passes " + LAST.pass + "/" + PASSES.len() + ", pilgrim " + LAST.pilgrim + "/" + PILGRIM.len() + ", marches " + LAST.march + ", refused " + LAST.failed + ", unit field " + (KEY.k == null ? "not read yet" : KEY.k))
}
log("loaded")
