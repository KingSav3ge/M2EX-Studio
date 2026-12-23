// ############################################################################
// ui/dlva/settings.nut - a settings page built from a table, for M2EX and REX.
// By KingSav3ge (T!DEMARCH Studios). MIT licence.
//
//   let settings = require("ui.dlva.settings")
//   settings.page({
//     id = "my_mod", title = "My mod", store = ::persistent.myMod,   // where the values live
//     items = [
//       { id = "plague", type = "bool", label = "Great plague", tip = "...", default = true }
//       { id = "taxRate", type = "int", label = "Tax rate", min = 0, max = 50, step = 5, default = 20, format = "{}%" }
//       { id = "speed", type = "float", label = "AI speed", min = 0.5, max = 2.0, step = 0.1, default = 1.0 }
//       { id = "mode", type = "choice", label = "Mode", options = ["Easy", "Hard"], default = 0 }
//       { id = "name", type = "text", label = "Realm name", default = "" }
//       { type = "heading", label = "Advanced" }
//       { type = "note", label = "Changes apply next turn." }
//     ]
//     onChange = function(id, value) {}     // optional
//   })
// returns a component. Each value is read from store[id] (or default) and written back on change.
// ############################################################################

let { Watched } = require("frp")
let w = require("ui.dlva.widgets")
let theme = require("ui.dlva.theme")

function page(spec) {
  let store = spec?.store ?? {}
  let rows = []
  foreach (item in spec.items) {
    let it = item
    let kind = it?.type ?? "bool"
    if (kind == "heading") {
      rows.append(w.separator({ caption = it.label }))
      continue
    }
    if (kind == "note") {
      rows.append(w.paragraph(it.label, { color = theme.get().colour.muted }))
      continue
    }
    local start = (it.id in store) ? store[it.id] : it?.default
    // A choice is stored as the option itself; the select widget works in indexes.
    if (kind == "choice")
      start = it.options.indexof(start) ?? 0
    let value = Watched(start ?? (kind == "bool" ? false : kind == "text" ? "" : 0))
    value.subscribe(function(v) {
      let stored = kind == "choice" ? it.options?[v] : v
      store[it.id] <- stored
      w.call(spec?.onChange, it.id, stored)
    })
    let control = kind == "bool" ? w.checkbox(it.label, value, { tip = it?.tip })
      : kind == "int" || kind == "float" ? w.row([w.label(it.label, { width = spec?.labelWidth ?? 200 }),
          w.slider(value, { min = it?.min ?? 0, max = it?.max ?? 100, step = it?.step ?? (kind == "int" ? 1 : 0.1), format = it?.format })])
      : kind == "choice" ? w.row([w.label(it.label, { width = spec?.labelWidth ?? 200 }), w.select(it.options, value, { width = it?.width ?? 200 })])
      : kind == "text" ? w.row([w.label(it.label, { width = spec?.labelWidth ?? 200 }), w.input(value, { width = it?.width ?? 220 })])
      : w.muted($"unknown setting type {kind}")
    rows.append(it?.tip != null && kind != "bool" ? w.withTip(control, it.tip) : control)
  }
  return w.col(rows, { gap = 6 })
}

return { page }
