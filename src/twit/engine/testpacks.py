"""Test packs and the feature scan, ported from Warrior_Queen's REX / M2EX testing hub
(https://github.com/unlimited-fun-ship-it/rex-m2ex-testing-hub at commit 6fc541a; CC BY-NC-SA 4.0
plus source availability, like TWIT).

A test pack is a small folder that tries one engine feature: ``pack.json`` (the hub's format,
docs/TEST_PACK_FORMAT.md) and either ``overlay/`` (files copied into an existing mod) or
``modfolder/`` (a whole small mod). The hub keeps its packs private and publishes the format, the
build matrix and the checker; TWIT makes, checks, lists and installs packs of that format, and says
which ones the build in a game folder can run (every ``requires_build_features`` entry is among the
features the build matrix lists for that build).

Rewritten for TWIT:
  * new_pack, validate, find_packs and the build match are new, from the format document;
  * install follows tools/install_pack.py (only files under overlay/, never outside the mod), but as
    a TWIT save plan, so the files it replaces go to the mod's .twex/history and `twit undo` puts
    them back, instead of .bak files beside them;
  * report fills the hub's test-report form (.github/ISSUE_TEMPLATE/test-report.yml) as text to
    paste, with nothing sent anywhere;
  * scan_features is tools/rex_feature_scan.cpp rewritten in Python with the same rules: text files
    (.txt .xml .lua .nut .sq), a "token" feature is a whole word in any case, a "file" feature is a
    file of that name, holding one of the "contains" words when there are any. Its catalogue is the
    hub's tools/features.tsv, carried unchanged in vendor/data.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Dict, List, Optional


CATALOG = Path(__file__).resolve().parent.parent / "vendor" / "data" / "features.tsv"
TEXT_EXT = {".txt", ".xml", ".lua", ".nut", ".sq"}
ENGINES = ("rex", "m2ex")
INSTALLS = ("overlay", "modfolder")
STATUSES = ("draft", "ready", "passed", "failed", "partial", "blocked")
ASSET_EXT = {".pack", ".pak", ".mesh", ".cas", ".texture", ".dds", ".wav", ".mp3", ".bik", ".exe", ".dll",
             ".world", ".rwm"}
_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{2,63}$")


class TestPackError(ValueError):
    pass


# -- the feature scan ---------------------------------------------------------------
def load_catalog(path=None) -> List[dict]:
    p = Path(path) if path else CATALOG
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        c = line.split("\t")
        if len(c) < 5:
            continue
        out.append({"id": c[0], "category": c[1], "kind": c[2],
                    "values": [x for x in c[3].split(",") if x],
                    "contains": [x for x in c[4].split(",") if x],
                    "description": c[5] if len(c) > 5 else ""})
    return out


def _token_re(tok: str):
    return re.compile(r"(?<![A-Za-z0-9_])" + re.escape(tok) + r"(?![A-Za-z0-9_])", re.I)


def scan_features(mod, catalog=None, hits_per: int = 3) -> dict:
    root = Path(mod)
    if not root.is_dir():
        raise TestPackError(f"{root} is not a folder")
    feats = load_catalog(catalog)
    files = [p for p in sorted(root.rglob("*")) if p.is_file() and p.suffix.lower() in TEXT_EXT
             and p.name != "features.tsv" and ".twex" not in p.relative_to(root).parts]
    texts: Dict[Path, List[str]] = {}
    for p in files:
        try:
            raw = p.read_bytes()
            if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
                t = raw.decode("utf-16", errors="replace")
            else:
                t = raw.decode("utf-8", errors="replace")
        except OSError:
            continue
        texts[p] = t.split("\n")
    for f in feats:
        hits: List[str] = []
        if f["kind"] == "token":
            pats = [_token_re(t) for t in f["values"]]
            for p, lines in texts.items():
                for i, line in enumerate(lines, 1):
                    if any(r.search(line) for r in pats):
                        hits.append(f"{p.relative_to(root).as_posix()}:{i}")
        elif f["kind"] == "file" and f["values"]:
            for p in files:
                if p.name != f["values"][0]:
                    continue
                if not f["contains"] or any(c.lower() in "\n".join(texts.get(p, [])).lower() for c in f["contains"]):
                    hits.append(p.relative_to(root).as_posix())
        f["used"] = bool(hits)
        f["hits"] = hits[:hits_per]
        f["hit_count"] = len(hits)
    used = [f for f in feats if f["used"]]
    return {"mod": str(root), "used": len(used), "total": len(feats),
            "features": [{k: f[k] for k in ("id", "category", "description", "used", "hit_count", "hits")}
                         for f in used + [f for f in feats if not f["used"]]],
            "note": "Textual use only, as the testing hub's scanner: it finds where a feature is named, not "
                    "whether it works. The catalogue is the hub's tools/features.tsv."}


# -- test packs ---------------------------------------------------------------------
def _read_pack(folder: Path) -> dict:
    p = folder / "pack.json"
    if not p.is_file():
        raise TestPackError(f"{folder} has no pack.json")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise TestPackError(f"{p}: {e}")


def validate(folder) -> dict:
    """What is wrong with a pack: the format's fields, the folder its install mode needs, and files a pack
    shouldn't carry (the format: a pack must not contain the commercial game's assets)."""
    folder = Path(folder)
    problems, warnings = [], []
    try:
        d = _read_pack(folder)
    except TestPackError as e:
        return {"pack": str(folder), "ok": False, "problems": [str(e)], "warnings": []}
    if d.get("schema") != 1:
        problems.append("schema must be 1")
    pid = str(d.get("id", ""))
    if not _ID.match(pid):
        problems.append("id must be 3 to 64 lower-case letters, digits, - or _")
    elif pid != folder.name:
        warnings.append(f"the folder is {folder.name!r} but the id is {pid!r}; the hub keeps packs at "
                        "mods/<engine>/<pack-id>/")
    if d.get("engine") not in ENGINES:
        problems.append("engine must be rex or m2ex")
    if d.get("install") not in INSTALLS:
        problems.append("install must be overlay or modfolder")
    if d.get("status") and d["status"] not in STATUSES:
        warnings.append(f"status {d['status']!r} isn't one of {', '.join(STATUSES)}")
    req = d.get("requires_build_features", [])
    if not isinstance(req, list) or not all(isinstance(x, str) and x for x in req):
        problems.append("requires_build_features must be a list of feature names")
    tests = d.get("tests")
    if not isinstance(tests, list) or not tests:
        problems.append("tests must list at least one test")
    else:
        for i, t in enumerate(tests, 1):
            if not isinstance(t, dict) or not t.get("name") or not t.get("expected"):
                problems.append(f"test {i} needs a name and what is expected")
    sub = folder / (d.get("install") or "overlay")
    if d.get("install") in INSTALLS:
        if not sub.is_dir():
            problems.append(f"install {d['install']} needs the folder {sub.name}/")
        elif not any(p.is_file() for p in sub.rglob("*")):
            problems.append(f"{sub.name}/ is empty")
        elif d["install"] == "overlay" and not (sub / "data").is_dir() and not (sub / "script").is_dir():
            warnings.append("an overlay usually holds data/... (or script/...) to copy into the mod")
        elif d["install"] == "modfolder" and not (sub / "data").is_dir():
            warnings.append("a mod folder usually has a data folder")
        if sub.is_dir():
            assets = [p.relative_to(folder).as_posix() for p in sub.rglob("*")
                      if p.is_file() and p.suffix.lower() in ASSET_EXT]
            if assets:
                warnings.append("these look like game assets, which a pack must not carry unless they are your "
                                "own: " + ", ".join(assets[:10]))
    return {"pack": str(folder), "id": pid, "engine": d.get("engine"), "install": d.get("install"),
            "ok": not problems, "problems": problems, "warnings": warnings}


def find_packs(folder) -> List[Path]:
    root = Path(folder)
    if (root / "pack.json").is_file():
        return [root]
    return sorted(p.parent for p in root.rglob("pack.json") if ".twex" not in p.parts)


def list_packs(folder, game_dir=None, matrix: Optional[str] = None) -> dict:
    """Packs under a folder, and with game_dir, which the installed build can run."""
    from . import detect
    builds = {}
    if game_dir:
        st = detect.status(game_dir, matrix)
        for inst in st["installs"]:
            builds[inst["game"]] = inst
    rows = []
    for p in find_packs(folder):
        v = validate(p)
        try:
            d = _read_pack(p)
        except TestPackError:
            d = {}
        row = {"pack": p.name, "path": str(p), "id": d.get("id"), "engine": d.get("engine"),
               "status": d.get("status"), "install": d.get("install"), "tests": len(d.get("tests") or []),
               "requires": d.get("requires_build_features", []), "ok": v["ok"], "problems": v["problems"]}
        if game_dir:
            inst = builds.get(d.get("engine"))
            if inst is None:
                row["applies"], row["why"] = False, f"no {str(d.get('engine')).upper()} in the game folder"
            elif not inst.get("matrix"):
                row["applies"] = None
                row["why"] = (f"build {inst.get('commit') or '(unknown)'} isn't in the build matrix, so its "
                              "features are unknown")
            else:
                have = set(inst["matrix"]["features"])
                missing = [f for f in row["requires"] if f not in have]
                row["applies"] = not missing
                row["why"] = ("the build has every feature it needs" if not missing else
                              "the build lacks " + ", ".join(missing))
        rows.append(row)
    return {"folder": str(folder), "packs": rows, "builds": {g: {"commit": i.get("commit"),
                                                                 "matrix": (i.get("matrix") or {}).get("label")}
                                                             for g, i in builds.items()}}


def new_pack_files(pack_id: str, engine: str, install: str = "overlay", features: Optional[List[str]] = None,
                   tests: Optional[List[dict]] = None, target_hint: str = "") -> Dict[str, bytes]:
    if not _ID.match(pack_id):
        raise TestPackError("the id must be 3 to 64 lower-case letters, digits, - or _")
    if engine not in ENGINES or install not in INSTALLS:
        raise TestPackError("engine is rex or m2ex; install is overlay or modfolder")
    tests = tests or [{"name": "it loads", "expected": "The campaign map opens with the pack installed and "
                                                     "system.log.txt shows no script error"}]
    d = {"schema": 1, "id": pack_id, "engine": engine, "status": "draft", "install": install,
         "requires_build_features": list(features or []), "tests": tests}
    if target_hint:
        d["target_hint"] = target_hint
    files = {f"{pack_id}/pack.json": (json.dumps(d, indent=2) + "\n").encode("utf-8")}
    lines = [f"# {pack_id}", "", f"A {engine.upper()} test pack ({install}). Made with TWIT.", "",
             "## How to run it", ""]
    if install == "overlay":
        lines += ["1. `twit testpack install " + pack_id + " MOD_FOLDER --save` copies `overlay/` into the mod "
                  "(with a backup; `twit undo` takes it out).", "2. Start the mod and follow the tests below.",
                  "3. Fill in the report: `twit testpack report " + pack_id + " --game-dir GAME`."]
        files[f"{pack_id}/overlay/data/README_{pack_id}.txt"] = (
            "Put the files this pack adds or replaces under overlay/data/ (and overlay/script/ for scripts), "
            "as they sit in a mod. This note is copied into the mod too; delete it when the pack has real "
            "files.\n").encode("utf-8")
    else:
        lines += ["1. Copy `modfolder/` into the game's mods folder (`twit testpack install " + pack_id +
                  " MODS_FOLDER/" + pack_id + " --save`).", "2. Start it and follow the tests below."]
        files[f"{pack_id}/modfolder/data/README_{pack_id}.txt"] = (
            "A whole small mod goes here, with no files from the commercial game.\n").encode("utf-8")
    lines += ["", "## Tests", ""] + [f"- **{t['name']}**: {t['expected']}" for t in tests] + [""]
    files[f"{pack_id}/README.md"] = "\n".join(lines).encode("utf-8")
    return files


def install_files(pack, dest) -> Dict[str, bytes]:
    """The files installing a pack writes, by path from dest (the mod folder for an overlay, the new mod
    folder for a modfolder pack). Like install_pack.py: only what is under the pack's install folder."""
    pack = Path(pack)
    v = validate(pack)
    if not v["ok"]:
        raise TestPackError(f"{pack.name} isn't a usable pack: " + "; ".join(v["problems"]))
    sub = pack / v["install"]
    files = {}
    for p in sorted(sub.rglob("*")):
        if p.is_file():
            rel = p.relative_to(sub).as_posix()
            if rel.split("/")[0] == ".twex":
                continue
            files[rel] = p.read_bytes()
    if v["install"] == "overlay" and not (Path(dest) / "data").is_dir():
        raise TestPackError(f"{dest} has no data folder: an overlay pack goes into an existing mod")
    return files


