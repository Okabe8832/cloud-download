$ErrorActionPreference = 'Stop'
& (Join-Path $PSScriptRoot 'cloud-download.ps1') setup @args
exit $LASTEXITCODE
