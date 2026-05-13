@echo off
REM Windows Setup Script for Stealth Automation Tool

echo ========================================
echo   Stealth Automation Tool - Setup
echo ========================================
echo.

REM Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not installed or not in PATH
    echo Please install Python 3.10+ from https://www.python.org/
    pause
    exit /b 1
)

REM Check Node.js
node --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Node.js is not installed or not in PATH
    echo Please install Node.js from https://nodejs.org/
    pause
    exit /b 1
)

REM Setup Server
echo.
echo [1/2] Setting up Python server...
cd server
python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
deactivate
cd ..
echo Server setup complete!

REM Setup Interface
echo.
echo [2/2] Setting up Node.js interface...
cd interface
call npm install
cd ..
echo Interface setup complete!

REM Instructions
echo.
echo ========================================
echo   Setup Complete!
echo ========================================
echo.
echo Next steps:
echo   1. Copy server\.env.example to server\.env
echo   2. Edit server\.env and add provider API keys (e.g. GEMINI_API_KEY)
echo   3. Set LLM_PROFILE_1..8 in server\.env (provider/model format)
echo   4. Install OpenCode CLI: https://opencode.ai/docs
echo   5. Run: cd interface ^&^& npm run dev
echo.
pause
