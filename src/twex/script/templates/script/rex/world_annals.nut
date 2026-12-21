// ============================================================================
// world_annals.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// A dated year-book: each year's entries go to the chronicle as the campaign reaches them. Headline rows,
// and rows about the realm the player rules, also show as notices (CONFIG.PER_TURN a turn at most). A row
// that the game's own history may have overturned carries a map test; if the map does not agree it waits
// CONFIG.GRACE years, then lapses quietly. Rows from years already past when the script first runs are
// written to the chronicle without notices.
//
// HOW TO USE IT
//   All the data is in ROWS. The engine code below names no faction, region or year. A row:
//     y = 1099, t = "Title", b = "Body text"
//     g = true                              a headline: every player sees it
//     about = ["faction", ...]              players of these factions see it as a notice
//     alive = ["faction", ...]              shown only while these factions stand
//     own = ["Region_Province", ["faction", ...]]       shown only if one of these factions holds the region
//     ownFaith = ["Region_Province", ["faith", ...]]   shown only if a faction of these faiths holds it
//   The examples are dated events of the stock Medieval II 1080 campaign's age, with stock faction and region
//   names. Write your own rows in the same shape; there is no limit on how many.
//
// NEEDS
//   ::dlvaInc (01_event_engine), ::dlvaOptionOn (02_options, when present)
//
// REX SET
//   Faith entries use the culture name.
// ============================================================================

// ======================================================================== MODDER DATA
local CONFIG = {
    GRACE = 2,          // years a row may wait for its map test before it lapses
    PER_TURN = 1,       // notices from this script in one turn (the event engine's own cap also applies)
    TITLE = "Annals of ",   // notice title prefix; the year and the row title follow
}

local ROWS = [
    { y = 1085, t = "Toledo Taken", b = "King Alfonso of Leon and Castile enters Toledo, the old royal city of the Visigoths, after a long siege.", own = ["Toledo_Province", ["spain"]], about = ["spain", "moors"] },
    { y = 1086, t = "The Great Survey", b = "King William's clerks go through every shire of England, writing down who holds each manor and what it is worth.", alive = ["england"], about = ["england"] },
    { y = 1088, t = "Masters of Law at Bologna", b = "At Bologna, masters begin to teach the old Roman law to students who come from across Christendom." },
    { y = 1095, t = "The Call at Clermont", g = true, b = "Pope Urban preaches at Clermont: let the knights of the West go east and free the Holy Sepulchre. The crowd answers, God wills it.", alive = ["papal_states"], about = ["papal_states", "france"] },
    { y = 1099, t = "Jerusalem Taken", g = true, b = "The crusaders storm Jerusalem after a long march from the West.", ownFaith = ["Jerusalem_Province", ["catholic"]] },
    { y = 1115, t = "A House at Clairvaux", b = "A young monk named Bernard leads twelve brothers into a wild valley of Champagne and founds the abbey of Clairvaux." },
    { y = 1130, t = "A Crown for Sicily", b = "Roger of Hauteville is crowned king of Sicily at Palermo, lord of Greeks, Arabs and Latins.", alive = ["sicily"], about = ["sicily"] },
    { y = 1147, t = "Lisbon Taken", b = "King Afonso and crusaders bound for the Holy Land take Lisbon after a siege of four months.", own = ["Lisbon_Province", ["portugal"]], about = ["portugal", "moors"] },
    { y = 1163, t = "A Cathedral for Paris", b = "The first stone of a new cathedral of Our Lady is laid on the island in the Seine at Paris." },
    { y = 1170, t = "Murder in the Cathedral", b = "Four knights of King Henry kill Archbishop Thomas Becket in his cathedral at Canterbury.", alive = ["england"], about = ["england", "papal_states"] },
    { y = 1187, t = "Jerusalem Has Fallen", g = true, b = "Salah ad-Din has taken Jerusalem. The call for a new crusade goes out across Christendom.", ownFaith = ["Jerusalem_Province", ["islam"]] },
    { y = 1204, t = "The Queen of Cities Sacked", g = true, b = "The crusade turns on Constantinople and sacks it. A Latin emperor is crowned in the Great Church.", ownFaith = ["Constantinople_Province", ["catholic"]], about = ["byzantium", "venice"] },
    { y = 1215, t = "The Great Charter", b = "At Runnymede the barons make King John seal a charter of their liberties.", alive = ["england"], about = ["england"] },
    { y = 1241, t = "Disaster at Mohi", b = "The Mongols destroy the Hungarian host at the river Sajo. King Bela flees to the coast.", alive = ["hungary"], about = ["hungary", "mongols"] },
    { y = 1291, t = "Acre Falls", g = true, b = "The last great crusader city in the Holy Land falls to the Mamluks of Egypt.", ownFaith = ["Acre_Province", ["islam"]], about = ["egypt"] },
]
// ==================================================================== END MODDER DATA

