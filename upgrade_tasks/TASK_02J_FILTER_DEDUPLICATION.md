# Task 02J — Bộ lọc nhà hàng và nhận diện trùng lặp

**Kết luận:** Đủ điều kiện nghiệm thu chức năng ngoại tuyến của Task 02J. Bộ lọc giữ được 37/38 nhà hàng có nhãn, không giữ nhầm mẫu âm nào trong 18 mẫu. Ca dương còn lại được lưu để xét lại. Với các URL có cùng định danh được xác minh, 4 Worker có thể dùng chung một Place mà vẫn truy ngược được từng query và từng URL. Khả năng đọc bằng chứng danh tính từ Google Maps thực tế vẫn là **UNKNOWN**.

## 1. Phạm vi và bảo toàn

Working tree sau 02I tại commit nền `a20b9383820d9e80c7fc351002e86ab46cdc2a5c`. Trước khi sửa, đã tạo và giải nén thử `/workspace/Vendor_Scrapper_backup_02j/post_02i.tar.gz`, SHA-256 `ce00d17fd1fa7a83d626075512d65a2573ce9c1dd6fed90755411bfcc0621155`. Đã đối chiếu 333 file phục hồi, 228 file gốc ngoài Git, gồm 8 file UNKNOWN. File tổng 14.711 dòng và 6 file runtime khớp checksum. Cả 9.310 query khớp từng byte và thứ tự với baseline 02A, SHA-256 `05dcfebfbd68505b83fa5c025075230096cdcb2636581d4c3c3102cf231cb699`. SQLite chạy trên file tạm. JSON sản xuất giữ nguyên. [Đối chứng](evidence_02j/integrity.json)

## 2. Nguyên nhân và thay đổi

| Thành phần | Nguyên nhân cũ và xử lý ở 02J |
|---|---|
| Thu URL | Worker JSON từng loại theo slug, khiến “game” chặn Marugame và tên chứa “resort” bị bỏ trước khi đọc trang. Ở bước tìm kiếm, chỉ kiểm tra tuyến URL Maps, giữ nguyên href và chống lặp URL nguyên văn. Adapter tìm kiếm SQLite của 02G đã giữ URL thô. [Worker JSON](../restaurant/maps_scraper.py) · [Adapter DOM](../restaurant/maps_dom.js) |
| Phân loại chi tiết | Bộ lọc cũ cắt tên ≤2 ký tự trước category, dùng chuỗi con và có ngoại lệ rời rạc. `classify_detail` chuẩn hóa Unicode, dấu, chữ đ và biên từ. Category ngoài ngành cụ thể hoặc cụm cung ứng rõ ràng là bằng chứng loại. Tên cung ứng mâu thuẫn category nhà hàng chuyển REVIEW. Category ăn uống đủ để giữ “An”. Khi category yếu, xét cụm tên, món, thương hiệu và mô tả phục vụ tại chỗ. Chỉ có tên resort hoặc thiếu liên hệ chưa đủ căn cứ loại. Địa chỉ dùng để phát hiện mâu thuẫn dữ liệu khi đối soát, không suy đoán ngành từ tỉnh. [Bộ lọc](../restaurant/filters.py) |
| Danh tính | Khóa cũ bỏ query string khi không đọc được ID, khiến hai CID thành cùng `/maps/`. `maps_key` nhận PID nguyên dạng phân biệt hoa thường, cặp FID hex đầy đủ và CID thập phân dương uint64. Phân tích tham số URL, ràng buộc HTTPS, host, tuyến Maps, loại bằng chứng định danh mơ hồ. URL thiếu khóa mạnh giữ riêng. JSON dùng `operational_key` trong Worker và merge, duy trì khả năng đọc checkpoint có PID ngắn cũ. [Định danh](../restaurant/identity.py) · [Merge JSON](../restaurant/orchestrator.py) |
| Bằng chứng Alias | Profile v5 `restaurant-quality/1` bổ sung `maps_identifier` có khóa chính (kind,value), duy nhất (place_id,kind), khóa ngoại Place và URL bằng chứng. Chỉ tra ứng viên qua index. Khi mở trang, adapter phải cung cấp record gắn đúng URL gốc, tiêu đề, URL cuối trên Maps và xác nhận đây là trang chi tiết. Hai họ ID khác nhau cần tham chiếu cùng Place trên chính trang. Hai ID mâu thuẫn cùng họ hoặc hai ứng viên khác Place chuyển REVIEW. Tên, số, website, tọa độ và phần đuôi FID không xác lập Alias. [Quyết định và đối soát](../restaurant/quality.py) |
| Ghi và phục hồi | Tra index trước khi mở trang. Sau khi đọc ngoài transaction, kiểm tra lease và đối soát lại trong transaction ghi của 02H. Chỉ bổ sung trường thiếu. Nếu hai giá trị không rỗng khác nhau, giữ cả payload đến và bằng chứng ở link chờ xét. URL gốc, cạnh observation, URL chuẩn của Alias và 12 trường JSON vẫn truy xuất được. Giữ retry budget, backoff, pause toàn phiên và advance_link của 02I. Các Worker có thể cùng mở trước lần commit đầu tiên nhưng cùng định danh chỉ tạo một Place. [Link Store](../restaurant/link_store.py) · [Recovery](../restaurant/recovery.py) |
| Tương thích | Khởi tạo bằng `query_queue.initialize(..., detail_profile="restaurant-quality/1", partitions=4)` trên phiên mới. Trên bản sao v5 cùng profile chưa có index, yêu cầu `migrate_copy=True`. Profile khác bị kiểm tra ràng buộc phiên. Bản sao thử có Place, Alias và query hoàn thành từ code 02I giữ nguyên các bảng nghiệp vụ sau migration, index mới ban đầu rỗng. JSON hiện dùng classifier ba trạng thái, giữ URL và lý do REVIEW trong checkpoint và ngăn phát hành .done. Các liên kết Query–Link–Place và index dùng chung giữa Worker thuộc profile SQLite. [Khởi tạo](../restaurant/query_queue.py) · [Kiểm thử migration](../tests/test_quality.py) |

