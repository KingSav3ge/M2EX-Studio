"""`twex map ...`: the map editor from the command line.

Ported from M2EX Studio's run.py by KingSav3ge / Ian Cameron of T!DEMarch
Studios (https://github.com/KingSav3ge/M2EX-Studio). Modified for TWEX: the
commands are sub-commands of `twex map` (and `python -m twex.studio`), the
settings folder is TWEX's (twex.paths.config_dir), and `edit` runs the same
studio_* tools as the MCP server, as operations given as data.

    twex map check [MOD]                 the libraries the map editor needs; read MOD's map
    twex map info MOD [--campaign C]     the map: size, provinces, campaigns, signed heights, problems
    twex map tools                       the studio_* tools `edit` and the MCP server run
    twex map edit MOD OPS [--save]       run tools in order on one open map, then show the save
                                         plan (a dry run) or, with --save, save with a backup
    twex map render MOD OUT.png [--view V] [--campaign C] [--scale N]
                                         a picture of the map, as the editor draws it
    twex map signed-check MOD            which heights the game will take: the .hgt or the .tga
    twex map signed-candidate CAND MOD [--save]
                                         apply a sparse signed-heights candidate (dry run until --save)
    twex map forge-inbox [MOD] [--campaign C] [--apply]
                                         take in what Codex sent from the DLVA Forge (dry run until --apply)
    twex map mcp                         the map editor's own MCP server (twex mcp includes its tools)
    twex map window [MOD]                the map editor in a window of its own
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import List, Optional

from ..paths import config_dir, map_settings

USAGE = __doc__.split("\n\n", 2)[2] if __doc__ else ""


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "-"


def _print_check(chk: dict) -> None:
    for line in chk["passed"]:
        print("  ok     ", line)
    for line in chk["failed"]:
        print("  FAILED ", line)
    for line in chk["notes"]:
        print("  note   ", line)


def _opt(argv: List[str], flag: str, default=None):
    if flag in argv:
        i = argv.index(flag)
        if i + 1 >= len(argv):
            raise SystemExit(f"{flag} needs a value.")
        value = argv[i + 1]
        del argv[i:i + 2]
        return value
    return default


def _flag(argv: List[str], flag: str) -> bool:
    if flag in argv:
        argv.remove(flag)
        return True
    return False


def check(argv) -> int:
    import numpy
    import PIL
    from . import __version__
    print("Python", sys.version.split()[0], sys.executable)
    print("numpy", numpy.__version__, "| Pillow", PIL.__version__)
    try:
        import PySide6
        print("Qt (PySide6)", PySide6.__version__)
    except ImportError:
        print("Qt (PySide6): not installed - the map editor's window needs it; the commands don't")
    print("Map editor (from M2EX Studio)", __version__)
    mod = next((a for a in argv if not a.startswith("-")), None)
    if mod:
        import time
        from .edit.mapdoc import MapDoc
        t = time.time()
        d = MapDoc(mod)
        print(f"{d.mod.root}: {d.width} x {d.height} tiles, {len(d.provinces())} provinces, "
              f"campaign {d.campaign or '-'}, read in {time.time() - t:.1f}s")
        for p in d.problems:
            print("  problem:", p)
    return 0


def info(mod: str, campaign: Optional[str] = None) -> dict:
    """The map's size, campaigns, provinces and problems, without a window."""
    from .mcp.session import Session
    s = Session(config_dir())
    st = s.open(mod, campaign)
    d = s.doc
    st["provinces"] = [{"name": r.name, "settlement": r.settlement, "colour": list(r.rgb)} for r in d.provinces()]
    st["campaigns"] = d.mod.campaigns()
    st["map_folder"] = d.mod.rel(d.map_dir)
    st["problems"] = list(d.problems)
    return st


def tool_names() -> dict:
    from .mcp.server import tools
    from .mcp.session import Session
    table = tools(Session(None))
    return {"tools": [{"name": n, "description": d, "writes": not ro, "arguments": sorted(schema.get("properties", {}))}
                      for n, (d, schema, ro, _x, _f) in table.items()]}


SKIP_IN_EDIT = {"studio_open", "studio_save", "studio_undo_save", "studio_forge_inbox"}


