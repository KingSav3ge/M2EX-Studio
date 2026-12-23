// ############################################################################
// ui/dlva/widgets.nut - the widget set of the DLVA UI framework, on daRg, for M2EX and REX.
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Every widget SqUI (::UI) has, as a daRg component: labels, buttons, checkboxes, radios, toggles,
// sliders, steppers, progress bars, text inputs, selects, list boxes, tables, trees, collapses, tabs,
// scroll views, windows, panels, modals, popups, menus, context menus, tooltips and text logs.
//
// State is Watched (frp): a widget shows the Watched it is given and sets it when the player changes
// it. Anything else (a caption, a flag) may be a plain value or a Watched. Sizes are 1080p design
// pixels unless the option says otherwise; o.style is a theme.with(...) table for this widget and,
// for containers, passed down to the widgets you build inside the same call.
//
//   let w = require("ui.dlva.widgets")
//   let volume = Watched(50)
//   w.window({ title = "Options", pos = Watched([200, 200]), width = 320, children = [
//     w.slider(volume, { min = 0, max = 100 })
//     w.button("Close", @() println("bye"))
//   ]})
// ############################################################################

let { flex, sw, sh, set_kb_focus, get_mouse_cursor_pos, ScrollHandler } = require("daRg")
let { Watched } = require("frp")
let { Behaviors } = require("ui.lib")
let theme = require("ui.dlva.theme")
let draw = require("ui.dlva.draw")
let keys = require("ui.dlva.input")

let px = theme.px

// ---------------------------------------------------------------- helpers
// A Watched or Computed. instanceof first: on a native frp instance a member test ("get" in v) is not
// reliable, and a Watched that slips through as a plain value breaks daRg (e.g. "Unexpected 'pos' field type").
let isWatched = function(v) {
  if (typeof v != "instance")
    return false
  try { if (v instanceof Watched) return true } catch (_) {}
  try { return ("get" in v) && ("set" in v || "subscribe" in v) } catch (_) {}
  return false
}
let val = @(v) isWatched(v) ? v.get() : v
let watching = @(...) vargv.filter(isWatched)
// A pos option ([x, y] or a Watched [x, y]) as the array daRg wants; anything else is [0, 0].
function posOf(v) {
  local p = v
  if (typeof p == "instance") {
    try { p = p.get() } catch (_) { p = null }
  }
  return typeof p == "array" ? p : [0, 0]
}
// Call f with the arguments if it is set (an optional handler).
function call(f, ...) {
  if (f != null)
    return f.acall([null].extend(vargv))
  return null
}
// arr.map with the index as well.
function mapi(arr, fn) {
  let out = []
  foreach (i, v in arr)
    out.append(fn(v, i))
  return out
}

let gameUi = (function() {
  try {
    return require("game.ui")
  }
  catch (_e) {
    return null
  }
})()

// The game's own tooltip box: shown while hovered, cleared on leave (SqUI tooltip on a widget).
function tipHandlers(tip) {
  if (tip == null)
    return {}
  return {
    onHover = function(on) {
      try { gameUi?.hud.tooltip(on ? (val(tip) ?? "") : "") } catch (_e) {}
    }
    onDetach = function() {
      try { gameUi?.hud.tooltip("") } catch (_e) {}
    }
  }
}

function format_number(v) {
  let r = (v * 100 + (v < 0 ? -0.5 : 0.5)).tointeger() / 100.0
  return r == r.tointeger() ? r.tointeger().tostring() : r.tostring()
}

function fmt(v, format) {
  if (format == null)
    return typeof v == "float" ? format_number(v) : v.tostring()
  if (typeof format == "function")
    return format(v)
  return format.replace("{}", typeof v == "float" ? format_number(v) : v.tostring())
}


// ---------------------------------------------------------------- layout
let row = @(children, o = {}) { flow = FLOW_HORIZONTAL, gap = px(o?.gap ?? theme.of(o).metric.gap), valign = ALIGN_CENTER, children }.__update(o?.extra ?? {})
let col = @(children, o = {}) { flow = FLOW_VERTICAL, gap = px(o?.gap ?? theme.of(o).metric.gap), children }.__update(o?.extra ?? {})
let spacer = @(w = 0, h = 0) { size = [w == null ? flex() : px(w), h == null ? flex() : px(h)] }
let fill = @() { size = flex() }

// ---------------------------------------------------------------- text
// text: a string or a Watched. o: color, font ("body" / "title" / "small"), fontSize, width, align, tip
function label(text, o = {}) {
  let t = theme.of(o)
  let build = @() {
    rendObj = ROBJ_TEXT
    text = val(text) ?? ""
    font = t.font?[o?.font ?? "body"] ?? t.font.body
    fontSize = px(o?.fontSize ?? t.fontSize?[o?.font ?? "body"] ?? t.fontSize.body)
    color = val(o?.color) ?? t.colour.text
    fontFx = (o?.shadow ?? false) ? FFT_SHADOW : FFT_NONE
    fontFxColor = 0xFF000000
  }.__update(o?.width != null ? { size = [px(o.width), SIZE_TO_CONTENT], halign = (o?.align ?? -1) < 0 ? ALIGN_LEFT : o.align == 0 ? ALIGN_CENTER : ALIGN_RIGHT } : {})
    .__update(o?.tip != null ? { behavior = Behaviors.Button }.__update(tipHandlers(o.tip)) : {})
  let w = watching(text, o?.color)
  return w.len() == 0 ? build() : @() build().__update({ watch = w })
}
let heading = @(text, o = {}) label(text, { font = "title", fontSize = theme.of(o).fontSize.heading, color = theme.of(o).colour.title }.__update(o))
let muted = @(text, o = {}) label(text, { color = theme.of(o).colour.muted }.__update(o))

// Wrapped text, line breaks kept. width in design px (default: the parent's width). o: tags (daRg colour tags)
function paragraph(text, o = {}) {
  let t = theme.of(o)
  let build = @() {
    rendObj = ROBJ_TEXTAREA
    behavior = Behaviors.TextArea
    preformatted = (o?.tags ?? false) ? 0 : FMT_IGNORE_TAGS   // no FMT_KEEP_SPACES: it starts wrapped lines with a space
    text = val(text) ?? ""
    size = [o?.width != null ? px(o.width) : flex(), SIZE_TO_CONTENT]
    font = t.font?[o?.font ?? "body"] ?? t.font.body
    fontSize = px(o?.fontSize ?? t.fontSize.body)
    color = val(o?.color) ?? t.colour.text
  }
  let w = watching(text, o?.color)
  return w.len() == 0 ? build() : @() build().__update({ watch = w })
}

// A dot and its text (SqUI bullet).
let bullet = @(text, o = {}) row([
  { rendObj = ROBJ_BOX, size = [px(6), px(6)], fillColor = theme.of(o).colour.accent, borderRadius = px(3) }
  label(text, o)
], { gap = 8 })

// Label and value on one row (SqUI labelVal).
let labelValue = @(name, value, o = {}) row([
  label(name, { color = theme.of(o).colour.muted, width = o?.labelWidth })
  label(value, o)
], { gap = 10 })

