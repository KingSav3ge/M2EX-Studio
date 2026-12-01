"""The Forge inbox: how work Codex does through the Forge comes into the
Studio.

Codex writes JSON files into the inbox folder
(``config/plugins/forge/inbox`` beside the Studio's settings). Each file is
one of:

- a **package**, ``m2ex-forge.inbox/1``::

      {"format": "m2ex-forge.inbox/1", "from": "Codex",
       "created_utc": "2026-11-29T21:00:00Z", "note": "what this is",
       "items": [{"id", "area", "status", "priority", "revision",
                  "title"?, "notes"?, "baseline"?}],
       "validations": [{"check", "outcome", "evidence", "baseline",
                        "item"?, "notes"?}],
       "changesets": [<dlva-editor-changeset/1 or dlva-map-pixel-changeset/1>],
       "handoff": "the handoff text, optional"}

- a bare Forge changeset (``dlva-editor-changeset/1`` or
  ``dlva-map-pixel-changeset/1``), as the hosted editors export it;
- a hosted Forge snapshot (``schema_version`` 1);
- one of the hosted Forge's own record files (see ``forgefiles``): the
  handoff Markdown from Sources & handoff > Export handoff (``.md``), the
  ``dlva_list_work_items`` result or the ``dlva_release_readiness`` result.
  Ian can download the first from the site and drop it in himself.

Records (work items, validation results, handoffs, snapshots) are taken in
straight away. A record changed in the Studio that the hosted Forge hasn't
recorded yet is kept, not overwritten, and the clash is reported.
Changesets are checked as the Forge checks them and against the mod's files
on disk, then applied through the Studio: a map changeset as an undo step
saved with the Studio's save, a native-file one through the reviewed save.
Both are backed up and can be undone from History.

A processed file moves to ``inbox/done`` with a receipt beside it; a refused
one to ``inbox/refused`` with the reason. Nothing in the inbox is deleted.
"""
from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from ...edit import save
from ...edit.mapdoc import MapDoc, StudioError
from . import forgefiles, mapchange, native, snapshot
from .workspace import CHECKS, OUTCOMES, ForgeError, Validation, WorkItem, Workspace, now

FORMAT = "m2ex-forge.inbox/1"
RECEIPT = "m2ex-forge.receipt/1"
MAX_FILE = 64 * 1024 * 1024
FAILURES = (ForgeError, StudioError, OSError, ValueError)


@dataclass
class Incoming:
    """One file in the inbox, read and sorted."""
    path: Path
    kind: str                      # package | changeset | snapshot | forge-handoff | forge-items | forge-gates | unknown
    sender: str = ""
    created: str = ""
    note: str = ""
    handoff: str = ""
    items: List[dict] = field(default_factory=list)
    validations: List[dict] = field(default_factory=list)
    changesets: List[dict] = field(default_factory=list)
    snapshot: Optional[dict] = None
    problem: str = ""

    def describe(self) -> str:
        if self.problem:
            return f"{self.path.name}: {self.problem}"
        bits = []
        if self.items:
            bits.append(f"{len(self.items)} work item(s)")
        if self.validations:
            bits.append(f"{len(self.validations)} validation result(s)")
        if self.changesets:
            kinds = [c.get("schema", "?").split("-")[1] if isinstance(c, dict) else "?" for c in self.changesets]
            bits.append(f"{len(self.changesets)} changeset(s) ({', '.join(kinds)})")
        if self.handoff:
            bits.append("a handoff")
        if self.snapshot is not None:
            bits.append(f"hosted Forge snapshot exported {self.snapshot.get('exported_at_utc')}")
        who = f" from {self.sender}" if self.sender else ""
        return f"{self.path.name}{who}: " + (", ".join(bits) or "nothing in it")


def folder(data_dir: Path) -> Path:
    return data_dir / "inbox"


def pending(inbox: Path) -> List[Path]:
    if not inbox.is_dir():
        return []
    return sorted((p for p in inbox.iterdir() if p.is_file() and p.suffix.lower() in (".json", ".md")
                   and not p.name.lower().endswith((".tmp.json", ".tmp.md", ".receipt.json"))),
                  key=lambda p: (p.stat().st_mtime, p.name))


