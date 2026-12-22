"""Install the TWEX skills, agents and MCP configuration for Codex."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parent
BEGIN = "# BEGIN TWEX CODEX"
END = "# END TWEX CODEX"
HEADER = re.compile(r"(?m)^\[\[?([^\[\]\r\n]+)\]\]?[ \t]*(?:#[^\r\n]*)?\r?$")
BLOCK = re.compile(r"(?ms)^# BEGIN TWEX CODEX\r?\n.*?^# END TWEX CODEX(?:\r?\n|$)")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def quoted(value):
    return json.dumps(str(value), ensure_ascii=False)


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        f.write(data)
    try:
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def config_block(hook):
    python = ROOT / "runtime/python.exe"
    if not python.is_file() and not (ROOT / "TWEX").is_dir():
        python = Path(sys.executable)  # run from the TWEX-EMBT repository, not the bundle
    server = ROOT / "bin/twex_mcp.py"
    guard = ROOT / "codex/hooks/twex_edit_guard.py"
    if not python.is_file():
        raise ValueError(f"Missing bundled Python at {python}")
    lines = [
        BEGIN, "[mcp_servers.twex]", f"command = {quoted(python)}",
        f'args = ["-B", {quoted(server)}]', "startup_timeout_sec = 60",
        "tool_timeout_sec = 1800",
    ]
    if hook:
        command = f'"{python}" -B "{guard}"'
        lines += [
            "", "[[hooks.PreToolUse]]", 'matcher = "^apply_patch$"',
            "[[hooks.PreToolUse.hooks]]", 'type = "command"',
            f"command = {quoted(command)}", f"command_windows = {quoted(command)}",
            "timeout = 15", 'statusMessage = "Backing up TWEX mod edits"',
        ]
    return "\n".join(lines + [END, ""])


def without_unmarked_block(content, root):
    """The configuration without TWEX's tables, for when the marker comments are gone.

    The Codex app rewrites config.toml when it saves a setting: it drops comments and lays the
    values out its own way. The tables are recognised by the installed folder in the receipt.
    Anything that isn't exactly as installed is refused, and so is a cut that would change
    any other setting."""
    changed = ValueError("The TWEX settings in config.toml have no markers and aren't as installed, "
                         "leaving them untouched")
    root = Path(root)
    parsed = tomllib.loads(content)
    server = dict(parsed.get("mcp_servers", {}).get("twex", {}))
    if not isinstance(server.pop("command", None), str) or server != {
            "args": ["-B", str(root / "bin/twex_mcp.py")], "startup_timeout_sec": 60, "tool_timeout_sec": 1800}:
        raise changed
    guard = str(root / "codex/hooks/twex_edit_guard.py")
    groups = parsed.get("hooks", {}).get("PreToolUse", [])
    ours = [i for i, g in enumerate(groups)
            if any(guard in str(h.get("command", "")) for h in g.get("hooks", []))]
    if len(ours) > 1:
        raise changed
    for i in ours:
        group = groups[i]
        hook = group["hooks"][0]
        if (set(group) != {"matcher", "hooks"} or group["matcher"] != "^apply_patch$" or len(group["hooks"]) != 1
                or set(hook) != {"type", "command", "command_windows", "timeout", "statusMessage"}
                or hook["command"] != hook["command_windows"] or hook["timeout"] != 15):
            raise changed

    # Cut the text from each of TWEX's table headers to the next header.
    heads = list(HEADER.finditer(content))
    kept, group = [content[:heads[0].start()] if heads else content], -1
    for i, head in enumerate(heads):
        name = head.group(1).strip()
        if name == "hooks.PreToolUse":
            group += 1
        ours_here = name == "mcp_servers.twex" or (
            (name == "hooks.PreToolUse" or name.startswith("hooks.PreToolUse.")) and group in ours)
        if not ours_here:
            kept.append(content[head.start():heads[i + 1].start() if i + 1 < len(heads) else len(content)])
    bare = "".join(kept)

    want = tomllib.loads(content)
    del want["mcp_servers"]["twex"]
    if ours:
        del want["hooks"]["PreToolUse"][ours[0]]
        if not want["hooks"]["PreToolUse"]:
            del want["hooks"]["PreToolUse"]
    got = tomllib.loads(bare)
    for table in ("mcp_servers", "hooks"):          # an emptied table may or may not still be written
        for d in (want, got):
            if d.get(table) == {}:
                del d[table]
    if got != want:
        raise changed
    return bare


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", choices=("user", "project"), default="user")
    parser.add_argument("--project", type=Path)
    parser.add_argument("--home", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--without-hook", action="store_true")
    parser.add_argument("--uninstall", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.scope == "project":
        if not args.project or not args.project.is_dir():
            parser.error("--scope project requires an existing --project directory")
        base = args.project.resolve()
        codex = base / ".codex"
    else:
        if args.project:
            parser.error("--project requires --scope project")
        base = (args.home or Path.home()).resolve()
        codex = (Path(os.environ["CODEX_HOME"]).resolve()
                 if "CODEX_HOME" in os.environ and not args.home else base / ".codex")
    skills = base / ".agents/skills"
    agents = codex / "agents"
    config = codex / "config.toml"
    receipt = codex / "twex-codex-receipt.json"
    prior = json.loads(receipt.read_text(encoding="utf-8")) if receipt.exists() else {}
    raw = config.read_bytes() if config.exists() else b""
    content = raw.decode("utf-8-sig")
    matches = list(BLOCK.finditer(content))
    if len(matches) > 1 or (not matches and (BEGIN in content or END in content)):
        raise ValueError("Malformed or duplicate TWEX configuration block")
    if matches:
        if not prior or digest(matches[0].group().encode()) != prior.get("block_sha256"):
            raise ValueError("The TWEX configuration block was changed or has no receipt")
        bare = content[:matches[0].start()] + content[matches[0].end():]
    else:
        if prior:
            bare = without_unmarked_block(content, prior["root"])
        else:
            bare = content
    parsed = tomllib.loads(bare)
    if not args.uninstall and "twex" in parsed.get("mcp_servers", {}):
        raise ValueError("An unmanaged MCP server named twex already exists")

    old = prior.get("files", {})
    for name, expected in old.items():
        p = Path(name)
        if not (p.resolve().is_relative_to(skills.resolve()) or p.resolve().is_relative_to(agents.resolve())):
            raise ValueError(f"Receipt contains an unexpected path: {p}")
        if p.exists() and digest(p.read_bytes()) != expected:
            raise ValueError(f"Installed file has been modified, leaving it untouched: {p}")

    desired = {}
    if not args.uninstall:
        for p in sorted((ROOT / "codex/skills").rglob("*")):
            if p.is_file():
                target = skills / p.relative_to(ROOT / "codex/skills")
                data = p.read_bytes()
                if p.name == "local-install.md":
                    data = data.replace(b"@@ROOT@@", str(ROOT).encode("utf-8"))
                    data = data.replace(b"@@ROOT_PS@@", str(ROOT).replace("'", "''").encode("utf-8"))
                desired[target] = data
        for p in sorted((ROOT / "codex/agents").glob("*.toml")):
            tomllib.loads(p.read_text(encoding="utf-8"))
            desired[agents / p.name] = p.read_bytes()
        for p, data in desired.items():
            if p.exists() and str(p) not in old and p.read_bytes() != data:
                raise ValueError(f"Unmanaged file already exists, leaving it untouched: {p}")
        block = config_block(not args.without_hook)
        if matches:
            updated = content[:matches[0].start()] + block + content[matches[0].end():]
        else:
            updated = bare + ("" if not bare else ("\n" if bare.endswith("\n") else "\n\n")) + block
    else:
        if not prior:
            print("No managed TWEX Codex installation found.")
            return 0
        updated = bare
        block = ""
    tomllib.loads(updated)
    obsolete = [Path(p) for p in old if Path(p) not in desired and Path(p).exists()]
    changed = {p: data for p, data in desired.items() if not p.exists() or p.read_bytes() != data}
    print(f"Scope {args.scope}, configuration {config}")
    print(f"Managed files to write {len(changed)}, to remove {len(obsolete)}")
    print("MCP server twex" + (" will be removed." if args.uninstall else " will be configured."))
    if args.dry_run:
        return 0

    # Back up only to the Codex home, which already holds the user's configuration.
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup = codex / "twex-codex-backups" / stamp
    touched = list(changed) + obsolete + [config, receipt]
    previous = {p: p.read_bytes() if p.exists() else None for p in touched}
    existing = [(p, data) for p, data in previous.items() if data is not None]
    if existing:
        backup.mkdir(parents=True, exist_ok=False)
        index = {}
        for i, (p, data) in enumerate(existing):
            filename = f"{i:04d}.bak"
            (backup / filename).write_bytes(data)
            index[str(p)] = filename
        (backup / "index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    try:
        for p, data in changed.items():
            atomic_write(p, data)
        for p in obsolete:
            p.unlink()
        atomic_write(config, updated.encode("utf-8"))
        if args.uninstall:
            if receipt.exists():
                receipt.unlink()
        else:
            record = {"version": "1.7.1", "root": str(ROOT),
                      "block_sha256": digest(block.encode()),
                      "files": {str(p): digest(data) for p, data in desired.items()}}
            atomic_write(receipt, (json.dumps(record, indent=2) + "\n").encode())
    except Exception:
        for p, data in previous.items():
            if data is None:
                if p.exists():
                    p.unlink()
            else:
                atomic_write(p, data)
        raise
    print("Uninstalled." if args.uninstall else "Installed. Restart Codex to load the integration.")
    if existing:
        print(f"Previous files backed up to {backup}")
    if not args.uninstall and parsed.get("features", {}).get("hooks") is False:
        print("Codex hooks are disabled in your existing configuration.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, TypeError, tomllib.TOMLDecodeError) as exc:
        print(f"Install stopped: {exc}", file=sys.stderr)
        raise SystemExit(1)
