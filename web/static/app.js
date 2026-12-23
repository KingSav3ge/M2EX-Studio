const $ = (id) => document.getElementById(id);
const canvas = $("map"), ctx = canvas.getContext("2d");

// -- the engine ---------------------------------------------------------------
const worker = new Worker("worker.js", { type: "module" });
const waiting = new Map();
let serial = 0, busy = 0;

function ask(action, args = {}) {
  return new Promise((resolve, reject) => {
    waiting.set(++serial, { resolve, reject });
    worker.postMessage({ id: serial, action, args });
  });
}

worker.onerror = (e) => tell(`The engine didn't start: ${e.message || "worker.js couldn't be loaded"}`, true);
worker.onmessage = ({ data }) => {
  if (data.progress) return tell(data.progress);
  if (data.failed) return tell(`The engine didn't start: ${data.failed}. Check your connection, then reload.`, true);
  if (data.ready) {
    $("open").disabled = false;
    return tell("Ready. Open a mod to begin.");
  }
  const { resolve, reject } = waiting.get(data.id);
  waiting.delete(data.id);
  data.error ? reject(new Error(data.error)) : resolve(data.result);
};

function tell(text, error = false) {
  $("message").textContent = text;
  $("message").classList.toggle("error", error);
}

// Runs one job at a time from the buttons, and reports a failure in the footer.
async function job(text, fn) {
  if (busy) return;
  busy++;
  buttons();
  tell(text);
  try {
    const said = await fn();
    tell(said ?? "Ready.");
  } catch (err) {
    tell(err.message, true);
  } finally {
    busy--;
    buttons();
  }
}

// -- what is open ----------------------------------------------------------------
let mod = null;        // the engine's status
let view = "political";
let layers = { base: null, over: null, outline: null };
let selected = null, tile = null, provinces = [];

function buttons() {
  const idle = mod && !busy;
  $("open").disabled = busy > 0;
  $("campaign").disabled = !idle;
  $("undo").disabled = !(idle && mod.undo.length);
  $("redo").disabled = !(idle && mod.redo.length);
  $("review").disabled = !(idle && mod.unsaved);
  $("run-check").disabled = !idle;
  for (const b of document.querySelectorAll("[data-fix]")) b.disabled = !idle;
}

function image(pixels, w, h) {
  const c = new OffscreenCanvas(w, h);
  c.getContext("2d").putImageData(new ImageData(new Uint8ClampedArray(pixels.buffer), w, h), 0, 0);
  return c;
}

// A view or overlay choice always counts, even while something else runs.
function redraw(fn) {
  fn().catch((err) => tell(err.message, true));
}

async function drawBase() {
  const want = view, [w, h] = mod.size;
  const pixels = await ask("base", { view: want });
  if (want === view) layers.base = image(pixels, w, h);
  paint();
}

async function drawOver() {
  const [w, h] = mod.size;
  layers.over = image(await ask("overlay", {
    borders: $("borders").checked, coast: $("coast").checked, rivers: $("rivers").checked }), w, h);
  paint();
}

async function showMod(status) {
  mod = status;
  selected = tile = null;
  layers = { base: null, over: null, outline: null };
  if (!mod.views.some((v) => v.code === view)) view = "political";
  $("welcome").hidden = true;
  $("campaign-box").hidden = !mod.campaigns.length;
  $("campaign").replaceChildren(...mod.campaigns.map((c) => new Option(c, c, false, c === mod.campaign)));
  $("views").replaceChildren(...mod.views.map((v) => {
    const input = el("input", { type: "radio", name: "view", value: v.code, checked: v.code === view });
    input.onchange = () => { view = v.code; redraw(drawBase); };
    return el("label", {}, input, " " + v.label);
  }));
  $("selection").replaceChildren(el("p", { className: "quiet" }, "Click the map to see what's there."));
  $("findings").replaceChildren();
  fit();
  await drawBase();
  await drawOver();
  await loadProvinces();
}

const describe = () => `${mod.size[0].toLocaleString()} × ${mod.size[1].toLocaleString()} tiles, `
  + `${mod.provinces.toLocaleString()} provinces${mod.signed_heights ? ", signed heights" : ""}.`
  + (mod.problems.length ? ` ${mod.problems.join(" ")}` : "");

// After a fix, undo or redo: the map may look different, the place stays.
async function refresh() {
  mod = await ask("status");
  await drawBase();
  await drawOver();
  await loadProvinces();
  if (tile) await select(...tile);
}

// -- opening --------------------------------------------------------------------
const leave = () => !mod?.unsaved || confirm("Your changes haven't been copied into the mod. Open something else and lose them?");

$("open").onclick = () => { if (leave()) $("folder").click(); };
$("folder").onchange = () => {
  const files = [...$("folder").files].map((file) => ({ path: file.webkitRelativePath, file }));
  $("folder").value = "";
  if (files.length) openFiles(files);
};