// A rule, horizontal by default. o: vertical, caption, length (design px; default: the parent's width)
function separator(o = {}) {
  let t = theme.of(o)
  if (o?.vertical ?? false)
    return { rendObj = ROBJ_SOLID, color = t.colour.border, size = [px(1), o?.length != null ? px(o.length) : flex()] }
  let line = { rendObj = ROBJ_SOLID, color = t.colour.border, size = [flex(), px(1)] }
  if (o?.caption == null)
    return line.__update({ size = [o?.length != null ? px(o.length) : flex(), px(1)], margin = [px(t.metric.gap), 0] })
  return {
    flow = FLOW_HORIZONTAL, gap = px(6), valign = ALIGN_CENTER, size = [o?.length != null ? px(o.length) : flex(), SIZE_TO_CONTENT]
    children = [line, label(o.caption, { color = t.colour.muted, fontSize = t.fontSize.small }), line]
  }
}

// A bordered box around children (SqUI panel / beginGroup).
function group(children, o = {}) {
  let t = theme.of(o)
  return {
    rendObj = ROBJ_BOX
    fillColor = o?.fill ?? t.colour.panel
    borderColor = t.colour.border
    borderWidth = px(t.metric.border)
    borderRadius = px(t.metric.rounding)
    padding = px(o?.padding ?? t.metric.pad)
    flow = o?.flow ?? FLOW_VERTICAL
    gap = px(t.metric.gap)
    size = o?.size ?? [o?.width != null ? px(o.width) : SIZE_TO_CONTENT, o?.height != null ? px(o.height) : SIZE_TO_CONTENT]
    children
  }.__update(o?.extra ?? {})
}

// Clickable text (SqUI link).
function link(text, onClick, o = {}) {
  let t = theme.of(o)
  let sf = Watched(0)
  return @() {
    watch = watching(sf, text)
    rendObj = ROBJ_TEXT
    text = val(text)
    font = t.font.body
    fontSize = px(o?.fontSize ?? t.fontSize.body)
    color = (sf.get() & S_HOVER) ? t.colour.borderHot : t.colour.accent
    behavior = Behaviors.Button
    onElemState = @(s) sf.set(s)
    onClick = @(...) onClick()
    children = (o?.underline ?? true) ? { rendObj = ROBJ_SOLID, size = [flex(), px(1)], vplace = ALIGN_BOTTOM, color = (sf.get() & S_HOVER) ? t.colour.borderHot : t.colour.accent } : null
  }.__update(tipHandlers(o?.tip))
}

// ---------------------------------------------------------------- buttons
// o: small (no vertical padding), arrow ("left" / "right" / "up" / "down" instead of text), image (path),
//    width, height, disabled (bool or Watched), active (bool or Watched, drawn pressed), tip,
//    onRightClick, onDoubleClick, sound (game sound name, default "BUTTON_DOWN"; null = none)
function button(caption, onClick, o = {}) {
  let t = theme.of(o)
  let sf = Watched(0)
  let arrows = { left = "<", right = ">", up = "^", down = "v" }
  let h = o?.small ? t.metric.row - 6 : t.metric.row
  return @() {
    watch = watching(sf, caption, o?.disabled, o?.active)
    rendObj = ROBJ_BOX
    size = [o?.width != null ? px(o.width) : SIZE_TO_CONTENT, px(o?.height ?? h)]
    minWidth = o?.arrow != null ? px(h) : px(o?.small ? 20 : 60)
    padding = [0, px(o?.small ? 6 : 10)]
    fillColor = val(o?.disabled) ? t.colour.buttonOff
      : ((sf.get() & S_ACTIVE) || val(o?.active)) ? t.colour.buttonDown
      : (sf.get() & S_HOVER) ? t.colour.buttonHot : t.colour.button
    borderColor = !val(o?.disabled) && (sf.get() & S_HOVER) ? t.colour.borderHot : t.colour.border
    borderWidth = px(t.metric.border)
    borderRadius = px(t.metric.rounding)
    behavior = Behaviors.Button
    onElemState = @(s) sf.set(s)
    onClick = function(evt) {
      if (val(o?.disabled))
        return
      if ((evt?.button ?? 0) == 1) {
        if (o?.onRightClick != null) o.onRightClick()
        return
      }
      let snd = ("sound" in o) ? o.sound : "BUTTON_DOWN"
      if (snd != null)
        try { require("game.sound").playSound(snd) } catch (_e) {}
      onClick()
    }
    onDoubleClick = o?.onDoubleClick == null ? null : @(...) o.onDoubleClick()
    halign = ALIGN_CENTER
    valign = ALIGN_CENTER
    flow = FLOW_HORIZONTAL
    gap = px(6)
    children = [
      o?.image == null ? null : { rendObj = ROBJ_IMAGE, image = draw.pic(o.image), size = [px(h - 6), px(h - 6)], keepAspect = KEEP_ASPECT_FIT }
      label(o?.arrow != null ? arrows?[o.arrow] ?? "?" : val(caption), { color = val(o?.disabled) ? t.colour.dim : t.colour.text, fontSize = o?.small ? t.fontSize.small : t.fontSize.body })
    ]
  }.__update(tipHandlers(o?.tip))
}
let smallButton = @(caption, onClick, o = {}) button(caption, onClick, { small = true }.__update(o))
let arrowButton = @(dir, onClick, o = {}) button("", onClick, { arrow = dir }.__update(o))

// A picture that is a button (SqUI imageButton). o: size ([w, h] design px), hover (path), tint, tip, disabled
function imageButton(path, onClick, o = {}) {
  let sf = Watched(0)
  let size = o?.size ?? [48, 48]
  return @() {
    watch = watching(sf, o?.disabled)
    size = [px(size[0]), px(size[1])]
    behavior = Behaviors.Button
    onElemState = @(s) sf.set(s)
    onClick = function(...) { if (!val(o?.disabled)) onClick() }
    children = {
      rendObj = ROBJ_IMAGE
      size = flex()
      image = draw.pic((sf.get() & S_HOVER) && o?.hover != null ? o.hover : path)
      color = val(o?.disabled) ? 0xFF606060 : (sf.get() & S_HOVER) ? 0xFFFFFFFF : (o?.tint ?? 0xFFD8D8D8)
    }
  }.__update(tipHandlers(o?.tip))
}

