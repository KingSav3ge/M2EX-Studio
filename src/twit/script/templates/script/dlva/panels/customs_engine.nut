// ============================================================================
// dlva/panels/customs_engine.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// A small rules engine for "customs": yearly practices, decisions and traditions that belong to a group of
// factions (a faith, a culture). Other modules hand it a BOOK of data and the engine runs it for every
// faction each turn: seasonal blessings and dues, rulers' deeds bought for florins, endowed towns, loans,
// omens, tribute demands, persecutions, kin who join a war, and a panel page with the player's buttons.
// faith_yearly_practices.nut and culture_mechanics.nut are books for it; write your own the same way.
//
// THE BOOK
// ::dlvaCustoms.register({
//     id = "faithways",                    // save namespace, panel id, card ids
//     groupBy = "faith",                   // "faith" (descr_religions name) or "culture" (descr_cultures name)
//     names = { catholic = "Catholic" },   // display name of each group
//     page = { name = "Faith", title = "Ways of the Faith", subtitle = "...", order = 7, icon = "tab_realm" },
//     customs = { catholic = [ CUSTOM, ... ], orthodox = [ ... ] },
// })
//
// A CUSTOM (every key but id, name, text and when is optional)
// id, name, text      key, title and the text shown on the panel
// when                "season"   every year, on the turn that spans `season` (0 winter, 1 spring, 2 summer, 3 autumn)
//                     "years"    on `season` of the listed `years`, or every `everyYears` from `fromYear`
//                     "newRuler" the turn a new ruler is seen (not at the campaign start)
//                     "chance"   each turn with `chance` percent
//                     "always"   every turn
//                     "button"   the player presses a button on the panel; the AI uses it by `ai`
//                     "ask"      a yes/no card (season and chance as above); AI factions answer by `ai.yes`
//                                (askWhen = "newRuler" asks on the turn a new ruler is seen instead)
// season, chance, years, everyYears, fromYear   as above
// cooldown            years before the same faction can have it again
// needs               conditions on the faction (all must hold):
//                       war = true/false, faiths = [...], cultures = [...], factions = [...], notFactions = [...],
//                       minTowns = n, port = true, leaderLacks = "Trait", noWard = "key", ward = "key",
//                       tallyOver = { key = "k", perTowns = 0.5, plus = 1 }
// cost / costPerTown / costMax   florins paid first; a custom it cannot pay for is skipped (or the button is grey)
// pick                another faction it acts on: { war = true/false, faiths, cultures, notFaiths, notCultures,
//                       weaker = true, stronger = true, range = tiles, notSameGroup = true }
//                     buttons list every candidate; automatic customs take one (rotating by year)
// askOther = true     with "ask": the question goes to the picked faction instead (a tribute demand)
// town                one town of the faction it is about: { minPop = n, maxLevel = n, notCapital = true,
//                       unmarked = "key", order = "worst"|"largest"|"smallest"|"random" }; skipped if none fits
// partners            for money per = "partner": { faiths, cultures, notFaiths, notCultures, peace = true, range, max }
// effects             [ EFFECT, ... ]   (the yes answer for "ask")
// roll                [ { weight = n, effects = [...], news = "..." }, ... ]  one outcome at random, after effects
// decline             { effects = [...], news = "..." }   the no answer for "ask", and what an unpaid custom does
//                       when `declineWhenPoor` = true
// news                text for the faction's chronicle; {faction} {other} {town} {ruler} {gold} {n} {year}
// newsAll = true      every player hears it (a pilgrimage), not only the factions involved
// button, tip         the panel button for "button" customs
// askTitle, askText   the card for "ask" (askText defaults to text)
// ai                  { chance = pct, rich = 3 }  an AI uses a button custom with chance pct when it has rich x cost
//                     { yes = "rich"|"always"|"never"|pct, richOver = florins }  how an AI answers an "ask"
//
// EFFECTS  (each is a table whose fx key names it; on = "other" applies it to the picked faction instead)
// { fx = "money", n = 100, per = "town"|"port"|"governor"|"partner"|"subject"|"marked:key"|"large:8000", max = n }
// { fx = "pay", n = 400, from = "other", to = "self" }          florins from one to the other
// { fx = "unrest", n = 2, at = AT, count = n }                  n < 0 calms
// { fx = "calm", at = AT }                                      unrest to 0
// { fx = "grow", pct = 3, at = AT, maxPop = n }
// { fx = "trait", trait = "T", level = 1, who = "leader"|"heir"|"generals"|"young"|"courtier"|"governors"|"all",
//   count = n, lapse = true }                                   lapse: removed again next spring
// { fx = "reignTrait", trait = "T", steps = [2, 5, 10] }        level by towns gained this reign
// { fx = "favour", n = 2 }                                      faith leader favour (faith_leaders_and_holy_wars)
// { fx = "unit", unit = "EDU name" or { faction = "unit" }, at = "capital"|"random"|"town" }
// { fx = "mark", key = "k", years = 20 }                        marks the custom's `town` (an endowment, a charter)
// { fx = "ward", key = "k", years = 2 }                         a faction-wide flag other customs test (needs.ward)
// { fx = "loan", amount = 10000, repay = 12500, years = 5 }
// { fx = "tally", key = "k", add = 1 }  /  { fx = "tally", key = "k", keepPct = 50 }
// { fx = "stance", stance = "war"|"neutral"|"alliance" }        between the faction and the picked one
// { fx = "kinJoinWar", chance = 25, range = 150 }               kin of the same group join its wars on outsiders
// AT: "all", "capital", "worst" (most unrest), "random", "small" (maxLevel), "large" (minPop), "ports", "town",
//     "subjects" (all but the capital), "marked:key", "unmarked:key"
//
// NEEDS
//   ::dlvaGame (dlva/game_core.nut)
//   ::dlvaInc, ::dlvaUI (optional), ::persistent.dlvaFaiths (optional, favour);
//   exposes ::dlvaCustoms; state in ::persistent.dlvaInc.ns.customs_<book id>
// ============================================================================

