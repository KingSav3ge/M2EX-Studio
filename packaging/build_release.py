"""Builds what people download: TWIT-VERSION-Setup.exe, TWIT-VERSION-Portable.zip and their SHA-256 hashes.

    python packaging/build_release.py                    everything, into dist/release
    python packaging/build_release.py --no-installer     the portable zip only; doesn't need NSIS

Run it on Windows with a Python that has PySide6-Essentials, numpy, Pillow and PyInstaller
(packaging\\build_exe.bat makes one), and NSIS 3 for the installer. Nothing is downloaded or published.
"""
from __future__ import annotations

import argparse
import hashlib
from importlib import metadata
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIST = ROOT / "dist" / "TWIT"
OUT = ROOT / "dist" / "release"
TOP = ("README.md", "CHANGELOG.md", "LICENSE.md", "NOTICE.md")
CARRIED = ("PySide6-Essentials", "shiboken6", "numpy", "Pillow", "PyInstaller")


def version() -> str:
    return re.search(r'__version__ = "([^"]+)"', (ROOT / "src/twit/__init__.py").read_text("utf-8")).group(1)


def freeze() -> None:
    subprocess.run([sys.executable, "-m", "PyInstaller", str(HERE / "twit.spec"), "--noconfirm", "--clean"], cwd=ROOT, check=True)
    for exe in ("TWIT.exe", "twit-cli.exe"):
        if not (DIST / exe).is_file():
            raise SystemExit(f"The build made no {exe}")


def licence_text(package: str) -> str:
    files = [f for f in metadata.files(package) or [] if re.search(r"licen[cs]e|copying", f.name, re.I)]
    text = [f"{'=' * 78}\n{f}\n{'=' * 78}\n{f.locate().read_text('utf-8', errors='replace')}\n"
            for f in files if ".dist-info" in str(f)]
    if not text:
        raise SystemExit(f"No licence file found for {package}")
    return "\n".join(text)


def add_documents() -> None:
    for name in TOP:
        shutil.copy2(ROOT / name, DIST / name)
    shutil.copytree(ROOT / "docs", DIST / "docs", dirs_exist_ok=True)
    folder = DIST / "licenses"
    shutil.copytree(HERE / "licenses", folder, dirs_exist_ok=True)
    shutil.copy2(Path(sys.base_prefix) / "LICENSE.txt", folder / "Python-LICENSE.txt")
    for package in ("numpy", "Pillow"):
        (folder / f"{package.lower()}-LICENSE.txt").write_text(licence_text(package), "utf-8")
    lines = ["Python " + sys.version.split()[0]] + [f"{p} {metadata.version(p)}" for p in CARRIED]
    (folder / "versions.txt").write_text("\n".join(lines) + "\n", "utf-8")


def removal_list() -> str:
    """The NSIS macro that deletes exactly what the installer put there, deepest folders last."""
    def q(p: Path) -> str:
        return '"$INSTDIR\\' + str(p.relative_to(DIST)).replace("/", "\\").replace("$", "$$") + '"'
    items = sorted(DIST.rglob("*"))
    lines = ["!macro REMOVE_FILES"] + [f"  Delete {q(p)}" for p in items if p.is_file()]
    lines += [f"  RMDir {q(p)}" for p in sorted((p for p in items if p.is_dir()), key=lambda p: -len(p.parts))]
    return "\n".join(lines + ["!macroend", ""])


def find_nsis() -> Path:
    found = shutil.which("makensis")
    places = [Path(found)] if found else []
    places += [Path(os.environ[v]) / "NSIS" / "makensis.exe" for v in ("ProgramFiles(x86)", "ProgramFiles")
               if os.environ.get(v)]
    for p in places:
        if p.is_file():
            return p
    raise SystemExit("The installer needs NSIS 3 (nsis.sourceforge.io). Without it, build with --no-installer.")


def installer(ver: str, nsis: Path) -> Path:
    out = OUT / f"TWIT-{ver}-Setup.exe"
    files = ROOT / "build" / "twit-files.nsh"
    files.parent.mkdir(exist_ok=True)
    files.write_text(removal_list(), "utf-8-sig")
    licence = ROOT / "build" / "licence-page.txt"                    # with a byte order mark, or Windows misreads its dashes
    licence.write_text((ROOT / "LICENSE.md").read_text("utf-8"), "utf-8-sig", newline="\r\n")
    size = sum(p.stat().st_size for p in DIST.rglob("*") if p.is_file()) // 1024
    subprocess.run([str(nsis), "-V2", "-WX", f"-DVERSION={ver}", f"-DDIST={DIST}", f"-DOUT={out}",
                    f"-DFILES={files}", f"-DLICENCE={licence}", f"-DSIZE={size}", str(HERE / "twit.nsi")], cwd=HERE, check=True)
    return out


def portable(ver: str) -> Path:
    out = OUT / f"TWIT-{ver}-Portable.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(DIST.rglob("*")):
            if p.is_file():
                z.write(p, f"TWIT-{ver}/{p.relative_to(DIST).as_posix()}")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--no-installer", action="store_true", help="the portable zip only")
    a = ap.parse_args(argv)
    if sys.platform != "win32":
        raise SystemExit("The release is built on Windows.")
    nsis = None if a.no_installer else find_nsis()
    ver = version()
    freeze()
    add_documents()
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    made = [portable(ver)] + ([installer(ver, nsis)] if nsis else [])
    sums = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}" for p in made]
    (OUT / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", "utf-8")
    for p, s in zip(made, sums):
        print(f"{p}  {p.stat().st_size / 1e6:.1f} MB\n  {s.split()[0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
