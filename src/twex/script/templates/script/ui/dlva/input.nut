// ############################################################################
// ui/dlva/input.nut - keyboard, mouse, clipboard and frame clock for the DLVA UI framework.
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
// daRg gives a component its own events (hotkeys, onClick, the text boxes' own copy and paste). This file
// is for the rest: asking, on any frame, what the player is holding or what is on the clipboard. It asks
// game.ui (its input and clipboard tables) and, on an engine that does not have those yet, the old ::UI
// toolkit's tables for the same thing, so a screen never calls either itself.
//
//   let { input } = require("ui.dlva")
//   if (input.keyDown("leftShift")) ...          key names: a-z, n0-n9, f1-f15, space, enter, escape, tab,
//                                                 leftCtrl, leftShift, leftAlt, up, down, left, right, ...
//   input.copy("text"); let s = input.paste()
//   input.mouseDown("left")                      "left", "right", "middle", "x1", "x2"
//   children = [input.everyFrame(@(dt) spin(dt))]   run fn on every frame while the component is shown
//
// Every call is safe: where the running engine lacks one it answers false, 0 or "", never throws.
// input.available() says whether this engine has the keyboard calls at all.
// ############################################################################

let { get_mouse_cursor_pos } = require("daRg")
let { Behaviors } = require("ui.lib")
let { ask, root, gameUi } = require("ui.dlva.game")

function part(name) {
  try {
    return root("UI")?[name]
  }
  catch (_e) {
    return null
  }
}

function native(name) {
  try {
    return gameUi?[name]
  }
  catch (_e) {
    return null
  }
}
let available = @() native("input") != null || part("keyboard") != null

// One question, asked of game.ui's table first, then of ::UI's.
function from(group, name, oldGroup, oldName, fallback, ...) {
  let t = native(group)
  if (t?[name] != null)
    return ask.acall([null, t, name, fallback].extend(vargv))
  return ask.acall([null, part(oldGroup), oldName, fallback].extend(vargv))
}

// ---------------------------------------------------------------- keyboard
// keyDown, keyPressed and keyReleased answer false while the player types in a text box, the framework's or
// ::UI's, so a single-letter shortcut never fires in the middle of a word.
local textBox = null // the framework text box that has the keyboard now (widgets.input and multiline set it)
function textFocus(id, on) {
  if (on)
    textBox = id
  else if (textBox == id)
    textBox = null
}
let hasTextFocus = @(id) textBox == id
let typing = @() textBox != null || ask(part("keyboard"), "typing", false)
let keyDown = @(key) textBox == null && from("input", "keyDown", "keyboard", "down", false, key)
let keyPressed = @(key, repeat = false) textBox == null && from("input", "keyPressed", "keyboard", "pressed", false, key, repeat)
let keyReleased = @(key) textBox == null && from("input", "keyReleased", "keyboard", "released", false, key)
// Seconds the key has been held.
function keyHeldFor(key) {
  let held = from("input", "keyHeldFor", "keyboard", "downDuration", 0.0, key)
  return held > 0 ? held : 0.0
}
// A readable name for showing a binding.
let keyName = @(key) from("input", "keyName", "keyboard", "name", "", key)
let ctrl = @() keyDown("leftCtrl") || keyDown("rightCtrl")
let shift = @() keyDown("leftShift") || keyDown("rightShift")
let alt = @() keyDown("leftAlt") || keyDown("rightAlt")
// The last key of a combination went down this frame with the others held: chord("ctrl+shift+s").
//    For a shortcut that belongs to a component, use daRg's hotkeys (widgets.shortcuts) instead.
function chord(combo) {
  let parts = combo.split("+")
  let last = parts.pop()
  let want = { ctrl = false, shift = false, alt = false }
  foreach (p in parts)
    want[p] = true
  return want.ctrl == ctrl() && want.shift == shift() && want.alt == alt() && keyPressed(last)
}

// ---------------------------------------------------------------- mouse
function mouseId(button) {
  if (typeof button != "string")
    return button
  return part("mouse")?[button]
}
function onButton(newName, name, button) {
  let t = native("input")
  if (t?[newName] != null)
    return ask(t, newName, false, button)
  let id = mouseId(button)
  return id == null ? false : ask(part("mouse"), name, false, id)
}
let mouseDown = @(button = "left") onButton("mouseDown", "down", button)
let mouseClicked = @(button = "left") onButton("mouseClicked", "clicked", button)
let mouseReleased = @(button = "left") onButton("mouseReleased", "released", button)
let mouseDoubleClicked = @(button = "left") onButton("mouseDoubleClicked", "doubleClicked", button)
let mouseWheel = @() from("input", "mouseWheel", "mouse", "wheel", 0)
// Hide or show the game's cursor, for a screen that draws its own pointer. Always show it again.
let showCursor = @(on = true) from("input", "showCursor", "mouse", "cursorShow", null, on)
// The cursor as [x, y] in screen px.
let mousePos = function() {
  let p = get_mouse_cursor_pos()
  return [p.x, p.y]
}

// ---------------------------------------------------------------- clipboard
let paste = @() from("clipboard", "get", "clipboard", "get", "")
let copy = @(text) from("clipboard", "set", "clipboard", "set", false, text == null ? "" : text.tostring())

// ---------------------------------------------------------------- time
// Seconds the last frame took: game.ui's clock first, else ::UI's, else 0.
let frameTime = function() {
  local clock = null
  try {
    clock = gameUi?.time
  }
  catch (_e) {}
  return ask(clock ?? part("time"), "delta", 0.0)
}
// An invisible component that calls fn(seconds since the last frame) on every frame while it is shown.
let everyFrame = @(fn) {
  behavior = Behaviors.RtPropUpdate
  update = function() {
    fn(frameTime())
    return {}
  }
}

return {
  available,
  keyDown, keyPressed, keyReleased, keyHeldFor, keyName, chord, ctrl, shift, alt, typing, textFocus, hasTextFocus,
  mouseDown, mouseClicked, mouseReleased, mouseDoubleClicked, mouseWheel, mousePos, showCursor,
  copy, paste, frameTime, everyFrame
}