local P = "[CUSTOMS] "
local function log(m) { try { println(P + m) } catch (e) {} }
local function S(v) { try { return v == null ? "" : v.tostring() } catch (e) { return "" } }
local function I() { return ::dlvaInc }

local RNG = { f = null, s = 7919 }
try { RNG.f = require("math").rand } catch (e) {}
local function rnd() {
    if (RNG.f != null) { try { return RNG.f() } catch (e) { RNG.f = null } }
    RNG.s = (RNG.s * 1103515245 + 12345) & 0x7fffffff
    return RNG.s >> 8
}
local function chance(pct) { return rnd() % 100 < pct }
local function has(arr, v) { if (arr == null || v == null) return false; foreach (x in arr) if (x == v) return true; return false }
local function opt(t, k, d) { return (t != null && k in t) ? t[k] : d }

// ---------------------------------------------------------------- game access
local function fname(f) { try { return f.name } catch (e) { return null } }
local function shown(f) { try { local d = f.displayName; if (d != null && d != "") return d } catch (e) {} return S(fname(f)) }
local function isPlayer(f) { try { return f.isPlayerControlled == 1 || f.isPlayerControlled == true } catch (e) { return false } }
local function faithOf(f) {
    { local n = ::dlvaGame.creedOf(f); if (n != null) return n }   // the faith on Medieval II; the belief, else the culture, on Rome
    return null
}
local function cultureOf(f) {
    try { return ::game.cultureName(f.cultureId).tolower() } catch (e) {}
    try { return ::game.cultureName(f.record.cultureId).tolower() } catch (e) {}
    return null
}
local function factionByName(n) { foreach (f in I().factions()) if (fname(f) == n) return f; return null }
local function living() {
    local out = []
    foreach (f in I().factions()) if (I().alive(f) && fname(f) != "slave") out.append(f)
    return out
}
local function towns(f) {
    local out = []
    try { for (local i = 0; i < f.settlementCount; i++) { local s = f.settlement(i); if (s != null) out.append(s) } } catch (e) {}
    return out
}
local function capital(f) { try { local c = f.capital; if (c != null) return c } catch (e) {} local a = towns(f); return a.len() > 0 ? a[0] : null }
local function xyOf(s) { try { return [s.tileX, s.tileY] } catch (e) { return null } }
local function dist2(a, b) { if (a == null || b == null) return 999999999; local dx = a[0] - b[0], dy = a[1] - b[1]; return dx * dx + dy * dy }
local function within(a, b, range) { return dist2(xyOf(capital(a)), xyOf(capital(b))) <= range * range }
local function label(s) {
    try { local t = ::game.stratText(s.name); if (t != null && t != "") return t } catch (e) {}
    return I().townName(s)
}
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
local function money(f) { try { return f.money } catch (e) { return 0 } }
local function addMoney(f, n) { if (f != null && n != 0) try { f.money = f.money + n } catch (e) { log("money failed: " + e) } }
local function atWar(a, b) {
    try { local d = ::Campaign.current().diplomacyWith(a.id, b.id); if (d != null) return d.state == 600 } catch (e) {}
    return false
}
local function atWarAny(f) { foreach (o in living()) if (fname(o) != fname(f) && atWar(f, o)) return true; return false }
local function turmoilOf(s) { try { return ::dlvaGame.unrestOf(s) } catch (e) { return 0 } }
local function addTurmoil(s, n) { try { ::dlvaGame.addUnrest(s, n) } catch (e) {} }
local function popOf(s) { try { return s.population } catch (e) { return 0 } }
local function levelOf(s) { try { return s.level } catch (e) { return 9 } }
local function hasPort(s) { try { if (s.hasPort) return true } catch (e) {} try { return s.port != null } catch (e) { return false } }
local function grow(s, pct, maxPop) { try { local p = s.population; if (maxPop != null && p > maxPop) return; s.population = p + p * pct / 100 } catch (e) {} }
local function records(f) {
    local out = []
    try { for (local i = 0; i < f.characterRecordCount; i++) { local r = f.characterRecord(i); if (r == null) continue; try { if (!r.isAlive) continue } catch (e) {} out.append(r) } } catch (e) {}
    return out
}
local function traitLevel(r, t) { try { local v = r.traitLevel(t); return v == null ? 0 : v } catch (e) { return 0 } }
local function setTrait(r, t, level) {
    if (r == null || traitLevel(r, t) == level) return
    try { if (level <= 0) r.removeTrait(t); else r.addTrait(t, level) } catch (e) { log("trait " + t + " failed: " + e) }
}
local function leaderRec(f) { try { return f.leader } catch (e) { return null } }
local function recName(r) { try { return r.fullName } catch (e) {} try { return r.displayName } catch (e) {} return "the ruler" }
local function shownRec(r) {
    try {
        local a = r.displayFirstName, b = r.displayLastName
        if (a != null && a != "") return a + (b == null || b == "" ? "" : " " + b)
    } catch (e) {}
    return recName(r).replace("_", " ")
}
local function kin(r) { try { return r.isFamilyMember } catch (e) { return false } }
local function generals(f) {
    local out = []
    foreach (r in records(f)) { local a = null; try { a = r.character.army } catch (e) {} if (a != null) out.append(r) }
    return out
}
local function createUnit(s, unit) {
    try {
        local a = s.army, before = a == null ? 0 : a.unitCount
        if (a != null && a.createUnit(unit, 0, 0, 0, -1) != null && a.unitCount > before) return true
    } catch (e) { log("create_unit: " + e) }
    log("create_unit " + unit + " at " + S(s.name) + " failed")
    return false
}
local function shuffleTake(list, count) {
    local a = clone list, out = []
    while (out.len() < count && a.len() > 0) out.append(a.remove(rnd() % a.len()))
    return out
}
local function fill(text, ctx) {
    local reps = [["{faction}", shown(ctx.f)], ["{other}", ctx.o == null ? "" : shown(ctx.o)],
        ["{town}", ctx.town == null ? "" : label(ctx.town)], ["{ruler}", shownRec(leaderRec(ctx.f))],
        ["{gold}", S(ctx.gold)], ["{n}", S(ctx.n)], ["{year}", S(ctx.year)]]
    foreach (rp in reps) {
        local at = text.indexof(rp[0])
        while (at != null) { text = text.slice(0, at) + rp[1] + text.slice(at + rp[0].len()); at = text.indexof(rp[0], at + rp[1].len()) }
    }
    return text
}

