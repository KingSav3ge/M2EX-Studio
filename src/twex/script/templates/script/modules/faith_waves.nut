// ============================================================================
// faith_waves.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Two kinds of slow religious change.
// WAVES: from a year (and, if you wish, once an event counter is set), a faith spreads for some years
//   through a list of regions whose owners have one of the listed faiths, a little each year, up to a cap.
//   An AI realm whose regions in the list turn mostly to the new faith may adopt it; the player is told
//   and can adopt it from the console. Good for a Reformation, a heresy, a revival.
// MISSIONS: in a list of regions, a town held for some years by a realm whose faith is in the list shifts
//   a little each year toward its owner's faith, up to a cap; past a mark it is noted as mixed (syncretic).
//   Good for frontier missions, colonies, or the Baltic crusades.
//
// HOW TO USE IT
//   All the data is in WAVES and MISSIONS. The engine names no faith, faction or region. A wave:
//     id, faith (spreads), year, counter (optional event counter that must be above 0), years (how long),
//     perYear (share added a year, 0..1), cap, capOwned (cap where the owner already has the faith),
//     ownerFaiths = [...] (owners under whom it spreads), regions = [...],
//     adoptAt (average share at which an AI realm of adoptFaiths adopts it; 0 = never), adoptFaiths = [...],
//     startTitle, startText, adoptText ({faction} names the realm)
//   A mission: id, ownerFaiths = [...], regions = [...], afterYears, perYear, cap, mixedAt
//   The examples use stock 1080 faiths and region names: the Cathar heresy in Languedoc and missions on
//   the Baltic shore. Run the probe once to see any region name your map lacks.
//
// NEEDS
//   ::dlvaInc (01_event_engine)
// ============================================================================

// ======================================================================== MODDER DATA
local WAVES = [
    { id = "cathars", faith = "heretic", year = 1140, years = 100, perYear = 0.02, cap = 0.35, capOwned = 0.8,
      ownerFaiths = ["catholic", "heretic"], regions = ["Toulouse_Province", "Marseille_Province"],
      adoptAt = 0.0, adoptFaiths = [],
      startTitle = "The Good Men", startText = "Wandering preachers who call themselves the Good Men are winning followers in the towns of Languedoc, and the bishops are worried.",
      adoptText = "{faction} breaks with Rome and takes up the faith of the Good Men." },
    // A Reformation, for a mod that has a "protestant" faith and sets a counter when printing arrives:
    // { id = "reformation", faith = "protestant", year = 1515, counter = "printing_press", years = 40, perYear = 0.08,
    //   cap = 0.65, capOwned = 0.9, ownerFaiths = ["catholic", "protestant"], regions = ["...", "..."],
    //   adoptAt = 0.5, adoptFaiths = ["catholic"], startTitle = "The Reformation", startText = "...", adoptText = "..." },
]
local MISSIONS = [
    { id = "baltic", ownerFaiths = ["catholic", "orthodox"], regions = ["Riga_Province", "Thorn_Province", "Stettin_Province"],
      afterYears = 5, perYear = 0.06, cap = 0.7, mixedAt = 0.3 },
]
// ==================================================================== END MODDER DATA

local function log(m) { try { println("[WAVES] " + m) } catch (e) {} }
local function I() { return ::dlvaInc }
local function st() { return I().store("faithwaves", { started = {}, lastQ = -1, held = {}, mixed = {}, told = {} }) }
local function town(rn) { return I().settlementOf(I().region(rn)) }
local function ownerOf(s) { try { return s.owner } catch (e) { return null } }
local function faithName(f) { try { return ::game.religionName(f.religionId).tolower() } catch (e) { return "" } }
local function relId(name) { try { local v = ::game.religionId(name); return v == null ? -1 : v } catch (e) { return -1 } }
local function share(s, id) { try { local v = s.religion(id); return v == null ? null : v.tofloat() } catch (e) { return null } }
local function setShare(s, id, v) { try { return s.setReligion(id, v > 1.0 ? 1.0 : v) } catch (e) { log("setReligion failed: " + e) } return false }
local function counterOn(name) { try { local v = ::game.eventCounter(name); return v != null && v > 0 } catch (e) { return false } }
local function fill(t, f) { local i = t.indexof("{faction}"); return i == null ? t : t.slice(0, i) + I().fname(f) + t.slice(i + 9) }
local function adopt(f, faith) {
    local ok = false
    try { ok = ::game.runScriptCommand("set_religion", f.name + " " + faith) } catch (e) {}
    if (!ok) { try { f.religionId = ::game.religionId(faith); ok = true } catch (e) { log("adopt failed: " + e) } }
    return ok
}
local function tellAll(title, text) {
    local p = I().player()
    I().news(title, text, p == null ? [] : [p.id])
}

