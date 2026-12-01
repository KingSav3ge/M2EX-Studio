"""The Forge's own records, kept by the Studio: work items, validation
results, the faction registry index and where they came from.

One JSON file, ``m2ex-forge.workspace/1``, in the plugin's folder beside the
Studio settings (never inside a mod). Saving an item passes the revision
that was read; a stale revision is refused, as on the hosted Forge, so two
windows can't silently overwrite each other.

Records imported from a hosted Forge snapshot keep ``source: "snapshot"``;
records Codex sends through the Forge inbox are ``source: "forge"``;
anything made or changed here is ``source: "studio"`` until Codex records it
in the hosted Forge and a later snapshot brings it back.
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

FORMAT = "m2ex-forge.workspace/1"
STATUSES = ("Backlog", "In progress", "Blocked", "Done")
PRIORITIES = ("Low", "Normal", "High", "Critical")
AREAS = ("Map / geography", "Factions / history", "AI personalities", "Systems / integration",
         "Runtime / QA", "Release", "Studio / tools")
#: kept apart on purpose: passing one says nothing about the others
CHECKS = ("offline validation", "editor", "map compile", "faction selection", "campaign start",
          "battle", "movement / end turn", "save / reload", "archive integrity")
#: "reported" is the hosted Forge's word for an observation the repository
#: reports but nobody re-ran: it is not a pass
OUTCOMES = ("passed", "failed", "blocked", "reported", "not run")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,119}$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")


class ForgeError(Exception):
    pass


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


@dataclass
class WorkItem:
    id: str
    area: str
    status: str = "Backlog"
    priority: str = "Normal"
    title: str = ""
    notes: str = ""
    baseline: str = ""                 # the source commit the item was checked against
    revision: int = 1
    source: str = "studio"             # studio | snapshot | forge (sent by Codex)
    updated: str = ""
    #: m2ex-studio.selection/1 contexts attached from the Studio
    selections: List[dict] = field(default_factory=list)


@dataclass
class Validation:
    id: str
    check: str
    outcome: str
    evidence: str
    baseline: str
    item: str = ""
    notes: str = ""
    recorded: str = ""
    source: str = "studio"


@dataclass
class Workspace:
    project: str = "DLVA"
    repository: str = "KingSav3ge/Deus-Lo-Vult"
    items: Dict[str, WorkItem] = field(default_factory=dict)
    validations: List[Validation] = field(default_factory=list)
    registry: List[dict] = field(default_factory=list)
    #: where the board and registry last came from: exported_at_utc, baselines, file name
    snapshot: dict = field(default_factory=dict)
    #: what came in through the Forge inbox: file, from, time, note, handoff, outcome
    received: List[dict] = field(default_factory=list)
    path: Optional[Path] = None

    # -- files ------------------------------------------------------------------
    @classmethod
    def open(cls, path: Optional[Path]) -> "Workspace":
        ws = cls(path=path)
        if path is None or not path.is_file():
            return ws
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ForgeError(f"The Forge workspace can't be read: {exc}") from exc
        if not isinstance(raw, dict) or raw.get("format") != FORMAT:
            raise ForgeError(f"{path.name} is not a {FORMAT} file.")
        ws.project = str(raw.get("project", ws.project))
        ws.repository = str(raw.get("repository", ws.repository))
        names = set(WorkItem.__dataclass_fields__)
        for d in raw.get("items", []):
            it = WorkItem(**{k: v for k, v in d.items() if k in names})
            ws.items[it.id] = it
        vnames = set(Validation.__dataclass_fields__)
        ws.validations = [Validation(**{k: v for k, v in d.items() if k in vnames})
                          for d in raw.get("validations", [])]
        ws.registry = list(raw.get("registry", []))
        ws.snapshot = dict(raw.get("snapshot", {}))
        ws.received = list(raw.get("received", []))
        return ws

    def to_json(self) -> dict:
        return {"format": FORMAT, "project": self.project, "repository": self.repository,
                "snapshot": self.snapshot,
                "items": [asdict(i) for i in sorted(self.items.values(), key=lambda i: i.id)],
                "validations": [asdict(v) for v in self.validations],
                "registry": self.registry, "received": self.received}

    def write(self) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(self.to_json(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        os.replace(tmp, self.path)

    # -- the board -------------------------------------------------------------
    def save_item(self, item: WorkItem, expected_revision: Optional[int]) -> WorkItem:
        """Add a new item (``expected_revision`` None) or change one whose
        stored revision is ``expected_revision``. Returns the stored item."""
        self.check_item(item)
        old = self.items.get(item.id)
        if expected_revision is None:
            if old is not None:
                raise ForgeError(f"There's already an item {item.id}.")
            item.revision = 1
        else:
            if old is None:
                raise ForgeError(f"{item.id} is no longer on the board.")
            if old.revision != expected_revision:
                raise ForgeError(f"{item.id} changed since it was read (revision {old.revision}, "
                                 f"not {expected_revision}). Read it again.")
            item.revision = old.revision + 1
        item.source = "studio"
        item.updated = now()
        self.items[item.id] = item
        self.write()
        return item

    @staticmethod
    def check_item(item: WorkItem) -> None:
        """Refuse an item the board can't hold."""
        if not ID_RE.match(item.id):
            raise ForgeError("An item id is 1-120 letters, digits, '.', '_' or '-'.")
        if item.status not in STATUSES:
            raise ForgeError(f"Status must be one of: {', '.join(STATUSES)}.")
        if item.priority not in PRIORITIES:
            raise ForgeError(f"Priority must be one of: {', '.join(PRIORITIES)}.")
        if not item.area.strip():
            raise ForgeError("Choose an area.")
        if item.baseline and not SHA_RE.match(item.baseline):
            raise ForgeError("A baseline is a full 40-character commit.")

    def query(self, text: str = "", area: str = "", status: str = "") -> List[WorkItem]:
        t = text.casefold().strip()
        out = []
        for it in self.items.values():
            if area and it.area != area:
                continue
            if status == "open" and it.status == "Done":
                continue
            if status and status != "open" and it.status != status:
                continue
            if t and t not in it.id.casefold() and t not in it.title.casefold() and t not in it.notes.casefold():
                continue
            out.append(it)
        rank = {p: i for i, p in enumerate(reversed(PRIORITIES))}
        return sorted(out, key=lambda i: (i.status == "Done", rank.get(i.priority, 9), i.id))

    # -- validation ------------------------------------------------------------
    def record(self, v: Validation) -> Validation:
        """A test result someone ran. Recording one runs nothing."""
        if v.check not in CHECKS:
            raise ForgeError(f"Check must be one of: {', '.join(CHECKS)}.")
        if v.outcome not in OUTCOMES:
            raise ForgeError(f"Outcome must be one of: {', '.join(OUTCOMES)}.")
        if not SHA_RE.match(v.baseline):
            raise ForgeError("Give the exact 40-character commit that was tested.")
        if v.outcome != "not run" and not v.evidence.strip():
            raise ForgeError("Say where the evidence is (a log, a screenshot, a validation file).")
        if v.item and v.item not in self.items:
            raise ForgeError(f"There's no item {v.item}.")
        v.recorded = now()
        v.source = "studio"
        if not v.id:
            v.id = f"V{len(self.validations) + 1:04d}"
        self.validations.append(v)
        self.write()
        return v

    # -- the registry --------------------------------------------------------------
    def search_factions(self, text: str = "", region: str = "", year: Optional[int] = None) -> List[dict]:
        t = _fold(text)
        out = []
        for r in self.registry:
            if region and r.get("region") != region:
                continue
            if year is not None:
                s, e = r.get("start_year"), r.get("end_year")
                if (isinstance(s, int) and year < s) or (isinstance(e, int) and year > e):
                    continue
            if t and t not in _fold(r.get("name", "")) and t not in _fold(r.get("id", "")):
                continue
            out.append(r)
        return out

    def pending(self) -> dict:
        """What was made or changed here and isn't in the hosted Forge yet:
        the "For Codex to record in Forge" list of a handoff."""
        return {"items": [i for i in self.items.values() if i.source == "studio"],
                "validations": [v for v in self.validations if v.source == "studio"]}


def _fold(s: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).casefold()
