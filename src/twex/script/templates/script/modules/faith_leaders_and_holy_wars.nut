// ============================================================================
// faith_leaders_and_holy_wars.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Faith leaders, favour (0-10) and scripted holy wars for faiths the engine leaves out (the engine
// only has Pope/crusade for catholic and jihad for islam), elected councils voting by priest piety,
// and a Faiths screen.
//
// SETTINGS
//   Faith list, leader seats, holy cities, council names, trait names, timers. Event counter
//   dlva_holy_war_<faith> is set while a war runs (EDB recruit pools can read it).
//
// NEEDS
//   ::dlvaFaithsVolatile, ::dlvaUI, ::persistent.dlvaFaiths
//
// Faiths - faith leaders, favour and holy wars for every faith, with a
// screen of their own. M2EX squi module: lives in <game>\script\modules\ and is
// required by script\main.nut once the campaign map is up.
//
// Catholic (Pope, Crusades) and Sunni Islam (Jihad) keep the engine's own holy
// wars; this module adds a leader seat, favour and scripted holy wars for the
// faiths the engine leaves out (Orthodox, Oriental, Shia, Ibadi, Tengri, Baltic
// and Finnic, African, Sun, Spirit), and shows all of them on one screen.
//
// Leader:   the faction of the faith that holds the first of its seats.
//           Its faction leader carries the faith's title trait (DLVA_FaithHead).
// Favour:   0-10 per faction with its faith leader (start 5). Joining and winning
//           holy wars raise it, failing lowers it, declaring war on the leader
//           costs 3. Faction leader and heir carry DLVA_FaithFavour
//           (1 Anathema, 2 Disfavoured, 3 Favoured, 4 Blessed).
// Holy war: declared by the faith leader on a holy city held by another faith.
//           Factions of that faith join; their generals near the target carry
//           DLVA_HolyWarrior. Taking the city wins (favour, money, DLVA_HolyVictor);
//           the timer running out loses (favour -1). Event counter
//           dlva_holy_war_<faith> is 1 while a war runs (for EDB recruit pools).
// Councils: every faith but Catholic and Sunni (the engine's Pope and Caliph) elects
//           its leader through its own body (Holy Synod, Kurultai, Ulama ...).
//           Electors are the priests of that faith's factions; each casts his
//           piety (min 1) in votes, doubled at a seat or holy city. Candidates
//           are the faith's factions holding a seat or holy city. AI factions
//           vote for themselves if standing, else for the strongest seat holder;
//           the player backs a candidate on the Council page. Elections when
//           the office falls vacant, the holder loses every seat, or every
//           electionTurns. Orthodox: the Emperor (Orthodox holder of
//           Constantinople) confirms one of the top three. Faiths with no
//           faction of their own (Judaism, Church of the East, Cathars before a
//           Cathar state) keep their office under a protector, the seat holder,
//           who draws a tribute from the community.
// War kinds: holy (take a holy city), mandate (Tengri: take any nearby foreign
//           city), flower (Sun: a ritual war on a near neighbour, won by keeping
//           the war going to the end; captives, not land), none.
// Screen:   the faiths medallion on the right edge of the campaign map, or console
//           sq ::dlva_faiths_toggle().  Probe: sq ::dlva_faiths_probe()
// Log lines start with "[FAITHS]". Save state: ::persistent.dlvaFaiths.
// ============================================================================

// Turn counts in this file are written for 4 turns a year; T4(n) gives the same span of years at
// your campaign's own rate (from the descr_strat timescale; 2 when it cannot be read).
local function dlvaTpy() {
    try { local t = ::Campaign.current().timescale; if (t > 0) { local n = (1.0 / t + 0.5).tointeger(); if (n >= 1 && n <= 12) return n } } catch (e) {}
    return 2
}
local DLVA_TPY = dlvaTpy()
local function T4(n) { local v = (n * DLVA_TPY + 2) / 4; return v < 1 ? 1 : v }
local P = "[FAITHS] "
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
local function joinA(a) { local o = ""; foreach (i, v in a) o += (i > 0 ? ", " : "") + v; return o }
local function S(v) { try { return v == null ? "" : v.tostring() } catch (e) { return "" } }
local function join(arr, sep) { local o = ""; foreach (i, v in arr) o += (i > 0 ? sep : "") + S(v); return o }
local ui = { targets = null, targetsFaith = null, targetsTurn = -1, proj = null, projFaith = null, projTurn = -1, canvas = 0, open = false, tab = 0, font = null, title = null, toast = null, toastFrames = 0, sel = 0, frame = 0, pending = null }

// ---------------------------------------------------------------- settings
local CFG = {
    holyWarTurns = T4(24),      // 6 years
    cooldownTurns = T4(16),     // 4 years, per faith, after a holy war ends
    aiDeclareChance = 0.03,     // per turn, AI faith leader with a valid target
    maxWars = 2,                // scripted holy wars running at once, all faiths together
    joinRange = 220,            // tiles from a joiner's capital to the target
    maxJoiners = 4,             // AI joiners per holy war, the declarer not counted
    aiJoinBase = 0.10,          // per turn, scaled by favour/10
    aiJoinAtWar = 0.30,         // extra if already at war with the target's owner
    warriorRange = 45,          // tiles from the target for DLVA_HolyWarrior
    victoryMoney = 5000,
    donateCost = 2000,          // florins per favour point (player button)
    startFavour = 5,
    electionTurns = T4(40),     // 10 years between regular elections
    flowerWarTurns = T4(8),     // 2 years
    nearbyTargets = 8,          // mandate / flower war target list
    nearbyRange = 160,          // tiles from the leader's seat
    tributeEvery = T4(8),       // protector tribute interval (2 years)
    tribute = 400,
}

// faith -> leader title, seats (regions, in priority order), holy cities (regions)
// native = the engine runs this faith's holy war (shown, not scripted)
local FAITHS = {
    catholic  = { title = "Pope", native = "crusade", seats = ["Rome_Province"],
                  holy = ["Jerusalem_Province", "Rome_Province", "Antioch_Province", "Alexandria_Province"] },
    islam     = { title = "Caliph", native = "jihad", seats = ["Baghdad_Province", "Cairo_Province"],
                  holy = ["Mecca_Province", "Medina_Province", "Jerusalem_Province"] },
    orthodox  = { title = "Ecumenical Patriarch", council = "Holy Synod", confirm = "Constantinople_Province", seats = ["Constantinople_Province", "Antioch_Province", "Vicus_Venedae_Province"],
                  holy = ["Constantinople_Province", "Jerusalem_Province", "Antioch_Province", "Alexandria_Province"] },
    oriental  = { title = "Catholicos", council = "Synods of Bishops", seats = ["Anazarbus_Province", "Olane_Province", "Alexandria_Province", "Axum_Province"],
                  holy = ["Jerusalem_Province", "Olane_Province", "Alexandria_Province", "Lalibela_Province"] },
    shia      = { title = "Imam", council = "Council of the Ulama", seats = ["Hilla_Province", "Qom_Province", "Qazvin_Province"],
                  holy = ["Hilla_Province", "Mecca_Province", "Medina_Province", "Qom_Province", "Jerusalem_Province"] },
    ibadi     = { title = "Imam of Oman", council = "Ibadi Ulama", seats = ["Sohar_Province", "Rhegma_Province"],
                  holy = ["Sohar_Province", "Mecca_Province"] },
    tengriism = { title = "Great Khan", council = "Kurultai", war = "mandate", seats = ["DLVA9_East_Upper_Irtysh_Region", "Ojum_Province"],
                  holy = ["DLVA9_East_Upper_Irtysh_Region", "Ojum_Province"] },
    pagan     = { title = "Krivis", council = "Gathering of Priests", seats = ["Gepidae_Kome_Province", "Kaunas_Province"],
                  holy = ["Gepidae_Kome_Province", "Kaunas_Province"] },
    african   = { title = "Ooni of Ife", council = "Council of Kingmakers", seats = ["DLVA8R_Ife_Core_Region", "DLVA8R_Benin_Core_Region"],
                  holy = ["DLVA8R_Ife_Core_Region", "DLVA8R_Benin_Core_Region"] },
    sun       = { title = "High Priest of Quetzalcoatl", council = "Council of Lords", war = "flower", seats = ["Amaxac_Tlalli_province", "Chiapan_Milli_province", "Holmul_Kax_province"],
                  holy = ["Amaxac_Tlalli_province", "Chiapan_Milli_province", "Holmul_Kax_province"] },
    spirit    = { title = "Great Sun", council = "Council of Elders", seats = ["Quarai_Bikeyand_province", "Quivira_Bikeyand_province", "Placetas_Lu_province"],
                  holy = ["Quarai_Bikeyand_province", "Quivira_Bikeyand_province", "Placetas_Lu_province"] },
    nestorian = { title = "Catholicos of the East", council = "Synod of Metropolitans", war = "none", seats = ["Baghdad_Province", "Mosul_Province", "Merv_Province"],
                  holy = ["Baghdad_Province", "Mosul_Province"] },
    judaism   = { title = "Exilarch", council = "Geonim of Sura and Pumbedita", war = "none", seats = ["Baghdad_Province", "Cairo_Province"],
                  holy = ["Jerusalem_Province"] },
    heretic   = { title = "Cathar Bishop of Toulouse", council = "Council of the Perfecti", war = "none", seats = ["Toulouse_Province"],
                  holy = ["Toulouse_Province"] },
    hinduism  = { title = "Shankaracharya of Dwarka", council = "Assembly of Acharyas", war = "none", seats = [],
                  holy = [] },   // list your own region names
    buddhism  = { title = "Elder of the Sangha", council = "Council of the Sangha", war = "none", seats = [],
                  holy = [] },   // list your own region names
    protestant = { title = "Presiding Superintendent", council = "General Synod", seats = ["Erfurt_Province"],
                  holy = ["Erfurt_Province"] },
}
local FAITH_ORDER = ["catholic", "orthodox", "oriental", "nestorian", "islam", "shia", "ibadi", "judaism", "hinduism", "buddhism", "tengriism", "pagan", "african", "sun", "spirit", "heretic", "protestant"]
local FAITH_NAME = { catholic = "Catholic", orthodox = "Orthodox", oriental = "Oriental Churches", islam = "Sunni Islam",
    shia = "Shia Islam", ibadi = "Ibadi Islam", tengriism = "Tengri", pagan = "Baltic and Finnic Old Faiths",
    african = "African Traditional Faiths", sun = "Sun Worship", spirit = "Local Spirit Traditions",
    judaism = "Judaism", heretic = "Cathars", nestorian = "Church of the East", protestant = "Protestant", hinduism = "Hindu and Jain Faiths", buddhism = "Buddhism" }

