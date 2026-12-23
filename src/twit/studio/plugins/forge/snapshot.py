"""Bring a hosted Forge snapshot (``handoffs/forge/snapshot.json``,
``schema_version`` 1, exported by Codex) into the Studio's Forge workspace.

The snapshot is advisory and dated: board rows carry id, area, status,
priority and revision only (titles and notes are withheld), and the
faction registry is the search index without research detail. Importing
never discards a change made here that the hosted Forge hasn't recorded
yet; those rows are kept and listed.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Union

from .workspace import ForgeError, WorkItem, Workspace

MAX_BYTES = 16 * 1024 * 1024
BOARD_KEYS = {"id", "area", "status", "priority", "revision"}
REGISTRY_KEYS = {"id", "name", "region", "classification", "start_year", "end_year", "review_status"}


def read(source: Union[str, Path, bytes]) -> dict:
    data = source if isinstance(source, bytes) else Path(source).read_bytes()
    if len(data) > MAX_BYTES:
        raise ForgeError("That snapshot is bigger than 16 MiB; it isn't a Forge snapshot.")
    if data.lstrip().startswith(b"version https://git-lfs.github.com/spec/v1"):
        raise ForgeError("That is a Git LFS pointer, not the snapshot. Fetch the real file.")
    try:
        snap = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ForgeError(f"The snapshot isn't JSON: {exc}") from exc
    if not isinstance(snap, dict) or snap.get("schema_version") != 1:
        raise ForgeError("This isn't a Forge snapshot with schema_version 1.")
    for part in ("work_board", "faction_registry"):
        if not isinstance(snap.get(part), dict) or not isinstance(snap[part].get("items"), list):
            raise ForgeError(f"The snapshot has no {part} items.")
    if not isinstance(snap.get("exported_at_utc"), str):
        raise ForgeError("The snapshot doesn't say when it was exported.")
    return snap


def merge(ws: Workspace, snap: dict, file_name: str = "") -> dict:
    """Fold ``snap`` into ``ws``. Returns counts and the ids kept because
    they were changed here."""
    added = updated = 0
    kept = []
    for row in snap["work_board"]["items"]:
        if not isinstance(row, dict) or not BOARD_KEYS <= set(row) or not isinstance(row.get("id"), str):
            continue
        old = ws.items.get(row["id"])
        if old is not None and old.source == "studio":
            kept.append(old.id)
            continue
        it = WorkItem(id=row["id"], area=str(row["area"]), status=str(row["status"]),
                      priority=str(row["priority"]), revision=int(row["revision"]),
                      source="snapshot", updated=snap["exported_at_utc"])
        if old is not None:
            it.title, it.notes, it.baseline, it.selections = old.title, old.notes, old.baseline, old.selections
            updated += 1
        else:
            added += 1
        ws.items[it.id] = it
    registry = [{k: r.get(k) for k in REGISTRY_KEYS} for r in snap["faction_registry"]["items"]
                if isinstance(r, dict) and isinstance(r.get("id"), str)]
    ws.registry = registry
    ws.snapshot = {"exported_at_utc": snap["exported_at_utc"],
                   "repository": snap.get("repository", ""),
                   "handoff_repository_baseline_sha": snap.get("handoff_repository_baseline_sha", ""),
                   "forge_import_baseline_sha": snap.get("forge_import_baseline_sha", ""),
                   "registry_version": snap["faction_registry"].get("registry_version", ""),
                   "file": file_name}
    if snap.get("repository"):
        ws.repository = snap["repository"]
    ws.write()
    return {"added": added, "updated": updated, "kept": kept, "factions": len(registry)}