// ---------------------------------------------------------------- the engine
::dlvaCustoms <- { books = {}, order = [] }

local function st(book) {
    return I().store("customs_" + book.id, { cool = {}, marks = {}, wards = {}, loans = {}, tally = {}, rulers = {}, reign = {}, lapse = {}, confed = {}, news = [] })
}
local function groupOf(book, f) { return book.groupBy == "culture" ? cultureOf(f) : faithOf(f) }
local function key2(f, k) { return S(fname(f)) + ":" + k }
local function wardOn(book, f, k) { local s = st(book), kk = key2(f, k); return (kk in s.wards) && s.wards[kk] > I().quarter() }
local function marked(book, f, town, k) {
    local s = st(book), kk = key2(f, town.name + ":" + k)
    return (kk in s.marks) && (s.marks[kk] < 0 || s.marks[kk] > I().quarter())
}
local function tallyOf(book, f, k) { local s = st(book), kk = key2(f, k); return (kk in s.tally) ? s.tally[kk] : 0 }
local function feed(book, f, text) {
    local p = I().player()
    if (p == null || f == null || fname(p) != fname(f)) return
    local s = st(book)
    s.news.insert(0, I().label(I().quarter()) + ": " + text)
    while (s.news.len() > 40) s.news.pop()
}
local function tell(book, c, ctx, text) {
    if (text == null || text == "") return
    text = fill(text, ctx)
    feed(book, ctx.f, text)
    if (ctx.o != null) feed(book, ctx.o, text)
    local ids = []
    try { ids.append(ctx.f.id) } catch (e) {}
    try { if (ctx.o != null) ids.append(ctx.o.id) } catch (e) {}
    if (opt(c, "newsAll", false)) { local pp = I().player(); if (pp != null) ids.append(pp.id) }
    // only news that reaches the player goes to the shared chronicle; AI customs are logged
    local p = I().player(), reach = false
    if (p != null) foreach (id in ids) if (id == p.id) reach = true
    if (!reach) { log(text); return }
    local rid = -1
    try { if (ctx.town != null) rid = ctx.town.regionId } catch (e) {}
    I().news(opt(c, "name", "Customs"), text, ids, rid)
}
// ---- picking
local function okFaction(o, spec, self, book) {
    if (o == null || fname(o) == fname(self)) return false
    if ("war" in spec && atWar(self, o) != spec.war) return false
    if ("faiths" in spec && !has(spec.faiths, faithOf(o))) return false
    if ("cultures" in spec && !has(spec.cultures, cultureOf(o))) return false
    if ("notFaiths" in spec && has(spec.notFaiths, faithOf(o))) return false
    if ("notCultures" in spec && has(spec.notCultures, cultureOf(o))) return false
    if (opt(spec, "notSameGroup", false) && groupOf(book, o) == groupOf(book, self)) return false
    if (opt(spec, "weaker", false) && towns(o).len() >= towns(self).len()) return false
    if (opt(spec, "stronger", false) && towns(o).len() <= towns(self).len()) return false
    if ("range" in spec && !within(self, o, spec.range)) return false
    return true
}
local function candidates(book, c, f) {
    local out = []
    if (!("pick" in c)) return out
    foreach (o in living()) if (okFaction(o, c.pick, f, book)) out.append(o)
    return out
}
local function pickTown(book, c, f) {
    if (!("town" in c)) return null
    local spec = c.town, cap = capital(f), list = []
    foreach (t in towns(f)) {
        if ("minPop" in spec && popOf(t) < spec.minPop) continue
        if ("maxLevel" in spec && levelOf(t) > spec.maxLevel) continue
        if (opt(spec, "notCapital", false) && cap != null && t.name == cap.name) continue
        if ("unmarked" in spec && marked(book, f, t, spec.unmarked)) continue
        list.append(t)
    }
    if (list.len() == 0) return null
    local order = opt(spec, "order", "worst"), best = list[0]
    if (order == "random") return list[rnd() % list.len()]
    foreach (t in list) {
        if (order == "worst" && turmoilOf(t) > turmoilOf(best)) best = t
        else if (order == "largest" && popOf(t) > popOf(best)) best = t
        else if (order == "smallest" && popOf(t) < popOf(best)) best = t
    }
    return best
}
local function targets(book, eff, ctx) {
    local f = opt(eff, "on", "self") == "other" ? ctx.o : ctx.f
    if (f == null) return []
    local at = opt(eff, "at", "all"), all = towns(f), out = []
    if (at == "all") out = all
    else if (at == "capital") { local c = capital(f); if (c != null) out = [c] }
    else if (at == "town") { if (ctx.town != null) out = [ctx.town] }
    else if (at == "worst") {
        local a = clone all
        a.sort(function(x, y) { return turmoilOf(y) <=> turmoilOf(x) })
        out = a.slice(0, a.len() < opt(eff, "count", 1) ? a.len() : opt(eff, "count", 1))
        return out
    }
    else if (at == "random") return shuffleTake(all, opt(eff, "count", 1))
    else if (at == "small") { foreach (t in all) if (levelOf(t) <= opt(eff, "maxLevel", 1)) out.append(t) }
    else if (at == "large") { foreach (t in all) if (popOf(t) >= opt(eff, "minPop", 8000)) out.append(t) }
    else if (at == "ports") { foreach (t in all) if (hasPort(t)) out.append(t) }
    else if (at == "subjects") { local c = capital(f); foreach (t in all) if (c == null || t.name != c.name) out.append(t) }
    else if (at.indexof("marked:") == 0) { local k = at.slice(7); foreach (t in all) if (marked(book, f, t, k)) out.append(t) }
    else if (at.indexof("unmarked:") == 0) { local k = at.slice(9); foreach (t in all) if (!marked(book, f, t, k)) out.append(t) }
    if ("count" in eff && out.len() > eff.count) out = shuffleTake(out, eff.count)
    return out
}
local function countPer(book, c, f, per) {
    if (per == null) return 1
    if (per == "town") return towns(f).len()
    if (per == "port") { local n = 0; foreach (t in towns(f)) if (hasPort(t)) n++; return n }
    if (per == "subject") { local n = towns(f).len() - 1; return n < 0 ? 0 : n }
    if (per == "governor") { local n = 0; foreach (t in towns(f)) { local g = null; try { g = t.governor } catch (e) {} if (g != null) n++ } return n }
    if (per == "partner") {
        local spec = opt(c, "partners", {}), n = 0
        foreach (o in living()) {
            if (fname(o) == fname(f)) continue
            if ("faiths" in spec && !has(spec.faiths, faithOf(o))) continue
            if ("cultures" in spec && !has(spec.cultures, cultureOf(o))) continue
            if ("notFaiths" in spec && has(spec.notFaiths, faithOf(o))) continue
            if ("notCultures" in spec && has(spec.notCultures, cultureOf(o))) continue
            if (opt(spec, "peace", true) && atWar(f, o)) continue
            if ("range" in spec && !within(f, o, spec.range)) continue
            n++
        }
        return ("max" in spec && n > spec.max) ? spec.max : n
    }
    if (per.indexof("marked:") == 0) { local k = per.slice(7), n = 0; foreach (t in towns(f)) if (marked(book, f, t, k)) n++; return n }
    if (per.indexof("large:") == 0) { local m = per.slice(6).tointeger(), n = 0; foreach (t in towns(f)) if (popOf(t) >= m) n++; return n }
    log("unknown per " + per)
    return 0
}
local function whoList(eff, f) {
    local who = opt(eff, "who", "leader"), out = []
    if (who == "leader") { local l = leaderRec(f); if (l != null) out = [l] }
    else if (who == "heir") { local h = null; try { h = f.heir } catch (e) {} if (h != null) out = [h] }
    else if (who == "generals") out = generals(f)
    else if (who == "all") { foreach (r in records(f)) if (kin(r)) out.append(r) }
    else if (who == "young") {
        foreach (r in records(f)) { local a = 99; try { a = r.age } catch (e) {} if (kin(r) && a < 30 && traitLevel(r, eff.trait) == 0) out.append(r) }
        if (out.len() == 0) foreach (r in records(f)) if (kin(r) && traitLevel(r, eff.trait) == 0) out.append(r)
        out = shuffleTake(out, 1)
    }
    else if (who == "courtier") {
        local l = leaderRec(f)
        foreach (r in generals(f)) if (r != l) out.append(r)
        out = shuffleTake(out, 1)
    }
    else if (who == "governors") { foreach (t in towns(f)) { try { local g = t.governor; if (g != null) out.append(g.record) } catch (e) {} } }
    if ("count" in eff && out.len() > eff.count) out = out.slice(0, eff.count)
    return out
}

