# Task 02A – Kiểm kê và phân loại Vendor_Scrapper

**Kết luận ngày 10/12/2026.** Có thể rút nhánh khách sạn khỏi bộ điều phối mà vẫn giữ bộ query nhà hàng. Luồng scrape nhà hàng dùng implementation định danh trong chính module nhà hàng. Điểm cần tháo trước là các caller động của module khách sạn, menu mặc định và nhóm công cụ clean/backfill cũ. File tổng hiện có **14.711 bản ghi, 14.711 khóa** theo hàm định danh hiện hành. Đã lập đối chứng nguyên văn cho **9.310 query**. Mọi phân loại dưới đây là đề xuất cho các task sau.

## 1. Phạm vi và Git

Checkout `/workspace/Vendor_Scrapper`, branch `work`, HEAD `a20b9383820d9e80c7fc351002e86ab46cdc2a5c`, remote tên `origin`. Snapshot đầu kỳ có **82 file** (70 tracked, 12 untracked), **14 thư mục** tính cả gốc và .git. Tổng kích thước logic của file **45.655.702 byte**, không tính nội dung .git. Không có thay đổi tracked ở index hoặc working tree. Git báo `?? upgrade_tasks/`: bảy báo cáo và năm file bằng chứng 01D chưa được theo dõi. Các thư mục bằng chứng rỗng cũng được kiểm kê. .git là mục ẩn duy nhất ở gốc; không có .gitignore, manifest dependency hay setup script ở checkout. .git khoảng 12 MiB; venv 271 MiB và browser cache 700 MiB tại /workspace/.vendor-scrapper nằm ngoài repository. Chỉ ghi quy mô và vai trò của các thư mục này.

| Nhóm chức năng trước bàn giao | File | Thư mục | Byte file |
|---|---:|---:|---:|
| Quản trị | 0 | 2 | 0 |
| Backup | 7 | 1 | 3.141.772 |
| Dữ liệu lưu trú | 4 | 0 | 6.358.355 |
| Trạng thái | 7 | 3 | 6.517.296 |
| Tham khảo | 7 | 2 | 12.683.209 |
| Điều phối | 4 | 0 | 38.097 |
| Bytecode | 24 | 1 | 670.071 |
| Hậu xử lý | 6 | 0 | 58.384 |
| Khách sạn | 4 | 0 | 89.709 |
| Lịch sử chưa rõ | 3 | 0 | 6.536.895 |
| Dữ liệu nhà hàng | 1 | 0 | 9.144.027 |
| Ngoài Maps | 2 | 0 | 63.982 |
| Scrape Maps | 1 | 0 | 81.485 |
| Tài liệu và chứng cứ | 12 | 5 | 272.420 |

Mỗi đường dẫn thuộc đúng một nhóm; số byte nhóm chỉ cộng file để tránh đếm lại thư mục cha. Cây và CSV đóng băng **trước khi tạo tám file bàn giao 02A**. Sau bàn giao có thêm một thư mục evidence_02a/. Không có file CSV dữ liệu, file lock, .done hoặc .tmp trong snapshot đầu kỳ. Log hiện hữu nằm trong bằng chứng thử nghiệm. [Cây đầy đủ](evidence_02a/directory_tree.txt) · [CSV 96 đối tượng, dung lượng, Git, phân loại, caller và hash](evidence_02a/file_inventory.csv)

## 2. Điểm vào và phụ thuộc phải bảo vệ

~~~mermaid
flowchart LR
    Menu["Menu Windows"] --> CLI["run.py"]
    CLI -->|importlib và subprocess| R["map_scraper_restaurant.py"]
    CLI -->|nhánh hotel| H["map_scraper_hanoi_spa.py"]
    CLI -->|harvest| Email["email_harvester_v3.py"]
    CLI -->|tùy chọn| Login["login_account.py"]
    R --> State["link, cờ và JSON worker"]
    State --> Merge["merge của run.py"]
    Merge --> Master["data_restaurants.json"]
    Clean["clean_data.py"] --> H
    Clean --> Helpers["location_filter và web_classify"]
    Email --> Web["web_classify"]
    Back["backfill và merge lịch sử"] --> H
    Master --> Excel["Excel và thống kê"]