## 3. Chất lượng phân loại

63 lượt đối chứng gồm 34 dòng R/X có mã truy nguyên về 01B, 24 fixture B01–24, một ca resort chưa xác minh từ 01D và bốn fixture bổ sung. Có 38 dương, 18 âm và 7 UNKNOWN. Nhãn có trước khi chấm. B20/21 dựng lại hai phản ví dụ lịch sử nên các lượt đánh giá không độc lập thống kê. Recall tính trên toàn bộ 38 mẫu dương, kể cả khi chương trình yêu cầu xét lại. UNKNOWN được thống kê riêng. [Nhãn](evidence_02j/labels.json) · [Quyết định từng dòng](evidence_02j/scores.json) · [Nhãn nguồn](TASK_01B_DATA_QUALITY.md)

| Luồng chấm cùng bộ mẫu | TP | FP | Dương chưa nhận | Precision | Recall | F1 | REVIEW / 63 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Cũ, lọc slug rồi lọc chi tiết | 30 | 5 | 8 | 85,71% | 78,95% | 82,19% | 0 |
| 02I, chỉ hàm chi tiết | 32 | 5 | 6 | 86,49% | 84,21% | 85,33% | 0 |
| 02J | 37 | 0 | 1 | 100% | 97,37% | 98,67% | 6 (9,52%) |

Trong 6 REVIEW có 1 dương (Atelier Nami), 1 âm (Atelier Sora) và 4 UNKNOWN. Hai tên Atelier đều thiếu category và mô tả nên chỉ tên riêng không đủ phân biệt. Số nhà hàng có nhãn thực sự bị quyết định REJECTED là **0**. Trong 7 UNKNOWN, 3 bị hệ thống loại theo category, 4 chờ xét, chưa có nhãn xác nhận để chấm đúng/sai. Mẫu phân tầng và phản ví dụ có chủ đích chỉ đo hồi quy.

## 4. Kết quả kiểm thử

