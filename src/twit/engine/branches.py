"""Engine branches, and building on a Windows machine from another computer.

The M2TW Build Tool (Warrior_Queen; https://github.com/unlimited-fun-ship-it/m2tw-build-tool at commit
4f1bc8d, CC BY-NC-SA 4.0 plus source availability) keeps engine work on branches in a bare "branch
repository": `m2tw-latest-build --create-branch NAME --from origin/2022`, `--branch NAME` to build one,
and its Modding tab commits generated engine additions to such a branch. Its Linux pipeline builds on a
Windows 11 virtual machine: it bundles the source on the host, sends it to the guest over SSH, builds
there with Visual Studio, and copies the packages back, checking their SHA-256.

TWIT restates both as plans of commands, written for TWIT in Python from the Build Tool's launcher,
pipeline/RUNBOOK.md, pipeline/rex-build.sh and pipeline/guest/build.ps1:

  branches   list the branches of a branch repository (bare) or a checkout; make the branch
             repository from a checkout or URL (git clone --bare); make a branch from a ref; check a
             branch out into its own folder (git worktree add) so `twit engine build` can build it.
  remote     build a branch on a Windows machine you reach over SSH (a VM or another PC): git bundle
             the branch, copy it over, unpack it there, run build.py (or the Build Tool's MSBuild
             steps through TWIT on that machine), copy REX.7z / M2EX.7z back and check them.

Every step is shown first; with run they are carried out one after another, stopping at the first
that fails. TWIT never pushes, never starts or makes a virtual machine (the Build Tool leaves that to
the user too: its VM-SETUP.md), and keeps nothing secret: SSH uses your own keys and config.
Not yet run against a real Windows machine by this project.
"""
from __future__ import annotations

from pathlib import Path
import shlex
import shutil
import subprocess
from typing import List, Optional

VALID_CONFIGS = ("Fast", "Debug", "Release", "Bench", "Retail")


class BranchError(ValueError):
    pass


def _git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    if shutil.which("git") is None:
        raise BranchError("git is not installed or not on PATH")
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace",                  # git speaks UTF-8; Windows' default is its code page
                       stdin=subprocess.DEVNULL, timeout=120,
                       env={**__import__("os").environ, "GIT_TERMINAL_PROMPT": "0"})
    if check and p.returncode != 0:
        raise BranchError(f"git {' '.join(args[:2])}: {(p.stderr or p.stdout).strip()}")
    return p


def status(repo) -> dict:
    repo = Path(repo)
    if not repo.exists():
        return {"repo": str(repo), "exists": False,
                "note": "No repository here yet: twit engine branch-repo REPO --from SOURCE makes one."}
    bare = _git(repo, "rev-parse", "--is-bare-repository", check=False).stdout.strip() == "true"
    heads = _git(repo, "for-each-ref", "--format=%(refname:short)\t%(objectname:short)\t%(committerdate:short)",
                 "refs/heads").stdout.splitlines()
    remotes = _git(repo, "for-each-ref", "--format=%(refname:short)", "refs/remotes").stdout.split()
    trees = []
    cur = None
    for line in _git(repo, "worktree", "list", "--porcelain").stdout.splitlines():
        if line.startswith("worktree "):
            cur = {"path": line[9:]}
            trees.append(cur)
        elif line.startswith("branch ") and cur is not None:
            cur["branch"] = line[7:].replace("refs/heads/", "")
    origin = _git(repo, "remote", "get-url", "origin", check=False).stdout.strip()
    return {"repo": str(repo), "exists": True, "bare": bare, "origin": origin or None,
            "branches": [dict(zip(("name", "commit", "date"), h.split("\t"))) for h in heads],
            "remote_branches": remotes, "worktrees": trees,
            "note": "" if bare else "Not a bare repository: the Build Tool's engine additions (twit engine mod "
                                    "add/insert) need the bare branch repository; plain branches and builds work."}


def _run_steps(steps: List[dict], run: bool) -> dict:
    out = {"steps": steps, "ran": run}
    if not run:
        out["note"] = "A plan: nothing was run. Run it again with run to carry it out."
        return out
    for s in steps:
        p = subprocess.run(s["argv"], capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL,
                           timeout=s.get("timeout", 3600), cwd=s.get("cwd"))
        s["exit"] = p.returncode
        s["output"] = (p.stdout + p.stderr)[-2000:]
        if p.returncode != 0:
            out["failed_at"] = s["why"]
            break
    out["ok"] = "failed_at" not in out
    return out


def _step(argv: List[str], why: str, **kw) -> dict:
    return {"argv": argv, "command": " ".join(shlex.quote(a) for a in argv), "why": why, **kw}


def make_repo(repo, source: str, run: bool = False) -> dict:
    """The bare branch repository, cloned from an engine checkout or its URL."""
    repo = Path(repo)
    if repo.exists() and any(repo.iterdir()):
        raise BranchError(f"{repo} already exists and isn't empty")
    steps = [_step(["git", "clone", "--bare", "--no-tags", source, str(repo)],
                   "make the bare branch repository the engine additions are committed to")]
    return _run_steps(steps, run)


def make_branch(repo, name: str, start: str = "origin/2022", run: bool = False) -> dict:
    repo = Path(repo)
    if _git(repo, "check-ref-format", "--branch", name, check=False).returncode != 0:
        raise BranchError(f"{name!r} isn't a valid branch name")
    if _git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{name}", check=False).returncode == 0:
        raise BranchError(f"{name} already exists")
    ref = start
    if _git(repo, "rev-parse", "--verify", "--quiet", f"{start}^{{commit}}", check=False).returncode != 0:
        alt = start.split("/", 1)[-1]
        if _git(repo, "rev-parse", "--verify", "--quiet", f"{alt}^{{commit}}", check=False).returncode == 0:
            ref = alt
        else:
            raise BranchError(f"{start} isn't a branch or commit in {repo}")
    return _run_steps([_step(["git", "-C", str(repo), "branch", name, ref], f"start {name} from {ref}")], run)


