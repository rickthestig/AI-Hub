$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
docker compose up -d --build --wait
if ($LASTEXITCODE -ne 0) { throw 'Docker startup failed.' }
docker compose run --rm init python deploy/init.py --show-login
if ($LASTEXITCODE -ne 0) { throw 'Unable to show login.' }