| Ca | Trạng thái | Bằng chứng |
|---|---|---|
| J01, J02, J03 | PASS | 24/24 fixture 01B. Có dấu/không dấu, “Phong”, “Điện Biên Phủ Quán”, tên nước ngoài và Marugame. |
| J04, J05 | PASS | “An” + Restaurant được giữ, tên resort đơn lẻ vào REVIEW, khách sạn có mô tả phục vụ món ăn được giữ. |
| J06, J07 | PASS tiêu chí bảo toàn | 0 FP, 0 loại cứng nhà hàng, 1 dương chờ xét. Chi tiết ở bảng chất lượng. |
| J08, J09 | PASS | PID/FID/CID, URL không có ID, CID khác nhau, tràn số, ID mâu thuẫn, host ngoài phạm vi và FID chung phần đuôi. |
| J10, J11 | PASS | Alias cùng loại ID, khác họ có/thiếu bằng chứng. Chi nhánh khác CID và hai URL thiếu ID giữ riêng dù trùng tiêu đề. Lỗi selector vào RETRY_PENDING. |
| J12, J14 | PASS | 8 URL × 2 query giữ đủ 16 cạnh, 4 Place, giữ số điện thoại bổ sung, lưu riêng giá trị mâu thuẫn, query còn cạnh REVIEW ở DISCOVERED. |
| J13 | PASS | Ép 1/2/4 tiến trình cùng đọc trước commit, mỗi lần đúng 1 Place và 0/1/3 Alias, toàn bộ query hoàn thành. |
| J15 | PASS | 61 test 02E–02I cộng 6 test 02J, CLI/Chromium offline, kiểm tra hồi quy 1/2/4 Worker, merge/resume. Fixture JSON giữ cả ba href, kể cả resort và CID, lần chạy lại thêm 0 lượt mở, checkpoint REVIEW không có .done. |
| J16 | PASS ngoại tuyến | Đối chiếu danh tính và toàn bộ cạnh sau mỗi lần chạy, số liệu bên dưới. |
| Google Maps thực, tỷ lệ trùng và tốc độ thực địa | UNKNOWN | Chưa đo qua mạng. Nhãn fixture có chân lý định trước. |

[Bộ test](../tests/test_quality.py) · [Suite](evidence_02j/suite.log) · [Migration và race](evidence_02j/j.log) · [JSON hai lần chạy](evidence_02j/json_fixture.log) · [CLI](evidence_02j/smoke-final.log) · [1/2/4 Worker](evidence_02j/e13-final.log)

## 5. Benchmark ghép cặp

Bốn tiến trình, SQLite WAL ở thư mục tạm, năm lần mỗi cấu hình và phiên bản, đảo thứ tự I/J giữa các lượt. I dùng source giải nén từ snapshot sau 02I. Cả hai dùng cùng query, thứ tự, URL, phân hoạch và chi phí đọc chi tiết fixture (PBKDF2 1.800 vòng). Mỗi query có một URL nguyên văn riêng. Với tỷ lệ trùng 50%, cứ hai biến thể chỉ cùng một CID thực trong fixture. Thời gian tính cả khởi tạo tiến trình và database. CPU là tổng giây CPU tiến trình cha và phần xử lý Worker, RSS là đỉnh một Worker. Chờ khóa được đo quanh BEGIN IMMEDIATE, gồm chi phí gọi SQLite. Lần thử sơ bộ gặp tranh khóa và lỗi tuần tự hóa ngoại lệ của harness. Bộ đo cuối tiếp tục thao tác ghi đã giữ trong PendingWrite, không gọi lại trình đọc. [Mã benchmark](evidence_02j/benchmark.py) · [40 lượt chính thức](evidence_02j/paired.jsonl) · [Trung vị, min, max từng chỉ số](evidence_02j/summary.json)

| Query / trùng | Bản | Giây, trung vị [min–max] | URL/s | Place thực/s | Lượt đọc cần / dư | Lượt tránh | Alias đúng / sai | Cạnh mất |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 400 / 0% | I | 0.89 [0.82–0.96] | 450.4 | 450.4 | 400 / 0 | 0 | 0 / 0 | 0 |
| 400 / 0% | J | 0.98 [0.91–1.01] | 407.6 | 407.6 | 400 / 0 | 0 | 0 / 0 | 0 |
| 400 / 50% | I | 0.88 [0.83–1.04] | 455.6 | 227.8 | 200 / 200 | 0 | 0 / 0 | 0 |
| 400 / 50% | J | 0.86 [0.79–0.95] | 462.8 | 231.4 | 200 / 0 | 200 | 200 / 0 | 0 |
| 400 / 90% | I | 0.92 [0.86–0.97] | 435.2 | 43.5 | 40 / 360 | 0 | 0 / 0 | 0 |
| 400 / 90% | J | 0.74 [0.72–0.81] | 541.9 | 54.2 | 40 / 0 | 360 | 360 / 0 | 0 |
| 9310 / 50% | I | 19.15 [17.58–23.00] | 486.1 | 243.0 | 4655 / 4655 | 0 | 0 / 0 | 0 |
| 9310 / 50% | J | 18.13 [16.69–20.27] | 513.5 | 256.8 | 4655 / 302 | 4353 | 4655 / 0 | 0 |