function openFiles(files) {
  return job("Looking through the folder…", async () => {
    const got = await ask("open", { files });
    document.title = `${got.name} - TWIT map editor`;
    await showMod(got.status);
    return `${got.name}: ${describe()}` + (got.packs ? " Its packs weren't read." : "");
  });
}

$("campaign").onchange = () => {
  const campaign = $("campaign").value;
  if (!leave()) { $("campaign").value = mod.campaign; return; }
  job("Opening the campaign…", async () => {
    if (mod.unsaved) await ask("discard");
    await showMod(await ask("campaign", { campaign }));
    return describe();
  });
};

addEventListener("beforeunload", (e) => { if (mod?.unsaved) e.preventDefault(); });

// -- the map --------------------------------------------------------------------
let at = { x: 0, y: 0, zoom: 1 };          // map tile at the canvas's top left
let drawing = false;

function fit() {
  const { clientWidth: w, clientHeight: h } = canvas;
  at.zoom = Math.min(w / mod.size[0], h / mod.size[1]) || 1;
  at.x = (mod.size[0] - w / at.zoom) / 2;
  at.y = (mod.size[1] - h / at.zoom) / 2;
  paint();
}

function paint() {
  if (drawing) return;
  drawing = true;
  requestAnimationFrame(() => {
    drawing = false;
    const ratio = devicePixelRatio || 1, w = canvas.clientWidth, h = canvas.clientHeight;
    if (canvas.width !== Math.round(w * ratio) || canvas.height !== Math.round(h * ratio)) {
      canvas.width = Math.round(w * ratio);
      canvas.height = Math.round(h * ratio);
    }
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (!mod) return;
    const s = at.zoom * ratio;
    ctx.setTransform(s, 0, 0, s, -at.x * s, -at.y * s);
    ctx.imageSmoothingEnabled = s < 1;
    if (layers.base) ctx.drawImage(layers.base, 0, 0);
    if (layers.over) ctx.drawImage(layers.over, 0, 0);
    if (layers.outline) ctx.drawImage(layers.outline.image, layers.outline.x, layers.outline.y);
    if ($("markers").checked) drawMarkers(s, ratio);
    if (tile) {
      ctx.lineWidth = 2 * ratio / s;
      ctx.strokeStyle = "#d9a441";
      const size = Math.max(1, 9 * ratio / s);
      ctx.strokeRect(tile[0] + .5 - size / 2, tile[1] + .5 - size / 2, size, size);
    }
  });
}

function drawMarkers(s, ratio) {
  const r = Math.max(.5, Math.min(4, .7 + at.zoom) * ratio / s);   // small enough to see past when zoomed out
  const x1 = at.x + canvas.width / s, y1 = at.y + canvas.height / s;
  ctx.lineWidth = Math.min(1, .4 + at.zoom) * ratio / s;
  ctx.strokeStyle = "#000";
  for (const [kind, x, y] of mod.markers) {
    if (x < at.x - 1 || y < at.y - 1 || x > x1 || y > y1) continue;
    ctx.fillStyle = kind === "port" ? "#7fd0ff" : "#fff";
    ctx.beginPath();
    kind === "port" ? ctx.arc(x + .5, y + .5, r, 0, 7) : ctx.rect(x + .5 - r, y + .5 - r, 2 * r, 2 * r);
    ctx.fill();
    ctx.stroke();
  }
}

function zoomBy(factor, px = canvas.clientWidth / 2, py = canvas.clientHeight / 2) {
  if (!mod) return;
  const least = Math.min(canvas.clientWidth / mod.size[0], canvas.clientHeight / mod.size[1]) / 2;
  const zoom = Math.max(Math.min(least, 1), Math.min(48, at.zoom * factor));
  at.x += px / at.zoom - px / zoom;
  at.y += py / at.zoom - py / zoom;
  at.zoom = zoom;
  paint();
}

function goTo(x, y, zoom = Math.max(at.zoom, 6)) {
  at.zoom = zoom;
  at.x = x + .5 - canvas.clientWidth / zoom / 2;
  at.y = y + .5 - canvas.clientHeight / zoom / 2;
  paint();
}

const under = (e) => [Math.floor(at.x + e.offsetX / at.zoom), Math.floor(at.y + e.offsetY / at.zoom)];
const onMap = ([x, y]) => mod && x >= 0 && y >= 0 && x < mod.size[0] && y < mod.size[1];