def checkout(repo, branch: str, dest, run: bool = False) -> dict:
    """A folder with the branch checked out (a git worktree), ready for twit engine build."""
    dest = Path(dest)
    if dest.exists() and any(dest.iterdir()):
        raise BranchError(f"{dest} already exists and isn't empty")
    out = _run_steps([_step(["git", "-C", str(repo), "worktree", "add", str(dest), branch],
                            f"check {branch} out into {dest}")], run)
    out["then"] = f"twit engine build {dest} --game all --config Release"
    return out


def remote_build(source, host: str, branch: str = "", config: str = "Release", game: str = "all",
                 remote_dir: str = "C:/twit-build", out=None, port: Optional[int] = None,
                 method: str = "build.py", run: bool = False) -> dict:
    """Build on a Windows machine reached over SSH (user@host, or a Host from your ssh config)."""
    if config not in VALID_CONFIGS:
        raise BranchError(f"config is one of {', '.join(VALID_CONFIGS)}")
    if game not in ("all", "m2ex", "rex"):
        raise BranchError("game is all, m2ex or rex")
    if method not in ("build.py", "msbuild"):
        raise BranchError("method is build.py or msbuild")
    if not host or host.startswith("-") or any(c in host for c in " ;&|`$"):
        raise BranchError("give the machine as user@host or an ssh config name")
    source = Path(source)
    ref = branch or _git(source, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    commit = _git(source, "rev-parse", "--short=9", ref).stdout.strip()
    out = Path(out) if out else Path.cwd() / f"twit-remote-{commit}"
    bundle = out / f"m2tw-{commit}.bundle"
    ssh = ["ssh"] + (["-p", str(port)] if port else []) + ["-o", "BatchMode=yes", host]
    scp = ["scp"] + (["-P", str(port)] if port else []) + ["-o", "BatchMode=yes"]
    rd = remote_dir.rstrip("/\\")
    games = ["m2ex", "rex"] if game == "all" else [game]
    pkgs = {"m2ex": "M2EX", "rex": "REX"}
    from .build import BUILD_PY_FLAGS
    if method == "build.py":
        if config not in BUILD_PY_FLAGS:
            raise BranchError(f"build.py can't select {config}: use --method msbuild (it compiles; it doesn't package)")
        key = "all" if game == "all" else {"m2ex": "m2", "rex": "rtw"}[game]
        flags = " ".join(BUILD_PY_FLAGS[config] + ["--build", "--pack"])
        build = f"cd {rd}/src && py build.py {key} {flags}"
    else:
        build = f"cd {rd}/src && twit engine build . --game {game} --config {config} --method msbuild --run"
    steps = [
        _step(["mkdir", "-p", str(out)], "a local folder for the bundle and the packages"),
        _step(["git", "-C", str(source), "bundle", "create", str(bundle), ref],
              f"bundle {ref} ({commit}) so the Windows machine needs no GitHub access"),
        _step(ssh + [f"mkdir {rd} 2>NUL & exit 0"], "make the build folder there (cmd.exe)"),
        _step(scp + [str(bundle), f"{host}:{rd}/source.bundle"], "copy the bundle over"),
        _step(ssh + [f"cd {rd} && (if exist src rmdir /s /q src) && git clone -q source.bundle src && "
                     f"cd src && git checkout -q {commit}"], "unpack the source there"),
        _step(ssh + [build], f"build {', '.join(pkgs[g] for g in games)} {config} with "
                             f"{'build.py' if method == 'build.py' else 'MSBuild through TWIT'} (Visual Studio)",
              timeout=4 * 3600),
    ]
    for g in games if method == "build.py" else []:
        steps.append(_step(scp + [f"{host}:{rd}/src/{pkgs[g]}.7z", str(out / f"{pkgs[g]}-{config}.7z")],
                           f"copy {pkgs[g]}.7z (build.py's package) back"))
    res = _run_steps(steps, run)
    res.update({"branch": ref, "commit": commit, "host": host, "out": str(out),
                "packages": [str(out / f"{pkgs[g]}-{config}.7z") for g in games] if method == "build.py" else [],
                "needs": ["SSH to the Windows machine with your key (the Build Tool's guest scripts "
                          "bootstrap-ssh.ps1 and harden-ssh.ps1 set that up)",
                          "git, Python and Visual Studio with the C++ workload on that machine "
                          "(twit engine doctor there says what is missing)",
                          "for --method msbuild, TWIT installed there too"],
                "then": "twit engine install PACKAGE GAME_FOLDER --save, after checking the packages"})
    if run and res.get("ok"):
        import hashlib
        res["sha256"] = {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in res["packages"]
                         if Path(p).is_file()}
    return res


def vm_check() -> dict:
    """Which virtual machine managers and SSH tools this computer has (the Build Tool's VM check, read only)."""
    tools = {"VirtualBox": "VBoxManage", "VMware": "vmrun", "KVM/libvirt": "virsh", "GNOME Boxes": "gnome-boxes",
             "Hyper-V": "vmconnect", "ssh": "ssh", "scp": "scp", "git": "git"}
    found = {k: shutil.which(v) for k, v in tools.items()}
    return {"found": {k: v for k, v in found.items() if v}, "missing": [k for k, v in found.items() if not v],
            "note": "TWIT never makes or starts a virtual machine. The Build Tool's launcher/VM-SETUP.md describes "
                    "a Windows 11 build machine (about 80 to 100 GiB of disk); once it answers over SSH, "
                    "twit engine remote-build builds on it."}