local function wave(w, q, years) {
    local S = st(), y = q / 4
    if (!(w.id in S.started)) {
        if (y < w.year || (("counter" in w) && !counterOn(w.counter))) return
        S.started[w.id] <- q
        tellAll(w.startTitle, w.startText)
        log(w.id + " started")
    }
    if (q - S.started[w.id] > w.years * 4) return
    local id = relId(w.faith)
    if (id < 0) { log(w.id + ": no faith " + w.faith); return }
    local byFaction = {}
    foreach (rn in w.regions) {
        local s = town(rn), o = ownerOf(s)
        if (s == null || o == null) continue
        local fa = faithName(o), v = share(s, id)
        if (v == null) continue
        if (w.ownerFaiths.indexof(fa) != null) {
            local cap = fa == w.faith ? w.capOwned : w.cap
            if (v < cap) { local nv = v + w.perYear * years; if (nv > cap) nv = cap; if (setShare(s, id, nv)) v = nv }
        }
        if (!(o.name in byFaction)) byFaction[o.name] <- [0.0, 0, o]
        byFaction[o.name][0] += v; byFaction[o.name][1] += 1
    }
    if (w.adoptAt <= 0) return
    foreach (fn, v in byFaction) {
        local f = v[2]
        if (w.adoptFaiths.indexof(faithName(f)) == null || v[0] / v[1] < w.adoptAt) continue
        if (I().isPlayer(f)) {
            local k = w.id + ":" + fn
            if (!(k in S.told)) {
                S.told[k] <- 1
                I().news(w.startTitle, "Most of your people now follow the " + w.faith + " faith. To adopt it, type sq ::dlva_waves_adopt(\"" + w.id + "\") in the console.", [f.id])
            }
        } else if (adopt(f, w.faith)) tellAll(w.startTitle, fill(w.adoptText, f))
    }
}
local function mission(m, q, years) {
    local S = st()
    foreach (rn in m.regions) {
        local s = town(rn), o = ownerOf(s)
        if (s == null || o == null) continue
        local key = m.id + ":" + rn
        if (!(key in S.held) || S.held[key][0] != o.name) { S.held[key] <- [o.name, q]; continue }
        if (q - S.held[key][1] < m.afterYears * 4 || m.ownerFaiths.indexof(faithName(o)) == null) continue
        local id = -1
        try { id = o.religionId } catch (e) { continue }
        local v = share(s, id)
        if (v == null || v >= m.cap) continue
        local nv = v + m.perYear * years
        if (nv > m.cap) nv = m.cap
        if (setShare(s, id, nv) && nv >= m.mixedAt && !(key in S.mixed)) {
            S.mixed[key] <- [o.name, faithName(o), q / 4]
            log(rn + " mixed: " + faithName(o) + " under " + o.name)
        }
    }
}
local function step(q) {
    local S = st()
    local years = S.lastQ < 0 ? 0.25 : (q - S.lastQ) / 4.0
    if (years <= 0) return
    if (years > 1.0) years = 1.0
    S.lastQ = q
    foreach (w in WAVES) { try { wave(w, q, years) } catch (e) { log(w.id + ": " + e) } }
    foreach (m in MISSIONS) { try { mission(m, q, years) } catch (e) { log(m.id + ": " + e) } }
}
local BOOT = { done = false }
local function boot() {
    if (BOOT.done || !("dlvaInc" in getroottable())) return
    BOOT.done = true
    I().onQuarter(step)
    log("registered, " + WAVES.len() + " waves, " + MISSIONS.len() + " missions")
}
boot()
::events.on("campaignTick", function(...) { if (!BOOT.done) try { boot() } catch (e) { log("boot failed: " + e) } })

// Console: sq ::dlva_waves_probe()     sq ::dlva_waves_adopt("cathars")   (the player's realm adopts that faith)
::dlva_waves_probe <- function() {
    local S = st(), bad = 0
    foreach (w in WAVES) {
        if (relId(w.faith) < 0) { bad++; log("NOT FOUND faith " + w.faith) }
        foreach (rn in w.regions) if (town(rn) == null) { bad++; log("NOT FOUND region " + rn) }
        log(w.id + ": " + (w.id in S.started ? "started " + I().label(S.started[w.id]) : "not started"))
    }
    foreach (m in MISSIONS) foreach (rn in m.regions) if (town(rn) == null) { bad++; log("NOT FOUND region " + rn) }
    foreach (k, v in S.mixed) log("mixed " + k + ": " + v[1] + " under " + v[0] + " since " + v[2])
    return bad + " bad names, see system.log.txt"
}
::dlva_waves_adopt <- function(id) {
    local p = I().player()
    if (p == null) return "no player faction"
    foreach (w in WAVES) if (w.id == id) return adopt(p, w.faith) ? "adopted " + w.faith : "failed, see the log"
    return "no such wave"
}
log("loaded")
