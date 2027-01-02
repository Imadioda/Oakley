# Windows launcher. Requires a configured WSL2 Linux distribution.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
wsl.exe --exec bash -c 'set -e; if [ ! -x .venv/bin/python ]; then bash scripts/install.sh; fi; bash scripts/start.sh'
exit $LASTEXITCODE

