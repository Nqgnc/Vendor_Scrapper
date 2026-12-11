# Task 02C – Hệ thống hóa cấu trúc source code

**Kết quả ngày 10/12/2026.** Đã chuyển luồng nhà hàng sang package restaurant/, tách tools/, config/, data/, runtime/, tests/ và docs/. run.py vẫn là CLI chính. File tổng, hai danh sách link, hai checkpoint và hai JSON worker sau merge giữ nguyên byte và tên file. Đã chạy Chromium ngoại tuyến trên bản sao từ gốc dự án rồi resume từ thư mục khác; cả hai lần dùng cùng một bộ trạng thái.

## 1. Điểm xuất phát và khả năng khôi phục

Branch `work`, HEAD `a20b9383820d9e80c7fc351002e86ab46cdc2a5c`. Đối chiếu 90 đường dẫn trước đây với cột sha256_after và trạng thái có/vắng của 02B trước khi chỉnh sửa. Snapshot mới chứa toàn bộ checkout sau 02B, gồm .git, index, thay đổi chưa commit, báo cáo và bằng chứng. Đã giải nén vào thư mục trống, kiểm tra toàn bộ **54/54 file ngoài .git** và so Git status porcelain chi tiết với checkout nguồn. Bản backup trước 02B ở thư mục riêng.

- Gói khôi phục: `/workspace/Vendor_Scrapper_backup_02c/post_02b.tar.gz`, 17.092.828 byte. SHA-256 `7cf1fc3aa87466678ca2b567dbe4332e3e078b1e428d0d70492974f094443b3d`.
- File `post_02b.sha256` và `manifest.json` nằm cạnh gói. Khi cần, kiểm checksum rồi giải nén vào thư mục mới, so manifest và Git status trước khi dùng. Snapshot nằm trên cùng máy ảo. [Git trước thay đổi](evidence_02c/git_before.txt)

## 2. Ánh xạ và phụ thuộc

| Trước | Sau | Quyết định |
|---|---|---|
| run.py | run.py → restaurant/orchestrator.py | Giữ CLI và lối import tương thích; điều phối import tường minh query và khóa địa điểm. Worker dùng đường dẫn script tuyệt đối và sys.executable của tiến trình cha. |
| map_scraper_restaurant.py | restaurant/queries.py, filters.py, identity.py, maps_scraper.py | Di chuyển nguyên hàm sinh query, quy tắc F&B, helper và worker. Script gốc vẫn chuyển tiếp lời gọi trực tiếp và import cho caller cũ. |
| export_excel.py, thong_ke.py, login_account.py | tools/ với cùng tên | Giữ launcher cũ; menu gọi module tools từ gốc. Excel ghi vào data/, thống kê đọc data/ và runtime/, login dùng profile trong runtime/. |
| data_restaurants.json | data/data_restaurants.json | Cùng tổng duy nhất cho điều phối, worker và tiện ích. |
| Flag_Worker/, links_workers/, crawl_data/ | runtime/ với đúng ba tên thư mục con | Di chuyển trọn thư mục; bảo toàn sáu file, basename, ID worker và quan hệ giữa cờ, link và .merged. Query worker tạm phát sinh trong runtime/. |
| Profile master/worker ở gốc khi phát sinh | runtime/chrome_profile_master/, runtime/chrome_profiles/ | Snapshot không có profile thật. Các caller dùng cùng config. Log console có thể chuyển hướng vào runtime/. |
| Fixture 02B trong hồ sơ lịch sử | tests/validate_offline.py và tests/fixtures/offline_browser.py | Giữ nguyên bản 02B để truy nguyên; bản kiểm thử hoạt động đã điều chỉnh layout và bổ sung ca khác cwd. |
| Tài liệu, mã tương thích và lịch sử | README, menu cập nhật; thêm docs/van_hanh.md và .gitignore | Hai script báo ngừng hỗ trợ, backup Hà Nội, tám đối tượng UNKNOWN và toàn bộ hồ sơ trước 02C ở nguyên vị trí. |

[Cây trước](evidence_02c/before.txt) · [Cây sau](evidence_02c/after.txt) · [Ánh xạ và SHA-256 của từng file cũ](evidence_02c/path_map.csv) · [Danh sách file mới](evidence_02c/new_files.txt)

