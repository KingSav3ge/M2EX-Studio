@echo off
setlocal
set "STUDIO_PY=%~dp0..\..\Runtime\python\python.exe"
if not exist "%STUDIO_PY%" set "STUDIO_PY=python"
"%STUDIO_PY%" -X utf8 -E -s -B "%~dp0run.py" --check-codex %*
set "STUDIO_RESULT=%errorlevel%"
pause
exit /b %STUDIO_RESULT%
