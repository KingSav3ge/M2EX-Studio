// ############################################################################
// ui/panel_kit_renderer.nut - daRg renderer for the ::dlvaUI panel kit (dlva/panel_kit.nut, loaded by
// each set's 00_panel_kit.nut). The same file serves M2EX and REX.
// LOAD: <game>\script\ui\. The module registers ::uiTools.dlvaCompat = { module = "ui.panel_kit_renderer", ctl = ::dlvaUI };
// the stock ui/tools.nut requires that module and calls it with ctl, and its overlay draws over the native UI.
// Needs hud.keepScene(true) in ui/main.nut when the game runs the classic UI (see ui_main_patch.md).
// ############################################################################

// UI overlay (script/ui/panel_kit_renderer.nut), loaded by ui/tools.nut for the tool that
// each set's 00_panel_kit.nut registers in ::uiTools (through dlva/panel_kit.nut). Every frame it runs the registered screens
// through ::dlvaUI and draws what they recorded: rectangles, boxes, images, text (free, aligned or
// wrapped), hot spots (click, hover tooltip in the game's own tooltip box, mouse wheel) and the
// declarative screens (view = function(ctx) -> component) a module registers.
// Keep the window and launcher in view on both wide and narrow displays.

let { sw, sh, Picture } = require("daRg")
let { Fonts, Behaviors, Watched, hud } = require("ui.lib")
let { min, floor } = require("math")

function premul(r, g, b, a) {
  a = a < 0 ? 0 : a > 255 ? 255 : a
  return (a << 24) | ((r * a / 255) << 16) | ((g * a / 255) << 8) | (b * a / 255)
}
let col = @(channels) premul(channels[0], channels[1], channels[2], channels[3])

function fontOf(name) {
  if (name == "title")
    return Fonts?.tnr ?? Fonts?.verdana ?? 0
  return Fonts?.verdana ?? Fonts?.verdana_sml ?? 0
}

let pictures = {}
function pic(path) {
  if (!(path in pictures))
    pictures[path] <- Picture(path)
  return pictures[path]
}