def read(path: Path) -> Incoming:
    try:
        if path.stat().st_size > MAX_FILE:
            raise ForgeError("over 64 MiB")
        data = path.read_bytes()
        if data.lstrip().startswith(b"version https://git-lfs.github.com/spec/v1"):
            raise ForgeError("a Git LFS pointer, not the file")
        if path.suffix.lower() == ".md":
            return _read_handoff(path, data.decode("utf-8-sig"))
        raw = json.loads(data.decode("utf-8-sig"))
    except (OSError, ValueError, UnicodeDecodeError, ForgeError) as exc:
        return Incoming(path, "unknown", problem=f"can't be read: {exc}")
    if not isinstance(raw, dict):
        return Incoming(path, "unknown", problem="not a JSON object")
    if raw.get("format") == FORMAT:
        inc = Incoming(path, "package", str(raw.get("from") or ""), str(raw.get("created_utc") or ""),
                       str(raw.get("note") or ""), str(raw.get("handoff") or ""))
        for key in ("items", "validations", "changesets"):
            val = raw.get(key, [])
            if not isinstance(val, list):
                inc.problem = f"{key} is not a list"
                return inc
            setattr(inc, key, val)
        return inc
    if raw.get("schema") in (native.SCHEMA, mapchange.SCHEMA):
        return Incoming(path, "changeset", changesets=[raw])
    if raw.get("schema_version") == 1 and "work_board" in raw:
        try:
            return Incoming(path, "snapshot", snapshot=snapshot.read(path.read_bytes()))
        except ForgeError as exc:
            return Incoming(path, "unknown", problem=str(exc))
    if forgefiles.is_item_list(raw):
        return Incoming(path, "forge-items", "the Forge", note="work items listed by the hosted Forge",
                        items=forgefiles.items_from_list(raw))
    if forgefiles.is_readiness(raw):
        ready = "ready" if raw.get("ready") else "not ready"
        return Incoming(path, "forge-gates", "the Forge",
                        note=f"validation gates from the hosted Forge ({ready} for release)",
                        validations=forgefiles.validations_from_gates(raw))
    return Incoming(path, "unknown", problem=f"not a Forge package ({FORMAT}), changeset, snapshot or Forge export")


def _read_handoff(path: Path, text: str) -> Incoming:
    if not forgefiles.is_handoff(text):
        return Incoming(path, "unknown", problem="a Markdown file, but not the Forge's development handoff")
    got = forgefiles.parse_handoff(text)
    src = got["source"]
    where = f"{src.get('repo')}@{src.get('commit', '')[:12]}" if src else "an unnamed source"
    head = (f"Forge development handoff ({path.name}); imported source {where}.\n\nSource limits:\n"
            f"{got['limits']}\n\nThe whole file is kept in inbox/done.")
    return Incoming(path, "forge-handoff", "the Forge", note=f"Forge handoff export, source {where}",
                    handoff=head, items=got["items"], validations=got["validations"])