~~~

**Lõi nhà hàng hiện tại.** run.py chọn module nhà hàng, gọi build_full_query_list và extract_unique_key trên module đó, ghi query worker rồi gọi subprocess bằng Python đang chạy. Worker dùng Playwright và cache Chromium, đọc bộ lọc và query định nghĩa trong Python. Các file tham khảo F&B không phải cấu hình nạp lúc scrape. Dữ liệu/cờ cũ là đầu vào để resume và chống trùng; phiên sạch có thể tự tạo thư mục và file mới. Với --no-auth, luồng lõi không cần login, hotel, harvest, clean, backfill, Excel hay phân tích workbook. [Sơ đồ phụ thuộc chi tiết, CLI, hàm và đường dẫn](evidence_02a/dependency_map.md)

**Riêng khách sạn.** map_scraper_hanoi_spa.py chứa is_accommodation (dòng 244), quy tắc ngành, build_full_query_list (1012) và cách đặt tên cờ (402). build_queries_excluding.py nạp bộ sinh query này; merge_scraped_into_data.py dùng khóa của nó. clean_data.py chạy trên data.json và lọc lưu trú. run_backfill_cuisine.py điều phối trên data.json; backfill_cuisine_type.py có thể nhận file khác qua CLI nhưng nạp selector từ scraper khách sạn. clean_bad_cuisines.py sửa cuisine trong data.json. Các đầu ra lưu trú và backup cần lưu nguyên byte. Không biết có caller thủ công bên ngoài repo hay không.

**Dùng chung và ngoài phạm vi.** run.py, MENU_CHAY.bat, README, thống kê, Excel và harvest phục vụ cả hai ngành. web_classify.py còn được cleaner import. location_filter.py là helper địa lý cho cleaner; các ca sai tỉnh/nhầm tên trong 01B khiến nó chưa phù hợp làm điều kiện loại nhà hàng tự động. Giữ ý tưởng dedupe, kiểm tra địa chỉ và bổ sung category để tham khảo; nếu tái dùng thì tách theo ca kiểm thử. Export restaurant đọc JSON cục bộ, có thể giữ ở tools/ như tiện ích tùy chọn. Thu email từ website/Facebook/Instagram ra khỏi luồng mới. Giữ website lấy từ href trên Maps, không truy cập đích. Giữ các khóa email, totalScore, facebook, instagram và source với giá trị rỗng; nhánh đọc số sao ở map_scraper_restaurant.py:1018 là logic cần rút, không xóa khóa JSON.

## 3. Phân loại và rủi ro thay đổi

| Trạng thái | Số đối tượng | Quyết định chính |
|---|---:|---|
| KEEP | 29 | Giữ tổng nhà hàng, trạng thái và chứng cứ đang dùng, các báo cáo và metadata quản trị. |
| REFACTOR | 8 | run.py, scraper nhà hàng, menu, README, Excel, thống kê, web_classify và chính thư mục cache có nội dung pha trộn. |
| MOVE | 1 | login_account.py chỉ di chuyển sau khi cập nhật caller, vị trí profile và cờ kích hoạt. |
| ARCHIVE | 30 | Công cụ và dữ liệu lưu trú đã định danh, bản source cũ, snapshot worker Hà Nội, phân tích F&B và dữ liệu tham khảo. |
| REMOVE | 20 | email_harvester_v3.py sau khi rút caller, cùng 19 file .pyc có source đối ứng. Không xóa cả __pycache__. |
| UNKNOWN | 8 | data1.json, data.json.bak_before_merge, crawl_data2.json.merged và 5 .pyc thiếu source: fetch_bn_decree, new_query_def, scratch_check, test_build_queries, test_thanhhoa. Giữ tới khi xác định nguồn hoặc chính sách lưu trữ. |

CSV ghi từng file, kể cả ba phiên bản source .bak, hai workbook, từng cờ, link và .pyc. Với mã cũ, ARCHIVE nghĩa là giữ cả nhóm phụ thuộc để có thể đối chiếu. Với dữ liệu, chưa được đổi đường dẫn khi tiến trình, script cũ hoặc profile còn dựa vào cwd. [Bảng từng đối tượng](evidence_02a/file_inventory.csv)