return function(ctl) {
  let k = min(sh(100) / 1080.0, sw(100) / 1320.0)
  ctl._scale = k
  ctl._h = (sh(100) / k).tointeger()
  ctl._w = (sw(100) / k).tointeger()
  let sig = Watched("")
  local cmds = []
  local reported = false
  local tipOwner = null
  local scrollAreas = []
  local probeFrames = 0
  local probeDone = false
  // Has the kit's art folder any pictures in this game? Asked of the window frame picture every frame:
  // 1500 frames without a size means no. An engine build whose getLoadedPicSize cannot be read leaves the art alone.
  function probeArt() {
    let path = ctl?._artProbe
    if (probeDone || path == null || path == "")
      return
    probeFrames++
    try {
      let s = pic(path).getLoadedPicSize()
      if (s != null && s.x > 0)
        probeDone = true
      else if (probeFrames > 1500) {
        probeDone = true
        ctl._noArt = true
      }
    }
    catch (_e) {
      probeDone = true
    }
  }
  let views = {} // declarative screens, by id, for this scene

  function onMap() {
    try {
      return hud.campaignMap()
    }
    catch (e) {
      if (!reported)
        println($"[DLVAUI] hud.campaignMap unavailable - {e}")
      reported = true
    }
    return true
  }

  function scrollEvent(key, evt) {
    // daRg uses the signed button field for wheel steps, as in ui/rack.nut.
    let step = evt?.button ?? 0
    if (step != 0)
      ctl._wheel[key] <- (ctl._wheel?[key] ?? 0) + step
    return 1
  }

  function clearTip(key) {
    if (tipOwner == key) {
      tipOwner = null
      try { hud.tooltip("") } catch (e) {}
    }
  }

  function scrollFor(c) {
    foreach (area in scrollAreas)
      if (c[1] >= area[1] && c[2] >= area[2]
        && c[1] + c[3] <= area[1] + area[3] && c[2] + c[4] <= area[2] + area[4])
        return area[5]
    return null
  }

  let frame = {
    behavior = Behaviors.RtPropUpdate
    update = function() {
      ctl._live = onMap()
      local now = []
      if (ctl._live) {
        probeArt()
        try {
          now = ctl._run()
        }
        catch (e) {
          if (!reported)
            println($"[DLVAUI] run failed - {e}")
          reported = true
        }
      }
      local s = ""
      foreach (c in now) {
        foreach (v in c) {
          if (typeof v == "array")
            foreach (x in v)
              s += x + ","
          else
            s += v + "|"
        }
        s += ";"
      }
      if (s != sig.get()) {
        cmds = now
        scrollAreas = now.filter(@(c) c[0] == "s")
        sig.set(s)
      }
      return {}
    }
  }

  // Whole-pixel edges, so pieces that share an edge meet without a seam line.
  let px = @(v) floor(v * k + 0.5)
  let posOf = @(c) [px(c[1]), px(c[2])]
  let sizeOf = @(c) [px(c[1] + c[3]) - px(c[1]), px(c[2] + c[4]) - px(c[2])]

  function element(c) {
    let t = c[0]
    if (t == "r") {
      return {
        rendObj = ROBJ_SOLID
        pos = posOf(c)
        size = sizeOf(c)
        color = premul(c[5], c[6], c[7], c[8])
        stopMouse = false // Drawing only; the explicit hot-spot owns input.
      }
    }
    if (t == "i") {
      return {
        rendObj = ROBJ_IMAGE
        pos = posOf(c)
        size = sizeOf(c)
        image = pic(c[5])
        color = c[6]
        stopMouse = false // Drawing only; the explicit hot-spot owns input.
      }
    }
    if (t == "c") {
      // Part of a picture: the picture is laid out at c[7..10] (from this box's corner) and cut to the box.
      return {
        pos = posOf(c)
        size = sizeOf(c)
        clipChildren = true
        stopMouse = false
        children = {
          rendObj = ROBJ_IMAGE
          pos = [px(c[7]), px(c[8])]
          size = [px(c[9]), px(c[10])]
          image = pic(c[5])
          color = c[6]
        }
      }
    }
    if (t == "b") {
      return {
        rendObj = ROBJ_BOX
        pos = posOf(c)
        size = sizeOf(c)
        fillColor = col(c[5])
        borderColor = col(c[6])
        borderWidth = c[7] * k
        borderRadius = c[8] * k
      }
    }
    if (t == "t") {
      return {
        rendObj = ROBJ_TEXT
        pos = [c[1] * k, c[2] * k]
        text = c[9]
        font = fontOf(c[3])
        fontSize = c[4] * k
        color = premul(c[5], c[6], c[7], c[8])
      }
    }
    if (t == "L") {
      let txt = {
        rendObj = ROBJ_TEXT
        text = c[9]
        font = fontOf(c[5])
        fontSize = c[6] * k
        color = col(c[7])
      }
      if (c[3] <= 0 || c[4] <= 0)
        return txt.__update({ pos = [c[1] * k, c[2] * k] })
      return {
        pos = [c[1] * k, c[2] * k]
        size = [c[3] * k, c[4] * k]
        clipChildren = true
        halign = c[8] < 0 ? ALIGN_LEFT : (c[8] == 0 ? ALIGN_CENTER : ALIGN_RIGHT)
        valign = ALIGN_CENTER
        children = txt
      }
    }
    if (t == "W") {
      return {
        pos = [c[1] * k, c[2] * k]
        size = [c[3] * k, c[4] * k]
        clipChildren = true
        children = {
          rendObj = ROBJ_TEXTAREA
          behavior = Behaviors.TextArea
          preformatted = FMT_IGNORE_TAGS   // line breaks stay; FMT_KEEP_SPACES would start wrapped lines with a space
          text = c[8]
          size = [c[3] * k, SIZE_TO_CONTENT]
          font = fontOf(c[5])
          fontSize = c[6] * k
          color = col(c[7])
        }
      }
    }
    if (t == "v") {
      // A declarative screen (kit.register({ view = function(ctx) })): built once per scene and kept, so
      // its own Watched state survives; it is placed in the window body the kit measured.
      let id = c[5]
      if (!(id in views)) {
        local built = null
        try {
          let screen = ctl.kit.screen(id)
          if (screen != null && ("view" in screen))
            built = screen.view({ w = c[3] * k, h = c[4] * k, px = @(v) v * k })
        }
        catch (e) {
          println($"[DLVAUI] {id} view failed - {e}")
        }
        views[id] <- built
      }
      return {
        key = $"view|{id}"
        pos = [c[1] * k, c[2] * k]
        size = [c[3] * k, c[4] * k]
        clipChildren = true
        children = views[id]
      }
    }
    if (t == "s") {
      let scrollKey = c[5]
      return {
        key = scrollKey
        pos = [c[1] * k, c[2] * k]
        size = [c[3] * k, c[4] * k]
        behavior = Behaviors.TrackMouse
        stopMouse = true
        onMouseWheel = @(evt) scrollEvent(scrollKey, evt)
      }
    }
    // Hot spots inside a list route wheel steps to that list, including over buttons.
    let key = c[5]
    let tip = c[6]
    let scrollKey = scrollFor(c)
    return {
      key = key
      pos = [c[1] * k, c[2] * k]
      size = [c[3] * k, c[4] * k]
      behavior = Behaviors.Button
      stopMouse = true
      onElemState = function(s) {
        ctl._hover[key] <- (s & S_HOVER) != 0
      }
      onDetach = function() {
        if (key in ctl._hover)
          ctl._hover.$rawdelete(key)
        clearTip(key)
      }
      onHover = function(on) {
        if (tip == "")
          return
        if (on) {
          tipOwner = key
          try { hud.tooltip(tip) } catch (e) {}
        }
        else
          clearTip(key)
      }
      onClick = function(evt) {
        if ((evt?.button ?? 0) == 0)
          ctl._clicks[key] <- true
      }
      onMouseWheel = @(evt) scrollKey == null ? 1 : scrollEvent(scrollKey, evt)
    }
  }

  return @() {
    watch = sig
    size = [sw(100), sh(100)]
    children = [frame].extend(cmds.map(element))
  }
}
