"""Build the Windows bundle of the TWEX Agent for Codex.

    python codex-agent/build_bundle.py RUNTIME OUT.zip [--rev HEAD]

RUNTIME is a Windows x64 Python 3.12 folder (python.exe, its Lib, and NumPy and
Pillow in Lib/site-packages); it is copied into runtime/. TWEX itself goes into
TWEX/ from `git archive` of the given revision, so the bundle holds committed
source only. The generated Codex files must be current (sync.py --check).
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
NAME = "TWEX-Codex-1.7.1"
# Repository-only files that stay out of the bundle.
SKIP = {"sync.py", "build_bundle.py", "templates"}


def _git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(REPO), *args], check=True, capture_output=True).stdout


def adapter_files():
    for p in sorted(HERE.rglob("*")):
        rel = p.relative_to(HERE)
        if p.is_file() and rel.parts[0] not in SKIP and "__pycache__" not in rel.parts:
            yield p, rel.as_posix()


def build(runtime: Path, out: Path, rev: str = "HEAD") -> dict:
    sys.path.insert(0, str(HERE))
    import sync
    if sync.stale():
        raise SystemExit("The Codex files are out of date: run python codex-agent/sync.py")
    if not (runtime / "python.exe").is_file():
        raise SystemExit(f"No python.exe in {runtime}")
    commit = _git("rev-parse", rev).decode().strip()
    source = _git("archive", "--format=tar", commit)
    counts = {"adapter": 0, "twex": 0, "runtime": 0}
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p, rel in adapter_files():
            z.write(p, f"{NAME}/{rel}")
            counts["adapter"] += 1
        with tarfile.open(fileobj=io.BytesIO(source)) as tar:
            for m in tar.getmembers():
                if m.isfile() and not m.name.startswith("codex-agent/"):
                    z.writestr(f"{NAME}/TWEX/{m.name}", tar.extractfile(m).read())
                    counts["twex"] += 1
        for p in sorted(runtime.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                z.write(p, f"{NAME}/runtime/{p.relative_to(runtime).as_posix()}")
                counts["runtime"] += 1
        hashes = {"TWEX source": {"repository": "https://github.com/KingSav3ge/TWEX-EMBT",
                                  "commit": commit,
                                  "git archive (tar) sha256": hashlib.sha256(source).hexdigest()}}
        z.writestr(f"{NAME}/SOURCE-SHA256.json", json.dumps(hashes, indent=2) + "\n")
    return {"out": str(out), "commit": commit, "files": counts}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("runtime", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--rev", default="HEAD")
    a = ap.parse_args(argv)
    print(json.dumps(build(a.runtime, a.out, a.rev), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
