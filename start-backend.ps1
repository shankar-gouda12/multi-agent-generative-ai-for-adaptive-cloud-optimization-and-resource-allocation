Write-Host "[AetherCloud] Starting FastAPI Backend on http://127.0.0.1:8000..." -ForegroundColor Cyan

$ObserveXRoot = "$PSScriptRoot\observe-x"
$BackendDir = "$PSScriptRoot\observe-x\backend"

$env:PYTHONPATH = "$ObserveXRoot;$BackendDir" + $(if ($env:PYTHONPATH) { ";$env:PYTHONPATH" } else { "" })

Set-Location -Path $BackendDir
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
