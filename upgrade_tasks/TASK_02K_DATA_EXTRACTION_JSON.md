# Task 02K — Chuẩn hóa trích xuất và lưu JSON

**Phạm vi nghiệm thu** là đường chạy SQLite thử nghiệm trên Chromium thật với HTML ngoại tuyến. Worker đọc một trang cho cả trích xuất, phân loại và nhận diện Alias. Dữ liệu công bố là một mảng JSON, đánh số từ 1, chỉ chứa 12 trường. Tốc độ và độ bao phủ trên Google Maps thực tế vẫn **UNKNOWN**.

## 1. Baseline và hợp đồng

Đã tạo snapshot working tree sau 02J tại commit nền `a20b9383820d9e80c7fc351002e86ab46cdc2a5c`, giải nén và kiểm tra đủ **364 file** trước khi sửa. Archive tại `/workspace/Vendor_Scrapper_backup_02k/post_02j.tar.gz`, SHA-256 `a9881a6c8fc2f903d2cb92268e68854cc289cb695b42befc18f152a8459f3de8`. Đối chiếu cuối với 259 file gốc ngoài Git, 8 file UNKNOWN, file tổng 14.711 nhà hàng, 6 file runtime và thứ tự từng byte của 9.310 query. SHA-256 bộ query là `05dcfebfbd68505b83fa5c025075230096cdcb2636581d4c3c3102cf231cb699`. [Kết quả SHA-256](evidence_02k/integrity.json)

`json_row` xuất theo thứ tự **stt, title, cuisineType, email, phone, address, url, totalScore, website, facebook, instagram, source**. STT là số nguyên dương, 11 trường còn lại là chuỗi. Năm trường dành trống luôn bằng `""`. Bằng chứng DOM, Alias, trạng thái và lỗi lưu trong SQLite. [Hợp đồng và adapter](../restaurant/detail.py) · [JSON xuất từ fixture](evidence_02k/sample.json)

## 2. Lỗi gốc và thay đổi

| Trường | Nguyên nhân ở luồng cũ | Cách đọc trong adapter 02K |
|---|---|---|
| title | H1 chung và các selector chạy tuần tự, thiếu ràng buộc với panel hiện tại. | Chỉ một H1 đang hiển thị trong vùng chi tiết. Kiểm tra URL sau điều hướng, tên trong slug hoặc tham chiếu Maps gắn với chính thực thể. Slug chỉ đối chiếu, không điền thay tiêu đề. |
| cuisineType | Nút bất kỳ trong phần đầu có thể trả “Chỉ đường”; bỏ sót category ở DOM khác. | Dùng thuộc tính category, lớp category và `itemprop=servesCuisine`. Bỏ nút điều hướng/thêm thông tin. |
| phone | Chỉ lấy nút đầu và gỡ dấu trước khi tách đủ các số. | Đọc các nút điện thoại, liên kết tel, nhãn điện thoại và thuộc tính ngữ nghĩa trong cùng panel. Tách nhiều số, bảo toàn mã quốc gia, bỏ dấu trình bày, giữ thứ tự. Định dạng chưa giải thích được đi theo lỗi kỹ thuật. |
| address | Chỉ tìm một nút. Khi sai selector lại ghi “N/A”. | Đọc nút địa chỉ, thẻ address, streetAddress hoặc nhãn địa chỉ; không lấy từ query. Địa chỉ khác nhau trong cùng panel vào diện xem xét. |
| url | Worker JSON có thể dựng URL tìm kiếm lại từ ID trong query string. | Lấy URL cuối đã kiểm tra trên Maps. URL thô vẫn là khóa link, bằng chứng giữ quan hệ giữa URL gốc, URL cuối và query. |
| website | Href đầu tiên có thể không đủ căn cứ, trường trống có thể là selector lỗi. | Đọc href website trong panel, chấp nhận HTTP(S), gỡ redirect Google có một đích rõ ràng. Website Facebook/Instagram giữ nguyên ở website. Không theo link đích. |

