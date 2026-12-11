# Task 02H – Quan hệ Query – Link – Địa điểm

**Đủ điều kiện nghiệm thu cơ chế quan hệ và tái sử dụng kết quả trong chế độ SQLite thử nghiệm.** Mỗi phiên có một nhiệm vụ chi tiết cho mỗi URL nguyên văn. Một kết quả có thể giải quyết URL của nhiều query. Các URL có cùng khóa cũ vẫn độc lập cho tới khi có bằng chứng xác nhận alias. Phép thử đã đối soát từng cạnh query–URL–place, kể cả sau khi restore. [Bộ thử](../tests/test_link_store.py) · [Log nghiệm thu](evidence_02h/h.log)

## Schema v4 và đường chạy

| Thành phần | Trách nhiệm |
|---|---|
| `task → observation(task_id, link)` | Khóa chính hiện có giữ từng cặp query–href nguyên văn. Khi thêm cạnh lần đầu, trigger tạo nhiệm vụ URL nếu cần hoặc điền kết quả đã có trong phiên. |
| `link_task(url)` | Khóa URL so sánh theo chuỗi gốc. Mỗi dòng giữ trạng thái, chủ lease, token, hạn dùng, số lần cấp, bằng chứng quyết định và place_id khi thích hợp. |
| `place(id, accepted_url, payload)` | Lưu một bản ghi JSON 12 trường đã kiểm tra. Một dòng ACCEPTED tạo place. Dòng DUPLICATE_VERIFIED trỏ tới place đã tồn tại qua URL đích được xác minh. Chính liên kết này biểu diễn alias. |
| `detail_config` và `session` | Profile xử lý chi tiết có phiên bản do caller cung cấp. Khi mở phiên, kiểm tra profile cùng manifest query, nghiệp vụ tìm kiếm và đích xuất. Claim chi tiết sai profile bị từ chối. |

**Mã triển khai.** Module mới quản lý lease URL và ghi kết quả. Hàng đợi hiện có tiếp tục quản lý tìm kiếm, dùng một transaction để lưu lô quan sát và trạng thái. Kho lưu trữ nhận schema v4 khi kiểm tra hoặc backup. CLI Maps có tùy chọn riêng `--detail-profile` để chọn thử nghiệm. Đã chạy qua CLI với Chromium ngoại tuyến, sau đó nhận URL bằng worker chi tiết giả lập và đối soát query, URL, place và trạng thái trong database. [link_store.py](../restaurant/link_store.py) · [query_queue.py](../restaurant/query_queue.py) · [run_store.py](../restaurant/run_store.py) · [maps_access.py](../restaurant/maps_access.py) · [Log tích hợp](evidence_02h/integration.log)

**Migration.** Database mới có thể chọn v4 ngay từ đầu. Nâng bản sao v3 yêu cầu `migrate_copy=True` và profile cụ thể. Bước này xác minh bằng chứng tìm kiếm, lấy các URL từ observation, thu hồi lease tìm kiếm của bản sao và giữ các cạnh đã commit. Cờ cũ, khóa địa điểm cũ và bảng nguồn lịch sử không sinh alias hoặc cạnh query mới. Migration gặp outcome cũ chưa xác minh sẽ rollback. V1/v2 tiếp tục dùng giao diện hiện có. [Kiểm tra các phiên bản](evidence_02h/history.log)

## Cấp việc và điều kiện hoàn thành

Worker có thể nhận URL sau khi lô tìm kiếm được commit, độc lập với lease của query. `claim_link` thu hồi lease hết hạn và chỉ cấp URL sẵn sàng. `finish_link` kiểm tra token trong cùng transaction ghi quyết định, place, outcome của từng cạnh dùng chung và trạng thái query liên quan. `advance_link` cho Worker đang xử lý liên tục ghi kết quả hợp lệ và nhận URL tiếp theo bằng một lần commit. Các thao tác trình duyệt hoặc mạng diễn ra bên ngoài transaction.

| Trạng thái URL | Bằng chứng và tác động |
|---|---|
| ACCEPTED | Record đủ đúng 12 trường và kiểu, URL khớp lease, có tiêu đề, số thứ tự hợp lệ, năm trường bắt buộc trống, lý do và bằng chứng. Payload cùng tiến độ được commit. |
| REJECTED | Cần lý do loại nghiệp vụ được hỗ trợ (`out of scope`) và bằng chứng. Dùng timeout làm lý do loại bị từ chối. |
| DUPLICATE_VERIFIED | Cần lý do, bằng chứng riêng và URL của place đã được chấp nhận trong cùng phiên. Caller chịu trách nhiệm về việc xác minh danh tính. |
| RETRY_PENDING, INCOMPLETE, REVIEW_REQUIRED | Giữ URL chưa giải quyết. Timeout không tạo kết quả chi tiết. |
| RESTRICTED | Tạm dừng cấp cả query và link. Kết quả đến từ một lease đang chạy khác sau khi phiên bị dừng không thể làm query hoàn thành. |

