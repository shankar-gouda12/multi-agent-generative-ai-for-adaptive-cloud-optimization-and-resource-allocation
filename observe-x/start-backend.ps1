# AetherCloud Backend Launch Script
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "Starting AetherCloud FastAPI Backend on http://localhost:8000..." -ForegroundColor Cyan

$env:PYTHONPATH = "backend;."
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
