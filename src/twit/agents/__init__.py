"""The TWIT Agent (twit-agent), for Claude Code.

By KingSav3ge / Ian Cameron of T!DEMarch Studios, shipped whole in
twit-agent/ (version 1.1.0: his 1.0.0 with its tool map brought up to TWEX 0.6;
tests/test_agent_sync.py keeps the two in step): a Claude Code plugin with one lead
agent, twit-modder, and twelve helper agents, the twit-modding skill and its
references, commands, an edit guard and a self-test, plus the same agent for
the Claude Platform (Console). It replaces the nine twex-* agents TWEX 0.3
to 0.5 carried; nine of its helpers grew out of those, which were adapted
from Rovdyr's agents for A World in Total War.

Two ways to install it:

* files(): the agents and the skill into a project's .claude folder
  (.claude/agents/<name>.md and .claude/skills/twit-modding/...). The
  plugin's commands and edit guard need the plugin itself.
* plugin_files(): the whole folder, a local Claude Code marketplace, for
  "claude plugin marketplace add <folder>" and
  "claude plugin install twit-agent@tidemarch-local".
"""
from __future__ import annotations

from pathlib import Path
import re
from typing import Dict, List, Optional

from .. import paths

HERE = Path(__file__).parent
ROOT = HERE / "twit-agent"                       # the folder as it came: marketplace, plugin, Console agent
PLUGIN = ROOT / "plugins" / "twit-agent"
LEAD = "twit-modder"
#: the plugin's files that name the Python to run
PYTHON_USERS = ("plugins/twit-agent/.claude-plugin/plugin.json", "plugins/twit-agent/hooks/hooks.json")


def _front(text: str) -> Dict[str, str]:
    m = re.match(r"---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    out: Dict[str, str] = {}
    for line in (m.group(1).splitlines() if m else []):
        k, _, v = line.partition(":")
        if v:
            out[k.strip()] = v.strip()
    return out


def version() -> str:
    m = re.search(r'"version"\s*:\s*"([^"]+)"', (PLUGIN / ".claude-plugin" / "plugin.json").read_text("utf-8"))
    return m.group(1) if m else ""


def available() -> List[dict]:
    """The lead agent first, then its helpers."""
    out = []
    for p in sorted((PLUGIN / "agents").glob("*.md")):
        f = _front(p.read_text("utf-8"))
        name = f.get("name", p.stem)
        out.append({"name": name, "role": "lead" if name == LEAD else "helper",
                    "description": f.get("description", ""), "tools": f.get("tools", "all"), "file": p.name})
    out.sort(key=lambda a: (a["role"] != "lead", a["name"]))
    return out


def _tree(folder: Path, under: str) -> Dict[str, bytes]:
    out = {}
    for p in sorted(folder.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts and p.suffix not in (".pyc", ".pyo"):
            rel = p.relative_to(folder).as_posix()
            out[f"{under}/{rel}" if under else rel] = p.read_bytes()
    return out


def files(names: Optional[List[str]] = None, folder: str = ".claude") -> Dict[str, bytes]:
    """The files to write into a project, by path relative to the project folder:
    the chosen agents (all by default) and the twit-modding skill they use."""
    have = {a["name"]: a["file"] for a in available()}
    want = names or sorted(have)
    unknown = [n for n in want if n not in have]
    if unknown:
        raise ValueError(f"no agent called {', '.join(unknown)}; agents: {', '.join(sorted(have))}")
    out = {f"{folder}/agents/{have[n]}": (PLUGIN / "agents" / have[n]).read_bytes() for n in want}
    out.update(_tree(PLUGIN / "skills" / "twit-modding", f"{folder}/skills/twit-modding"))
    return out


def plugin_files() -> Dict[str, bytes]:
    """The whole twit-agent folder: the local marketplace, the plugin and the Console agent.

    From the built TWIT the plugin calls twit-cli.exe where it would call Python, so it needs no Python. TWIT_PYTHON still wins."""
    out = _tree(ROOT, "")
    if paths.frozen():
        cli = paths.cli_exe().as_posix().encode("utf-8")
        for rel in PYTHON_USERS:
            out[rel] = out[rel].replace(b":-python}", b":-" + cli + b"}")
    return out
