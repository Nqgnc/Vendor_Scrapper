@echo off
chcp 65001 >nul
title CAI DAT MOI TRUONG - GIAHUY SCRAPER V2
cd /d "%~dp0"

echo =====================================================================
echo    CAI DAT THU VIEN & TRINH DUYET CHO MAY MOI (SCRAPER V2)
echo =====================================================================
echo.

python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
if errorlevel 1 (
    echo [LOI] May nay chua cai Python 3.10+ hoac chua them Python vao PATH!
    echo Vui long tai Python 3.10+ tai https://www.python.org/downloads/
    echo Luu y: Nho tich chon "Add Python to PATH" khi cai dat.
    pause
    exit /b 1
)

echo [1/3] Dang kiem tra pip...
python -m pip --version >nul 2>&1
if errorlevel 1 (
    echo     pip chua san sang, dang khoi phuc bang ensurepip...
    python -m ensurepip --upgrade
    if errorlevel 1 (
        echo [LOI] Khong the khoi tao pip! Hay thu chay lai voi quyen Administrator.
        pause
        exit /b 1
    )
)

echo.
echo [2/3] Dang cai dat cac thu vien trong requirements.txt...
if not exist "requirements.txt" (
    echo [LOI] Khong tim thay file requirements.txt trong thu muc hien tai!
    pause
    exit /b 1
)
python -m pip install -r "requirements.txt"
if errorlevel 1 (
    echo [LOI] Cai dat thu vien that bai. Vui long kiem tra ket noi mang!
    pause
    exit /b 1
)

echo.
echo [3/3] Dang tai trinh duyet Chromium cho Playwright...
python -m playwright install chromium
if errorlevel 1 (
    echo [LOI] Tai Chromium that bai!
    pause
    exit /b 1
)

echo.
echo =====================================================================
echo   [HOAN TAT] May da san sang chay!
echo   - Neu muon dang nhap Google Maps: chay "python login_account.py"
echo   - De bat dau cao du lieu: nhan dup vao MENU_CHAY.bat (hoac START_SCRAPER.bat)
echo =====================================================================
pause
