# ObserveX Frontend Launch Script
$ErrorActionPreference = "Stop"
Set-Location "$PSScriptRoot\frontend"

Write-Host "Starting ObserveX Vite React Frontend on http://localhost:3000..." -ForegroundColor Cyan

npm run dev -- --host 0.0.0.0 --port 3000
