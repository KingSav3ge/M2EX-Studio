"""Handoff text in the shape Claude and Codex both use: the repository
record (A) and the short paste-ready summary for Ian to carry (B).

"For Codex to record in Forge" is filled from the work items and
validation results made in the Studio that the hosted Forge doesn't have
yet. Nothing is sent anywhere: the text is for Ian to copy.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import List

from .workspace import Workspace

STATUSES = ("claimed", "released-complete", "released-partial", "blocked")


@dataclass
class Handoff:
    agent: str = "Claude"
    to: str = "Codex"
    area: str = ""
    status: str = "released-partial"
    baseline: str = ""
    branch: str = ""
    head: str = ""
    changed: List[str] = field(default_factory=list)
    checks: List[str] = field(default_factory=list)
    not_verified: str = ""
    open_issues: str = ""
    next_step: str = ""


def forge_records(ws: Workspace) -> List[str]:
    p = ws.pending()
    out = []
    for it in sorted(p["items"], key=lambda i: i.id):
        title = f" - {it.title}" if it.title else ""
        out.append(f"work item {it.id} (rev {it.revision}): {it.area}, {it.status}, {it.priority}{title}")
    for v in p["validations"]:
        item = f" for {v.item}" if v.item else ""
        out.append(f"validation {v.id}{item}: {v.check} {v.outcome} on {v.baseline}; evidence: {v.evidence}")
    return out


def record(h: Handoff, ws: Workspace) -> str:
    stamp = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
    lines = "\n".join(f"  {c}" for c in h.changed) or "  (none)"
    checks = "\n".join(f"  {c}" for c in h.checks) or "  (none run)"
    forge = forge_records(ws)
    forge_txt = "\n".join(f"  {r}" for r in forge) if forge else "none"
    snap = ws.snapshot.get("exported_at_utc")
    snap_line = (f"\nForge snapshot used: exported {snap}, repository baseline "
                 f"{ws.snapshot.get('handoff_repository_baseline_sha') or '?'}" if snap else "")
    return (f"## {stamp} — {h.agent} — {h.area}\n"
            f"Status: {h.status}\n"
            f"Baseline: {h.baseline or '?'}   Branch: {h.branch or '?'}   Head: {h.head or '?'}\n"
            f"Changed:\n{lines}\n"
            f"Checks run:\n{checks}\n"
            f"Not verified: {h.not_verified or '(say what was not run or observed)'}\n"
            f"Open issues: {h.open_issues or 'none'}\n"
            f"Next step for the next agent: {h.next_step or '(exact next step)'}\n"
            f"For Codex to record in Forge: {forge_txt}"
            f"{snap_line}\n")


def summary(h: Handoff, ws: Workspace) -> str:
    forge = forge_records(ws)
    parts = [f"Handoff from {h.agent} to {h.to}",
             f"Area: {h.area}. Status: {h.status}.",
             f"Branch {h.branch or '?'} at {h.head or '?'} (baseline {h.baseline or '?'}); verify it rather "
             f"than trust this note."]
    if h.changed:
        parts.append("Changed: " + "; ".join(h.changed) + ".")
    if h.checks:
        parts.append("Checks: " + "; ".join(h.checks) + ".")
    if h.not_verified:
        parts.append("Not verified: " + h.not_verified)
    if h.next_step:
        parts.append("Next: " + h.next_step)
    if forge:
        parts.append(f"For the hosted Forge: {len(forge)} record(s) listed in the repository entry.")
    return "\n".join(parts) + "\n"
