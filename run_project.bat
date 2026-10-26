@echo off
title WellNexa AI Launcher
echo ==================================================
echo         WellNexa AI - Starting System
echo ==================================================
cd /d "%~dp0"

echo.
echo [1/3] Starting FastAPI Backend on http://127.0.0.1:8002 ...
start "WellNexa Backend API" cmd /k "cd /d backend && set DEBUG=false && python -m uvicorn app.main:app --host 127.0.0.1 --port 8002 --reload"

echo.
echo [2/3] Starting reminder and notification worker ...
start "WellNexa Worker" cmd /k "cd /d backend && set DEBUG=false && python -m app.worker"

echo.
echo [3/3] Starting Next.js product app on http://localhost:3000 ...
start "WellNexa Next.js" cmd /k "cd /d frontend && set API_ORIGIN=http://127.0.0.1:8002 && npm run dev"

echo.
echo ==================================================
echo All services launched!
echo - Next.js:      http://localhost:3000
echo - Swagger Docs: http://127.0.0.1:8002/docs
echo ==================================================
pause