// ---- one effect
local function apply(book, c, eff, ctx) {
    local s = st(book), d = eff.fx, q = I().quarter()
    local f = opt(eff, "on", "self") == "other" ? ctx.o : ctx.f
    if (f == null && d != "pay") return
    if (d == "money") {
        local g = opt(eff, "n", 0) * countPer(book, c, f, opt(eff, "per", null))
        if ("max" in eff && g > eff.max) g = eff.max
        addMoney(f, g); ctx.gold = g
    } else if (d == "pay") {
        local from = opt(eff, "from", "self") == "other" ? ctx.o : ctx.f, to = opt(eff, "to", "other") == "other" ? ctx.o : ctx.f
        addMoney(from, -eff.n); addMoney(to, eff.n); ctx.gold = eff.n
    } else if (d == "unrest") {
        local list = targets(book, eff, ctx); foreach (t in list) addTurmoil(t, eff.n); ctx.n = list.len()
    } else if (d == "calm") {
        local list = targets(book, eff, ctx); foreach (t in list) try { ::dlvaGame.setUnrest(t, 0) } catch (e) {}; ctx.n = list.len()
    } else if (d == "grow") {
        local list = targets(book, eff, ctx); foreach (t in list) grow(t, eff.pct, opt(eff, "maxPop", null)); ctx.n = list.len()
    } else if (d == "trait") {
        local list = whoList(eff, f), lv = opt(eff, "level", 1)
        foreach (r in list) setTrait(r, eff.trait, lv)
        if (opt(eff, "lapse", false)) s.lapse[eff.trait] <- true
        ctx.n = list.len()
    } else if (d == "reignTrait") {
        local n = fname(f), l = leaderRec(f)
        if (!(n in s.reign)) s.reign[n] <- towns(f).len()
        local gained = towns(f).len() - s.reign[n], lv = 0
        foreach (i, step in eff.steps) if (gained >= step) lv = i + 1
        if (l != null && lv > traitLevel(l, eff.trait)) { setTrait(l, eff.trait, lv); ctx.n = lv } else ctx.n = 0
    } else if (d == "favour") {
        try { local fs = ::persistent.dlvaFaiths.favour, k = fname(f); local v = ((k in fs) ? fs[k] : 5) + eff.n; fs[k] <- v < 0 ? 0 : (v > 10 ? 10 : v) } catch (e) {}
    } else if (d == "unit") {
        local u = eff.unit
        if (typeof u == "table") u = (fname(f) in u) ? u[fname(f)] : null
        if (u == null) return
        local at = opt(eff, "at", "capital"), rl = shuffleTake(towns(f), 1)
        local where = at == "town" ? ctx.town : (at == "random" ? (rl.len() > 0 ? rl[0] : null) : capital(f))
        if (where != null && createUnit(where, u)) ctx.n = 1
    } else if (d == "mark") {
        if (ctx.town == null) return
        s.marks[key2(f, ctx.town.name + ":" + eff.key)] <- ("years" in eff) ? q + eff.years * 4 : -1
    } else if (d == "ward") {
        s.wards[key2(f, eff.key)] <- q + opt(eff, "years", 1) * 4
    } else if (d == "loan") {
        local k = key2(f, c.id)
        if (k in s.loans) return
        addMoney(f, eff.amount); s.loans[k] <- { due = q + eff.years * 4, repay = eff.repay, faction = fname(f) }
        ctx.gold = eff.amount
    } else if (d == "tally") {
        local k = key2(f, eff.key), v = (k in s.tally) ? s.tally[k] : 0
        if ("add" in eff) v += eff.add
        if ("keepPct" in eff) v = v * eff.keepPct / 100
        s.tally[k] <- v
    } else if (d == "stance") {
        local a = ctx.f, b = ctx.o
        if (a == null || b == null) return
        local stance = eff.stance
        console("diplomatic_stance", fname(a) + " " + fname(b) + " " + stance, stance == "war" ? @() atWar(a, b) : null)
    } else if (d == "kinJoinWar") {
        local grp = groupOf(book, f)
        foreach (o in living()) {
            if (fname(o) == fname(f) || !atWar(f, o) || groupOf(book, o) == grp) continue
            foreach (k in living()) {
                if (fname(k) == fname(f) || fname(k) == fname(o) || groupOf(book, k) != grp || isPlayer(k) || atWar(k, o) || atWar(k, f)) continue
                local ck = fname(k) + ">" + fname(o)
                if (ck in s.confed || !within(k, f, opt(eff, "range", 150))) continue
                s.confed[ck] <- q
                if (chance(opt(eff, "chance", 25))) {
                    console("diplomatic_stance", fname(k) + " " + fname(o) + " war", @() atWar(k, o))
                    tell(book, c, { f = k, o = o, town = null, gold = 0, n = 0, year = q / 4 }, "{faction} takes up the war of its kin against {other}.")
                }
            }
        }
    } else log("unknown effect " + S(d) + " in " + c.id)
}

