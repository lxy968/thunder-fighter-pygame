@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist "雷霆战机.exe" (
    start "" "雷霆战机.exe"
    exit /b 0
)
call run_game.bat
