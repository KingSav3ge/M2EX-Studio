@echo off
rem Builds dist\TWIT\TWIT.exe (the window) and dist\TWIT\twit.exe (the command line and MCP server)
rem with PyInstaller, for modders who don't have Python. Run it from anywhere; it works in the TWIT folder.
rem Needs Python 3.10+ and the internet. It uses its own build environment in .venv-build.
setlocal
cd /d "%~dp0.."
set "PY=py -3"
where py >nul 2>nul
if errorlevel 1 set "PY=python"
if not exist ".venv-build\Scripts\python.exe" %PY% -m venv .venv-build
if errorlevel 1 goto failed
".venv-build\Scripts\python.exe" -m pip install --upgrade pip
".venv-build\Scripts\python.exe" -m pip install ".[gui]" "pyinstaller>=6.0"
if errorlevel 1 goto failed
".venv-build\Scripts\python.exe" -m PyInstaller packaging\twit.spec --noconfirm --clean
if errorlevel 1 goto failed
copy /y LICENSE.md dist\TWIT\ >nul
copy /y NOTICE.md dist\TWIT\ >nul
copy /y README.md dist\TWIT\ >nul
echo.
echo Built: dist\TWIT\TWIT.exe   Zip the whole dist\TWIT folder to share it.
pause
exit /b 0
:failed
echo.
echo The build failed: the lines above say where.
pause
exit /b 1