let drag = null;
canvas.onpointerdown = (e) => {
  if (!mod) return;
  drag = { x: e.offsetX, y: e.offsetY, from: { ...at }, moved: false };
  canvas.setPointerCapture(e.pointerId);
};
canvas.onpointermove = (e) => {
  const t = under(e);
  $("where").textContent = onMap(t) ? `${t[0]}, ${t[1]}` : "";
  if (!drag) return;
  const dx = e.offsetX - drag.x, dy = e.offsetY - drag.y;
  if (Math.hypot(dx, dy) > 4) drag.moved = true;
  if (drag.moved) {
    at.x = drag.from.x - dx / at.zoom;
    at.y = drag.from.y - dy / at.zoom;
    paint();
  }
};
canvas.onpointerup = (e) => {
  const click = drag && !drag.moved;
  drag = null;
  const t = under(e);
  if (click && onMap(t)) pick(...t);
};
canvas.onpointercancel = () => { drag = null; };
canvas.addEventListener("wheel", (e) => {
  e.preventDefault();
  zoomBy(Math.exp(-e.deltaY * .0015), e.offsetX, e.offsetY);
}, { passive: false });
canvas.onkeydown = (e) => {
  const step = 60 / at.zoom;
  const move = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] }[e.key];
  if (move) { at.x += move[0]; at.y += move[1]; paint(); e.preventDefault(); }
  if (e.key === "+" || e.key === "=") zoomBy(1.4);
  if (e.key === "-") zoomBy(1 / 1.4);
};
$("in").onclick = () => zoomBy(1.6);
$("out").onclick = () => zoomBy(1 / 1.6);
$("fit").onclick = () => mod && fit();
for (const id of ["borders", "coast", "rivers"]) $(id).onchange = () => mod && redraw(drawOver);
$("markers").onchange = paint;
new ResizeObserver(paint).observe(canvas);

// -- selecting --------------------------------------------------------------------
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

function rows(title, pairs) {
  $("selection").replaceChildren(el("h2", {}, title),
    el("dl", {}, ...pairs.flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, String(v))])));
}

async function outline(name) {
  if (name === selected && layers.outline) return;
  selected = name;
  const got = name ? await ask("outline", { name }) : null;
  if (selected !== name) return;
  layers.outline = got && { x: got.x, y: got.y, image: image(got.pixels, got.w, got.h) };
  paint();
}

async function select(x, y) {
  tile = [x, y];
  paint();
  const got = await ask("inspect", { x, y, view });
  if (tile?.[0] !== x || tile[1] !== y) return;      // another click came first
  rows(got.title, got.rows);
  layers.outline = null;
  await outline(got.province ?? null);
}

async function pick(x, y) {
  show("selection");
  try { await select(x, y); } catch (err) { tell(err.message, true); }
}

// -- provinces ------------------------------------------------------------------------
async function loadProvinces() {
  provinces = (await ask("provinces")).provinces;
  listProvinces();
}

function listProvinces() {
  const q = $("search").value.trim().toLowerCase();
  const hits = provinces.filter((p) => !q || [p.name, p.shown, p.settlement, p.owner ?? ""].some((s) => s.toLowerCase().includes(q)));
  $("count").textContent = hits.length > 300 ? `First 300 of ${hits.length.toLocaleString()}. Type to narrow the list.`
    : hits.length ? `${hits.length} province${hits.length === 1 ? "" : "s"}` : "No province matches.";
  $("list").replaceChildren(...hits.slice(0, 300).map((p) => {
    const swatch = el("span", { className: "swatch" });
    swatch.style.background = `rgb(${p.rgb})`;
    const b = el("button", {}, swatch, el("span", {}, p.shown, el("small", {}, [p.settlement, p.owner].filter(Boolean).join(", "))));
    b.onclick = () => openProvince(p.name);
    return el("li", {}, b);
  }));
}
$("search").oninput = listProvinces;

async function openProvince(name) {
  try {
    const got = await ask("province", { name });
    const r = got.record;
    tile = null;
    show("selection");
    rows(got.title, [...got.rows,
      ["Region colour", r.rgb.join(" ")], ["Founded by", r.creator], ["Rebels", r.rebels],
      ["Resources", r.resources.join(", ") || "None"], ["Triumph value", r.triumph], ["Farming", r.farming],
      ["Religions", r.religions.filter(([, n]) => n).map(([k, n]) => `${k} ${n}%`).join(", ")]]);
    const town = mod.markers.find((m) => m[0] === "settlement" && m[3] === name);
    if (got.box) {
      const [x0, y0, x1, y1] = got.box;
      const zoom = Math.min(24, .6 * Math.min(canvas.clientWidth / (x1 - x0 + 1), canvas.clientHeight / (y1 - y0 + 1)));
      goTo((x0 + x1) / 2, (y0 + y1) / 2, zoom);
    } else if (town) goTo(town[1], town[2]);
    layers.outline = null;
    await outline(name);
  } catch (err) { tell(err.message, true); }
}

