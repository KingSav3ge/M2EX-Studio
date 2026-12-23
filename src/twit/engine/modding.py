"""Adding to the engine itself, and the Build Tool's data edits: TWIT's `engine mod ...`.

Ported from Warrior_Queen's M2TW Build Tool (https://github.com/unlimited-fun-ship-it/m2tw-build-tool,
commit 4f1bc8d; CC BY-NC-SA 4.0 plus source availability, like TWIT):

  * the engine-modding modules (gui/m2tw_build_manager: action_library, condition_rules,
    hook_templates, event_source, branch_tools, source_utils, condition_add, edb_condition_add,
    script_command_add, squirrel_api_add, script_output, mod_deploy, data_edit, trigger_data) are
    carried unchanged in twit/vendor/m2tw_modding and do the work: render an event, condition, EDB
    condition, script command, Squirrel binding or trait/ancillary trigger, insert it into a branch
    of the engine source and commit it (never pushing), deploy a campaign-script or plugin event
    into a mod, apply explicit data edits;
  * this module restates the Build Tool's `m2tw-modding` command line (modding_cli.py: the draft's
    normal form, validation against both ports' vocabularies, the catalogue listings) as functions,
    modified for TWIT: everything that writes into a MOD goes through TWIT's save plan instead of the
    Build Tool's writer, so it is a dry run until save, what it replaces goes to the mod's
    .twex/history, and `twit undo` takes it back. The Build Tool's code runs on a scratch copy of the
    files it reads, and TWIT plans whatever it would have written.

What still needs Windows: building the branch afterwards (`twit engine build`, Visual Studio). The
branch repository is a bare git repository, as the Build Tool keeps it (`twit engine branches`
makes one from a source checkout). Commits are made to a local branch only.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import tempfile
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..vendor.m2tw_modding.action_library import ACTION_SPECS, action_requirements, validate_action
from ..vendor.m2tw_modding.condition_rules import (available_tokens_for_context, available_tokens_for_exports,
                                                    missing_requirement)
from ..vendor.m2tw_modding.hook_templates import HOOK_TEMPLATES
from ..vendor.m2tw_modding.script_output import ScriptOutputError, campaign_script_block, plugin_module

VOCAB = Path(__file__).resolve().parent.parent / "vendor" / "data" / "modding_vocab.json"
_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
PORT_ALIASES = {"rex": "rex", "rtw": "rex", "rome": "rex", "m2ex": "m2ex", "m2": "m2ex", "m2tw": "m2ex",
                "medieval2": "m2ex"}
FORMATS = ("campaign", "squirrel", "lua")
ADDITIONS = ("condition", "edb-condition", "script-command", "squirrel-api")
_vocab_cache: Optional[dict] = None


class ModdingError(ValueError):
    pass


def vocab() -> dict:
    global _vocab_cache
    if _vocab_cache is None:
        _vocab_cache = json.loads(VOCAB.read_text(encoding="utf-8"))
    return _vocab_cache


def _port_data(port: str) -> dict:
    for entry in vocab().get("ports", []):
        if entry.get("key") == port:
            return entry
    raise ModdingError(f"unknown port {port!r}")


def events(port: str) -> Dict[str, dict]:
    return {e["name"]: e for e in _port_data(port).get("events", [])}


def conditions(port: str) -> Dict[str, dict]:
    return {c["name"]: c for c in _port_data(port).get("conditions", [])}


def requirements(port: str) -> Dict[str, str]:
    return {n: str(e.get("requirements", "")) for n, e in conditions(port).items()}


def parse_ports(text) -> List[str]:
    if isinstance(text, (list, tuple)):
        text = ",".join(str(x) for x in text)
    ports: List[str] = []
    for tok in re.split(r"[\s,]+", str(text or "").strip().lower()):
        if not tok:
            continue
        if tok in ("both", "all"):
            ports += ["m2ex", "rex"]
            continue
        if tok not in PORT_ALIASES:
            raise ModdingError(f"unknown port {tok!r} (use rex, m2ex or both)")
        ports.append(PORT_ALIASES[tok])
    ports = list(dict.fromkeys(ports))
    if not ports:
        raise ModdingError("choose at least one port: rex, m2ex or both")
    return ports


def draft_ports(draft: dict, override=None) -> List[str]:
    if override:
        return parse_ports(override)
    if isinstance(draft.get("ports"), (list, tuple)):
        return parse_ports(draft["ports"])
    if draft.get("port"):
        return parse_ports(draft["port"])
    raise ModdingError("give the port (rex, m2ex or both), or set 'port' in the draft")


def single_port(draft: dict, override=None) -> str:
    ports = draft_ports(draft, override)
    if len(ports) != 1:
        raise ModdingError("this needs one port: rex or m2ex")
    return ports[0]


def normalise(data: dict) -> dict:
    """The draft in its normal form (modding_cli._normalise_draft)."""
    draft = dict(data)
    draft["kind"] = str(draft.get("kind", "native")).strip() or "native"
    draft["name"] = str(draft.get("name", "")).strip()
    if draft.get("hook") and not draft.get("hook_template"):
        draft["hook_template"] = str(draft["hook"])
    if draft.get("base") and not draft.get("base_event"):
        draft["base_event"] = str(draft["base"])
    draft["conditions"] = []
    for item in data.get("conditions") or []:
        if isinstance(item, str):
            draft["conditions"].append({"condition": item.strip(), "arguments": ""})
        elif isinstance(item, dict):
            draft["conditions"].append({"condition": str(item.get("condition", "")).strip(),
                                        "arguments": str(item.get("arguments", "")).strip()})
    draft["condition_mode"] = str(draft.get("condition_mode", "all")).strip() or "all"
    draft["once"] = bool(draft.get("once"))
    draft["actions"] = []
    for item in data.get("actions") or []:
        if not isinstance(item, dict):
            continue
        a = dict(item)
        a["action"] = str(a.get("action", "set_event_counter"))
        if "counter" not in a and "text1" in a:
            a["counter"] = a["text1"]
        if "extra" not in a and "text2" in a:
            a["extra"] = a["text2"]
        a.setdefault("counter", "")
        a.setdefault("extra", "")
        a.setdefault("value", 0)
        draft["actions"].append(a)
    if draft["kind"] == "native":
        if not draft.get("trigger_source") and draft.get("hook_template"):
            draft["trigger_source"] = "native_hook"
        source = str(draft.get("trigger_source", "native_hook"))
        draft["trigger_source"] = source
        if source == "native_hook":
            hook = HOOK_TEMPLATES.get(str(draft.get("hook_template", "")))
            if hook:
                draft["context"] = hook["context"].lower()
        else:
            draft["context"] = str(draft.get("context", "global")).lower()
    return draft


def available(draft: dict, port: str) -> set:
    if draft.get("kind") == "derived":
        base = events(port).get(str(draft.get("base_event", "")))
        return available_tokens_for_exports((base or {}).get("exports", []))
    if draft.get("kind") == "native" and draft.get("trigger_source") == "native_hook":
        hook = HOOK_TEMPLATES.get(str(draft.get("hook_template", "")))
        return available_tokens_for_context(hook["context"].lower() if hook else "global")
    return available_tokens_for_context(str(draft.get("context", "global")))


def render(draft: dict, fmt: str, port: str) -> str:
    out = dict(draft)
    out["port"] = port
    if fmt == "campaign":
        return campaign_script_block(out, condition_requirements=requirements(port),
                                     available_tokens=available(draft, port))
    if fmt not in FORMATS:
        raise ModdingError(f"format is one of {', '.join(FORMATS)}")
    return plugin_module(out, fmt, condition_requirements=requirements(port))


def validate(data: dict, ports: List[str], fmt: Optional[str] = None) -> Tuple[List[str], List[str], dict]:
    """errors, warnings and the normal draft (modding_cli._validate)."""
    draft = normalise(data)
    errors: List[str] = []
    warnings: List[str] = []
    name = draft.get("name", "")
    if not name or not _NAME_RE.match(name):
        errors.append("the event needs a name made of letters, digits and underscores")
    if draft.get("kind") not in ("native", "derived"):
        errors.append("kind must be 'native' or 'derived'")
    for port in ports:
        if name and name in events(port):
            errors.append(f"{name} already exists as an engine event in {port}")
    kind, source = draft.get("kind"), draft.get("trigger_source", "")
    if kind == "derived":
        base = str(draft.get("base_event", ""))
        if not base:
            errors.append("a derived event needs base_event")
        for port in ports:
            if base and base not in events(port):
                errors.append(f"base event {base} does not exist in {port}")
    elif kind == "native":
        if source not in ("script", "state", "both", "native_hook"):
            errors.append("native trigger_source must be script, state, both or native_hook")
        if source == "native_hook":
            key = str(draft.get("hook_template", ""))
            if key not in HOOK_TEMPLATES:
                errors.append(f"unknown hook template {key!r} (twit engine mod catalog hooks)")
            else:
                draft["context"] = HOOK_TEMPLATES[key]["context"].lower()
        elif draft.get("context") not in ("global", "faction", "settlement", "character"):
            errors.append("context must be global, faction, settlement or character")
    if draft.get("condition_mode") not in ("all", "any"):
        errors.append("condition_mode must be all or any")
    if source == "script" and draft.get("conditions"):
        warnings.append("conditions are ignored for script-fired native events")
    if kind == "derived" or source != "script":
        for port in ports:
            conds, avail = conditions(port), available(draft, port)
            for i, c in enumerate(draft.get("conditions", []), 1):
                cname = str(c.get("condition", ""))
                if not cname:
                    errors.append(f"condition {i} has no condition name")
                    continue
                entry = conds.get(cname)
                if not entry:
                    errors.append(f"condition {i} ({cname}) does not exist in {port}")
                    continue
                missing = missing_requirement(str(entry.get("requirements", "")), avail)
                if missing:
                    warnings.append(f"condition {i} ({cname}) in {port} needs {missing}; this event context "
                                    "does not provide it")
    avail_actions = available(draft, ports[0]) if ports else set()
    for i, a in enumerate(draft.get("actions", []), 1):
        problem = validate_action(a)
        if problem:
            errors.append(f"action {i} {problem}")
            continue
        if kind == "native" and source == "native_hook":
            missing = sorted(action_requirements(a) - avail_actions)
            if missing:
                errors.append(f"action {i} ({a.get('action', '')}) needs {', '.join(missing)}, which this event "
                              "context does not provide")
    if fmt:
        for port in ports:
            try:
                render(draft, fmt, port)
            except (ScriptOutputError, ValueError, KeyError) as e:
                errors.append(f"{fmt} output for {port}: {e}")
    return errors, warnings, draft


# -- catalogue ------------------------------------------------------------------------
def catalog(kind: str, port: str = "m2ex", search: str = "", context: str = "", limit: int = 30) -> dict:
    if kind == "hooks":
        items = [{"key": k, "label": e["label"], "context": e["context"], "description": e["description"]}
                 for k, e in HOOK_TEMPLATES.items()]
    elif kind == "actions":
        items = [{"key": k, "label": s.label, "description": s.description, "text1": s.text1_label,
                  "text2": s.text2_label, "value": s.value_label, "text1_key": "counter", "text2_key": "extra",
                  "requires": sorted(s.requires)} for k, s in ACTION_SPECS.items()]
    elif kind == "events":
        port = parse_ports(port)[0]
        items = [{"name": n, "label": e.get("label", ""), "description": e.get("description", ""),
                  "exports": e.get("exports", []), "category": e.get("category", "")} for n, e in events(port).items()]
    elif kind == "conditions":
        port = parse_ports(port)[0]
        avail = available_tokens_for_context(context.lower()) if context else None
        items = []
        for n, e in conditions(port).items():
            if avail is not None and missing_requirement(str(e.get("requirements", "")), avail):
                continue
            items.append({"name": n, "label": e.get("label", ""), "description": e.get("description", ""),
                          "requirements": e.get("requirements", ""), "parameters": e.get("parameters", ""),
                          "sample": e.get("sample", ""), "category": e.get("category", "")})
    else:
        raise ModdingError("catalog is one of hooks, actions, events, conditions")
    q = search.strip().lower()
    if q:
        items = [i for i in items if q in "\n".join(str(v) for v in i.values()).lower()]
    total = len(items)
    if limit:
        items = items[:limit]
    return {"catalog": kind, "port": port if kind in ("events", "conditions") else None, "total": total,
            "count": len(items), "items": items}


# -- writing into a mod through TWIT's save plan ---------------------------------------------
def scratch_plan(mod_root: Path, reads: List[str], fn: Callable[[Path], Any]) -> Tuple[Dict[str, bytes], Any]:
    """Run fn on a scratch folder holding copies of the mod files it reads, and return what it wrote there
    (by path from the mod folder) and its result. Nothing in the mod is touched."""
    mod_root = Path(mod_root)
    with tempfile.TemporaryDirectory(prefix="twit-mod-") as td:
        t = Path(td)
        before = {}
        for rel in reads:
            src = mod_root / rel
            if src.is_file():
                dst = t / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                before[rel] = src.read_bytes()
        result = fn(t)
        files = {}
        for p in t.rglob("*"):
            if not p.is_file():
                continue
            rel = p.relative_to(t).as_posix()
            if rel.split("/")[0] in (".m2tw-build-manager", ".twex"):
                continue
            data = p.read_bytes()
            if before.get(rel) != data:
                files[rel] = data
        return files, result


def deploy_reads(mod_root: Path, fmt: str, campaign: str) -> List[str]:
    root = Path(mod_root)
    if fmt == "campaign":
        return [f"data/world/maps/campaign/{campaign}/campaign_script.txt"]
    if fmt == "squirrel":
        reads = ["script/manifest.nut"]
        sd = root / "script"
        if sd.is_dir():
            reads += [f"script/{p.name}" for p in sd.iterdir() if p.is_file() and p.suffix == ".nut"]
        return sorted(set(reads))
    return ["eopdata/eopscripts/luapluginscript.lua"]


def deploy(draft: dict, mod_root, fmt: str, port: str, campaign: str = "imperial_campaign"):
    from ..vendor.m2tw_modding.mod_deploy import deploy_event
    root = Path(mod_root)
    files, res = scratch_plan(root, deploy_reads(root, fmt, campaign), lambda t: deploy_event(
        draft, t, fmt, campaign_name=campaign, condition_requirements=requirements(port),
        available_tokens=available(draft, port)))
    return files, list(res.warnings)


def edit_data_files(mod_root, operations: List[dict], campaign: str = "imperial_campaign"):
    from ..vendor.m2tw_modding.data_edit import _resolve_target, apply_data_operations
    root = Path(mod_root)
    if not isinstance(operations, list) or not operations:
        raise ModdingError("operations must be a non-empty list")
    reads = []
    for op in operations:
        if not isinstance(op, dict):
            raise ModdingError("each operation must be an object")
        target = _resolve_target(root.resolve(), op, campaign)
        reads.append(target.relative_to(root.resolve()).as_posix())
    files, res = scratch_plan(root, reads, lambda t: apply_data_operations(
        t, operations, default_campaign=campaign, dry_run=False))
    return files, res


def trigger_files(draft: dict, mod_root):
    from ..vendor.m2tw_modding.trigger_data import apply_trigger_to_mod, normalise_trigger_draft
    spec = normalise_trigger_draft(draft)
    files, res = scratch_plan(Path(mod_root), [spec["file"]], lambda t: apply_trigger_to_mod(draft, t, dry_run=False))
    return files, res[1], spec


def check_trigger(draft: dict, ports: List[str], allow_unknown_events: bool = False,
                  allow_unknown_conditions: bool = False) -> Tuple[List[str], List[str]]:
    from ..vendor.m2tw_modding.trigger_data import normalise_trigger_draft
    spec = normalise_trigger_draft(draft)
    errors, warnings = [], []
    for port in ports:
        ev = events(port).get(spec["when_to_test"])
        if ev is None:
            msg = f"when_to_test {spec['when_to_test']} does not exist as an engine event in {port}"
            (warnings if allow_unknown_events else errors).append(msg)
            continue
        avail = available_tokens_for_exports(ev.get("exports", []))
        conds = conditions(port)
        for c in spec["conditions"]:
            entry = conds.get(str(c["condition"]))
            if not entry:
                msg = f"condition {c['condition']} does not exist in {port}"
                (warnings if allow_unknown_conditions else errors).append(msg)
                continue
            missing = missing_requirement(str(entry.get("requirements", "")), avail)
            if missing:
                warnings.append(f"condition {c['condition']} in {port} needs {missing}; the "
                                f"{spec['when_to_test']} event does not provide it")
    return errors, warnings


# -- additions to the engine source ---------------------------------------------------------
def preview_addition(kind: str, draft: dict, ports: List[str]) -> dict:
    """Check an addition and render what it adds, without touching a branch."""
    if kind == "condition":
        from ..vendor.m2tw_modding.condition_add import normalise_condition_draft, render_condition_block
        spec = normalise_condition_draft(draft)
        errors = [f"condition token {spec['name']} already exists in {p}" for p in ports
                  if spec["name"] in conditions(p)]
        return {"errors": errors, "snippets": {"condition": render_condition_block(spec)}, "name": spec["name"]}
    if kind == "edb-condition":
        from ..vendor.m2tw_modding.edb_condition_add import (normalise_edb_condition_draft,
                                                              render_edb_condition_snippets)
        spec = normalise_edb_condition_draft(draft)
        return {"errors": [], "snippets": render_edb_condition_snippets(draft), "name": spec["name"]}
    if kind == "script-command":
        from ..vendor.m2tw_modding.script_command_add import normalise_command_draft, render_command_block
        spec = normalise_command_draft(draft)
        return {"errors": [], "snippets": {p: render_command_block(draft, p) for p in ports}, "name": spec["name"]}
    if kind == "squirrel-api":
        from ..vendor.m2tw_modding.squirrel_api_add import (normalise_squirrel_api_draft,
                                                             render_squirrel_api_snippets)
        spec = normalise_squirrel_api_draft(draft)
        return {"errors": [], "snippets": render_squirrel_api_snippets(draft), "name": spec["name"]}
    raise ModdingError(f"an addition is one of {', '.join(ADDITIONS)}")


def commit_addition(kind: str, draft: dict, repo, branch: str, ports: List[str], remote_only: bool = False,
                    source_url: str = ""):
    args = dict(ports=ports, remote_only=remote_only, source_url=source_url)
    if kind == "condition":
        from ..vendor.m2tw_modding.condition_add import add_condition_to_branch as fn
    elif kind == "edb-condition":
        from ..vendor.m2tw_modding.edb_condition_add import add_edb_condition_to_branch as fn
    elif kind == "script-command":
        from ..vendor.m2tw_modding.script_command_add import add_command_to_branch as fn
    elif kind == "squirrel-api":
        from ..vendor.m2tw_modding.squirrel_api_add import add_squirrel_api_to_branch as fn
    else:
        raise ModdingError(f"an addition is one of {', '.join(ADDITIONS)}")
    return fn(draft, Path(repo), branch, **args)


def insert_event(draft: dict, repo, branch: str, ports: List[str], remote_only: bool = False, source_url: str = ""):
    from ..vendor.m2tw_modding.event_source import apply_event_to_branch
    return apply_event_to_branch(draft, Path(repo), branch, remote_only=remote_only, source_url=source_url,
                                 ports=ports)