// ---------------------------------------------------------------- choices
// value: Watched bool, or 0 / 1 / 2 with o.tristate (2 = indeterminate; a click goes 0 -> 1 -> 2 -> 0).
function checkbox(caption, value, o = {}) {
  let t = theme.of(o)
  let sf = Watched(0)
  let s = px(t.metric.check)
  return @() {
    watch = watching(value, sf, caption, o?.disabled)
    flow = FLOW_HORIZONTAL
    gap = px(8)
    valign = ALIGN_CENTER
    size = [SIZE_TO_CONTENT, px(t.metric.row)]
    behavior = Behaviors.Button
    onElemState = @(st) sf.set(st)
    onClick = function(...) {
      if (val(o?.disabled))
        return
      let v = value.get()
      if (o?.tristate)
        value.set(((typeof v == "bool" ? (v ? 1 : 0) : v) + 1) % 3)
      else
        value.set(typeof v == "bool" ? !v : (v == 0 ? 1 : 0))
      call(o?.onChange, value.get())
    }
    children = [
      {
        rendObj = ROBJ_BOX
        size = [s, s]
        fillColor = t.colour.field
        borderColor = (sf.get() & S_HOVER) ? t.colour.borderHot : t.colour.border
        borderWidth = px(1)
        borderRadius = px(2)
        halign = ALIGN_CENTER
        valign = ALIGN_CENTER
        children = value.get() == 2 ? { rendObj = ROBJ_SOLID, size = [s / 2, px(2)], color = t.colour.accent }
          : (value.get() == true || value.get() == 1) ? { rendObj = ROBJ_SOLID, size = [s / 2, s / 2], color = t.colour.accent } : null
      }
      label(val(caption), { color = val(o?.disabled) ? t.colour.dim : t.colour.text })
    ]
  }.__update(tipHandlers(o?.tip))
}

// A switch (SqUI toggle). value: Watched bool.
function toggle(caption, value, o = {}) {
  let t = theme.of(o)
  let sf = Watched(0)
  let w = px(34), h = px(18)
  return @() {
    watch = watching(value, sf, caption)
    flow = FLOW_HORIZONTAL
    gap = px(8)
    valign = ALIGN_CENTER
    behavior = Behaviors.Button
    onElemState = @(s) sf.set(s)
    onClick = function(...) { value.set(!value.get()); call(o?.onChange, value.get()) }
    children = [
      {
        rendObj = ROBJ_BOX
        size = [w, h]
        fillColor = value.get() ? (o?.on ?? t.colour.accent) : (o?.off ?? t.colour.track)
        borderColor = (sf.get() & S_HOVER) ? t.colour.borderHot : t.colour.border
        borderWidth = px(1)
        borderRadius = h / 2
        children = { rendObj = ROBJ_BOX, size = [h - px(4), h - px(4)], pos = [value.get() ? w - h + px(2) : px(2), px(2)], fillColor = t.colour.text, borderRadius = (h - px(4)) / 2 }
      }
      label(val(caption))
    ]
  }.__update(tipHandlers(o?.tip))
}

// One of several (SqUI radio). value: Watched index. o: horizontal, disabled ([index, ...])
function radio(options, value, o = {}) {
  let t = theme.of(o)
  function item(i) {
    let sf = Watched(0)
    return @() {
      watch = [value, sf]
      flow = FLOW_HORIZONTAL
      gap = px(8)
      valign = ALIGN_CENTER
      size = [SIZE_TO_CONTENT, px(t.metric.row)]
      behavior = Behaviors.Button
      onElemState = @(s) sf.set(s)
      onClick = function(...) {
        if ((o?.disabled ?? []).indexof(i) != null)
          return
        value.set(i)
        call(o?.onChange, i)
      }
      children = [
        {
          rendObj = ROBJ_BOX
          size = [px(t.metric.check), px(t.metric.check)]
          fillColor = t.colour.field
          borderColor = (sf.get() & S_HOVER) ? t.colour.borderHot : t.colour.border
          borderWidth = px(1)
          borderRadius = px(t.metric.check) / 2
          halign = ALIGN_CENTER
          valign = ALIGN_CENTER
          children = value.get() == i ? { rendObj = ROBJ_BOX, size = [px(8), px(8)], fillColor = t.colour.accent, borderRadius = px(4) } : null
        }
        label(options[i], { color = (o?.disabled ?? []).indexof(i) != null ? t.colour.dim : t.colour.text })
      ]
    }
  }
  return {
    flow = (o?.horizontal ?? false) ? FLOW_HORIZONTAL : FLOW_VERTICAL
    gap = px((o?.horizontal ?? false) ? 16 : 2)
    children = mapi(options, @(_, i) item(i))
  }
}

// A row that is selected or not (SqUI selectable). selected: Watched bool or a function -> bool.
function selectable(caption, selected, onClick, o = {}) {
  let t = theme.of(o)
  let sf = Watched(0)
  return @() {
    watch = watching(sf, selected, caption)
    rendObj = ROBJ_SOLID
    size = [o?.width != null ? px(o.width) : flex(), px(o?.height ?? t.metric.row)]
    padding = [0, px(6)]
    valign = ALIGN_CENTER
    color = (typeof selected == "function" ? selected() : val(selected)) ? t.colour.select : (sf.get() & S_HOVER) ? t.colour.buttonHot : 0
    behavior = Behaviors.Button
    onElemState = @(s) sf.set(s)
    onClick = @(evt) onClick(evt)
    onDoubleClick = o?.onDoubleClick == null ? null : @(...) o.onDoubleClick()
    children = typeof caption == "string" || isWatched(caption) ? label(val(caption)) : caption
  }.__update(tipHandlers(o?.tip))
}

// ---------------------------------------------------------------- numbers
// value: Watched number. o: min, max, step, width (design px), format ("{}%" or a function), showValue,
//    onCommit (called once the drag ends with the final value), vertical
function slider(value, o = {}) {
  let t = theme.of(o)
  let lo = o?.min ?? 0
  let hi = o?.max ?? 100
  let step = o?.step ?? 1
  let w = px(o?.width ?? 180)
  let h = px(t.metric.row)
  let knob = px(t.metric.knob)
  let sf = Watched(0)
  let bar = @() {
    watch = [value, sf]
    size = [w, h]
    behavior = Behaviors.Slider
    min = lo, max = hi, unit = step, pageScroll = step * 10
    fValue = value.get()
    orientation = (o?.vertical ?? false) ? O_VERTICAL : O_HORIZONTAL
    onElemState = function(s) {
      let was = sf.get()
      sf.set(s)
      if ((was & S_ACTIVE) && !(s & S_ACTIVE))
        call(o?.onCommit, value.get())
    }
    onChange = function(v) {
      let snapped = step > 0 ? lo + ((v - lo) / step + 0.5).tointeger() * step : v
      if (snapped != value.get()) {
        value.set(typeof lo == "integer" && typeof step == "integer" ? snapped.tointeger() : snapped)
        call(o?.onChange, value.get())
      }
    }
    valign = ALIGN_CENTER
    children = [
      { rendObj = ROBJ_BOX, size = [flex(), px(6)], fillColor = t.colour.track, borderColor = t.colour.border, borderWidth = px(1), borderRadius = px(3) }
      {
        rendObj = ROBJ_BOX, size = [knob, knob]
        pos = [((value.get() - lo).tofloat() / (hi - lo == 0 ? 1 : hi - lo)) * (w - knob), 0]
        fillColor = (sf.get() & (S_HOVER | S_ACTIVE)) ? t.colour.borderHot : t.colour.accent
        borderColor = t.colour.ink, borderWidth = px(1), borderRadius = knob / 2
      }
    ]
  }
  if (!(o?.showValue ?? true))
    return bar
  return row([bar, @() label(fmt(value.get(), o?.format), { width = o?.valueWidth ?? 48 }).__update({ watch = value })], { gap = 8 })
}

