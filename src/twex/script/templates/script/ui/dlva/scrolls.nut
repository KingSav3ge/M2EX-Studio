// ############################################################################
// ui/dlva/scrolls.nut - the DLVA UI framework's own settlement, army, mercenary and battle report panels.
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// daRg panels drawn from ::dlvaModel (script/dlva/models.nut) and ::dlvaBattle (script/dlva/battle_stats.nut),
// the same on M2EX and REX. services.nut adds them to the scene. Gameplay code opens them through the registry:
//
//   ::dlvaUIReg.openPanel("settlement", settlement)   population, order, income, governor, buildings, garrison, faith
//   ::dlvaUIReg.openPanel("army", armyOrCharacter)    general and units
//   ::dlvaUIReg.openPanel("mercenaries", regionOrSettlementOrRegionId)
//   ::dlvaUIReg.openPanel("battle")                   the latest battle report (or pass a report from ::dlvaBattle.history)
//   ::dlvaUIReg.closePanel()
//
// The map's context menu gets "Settlement details", "Mercenaries here", "Army details" and "Last battle
// report". prefs.nativeScrolls says what happens when the game opens its own settlement scroll:
//   "keep" (default) nothing, "follow" ours opens beside it, "replace" ours opens and the game's closes.
// prefs.showBattleReport = false stops the report opening by itself after a battle.
// ############################################################################

let { Watched } = require("frp")
let { flex } = require("daRg")
let { format } = require("string")
let theme = require("ui.dlva.theme")
let w = require("ui.dlva.widgets")
let game = require("ui.dlva.game")

let px = theme.px
let said = {}
function logOnce(key, msg) {
  if (key in said)
    return
  said[key] <- true
  println($"[DLVAUI] {msg}")
}

function root(name) {
  try {
    return getroottable()?[name]
  }
  catch (_e) {
    return null
  }
}

function num(v, digits = 0) {
  if (v == null)
    return "-"
  if (typeof v == "float")
    return digits == 0 ? $"{v.tointeger()}" : format($"%.{digits}f", v)
  return $"{v}"
}

function signed(v) {
  if (v == null)
    return "-"
  let n = typeof v == "float" ? v.tointeger() : v
  return n > 0 ? $"+{n}" : $"{n}"
}

let cap = @(text) text.len() == 0 ? text : text.slice(0, 1).toupper() + text.slice(1)

let KINDS = { settlement = "Settlement", army = "Army", mercenaries = "Mercenaries", battle = "Battle report" }

