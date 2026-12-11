# Vendor Scrapper – Nhà hàng trên Google Maps

Trên máy ảo Codex, dùng venv của dự án và cache Chromium đã cấu hình. Ví dụ dưới đây dùng đường dẫn tuyệt đối để có thể chạy từ thư mục bất kỳ.

```bash
project=/workspace/Vendor_Scrapper
py=/workspace/.vendor-scrapper/venv/bin/python
export PLAYWRIGHT_BROWSERS_PATH=/workspace/.vendor-scrapper/browsers
"$py" "$project/run.py" --help
```

Để bắt đầu hoặc tiếp tục thu thập trên Google Maps với hai worker:

```bash
"$py" "$project/run.py" --scrape --restaurant --workers 2 --no-auth
```

Dữ liệu tổng nằm trong `data/data_restaurants.json`. Checkpoint, danh sách link và file worker tương ứng nằm trong `runtime/Flag_Worker/`, `runtime/links_workers/` và `runtime/crawl_data/`. Worker lưu href website hiển thị trên Maps vào JSON 12 trường. Giữ cùng cấu hình khi resume và sao lưu trọn bộ trạng thái trước khi chạy.

| Lệnh (dùng cùng venv) | Kết quả |
|---|---|
| `python thong_ke.py` | Thống kê tổng nhà hàng và tiến độ worker |
| `python export_excel.py restaurant` | Tạo data/Danh_sach_Nha_hang.xlsx bằng pandas/openpyxl |
| `python login_account.py` | Đăng nhập Maps tùy chọn trong phiên có giao diện |
| `python tests/validate_offline.py` | Kiểm tra CLI, Chromium, merge, resume và Excel trong bản sao tạm |

Với các lệnh tương đối trong bảng, chạy từ gốc dự án hoặc truyền đường dẫn tuyệt đối tới script. Trên Windows, MENU_CHAY.bat dùng cùng các tiện ích. [Bố trí source, đường dẫn và quy tắc tiếp tục phiên](docs/van_hanh.md)
