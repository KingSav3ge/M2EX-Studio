@echo off
rem TWIT - Total War Interactive Tool: Engine and Mod Tool
rem Double-click to open the window. Drop a mod folder on this file to open TWIT on that mod.
rem The first run sets up TWIT's own Python environment in .venv in this folder (needs the internet once).
rem   TWIT.bat --repair        set up again from nothing
rem   TWIT.bat --cli ARGS      the command line, for example: TWIT.bat --cli --text check "C:\path\to\mod"
rem   TWIT.bat --mcp           the MCP server, for an AI client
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
%PY% "%HERE%launcher\twit_launch.py" %*
if errorlevel 1 (
  echo.
  echo TWIT could not start. The lines above, and twit-setup.log in this folder, say why.
  pause
  exit /b 1
)
exit /b 0

:nopython
echo TWIT needs Python 3.10 or newer, and none was found on this computer.
echo.
echo Install it from python.org (the Windows installer), then double-click TWIT.bat again.
echo In the installer, tick "Add python.exe to PATH".
echo.
choice /c YN /m "Open the Python download page now"
if errorlevel 2 exit /b 1
start "" "https://www.python.org/downloads/windows/"
exit /b 1
