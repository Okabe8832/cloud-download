$ErrorActionPreference = 'Stop'
$projectDir = Split-Path -Parent $PSScriptRoot
$oldPythonPath = $env:PYTHONPATH
$env:PYTHONPATH = (Join-Path $projectDir 'src') + [IO.Path]::PathSeparator + $oldPythonPath
try {
    $python = $null
    foreach ($candidate in @('python', 'python3', 'py')) {
        if (Get-Command $candidate -ErrorAction SilentlyContinue) {
            & $candidate -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" 2>$null
            if ($LASTEXITCODE -eq 0) { $python = $candidate; break }
        }
    }
    if (-not $python) {
        Write-Host 'Python 3.10+ is required. Install from https://www.python.org/downloads/windows/ and rerun.'
        if ((Read-Host 'Open the official download page? [yes/no]') -eq 'yes') {
            Start-Process 'https://www.python.org/downloads/windows/'
        }
        exit 1
    }
    & $python -X utf8 -m cloud_download @args
    exit $LASTEXITCODE
} finally { $env:PYTHONPATH = $oldPythonPath }
