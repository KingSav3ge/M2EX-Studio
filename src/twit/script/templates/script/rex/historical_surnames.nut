// ============================================================================
// historical_surnames.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Once at a new campaign, writes historical surnames back through characterRecord.lastName for
// characters the engine renamed when descr_strat linked them to a father.
//
// SETTINGS
//   NAMES rows [faction, label after engine rename, age at start, surname key]. Keys must exist in
//   descr_names / names text.
//
// family names - Deceased Characters Sur-Nicknames, and every child the engine renamed.
//
// When descr_strat links a child to a father, the engine renames the child to "first name +
// father's surname". Dead ancestors also carry their ruling dynasty's surname in descr_strat,
// so the family lines load. Once, at the start of a new 1180 campaign, this module writes each
// character's historical surname back through characterRecord.lastName. The engine re-spells
// the name and saves it, so a loaded game is left alone (its labels no longer match).
// Log lines start with "[FAMNAMES]". Console: sq ::dlva_family_names_run(true) re-runs it.
// ============================================================================

local PREFIX = "[FAMNAMES] "
local function log(m) { println(PREFIX + m) }

// faction, label after the engine's rename, age at the start, historical surname key
local NAMES = [
    ["antioch", "Bohemond the_Stammerer", 8, "of_Antioch"],
    ["antioch", "Raymond the_Stammerer", 11, "of_Antioch"],
    // Add your own rows in the same shape.
]

