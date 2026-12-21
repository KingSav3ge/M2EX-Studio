// ============================================================================
// dlva/map_layers.nut
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// Drawing on the campaign map itself, for M2EX and REX: region tints, text pinned to the map, .cas
// models on tiles and banner symbols. One table, ::dlvaMap, over the engine's mapImages, mapText and
// game.models calls, with names kept so a layer can be cleared in one go. Every call is safe: what
// the running engine lacks logs once and does nothing.
//
//   local L = require("dlva.map_layers")      (or ::dlvaMap once it is loaded)
//   L.tint("unrest", regionId, [200, 40, 40, 120])  colour a region on overlay "unrest"
//   L.commit("unrest", "data/ui/map_tint_base.tga") build and show the overlay's texture
//   L.clear("unrest")                               drop the overlay
//   L.text("capital_note", "Besieged", x, y, { size = 2.0, colour = [255, 220, 160, 255] })
//   L.untext("capital_note")
//   L.model(7, "data/models_strat/tent.cas")        register a model under number 7
//   L.onTile(x, y, 7)                               draw it on top of what stands on the tile
//   L.clearTile(x, y)
//   L.banner("my_symbol", "data/ui/banners.tga", 0, 0, 0.25, 0.25)
// ============================================================================

if (!("dlvaMap" in getroottable())) {
    local M = { _images = {}, _texts = {}, _font = null, _said = {} }
    local function log(m) { try { println("[DLVAMAP] " + m) } catch (e) {} }
    local function once(key, m) { if (!(key in M._said)) { M._said[key] <- true; log(m) } }

    M.tint <- function(layer, regionId, rgba) {
        try {
            if (!(layer in M._images)) M._images[layer] <- ::mapImages.create()
            local img = M._images[layer]
            if (img == null) { once("noimg", "mapImages.create gave nothing (no campaign map?)"); return false }
            return img.fillRegion(regionId, rgba[0], rgba[1], rgba[2], rgba.len() > 3 ? rgba[3] : 255)
        } catch (e) { once("tint", "tint unavailable: " + e); return false }
    }
    M.tintTile <- function(layer, x, y, rgba) {
        try {
            if (!(layer in M._images)) M._images[layer] <- ::mapImages.create()
            return M._images[layer].fillTile(x, y, rgba[0], rgba[1], rgba[2], rgba.len() > 3 ? rgba[3] : 255)
        } catch (e) { once("tintTile", "tintTile unavailable: " + e); return false }
    }
    // Build the overlay's texture over a background picture (a whole multiple of the map's tile grid).
    // Answers the engine's texture table, or null.
    M.commit <- function(layer, background, blur = true) {
        try {
            if (!(layer in M._images)) return null
            local img = M._images[layer]
            img.useBlur = blur
            return img.makeTexture(background)
        } catch (e) { once("commit", "makeTexture unavailable: " + e); return null }
    }
    M.clear <- function(layer) {
        if (!(layer in M._images)) return
        try { M._images[layer].release() } catch (e) {}
        M._images.$rawdelete(layer)
    }

    M.text <- function(key, str, x, y, o = {}) {
        try {
            if (M._font == null) M._font = ::mapText.createFont(("font" in o) ? o.font : "Times New Roman", 400, false)
            M.untext(key)
            local t = ::mapText.create(M._font, str)
            ::mapText.setCoords(t, x.tofloat(), y.tofloat(), ("z" in o) ? o.z : 0.0)
            if ("size" in o) ::mapText.setSize(t, o.size)
            if ("colour" in o) { local c = o.colour; ::mapText.setColour(t, c.len() > 3 ? c[3] : 255, c[0], c[1], c[2]) }
            ::mapText.show(t)
            M._texts[key] <- t
            return true
        } catch (e) { once("text", "mapText unavailable: " + e); return false }
    }
    M.untext <- function(key) {
        if (!(key in M._texts)) return
        try { ::mapText.release(M._texts[key]) } catch (e) {}
        M._texts.$rawdelete(key)
    }
    M.clearTexts <- function() { foreach (k in M._texts.keys()) M.untext(k) }

    M.model <- function(id, casPath, isSettlement = false) {
        try { return ::game.models.add(casPath, id, isSettlement) } catch (e) { once("model", "game.models unavailable: " + e); return false }
    }
    M.onTile <- function(x, y, id) { try { return ::game.models.addLayerOnTile(x, y, id) } catch (e) { once("onTile", "addLayerOnTile unavailable: " + e); return false } }
    M.drawAt <- function(id, x, y, scale = 1.0) { try { return ::game.models.drawAt(id, x, y, scale) } catch (e) { once("drawAt", "drawAt unavailable: " + e); return false } }
    M.clearTile <- function(x, y) { try { return ::game.models.clearLayersOnTile(x, y) } catch (e) { return false } }
    M.banner <- function(name, tga, x0, y0, x1, y1) {
        try { return ::game.models.addBanner(name, tga, x0, y0, x1, y1) } catch (e) { once("banner", "addBanner unavailable: " + e); return false }
    }
    ::dlvaMap <- M
}
return ::dlvaMap
