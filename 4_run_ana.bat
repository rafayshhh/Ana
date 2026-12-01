@echo off
title Ana - Launch
cd /d "%~dp0"

if not exist ".venv\Scripts\pythonw.exe" (
    echo [ERROR] Virtual environment not found. Please double-click 2_install_requirements.bat first.
    pause
    exit /b 1
)

if not exist ".env" (
    echo [WARN] No .env file found. Launching in offline mode, or run 3_setup_api_keys.bat first.
    timeout /t 3 >nul
)

start "" ".venv\Scripts\pythonw.exe" main.py
