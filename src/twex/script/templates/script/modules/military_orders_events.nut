// ============================================================================
// military_orders_events.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Dated, conditional events for military orders (or any institution): a founding, a merger, a dissolution,
// a lost homeland, an order faction that emerges with a town granted by a friendly ruler. Each event fires
// once, when its year has come AND its conditions hold, and sets event counters that your
// export_descr_buildings / EDCT / campaign script read (chapter houses, recruit pools, traits).
//
// HOW TO USE IT
//   All the data is in the EVENTS table. The engine code below names no faction, region or order.
//   An event:
//     id        unique key (also the save receipt)
//     year      first calendar year it may fire;  until = last year it is tried (optional)
//     after     [ids] events that must have fired first (optional)
//     when      [conditions], all must hold (optional). One key each:
//                 { heldBy = { regions = [...], faiths = [...] } }   one of the regions is held by a faction of
//                                                                    those faiths (or factions = [...],
//                                                                    cultures = [...]; all = true for every region)
//                 { notHeldBy = { regions = [...], faiths = [...] } } none of them is
//                 { alive = "faction" }  { dead = "faction" }
//                 { faith = { faction = "france", faiths = ["catholic"] } }
//                 { counter = ["name", 1] }                           event counter at least this value
//     counters  [["name", value], ...] set when it fires
//     money     { faction = "france", amount = 8000 }               (optional)
//     grant     a town for an order faction (optional, see GRANT below)
//     title, text, pic   the notice every player sees. {town} in the text is the first town that matched a
//                        heldBy condition.
//   The examples use the stock Medieval II 1080 map and faiths (catholic, orthodox, islam, pagan, heretic).
//   They only set counters; add the counters to your EDB to make them do something.
//
//   GRANT (an order faction takes a town)
//   grant = { faction = "your_order_faction", hosts = ["Region_A", "Region_B"], hostFaiths = ["catholic"],
//             garrison = [["EDU unit name", count], ...], leader = ["First", "Last", age, "EDU unit"],
//             warWithOwnerOf = "Region_C", unlessFaiths = ["catholic"], allyWithGiver = true }
//   The first host region held by an AI faction of hostFaiths is handed to the order faction (a player's
//   town is never taken; the event waits for an AI host until `until`). The faction should be a dormant slot
//   (dead_until_resurrected) in descr_strat. It gets the garrison and a leader, goes to war with the owner of
//   warWithOwnerOf unless that owner is of unlessFaiths, and allies with the giver.
//
// NEEDS
//   ::dlvaInc (01_event_engine.nut); receipts "order:<id>"
// ============================================================================

// ======================================================================== MODDER DATA
local CONFIG = {
    TITLE = "The Military Orders",   // notice title when an event has none
    PIC = "POINTS",                  // notice picture when an event has none
    SHOW_TO_PLAYER = true,           // false: events go to the chronicle only
}