local function costOf(c, f) {
    local cost = opt(c, "cost", 0) + opt(c, "costPerTown", 0) * towns(f).len()
    if ("costMax" in c && cost > c.costMax) cost = c.costMax
    return cost
}
local function needsOk(book, c, f) {
    if (!("needs" in c)) return true
    local n = c.needs
    if ("war" in n && atWarAny(f) != n.war) return false
    if ("faiths" in n && !has(n.faiths, faithOf(f))) return false
    if ("cultures" in n && !has(n.cultures, cultureOf(f))) return false
    if ("factions" in n && !has(n.factions, fname(f))) return false
    if ("notFactions" in n && has(n.notFactions, fname(f))) return false
    if ("minTowns" in n && towns(f).len() < n.minTowns) return false
    if (opt(n, "port", false)) { local any = false; foreach (t in towns(f)) if (hasPort(t)) any = true; if (!any) return false }
    if ("leaderLacks" in n && traitLevel(leaderRec(f), n.leaderLacks) > 0) return false
    if ("noWard" in n && wardOn(book, f, n.noWard)) return false
    if ("ward" in n && !wardOn(book, f, n.ward)) return false
    if ("tallyOver" in n) {
        local t = n.tallyOver
        if (tallyOf(book, f, t.key) <= towns(f).len() * opt(t, "perTowns", 0.5) + opt(t, "plus", 0)) return false
    }
    return true
}
local function coolLeft(book, c, f) { local s = st(book), k = key2(f, c.id); return (k in s.cool) ? s.cool[k] - I().quarter() : 0 }
local function startCool(book, c, f) { if ("cooldown" in c) st(book).cool[key2(f, c.id)] <- I().quarter() + c.cooldown * 4 }

