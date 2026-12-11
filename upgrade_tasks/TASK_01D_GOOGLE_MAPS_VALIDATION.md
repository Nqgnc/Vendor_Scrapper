# Task 01D – Kiểm chứng worker nhà hàng trên Google Maps

**Kết quả ngày 10/12/2026: INCOMPLETE.** Với query **“bistro xã Phước Trung Bác Ái Ninh Thuận”**, Google Maps hiển thị 23 URL địa điểm phân biệt trong các mẫu DOM. Worker lưu 22 URL, đạt **22/23 = 95,65% trên tập quan sát**. URL còn lại bị loại theo từ “resort” trong tên. Chưa có căn cứ kết luận worker bỏ sót một *nhà hàng hợp lệ*, hoặc tỷ lệ này áp dụng cho các query khác.

## Điều kiện và giới hạn truy cập

- Checkout `/workspace/Vendor_Scrapper`, commit `a20b9383820d9e80c7fc351002e86ab46cdc2a5c`. Bộ thử lấy phần tử cuối của hàm gốc `build_full_query_list()`, kiểm tra query giải mã từ URL trùng nguyên văn và gọi trực tiếp `scrape_google_maps_multi` một lần. Một worker, headless, `--no-auth`, CPython 3.12.14, Playwright 1.65.3, Chromium 159.0.8154.6. Thư mục bằng chứng mới, khởi đầu 0 link, 0 dòng, ngưỡng worker 100.000; bộ thử giới hạn mở tối đa hai địa điểm. [Đầu vào](evidence_01d/query.json) · [Bộ thử thực tế](evidence_01d/probe.py)
- Bằng chứng hạn chế xuất hiện ngay ở mẫu DOM đầu tiên tại **3,897 s**: “You're seeing a limited view of Google Maps”. Bộ phát hiện tự động trong bộ thử thiếu cụm “limited view”, nên worker tiếp tục cuộn trước khi được dừng thủ công bằng SIGTERM. Đây là sai lệch của **bộ thử**. Các mẫu sau mốc này là dữ liệu đã ghi trước khi ngắt. Không mở lại phiên, không xử lý CAPTCHA, không mở trang chi tiết hay website bên ngoài. [Sự kiện gốc](evidence_01d/events.jsonl)
- Kế thừa điều phối của [Task 01](TASK_01_CODE_UNDERSTANDING.md), quy tắc diễn giải checkpoint của [01A](TASK_01A_DATA_INTEGRITY.md), giới hạn selector của [01B](TASK_01B_DATA_QUALITY.md), mẫu số gồm mọi link trước lọc của [01B.1](TASK_01B1_BUSINESS_LOGIC.md) và runtime, rủi ro tải muộn của [01C](TASK_01C_VM_ENVIRONMENT.md).

## Tìm kiếm, cuộn và đối soát

Điều hướng query trả HTTP 200, đạt DOMContentLoaded sau **0,910 s**. Feed cùng 6 thẻ kết quả đã có ở mốc 3,897 s tính từ đầu bộ thử; không lấy được thời điểm feed xuất hiện lần đầu. Mỗi mẫu dưới đây gồm các thẻ link trong DOM ngay sau lần quét của worker và danh sách worker chấp nhận trong cùng vòng. Phép đối chứng dùng cùng trang và cùng phiên. [Log worker](evidence_01d/worker.log) · [DOM, URL và thời gian](evidence_01d/events.jsonl)

| Giây từ đầu bộ thử | Thẻ link DOM | URL phân biệt | URL mới trong tập đối chứng | Link mới worker nhận | Worker lũy kế |
|---:|---:|---:|---:|---:|---:|
| 3,897 | 6 | 6 | 6 | 6 | 6 |
| 5,224 | 12 | 12 | 6 | 6 | 12 |
| 6,621 | 18 | 18 | 6 | 6 | 18 |
| 8,167 | 20 | 20 | 2 | 1 | 19 |
| 9,436 | 20 | 20 | 0 | 0 | 19 |
| 10,721 | 20 | 20 | 0 | 0 | 19 |
| 12,007 | 26 | 23 | 3 | 3 | 22 |
| 13,327 | 26 | 23 | 0 | 0 | 22 |
| 14,668 | 26 | 23 | 0 | 0 | 22 |

Chín lần đếm chứng minh worker đã đi qua **ít nhất 8 vòng cuộn** giữa các lần đếm. Chưa đo trực tiếp thao tác cuộn cuối trước SIGTERM. Sau hai lần số đếm đứng ở 19, worker vẫn nhận thêm 3 link. Từ 12,007 s, Maps hiện “You've reached the end of the list” **đồng thời** với cảnh báo giới hạn. Đây là dấu cuối của danh sách Maps đang hiển thị trong phiên hạn chế. Worker bị dừng từ bên ngoài trước khi log ghi điều kiện tự dừng bốn lần không tăng. Khả năng có thêm link sau khi worker dừng là **UNKNOWN**; không có cửa sổ quan sát sau dừng. [Vòng cuộn của worker](../map_scraper_restaurant.py#L796)

| Đối soát trên URL đầy đủ | Số lượng |
|---|---:|
| Hợp URL ở chín mẫu DOM / số khóa địa điểm theo hàm gốc | 23 / 23 |
| URL đã ghi ra file / URL chung với tập đối chứng | 22 / 22 |
| Chỉ có ở file worker / chỉ có ở tập đối chứng | 0 / 1 |
| Độ bao phủ URL quan sát trước lọc | 95,65% |

