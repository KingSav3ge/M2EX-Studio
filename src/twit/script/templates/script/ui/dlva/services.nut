// ############################################################################
// ui/dlva/services.nut - the DLVA UI framework's always-on layer, over the native UI, for M2EX and REX.
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Loaded by the stock ui/tools.nut for the tool script/dlva/ui_registry.nut registers. It draws what
// gameplay modules put in ::dlvaUIReg:
//   - the campaign map's context menu (middle click (prefs.mapMenuKey), or a key in prefs.mapMenuKey2), filled by mapMenu providers
//   - extra lines under the game's own tooltip, from tooltip providers
//   - the settings window, one tab per settings page (open it with ::dlvaUIReg.openSettings())
//   - windows registered with ::dlvaUIReg.window(key, build, ctl)
//   - the dev overlay (::dlvaUIReg.dev = true): what is under the cursor, the UI context, map mode, FPS
// ############################################################################

let { sw, sh, get_mouse_cursor_pos } = require("daRg")
let { Watched } = require("frp")
let { Behaviors } = require("ui.lib")
let theme = require("ui.dlva.theme")
let w = require("ui.dlva.widgets")
let game = require("ui.dlva.game")
let settings = require("ui.dlva.settings")
let makePanels = require("ui.dlva.scrolls")

let px = theme.px
let ask = game.ask
let said = {}
function logOnce(key, msg) {
  if (key in said)
    return
  said[key] <- true
  println($"[DLVAUI] {msg}")
}

