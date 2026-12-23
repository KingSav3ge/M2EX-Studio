# TWIT's map editor in the browser

TWIT's map editor (`twit.studio`, M2EX Studio's editor) from this checkout,
running in a web page. It is a first version: you can open a mod, look at its map, run Check map,
apply Check map's fixes, and download the files that changed.

## Run it

Double-click **TWIT Map (browser).bat** in the folder above, or:

```powershell
python web/build.py --serve
```

It opens at `http://127.0.0.1:8321`, served from this PC only. The first visit
downloads Python, NumPy and Pillow for the browser from jsDelivr, so it needs
an internet connection and can take a minute.

## What it does with your mod

- You choose the mod's folder. The page reads the campaign map layers and the
  text, XML and battle model files, and only the names of everything else.
- Nothing is uploaded, though the browser may use that word when it asks.
- The page can't write to the folder. **Review and download** gives you a ZIP
  with `changed`, `originals` and a note saying where they go and what to delete.
- The game's own files and packs aren't in the folder you choose, so Check map
  may note a missing picture or model that the game supplies.

Painting, the campaign tools and the data editors are in TWIT's window (the
Map page) only, for now.

## Build and publish

`python web/build.py` writes `web/dist`, a plain folder for any static web host.
It has no server code, accounts, database or settings. Build it again after any
change to `src/twit/studio` or `web`. The footer shows the version and commit it was
built from.

This isn't the source of M2EX Studio's existing hosted site, which has its own
project and also serves the Forge.

## How it fits together

| File | What it does |
|---|---|
| `static/` | The page: `app.js` draws the map and panels, `worker.js` runs Python off the page |
| `bridge.py` | Takes the folder in, answers the page, makes the ZIP. No browser code |
| `build.py` | Packs the map editor with the page, and serves it for trying out |

A browser's Python is 32-bit and has no threads or processes, so engine code
used here can't assume any of those. `tests/studio/test_web.py` covers the bridge
and the build, but not the page, under ordinary Python.

It was M2EX Studio's browser edition (its `claude/web-edition` branch, 6768d56), moved
onto TWIT: only the map editor goes into `engine.zip` (`twit/__init__.py` and
`twit/studio`, without its window and plugins), since the editor imports nothing
else of TWIT.
