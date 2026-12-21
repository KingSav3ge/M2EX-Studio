// ============================================================================
// natural_wonders.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// The first time one of the player's family stands at a wonder of the world (a mountain, a ruin, a great
// church), the court hears of it and a picture is shown. Each wonder fires once per save, at most
// CONFIG.PER_TURN a turn. A wonder can also give the visitor a trait, so the sight can carry an effect.
//
// HOW TO USE IT
//   Everything this script knows comes from the WONDERS table below. The engine code under it names no
//   faction, region or person. A wonder is found in one of four ways (give one):
//     region     = "Palermo_Province"   the visitor stands anywhere in that region (descr_regions name)
//     settlement = "Cairo"              the visitor stands in that settlement (descr_strat name)
//     tile       = [x, y, radius]       the visitor stands within radius tiles of x,y
//     trait      = "Saw_Etna"           a trait the visitor already has (give it with your own EDCT trigger)
//   Optional per wonder:
//     pic        an event picture name; defaults to CONFIG.DEFAULT_PIC
//     giveTrait  [trait name, level]: the visitor gets this trait when he sees it. The trait must exist in
//                export_descr_character_traits.txt with text in export_VnVs.txt.
//   The examples are places on the stock Medieval II 1080 map (imperial_campaign). Replace them with yours.
//
// NEEDS
//   ::dlvaInc (01_event_engine.nut)
// ============================================================================

// ======================================================================== MODDER DATA
local CONFIG = {
    WHO = "family",              // "family" (family members), "generals" (any general) or "any" character
    PER_TURN = 1,                // wonders announced in one turn at most
    DEFAULT_PIC = "POINTS",      // event picture used when a wonder names none
    AI_CHRONICLE = true,         // an AI family seeing a wonder goes to the chronicle (no popup)
}

// key: title, text, one way to find it, and optional pic / giveTrait.
// Examples on the stock 1080 map; the pictures are placeholders and no art is included.
local WONDERS = {
    etna = { region = "Palermo_Province", title = "The fire mountain",
        text = "Smoke by day and fire by night stand over Sicily. The people say a king sleeps beneath it.",
        pic = "your_picture_etna" },
    pyramids = { region = "Cairo_Province", title = "The pyramids of Giza",
        text = "Three mountains of cut stone stand on the edge of the desert. No one can say how they were raised.",
        pic = "your_picture_pyramids" },
    ararat = { region = "Yerevan_Province", title = "Mount Ararat",
        text = "The Armenians point to the snow at the top and say that the Ark rests there still.",
        giveTrait = ["Your_Trait_Saw_Ararat", 1] },
    // hagia_sophia = { settlement = "Constantinople", title = "The Great Church", text = "..." },
    // straits      = { tile = [212, 120, 3], title = "The narrow sea", text = "..." },
    // relic        = { trait = "Your_Trait_Saw_Relic", title = "A holy relic", text = "..." },
}
// ==================================================================== END MODDER DATA

local P = "[WONDER] "
local function log(m) { try { println(P + m) } catch (e) {} }
local function I() { return ::dlvaInc }

local REG = { ids = null }          // region name -> id, built once a campaign is open
local function regionIds() {
    if (REG.ids != null) return REG.ids
    REG.ids = {}
    foreach (key, w in WONDERS) {
        if (!("region" in w)) continue
        local r = I().region(w.region)
        if (r == null) { log("wonder " + key + ": no region " + w.region); continue }
        try { REG.ids[key] <- r.id } catch (e) { try { REG.ids[key] <- r.index } catch (x) {} }
    }
    return REG.ids
}

