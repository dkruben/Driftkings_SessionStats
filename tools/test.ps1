# Runs the full test suite: Python 2.7, Python 3 and the Gameface harness. Run from any directory.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
$env:PYTHONPATH = Join-Path $root 'src\python'
$failed = @()
try {
    Write-Host '== Python 2.7'
    py -2.7 -B -m unittest discover -s tests
    if ($LASTEXITCODE -ne 0) { $failed += 'python2.7' }
    Write-Host '== Python 3'
    python -B -m unittest discover -s tests
    if ($LASTEXITCODE -ne 0) { $failed += 'python3' }
    Write-Host '== Gameface harness (Node)'
    node tests\test_hangar_harness.js
    if ($LASTEXITCODE -ne 0) { $failed += 'gameface' }
}
finally {
    Pop-Location
}
if ($failed.Count -gt 0) {
    Write-Host ('FAILED: ' + ($failed -join ', '))
    exit 1
}
Write-Host 'ALL SUITES PASSED'
