// ============================================================================
// dlva/panel_kit.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// The panel kit (::dlvaUI) shared by the M2EX and the REX set. It holds no engine-specific code: each
// set's 00_panel_kit.nut fills ::dlvaUIArt with that game's art folder, scroll names, icons, colours and
// caps, then requires this file. Change the look of one game in its own 00_panel_kit.nut; change how
// the kit works here, once, for both.
//
// Everything draws on the daRg overlay layer through ::uiTools (script/ui/panel_kit_renderer.nut), the
// UI framework both engines ship. The kit does not use the old ::UI toolkit.
//
// Launcher strip of medallion buttons, one window at a time, pages, plaque buttons and tabs, bars,
// checkboxes, steppers, wrapped text, tooltips (the game's own tooltip box), mouse-wheel scrolling.
//
// A screen registers with
//   kit.register({ id, title, tip, icon, order, draw = function(area) { ... } })
// and draws inside area = { x, y, w, h } with the kit's immediate calls (k.label, k.button, ...).
// A screen may instead (or as well) give
//   view = function(ctx) -> daRg component
// for a declarative screen: the renderer builds it once per scene and places it in the window body.
// ctx = { w, h, px } (px turns 1080-design pixels into screen pixels). require("daRg") inside view,
// not at the top of your module: the scene only exists once the renderer calls you.
//
// ::dlvaUIArt keys (see either 00_panel_kit.nut for a full example):
//   engine   "m2ex" or "rex"
//   dir      art folder, e.g. "data/ui_hd/dlva_panels/", or null to draw plain frames and icons without art files
//   colours  { body, gold, muted, dim, good, bad, warn, ink, on } as [r, g, b]; "on" is the text of a selected tab
//   window   { w, h } in design pixels
//   back     [r, g, b, a] drawn solid under the window art, so the map never shows through it
//   scrolls  names of the game's large scrolls; the launcher bar hides while one is open
//   icons    { key = icon } for kit.iconFor(key); fallbackIcon when a key is missing
//   shelf    { screenId = { name, page, parent } } to place screens on the bar
//   caps     what this game's UI has, for screens that differ: kit.has("finance")
//
// Log lines start with "[DLVAUI]".
// ============================================================================

local P = "[DLVAUI] "
local function log(m) { try { println(P + m) } catch (e) {} }

if (!("dlvaUI" in getroottable())) {
    local U = {
        fonts = { body = "body", title = "title" },
        Cap = { autoScaleCanvas = 1, autoScaleFonts = 2 },
        _frameFns = [], _drawFns = [], _cmds = [],
        _font = null, _size = 14, _fontStack = [],
        _x = 0, _y = 0,
        _clicks = {}, _hover = {}, _wheel = {}, _scope = "",
        _scale = 1.0, _w = 1920, _h = 1080,
        _nextCanvas = 1, _live = true, _errors = {}
    }
    U.pushFont <- function(f, sdf = false, size = 14) { U._fontStack.append([U._font, U._size]); U._font = f; U._size = size }
    U.popFont <- function() { if (U._fontStack.len() > 0) { local t = U._fontStack.pop(); U._font = t[0]; U._size = t[1] } }
    U.layoutAt <- function(x, y) { U._x = x; U._y = y }
    U.textColoured <- function(t, r, g, b, a = 255) {
        U._cmds.append(["t", U._x, U._y, U._font == null ? "body" : U._font, U._size, r, g, b, a, t == null ? "" : t.tostring()])
    }
    U.drawRect <- function(x, y, w, h, r, g, b, a = 255) { U._cmds.append(["r", x, y, w, h, r, g, b, a]) }
    // new primitives
    U.image <- function(path, x, y, w, h, tint = 0xFFFFFFFF) { U._cmds.append(["i", x, y, w, h, path, tint]) }
    // part of a picture: the whole picture would fill ix, iy, iw, ih (from this box's corner); only the box shows
    U.imagePart <- function(path, x, y, w, h, ix, iy, iw, ih, tint = 0xFFFFFFFF) { U._cmds.append(["c", x, y, w, h, path, tint, ix, iy, iw, ih]) }
    U.box <- function(x, y, w, h, fill, border, bw = 1, radius = 0) { U._cmds.append(["b", x, y, w, h, fill, border, bw, radius]) }
    U.label <- function(t, x, y, w, h, font, size, col, align = 0) { U._cmds.append(["L", x, y, w, h, font, size, col, align, t == null ? "" : t.tostring()]) }
    U.para <- function(t, x, y, w, h, font, size, col) { U._cmds.append(["W", x, y, w, h, font, size, col, t == null ? "" : t.tostring()]) }
    U.hitRect <- function(x, y, w, h, tip = null, id = "") {
        local key = U._scope + "|" + id + "|" + x + "," + y + "," + w + "," + h
        U._cmds.append(["h", x, y, w, h, key, tip == null ? "" : tip.tostring()])
        local clicked = (key in U._clicks)
        if (clicked) U._clicks.$rawdelete(key)
        local hov = (key in U._hover) && U._hover[key]
        return { hovered = hov, clicked = clicked }
    }
    U.wheelRect <- function(id, x, y, w, h) {
        local key = U._scope + "|" + id
        U._cmds.append(["s", x, y, w, h, key])
        return key in U._wheel ? U._wheel[key] : 0
    }
    U.mouse <- { capture = function() {} }
    U.context <- function() { local v = 1; try { v = ::Enum.UiContext.campaignLive } catch (e) {} return U._live ? v : 0 }
    U.screenSize <- function() { return [U._w, U._h] }
    U.gamePanelSide <- function() { return -1 }
    U.canvas <- function(name, x, y, w, h) { local id = U._nextCanvas; U._nextCanvas++; return id }
    U.alive <- function(id) { return id != 0 }
    U.setWidgetStyle <- function(id, cap, v) {}
    U.raise <- function(id) {}
    U.onDraw <- function(id, fn) { U._drawFns.append([id, fn]) }
    U.onFrame <- function(fn) { U._frameFns.append(fn); return U._frameFns.len() }
    U._run <- function() {
        U._cmds = []; U._font = null; U._size = 14; U._fontStack = []
        U._scope = ""
        foreach (i, fn in U._frameFns) {
            try { fn() } catch (e) { local k = "f" + i; if (!(k in U._errors)) { U._errors[k] <- true; log("frame callback " + i + ": " + e) } }
        }
        foreach (i, d in U._drawFns) {
            try { d[1]() } catch (e) { local k = "d" + i; if (!(k in U._errors)) { U._errors[k] <- true; log("draw callback " + i + ": " + e) } }
        }
        try { U.kit._draw() } catch (e) { if (!("kit" in U._errors)) { U._errors.kit <- true; log("kit: " + e) } }
        U._clicks.clear()
        U._wheel.clear()
        return U._cmds
    }
    ::dlvaUI <- U
    log("ready")
}