// run a custom's yes branch: pay, effects, a roll, news
local function run(book, c, ctx, paid) {
    if (!paid) {
        local cost = costOf(c, ctx.f)
        if (cost > 0) { if (money(ctx.f) < cost) return false; addMoney(ctx.f, -cost) }
    }
    startCool(book, c, ctx.f)
    if ("effects" in c) foreach (eff in c.effects) try { apply(book, c, eff, ctx) } catch (e) { log(c.id + ": " + e) }
    tell(book, c, ctx, opt(c, "news", null))
    if ("roll" in c) {
        local total = 0
        foreach (o in c.roll) total += opt(o, "weight", 1)
        local r = total > 0 ? rnd() % total : 0
        foreach (o in c.roll) {
            r -= opt(o, "weight", 1)
            if (r >= 0) continue
            if ("effects" in o) foreach (eff in o.effects) try { apply(book, c, eff, ctx) } catch (e) { log(c.id + ": " + e) }
            tell(book, c, ctx, opt(o, "news", null))
            break
        }
    }
    return true
}
local function runDecline(book, c, ctx) {
    startCool(book, c, ctx.f)
    if (!("decline" in c)) return
    if ("effects" in c.decline) foreach (eff in c.decline.effects) try { apply(book, c, eff, ctx) } catch (e) { log(c.id + ": " + e) }
    tell(book, c, ctx, opt(c.decline, "news", null))
}
local function aiYes(c, payer) {
    local rule = opt(opt(c, "ai", {}), "yes", "rich")
    if (rule == "always") return true
    if (rule == "never") return false
    if (typeof rule == "integer") return chance(rule)
    return money(payer) > opt(opt(c, "ai", {}), "richOver", (costOf(c, payer) + 1) * 3)
}

// the card handler for an "ask" custom
local function cardType(book, c) { return "cust:" + book.id + ":" + c.id }
local function ctxFromData(data) {
    local f = I().factionById(data.f), o = data.o >= 0 ? I().factionById(data.o) : null, town = null
    if (f != null && data.town != "") foreach (t in towns(f)) if (t.name == data.town) town = t
    return { f = f, o = o, town = town, gold = 0, n = 0, year = I().quarter() / 4 }
}
local function handler(book, c) {
    return {
        accept = function(data) { local ctx = ctxFromData(data); if (ctx.f != null) { if (!run(book, c, ctx, false) && opt(c, "declineWhenPoor", true)) runDecline(book, c, ctx) } },
        decline = function(data) { local ctx = ctxFromData(data); if (ctx.f != null) runDecline(book, c, ctx) },
        ai = function(data) { local ctx = ctxFromData(data); return aiYes(c, opt(c, "askOther", false) ? ctx.o : ctx.f) }
    }
}
local function ask(book, c, ctx) {
    startCool(book, c, ctx.f)
    local to = opt(c, "askOther", false) ? ctx.o : ctx.f
    if (to == null) return
    local data = { f = ctx.f.id, o = ctx.o == null ? -1 : ctx.o.id, town = ctx.town == null ? "" : ctx.town.name }
    I().ask(cardType(book, c), to.id, opt(c, "askTitle", c.name), fill(opt(c, "askText", c.text), ctx), data)
}