## 4. Hai bộ đối chứng

**Query.** Gọi trực tiếp hàm gốc, không truyền tham số, trong venv dự án với PYTHONDONTWRITEBYTECODE=1. Kết quả có 9.310 chuỗi, 9.310 giá trị phân biệt; đầu tiên “nhà hàng Khánh Hòa”, cuối cùng “bistro xã Phước Trung Bác Ái Ninh Thuận”. Đầu ra **494.306 byte**, SHA-256 **05dcfebfbd68505b83fa5c025075230096cdcb2636581d4c3c3102cf231cb699**. Thủ tục dưới đây chỉ đọc, chạy từ gốc checkout bằng interpreter của dự án. Không sort, strip, chuẩn hóa Unicode, thêm BOM hoặc newline. [Danh sách đủ theo thứ tự](evidence_02a/query_baseline.json) · [Checksum](evidence_02a/query_baseline.sha256)

~~~python
import hashlib, json
from pathlib import Path
from map_scraper_restaurant import build_full_query_list

queries = build_full_query_list()
payload = json.dumps(queries, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
assert len(queries) == len(set(queries)) == 9310
assert payload == Path("upgrade_tasks/evidence_02a/query_baseline.json").read_bytes()
print(hashlib.sha256(payload).hexdigest())
~~~

**Dữ liệu.** Hash trên byte gốc; khóa tính bằng extract_unique_key hiện hành, bỏ khóa rỗng khỏi số phân biệt. Một khóa có thể chưa đại diện duy nhất cho một địa điểm thực (01B). So payload worker với tổng bỏ riêng stt do merge đánh số lại. Metadata lưu theo từng file, gồm byte, SHA-256, trạng thái parse, số bản ghi và số khóa khi áp dụng; không sao chép nội dung liên hệ. [Baseline đầy đủ](evidence_02a/data_baseline.json)

| Đối tượng | Quan sát | Ý nghĩa |
|---|---|---|
| data_restaurants.json | 14.711 dòng / 14.711 khóa, không thiếu khóa | Đã lưu; không có trùng theo khóa hiện hành. |
| crawl_data/ W1 và W2 | .merged lần lượt 324 và 0 dòng; 324/324 khóa có trong tổng và payload trùng sau khi bỏ stt | Không thấy JSON worker nhà hàng chờ merge ở checkout. |
| links_workers/ W1 và W2 | 9.997 và 10.075 khóa, giao nhau 3.194; hợp 16.878 | Hai worker có thể quan sát cùng nơi. W1 có 1.080 khóa ngoài tổng, W2 có 1.318; chưa định lượng được số nhà hàng bị bỏ sót. |
| Flag_Worker/ nhà hàng | Cả hai khai completed. processed_keys có 9.354 và 7.976 khóa; file link có thêm 643 và 2.099 khóa so với cờ tương ứng | Cờ đơn lẻ không đủ chứng minh mọi link đã được giải quyết. Không sửa cờ. |
| Backup_Hanoi_Restaurant_Workers/ | Hai tập link có 6.380 và 4.038 khóa; processed_keys của cả hai cờ rỗng | Snapshot khác bộ đang dùng; không trộn các thế hệ. |
| Dữ liệu lưu trú | data.json 3.921 dòng; .backup 2.354; data_removed_locations.json 2.442. Flag_Worker/flag_worker2.json dài 0 byte, JSON không hợp lệ | Lưu riêng cả dữ liệu và bằng chứng hỏng. Tổng lưu trú và tổng nhà hàng giao 1 khóa; không tự hợp nhất. |
| Lịch sử chưa rõ nguồn | data1.json 6.945 dòng; data.json.bak_before_merge 3.331; crawl_data2.json.merged là mảng rỗng hợp lệ | Đuôi .merged và tên backup không chứng minh cách tạo. |
| evidence_01d | 22 URL/22 khóa, cả 22 có trong tổng hiện tại | Checkpoint thử độc lập với dữ liệu sản xuất. Thư mục cờ và output bằng chứng rỗng. |

## 5. Cấu trúc đích và kế hoạch theo lộ trình chính thức

[Cây đích đề xuất](evidence_02a/proposed_directory_tree.txt) tách restaurant/ cho nghiệp vụ, tools/ cho tiện ích, data/output/ cho bản xuất, runtime/ cho trạng thái và log theo phiên, archive/ cho lịch sử. Giữ đường dẫn báo cáo hiện hữu. Dành vị trí cho run_store.py, maps_access.py, restaurant_export.py, workers.py và monitor.py theo kiến trúc SQLite, lease và hàng đợi chung đã duyệt. 02A chỉ kiểm kê.

**02B – Loại bỏ nghiệp vụ dư thừa**, thực hiện sau phê duyệt:

1. Tạo snapshot có thể khôi phục, kiểm hash dữ liệu và cờ theo baseline, liệt kê caller ngoài repo nếu có. Chưa giải quyết được đối tượng UNKNOWN thì giữ nguyên.
2. Rút tùy chọn/default hotel và harvest ở run.py, menu và README; bảo vệ lệnh nhà hàng hiện hành. Lệnh cũ phải báo rõ hành vi bị ngừng; tránh âm thầm chạy nhà hàng hay toàn bộ query. Sau khi hết caller, có thể rút harvester và code truy cập ngoài Maps.
3. Lưu riêng nhóm hotel cùng hai tiện ích query/merge, clean/backfill, dữ liệu, cờ và bản backup đã định danh. Tách hoặc đóng gói các import động trước. Giữ web_classify và location_filter với cleaner còn tham chiếu. Nhánh nhà hàng có bản extract_unique_key riêng; nếu duy trì caller dùng chung, chuyển nó sang helper định danh có test. Không hoán đổi hai extractor category chỉ vì cùng tên.
4. Rà soát nhánh restaurant của Excel, thống kê và login; giữ tác vụ hữu ích. Giữ cờ/dữ liệu nhà hàng, lưu lịch sử source và fixture; xử lý cache theo từng hàng CSV. Sau mỗi nhóm, so lại hash query, các file dữ liệu và chạy kiểm tra CLI ngoại tuyến.

**02C – Hệ thống hóa source.** Di chuyển theo cây đích trên bản sao, xử lý đường dẫn cwd và __file__, tránh backslash Windows, kiểm tra import động, subprocess và profile. Giữ điểm vào tương thích hoặc thông báo chuyển đổi có kiểm thử. Tránh chạy script phân tích ở cấp module chỉ để tìm import.

**02D – Hồi quy.** So byte và hash toàn bộ danh sách query; kiểm CLI/default, import, luồng scrape/merge trên fixture riêng, schema 12 trường và tính nguyên vẹn của mọi file gốc. Kiểm các helper ID/category riêng, cờ theo ID worker, chế độ không đăng nhập; xác nhận không còn đường gọi ngoài Maps. Giữ lỗi P0 về merge cho **02E** theo lịch chính thức. Các bước 02F–02U theo lộ trình của chủ dự án.

**Căn cứ kế thừa:** [01 – mã nguồn](TASK_01_CODE_UNDERSTANDING.md), [01A – bảo toàn](TASK_01A_DATA_INTEGRITY.md), [01B – chất lượng](TASK_01B_DATA_QUALITY.md), [01B.1 – nghiệp vụ](TASK_01B1_BUSINESS_LOGIC.md), [01C – runtime](TASK_01C_VM_ENVIRONMENT.md), [01D – thử thực tế](TASK_01D_GOOGLE_MAPS_VALIDATION.md), [02 – kiến trúc](TASK_02_UPGRADE_ARCHITECTURE.md).

**Kiểm tra bàn giao.** Đối chiếu SHA-256 trước/sau cho 82/82 file gốc đạt; mã hash từng file nằm trong CSV. Branch và HEAD giữ nguyên, Git status dạng rút gọn vẫn chỉ báo upgrade_tasks/ chưa theo dõi. Danh sách chi tiết tăng từ 12 lên 20 file untracked, đúng tám file 02A. Đã kiểm lại checksum query từ file bằng chứng. Không commit hoặc push.