// Stock 1080 examples. Counter names are examples: use the ones your EDB tests.
local EVENTS = [
    { id = "hospitallers", year = 1113,
      when = [ { heldBy = { regions = ["Jerusalem_Province"], faiths = ["catholic"] } } ],
      counters = [["order_hospitallers_founded", 1]],
      text = "The brothers of the Hospital of Saint John at {town} take up arms to guard the pilgrims." },
    { id = "templars", year = 1119,
      when = [ { heldBy = { regions = ["Jerusalem_Province"], faiths = ["catholic"] } } ],
      counters = [["order_templars_founded", 1]],
      text = "Knights quartered on the Temple Mount at {town} swear to defend the roads: the Knights Templar." },
    { id = "teutonic", year = 1190,
      when = [ { heldBy = { regions = ["Acre_Province"], faiths = ["catholic"] } } ],
      counters = [["order_teutonic_founded", 1]],
      text = "German crusaders found a hospital at {town}. It will become the Teutonic Order." },
    { id = "sword_brethren", year = 1202,
      when = [ { heldBy = { regions = ["Riga_Province"], faiths = ["catholic"] } } ],
      counters = [["order_sword_brethren_founded", 1]],
      text = "The bishop at {town} founds the Brothers of the Sword to hold the Daugava." },
    { id = "levant_lost", year = 1250, after = ["hospitallers"],
      when = [ { notHeldBy = { regions = ["Jerusalem_Province", "Acre_Province", "Antioch_Province"], faiths = ["catholic"] } } ],
      counters = [["orders_levant_lost", 1]],
      text = "The last crusader cities have fallen. The orders take their houses west." },
    { id = "templars_dissolved", year = 1307, after = ["templars"],
      when = [ { alive = "france" }, { faith = { faction = "france", faiths = ["catholic"] } } ],
      counters = [["order_templars_dissolved", 1], ["order_templars_founded", 0]],
      money = { faction = "france", amount = 8000 },
      text = "The King of France has the Templars arrested, and the Pope dissolves the order." },
    // An order faction that takes a town (needs a dormant faction slot of your own):
    // { id = "order_emerges", year = 1226, until = 1260, after = ["teutonic"],
    //   when = [ { notHeldBy = { regions = ["Riga_Province"], faiths = ["catholic"] } } ],
    //   grant = { faction = "your_order_faction", hosts = ["Thorn_Province", "Stettin_Province"], hostFaiths = ["catholic"],
    //             garrison = [["Your Order Knights", 2], ["Your Order Sergeants", 3]], leader = ["Hermann", "Balk", 40, "Your Order Knights"],
    //             warWithOwnerOf = "Riga_Province", unlessFaiths = ["catholic"], allyWithGiver = true },
    //   counters = [["order_faction_emerged", 1]],
    //   text = "A Christian lord grants {town} to the order, which turns on its pagan neighbours." },
]
// ==================================================================== END MODDER DATA

local P = "[ORDERS] "
local function log(m) { try { println(P + m) } catch (e) {} }
local function S(v) { try { return v == null ? "" : v.tostring() } catch (e) { return "" } }
local function I() { return ::dlvaInc }

// ---------------------------------------------------------------- game access
local function fname(f) { try { return f.name } catch (e) { return null } }
local function factionByName(name) {
    foreach (f in I().factions()) if (fname(f) == name) return f
    return null
}
local function faithOf(f) {
    if (f == null) return null
    try { local n = ::game.religionName(f.religionId); if (n != null && n != "") return n.tostring().tolower() } catch (e) {}
    return null
}
local function cultureOf(f) {
    if (f == null) return null
    try { return ::game.cultureName(f.cultureId).tolower() } catch (e) {}
    try { return ::game.cultureName(f.record.cultureId).tolower() } catch (e) {}
    return null
}
local function has(arr, v) { if (arr == null || v == null) return false; foreach (x in arr) if (x == v) return true; return false }
local function regionSettlement(name) { return I().settlementOf(I().region(name)) }
local function regionOwner(name) {
    local st = regionSettlement(name)
    if (st != null) try { return st.owner } catch (e) {}
    try { return I().region(name).faction } catch (e) {}
    return null
}
local function townLabel(name) {
    local st = regionSettlement(name)
    if (st != null) {
        try { local t = ::game.stratText(st.name); if (t != null && t != "") return t } catch (e) {}
        return I().townName(st)
    }
    return name
}
local function isPlayer(f) { try { return f.isPlayerControlled == 1 || f.isPlayerControlled == true } catch (e) { return false } }
local function atWar(a, b) {
    try { local d = ::Campaign.current().diplomacyWith(a.id, b.id); if (d != null) return d.state == 600 } catch (e) {}
    return false
}
// faction filter: { faiths = [...] } or { factions = [...] } or { cultures = [...] }; several keys must all match
local function matches(f, by) {
    if (f == null || fname(f) == "slave") return false
    if ("faiths" in by && !has(by.faiths, faithOf(f))) return false
    if ("factions" in by && !has(by.factions, fname(f))) return false
    if ("cultures" in by && !has(by.cultures, cultureOf(f))) return false
    return true
}
// runConsoleCommand returns the console's text, not a boolean: log it and let confirm() read the game state.
local function console(verb, rest, confirm = null) {
    local ran = false
    try {
        local said = ::game.runConsoleCommand(verb, rest); ran = true
        if (said != null && said != "") log(verb + " " + rest + ": " + said)
    } catch (e) {}
    if (ran && (confirm == null || confirm())) return true
    try { ran = ::game.runScriptCommand("console_command", verb + " " + rest) == true } catch (e) { ran = false }
    if (ran && (confirm == null || confirm())) return true
    log(verb + " " + rest + " did not take effect")
    return false
}
local function setCounter(name, v) {
    try { ::game.setEventCounter(name, v); return } catch (e) {}
    try { if (::game.runScriptCommand("set_event_counter", name + " " + v) != false) return } catch (e) {}
    log("could not set " + name)
}
local function counter(n) { try { local v = ::game.eventCounter(n); return v == null ? 0 : v } catch (e) { return 0 } }