Một query chỉ chuyển từ DISCOVERED sang COMPLETED khi có bằng chứng kết thúc và toàn bộ cạnh quan sát đã có outcome hợp lệ. Query mới gặp lại các URL đã giải quyết có thể hoàn thành ngay sau khi xác minh cuối danh sách. Query rỗng cần bằng chứng rỗng tường minh. Query tìm kiếm còn INCOMPLETE giữ trạng thái này ngay cả khi tất cả URL đã biết đều được giải quyết.

**Chi phí xử lý.** Index URL→query giới hạn cập nhật vào các query thật sự liên quan. Partial index trên cạnh chưa giải quyết phục vụ kiểm tra hoàn thành. Index riêng cho URL sẵn sàng, lease hết hạn và trạng thái RESTRICTED giúp bộ cấp việc tránh quét toàn bảng. Kiểm tra checksum, migration và đối soát toàn tập chỉ chạy riêng. [Kế hoạch truy vấn SQLite](evidence_02h/indexes.log)

## Nghiệm thu

| Ca | Kết quả | Đối chứng |
|---|---|---|
| H01 | PASS | Nâng bản sao v3 thật, kiểm tra nội dung, restore, chạy lại khởi tạo. Gặp outcome chưa tin cậy thì rollback nguyên schema v3. |
| H02–H05 | PASS | So từng cạnh cho query có nhiều URL, URL thuộc nhiều query, URL xuất hiện lặp và href gốc chứa mã hóa. |
| H06 | PASS | Hai URL chỉ khác cid có cùng khóa cũ vẫn tạo hai place độc lập khi được chấp nhận. Restore giữ đúng từng cặp. |
| H07–H08 | PASS | Bốn tiến trình cùng tranh một URL, chỉ một tiến trình nhận lease. Kiểm tra gia hạn, thu hồi và từ chối ghi bằng token cũ. |
| H09 | PASS | Fixture có bảy cạnh qua ba query có dữ liệu, chỉ ba lần xử lý chi tiết. Query đến muộn dùng lại đúng place. |
| H10–H11 | PASS | Kiểm tra accepted, rejected, alias có đích, retry, thiếu dữ liệu và review. Tiêm lỗi sau lúc tạo place làm rollback cả place và tiến độ. |
| H12 | PASS | SIGKILL sau một kết quả đã commit và một lease mới cấp. Sau khi lease hết hạn, kết quả đầu còn nguyên, URL dở được cấp lại. |
| H13 | PASS | Giữ nguyên digest của 7 nguồn và 35.109 phần tử lịch sử. Bảo toàn 14.711 record và hợp tập 16.878 khóa. Chỉ một cạnh có nguồn fixture được chuyển sang v4. |
| H14 | PASS | Token chéo database và profile sai bị chặn. RESTRICTED từ một trong hai hàng đợi đều chặn cấp việc ở hàng còn lại. |
| H15 | PASS | Chạy lại 12 ca lưu trữ 02E, crash checkpoint, hồi quy CLI, 5 phép thử 02F gồm đủ 9.310 query và 20 phép thử Chromium 02G. |
| H16 | PASS trên fixture | Đã đối soát từng cạnh sau các lần đo 1/2/4 Worker, ba tỷ lệ lặp và một lượt ghép cặp ở quy mô đủ 9.310 query. |

[Hồi quy 02E](evidence_02h/e.log) · [Checkpoint](evidence_02h/crash-e.log) · [CLI](evidence_02h/e13.log) · [02F](evidence_02h/f.log) · [02G](evidence_02h/g.log)

## Benchmark ngoại tuyến

Đường chuẩn dùng schema v3, chia theo query, giả lập xử lý chi tiết và ghi một kết quả bền vững cho mỗi cạnh. Đây là đối chứng được xây dựng cho H16 vì 02G chỉ triển khai tìm kiếm. Đường v4 dùng cùng manifest, cùng URL và cùng phép tính PBKDF2 1.800 vòng để tạo trường dữ liệu giả, dùng lease và tái sử dụng kết quả. Số giây đo từ khởi tạo database đến khi các tiến trình chi tiết kết thúc, gồm cả ghi các cạnh tìm kiếm. Việc kiểm tra từng cạnh sau đó nằm ngoài khoảng đo. Mỗi cấu hình đo một lần, theo thứ tự v3 rồi v4. [Mã tái hiện](evidence_02h/benchmark.py)