// ---------------------------------------------------------------- the Religious War kit
if (!("kit" in ::dlvaUI)) {
    local U = ::dlvaUI
    local A = ("dlvaUIArt" in getroottable()) ? ::dlvaUIArt : {}
    local function opt(key, fallback) { return (key in A) ? A[key] : fallback }
    local ART = opt("dir", "data/ui_hd/dlva_panels/")
    // The renderer loads _artProbe (the window frame picture). If it never loads, the art folder is not in
    // this game (the scripts are running under another mod): _noArt is set and the kit draws the plain look instead.
    U._artProbe <- null; U._noArt <- false
    // dir = null: no art files. Frames, buttons and icons are drawn as flat shapes in these colours.
    local PLAIN = { panel9 = [[28, 23, 18, 255], [184, 154, 90, 255], 4], bar9 = [[14, 12, 10, 255], [103, 78, 47, 255], 3],
        plaque9 = [[74, 60, 42, 255], [140, 112, 70, 255], 4], plaque9_hot = [[106, 86, 64, 255], [255, 224, 160, 255], 4],
        plaque9_on = [[246, 204, 131, 255], [255, 224, 160, 255], 4], plaque9_off = [[48, 42, 36, 255], [80, 66, 48, 255], 4] }
    local function rgba(c, a = 255) { return [c[0], c[1], c[2], a] }
    local C = { body = [245, 230, 200], gold = [246, 204, 131], muted = [205, 186, 153], dim = [162, 143, 116],
                good = [185, 221, 141], bad = [245, 153, 127], warn = [249, 195, 115], ink = [32, 23, 15] }
    C.on <- ART == null ? C.ink : [255, 244, 214]   // text on a selected tab: the plain plaque is bright gold, the painted one dark bronze
    foreach (key, v in opt("colours", {})) C[key] <- v
    local K = {
        C = C, engine = opt("engine", ""), caps = opt("caps", {}),
        tabs = [], open = null, scroll = {}, pending = [], toastText = null, toastFrames = 0,
        win = opt("window", { w = 1136, h = 792 })
    }
    if (!("dlvaUIArt" in getroottable())) log("no ::dlvaUIArt: using the default art folder, colours and no scroll list")
    local ICONS = opt("icons", {})
    local FALLBACK_ICON = opt("fallbackIcon", "tab_realm")
    // Solid colour under the window art, so slightly see-through art does not let the map show.
    local BACK = opt("back", [25, 20, 15, 255])

    K.art <- function(name) { return (ART == null ? "" : ART) + name + ".png" }
    K.image <- function(name, x, y, w, h, tint = 0xFFFFFFFF, caption = null) {
        if (ART != null) { U.image(K.art(name), x, y, w, h, tint); return }
        // a plain medallion with an initial: the caption's (a screen's own name), else the icon's ("tab_ledger" shows L)
        local cut = name.indexof("_")
        local from = caption != null && caption != "" ? caption : (cut == null ? name : name.slice(cut + 1))
        local lead = from[0] & 0xFF, size = lead < 0x80 ? 1 : (lead < 0xE0 ? 2 : (lead < 0xF0 ? 3 : 4))   // bytes in the first UTF-8 letter
        local letter = from.slice(0, size).toupper()
        U.box(x, y, w, h, [58, 46, 32, 255], tint == 0xFFFFFFFF ? [246, 204, 131, 255] : [140, 112, 70, 255], 2, (w < h ? w : h) / 2)
        U.label(letter, x, y, w, h, "title", (h * 0.55).tointeger(), rgba(C.gold), 0)
    }
    // The icon for a key of this game's icons table (a faith on M2EX, a culture on REX), or the fallback.
    K.iconFor <- function(key) { return (key != null && (key in ICONS)) ? ICONS[key] : FALLBACK_ICON }
    K.faithIcon <- K.iconFor   // the old name, kept for screens written before the kit was shared
    // Does this game's UI have it? Keys are in caps of ::dlvaUIArt; unknown keys answer false.
    K.has <- function(cap) { return (cap in K.caps) && K.caps[cap] == true }
    K.nine <- function(nm, x, y, w, h, b, tint = 0xFFFFFFFF) {
        if (ART == null) { local p = (nm in PLAIN) ? PLAIN[nm] : PLAIN.panel9; U.box(x, y, w, h, p[0], p[1], 1, p[2]); return }
        local xs = [x, x + b, x + w - b], ws = [b, w - 2 * b, b]
        local ys = [y, y + b, y + h - b], hs = [b, h - 2 * b, b]
        local rn = ["t", "m", "b"], cn = ["l", "c", "r"]
        for (local j = 0; j < 3; j++) for (local i = 0; i < 3; i++)
            if (ws[i] > 0 && hs[j] > 0) U.image(ART + nm + "_" + rn[j] + cn[i] + ".png", xs[i], ys[j], ws[i], hs[j], tint)
    }
    K.text <- function(t, x, y, size = 15, col = null, title = false) {
        local c = col == null ? K.C.body : col
        U.label(t, x, y, 0, 0, title ? "title" : "body", size, rgba(c), -1)
    }
    K.label <- function(t, x, y, w, h, size = 15, col = null, align = 0, title = false) {
        local c = col == null ? K.C.body : col
        U.label(t, x, y, w, h, title ? "title" : "body", size, rgba(c), align)
    }
    K.para <- function(t, x, y, w, h, size = 14, col = null) { U.para(t, x, y, w, h, "body", size, rgba(col == null ? K.C.body : col)) }
    K.hover <- function(x, y, w, h, tip = null) { local r = U.hitRect(x, y, w, h, tip); return r }
    K.card <- function(x, y, w, h, hot = false) {
        U.box(x, y, w, h, hot ? [65, 46, 29, 255] : [32, 24, 18, 255], hot ? [204, 158, 96, 255] : [101, 77, 49, 255], 1, 4)
    }
    K.rule <- function(x, y, w) { if (ART == null) U.box(x, y + 6, w, 2, [140, 112, 70, 255], [140, 112, 70, 255], 0, 0); else U.image(ART + "rule.png", x, y, w, 14) }
    K.bar <- function(x, y, w, h, frac, col = null) {
        if (frac < 0) frac = 0.0; if (frac > 1) frac = 1.0
        K.nine("bar9", x, y, w, h, h / 2 < 6 ? h / 2 : 6)
        local c = col == null ? K.C.gold : col
        local fw = ((w - 6) * frac).tointeger()
        if (fw > 0) U.box(x + 3, y + 3, fw, h - 6, [c[0], c[1], c[2], 230], [c[0], c[1], c[2], 0], 0, 2)
    }
    K.button <- function(label, x, y, w, h, enabled = true, tip = null, active = false, item = "") {
        local hit = U.hitRect(x, y, w, h, tip, label + "|" + item)
        local hov = enabled && hit.hovered
        K.nine(!enabled ? "plaque9_off" : (active ? "plaque9_on" : (hov ? "plaque9_hot" : "plaque9")), x, y, w, h, 10)
        local c = !enabled ? K.C.dim : (active ? K.C.on : (hov ? [250, 236, 200] : K.C.body))
        U.label(label, x + 4, y, w - 8, h, "body", h >= 30 ? 16 : 14, rgba(c), 0)
        return enabled && hit.clicked
    }
    // a row of tabs; returns the index clicked, or -1
    K.tabRow <- function(labels, x, y, active, w = 180, h = 32, tips = null) {
        local got = -1
        foreach (i, l in labels) if (K.button(l, x + i * (w + 8), y, w, h, true, tips == null ? null : tips[i], i == active)) got = i
        return got
    }
    // Scroll by row with the wheel, or by page with the arrows.
    K.scrolled <- function(id, x, y, w, h, count, rowH) {
        if (h < rowH) return 0
        if (!(id in K.scroll)) K.scroll[id] <- 0
        local per = (h / rowH).tointeger(), maxFirst = count - per
        if (maxFirst <= 0) {
            K.scroll[id] = 0
            return 0
        }
        local first = K.scroll[id] - U.wheelRect(id, x, y, w, h) * 3
        if (first > maxFirst) first = maxFirst
        if (first < 0) first = 0
        local range = (first + 1) + "-" + (first + per) + " of " + count
        local bh = h >= 72 ? 28 : (h / 2).tointeger()
        local bx = x + w - 28, track = h - 2 * bh - 8
        if (K.button("^", bx, y, 28, bh, first > 0, "Previous page. Showing " + range + ".")) first -= per
        if (K.button("v", bx, y + h - bh, 28, bh, first < maxFirst, "Next page. Showing " + range + ".")) first += per
        if (first > maxFirst) first = maxFirst
        if (first < 0) first = 0
        if (track > 0) {
            local ty = y + bh + 4, thumb = track * per / count
            if (thumb < 14) thumb = track < 14 ? track : 14
            local offset = ((track - thumb) * first.tofloat() / maxFirst).tointeger()
            U.box(bx + 11, ty, 6, track, [18, 13, 10, 255], [103, 78, 47, 255], 1, 3)
            U.box(bx + 9, ty + offset, 10, thumb, [218, 173, 101, 255], [250, 217, 157, 255], 1, 3)
            K.hover(bx, ty, 28, track, (first + 1) + "-" + (first + per) + " of " + count)
        }
        K.scroll[id] = first
        return first
    }
    K.feed <- function(id, entries, x, y, w, h) {
        if (entries.len() == 0) {
            K.label("No entries yet.", x, y, w, 28, 15, K.C.muted, -1)
            return
        }
        local rowH = 52, rw = w - 34
        local first = K.scrolled(id, x, y, w, h, entries.len(), rowH)
        for (local i = first; i < entries.len() && (i - first + 1) * rowH <= h; i++) {
            local yy = y + (i - first) * rowH
            local hit = K.hover(x, yy, rw, rowH - 5, entries[i])
            K.card(x, yy, rw, rowH - 5, hit.hovered)
            K.para(entries[i], x + 10, yy + 6, rw - 20, rowH - 15, 14)
        }
    }
    // A tick box with its label; returns the new state (flipped on the frame it is clicked).
    K.checkbox <- function(label, x, y, w, on, tip = null, item = "") {
        local hit = U.hitRect(x, y, w, 26, tip, "check|" + label + "|" + item)
        local hot = hit.hovered
        U.box(x, y + 3, 20, 20, [18, 13, 10, 255], hot ? [250, 217, 157, 255] : [150, 116, 72, 255], 1, 3)
        if (on) U.box(x + 4, y + 7, 12, 12, rgba(K.C.gold), rgba(K.C.gold), 0, 2)
        U.label(label, x + 30, y, w - 30, 26, "body", 15, rgba(hot ? [250, 236, 200] : K.C.body), -1)
        return hit.clicked ? !on : on
    }
    // A number with - and + plaques; the wheel over it steps too. Returns the new value, kept in lo..hi.
    K.stepper <- function(id, value, lo, hi, x, y, w, step = 1, tip = null) {
        local h = 30, bw = 30
        if (K.button("-", x, y, bw, h, value > lo, tip, false, "step-|" + id)) value -= step
        if (K.button("+", x + w - bw, y, bw, h, value < hi, tip, false, "step+|" + id)) value += step
        local hit = U.hitRect(x + bw, y, w - 2 * bw, h, tip, "step|" + id)
        value += U.wheelRect("step|" + id, x + bw, y, w - 2 * bw, h) * step
        if (value < lo) value = lo
        if (value > hi) value = hi
        K.nine("bar9", x + bw + 4, y, w - 2 * bw - 8, h, 6)
        U.label("" + value, x + bw, y, w - 2 * bw, h, "body", 15, rgba(hit.hovered ? [250, 236, 200] : K.C.body), 0)
        return value
    }
    K.toast <- function(t, frames = 300) { K.toastText = t; K.toastFrames = frames }
    // How the screens sit on the bar. A screen with a parent gets no button of its own: it opens as a page of the parent.
    // Each game sets its own table in ::dlvaUIArt.shelf (name, icon, tip, page = the label of its page button).
    local SHELF = opt("shelf", {})
    K.register <- function(tab) {
        if (tab.id in SHELF) foreach (key, v in SHELF[tab.id]) tab[key] <- v
        foreach (i, t in K.tabs) if (t.id == tab.id) { K.tabs[i] = tab; return }
        K.tabs.append(tab)
        K.tabs.sort(function(a, b) { return a.order <=> b.order })
        log("panel registered: " + tab.id)
    }
    // The page group a screen belongs to: the parent first, then its pages.
    K.screen <- function(id) { foreach (t in K.tabs) if (t.id == id) return t; return null }
    K.rootOf <- function(id) {
        local t = id == null ? null : K.screen(id)
        return (t != null && ("parent" in t) && K.screen(t.parent) != null) ? t.parent : id
    }
    K.pages <- function(id) {
        local root = K.rootOf(id), out = []
        foreach (t in K.tabs) if (t.id == root) out.append(t)
        foreach (t in K.tabs) if (t.id != root && K.rootOf(t.id) == root) out.append(t)
        return out
    }
    K.toggle <- function(id) { K.open = K.open == id ? null : id; return K.open == id }
    K.close <- function() { K.open = null }
    K.isOpen <- function(id) { return K.open == id }

    // Is one of the game's large scrolls open (::dlvaUIArt.scrolls)? Checked every tenth frame.
    local SCROLLS = opt("scrolls", [])
    local seen = { tick = 0, up = false, name = "" }
    K.scrollUp <- function() {
        seen.tick++
        if (seen.tick % 10 != 1) return seen.up
        local got = ""
        foreach (n in SCROLLS) {
            try { local e = ::ui.element(n); if (e != null && e.valid == true && e.width > 0) { got = n; break } } catch (e) {}
        }
        if (got != seen.name) log(got == "" ? "bar shown" : "bar hidden under " + got)
        seen.name = got; seen.up = got != ""
        return seen.up
    }
    // ---- the launcher: a ledge standing on the game's own campaign HUD, built from the HUD's own art
    // ::dlvaUIArt.dock: top = clear rows above the HUD art (HUD sprite px), band = the strategy-page sprite the
    // ledge is cut from (its top rows, at the HUD's own scale), lip = how many of those rows are its upper
    // moulding (the buttons are centred in the field under it), skip = rows to leave off its top when the sprite's
    // first rows are not a clean edge (a skin with stray pixels there), ring / disc = the shared-page button pieces,
    // size = button size, side = "left" (over the radar) or "right", clear = [outer, inner] HUD px left free at
    // the ledge's two ends (the message column, a button that stands above the HUD), corner = "top" to keep the
    // bar in the top-right corner instead.
    // The defaults are Medieval II's: 6 clear rows above its HUD art, the message column at the left edge, and the
    // missions button at the radar part's inner end, which stands above the HUD and 16 px past the part (over).
    local DOCK = { top = 6, band = "STRAT_HUD_MIDDLE", lip = 2, skip = 0, ring = "BUTTON_OUTER_RING_LGE", disc = "BLANK_BUTTON_IMAGE",
        side = "left", clear = [48, 47], over = 16, size = 42, corner = "hud" }
    foreach (key, v in opt("dock", {})) DOCK[key] <- v
    if (!("panel" in DOCK)) DOCK.panel <- DOCK.side == "left" ? "STRAT_HUD_LEFT" : "STRAT_HUD_RIGHT"
    // One of the game's own sprites: { picture, width, height }, or null. Pages load late, so a miss is asked again.
    local sprites = {}, spriteTick = 0
    K.sprite <- function(page, name) {
        if (name == null || name == "") return null
        local key = page + ":" + name
        if (key in sprites) { local c = sprites[key]; if (c.s != null || spriteTick - c.at < 60) return c.s }
        local s = null
        try { s = ::ui.sprite(page, name) } catch (e) {}
        try { if (s != null && (s.picture == null || s.picture == "" || s.width <= 0 || s.height <= 0)) s = null } catch (e) { s = null }
        sprites[key] <- { s = s, at = spriteTick }
        return s
    }
    // Where the ledge can stand, in kit units: { y = the HUD's top edge, x0, x1 = the free run of that edge }, or null.
    local hud = { tick = 0, r = null, said = "" }
    K.hudRect <- function() {
        hud.tick++
        if (hud.tick % 10 != 1) return hud.r
        local r = null, note = "no campaign_hud"
        try {
            local e = ::ui.element("campaign_hud")
            if (e != null && e.valid == true && e.screenWidth > 0 && e.screenHeight > 0 && e.width > 0 && e.height > 0) {
                local k = U._scale, sx = e.screenWidth.tofloat() / e.width, sy = e.screenHeight.tofloat() / e.height
                local p = K.sprite("strategy", DOCK.panel)
                local pw = (p == null ? 281 : p.width) * sx / k, out = DOCK.clear[0] * sx / k, inn = DOCK.clear[1] * sx / k
                local right = (e.screenX + e.screenWidth) / k
                r = { sy = sy / k, y = (e.screenY + DOCK.top * sy) / k, x0 = e.screenX / k + out, x1 = e.screenX / k + pw - inn }
                // keep0..keep1: the run windows stay out of, the HUD part and whatever stands past its inner end
                r.keep0 <- e.screenX / k; r.keep1 <- e.screenX / k + pw + DOCK.over * sx / k
                if (DOCK.side != "left") { r.x0 = right - pw + inn; r.x1 = right - out; r.keep0 = right - pw - DOCK.over * sx / k; r.keep1 = right }
                note = "hud " + e.screenX + "," + e.screenY + " " + e.screenWidth + "x" + e.screenHeight + " of " + e.width + "x" + e.height
            }
        } catch (x) { note = "campaign_hud: " + x }
        if (note != hud.said) { hud.said = note; log("bar: " + note) }
        hud.r = r
        return r
    }
    // One round button of the bar, as the game builds its own: disc, picture, ring.
    local function dockButton(t, x, y, d, lit, on, nm) {
        local tint = lit ? 0xFFFFFFFF : 0xFFD6D6D6
        local ring = K.sprite("shared", DOCK.ring), disc = K.sprite("shared", DOCK.disc)
        local own = ("sprite" in t) ? K.sprite(("spritePage" in t) ? t.spritePage : "strategy", t.sprite) : null
        if (own == null && ART != null) { K.image(t.icon, x, y, d, d, tint, nm); if (on) U.box(x - 1, y - 1, d + 2, d + 2, [0, 0, 0, 0], [246, 204, 131, 255], 2, (d + 2) / 2); return }
        if (ring == null || disc == null) { K.image(t.icon, x + 2, y + 2, d - 4, d - 4, tint, nm); return }
        local a = d * 0.07, b = d * 0.11
        U.image(disc.picture, x + a, y + a, d - 2 * a, d - 2 * a, tint)
        if (own != null) U.image(own.picture, x + b, y + b, d - 2 * b, d - 2 * b, tint)
        else {
            local cut = t.icon.indexof("_"), from = nm != null && nm != "" ? nm : (cut == null ? t.icon : t.icon.slice(cut + 1))
            local lead = from[0] & 0xFF, size = lead < 0x80 ? 1 : (lead < 0xE0 ? 2 : (lead < 0xF0 ? 3 : 4))
            U.label(from.slice(0, size).toupper(), x, y, d, d, "title", (d * 0.5).tointeger(), rgba(lit ? [40, 28, 16] : [70, 54, 36]), 0)
        }
        U.image(ring.picture, x, y, d, d, 0xFFFFFFFF)
        if (on) U.box(x, y, d, d, [0, 0, 0, 0], [246, 204, 131, 255], 2, d / 2)
    }
    K.dock <- { x = 0, y = 0, w = 0, h = 0, on = false, top = true, keep0 = 0, keep1 = 0 }
    K._draw <- function() {
        local live = true
        try { live = (U.context() & ::Enum.UiContext.campaignLive) != 0 } catch (e) {}
        if (!live) return
        local sz = U.screenSize()
        spriteTick++
        if (ART != null && U._noArt) { log("no pictures in " + ART + " here: drawing the plain look"); ART = null; C.on = C.ink }
        // The bar is a ledge on the HUD's right part: the game's round buttons on a strip of the HUD's own
        // stone, as wide as the part under it. A button's name is its tooltip, as for the game's own buttons.
        // With no HUD to stand on (or dock.corner = "top") the same strip sits in the top-right corner.
        local shown = K.tabs.filter(@(t) K.rootOf(t.id) == t.id), n = shown.len()
        local d = DOCK.size, gap = 6, pad = 10
        local r = DOCK.corner == "top" ? null : K.hudRect()
        // too many buttons for the free run: they get smaller, down to 30, before the ledge grows inwards
        if (r != null && n > 0) {
            local fit = ((r.x1 - r.x0 - 2 * pad - (n - 1) * 2) / n).tointeger()
            if (fit < d) d = fit < 30 ? 30 : fit
        }
        // the strip keeps the HUD's own scale: its moulding on top, then a field with the buttons in its middle
        local vs = r == null ? 1.4 : r.sy, lip = DOCK.lip * vs, bh = d + 8 + lip
        // as wide as the free run of the HUD's edge; with more buttons than fit, it grows inwards
        local bw = n * d + (n - 1) * 2 + 2 * pad, bx = sz[0] - bw, by = 0
        if (r != null) {
            if (r.x1 - r.x0 > bw) bw = r.x1 - r.x0
            bx = DOCK.side == "left" ? r.x0 : r.x1 - bw
            by = r.y - bh
        }
        local barOn = n > 0 && (!K.scrollUp() || K.open != null)
        U._artProbe = ART != null ? K.art("panel9_mc") : null
        K.dock.x = bx; K.dock.y = by; K.dock.w = bw; K.dock.h = bh; K.dock.on = barOn; K.dock.top = r == null
        K.dock.keep0 = r == null || r.keep0 > bx ? bx : r.keep0; K.dock.keep1 = r == null || r.keep1 < bx + bw ? bx + bw : r.keep1
        // The game's own scrolls can reach this corner: give way while one is up, unless one of your screens is open.
        if (barOn) {
            local band = K.sprite("strategy", DOCK.band)
            if (band == null) U.box(bx, by, bw + 4, bh, [28, 23, 18, 255], [120, 92, 58, 255], 1, 0)
            else {
                // the top rows of the HUD's own field, with its own upper edge; it runs a little into the HUD so no seam shows
                local over = r == null ? 0 : 3
                U.imagePart(band.picture, bx, by, bw, bh + over, 0, -DOCK.skip * vs, bw, band.height * vs)
                if (bx > 2) U.box(bx - 2, by + 1, 2, bh - 1, [0, 0, 0, 110], [0, 0, 0, 0], 0, 0)
                if (bx + bw < sz[0] - 2) U.box(bx + bw, by + 1, 2, bh - 1, [0, 0, 0, 110], [0, 0, 0, 0], 0, 0)
                if (r == null) U.box(bx - 2, by + bh, bw + 2, 2, [0, 0, 0, 110], [0, 0, 0, 0], 0, 0)
            }
            local step = (bw - 2 * pad - n * d) / (n > 1 ? n - 1 : 1)
            if (step > 14) step = 14
            local cx = bx + (bw - n * d - (n - 1) * step) / 2, cy = by + lip + (bh - lip - d) / 2
            foreach (t in shown) {
                local on = K.rootOf(K.open) == t.id
                local nm = ("name" in t) ? t.name : t.title
                local hit = U.hitRect(cx - step / 2, by, d + step, bh, t.tip, t.id)
                dockButton(t, cx, cy, d, on || hit.hovered, on, nm)
                if (hit.clicked) { local id = t.id; K.pending.append(function() { if (K.rootOf(K.open) == id) K.close(); else K.toggle(id) }) }
                cx += d + step
            }
        }
        // what used to hang under the top bar starts here
        by = K.dock.top ? K.dock.h : 8; bh = 0
        if (K.toastFrames > 0 && K.toastText != null) {
            K.toastFrames--
            local tw = 760, tx = (sz[0] - tw) / 2
            U.box(tx, by + bh + 12, tw, 64, BACK, BACK, 0, 0)
            K.nine("panel9", tx, by + bh + 12, tw, 64, 22)
            K.label(K.toastText, tx + 24, by + bh + 12, tw - 48, 64, 15, K.C.body, 0)
        }
        if (K.open == null) return
        local tab = null
        foreach (t in K.tabs) if (t.id == K.open) tab = t
        if (tab == null) return
        local w = K.win.w, h = K.win.h, x = (sz[0] - w) / 2, y = (sz[1] - h) / 2 - 36
        if (y < by + bh + 8) y = by + bh + 8
        // stand clear of the ledge on the HUD: step aside if there is room, else stop above it
        if (K.dock.on && !K.dock.top && x + w > K.dock.keep0 - 8 && x < K.dock.keep1 + 8 && y + h > K.dock.y - 8) {
            if (K.dock.keep0 - 8 - w >= 8) x = K.dock.keep0 - 8 - w
            else if (K.dock.keep1 + 8 + w <= sz[0] - 8) x = K.dock.keep1 + 8
            else { y = K.dock.y - 8 - h; if (y < 8) { y = 8; h = K.dock.y - 16 } }
        }
        U._scope = tab.id
        U.hitRect(x, y, w, h, null, "window")
        U.box(x + 5, y + 9, w, h, [0, 0, 0, 148], [0, 0, 0, 0], 0, 8)
        U.box(x, y, w, h, BACK, BACK, 0, 0)
        K.nine("panel9", x, y, w, h, 48)
        K.image(tab.icon, x + 37, y + 28, 64, 64, 0xFFFFFFFF, ("name" in tab) ? tab.name : tab.title)
        K.label(tab.title, x + 116, y + 27, w - 286, 44, 34, K.C.gold, -1, true)
        K.label(("subtitle" in tab) ? tab.subtitle : "", x + 118, y + 72, w - 286, 22, 15, K.C.muted, -1)
        K.rule(x + 34, y + 101, w - 68)
        local pages = K.pages(tab.id)
        // up to three pages sit beside the title; more go in their own row under the rule,
        // and the screen below moves down to make room.
        // Keep these as two statements. The script compiler loses a comparison that the next name in the
        // same `local` reads (local a = x > 3, b = a ? 1 : 0), and the page buttons then land on the tabs.
        local drop = 0
        if (pages.len() > 3) drop = 46
        if (pages.len() > 1) foreach (i, p in pages) {
            local pid = p.id, pbw = 180, bx2 = x + w - 142 - (pages.len() - i) * (pbw + 8), by2 = y + 44
            if (drop > 0) { pbw = (w - 68 - (pages.len() - 1) * 8) / pages.len(); if (pbw > 180) pbw = 180; bx2 = x + 34 + i * (pbw + 8); by2 = y + 118 }
            if (K.button(("page" in p) ? p.page : p.title, bx2, by2, pbw, 34, true, p.tip, pid == tab.id, "page")) K.pending.append(function() { K.open = pid })
        }
        if (K.button("Close", x + w - 134, y + 44, 96, 34, true, "Return to the campaign map")) K.pending.append(function() { K.close() })
        local area = { x = x + 34, y = y + 123 + drop, w = w - 68, h = h - 157 - drop }
        // A declarative screen: the renderer puts its daRg component here (see view at the top).
        if ("view" in tab) U._cmds.append(["v", area.x, area.y, area.w, area.h, tab.id])
        if ("draw" in tab) try { tab.draw(area) }
        catch (e) {
            if (!(tab.id in U._errors)) { U._errors[tab.id] <- true; log(tab.id + " screen: " + e) }
            K.label("This screen could not load. Close it and try again.", x + 34, y + h - 38, w - 68, 22, 15, K.C.bad, -1)
        }
    }
    U.onFrame(function() {
        if (K.pending.len() == 0) return
        local p = K.pending; K.pending = []
        foreach (f in p) try { f() } catch (e) { log("kit action: " + e) }
    })
    ::dlvaUI.kit <- K
    log("kit ready")
}

