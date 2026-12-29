@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "GAMEPY=.venv\Scripts\python.exe"
if exist "%GAMEPY%" goto check
echo 首次运行将创建本地环境并联网安装 Pygame-CE。
where py >nul 2>&1
if errorlevel 1 goto usepython
py -3 -m venv .venv
if not errorlevel 1 goto check
:usepython
python -m venv .venv
if errorlevel 1 goto failed
:check
"%GAMEPY%" -c "from importlib.metadata import version; assert version('pygame-ce') == '2.5.7'" >nul 2>&1
if not errorlevel 1 goto play
"%GAMEPY%" -m pip install -r requirements-game.txt
if errorlevel 1 goto failed
:play
"%GAMEPY%" main.py
if not errorlevel 1 exit /b 0
:failed
echo 启动失败，请检查上面的信息。建议安装 Python 3.11 或 3.12，并在首次安装时连接网络。
pause
exit /b 1
