"""Start M2EX Studio.

    python run.py [mod folder]     open the window (and that mod)
    python run.py --check [mod]    report Python, numpy, Pillow and Qt, and
                                   read the mod's map without a window
    python run.py --signed-check MOD
                                   read MOD's map_heights.hgt / .tga / map.rwm
                                   back from disk and say which heights the
                                   game will take (exit 1 if not the HGT)
    python run.py --signed-candidate CANDIDATE.json MOD [--save]
                                   apply a sparse HGT candidate with the
                                   land-only signed tools; a dry run unless
                                   --save, which saves through the normal
                                   history (undo it in History)
    python run.py --forge-inbox [MOD] [--campaign NAME] [--apply]
                                   take in what Codex sent from the Forge
                                   (config/plugins/forge/inbox): work items,
                                   results and handoffs; check its changesets
                                   against MOD, and with --apply save them
                                   (undo them in History). A dry run unless
                                   --apply; exit 1 if anything was refused

    python run.py --mcp            M2EX Studio as a plugin: an MCP tool server on
                                   stdin/stdout for Claude or Codex (open, inspect,
                                   paint, check, save with backup and undo)

    python run.py --setup-codex    check the local tool server and register it
                                   in Codex's native config.toml (no Qt needed)
    python run.py --check-codex [MOD]
                                   check all Studio tools; optionally open MOD
                                   read-only, without changing Codex settings

Qt (PySide6) is used from wherever Python already finds it. If it isn't
installed, the launcher looks for an unpacked copy in ``vendor`` here or in
the M2EX-Mod-Studio folder next to this one, and failing that unpacks the
PySide6-Essentials and shiboken6 wheels from a ``wheels`` folder in either.
Nothing is installed anywhere else.
"""
from __future__ import annotations

import os
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
#: M2EX_STUDIO_CONFIG points the Studio at another settings folder (tests, a second profile)
CONFIG = Path(os.environ.get("M2EX_STUDIO_CONFIG") or HERE / "config")
SEARCH = [HERE, HERE.parent / "M2EX-Mod-Studio"]


def _try_qt() -> bool:
    try:
        import PySide6  # noqa: F401
        return True
    except ImportError:
        return False


def ensure_qt() -> str:
    if _try_qt():
        return "installed"
    for base in SEARCH:
        vendor = base / "vendor"
        if (vendor / "PySide6").is_dir():
            sys.path.insert(0, str(vendor))
            if _try_qt():
                return str(vendor)
            sys.path.remove(str(vendor))
    for base in SEARCH:
        wheels = sorted((base / "wheels").glob("*.whl")) if (base / "wheels").is_dir() else []
        if any("pyside6" in w.name.lower() for w in wheels):
            vendor = HERE / "vendor"
            vendor.mkdir(exist_ok=True)
            for whl in wheels:
                if any(k in whl.name.lower() for k in ("pyside6", "shiboken6")):
                    with zipfile.ZipFile(whl) as z:
                        z.extractall(vendor)
            sys.path.insert(0, str(vendor))
            if _try_qt():
                return f"unpacked from {base / 'wheels'}"
    raise SystemExit("Qt for Python (PySide6) was not found. Put the PySide6-Essentials and "
                     f"shiboken6 wheel files in {HERE / 'wheels'} and start again.")


def check(argv) -> int:
    import numpy
    import PIL
    print("Python", sys.version.split()[0], sys.executable)
    print("numpy", numpy.__version__, "| Pillow", PIL.__version__)
    print("Qt:", ensure_qt())
    sys.path.insert(0, str(HERE))
    from m2studio import __version__
    print("M2EX Studio", __version__)
    mod = next((a for a in argv if not a.startswith("-")), None)
    if mod:
        import time
        from m2studio.edit.mapdoc import MapDoc
        t = time.time()
        d = MapDoc(mod)
        print(f"{d.mod.root}: {d.width} x {d.height} tiles, {len(d.provinces())} provinces, "
              f"campaign {d.campaign or '-'}, read in {time.time() - t:.1f}s")
        for p in d.problems:
            print("  problem:", p)
    return 0


def _sha(path: Path) -> str:
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "-"


def _print_check(chk: dict) -> None:
    for line in chk["passed"]:
        print("  ok     ", line)
    for line in chk["failed"]:
        print("  FAILED ", line)
    for line in chk["notes"]:
        print("  note   ", line)


def signed_check(argv) -> int:
    sys.path.insert(0, str(HERE))
    from m2studio.edit import save
    from m2studio.edit.mapdoc import MapDoc
    if not argv:
        raise SystemExit("--signed-check needs the mod folder.")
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
    sys.path.insert(0, str(HERE))
    from m2studio.edit import candidate, save
    from m2studio.edit.mapdoc import MapDoc, StudioError
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 2:
        raise SystemExit("--signed-candidate needs CANDIDATE.json and the mod folder.")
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
    import hashlib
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
    changesets against MOD and, with --apply, save them through the Studio's
    save (backup, History, undo a save). Without --apply it is a dry run."""
    sys.path.insert(0, str(HERE))
    from m2studio.plugins.forge import inbox
    from m2studio.plugins.forge.workspace import ForgeError, Workspace
    args = [a for a in argv if not a.startswith("--")]
    campaign = None
    if "--campaign" in argv:
        i = argv.index("--campaign")
        if i + 1 >= len(argv):
            raise SystemExit("--campaign needs a campaign name.")
        campaign = argv[i + 1]
        args = [a for a in args if a != campaign]
    if len(args) > 1:
        raise SystemExit("Usage: run.py --forge-inbox [MOD] [--campaign NAME] [--apply]")
    data = CONFIG / "plugins" / "forge"
    try:
        ws = Workspace.open(data / "workspace.json")
    except ForgeError as exc:
        print("REFUSED:", exc)
        return 1
    box = inbox.folder(data)
    box.mkdir(parents=True, exist_ok=True)
    mod = Path(args[0]) if args else None
    refused = inbox.process(ws, box, mod, campaign, apply="--apply" in argv)
    return 1 if refused else 0


def main(argv) -> int:
    for flag in ("--setup-codex", "--check-codex"):
        if flag in argv:
            from m2studio.mcp.codex_setup import main as codex_main
            return codex_main([a for a in argv if a != flag], studio=HERE,
                              check_only=flag == "--check-codex")
    if "--check" in argv:
        return check([a for a in argv if a != "--check"])
    if "--signed-check" in argv:
        return signed_check([a for a in argv if a != "--signed-check"])
    if "--signed-candidate" in argv:
        return signed_candidate([a for a in argv if a != "--signed-candidate"])
    if "--forge-inbox" in argv:
        return forge_inbox([a for a in argv if a != "--forge-inbox"])
    if "--mcp" in argv:
        sys.path.insert(0, str(HERE))
        from m2studio.mcp.server import main as mcp_main
        return mcp_main(CONFIG)
    ensure_qt()
    sys.path.insert(0, str(HERE))
    from m2studio.ui.app import main as app_main
    return app_main(argv, CONFIG)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