# -- records -------------------------------------------------------------------
def take_records(ws: Workspace, inc: Incoming) -> dict:
    """Fold the package's work items, results and handoff (or a snapshot)
    into the workspace. Returns what happened."""
    out = {"items": 0, "kept": [], "validations": 0, "refused": [], "snapshot": None}
    if inc.snapshot is not None:
        out["snapshot"] = snapshot.merge(ws, inc.snapshot, inc.path.name)
    out["merged"] = []
    by_title = {i.title: i.id for i in ws.items.values() if i.title}
    for row in inc.items:
        try:
            if not isinstance(row, dict):
                raise ForgeError("not an object")
            title = str(row.get("title") or "")
            real = str(row.get("id") or "")
            # the Forge's handoff Markdown has titles but no ids: find the item by
            # its title, else give it a steady id made from the title
            rid = real or by_title.get(title) or (forgefiles.slug(title) if title else "")
            it = WorkItem(id=rid, area=str(row.get("area", "")), status=str(row.get("status", "")),
                          priority=str(row.get("priority", "")), title=title, notes=str(row.get("notes") or ""),
                          baseline=str(row.get("baseline") or ""))
            rev = row.get("revision", 0)
            if not isinstance(rev, int) or isinstance(rev, bool) or rev < 0:
                raise ForgeError("revision must be a whole number from 0")
            ws.check_item(it)
            moved: list = []
            twin = by_title.get(title) if real else None
            if twin and twin != rid and twin.startswith("forge-") and ws.items[twin].source == "forge":
                # an item first known only by its title now has its real id
                moved = ws.items.pop(twin).selections
                out["merged"].append(f"{twin} -> {rid}")
            old = ws.items.get(rid)
            if old is not None and old.source == "studio":
                out["kept"].append(rid)            # changed here; the hosted Forge doesn't have it yet
                continue
            if old is not None and not real and old.source in ("forge", "snapshot") and old.revision > rev:
                rev = old.revision                 # the Markdown carries no revision; keep the known one
            it.selections = (old.selections if old else []) + moved
            it.revision, it.source = rev, "forge"
            it.updated = str(row.get("updated") or "") or inc.created or now()
            ws.items[rid] = it
            if title:
                by_title[title] = rid
            out["items"] += 1
        except ForgeError as exc:
            who = (row.get("id") or row.get("title") or "?") if isinstance(row, dict) else "?"
            out["refused"].append(f"work item {who}: {exc}")
    def key(v):
        return (v.check, v.outcome, v.baseline, " ".join(v.evidence.split()), v.item)
    have = {key(v) for v in ws.validations}
    for row in inc.validations:
        try:
            if not isinstance(row, dict):
                raise ForgeError("not an object")
            v = Validation(id="", check=str(row.get("check", "")), outcome=str(row.get("outcome", "")),
                           evidence=str(row.get("evidence", "")), baseline=str(row.get("baseline", "")),
                           item=str(row.get("item", "")), notes=str(row.get("notes", "")))
            if v.check not in CHECKS or v.outcome not in OUTCOMES:
                raise ForgeError(f"check must be one of {', '.join(CHECKS)}; outcome one of {', '.join(OUTCOMES)}")
            k = key(v)
            if k in have:
                continue
            ws.record(v)
            v.source = "forge"
            have.add(k)
            out["validations"] += 1
        except ForgeError as exc:
            out["refused"].append(f"validation {row.get('check', '?') if isinstance(row, dict) else '?'}: {exc}")
    if inc.kind in ("package", "forge-handoff"):
        ws.received.append({"file": inc.path.name, "from": inc.sender, "created_utc": inc.created,
                            "received_utc": now(), "note": inc.note, "handoff": inc.handoff})
    ws.write()
    return out


# -- changesets ----------------------------------------------------------------
@dataclass
class Checked:
    kind: str                       # map | native
    change: dict
    plan: object                    # mapchange.PixelPlan or native.NativeChange
    summary: str


def check_changeset(change: dict, mod_root: Path, campaign: Optional[str] = None, doc=None) -> Checked:
    """Is the changeset good, and right for this mod as it is on disk?"""
    schema = change.get("schema") if isinstance(change, dict) else None
    if schema == native.SCHEMA:
        nc = native.validate(change)
        target = Path(mod_root) / nc.path
        native.check_target(nc, target.read_bytes() if target.is_file() else None)
        fields = "; ".join(f"{label} {a} -> {b}" for label, a, b in nc.fields) or "no field changes"
        return Checked("native", change, nc, f"{nc.path}: {fields}")
    if schema == mapchange.SCHEMA:
        if doc is None:
            doc = map_doc(mod_root, change, campaign)
        plan = mapchange.check_import(doc, change)
        return Checked("map", change, plan, f"{change['map']['path']}: {len(plan.idx)} region pixel(s)")
    raise ForgeError("not a Forge changeset")


def map_doc(mod_root: Path, change: dict, campaign: Optional[str] = None) -> MapDoc:
    """The map the changeset names: the base map, or that campaign's own."""
    folder_rel = change.get("folder", "") if isinstance(change, dict) else ""
    if not campaign and folder_rel.startswith("data/world/maps/campaign/"):
        campaign = folder_rel.rsplit("/", 1)[1]
    return MapDoc(mod_root, campaign)