local function dueNow(c, q, newRuler) {
    local w = c.when, year = q / 4
    if (w == "always") return true
    if (w == "newRuler") return newRuler
    if (w == "season") return I().covers(opt(c, "season", 1))
    if (w == "years") {
        if (!I().covers(opt(c, "season", 1))) return false
        if ("years" in c && has(c.years, year)) return true
        if ("everyYears" in c) { local from = opt(c, "fromYear", 0); return year >= from && (year - from) % c.everyYears == 0 }
        return false
    }
    if (w == "ask" && opt(c, "askWhen", "chance") == "newRuler") return newRuler
    if (w == "chance" || w == "ask") {
        if ("season" in c && !I().covers(c.season)) return false
        return chance(opt(c, "chance", 100))
    }
    return false
}
local function tickFaction(book, f, q, newRuler) {
    local grp = groupOf(book, f)
    if (grp == null || !(grp in book.customs)) return
    foreach (c in book.customs[grp]) {
        try {
            if (!needsOk(book, c, f) || coolLeft(book, c, f) > 0) continue
            local ctx = { f = f, o = null, town = null, gold = 0, n = 0, year = q / 4 }
            if ("pick" in c) {
                local cand = candidates(book, c, f)
                if (cand.len() == 0) continue
                ctx.o = cand[(q / 4) % cand.len()]
            }
            if ("town" in c) { ctx.town = pickTown(book, c, f); if (ctx.town == null) continue }
            if (c.when == "button") {
                if (isPlayer(f)) continue
                local ai = opt(c, "ai", null)
                if (ai == null || money(f) <= costOf(c, f) * opt(ai, "rich", 3) || !chance(opt(ai, "chance", 5))) continue
                run(book, c, ctx, false)
                continue
            }
            if (!dueNow(c, q, newRuler)) continue
            if (c.when == "ask") { ask(book, c, ctx); continue }
            if (!run(book, c, ctx, false) && opt(c, "declineWhenPoor", false)) runDecline(book, c, ctx)
        } catch (e) { log(book.id + " " + S(fname(f)) + " " + c.id + ": " + e) }
    }
}
local function tickBook(book, q) {
    local s = st(book)
    // traits that last a year lapse each spring, before the new year's customs
    if (I().covers(1)) foreach (t, _ in s.lapse) foreach (f in living()) foreach (r in records(f)) if (traitLevel(r, t) > 0) setTrait(r, t, 0)
    foreach (f in living()) {
        local n = fname(f), r = recName(leaderRec(f)), newRuler = (n in s.rulers) && s.rulers[n] != r
        s.rulers[n] <- r
        if (newRuler) s.reign[n] <- towns(f).len()
        tickFaction(book, f, q, newRuler)
    }
    // loans fall due; expired marks and wards are dropped
    local keep = {}
    foreach (k, l in s.loans) {
        if (l.due > q) { keep[k] <- l; continue }
        local f = factionByName(l.faction)
        if (f != null) { addMoney(f, -l.repay); feed(book, f, "A loan is repaid: " + l.repay + " florins.") }
    }
    s.loans = keep
    local mk = {}
    foreach (k, v in s.marks) if (v < 0 || v > q) mk[k] <- v
    s.marks = mk
    local wk = {}
    foreach (k, v in s.wards) if (v > q) wk[k] <- v
    s.wards = wk
}

