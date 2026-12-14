@echo off
setlocal
cd /d "%~dp0"
echo Building standalone ReadingMask.exe...
python -m PyInstaller --clean --noconfirm reading_mask.spec
if errorlevel 1 (
    echo Build failed!
    exit /b 1
)
echo Build succeeded: dist\ReadingMask.exe
endlocal