**Link chênh lệch duy nhất** là “Hòn Cò Resort - Cà Ná”, FID `0x3177296c9d644477:0xcb7e2e686a94dce8`. Giải mã tên URL bằng hàm gốc rồi áp dụng danh sách cấm cho đúng một từ khớp là `resort`. Khóa này khác cả 22 khóa đã lưu. Việc loại xảy ra trước khi mở chi tiết. Có thể quy **1 link cho lọc sớm**, **0 chênh lệch đã quan sát** cho timeout, dừng cuộn hoặc trùng định danh. Ba lần lặp URL ở mẫu DOM cuối không làm tăng mẫu số. Phân loại nghiệp vụ cuối cùng của địa điểm chưa kiểm chứng. [URL Maps của địa điểm](https://www.google.com/maps/place/H%C3%B2n+C%C3%B2+Resort+-+C%C3%A0+N%C3%A1/data=!4m10!3m9!1s0x3177296c9d644477:0xcb7e2e686a94dce8!5m2!4m1!1i2!8m2!3d11.3341054!4d108.8731776!16s%2Fg%2F1wf1_b44!19sChIJd0RknWwpdzER6NyUamgufss) · [Nhánh loại sớm](../map_scraper_restaurant.py#L806) · [22 URL đã lưu](evidence_01d/links_workers/links_restaurant_worker1.json)

## Chi tiết, cấu trúc JSON và tiến độ

**0 trang chi tiết, 0 bản ghi JSON để đối chiếu.** Sáu trường `title`, `cuisineType`, `phone`, `address`, `url`, `website` đều **UNKNOWN** trên Maps thật trong phiên này. Không dùng thông tin thẻ danh sách thay cho trang chi tiết.

Theo source, worker tạo 12 khóa, đánh số `stt` bằng số nguyên và khởi tạo `email`, `facebook`, `instagram`, `source` bằng chuỗi rỗng. Riêng `totalScore` có thể nhận số sao dạng chuỗi, nên yêu cầu *luôn để trống năm trường* **FAIL khi đối chiếu source**. Số khóa, kiểu dữ liệu, giá trị trống và số thứ tự trên bản ghi thực đều **UNKNOWN**. [Đọc số sao](../map_scraper_restaurant.py#L1018) · [Tạo bản ghi](../map_scraper_restaurant.py#L1053)

Trên đĩa, file link được ghi ở mốc 12 rồi 22 URL. Khi ngắt, thư mục Flag_Worker/ và crawl_data/ đều rỗng. Không có JSON địa điểm, checkpoint, cờ completed hoặc .done. Trạng thái quan sát phù hợp với việc worker còn ở bước 1 khi nhận SIGTERM. Không có bằng chứng để đánh giá độ tin cậy của completed khi worker kết thúc tự nhiên trong phiên này. Log có 215 request ảnh và 12 request font báo ERR_FAILED, phù hợp với cấu hình chặn tài nguyên; có 24 XHR báo ERR_ABORTED, chưa xác định tác động. Không có timeout điều hướng query trong log. Chưa chụp được ảnh vì điểm chụp dự kiến nằm sau khi worker tự dừng cuộn. [Chính sách tài nguyên](../map_scraper_restaurant.py#L482) · [Ghi link, cờ query](../map_scraper_restaurant.py#L824) · [Đánh dấu hoàn tất](../map_scraper_restaurant.py#L1130)

## Các ca kiểm định

| Ca | Trạng thái | Căn cứ |
|---|---|---|
| D01 · Query nguyên văn, đúng runtime và chỉ một worker | PASS | exact=true, một điều hướng tìm kiếm, log Worker 1 |
| D02 · Tải được feed và phát hiện link mới khi cuộn | PASS | 6 → 23 URL phân biệt trong cùng phiên |
| D03 · Ghi nhận mọi URL Maps đã hiển thị trước khi loại theo ngành | FAIL | 22/23 URL, thiếu bằng chứng quyết định loại trong trạng thái của worker |
| D04 · Tự xác nhận đã hết danh sách, kiểm tra sau dừng | UNKNOWN | Có dấu cuối trên giao diện hạn chế; chưa tới điểm tự dừng |
| D05 · Sáu trường Maps, 12 khóa đúng kiểu, số thứ tự và giá trị trống trên JSON thực | UNKNOWN | 0 trang chi tiết |
| D06 · Source bảo đảm năm trường luôn rỗng | FAIL | totalScore có nhánh ghi số sao |
| D07 · File link phản ánh tập worker đã nhận tại lần ghi cuối | PASS | 22/22 URL khớp; không có URL ngoài đối chứng |
| D08 · completed và .done khi hoàn tất tự nhiên | UNKNOWN | Phiên bị ngắt khi chưa ghi checkpoint |
| D09 · Bộ thử tự dừng ngay khi Maps báo limited view | FAIL | Thiếu điều kiện nhận diện; đã dừng thủ công |

## Ưu tiên đề xuất cho Task 02

1. Ghi nhận quan hệ query–link trước khi lọc, lưu khóa và lý do loại riêng với kết quả chi tiết. Ca D03 cung cấp một URL cụ thể để nghiệm thu.
2. Phân biệt danh sách hạn chế, đến cuối, tải chậm và lỗi. Dừng ngay khi thấy thông báo hạn chế; kiểm thử bộ phát hiện với chính văn bản đã ghi. Chỉ xác nhận hoàn tất khi đủ bằng chứng cuối danh sách và đối soát được mọi link. Ca D04 còn mở.
3. Đối chiếu checkpoint với link trên đĩa và các kết quả đang chờ, kế thừa lỗi mất tiến độ và merge P0 của Task 01A. Giữ nguyên cấu trúc JSON nghiệp vụ.
4. Bảo đảm totalScore luôn rỗng; nghiệm thu cả sáu trường theo trang chi tiết trong một phiên được phép. Phiên này chưa cung cấp số liệu độ chính xác của bất kỳ trường chi tiết nào.