| Query / trùng | Bản | Phân loại µs TB / P95 | Tra ID µs TB / P95 | BEGIN IMMEDIATE ms TB / P95 | Chờ khóa cộng dồn s | CPU s | RSS MiB |
|---|---|---:|---:|---:|---:|---:|---:|
| 400 / 0% | I | 35.617 / 53.831 | — | 1.260 / 8.221 | 1.56 | 0.45 | 30.3 |
| 400 / 0% | J | 19.055 / 29.625 | 3.903 / 6.820 | 1.329 / 8.249 | 1.64 | 0.51 | 30.4 |
| 400 / 50% | I | 36.707 / 57.917 | — | 1.331 / 8.270 | 1.64 | 0.47 | 30.3 |
| 400 / 50% | J | 19.948 / 43.736 | 3.975 / 6.059 | 1.173 / 3.193 | 1.45 | 0.41 | 30.4 |
| 400 / 90% | I | 34.907 / 55.704 | — | 1.271 / 8.255 | 1.57 | 0.47 | 30.3 |
| 400 / 90% | J | 29.242 / 97.407 | 3.627 / 5.248 | 0.831 / 0.016 | 1.02 | 0.32 | 30.4 |
| 9310 / 50% | I | 35.310 / 56.054 | — | 1.542 / 8.302 | 44.22 | 11.92 | 34.0 |
| 9310 / 50% | J | 19.642 / 33.210 | 4.766 / 9.865 | 1.445 / 8.284 | 41.56 | 10.36 | 34.2 |

Mỗi ô là trung vị của năm lần. Bản I không có tra cứu index danh tính. Với 0% trùng, thời gian tăng từ 0,89 lên 0,98 giây cho 400 URL: mọi trang đều phải mở, trong khi J còn ghi bằng chứng và khóa định danh. Đã dùng index kép, cache category, tránh ghi lặp payload mới trong evidence và chỉ đọc payload Place khi có ứng viên. Trên 9.310 query, thời gian trung vị giảm từ 19,15 xuống 18,13 giây. Có 4.655 Alias đúng nhưng chỉ tránh được 4.353 lượt mở (4.344–4.367), vì một số Worker đã bắt đầu đọc trước lúc Worker khác commit. Tổng chờ khóa cộng dồn qua bốn tiến trình có thể vượt thời gian đồng hồ. Một phần lượt chạy lớn trùng thời điểm suite hồi quy sử dụng VM, do đó chênh lệch thời gian nhỏ cần đọc cùng khoảng biến động.

## 6. Giới hạn và bàn giao

- **KNOWN ISSUE:** quy tắc còn phụ thuộc từ vựng và chất lượng category. Chuỗi không dấu có thể mang nhiều nghĩa. Cùng địa điểm nhưng thiếu ID hoặc thiếu bằng chứng nối hai họ ID có thể còn thành hai Place riêng. Giá trị không rỗng khác nhau, kể cả chỉ khác định dạng số điện thoại, có thể cần xét lại.
- **KNOWN ISSUE:** checkpoint JSON cũ có thể đã mất URL do bộ lọc slug hoặc va chạm CID ở phiên trước. Không thể dựng lại các URL đó từ khóa cũ. Luồng JSON giữ quy ước định dạng URL và checkpoint lịch sử. Bằng chứng Alias giao dịch, bảo vệ tranh chấp và bổ sung trường giữa các bản ghi nằm trong profile SQLite.
- **UNKNOWN:** sức bao phủ đối với tên, category, URL rút gọn/chuyển hướng và DOM ngoài fixture. Tỷ lệ 50% trùng dùng cho benchmark là giả định có kiểm soát. Phép đo lượt tránh mở chỉ áp dụng khi có ID đã được xác minh cùng phiên.
- **Đầu vào cho 02K:** adapter cần chứng minh tiêu đề và URL cuối thuộc cùng trang chi tiết, phân biệt thiếu trường với lỗi tải, chỉ cung cấp same_place_reference nếu đó là tham chiếu danh tính của chính Place. Cần kiểm tra việc trích xuất sáu trường trên fixture DOM và trên phạm vi thực địa được phép. Task 02J dừng sau báo cáo này.