Reader gọi `goto` một lần, dùng deadline điều hướng và selector còn lại từ 02I. Một điều kiện trong document đọc toàn bộ trường, phát hiện feed, trạng thái bận, hạn chế truy cập và chỉ trả snapshot khi đủ bằng chứng. Điều khiển “Add phone number”, “Thêm trang web” hoặc tương đương cho phép xác nhận thiếu. Selector lạ và trường bắt buộc chưa đọc được dùng retry budget. Xung đột xác định được đưa vào REVIEW cùng bằng chứng. Một bản ghi phục vụ đồng thời phân loại 02J, kiểm tra ID và lưu. [DOM](../restaurant/detail_dom.js) · [Recovery](../restaurant/recovery.py) · [Quyết định](../restaurant/quality.py)

**Tương thích.** Schema vẫn ở v5. Profile mới `restaurant-quality/1+detail/1` kế thừa index ID, lease và phân hoạch của 02J; profile là một phần ràng buộc phiên. Mở database 02J bằng profile 02K sẽ bị từ chối. Dùng phiên thử nghiệm mới, nhập nguồn lịch sử có provenance nếu cần. Các checkpoint và kết quả xử lý cũ giữ nguyên. Đường chạy sản xuất vẫn dùng JSON; đã sửa selector category, số điện thoại và giá trị thay thế địa chỉ ở Worker tương thích. Các bảo đảm về snapshot một lần đọc, Alias giữa Worker và publisher thuộc đường chạy SQLite. [Khởi tạo](../restaurant/query_queue.py) · [Worker JSON](../restaurant/maps_scraper.py)

## 3. Ghi dữ liệu, chuẩn hóa và xuất bản

- Bên ngoài transaction, Worker đọc các giá trị và giữ bằng chứng nguyên bản trong snapshot. Trong transaction `advance_link`, Link Store kiểm tra lease rồi ghi Place, link, Alias và tiến độ cùng nhau. Chỉ thêm trường còn thiếu. Với ID đã được xác minh, so sánh văn bản có chuẩn hóa Unicode, khoảng trắng và chữ hoa/thường. URL website vẫn phân biệt hoa thường. Số có tiền tố quốc tế rõ ràng `00` và `+` có thể đối chiếu; số quốc nội thiếu mã nước vẫn giữ nguyên. Có số mới thì bổ sung, có mâu thuẫn thực sự thì giữ payload đến để xét. [Link Store](../restaurant/link_store.py) · [Đối soát](../restaurant/quality.py)
- `process_ready(database, page, owner, partition)` đọc phần chi tiết đã đủ điều kiện của một Worker, dùng lease trả về từ lần ghi trước. Mặc định xuất ở cuối lượt; `export_every` cho phép mốc nhiều bản ghi. Bản xuất tại mốc có thể chưa đủ toàn phiên. Trạng thái hoàn thành vẫn nằm ở Queue. Có thể xuất lại bằng `python -m restaurant.detail_export DATABASE` từ thư mục dự án; đích được lấy từ cấu hình của database. [Điểm gọi](../restaurant/detail.py) · [Publisher](../restaurant/detail_export.py)
- Mỗi đích có khóa của một publisher và manifest ràng buộc với phiên. Publisher đọc một snapshot SQLite nhất quán, xuất lịch sử theo thứ tự gốc rồi Place có link ACCEPTED theo URL gốc sắp xếp. Mỗi Place đã xác minh chỉ xuất một lần. Dữ liệu được ghi file tạm, fsync, kiểm tra lại byte rồi thay thế nguyên tử. Fixture chứng minh bản cũ còn nguyên khi replace thất bại; sau khi chạy lại, file xuất khớp từng byte. [Cơ chế ghi](../restaurant/storage_io.py) · [Kiểm thử snapshot và phục hồi](../tests/test_detail.py)
- Khi hợp nhất bản sao 14.711 dòng, bản gốc vẫn còn nguyên byte và checksum trong bảng nguồn. Bản xuất chuyển **81 totalScore** và **37 address** sang chuỗi rỗng; kiểm tra từng trường không thấy thay đổi khác trong lịch sử. Toàn bộ dòng lịch sử giữ nguyên thứ tự và số lượng. Nếu một dòng cũ có vẻ trùng Place mới nhưng thiếu bằng chứng, cả hai vẫn xuất. [Đối chứng lịch sử](evidence_02k/integrity.json)