// A number with - and + (SqUI stepper); the wheel over it steps too. o: min, max, step, width, format,
//    fastStep (the step while Shift is held; default ten steps),
//    hotkeys (e.g. [["Up", fn]])
function stepper(value, o = {}) {
  let t = theme.of(o)
  let lo = o?.min ?? 0
  let hi = o?.max ?? 9999
  let step = o?.step ?? 1
  function by(n) {
    let fast = keys.shift() ? (o?.fastStep ?? step * 10) : step
    local v = value.get() + n * fast
    v = v < lo ? lo : v > hi ? hi : v
    if (v != value.get()) {
      value.set(v)
      call(o?.onChange, v)
    }
  }
  return row([
    button("-", @() by(-1), { small = true, width = 26, disabled = Watched(false) })
    @() {
      watch = value
      rendObj = ROBJ_BOX
      size = [px(o?.width ?? 60), px(t.metric.row)]
      fillColor = t.colour.field
      borderColor = t.colour.border
      borderWidth = px(1)
      halign = ALIGN_CENTER
      valign = ALIGN_CENTER
      behavior = Behaviors.WheelScroll
      onWheelScroll = @(d) by(d > 0 ? 1 : -1)
      children = label(fmt(value.get(), o?.format))
    }
    button("+", @() by(1), { small = true, width = 26 })
  ], { gap = 2 }).__update(o?.hotkeys != null ? { hotkeys = o.hotkeys } : {})
}

// A bar (SqUI progress). value: Watched 0..1 (or { value, max }). o: width, height, text (true = percent,
//    a string, or a function(v)), colour, parts (draw the bar in that many segments)
function progress(value, o = {}) {
  let t = theme.of(o)
  let w = px(o?.width ?? 200)
  let h = px(o?.height ?? 14)
  return function() {
    let raw = val(value)
    let v = typeof raw == "table" ? (raw.max == 0 ? 0.0 : raw.value.tofloat() / raw.max) : raw.tofloat()
    let f = v < 0 ? 0.0 : v > 1 ? 1.0 : v
    let parts = o?.parts ?? 0
    return {
      watch = watching(value)
      size = [w, h]
      rendObj = ROBJ_BOX
      fillColor = t.colour.track
      borderColor = t.colour.border
      borderWidth = px(1)
      borderRadius = px(3)
      padding = px(2)
      children = [
        parts <= 1 ? { rendObj = ROBJ_BOX, size = [(w - px(4)) * f, flex()], fillColor = o?.colour ?? t.colour.accent, borderRadius = px(2) }
          : {
              flow = FLOW_HORIZONTAL, gap = px(2), size = flex()
              children = mapi(array(parts), @(_, i) { rendObj = ROBJ_SOLID, size = [flex(), flex()], color = (i + 0.5) / parts <= f ? (o?.colour ?? t.colour.accent) : 0 })
            }
        o?.text == null ? null : label(o.text == true ? $"{(f * 100 + 0.5).tointeger()}%" : typeof o.text == "function" ? o.text(raw) : o.text,
          { fontSize = t.fontSize.small }).__update({ hplace = ALIGN_CENTER, vplace = ALIGN_CENTER })
      ]
    }
  }
}

// ---------------------------------------------------------------- text entry
// value: Watched string. o: width, maxChars, charMask, placeholder, password, readOnly, onChange,
//    onReturn (Enter; text in hand), onEscape, history (array: Up / Down walk it), focus (true = take focus now),
//    filter (function(text) -> the text to keep, called on every change),
//    complete (function(text) -> the completed text or null; Tab calls it)
function input(value, o = {}) {
  let t = theme.of(o)
  let id = {}
  let hist = o?.history
  local histAt = -1
  function walk(d) {
    if (hist == null || hist.len() == 0)
      return
    histAt = histAt + d
    histAt = histAt < 0 ? 0 : histAt >= hist.len() ? hist.len() - 1 : histAt
    value.set(hist[hist.len() - 1 - histAt])
  }
  function complete() {
    let full = o.complete(value.get())
    if (typeof full == "string" && full != value.get()) {
      value.set(full)
      call(o?.onChange, full)
    }
  }
  // The text box keeps Up and Down from hotkeys, so they are read as raw keys (keyboard scan codes).
  // ProcessKeyInput also hears keys while the box is not focused, hence the check.
  function onKey(e) {
    if (!keys.hasTextFocus(id))
      return
    if (hist != null && e.btnId == 0xC8) walk(1)
    else if (hist != null && e.btnId == 0xD0) walk(-1)
    else if (o?.complete != null && e.btnId == 0x0F) complete()
  }
  let field = @() {
    watch = value
    rendObj = ROBJ_TEXT
    behavior = (o?.readOnly ?? false) ? null
      : hist == null && o?.complete == null ? Behaviors.TextInput
      : [Behaviors.ProcessKeyInput, Behaviors.TextInput]
    size = flex()
    valign = ALIGN_CENTER
    font = t.font.body
    fontSize = px(t.fontSize.body)
    color = t.colour.text
    text = value.get()
    password = (o?.password ?? false) ? "*" : null
    maxChars = o?.maxChars ?? 256
    onChange = function(s) {
      let v = o?.filter == null ? s : o.filter(s)
      value.set(v)
      if (v != s)
        value.trigger() // the box shows what was typed until it is drawn again
      call(o?.onChange, v)
    }
    onReturn = function() {
      if (hist != null && value.get() != "") { hist.append(value.get()); histAt = -1 }
      call(o?.onReturn, value.get())
      if (o?.keepFocus != true) set_kb_focus(null)
    }
    onEscape = function() { call(o?.onEscape); set_kb_focus(null) }
    onKeyPress = onKey
    onFocus = @() keys.textFocus(id, true)
    onBlur = @() keys.textFocus(id, false)
    onDetach = @() keys.textFocus(id, false)
    onAttach = (o?.focus ?? false) ? @(elem) set_kb_focus(elem) : null
    children = o?.placeholder == null || value.get() != "" ? null
      : { rendObj = ROBJ_TEXT, text = o.placeholder, color = t.colour.dim, font = t.font.body, fontSize = px(t.fontSize.body), vplace = ALIGN_CENTER }
  }.__update(o?.charMask != null ? { charMask = o.charMask } : {})
  return {
    rendObj = ROBJ_BOX
    size = [o?.width != null ? px(o.width) : flex(), px(t.metric.row)]
    fillColor = t.colour.field
    borderColor = t.colour.border
    borderWidth = px(1)
    borderRadius = px(2)
    padding = [0, px(6)]
    clipChildren = true
    children = field
  }.__update(tipHandlers(o?.tip))
}

