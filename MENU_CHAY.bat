@echo off
chcp 65001 >nul
title HE THONG CAO DU LIEU GOOGLE MAPS - HOTEL & RESTAURANT
cd /d "%~dp0"

:MENU
cls
echo =====================================================================
echo    🚀 HỆ THỐNG CÀO DỮ LIỆU GOOGLE MAPS & THU HOẠCH CONTACT (v2.0)
echo =====================================================================
echo    Cấu hình máy: Core i5-11400H ^| RAM 8GB - Đề xuất: 2 Workers
echo ---------------------------------------------------------------------
echo.
echo    [1] Quét GOOGLE MAPS Khách sạn (Hotel)      --^> data.json
echo    [2] Cào EMAIL & MXH cho Khách sạn           --^> Cập nhật data.json
echo.
echo    [3] Quét GOOGLE MAPS Nhà hàng (Restaurant)  --^> data_restaurants.json
echo        (Tự động tiếp tục từ 10.400+ link đang quét dở)
echo    [4] Cào EMAIL & MXH cho Nhà hàng            --^> Cập nhật data_restaurants.json
echo.
echo    [5] Làm sạch, lọc trùng & xóa rác ngoại tỉnh (clean_data.py)
echo    [6] Xuất dữ liệu ra file Excel (.xlsx) để xem và sử dụng
echo    [7] Xem thống kê tổng quan tiến độ & dữ liệu
echo    [8] Mở thư mục chứa dữ liệu trên máy tính
echo    [9] Đăng nhập / Kích hoạt tài khoản Google (Tăng hiệu quả cào Maps)
echo.
echo    [0] Thoát
echo =====================================================================
set /p choice="Nhập lựa chọn của bạn [0-9]: "

if "%choice%"=="1" goto SCRAPE_HOTEL
if "%choice%"=="2" goto HARVEST_HOTEL
if "%choice%"=="3" goto SCRAPE_RESTAURANT
if "%choice%"=="4" goto HARVEST_RESTAURANT
if "%choice%"=="5" goto CLEAN
if "%choice%"=="6" goto EXPORT_EXCEL
if "%choice%"=="7" goto STATS
if "%choice%"=="8" goto OPEN_DIR
if "%choice%"=="9" goto LOGIN_ACCOUNT
if "%choice%"=="0" goto EXIT
goto MENU

:SCRAPE_HOTEL
cls
echo =====================================================================
echo  ĐANG CHẠY CÀO GOOGLE MAPS KHÁCH SẠN (2 WORKERS SONG SONG)...
echo  (Nhấn Ctrl+C bất kỳ lúc nào để dừng và lưu dữ liệu tự động)
echo =====================================================================
python run.py --scrape --hotel --workers 2
pause
goto MENU

:HARVEST_HOTEL
cls
echo =====================================================================
echo  ĐANG CÀO EMAIL CHO KHÁCH SẠN TRONG data.json (2 WORKERS)...
echo =====================================================================
python run.py --harvest --hotel --workers 2
pause
goto MENU

:SCRAPE_RESTAURANT
cls
echo =====================================================================
echo  ĐANG TIẾP TỤC CÀO GOOGLE MAPS NHÀ HÀNG (2 WORKERS SONG SONG)...
echo  Hệ thống sẽ tự nhận diện Checkpoint & Flag để chạy tiếp!
echo =====================================================================
python run.py --scrape --restaurant --workers 2
pause
goto MENU

:HARVEST_RESTAURANT
cls
echo =====================================================================
echo  ĐANG CÀO EMAIL CHO NHÀ HÀNG TRONG data_restaurants.json...
echo =====================================================================
python run.py --harvest --restaurant --workers 2
pause
goto MENU

:CLEAN
cls
echo =====================================================================
echo  ĐANG LÀM SẠCH VÀ LỌC DỮ LIỆU (clean_data.py)...
echo =====================================================================
python clean_data.py
pause
goto MENU

:EXPORT_EXCEL
cls
echo =====================================================================
echo  ĐANG XUẤT DỮ LIỆU SANG EXCEL (.xlsx)...
echo =====================================================================
python export_excel.py all
echo.
pause
goto MENU

:STATS
cls
python thong_ke.py
echo.
pause
goto MENU

:OPEN_DIR
explorer .
goto MENU

:LOGIN_ACCOUNT
cls
echo =====================================================================
echo  ĐĂNG NHẬP & KÍCH HOẠT TÀI KHOẢN GOOGLE CHO SCRAPER
echo =====================================================================
python login_account.py
pause
goto MENU

:EXIT
exit
