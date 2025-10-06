@echo off
REM Slack Clone Backend - Development Server Startup Script
REM Author: Abdullah (Abdullah007bajwa)

echo Starting Slack Clone Backend Development Server...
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
    echo Creating virtual environment...
    python -m venv venv
)

REM Activate virtual environment
echo Activating virtual environment...
call venv\Scripts\activate.bat

REM Install dependencies if needed
if not exist "venv\Lib\site-packages\fastapi" (
    echo Installing dependencies...
    pip install -r requirements.txt
    python -m prisma generate
)

REM Set environment variables
set ENVIRONMENT=development
set DEBUG=true
set LOG_LEVEL=INFO

REM Start development server
echo Starting development server...
echo Press Ctrl+C to stop the server
echo.
python run_dev.py

pause