**Tái hiện trên VM.** Dùng Python trong `/workspace/.vendor-scrapper/venv`, `PYTHONPATH=.`, `PLAYWRIGHT_BROWSERS_PATH=/workspace/.vendor-scrapper/browsers` từ gốc dự án. Chạy lần lượt `python -m unittest discover -s tests -v`, `python upgrade_tasks/evidence_02k/sample.py`, rồi `benchmark.py` và `storage_bench.py` trong thư mục bằng chứng. Hai script benchmark xuất từng lượt ở dạng JSONL trên stdout. Script đối chứng J đọc source gốc từ thư mục snapshot đã phục hồi.

## 4. Kết quả kiểm thử

| Nhóm | Kết quả | Căn cứ |
|---|---|---|
| K01–K03 | PASS | So sánh đúng thứ tự, kiểu và giá trị với đáp án cho từng trường. H1 thiếu không dùng slug thay thế. Category ngữ nghĩa đọc được dù nút “Chỉ đường” hiển thị trước. |
| K04–K07 | PASS | Thu đủ ba số, gồm mã quốc gia, dấu cách, ngoặc và gạch ngang. Địa chỉ từ address; URL đúng Maps. Website thường, Facebook, Instagram giữ đúng trường. |
| K08–K10 | PASS | Phân biệt nút xác nhận thiếu với DOM lạ; điện thoại xuất hiện muộn và panel cũ báo bận; ID trong panel mâu thuẫn; thiếu H1; Limited View tạm dừng toàn phiên. |
| K11 | PASS | Cùng ID với cách viết khác nhau được bổ sung; số mới giữ lại. Payload có địa chỉ mâu thuẫn còn nguyên trong bằng chứng. |
| K12–K13 | PASS | Snapshot đang xuất không lẫn commit mới giữa chừng. Một đích từ chối publisher của phiên khác. Thử lỗi thay thế file, xuất lại, và đối chiếu từng dòng trên bản sao lịch sử. |
| K14 | PASS | Chromium ngoại tuyến với 1, 2, 4 tiến trình. Mỗi Worker có 1 query, 2 URL cùng Place, 1 lượt mở chi tiết; tổng số Place và số query hoàn thành lần lượt là 1/2/4. |
| K15 | PASS | Suite 02E–02J và 02K, CLI JSON qua subprocess, merge/resume, Excel, thống kê và fixture JSON REVIEW. |
| K16 | PASS ngoại tuyến | 30 lượt Chromium và 10 lượt lưu trữ; xem số liệu bên dưới. |
| Độ phủ DOM, tốc độ và giới hạn truy cập thực tế | UNKNOWN | Task sử dụng duy nhất Chromium offline và dữ liệu mô phỏng. |

[Fixture và đáp án](../tests/fixtures/detail_k.py) · [Suite](evidence_02k/suite-complete.log) · [Kiểm tra 02K cuối](evidence_02k/k-final.log) · [CLI JSON](evidence_02k/json-cli.log) · [Checkpoint REVIEW](evidence_02k/json-review.log)

## 5. Benchmark và độ chính xác

Mỗi cấu hình chạy năm cặp J/K, đảo thứ tự giữa các lượt. Các suite nặng chạy ngoài thời gian đo. Có sáu URL cho mỗi cấu hình DOM: đầy đủ, luân phiên thiếu/muộn, hoặc 50% URL trùng có cùng ID xác minh. Đối chứng J thực thi nguyên đoạn đọc tuần tự và hàm category từ snapshot 02J, dùng cùng trang fixture, trình duyệt, dữ liệu, phân loại và cache. Link có CID trong các mẫu đo; độ chính xác của URL chuyển hướng được kiểm tra riêng. Đây là phép đo adapter, không phải thời gian khởi động toàn bộ CLI. [Mã đo](evidence_02k/benchmark.py) · [Lượt đo Chromium](evidence_02k/browser-official.jsonl)

