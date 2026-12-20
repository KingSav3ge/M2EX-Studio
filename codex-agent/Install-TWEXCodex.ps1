$ErrorActionPreference = 'Stop'
& (Join-Path $PSScriptRoot 'runtime\python.exe') -B (Join-Path $PSScriptRoot 'install.py') @args
exit $LASTEXITCODE
