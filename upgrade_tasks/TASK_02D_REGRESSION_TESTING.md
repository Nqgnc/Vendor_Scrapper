# Task 02D – Kiểm thử hồi quy sau tái cấu trúc

**Kết luận ngày 10/12/2026: đủ điều kiện chuyển sang Task 02E để sửa bảo toàn dữ liệu.** Có một lỗi hồi quy về import động ảnh hưởng năm launcher; đã sửa và kiểm lại. Không còn hồi quy mở trong bộ thử. **Lỗi P0 ghi đè file tổng hỏng vẫn tái hiện được ở cả hai phiên bản**. Kết luận này chỉ áp dụng cho cổng tái cấu trúc. Vận hành Maps thật và độ ổn định dài hạn chưa được nghiệm thu.

## Đối chứng và cách chạy

- Đối chứng 02B là bản giải nén độc lập từ `/workspace/Vendor_Scrapper_backup_02c/post_02b.tar.gz`, đã kiểm SHA-256 `7cf1fc3aa87466678ca2b567dbe4332e3e078b1e428d0d70492974f094443b3d`. Bản kiểm thử 02C là working tree trên branch work, HEAD `a20b9383820d9e80c7fc351002e86ab46cdc2a5c` cùng các thay đổi chưa commit.
- Snapshot **trước khi sửa lỗi 02D**, gồm cả .git và working tree: `/workspace/Vendor_Scrapper_backup_02d/post_02c.tar.gz`, SHA-256 `aef42480f257d8a5fc451f763f644c5722b8b17ec1a2fc279211c570dda7ec55`. Đã giải nén thử, kiểm 78/78 file ngoài .git và đối chiếu Git status chi tiết. Thư mục backup cùng VM có manifest `before.sha256` và checksum gói.
- CPython 3.12.14, Playwright 1.65.3, Chromium 159.0.8154.6. Cùng fixture Q1–Q4 được đưa vào đầu điều phối của từng bản lúc chạy. Phép kiểm riêng gọi nguyên hàm 9.310 query. Worker, subprocess, browser, ghi cờ, output và merge đều chạy thật trong bản sao tạm có đường dẫn chứa khoảng trắng. Browser ở chế độ offline, route trả HTML tìm kiếm/chi tiết, profile đăng nhập chỉ dùng marker giả.
- Deadline 75 giây mỗi lệnh tích hợp; bộ thử ghép cặp rút ngắn sleep Python của hai phiên bản xuống tối đa 35 ms để kiểm hành vi. Các bài smoke gốc của 02B và 02C chạy riêng với thời gian chờ gốc. Không dùng kết quả này làm số liệu hiệu suất. [Suite ghép cặp](evidence_02d/paired_suite.py) · [Fixture](evidence_02d/fixture_hook.py) · [Log 02B](evidence_02d/cli-02B.log) · [Log 02C](evidence_02d/cli-02C.log)

## Kết quả từng ca

Trạng thái dưới đây là trạng thái cuối sau sửa. Mỗi hàng là một ca, kể cả khi ca đối chiếu nhiều tham số.