return function(R) {
  let t = theme.get()
  let kind = Watched(null)
  let model = Watched(null)
  let pos = Watched([px(80), px(120)])
  local target = null
  local frames = 0

  function read() {
    let M = root("dlvaModel")
    let k = kind.get()
    if (k == null)
      return null
    try {
      if (k == "settlement")
        return M?.settlement(target)
      if (k == "army") {
        let army = target?.army ?? target
        return M?.army(army)
      }
      if (k == "mercenaries")
        return M?.mercenaries(target)
      if (k == "battle")
        return target ?? root("dlvaBattle")?.last
    }
    catch (e) {
      logOnce($"read{k}", $"panel {k}: {e}")
    }
    return null
  }

  R.openPanel <- function(k, obj = null) {
    if (!(k in KINDS)) {
      logOnce($"kind{k}", $"openPanel: unknown panel {k}")
      return
    }
    target = obj
    kind.set(k)
    model.set(read())
  }
  R.closePanel <- function() {
    kind.set(null)
    target = null
    model.set(null)
  }

  // ---------------------------------------------------------------- panel bodies
  let unitColumns = [
    { title = "Unit", key = "name", sort = true }
    { title = "Men", width = 70, cell = @(u, _i) $"{u.men}/{u.maxMen}", align = 1 }
    { title = "XP", width = 40, key = "experience", sort = true, align = 1 }
    { title = "Arm", width = 40, key = "armour", align = 1 }
    { title = "Wpn", width = 40, key = "weapon", align = 1 }
    { title = "", width = 40, cell = @(u, _i) u.mercenary ? "merc" : u.general ? "gen" : "" }
  ]

  function unitsTable(units, height = 220) {
    return w.table({ columns = unitColumns, rows = units ?? [], height })
  }

  function settlementBody(m) {
    let good = t.colour.good
    let bad = t.colour.bad
    let faithPage = game.engine() == "rex" || m.faith.len() == 0
      ? { title = "Culture", content = w.labelValue("Culture", m?.culture ?? "-") }
      : { title = "Faith", content = w.col(m.faith.map(@(f) w.row([
          w.label(f.name, { width = 140 })
          w.progress(f.share, { width = 220 })
          w.label($"{(f.share * 100).tointeger()}%")
        ]))) }
    return [
      w.row([
        w.heading(m.name)
        w.muted(m.isCastle ? "castle" : "city")
        m.isCapital ? w.label("capital", { color = t.colour.title }) : null
        m.plagued ? w.label("plague", { color = bad }) : null
      ], { gap = 10 })
      w.muted($"{m.region}  -  {m?.owner?.displayName ?? "?"}")
      w.separator()
      w.row([
        w.col([
          w.labelValue("Population", num(m.population), { labelWidth = 100 })
          w.labelValue("Growth", m.growth == null ? "-" : $"{num(m.growth, 1)}%", { labelWidth = 100, color = (m.growth ?? 0) < 0 ? bad : good })
          w.labelValue("Order", m.order == null ? "-" : $"{num(m.order)}%", { labelWidth = 100, color = (m.order ?? 100) < 70 ? bad : good })
        ], { extra = { size = [flex(), SIZE_TO_CONTENT] } })
        w.col([
          w.labelValue("Income", signed(m.income), { labelWidth = 90, color = (m.income ?? 0) < 0 ? bad : good })
          w.labelValue("Tax", m?.taxName ?? num(m.tax), { labelWidth = 90 })
          w.labelValue("Governor", m.governor?.name ?? "none", { labelWidth = 90 })
        ], { extra = { size = [flex(), SIZE_TO_CONTENT] } })
      ], { extra = { size = [flex(), SIZE_TO_CONTENT], valign = ALIGN_TOP } })
      w.separator()
      w.tabs([
        { title = $"Buildings ({m.buildings.len()})", content = w.table({ height = 220, rows = m.buildings, columns = [
          { title = "Building", key = "title", sort = true }
          { title = "Kind", key = "chainTitle", sort = true, width = 160 }
          { title = "Health", width = 70, cell = @(b, _i) $"{b.health}%", align = 1 }
        ] }) }
        { title = $"Garrison ({m.garrison?.units.len() ?? 0})", content = unitsTable(m.garrison?.units) }
        faithPage
      ], null, { size = [flex(), px(270)] })
      w.muted($"Building queue {m.constructionQueue}  -  recruiting {m.recruitmentQueue}", { fontSize = t.fontSize.small })
    ]
  }

  function armyBody(m) {
    return [
      w.heading(m.general?.name ?? "Unled army")
      w.muted($"{m?.faction?.displayName ?? "?"}  -  {m.units.len()} units, {m.men} men")
      w.separator()
      unitsTable(m.units, 300)
    ]
  }

  function mercBody(m) {
    return [
      w.heading(m.region == "" ? "Mercenaries" : $"Mercenaries in {m.region}")
      m.units.len() == 0 ? w.muted("No mercenaries can be hired here.") : w.table({ height = 300, rows = m.units, columns = [
        { title = "Unit", key = "name", sort = true }
        { title = "Free", width = 50, cell = @(u, _i) $"{u.available.tointeger()}/{u.max}", align = 1 }
        { title = "Cost", width = 60, key = "cost", sort = true, align = 1 }
        { title = "Upkeep", width = 60, key = "upkeep", sort = true, align = 1 }
        { title = "XP", width = 40, key = "experience", align = 1 }
        { title = "Refill", width = 80, cell = @(u, _i) $"{num(u.replenishMin, 2)}-{num(u.replenishMax, 2)}", align = 1 }
      ] })
      w.muted("Hire them from the game's own recruitment scroll.", { fontSize = t.fontSize.small })
    ]
  }

  function sideSummary(s) {
    let colour = s.result == "victory" ? t.colour.good : s.result == "defeat" ? t.colour.bad : t.colour.text
    return w.col([
      w.label(", ".join(s.factions), { color = t.colour.title })
      w.label(s.success == "" || s.result == "undecided" ? cap(s.result) : $"{cap(s.result)} ({s.success})", { color = colour })
      w.labelValue("Started", num(s.started), { labelWidth = 80 })
      w.labelValue("Standing", num(s.ended), { labelWidth = 80 })
      w.labelValue("Killed", num(s.killed), { labelWidth = 80, color = t.colour.good })
      w.labelValue("Lost", num(s.lost), { labelWidth = 80, color = t.colour.bad })
      w.labelValue("Routed", num(s.routed), { labelWidth = 80 })
      w.labelValue("Prisoners", num(s.prisoners), { labelWidth = 80 })
    ], { extra = { size = [flex(), SIZE_TO_CONTENT] } })
  }

  function battleBody(m) {
    let units = function(s) {
      let rows = []
      foreach (a in s.armies)
        rows.extend(a.units)
      return rows
    }
    return [
      w.heading(cap($"{m.type} battle"))
      w.muted(", ".join([m.autoResolved ? "auto-resolved" : "fought", m.turn < 0 ? null : $"turn {m.turn}"].filter(@(v) v != null)))
      w.separator()
      w.row(m.sides.map(sideSummary), { extra = { size = [flex(), SIZE_TO_CONTENT], valign = ALIGN_TOP } })
      w.separator()
      w.tabs(m.sides.map(@(s) { title = s.factions.len() > 0 ? s.factions[0] : $"Side {s.index + 1}", content = w.table({ height = 200, rows = units(s), columns = [
        { title = "Unit", key = "name", sort = true }
        { title = "Men", width = 70, cell = @(u, _i) $"{u.end}/{u.start}", align = 1 }
        { title = "Killed", width = 55, key = "killed", sort = true, align = 1 }
        { title = "Lost", width = 50, key = "lost", sort = true, align = 1 }
        { title = "Routed", width = 55, key = "routed", align = 1 }
        { title = "XP+", width = 40, key = "xpGained", align = 1 }
      ] }) }), null, { size = [flex(), px(250)] })
    ]
  }

  let bodies = { settlement = settlementBody, army = armyBody, mercenaries = mercBody, battle = battleBody }

  let component = @() {
    watch = [kind, model]
    children = kind.get() == null ? null : w.window({
      title = KINDS[kind.get()], pos, width = 560
      onClose = R.closePanel
      hotkeys = [["Esc", R.closePanel]]
      children = function() {
        let m = model.get()
        if (m == null)
          return [w.muted("Nothing to show.")]
        try {
          return bodies[kind.get()](m)
        }
        catch (e) {
          logOnce($"draw{kind.get()}", $"panel {kind.get()} failed - {e}")
          return [w.muted("This panel failed to draw. See the log.")]
        }
      }
    })
  }

  // ---------------------------------------------------------------- once per game: menu entries, battle hook
  if (R?._panelHooks != true) {
    R._panelHooks <- true
    R._panelRequest <- null
    R.mapMenu(function(ctx) {
      let out = []
      if (ctx?.settlement != null) {
        let s = ctx.settlement
        out.append({ label = "Settlement details", onClick = @() R.openPanel("settlement", s) })
        out.append({ label = "Mercenaries here", onClick = @() R.openPanel("mercenaries", s) })
      }
      let army = ctx?.army ?? ctx?.character?.army
      if (army != null)
        out.append({ label = "Army details", onClick = @() R.openPanel("army", army) })
      if (root("dlvaBattle")?.last != null)
        out.append({ label = "Last battle report", onClick = @() R.openPanel("battle") })
      return out
    })
    try {
      ::dlvaBattle.onReport(function(_rep) {
        if (R?.prefs?.showBattleReport ?? true)
          R._panelRequest = { kind = "battle" }
      })
    }
    catch (e) {
      logOnce("battlehook", $"no ::dlvaBattle: {e}")
    }
  }

  // Called by services every frame: refresh the open panel, take requests made outside the scene,
  // and follow the game's own settlement scroll when prefs.nativeScrolls asks for it.
  local lastNative = null
  function poll() {
    let req = R?._panelRequest
    if (req != null) {
      R._panelRequest = null
      R.openPanel(req.kind, req?.target)
    }
    let mode = R?.prefs?.nativeScrolls ?? "keep"
    if (mode != "keep") {
      let s = game.settlementScroll()?.settlement
      let key = s?.name
      if (s != null && key != lastNative) {
        R.openPanel("settlement", s)
        if (mode == "replace")
          game.closePanels(false)
      }
      lastNative = key
    }
    frames++
    if (kind.get() != null && kind.get() != "battle" && frames % 30 == 0)
      model.set(read())
  }

  return { component, poll }
}
