"""TWEX and the M2EX modding agent it ships (twex-agent) stay in step.

The agent's prompts, skill and references name TWEX's MCP tools and commands. These tests fail
when the agent names a tool or command TWEX doesn't have, when the skill's tool map leaves out one
TWEX has, when the counts or versions the agent states are out of date, or when the agent's own
self-test fails. Change a command or tool, and the tool map in
src/twex/agents/twex-agent/plugins/twex-agent/skills/twex-modding/SKILL.md changes with it.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unittest

import twex
from twex import agents, cli
from twex.mcp import server

SKILL_DIR = agents.PLUGIN / "skills" / "twex-modding"
SKILL = SKILL_DIR / "SKILL.md"
SRC = Path(twex.__file__).resolve().parent.parent

# Commands the agent names on purpose although TWEX lacks them: each is a gap it reports.
NAMED_AS_GAPS = {("script", "compat")}     # twex-coverage.md: `--out` points to a command that does not exist
TOOL_RE = re.compile(r"\btwex_[a-z_]+[a-z]\b")
STUDIO_RE = re.compile(r"\bstudio_[a-z_]+[a-z]\b")
SPAN_RE = re.compile(r"`([^`\n]+)`")


def agent_texts():
    """Every Markdown file of the agent except TWEX-FEEDBACK.md, which records what 0.4.0 lacked."""
    return {p: p.read_text("utf-8") for p in sorted(agents.ROOT.rglob("*.md")) if p.name != "TWEX-FEEDBACK.md"}


def command_paths():
    """Every `twex` command, as tuples of words: ('check',), ('engine', 'build'), ..."""
    out = set()

    def walk(p, pre):
        for a in p._actions:
            if isinstance(a, argparse._SubParsersAction):
                for n, sp in a.choices.items():
                    if any(isinstance(x, argparse._SubParsersAction) for x in sp._actions):
                        walk(sp, pre + (n,))
                    else:
                        out.add(pre + (n,))
    walk(cli.build_parser(), ())
    return out


def map_commands():
    from twex.studio import cli as map_cli
    return set(re.findall(r"^\s+twex map ([a-z-]+)", map_cli.USAGE, re.M))


def studio_tools():
    st = server.studio()
    return {t["name"] for t in st.tool_list()} if st else None


def tool_map_section():
    text = SKILL.read_text("utf-8")
    start = text.index("## TWEX tool map")
    return text[start:text.index("\n## ", start + 3)]


def spans_as_commands(text, short_forms=False):
    """The commands a text names in code spans: `twex engine build --run`, and in the tool map's
    brackets the short forms (`engine build --run`). Alternatives (`script events|conditions`)
    count each. Returns (path words, the span) pairs."""
    found = []
    for span in SPAN_RE.findall(text):
        words = span.replace("\\|", "|").split()      # `a\|b` in a Markdown table is a|b
        if words and words[0] == "twex":
            words = words[1:]
        elif not short_forms:
            continue
        if not words or not re.fullmatch(r"[a-z][a-z-]*(\|[a-z][a-z-]*)*", words[0]):
            continue
        firsts = words[0].split("|")
        seconds = words[1].split("|") if len(words) > 1 and re.fullmatch(r"[a-z][a-z-]*(\|[a-z][a-z-]*)*", words[1]) else [None]
        for a in firsts:
            for b in seconds:
                found.append(((a,) if b is None else (a, b), span))
    return found


def resolve(words, paths, maps):
    """The command words name, or None. ('engine', 'build') is a command; ('check', 'mod') is
    'check' with an argument; ('map', 'edit') is the map editor's edit."""
    if words[0] == "map":
        return ("map",) if len(words) == 1 or words[1] in maps else None
    if words in paths:
        return words
    if words[:1] in paths:
        return words[:1]
    return None


class ToolsTheAgentNames(unittest.TestCase):
    def test_every_twex_tool_named_is_served(self):
        named = {}
        for p, text in agent_texts().items():
            for n in TOOL_RE.findall(text):
                named.setdefault(n, p.name)
        missing = {n: f for n, f in named.items() if n not in server.TOOLS}
        self.assertEqual(missing, {}, "the agent names MCP tools TWEX doesn't serve")

    def test_every_studio_tool_named_is_served(self):
        served = studio_tools()
        if served is None:
            self.skipTest("the map editor needs numpy and Pillow")
        named = {}
        for p, text in agent_texts().items():
            for n in STUDIO_RE.findall(text):
                named.setdefault(n, p.name)
        missing = {n: f for n, f in named.items() if n not in served}
        self.assertEqual(missing, {}, "the agent names map editor tools TWEX doesn't serve")

    def test_every_command_named_exists(self):
        paths, maps = command_paths(), map_commands()
        firsts = {p[0] for p in paths}
        bad = []
        for p, text in agent_texts().items():
            pairs = spans_as_commands(text, short_forms=(p == SKILL))
            for words, span in pairs:
                if p == SKILL and not span.startswith("twex") and words[0] not in firsts:
                    continue        # a short form that names no command is just a word in backticks
                if resolve(words, paths, maps) is None and words[:2] not in NAMED_AS_GAPS:
                    bad.append(f"{p.relative_to(agents.ROOT)}: `{span}`")
        self.assertEqual(bad, [], "the agent names commands TWEX doesn't have")