// The Enum.UiContext test the screens use: campaignLive = 1 when the old enum is gone.
try { if (::Enum.UiContext.campaignLive == null) log("campaignLive is null") } catch (e) {
    try { if (!("Enum" in getroottable())) ::Enum <- {} } catch (x) {}
    try { if (!("UiContext" in ::Enum)) ::Enum.UiContext <- { campaignLive = 1 } } catch (x) { log("Enum.UiContext unavailable: " + x) }
}

try {
    if (!("uiTools" in getroottable())) ::uiTools <- {}
    ::uiTools.dlvaCompat <- { module = "ui.panel_kit_renderer", ctl = ::dlvaUI }
    log("overlay registered")
} catch (e) { log("uiTools unavailable: " + e) }

// The rest of the DLVA UI framework: the registry gameplay modules fill (map context menu, tooltip
// lines, settings pages, windows, dev overlay) and the map-layer helpers (::dlvaMap).
try { require("dlva.ui_registry") } catch (e) { log("ui_registry failed: " + e) }
try { require("dlva.map_layers") } catch (e) { log("map_layers failed: " + e) }
try { require("dlva.models") } catch (e) { log("models failed: " + e) }
try { require("dlva.battle_stats") } catch (e) { log("battle_stats failed: " + e) }

// In the classic UI the engine starts the interface scene only when a script asks for it. script/ui/main.nut
// asks too, but that file is itself part of the scene: when the game starts in the classic UI it never runs,
// and the launcher bar, the panels and the map labels are all missing. So ask from here.
local function wakeScene(when) {
    try { require("game.ui").hud.keepScene(true); log("interface scene requested (" + when + ")") }
    catch (e) { log("keepScene failed (" + when + "): " + e) }
}
wakeScene("module load")
try { ::events.on("campaignMapLoaded", function(...) { wakeScene("campaign map") }) } catch (e) { log("no campaignMapLoaded hook: " + e) }
