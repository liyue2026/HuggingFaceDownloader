@echo off
setlocal EnableExtensions
chcp 65001 >nul

set "SCRIPT_DIR=%~dp0"
for %%I in ("%SCRIPT_DIR%..") do set "ROOT_DIR=%%~fI"

echo [INFO] Building standalone package with PyInstaller...
pushd "%ROOT_DIR%"
python -m PyInstaller --noconfirm --clean "%ROOT_DIR%\scripts\hf_downloader.spec"
set "EXIT_CODE=%ERRORLEVEL%"
popd

if not "%EXIT_CODE%"=="0" (
    echo [ERROR] Build failed with code %EXIT_CODE%.
    pause
    exit /b %EXIT_CODE%
)

echo [OK] Build complete: "%ROOT_DIR%\dist\HuggingFaceDownloader\HuggingFaceDownloader.exe"
exit /b 0
