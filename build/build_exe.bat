@echo off
chcp 65001 >nul
title Build Single EXE at Root (Modular v41)
cd /d "%~dp0"

set "ROOT_DIR=D:\Github\COOP-TD-CardShuffler"
set "BUILD_DIR=%ROOT_DIR%\build"
set "DIST_TMP=%BUILD_DIR%\dist_tmp"
set "WORK_TMP=%BUILD_DIR%\work_tmp"
set "ENTRY_PY=%ROOT_DIR%\src\main.py"

python --version >nul 2>&1
if %errorlevel% neq 0 (
    set PY_CMD=py
) else (
    set PY_CMD=python
)

echo [1/3] Checking PyInstaller...
%PY_CMD% -m pip show pyinstaller >nul 2>&1
if %errorlevel% neq 0 (
    %PY_CMD% -m pip install pyinstaller
)

echo [2/3] Building single AllianceTD_AutoReroll.exe...
%PY_CMD% -m PyInstaller --noconfirm --onefile --paths "%ROOT_DIR%" --distpath "%DIST_TMP%" --workpath "%WORK_TMP%" --specpath "%WORK_TMP%" --hidden-import=easyocr --collect-all torch --collect-all torchvision --collect-all easyocr --name "AllianceTD_AutoReroll" "%ENTRY_PY%"

if exist "%DIST_TMP%\AllianceTD_AutoReroll.exe" (
    move /y "%DIST_TMP%\AllianceTD_AutoReroll.exe" "%ROOT_DIR%\AllianceTD_AutoReroll.exe" >nul
)

echo [3/3] Done!
echo ====================================================================
echo   [DONE] Single EXE ready: %ROOT_DIR%\AllianceTD_AutoReroll.exe
echo   Config file: %ROOT_DIR%\config\settings.json
echo ====================================================================
pause