// ---------------------------------------------------------------- conditions
// returns null when a condition fails, else the town (region name) it matched, or "" for none
local function check(c) {
    if ("heldBy" in c) {
        local hb = c.heldBy, hit = null, all = ("all" in hb) && hb.all
        foreach (r in hb.regions) {
            local ok = matches(regionOwner(r), hb)
            if (ok && hit == null) hit = r
            if (!ok && all) return null
        }
        return hit
    }
    if ("notHeldBy" in c) {
        foreach (r in c.notHeldBy.regions) if (matches(regionOwner(r), c.notHeldBy)) return null
        return ""
    }
    if ("alive" in c) return I().alive(factionByName(c.alive)) ? "" : null
    if ("dead" in c) return I().alive(factionByName(c.dead)) ? null : ""
    if ("faith" in c) return has(c.faith.faiths, faithOf(factionByName(c.faith.faction))) ? "" : null
    if ("counter" in c) return counter(c.counter[0]) >= c.counter[1] ? "" : null
    log("unknown condition")
    return null
}

// ---------------------------------------------------------------- grant
local function grant(g, force) {
    local t = factionByName(g.faction)
    if (t == null) { log("no faction " + g.faction); return null }
    if (I().alive(t) && !force) return null
    local host = null
    foreach (r in g.hosts) {
        local o = regionOwner(r)
        if (o != null && !isPlayer(o) && fname(o) != g.faction && matches(o, { faiths = g.hostFaiths })) { host = r; break }
    }
    if (host == null) { log(g.faction + ": no AI host yet"); return null }
    local st = regionSettlement(host), giver = regionOwner(host)
    local sname = null
    try { sname = st.name } catch (e) {}
    local moved = false
    try { moved = st.changeOwner(t, true) != false } catch (e) { log("changeOwner failed: " + e) }
    if (!moved && sname != null) moved = console("give_settlement", g.faction + " " + sname, @() fname(regionOwner(host)) == g.faction)
    if (!moved) return null
    if (sname != null && "garrison" in g) foreach (u in g.garrison) console("create_unit", sname + " \"" + u[0] + "\" " + u[1])
    // a dormant faction wakes with no characters: give it a leader beside the town
    if ("leader" in g) {
        local L = g.leader, sx = null, sy = null, unit = -1, ctype = null
        try { sx = st.tileX; sy = st.tileY } catch (e) {}
        try { unit = ::units.indexOf(L[3]) } catch (e) {}
        try { ctype = ::Enum.CharacterType.namedCharacter } catch (e) {}
        local led = false
        if (sx != null && ctype != null) {
            foreach (d in [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [-1, -1], [1, -1], [-1, 1]]) {
                try { if (t.spawnArmy(L[0], L[1], ctype, g.faction + "_leader", "", sx + d[0], sy + d[1], L[2], true, 0, unit, 1, 0, 0, -1) != null) { led = true; break } } catch (e) { log("spawnArmy failed: " + e) }
            }
        }
        log(g.faction + ": leader " + (led ? "spawned" : "NOT spawned"))
    }
    if ("warWithOwnerOf" in g) {
        local foe = regionOwner(g.warWithOwnerOf)
        local spare = ("unlessFaiths" in g) && has(g.unlessFaiths, faithOf(foe))
        if (foe != null && !spare && fname(foe) != g.faction) console("diplomatic_stance", g.faction + " " + fname(foe) + " war", @() atWar(t, foe))
    }
    if (giver != null && ("allyWithGiver" in g) && g.allyWithGiver) console("diplomatic_stance", g.faction + " " + fname(giver) + " alliance")
    log(g.faction + " granted " + host + " by " + S(fname(giver)))
    return host
}

