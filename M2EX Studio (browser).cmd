@echo off
setlocal
rem Builds the browser edition and opens it, served from this PC only.
set "PY=%~dp0..\..\Runtime\python\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" -E -s -B "%~dp0web\build.py" --serve %*
if errorlevel 1 pause
