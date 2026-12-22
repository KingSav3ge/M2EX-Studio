// ============================================================================
// ai_personalities.nut (REX set)
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Living AI personalities: a behaviour vector summed from six layers (base type, world era, ambition,
// ruler temperament, trait quirks, mood drift) that drives production personas, betrayal tag,
// agent/region biases (aiTurn) and stance to every faction (calculateLtgd). Switches Faction.aiLabel
// mid-game.
//
// SETTINGS
//   DATA tables (types, ambitions, temperaments, trait/ancillary weights, faction profiles). Labels must
//   exist in descr_campaign_ai_db(_ex).xml. set_ai_personality only reaches faction ids 0-30, so ids 31+
//   go through aiLabel and emulated betrayal. The opening notes go to ::dlvaAgeNote, which only
//   opening_book.nut displays; without that file nothing is shown at the start.
//
// Living personalities. Every campaign a different world.
//
// It only acts inside one mod (it checks for one of its factions); change that check for your mod.
//
// A faction's behaviour is the sum of six layers, each a vector over the same knobs:
//   base type    the decision tree in its asc_* label (fixed)
//   era          world-wide winds, rolled at campaign start and every few decades
//   ambition     a national aim rolled per campaign, sometimes aimed at a named realm;
//                it can shift after crushing losses, great conquests or excommunication
//   temperament  the ruler's character, picked at every succession
//   quirks       the traits the ruler actually holds, including Hates*/Fears* a realm or faith
//   mood         drift inside a reign: victories, defeats, conquests, losses, the ban, the treasury
// The sum drives the production personas, the betrayal tag, agent and region biases (aiTurn)
// and the stance towards every other faction (calculateLtgd). Ambitions, temperaments and
// persona pairs that other factions already hold score lower, with hard caps.
//
// Saved in the campaign through event counters (dlva6_*).
// Console:  sq ::dlva_reigns_list()   sq ::dlva_reigns_show("france")   sq ::dlva_reigns_reroll("france")
//           sq ::dlva_reigns_probe(i) (troop persona index test)
// Log lines start with "[REIGN]".
//
// NEEDS
//   ::dlvaRex (00_core.nut)
//
// REX SET
//   Rome has no campaign-AI labels, so a switch of type changes only the production personas.
//   Faith families, rel:<faith> eras and Hates/Fears-faith quirks key on the realm's faith: its
//   strongest belief where the mod has beliefs (descr_beliefs.txt), else its culture name.
//   Rulers have no chivalry, dread, piety or authority on Rome: influence stands in for authority.
//   Gains and losses are the change in towns held (Rome keeps no captured/lost counters).
// ============================================================================

local PREFIX = "[REIGN] "
local function rg_log(m) { println(PREFIX + m) }

local USE_EXTRA_TROOP_PERSONAS = false   // 14 extra names; turn on after running the probe
local SHOW_MESSAGES = true               // succession, ambition and era scrolls for the player
local DATA = {
    "ambitions": {
        "balance_of_power": {
   "aff": {
    "commune": 0.4,
    "imperial": 0.2
   },
   "name": "Keep any one power from rising",
   "target": "",
   "vec": {
    "diplo": 0.8,
    "oppo": 0.6,
    "spy": 0.6
   }
  },
        "colonisation": {
   "aff": {
    "small": 0.2,
    "steppe": 0.2
   },
   "name": "Settle new lands",
   "target": "",
   "vec": {
    "aggr": 0.3,
    "grow": 1.3,
    "mass": 0.4
   }
  },
        // Add your own rows in the same shape.
    },
    "ancs": {
        "Al-Battar": {
   "rel": null,
   "v": {
    "aggr": 0.48,
    "bureau": 0.15,
    "elite": 0.1,
    "holy": 0.15,
    "piety": 0.25,
    "prie": 0.1
   }
  },
        "BRoman_III_Army": {
   "rel": null,
   "v": {
    "aggr": 0.05,
    "mil": 0.05
   }
  },
        // Add your own rows in the same shape.
    },
    "base_vec": {
        "ascendant_monarchy": {
   "aggr": 0.4,
   "bureau": 0.5,
   "elite": 0.5,
   "oppo": 0.9
  },
        "baltic_crusader": {
   "aggr": 0.4,
   "elite": 0.6,
   "fort": 0.6,
   "holy": 1.0
  },
        "client_survivor": {
   "aggr": -0.6,
   "defend": 0.8,
   "depend": 1.2,
   "peace": 0.9
  },
        "communal_league": {
   "defend": 0.5,
   "diplo": 0.9,
   "fin": 0.5,
   "mass": 0.6,
   "trade": 0.8
  },
        "community": {
   "aggr": -0.9,
   "defend": 1.0,
   "mass": 0.8,
   "peace": 1.0
  },
        "crusader_state": {
   "defend": 1.0,
   "depend": 0.5,
   "elite": 0.8,
   "fort": 1.0,
   "holy": 1.2
  },
        "divided_realm": {
   "aggr": -0.4,
   "defend": 0.5,
   "peace": 0.6,
   "treach": 0.4
  },
        "dynastic_empire": {
   "bureau": 0.7,
   "defend": 0.7,
   "diplo": 0.6,
   "elite": 0.5
  },
        "embattled_empire": {
   "bureau": 0.8,
   "defend": 1.0,
   "diplo": 0.5,
   "fort": 0.6,
   "peace": 0.7
  },
        "expanding_commune": {
   "aggr": 0.4,
   "fin": 0.5,
   "mass": 0.5,
   "oppo": 0.5,
   "trade": 0.8
  },
        "frontier_sultanate": {
   "cav": 1.0,
   "holy": 0.7,
   "oppo": 0.5,
   "raid": 0.8
  },
        "golden_age_kingdom": {
   "aggr": 0.5,
   "craft": 0.7,
   "grow": 0.6,
   "holy": 0.5
  },
        "highland_defender": {
   "aggr": -0.4,
   "defend": 1.3,
   "fort": 1.0,
   "mass": 0.6
  },
        "imperial_fief": {
   "depend": 0.9,
   "diplo": 0.6,
   "elite": 0.4,
   "peace": 0.5
  },
        "imperial_overlord": {
   "aggr": 0.4,
   "bureau": 1.0,
   "dipl": 0.8,
   "diplo": 0.4,
   "elite": 0.6
  },
        "inward_realm": {
   "aggr": -0.8,
   "defend": 0.7,
   "grow": 0.6,
   "peace": 1.0
  },
        "jihad_sultanate": {
   "aggr": 0.7,
   "cav": 0.8,
   "holy": 1.1,
   "mil": 0.6
  },
        "maritime_republic": {
   "admi": 1.2,
   "fin": 1.0,
   "merc": 1.2,
   "naval": 1.3,
   "peace": 0.4,
   "raid": 0.6,
   "trade": 1.3
  },
        "norman_sea_power": {
   "admi": 0.8,
   "elite": 0.6,
   "naval": 1.0,
   "oppo": 0.8,
   "trade": 0.6
  },
        "opportunist": {
   "oppo": 1.3,
   "spy": 0.5,
   "treach": 0.6
  },
        "papal_arbiter": {
   "diplo": 1.0,
   "holy": 0.4,
   "peace": 0.5,
   "piety": 1.2,
   "prie": 1.5
  },
        "prestige_caliphate": {
   "bureau": 0.6,
   "diplo": 1.0,
   "peace": 0.6,
   "piety": 0.8
  },
        "reconquista_crown": {
   "aggr": 0.5,
   "elite": 0.6,
   "holy": 1.0,
   "mil": 0.5,
   "piety": 0.5
  },
        "reformist_caliphate": {
   "aggr": 0.5,
   "holy": 1.3,
   "piety": 0.8,
   "prie": 0.8
  },
        "restive_vassal": {
   "oppo": 1.0,
   "spy": 0.6,
   "treach": 1.0
  },
        "steppe_horde": {
   "aggr": 1.4,
   "cav": 1.4,
   "mil": 1.0,
   "peace": -0.6,
   "treach": 0.6
  },
        "steppe_raider": {
   "aggr": 0.6,
   "cav": 1.4,
   "peace": -0.4,
   "raid": 1.3,
   "treach": 0.8
  },
        "successor_remnant": {
   "aggr": -0.4,
   "defend": 0.8,
   "depend": 0.8,
   "venge": 0.6
  },
        "trade_republic": {
   "fin": 1.0,
   "merc": 1.3,
   "peace": 0.7,
   "raid": 0.3,
   "trade": 1.3
  },
        "tribute_state": {
   "aggr": 0.6,
   "mass": 0.8,
   "prie": 0.6,
   "raid": 1.0
  },
    },
    "caps": {
  "ambition_div": 36,
  "ambition_extra": 2,
  "noise": 1.2,
  "per_pair": 4,
  "soft": 0.3,
  "temperament_div": 44,
  "temperament_extra": 2
 },
    "compose": {
  "ambition": 0.9,
  "base_w": 0.6,
  "era": 0.5,
  "mood": 0.8,
  "quirks": 0.25,
  "temperament": 1.0
 },
    "econ_words": [
  "balanced",
  "religious",
  "trader",
  "comfortable",
  "bureaucrat",
  "craftsman",
  "sailor",
  "fortified"
 ],
    "era_turns": 60,
    "eras": [
        {
   "filter": "rel:catholic",
   "key": "crusade",
   "line": "The call to the cross rings through Christendom.",
   "name": "An Age of Crusade",
   "vec": {
    "aggr": 0.3,
    "elite": 0.4,
    "holy": 1.2
   }
  },
        {
   "filter": "rel:islam",
   "key": "jihad",
   "line": "Preachers rouse the faithful against the Franks.",
   "name": "An Age of Jihad",
   "vec": {
    "aggr": 0.3,
    "cav": 0.3,
    "holy": 1.2
   }
  },
        // Add your own rows in the same shape.
    ],
    "factions": {
        "abbasids": {
   "econ": "religious",
   "label": "asc_abbasids",
   "mil": "smith",
   "partners": [
    "ahmadilis",
    "ayyubids",
    "ghurids",
    "uyunids"
   ],
   "rivals": [
    "khuzestan"
   ],
   "tag": "steadfast",
   "type": "prestige_caliphate"
  },
        "abenaki_communities": {
   "econ": "comfortable",
   "label": "asc_dlva_abenaki",
   "mil": "mao",
   "nohorse": true,
   "partners": [],
   "rivals": [],
   "tag": "neutral",
   "type": "community"
  },
        // Add your own rows in the same shape.
    },
    "faiths": {
  "catholic": true,
  "heretic": true,
  "islam": true,
  "orthodox": true,
  "pagan": true,
  "spirit": true,
  "sun": true
 },
    "hates": {},
    "knobs": [
  "aggr",
  "holy",
  "venge",
  "oppo",
  "peace",
  "diplo",
  "depend",
  "defend",
  "raid",
  "treach",
  "piety",
  "trade",
  "craft",
  "comfort",
  "bureau",
  "naval",
  "fort",
  "cav",
  "elite",
  "mass",
  "spy",
  "assn",
  "dipl",
  "merc",
  "prie",
  "admi",
  "mil",
  "fin",
  "cult",
  "grow"
 ],
    "moods": {
  "bankrupt": {
   "name": "bankrupt",
   "vec": {
    "elite": -0.6,
    "fin": 1.0,
    "mass": 0.6,
    "peace": 0.8,
    "raid": 0.6
   }
  },
  "beleaguered": {
   "name": "beset by enemies",
   "vec": {
    "defend": 0.8,
    "diplo": 0.6,
    "peace": 1.0
   }
  },
  "excommunicated": {
   "name": "under the ban of the Church",
   "vec": {
    "piety": -0.5,
    "treach": 0.5,
    "venge": 0.8
   }
  },
  "expanding": {
   "name": "drunk on conquest",
   "vec": {
    "aggr": 0.6,
    "mil": 0.4,
    "treach": 0.3
   }
  },
  "humiliated": {
   "name": "smarting from defeat",
   "vec": {
    "defend": 0.5,
    "peace": 0.3,
    "venge": 1.0
   }
  },
  "rich": {
   "name": "rich",
   "vec": {
    "aggr": 0.4,
    "comfort": 0.4,
    "elite": 0.6
   }
  },
  "shrinking": {
   "name": "losing ground",
   "vec": {
    "aggr": -0.6,
    "defend": 0.8,
    "depend": 0.8,
    "peace": 0.8
   }
  },
  "triumphant": {
   "name": "flushed with victory",
   "vec": {
    "aggr": 0.8,
    "oppo": 0.4,
    "peace": -0.4
   }
  }
 },
    "temperaments": {
        "avenger": {
   "name": "an avenger",
   "vec": {
    "aggr": 0.5,
    "peace": -0.6,
    "venge": 2.0
   },
   "w": {
    "command": 0.6,
    "dread": 0.4
   }
  },
        "avenging_saint": {
   "name": "a holy avenger",
   "vec": {
    "aggr": 0.4,
    "holy": 1.0,
    "venge": 1.2
   },
   "w": {
    "dread": 0.4,
    "piety": 0.7
   }
  },
        // Add your own rows in the same shape.
    },
    "trait_levels": {
        "AI_General_01": [
   "AI_General_Command",
   0
  ],
        "AI_General_02": [
   "AI_General_Command",
   1
  ],
        // Add your own rows in the same shape.
    },
    "traits": {
        "AI_General_Authority": {
   "rel": null,
   "v": [
    {
     "aggr": -0.08,
     "bureau": -0.15
    },
    {
     "aggr": 0.08,
     "bureau": 0.15
    },
    {
     "aggr": 0.16,
     "bureau": 0.3
    },
    {
     "aggr": 0.24,
     "bureau": 0.45
    },
    {
     "aggr": 0.24,
     "bureau": 0.45
    }
   ]
  },
        "AI_General_Command": {
   "rel": null,
   "v": [
    {
     "aggr": 1.9,
     "cav": 0.1,
     "craft": 1.0,
     "mil": 0.15,
     "oppo": 0.1,
     "raid": 0.1
    },
    {
     "aggr": 3.0,
     "cav": 0.2,
     "craft": 1.5,
     "mil": 0.3,
     "oppo": 0.15,
     "raid": 0.2
    },
    {
     "aggr": 4.1,
     "cav": 0.3,
     "craft": 2.0,
     "mil": 0.45,
     "oppo": 0.2,
     "raid": 0.3
    },
    {
     "aggr": 5.2,
     "cav": 0.4,
     "craft": 2.5,
     "mil": 0.6,
     "oppo": 0.25,
     "raid": 0.4
    },
    {
     "aggr": 6.3,
     "cav": 0.4,
     "craft": 3.0,
     "mil": 0.75,
     "oppo": 0.3,
     "raid": 0.4
    }
   ]
  },
        // Add your own rows in the same shape.
    },
    "troop_words": [
  "smith",
  "mao",
  "genghis",
  "stalin",
  "napoleon",
  "henry",
  "caesar",
  "heinrich",
  "subotai",
  "richard",
  "doge",
  "robert",
  "knud",
  "roger",
  "alfonso",
  "wyvadslaw",
  "vlad",
  "saladin",
  "tzar",
  "arslan",
  "tahar"
 ],
    "type_groups": {
  "commune": [
   "communal_league",
   "expanding_commune"
  ],
  "crusading": [
   "papal_arbiter",
   "crusader_state",
   "reconquista_crown",
   "baltic_crusader",
   "golden_age_kingdom"
  ],
  "imperial": [
   "imperial_overlord",
   "embattled_empire",
   "dynastic_empire",
   "ascendant_monarchy"
  ],
  "jihad": [
   "jihad_sultanate",
   "reformist_caliphate",
   "frontier_sultanate"
  ],
  "restive": [
   "restive_vassal",
   "opportunist"
  ],
  "sea": [
   "maritime_republic",
   "trade_republic",
   "norman_sea_power"
  ],
  "small": [
   "client_survivor",
   "imperial_fief",
   "successor_remnant",
   "community",
   "highland_defender",
   "inward_realm",
   "divided_realm"
  ],
  "steppe": [
   "steppe_raider",
   "steppe_horde",
   "tribute_state",
   "frontier_sultanate"
  ]
 },
    "type_keys": [
  "ascendant_monarchy",
  "baltic_crusader",
  "client_survivor",
  "communal_league",
  "community",
  "crusader_state",
  "divided_realm",
  "dynastic_empire",
  "embattled_empire",
  "expanding_commune",
  "frontier_sultanate",
  "golden_age_kingdom",
  "highland_defender",
  "imperial_fief",
  "imperial_overlord",
  "inward_realm",
  "jihad_sultanate",
  "maritime_republic",
  "norman_sea_power",
  "opportunist",
  "papal_arbiter",
  "prestige_caliphate",
  "reconquista_crown",
  "reformist_caliphate",
  "restive_vassal",
  "steppe_horde",
  "steppe_raider",
  "successor_remnant",
  "trade_republic",
  "tribute_state"
 ],
    "type_switch": {
  "ascendant_monarchy": "rises under an ambitious ruler, watching for weak neighbours",
  "client_survivor": "is too weak to stand alone and looks for a protector",
  "divided_realm": "falls into a succession crisis; its great lords go their own ways",
  "embattled_empire": "is beset on all sides and turns to defend what remains",
  "imperial_overlord": "has grown into an empire and means to rule its neighbours",
  "jihad_sultanate": "proclaims a holy war",
  "native": "recovers and returns to its old ways",
  "reconquista_crown": "takes up the cross against its unbelieving neighbours",
  "restive_vassal": "defies the Church and anyone who would rule it",
  "steppe_horde": "has become a conquering horde",
  "successor_remnant": "is breaking apart; what is left fights only to survive"
 },
}

local K = DATA.knobs
local ECON = DATA.econ_words
local RANKS = ["loyal", "steadfast", "neutral", "opportunist", "treacherous"]
local AMB_KEYS = [], TEMP_KEYS = []
foreach (k, _ in DATA.ambitions) AMB_KEYS.append(k)
foreach (k, _ in DATA.temperaments) TEMP_KEYS.append(k)
AMB_KEYS.sort(); TEMP_KEYS.sort()

local rg = {
    ready = false, calibrated = false, counters_ok = false,
    st = {},            // faction -> state
    troop_index = {},   // troop persona word -> engine index
    bias0 = {},         // "faction|field" -> production bias read this session
    warned = {},
    era = 0, era_turn = 0, turn = 0
}

// ---------------------------------------------------------------- helpers
local function get(o, k) {
    if (o == null) return null
    try { local v = o[k]; if (typeof v == "function") v = v.call(o); return v } catch (e) {}
    return null
}
local function num(v, d) { if (v == null) return d; try { return v.tofloat() } catch (e) {} return d }
local function truthy(v) { return v == true || v == 1 }
local function warn_once(key, m) { if (key in rg.warned) return; rg.warned[key] <- true; rg_log(m) }
local function clampi(v, lo, hi) { v = v.tointeger(); return v < lo ? lo : (v > hi ? hi : v) }
local function clampf(v, lo, hi) { return v < lo ? lo : (v > hi ? hi : v) }
local function hash(s) {
    local h = 2166136261
    for (local i = 0; i < s.len(); i++) h = ((h ^ s[i]) * 16777619) & 0x7fffffff
    return h
}
local function roll(s) { return (hash(s) % 10000) / 10000.0 }
local function index_of(arr, v) { foreach (i, x in arr) if (x == v) return i; return null }
local function contains(arr, v) { return index_of(arr, v) != null }
local function vzero() { local v = {}; foreach (k in K) v[k] <- 0.0; return v }
local function vadd(v, src, w) { if (src == null) return; foreach (k, x in src) if (k in v) v[k] += x * w }
local function vdot(a, b) { local s = 0.0; foreach (k, x in b) if (k in a) s += a[k] * x; return s }
local function root2(x) { if (x <= 0) return 0.0; local r = x > 1 ? x : 1.0; for (local i = 0; i < 20; i++) r = 0.5 * (r + x / r); return r }
local function vnorm(b) { local s = 0.0; foreach (k, x in b) s += x * x; return s > 0 ? root2(s) : 1.0 }
local function pretty(name) {
    local out = ""
    for (local i = 0; i < name.len(); i++) {
        local c = name[i]
        if (c == '_') { out += " "; continue }
        if (i > 0 && c >= 'A' && c <= 'Z' && name[i - 1] >= 'a' && name[i - 1] <= 'z') out += " "
        out += name.slice(i, i + 1)
    }
    return out
}

local function fname(f) {
    if (f == null) return null
    foreach (k in ["name", "internalName"]) {
        try { local v = f[k]; if (typeof v == "string" && v.len() > 0) return v } catch (e) {}
    }
    try { return f.record.name } catch (e) {}
    return null
}
local function fdisplay(f) { local d = get(f, "displayName"); return d == null ? pretty(fname(f)) : d }
local function fid(f) { local i = get(f, "id"); if (i == null) i = get(f, "index"); return i }
// Faction.isNeighbourFaction(other) takes the Faction object (api.d.nut)
local function borders(a, b) {
    if (a == null || b == null) return false
    try { return a.isNeighbourFaction(b) == true } catch (e) {}
    try { return a.isNeighbourFaction(fid(b)) == true } catch (e) {}
    return false
}
// M2EX has no root `campaign` table. The running campaign is the Campaign singleton
// (Campaign.current(), check isOpen) and game-wide calls live on `game` (factionCount, religionName,
// localFaction). Same pattern as the shipped raze_settlement.nut.
local function camp() {
    try { local c = ::Campaign.current(); if (c != null && truthy(get(c, "isOpen"))) return c } catch (e) {}
    try { local c = ::game.campaign; if (typeof c == "function") c = c.call(::game); if (c != null) return c } catch (e) {}
    try { local c = getroottable().campaign; if (c != null) return c } catch (e) {}
    return null
}
local function game_get(k) { try { local v = ::game[k]; if (typeof v == "function") v = v.call(::game); return v } catch (e) {} return null }
local fidx = { byName = {}, byId = {}, built = false }
local function rebuild_factions() {
    local c = camp()
    fidx.byName = {}; fidx.byId = {}; fidx.built = false
    if (c == null) return
    local n = num(game_get("factionCount"), 0.0).tointeger()
    local limit = n > 0 ? n : 200
    for (local i = 0; i < limit; i++) {
        local f = null, failed = false
        try { f = c.factionByOrder(i) } catch (e) { failed = true }
        if (f == null || failed) { if (n <= 0) break; continue }
        local nm = fname(f)
        if (nm == null) continue
        fidx.byName[nm] <- f
        local id = fid(f)
        if (id != null) fidx.byId[id.tostring()] <- f
    }
    fidx.built = fidx.byName.len() > 0
}
local function faction_by_name(n) {
    local c = camp()
    if (c == null) return null
    try { local f = c.factionByName(n); if (f != null) return f } catch (e) {}
    if (!fidx.built) rebuild_factions()
    return n in fidx.byName ? fidx.byName[n] : null
}
local function faction_by_id(i) {
    local c = camp()
    if (c == null || i == null) return null
    try { local f = c.factionById(i); if (f != null) return f } catch (e) {}
    if (!fidx.built) rebuild_factions()
    local k = i.tostring()
    return k in fidx.byId ? fidx.byId[k] : null
}
local function is_dlva() { return faction_by_name("zengids_mosul") != null }
local function is_player(f) { return truthy(get(f, "isPlayerControlled")) }
local function alive(f) { try { return ::dlvaRex.isAlive(f) } catch (e) { local s = get(f, "status"); return s == null || s == 0 } }
local function player() {
    local c = camp()
    if (c != null) {
        try { local f = c.playerFaction(0); if (f != null) return f } catch (e) {}
        try { local f = c.playerFaction; if (typeof f != "function" && f != null) return f } catch (e) {}
    }
    local lf = game_get("localFaction")
    if (lf != null && typeof lf != "integer") return lf
    if (!fidx.built) rebuild_factions()
    foreach (nm, f in fidx.byName) if (is_player(f)) return f
    return null
}
// A realm's faith: its strongest belief (descr_beliefs.txt) where the mod has beliefs, else its culture name
local function religion_name(f) {
    try { local n = ::dlvaRex.faithOf(f); if (n != null && n != "") return n } catch (e) {}   // "" means unknown
    return null
}
// faith families. A sect or kindred church counts as its parent faith wherever the script compares
// two realms' faiths, matches rel:<faith> eras, keys Hates/Fears-faith quirks or picks the jihad and
// crusade switches. Logs still show the raw religion.
local FAITH_FAMILY = { shia = "islam", ibadi = "islam", oriental = "orthodox", tengriism = "pagan", african = "pagan",
                       hinduism = "dharmic", buddhism = "dharmic" }
local function faith_family(r) {
    if (r == null) return null
    local k = r.tostring()
    return (k in FAITH_FAMILY) ? FAITH_FAMILY[k] : k
}
local function family_of(f) { return faith_family(religion_name(f)) }

local function all_factions() {
    local out = []
    foreach (nm, _ in DATA.factions) { local f = faction_by_name(nm); if (f != null && alive(f)) out.append(f) }
    return out
}

// ---------------------------------------------------------------- engine bridges
local function bridge(names) {
    foreach (tbl in ["game", "scripting"]) {
        local t = null
        try { t = getroottable()[tbl] } catch (e) { continue }
        foreach (n in names) { try { if (n in t) return [t, t[n]] } catch (e) {} }
    }
    local c = camp()
    if (c != null) foreach (n in names) { try { local m = c[n]; if (m != null) return [c, m] } catch (e) {} }
    return null
}
// game.runScriptCommand(command, args) takes the bare token and the rest of the line as two strings
// (api.d.nut) and returns true when the command parsed and ran.
local function run_cmd(cmd, args) {
    local b = bridge(["runScriptCommand"])
    if (b == null) { warn_once("cmd", "runScriptCommand is unavailable; '" + cmd + " " + args + "' not run"); return false }
    try { return b[1].call(b[0], cmd, args) != false } catch (e) { warn_once("cmde", "runScriptCommand " + cmd + " failed: " + e) }
    return false
}
local function counter_get(name) {
    foreach (n in ["getEventCounter", "eventCounter"]) {
        local b = bridge([n])
        if (b == null) continue
        try { local v = b[1].call(b[0], name); rg.counters_ok = true; return v == null ? 0 : v.tointeger() } catch (e) {}
    }
    return 0
}
local function counter_set(name, v) {
    local b = bridge(["setEventCounter"])
    if (b != null) { try { b[1].call(b[0], name, v); return true } catch (e) {} }
    return run_cmd("set_event_counter", name + " " + v)
}
local function show(title, body, factionIds, picture) {
    if (!SHOW_MESSAGES) return
    local b = bridge(["showHistoricEvent"])
    if (b == null) { warn_once("msg", "showHistoricEvent is unavailable; messages only in the log"); return }
    try { b[1].call(b[0], picture, title, body, false, factionIds); return } catch (e) {}
    try { b[1].call(b[0], picture, title, body); return } catch (e) { warn_once("msge", "showHistoricEvent failed: " + e) }
}
local function turn_now() {
    local c = camp()
    if (c != null) foreach (n in ["turnNumber", "currentTurn", "turn"]) {
        try { local v = c[n]; if (typeof v == "function") v = v.call(c); if (v != null) return v.tointeger() } catch (e) {}
    }
    return rg.turn
}

// ---------------------------------------------------------------- the leader
local function leader_of(f) {
    local ch = get(f, "leader")
    local rec = get(ch, "record")
    if (rec == null) rec = get(ch, "characterRecord")
    if (rec == null) rec = ch
    return [ch, rec]
}

// Faction.hasSeaAccess reads false for every faction,
// so the coast is read from the faction's ports and its regions' sea connections
local function sea_access(f) {
    if (truthy(get(f, "hasSeaAccess")) || num(get(f, "portCount"), 0.0) > 0) return true
    local n = num(get(f, "settlementCount"), 0.0).tointeger()
    for (local i = 0; i < n; i++) {
        try {
            local s = f.settlement(i)
            if (truthy(get(s, "hasPort"))) return true
            if (num(get(::stratMap.region(s.regionId), "seaConnectedCount"), 0.0) > 0) return true
        } catch (e) {}
    }
    return false
}
local function leader_attrs(f) {
    local lr = leader_of(f), ch = lr[0], rec = lr[1]
    local function attr(k) { local v = get(ch, k); if (v == null) v = get(rec, k); return num(v, 0.0) }
    // Rome has no chivalry, dread, piety or authority: influence stands in for authority
    local chiv = 0.0, auth = attr("influence"), mgmt = attr("management"), loyal = attr("loyalty")
    if (mgmt == 0.0) mgmt = attr("finance")
    local age = num(get(rec, "age"), 35.0)
    local a = {
        command = attr("command") / 10.0, chivalry = (chiv > 0 ? chiv : 0) / 10.0, dread = (chiv < 0 ? -chiv : 0) / 10.0,
        piety = 0.0, authority = auth / 10.0, management = mgmt / 10.0,
        disloyal = loyal > 0 ? (10.0 - loyal) / 10.0 : 0.3,
        young = age < 28 ? (28 - age) / 12.0 : 0.0, old = age > 50 ? (age - 50) / 15.0 : 0.0,
        sea = sea_access(f) ? 1.0 : 0.0, weak = 0.0
    }
    local total = a.command + a.authority + a.piety + a.management + a.chivalry + a.dread
    a.weak = total < 0.6 ? (0.6 - total) * 1.5 : 0.0
    local nm = get(rec, "shortName")
    if (nm == null) nm = get(rec, "fullName")
    a.name <- nm == null ? "the new ruler" : nm
    return a
}

// the ruler's traits, retinue and marriage: quirk vector and relationships with realms and faiths
local REL_KINDS = ["hate", "fear", "feud", "contempt", "kin"]
local function rel_add(q, rel, strength, why) {
    foreach (t in rel.targets) {
        local tbl = q[rel.kind]
        tbl[t] <- (t in tbl ? tbl[t] : 0.0) + strength
        if (!(t in q.why)) q.why[t] <- why
    }
    foreach (fa in rel.faiths) {
        local key = rel.kind == "fear" ? "fear_faith" : "hate_faith"
        local tbl = q[key], fk = faith_family(fa)
        tbl[fk] <- (fk in tbl ? tbl[fk] : 0.0) + strength
    }
}
local function leader_traits(f) {
    local rec = leader_of(f)[1]
    local q = { vec = vzero(), hate = {}, fear = {}, feud = {}, contempt = {}, kin = {}, hate_faith = {}, fear_faith = {},
                why = {}, top = [], spouse = "" }
    local held = []
    local t = get(rec, "firstTrait")
    local guard = 0
    while (t != null && guard < 300) {
        guard++
        local nm = get(t, "name")
        if (nm == null) nm = get(get(t, "traitType"), "name")
        local lv = num(get(t, "level"), 1.0)
        if (nm != null && !(nm in DATA.traits) && nm in DATA.trait_levels) { lv = DATA.trait_levels[nm][1] + 1.0; nm = DATA.trait_levels[nm][0] }
        if (nm != null && lv > 0) held.append([nm, lv])
        t = get(t, "next")
    }
    if (guard == 0) {
        foreach (nm, _ in DATA.traits) {
            local lv = null
            try { lv = rec.traitLevel(nm) } catch (e) {}
            if (lv != null && lv > 0) held.append([nm, lv.tofloat()])
        }
    }
    foreach (h in held) {
        local nm = h[0]
        if (!(nm in DATA.traits)) continue
        local tr = DATA.traits[nm]
        local idx = clampi(h[1] - 1, 0, tr.v.len() - 1)
        vadd(q.vec, tr.v[idx], 1.0)
        if (tr.rel != null) rel_add(q, tr.rel, tr.rel.s[clampi(idx, 0, tr.rel.s.len() - 1)], pretty(nm).tolower())
        else q.top.append([nm, vnorm(tr.v[idx])])
    }
    // retinue
    local na = clampi(num(get(rec, "ancillaryCount"), 0.0), 0, 16)
    for (local i = 0; i < na; i++) {
        local an = null
        try { an = rec.getAncillary(i) } catch (e) {}
        local nm = get(an, "name")
        if (nm == null || !(nm in DATA.ancs)) continue
        local ad = DATA.ancs[nm]
        vadd(q.vec, ad.v, 1.0)
        if (ad.rel != null) rel_add(q, ad.rel, ad.rel.s[0], "his retinue")
    }
    // marriage: kinship with the wife's homeland
    local sp = get(rec, "spouse")
    local home = get(sp, "originalFaction")
    if (home == null) home = get(sp, "faction")
    if (typeof home == "integer") home = faction_by_id(home)
    local hn = fname(home)
    if (hn != null && hn != fname(f) && hn in DATA.factions) { q.kin[hn] <- (hn in q.kin ? q.kin[hn] : 0.0) + 2.0; q.why[hn] <- "his marriage"; q.spouse = hn }
    q.top.sort(@(a, b) b[1] <=> a[1])
    if (q.top.len() > 2) q.top = q.top.slice(0, 2)
    return q
}

// ---------------------------------------------------------------- picking
local function in_group(type, group) { return group in DATA.type_groups && contains(DATA.type_groups[group], type) }
local function era_applies(era, f) {
    local flt = era.filter
    if (flt == "") return true
    local info = DATA.factions[fname(f)]
    if (flt.slice(0, 4) == "rel:") return family_of(f) == faith_family(flt.slice(4))
    if (flt.slice(0, 5) == "type:") return in_group(info.type, flt.slice(5))
    return false
}

local function held_counts(skip, field) {
    local c = {}, n = 0
    foreach (nm, s in rg.st) {
        if (nm == skip) continue
        n++
        if (field in s) { local v = s[field]; c[v] <- (v in c ? c[v] : 0) + 1 }
    }
    return [c, n]
}

local function pick_ambition(f, seed) {
    local nm = fname(f), info = DATA.factions[nm]
    local hc = held_counts(nm, "amb"), held = hc[0]
    local cap = (hc[1] + 1) / DATA.caps.ambition_div + DATA.caps.ambition_extra
    local bvec = DATA.base_vec[info.type]
    local best = null, bs = -1000.0
    foreach (k in AMB_KEYS) {
        local a = DATA.ambitions[k]
        local s = 0.0
        foreach (g, w in a.aff) if (in_group(info.type, g)) s += w
        s += 0.15 * vdot(bvec, a.vec) / vnorm(a.vec)
        if (a.target == "rival" && info.rivals.len() > 0) s += 0.15
        if (a.target == "partner" && info.partners.len() > 0) s += 0.1
        s += roll(seed + "|" + k) * DATA.caps.noise
        local h = k in held ? held[k] : 0
        s -= h * DATA.caps.soft
        if (h >= cap) s -= 100.0
        if (s > bs) { bs = s; best = k }
    }
    return best
}

local function pick_target(f, kind, seed) {
    if (kind == "") return ""
    local nm = fname(f), info = DATA.factions[nm]
    local pool = []
    foreach (o in (kind == "rival" ? info.rivals : info.partners)) { local of = faction_by_name(o); if (of != null && alive(of)) pool.append(o) }
    if (pool.len() == 0) {
        local myFam = family_of(f)
        foreach (o in all_factions()) {
            local on = fname(o)
            if (on == nm) continue
            if (!borders(f, o)) continue
            if (kind == "partner" && family_of(o) != myFam) continue
            pool.append(on)
        }
    }
    if (pool.len() == 0) return ""
    pool.sort()
    return pool[hash(seed + kind) % pool.len()]
}

local function pick_temperament(f, a, q, seed) {
    local nm = fname(f), info = DATA.factions[nm]
    local hc = held_counts(nm, "temp"), held = hc[0]
    local cap = (hc[1] + 1) / DATA.caps.temperament_div + DATA.caps.temperament_extra
    local bvec = DATA.base_vec[info.type]
    local best = null, bs = -1000.0
    foreach (k in TEMP_KEYS) {
        local tp = DATA.temperaments[k]
        local s = 0.0
        foreach (ak, w in tp.w) s += w * (ak in a ? a[ak] : 0.0)
        s += 0.25 * vdot(q.vec, tp.vec) / vnorm(tp.vec)
        s += 0.08 * vdot(bvec, tp.vec) / vnorm(tp.vec)
        s += roll(seed + "|" + k) * DATA.caps.noise
        local h = k in held ? held[k] : 0
        s -= h * DATA.caps.soft
        if (h >= cap) s -= 100.0
        if (s > bs) { bs = s; best = k }
    }
    return best
}

// ---------------------------------------------------------------- composing
// Rome keeps no regionsCaptured/regionsLost counters: the change in towns held since the snapshot stands in
local function towns_now(f) { return clampi(num(get(f, "settlementCount"), 0.0), 0, 999) }
local function moods_of(f, s) {
    local out = []
    local dW = num(get(f, "battlesWon"), 0.0) - s.bw, dL = num(get(f, "battlesLost"), 0.0) - s.bl
    local dT = towns_now(f) - s.rc, dC = dT > 0 ? dT : 0, dR = dT < 0 ? -dT : 0
    if (dW - dL >= 3) out.append("triumphant")
    if (dL - dW >= 3) out.append("humiliated")
    if (dC - dR >= 2) out.append("expanding")
    if (dR - dC >= 2) out.append("shrinking")
    local money = num(get(f, "money"), 5000.0)
    if (money > 25000) out.append("rich")
    if (money < 0) out.append("bankrupt")
    if (("wars" in s) && s.wars >= 3) out.append("beleaguered")
    return out
}

local HORSE_PERSONAS = ["genghis", "henry", "subotai", "saladin", "arslan", "wyvadslaw"]
local NAVAL_PERSONAS = ["doge", "knud", "roger"]
local function no_horses(info) { return ("nohorse" in info) && info.nohorse }
local function compose(f) {
    local nm = fname(f), s = rg.st[nm], info = DATA.factions[nm], c = DATA.compose
    local v = vzero()
    vadd(v, DATA.base_vec[("type" in s) ? s.type : info.type], c.base_w)
    local era = DATA.eras[rg.era]
    if (era_applies(era, f)) vadd(v, era.vec, c.era)
    vadd(v, DATA.ambitions[s.amb].vec, c.ambition)
    vadd(v, DATA.temperaments[s.temp].vec, c.temperament)
    if (s.q != null) vadd(v, s.q.vec, c.quirks)
    s.moods <- moods_of(f, s)
    foreach (m in s.moods) vadd(v, DATA.moods[m].vec, c.mood)
    if (no_horses(info) && v.cav > 0) v.cav = 0.0   // no horses in the Americas in 1180
    s.v <- v
    return v
}

local function pick_personas(f, v) {
    local nm = fname(f)
    local pairs = {}
    foreach (on, s in rg.st) if (on != nm && "e" in s) { local pk = s.e + "/" + s.m; pairs[pk] <- (pk in pairs ? pairs[pk] : 0) + 1 }
    local escore = { balanced = 0.5, religious = v.piety, trader = v.trade, comfortable = v.comfort,
                     bureaucrat = v.bureau, craftsman = v.craft, sailor = v.naval, fortified = v.fort }
    local mscore = { smith = 0.5 - 0.2 * (v.aggr < 0 ? -v.aggr : v.aggr), mao = v.mass + 0.5 * v.defend - 0.4 * v.elite,
                     genghis = v.cav + 0.4 * v.aggr + 0.4 * v.raid, stalin = v.mass + 0.5 * v.aggr - 0.3 * v.elite,
                     napoleon = 0.2 + 0.6 * v.aggr + 0.3 * v.oppo, henry = v.elite + 0.5 * v.cav,
                     caesar = 0.1 + 0.7 * v.elite + 0.3 * v.bureau }
    if (USE_EXTRA_TROOP_PERSONAS) {
        mscore.subotai <- v.cav + 0.6 * v.aggr; mscore.doge <- v.trade + v.naval; mscore.saladin <- v.holy + 0.5 * v.cav
        mscore.richard <- v.elite + 0.5 * v.holy; mscore.vlad <- 0.6 * v.venge + 0.5 * v.defend; mscore.knud <- v.naval + 0.4 * v.raid
        mscore.roger <- v.naval + 0.5 * v.elite; mscore.heinrich <- v.elite + 0.4 * v.bureau; mscore.tzar <- v.mass + 0.4 * v.bureau
        mscore.arslan <- v.cav + 0.4 * v.holy; mscore.tahar <- v.raid + 0.4 * v.holy; mscore.alfonso <- v.holy + 0.4 * v.elite
        mscore.robert <- 0.6 * v.defend + 0.4 * v.mass; mscore.wyvadslaw <- 0.5 * v.defend + 0.5 * v.cav
    }
    // factions without horses never take a cavalry persona; landlocked factions never take a naval one
    if (no_horses(DATA.factions[nm])) foreach (m in HORSE_PERSONAS) if (m in mscore) mscore.rawdelete(m)
    if (!sea_access(f)) {
        escore.rawdelete("sailor")
        foreach (m in NAVAL_PERSONAS) if (m in mscore) mscore.rawdelete(m)
    }
    local best = null, bs = -1000.0
    foreach (e, es in escore) foreach (m, ms in mscore) {
        if (rg.calibrated && !(m in rg.troop_index)) continue
        local pk = e + "/" + m
        local h = pk in pairs ? pairs[pk] : 0
        local sc = es + ms - h * 0.35 - (h >= DATA.caps.per_pair ? 50 : 0) + roll(nm + pk + rg.turn) * 0.3
        if (sc > bs) { bs = sc; best = [e, m] }
    }
    return best
}

local function outputs(f) {
    local nm = fname(f), s = rg.st[nm], v = s.v, info = DATA.factions[nm]
    local rank = 2
    foreach (i, r in RANKS) if (r == info.tag) rank = i
    local regions = { military = v.mil, financial = v.fin, cultural = v.cult, growth = v.grow }
    local rk = "balanced", rb = 0.6
    foreach (k, x in regions) if (x > rb) { rb = x; rk = k }
    s.out <- {
        inv = clampf(1.0 + 0.3 * v.aggr, 0.35, 1.9),
        holy = clampf(110.0 * v.holy, 0.0, 450.0),
        venge = clampf(110.0 * v.venge, 0.0, 450.0),
        oppo = clampf(90.0 * v.oppo, 0.0, 350.0),
        peace = v.peace, diplo = v.diplo, depend = v.depend, raid = v.raid,
        defend = v.defend >= 1.4 ? 5 : (v.defend >= 0.7 ? 4 : ((v.aggr > 1.2 && v.defend < 0.3) ? 3 : -1)),
        tag = RANKS[clampi(rank + (v.treach >= 0 ? (v.treach + 0.5).tointeger() : -((-v.treach + 0.5).tointeger())), 0, 4)],
        region = rk,
        agents = { spy = v.spy, assassin = v.assn, diplomat = v.dipl, merchant = v.merc, priest = v.prie, admiral = v.admi }
    }
    return s.out
}

// ---------------------------------------------------------------- applying
local function apply(f, betrayal) {
    local nm = fname(f)
    if (is_player(f) || !(nm in rg.st)) return
    local s = rg.st[nm]
    if (!("out" in s) || !("e" in s)) return
    local ei = index_of(ECON, s.e)
    try { if (ei != null) f.aiBuildingPersona = ei } catch (e) { warn_once("bp", "aiBuildingPersona cannot be written: " + e) }
    if (s.m in rg.troop_index) { try { f.aiTroopPersona = rg.troop_index[s.m] } catch (e) { warn_once("tp", "aiTroopPersona cannot be written: " + e) } }
    if (betrayal) run_cmd("set_ai_personality", nm + " " + s.out.tag)
}

local function save_state(nm) {
    local s = rg.st[nm]
    counter_set("dlva6_a_" + nm, index_of(AMB_KEYS, s.amb) + 1)
    local tf = s.target == "" ? null : faction_by_name(s.target)
    counter_set("dlva6_at_" + nm, tf == null ? 0 : fid(tf) + 1)
    counter_set("dlva6_t_" + nm, index_of(TEMP_KEYS, s.temp) + 1)
    counter_set("dlva6_p_" + nm, index_of(ECON, s.e) * 100 + index_of(DATA.troop_words, s.m) + 1)
    counter_set("dlva6_s_" + nm, ((s.bw * 1000 + s.bl) * 1000 + s.rc) * 1000 + s.rl + 1)
    counter_set("dlva6_ab_" + nm, s.amb_turn + 1)
}

local function snapshot(f, s) {
    s.bw <- clampi(num(get(f, "battlesWon"), 0.0), 0, 999); s.bl <- clampi(num(get(f, "battlesLost"), 0.0), 0, 999)
    s.rc <- towns_now(f); s.rl <- 0
}

local function describe(f) {
    local nm = fname(f), s = rg.st[nm]
    local tp = DATA.temperaments[s.temp], amb = DATA.ambitions[s.amb]
    local txt = s.leader + " rules " + fdisplay(f) + ". He is " + tp.name
    if (s.q != null && s.q.top.len() > 0) {
        local parts = []
        foreach (t in s.q.top) parts.append(pretty(t[0]).tolower())
        txt += " (" + parts[0] + (parts.len() > 1 ? ", " + parts[1] : "") + ")"
    }
    if (s.moods.len() > 0) txt += ", and " + DATA.moods[s.moods[0]].name
    if (s.q != null) {
        local words = { hate = "hates", fear = "fears", feud = "is in blood feud with", contempt = "looks down on", kin = "is kin to" }
        local bits = []
        foreach (kind in ["feud", "hate", "fear", "kin", "contempt"]) {
            foreach (t, x in s.q[kind]) {
                if (bits.len() >= 3) break
                local tf = faction_by_name(t)
                bits.append(words[kind] + " " + (tf == null ? pretty(t) : fdisplay(tf)))
            }
        }
        if (bits.len() > 0) {
            txt += ". He " + bits[0]
            for (local i = 1; i < bits.len(); i++) txt += (i == bits.len() - 1 ? " and " : ", ") + bits[i]
        }
    }
    txt += ".\nAmbition: " + amb.name
    if (s.target != "") { local tf = faction_by_name(s.target); txt += " - " + (tf == null ? pretty(s.target) : fdisplay(tf)) }
    txt += ".\nWorld: " + DATA.eras[rg.era].name + "."
    return txt
}

local function player_cares(f) {
    local p = player()
    if (p == null) return false
    if (fname(p) == fname(f)) return true
    return borders(p, f)
}

// ---------------------------------------------------------------- switching behaviour type
local CRUSADING_TEMPS = ["zealot", "crusader_king", "pious_warrior", "glory_seeker", "avenging_saint"]
local function cur_type(nm) { local s = rg.st[nm]; return ("type" in s) ? s.type : DATA.factions[nm].type }
local function desired_type(f, s, why) {
    local nm = fname(f), info = DATA.factions[nm], native = info.type, cur = cur_type(nm)
    local sc = num(get(f, "settlementCount"), 0.0), start = num(get(f, "regionsAtStart"), 0.0)
    local rel = family_of(f)   // shia and ibadi rulers can turn to jihad too
    if (start >= 2 && sc <= start * 0.5 && sc < start - 1) {
        if (cur == "embattled_empire" && sc <= start * 0.3) return "successor_remnant"
        if (in_group(native, "imperial") || start >= 6) return cur == "successor_remnant" ? cur : "embattled_empire"
        return "client_survivor"
    }
    if (why == "new leader") {
        if ((s.temp == "weakling" || s.temp == "puppet" || s.temp == "usurper") && sc >= 5) return "divided_realm"
        if (cur == "divided_realm") return native
        if (contains(CRUSADING_TEMPS, s.temp) && sc >= 4 && !in_group(native, "small")) {
            if (rel == "islam" && !in_group(native, "jihad")) return "jihad_sultanate"
            if (rel == "catholic" && !in_group(native, "crusading")) return "reconquista_crown"
        }
    }
    if (cur == "divided_realm" || cur == "jihad_sultanate" || cur == "reconquista_crown") return cur   // lasts the reign
    if (sc >= 8 && sc >= start * 2) return (in_group(native, "steppe") && !no_horses(info)) ? "steppe_horde" : "imperial_overlord"
    if (sc >= start + 4 && (s.temp == "conqueror" || s.temp == "expansionist" || s.temp == "grand_strategist")) return "ascendant_monarchy"
    return native
}
local function set_label(f, label) {
    return false          // Rome has no campaign-AI labels: the personas set in aiTurn carry the type
}
local function maybe_switch_type(f, why) {
    local nm = fname(f), s = rg.st[nm], info = DATA.factions[nm], now = turn_now()
    if (is_player(f)) return false
    if (why != "new leader" && ("type_turn" in s) && now - s.type_turn < 20) return false
    local want = desired_type(f, s, why), cur = cur_type(nm)
    if (want == cur) return false
    if (!set_label(f, want == info.type ? info.label : "asc_type_" + want)) return false
    s.type <- want
    s.type_turn <- now
    counter_set("dlva6_ty_" + nm, index_of(DATA.type_keys, want) + 1)
    counter_set("dlva6_tt_" + nm, now + 1)
    rg_log(nm + ": behaviour type " + cur + " -> " + want + " (" + why + ")")
    if (player_cares(f)) {
        local phrase = DATA.type_switch[want == info.type ? "native" : want]
        show(fdisplay(f) + " changes course", fdisplay(f) + " " + phrase + ".", [fid(player())], "historic_event")
    }
    return true
}

local function settle(f, why, announce) {
    local nm = fname(f), s = rg.st[nm]
    compose(f)
    local pe = pick_personas(f, s.v)
    if (pe != null) { s.e <- pe[0]; s.m <- pe[1] }
    outputs(f)
    save_state(nm)
    apply(f, true)
    rg_log(nm + ": " + s.leader + " - " + s.temp + ", ambition " + s.amb + (s.target != "" ? " (" + s.target + ")" : "") +
           ", " + s.e + " " + s.m + ", " + s.out.tag + ", moods " + s.moods.len() + " - " + why)
    if (announce && player_cares(f)) {
        local p = player()
        show(fdisplay(f) + ": " + (why == "new leader" ? "a new ruler" : "a change of course"), describe(f), [fid(p)], "new_faction_leader")
    }
}

local function new_reign(f, why, announce) {
    local nm = fname(f)
    if (!(nm in rg.st)) return
    local s = rg.st[nm]
    local a = leader_attrs(f)
    s.leader <- a.name
    s.q <- leader_traits(f)
    s.temp <- pick_temperament(f, a, s.q, nm + "|" + a.name + "|" + turn_now())
    snapshot(f, s)
    if (why == "new leader") maybe_switch_type(f, why)
    settle(f, why, announce)
}


// ---------------------------------------------------------------- calibration and start-up
local function calibrate() {
    local votes = {}
    foreach (f in all_factions()) {
        local w = DATA.factions[fname(f)].mil
        local idx = get(f, "aiTroopPersona")
        if (idx == null) continue
        if (!(w in votes)) votes[w] <- {}
        votes[w][idx] <- (idx in votes[w] ? votes[w][idx] : 0) + 1
    }
    local found = {}, distinct = {}
    foreach (w, v in votes) {
        local bi = null, bn = 0
        foreach (idx, n in v) if (n > bn) { bn = n; bi = idx }
        if (bi != null) { found[w] <- bi; distinct[bi] <- true }
    }
    if (found.len() >= 3 && distinct.len() < 2) { rg_log("troop personas not readable yet; will retry"); return false }
    foreach (w, bi in found) { rg.troop_index[w] <- bi; counter_set("dlva6_tp_" + w, bi + 1) }
    return found.len() > 0
}
local function load_calibration() {
    foreach (w in DATA.troop_words) { local v = counter_get("dlva6_tp_" + w); if (v > 0) rg.troop_index[w] <- v - 1 }
    return rg.troop_index.len() > 0
}

local function load_state(f) {
    local nm = fname(f)
    local a = counter_get("dlva6_a_" + nm), t = counter_get("dlva6_t_" + nm)
    if (a <= 0 || t <= 0 || a > AMB_KEYS.len() || t > TEMP_KEYS.len()) return false
    local s = { amb = AMB_KEYS[a - 1], temp = TEMP_KEYS[t - 1], target = "", q = null, moods = [], leader = leader_attrs(f).name }
    local at = counter_get("dlva6_at_" + nm)
    if (at > 0) { local tf = faction_by_id(at - 1); if (tf != null) s.target = fname(tf) }
    local p = counter_get("dlva6_p_" + nm) - 1
    if (p >= 0 && p / 100 < ECON.len() && p % 100 < DATA.troop_words.len()) { s.e <- ECON[p / 100]; s.m <- DATA.troop_words[p % 100] }
    local sn = counter_get("dlva6_s_" + nm) - 1
    if (sn < 0) sn = 0
    s.rl <- sn % 1000; s.rc <- (sn / 1000) % 1000; s.bl <- (sn / 1000000) % 1000; s.bw <- (sn / 1000000000) % 1000
    s.amb_turn <- counter_get("dlva6_ab_" + nm) - 1
    local ty = counter_get("dlva6_ty_" + nm)
    if (ty > 0 && ty <= DATA.type_keys.len()) {
        s.type <- DATA.type_keys[ty - 1]
        s.type_turn <- counter_get("dlva6_tt_" + nm) - 1
        local info = DATA.factions[nm]
        set_label(f, s.type == info.type ? info.label : "asc_type_" + s.type)
    }
    s.q = leader_traits(f)
    rg.st[nm] <- s
    return true
}

local function roll_era(seed) {
    local n = DATA.eras.len()
    local e = hash(seed) % n
    if (e == rg.era && n > 1) e = (e + 1) % n
    rg.era = e
    rg.era_turn = turn_now()
    counter_set("dlva6_era", rg.era + 1)
    counter_set("dlva6_era_turn", rg.era_turn + 1)
}

local function init_body() {
    rg.ready = true
    rebuild_factions()
    rg.turn = counter_get("dlva6_turn") - 1
    if (rg.turn < 0) rg.turn = 0
    rg.st = {}; rg.bias0 = {}; rg.troop_index = {}
    if (!load_calibration()) calibrate()
    rg.calibrated = rg.troop_index.len() > 0
    local ev = counter_get("dlva6_era")
    if (!rg.counters_ok) rg_log("no event-counter reader found: personalities are re-rolled on every load")
    local seed = "dlva6|" + turn_now() + "|" + (player() == null ? "" : fname(player()))
    try { local c = camp(); seed += "|" + get(c, "startYear") + "|" + get(c, "millisecondCount") } catch (e) {}
    try { local rt = getroottable(); if ("clock" in rt) seed += "|" + rt.clock() } catch (e) {}
    if (ev > 0 && ev <= DATA.eras.len()) { rg.era = ev - 1; rg.era_turn = counter_get("dlva6_era_turn") - 1 }
    else roll_era(seed)
    local fresh = []
    foreach (f in all_factions()) if (!load_state(f)) fresh.append(f)
    foreach (nm, s in rg.st) {
        local f = faction_by_name(nm)
        compose(f)
        outputs(f)
        if (!("e" in s)) {
            local pe = pick_personas(f, s.v)
            s.e <- pe[0]
            s.m <- pe[1]
        }
        apply(f, true)
    }
    // a fresh campaign: this campaign's seed decides the order and the rolls, so every game differs
    fresh.sort(@(x, y) hash(seed + fname(x)) <=> hash(seed + fname(y)))
    foreach (f in fresh) {
        local nm = fname(f)
        local s = { amb = null, temp = null, target = "", q = null, moods = [], leader = "", amb_turn = turn_now() }
        rg.st[nm] <- s
        s.amb = pick_ambition(f, seed + "|" + nm)
        s.target = pick_target(f, DATA.ambitions[s.amb].target, seed + "|" + nm)
        new_reign(f, "campaign start", false)
    }
    if (fresh.len() > 0) {
        local p = player()
        if (p != null) {
            // the opening book (opening_book.nut) shows these on its last page
            local lines = [DATA.eras[rg.era].name + ". " + DATA.eras[rg.era].line]
            foreach (f in all_factions()) {
                if (fname(f) == fname(p) || !player_cares(f)) continue
                local s = rg.st[fname(f)]
                lines.append(fdisplay(f) + " - " + s.leader + ", " + DATA.temperaments[s.temp].name + "; " + DATA.ambitions[s.amb].name.tolower() + ".")
            }
            ::dlvaAgeNote <- lines
        }
    }
    rg_log("ready: " + rg.st.len() + " factions (" + fresh.len() + " new), era " + DATA.eras[rg.era].key +
           ", troop personas " + (rg.calibrated ? "calibrated" : "not yet calibrated") + (rg.counters_ok ? "" : ", no saved state"))
}
// one guarded entry point. The module is required during the first campaignMapLoaded, after that
// event has fired, so it must also start itself at load (see the bottom of this file).
local function init() {
    if (rg.ready || ("initing" in rg) || !is_dlva()) return
    rg.initing <- true
    try { init_body() } catch (err) { rg.ready = false; rg_log("init failed: " + err) }
    rg.rawdelete("initing")
}

// ---------------------------------------------------------------- living changes
local function maybe_shift_ambition(f) {
    local nm = fname(f), s = rg.st[nm], now = turn_now()
    if (now - s.amb_turn < 20) return
    local dT = towns_now(f) - s.rc, dC = dT > 0 ? dT : 0, dR = dT < 0 ? -dT : 0
    local to = null, target = ""
    if (dR - dC >= 3) {
        to = "reconquest"
        local foe = faction_by_id(num(get(f, "lastOpponentId"), -1.0).tointeger())
        if (foe != null) target = fname(foe)
        if (target == "" || roll(nm + now) < 0.4) { to = "survival"; target = "" }
    } else if (dC - dR >= 4 && s.amb != "hegemony") to = "hegemony"
    if (to == null || to == s.amb) return
    s.amb = to; s.target = target; s.amb_turn = now
    snapshot(f, s)
    settle(f, "ambition changed", true)
}

local function maybe_new_era() {
    local now = turn_now()
    if (rg.era_turn < 0 || now - rg.era_turn < DATA.era_turns) return
    roll_era("era|" + now)
    foreach (f in all_factions()) { local nm = fname(f); if (nm in rg.st) { compose(f); outputs(f); apply(f, true) } }
    local p = player()
    rg_log("new era: " + DATA.eras[rg.era].key)
    if (p != null) show(DATA.eras[rg.era].name, DATA.eras[rg.era].line, [fid(p)], "historic_event")
}

// ---------------------------------------------------------------- per-turn steering
local function base_bias(nm, key, cur) { local k = nm + "|" + key; if (!(k in rg.bias0)) rg.bias0[k] <- cur; return rg.bias0[k] }
local AGENT_FIELDS = { spy = "spyBias", assassin = "assassinBias", diplomat = "diplomatBias",
                       merchant = "merchantBias", priest = "priestBias", admiral = "admiralBias" }
local REGION_FIELDS = { military = "militaryRegionCount", financial = "financialRegionCount",
                        cultural = "culturalRegionCount", growth = "growthRegionCount", balanced = "balancedRegionCount" }

local function steer_production(ai) {
    local f = get(ai, "faction"), nm = fname(f)
    if (nm == null || !(nm in rg.st) || is_player(f) || !("out" in rg.st[nm])) return
    local o = rg.st[nm].out
    local p = get(ai, "productionAi")
    if (p == null) { warn_once("pai", "productionAi not readable in aiTurn"); return }
    // the *Bias fields are on the per-region controllers; the faction-wide ones are agentBias(type) / setAgentBias(type, value)
    foreach (agent, x in o.agents) {
        local field = AGENT_FIELDS[agent]
        local at = null
        try { at = ::Enum.CharacterType[agent] } catch (e) {}
        if (at == null) { warn_once("ab" + field, "CharacterType." + agent + " unknown"); continue }
        local cur = null
        try { cur = p.agentBias(at) } catch (e) {}
        if (cur == null) { warn_once("ab" + field, field + " not readable (agentBias " + at + ")"); continue }
        local b = base_bias(nm, field, cur)
        try { if (p.setAgentBias(at, (b * clampf(1.0 + 0.45 * x, 0.3, 3.0)).tointeger()) != true) warn_once("abw" + field, "setAgentBias refused " + agent) } catch (e) { warn_once("abw" + field, "setAgentBias(" + agent + ") failed: " + e) }
    }
    foreach (kind, field in REGION_FIELDS) {
        local cur = get(p, field)
        if (cur == null) continue
        local b = base_bias(nm, field, cur)
        try { p[field] = kind == o.region ? (b > 1 ? b / 2 : 0) : b } catch (e) { warn_once("rw", "region counts not writable: " + e); break }
    }
}

local function steer_ltgd(l) {
    local f = get(l, "faction")
    if (f == null) f = get(get(l, "aiFaction"), "faction")
    local nm = fname(f)
    if (nm == null || !(nm in rg.st) || is_player(f) || !("out" in rg.st[nm])) return
    local s = rg.st[nm], o = s.out, info = DATA.factions[nm]
    local myRel = religion_name(f), myFam = family_of(f), myId = fid(f)
    local lastFoe = get(f, "lastOpponentId")
    local q = s.q == null ? { hate = {}, fear = {}, feud = {}, contempt = {}, kin = {}, hate_faith = {}, fear_faith = {} } : s.q
    local amb = DATA.ambitions[s.amb]
    local rows = [], wars = 0
    foreach (other in all_factions()) {
        local oid = fid(other)
        if (oid == null || oid == myId) continue
        local att = null
        try { att = l.attitudeTowards(oid) } catch (e) { warn_once("att", "attitudeTowards failed: " + e); return }
        if (att == null) continue
        rows.append([other, oid, att])
        if (truthy(get(att, "atWar"))) wars++
    }
    s.wars <- wars
    foreach (row in rows) {
        local other = row[0], oid = row[1], att = row[2], on = fname(other)
        local atWar = truthy(get(att, "atWar"))
        local isTarget = s.target != "" && s.target == on
        local partner = contains(info.partners, on) || (isTarget && amb.target == "partner")
        try {
            local p = num(get(att, "invadePriority"), 0.0)
            if (p > 0 || (isTarget && amb.target == "rival")) {
                p = p * o.inv
                // full holy-war weight against another faith family, half against a sister sect
                local rn = religion_name(other), rf = faith_family(rn)
                if (o.holy > 0 && myRel != null && religion_name(other) != myRel) p += (rf == myFam ? 0.5 : 1.0) * o.holy
                if (rf != null && rf in q.hate_faith) p += 60.0 * q.hate_faith[rf]
                if (o.venge > 0 && lastFoe != null && lastFoe == oid) p += o.venge
                if (on in q.hate) p += 80.0 * q.hate[on]
                if (on in q.feud) p += 120.0 * q.feud[on]
                if (on in q.contempt) p += 45.0 * q.contempt[on]
                if (on in q.fear) p *= clampf(1.0 - 0.15 * q.fear[on], 0.3, 1.0)
                if (rf != null && rf in q.fear_faith) p *= clampf(1.0 - 0.1 * q.fear_faith[rf], 0.4, 1.0)
                if (on in q.kin) p *= clampf(1.0 - 0.15 * q.kin[on], 0.35, 1.0)
                // the realm's memory of battles against this foe outlives any one ruler
                local bs = null
                try { bs = f.battleStatsVs(oid) } catch (e) {}
                if (bs != null) {
                    local won = num(get(bs, "battlesWon"), 0.0), lost = num(get(bs, "battlesLost"), 0.0)
                    local edge = won - lost
                    if (edge >= 2) p += 30.0 * clampf(edge, 0.0, 6.0)
                    else if (edge <= -2) {
                        if (o.inv >= 1.15 || o.venge >= 150) p += 40.0 * clampf(-edge, 0.0, 6.0)
                        else p *= clampf(1.0 + 0.08 * edge, 0.5, 1.0)
                    }
                }
                if (isTarget && amb.target == "rival") p += 150.0 + o.venge
                if (o.oppo > 0) {
                    local st = null
                    // aiStats is a method (api.d.nut)
                    try { st = other.aiStats() } catch (e) { st = get(other, "aiStats") }
                    if (num(get(st, "enemyFactionCount"), 0.0) >= 2) p += o.oppo
                }
                if (partner && o.diplo > 0.3) p *= 0.4
                // the engine applies set_ai_personality only to faction ids 0-30 , so the betrayal disposition is emulated for the rest
                if (myId != null && myId > 30 && !atWar) {
                    local rk = index_of(RANKS, o.tag)
                    if (rk == null) rk = 2
                    if (rk >= 3 && !partner) p *= (rk == 4 ? 1.35 : 1.15)
                    else if (rk <= 1) p *= (rk == 0 ? 0.6 : 0.8)
                }
                att.invadePriority = clampi(p, 0, 1000)
            }
            if (atWar) {
                local wantPeace = o.peace >= 1.2 || (o.peace >= 0.5 && wars >= 2) || (on in q.fear) || (on in q.kin && q.kin[on] >= 2)
                if (on in q.feud) wantPeace = false
                if (isTarget && amb.target == "rival") wantPeace = false
                if (o.peace <= -0.8) wantPeace = false
                att.wantsPeace = wantPeace
                if (o.defend >= 0) att.defendType = o.defend
                if (o.raid >= 0.7 && num(get(att, "invadePriority"), 0.0) < 500) att.invasionType = 2
            } else {
                if (o.diplo <= -0.8) att.wantsAlliance = false
                else if ((o.diplo >= 0.6 && (partner || (myFam != null && family_of(other) == myFam))) || o.diplo >= 1.4 || (isTarget && amb.target == "partner") ||
                         (on in q.kin && o.diplo > -0.3))
                    att.wantsAlliance = true
                if (o.depend >= 0.8 && (partner || on in q.kin)) att.wantsProtection = true
                if (on in q.feud || on in q.hate) att.wantsAlliance = false
            }
        } catch (e) { warn_once("attw", "attitude write failed: " + e) }
    }
}

// ---------------------------------------------------------------- events
local function listen(name, handler) { try { ::events.on(name, handler) } catch (e) { rg_log("events.on(" + name + ") failed: " + e) } }
listen("campaignMapLoaded", @(...) init())
listen("unloadCampaign", function(...) { fidx.built = false; rg.ready = false; rg.calibrated = false; rg.st = {}; rg.bias0 = {}; rg.troop_index = {} })
listen("BecomesFactionLeader", function(e) {
    try { init() } catch (err) { warn_once("init", "init: " + err) }
    if (!rg.ready) return
    local f = get(e, "faction")
    if (f == null) f = get(get(e, "character"), "faction")
    if (f == null) f = get(get(e, "characterRecord"), "faction")
    local nm = fname(f)
    if (nm == null || !(nm in rg.st)) return
    new_reign(f, "new leader", true)
})
listen("FactionTurnStart", function(e) {
    try { init() } catch (err) { warn_once("init", "init: " + err) }
    if (!rg.ready) return
    local f = get(e, "faction"), nm = fname(f)
    if (is_player(f)) { rg.turn++; counter_set("dlva6_turn", rg.turn + 1); rebuild_factions(); maybe_new_era() }
    if (!rg.calibrated && calibrate()) {
        rg.calibrated = true
        foreach (o in all_factions()) { local on = fname(o); if (on in rg.st) settle(o, "personas calibrated", false) }
        return
    }
    if (nm == null || !(nm in rg.st) || is_player(f)) return
    maybe_shift_ambition(f)
    if (maybe_switch_type(f, "turn")) { settle(f, "type changed", false); return }
    local before = rg.st[nm].moods.len()
    compose(f); outputs(f)
    apply(f, rg.st[nm].moods.len() != before)
})
listen("aiTurn", function(ai, ...) { if (rg.ready) try { steer_production(ai) } catch (e) { warn_once("aiTurn", "aiTurn: " + e) } })
listen("calculateLtgd", function(l, ...) { if (rg.ready) try { steer_ltgd(l) } catch (e) { warn_once("ltgd", "calculateLtgd: " + e) } })

// read-only accessor for ai_army_templates (army templates lean on the ruler's temperament); returns a copy
getroottable().dlva_reigns_state <- function(nm) {
    if (!rg.ready || !(nm in rg.st)) return null
    local s = rg.st[nm]
    return { type = cur_type(nm), temp = ("temp" in s) ? s.temp : null, amb = ("amb" in s) ? s.amb : null, era = DATA.eras[rg.era].key }
}
getroottable().dlva_reigns_list <- function() {
    rg_log("era: " + DATA.eras[rg.era].key)
    foreach (nm, s in rg.st) rg_log(nm + ": " + s.temp + " / " + s.amb + (s.target != "" ? " (" + s.target + ")" : "") +
                                   " / " + ("e" in s ? s.e + " " + s.m : "?") + " / " + ("out" in s ? s.out.tag : "?"))
}
getroottable().dlva_reigns_show <- function(nm) { local f = faction_by_name(nm); if (f != null && nm in rg.st) rg_log(describe(f)) }
getroottable().dlva_reigns_reroll <- function(nm) { local f = faction_by_name(nm); if (f != null) new_reign(f, "new leader", true) }
getroottable().dlva_reigns_probe <- function(i) {
    foreach (f in all_factions()) if (!is_player(f)) {
        f.aiTroopPersona = i
        rg_log(fname(f) + " troop persona index " + i + " -> reads back " + get(f, "aiTroopPersona") + "; the next production log line names it")
        return
    }
}

// start now if a campaign is already up (main.nut requires modules inside campaignMapLoaded)
try { init() } catch (err) { rg_log("init at load failed: " + err) }
rg_log("module loaded (v7.8): campaign " + (camp() == null ? "not open yet" : "open") + ", " + fidx.byName.len() + " factions indexed")
