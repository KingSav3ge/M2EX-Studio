// ############################################################################
// ui/dlva/draw.nut - drawing for the DLVA UI framework: shapes, images, text, vector canvas,
// shaders, render targets, masks and transforms. Everything returns a plain daRg component.
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Covers SqUI's canvas calls (drawRect, drawRoundedRect, drawLine, drawCircle, drawTriangle,
// drawImageNine / Sliced, drawText, shader / runShader, target / captureToTarget / drawTarget,
// blurTarget, drawRadial, drawRoundedGradient, pushClip / pushRoundedClip, pushTransform /
// pushOpacity / pushTint / pushBlend) and daRg's render objects, for M2EX and REX alike.
//
// Sizes and positions are in screen pixels: wrap design pixels in theme.px(). `o` is an optional
// table merged over the result, so any daRg property can be added.
// ############################################################################

let { Picture, calc_str_box } = require("daRg")
let { Behaviors } = require("ui.lib")
let theme = require("ui.dlva.theme")
let { gameUi } = require("ui.dlva.game")

let pictures = {}
function pic(path) {
  if (path == null)
    return null
  if (!(path in pictures))
    pictures[path] <- Picture(path)
  return pictures[path]
}

let at = @(x, y, w, h) { pos = [x, y], size = [w, h] }

// ---------------------------------------------------------------- shapes
let rect = @(x, y, w, h, color, o = {}) at(x, y, w, h).__update({ rendObj = ROBJ_SOLID, color }).__update(o)

// fill, border colour, border width, corner radius (a number or [tl, tr, br, bl])
let box = @(x, y, w, h, fill, border = 0, borderWidth = 0, radius = 0, o = {})
  at(x, y, w, h).__update({ rendObj = ROBJ_BOX, fillColor = fill, borderColor = border, borderWidth, borderRadius = radius }).__update(o)

let frame = @(x, y, w, h, color, width = 1, o = {})
  at(x, y, w, h).__update({ rendObj = ROBJ_FRAME, color, borderWidth = width }).__update(o)

// ---------------------------------------------------------------- vector canvas
// Commands for canvas(): coordinates are percent of the canvas box (0..100), as daRg's
// ROBJ_VECTOR_CANVAS takes them. Colours and widths change for the commands after them.
let cmd = {
  color = @(c) [VECTOR_COLOR, c]
  fill = @(c) [VECTOR_FILL_COLOR, c]
  width = @(w) [VECTOR_WIDTH, w]
  opacity = @(a) [VECTOR_OPACITY, a]
  line = @(...) [VECTOR_LINE].extend(vargv)                       // x1, y1, x2, y2, ... a polyline
  dashed = @(x1, y1, x2, y2, dash, space) [VECTOR_LINE_DASHED, x1, y1, x2, y2, dash, space]
  rect = @(x, y, w, h) [VECTOR_RECTANGLE, x, y, w, h]
  ellipse = @(cx, cy, rx, ry) [VECTOR_ELLIPSE, cx, cy, rx, ry]
  circle = @(cx, cy, r) [VECTOR_ELLIPSE, cx, cy, r, r]
  sector = @(cx, cy, rx, ry, from, to) [VECTOR_SECTOR, cx, cy, rx, ry, from, to]
  poly = @(...) [VECTOR_POLY].extend(vargv)                       // x1, y1, x2, y2, ... filled
  triangle = @(x1, y1, x2, y2, x3, y3) [VECTOR_POLY, x1, y1, x2, y2, x3, y3]
}

// canvas(x, y, w, h, commands) or canvas(x, y, w, h, function(api, rect) { ... }) for daRg's
// scripted draw. stroke / fill / width set the starting colours.
function canvas(x, y, w, h, drawing, o = {}) {
  let c = at(x, y, w, h).__update({
    rendObj = ROBJ_VECTOR_CANVAS
    color = o?.stroke ?? 0xFFFFFFFF
    fillColor = o?.fill ?? 0
    lineWidth = o?.width ?? 2
  })
  if (typeof drawing == "function")
    c.draw <- drawing
  else
    c.commands <- drawing
  foreach (k, v in o)
    if (k != "stroke" && k != "fill" && k != "width")
      c[k] <- v
  return c
}

// One-call shapes on a canvas the size of the shape.
let line = @(x1, y1, x2, y2, color, width = 1)
  canvas(x1 < x2 ? x1 : x2, y1 < y2 ? y1 : y2, (x2 - x1 < 0 ? x1 - x2 : x2 - x1) + 1, (y2 - y1 < 0 ? y1 - y2 : y2 - y1) + 1,
    [cmd.line(x1 <= x2 ? 0 : 100, y1 <= y2 ? 0 : 100, x1 <= x2 ? 100 : 0, y1 <= y2 ? 100 : 0)], { stroke = color, width })
