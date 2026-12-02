@echo off
title MediSave Silver Launcher
echo ============================================================
echo   Khoi dong he thong MediSave Silver (Backend + Frontend)
echo ============================================================

set ROOT_DIR=%~dp0

echo [1/3] Khoi dong FastAPI Backend (Port 8000)...
start "MediSave Silver Backend (8000)" cmd /k "cd /d "%ROOT_DIR%backend" && venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload"

echo [2/3] Khoi dong Vite + React Frontend (Port 5173)...
start "MediSave Silver Frontend (5173)" cmd /k "cd /d "%ROOT_DIR%frontend" && npm run dev -- --port 5173"

echo [3/3] Dang cho dich vu san sang va mo trinh duyet...
timeout /t 4 /nobreak > nul
start http://localhost:5173

echo Hoan tat! Cua so Backend va Frontend dang chay song song.
pause