// ---------------------------------------------------------------- panel page
local function K() { return ::dlvaUI.kit }
local function act(fn) { try { K().pending.append(fn) } catch (e) { try { fn() } catch (x) { log("action failed: " + x) } } }
local function drawBook(book, a) {
    local k = K(), me = I().player()
    if (me == null) { k.label("No player faction.", a.x, a.y, a.w, 30, 15, k.C.muted, -1); return }
    local s = st(book), grp = groupOf(book, me), x = a.x, y = a.y, w = a.w, h = a.h, lw = 380
    k.card(x, y, lw, h)
    k.label((grp != null && grp in book.names) ? book.names[grp] : S(grp), x, y + 12, lw, 32, 22, k.C.gold, 0, true)
    local list = (grp != null && grp in book.customs) ? book.customs[grp] : []
    if (list.len() == 0) k.para("Your people have no customs of this kind yet.", x + 20, y + 60, lw - 40, 60, 14, k.C.muted)
    local top = y + 52, rowH = 176, listH = h - 60
    local first = k.scrolled(book.id + "_customs", x + 10, top, lw - 20, listH, list.len(), rowH)
    for (local i = first; i < list.len() && (i - first + 1) * rowH <= listH; i++) {
        local c = list[i], cy = top + (i - first) * rowH
        k.label(c.name, x + 20, cy, lw - 60, 24, 16, k.C.body, -1, true)
        k.para(opt(c, "text", ""), x + 20, cy + 26, lw - 60, 84, 13, k.C.muted)
        if (c.when != "button") continue
        local cost = costOf(c, me), left = coolLeft(book, c, me), ok = needsOk(book, c, me) && left <= 0 && money(me) >= cost
        local tip = left > 0 ? "Ready again in " + ((left + 3) / 4) + " years." : opt(c, "tip", "")
        local lbl = opt(c, "button", c.name) + (cost > 0 ? "  (" + cost + ")" : "")
        if (!("pick" in c)) {
            if (k.button(lbl, x + 20, cy + 116, lw - 70, 34, ok, tip))
                act(function() { local t = pickTown(book, c, me); if (!("town" in c) || t != null) run(book, c, { f = me, o = null, town = t, gold = 0, n = 0, year = I().quarter() / 4 }, false) })
            continue
        }
        local cand = candidates(book, c, me)
        if (cand.len() == 0) { k.label("No one to choose.", x + 20, cy + 122, lw - 60, 22, 13, k.C.muted, -1); continue }
        local bw = (lw - 80) / 3
        foreach (j, o in cand) {
            if (j >= 3) break
            if (k.button(shown(o), x + 20 + j * (bw + 6), cy + 116, bw, 34, ok, lbl))
                act(function() { run(book, c, { f = me, o = o, town = pickTown(book, c, me), gold = 0, n = 0, year = I().quarter() / 4 }, false) })
        }
    }
    local rx = x + lw + 20, rw = w - lw - 20
    k.text("Chronicle", rx, y, 19, k.C.gold, true)
    k.feed(book.id + "_news", s.news, rx, y + 34, rw, h - 34)
}

// ---------------------------------------------------------------- register
::dlvaCustoms.register <- function(book) {
    if (book.id in ::dlvaCustoms.books) return
    ::dlvaCustoms.books[book.id] <- book
    ::dlvaCustoms.order.append(book.id)
    local n = 0
    foreach (grp, list in book.customs) foreach (c in list) {
        n++
        if (c.when == "ask") I().handle(cardType(book, c), handler(book, c))
    }
    if ("page" in book) try {
        local pg = book.page
        ::dlvaUI.kit.register({ id = book.id, name = opt(pg, "name", book.id), title = opt(pg, "title", book.id), subtitle = opt(pg, "subtitle", ""),
            order = opt(pg, "order", 8), icon = opt(pg, "icon", "tab_realm"), tip = opt(pg, "tip", opt(pg, "title", book.id)),
            draw = function(a) { drawBook(book, a) } })
    } catch (e) { log("panel kit unavailable: " + e) }
    log("book " + book.id + ": " + book.customs.len() + " groups, " + n + " customs")
}

local BOOT = { done = false }
local function boot() {
    if (BOOT.done || !("dlvaInc" in getroottable())) return
    BOOT.done = true
    I().onQuarter(function(q) { foreach (id in ::dlvaCustoms.order) try { tickBook(::dlvaCustoms.books[id], q) } catch (e) { log(id + ": " + e) } })
    log("registered")
}
boot()
::events.on("campaignTick", function(...) { if (!BOOT.done) try { boot() } catch (e) { log("boot failed: " + e) } })

// Console: sq ::dlva_customs_probe("faithways")   the player's group, its customs and their state
//          sq ::dlva_customs_run("faithways", "pilgrimage")   run one of the player's customs now (test)
::dlva_customs_probe <- function(id) {
    if (!(id in ::dlvaCustoms.books)) return "no book " + id
    local book = ::dlvaCustoms.books[id], me = I().player(), counts = {}
    foreach (f in living()) { local g = S(groupOf(book, f)); counts[g] <- ((g in counts) ? counts[g] : 0) + 1 }
    foreach (g, n in counts) log(id + " group " + g + ": " + n + " factions" + ((g in book.customs) ? "" : " (no customs)"))
    if (me != null) {
        local g = groupOf(book, me)
        if (g != null && g in book.customs) foreach (c in book.customs[g])
            log("  " + c.id + " (" + c.when + ") needs " + (needsOk(book, c, me) ? "met" : "NOT met") + ", cooldown " + coolLeft(book, c, me) + " quarters, cost " + costOf(c, me))
    }
    return "see system.log.txt"
}
::dlva_customs_run <- function(id, cid) {
    if (!(id in ::dlvaCustoms.books)) return "no book " + id
    local book = ::dlvaCustoms.books[id], me = I().player(), g = groupOf(book, me)
    if (g == null || !(g in book.customs)) return "your group has no customs"
    foreach (c in book.customs[g]) if (c.id == cid) {
        local ctx = { f = me, o = null, town = pickTown(book, c, me), gold = 0, n = 0, year = I().quarter() / 4 }
        if ("pick" in c) { local cand = candidates(book, c, me); if (cand.len() > 0) ctx.o = cand[0] }
        if (c.when == "ask") { ask(book, c, ctx); return "asked" }
        return run(book, c, ctx, false) ? "ran" : "could not pay"
    }
    return "no custom " + cid
}
log("loaded")