local function nameOf(c, r) {
    foreach (o in [r, c]) foreach (k in ["fullName", "displayName", "name"]) {
        try { local v = o[k]; if (v != null && v != "") return v.tostring() } catch (e) {}
    }
    return "One of your family"
}
local function eligible(c, r) {
    if (CONFIG.WHO == "any") return true
    if (CONFIG.WHO == "generals") { try { return c.isGeneral() } catch (e) { return false } }
    try { return r.isFamilyMember } catch (e) { return false }
}
local function sees(key, w, c, r) {
    if ("trait" in w) {
        local lv = 0
        try { lv = r.traitLevel(w.trait) } catch (e) {}
        return lv != null && lv > 0
    }
    if ("region" in w) {
        local ids = regionIds()
        if (!(key in ids)) return false
        try { return c.regionId == ids[key] } catch (e) { return false }
    }
    if ("settlement" in w) {
        try { local s = c.settlement; return s != null && s.name == w.settlement } catch (e) { return false }
    }
    if ("tile" in w) {
        try {
            local dx = c.x - w.tile[0], dy = c.y - w.tile[1], rr = w.tile[2]
            return dx * dx + dy * dy <= rr * rr
        } catch (e) { return false }
    }
    return false
}
local function reveal(f, who, key, w, rec) {
    if ("giveTrait" in w && rec != null) {
        try { rec.addTrait(w.giveTrait[0], w.giveTrait[1]) } catch (e) { log(key + ": trait failed: " + e) }
    }
    local pic = ("pic" in w) ? w.pic : CONFIG.DEFAULT_PIC
    local fid = -1
    try { fid = f.id } catch (e) {}
    I().news(w.title, who + " has come home from the road with a tale to tell.\n\n" + w.text, [fid], -1, pic)
}

// one faction's family: returns how many wonders were announced
local function scan(f, budget, player) {
    local n = 0, shown = 0
    try { n = f.characterCount } catch (e) { return 0 }
    for (local i = 0; i < n && shown < budget; i++) {
        local c = null, r = null
        try { c = f.character(i); r = c.record } catch (e) {}
        if (c == null || r == null || !eligible(c, r)) continue
        foreach (key, w in WONDERS) {
            local fkey = "wonder:" + (player ? "" : f.name + ":") + key
            if (I().done(fkey) || !sees(key, w, c, r)) continue
            if (!I().once(fkey)) continue
            if (player) reveal(f, nameOf(c, r), key, w, r)
            else {
                if ("giveTrait" in w) try { r.addTrait(w.giveTrait[0], w.giveTrait[1]) } catch (e) {}
                if (CONFIG.AI_CHRONICLE) I().chronicle(nameOf(c, r) + " of " + I().fname(f) + " has seen " + w.title + ".")
            }
            shown++
            if (shown >= budget) break
        }
    }
    return shown
}

local function step(q) {
    local p = I().player()
    if (p != null && I().alive(p)) scan(p, CONFIG.PER_TURN, true)
    // AI families only earn the trait (when a wonder gives one) and a chronicle line
    foreach (f in I().factions()) {
        if (f == p || !I().alive(f)) continue
        try { scan(f, 1, false) } catch (e) {}
    }
}

local BOOT = { done = false }
local function boot() {
    if (BOOT.done || !("dlvaInc" in getroottable())) return
    BOOT.done = true
    I().onQuarter(step)
    log("registered, " + WONDERS.len() + " wonders")
}
boot()
::events.on("campaignTick", function(...) { if (!BOOT.done) try { boot() } catch (e) { log("boot failed: " + e) } })
::events.on("campaignMapLoaded", function(...) { REG.ids = null })

// Console: sq ::dlva_wonders_probe()        what has been seen, and whether every place resolves
//          sq ::dlva_wonders_show("etna")   show one wonder's notice now
::dlva_wonders_probe <- function() {
    local seen = 0, ids = regionIds()
    foreach (key, w in WONDERS) {
        if (I().done("wonder:" + key)) { seen++; log("seen " + key) }
        if ("region" in w && !(key in ids)) log("NOT FOUND region " + w.region + " for " + key)
    }
    return seen + " of " + WONDERS.len() + " wonders seen"
}
::dlva_wonders_show <- function(key) {
    if (!(key in WONDERS)) return "unknown wonder"
    local p = I().player()
    if (p == null) return "no player"
    reveal(p, "A traveller", key, WONDERS[key], null)
    return "shown"
}
log("loaded")