// Several lines (SqUI inputMultiline). value: Watched string. o: width, height, maxChars, onReturn
//    (when set, Enter calls it instead of a line break), readOnly
function multiline(value, o = {}) {
  let t = theme.of(o)
  let daRg = require("daRg")
  let id = {}
  let edit = daRg?.EditableText != null ? daRg.EditableText(value.get()) : null
  let body = (o?.readOnly ?? false) || edit == null
    ? @() { watch = value, rendObj = ROBJ_TEXTAREA, behavior = Behaviors.TextArea, preformatted = FMT_IGNORE_TAGS,
        text = value.get(), size = [flex(), SIZE_TO_CONTENT], font = t.font.body, fontSize = px(t.fontSize.body), color = t.colour.text }
    : {
        rendObj = ROBJ_TEXTAREA
        behavior = Behaviors.TextAreaEdit
        editableText = edit
        size = flex()
        font = t.font.body
        fontSize = px(t.fontSize.body)
        color = t.colour.text
        maxChars = o?.maxChars ?? 4096
        onChange = function(et) { value.set(et.text); call(o?.onChange, et.text) }
        onReturn = o?.onReturn == null ? null : @() o.onReturn(value.get())
        onFocus = @() keys.textFocus(id, true)
        onBlur = @() keys.textFocus(id, false)
        onDetach = @() keys.textFocus(id, false)
      }
  return {
    rendObj = ROBJ_BOX
    size = [o?.width != null ? px(o.width) : flex(), px(o?.height ?? 120)]
    fillColor = t.colour.field
    borderColor = t.colour.border
    borderWidth = px(1)
    padding = px(6)
    clipChildren = true
    behavior = Behaviors.WheelScroll
    children = body
  }
}

// A scroll view (SqUI scroll): content scrolls with the wheel (and the handler's scrollToX / scrollToY).
// o: width, height (design px; null = fill), horizontal, handler (a daRg ScrollHandler, to scroll from code)
function scroll(content, o = {}) {
  let handler = o?.handler ?? ScrollHandler()
  return {
    size = [o?.width != null ? px(o.width) : flex(), o?.height != null ? px(o.height) : flex()]
    behavior = Behaviors.WheelScroll
    scrollHandler = handler
    orientation = (o?.horizontal ?? false) ? O_HORIZONTAL : O_VERTICAL
    wheelStep = o?.wheelStep ?? 0.8
    clipChildren = true
    stopMouse = o?.stopMouse ?? false
    children = content
  }
}

// ---------------------------------------------------------------- popups, menus, tooltips
// A layer that floats over everything (zOrder) at pos, while isOpen. o: pos ([x, y] screen px, or a
// Watched), closeOnClickOutside (default true), onClose, hotkeys
function popup(isOpen, content, o = {}) {
  let t = theme.of(o)
  let close = function() { isOpen.set(false); call(o?.onClose) }
  return @() {
    watch = watching(isOpen, o?.pos)
    size = flex()
    children = !isOpen.get() ? null : [
      (o?.closeOnClickOutside ?? true) ? { size = [sw(100), sh(100)], pos = [0, 0], behavior = Behaviors.Button, onClick = @(...) close(), zOrder = 90 } : null
      {
        rendObj = ROBJ_BOX
        pos = posOf(o?.pos)
        fillColor = t.colour.popup
        borderColor = t.colour.borderHot
        borderWidth = px(1)
        borderRadius = px(t.metric.rounding)
        padding = px(4)
        flow = FLOW_VERTICAL
        zOrder = 91
        stopMouse = true
        hotkeys = [["Esc", close]].extend(o?.hotkeys ?? [])
        children = content
      }
    ]
  }
}

// Menu items: { label, onClick, checked (Watched bool), shortcut (text shown), disabled, icon (path),
// items (a submenu) } or { separator = true }. close is called after a pick.
// menuItems draws its own submenus; a function cannot name itself in its body, so it reaches
// itself through this holder (filled just below the function).
let menuSelf = {}
function menuItems(items, close, o = {}) {
  let t = theme.of(o)
  let out = []
  foreach (it in items) {
    if (it?.separator) {
      out.append({ rendObj = ROBJ_SOLID, size = [flex(), px(1)], color = t.colour.border, margin = [px(3), 0] })
      continue
    }
    let item = it
    let sf = Watched(0)
    let subOpen = Watched(false)
    out.append(@() {
      watch = watching(sf, subOpen, item?.checked, item?.disabled)
      rendObj = ROBJ_SOLID
      size = [px(o?.width ?? 200), px(t.metric.row)]
      color = (sf.get() & S_HOVER) && !val(item?.disabled) ? t.colour.buttonHot : 0
      padding = [0, px(8)]
      flow = FLOW_HORIZONTAL
      gap = px(8)
      valign = ALIGN_CENTER
      behavior = Behaviors.Button
      onElemState = function(s) { sf.set(s); if (item?.items != null) subOpen.set((s & S_HOVER) != 0) }
      onClick = function(...) {
        if (val(item?.disabled) || item?.items != null)
          return
        if (isWatched(item?.checked)) item.checked.set(!item.checked.get())
        call(item?.onClick)
        close()
      }
      children = [
        { size = [px(14), px(14)], children = val(item?.checked) ? { rendObj = ROBJ_SOLID, size = flex(), color = t.colour.accent }
            : item?.icon != null ? draw.image(item.icon, 0, 0, px(14), px(14)) : null }
        label(item.label, { color = val(item?.disabled) ? t.colour.dim : t.colour.text }).__update({ size = [flex(), SIZE_TO_CONTENT] })
        item?.shortcut == null ? null : label(item.shortcut, { color = t.colour.muted, fontSize = t.fontSize.small })
        item?.items == null ? null : label(">", { color = t.colour.muted })
        item?.items == null || !subOpen.get() ? null : {
          rendObj = ROBJ_BOX, pos = [px(o?.width ?? 200) - px(8), 0], fillColor = t.colour.popup, borderColor = t.colour.borderHot,
          borderWidth = px(1), padding = px(4), flow = FLOW_VERTICAL, zOrder = 92, stopMouse = true
          children = menuSelf.fn(item.items, close, o)
        }
      ]
    })
  }
  return out
}

menuSelf.fn <- menuItems

// A drop-down menu opened by a button (SqUI menu / menuBody).
function menu(caption, items, o = {}) {
  let isOpen = Watched(false)
  return {
    children = [
      button(caption, @() isOpen.set(!isOpen.get()), o)
      popup(isOpen, menuItems(items, @() isOpen.set(false), o), { pos = [0, px(theme.of(o).metric.row) + px(2)] })
    ]
  }
}

// A bar of menus (SqUI menuBar). menus: [{ title, items }]
let menuBar = @(menus, o = {}) {
  rendObj = ROBJ_SOLID
  color = theme.of(o).colour.titleBar
  size = [flex(), SIZE_TO_CONTENT]
  padding = px(2)
  flow = FLOW_HORIZONTAL
  gap = px(2)
  children = menus.map(@(m) menu(m.title, m.items, { small = true }.__update(o)))
}

// Right-click on `target` opens `items` at the cursor (SqUI contextMenu). Returns a wrapped target.
function contextMenu(target, items, o = {}) {
  let isOpen = Watched(false)
  let at = Watched([0, 0])
  return {
    children = [
      {
        behavior = Behaviors.Button
        eventPassThrough = true
        onClick = function(evt) {
          if ((evt?.button ?? 0) != 1)
            return
          let p = get_mouse_cursor_pos()
          at.set([p.x, p.y])
          isOpen.set(true)
        }
        children = target
      }
      popup(isOpen, menuItems(typeof items == "function" ? items() : items, @() isOpen.set(false), o), { pos = at })
    ]
  }
}

