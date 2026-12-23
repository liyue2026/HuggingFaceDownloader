@echo off
setlocal EnableExtensions
chcp 65001 >nul

set "ROOT_DIR=%~dp0"
if "%ROOT_DIR:~-1%"=="\" set "ROOT_DIR=%ROOT_DIR:~0,-1%"
set "PYTHONPATH=%ROOT_DIR%\src"

set "PY_CMD="
set "PY_ARGS="
if exist "%ROOT_DIR%\.venv\Scripts\python.exe" (
    set "PY_CMD=%ROOT_DIR%\.venv\Scripts\python.exe"
) else (
    where python >nul 2>nul
    if not errorlevel 1 (
        set "PY_CMD=python"
    ) else (
        where py >nul 2>nul
        if not errorlevel 1 (
            set "PY_CMD=py"
            set "PY_ARGS=-3"
        )
    )
)

if "%PY_CMD%"=="" (
    echo [ERROR] Python 3.10+ not found. Please install Python 3.10+ first.
    pause
    exit /b 1
)

"%PY_CMD%" %PY_ARGS% -c "import PySide6, huggingface_hub, hf_xet, socksio" >nul 2>nul
if errorlevel 1 (
    echo [INFO] Installing missing packages from requirements.txt ...
    "%PY_CMD%" %PY_ARGS% -m pip install -r "%ROOT_DIR%\requirements.txt"
    if errorlevel 1 (
        echo [ERROR] Failed to install dependencies.
        pause
        exit /b 1
    )
)

echo [INFO] Launching Hugging Face Model Downloader GUI...
"%PY_CMD%" %PY_ARGS% -m hf_downloader %*
set "EXIT_CODE=%ERRORLEVEL%"
if not "%EXIT_CODE%"=="0" (
    echo [ERROR] Application exited with code %EXIT_CODE%.
    pause
)
exit /b %EXIT_CODE%