local function get(o, k) { if (o == null) return null; try { local v = o[k]; return v } catch (e) {} return null }
// M2EX has no root campaign table; the campaign is ::Campaign.current().
local function turn_now() {
    try { local c = ::Campaign.current(); if (c != null && c.isOpen) return c.turnNumber.tointeger() } catch (e) {}
    return -1
}
local function year_now() {
    try { local c = ::Campaign.current(); if (c != null && c.isOpen) return c.year.tointeger() } catch (e) {}
    return -1
}
// Factions are found through ::game.faction(i), then Campaign.current().factionByOrder(i), and records
// are collected every way the engine may expose them: record lists, characters' records, and the family tree
// walked from the leader and heir (father, spouse, children).
local function is_fn(v) { local t = typeof v; return t == "function" || t == "native function" }
local function call0(o, k) { local v = get(o, k); if (v == null) return null; if (is_fn(v)) { try { return v.call(o) } catch (e) { return null } } return v }
local function call1(o, k, i) { local v = get(o, k); if (v == null || !is_fn(v)) return null; try { return v.call(o, i) } catch (e) {} return null }
local function int_of(v) { if (v == null) return null; try { return v.tointeger() } catch (e) {} return null }
local function str_of(v) { if (v == null) return "null"; try { return v.tostring() } catch (e) {} return "(" + typeof v + ")" }
local function count_of(o, keys) {
    foreach (k in keys) { local v = call0(o, k); if (v != null) { try { return [k, v.tointeger()] } catch (e) {} } }
    return null
}
local function each_faction(fn) {
    try {
        local n = ::game.factionCount()
        if (n != null && n > 0) { for (local i = 0; i < n; i++) { local f = ::game.faction(i); if (f != null) fn(f) } return "game.faction x" + n }
    } catch (e) {}
    try {
        local c = ::Campaign.current()
        if (c != null) {
            local n = c.factionCount
            if (n != null && n > 0) { for (local i = 0; i < n; i++) { local f = c.factionByOrder(i); if (f != null) fn(f) } return "Campaign.factionByOrder x" + n }
        }
    } catch (e) {}
    return "no faction list"
}
local function keys_of(o) {
    local out = []
    try { foreach (k, v in o) out.append(k.tostring()) } catch (e) {}
    if (out.len() == 0) { try { foreach (k, v in o.getclass()) out.append(k.tostring()) } catch (e) {} }
    return out
}
local function interesting(o) {
    local out = ""
    foreach (k in keys_of(o)) {
        local l = k.tolower()
        if (l.indexof("char") != null || l.indexof("record") != null || l.indexof("famil") != null || l.indexof("child") != null || l.indexof("heir") != null || l.indexof("leader") != null || l.indexof("name") != null) out += k + " "
    }
    return out
}
local function rec_of(x) {
    if (x == null) return null
    foreach (k in ["record", "characterRecord", "charRecord"]) { local r = get(x, k); if (r != null) return r }
    return x
}
local function records_of(f) {
    local out = [], ids = {}, how = []
    local function add(r) {
        r = rec_of(r)
        if (r == null) return false
        local key = null
        try { key = r.tostring() } catch (e) {}
        if (key != null && key in ids) return false
        if (key != null) ids[key] <- true
        out.append(r); return true
    }
    // 1. record lists on the faction
    foreach (pair in [["characterRecordNum", "getCharacterRecord"], ["characterRecordCount", "characterRecord"], ["numOfCharacterRecords", "characterRecord"],
                      ["characterRecordNum", "characterRecord"], ["recordCount", "record"], ["characterRecordsNum", "getCharacterRecord"]]) {
        local n = call0(f, pair[0]); if (n == null) continue
        local got = 0
        try { for (local i = 0; i < n.tointeger(); i++) if (add(call1(f, pair[1], i))) got++ } catch (e) {}
        if (got > 0) how.append(pair[0] + "/" + pair[1] + ":" + got)
    }
    foreach (k in ["characterRecords", "records", "familyMembers"]) {
        local arr = get(f, k); if (arr == null) continue
        local got = 0
        try { foreach (r in arr) if (add(r)) got++ } catch (e) {}
        if (got > 0) how.append(k + ":" + got)
    }
    // 2. characters on the map, through their records
    foreach (pair in [["characterCount", "character"], ["characterNum", "getCharacter"], ["numOfCharacters", "character"], ["characterNum", "character"]]) {
        local n = call0(f, pair[0]); if (n == null) continue
        local got = 0
        try { for (local i = 0; i < n.tointeger(); i++) if (add(call1(f, pair[1], i))) got++ } catch (e) {}
        if (got > 0) how.append(pair[0] + "/" + pair[1] + ":" + got)
    }
    foreach (k in ["characters"]) {
        local arr = get(f, k); if (arr == null) continue
        local got = 0
        try { foreach (c in arr) if (add(c)) got++ } catch (e) {}
        if (got > 0) how.append(k + ":" + got)
    }
    // 3. the family tree, walked from the leader and heir
    local queue = []
    foreach (k in ["leader", "heir"]) { local r = rec_of(get(f, k)); if (r != null) queue.append(r) }
    local walked = 0, guard = 0
    while (queue.len() > 0 && guard < 400) {
        guard++
        local r = queue.remove(0)
        if (add(r)) walked++
        foreach (k in ["father", "spouse", "wife", "mother"]) {
            local x = rec_of(get(r, k)); if (x == null) continue
            local key = null; try { key = x.tostring() } catch (e) {}
            if (key == null || !(key in ids)) queue.append(x)
        }
        local n = count_of(r, ["childrenNum", "childNum", "numOfChildren", "childCount", "childrenCount"])
        if (n != null) {
            for (local i = 0; i < n[1]; i++) {
                local x = null
                foreach (g in ["getChild", "child", "children"]) { x = call1(r, g, i); if (x != null) break }
                if (x == null) { try { x = r.children[i] } catch (e) {} }
                x = rec_of(x)
                if (x == null) continue
                local key = null; try { key = x.tostring() } catch (e) {}
                if (key == null || !(key in ids)) queue.append(x)
            }
        } else {
            try { foreach (x in r.children) { local y = rec_of(x); if (y != null) queue.append(y) } } catch (e) {}
        }
    }
    if (walked > 0) how.append("family tree:" + walked)
    return [out, how]
}
local function trim(s) {
    if (s == null) return ""
    s = s.tostring()
    local a = 0, b = s.len()
    while (a < b && (s[a] == 32 || s[a] == 9)) a++
    while (b > a && (s[b - 1] == 32 || s[b - 1] == 9)) b--
    return s.slice(a, b)
}