def edit(mod: str, ops: List[dict], campaign: Optional[str] = None, do_save: bool = False,
         label: str = "") -> dict:
    """Run studio_* tools in order on one open map. The map stays in memory, so
    nothing is written unless do_save; then it saves once, with a backup in the
    mod's .twex/history (twex undo takes it back). Without do_save the result
    holds each tool's answer and the save plan."""
    from .mcp.server import Server
    srv = Server(config_dir())
    srv.call("studio_open", {"mod": str(mod), **({"campaign": campaign} if campaign else {})})
    if srv.session.doc is None:
        raise ValueError(f"{mod}: could not open the map")
    results = []
    for i, op in enumerate(ops):
        if not isinstance(op, dict) or "tool" not in op:
            raise ValueError(f"operation {i + 1}: give {{\"tool\": \"studio_...\", ...arguments}}")
        name = op["tool"] if op["tool"].startswith("studio_") else "studio_" + op["tool"]
        if name in SKIP_IN_EDIT:
            raise ValueError(f"operation {i + 1}: {name} is not an edit; `twex map edit` opens and saves for you")
        args = {k: v for k, v in op.items() if k != "tool"}
        got = srv.call(name, args)
        text = got["content"][0]["text"]
        if got.get("isError"):
            raise ValueError(f"operation {i + 1} ({name}): {text}. Nothing was saved.")
        results.append({"tool": name, "result": got.get("structuredContent", text)})
    plan = srv.call("studio_plan_save", {})
    out = {"saved": False, "results": results, "plan": plan.get("structuredContent")}
    if do_save:
        got = srv.call("studio_save", {"label": label or "twex map edit"})
        if got.get("isError"):
            raise ValueError(got["content"][0]["text"])
        out["saved"] = True
        out["history_entry"] = got.get("structuredContent")
    else:
        out["note"] = "A dry run: nothing was written. Run it again with --save to write it (with a backup)."
    return out


def render(mod: str, out: str, view: str = "political", campaign: Optional[str] = None, scale: int = 1) -> dict:
    """A PNG of the map as the editor draws a view (no window needed)."""
    from PIL import Image
    from .edit.mapdoc import MapDoc
    from .ui.render import VIEWS, Renderer
    if view not in VIEWS:
        raise ValueError(f"unknown view {view!r}; one of: {', '.join(VIEWS)}")
    import numpy as np
    d = MapDoc(mod, campaign)
    r = Renderer(d)
    r.view = view
    r.full()

    def channels(argb):
        return [((argb >> s) & 0xFF).astype(np.float32) for s in (16, 8, 0, 24)]
    br, bg, bb, _ba = channels(r.base)
    orr, og, ob, oa = channels(r.over)
    a = oa / 255.0
    rgb = np.stack([br * (1 - a) + orr * a, bg * (1 - a) + og * a, bb * (1 - a) + ob * a], axis=-1)
    img = Image.fromarray(rgb.round().astype(np.uint8), "RGB")
    if scale > 1:
        img = img.resize((img.width * scale, img.height * scale), Image.NEAREST)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    return {"file": str(out), "view": view, "width": img.width, "height": img.height}


def signed_check(argv) -> int:
    from .edit import save
    from .edit.mapdoc import MapDoc
    if not argv:
        raise SystemExit("signed-check needs the mod folder.")
    d = MapDoc(argv[0])
    for name in ("map_heights.hgt", "map_heights.tga", "map.rwm"):
        f = d.map_dir / name
        print(f"{name:16} {_sha(f)}" + (f"  {f.stat().st_mtime_ns}" if f.is_file() else ""))
    if not d.signed_mode:
        print("No map_heights.hgt: this map uses the legacy TGA heights.")
        return 1
    chk = save.check_signed_provider(d)
    _print_check(chk)
    return 0 if chk["ok"] else 1


