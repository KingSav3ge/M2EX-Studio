"""Register the local Studio engine with Codex, without a plugin-manifest dependency.

Uses Codex's documented config.toml format. No model request, Qt window, mod
edit, network listener or package install is needed to set up or check it.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

NAME = "m2ex-studio"
BEGIN = "# BEGIN M2EX Studio Codex integration"
END = "# END M2EX Studio Codex integration"
EXPECTED_TOOLS = frozenset((
    "studio_open", "studio_status", "studio_inspect_tile", "studio_province",
    "studio_list_provinces", "studio_palette", "studio_paint", "studio_make_sea",
    "studio_make_land", "studio_heights", "studio_edit_province", "studio_check",
    "studio_fix", "studio_undo", "studio_redo", "studio_plan_save", "studio_save",
    "studio_history", "studio_undo_save", "studio_forge_inbox",
    "studio_campaign", "studio_edit_campaign", "studio_faction", "studio_edit_faction",
    "studio_add_faction", "studio_remove_faction", "studio_characters", "studio_character",
    "studio_edit_character", "studio_add_character", "studio_remove_character",
    "studio_objects", "studio_add_object", "studio_move_object", "studio_delete_object",
))


class SetupError(ValueError):
    pass


def parse_toml(text: str) -> dict:
    try:
        import tomllib
    except ImportError:
        try:
            import tomli as tomllib
        except ImportError as exc:
            raise SetupError("Codex setup needs Python 3.11+ (or tomli on older Python). "
                             "No configuration was changed.") from exc
    try:
        return tomllib.loads(text.lstrip("\ufeff"))
    except ValueError as exc:
        raise SetupError(f"Invalid Codex TOML; no configuration was changed: {exc}") from exc


def server_config(python: Path, studio: Path, config: Path) -> dict:
    # Keep a virtualenv executable's symlink: resolving it loses that environment.
    return {"command": str(python.absolute()),
            "args": ["-X", "utf8", "-E", "-s", "-B", str(studio.resolve() / "run.py"), "--mcp"],
            "startup_timeout_sec": 120, "tool_timeout_sec": 300,
            "env": {"M2EX_STUDIO_CONFIG": str(config.resolve())}}


def config_block(server: dict, newline="\n") -> str:
    # JSON basic strings and arrays are also TOML basic strings and arrays.
    quote = lambda v: json.dumps(v, ensure_ascii=False)
    lines = [BEGIN, f"[mcp_servers.{NAME}]", "command = " + quote(server["command"]),
             "args = " + quote(server["args"]),
             "startup_timeout_sec = 120", "tool_timeout_sec = 300",
             f"[mcp_servers.{NAME}.env]",
             "M2EX_STUDIO_CONFIG = " + quote(server["env"]["M2EX_STUDIO_CONFIG"]), END, ""]
    return newline.join(lines)


def merge_config(original: bytes, server: dict) -> bytes:
    try:
        text = original.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SetupError("Codex config must be UTF-8. No configuration was changed.") from exc
    before = parse_toml(text)
    if not isinstance(before.get("mcp_servers", {}), dict):
        raise SetupError("Codex mcp_servers must be a TOML table. No configuration was changed.")
    current = before.get("mcp_servers", {}).get(NAME)
    if current == server:
        return original
    # Replace only our own marked block. Never guess where a user's table ends.
    lines = text.splitlines(keepends=True)
    starts = [i for i, line in enumerate(lines) if line.rstrip("\r\n") == BEGIN]
    ends = [i for i, line in enumerate(lines) if line.rstrip("\r\n") == END]
    if starts or ends:
        if len(starts) != 1 or len(ends) != 1 or starts[0] >= ends[0]:
            raise SetupError("Incomplete Studio setup markers; no configuration was changed.")
        old_block = "".join(lines[starts[0] + 1:ends[0]])
        if set(parse_toml(old_block)) != {"mcp_servers"} or set(parse_toml(old_block)["mcp_servers"]) != {NAME}:
            raise SetupError("Studio setup block contains other settings; no configuration was changed.")
        text = "".join(lines[:starts[0]] + lines[ends[0] + 1:])
        stripped = parse_toml(text)
        if NAME in stripped.get("mcp_servers", {}):
            raise SetupError("Studio is also configured outside its setup block. Resolve the duplicate first.")
    elif current is not None:
        raise SetupError("A different m2ex-studio registration already exists. Review it with "
                         "'codex mcp get m2ex-studio'; remove that entry before running setup again. "
                         "No configuration was changed.")
    newline = "\r\n" if b"\r\n" in original else "\n"
    candidate = text + (newline if text and not text.endswith("\n") else "") + newline + config_block(server, newline)
    parsed = parse_toml(candidate)
    expected = dict(before)
    expected["mcp_servers"] = dict(before.get("mcp_servers", {}), **{NAME: server})
    if parsed != expected:
        raise SetupError("Setup would alter other Codex settings. No configuration was changed.")
    return candidate.encode("utf-8")


def install(path: Path, server: dict) -> dict:
    # Update a dotfile symlink's target, retaining the user's symlink.
    path = path.expanduser().resolve()
    original = path.read_bytes() if path.exists() else b""
    candidate = merge_config(original, server)
    if candidate == original:
        return {"changed": False, "config": str(path), "backup": None}
    path.parent.mkdir(parents=True, exist_ok=True)
    backup = None
    if path.exists():
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        backup = path.with_name(path.name + ".m2ex-backup-" + stamp)
        with backup.open("xb") as f:
            os.chmod(backup, 0o600)
            f.write(original)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".m2ex-codex-", delete=False) as f:
        pending = Path(f.name)
        f.write(candidate)
    try:
        # Catch an editor or another setup changing the config while we prepared it.
        if (path.read_bytes() if path.exists() else b"") != original:
            raise SetupError("Codex config changed during setup; retry after closing its editor.")
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)
    return {"changed": True, "config": str(path), "backup": str(backup) if backup else None}


def probe(server: dict, mod: str | None = None, timeout: float = 120) -> dict:
    """Check the actual stdio process; use throwaway Studio settings, no saves."""
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "m2ex-codex-check", "version": "1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
            "name": "studio_status", "arguments": {}}},
    ]
    if mod:
        requests.append({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {
            "name": "studio_open", "arguments": {"mod": str(Path(mod).resolve())}}})
    with tempfile.TemporaryDirectory(prefix="m2ex-codex-check-") as config:
        env = dict(os.environ, **server.get("env", {}))
        env["M2EX_STUDIO_CONFIG"] = config
        try:
            proc = subprocess.run([server["command"], *server["args"]],
                                  input="".join(json.dumps(r) + "\n" for r in requests),
                                  capture_output=True, text=True, encoding="utf-8", env=env, timeout=timeout)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise SetupError(f"Studio tool server could not start: {exc}") from exc
    if proc.returncode:
        raise SetupError("Studio tool server failed: " + proc.stderr[-2500:].strip())
    try:
        replies = {r["id"]: r for r in map(json.loads, proc.stdout.splitlines())}
        info = replies[1]["result"]["serverInfo"]
        tools = replies[2]["result"]["tools"]
        status = replies[3]["result"]
        names = {t["name"] for t in tools}
        missing = EXPECTED_TOOLS - names
        if missing:
            raise ValueError("Missing Studio tools: " + ", ".join(sorted(missing)))
        if info["name"] != NAME or status.get("isError") or status["structuredContent"]["open"]:
            raise ValueError("Unexpected Studio identity, tool list or initial session status.")
        result = {"ok": True, "server": info, "tool_count": len(names), "tools": sorted(names)}
        if mod:
            opened = replies[4]["result"]
            if opened.get("isError"):
                raise ValueError(opened["content"][0]["text"])
            result["mod"] = opened["structuredContent"]
        return result
    except (KeyError, TypeError, ValueError) as exc:
        raise SetupError(f"Studio MCP check failed: {exc}") from exc


def main(argv=None, *, studio=None, check_only=False) -> int:
    parser = argparse.ArgumentParser(description="Connect local M2EX Studio to Codex desktop/CLI.")
    parser.add_argument("mod", nargs="?", help="Optional mod folder to open read-only for the check.")
    parser.add_argument("--config", type=Path, help="Codex config.toml path (default: CODEX_HOME or ~/.codex).")
    parser.add_argument("--print-config", action="store_true", help="Print the registration without installing it.")
    args = parser.parse_args(argv)
    root = Path(studio or Path(__file__).resolve().parents[2])
    server = server_config(Path(sys.executable), root,
                           Path(os.environ.get("M2EX_STUDIO_CONFIG") or root / "config"))
    try:
        if args.print_config:
            print(config_block(server), end="")
            return 0
        checked = probe(server, args.mod)
        print(f"M2EX Studio {checked['server']['version']}: {checked['tool_count']} local tools verified.")
        if args.mod:
            print("Read-only mod check:", json.dumps(checked["mod"], ensure_ascii=False))
        if check_only:
            print("Check complete. No Codex settings or mod files were changed.")
            return 0
        target = args.config or Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "config.toml"
        result = install(target, server)
        print(("Registered in " if result["changed"] else "Already registered in ") + result["config"])
        if result["backup"]:
            print("Previous configuration backed up to", result["backup"])
        print("Restart Codex and use the local m2ex-studio server's studio_status tool.")
        print("This is a separate engine session; save or close unsaved desktop Studio work before editing the same mod.")
        return 0
    except (SetupError, OSError) as exc:
        print("Codex setup:", exc, file=sys.stderr)
        return 1
