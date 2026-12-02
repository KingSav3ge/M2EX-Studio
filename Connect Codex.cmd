@echo off
setlocal
rem Run from the Studio folder. Configuration uses Python directly, never this batch file.
set "STUDIO_PY=%~dp0..\..\Runtime\python\python.exe"
if not exist "%STUDIO_PY%" set "STUDIO_PY=python"
"%STUDIO_PY%" -X utf8 -E -s -B "%~dp0run.py" --setup-codex %*
set "STUDIO_RESULT=%errorlevel%"
pause
exit /b %STUDIO_RESULT%
