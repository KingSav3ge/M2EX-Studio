"""Planning a build of REX and M2EX, and checking this machine can run it.

plan() lists the commands in order with the reason for each; it runs
nothing. The engines build with MSVC on Windows only (x64); on Linux the
M2TW Build Tool drives a Windows VM, and its launcher is what to hand the
plan to. run() carries a plan out, on Windows.

Configurations and how they are built follow docs/HOW_COMPILE.md and
build.py in the engine source: build.py selects Retail (default), Release
and Debug, plus Retail-clang; Fast and Bench exist in the solutions but
build.py can't select them, so those go to MSBuild directly, as the Build
Tool does.

method="msbuild" plans the M2TW Build Tool's own sequence instead of
build.py (from Warrior_Queen's build-guide/build-rex-m2ex.cmd and
pipeline/guest/build.ps1, commit 4f1bc8d, CC BY-NC-SA 4.0 plus source
availability): for each solution, the NvTriStrip and BaseClasses targets
first (the build-order prerequisites), then the full build, with vcpkg's
installed folder named explicitly. Modified for TWEX: planned as data and
run by run(), which finds MSBuild through vswhere when it isn't on PATH.
"""
from __future__ import annotations

import platform
import shutil
import subprocess
from pathlib import Path
from typing import List

from ..games import GAMES, GameProfile, get_game
from . import source as source_mod

CONFIGS = {
    "Fast": "No optimisation, no debug info: the quickest compile check. If it crashes, rebuild in Debug.",
    "Debug": "Daily development: full diagnostics and runtime checks.",
    "Debug-san": "ASan and UBSan with ClangCL, for memory bugs.",
    "Release": "Optimised testing, with warnings and /analyze.",
    "Bench": "Performance testing; profiler-friendly.",
    "Retail": "The shipping build: link-time code generation, signed when a certificate is present.",
    "Bench-clang": "ClangCL counterpart of Bench.",
    "Retail-clang": "ClangCL counterpart of Retail.",
}
#: what build.py takes for each configuration it can select
BUILD_PY_FLAGS = {"Retail": [], "Release": ["--release"], "Debug": ["--debug"], "Retail-clang": ["--clang"]}


def targets() -> dict:
    return {"games": [{"game": g.id, "title": g.title, "base_game": g.base_game, "build_key": g.build_key,
                       "solution": g.solution, "exe": g.exe, "data_root": g.data_root,
                       "package": g.archive, "release_dir": g.release_dir, "steam_appid": g.steam_appid,
                       "steam_folder": g.steam_folder, "mod_home": g.mod_home or "(the game folder)",
                       "start_a_mod": " ".join(g.mod_command("<mod>"))} for g in GAMES.values()],
            "configurations": CONFIGS, "platform": "x64 only",
            "shared": "runtime/ and data_shared/ go into both packages; medieval2.sln also builds the "
                      "modder tools (pack.exe, pack7z.dll) that both packages carry under tools/"}


def _games(game: str) -> List[GameProfile]:
    return list(GAMES.values()) if game in ("all", "both") else [get_game(game)]


METHODS = ("build.py", "msbuild")


def msbuild_args(root: Path, config: str) -> List[str]:
    """The Build Tool's MSBuild arguments. The vcpkg folder must end in a backslash: the projects
    build the LuaJIT include path as $(VcpkgInstalledDir)$(VcpkgTriplet)\\include\\luajit."""
    return [f"/p:Configuration={config}", "/p:Platform=x64", "/p:VcpkgManifestInstall=false",
            f"/p:VcpkgInstalledDir={str(root / 'vcpkg_installed')}\\", "/nologo", "/v:minimal",
            "/clp:ForceNoAlign", "/nr:false"]


def find_msbuild() -> str:
    """MSBuild.exe: on PATH, else where vswhere says Visual Studio put it."""
    got = shutil.which("msbuild")
    if got:
        return got
    vswhere = Path("C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe")
    if vswhere.is_file():
        r = subprocess.run([str(vswhere), "-latest", "-prerelease", "-products", "*", "-requires",
                            "Microsoft.Component.MSBuild", "-find", "MSBuild\\**\\Bin\\amd64\\MSBuild.exe"],
                           capture_output=True, text=True, errors="replace")
        lines = [l.strip() for l in r.stdout.splitlines() if l.strip()]
        if lines:
            return lines[0]
    return "msbuild"


