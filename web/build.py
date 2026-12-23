"""Build TWIT's browser edition (its map editor) from this checkout, and run it here.

    python web/build.py            write web/dist
    python web/build.py --serve    the same, then open it at http://127.0.0.1:8321

web/dist is a plain folder of files for any static web host. The engine in it
is this checkout's own map editor (twit.studio), packed into engine.zip; Python itself
(Pyodide) and NumPy and Pillow are loaded by the page from jsDelivr.
"""
from __future__ import annotations

import argparse
import http.server
import json
import shutil
import subprocess
import sys
import webbrowser
import zipfile
from functools import partial
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
SRC = REPO / "src"
STUDIO = SRC / "twit" / "studio"
DIST = HERE / "dist"
PORT = 8321
#: the window needs Qt; render.py is the part of it that is only numpy
UI_KEPT = ("__init__.py", "render.py")


def engine_files():
    """TWIT's map editor (twit.studio) without its window and plugins, and
    the data files it reads; twit/__init__.py makes the package. Nothing else
    of TWIT is needed: the editor imports only itself."""
    yield SRC / "twit" / "__init__.py", "twit/__init__.py"
    for p in sorted(STUDIO.rglob("*")):
        rel = p.relative_to(STUDIO)
        if not p.is_file() or "__pycache__" in rel.parts or p.suffix == ".pyc":
            continue
        if rel.parts[0] == "plugins" or (rel.parts[0] == "ui" and p.name not in UI_KEPT):
            continue
        if p.suffix != ".py" and rel.parts[0] != "data":
            continue
        yield p, p.relative_to(SRC).as_posix()
    yield HERE / "bridge.py", "bridge.py"


def commit() -> str:
    try:
        run = partial(subprocess.run, cwd=REPO, capture_output=True, text=True, check=True)
        head = run(["git", "rev-parse", "--short", "HEAD"]).stdout.strip()
        return head + ("+changes" if run(["git", "status", "--porcelain"]).stdout.strip() else "")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def build(dist: Path = DIST) -> Path:
    sys.path.insert(0, str(SRC))
    from twit import __version__
    if dist.exists():
        shutil.rmtree(dist)
    shutil.copytree(HERE / "static", dist)
    with zipfile.ZipFile(dist / "engine.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for path, name in engine_files():
            # a fixed time, so the same source gives the same file
            info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, path.read_bytes())
    (dist / "build.json").write_text(json.dumps({"version": __version__, "commit": commit()}), encoding="utf-8")
    return dist


class Handler(http.server.SimpleHTTPRequestHandler):
    # Windows' registry can say .js is text/plain, which browsers refuse for modules
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".js": "text/javascript", ".css": "text/css", ".json": "application/json"}

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def main() -> int:
    ap = argparse.ArgumentParser(description="Build the browser edition of TWIT's map editor.")
    ap.add_argument("--serve", action="store_true", help="run it on this PC after building")
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--no-browser", action="store_true", help="with --serve, don't open a browser")
    a = ap.parse_args()
    out = build()
    print(f"Built {out}")
    if not a.serve:
        return 0
    url = f"http://127.0.0.1:{a.port}/"
    with http.server.ThreadingHTTPServer(("127.0.0.1", a.port), partial(Handler, directory=str(out))) as srv:
        print(f"TWIT's map editor is at {url} - close this window to stop it.", flush=True)
        if not a.no_browser:
            webbrowser.open(url)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
