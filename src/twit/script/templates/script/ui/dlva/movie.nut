// ############################################################################
// ui/dlva/movie.nut - video inside a window, for the DLVA UI framework.
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
//   let { movie } = require("ui.dlva")
//   let clip = movie.create("event/black_death.bik", { size = [px(480), px(270)], looped = true })
//   children = [clip.component, w.button("Pause", @() clip.pause())]
//
// The video opens when its component appears and closes when it goes away, so nothing keeps playing
// behind a closed window. Make the clip once, outside the function that builds the component.
//
// The path is relative to data/fmv in Medieval II and starts at data in Rome. MP4 works in both games,
// Bink (.bik) in Medieval II only.
//
// Needs an engine with game.ui.movie. Where it is missing, movie.available() answers false and the
// component shows o.fallback (a picture path) or nothing.
// ############################################################################

let { Picture } = require("daRg")
let { Behaviors } = require("ui.lib")
let { ask, gameUi } = require("ui.dlva.game")
let draw = require("ui.dlva.draw")

function native() {
  try {
    return gameUi?.movie
  }
  catch (_e) {
    return null
  }
}
let available = @() native() != null

// o: size ([w, h] in screen px, or any daRg size), pos, looped, volume (0..100), keepAspect (default true),
//    color (tint), fallback (picture path), onFinished
// Returns { component, isOpen, pause(on = true), restart, playing, finished, position, length, setVolume, videoSize }.
function create(path, o = {}) {
  local handle = null
  local told = false // onFinished already called for this run
  local volume = o?.volume ?? 100
  let picture = Picture("")

  function close() {
    if (handle == null)
      return
    picture.setEngineTexture(-1, 0.0, 0.0, 1.0, 1.0)
    ask(native(), "close", null, handle)
    handle = null
  }
  function open() {
    close()
    told = false
    handle = ask(native(), "open", null, path, o?.looped ?? false)
    if (handle == null) {
      if (available())
        println($"[DLVAUI] movie: could not open {path}")
      return
    }
    ask(native(), "setVolume", false, handle, volume)
    picture.setEngineTexture(handle, 0.0, 0.0, 1.0, 1.0)
  }
  let tell = @(name, fallback) handle == null ? fallback : ask(native(), name, fallback, handle)

  let component = {
    size = o?.size ?? [480, 270]
    rendObj = ROBJ_IMAGE
    image = picture
    fallbackImage = o?.fallback == null ? null : draw.pic(o.fallback)
    color = o?.color ?? 0xFFFFFFFF
    keepAspect = (o?.keepAspect ?? true) ? KEEP_ASPECT_FIT : KEEP_ASPECT_NONE
    behavior = o?.onFinished == null ? null : Behaviors.RtPropUpdate
    update = function() {
      if (!told && tell("finished", false)) {
        told = true
        o.onFinished()
      }
      return {}
    }
    onAttach = @(_elem) open()
    onDetach = @() close()
  }
  if (o?.pos != null)
    component.pos <- o.pos

  return {
    component
    isOpen = @() handle != null
    pause = @(on = true) handle != null && ask(native(), "pause", false, handle, on)
    restart = function() {
      told = false
      return tell("restart", false)
    }
    playing = @() tell("playing", false)
    finished = @() tell("finished", false)
    position = @() tell("position", 0)     // milliseconds
    length = @() tell("length", -1)        // milliseconds, -1 when the file does not say
    videoSize = @() tell("size", null)     // [w, h] in the video's own pixels
    setVolume = function(percent) {
      volume = percent
      return handle != null && ask(native(), "setVolume", false, handle, percent)
    }
  }
}

return { available, create }