let circle = @(cx, cy, r, fill, stroke = 0, width = 0)
  canvas(cx - r, cy - r, 2 * r, 2 * r, [cmd.circle(50, 50, 50, 50)], { stroke, fill, width })
let roundedRect = @(x, y, w, h, fill, radius, border = 0, borderWidth = 0) box(x, y, w, h, fill, border, borderWidth, radius)

// ---------------------------------------------------------------- images and text
// o: color (tint), keepAspect, flipX, flipY, saturate (0..1), fallback (path)
function image(path, x, y, w, h, o = {}) {
  let c = at(x, y, w, h).__update({ rendObj = ROBJ_IMAGE, image = pic(path), color = o?.color ?? 0xFFFFFFFF })
  if (o?.keepAspect != null) c.keepAspect <- o.keepAspect ? KEEP_ASPECT_FIT : KEEP_ASPECT_NONE
  if (o?.saturate != null) c.picSaturate <- o.saturate
  if (o?.fallback != null) c.fallbackImage <- pic(o.fallback)
  foreach (k in ["flipX", "flipY", "brightness", "opacity", "transform", "key"])
    if (k in o) c[k] <- o[k]
  return c
}

// Nine-slice: `slice` texture pixels kept at each edge ([t, r, b, l] or one number), drawn
// `edge` screen pixels thick (default: the same, scaled).
function nine(path, x, y, w, h, slice, o = {}) {
  let tex = typeof slice == "array" ? slice : [slice, slice, slice, slice]
  let e = o?.edge ?? tex.map(@(v) theme.px(v))
  return at(x, y, w, h).__update({
    rendObj = ROBJ_9RECT, image = pic(path), texOffs = tex, screenOffs = typeof e == "array" ? e : [e, e, e, e]
    color = o?.color ?? 0xFFFFFFFF
  })
}

// Is a screen point on a solid pixel of a picture drawn in this box (SqUI imageHitTest)? For buttons
// that are not rectangles. True inside the box where the engine cannot say.
function hitImage(path, x, y, w, h, px, py) {
  if (px < x || py < y || px >= x + w || py >= y + h)
    return false
  try {
    if (gameUi?.input.imageHit != null)
      return gameUi.input.imageHit(path, x, y, w, h, px, py)
    return ::UI.imageHitTest(::UI.loadTexture(path), x.tointeger(), y.tointeger(), w.tointeger(), h.tointeger(), px.tointeger(), py.tointeger())
  }
  catch (_e) {
    return true
  }
}

// How large a line of text will be drawn, as [w, h] in screen px (SqUI textSize). o: font, fontSize.
function textSize(str, o = {}) {
  let t = theme.of(o)
  return calc_str_box(str, { font = o?.font ?? t.font.body, fontSize = o?.fontSize ?? theme.px(t.fontSize.body) })
}

// A picture's own size as [w, h] (SqUI imageSize), or null until it has loaded.
function pictureSize(path) {
  try {
    let s = pic(path)?.getLoadedPicSize()
    return s == null || s.x <= 0 ? null : [s.x, s.y]
  }
  catch (_e) {
    return null
  }
}

// Text in a box: align -1 left, 0 centre, 1 right. o: font, fontSize, color, shadow (bool), valign
function text(str, x, y, w, h, o = {}) {
  let t = theme.of(o)
  let txt = {
    rendObj = ROBJ_TEXT
    text = str
    font = o?.font ?? t.font.body
    fontSize = o?.fontSize ?? theme.px(t.fontSize.body)
    color = o?.color ?? t.colour.text
    fontFx = (o?.shadow ?? false) ? FFT_SHADOW : FFT_NONE
    fontFxColor = 0xFF000000
  }
  if (w <= 0 || h <= 0)
    return txt.__update({ pos = [x, y] })
  let align = o?.align ?? -1
  return at(x, y, w, h).__update({
    clipChildren = true
    halign = align < 0 ? ALIGN_LEFT : align == 0 ? ALIGN_CENTER : ALIGN_RIGHT
    valign = o?.valign ?? ALIGN_CENTER
    children = txt
  })
}

// Wrapped text, line breaks kept. o: font, fontSize, color, tags (true = daRg colour tags)
function paragraph(str, x, y, w, h, o = {}) {
  let t = theme.of(o)
  return at(x, y, w, h).__update({
    clipChildren = true
    children = {
      rendObj = ROBJ_TEXTAREA
      behavior = Behaviors.TextArea
      preformatted = (o?.tags ?? false) ? 0 : FMT_IGNORE_TAGS   // no FMT_KEEP_SPACES: it starts wrapped lines with a space
      text = str
      size = [w, SIZE_TO_CONTENT]
      font = o?.font ?? t.font.body
      fontSize = o?.fontSize ?? theme.px(t.fontSize.body)
      color = o?.color ?? t.colour.text
    }
  })
}

