@echo off
echo ============================================
echo  QueryMind AI - Windows Startup Script
echo ============================================
echo.

cd /d "%~dp0backend"

if not exist ".env" (
    echo ERROR: .env file not found!
    echo Please copy .env.example to .env and add your GEMINI_API_KEY
    pause
    exit /b 1
)

echo Starting QueryMind AI server...
echo Dashboard will be available at: http://localhost:8000
echo API docs available at:          http://localhost:8000/docs
echo Press Ctrl+C to stop.
echo.

python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
pause