| Query | Worker | Cạnh lặp | Lượt chi tiết v3 → v4 | Lượt tránh được | Tổng giây v3 → v4 |
|---:|---:|---:|---:|---:|---:|
| 1000 | 1 | 0% | 4000 → 4000 | 0 | 3.165 → 4.476 |
| 1000 | 2 | 0% | 4000 → 4000 | 0 | 3.800 → 5.052 |
| 1000 | 4 | 0% | 4000 → 4000 | 0 | 3.652 → 4.687 |
| 1000 | 1 | 50% | 4000 → 2000 | 2000 | 3.137 → 2.754 |
| 1000 | 2 | 50% | 4000 → 2000 | 2000 | 3.153 → 3.147 |
| 1000 | 4 | 50% | 4000 → 2000 | 2000 | 3.304 → 2.952 |
| 1000 | 1 | 90% | 4000 → 400 | 3600 | 3.684 → 1.652 |
| 1000 | 2 | 90% | 4000 → 400 | 3600 | 3.513 → 1.488 |
| 1000 | 4 | 90% | 4000 → 400 | 3600 | 3.528 → 1.376 |
| 9310 | 4 | 50% | 37240 → 18620 | 18620 | 43.098 → 26.220 |

**Chi tiết lần đo 9.310 query, 37.240 cạnh và 18.620 URL riêng biệt**

| Chỉ số | v3 theo cạnh | v4 theo URL |
|---|---:|---:|
| Query/giây trên toàn lượt | 216.02 | 355.07 |
| URL riêng biệt/giây trên toàn lượt | 432.04 | 710.14 |
| Xử lý chi tiết trung bình / P95 (ms) | 2.2843 / 4.1041 | 3.5463 / 9.2639 |
| Lấy khóa BEGIN IMMEDIATE trung bình / P95 (ms) | 1.0914 / 3.174 | 1.3005 / 1.1586 |
| CPU ghi nhận (giây) | 28.668 | 15.035 |
| RSS cực đại của một Worker (MiB) | 25.8 | 57.0 |

Thời gian tìm và lưu cạnh chiếm 20,000 giây ở v3 và 9,559 giây ở v4. Chênh lệch tổng thời gian gồm cả tác dụng của index kiểm tra phiên bị hạn chế. Độ trễ lấy khóa bao gồm thực thi lệnh BEGIN IMMEDIATE. CPU cộng thời gian CPU của bộ điều phối và phần xử lý được đo trong Worker. RSS là đỉnh của một Worker, không phải tổng RAM của bốn tiến trình.

Ở workload không lặp, v4 trả chi phí cho lease, kiểm tra JSON, ghi place và cập nhật truy vấn liên quan. Với bốn Worker, thời gian là 4,687 giây so với 3,652 giây. Ở workload lặp 90%, cùng bốn Worker giảm 3.600 lượt chi tiết và thời gian từ 3,528 xuống 1,376 giây. Vì vậy kết quả phụ thuộc tỷ lệ lặp và chi phí thực của một lần truy cập.

Đã đo chi phí hai commit riêng, rồi gộp trả kết quả và nhận việc kế tiếp. Trên lượt v4 lớn, thời gian ghi nhận là 32,409 giây với hai commit và 26,220 giây với thao tác gộp. SQLite vẫn chỉ có một writer tại một thời điểm. P95 xử lý từng URL ở v4 cao hơn đường chuẩn dù tổng thời gian thấp hơn trong lượt lớn. Các số đo này mô tả fixture nội bộ.

[18 lượt đo chính](evidence_02h/final-benchmark.jsonl) · [Đo đủ 9.310 query](evidence_02h/final-full.jsonl) · [Trước tối ưu commit](evidence_02h/full.jsonl)

## Bảo toàn và giới hạn

Snapshot `/workspace/Vendor_Scrapper_backup_02h/post_02g.tar.gz` có SHA-256 `5c049a8dbeade258db7c2274b23a03be4f0f059e2b22702679af72b18ac1c08a`. Đã khôi phục và kiểm tra 282 file trước khi sửa. Trong 177 file dự án ban đầu, ba file thay đổi là maps_access.py, query_queue.py và run_store.py. File tổng, sáu file runtime, tám đối tượng UNKNOWN và toàn bộ báo cáo cũ khớp baseline. Mảng 9.310 query khớp từng byte và đúng thứ tự với baseline 02A, SHA-256 `05dcfebfbd68505b83fa5c025075230096cdcb2636581d4c3c3102cf231cb699`. [Đối chứng trước/sau](evidence_02h/integrity.json)

**Giới hạn.** Tốc độ Google Maps thực tế, tỷ lệ URL lặp thật, độ chính xác của bằng chứng alias và độ ổn định dài ngày với bốn Worker còn UNKNOWN. Việc đổi phiên bản bộ trích xuất hoặc chính sách chi tiết cần một profile mới và phiên tương thích. Task 02I có thể kế thừa lease, số lần thử, lý do lỗi và URL chưa giải quyết để xây chính sách retry và phục hồi. Xác minh danh tính giữa hai URL còn thuộc 02J. Hệ thống sản xuất tiếp tục dùng JSON.