local function I() { return ::dlvaInc }
local function log(m) { try { println("[ANNALS] " + m) } catch (e) {} }
local function wanted() { try { return ::dlvaOptionOn("annals") } catch (e) { return true } }
local function st() { return I().store("annals", { done = {}, firstYear = -1, shownQ = -1, shownN = 0, lapsed = 0, written = 0 }) }
local function rowKey(i, r) { return r.y + ":" + i }
local function byName(n) { foreach (f in I().factions()) if (f.name == n) return f; return null }
local function faithOf(f) { try { return ::game.cultureName(f.cultureId).tolower() } catch (e) { return "" } }
local function holder(region) { try { return I().settlementOf(I().region(region)).owner } catch (e) { return null } }
local function ok(r) {
    if ("alive" in r) foreach (n in r.alive) { local f = byName(n); if (f == null || !I().alive(f)) return false }
    if ("own" in r) {
        local h = holder(r.own[0]), hit = false
        if (h != null) foreach (n in r.own[1]) if (h.name == n) hit = true
        if (!hit) return false
    }
    if ("ownFaith" in r) {
        local h = holder(r.ownFaith[0]), hit = false
        if (h != null) foreach (n in r.ownFaith[1]) if (faithOf(h) == n) hit = true
        if (!hit) return false
    }
    return true
}
local function placeOf(r) {
    local k = ("own" in r) ? r.own[0] : (("ownFaith" in r) ? r.ownFaith[0] : null)
    if (k == null) return -1
    try { return I().region(k).id } catch (e) { return -1 }
}
local function mine(r, p) { if (!("about" in r)) return false; foreach (n in r.about) if (n == p.name) return true; return false }
local function step(q) {
    local s = st(), year = q / 4
    if (s.firstYear < 0) s.firstYear = year
    local p = I().player()
    if (s.shownQ != q) { s.shownQ = q; s.shownN = 0 }
    foreach (i, r in ROWS) {
        local k = rowKey(i, r)
        if (k in s.done || r.y > year) continue
        if (!ok(r)) {
            if (year > r.y + CONFIG.GRACE) { s.done[k] <- "lapsed"; s.lapsed++ }
            continue
        }
        s.done[k] <- "written"; s.written++
        local loud = r.y >= s.firstYear && p != null && wanted() && ((("g" in r) && r.g) || mine(r, p)) && s.shownN < CONFIG.PER_TURN
        if (loud) { s.shownN++; I().news(CONFIG.TITLE + r.y + ": " + r.t, r.b, [p.id], placeOf(r)) }
        else I().chronicle(r.t + ". " + r.b, placeOf(r))
    }
}
local BOOT = { done = false }
local function boot() {
    if (BOOT.done || !("dlvaInc" in getroottable())) return
    BOOT.done = true
    I().onQuarter(function(q) { try { step(q) } catch (e) { log("step: " + e) } })
    log("registered, " + ROWS.len() + " rows")
}
boot()
::events.on("campaignTick", function(...) { if (!BOOT.done) try { boot() } catch (e) { log("boot failed: " + e) } })

// Console: sq ::dlva_annals_status()
::dlva_annals_status <- function() {
    local s = st(), r = ROWS.len() + " rows, " + s.written + " written, " + s.lapsed + " lapsed, first year " + s.firstYear
    foreach (row in ROWS) foreach (k in ["own", "ownFaith"]) if (k in row && I().region(row[k][0]) == null) log("NOT FOUND region " + row[k][0] + " (" + row.y + ")")
    log(r); return r
}
log("loaded")
