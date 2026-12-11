@echo off
rem HackPilot, real event (MODE=live). Double-click, or run from cmd: run-live.bat
rem Opens 4 windows: 2 tunnels, the API, the web portal. Stop: close those windows.
setlocal
cd /d "%~dp0"
title HackPilot launcher (live)

if not exist ".env" (
  echo No .env file in %CD%. Copy .env.example to .env and fill it in first.
  goto :fail
)
if not exist "tools\cloudflared.exe" (
  echo tools\cloudflared.exe is missing: it makes the public https addresses.
  goto :fail
)
if not exist "artifacts\tunnels" mkdir "artifacts\tunnels"
del /q "artifacts\tunnels\api.log" "artifacts\tunnels\web.log" 2>nul

echo.
echo [1/6] Opening the two public addresses (Cloudflare tunnels)...
start "HackPilot tunnel - API (keep open)" /min tools\cloudflared.exe tunnel --url http://localhost:8000 --logfile artifacts\tunnels\api.log
start "HackPilot tunnel - portal (keep open)" /min tools\cloudflared.exe tunnel --url http://localhost:5173 --logfile artifacts\tunnels\web.log
for /f "usebackq delims=" %%U in (`powershell -NoProfile -ExecutionPolicy Bypass -File scripts\wait_tunnel_url.ps1 artifacts\tunnels\api.log`) do set "PUBLIC_BASE_URL=%%U"
for /f "usebackq delims=" %%U in (`powershell -NoProfile -ExecutionPolicy Bypass -File scripts\wait_tunnel_url.ps1 artifacts\tunnels\web.log`) do set "WEB_BASE_URL=%%U"
if not defined PUBLIC_BASE_URL (
  echo The API tunnel did not start. Check your internet, then run this again.
  goto :fail
)
if not defined WEB_BASE_URL (
  echo The portal tunnel did not start. Check your internet, then run this again.
  goto :fail
)
set "MODE=live"
echo     API     %PUBLIC_BASE_URL%
echo     Portal  %WEB_BASE_URL%

echo.
echo [2/6] Checking settings, Sheet and Form (read-only)...
uv run python scripts\check_live.py
if errorlevel 1 (
  echo.
  choice /M "Problems were found above. Start anyway"
  if errorlevel 2 goto :fail
)

echo.
echo [3/6] Pointing the Vapi assistant at the new API address...
uv run python scripts\configure_vapi_assistant.py --apply
if errorlevel 1 echo     Vapi was not updated: talk links may fail. Continuing.

echo.
echo [4/6] Starting the API (live, port 8000)...
start "HackPilot API - live (keep open)" cmd /k uv run python -m hackpilot

echo [5/6] Building and starting the web portal (port 5173)...
start "HackPilot portal (keep open)" /D "%~dp0web" cmd /k npm run serve

echo [6/6] Waiting for the API (it opens every Sheet tab; can take a minute)...
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\wait_http.ps1 http://127.0.0.1:8000/auth/me 240
if errorlevel 1 echo     The API is not answering: look at the "HackPilot API" window for the error.
echo     Waiting for the portal...
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\wait_http.ps1 http://localhost:5173/ 120
if errorlevel 1 echo     The portal is not answering: look at the "HackPilot portal" window.
start "" "%WEB_BASE_URL%"

echo.
echo ================================================================
echo  HackPilot is running on real data.
echo    Portal (you, judges): %WEB_BASE_URL%
echo    API (talk links):     %PUBLIC_BASE_URL%
echo  Sign in with ADMIN_EMAIL from .env.
echo.
echo  Once per run, in the Vapi dashboard: add the API address above
echo  to your public key's Allowed Origins (talk links need it).
echo  These addresses change every run; judge links sent earlier stop working.
echo.
echo  To stop: close the 4 "keep open" windows.
echo ================================================================
pause
exit /b 0

:fail
echo.
pause
exit /b 1