// Wrap any component so hovering it shows `tip` in the game's own tooltip box (a string or Watched).
let withTip = @(component, tip) { behavior = Behaviors.Button, eventPassThrough = true, children = component }.__update(tipHandlers(tip))

// A tooltip of our own (SqUI beginTooltip / tooltipContent): `content` shown in a box beside the cursor while
// `component` is hovered.
function richTip(component, content, o = {}) {
  let t = theme.of(o)
  let hovered = Watched(false)
  return @() {
    watch = hovered
    behavior = Behaviors.Button
    onHover = @(on) hovered.set(on)
    children = [
      component
      !hovered.get() ? null : {
        rendObj = ROBJ_BOX, pos = [px(16), px(20)], zOrder = 95, fillColor = t.colour.popup, borderColor = t.colour.border,
        borderWidth = px(1), borderRadius = px(t.metric.rounding), padding = px(t.metric.tooltipPad), flow = FLOW_VERTICAL
        children = typeof content == "function" ? content() : content
      }
    ]
  }
}

// ---------------------------------------------------------------- lists
// A drop-down list (SqUI select / combo). value: Watched index, or with multi = true a Watched array of
//    the ticked indices (the list stays open while ticking). o: multi, width, rows (per column), optionWidth
function select(options, value, o = {}) {
  let t = theme.of(o)
  let isOpen = Watched(false)
  let rows = o?.rows ?? 12
  let width = o?.width != null ? px(o.width) : flex()
  let optW = px(o?.optionWidth ?? (o?.width ?? 160))
  let sf = Watched(0)
  function shown() {
    let opts = val(options)
    if (!o?.multi)
      return opts?[value.get()] ?? (o?.placeholder ?? "")
    local text = ""
    foreach (i in value.get())
      text += (text == "" ? "" : ", ") + (opts?[i] ?? "")
    return text == "" ? (o?.placeholder ?? "") : text
  }
  function body() {
    let opts = val(options)
    let columns = []
    for (local start = 0; start < opts.len(); start += rows) {
      let list = []
      for (local i = start; i < opts.len() && i < start + rows; i++) {
        let idx = i
        list.append(selectable(opts[i], @() o?.multi ? value.get().indexof(idx) != null : value.get() == idx, function(...) {
          if (o?.multi) {
            let now = clone value.get()
            let had = now.indexof(idx)
            if (had == null) now.append(idx)
            else now.remove(had)
            now.sort()
            value.set(now)
            call(o?.onChange, now)
            return
          }
          value.set(idx)
          isOpen.set(false)
          call(o?.onChange, idx)
        }, { width = optW / px(1) }))
      }
      columns.append({ flow = FLOW_VERTICAL, children = list })
    }
    return [{ flow = FLOW_HORIZONTAL, children = columns }]
  }
  return @() {
    watch = watching(value, isOpen, sf, options)
    size = [width, px(t.metric.row)]
    children = [
      {
        rendObj = ROBJ_BOX
        size = flex()
        fillColor = (sf.get() & S_HOVER) ? t.colour.buttonHot : t.colour.field
        borderColor = isOpen.get() ? t.colour.borderHot : t.colour.border
        borderWidth = px(1)
        padding = [0, px(6)]
        flow = FLOW_HORIZONTAL
        valign = ALIGN_CENTER
        behavior = Behaviors.Button
        onElemState = @(s) sf.set(s)
        onClick = @(...) isOpen.set(!isOpen.get())
        children = [
          label(shown()).__update({ size = [flex(), SIZE_TO_CONTENT] })
          label(isOpen.get() ? "^" : "v", { color = t.colour.dim })
        ]
      }
      popup(isOpen, body(), { pos = [0, px(t.metric.row) + px(2)] })
    ]
  }.__update(tipHandlers(o?.tip))
}

// A scrolling list of rows (SqUI listBox). value: Watched index (or with o.multi a Watched array of indices).
function listBox(options, value, o = {}) {
  let t = theme.of(o)
  return scroll(@() {
    watch = watching(options, value)
    flow = FLOW_VERTICAL
    size = [flex(), SIZE_TO_CONTENT]
    children = mapi(val(options), function(opt, i) {
      let isOn = @() o?.multi ? value.get().indexof(i) != null : value.get() == i
      return selectable(opt, isOn, function(...) {
        if (o?.multi) {
          let now = clone value.get()
          let at = now.indexof(i)
          if (at == null) now.append(i)
          else now.remove(at)
          value.set(now)
        }
        else
          value.set(i)
        call(o?.onChange, value.get())
      }, { onDoubleClick = o?.onActivate == null ? null : @() o.onActivate(i) })
    })
  }, { width = o?.width ?? 220, height = o?.height ?? (t.metric.row * (o?.rows ?? 8)), style = o?.style })
}

// A table (SqUI table). o:
//   columns  [{ title, width (design px; null = share the rest), key (row field) or cell = function(row, i) -> component|string,
//              align (-1 / 0 / 1), sort = true (click the title to sort by key) }]
//   rows     Watched array of tables (or a plain array)
//   selected Watched index (null: rows are not selectable); multi = true for a Watched array
//   onActivate(i) on a double click; height (design px); rowHeight
function table(o) {
  let t = theme.of(o)
  let sortBy = Watched(o?.sortColumn ?? -1)
  let desc = Watched(false)
  let rh = o?.rowHeight ?? t.metric.row
  let colW = @(c) c?.width != null ? px(c.width) : flex()
  function header() {
    return @() {
      watch = [sortBy, desc]
      rendObj = ROBJ_SOLID
      color = t.colour.titleBar
      size = [flex(), px(rh)]
      flow = FLOW_HORIZONTAL
      valign = ALIGN_CENTER
      children = mapi(o.columns, function(c, i) {
        let mark = sortBy.get() == i ? (desc.get() ? " v" : " ^") : ""
        return {
          size = [colW(c), flex()]
          padding = [0, px(6)]
          valign = ALIGN_CENTER
          behavior = (c?.sort ?? false) ? Behaviors.Button : null
          onClick = function(...) {
            if (sortBy.get() == i) desc.set(!desc.get())
            else { sortBy.set(i); desc.set(false) }
            call(o?.onSort, i, desc.get())
          }
          children = label($"{c.title}{mark}", { color = t.colour.title, fontSize = t.fontSize.small })
        }
      })
    }
  }
  function sorted() {
    let rows = clone val(o.rows)
    let order = mapi(rows, @(_, i) i)
    let si = sortBy.get()
    if (si >= 0 && o.columns[si]?.key != null) {
      let key = o.columns[si].key
      order.sort(@(a, b) desc.get() ? ((rows[b]?[key] ?? "") <=> (rows[a]?[key] ?? "")) : ((rows[a]?[key] ?? "") <=> (rows[b]?[key] ?? "")))
    }
    return order.map(@(i) [i, rows[i]])
  }
  function cell(c, r, i) {
    let v = c?.cell != null ? c.cell(r, i) : (r?[c?.key] ?? "")
    let content = typeof v == "table" || typeof v == "function" ? v : label(v.tostring(), { color = r?.colour ?? t.colour.text })
    return { size = [colW(c), flex()], padding = [0, px(6)], valign = ALIGN_CENTER, clipChildren = true,
      halign = (c?.align ?? -1) < 0 ? ALIGN_LEFT : c.align == 0 ? ALIGN_CENTER : ALIGN_RIGHT, children = content }
  }
  let body = @() {
    watch = watching(o.rows, sortBy, desc, o?.selected)
    flow = FLOW_VERTICAL
    size = [flex(), SIZE_TO_CONTENT]
    children = sorted().map(function(pair) {
      let i = pair[0]
      let r = pair[1]
      let cells = { flow = FLOW_HORIZONTAL, size = flex(), children = o.columns.map(@(c) cell(c, r, i)) }
      if (o?.selected == null)
        return { size = [flex(), px(rh)], children = cells }
      let isOn = @() o?.multi ? o.selected.get().indexof(i) != null : o.selected.get() == i
      return selectable(cells, isOn, function(...) {
        if (o?.multi) {
          let now = clone o.selected.get()
          let at = now.indexof(i)
          if (at == null) now.append(i)
          else now.remove(at)
          o.selected.set(now)
        }
        else
          o.selected.set(i)
        call(o?.onSelect, i)
      }, { height = rh, onDoubleClick = o?.onActivate == null ? null : @() o.onActivate(i) })
    })
  }
  return {
    rendObj = ROBJ_BOX
    fillColor = t.colour.field
    borderColor = t.colour.border
    borderWidth = px(1)
    size = [o?.width != null ? px(o.width) : flex(), o?.height != null ? px(o.height) : SIZE_TO_CONTENT]
    flow = FLOW_VERTICAL
    children = [header(), o?.height != null ? scroll(body, { height = o.height - rh - 2, style = o?.style }) : body]
  }
}

