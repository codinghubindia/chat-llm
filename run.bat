@echo off
setlocal EnableExtensions
title People - Local Employee Analytics Chat

:: Always work from the folder containing this .bat file
cd /d "%~dp0"

set "VENV_PY=.venv\Scripts\python.exe"
set "MODEL_FILE=models\qwen2.5-1.5b-instruct-q4_k_m.gguf"

if not exist "%VENV_PY%" (
    echo [ERROR] Virtual environment not found.
    echo         Please run setup.bat first.
    echo.
    pause
    exit /b 1
)

if not exist "%MODEL_FILE%" (
    echo [ERROR] Local AI model not found.
    echo         Please run setup.bat first.
    echo.
    pause
    exit /b 1
)

echo ============================================================
echo   People - Local Employee Analytics Chat
echo   URL: http://127.0.0.1:8501
echo   Press Ctrl+C in this window to stop cleanly.
echo ============================================================
echo.

:: Launch via start.py so Ctrl+C cleanly stops the entire Streamlit process tree on Windows
"%VENV_PY%" start.py
if errorlevel 1 (
    echo.
    echo [ERROR] App exited with an error. If packages are missing, run setup.bat.
    pause
    exit /b 1
)
