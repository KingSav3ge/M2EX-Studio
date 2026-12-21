// ============================================================================
// 02_options.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Switches for optional scripts, saved with the campaign, on one panel page. Other scripts ask ::dlvaOptionOn("id").
//
// SETTINGS
//   OPTIONS rows; each id must be one your scripts ask for.
//
// NEEDS
//   ::dlvaInc (01_event_engine), ::dlvaUI.kit (00_panel_kit)
//
// Options - switches for the optional world scripts, saved with the campaign.
//
// Needs the event engine (::dlvaInc) and the panel kit (::dlvaUI.kit).
//   A script asks ::dlvaOptionOn("id") before it acts. Everything is on until the
//   player turns it off. Add a switch by adding a row to OPTIONS.
// Console: sq ::dlva_options_status()   Log: "[OPTIONS]".
// ============================================================================
local OPTIONS = [
    ["exiles", "Exiles rise on their own", "A fallen realm may return by itself in a restless town. Restoring one yourself is always possible."],
    ["ai_upgrades", "Other realms upgrade their veterans", "AI realms may turn veteran troops into better ones, at the same price you pay."],
    ["ai_unions", "Other realms unite their crowns", "Long-standing allies among the AI realms may become one realm."],
    ["tidings", "News of foreign realms", "Notices when a neighbour or ally rises, declines or has its capital taken. Switched off, they still go to the chronicle."],
    ["rulers", "News of new rulers", "A notice when a neighbour or an ally has a new ruler."],
    ["refill", "Armies refill in their own land", "Once a season, field armies at home regain a few men at the normal price. This holds for every realm."],
    ["honours", "Veteran regiments earn names", "A regiment of yours with six chevrons and no name is named after the region it stands in."],
    ["last_stands", "Last stands", "An AI realm that has lost most of its land raises its remaining men once."],
    ["crown_offers", "Offers of a new crown", "When a realm returns, forms or rises, you are asked whether to rule it instead."],
    ["ambitions", "Ambitions of the crown", "Goals for your realm drawn from its history, each rewarded once. See Ambitions under Realm."],
    ["ai_annex", "Other realms annex their vassals", "An AI lord may take in a small vassal that has served it for many years."],
    ["goods", "Goods of the land", "Fish, wine, luxuries, cloth and mints give their towns more than trade. See Goods under Ledger."],
    ["annals", "Annals of the world", "A notice for the great events of each year and for those touching your realm. Switched off, they still go to the chronicle."],
    ["civil_wars", "Civil wars", "A disloyal lord with a large army may rise against his ruler and claim the crown, in your realm too. You are offered the chance to buy him off first."]
]
local function I() { return ::dlvaInc }
local function log(m) { try { println("[OPTIONS] " + m) } catch (e) {} }
local function st() { return I().store("options", { off = {} }) }
::dlvaOptionOn <- function(id) { try { return !(id in st().off) } catch (e) { return true } }
local function flip(id) {
    local off = st().off
    if (id in off) off.$rawdelete(id)
    else off[id] <- true
    log(id + (id in off ? " off" : " on"))
}
local function draw(a) {
    local k = ::dlvaUI.kit, y = a.y
    k.label("These switches are saved with this campaign and take effect at once.", a.x, y, a.w, 26, 15, k.C.muted, -1)
    y += 38
    // the list scrolls once it is taller than the page.
    local h = a.y + a.h - y, first = OPTIONS.len() * 58 > h ? k.scrolled("options", a.x, y, a.w, h, OPTIONS.len(), 58) : 0
    for (local n = first; n < OPTIONS.len() && (n - first + 1) * 58 <= h; n++) {
        local o = OPTIONS[n]
        local on = ::dlvaOptionOn(o[0]), id = o[0]
        k.card(a.x, y, a.w - (first > 0 || OPTIONS.len() * 58 > h ? 36 : 0), 54)
        k.text(o[1], a.x + 16, y + 7, 17, on ? k.C.gold : k.C.muted)
        local bx = a.x + a.w - (OPTIONS.len() * 58 > h ? 162 : 126)
        k.label(o[2], a.x + 16, y + 29, a.w - 196, 22, 14, k.C.body, -1)
        if (k.button(on ? "On" : "Off", bx, y + 10, 110, 34, true, on ? "Press to switch it off" : "Press to switch it on", on, "opt" + id))
            k.pending.append(function() { flip(id) })
        y += 58
    }
}
try {
    ::dlvaUI.kit.register({ id = "options", parent = "ledger", page = "Options", name = "Options", title = "Options", subtitle = "Switches for the living world",
        order = 11, icon = "tab_ledger", tip = "Options: switch the optional events of the world on or off", draw = draw })
} catch (e) { log("panel kit unavailable: " + e) }
::dlva_options_status <- function() {
    local r = ""
    foreach (o in OPTIONS) r += o[0] + "=" + (::dlvaOptionOn(o[0]) ? "on " : "off ")
    log(r); return r
}
log("loaded")
