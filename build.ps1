$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "Building standalone ReadingMask.exe..." -ForegroundColor Cyan
python -m PyInstaller --clean --noconfirm reading_mask.spec

if (Test-Path "dist\ReadingMask.exe") {
    $sizeMb = [math]::Round((Get-Item "dist\ReadingMask.exe").Length / 1MB, 2)
    Write-Host "Build succeeded: dist\ReadingMask.exe ($sizeMb MB)" -ForegroundColor Green
} else {
    throw "Build failed: dist\ReadingMask.exe was not created."
}
