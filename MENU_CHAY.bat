@echo off
chcp 65001 >nul
cd /d "%~dp0"
:menu
echo [3] Quét nhà hàng trên Google Maps
echo [6] Xuất Excel nhà hàng
echo [7] Thống kê
echo [8] Mở thư mục dữ liệu
echo [9] Đăng nhập Google Maps
echo [0] Thoát
choice /c 0123456789 /n /m "Chọn tác vụ: "
set "item=%errorlevel%"
if "%item%"=="1" exit /b
if "%item%"=="4" python run.py --scrape --restaurant --workers 2
if "%item%"=="7" python -m tools.export_excel restaurant
if "%item%"=="8" python -m tools.thong_ke
if "%item%"=="9" explorer data
if "%item%"=="10" python -m tools.login_account
if "%item%"=="2" echo Chức năng cũ đã ngừng hỗ trợ.
if "%item%"=="3" echo Chức năng cũ đã ngừng hỗ trợ.
if "%item%"=="5" echo Chức năng cũ đã ngừng hỗ trợ.
if "%item%"=="6" echo Chức năng cũ đã ngừng hỗ trợ.
pause
goto menu
