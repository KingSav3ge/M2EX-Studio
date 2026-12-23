@echo off
rem TWIT - the map editor in a web browser, served from this PC only.
rem Builds web\dist from this folder and opens it. Needs Python 3.10 or newer; nothing to install.
rem The page loads Python, NumPy and Pillow for the browser from the internet on its first visit.
setlocal
set "PY="
where py >nul 2>nul
if not errorlevel 1 (
  py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
  if not errorlevel 1 set "PY=py -3"
)
if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  echo The browser edition needs Python 3.10 or newer: install it from python.org, then try again.
  pause
  exit /b 1
)
%PY% -E -s -B "%~dp0web\build.py" --serve %*
if errorlevel 1 pause
