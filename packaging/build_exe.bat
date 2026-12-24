@echo off
rem Builds TWIT for modders who don't have Python: dist\TWIT (TWIT.exe, the window, and twit-cli.exe, the
rem command line and MCP server), then the installer and the portable zip in dist\release.
rem Needs Python 3.10+, NSIS 3 and, the first time, the internet. It uses its own build environment in .venv-build.
rem   build_exe.bat --no-installer    without NSIS: the portable zip only
setlocal
cd /d "%~dp0.."
set "PY=py -3"
where py >nul 2>nul
if errorlevel 1 set "PY=python"
if not exist ".venv-build\Scripts\python.exe" %PY% -m venv .venv-build
if errorlevel 1 goto failed
".venv-build\Scripts\python.exe" -m pip install "PySide6-Essentials>=6.5" "numpy>=1.24" "Pillow>=9.5" "pyinstaller>=6.0"
if errorlevel 1 goto failed
".venv-build\Scripts\python.exe" packaging\build_release.py %*
if errorlevel 1 goto failed
echo.
echo Built: everything to hand out is in dist\release.
pause
exit /b 0
:failed
echo.
echo The build failed: the lines above say where.
pause
exit /b 1