| Ca | Mong đợi | Thực tế trước/sau tái cấu trúc | Trạng thái |
|---|---|---|---|
| D01.1 · Query | Khớp nội dung, số lượng, thứ tự 02A | Cả hai sinh 9.310 chuỗi phân biệt. Danh sách 02C tuần tự hóa khớp từng byte baseline, hash 05dcfebf…cb699. | PASS |
| D01.2 · Dữ liệu, cờ và lịch sử | Không ghi vào sản xuất | Tổng 14.711 dòng, hash 3197d3e9…3883a; cả sáu file runtime khớp 02A. Tám UNKNOWN và tất cả báo cáo/bằng chứng có trước giữ nguyên byte. | PASS |
| D02.1 · Bộ lọc, query có loại vùng, helper | Bảo toàn hành vi 02B | Cùng kết quả cho 8 cặp tên/category, query loại Khánh Hòa và 3 phép clean text/tên URL/Place ID. Có cả mẫu “NH An” bị loại, “Vịnh Vân Phong” được giữ như trong 01B; PASS ở đây chỉ xét tương đương. | PASS |
| D02.2 · Định danh | URL rỗng, Place ID, FID và fallback cho cùng khóa giữa hai bản | Bảy đầu vào, hai dãy khóa khớp. | PASS |
| D02.3 · Phân biệt CID | cid=101 và cid=202 cần hai khóa | Cả hai bản trả cùng đường dẫn /maps/. Phù hợp T01B-D3. | KNOWN ISSUE |
| D02.4 · Selector category | Đọc nhãn chuẩn và tránh lấy số sao | Chromium thật đọc “Vietnamese restaurant” ở selector chuẩn, bỏ chuỗi “4.4” ở cả hai bản. | PASS |
| D02.5 · Category hiện ngoài selector | Lưu category có hiển thị | Cùng trả rỗng cho category trong span. Phù hợp T01B-E3. | KNOWN ISSUE |
| D03.1 · Cwd và tên có khoảng trắng | Đúng file đích khi chạy từ gốc hoặc cwd khác | Cả hai chạy ở project có khoảng trắng; 02C ghi đủ bốn dòng ở đích tương đối và tuyệt đối từ cwd ngoài. Cwd ngoài trống. | PASS |
| D03.2 · Thiếu/xung đột layout | Dừng trước khi cấp việc | 02C từ chối thư mục cờ bị thiếu và links_workers cũ ở gốc; không tự tạo lại cờ. Đây là bảo vệ mới của 02C. | PASS |
| D03.3 · Đổi --output sau khi hoàn tất | Đích mới có dữ liệu hoặc báo không tương thích | Hai bản đều dùng lại cờ cũ và ghi 0 dòng vào đích mới, cả khi dùng tên tương đối và tuyệt đối. | KNOWN ISSUE |
| D04.1 · CLI bị rút hoặc không hợp lệ | Exit khác 0 trước khi khởi chạy | Smoke kiểm hotel, harvest và các launcher cũ. Bốn ca bổ sung (cờ lạ, loại sai, workers không phải số, thiếu lựa chọn) trả 2 ở cả hai bản; bẫy subprocess không kích hoạt. | PASS |
| D04.2 · Import động năm launcher | Caller giữ đối tượng module_from_spec vẫn dùng được API | 02B đạt 5/5, 02C ban đầu 0/5. Sau sửa đạt 5/5 cả khi nạp từ cwd ngoài trong interpreter -I; đã gọi trực tiếp mã nghiệp vụ/tiện ích. | PASS |
| D05.1 · Luồng đầy đủ | Từ feed đến JSON 12 trường khớp đáp án | Cả hai đọc bốn trang chi tiết; từng dòng được assert đủ khóa, stt, tên, ngành, số điện thoại, địa chỉ, URL, website. Có sao trên HTML nhưng totalScore vẫn rỗng cùng bốn trường còn lại. Không mở website đích. | PASS |
| D06.1 · Resume đã xong | Không tải lại | Sau 4 worker: 4 dòng giữ nguyên, 0 lượt mở thêm ở cả hai bản. | PASS |
| D06.2 · Resume giữa bước tìm link | Từ cờ query 2/4 và hai link đã ghi, chỉ tìm phần còn lại | Cả hai chỉ tìm Q3, Q4; giữ Q1 và Q2 để đọc chi tiết. | PASS |
| D06.3 · Worker dừng giữa chi tiết | Ghi phần hoàn thành, resume đúng mục sau | SIGINT thật khi mở Q1: mỗi bản lưu 1 dòng, chỉ mục 0, chưa có .done; chạy lại chỉ mở Q2–Q4, đủ 4 dòng. | PASS |
| D06.4 · Worker có output chưa gộp | Điều phối thu hồi output, không mất khóa | Hai bản gộp đủ 4 dòng, 0 lượt mở thêm. | PASS |
| D06.5 · Đổi số worker với trạng thái dở | Giữ được cả phần việc chưa cấp lại | Tạo trạng thái W1 đã xong nửa đầu của cấu hình 2, chưa có cờ W2. Chạy 1 worker chỉ có Q1, Q2 ở cả hai bản; Q3, Q4 bị bỏ. | KNOWN ISSUE |
| D06.6 · P0 tổng hỏng, worker có dòng | Báo lỗi, giữ nguyên byte để phục hồi | Cả hai ghi đè tổng lỗi chứa BASE bằng 4 dòng fixture. | KNOWN ISSUE |
| D06.7 · P0 tổng hỏng, worker rỗng | Giữ tổng hỏng để phục hồi | Cùng thay tổng bằng mảng rỗng. Tái hiện 01A-T20b. | KNOWN ISSUE |
| D07.1 · 1 worker | Đúng phân công, link/cờ, merge và kết thúc | Mỗi bản 1 PID, phần [Q1,Q2,Q3,Q4], đủ 4 khóa. | PASS |
| D07.2 · 2 worker | Như trên, phần thứ hai đảo thứ tự | Mỗi bản 2 PID, phần [Q1,Q2] và [Q4,Q3], đủ 4 khóa. | PASS |
| D07.3 · 4 worker | Mỗi worker ghi đúng bộ file, không mất dữ liệu | Mỗi bản 4 PID, mỗi phần một query; kiểm riêng processed_keys, link, .merged và PID đã thoát. 4 dòng đúng đáp án. | PASS |
| D08.1 · Excel và thống kê | Đọc đúng tổng, link và cờ | Workbook cả hai bản 5 hàng × 12 cột; thống kê hiển thị 4 địa điểm và tiến độ. Launcher cũ và module mới được kiểm qua smoke. | PASS |
| D08.2 · Profile | Nhận cờ kích hoạt và sao chép riêng cho hai worker | Hai bản nhận marker giả, tạo hai bản riêng, bỏ Cache. Đường dẫn sau 02C nằm trong runtime/. | PASS |
| D08.3 · Git | Mã, báo cáo và runtime cần bảo vệ nhìn thấy được | check-ignore --no-index kiểm các module, test, chứng cứ và sáu file runtime; cache/log vận hành/profile/tmp/lock bị ignore như dự kiến. Tám UNKNOWN còn trong index. | PASS |
| D08.4 · Windows và đăng nhập thật | Menu và phiên tương tác hoạt động trên máy tương ứng | Chưa có phiên Windows hoặc profile thật trong phép thử Linux ngoại tuyến. | UNKNOWN |

