# PyInstaller spec for TWIT: a folder (dist/TWIT) with two programs, for people without Python.
#   TWIT.exe   the window (no console)
#   twit.exe   the command line and the MCP server ("twit.exe mcp"), for scripts and AI clients
# Build it on Windows with packaging\build_exe.bat; run from the TWIT folder:
#   pyinstaller packaging/twit.spec --noconfirm
import os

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
# the vendored script converter is imported from its own folder at run time, so its own imports
# are invisible to the analysis: name the standard-library modules it uses
hidden += ["argparse", "dataclasses", "json", "os", "pathlib", "re", "typing", "urllib.request"]
excludes = ["PySide6.Qt3DAnimation", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
            "PySide6.QtMultimedia", "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtPdf", "tkinter"]

def analysis(script):
    return Analysis([script], pathex=[SRC], datas=datas, hiddenimports=hidden, excludes=excludes)

win = analysis(SPECPATH + "/twit_window.py")
cli = analysis(SPECPATH + "/twit_cli.py")

win_exe = EXE(PYZ(win.pure), win.scripts, [], exclude_binaries=True, name="TWIT", console=False,
              icon=None)
cli_exe = EXE(PYZ(cli.pure), cli.scripts, [], exclude_binaries=True, name="twit", console=True)

COLLECT(win_exe, win.binaries, win.datas, cli_exe, cli.binaries, cli.datas, name="TWIT")