def signed_candidate(argv) -> int:
    from .edit import candidate, save
    from .edit.mapdoc import MapDoc, StudioError
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 2:
        raise SystemExit("signed-candidate needs CANDIDATE.json and the mod folder.")
    cand = candidate.read(args[0])
    d = MapDoc(args[1])
    hpath = d.map_dir / "map_heights.hgt"
    print(f"{len(cand.xs)} signed sample edits from {cand.path}")
    print("HGT now      ", d.signed.digest if d.signed else "-",
          "(candidate expects", (cand.before_sha or "-") + ")")
    try:
        res = candidate.apply(d, cand)
    except StudioError as exc:
        print("REFUSED:", exc)
        return 1
    after = hashlib.sha256(d.signed.encode()).hexdigest()
    print("HGT after    ", after, "(candidate expects", (cand.after_sha or "-") + ")")
    print(res.summary())
    p = save.plan(d, "signed heights candidate")
    for c in p.changes:
        print(f"  {c.action:7} {c.rel}  ({c.why})")
    if "--save" not in argv:
        print("Dry run: nothing written. Add --save to save it (with a backup in the mod's history).")
        return 0
    tga_before = _sha(d.map_dir / "map_heights.tga")
    try:
        entry = save.save(d, f"signed heights from {cand.path.parent.parent.name}")
    except StudioError as exc:
        print("SAVE CHECK FAILED:", exc)
        return 1
    print(f"Saved as history entry {entry['id']}; HGT {_sha(hpath)}")
    print(f"map_heights.tga {'unchanged' if _sha(d.map_dir / 'map_heights.tga') == tga_before else 'CHANGED'}")
    _print_check(entry["signed_check"])
    return 0 if entry["signed_check"]["ok"] else 1


def forge_inbox(argv) -> int:
    """What Codex sent from the Forge: take the records in, check the
    changesets against MOD and, with --apply, save them (backup, history,
    undo). Without --apply it is a dry run."""
    from .plugins.forge import inbox
    from .plugins.forge.workspace import ForgeError, Workspace
    argv = list(argv)
    campaign = _opt(argv, "--campaign")
    apply = _flag(argv, "--apply")
    args = [a for a in argv if not a.startswith("--")]
    if len(args) > 1:
        raise SystemExit("Usage: twex map forge-inbox [MOD] [--campaign NAME] [--apply]")
    data = config_dir() / "plugin-data" / "forge"
    try:
        ws = Workspace.open(data / "workspace.json")
    except ForgeError as exc:
        print("REFUSED:", exc)
        return 1
    box = inbox.folder(data)
    box.mkdir(parents=True, exist_ok=True)
    mod = Path(args[0]) if args else None
    refused = inbox.process(ws, box, mod, campaign, apply=apply)
    return 1 if refused else 0


def window(argv) -> int:
    from .ui.app import main as app_main
    return app_main(argv, config_dir())


def _print(data, text: bool) -> None:
    if text:
        from ..readable import render as readable
        print(readable(data))
    else:
        print(json.dumps(data, indent=1, ensure_ascii=False, default=str))


def _load_ops(value: str):
    raw = Path(value[1:]).read_text(encoding="utf-8") if value.startswith("@") else value
    got = json.loads(raw)
    return got if isinstance(got, list) else [got]


def main(argv: Optional[List[str]] = None, text: bool = False) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(USAGE)
        return 0
    cmd, rest = argv[0], argv[1:]
    try:
        if cmd == "check":
            return check(rest)
        if cmd == "signed-check":
            return signed_check(rest)
        if cmd == "signed-candidate":
            return signed_candidate(rest)
        if cmd == "forge-inbox":
            return forge_inbox(rest)
        if cmd == "mcp":
            from .mcp.server import main as mcp_main
            return mcp_main(config_dir())
        if cmd == "window":
            return window(rest)
        if cmd == "tools":
            _print(tool_names(), text)
            return 0
        campaign = _opt(rest, "--campaign")
        if cmd == "info":
            if not rest:
                raise SystemExit("map info needs the mod folder.")
            _print(info(rest[0], campaign), text)
            return 0
        if cmd == "edit":
            do_save = _flag(rest, "--save")
            label = _opt(rest, "--label", "")
            if len(rest) != 2:
                raise SystemExit("Usage: twex map edit MOD OPS [--save] (OPS is JSON or @file.json)")
            _print(edit(rest[0], _load_ops(rest[1]), campaign, do_save, label), text)
            return 0
        if cmd == "render":
            view = _opt(rest, "--view", "political")
            scale = int(_opt(rest, "--scale", "1"))
            if len(rest) != 2:
                raise SystemExit("Usage: twex map render MOD OUT.png [--view V] [--campaign C] [--scale N]")
            _print(render(rest[0], rest[1], view, campaign, scale), text)
            return 0
    except (ValueError, OSError) as e:
        _print({"error": str(e)}, text)
        return 1
    except Exception as e:                       # the map editor's own refusals (StudioError and friends)
        if type(e).__name__.endswith("Error"):
            _print({"error": str(e)}, text)
            return 1
        raise
    print(f"Unknown map command {cmd!r}.\n\n{USAGE}")
    return 2


__all__ = ["main", "edit", "info", "render", "tool_names", "map_settings"]