// ---------------------------------------------------------------- bars
let progressBar = @(x, y, w, h, value, fg, bg = 0x64646464)
  at(x, y, w, h).__update({ rendObj = ROBJ_PROGRESS_LINEAR, fValue = value, fgColor = fg, bgColor = bg })
let progressRing = @(x, y, size, value, fg, bg = 0x64646464, imagePath = null)
  at(x, y, size, size).__update({ rendObj = ROBJ_PROGRESS_CIRCULAR, fValue = value, fgColor = fg, bgColor = bg })
    .__update(imagePath == null ? {} : { image = pic(imagePath) })

// ---------------------------------------------------------------- shaders and render targets
// A pixel shader over the box (see the engine's docs/scripting/darg_shaders.md). o: params (array
// or function(rect)), source / source2 ("rt:<name>" or a picture path), backdrop, blend
// ("premultiplied", "alpha", "additive", "opaque"), output ("rt:<name>": run as a pass), outputScale.
//
// Shaders and render targets are new in daRg and may be missing from a stable build. hasShaders says
// whether this build has them (::dlvaUIArt.caps.shaders = false turns them off by hand). Without them
// each helper draws its `fallback` (a plain box, or nothing) and a render target draws its children
// straight to the screen.
function robj(name) {
  try { if (name in getconsttable()) return getconsttable()[name] } catch (_e) {}
  try { if (name in getroottable()) return getroottable()[name] } catch (_e) {}
  return null
}
let ROBJ_SHADER_ = robj("ROBJ_SHADER")
let ROBJ_TARGET_ = robj("ROBJ_RENDER_TARGET")
function artCap(name) {
  try { return ::dlvaUIArt?.caps?[name] } catch (_e) {}
  try { return require("ui.art")?.kit?.caps?[name] } catch (_e) { return null }
}
let hasShaders = ROBJ_SHADER_ != null && ROBJ_TARGET_ != null && artCap("shaders") != false

function shader(file, x, y, w, h, o = {}) {
  if (!hasShaders)
    return at(x, y, w, h).__update(o?.fallback ?? {})
  let c = at(x, y, w, h).__update({ rendObj = ROBJ_SHADER_, shader = file })
  foreach (k, v in o) {
    if (k == "fallback")
      continue
    if (k == "blend")
      c.blendMode <- v
    else if ((k == "source" || k == "source2") && typeof v == "string" && v.indexof("rt:") != 0)
      c[k] <- pic(v)
    else
      c[k] <- v
  }
  return c
}

// Draw children into a named render target instead of the screen (SqUI captureBegin / captureToTarget).
let target = @(name, x, y, w, h, children, clear = true) hasShaders
  ? at(x, y, w, h).__update({ rendObj = ROBJ_TARGET_, target = $"rt:{name}", clear, children })
  : at(x, y, w, h).__update({ children })

// A premultiplied colour as the straight [r, g, b, a] 0..1 the shipped shaders take.
function straight(c) {
  let a = ((c >> 24) & 0xFF) / 255.0
  if (a <= 0)
    return [0.0, 0.0, 0.0, 0.0]
  let ch = @(v) (v / 255.0 / a) > 1.0 ? 1.0 : (v / 255.0 / a)
  return [ch((c >> 16) & 0xFF), ch((c >> 8) & 0xFF), ch(c & 0xFF), a]
}

// The base game ships these shaders in data/ui/shaders, for M2EX and REX alike.
const SH = "ui/shaders/"

// Show a render target where it was captured (SqUI drawTarget). screen = false stretches it over the box.
let showTarget = @(name, x, y, w, h, screen = true, o = {})
  shader($"{SH}image.hlsl", x, y, w, h, { source = $"rt:{name}", params = [[screen ? 1 : 0]] }.__update(o))

// Blur a render target into another (SqUI blurTarget): two passes, horizontal into `tmp`, then
// vertical into `into`. Put the result on screen with showTarget(into, ...). Order is draw order.
let blurPasses = @(name, into, tmp, radius = 2) [
  shader($"{SH}blur.hlsl", 0, 0, 1, 1, { source = $"rt:{name}", params = [[radius, 0, 0, 1]], output = $"rt:{tmp}" })
  shader($"{SH}blur.hlsl", 0, 0, 1, 1, { source = $"rt:{tmp}", params = [[0, radius, 0, 1]], output = $"rt:{into}" })
]

