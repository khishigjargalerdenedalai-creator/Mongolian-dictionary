@echo off
cd /d "%~dp0"
start "Mongol Word Search" cmd /k python app.py
timeout /t 2 >nul
start "" "http://127.0.0.1:5050"
