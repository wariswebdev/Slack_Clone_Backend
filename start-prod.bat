@echo off
REM Slack Clone Backend - Production Server Startup Script
REM Author: Abdullah (Abdullah007bajwa)

echo Starting Slack Clone Backend Production Server...
echo ================================================

REM Check if Python is available
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not installed or not in PATH
    echo Please install Python 3.8+ and try again
    pause
    exit /b 1
)

REM Check if virtual environment exists
if not exist "venv\" (
    echo ERROR: Virtual environment not found
    echo Please run setup first: python scripts/setup_database.py
    pause
    exit /b 1
)

REM Activate virtual environment
echo Activating virtual environment...
call venv\Scripts\activate.bat

REM Set environment variables for production
set ENVIRONMENT=production
set DEBUG=false
set LOG_LEVEL=ERROR

REM Start production server
echo Starting production server...
echo Press Ctrl+C to stop the server
echo.
python run_prod.py

pause












