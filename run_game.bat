@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo [错误] 尚未创建 Python 环境，请先运行 build_windows.ps1。
    pause
    exit /b 1
)
".venv\Scripts\python.exe" main.py
