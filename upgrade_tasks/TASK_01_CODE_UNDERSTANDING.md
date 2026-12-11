# Task 01 — Hiểu mã nguồn Vendor_Scrapper

**Phạm vi ngày 09/12/2026.** Môi trường Codex Cloud `Vendor_Scrapper` gắn repository tại **`/workspace/Vendor_Scrapper`**. Đây là thư mục gốc do Git xác nhận. Cấu hình mount trỏ tới `main`, checkout thực tế ở nhánh `work`, commit `a20b9383820d9e80c7fc351002e86ab46cdc2a5c`. Python và trình duyệt của dự án nằm ngoài Git, tại `/workspace/.vendor-scrapper/`.

## 1. Tổng quan

Bộ công cụ chạy theo lô từ dòng lệnh. Nó tìm địa điểm lưu trú hoặc ăn uống trên giao diện Google Maps, lưu kết quả vào JSON, rồi có thể chạy một lượt riêng để bổ sung thông tin liên hệ. Mỗi worker là một tiến trình Python có trình duyệt riêng. Tệp trên đĩa đảm nhiệm cả lưu trữ, bàn giao kết quả và khôi phục tiến độ. Hai luồng chính là `--scrape` và `--harvest`. Nếu truyền cả hai, chương trình chỉ chạy scrape. [run.py, hàm main](../run.py#L574)

- **Chạy được các khâu chính trên máy ảo với dữ liệu thử.** Chromium chạy headless, cả hai scraper đọc đúng trang HTML giả, xử lý lại checkpoint đã hoàn tất mà không thăm lại trang. Luồng thu hoạch email, bổ sung loại hình, làm sạch và xuất Excel đều cho kết quả mong đợi ở các ca thử cục bộ. Phạm vi từng phép thử ở mục 5.
- **Làm sạch có thể loại một phần lớn dữ liệu.** Chạy lệnh mặc định trên bản sao nguyên vẹn của `data.json` làm số bản ghi giảm từ **3.921 xuống 1.305**. Bộ lọc tự chọn Bắc Ninh, xếp 2.462 dòng vào tỉnh khác và 154 dòng vào nước ngoài. Đây là quyết định của thuật toán. Độ chính xác của từng quyết định cần đối soát địa chỉ. [clean_data.py](../clean_data.py#L278) · [location_filter.py](../location_filter.py#L152)
- **Trạng thái nhà hàng trong checkout đã hoàn tất cả hai worker.** Với hai worker mặc định và các file hiện tại, lần chạy lại bắt đầu sau link cuối của mỗi danh sách. Thông báo “tiếp tục từ 10.400+ link” của menu tương ứng gần với bản sao tiến độ Hà Nội trong thư mục backup. [MENU_CHAY.bat](../MENU_CHAY.bat) · [logic khôi phục nhà hàng](../map_scraper_restaurant.py#L646)

## 2. Cấu trúc source và chức năng từng thành phần

Checkout ban đầu có 70 file được Git theo dõi, gồm 16 file Python hiện hành, ba bản sao source `.bak`, một menu Windows, README, dữ liệu và 24 file bytecode. Đã đối chiếu nội dung các script, bản sao source, cấu trúc JSON và hai workbook. Repository không có manifest phụ thuộc, lockfile phiên bản, cấu hình triển khai hay bộ test dạng source. Một số tên test chỉ xuất hiện trong `__pycache__/`.

| File | Vai trò và cách hoạt động |
|---|---|
| [run.py](../run.py#L158) | `run_scrape` sinh danh sách truy vấn, chia phần liên tiếp bằng `split_list`, đảo thứ tự phần của worker 2, 4…, tạo tiến trình và gộp kết quả. `run_harvest` chia các dòng thiếu email. Hỗ trợ chọn ngành, số worker, file tổng, giới hạn, hiện trình duyệt và bỏ qua đăng nhập. Không truyền cờ sẽ vào menu tương tác. |
| [map_scraper_hanoi_spa.py](../map_scraper_hanoi_spa.py#L1012) | Scraper **lưu trú**. `build_full_query_list` ghép 6 từ khóa với 442 chuỗi địa bàn Bắc Giang và 296 chuỗi Bắc Ninh, sinh **4.428 truy vấn**. `is_accommodation` loại theo tên/category cấm rồi đòi có từ khóa lưu trú. Chạy script trực tiếp không tham số ghi `data-hanoi-hotels.json`. |
| [map_scraper_restaurant.py](../map_scraper_restaurant.py#L1175) | Scraper **nhà hàng/F&B**. Ghép 35 từ khóa với 172 chuỗi địa bàn Khánh Hòa và 94 chuỗi Ninh Thuận, sinh **9.310 truy vấn**. `is_restaurant` dùng category, tên, danh sách loại B2B và ngoại lệ khi tên thể hiện rõ hoạt động ăn uống. Cả hai scraper cho phép truyền file truy vấn và file dữ liệu để đối chiếu trùng. |
| [email_harvester_v3.py](../email_harvester_v3.py#L1131) | `harvest_emails` xử lý từng dòng thiếu email, kết hợp Maps, website, Facebook, Instagram và tìm kiếm. Ghi email, nguồn tìm thấy và các trường liên hệ bổ sung, lưu mỗi 5 dòng, có log theo worker. Thứ tự tìm ở mục 3. |
| [web_classify.py](../web_classify.py#L60) | Phân loại URL theo host thành Facebook, Instagram, nhắn tin, rút gọn, sàn đặt chỗ hoặc trung gian. Cleaner và harvester dùng chung các hàm. `is_non_website_url` dùng danh sách trung gian/nhắn tin, Facebook và Instagram có hàm kiểm tra riêng. |
| [location_filter.py](../location_filter.py#L140) | Chuẩn hóa dấu, chữ thường, khoảng trắng và dạng viết liền. `auto_detect_target_province` chấm điểm từ khóa từ truy vấn hoặc tối đa 200 bản ghi đầu. `is_valid_location` xét nước ngoài trước, sau đó xét nhóm đích, rồi nhóm tỉnh khác. Trường hợp thiếu tín hiệu được giữ. |
| [clean_data.py](../clean_data.py#L122) | Lệnh riêng cho `data.json`. Sao lưu, gom theo khóa URL, giữ bản có nhiều trường chuỗi được điền nhất, chuẩn hóa điện thoại/email, chuyển link mạng xã hội, dọn địa chỉ, lọc địa lý và lưu trú, đánh lại STT. Có thể truyền tên tỉnh. Dòng loại ở hai bộ lọc cuối được ghi kèm `_remove_reason`. Bản trùng bị bỏ ở khâu trước chỉ còn trong bản backup. |
| [backfill_cuisine_type.py](../backfill_cuisine_type.py#L103) | Mở URL của dòng có URL và thiếu `cuisineType`, dùng lại `extract_category` của scraper lưu trú, ghi vào file chỉ định, mặc định `data.json`. Có thử lại khi lỗi tải và lưu mỗi 10 dòng. |
| [run_backfill_cuisine.py](../run_backfill_cuisine.py#L79) | Điều phối backfill cho `data.json`, mặc định 4 worker. Chia riêng dòng thiếu loại hình, ghi file và log theo worker, gộp theo khóa URL, chỉ điền ô còn trống. |
| [clean_bad_cuisines.py](../clean_bad_cuisines.py#L8) | Sao lưu `data.json.cuisine_backup`, xóa nhãn loại hình bị lấy nhầm từ nút giao diện như “Add a photo” để có thể chạy backfill. |
| [merge_scraped_into_data.py](../merge_scraped_into_data.py#L67) | Công cụ gộp kiểu cũ, đọc cố định `data-hanoi-spa-new.json`, thêm bản ghi mới vào `data.json`, bổ sung trường, đánh lại STT và đổi tên nguồn sang `.merged`. Đầu vào cố định này vắng trong checkout. |
| [build_queries_excluding.py](../build_queries_excluding.py#L21) | Gọi bộ sinh truy vấn **lưu trú**, loại các chuỗi địa bàn khớp chính xác với danh sách đối số, xuất `queries_remaining.json` hoặc tên chỉ định. File kết quả dùng được với CLI scraper trực tiếp. |
| [build_fnb_analysis.py](../build_fnb_analysis.py#L13) | Script chạy ngay khi nạp. Đọc cột `CategoryName` của Excel tham khảo Hà Nội, đếm tần suất, gán giữ/loại, xuất bốn JSON phân tích, từ khóa và độ phủ vào thư mục làm việc. Bộ query thực chạy của scraper nhà hàng được khai báo riêng trong Python. |
| [login_account.py](../login_account.py#L17) | Mở Chromium có cửa sổ cho người vận hành đăng nhập Google, chờ nhấn Enter rồi ghi `chrome_profile_master/.activated`. Cờ thể hiện xác nhận của người dùng. `run.py` dùng profile này cho nhà hàng, sao chép vào `chrome_profiles/worker_N` khi có nhiều worker. |
| [export_excel.py](../export_excel.py#L8) · [thong_ke.py](../thong_ke.py#L7) | Xuất `hotel`, `restaurant` hoặc `all` thành `Danh_sach_Khach_san.xlsx` và `Danh_sach_Nha_hang.xlsx` qua pandas/openpyxl. Thống kê đếm trường liên hệ có nội dung, số link và vị trí query trong cờ worker. |
| [MENU_CHAY.bat](../MENU_CHAY.bat) · [README.md](../README.md) | Menu Windows gọi các luồng trên với 2 worker, có mục mở thư mục và đăng nhập. README là tài liệu hướng dẫn. Trong code hiện tại, sau scrape, `run.py` chỉ gộp dữ liệu, không gọi bước dọn mạng xã hội hay lọc tỉnh như README mô tả. |

| Dữ liệu, cấu hình và bản lưu | Nội dung quan sát được |
|---|---|
| `data.json`, `data_restaurants.json` | Hai file tổng mặc định. Cùng 12 trường mô tả ở mục 3. |
| `links_workers/`, `Flag_Worker/`, `crawl_data/` | Danh sách URL, cờ tiến độ có chỉ mục cùng khóa đã xử lý, và kết quả riêng của worker. Hai file nhà hàng `.json.merged` trong `crawl_data/` lần lượt có 324 và 0 dòng. |
| `Backup_Hanoi_Restaurant_Workers/` | Hai danh sách link Hà Nội cũ có 6.380 và 4.038 URL, kèm hai cờ đang ở bước tìm link. Luồng chính đọc các thư mục hoạt động ở hàng trên. |
| `Json_for_restaurant/`, `Folder_ThamKhao/` | Workbook có 9.953 dòng dữ liệu và 26 cột. `all_categories.json` đếm 214 nhãn. `category_analysis.json`, `excluded_categories.json`, `fnb_search_queries.json`, `fnb_query_coverage.json` là bốn đầu ra có công cụ sinh. Bộ tham khảo có 52 nhóm con và 284 truy vấn. |
| Các tệp dữ liệu ở thư mục gốc | `Danh_sach_Khach_san.xlsx` có 3.921 dòng dữ liệu. `data.json.backup` có 2.354 dòng, `data.json.bak_before_merge` có 3.331, `data_removed_locations.json` có 2.442, `data1.json` có 6.945 và `crawl_data2.json.merged` là mảng rỗng. Mã hiện hành không chỉ rõ nguồn tạo `data1.json` và `data.json.bak_before_merge`. |
| Ba bản sao source | `map_scraper_hanoi_spa.py.hb_vp_pt.bak` thay bộ truy vấn bằng Hòa Bình/Vĩnh Phúc/Phú Thọ. `map_scraper_restaurant.py.bak` dùng Hà Nội, `map_scraper_restaurant.py.before_update_from_downloads.bak` dùng TP.HCM. Hai bản nhà hàng còn khác quy tắc lọc và xử lý profile. `run.py` chọn hai file `.py` hiện hành. |

## 3. Luồng từ đầu vào đến đầu ra

```mermaid
flowchart TD
    A["Chọn ngành và chế độ trong run.py"] --> B["Scrape: sinh query, chia cho N worker"]
    B --> C["Maps Search: cuộn kết quả, lấy URL, lưu links và cờ"]
    C --> D["Mở trang chi tiết, đọc DOM, lọc theo ngành"]
    D --> E["JSON riêng của worker trong crawl_data/"]
    E --> F["Gộp theo khóa URL vào data.json hoặc data_restaurants.json"]
    F --> G["Harvest: chia các dòng thiếu email"]
    A --> G
    G --> H["Maps, website, trang liên hệ, mạng xã hội, tìm kiếm"]
    H --> I["Gộp các trường còn trống vào đúng file tổng"]
    F --> J["Tùy chọn riêng cho data.json: clean, backfill"]
    F --> K["Thống kê hoặc xuất Excel"]
    I --> K
    J --> K
```

**Tìm và đọc địa điểm.** Mỗi worker nạp output cũ, các khóa của file tổng, danh sách link và cờ. Bước 1 cuộn `div[role="feed"]`, tìm liên kết `/maps/place/`, lọc sớm theo tên trong URL, lưu link theo đợt 10 và vị trí sau từng query. Bước 2 đi từ `last_link_index + 1`, đọc tiêu đề, loại hình, địa chỉ, điện thoại, website và số sao, rồi áp dụng bộ lọc ngành. Tên có dự phòng từ tiêu đề trang và URL. Chương trình lưu JSON/cờ định kỳ và tạo `.done` khi kết thúc bình thường. [Scraper lưu trú](../map_scraper_hanoi_spa.py#L451) · [Scraper nhà hàng](../map_scraper_restaurant.py#L581)

**Định danh và schema.** `extract_unique_key` ưu tiên `query_place_id`, `place_id`, FID/CID trong đoạn `!1s`, cuối cùng dùng URL đã lược tham số và tọa độ. Hai dạng URL của cùng một địa điểm vẫn có thể ra khóa khác. File tổng chứa `stt, title, cuisineType, email, phone, address, url, totalScore, website, facebook, instagram, source`. `cuisineType` là loại hình Maps, kể cả với khách sạn. `totalScore` được scraper định dạng thành chuỗi. `source` ghi nơi harvester tìm thấy email. Merge scrape giữ bản cũ khi trùng khóa và đánh lại STT. [Khóa URL](../map_scraper_hanoi_spa.py#L51) · [Gộp scrape](../run.py#L306)

**Bổ sung liên hệ.** Với mỗi dòng thiếu email, harvester có thể mở URL Maps trước để bù website/địa chỉ. Nó phân loại website, đọc HTML tĩnh của trang chủ và một trang liên hệ, rồi dùng Playwright nếu chưa thấy email. Tiếp theo là Facebook/Instagram tìm được hoặc có sẵn, tối đa hai liên kết “Web results” của Maps, DuckDuckGo/Bing khi thiếu cả website lẫn Facebook, cuối cùng tìm trên Maps theo tên nếu có URL Maps. Nó đọc `mailto:`, văn bản, HTML và một số dạng `[at]/[dot]`, lọc email mẫu, ưu tiên tên miền, gom số điện thoại Việt Nam. Tìm kiếm dùng từ khóa tên doanh nghiệp để xét email. Có tùy chọn proxy, thử lại và làm mới phiên. Hàm `search_google` tồn tại nhưng danh sách engine đang chạy chỉ có DuckDuckGo và Bing. Merge harvest chỉ điền trường còn trống khi khớp khóa, giữ giá trị đã có. [Đọc website](../email_harvester_v3.py#L861) · [Chọn engine](../email_harvester_v3.py#L1030) · [Luồng chính](../email_harvester_v3.py#L1131) · [Gộp harvest](../run.py#L495)

## 4. Dữ liệu và giới hạn hiện tại

Số liệu dưới đây lấy từ file tổng trong checkout. Mỗi số đo đếm số dòng có giá trị, một dòng có thể chứa nhiều số điện thoại hoặc URL.

| File | Bản ghi | Có điện thoại | Có website | Có email / Facebook / Instagram ở cột riêng | Thiếu loại hình |
|---|---:|---:|---:|---:|---:|
| `data.json` | 3.921 | 2.922 | 1.592 | 0 / 0 / 0 | 49 |
| `data_restaurants.json` | 14.711 | 11.075 | 4.103 | 0 / 0 / 0 | 361 |

Cả hai file có STT liên tục, mọi dòng có khóa theo `extract_unique_key`, không trùng khóa trong từng file. Cột `website` chứa lần lượt **319 và 1.611 link Facebook** theo `web_classify.is_facebook`. Do đó số 0 ở cột Facebook không phản ánh toàn bộ liên kết Facebook đã có. Các số trên mô tả dữ liệu lưu sẵn. [Thống kê](../thong_ke.py#L7) · [Phân loại URL](../web_classify.py#L70)

| Giới hạn | Tác động và căn cứ |
|---|---|
| Khôi phục phụ thuộc vào bộ truy vấn | Tên cờ gắn với ngành và số thứ tự của worker, thiếu dấu nhận diện bộ query, file tổng hoặc lần chạy. Đổi `--output`, địa bàn hay cách chia worker vẫn có thể dùng lại chỉ mục cũ. Hai cờ nhà hàng đều kết thúc tại query chỉ mục 4.654/4.655, link cuối lần lượt là 9.996/9.997 và 10.074/10.075. Cờ lưu trú `Flag_Worker/flag_worker2.json` dài 0 byte, hàm nạp thực tế quay về bước 1. [Nạp và dùng cờ](../map_scraper_restaurant.py#L641) · [Cờ lưu trú](../map_scraper_hanoi_spa.py#L410) |
| Giới hạn số lượng và tốc độ | CLI đặt `--max-results=100000` **mỗi worker**, dù trợ giúp ghi 10.000. Ngưỡng chủ yếu chặn **số link mới ở bước 1**. Bước 2 duyệt danh sách đã lưu, kể cả khi dài hơn giới hạn mới. Số bản ghi hợp lệ phụ thuộc bộ lọc. Tìm kiếm song song có thể lặp công ở các worker, hai danh sách nhà hàng hiện có 3.194 khóa chung. JSON được nạp/ghi nguyên mảng, kiểm tra `href not in place_urls` vẫn duyệt danh sách. Chưa đo thông lượng, RAM tối đa hay mức tăng tốc theo worker. [CLI](../run.py#L584) · [Thu link](../map_scraper_restaurant.py#L757) · [Duyệt chi tiết](../map_scraper_restaurant.py#L885) |
| Lỗi tải và độ đầy đủ | Truy vấn hết lượt thử được đánh dấu đã đi qua, link chi tiết lỗi có thể vào `processed_keys`. Cờ hoàn tất xác nhận đã duyệt danh sách, chưa chứng minh lấy đủ địa điểm. Selector DOM, ngôn ngữ giao diện, màn hình đăng nhập và trang thiếu dữ liệu ảnh hưởng trực tiếp đến kết quả. [Bước tìm link](../map_scraper_hanoi_spa.py#L607) · [Bước chi tiết](../map_scraper_hanoi_spa.py#L739) |
| Ghi file và xử lý lỗi worker | `.tmp` rồi `os.replace` bảo vệ một lần thay file. Kiểm tra tồn tại rồi mở `.lock` để ghi là hai thao tác tách rời. File cờ, link và kết quả cũng được ghi riêng. Bộ điều phối vẫn gộp sau exit khác 0, và sau `terminate()` không chờ worker kết thúc. Đã tái hiện trên file giả việc merge thay file tổng lỗi cú pháp bằng mảng rỗng khi worker không có dòng. Chạy harvester trực tiếp với đường dẫn thiếu còn có thể chọn file JSON đầu tiên trong thư mục. [Khóa](../run.py#L31) · [Giám sát và gộp](../run.py#L268) · [Chọn file của harvester](../email_harvester_v3.py#L1131) |
| Lọc ngành và địa lý | Từ khóa khớp theo chuỗi trong tên/category, không đối chiếu tọa độ hay ranh giới hành chính. Từ điển chứa 61 khóa nhóm, có gộp một số tỉnh nhưng Bắc Ninh và Bắc Giang vẫn là hai nhóm. Ca giả có địa chỉ “Lào Cai” bị xếp nước ngoài do từ “lao”. Khi thiếu bằng chứng địa lý, bộ lọc có thể giữ bản ghi hoặc chọn mặc định Lâm Đồng ở bước đoán tỉnh. Cleaner áp dụng bộ lọc lưu trú cố định cho `data.json`. [Lọc lưu trú](../map_scraper_hanoi_spa.py#L244) · [Lọc F&B](../map_scraper_restaurant.py#L347) · [Lọc địa lý](../location_filter.py#L225) |
| Độ tin cậy của liên hệ | Hàng đã có email sẽ bị bỏ qua dù thiếu điện thoại/MXH. Email khớp biểu thức và số gom từ trang có thể thuộc bên thứ ba. Nhiều email dùng chung một trường `source`. URL ngắn `maps.app.goo.gl` thuần bị điều kiện `google.com/maps` trả về trước khi gọi hàm giải liên kết. Chưa có kết quả đo độ chính xác theo doanh nghiệp. [Xử lý URL Maps](../email_harvester_v3.py#L633) · [Điều kiện chọn dòng](../run.py#L411) · [Ghi liên hệ](../email_harvester_v3.py#L1319) |

## 5. Đã kiểm chứng đến đâu

| Trạng thái | Phép kiểm tra và kết quả |
|---|---|
| **Hoạt động trong ca thử cục bộ** | 16 script và 3 bản sao source phân tích cú pháp thành công. Chạy được `run.py --help`, `thong_ke.py` và hai hàm sinh query. CLI loại chính xác địa bàn “Bắc Giang” giảm bộ lưu trú từ 4.428 còn 4.422 query. |
| **Hoạt động trong ca thử cục bộ** | Với từng scraper, Chromium thực xử lý một trang kết quả và một trang chi tiết HTML giả do bộ thử trả về ngay trong trình duyệt. Mỗi scraper lưu một dòng đúng category, điện thoại, rating, tạo cờ và `.done`. Chạy lần hai trên cùng trạng thái phát sinh 0 yêu cầu trang. Hàm gộp riêng nhận một dòng trùng và một dòng mới, trả đúng hai dòng kể cả bản gốc. |
| **Hoạt động trong ca thử cục bộ** | Qua CLI `run.py --harvest --hotel --workers 1`, worker lấy email, điện thoại và URL nguồn từ website giả trên loopback, gộp đúng dòng. Qua `run_backfill_cuisine.py --workers 1`, worker điền đúng category từ HTML cục bộ. Đã kiểm tra gộp kiểu cũ, xóa category rác, cleaner và xuất rồi đọc lại XLSX bằng bản ghi thử. |
| **Có kết quả thực nghiệm trên bản sao dữ liệu** | `clean_data.py` chạy độc lập trên bản sao đủ 3.921 dòng, tạo backup đủ 3.921 dòng, giữ 1.305, xuất 2.616 dòng loại. Có 32 dòng bị lọc địa lý mà địa chỉ chứa rõ “Bắc Giang”, một địa bàn của bộ sinh query lưu trú. |
| **Chưa hoàn thiện khi chạy nguyên trạng trên Linux** | `build_fnb_analysis.py` lỗi `FileNotFoundError` vì đường dẫn Excel ghi cứng dấu `\` của Windows. Trong thư mục tạm, cung cấp đúng tên tệp literal mà script yêu cầu thì sinh đủ bốn JSON. Bộ query và báo cáo độ phủ khớp bản lưu, hai file phân loại khớp nội dung khi đối chiếu theo tên category. [Điểm đọc Excel](../build_fnb_analysis.py#L13) |
| **Chưa kiểm chứng ngoài thực tế** | Selector của Maps hiện tại, tìm email trên website/MXH và công cụ tìm kiếm công cộng, hiệu lực phiên Google, proxy, khôi phục sau mất tiến trình giữa hai lần ghi, độ chính xác và hiệu suất nhiều worker. Dữ liệu có sẵn chứng minh có kết quả lịch sử, chưa xác lập tỷ lệ thành công của phiên bản này trên dịch vụ hiện tại. |

Các phép thử có ghi đều dùng thư mục tạm, dữ liệu giả hoặc bản sao. Task 01 không gọi website bên ngoài để lấy dữ liệu, không sửa source và không cài đặt hay thay đổi thư viện.

## 6. Điều kiện vận hành trên máy ảo Codex

- **Thư mục làm việc và quyền ghi.** Chạy các CLI từ `/workspace/Vendor_Scrapper`. Bộ điều phối tìm script theo `os.getcwd()`, sinh file query, worker, log, cờ, khóa và file tạm. Cần quyền ghi thư mục đích và đủ chỗ cho nhiều bản JSON cùng tồn tại. Một số tiện ích, như clean, thống kê và xuất Excel, lại dùng đường dẫn theo `__file__`. [Nạp scraper](../run.py#L67) · [Đường dẫn của cleaner](../clean_data.py#L47)
- **Runtime đã có.** Đã kiểm tra Debian 13 x86-64, Python 3.12.14 tại `/workspace/.vendor-scrapper/venv/bin/python`, Playwright 1.65.3, pandas 3.1.2, NumPy 2.5.5 và openpyxl 3.1.5. Đọc Maps, backfill, thậm chí import khóa để clean/merge cần Playwright. Xuất XLSX cần pandas/openpyxl, phân tích F&B còn import NumPy. Metadata của NumPy đang cài yêu cầu Python ≥3.12, nên “Python 3.9+” trong README chưa đủ để tái tạo nguyên bộ phiên bản này. [Import của cleaner](../clean_data.py#L54) · [Xuất Excel](../export_excel.py#L4) · [Phân tích F&B](../build_fnb_analysis.py#L7)
- **Trình duyệt.** Trong shell kiểm tra, Playwright tìm ở cache mặc định và báo thiếu executable. Đặt `PLAYWRIGHT_BROWSERS_PATH=/workspace/.vendor-scrapper/browsers` cho tiến trình đã khởi chạy được Chromium 159.0.8154.6 ở chế độ headless. Chế độ có cửa sổ (`--show` và đăng nhập thủ công) cần phiên đồ họa, shell kiểm tra chưa có `DISPLAY`. Profile master và `proxies.txt` là tùy chọn, đều vắng ở checkout này. [Khởi tạo Chromium](../map_scraper_restaurant.py#L694) · [Đăng nhập](../login_account.py#L24)
- **Mạng và giao diện vận hành.** Cloud báo chính sách outbound không hạn chế. Scrape thực cần truy cập được Google Maps. Harvest thực còn phụ thuộc website của cơ sở, MXH và dịch vụ tìm kiếm theo nhánh. Menu `.bat` dùng cú pháp của `cmd.exe` và lệnh Windows như `explorer`. Trên Linux, điểm vào là CLI Python. Mẫu dưới đây chỉ đọc trợ giúp và thống kê. [Menu](../MENU_CHAY.bat) · [Các nguồn của harvester](../email_harvester_v3.py#L1198)

```bash
cd /workspace/Vendor_Scrapper
export PLAYWRIGHT_BROWSERS_PATH=/workspace/.vendor-scrapper/browsers
/workspace/.vendor-scrapper/venv/bin/python -B run.py --help
/workspace/.vendor-scrapper/venv/bin/python -B thong_ke.py
```

## 7. Nội dung cần nghiên cứu và đề xuất Task 02

**Đề xuất Task 02 — Kiểm định chất lượng dữ liệu và khả năng khôi phục.**

1. **Địa bàn và loại hình nào phải được giữ?** Lấy mẫu phân tầng từ nhóm giữ và nhóm loại, gồm Bắc Ninh, Bắc Giang, địa danh có chữ “Lào” và ngành mơ hồ. Đối chiếu nhãn thủ công, báo cáo số loại nhầm, giữ nhầm và lý do theo từng quy tắc. Đây là điều kiện để diễn giải đúng 2.616 dòng bị loại.
2. **Checkpoint và merge có bảo toàn dữ liệu khi chạy lại không?** Trên bản sao, kiểm tra tình huống dừng giữa hai lần ghi, đổi số worker, đổi bộ query, file tổng lỗi và worker thoát lỗi. Đối chiếu khóa địa điểm, số dòng và trạng thái trước/sau. Làm rõ xuất xứ `data1.json`, quan hệ các backup và phạm vi cần giữ của dữ liệu lịch sử.
3. **Hiệu quả ngoài thực tế là bao nhiêu?** Trong một đợt thử nhỏ có phạm vi được duyệt, đo riêng số truy vấn, URL duy nhất, bản ghi hợp lệ, email đúng doanh nghiệp, thời gian và RAM với 1–2 worker. Kiểm tra selector và phiên đăng nhập ở đúng các nhánh chưa thử. Đầu ra Task 02 nên là bảng số liệu nền và danh sách vấn đề xếp theo tác động.

Task 01 kết thúc tại báo cáo này.
