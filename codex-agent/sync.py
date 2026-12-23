"""Generate the Codex agents and the twit-modding skill from the Claude plugin.

The Claude plugin in src/twit/agents/twit-agent/plugins/twit-agent is the source.
Run this after changing an agent or the twit-modding skill there:

    python codex-agent/sync.py          # write the Codex files
    python codex-agent/sync.py --check  # exit 1 when they are out of date

The Codex-only files (the small $twit-* skills, the hook, references/local-install.md
and the "Codex integration" section in templates/) are kept by hand.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
PLUGIN = REPO / "src" / "twit" / "agents" / "twit-agent" / "plugins" / "twit-agent"
CODEX = HERE / "codex"
SECTION = HERE / "templates" / "codex-integration.md"
CODEX_ONLY_REFERENCES = {"local-install.md"}

PREFIX = (
    "Use the twit-modding skill and its referenced files for this task. Use the twit MCP "
    "server; if unavailable, consult local-install.md in that skill. Follow the user's scope "
    "and current Codex permissions.\n\n"
)
REPLACE = [
    ("run `/twit-agent:setup`", "invoke `$twit-setup`"),
    ("mcp__plugin_twit-agent_twit__", "mcp__twit__"),
    ("/twit-agent:setup", "$twit-setup"),
    ("/twit-agent:changelog", "$twit-changelog"),
]


def _split(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---\n"):
        raise ValueError("no frontmatter")
    head, body = text[4:].split("\n---\n", 1)
    meta = {}
    for line in head.splitlines():
        key, _, value = line.partition(":")
        meta[key.strip()] = value.strip()
    return meta, body


def _convert(text: str) -> str:
    for old, new in REPLACE:
        text = text.replace(old, new)
    return text


def _toml(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def agent_toml(md: str) -> str:
    meta, body = _split(md)
    instructions = PREFIX + _convert(body.strip("\n")) + "\n"
    return (
        f"name = {_toml(meta['name'])}\n"
        f"description = {_toml(_convert(meta['description']))}\n"
        f"developer_instructions = {_toml(instructions)}\n"
    )


def modding_skill(md: str) -> str:
    end = md.index("\n---\n", 4) + 5
    section = SECTION.read_text(encoding="utf-8")
    return md[:end] + "\n" + section.rstrip("\n") + "\n" + _convert(md[end:])


def expected() -> dict[Path, str]:
    out: dict[Path, str] = {}
    for md in sorted((PLUGIN / "agents").glob("*.md")):
        out[CODEX / "agents" / (md.stem + ".toml")] = agent_toml(md.read_text(encoding="utf-8"))
    skill = PLUGIN / "skills" / "twit-modding"
    out[CODEX / "skills" / "twit-modding" / "SKILL.md"] = modding_skill(
        (skill / "SKILL.md").read_text(encoding="utf-8"))
    for ref in sorted((skill / "references").glob("*.md")):
        out[CODEX / "skills" / "twit-modding" / "references" / ref.name] = _convert(
            ref.read_text(encoding="utf-8"))
    return out


def stale() -> list[str]:
    """Generated files that differ from the committed ones, or should not be there."""
    want = expected()
    bad = [str(p.relative_to(HERE)) for p, text in want.items()
           if not p.is_file() or p.read_text(encoding="utf-8") != text]
    managed = list((CODEX / "agents").glob("*.toml")) + [
        p for p in (CODEX / "skills" / "twit-modding" / "references").glob("*.md")
        if p.name not in CODEX_ONLY_REFERENCES]
    bad += [str(p.relative_to(HERE)) + " (no source)" for p in managed if p not in want]
    return sorted(bad)


def write() -> list[str]:
    changed = stale()
    want = expected()
    for p in list((CODEX / "agents").glob("*.toml")):
        if p not in want:
            p.unlink()
    for p in (CODEX / "skills" / "twit-modding" / "references").glob("*.md"):
        if p.name not in CODEX_ONLY_REFERENCES and p not in want:
            p.unlink()
    for p, text in want.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    return changed


def main(argv: list[str]) -> int:
    if "--check" in argv:
        bad = stale()
        print(json.dumps({"stale": bad}, indent=2))
        return 1 if bad else 0
    print(json.dumps({"written": write()}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