// ---------------------------------------------------------------- events
local function fire(ev, town) {
    if (!I().once("order:" + ev.id)) return
    if ("counters" in ev) foreach (c in ev.counters) setCounter(c[0], c[1])
    if ("money" in ev) {
        local f = factionByName(ev.money.faction)
        if (f != null) try { f.money = f.money + ev.money.amount } catch (e) { log("money failed: " + e) }
    }
    local text = ("text" in ev) ? ev.text : ev.id
    if (town != null && town != "") {
        local lbl = townLabel(town), at = text.indexof("{town}")
        while (at != null) { text = text.slice(0, at) + lbl + text.slice(at + 6); at = text.indexof("{town}") }
    }
    local rid = -1
    try { if (town != null && town != "") rid = I().region(town).id } catch (e) {}
    I().chronicle(text, rid)
    local p = I().player()
    if (CONFIG.SHOW_TO_PLAYER && p != null) {
        local x = -1, y = -1
        try { local r = I().region(town); x = r.settlementX; y = r.settlementY } catch (e) {}
        I().show(("pic" in ev) ? ev.pic : CONFIG.PIC, ("title" in ev) ? ev.title : CONFIG.TITLE, text, false, x, y, [p.id])
    }
    log("fired " + ev.id)
}
local function ready(ev, year) {
    if (I().done("order:" + ev.id) || year < ev.year) return false
    if ("until" in ev && year > ev.until) return false
    if ("after" in ev) foreach (a in ev.after) if (!I().done("order:" + a)) return false
    return true
}
local function step(q) {
    local year = q / 4
    foreach (ev in EVENTS) {
        if (!ready(ev, year)) continue
        try {
            local town = "", ok = true
            if ("when" in ev) foreach (c in ev.when) {
                local hit = check(c)
                if (hit == null) { ok = false; break }
                if (hit != "" && town == "") town = hit
            }
            if (!ok) continue
            if ("grant" in ev) {
                local host = grant(ev.grant, false)
                if (host == null) continue
                town = host
            }
            fire(ev, town)
        } catch (e) { log(ev.id + " failed: " + e) }
    }
}

local BOOT = { done = false }
local function boot() {
    if (BOOT.done || !("dlvaInc" in getroottable())) return
    BOOT.done = true
    I().onQuarter(step)
    local ids = {}
    foreach (ev in EVENTS) { if (ev.id in ids) log("DUPLICATE event id " + ev.id); ids[ev.id] <- true }
    log("registered, " + EVENTS.len() + " events")
}
boot()
::events.on("campaignTick", function(...) { if (!BOOT.done) try { boot() } catch (e) { log("boot failed: " + e) } })

// Console: sq ::dlva_orders_probe()            what has fired, and every region the events name
//          sq ::dlva_orders_test_grant("id")   run one event's grant now (throwaway save!)
::dlva_orders_probe <- function() {
    foreach (ev in EVENTS) {
        log((I().done("order:" + ev.id) ? "FIRED   " : "waiting ") + ev.id + " (" + ev.year + ")")
        if ("when" in ev) foreach (c in ev.when) foreach (k in ["heldBy", "notHeldBy"]) if (k in c) foreach (r in c[k].regions) {
            local o = regionOwner(r)
            log("    " + r + " -> " + (I().region(r) == null ? "REGION NOT FOUND" : townLabel(r) + " " + S(fname(o)) + " (" + S(faithOf(o)) + ")"))
        }
    }
    return "see system.log.txt"
}
::dlva_orders_test_grant <- function(id) {
    foreach (ev in EVENTS) if (ev.id == id && "grant" in ev) {
        local host = grant(ev.grant, true)
        return host == null ? "no grant, see system.log.txt" : "granted " + host
    }
    return "no event " + id + " with a grant"
}
log("loaded")
