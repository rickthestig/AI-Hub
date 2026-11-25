$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (Get-Command py -ErrorAction SilentlyContinue) { & py -3 update.py @args } else { & python update.py @args }
exit $LASTEXITCODE
