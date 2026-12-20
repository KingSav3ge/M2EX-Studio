@echo off
rem TWEX - Total War Extended: Engine and Mod Building Tool
rem Double-click to open the window. Drop a mod folder on this file to open TWEX on that mod.
rem The first run sets up TWEX's own Python environment in .venv in this folder (needs the internet once).
rem   TWEX.bat --repair        set up again from nothing
rem   TWEX.bat --cli ARGS      the command line, for example: TWEX.bat --cli --text check "C:\path\to\mod"
rem   TWEX.bat --mcp           the MCP server, for an AI client
setlocal
set "HERE=%~dp0"
set "PY="
where py >nul 2>nul
if not errorlevel 1 (
  py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
  if not errorlevel 1 set "PY=py -3"
)
if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 (
    python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
    if not errorlevel 1 set "PY=python"
  )
)
if not defined PY goto nopython
%PY% "%HERE%launcher\twex_launch.py" %*
if errorlevel 1 (
  echo.
  echo TWEX could not start. The lines above, and twex-setup.log in this folder, say why.
  pause
  exit /b 1
)
exit /b 0

:nopython
echo TWEX needs Python 3.10 or newer, and none was found on this computer.
echo.
echo Install it from python.org (the Windows installer), then double-click TWEX.bat again.
echo In the installer, tick "Add python.exe to PATH".
echo.
choice /c YN /m "Open the Python download page now"
if errorlevel 2 exit /b 1
start "" "https://www.python.org/downloads/windows/"
exit /b 1
