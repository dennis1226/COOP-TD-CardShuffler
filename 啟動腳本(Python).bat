@echo off
chcp 65001 >nul
title Alliance TD Auto Reroll v41 (Python Mode)
cd /d "%~dp0"

python --version >nul 2>&1
if %errorlevel% neq 0 (
    set "PY_CMD=py"
) else (
    set "PY_CMD=python"
)

if "%~1"=="--after-pip" goto :run_main

if exist "requirements.txt" (
    %PY_CMD% -c "import importlib.util, sys; reqs=[l.strip().split('==')[0].split('>=')[0].split('[')[0] for l in open('requirements.txt', encoding='utf-8') if l.strip() and not l.strip().startswith('#')]; mod_map={'opencv-python':'cv2'}; missing=[m for m in reqs if importlib.util.find_spec(mod_map.get(m, m)) is None]; sys.exit(1 if missing else 0)" >nul 2>&1
    if errorlevel 1 (
        echo [環境] 偵測到缺少必要套件，正在另開視窗安裝...
        start "Installing Dependencies" /wait cmd /c "%PY_CMD% -m pip install -r requirements.txt"
        echo [環境] 安裝步驟完成，正在重新啟動腳本...
        start "" "%~f0" --after-pip
        exit /b
    )
)

:run_main
%PY_CMD% -u src\main.py

echo.
pause