// ---------------------------------------------------------------- state
local function store() {
    try {
        if (!("dlvaFaiths" in ::persistent)) ::persistent.dlvaFaiths <- { favour = {}, wars = {}, cooldown = {}, leaders = {}, lastTurn = -1, news = [] }
        local s = ::persistent.dlvaFaiths
        foreach (k in ["favour", "wars", "cooldown", "leaders"]) if (!(k in s)) s[k] <- {}
        if (!("news" in s)) s.news <- []
        if (!("lastTurn" in s)) s.lastTurn <- -1
        return s
    } catch (e) { log("persistent unavailable: " + e) }
    if (!("dlvaFaithsVolatile" in getroottable())) ::dlvaFaithsVolatile <- { favour = {}, wars = {}, cooldown = {}, leaders = {}, lastTurn = -1, news = [] }
    return ::dlvaFaithsVolatile
}

// ---------------------------------------------------------------- game access
function dlva_faiths_turn() {
    try { return ::game.turnNumber() } catch (e) {}
    try { return ::Campaign.current().turnNumber } catch (e) {}
    return 0
}
local function news(text) {
    local s = store(); s.news.insert(0, "Turn " + S(dlva_faiths_turn()) + ": " + text)
    while (s.news.len() > 30) s.news.pop()
    log(text); try { ::dlvaUI.kit.toast(text, 600) } catch (e) {}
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
local function alive(f) {
    if (f == null) return false
    try { if (!f.valid) return false } catch (e) {}
    try { if (f.isDead) return false } catch (e) {}
    try { return f.settlementCount > 0 || f.characterRecordCount > 0 } catch (e) {}
    return true
}
local function isPlayer(f) { try { return f.isPlayerControlled == 1 || f.isPlayerControlled == true } catch (e) { return false } }
local function faithOf(f) {
    if (f == null) return null
    try { local n = ::game.religionName(f.religionId); if (n != null && n != "") return n.tostring().tolower() } catch (e) {}
    try { local n = f.religionName; if (n != null) return n.tostring().tolower() } catch (e) {}
    try { return ::campaign.religionName(f.religion).tostring().tolower() } catch (e) {}
    return null
}
local function factionByName(name) {
    foreach (f in factions()) if (fname(f) == name) return f
    return null
}
local function playerFaction() {
    try { local f = ::game.localFaction(); if (f != null) return f } catch (e) {}
    foreach (f in factions()) if (isPlayer(f)) return f
    return null
}
local cache = { region = null }
local function regionByName(name) {
    if (cache.region == null) {
        cache.region = {}
        try {
            local n = ::stratMap.regionCount()
            for (local i = 0; i < n; i++) {
                local r = ::stratMap.region(i)
                if (r == null) continue
                try { cache.region[r.name] <- i } catch (e) {}
            }
        } catch (e) { log("region scan failed: " + e) }
    }
    if (!(name in cache.region)) return null
    try { return ::stratMap.region(cache.region[name]) } catch (e) { return null }
}
local function regionSettlement(r) {
    if (r == null) return null
    try { return r.settlement } catch (e) {}
    try { return r.settlementAt(0) } catch (e) {}
    return null
}
local function regionOwner(name) {
    local r = regionByName(name); local s = regionSettlement(r)
    if (s != null) try { return s.owner } catch (e) {}
    try { return r.faction } catch (e) {}
    return null
}
local function regionLabel(name) {
    local s = regionSettlement(regionByName(name))
    if (s != null) {
        try { local t = ::game.stratText(s.name); if (t != null && t != "") return t } catch (e) {}
        try { return s.name } catch (e) {}
    }
    return name
}
local function regionXY(name) {
    local s = regionSettlement(regionByName(name))
    try { return [s.tileX, s.tileY] } catch (e) { return null }
}
local function each_record(f, fn) {
    try {
        for (local i = 0; i < f.characterRecordCount; i++) {
            local rec = f.characterRecord(i)
            if (rec == null) continue
            try { if (!rec.valid) continue } catch (e) {}
            fn(rec)
        }
    } catch (e) {}
}
local function setTrait(rec, trait, level) {
    if (rec == null) return
    local cur = 0
    try { cur = rec.traitLevel(trait) } catch (e) {}
    if (cur == level) return
    try {
        if (level <= 0) rec.removeTrait(trait)
        else rec.addTrait(trait, level)
    } catch (e) { log("trait " + trait + " " + level + " failed: " + e) }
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
local function script(cmd, rest) { try { if (::game.runScriptCommand(cmd, rest) != false) return true; log(cmd + " refused: " + rest) } catch (e) { log(cmd + " failed: " + e) } return false }
local function atWar(a, b) {
    try { local d = ::Campaign.current().diplomacyWith(a.id, b.id); if (d != null) return d.state == 600 } catch (e) {}
    try { local st = ::Campaign.current().diplomacyWith(a, b); return st.stance == 2 || st.isAtWar } catch (e) {}
    return false
}
local function declareWar(a, b) { console("diplomatic_stance", fname(a) + " " + fname(b) + " war", @() atWar(a, b)) }
local function money(f) { try { return f.money } catch (e) { return 0 } }
local function addMoney(f, n) {
    if (f == null || n == 0) return
    // one direct write: a console call that shows up late could otherwise be repeated and pay twice
    try { f.money = f.money + n } catch (e) { log("money failed: " + e) }
}

// ---------------------------------------------------------------- favour
local function favour(f) {
    local s = store(), n = fname(f)
    if (n == null) return CFG.startFavour
    if (!(n in s.favour)) s.favour[n] <- CFG.startFavour
    return s.favour[n]
}
local function addFavour(f, d) {
    local s = store(), n = fname(f); if (n == null) return
    local v = favour(f) + d
    s.favour[n] = v < 0 ? 0 : (v > 10 ? 10 : v)
}
local function favourLevel(v) { return v <= 1 ? 1 : (v <= 3 ? 2 : (v >= 9 ? 4 : (v >= 7 ? 3 : 0))) }
local FAVOUR_WORD = ["Neutral", "Anathema", "Disfavoured", "Favoured", "Blessed"]

// ---------------------------------------------------------------- leaders
local function warKind(faith) { local d = FAITHS[faith]; return d.rawin("native") ? "native" : (d.rawin("war") ? d.war : "holy") }
local function councilName(faith) { local d = FAITHS[faith]; return d.rawin("council") ? d.council : null }
local function seatsHeld(f, faith) {
    local n = 0, nm = fname(f)
    foreach (r in FAITHS[faith].seats) { local o = regionOwner(r); if (o != null && fname(o) == nm) n += 2 }
    foreach (r in FAITHS[faith].holy) { local o = regionOwner(r); if (o != null && fname(o) == nm) n += 1 }
    return n
}
local function firstSeatOf(nm, faith) {
    foreach (r in FAITHS[faith].seats) { local o = regionOwner(r); if (o != null && fname(o) == nm) return r }
    foreach (r in FAITHS[faith].holy) { local o = regionOwner(r); if (o != null && fname(o) == nm) return r }
    return null
}
local function regionNameById(id) { try { return ::stratMap.region(id).name } catch (e) { return null } }
// votes a faction's electors cast: sum of priest piety (min 1), doubled at a seat or holy city
local priestApi = { ok = null }
local function electorVotes(f, faith) {
    local votes = 0, priests = 0
    local places = {}
    foreach (r in FAITHS[faith].seats) places[r] <- true
    foreach (r in FAITHS[faith].holy) places[r] <- true
    try {
        for (local i = 0; i < f.characterCount; i++) {
            local ch = f.character(i); if (ch == null) continue
            local tn = null; try { tn = ch.typeName } catch (e) {}
            if (tn == null) continue
            priestApi.ok = true
            if (tn.tolower() != "priest") continue
            local pi = 1; try { pi = ch.record.piety } catch (e) {}
            if (pi == null || pi < 1) pi = 1
            local rn = null; try { rn = regionNameById(ch.regionId) } catch (e) {}
            if (rn != null && (rn in places)) pi *= 2
            votes += pi; priests++
        }
    } catch (e) {}
    if (priests == 0) {
        // fallback when priests cannot be read or none serve: holdings and favour
        local sc = 0; try { sc = f.settlementCount } catch (e) {}
        votes = (sc > 6 ? 6 : sc) + seatsHeld(f, faith) * 2 + favour(f) / 2
    }
    return { votes = votes, priests = priests }
}
local function councilState(faith) {
    local s = store()
    if (!("council" in s)) s.council <- {}
    if (!("backing" in s)) s.backing <- {}
    if (!(faith in s.council)) s.council[faith] <- { last = -1, next = 0, tally = [], reason = "", protector = null, tributeAt = 0 }
    return s.council[faith]
}
local function faithFactions(faith) {
    local out = []
    foreach (f in factions()) if (alive(f) && faithOf(f) == faith && fname(f) != "slave") out.append(f)
    return out
}
local function candidatesOf(faith, members) {
    local out = []
    foreach (f in members) if (seatsHeld(f, faith) > 0) out.append(f)
    if (out.len() == 0) {
        out = clone members
        out.sort(function(a, b) { local x = 0, y = 0; try { x = a.settlementCount; y = b.settlementCount } catch (e) {} return y <=> x })
        if (out.len() > 4) out = out.slice(0, 4)
    }
    return out
}
// tally: array of { name, votes } sorted high to low; does not change the office
local function tallyElection(faith) {
    local members = faithFactions(faith), cands = candidatesOf(faith, members)
    local res = {}, s = store(), me = playerFaction()
    foreach (c in cands) res[fname(c)] <- 0
    if (cands.len() == 0) return []
    foreach (f in members) {
        local n = fname(f), ev = electorVotes(f, faith), pick = null
        if (isPlayer(f) && (faith in s.backing) && (s.backing[faith] in res)) pick = s.backing[faith]
        else if (n in res) pick = n
        else {
            local best = -999
            foreach (c in cands) {
                local sc = seatsHeld(c, faith) * 3 + (atWar(f, c) ? -20 : 0) + dlvaRnd() % 3
                if (sc > best) { best = sc; pick = fname(c) }
            }
        }
        if (pick != null) res[pick] += ev.votes
    }
    local out = []
    foreach (n, v in res) out.append({ name = n, votes = v })
    out.sort(@(a, b) b.votes <=> a.votes)
    return out
}
// ---------------------------------------------------------------- schisms (idea from Bellum Crucis)
// Antipope: in some years after 1190 a large Catholic realm at war with the Pope's protector, and out of favour,
// raises a rival pope. Disputed election: in a council faith, a runner-up within a fifth of the winner's votes
// and at war with the winner refuses the result. While a schism lasts its backer loses 1 favour a year and keeps
// 300 florins a year of church revenue. It ends when the backer falls or changes faith, makes peace with the
// office holder, takes the office, the council meets again, or after 6 years.
local SCHISM = { antipopeFrom = 1190, chance = 12, yearsLong = 6, yearsBetween = 10, income = 300 }
local function yearNow() {
    try { local y = ::Campaign.current().year; if (y != null && y > 1000) return y.tointeger() } catch (e) {}
    return 1180 + dlva_faiths_turn() / DLVA_TPY
}
local function schisms() {
    local s = store()
    if (!("schism" in s)) s.schism <- {}
    if (!("schismAt" in s)) s.schismAt <- {}
    return s.schism
}
local function startSchism(faith, backer, kind, text) {
    local sc = schisms(), t = dlva_faiths_turn()
    sc[faith] <- { backer = fname(backer), kind = kind, since = t, end = t + SCHISM.yearsLong * DLVA_TPY, paidYear = yearNow() }
    addFavour(backer, -2)
    news(text)
}
local function endSchism(faith, why) {
    local sc = schisms()
    if (!(faith in sc)) return
    sc.rawdelete(faith)
    store().schismAt[faith] <- dlva_faiths_turn()
    news("The schism in the " + FAITH_NAME[faith] + " ends: " + why)
}
local function disputeElection(faith, tally, winner) {
    local sc = schisms(), t = dlva_faiths_turn()
    if (faith in sc) endSchism(faith, "the " + councilName(faith) + " has met again.")
    if (t == 0 || tally.len() < 2) return
    local last = (faith in store().schismAt) ? store().schismAt[faith] : -9999
    if (t - last < SCHISM.yearsBetween * DLVA_TPY) return
    local wv = 0, run = null
    foreach (r in tally) { if (r.name == winner) wv = r.votes; else if (run == null) run = r }
    if (run == null || run.votes <= 0 || run.votes * 5 < wv * 4) return
    local a = factionByName(run.name), b = factionByName(winner)
    if (a == null || b == null || !atWar(a, b)) return
    startSchism(faith, a, "rival", run.name + " refuses the vote of the " + councilName(faith) + " and names its own " + FAITHS[faith].title + ".")
}
local function holdElection(faith, reason) {
    local s = store(), d = FAITHS[faith], c = councilState(faith), t = dlva_faiths_turn()
    local tally = tallyElection(faith)
    c.tally = tally; c.last = t; c.next = t + CFG.electionTurns; c.reason = reason
    local was = (faith in s.leaders) ? s.leaders[faith].faction : null
    if (tally.len() == 0) { s.leaders[faith] <- { faction = null, seat = null }; return }
    local winner = tally[0].name
    if (d.rawin("confirm")) {
        local emp = regionOwner(d.confirm)
        if (emp != null && faithOf(emp) == faith) {
            local en = fname(emp), top = tally.len() < 3 ? tally.len() : 3, chosen = tally[0].name
            for (local i = 0; i < top; i++) if (tally[i].name == en) chosen = en
            if (chosen != winner) news("The Emperor at " + regionLabel(d.confirm) + " sets aside the vote and confirms " + chosen + ".")
            winner = chosen
        }
    }
    s.leaders[faith] <- { faction = winner, seat = firstSeatOf(winner, faith) }
    try { disputeElection(faith, tally, winner) } catch (e) { log("schism check failed: " + e) }
    local f = factionByName(winner); if (f != null) addFavour(f, 2)
    local me = playerFaction()
    if (me != null && faithOf(me) == faith && fname(me) != winner && (faith in s.backing) && s.backing[faith] == winner) addFavour(me, 1)
    if (t == 0) log("turn 0: the " + councilName(faith) + " seats " + winner + " as " + d.title + " (" + tally[0].votes + " votes of " + tally.len() + " candidates)")
    if (t > 0) news("The " + councilName(faith) + " elects the " + d.title + " of the " + FAITH_NAME[faith] + ": " + winner +
        " (" + tally[0].votes + " votes" + (tally.len() > 1 ? ", next " + tally[1].name + " " + tally[1].votes : "") + ")" + (was == winner ? ", returned to office." : "."))
}
local function tickProtector(faith) {
    local d = FAITHS[faith], c = councilState(faith), t = dlva_faiths_turn()
    local prot = null, seat = null
    foreach (r in d.seats) { local o = regionOwner(r); if (o != null && alive(o) && fname(o) != "slave") { prot = o; seat = r; break } }
    local pn = prot == null ? null : fname(prot)
    if (pn != c.protector && t > 0) {
        if (pn == null) news("The " + d.title + " of the " + FAITH_NAME[faith] + " has no protector; the community scatters.")
        else news("The " + d.title + " of the " + FAITH_NAME[faith] + " lives under the protection of " + pn + " at " + regionLabel(seat) + ".")
    }
    if (pn != c.protector && t == 0) log("turn 0: the " + d.title + " of the " + FAITH_NAME[faith] + " is protected by " + S(pn))
    c.protector = pn; c.protectorSeat <- seat
    if (prot != null && t >= c.tributeAt) {
        c.tributeAt = t + CFG.tributeEvery
        if (t > 0) addMoney(prot, CFG.tribute)
    }
}
local function resolveLeaders() {
    local s = store(), t = dlva_faiths_turn()
    foreach (faith, d in FAITHS) {
        if (d.rawin("native")) {
            // Pope and Caliph: the engine's office; shown by seat
            local holder = null, seat = null
            foreach (r in d.seats) { local o = regionOwner(r); if (o != null && alive(o) && faithOf(o) == faith) { holder = o; seat = r; break } }
            s.leaders[faith] <- { faction = holder == null ? null : fname(holder), seat = seat }
            continue
        }
        local members = faithFactions(faith)
        if (members.len() == 0) { s.leaders[faith] <- { faction = null, seat = null }; tickProtector(faith); continue }
        local c = councilState(faith)
        local cur = (faith in s.leaders) ? s.leaders[faith].faction : null
        local f = cur == null ? null : factionByName(cur)
        local reason = null
        if (f == null || !alive(f) || faithOf(f) != faith) reason = cur == null ? "the office stood vacant" : "the office fell vacant"
        else if (seatsHeld(f, faith) == 0) { foreach (m in members) if (seatsHeld(m, faith) > 0) { reason = "the " + FAITHS[faith].title + " lost every seat"; break } }
        if (reason == null && t >= c.next) reason = "the appointed term ended"
        if (reason != null) holdElection(faith, reason)
        else s.leaders[faith].seat = firstSeatOf(cur, faith)
    }
}
local function leaderOf(faith) {
    local s = store()
    if (!(faith in s.leaders) || s.leaders[faith].faction == null) return null
    return factionByName(s.leaders[faith].faction)
}
local function applyTitleAndFavourTraits() {
    local leaders = {}
    foreach (faith, d in FAITHS) { local l = leaderOf(faith); if (l != null) leaders[fname(l)] <- faith }
    foreach (f in factions()) {
        if (!alive(f)) continue
        local n = fname(f), faith = faithOf(f)
        if (faith == null || !(faith in FAITHS)) continue
        local head = n in leaders
        local lvl = head ? 4 : favourLevel(favour(f))
        if (head) store().favour[n] <- 10
        local leaderRec = null, heirRec = null
        try { leaderRec = f.leader } catch (e) {}
        try { heirRec = f.heir } catch (e) {}
        each_record(f, function(rec) {
            local isL = false, isH = false
            try { isL = rec.isLeader() } catch (e) { try { isL = leaderRec != null && rec.id == leaderRec.id } catch (x) {} }
            try { isH = rec.isHeir() } catch (e) { try { isH = heirRec != null && rec.id == heirRec.id } catch (x) {} }
            setTrait(rec, "DLVA_FaithHead", (isL && head) ? 1 : 0)
            setTrait(rec, "DLVA_FaithFavour", (isL || isH) && !head ? lvl : 0)
        })
    }
}

// ---------------------------------------------------------------- holy wars
local function warFor(faith) { local s = store(); return (faith in s.wars) ? s.wars[faith] : null }
local function validTargets(faith) {
    local out = []
    foreach (r in FAITHS[faith].holy) {
        local o = regionOwner(r)
        if (o != null && faithOf(o) != faith && fname(o) != "slave") out.append(r)
        else if (o != null && fname(o) == "slave") out.append(r)
    }
    return out
}
// mandate / flower war: the nearest foreign-held cities to the leader's seat (or capital)
local function nearbyForeign(faith) {
    local l = leaderOf(faith); if (l == null) return []
    local s = store(), seat = (faith in s.leaders) ? s.leaders[faith].seat : null
    local xy = seat == null ? null : regionXY(seat)
    if (xy == null) { try { local cap = l.capital; xy = [cap.tileX, cap.tileY] } catch (e) {} }
    if (xy == null) return []
    regionByName("")   // fills the cache
    local found = []
    foreach (nm, idx in cache.region) {
        local o = regionOwner(nm); if (o == null || !alive(o) || faithOf(o) == faith) continue
        local p = regionXY(nm); if (p == null) continue
        local dx = p[0] - xy[0], dy = p[1] - xy[1], d2 = dx * dx + dy * dy
        if (d2 <= CFG.nearbyRange * CFG.nearbyRange) found.append({ r = nm, d = d2 })
    }
    found.sort(@(a, b) a.d <=> b.d)
    local out = []
    foreach (i, v in found) { if (i >= CFG.nearbyTargets) break; out.append(v.r) }
    return out
}
local function targetsFor(faith) {
    local k = warKind(faith)
    if (k == "none" || k == "native") return []
    if (k == "mandate" || k == "flower") return nearbyForeign(faith)
    return validTargets(faith)
}
local function setCounter(faith, v) { script("set_event_counter", "dlva_holy_war_" + faith + " " + v) }
function dlva_faiths_declare(faith, region, declarer) {
    if (!(faith in FAITHS)) return false
    local kind = warKind(faith); if (kind == "native" || kind == "none") return false
    if (warFor(faith) != null) return false
    local s = store(), t = dlva_faiths_turn()
    if ((faith in s.cooldown) && s.cooldown[faith] > t) return false
    local owner = regionOwner(region)
    local len = kind == "flower" ? CFG.flowerWarTurns : CFG.holyWarTurns
    s.wars[faith] <- { target = region, declarer = fname(declarer), start = t, end = t + len, kind = kind,
                       participants = { [fname(declarer)] = t }, owner = fname(owner) }
    setCounter(faith, 1)
    if (owner != null && fname(owner) != "slave" && !atWar(declarer, owner)) declareWar(declarer, owner)
    local what = kind == "flower" ? "a Flower War on " + S(fname(owner)) + " at " + regionLabel(region) + ", for captives, not land" :
                 (kind == "mandate" ? "the Mandate of Heaven against " + regionLabel(region) + " (" + S(fname(owner)) + ")" :
                  "a holy war of the " + FAITH_NAME[faith] + " for " + regionLabel(region) + " (" + S(fname(owner)) + ")")
    news("The " + FAITHS[faith].title + " calls " + what + ". " + len + " turns.")
    return true
}
function dlva_faiths_join(faith, f) {
    local w = warFor(faith); if (w == null || f == null || faithOf(f) != faith) return false
    local n = fname(f); if (n in w.participants) return false
    w.participants[n] <- dlva_faiths_turn(); addFavour(f, 2)
    local owner = regionOwner(w.target)
    if (owner != null && fname(owner) != "slave" && !atWar(f, owner)) declareWar(f, owner)
    news(n + " joins the holy war of the " + FAITH_NAME[faith] + " for " + regionLabel(w.target) + ".")
    return true
}
function dlva_faiths_leave(faith, f) {
    local w = warFor(faith); if (w == null || f == null) return false
    local n = fname(f); if (!(n in w.participants) || n == w.declarer) return false
    w.participants.rawdelete(n); addFavour(f, -3)
    each_record(f, @(rec) setTrait(rec, "DLVA_HolyWarrior", 0))
    news(n + " abandons the holy war of the " + FAITH_NAME[faith] + ".")
    return true
}
local function endWar(faith, won, capturer) {
    local s = store(), w = warFor(faith); if (w == null) return
    foreach (n, _ in w.participants) {
        local f = factionByName(n); if (f == null) continue
        addFavour(f, won ? 1 : -1)
        each_record(f, function(rec) {
            local had = 0; try { had = rec.traitLevel("DLVA_HolyWarrior") } catch (e) {}
            if (won && had > 0) setTrait(rec, "DLVA_HolyVictor", 1)
            setTrait(rec, "DLVA_HolyWarrior", 0)
        })
    }
    if (won && capturer != null) { addFavour(capturer, 3); addMoney(capturer, CFG.victoryMoney) }
    s.wars.rawdelete(faith); s.cooldown[faith] <- dlva_faiths_turn() + CFG.cooldownTurns
    setCounter(faith, 0)
    if (won && capturer == null) news("The Flower War against " + S(w.owner) + " ends with captives for the altars of the " + FAITH_NAME[faith] + ".")
    else if (won) news("Victory: " + regionLabel(w.target) + " is taken for the " + FAITH_NAME[faith] + " by " + S(fname(capturer)) + ".")
    else news("The holy war of the " + FAITH_NAME[faith] + " for " + regionLabel(w.target) + " has failed.")
}
local function tickWar(faith) {
    local w = warFor(faith); if (w == null) return
    local owner = regionOwner(w.target)
    local flower = ("kind" in w) && w.kind == "flower"
    if (owner != null && faithOf(owner) == faith) { endWar(faith, true, owner); return }
    if (dlva_faiths_turn() >= w.end) {
        // a Flower War is won by keeping the field to the end: captives for the altars
        local first = factionByName(w.declarer), foe = factionByName(w.owner)
        if (flower && first != null && foe != null && alive(foe) && atWar(first, foe)) endWar(faith, true, null)
        else endWar(faith, false, null)
        return
    }
    local declarer = factionByName(w.declarer)
    if (declarer == null || !alive(declarer)) { endWar(faith, false, null); return }
    // holy warriors: generals of participants within range of the target
    local xy = regionXY(w.target)
    foreach (n, _ in w.participants) {
        local f = factionByName(n); if (f == null) continue
        each_record(f, function(rec) {
            local ch = null; try { ch = rec.character } catch (e) {}
            local near = false
            if (ch != null && xy != null) {
                try { local dx = ch.x - xy[0], dy = ch.y - xy[1]; near = dx * dx + dy * dy <= CFG.warriorRange * CFG.warriorRange } catch (e) {}
            }
            local gen = false; try { gen = ch != null && ch.army != null } catch (e) {}
            setTrait(rec, "DLVA_HolyWarrior", (near && gen) ? 1 : 0)
        })
    }
    // AI joins
    local joined = 0; foreach (n, _ in w.participants) joined++
    foreach (f in factions()) {
        if (joined > CFG.maxJoiners) break
        if (!alive(f) || isPlayer(f) || faithOf(f) != faith || (fname(f) in w.participants)) continue
        local cxy = null; try { local cap = f.capital; cxy = [cap.tileX, cap.tileY] } catch (e) {}
        if (xy == null || cxy == null || (cxy[0] - xy[0]) * (cxy[0] - xy[0]) + (cxy[1] - xy[1]) * (cxy[1] - xy[1]) > CFG.joinRange * CFG.joinRange) continue
        local p = CFG.aiJoinBase * favour(f) / 10.0
        if (owner != null && atWar(f, owner)) p += CFG.aiJoinAtWar
        if (dlvaRnd() % 1000 < (p * 1000).tointeger() && dlva_faiths_join(faith, f)) joined++
    }
}
local function aiDeclare(faith) {
    local kind = warKind(faith)
    if (kind == "native" || kind == "none" || warFor(faith) != null) return
    local s = store(); if ((faith in s.cooldown) && s.cooldown[faith] > dlva_faiths_turn()) return
    local running = 0; foreach (k, v in s.wars) running++
    if (running >= CFG.maxWars) return
    local l = leaderOf(faith); if (l == null || isPlayer(l)) return
    if (dlvaRnd() % 1000 >= (CFG.aiDeclareChance * 1000).tointeger()) return
    local ts = targetsFor(faith); if (ts.len() == 0) return
    dlva_faiths_declare(faith, ts[dlvaRnd() % ts.len()], l)
}

// ---------------------------------------------------------------- turn
local function tickSchisms() {
    local sc = schisms(), s = store(), t = dlva_faiths_turn(), y = yearNow()
    foreach (faith, x in clone sc) {
        local b = factionByName(x.backer), l = leaderOf(faith), title = FAITHS[faith].title
        if (b == null || !alive(b) || faithOf(b) != faith) { endSchism(faith, x.backer + " can no longer keep its claimant."); continue }
        if (l != null && fname(l) == x.backer) { endSchism(faith, x.backer + " now holds the office of " + title + " itself."); continue }
        if (l != null && !atWar(b, l)) { addFavour(b, 1); endSchism(faith, x.backer + " makes its peace with the " + title + "."); continue }
        if (t >= x.end) { endSchism(faith, "the rival " + title + " backed by " + x.backer + " dies, and no successor is named."); continue }
        if (y > x.paidYear) { x.paidYear = y; addFavour(b, -1); addMoney(b, SCHISM.income) }
    }
    if (("catholic" in sc) || y < SCHISM.antipopeFrom || t % DLVA_TPY != 0) return
    local last = ("catholic" in s.schismAt) ? s.schismAt.catholic : -9999
    if (t - last < SCHISM.yearsBetween * DLVA_TPY || dlvaRnd() % 100 >= SCHISM.chance) return
    local pope = leaderOf("catholic"), pick = null, best = 0
    if (pope == null) return
    foreach (f in faithFactions("catholic")) {
        if (fname(f) == fname(pope) || favour(f) > 3 || !atWar(f, pope)) continue
        local n = 0
        try { n = f.settlementCount } catch (e) {}
        if (n >= 4 && n > best) { best = n; pick = f }
    }
    if (pick != null) startSchism("catholic", pick, "antipope", fname(pick) + ", at war with the Pope's protector, raises an antipope. Catholic Christendom is divided.")
}

// ---------------------------------------------------------------- shared view for other modules
// ::dlvaFaithsApi lets another script read the faiths without copying their lists:
//   holyCities(faith = null)  region keys a faith holds holy (a copy), or a table of every faith
//   faithsOf(region)          the faiths that hold a region holy
//   leaderOf(faith)           faction name of the faith's leader, or null
//   titleOf(faith), nameOf(faith), schismOf(faith)  (schism: { backer, kind, since } or null)
//   onHolyCity(fn)            fn(region, faith, oldOwner, newOwner) when a holy city changes hands;
//                             owners are faction names, "" for none. Checked once a turn.
local HOLY_FN = []
local function inArr(a, v) { foreach (x in a) if (x == v) return true; return false }
local function watchHoly() {
    local s = store()
    if (!("holyOwners" in s)) s.holyOwners <- {}
    local h = s.holyOwners, seen = {}
    foreach (faith, d in FAITHS) foreach (r in d.holy) {
        if (r in seen) continue
        seen[r] <- true
        local o = regionOwner(r), n = o == null ? "" : S(fname(o))
        if (!(r in h)) { h[r] <- n; continue }
        if (h[r] == n) continue
        local was = h[r]
        h[r] = n
        log("holy city " + r + ": " + (was == "" ? "-" : was) + " to " + (n == "" ? "-" : n))
        foreach (f2, d2 in FAITHS) if (inArr(d2.holy, r))
            foreach (fn in HOLY_FN) { try { fn(r, f2, was, n) } catch (e) { log("holy city listener failed: " + e) } }
    }
}
::dlvaFaithsApi <- {
    version = 1
    holyCities = function(faith = null) {
        if (faith != null) return (faith in FAITHS) ? clone FAITHS[faith].holy : []
        local o = {}
        foreach (f, d in FAITHS) o[f] <- clone d.holy
        return o
    }
    faithsOf = function(region) {
        local o = []
        foreach (f, d in FAITHS) if (inArr(d.holy, region)) o.append(f)
        return o
    }
    leaderOf = function(faith) { local s = store(); return ((faith in s.leaders) && s.leaders[faith].faction != null) ? s.leaders[faith].faction : null }
    titleOf = function(faith) { return (faith in FAITHS) ? FAITHS[faith].title : null }
    nameOf = function(faith) { return (faith in FAITH_NAME) ? FAITH_NAME[faith] : faith }
    schismOf = function(faith) { local sc = schisms(); return (faith in sc) ? { backer = sc[faith].backer, kind = sc[faith].kind, since = sc[faith].since } : null }
    onHolyCity = function(fn) { HOLY_FN.append(fn) }
}

local function onTurn() {
    local s = store(), t = dlva_faiths_turn()
    if (s.lastTurn == t) return
    s.lastTurn = t
    cache.region = null
    try {
        resolveLeaders()
        try { tickSchisms() } catch (e) { log("schisms failed: " + e) }
        try { watchHoly() } catch (e) { log("holy city watch failed: " + e) }
        foreach (faith in FAITH_ORDER) { if (faith in FAITHS) { tickWar(faith); aiDeclare(faith) } }
        applyTitleAndFavourTraits()
        local parts = [], wars = []
        foreach (faith in FAITH_ORDER) {
            if (!(faith in FAITHS) || !(faith in s.leaders)) continue
            local lf = s.leaders[faith].faction; parts.append(faith + "=" + (lf == null ? "-" : lf))
        }
        foreach (faith, w in s.wars) wars.append(faith + ":" + w.target + " until " + w.end)
        log("turn " + t + " leaders " + joinA(parts) + " | holy wars " + (wars.len() == 0 ? "none" : joinA(wars)) +
            " | next elections from turn " + CFG.electionTurns)
    } catch (e) { log("turn failed: " + e) }
}
::events.on("FactionTurnStart", function(e) { try { if (isPlayer(e.faction)) onTurn() } catch (x) { onTurn() } })
::events.on("turnChanged", @(...) onTurn())
::events.on("FactionWarDeclared", function(e) {
    try {
        local a = e.faction, b = e.targetFaction
        local faith = faithOf(a)
        if (faith != null && (faith in FAITHS)) { local l = leaderOf(faith); if (l != null && fname(l) == fname(b)) { addFavour(a, -3); news(fname(a) + " makes war on the " + FAITHS[faith].title + ": favour falls.") } }
    } catch (x) {}
})

// ---------------------------------------------------------------- screen (Religious War kit, ::dlvaUI.kit)
local function K() { return ::dlvaUI.kit }
local function act(fn) { try { K().pending.append(fn) } catch (e) { try { fn() } catch (x) { log("action failed: " + x) } } }
local function favourCol(lv) {
    local k = K()
    return lv == 1 ? k.C.bad : (lv == 2 ? k.C.warn : (lv >= 3 ? k.C.good : k.C.gold))
}
local function nativeCollege() {
    try { return ::Campaign.current().college } catch (e) { return null }
}
local function displayName(object, fallback) {
    try {
        local name = object.displayName
        if (name != null && name != "") return name
    } catch (e) {}
    return fallback
}
local function nativeElement(name) {
    try {
        local element = ::ui.element(name)
        if (element != null && element.valid) return element
    } catch (e) {}
    return null
}
local function pressCollegeButton() {
    if (nativeElement("college_of_cardinals_scroll") != null) return true
    local button = nativeElement("show_college_of_cardinals_button")
    return button != null && button.press()
}
local function openNativeCollege() {
    local k = K()
    local hint = "Open Faction Overview, then select Show College of Cardinals."
    try {
        if (pressCollegeButton()) { k.close(); return }
        local overview = nativeElement("faction_button")
        if (overview != null && nativeElement("combined_overview_scroll") == null && overview.press()) {
            k.close()
            // Allow the native overview to create its controls before trying the button again.
            if (!pressCollegeButton()) k.pending.append(function() { if (!pressCollegeButton()) k.toast(hint) })
            return
        }
    } catch (e) { log("Open College of Cardinals: " + e) }
    k.toast(hint)
}
local function locatePope() {
    local college = nativeCollege()
    if (college == null || college.pope == null) return
    local character = college.pope.character
    if (character != null && ::stratMap.moveCamera(character.x, character.y)) K().close()
}
local function drawPapalStatus(x, y, w, h, me, tabLink) {
    local k = K(), college = nativeCollege()
    k.card(x, y, w, h)
    k.image("faith_catholic", x + (w - 90) / 2, y + 16, 90, 90)
    k.label("The Pope", x + 14, y + 112, w - 28, 26, 19, k.C.gold, 0, true)
    if (college == null) {
        k.para("The Papacy is unavailable in this campaign.", x + 18, y + 154, w - 36, 64, 15, k.C.muted)
        return
    }
    local pope = college.pope, seated = pope != null && pope.isAlive
    local title = seated ? displayName(pope, pope.fullName) : "The See is vacant"
    k.para(title, x + 18, y + 148, w - 36, 59, 23, k.C.body)
    local bx = x + 18, bw = w - 36
    if (k.button("Locate Pope", bx, y + 213, bw, 34, seated && pope.character != null,
            "Centre the campaign map on the Pope's current location.")) act(locatePope)
    k.rule(bx, y + 260, bw)
    local excommunicated = me.isExcommunicated
    k.label(excommunicated ? "Excommunicated" : "In communion with Rome", bx, y + 281, bw, 24, 16,
        excommunicated ? k.C.bad : k.C.good, -1)
    k.label(college.inElection ? "Papal election underway" : "No papal election underway", bx, y + 310, bw, 24,
        15, college.inElection ? k.C.warn : k.C.muted, -1)
    if (tabLink && k.button("View the Papacy", bx, y + 364, bw, 36, true, "See the Pope and the cardinals currently in office."))
        act(function() { ui.tab = 1 })
    if (k.button("Open College of Cardinals", bx, y + (tabLink ? 410 : 364), bw, 36, true,
            "Open the game's College of Cardinals scroll.")) act(openNativeCollege)
}
local function drawPapalTab(a, me) {
    local k = K(), college = nativeCollege()
    drawPapalStatus(a.x, a.y, 310, a.h, me, false)
    if (college == null) return

    local members = [], own = 0
    for (local i = 0; i < college.cardinalCount; i++) {
        local member = college.cardinal(i)
        if (member == null) continue
        local character = member.character, mine = member.factionId == me.id
        local faction = member.factionId >= 0 ? ::game.faction(member.factionId) : null
        local factionName = fname(faction)
        if (mine) own++
        members.append({
            name = character == null ? "Cardinal name unavailable" : displayName(character.record, character.record.fullName),
            faction = displayName(faction, factionName == null ? "Faction unavailable" : factionName),
            mine = mine, candidate = college.inElection && member.isPreferati
        })
    }
    members.sort(function(left, right) {
        if (left.mine != right.mine) return left.mine ? -1 : 1
        if (left.candidate != right.candidate) return left.candidate ? -1 : 1
        local order = left.faction <=> right.faction
        return order != 0 ? order : left.name <=> right.name
    })

    local x = a.x + 332, w = a.w - 332
    k.label("College of Cardinals", x, a.y, w, 33, 23, k.C.gold, -1, true)
    local summary = college.cardinalCount + " of " + college.maxCardinals + " seats filled   |   " + own + " from your faction"
    k.label(summary, x, a.y + 37, w, 25, 16, k.C.muted, -1)
    if (college.inElection) k.para("Cast your faction's votes from the Papal Election notice in the campaign message list.",
        x, a.y + 67, w, 34, 14, k.C.warn)
    if (members.len() == 0) k.label("No cardinals currently hold office.", x, a.y + 105, w, 32, 16, k.C.muted, -1)
    local top = a.y + 105, h = a.h - 105, rowH = 58
    local first = k.scrolled("papal_cardinals", x, top, w, h, members.len(), rowH)
    for (local index = first; index < members.len() && (index - first + 1) * rowH <= h; index++) {
        local m = members[index], y = top + (index - first) * rowH, rw = w - 34
        local hit = k.hover(x, y, rw, rowH - 6, m.name + " - " + m.faction)
        k.card(x, y, rw, rowH - 6, m.mine || hit.hovered)
        k.label(m.name, x + 14, y + 3, rw - 167, 26, 17, k.C.body, -1, true)
        k.label(m.faction, x + 14, y + 29, rw - 28, 20, 14, k.C.muted, -1)
        if (m.mine || m.candidate)
            k.label(m.candidate ? "Papal candidate" : "Your faction", x + rw - 154, y + 4, 139, 25, 14, k.C.gold, 1)
    }
}
local function drawFaithTab(a, me) {
    local k = K(), x = a.x, y = a.y, w = a.w, h = a.h
    local myFaith = faithOf(me)
    local d = (myFaith != null && myFaith in FAITHS) ? FAITHS[myFaith] : null
    local fnm = S((myFaith != null && (myFaith in FAITH_NAME)) ? FAITH_NAME[myFaith] : myFaith)
    // The Catholic page reads the native Papacy. Other faiths retain their own offices and favour.
    if (myFaith == "catholic") drawPapalStatus(x, y, 300, h, me, true)
    else {
        k.card(x, y, 300, h)
        k.image(k.faithIcon(myFaith), x + 86, y + 18, 128, 128)
        k.label(fnm, x, y + 152, 300, 34, 24, k.C.gold, 0, true)
        if (d == null) { k.para("Your faith keeps no leader's seat, so it has no favour to win or lose.", x + 20, y + 196, 260, 80, 14, k.C.muted); return }
    }
    local l = leaderOf(myFaith), s = store()
    local seat = (myFaith in s.leaders) ? s.leaders[myFaith].seat : null
    local amLeader = l != null && fname(l) == fname(me)
    if (myFaith != "catholic") {
        k.label(d.title, x, y + 188, 300, 24, 16, k.C.body, 0)
        k.label(l == null ? "The seat stands vacant" : (fname(l) + ", at " + regionLabel(seat)), x, y + 210, 300, 22, 14, k.C.muted, 0)
        k.rule(x + 30, y + 240, 240)
        local fv = favour(me), lv = favourLevel(fv)
        if (amLeader) {
            k.label("You hold the office.", x, y + 262, 300, 26, 17, k.C.gold, 0, true)
            k.para("The faithful answer your call to holy war. Your leader carries the title of " + d.title + ".", x + 24, y + 296, 252, 80, 13, k.C.muted)
        } else {
            k.label("Favour with the " + d.title, x, y + 258, 300, 22, 14, k.C.muted, 0)
            k.bar(x + 30, y + 284, 240, 22, fv / 10.0, favourCol(lv))
            k.hover(x + 30, y + 284, 240, 22, "Favour " + fv + " of 10. Joining and winning holy wars raise it; failing lowers it; war on the " + d.title + " costs 3.")
            k.label(fv + " / 10  " + FAVOUR_WORD[lv], x, y + 310, 300, 26, 17, favourCol(lv), 0, true)
            if (l != null) {
                local can = money(me) >= CFG.donateCost && fv < 10
                if (k.button("Send gifts  (" + CFG.donateCost + " florins)", x + 30, y + 350, 240, 34, can,
                        can ? "+1 favour with the " + d.title : (fv >= 10 ? "Your favour is already full." : "Your treasury cannot spare " + CFG.donateCost + " florins.")))
                    act(function() { addMoney(me, -CFG.donateCost); addFavour(me, 1); news(fname(me) + " sends gifts to the " + d.title + ".") })
            }
        }
    }
    // right column: seats, holy cities, and the leader's call
    local rx = x + 320, rw = w - 320, cw = (rw - 20) / 3
    k.text("Seats of the " + d.title, rx, y, 17, k.C.gold, true)
    local cx = rx, cy = y + 28
    foreach (r in d.seats) {
        local o = regionOwner(r), held = o != null && faithOf(o) == myFaith
        k.card(cx, cy, cw, 50)
        k.label(regionLabel(r), cx + 10, cy + 4, cw - 20, 24, 15, held ? k.C.body : k.C.muted, -1)
        k.label(S(fname(o)), cx + 10, cy + 26, cw - 20, 20, 12, held ? k.C.good : k.C.bad, -1)
        cx += cw + 10; if (cx + cw > rx + rw) { cx = rx; cy += 58 }
    }
    if (cx != rx) cy += 58
    k.text("Holy cities", rx, cy + 6, 17, k.C.gold, true)
    cx = rx; cy += 34
    foreach (r in d.holy) {
        local o = regionOwner(r), held = o != null && faithOf(o) == myFaith
        k.card(cx, cy, cw, 50)
        k.label(regionLabel(r), cx + 10, cy + 4, cw - 20, 24, 15, held ? k.C.body : k.C.muted, -1)
        local owner = (o == null) ? "Unheld" : fname(o)
        local religion = faithOf(o)
        if (!held && religion != null) owner += "  (" + S((religion in FAITH_NAME) ? FAITH_NAME[religion] : religion) + ")"
        k.hover(cx, cy, cw, 50, regionLabel(r) + " - " + owner)
        k.label(owner, cx + 10, cy + 26, cw - 20, 20, 13, held ? k.C.good : k.C.muted, -1)
        cx += cw + 10; if (cx + cw > rx + rw) { cx = rx; cy += 58 }
    }
    if (cx != rx) cy += 58
    cy += 10
    k.rule(rx, cy, rw); cy += 22
    local kind = warKind(myFaith)
    if (kind == "none") { k.para("The " + FAITH_NAME[myFaith] + " calls no holy wars. Its strength is the community and the protection of rulers.", rx, cy, rw, 60, 14, k.C.muted); return }
    if (d.rawin("native")) { k.para("Holy wars of this faith are the game's own " + (d.native == "crusade" ? "Crusades, called by the Pope." : "Jihads, called by imams."), rx, cy, rw, 60, 14, k.C.muted); return }
    if (!amLeader) { k.para("Only the " + d.title + " may call " + (kind == "flower" ? "a Flower War" : (kind == "mandate" ? "the Mandate of Heaven" : "a holy war")) + ". When one is called, you may join it from the Holy Wars page.", rx, cy, rw, 60, 14, k.C.muted); return }
    local war = warFor(myFaith)
    if (war != null) { k.para("Your holy war for " + regionLabel(war.target) + " runs " + (war.end - dlva_faiths_turn()) + " more turns.", rx, cy, rw, 60, 15, k.C.body); return }
    local cd = (myFaith in s.cooldown) ? s.cooldown[myFaith] - dlva_faiths_turn() : 0
    if (cd > 0) { k.para("The faithful need " + cd + " more turns before another holy war.", rx, cy, rw, 60, 15, k.C.muted); return }
    k.text(kind == "flower" ? "Call a Flower War on" : (kind == "mandate" ? "Claim the Mandate of Heaven over" : "Call a holy war on"), rx, cy, 17, k.C.gold, true); cy += 30
    local targets = ui.targets
    if (targets == null || ui.targetsFaith != myFaith || ui.targetsTurn != dlva_faiths_turn()) { targets = targetsFor(myFaith); ui.targets = targets; ui.targetsFaith = myFaith; ui.targetsTurn = dlva_faiths_turn() }
    if (targets.len() == 0) { k.para(kind == "holy" ? "Every holy city is in faithful hands." : "No foreign city lies near your seat.", rx, cy, rw, 40, 14, k.C.muted); return }
    local rowH = 44, listH = y + h - cy
    local first = k.scrolled("faith_targets", rx, cy, rw, listH, targets.len(), rowH)
    for (local i = first; i < targets.len() && (i - first + 1) * rowH <= listH; i++) {
        local r = targets[i], yy = cy + (i - first) * rowH
        local hit = k.hover(rx, yy, rw - 34, rowH - 6, null)
        k.card(rx, yy, rw - 34, rowH - 6, hit.hovered)
        k.label(regionLabel(r), rx + 12, yy + 1, rw - 178, 20, 15, k.C.body, -1)
        k.label("Held by " + S(fname(regionOwner(r))), rx + 12, yy + 20, rw - 178, 16, 13, k.C.muted, -1)
        if (k.button("Declare", rx + rw - 34 - 120, yy + 4, 110, rowH - 14, true, "Call the faithful to take " + regionLabel(r), false, r))
            act(function() { dlva_faiths_declare(myFaith, r, me) })
    }
}
local function drawCouncilTab(a, me) {
    local k = K(), x = a.x, y = a.y, w = a.w, h = a.h, s = store()
    local faith = faithOf(me)
    if (faith == null || !(faith in FAITHS)) { k.para("Your faith keeps no council.", x, y, w, 40, 15, k.C.muted); return }
    local d = FAITHS[faith]
    if (d.rawin("native")) {
        k.para("Jihads are called by your imams.", x, y, w, 60, 15, k.C.muted)
        return
    }
    local c = councilState(faith), l = leaderOf(faith), t = dlva_faiths_turn()
    // left: the body and the office
    k.card(x, y, 320, h)
    k.image(k.faithIcon(faith), x + 110, y + 16, 100, 100)
    k.label(councilName(faith), x, y + 122, 320, 30, 20, k.C.gold, 0, true)
    k.label("elects the " + d.title, x, y + 152, 320, 22, 14, k.C.muted, 0)
    k.rule(x + 30, y + 182, 260)
    local yy = y + 196
    if (faithFactions(faith).len() == 0) {
        k.label("No state keeps this faith.", x, yy, 320, 24, 15, k.C.body, 0); yy += 30
        k.para(c.protector == null ? "The " + d.title + " has no protector." :
            "The " + d.title + " lives under the protection of " + c.protector + ", who draws a tribute of " + CFG.tribute + " florins every " + CFG.tributeEvery + " turns.",
            x + 20, yy, 280, 90, 13, k.C.muted)
        return
    }
    k.label(d.title + ": " + (l == null ? "vacant" : fname(l)), x, yy, 320, 24, 16, k.C.body, 0); yy += 28
    local left = c.next - t
    k.label(c.last < 0 ? "No election held yet" : "Elected turn " + c.last + " (" + c.reason + ")", x, yy, 320, 22, 12, k.C.muted, 0); yy += 24
    k.label("Next election in " + (left < 0 ? 0 : left) + " turns", x, yy, 320, 22, 14, k.C.body, 0); yy += 32
    local ev = electorVotes(me, faith)
    k.label("Your electors", x, yy, 320, 22, 14, k.C.gold, 0, true); yy += 26
    k.para(ev.priests > 0 ? ev.priests + " priests casting " + ev.votes + " votes. Piety counts; priests at a seat or holy city vote twice."
        : "You have no priests to vote. Your holdings and favour count for " + ev.votes + " votes. Train priests to weigh more.", x + 20, yy, 280, 70, 13, k.C.muted)
    yy += 74
    local sch = schisms()
    if (faith in sch) { k.para("Schism: " + sch[faith].backer + " backs a rival " + d.title + " (since turn " + sch[faith].since + ").", x + 20, yy, 280, 40, 13, k.C.warn); yy += 40 }
    if (d.rawin("confirm")) k.para("The Emperor at " + regionLabel(d.confirm) + " confirms one of the three names that lead the vote.", x + 20, yy, 280, 60, 12, k.C.muted)
    // right: projected vote and backing
    local rx = x + 340, rw = w - 340
    if (ui.proj == null || ui.projFaith != faith || ui.projTurn != t) { ui.proj = tallyElection(faith); ui.projFaith = faith; ui.projTurn = t }
    local backing = (faith in s.backing) ? s.backing[faith] : null
    k.text("The vote if held today", rx, y, 17, k.C.gold, true)
    local total = 0; foreach (r in ui.proj) total += r.votes
    local rowH = 52, top = y + 30, listH = h - 120
    local first = k.scrolled("council_vote", rx, top, rw, listH, ui.proj.len(), rowH)
    for (local i = first; i < ui.proj.len() && (i - first + 1) * rowH <= listH; i++) {
        local r = ui.proj[i], cy = top + (i - first) * rowH, cw = rw - 34
        local isMe = r.name == fname(me), backed = backing == r.name || (backing == null && isMe)
        k.card(rx, cy, cw, rowH - 8, backed)
        k.label(r.name + (isMe ? "  (you)" : ""), rx + 12, cy, 260, rowH - 8, 15, isMe ? k.C.gold : k.C.body, -1)
        k.bar(rx + 280, cy + 14, cw - 440, 16, total > 0 ? r.votes.tofloat() / total : 0.0, k.C.gold)
        k.label(r.votes + "", rx + cw - 150, cy, 40, rowH - 8, 14, k.C.body, 1)
        if (!backed && k.button(isMe ? "Stand" : "Back", rx + cw - 100, cy + 6, 90, rowH - 20, true,
                isMe ? "Put yourself forward; your electors vote for you." : "Your electors vote for " + r.name + ". Backing the winner raises your favour.", false, r.name))
            act(function() { s.backing[faith] <- r.name; ui.projTurn = -1 })
    }
    if (ui.proj.len() == 0) k.para("No candidate holds a seat or holy city.", rx, top, rw, 40, 14, k.C.muted)
    k.para("Candidates are the faith's states holding a seat or holy city. Every state of the faith votes; the AI backs itself or the strongest seat holder.",
        rx, y + h - 80, rw, 70, 12, k.C.muted)
}
local function drawWarsTab(a, me) {
    local k = K(), x = a.x, y = a.y, w = a.w, h = a.h, s = store()
    local cards = []
    try {
        local world = ::Campaign.current()
        foreach (native in [{ name = "Crusade", war = world.crusade }, { name = "Jihad", war = world.jihad }]) {
            if (native.war == null || native.war.target == null) continue
            local target = native.war.target
            cards.append({ engine = native.name, target = displayName(target, target.name), text = "Select a general to join from the native campaign controls." })
        }
    } catch (e) {}
    foreach (faith in FAITH_ORDER) { local wr = warFor(faith); if (wr != null) cards.append({ faith = faith, war = wr }) }
    local listW = w - 320
    k.text("Holy wars", x, y, 18, k.C.gold, true)
    if (cards.len() == 0) k.para("No holy war is running. The faiths keep an uneasy peace, for now.", x, y + 34, listW, 40, 15, k.C.muted)
    local rowH = 118, top = y + 32, listH = h - 32
    local first = k.scrolled("faith_wars", x, top, listW, listH, cards.len(), rowH)
    for (local i = first; i < cards.len() && (i - first + 1) * rowH <= listH; i++) {
        local c = cards[i], cy = top + (i - first) * rowH, cw = listW - 34
        k.card(x, cy, cw, rowH - 10)
        if ("engine" in c) {
            k.image(c.engine == "Crusade" ? "faith_catholic" : "faith_islam", x + 12, cy + 14, 80, 80)
            k.label(c.engine + " for " + c.target, x + 108, cy + 10, cw - 120, 30, 20, k.C.gold, -1, true)
            k.para(c.text, x + 108, cy + 44, cw - 120, 50, 14, k.C.muted)
            continue
        }
        local faith = c.faith, wr = c.war
        k.image(k.faithIcon(faith), x + 12, cy + 14, 80, 80)
        local wk = ("kind" in wr) ? wr.kind : "holy"
        k.label((wk == "flower" ? "Flower War on " + S(wr.owner) : (wk == "mandate" ? "Mandate of Heaven: " + regionLabel(wr.target) : FAITH_NAME[faith] + " for " + regionLabel(wr.target))), x + 108, cy + 8, cw - 226, 30, 19, k.C.gold, -1, true)
        local left = wr.end - dlva_faiths_turn()
        k.label(left + " turns left", x + cw - 110, cy + 8, 98, 30, 14, left <= 3 ? k.C.warn : k.C.muted, 1)
        k.label("Held by " + S(fname(regionOwner(wr.target))) + ".  Called by " + wr.declarer + ".", x + 108, cy + 38, cw - 120, 22, 13, k.C.body, -1)
        local names = []; foreach (n, _ in wr.participants) names.append(n)
        k.para("Joined: " + (names.len() == 0 ? "none yet" : join(names, ", ")), x + 108, cy + 62, cw - 260, 40, 12, k.C.muted)
        local mine = faithOf(me) == faith, joined = fname(me) in wr.participants
        if (mine && !joined && k.button("Join", x + cw - 140, cy + 64, 126, 34, true, "Take up the holy war. Winning raises your favour.", false, faith + "|" + wr.target))
            act(function() { dlva_faiths_join(faith, me) })
        if (mine && joined && fname(me) != wr.declarer && k.button("Abandon", x + cw - 140, cy + 64, 126, 34, true, "Leave the holy war. Your favour falls.", false, faith + "|" + wr.target))
            act(function() { dlva_faiths_leave(faith, me) })
    }
    // chronicle
    local nx = x + listW + 16, nw = 304
    k.card(nx, y, nw, h)
    k.label("Chronicle", nx, y + 8, nw, 30, 18, k.C.gold, 0, true)
    k.rule(nx + 20, y + 40, nw - 40)
    k.feed("faith_news", s.news, nx + 12, y + 60, nw - 24, h - 72)
}
local function drawWorldTab(a, me) {
    local k = K(), x = a.x, y = a.y, w = a.w, h = a.h, s = store()
    local mine = faithOf(me)
    local cols = 3, gap = 10, cw = (w - gap * (cols - 1)) / cols, ch = 84
    foreach (i, faith in FAITH_ORDER) {
        local d = FAITHS[faith], l = leaderOf(faith)
        local seat = (faith in s.leaders) ? s.leaders[faith].seat : null
        local cx = x + (i % cols) * (cw + gap), cy = y + (i / cols) * (ch + gap)
        if (cy + ch > y + h) break
        local war = warFor(faith)
        local c = d.rawin("native") ? null : councilState(faith)
        local who = l != null ? fname(l) : ((c != null && c.protector != null) ? "under " + c.protector : "vacant")
        local hit = k.hover(cx, cy, cw, ch, d.title + " - " + who + (seat == null ? "." : ", at " + regionLabel(seat) + ".") +
            (war != null ? " Holy war running for " + regionLabel(war.target) + "." : ""))
        k.card(cx, cy, cw, ch, hit.hovered || faith == mine)
        k.image(k.faithIcon(faith), cx + 10, cy + 10, 64, 64)
        k.label(FAITH_NAME[faith], cx + 84, cy + 6, cw - (war != null ? 130 : 92), 24, 16, faith == mine ? k.C.gold : k.C.body, -1, true)
        k.label(d.title + ": " + who, cx + 84, cy + 32, cw - 92, 22, 13, l == null ? k.C.dim : k.C.body, -1)
        k.label(seat == null ? (councilName(faith) == null ? "no seat held" : councilName(faith)) : "at " + regionLabel(seat), cx + 84, cy + 54, cw - 92, 20, 12, k.C.muted, -1)
        if (war != null) k.image("tab_faiths", cx + cw - 40, cy + 8, 32, 32)
    }
}
local function drawScreen(a) {
    local k = K()
    local me = playerFaction()
    if (me == null) { k.label("No player faction.", a.x, a.y, a.w, 30, 15, k.C.muted, -1); return }
    local catholic = faithOf(me) == "catholic"
    local got = k.tabRow(["Your Faith", catholic ? "The Papacy" : "Council", "Holy Wars", "World"], a.x, a.y, ui.tab, 180, 34,
        ["Your faith, its leader and your standing", catholic ? "The Pope and the College of Cardinals" :
            "The body that elects your faith's leader, and your vote", "Holy wars running now, and the chronicle", "Every faith and who leads it"])
    if (got >= 0) act(function() { ui.tab = got })
    local b = { x = a.x, y = a.y + 50, w = a.w, h = a.h - 50 }
    if (ui.tab == 0) drawFaithTab(b, me)
    else if (ui.tab == 1) {
        if (catholic) drawPapalTab(b, me)
        else drawCouncilTab(b, me)
    }
    else if (ui.tab == 2) drawWarsTab(b, me)
    else drawWorldTab(b, me)
}
try {
    ::dlvaUI.kit.register({ id = "faiths", name = "Faiths", title = "Faiths of the World", subtitle = "Religious leaders, holy cities, and holy wars", order = 1, icon = "tab_faiths",
        tip = "Faiths: your faith, its leader, favour and holy wars", draw = drawScreen })
} catch (e) { log("panel kit unavailable: " + e) }

// ---------------------------------------------------------------- console helpers
function dlva_faiths_toggle() { try { return ::dlvaUI.kit.toggle("faiths") } catch (e) { return false } }
function dlva_faiths_probe() {
    local me = playerFaction()
    log("player " + S(fname(me)) + " faith " + S(faithOf(me)) + " money " + S(money(me)) + " turn " + S(dlva_faiths_turn()))
    foreach (faith in FAITH_ORDER) {
        foreach (r in FAITHS[faith].seats) { local o = regionOwner(r); log(faith + " seat " + r + " -> " + (regionByName(r) == null ? "REGION NOT FOUND" : S(fname(o)) + " (" + S(faithOf(o)) + ")")) }
    }
    onTurn()
    return "see system.log.txt"
}
function dlva_faiths_force_turn() { store().lastTurn = -1; onTurn() }
log("loaded")