**Quy tắc đường dẫn.** config/paths.py suy ra gốc từ vị trí cài đặt. Trước khi cấp việc hoặc ghi, scraper kiểm tra sự hiện diện của các thư mục dữ liệu/trạng thái và phát hiện bộ đường dẫn cũ còn ở gốc. Khi thiếu thư mục hoặc tồn tại xung đột, chương trình dừng trước khi tạo checkpoint. --output tương đối tính từ gốc dự án; tên tổng mặc định cũ ánh xạ sang data/. Đổi --output vẫn dùng bộ checkpoint hiện hành. .gitignore bỏ qua log, cache, profile và sản phẩm tạm; sáu file trạng thái được di chuyển từ đường dẫn tracked và log bằng chứng được khai báo ngoại lệ để Git nhìn thấy ở vị trí mới. Các thay đổi vẫn nằm trong working tree.

## 3. Kết quả đối chứng

| Kiểm tra | Kết quả | Căn cứ |
|---|---|---|
| Query | PASS | Thân hàm sinh query khớp nguyên văn snapshot. 9.310 chuỗi phân biệt, đúng thứ tự và từng byte 02A. SHA-256 `05dcfebfbd68505b83fa5c025075230096cdcb2636581d4c3c3102cf231cb699`. |
| Dữ liệu thực và tiến độ | PASS | 14.711 dòng; SHA-256 tổng `3197d3e913e569781ea9f5a692691d04dfc07438801c395d021de9caeb63883a`. Sáu file runtime khớp cả baseline 02A và snapshot 02B. Đối chiếu dữ liệu sản xuất chỉ đọc. |
| Hồ sơ lịch sử | PASS | 8 đối tượng UNKNOWN và mọi file báo cáo/bằng chứng trước 02C giữ nguyên hash. |
| CLI và đường dẫn | PASS | Lệnh cũ hotel/harvest trả lỗi; chạy CLI từ thư mục ngoài dự án; xung đột layout hoặc thiếu thư mục checkpoint dừng trước khi chạy worker. |
| Scrape → merge → resume | PASS | Fixture 02B, một worker thật, context Chromium offline. Hai tài liệu được trả từ fixture. JSON đúng cả 12 trường, totalScore rỗng dù HTML có sao, website đúng href. Merge tạo một dòng; lần chạy lại từ cwd khác giữ một dòng và không yêu cầu thêm trang. Hàm chia việc và hai hàm merge có AST khớp bản cũ. |
| Excel, thống kê và import | PASS | Kiểm tra cả launcher và module; đọc lại workbook có tiêu đề và một dòng, thống kê đúng một link. Thư mục cwd ngoài dự án vẫn trống sau các lệnh. |
| Windows, đăng nhập thật, Maps thật, vận hành dài hạn | UNKNOWN | Đã cập nhật nhánh menu và kiểm import login; chưa vận hành các môi trường/phiên này. |

[Log kiểm thử](evidence_02c/offline.log) · [Kết quả kiểm hash](evidence_02c/integrity.txt) · [Mã kiểm thử có thể chạy lại](../tests/validate_offline.py)

## 4. Vận hành và lưu ý cho 02D

Từ bất kỳ cwd nào trên máy ảo, dùng `/workspace/.vendor-scrapper/venv/bin/python /workspace/Vendor_Scrapper/run.py --help`. Thêm `--scrape --restaurant --workers 2 --no-auth` khi thực sự muốn bắt đầu thu thập, với PLAYWRIGHT_BROWSERS_PATH trỏ tới cache của dự án. Hướng dẫn chi tiết và lệnh chạy fixture có trong [README](../README.md) và [tài liệu vận hành](../docs/van_hanh.md).

02D cần kiểm thêm resume dở dang, nhiều worker, tham số output tùy chỉnh, đường dẫn có khoảng trắng và profile thật trong môi trường phù hợp. Giới hạn merge tổng hỏng, checkpoint không nhận diện cấu hình, dừng cuộn sớm và retry của các task trước vẫn còn. Dự kiến đặt run_store.py, maps_access.py và monitor.py trong restaurant/ khi tới task được phê duyệt. Task 02C kết thúc ở bản tái cấu trúc và bằng chứng ngoại tuyến này.
