# Task 02B – Rút bộ cào khách sạn và các chức năng cũ

**Đã thực hiện ngày 10/12/2026** trên branch `work`, HEAD `a20b9383820d9e80c7fc351002e86ab46cdc2a5c`. Lệnh thu thập được duy trì là `run.py --scrape --restaurant` (hoặc `--type restaurant`). Chế độ khách sạn và Harvest Email trả lỗi trước khi cấp việc. Luồng nhà hàng qua một worker và Chromium thật đã đạt phép thử ngoại tuyến.

## 1. Phạm vi, số liệu và đường dẫn

| So trên 90 đường dẫn file có trước 02B | Trước | Sau |
|---|---:|---:|
| File còn ở checkout | 90 | 48 |
| Tổng byte logic | 46.229.490 | 26.156.982 |
| Kết quả | | 42 đường dẫn rút khỏi checkout, 8 file sửa, 40 file giữ nguyên |

Giảm **20.072.508 byte** trên tập file ban đầu. Số này gồm workbook, dữ liệu, bytecode và source rút khỏi checkout. Bản sao ngoài repo, metadata Git và chính báo cáo/bằng chứng mới được tính riêng. Ở thời điểm bắt đầu, Git chỉ báo `?? upgrade_tasks/`; 82 file có hash trong inventory 02A khớp và 8 file bàn giao 02A được bổ sung vào snapshot. Cuối task, các sửa đổi và xóa đường dẫn tracked là thay đổi working tree chờ duyệt. Không stage, commit, push hoặc đổi branch. [Cây trước](evidence_02b/before.txt) · [Cây sau](evidence_02b/after.txt) · [90 đường dẫn, dung lượng, hash trước/sau và đích lưu trữ](evidence_02b/changes.csv)

## 2. Bản sao và khôi phục

**Bản sao toàn bộ cây làm việc trước khi sửa** ở `/workspace/Vendor_Scrapper_backup_02b/pre_02b.tar.gz`, dung lượng 10.168.559 byte, SHA-256 `2601dc0cd43e1b91e183c60392cbbc0c0e1b0bf575e339bffe7119cb389a2ea8`. Bản sao gồm 90 file: source, dữ liệu hai ngành, checkpoint, link, cache và 20 file báo cáo/bằng chứng chưa tracked. Đã giải nén vào thư mục tạm trống và so toàn bộ đường dẫn file cùng SHA-256 với nguồn **trước khi sửa: 90/90 khớp**. Manifest ở cùng thư mục. .git, venv và cache Chromium nằm ngoài phạm vi bản sao source/dữ liệu. Bản sao nằm trên cùng VM; chưa kiểm chứng độ bền sau khi hủy VM.

**Kho lịch sử** ở `/workspace/Vendor_Scrapper_backup_02b/legacy/` chứa 44 file theo nguyên đường dẫn tương đối, trong đó có cả hai implementation đã thay bằng thông báo ngừng hỗ trợ. Đã đối chiếu lại 44 hash với manifest. Để phục hồi, kiểm `sha256sum -c pre_02b.sha256` trong thư mục backup, giải nén gói vào **thư mục trống** và so từng file với manifest.json trước khi chọn bản cần khôi phục. Dữ liệu khách sạn gồm data.json, .backup, data_removed_locations.json, workbook và flag_worker2.json rỗng đều còn nguyên trong kho lịch sử.

## 3. Thay đổi theo chức năng

| Thành phần | Xử lý thực tế |
|---|---|
| run.py | Bỏ menu chọn ngành, điều phối hotel, chia/gộp file harvest và subprocess harvester. Giữ chia query, worker, profile tùy chọn và merge nhà hàng. CLI yêu cầu chọn nhà hàng rõ ràng; lệnh mơ hồ như --scrape đơn lẻ trả hướng dẫn. Các cờ cũ --hotel, --type hotel và --harvest chỉ có đường báo ngừng hỗ trợ, kể cả khi đi cùng --restaurant. |
| map_scraper_hanoi_spa.py, email_harvester_v3.py | Chuyển toàn bộ implementation sang kho lịch sử; giữ hai file thông báo tối thiểu tại đường dẫn cũ để người gọi trực tiếp nhận lỗi rõ ràng. Hai file này không import browser hoặc tạo tiến trình. |
| clean_data.py, clean_bad_cuisines.py, build_queries_excluding.py, merge_scraped_into_data.py, run_backfill_cuisine.py, backfill_cuisine_type.py | Lưu trữ các CLI phụ thuộc dữ liệu/hàm hotel cùng location_filter.py và web_classify.py. Đã rút caller khỏi menu. Hàm lấy khóa, category và bộ sinh query nhà hàng vốn nằm trong module nhà hàng, không cần sao chép từ hotel. |
| build_fnb_analysis.py, Folder_ThamKhao/, Json_for_restaurant/ | Lưu workbook và các bảng phân tích tĩnh cùng công cụ lịch sử. Bộ query đang chạy được sinh độc lập trong Python. |
| map_scraper_restaurant.py | Rút việc đọc rating theo phân loại 02A. Bản ghi mới để totalScore rỗng và giữ đủ 12 khóa. Giá trị website lấy từ href trên Maps; fixture xác nhận URL website không được mở. Tổng lịch sử giữ nguyên byte. |
| export_excel.py, thong_ke.py, login_account.py | Excel và thống kê chỉ đọc dữ liệu nhà hàng; export hotel/all báo ngừng hỗ trợ. Thống kê giữ số dòng, điện thoại, website, link và tiến độ. Giữ nguyên login_account.py và đường dẫn profile. |
| MENU_CHAY.bat, README.md | Menu giữ số cũ cho các tác vụ nhà hàng và tiện ích, số đã rút chỉ in thông báo. README hướng dẫn runtime, CLI, file đầu ra, resume và tiện ích nhà hàng. |
| Backup và cache | Di chuyển 3 bản source .bak và 19 file .pyc có source đối ứng. Giữ 5 bytecode UNKNOWN và ba file dữ liệu UNKNOWN (data1.json, data.json.bak_before_merge, crawl_data2.json.merged). Giữ nguyên Backup_Hanoi_Restaurant_Workers/ tại chỗ vì đây là cờ/link nhà hàng đã tách sẵn khỏi runtime. |