// A tree (SqUI tree). nodes: [{ id, label, children = [...] }] (or a Watched of that). o: open (Watched table
// of id -> true), selected (Watched id), onClick(node), onActivate(node)
function tree(nodes, o = {}) {
  let t = theme.of(o)
  let open = o?.open ?? Watched({})
  let selected = o?.selected ?? Watched(null)
  function branch(list, depth) {
    let out = []
    foreach (n in list) {
      let node = n
      let kids = node?.children ?? []
      out.append(selectable(row([
        { size = [px(t.metric.indent * depth), 0] }
        kids.len() == 0 ? { size = [px(12), 0] } : label(open.get()?[node.id] ? "-" : "+", { color = t.colour.muted, width = 12 })
        label(node.label)
      ], { gap = 4 }), @() selected.get() == node.id, function(...) {
        if (kids.len() > 0)
          open.mutate(function(v) { v[node.id] <- !(v?[node.id] ?? false) })
        selected.set(node.id)
        call(o?.onClick, node)
      }, { onDoubleClick = o?.onActivate == null ? null : @() o.onActivate(node) }))
      if (kids.len() > 0 && (open.get()?[node.id] ?? false))
        out.extend(branch(kids, depth + 1))
    }
    return out
  }
  return @() { watch = watching(open, selected, nodes), flow = FLOW_VERTICAL, size = [flex(), SIZE_TO_CONTENT], children = branch(val(nodes), 0) }
}

// A text log that keeps the newest lines (SqUI textOutput). lines: Watched array of strings. o: height,
// width, follow (stay at the bottom while new lines come; default true), max (lines kept)
function textOutput(lines, o = {}) {
  let handler = ScrollHandler()
  if (o?.follow ?? true)
    lines.subscribe(@(_) handler.scrollToY(1000000))
  return scroll(@() {
    watch = lines
    flow = FLOW_VERTICAL
    size = [flex(), SIZE_TO_CONTENT]
    children = (o?.max != null && lines.get().len() > o.max ? lines.get().slice(-o.max) : lines.get()).map(@(l) paragraph(l, { style = o?.style }))
  }, { width = o?.width, height = o?.height ?? 160, handler, style = o?.style })
}

// ---------------------------------------------------------------- containers
// A header that opens and closes its children (SqUI collapse / tree node). open: Watched bool (default closed).
// o: onClose (adds an x that calls it)
function collapse(title, children, o = {}) {
  let t = theme.of(o)
  let open = o?.open ?? Watched(false)
  let sf = Watched(0)
  return @() {
    watch = [open, sf]
    flow = FLOW_VERTICAL
    size = [flex(), SIZE_TO_CONTENT]
    children = [
      {
        rendObj = ROBJ_SOLID
        size = [flex(), px(t.metric.row)]
        color = (sf.get() & S_HOVER) ? t.colour.buttonHot : t.colour.titleBar
        padding = [0, px(6)]
        flow = FLOW_HORIZONTAL
        gap = px(6)
        valign = ALIGN_CENTER
        behavior = Behaviors.Button
        onElemState = @(s) sf.set(s)
        onClick = function(...) { open.set(!open.get()); call(o?.onChange, open.get()) }
        children = [
          label(open.get() ? "-" : "+", { color = t.colour.muted })
          label(val(title)).__update({ size = [flex(), SIZE_TO_CONTENT] })
          o?.onClose == null ? null : smallButton("x", o.onClose)
        ]
      }
      !open.get() ? null : {
        flow = FLOW_VERTICAL, size = [flex(), SIZE_TO_CONTENT], padding = [px(4), 0, px(4), px(t.metric.indent)], gap = px(t.metric.gap)
        children = typeof children == "function" ? children() : children
      }
    ]
  }
}

// Tabs (SqUI tabs). pages: [{ title, content (component or function -> component), tip }]. active: Watched index.
function tabs(pages, active = null, o = {}) {
  let t = theme.of(o)
  let current = active ?? Watched(0)
  return @() {
    watch = current
    flow = FLOW_VERTICAL
    size = o?.size ?? [flex(), flex()]
    gap = px(6)
    children = [
      {
        flow = FLOW_HORIZONTAL
        gap = px(2)
        children = mapi(pages, @(p, i) button(p.title, function() { current.set(i); call(o?.onChange, i) }, { active = current.get() == i, tip = p?.tip }))
      }
      { rendObj = ROBJ_SOLID, size = [flex(), px(1)], color = t.colour.border }
      {
        size = flex()
        children = typeof pages?[current.get()]?.content == "function" ? pages[current.get()].content() : pages?[current.get()]?.content
      }
    ]
  }
}