| Đúng giá trị từng trường | title | cuisineType | phone | address | url | website |
|---|---:|---:|---:|---:|---:|---:|
| 02J | 75/75 | 0/75 | 15/75 | 0/75 | 75/75 | 75/75 |
| 02K | 75/75 | 75/75 | 75/75 | 75/75 | 75/75 | 75/75 |

75 lượt đọc của mỗi bản gồm 5 lần lặp trên cùng các fixture. Thiết kế chủ ý dùng cấu trúc category và địa chỉ mà selector cũ bỏ sót. Số liệu đo khả năng tái hiện lỗi, không ước lượng tỷ lệ chính xác cho quần thể nhà hàng.

| Dữ liệu | Bản | Giây xử lý [min–max] | Place/s | Lượt mở / tránh | Lệnh Playwright | CPU cây tiến trình (s) | RSS cây tiến trình (MiB) |
|---|---|---:|---:|---:|---:|---:|---:|
| Đầy đủ | J | 2,171 [2,159–2,237] | 2,76 | 6 / 0 | 132 | 0,64 | 389,9 |
| Đầy đủ | K | 0,182 [0,177–0,215] | 32,93 | 6 / 0 | 24 | 0,30 | 389,6 |
| Thiếu/muộn | J | 2,181 [2,154–2,238] | 2,75 | 6 / 0 | 126 | 0,69 | 389,5 |
| Thiếu/muộn | K | 0,452 [0,446–0,468] | 13,27 | 6 / 0 | 24 | 0,32 | 388,0 |
| 50% trùng | J | 1,100 [1,083–1,229] | 2,73 | 3 / 3 | 66 | 0,32 | 380,3 |
| 50% trùng | K | 0,094 [0,090–0,106] | 32,02 | 3 / 3 | 12 | 0,16 | 377,2 |

| Dữ liệu | Bản | Điều hướng ms TB/P95 | Chờ sẵn sàng ms TB/P95 | Đọc trường ms TB/P95 | Tổng một URL ms TB/P95 |
|---|---|---:|---:|---:|---:|
| Đầy đủ | J | 11,06 / 12,13 | 323,97 / 329,91 | 24,12 / 27,86 | 361,60 / 369,85 |
| Đầy đủ | K | 10,30 / 15,44 | 15,51 / 19,10 | 1,95 / 3,03 | 30,19 / 37,16 |
| Thiếu/muộn | J | 11,04 / 13,73 | 326,15 / 331,67 | 22,09 / 28,01 | 363,39 / 374,41 |
| Thiếu/muộn | K | 9,77 / 11,96 | 61,13 / 111,23 | 1,93 / 2,69 | 75,22 / 126,10 |
| 50% trùng | J | 11,01 / 12,67 | 323,79 / 328,70 | 26,96 / 34,04 | 183,15 / 371,43 |
| 50% trùng | K | 10,11 / 11,66 | 16,21 / 20,51 | 2,11 / 3,17 | 15,45 / 37,99 |

Các ô là trung vị của 5 lần đo. Chờ J gồm chờ selector và 300 ms sleep trong source. Với K, điều kiện chờ và quét DOM nằm trong cùng một lần gọi; thời gian đọc ước lượng từ lượt quét renderer thành công và chuyển snapshot về Python. Số lệnh tính các lời gọi Playwright đồng bộ trong phần trích xuất, bỏ lệnh fulfill của fixture. RSS là tổng RSS các tiến trình Python, driver và Chromium còn sống ở cuối lượt, có thể tính lặp trang nhớ dùng chung; CPU là hiệu số thời gian CPU của cây này.

Ở fixture đầy đủ, số lệnh giảm từ 132 xuống 24 cho 6 trang (giảm 81,8%). Cả hai phiên bản đều mở một lần cho mỗi URL cần đọc và đều tránh thêm 3 lượt ở cấu hình 50% trùng. Phần thời gian giảm chủ yếu đến từ bỏ chờ cố định và gộp đọc selector, không phải từ tăng số URL bỏ qua.