return function(R) {
  // ---------------------------------------------------------------- map context menu
  let menuOpen = Watched(false)
  let menuAt = Watched([0, 0])
  let menuItems = Watched([])

  function openMapMenu() {
    if (!game.campaignMap() || game.cursorOverGameUi())
      return
    let ctx = game.hovered()
    let items = []
    foreach (i, provider in R._mapMenu) {
      try {
        let got = provider(ctx)
        if (got != null && got.len() > 0) {
          if (items.len() > 0)
            items.append({ separator = true })
          items.extend(got)
        }
      }
      catch (e) {
        logOnce($"menu{i}", $"map menu provider {i}: {e}")
      }
    }
    if (items.len() == 0)
      return
    let p = get_mouse_cursor_pos()
    menuAt.set([p.x, p.y])
    menuItems.set(items)
    menuOpen.set(true)
  }

  let mapMenu = @() {
    watch = [menuOpen, menuItems, menuAt]
    size = [sw(100), sh(100)]
    children = w.popup(menuOpen, w.menuItems(menuItems.get(), @() menuOpen.set(false)), { pos = menuAt.get() })
  }

  // ---------------------------------------------------------------- tooltip extras
  let tipLines = Watched([])
  let tipRect = Watched(null)
  function pollTooltip() {
    if (R._tooltips.len() == 0 || !game.nativeTooltipVisible()) {
      if (tipLines.get().len() > 0)
        tipLines.set([])
      return
    }
    let ctx = { text = game.nativeTooltipText(), rect = game.nativeTooltipRect() }.__update(game.hovered())
    let lines = []
    foreach (i, provider in R._tooltips) {
      try {
        let got = provider(ctx)
        if (typeof got == "string" && got != "")
          lines.append(got)
        else if (typeof got == "array")
          lines.extend(got)
      }
      catch (e) {
        logOnce($"tip{i}", $"tooltip provider {i}: {e}")
      }
    }
    local joined = ""
    foreach (l in lines)
      joined += l + "\n"
    local was = ""
    foreach (l in tipLines.get())
      was += l + "\n"
    if (joined != was) {
      tipLines.set(lines)
      tipRect.set(ctx.rect)
    }
  }
  let tipExtra = function() {
    let t = theme.get()
    let rect = tipRect.get()
    let lines = tipLines.get()
    let p = get_mouse_cursor_pos()
    let at = rect != null ? [rect[0], rect[1] + rect[3] + px(2)] : [p.x + px(18), p.y + px(24)]
    return {
      watch = [tipLines, tipRect]
      size = [sw(100), sh(100)]
      children = lines.len() == 0 ? null : {
        rendObj = ROBJ_BOX, pos = at, zOrder = 96, fillColor = t.colour.popup, borderColor = t.colour.border,
        borderWidth = px(1), borderRadius = px(t.metric.rounding), padding = px(t.metric.tooltipPad), flow = FLOW_VERTICAL, gap = px(2)
        children = lines.map(@(l) w.paragraph(l, { width = 320 }))
      }
    }
  }

  // ---------------------------------------------------------------- settings window
  let settingsOpen = Watched(false)
  let settingsPos = Watched([px(300), px(140)])
  let settingsTab = Watched(0)
  R.openSettings <- @() settingsOpen.set(true)
  R.closeSettings <- @() settingsOpen.set(false)
  let settingsWindow = @() {
    watch = settingsOpen
    children = !settingsOpen.get() || R._settings.len() == 0 ? null : w.window({
      title = "Settings", pos = settingsPos, width = 560, height = 520, onClose = @() settingsOpen.set(false)
      hotkeys = [["Esc", @() settingsOpen.set(false)]]
      children = [w.tabs(R._settings.map(@(pg) { title = pg?.title ?? pg.id, content = @() w.scroll(settings.page(pg)) }), settingsTab)]
    })
  }

  // ---------------------------------------------------------------- registered windows
  let windowKeys = Watched("")
  let built = {}
  function windows() {
    let out = []
    foreach (key, def in R._windows) {
      if ((def?.layer ?? "over") != "over")
        continue
      if (!(key in built)) {
        try {
          built[key] <- def.build(def?.ctl)
        }
        catch (e) {
          built[key] <- null
          logOnce($"win{key}", $"window {key} failed - {e}")
        }
      }
      if (built[key] != null)
        out.append(built[key])
    }
    return out
  }

  // ---------------------------------------------------------------- dev overlay
  let devOn = Watched(R?.dev ?? false)
  let devInfo = Watched("")
  function pollDev() {
    if (!devOn.get())
      return
    let h = game.hovered()
    let name = function(o) { try { return o?.name ?? o?.shortName ?? (o == null ? "-" : "?") } catch (_e) { return "?" } }
    let ctxBits = game.context()
    let rate = game.fps()
    let tile = game.hoveredTile()
    let where = tile == null ? "" : $"  tile {tile[0]},{tile[1]}"
    let fpsText = rate == null ? "" : $"  {rate.tointeger()} fps"
    let text = $"engine {game.engine()}  screen {game.screen()}  context {ctxBits}{fpsText}{where}\nsettlement {name(h.settlement)}  fort {name(h.fort)}\ncharacter {name(h.character)}\nmap mode {game.mapMode()}  {game.mapModeHover()}"
    if (text != devInfo.get())
      devInfo.set(text)
  }
  let devOverlay = function() {
    let t = theme.get()
    return {
      watch = [devOn, devInfo]
      children = !devOn.get() ? null : {
        rendObj = ROBJ_BOX, pos = [px(8), sh(100) - px(150)], fillColor = t.colour.popup, borderColor = t.colour.border,
        borderWidth = px(1), padding = px(6), flow = FLOW_VERTICAL, gap = px(2)
        children = [
          w.label("DLVA UI dev overlay", { color = t.colour.title, fontSize = t.fontSize.small })
          w.paragraph(devInfo.get(), { width = 420, fontSize = t.fontSize.small })
          Behaviors?.FpsBar == null ? null : { behavior = Behaviors.FpsBar, rendObj = ROBJ_TEXT, size = [px(260), px(16)], fontSize = px(t.fontSize.small), color = t.colour.muted }
        ]
      }
    }
  }

  // ---------------------------------------------------------------- settlement, army, mercenary, battle panels
  let panels = makePanels(R)

  // ---------------------------------------------------------------- per frame
  let frame = {
    behavior = Behaviors.RtPropUpdate
    update = function() {
      pollTooltip()
      pollDev()
      if (game.campaignMap())
        ask(game.root("dlvaMap"), "_drawPictures", null)
      panels.poll()
      local keys = ""
      foreach (k, _ in R._windows)
        keys += k + ","
      if (keys != windowKeys.get())
        windowKeys.set(keys)
      if ((R?.dev ?? false) != devOn.get() && R?._devForced != true)
        devOn.set(R?.dev ?? false)
      return {}
    }
  }

  let prefs = R?.prefs ?? {}
  // daRg names mouse buttons "M:0" (left), "M:1" (right) and "M:2" (middle); the prefs may use the
  // friendlier LMB / RMB / MMB, which daRg itself does not know.
  let MOUSE = { LMB = "M:0", RMB = "M:1", MMB = "M:2" }
  let key = @(k) type(k) == "string" ? (MOUSE?[k.toupper()] ?? k) : k
  return @() {
    watch = windowKeys
    size = [sw(100), sh(100)]
    hotkeys = [
      [key(prefs?.mapMenuKey), openMapMenu],
      [key(prefs?.mapMenuKey2), openMapMenu],
      [key(prefs?.devKey), function() { R._devForced <- true; devOn.set(!devOn.get()) }]
    ].filter(@(h) h[0] != null && h[0] != "")
    children = [frame, tipExtra, mapMenu, panels.component, settingsWindow, devOverlay].extend(windows())
  }
}
