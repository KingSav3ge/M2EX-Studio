@echo off
setlocal
rem Starts M2EX Studio with the Python that ships in the modding library.
set "PY=%~dp0..\..\Runtime\python\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" -E -s -B "%~dp0run.py" %*
if errorlevel 1 pause
