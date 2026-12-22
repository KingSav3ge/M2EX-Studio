// ############################################################################
// ui/dlva/theme.nut - the look of the DLVA UI framework: colours, sizes, fonts, art.
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// One theme for M2EX and REX. Each game's art and colours come from ::dlvaUIArt (set by that game's
// 00_panel_kit.nut) when it exists; everything else is the default below.
//
//   let theme = require("ui.dlva.theme")
//   theme.px(64)                         1080p design pixels -> screen pixels
//   theme.rgba(r, g, b, a)               premultiplied colour (the UI blends premultiplied)
//   theme.get()                          the global theme table
//   theme.set("colour.text", c)          change the global theme (SqUI setStyle with no push)
//   theme.with({ colour = { text = c } }) a theme for one subtree (SqUI pushStyle / popStyle): pass it
//                                        as o.style to any widget; nested withs merge
// ############################################################################

let { sw, sh, Fonts } = require("daRg")
let { min } = require("math")

let scale = min(sw(100) / 1920.0, sh(100) / 1080.0)
let px = @(v) (v * scale + 0.5).tointeger().tofloat()

function rgba(r, g, b, a = 255) {
  a = a < 0 ? 0 : a > 255 ? 255 : a
  return (a << 24) | ((r * a / 255) << 16) | ((g * a / 255) << 8) | (b * a / 255)
}
// [r, g, b] or [r, g, b, a] -> premultiplied colour
let col = @(c) rgba(c[0], c[1], c[2], c.len() > 3 ? c[3] : 255)

// A mod's ::dlvaUIArt, else the engine's own (ui/art.nut's `kit` table), else nothing (built-in colours).
function gameArt() {
  try {
    return ::dlvaUIArt
  }
  catch (_e) {}
  try {
    return require("ui.art")?.kit
  }
  catch (_e) {
    return null
  }
}

function font(name) {
  if (name == "title")
    return Fonts?.tnr ?? Fonts?.verdana ?? 0
  if (name == "small")
    return Fonts?.verdana_sml ?? Fonts?.verdana ?? 0
  return Fonts?.verdana ?? Fonts?.verdana_sml ?? 0
}

function defaults() {
  let art = gameArt()
  let c = art?.colours ?? {}
  let pick = @(key, fallback) col(c?[key] ?? fallback)
  return {
    engine = art?.engine ?? ""
    colour = {
      text = pick("body", [245, 230, 200])
      title = pick("gold", [246, 204, 131])
      muted = pick("muted", [205, 186, 153])
      dim = pick("dim", [162, 143, 116])
      good = pick("good", [185, 221, 141])
      bad = pick("bad", [245, 153, 127])
      warn = pick("warn", [249, 195, 115])
      ink = pick("ink", [32, 23, 15])
      window = rgba(28, 23, 18)
      titleBar = rgba(58, 46, 32)
      panel = rgba(32, 24, 18)
      field = rgba(14, 12, 10)
      button = rgba(74, 60, 42)
      buttonHot = rgba(106, 86, 64)
      buttonDown = rgba(42, 32, 24)
      buttonOff = rgba(48, 42, 36)
      border = rgba(184, 154, 90)
      borderHot = rgba(255, 224, 160)
      accent = pick("gold", [246, 204, 131])
      select = rgba(90, 70, 48)
      popup = rgba(22, 18, 14, 250)
      backdrop = rgba(0, 0, 0, 150)
      track = rgba(18, 13, 10)
      shadow = rgba(0, 0, 0, 148)
    }
    metric = {
      row = 24, pad = 8, gap = 4, border = 1, rounding = 3, titleBar = 26, scrollbar = 10,
      indent = 16, check = 16, knob = 14, tooltipPad = 6, windowRounding = 4
    }
    font = { body = font("body"), title = font("title"), small = font("small") }
    fontSize = { body = 14, title = 18, small = 12, heading = 22 }
    // Optional art: picture paths. A window or button with art draws it as a nine-slice (ROBJ_9RECT)
    // with `slice` pixels kept at each edge; null draws the flat colours above.
    art = {
      dir = art?.dir ?? "data/ui_hd/dlva_panels/"
      window = null, button = null, buttonHot = null, slice = 10
    }
  }
}

local current = defaults()

// Merge b over a, one level down for tables (colour, metric, font, fontSize, art).
function merge(a, b) {
  if (b == null)
    return a
  let out = clone a
  foreach (k, v in b) {
    if (typeof v == "table" && typeof out?[k] == "table")
      out[k] = (clone out[k]).__update(v)
    else
      out[k] <- v
  }
  return out
}

let get = @() current

// theme.set("colour.text", value) or theme.set("engine", "rex")
function set(path, value) {
  let parts = path.split(".")
  if (parts.len() == 1) {
    current = merge(current, { [parts[0]] = value })
    return
  }
  current = merge(current, { [parts[0]] = { [parts[1]] = value } })
}

// A style for one subtree, merged over `parent` (default: the global theme).
let with = @(overrides, parent = null) merge(parent ?? current, overrides)

// The style a widget uses: its own o.style over the global theme.
let of = @(o) o?.style == null ? current : merge(current, o.style)

// Re-read ::dlvaUIArt (after a game's 00_panel_kit.nut changes it) and drop theme.set changes.
function reset() {
  current = defaults()
}

// A font by its name in data/descr_font_db_ex.txt, or `fallback` when the file does not list it. To add
// your own: ship a copy of that file in your mod with a `face` line for the .ttf and a `font` line for
// the name, then theme.fontNamed("my_font"). hasFont(name) asks without falling back.
let hasFont = @(name) name in Fonts
let fontNamed = @(name, fallback = null) hasFont(name) ? Fonts[name] : (fallback ?? get().font.body)

return { px, rgba, col, font, fontNamed, hasFont, get, set, with, of, merge, reset, scale }
