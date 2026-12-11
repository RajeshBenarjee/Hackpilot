@echo off
rem HackPilot on synthetic data (MODE=fake): no accounts, nothing saved, nobody contacted.
rem Opens 2 windows: the API and the web portal. Stop: close those windows.
setlocal
cd /d "%~dp0"
title HackPilot launcher (fake)
set "MODE=fake"

echo Starting the API (fake data, port 8000)...
start "HackPilot API - fake (keep open)" cmd /k uv run python -m hackpilot
echo Starting the web portal (port 5173)...
start "HackPilot portal - fake (keep open)" /D "%~dp0web" cmd /k npm run dev
echo Waiting for the API and the portal...
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\wait_http.ps1 http://127.0.0.1:8000/auth/me 120
if errorlevel 1 echo     The API is not answering: look at the "HackPilot API" window for the error.
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\wait_http.ps1 http://localhost:5173/ 60
start "" "http://localhost:5173"

echo.
echo ================================================================
echo  Demo sign-ins (password: hackpilot)
echo    admin@example.org          everything
echo    coord1@example.org ...6    one station's arrivals and pickups
echo    judge01@example.org ...12  the judge portal
echo  First: Registrations, then "Pull new sign-ups".
echo  To stop: close the 2 "keep open" windows.
echo ================================================================
pause