def apply_headless(checked: Checked, mod_root: Path, label: str, campaign: Optional[str] = None) -> dict:
    """Write a checked changeset to the mod through the Studio's save, with
    no window open. Returns the save's history entry."""
    if checked.kind == "native":
        nc = checked.plan
        p = save.SavePlan(Path(mod_root).resolve(), label)
        p.changes.append(save.FileChange(nc.path, "write", nc.after, "Forge native changeset from the inbox"))
        return save.apply(p)
    doc = map_doc(mod_root, checked.change, campaign)
    plan = mapchange.check_import(doc, checked.change)        # again, on the doc that is saved
    mapchange.apply_import(doc, plan)
    entry = save.save(doc, label)
    if entry is None:
        raise ForgeError("The changeset changed nothing.")
    return entry


# -- moving files ----------------------------------------------------------------
def file_away(inc: Incoming, ok: bool, receipt: dict) -> Path:
    """Move the file to done/ or refused/ with a receipt beside it."""
    dest_dir = inc.path.parent / ("done" if ok else "refused")
    dest_dir.mkdir(exist_ok=True)
    stem, n = inc.path.stem, 1
    dest = dest_dir / inc.path.name
    while dest.exists():
        n += 1
        dest = dest_dir / f"{stem}-{n}.json"
    shutil.move(str(inc.path), dest)
    rec = {"format": RECEIPT, "file": inc.path.name, "moved_to": dest.name, "time_utc": now(),
           "outcome": "done" if ok else "refused", **receipt}
    tmp = dest.with_name(dest.stem + ".receipt.tmp")
    tmp.write_text(json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, dest.with_name(dest.stem + ".receipt.json"))
    return dest


def process(ws: Workspace, inbox: Path, mod_root: Optional[Path] = None, campaign: Optional[str] = None,
            apply: bool = False, log=print) -> int:
    """Everything in the inbox, without a window (``run.py --forge-inbox``).
    Records are always taken in. Changesets are checked against ``mod_root``;
    with ``apply`` they are saved to it, else they stay in the inbox (a dry
    run). Returns how many files were refused."""
    refused = 0
    files = pending(inbox)
    if not files:
        log(f"The Forge inbox is empty ({inbox}).")
    for path in files:
        inc = read(path)
        log(inc.describe())
        if inc.problem or inc.kind == "unknown":
            file_away(inc, False, {"reason": inc.problem})
            refused += 1
            continue
        if inc.changesets and mod_root is None:
            log("  changesets need the mod folder: run.py --forge-inbox MOD")
            continue
        checked, problems = [], []
        for i, change in enumerate(inc.changesets, 1):
            try:
                c = check_changeset(change, mod_root, campaign)
                checked.append(c)
                log(f"  changeset {i} ok: {c.summary}")
            except FAILURES as exc:
                problems.append(f"changeset {i}: {exc}")
                log(f"  changeset {i} REFUSED: {exc}")
        if problems:
            got = take_records(ws, inc)
            file_away(inc, False, {"reason": "; ".join(problems), "records": _counts(got)})
            refused += 1
            continue
        if checked and not apply:
            log("  dry run: the changesets were checked, nothing was written. Add --apply to save them.")
            continue
        got = take_records(ws, inc)
        _log_records(got, log)
        entries = []
        try:
            for i, c in enumerate(checked, 1):
                who = inc.sender or "the Forge"
                e = apply_headless(c, mod_root, f"Forge inbox: {c.summary.split(':')[0]} ({who})", campaign)
                entries.append(e["id"])
                log(f"  changeset {i} saved as history entry {e['id']}")
        except FAILURES as exc:
            log(f"  REFUSED while saving: {exc}")
            file_away(inc, False, {"reason": str(exc), "saved": entries, "records": _counts(got)})
            refused += 1
            continue
        file_away(inc, True, {"saved": entries, "records": _counts(got)})
    return refused


def _counts(got: dict) -> dict:
    return {"items": got["items"], "validations": got["validations"], "kept": got["kept"],
            "merged": got.get("merged", []), "refused": got["refused"], "snapshot": got["snapshot"]}


def _log_records(got: dict, log) -> None:
    if got["items"] or got["validations"]:
        log(f"  took {got['items']} work item(s) and {got['validations']} result(s)")
    if got["kept"]:
        log(f"  kept {len(got['kept'])} item(s) changed in the Studio: {', '.join(got['kept'])}")
    for r in got["refused"]:
        log(f"  refused {r}")
    if got["snapshot"]:
        s = got["snapshot"]
        log(f"  snapshot: {s['added']} new, {s['updated']} updated, {s['factions']} factions")