def plan(source, game: str = "all", config: str = "Release", package: bool = False, steam: bool = False,
         first_time: bool = False, method: str = "build.py") -> dict:
    """The commands that build game (m2ex, rex or all) in config, in order. Runs nothing."""
    if config not in CONFIGS:
        raise ValueError(f"no configuration {config}; use one of {', '.join(CONFIGS)}")
    if method not in METHODS:
        raise ValueError(f"no build method {method}; use build.py or msbuild")
    root = Path(source).expanduser().resolve()
    state = source_mod.validate(root)
    games = _games(game)
    steps = []

    def step(cmd, why, cwd=root):
        steps.append({"run": cmd, "in": str(cwd), "why": why})

    if first_time or not (root / "vcpkg").is_dir():
        step(["git", "config", "core.autocrlf", "false"],
             "the repository holds files that break when line endings are converted")
        step(["cmd", "/c", "bootstrap_vcpkg.bat"], "clones vcpkg and fetches vcpkg.exe; the first build then "
             "installs the libraries in vcpkg.json (slow once, cached after)")
        for g in games:
            step(["dotnet", "restore", g.solution], f"NuGet packages for {g.solution}")
    notes = []
    if method == "msbuild":
        args = msbuild_args(root, config)
        for g in games:
            step(["msbuild", g.solution, "/t:NvTriStrip"] + args, f"{g.solution}: NvTriStrip first (build order)")
            step(["msbuild", g.solution, "/t:BaseClasses"] + args,
                 f"{g.solution}: BaseClasses next (strmbasd.lib, which the link needs)")
            step(["msbuild", g.solution, "/m"] + args, f"{g.solution}: the full {config} build")
        notes.append("The M2TW Build Tool's sequence. If the build can't open lua.hpp, the vcpkg libraries "
                     "aren't installed yet: build once with build.py (or run vcpkg install) first.")
        if package or steam:
            notes.append("This method only compiles; package or deploy with build.py, or copy the exe with "
                         "twex engine install.")
    elif config in BUILD_PY_FLAGS:
        flags = list(BUILD_PY_FLAGS[config]) + ["--build"]
        if package and config != "Retail":
            flags.append("--pack")          # Retail always packages
        if steam:
            flags.append("--steam")
        key = "all" if len(games) > 1 else games[0].build_key
        step(["py", "build.py", key] + flags,
             f"build.py builds {', '.join(g.exe for g in games)} in {config}"
             + (", packages" if package or config == "Retail" else "")
             + (" and deploys to the Steam folders" if steam else ""))
        if package or config.startswith("Retail"):
            notes.append("Packages: " + ", ".join(f"{g.archive} (from {g.release_dir}/)" for g in games)
                         + ". build.py needs 7-Zip at C:/Program Files/7-Zip/7z.exe.")
    else:
        for g in games:
            step(["msbuild", g.solution, "/m", f"/p:Configuration={config}", "/p:Platform=x64", "/nr:false"],
                 f"build.py can't select {config}, so {g.solution} goes to MSBuild directly")
        if package or steam:
            notes.append(f"build.py packages and deploys only Retail, Release and Debug; for {config} copy "
                         f"bin/<solution>/{config}/<exe> yourself, or use twex engine install.")
    outputs = [{"game": g.id, "exe": f"bin/{Path(g.solution).stem}/{config}/{g.exe}"} for g in games]
    if "strmbasd.lib" not in notes:
        notes.append("If the link fails on strmbasd.lib, build the BaseClasses project once (it is left out "
                     "of the normal build because it is slow).")
    notes.append("Build both REX and M2EX before a pull request that touches shared code: the two engines "
                 "share most of src/.")
    return {"source": str(root), "source_ok": state["ok"], "source_problems": state["problems"],
            "branch": state.get("branch"), "commit": state.get("commit"),
            "games": [g.id for g in games], "configuration": config, "method": method, "steps": steps,
            "outputs": outputs,
            "notes": notes, "can_run_here": doctor()["can_build_here"]}


def doctor() -> dict:
    """Whether this machine can build the engines, and what it lacks."""
    system = platform.system()
    tools = {}
    for name, why in (("git", "fetching the source"), ("py", "build.py (the Windows Python launcher)"),
                      ("python", "build.py"), ("msbuild", "compiling"), ("dotnet", "restoring NuGet packages"),
                      ("7z", "packaging"), ("gh", "signing in to the private engine repository")):
        tools[name] = {"path": shutil.which(name), "for": why}
    seven = Path("C:/Program Files/7-Zip/7z.exe")
    if system == "Windows" and seven.is_file():
        tools["7z"]["path"] = str(seven)
    vswhere = Path("C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe")
    missing = []
    if system != "Windows":
        missing.append("Windows: the engines build with MSVC only. On Linux, the M2TW Build Tool "
                       "(github.com/unlimited-fun-ship-it/m2tw-build-tool) drives a Windows VM for this.")
    else:
        if not tools["msbuild"]["path"] and not vswhere.is_file():
            missing.append("Visual Studio 2026 with the C++ desktop workload (MSBuild not found)")
        if not (tools["py"]["path"] or tools["python"]["path"]):
            missing.append("Python 3")
        if not tools["git"]["path"]:
            missing.append("Git")
    return {"system": system, "machine": platform.machine(), "can_build_here": not missing,
            "missing": missing, "tools": tools,
            "disk": "A clean build of both games needs roughly 80-100 GiB with the toolchain."}


def run(build_plan: dict, log=None) -> dict:
    """Carry out a plan from plan(). Windows only; stops at the first failing step."""
    d = doctor()
    if not d["can_build_here"]:
        raise ValueError("This machine can't build the engines: " + "; ".join(d["missing"]))
    if not build_plan.get("source_ok"):
        raise ValueError("The source tree isn't complete: " + "; ".join(build_plan.get("source_problems", [])))
    done = []
    msbuild = None
    for s in build_plan["steps"]:
        cmd = list(s["run"])
        if cmd and cmd[0] == "msbuild":
            msbuild = msbuild or find_msbuild()
            cmd[0] = msbuild
        proc = subprocess.run(cmd, cwd=s["in"], stdout=log, stderr=subprocess.STDOUT)
        done.append({"run": s["run"], "exit": proc.returncode})
        if proc.returncode != 0:
            return {"ok": False, "failed": s["run"], "steps": done}
    return {"ok": True, "steps": done, "outputs": build_plan["outputs"]}
