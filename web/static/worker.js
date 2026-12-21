// Runs TWEX's map editor (Python) away from the page, so the page stays
// responsive. Files come in from the folder the person chose; nothing is
// sent anywhere.
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";

let py, bridge, web;
const say = (text) => postMessage({ progress: text });

async function start() {
  say("Loading Python… The first visit can take a minute.");
  const { loadPyodide } = await import(PYODIDE + "pyodide.mjs");
  py = await loadPyodide({ indexURL: PYODIDE });
  say("Loading NumPy and Pillow…");
  await py.loadPackage(["numpy", "pillow"], { messageCallback: () => {} });
  say("Loading TWEX's map editor…");
  const res = await fetch("engine.zip");
  if (!res.ok) throw new Error("engine.zip is missing. Run python web/build.py.");
  py.FS.mkdirTree("/engine");
  py.unpackArchive(await res.arrayBuffer(), "zip", { extractDir: "/engine" });
  py.runPython("import sys; sys.path.insert(0, '/engine')");
  bridge = py.pyimport("bridge");
}
const ready = start();

function bytes(proxy) {
  const out = proxy.toJs();
  proxy.destroy();
  return out;
}

const call = (action, args) => JSON.parse(bridge.call(web, action, JSON.stringify(args)));

let opened = 0, openRoot = null;
async function open({ files, campaign }) {
  const paths = files.map((f) => f.path);
  const plan = JSON.parse(py.globals.get("plan_files")(JSON.stringify(paths)));
  // A fresh folder each time: the last mod stays open until this one is ready.
  const root = `/mods/${++opened}/${plan.name}`;
  const next = bridge.Web(root);
  try {
    let done = 0;
    for (const [i, rel] of plan.read) {
      if (done++ % 10 === 0) say(`Reading ${done.toLocaleString()} of ${plan.read.length.toLocaleString()} files…`);
      py.FS.writeFile(next.place(rel), new Uint8Array(await files[i].file.arrayBuffer()), { canOwn: true });
    }
    say(`Listing ${plan.named.length.toLocaleString()} other files…`);
    next.name_only(plan.named);
    say("Opening the map…");
    next.open(campaign ?? null);
  } catch (err) {
    drop(next, `/mods/${opened}`);
    throw err;
  }
  if (web) drop(web, openRoot);
  web = next;
  openRoot = `/mods/${opened}`;
  return { name: plan.name, packs: plan.packs, status: call("status", {}) };
}

// Frees a mod's map and files. Memory a browser's Python has taken is never
// given back, but freed memory is used again, so this keeps reopening a large
// mod from running the page out.
function drop(mod, path) {
  mod.close();
  mod.destroy();
  py.globals.get("remove_tree")(path);
}

const actions = {
  open,
  campaign: ({ campaign }) => {
    web.open(campaign);
    return call("status", {});
  },
  base: ({ view }) => bytes(web.base_image(view)),
  overlay: ({ borders, coast, rivers }) => bytes(web.overlay_image(borders, coast, rivers)),
  outline: ({ name }) => {
    const got = web.outline(name);
    if (!got) return null;
    const [box, pixels] = got.toJs({ dict_converter: Object.fromEntries });
    got.destroy();
    return { ...box, pixels };
  },
  download: () => bytes(web.download()),
};

const OUT_OF_MEMORY = "The browser ran out of memory for this mod. Reload the page to start again; "
  + "changes not yet downloaded are lost.";

function plain(err) {
  // Out of memory shows as a MemoryError, a failed allocation, or (when even
  // the answer can't be made) an answer that is only spaces.
  const text = String(err?.message ?? err);
  if (/MemoryError|out of memory|Cannot enlarge memory|Array buffer allocation failed/i.test(text)
      || (err instanceof SyntaxError && /JSON/.test(text))) return OUT_OF_MEMORY;
  // A Python error arrives as a whole traceback; its last line is the message.
  const last = text.trim().split("\n").pop();
  return last.replace(/^[\w.]*StudioError: /, "");
}

// One at a time, in order.
let queue = ready.then(() => {
  py.runPython(`
import json, shutil, bridge
def plan_files(paths):
    return json.dumps(bridge.sort_files(json.loads(paths)))
def remove_tree(path):
    shutil.rmtree(path, ignore_errors=True)
`);
  postMessage({ ready: true });
}).catch((err) => postMessage({ failed: plain(err) }));

onmessage = ({ data: { id, action, args } }) => {
  queue = queue.then(async () => {
    try {
      const result = await (actions[action] ?? ((a) => call(action, a)))(args);
      const big = result instanceof Uint8Array ? result : result?.pixels;
      postMessage({ id, result }, big ? [big.buffer] : []);
    } catch (err) {
      postMessage({ id, error: plain(err) });
    }
  });
};
