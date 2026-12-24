@echo off
setlocal EnableExtensions
title People - One-Time Setup

:: Always work from the folder containing this .bat file
cd /d "%~dp0"

set "PY312="
set "PY_URL=https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe"
set "PY_INSTALLER=%TEMP%\python-3.12.10-amd64.exe"
set "VENV_PY=.venv\Scripts\python.exe"
set "REQ_STAMP=.venv\installed.txt"
set "MODEL_FILE=models\qwen2.5-1.5b-instruct-q4_k_m.gguf"

echo ============================================================
echo   People - Local Employee Analytics Chat (Setup)
echo ============================================================
echo.

:: 1. Check for 64-bit Python 3.12 (install automatically if missing)
call :find_py312
if defined PY312 goto :have_py312

echo [1/5] Python 3.12 (64-bit) was not found.
echo       Downloading Python 3.12.10 (64-bit) from python.org...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-WebRequest -Uri '%PY_URL%' -OutFile '%PY_INSTALLER%' -UseBasicParsing"
if errorlevel 1 (
    echo.
    echo [ERROR] Could not download Python 3.12.10.
    echo         Please download and install it manually from:
    echo         %PY_URL%
    goto :fail
)

echo       Installing Python 3.12.10 (please wait)...
"%PY_INSTALLER%" /passive InstallAllUsers=0 PrependPath=1 Include_launcher=1
if errorlevel 1 (
    echo.
    echo [ERROR] Python 3.12.10 installation failed or was cancelled.
    goto :fail
)
del "%PY_INSTALLER%" >nul 2>&1

call :find_py312
if not defined PY312 (
    echo.
    echo [ERROR] Python 3.12 was installed, but could not be located yet.
    echo         Close this window and run setup.bat again.
    goto :fail
)

:have_py312
echo [1/5] Found Python 3.12 (64-bit):
%PY312% --version
echo.

:: 2. Create virtual environment (.venv) if missing
if not exist "%VENV_PY%" (
    echo [2/5] Creating virtual environment (.venv)...
    %PY312% -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment.
        goto :fail
    )
) else (
    echo [2/5] Virtual environment (.venv) already exists.
)
echo.

:: 3. Upgrade pip and install requirements.txt
echo [3/5] Upgrading pip and installing dependencies...
"%VENV_PY%" -m pip install --upgrade pip
if errorlevel 1 (
    echo [ERROR] Failed to upgrade pip.
    goto :fail
)
"%VENV_PY%" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Failed to install packages from requirements.txt.
    echo         If a DLL or runtime error occurred, install the x64 Microsoft Visual C++ Redistributable.
    goto :fail
)
:: Write stamp using Python so line endings match start.py exactly
"%VENV_PY%" -c "from pathlib import Path; Path(r'.venv\installed.txt').write_text(Path('requirements.txt').read_text())"
echo.

:: 4. Download and verify the local Qwen2.5 1.5B GGUF model
if not exist "%MODEL_FILE%" (
    echo [4/5] Downloading local AI model (~1.12 GB, one-time setup)...
) else (
    echo [4/5] Verifying local AI model...
)
"%VENV_PY%" download_model.py
if errorlevel 1 (
    echo [ERROR] Model download or verification failed. Re-run setup.bat to retry.
    goto :fail
)
echo.

:: 5. Initialize/verify the local SQLite demo database (500 employees)
echo [5/5] Initializing local demo database...
"%VENV_PY%" -c "from directory import open_demo; e = open_demo(); e.dispose(); print('Database ready (demo.db).')"
if errorlevel 1 (
    echo [ERROR] Failed to initialize demo.db.
    goto :fail
)
echo.

echo ============================================================
echo   Setup complete!
echo   Double-click run.bat anytime to start the app.
echo ============================================================
echo.
pause
exit /b 0

:: ------------------------------------------------------------
:: Helper: locate a working 64-bit Python 3.12 executable
:: ------------------------------------------------------------
:find_py312
set "PY312="

py -3.12 -c "import sys; sys.exit(0 if sys.version_info[:2]==(3,12) and sys.maxsize>2**32 else 1)" >nul 2>&1
if not errorlevel 1 (
    set "PY312=py -3.12"
    goto :eof
)

python -c "import sys; sys.exit(0 if sys.version_info[:2]==(3,12) and sys.maxsize>2**32 else 1)" >nul 2>&1
if not errorlevel 1 (
    set "PY312=python"
    goto :eof
)

set "CANDIDATE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if exist "%CANDIDATE%" call :check_candidate "%CANDIDATE%"
if defined PY312 goto :eof

set "CANDIDATE=C:\Program Files\Python312\python.exe"
if exist "%CANDIDATE%" call :check_candidate "%CANDIDATE%"
goto :eof

:check_candidate
"%~1" -c "import sys; sys.exit(0 if sys.version_info[:2]==(3,12) and sys.maxsize>2**32 else 1)" >nul 2>&1
if not errorlevel 1 set "PY312="%~1""
goto :eof

:fail
echo.
pause
exit /b 1
