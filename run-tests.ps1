Write-Host "[ObserveX] Running Automated Test Suite..." -ForegroundColor Cyan
python -m pytest "$PSScriptRoot\observe-x\tests\test_backend.py" -v