**Tổng 27 ca: 20 PASS, 0 REGRESSION còn mở, 6 KNOWN ISSUE, 1 UNKNOWN.** Một REGRESSION ban đầu đã đóng ở D04.2. Hai tập JSON kết quả tích hợp ghép cặp khớp từng byte, kể cả các kết quả sai đã được ghi KNOWN ISSUE. [Kết quả 02B](evidence_02d/paired-02B.json) · [Kết quả 02C](evidence_02d/paired-02C.json) · [Đối chứng module](evidence_02d/module-current.json) · [Smoke 02B](evidence_02d/reference-smoke.log) · [Smoke 02C](evidence_02d/current-smoke.log) · [Integrity và hash đầy đủ](evidence_02d/integrity.json)

## Lỗi mới đã sửa và kiểm tra sau sửa

Các shim run.py, map_scraper_restaurant.py, export_excel.py, thong_ke.py và login_account.py của 02C chỉ thay mục trong sys.modules. Caller giữ biến module ban đầu sau exec_module vẫn nhìn thấy vỏ rỗng; khi nạp bằng đường dẫn tuyệt đối từ cwd ngoài, Python cũng có thể chưa có gốc dự án trong sys.path. Bản sửa chuyển tiếp tra cứu thuộc tính của wrapper tới implementation, bổ sung gốc dự án trong thời gian import khi cần và trả lại sys.path sau đó. Vẫn giữ alias cho import thông thường. Ca tái kiểm dùng Python -I, thử query, chia việc, hàm login, thống kê và xuất workbook thật trên dữ liệu giả. Chạy lại smoke và suite ghép cặp sau sửa. [Trước sửa](evidence_02d/dynamic-current-before.txt) · [Sau sửa](evidence_02d/dynamic-current-after.txt) · [Mã tái hiện](evidence_02d/dynamic_external.py)

Trong 78 file có trước task, 73 file giữ nguyên byte và năm launcher thay đổi có chủ đích. Dữ liệu ghi thử, kể cả tổng JSON cố ý làm hỏng, nằm trong thư mục tạm. Không dùng dữ liệu sản xuất hoặc profile thật để launch, merge hay export.

## Chuyển tiếp

- **02E:** ưu tiên hai ca P0 khi merge tổng hỏng và ràng buộc checkpoint với đích xuất. Theo dõi cả việc đổi số worker cùng 02F. Các ca P0 trên có bằng chứng tái hiện, không còn ca P0 thiếu kết quả trong phạm vi này.
- **02J, 02K:** xử lý va chạm CID, độ chính xác bộ lọc và selector thiếu trường. Tính tương đương trước/sau chưa xác nhận độ chính xác thực địa.
- **02R, 02S:** xác minh Maps thật và thời gian chạy dài theo lộ trình. Bốn worker ở D07 là phép thử chức năng ngắn trên bốn query giả. Task 02D dừng tại cổng đánh giá; chưa triển khai 02E.

Để tái chạy, dùng venv dự án với PYTHONDONTWRITEBYTECODE=1. Chạy paired_suite.py với hai đối số là thư mục đối chứng đã giải nén và gốc 02C; mỗi lượt tự tạo bản sao code tạm và ghi log vào thư mục bằng chứng. Các probe module dùng PYTHONPATH trỏ tới đúng phiên bản và PLAYWRIGHT_BROWSERS_PATH của dự án. Probe động dùng Python -IB với đối số là gốc của phiên bản cần kiểm tra.