| Chi phí trên fixture đầy đủ, ms TB/P95 | 02J | 02K |
|---|---:|---:|
| Phân loại | 0,0359 / 0,0589 | 0,0197 / 0,0237 |
| Phân tích khóa trong tầng chất lượng | 0,0134 / 0,0316 | 0,0114 / 0,0457 |
| Tra index ID | 0,0062 / 0,0144 | 0,0065 / 0,0141 |
| Chuẩn hóa phone trong reader | gộp trong vòng đọc cũ | 0,0425 / 0,0489 |
| Tạo row có thứ tự | gộp trong vòng đọc cũ | 0,0123 / 0,0161 |
| Câu lệnh SQLite ngoài BEGIN/COMMIT | 0,0119 / 0,0501 | 0,0113 / 0,0527 |
| BEGIN IMMEDIATE, gồm chờ khóa | 0,0200 / 0,0504 | 0,0181 / 0,0258 |
| Commit | 0,9273 / 2,1281 | 0,7896 / 1,3524 |

**Lưu trữ quy mô đầy đủ.** Một tiến trình, cùng 9.310 query, 9.310 URL, 4.655 Place và toàn bộ 14.711 dòng lịch sử. So sánh runtime của snapshot 02J với 02K, mỗi bên 5 lần. Ghi theo giao dịch thật, không mở Chromium. Kiểm tra đủ 9.310 query COMPLETED, đủ cạnh quan sát, và toàn bộ 19.366 dòng xuất có STT liên tục. Cột CPU/RSS của K gồm cả đọc lại file xuất để kiểm định. [Mã đo](evidence_02k/storage_bench.py) · [Kết quả từng lượt](evidence_02k/storage-official.jsonl)

| Bản | Khởi tạo + nhập (s) | Tìm link (s) | Xử lý chi tiết (s) | Tổng lưu (s) [min–max] | Xuất 19.366 dòng (s) [min–max] | CPU (s) | RSS đỉnh (MiB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| J | 0,36 | 9,11 | 5,98 | 15,47 [13,92–15,88] | chưa có publisher này | 7,45 | 91,4 |
| K | 0,38 | 8,55 | 5,99 | 14,81 [14,41–15,97] | 0,487 [0,421–0,516] | 8,00 | 138,0 |

Publisher chỉ đọc payload cần xuất, dùng lại danh sách lịch sử khi chuyển đổi để giảm bộ nhớ đỉnh. Chi phí tạo file tổng phát sinh tại mốc xuất hoặc cuối lượt. Bộ tổng hợp giữ trung vị, min và max cho từng chỉ số, kể cả trung bình và P95 từng giai đoạn. [Tổng hợp benchmark](evidence_02k/summary.json)

## 6. Giới hạn và kết luận

- **KNOWN ISSUE.** Khi không thấy giá trị lẫn tín hiệu xác nhận thiếu, adapter giữ trạng thái kỹ thuật. Trang Maps không cung cấp nút bổ sung hoặc dùng ngôn ngữ/DOM ngoài fixture có thể vào retry rồi REVIEW. Nếu Maps hiển thị thêm số sau khi mọi trường đã có và không báo bận, snapshot hiện tại có thể chưa thấy số đó.
- **KNOWN ISSUE.** Số có máy lẻ hoặc cú pháp không giải thích được cần xét lại. URL rút gọn, nhiều địa chỉ/website mâu thuẫn hoặc chuyển họ định danh thiếu bằng chứng cũng cần xét. Dữ liệu lịch sử và Place mới thiếu bằng chứng liên kết có thể trùng thực thể trong bản xuất.
- **UNKNOWN.** Độ chính xác trên Maps thật, tốc độ đường truyền, lượng Place giữa các mốc xuất và bộ nhớ cần cho file vượt quy mô thử. Các fixture sử dụng tiếng Việt và tiếng Anh.
- **Nghiệm thu.** Đủ điều kiện nghiệm thu 02K trong phạm vi ngoại tuyến. Điểm tích hợp cho 02L là phiên v5 có profile 02K, page của Worker, owner và partition đã cấp. Scheduler hiện có quyết định khi nào phần query của Worker đủ điều kiện chuyển sang chi tiết. Task 02K kết thúc tại đây.
