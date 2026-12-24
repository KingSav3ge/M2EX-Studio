# PyInstaller spec for TWIT: a folder (dist/TWIT) with two programs, for people without Python.
#   TWIT.exe       the window (no console)
#   twit-cli.exe   the command line and the MCP server ("twit-cli.exe mcp"), for scripts and AI clients
#                  (not twit.exe: Windows ignores case, so that is TWIT.exe's own name)
# packaging/build_release.py runs it (packaging\build_exe.bat sets that up); by hand, from the TWIT folder:
#   pyinstaller packaging/twit.spec --noconfirm
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
SRC = os.path.join(ROOT, "src")
PKG = os.path.join(SRC, "twit")

# twit's own files, read from the source tree, so the spec works whether or not twit is installed
datas, hidden = [], []
for folder, _dirs, files in os.walk(PKG):
    rel = os.path.relpath(folder, SRC)
    if "__pycache__" in rel:
        continue
    for f in files:
        full = os.path.join(folder, f)
        # the vendored converter and the TWIT Agent's hook and self-test are files to ship, not modules
        if f.endswith(".py") and not {"vendor", "twit-agent"} & set(rel.split(os.sep)):
            mod = os.path.splitext(os.path.join(rel, f))[0].replace(os.sep, ".")
            hidden.append(mod[: -len(".__init__")] if mod.endswith(".__init__") else mod)
        elif not f.endswith((".pyc", ".pyo")):
            datas.append((full, rel))            # agents, vocab, API file, licences, the vendored converter
# the vendored files, and the agent's guard and self-test, are read at run time, so their own imports
# are invisible to the analysis: name the standard-library modules they use
hidden += ["argparse", "base64", "binascii", "dataclasses", "datetime", "hashlib", "json", "os", "pathlib", "re", "secrets",
           "shutil", "subprocess", "tempfile", "textwrap", "time", "typing", "urllib.request", "xml.etree.ElementTree"]
excludes = ["PySide6.Qt3DAnimation", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
            "PySide6.QtMultimedia", "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtPdf", "tkinter"]

def analysis(script):
    return Analysis([script], pathex=[SRC], datas=datas, hiddenimports=hidden, excludes=excludes)

version = re.search(r'__version__ = "([^"]+)"', open(os.path.join(PKG, "__init__.py"), encoding="utf-8").read()).group(1)

def details(what, file):
    """The Details page of the program's Windows properties."""
    if sys.platform != "win32":
        return None
    from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                     VarFileInfo, VarStruct, VSVersionInfo)
    four = tuple(int(n) for n in version.split("."))[:3] + (0,)
    return VSVersionInfo(ffi=FixedFileInfo(filevers=four, prodvers=four), kids=[
        StringFileInfo([StringTable("040904B0", [
            StringStruct("CompanyName", "T!DEMarch Studios"), StringStruct("FileDescription", what),
            StringStruct("FileVersion", version), StringStruct("ProductVersion", version),
            StringStruct("ProductName", "TWIT"), StringStruct("OriginalFilename", file),
            StringStruct("LegalCopyright", "See LICENSE.md and NOTICE.md")])]),
        VarFileInfo([VarStruct("Translation", [0x0409, 1200])])])

ICON = os.path.join(PKG, "gui", "twit.ico") if sys.platform == "win32" else None
win = analysis(SPECPATH + "/twit_window.py")
cli = analysis(SPECPATH + "/twit_cli.py")

win_exe = EXE(PYZ(win.pure), win.scripts, [], exclude_binaries=True, name="TWIT", console=False,
              icon=ICON, version=details("TWIT", "TWIT.exe"))
cli_exe = EXE(PYZ(cli.pure), cli.scripts, [], exclude_binaries=True, name="twit-cli", console=True,
              icon=ICON, version=details("TWIT command line", "twit-cli.exe"))

COLLECT(win_exe, win.binaries, win.datas, cli_exe, cli.binaries, cli.datas, name="TWIT")
