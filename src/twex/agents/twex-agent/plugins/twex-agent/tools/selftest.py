"""twex-agent self-test: run it with the Python that has TWEX (the one TWEX_PYTHON names).

    python tools/selftest.py            (from the plugin folder)

It starts TWEX's MCP server exactly as the plugin does (python -m twex mcp), lists its tools,
checks that every twex_* tool the agents and the skill name is served (and every studio_* tool,
when TWEX serves the map editor's tools), checks that TWEX is at least the version the skill's tool
map was written for, calls twex_about and twex_games, and runs the edit guard on a scratch mod in a temporary folder. It changes nothing
outside that temporary folder. Standard library only.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
FAILS = []


def check(ok, what):
    print(("PASS  " if ok else "FAIL  ") + what)
    if not ok:
        FAILS.append(what)


def rpc(proc, msg):
    proc.stdin.write(json.dumps(msg) + "\n")
    proc.stdin.flush()
    if "id" not in msg:
        return None
    while True:
        line = proc.stdout.readline()
        if not line:
            raise RuntimeError("the MCP server closed its output")
        data = json.loads(line)
        if data.get("id") == msg["id"]:
            return data


def mcp_test():
    proc = subprocess.Popen([sys.executable, "-m", "twex", "mcp"], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    try:
        init = rpc(proc, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                          "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                                     "clientInfo": {"name": "twex-agent-selftest", "version": "1"}}})
        check("result" in init, "TWEX MCP server answers initialize")
        rpc(proc, {"jsonrpc": "2.0", "method": "notifications/initialized"})
        tools = rpc(proc, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
        served = {t["name"] for t in tools}
        check(len(served) > 20, f"server lists {len(served)} tools")
        named, studio = set(), set()
        for p in list((HERE / "agents").glob("*.md")) + list((HERE / "commands").glob("*.md")) + \
                list((HERE / "skills").rglob("*.md")):
            text = p.read_text("utf-8")
            named |= set(re.findall(r"\btwex_[a-z_]+[a-z]\b", text))
            studio |= set(re.findall(r"\bstudio_[a-z_]+[a-z]\b", text))
        named.discard("twex_launch")
        missing = sorted(named - served)
        check(not missing, "every twex_* tool the plugin names is served" + (f" (missing: {', '.join(missing)})" if missing else ""))
        if any(n.startswith("studio_") for n in served):
            missing = sorted(studio - served)
            check(not missing, "every studio_* tool the plugin names is served" + (f" (missing: {', '.join(missing)})" if missing else ""))
        else:
            print("NOTE  the map editor's studio_* tools are not served (TWEX's Python lacks numpy and Pillow)")
        about = rpc(proc, {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                           "params": {"name": "twex_about", "arguments": {}}})
        text = about["result"]["content"][0]["text"]
        version = json.loads(text).get("version", "?")
        check("version" in text.lower(), "twex_about answers: " + version)
        skill = (HERE / "skills" / "twex-modding" / "SKILL.md").read_text("utf-8")
        wanted = re.search(r"## TWEX tool map \((\d+)\.(\d+)", skill)
        have = re.match(r"(\d+)\.(\d+)", version)
        if wanted and have:
            ok = tuple(map(int, have.groups())) >= tuple(map(int, wanted.groups()))
            check(ok, f"TWEX {version} is at least the {wanted.group(1)}.{wanted.group(2)} the tool map was written for")
        games = rpc(proc, {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                           "params": {"name": "twex_games", "arguments": {}}})
        check(not games["result"].get("isError"), "twex_games answers")
    finally:
        proc.stdin.close()
        proc.terminate()


def guard_test():
    tmp = Path(tempfile.mkdtemp(prefix="twex-agent-selftest-"))
    try:
        strat = tmp / "mod" / "data" / "world" / "maps" / "base" / "descr_strat.txt"
        edu = tmp / "mod" / "data" / "export_descr_unit.txt"
        strat.parent.mkdir(parents=True)
        strat.write_text("campaign test\n")
        edu.write_text("type test\n")

        def run(path):
            ev = {"session_id": "selftest00", "cwd": str(tmp), "tool_name": "Edit", "tool_input": {"file_path": str(path)}}
            r = subprocess.run([sys.executable, str(HERE / "hooks" / "guard.py")], input=json.dumps(ev),
                               capture_output=True, text=True)
            return r.returncode, (json.loads(r.stdout) if r.stdout.strip() else {})

        code, out = run(strat)
        check(code == 0 and out.get("hookSpecificOutput", {}).get("permissionDecision") == "ask",
              "guard asks before a hand edit of descr_strat.txt")
        code, out = run(edu)
        backups = list((tmp / "mod" / ".twex-agent-backups").rglob("export_descr_unit.txt"))
        check(code == 0 and backups and backups[0].read_text() == "type test\n",
              "guard backs up export_descr_unit.txt before a hand edit")
        code, out = run(tmp / "elsewhere.txt")
        check(code == 0 and out == {}, "guard leaves files outside a mod alone")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    print(f"Python: {sys.executable}")
    try:
        import twex  # noqa: F401
        check(True, "this Python has TWEX")
    except ImportError:
        check(False, "this Python has TWEX (run it with the Python that TWEX_PYTHON names)")
    if not FAILS:
        mcp_test()
    guard_test()
    print("\n" + ("All checks passed." if not FAILS else f"{len(FAILS)} check(s) failed."))
    sys.exit(1 if FAILS else 0)