## 4. Đối chứng và kiểm thử

| Ca | Kết quả | Bằng chứng |
|---|---|---|
| Query nguyên văn và có thứ tự | PASS | Gọi hàm gốc, tuần tự hóa theo 02A và so từng byte: 9.310/9.310 phân biệt, SHA-256 `05dcfebfbd68505b83fa5c025075230096cdcb2636581d4c3c3102cf231cb699`. |
| Bảo toàn dữ liệu | PASS | data_restaurants.json vẫn 14.711 dòng, SHA-256 `3197d3e913e569781ea9f5a692691d04dfc07438801c395d021de9caeb63883a`. File link, cờ, .merged nhà hàng, 8 file UNKNOWN và 20 file nghiên cứu trước task đều khớp hash cũ. |
| Kiểm tra mã và caller | PASS | AST của bộ sinh query, is_restaurant, extract_category, extract_unique_key, ghi cờ/link/dữ liệu, hai hàm merge và split_list khớp bản sao. Import thành công các module đang dùng. Subprocess của run.py còn worker nhà hàng và login tùy chọn. |
| Lệnh đã ngừng | PASS | Thử cờ hotel, harvest, cờ ngành mâu thuẫn, --type lặp, export hotel và hai script trực tiếp. Tất cả trả mã khác 0, có thông báo và chưa tạo thư mục worker. |
| Luồng nhà hàng | PASS | Từ bản sao source trong thư mục tạm: CLI thật → một subprocess thật → Chromium offline → một query có kết quả → chi tiết → flag completed → merge 1 dòng. Context offline và route trả HTML giả cho hai tài liệu. JSON đối chiếu 12 trường, website giữ nguyên href, totalScore rỗng ngay cả khi HTML có sao. |
| Resume, Excel, thống kê | PASS | CLI --type restaurant chạy lại cùng cờ, vẫn một dòng và không phát sinh request mới. Xuất Excel đọc lại được hai hàng gồm tiêu đề; thống kê nhận đúng một link. |
| Menu Windows, đăng nhập có giao diện, Maps thật | UNKNOWN | Menu đã rà nhánh và giữ nguyên số lựa chọn; VM Linux chưa thực thi trình lệnh Windows. Chỉ kiểm import login. Phiên đăng nhập, website thật và Maps thật ngoài phép thử ngoại tuyến. |

[Bộ kiểm thử có thể chạy lại bằng venv dự án](evidence_02b/validate_offline.py) · [Log CLI, worker và merge](evidence_02b/offline.log) · [Bộ đối chứng gốc](evidence_02a/data_baseline.json)

## 5. Giới hạn cho Task 02C

Các lỗi cũ về merge tổng hỏng, khóa cạnh tranh, checkpoint lệch khi đổi cấu hình và dừng cuộn sớm vẫn thuộc các task sau. Phép thử 02B xác nhận hồi quy cho đường thành công và resume của fixture, chưa nghiệm thu khôi phục lỗi hay vận hành bốn worker. Khi di chuyển source ở 02C, cần cập nhật các đường dẫn dựa vào cwd hoặc __file__, bảo vệ tên cờ/link/worker, và chạy lại đối chứng query trước khi dùng dữ liệu thật. Hai file thông báo ngừng hỗ trợ chỉ phục vụ tương thích lệnh cũ. [Rủi ro dữ liệu](TASK_01A_DATA_INTEGRITY.md) · [Bản đồ phụ thuộc trước thay đổi](evidence_02a/dependency_map.md)