def report(pack, game_dir=None, result: str = "", results: Optional[Dict[str, str]] = None,
           notes: str = "", matrix: Optional[str] = None) -> dict:
    """The testing hub's test-report form, filled in as far as TWIT can, as text to paste into a report.
    Nothing is sent anywhere."""
    pack = Path(pack)
    d = _read_pack(pack)
    build = ""
    if game_dir:
        from . import detect
        for inst in detect.status(game_dir, matrix)["installs"]:
            if inst["game"] == d.get("engine"):
                build = inst.get("commit") or ""
    results = results or {}
    rows = [f"- {t['name']}: {results.get(t['name'], 'PASS / FAIL')}  (expected: {t['expected']})"
            for t in d.get("tests", [])]
    text = "\n".join([
        f"[test] {d.get('id')} — {result or 'PASS/FAIL'} — {build or '<build>'}", "",
        f"Test pack ID: {d.get('id')}", f"Engine build hash: {build or '(paste the Build: line of system.log.txt)'}",
        f"Engine: {str(d.get('engine', '')).upper()}", f"Overall result: {result or 'PASS / FAIL / PARTIAL / BLOCKED'}",
        "", "What you did:", "(game or mod, turn, other mods active)", "", "Per test:", *rows, "",
        "Relevant log markers:", "(only the lines that matter, not the whole log)", "", "Notes:", notes or "", "",
        "Attach system.log.txt with personal paths and account names removed, and screenshots where it helps."])
    return {"pack": d.get("id"), "build": build, "text": text,
            "note": "The testing hub's form, filled in for you to paste; TWIT sends nothing. Read the hub's "
                    "docs/PRIVACY.md before you attach a log."}
