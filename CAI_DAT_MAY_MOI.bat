@echo off
chcp 65001 >nul
title CAI DAT MOI TRUONG - GIAHUY SCRAPER V2
cd /d "%~dp0"

echo =====================================================================
echo    CAI DAT THU VIEN & TRINH DUYET CHO MAY MOI (SCRAPER V2)
echo =====================================================================
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo [LOI] May nay chua cai Python hoac chua them Python vao PATH!
    echo Vui long tai Python 3.10+ tai https://www.python.org/downloads/
    echo Luu y: Nho tich chon "Add Python to PATH" khi cai dat.
    pause
    exit /b 1
)

echo [1/3] Dang nang cap pip...
python -m pip install --upgrade pip

echo.
echo [2/3] Dang cai dat cac thu vien trong requirements.txt...
python -m pip install -r "Huy_HotelScraper_new\requirements.txt"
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
echo   - De bat dau cao du lieu: nhan dup vao file START_SCRAPER.bat
echo =====================================================================
pause
