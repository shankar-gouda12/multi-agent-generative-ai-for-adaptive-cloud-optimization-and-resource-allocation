# ObserveX Full Stack Launch Script
Set-Location $PSScriptRoot

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "     OBSERVEX FULL-STACK OBSERVABILITY PLATFORM           " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Start Backend in separate process
Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-File", "$PSScriptRoot\start-backend.ps1"

Start-Sleep -Seconds 3

# 2. Start Frontend in separate process
Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-File", "$PSScriptRoot\start-frontend.ps1"

Start-Sleep -Seconds 2

Write-Host "`nObserveX Services Started!" -ForegroundColor Green
Write-Host "  Frontend URL: http://localhost:3000" -ForegroundColor Yellow
Write-Host "  Backend API:  http://localhost:8000/docs" -ForegroundColor Yellow
Write-Host "`nPress Ctrl+C in each terminal window to stop."
