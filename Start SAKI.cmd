@echo off
setlocal
cd /d "%~dp0"
docker compose version >nul 2>&1
if errorlevel 1 goto :install
docker info >nul 2>&1
if errorlevel 1 goto :engine
docker compose up --build --detach --wait
if errorlevel 1 goto :failed
echo SAKI is ready at http://127.0.0.1:8000
echo To stop the app, run docker compose stop in this folder.
start "" "http://127.0.0.1:8000"
exit /b 0
:install
echo Install Docker Desktop with Compose, then reopen this launcher.
goto :failed
:engine
echo Start Docker Desktop, wait for its engine, and reopen this launcher.
:failed
pause
exit /b 1