// -- tabs ---------------------------------------------------------------------------------
const tabs = [...document.querySelectorAll("[role=tab]")];
function show(id) {
  for (const t of tabs) {
    const on = t.getAttribute("aria-controls") === id;
    t.setAttribute("aria-selected", on);
    t.tabIndex = on ? 0 : -1;
    $(t.getAttribute("aria-controls")).hidden = !on;
  }
}
tabs.forEach((t, i) => {
  t.onclick = () => show(t.getAttribute("aria-controls"));
  t.onkeydown = (e) => {
    const by = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (by) { const next = tabs[(i + by + tabs.length) % tabs.length]; next.click(); next.focus(); }
  };
});

// -- Check map ------------------------------------------------------------------------------
const NAMES = { fatal: "Fatal", warn: "Warnings", note: "Notes" };

async function check() {
  const rep = await ask("check");
  const out = [el("p", {}, rep.summary)];
  if (Object.keys(rep.rules_failed).length)
    out.push(el("p", { className: "fatal" }, `These checks didn't finish: ${Object.entries(rep.rules_failed).map(([k, v]) => `${k} (${v})`).join("; ")}`));
  const fixes = Object.entries(rep.fixes).filter(([, f]) => f.count);
  if (fixes.length > 1) {
    const all = el("button", {}, "Fix everything");
    all.dataset.fix = "all";
    all.onclick = () => job("Fixing everything…", async () => {
      const { result } = await ask("fix", { code: "all" });
      await refresh();
      await check();
      return result;
    });
    out.push(el("p", {}, all));
  }
  if (fixes.length) out.push(el("h2", {}, "Can be fixed here"), el("ul", {}, ...fixes.map(([code, f]) => {
    const b = el("button", {}, "Fix");
    b.dataset.fix = code;
    b.onclick = () => job("Fixing…", async () => {
      const { result } = await ask("fix", { code });
      await refresh();
      await check();
      return result;
    });
    return el("li", {}, `${f.label} (${f.count.toLocaleString()})`, el("br"), b);
  })));
  for (const [severity, name] of Object.entries(NAMES)) {
    const hits = rep.findings.filter((f) => f.severity === severity);
    if (!hits.length) continue;
    out.push(el("h2", { className: severity }, name), el("ul", {}, ...hits.map((f) => {
      const li = el("li", {}, f.message);
      if (f.file) li.append(el("small", {}, f.file));
      if (f.tile) {
        const b = el("button", {}, `Show ${f.tile[0]}, ${f.tile[1]}`);
        b.onclick = () => { goTo(...f.tile); select(...f.tile).catch((err) => tell(err.message, true)); };
        li.append(b);
      }
      return li;
    })));
  }
  const shown = rep.findings.length, all = rep.fatal + rep.warnings + rep.notes;
  if (all > shown) out.push(el("p", { className: "quiet" }, `The first ${shown.toLocaleString()} of ${all.toLocaleString()} are listed.`));
  out.push(el("p", { className: "quiet" }, "The game's own files and packs can't be looked in from here, so some missing files may be ones the game supplies."));
  $("findings").replaceChildren(...out);
  return rep.summary;
}
$("run-check").onclick = () => job("Checking the map. A large mod can take a minute or more…", check);

// -- undo and download ----------------------------------------------------------------------------
for (const [id, word] of [["undo", "Undone"], ["redo", "Redone"]]) {
  $(id).onclick = () => job("Working…", async () => {
    const got = await ask(id);
    await refresh();
    $("findings").replaceChildren(el("p", { className: "quiet" }, "The map has changed since the last check."));
    return `${word}: ${got.undone ?? got.redone}`;
  });
}

const size = (n) => n < 1024 ? `${n} bytes` : n < 1048576 ? `${(n / 1024).toFixed(0)} KB` : `${(n / 1048576).toFixed(1)} MB`;
$("review").onclick = () => job("Working out what changed…", async () => {
  const got = await ask("changes");
  $("review-summary").textContent = got.summary;
  $("review-list").replaceChildren(...got.changes.map((c) => el("li", {}, c.file,
    el("small", { className: "quiet" }, el("br"), c.action === "delete" ? `You delete this one: ${c.why}` : `${c.why}, ${size(c.bytes)}`),
    c.lines ? el("pre", { className: "lines" }, c.lines) : "")));
  $("download").disabled = !got.changes.length;
  $("review-box").showModal();
});
$("review-close").onclick = () => $("review-box").close();
$("download").onclick = () => job("Making the ZIP…", async () => {
  const zip = await ask("download");
  const a = el("a", { href: URL.createObjectURL(new Blob([zip], { type: "application/zip" })), download: "twit-map-changes.zip" });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 60000);
  $("review-box").close();
  return "Downloaded twit-map-changes.zip. Read the note inside before copying it in.";
});

fetch("build.json").then((r) => r.json()).then((b) => { $("version").textContent = `${b.version} (${b.commit})`; }).catch(() => {});