class TheToolMapCoversTWEX(unittest.TestCase):
    def test_every_twex_tool_is_in_the_tool_map(self):
        section = tool_map_section()
        self.assertEqual(sorted(set(server.TOOLS) - set(TOOL_RE.findall(section))), [],
                         "MCP tools TWEX serves that the skill's tool map leaves out")

    def test_every_command_is_in_the_tool_map(self):
        paths, maps = command_paths(), map_commands()
        named = {resolve(w, paths, maps) for w, _ in spans_as_commands(tool_map_section(), short_forms=True)}
        self.assertEqual(sorted(" ".join(p) for p in paths - named), [],
                         "commands TWEX has that the skill's tool map leaves out")

    def test_every_studio_tool_is_in_the_skill(self):
        served = studio_tools()
        if served is None:
            self.skipTest("the map editor needs numpy and Pillow")
        named = set()
        for p in SKILL_DIR.rglob("*.md"):
            named |= set(STUDIO_RE.findall(p.read_text("utf-8")))
        self.assertEqual(sorted(served - named), [], "map editor tools the skill never names")

    def test_the_counts_the_agent_states(self):
        section = tool_map_section()
        m = re.search(r"serves (\d+) `twex_\*` tools", section)
        self.assertTrue(m, "the tool map should say how many twex_* tools TWEX serves")
        self.assertEqual(int(m.group(1)), len(server.TOOLS))
        served = studio_tools()
        if served is not None:
            m = re.search(r"map editor's (\d+)\s+`studio_\*` tools", section)
            self.assertTrue(m)
            self.assertEqual(int(m.group(1)), len(served))
            readme = (agents.ROOT / "README.md").read_text("utf-8")
            m = re.search(r"with (\d+) tools \((\d+) `twex_\*`,\s+and (\d+) `studio_\*`", readme)
            self.assertTrue(m, "the README should say how many tools /mcp lists")
            self.assertEqual(tuple(map(int, m.groups())),
                             (len(server.TOOLS) + len(served), len(server.TOOLS), len(served)))


class Versions(unittest.TestCase):
    def test_the_tool_map_is_for_this_twex(self):
        m = re.search(r"## TWEX tool map \((\d+\.\d+)\)", SKILL.read_text("utf-8"))
        self.assertTrue(m)
        self.assertEqual(m.group(1), ".".join(twex.__version__.split(".")[:2]))
        cover = (SKILL_DIR / "references" / "twex-coverage.md").read_text("utf-8")
        self.assertIn(f"current release ({m.group(1)})", cover)

    def test_one_agent_version_everywhere(self):
        v = agents.version()
        market = json.loads((agents.ROOT / ".claude-plugin" / "marketplace.json").read_text("utf-8"))
        self.assertEqual([p["version"] for p in market["plugins"] if p["name"] == "twex-agent"], [v])
        readme = (agents.ROOT / "README.md").read_text("utf-8")
        self.assertIn(f"(twex-agent) {v}\n", readme.splitlines(True)[0])
        for doc in ("README.md", "NOTICE.md"):          # TWEX's own, in a source checkout
            path = SRC.parent / doc
            if path.is_file():
                want = f"twex-agent) {v}" if doc == "NOTICE.md" else f"twex-agent {v}"
                self.assertTrue(want in path.read_text("utf-8"), f"TWEX's {doc} should name {want}")

    def test_the_twex_the_readme_asks_for_is_not_newer(self):
        readme = (agents.ROOT / "README.md").read_text("utf-8")
        m = re.search(r"TWEX (\d+)\.(\d+)\.(\d+) or later", readme)
        self.assertTrue(m)
        have = tuple(int(x) for x in re.findall(r"\d+", twex.__version__)[:3])
        self.assertLessEqual(tuple(map(int, m.groups())), have)


class SelfTest(unittest.TestCase):
    def test_the_agents_own_self_test_passes(self):
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, [str(SRC), os.environ.get("PYTHONPATH")])))
        r = subprocess.run([sys.executable, str(agents.PLUGIN / "tools" / "selftest.py")], env=env,
                           capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("All checks passed.", r.stdout)


if __name__ == "__main__":
    unittest.main()
