Write-Host "[ObserveX] Starting Frontend Development Server on http://localhost:3000..." -ForegroundColor Cyan
Set-Location -Path "$PSScriptRoot\observe-x\frontend"
npm run dev