// Frosted glass: what is already drawn under the box, blurred.
let frosted = @(x, y, w, h, radius = 3, key = "dlva_frost") {
  children = [
    shader($"{SH}blur.hlsl", 0, 0, 1, 1, { backdrop = true, params = [[radius, 0, 2, 1]], output = $"rt:{key}" })
    shader($"{SH}blur.hlsl", x, y, w, h, { source = $"rt:{key}", params = [[0, radius, 0, 1]] })
  ]
}

// Radial gradient (SqUI drawRadial). centre and radius in box pixels; radius 0 = centred, half the shorter side.
let radial = @(x, y, w, h, inner, outer, cx = 0, cy = 0, radius = 0)
  shader($"{SH}radial.hlsl", x, y, w, h, { params = [straight(inner), straight(outer), [cx, cy, radius, 0]],
    fallback = { rendObj = ROBJ_SOLID, color = outer } })

// Rounded box with a linear gradient and an optional border (SqUI drawRoundedGradient).
// angle: 0 = top to bottom, 90 = left to right.
let roundedGradient = @(x, y, w, h, from, to, radius = 4, angle = 0, borderWidth = 0, border = 0)
  shader($"{SH}rounded_gradient.hlsl", x, y, w, h, { params = [straight(from), straight(to), [radius, angle, borderWidth, 0], straight(border)],
    fallback = { rendObj = ROBJ_BOX, fillColor = from, borderRadius = radius, borderWidth, borderColor = border } })

// Darken (or tint) towards the edges. inner / outer: 0..1 from the centre to the corner.
let vignette = @(x, y, w, h, edge = 0xC0000000, inner = 0.5, outer = 1.0)
  shader($"{SH}vignette.hlsl", x, y, w, h, { params = [straight(edge), [inner, outer, 0, 0]] })

// Outer glow or drop shadow from a captured shape's alpha (target `name`, screen-sized).
let glow = @(name, x, y, w, h, colour, radius = 8, strength = 1.0, dx = 0, dy = 0, knockout = true)
  shader($"{SH}glow.hlsl", x, y, w, h, { source = $"rt:{name}",
    params = [straight(colour), [radius, strength, dx, dy], [1, knockout ? 1 : 0, 0, 0]] })

let clipBox = @(x, y, w, h, children) at(x, y, w, h).__update({ clipChildren = true, children })

// Children clipped to a rounded box (SqUI pushRoundedClip): captured into `name`, drawn through the mask.
let roundedClip = @(name, x, y, w, h, radius, children) !hasShaders ? clipBox(x, y, w, h, children) : {
  children = [
    target(name, x, y, w, h, children)
    shader($"{SH}rounded_mask.hlsl", x, y, w, h, { source = $"rt:{name}", params = [[radius, 1]] })
  ]
}

// ---------------------------------------------------------------- clip, mask, transform, opacity
// SqUI pushClip / pushRoundedClip / pushTransform / pushOpacity / pushTint as wrappers.
let clip = clipBox
let mask = @(path, x, y, w, h, children) at(x, y, w, h).__update({ rendObj = ROBJ_MASK, image = pic(path), children })
// transform: { rotate = degrees, scale = [sx, sy], translate = [dx, dy], pivot = [0..1, 0..1] }
let transformed = @(t, child) { size = SIZE_TO_CONTENT, transform = t, children = child }
let rotate = @(degrees, child, pivot = [0.5, 0.5]) transformed({ rotate = degrees, pivot }, child)
let scaled = @(sx, sy, child, pivot = [0.5, 0.5]) transformed({ scale = [sx, sy], pivot }, child)
let faded = @(opacity, child) { size = SIZE_TO_CONTENT, opacity, children = child }

// The value a hex colour has with its alpha changed (premultiplied in, premultiplied out).
function alpha(c, a) {
  let old = (c >> 24) & 0xFF
  if (old == 0)
    return 0
  let f = @(v) ((v * a / old) & 0xFF)
  return (a << 24) | (f((c >> 16) & 0xFF) << 16) | (f((c >> 8) & 0xFF) << 8) | f(c & 0xFF)
}

// Readable ink for a background: dark on light, light on dark (SqUI contrastText).
function contrast(c) {
  let luma = 0.299 * ((c >> 16) & 0xFF) + 0.587 * ((c >> 8) & 0xFF) + 0.114 * (c & 0xFF)
  return luma > 140 ? 0xFF1A140E : 0xFFF0E8D8
}

return {
  hasShaders, pic, at, rect, box, frame, cmd, canvas, line, circle, roundedRect, image, nine, text, paragraph,
  progressBar, progressRing, shader, target, straight, showTarget, textSize, pictureSize, hitImage, blurPasses, frosted, radial, vignette, glow, roundedGradient, roundedClip,
  clip, mask, transformed, rotate, scaled, faded, alpha, contrast
}