// A window (SqUI window): a title bar to drag it by, a close box, optional resize grip.
// o: title (string or Watched), pos (Watched [x, y] screen px; kept where the player drags it), width,
//    height (design px; null = fit), children, onClose (null = no close box), resizable (o.size is then a
//    Watched [w, h] in design px), hotkeys, collapsible, raise (bring to front when clicked: zOrder)
function window(o) {
  let t = theme.of(o)
  let pos = o?.pos ?? Watched([px(200), px(150)])
  let size = o?.resizable ? (o?.size ?? Watched([o?.width ?? 400, o?.height ?? 300])) : null
  let folded = Watched(false)
  return @() {
    watch = watching(pos, size, folded)
    pos = pos.get()
    size = size != null ? [px(size.get()[0]), folded.get() ? SIZE_TO_CONTENT : px(size.get()[1])]
      : [px(o?.width ?? 400), o?.height != null && !folded.get() ? px(o.height) : SIZE_TO_CONTENT]
    rendObj = ROBJ_BOX
    fillColor = t.colour.window
    borderColor = t.colour.border
    borderWidth = px(t.metric.border)
    borderRadius = px(t.metric.windowRounding)
    flow = FLOW_VERTICAL
    stopMouse = true
    zOrder = o?.zOrder
    hotkeys = o?.hotkeys
    children = [
      {
        rendObj = ROBJ_SOLID
        color = t.colour.titleBar
        size = [flex(), px(t.metric.titleBar)]
        padding = [0, px(4), 0, px(8)]
        flow = FLOW_HORIZONTAL
        gap = px(4)
        valign = ALIGN_CENTER
        behavior = Behaviors.MoveResize
        moveResizeModes = MR_AREA
        onMoveResize = function(dx, dy, _dw, _dh) {
          let p = pos.get()
          pos.set([p[0] + dx, p[1] + dy])
          return {}
        }
        children = [
          label(o?.title ?? "", { color = t.colour.title }).__update({ size = [flex(), SIZE_TO_CONTENT] })
          o?.collapsible ? smallButton(folded.get() ? "+" : "-", @() folded.set(!folded.get()), { width = 22 }) : null
          o?.onClose == null ? null : smallButton("x", o.onClose, { width = 22 })
        ]
      }
      folded.get() ? null : {
        size = [flex(), size != null || o?.height != null ? flex() : SIZE_TO_CONTENT]
        flow = FLOW_VERTICAL
        padding = px(t.metric.pad)
        gap = px(t.metric.gap)
        clipChildren = true
        children = typeof o?.children == "function" ? o.children() : o?.children
      }
      size == null || folded.get() ? null : {
        size = [px(12), px(12)], hplace = ALIGN_RIGHT, vplace = ALIGN_BOTTOM, rendObj = ROBJ_SOLID, color = t.colour.border
        behavior = Behaviors.MoveResize
        moveResizeModes = MR_AREA
        onMoveResize = function(dx, dy, _dw, _dh) {
          let s = size.get()
          let k = px(100) / 100.0
          let w = s[0] + dx / k
          let h = s[1] + dy / k
          size.set([w < 160 ? 160 : w, h < 80 ? 80 : h])
          return {}
        }
      }
    ]
  }
}

// A window that takes one of the game's scroll slots while it is open: what is there closes, and a scroll
// the player opens later closes this one (SqUI gamePanelWindow). isOpen: Watched bool. content: a component.
// o: side ("left", "right" or "centre"), onEvicted (the game took the slot)
function gamePanel(isOpen, content, o = {}) {
  local slot = null
  local waited = false // no slots in this engine: the scrolls closed by hand are gone now
  let panels = gameUi?.panels
  let owns = panels?.take != null
  function evicted() {
    if (owns)
      return slot != null && !panels.held(slot)
    let count = panels?.count() ?? 0
    if (count == 0)
      waited = true
    return waited && count > 0
  }
  let holder = {
    size = flex()
    behavior = Behaviors.RtPropUpdate
    onAttach = function(_elem) {
      waited = false
      if (owns)
        slot = panels.take(o?.side ?? "left")
      else
        panels?.close(true)
    }
    update = function() {
      if (isOpen.get() && evicted()) {
        slot = null
        waited = false
        isOpen.set(false)
        call(o?.onEvicted)
      }
      return {}
    }
    onDetach = function() {
      if (slot != null)
        panels.release(slot)
      else if (!owns && waited)
        panels?.restore()
      slot = null
      waited = false
    }
    children = content
  }
  return @() { watch = isOpen, size = flex(), children = isOpen.get() ? holder : null }
}

// A dimmed backdrop and a centred box that takes all input while isOpen (SqUI modal).
// o: title, width, closeOnBackdrop (default true), closeOnEsc (default true), onClose
function modal(isOpen, content, o = {}) {
  let t = theme.of(o)
  let close = function() { isOpen.set(false); call(o?.onClose) }
  return @() {
    watch = isOpen
    size = [sw(100), sh(100)]
    children = !isOpen.get() ? null : {
      size = flex()
      rendObj = ROBJ_SOLID
      color = t.colour.backdrop
      zOrder = 80
      stopMouse = true
      behavior = Behaviors.Button
      onClick = @(...) (o?.closeOnBackdrop ?? true) ? close() : null
      hotkeys = (o?.closeOnEsc ?? true) ? [["Esc", close]] : null
      halign = ALIGN_CENTER
      valign = ALIGN_CENTER
      children = {
        rendObj = ROBJ_BOX
        size = [px(o?.width ?? 420), SIZE_TO_CONTENT]
        fillColor = t.colour.window
        borderColor = t.colour.borderHot
        borderWidth = px(1)
        borderRadius = px(t.metric.windowRounding)
        padding = px(t.metric.pad * 2)
        flow = FLOW_VERTICAL
        gap = px(t.metric.gap * 2)
        stopMouse = true
        behavior = Behaviors.Button // eats the click so the backdrop does not close
        children = [o?.title == null ? null : heading(o.title)].extend(typeof content == "function" ? [content()] : typeof content == "array" ? content : [content])
      }
    }
  }
}

// A yes / no question in a modal. onAnswer(true / false).
function confirm(isOpen, question, onAnswer, o = {}) {
  return modal(isOpen, [
    paragraph(question)
    row([fill(), button(o?.no ?? "No", function() { isOpen.set(false); onAnswer(false) }), button(o?.yes ?? "Yes", function() { isOpen.set(false); onAnswer(true) })])
  ], { title = o?.title, width = o?.width ?? 380, closeOnBackdrop = false })
}

// ---------------------------------------------------------------- drag and drop
// Something the player can pick up (data travels to the drop target). o: onDragMode(on)
let draggable = @(component, data, o = {}) {
  behavior = Behaviors.DragAndDrop
  dropData = data
  onDragMode = @(on, _d) call(o?.onDragMode, on)
  onClick = o?.onClick
  children = component
}
// Where it can be dropped. canDrop(data) -> bool (default true).
let dropTarget = @(component, onDrop, canDrop = null) {
  behavior = Behaviors.DragAndDrop
  canDrop = canDrop ?? @(_d) true
  onDrop = onDrop
  children = component
}

// Keys anywhere while it is on screen (SqUI shortcuts): [["^L.Ctrl S", fn], ...]
let shortcuts = @(list) { hotkeys = list }

return {
  isWatched, val, watching, call, mapi, tipHandlers,
  row, col, spacer, fill, separator, group,
  label, heading, muted, paragraph, bullet, labelValue, link,
  button, smallButton, arrowButton, imageButton,
  checkbox, toggle, radio, selectable,
  slider, stepper, progress,
  input, multiline,
  popup, menuItems, menu, menuBar, contextMenu, withTip, richTip,
  select, listBox, table, tree, textOutput,
  scroll, collapse, tabs, window, gamePanel, modal, confirm,
  draggable, dropTarget, shortcuts
}