// record.label can be empty, so match on
// every name field the engine may expose, with '_' read as a space, and log what the first record shows.
local FIELDS = ["label", "fullName", "displayName", "localizedName", "name"]
local function norm(s) {
    s = trim(s)
    local out = ""
    foreach (c in s) out += (c == 95 ? " " : c.tochar())
    return out.tolower()
}
local function names_of(r) {
    local out = []
    foreach (k in FIELDS) { local v = get(r, k); if (v != null && trim(v) != "") out.append(norm(v)) }
    foreach (k in ["shortName", "firstName"]) {
        local a = get(r, k), b = get(r, "lastName")
        if (a != null && b != null) out.append(norm(trim(a) + " " + trim(b)))
    }
    return out
}
local function matches(r, want) {
    local w = norm(want), ws = " " + w
    foreach (n in names_of(r)) {
        if (n == w) return true
        if (n.len() > ws.len() && n.slice(n.len() - ws.len()) == ws) return true
    }
    return false
}
local seen = { shown = false, keys = false }
local function show(r, fname) {
    if (seen.shown) return
    seen.shown = true
    local line = ""
    foreach (k in ["label", "fullName", "displayName", "localizedName", "name", "shortName", "firstName", "lastName", "age"]) {
        local v = get(r, k); line += k + "=" + str_of(v) + "; "
    }
    log("first record of " + fname + ": " + line)
}

function dlva_family_names_run(force = false) {
    local turn = turn_now(), year = year_now()
    if (!force && !(turn >= 0 && turn <= 1 && year >= 0 && year <= 1181)) { log("not the start of a new campaign (turn " + turn + ", year " + year + "); nothing to do"); return 0 }
    local done = 0, missed = 0, byFac = {}
    foreach (row in NAMES) {
        if (!(row[0] in byFac)) byFac[row[0]] <- []
        byFac[row[0]].append(row)
    }
    local facs = {}, firstFac = { f = null }
    local via = each_faction(function(f) {
        local n = null
        try { n = f.name } catch (e) {}
        if (n == null) n = call0(f, "getName")
        if (n != null) facs[n.tostring()] <- f
        if (firstFac.f == null) firstFac.f = f
    })
    log("factions found: " + facs.len() + " (" + via + ")")
    try { if (firstFac.f != null) log("faction fields: " + interesting(firstFac.f)) } catch (e) { log("error listing faction fields: " + e) }
    local diag = { shown = false }
    foreach (fname, rows in byFac) {
        local f = (fname in facs) ? facs[fname] : null
        if (f == null) { if (missed < 5) log("faction not found: " + fname); missed += rows.len(); continue }
        try {
            local got = records_of(f), recs = got[0]
            if (!diag.shown) { diag.shown = true; log(fname + ": " + recs.len() + " records via " + (got[1].len() ? got[1].reduce(@(a, b) a + ", " + b) : "nothing")) }
            if (recs.len() > 0) { show(recs[0], fname); if (!seen.keys) { seen.keys = true; log("record fields: " + interesting(recs[0])) } }
            foreach (row in rows) {
                local hit = null
                foreach (r in recs) {
                    if (!matches(r, row[1])) continue
                    local a = int_of(get(r, "age"))
                    if (a != null && a != row[2]) continue
                    hit = r; break
                }
                if (hit == null) { if (missed < 5) log("not found: " + fname + " " + row[1] + " age " + row[2] + " (" + recs.len() + " records)"); missed++; continue }
                try { hit.lastName = row[3]; done++ } catch (e) { log("could not rename " + row[1] + " (" + fname + "): " + e); missed++ }
            }
        } catch (e) { if (missed < 5) log("error in " + fname + ": " + e); missed += rows.len() }
    }
    log("restored " + done + " historical surnames; " + missed + " not found (already restored, or a loaded game)")
    return done
}
::dlva_family_names_run <- dlva_family_names_run

try { dlva_family_names_run() } catch (e) { log("stopped on an error: " + e) }
// Also on the first campaign map, in case the campaign is not open yet when modules load.
try { ::events.on("campaignMapLoaded", function(...) { try { dlva_family_names_run() } catch (e) { log("stopped on an error: " + e) } }) } catch (e) {}
