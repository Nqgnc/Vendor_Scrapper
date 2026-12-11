# Task 02F – Quản lý query, phân công và trạng thái

**Đủ điều kiện nghiệm thu hàng đợi thử nghiệm ngoại tuyến.** Trên cùng một database, qua bốn lượt chạy 1 → 2 → 4 → 1 Worker và một lần giết tiến trình, tập ID hoàn thành khớp chính xác tập 9.310 ID đầu vào. Có 9.311 lần cấp lease cho 9.310 query. Query được cấp hai lần chính là query của tiến trình bị giết. Cả 9.310 link fixture đều có kết quả lưu bền vững. [Bộ kiểm thử](../tests/test_query_queue.py) · [Log nghiệm thu](evidence_02f/acceptance.log)

## Phạm vi triển khai

| File | Vai trò |
|---|---|
| [query_queue.py](../restaurant/query_queue.py) | Schema v2, migration có chủ đích, xác minh manifest, transaction cấp/thu hồi lease, ghi quan sát, quyết định trạng thái và nhật ký. |
| [queue_trial.py](../restaurant/queue_trial.py) | Adapter ngoại tuyến và tiến trình Worker. Mỗi Worker nhận query tiếp theo từ cùng hàng đợi. Khi chỉ còn lease đang hoạt động, Worker chờ ngoài transaction rồi kiểm tra lại. |
| [orchestrator.py](../restaurant/orchestrator.py) | Thêm chế độ riêng qua tùy chọn `--queue-trial DIR`. CLI mặc định tiếp tục dùng cơ chế JSON của 02E. |
| [run_store.py](../restaurant/run_store.py) | Cho phép hàm kiểm tra và backup/restore nhận schema v2. Cổng mở phiên v1 vẫn kiểm tra phiên bản và cấu hình cũ. |

**Phiên và danh tính.** Mỗi database thử chứa một phiên. Danh tính query là SHA-256 của chuỗi UTF-8 nguyên văn. Cột ordinal giữ thứ tự trong manifest. Khi mở lại, hệ thống kiểm tra phiên bản schema, hash và số query, đích xuất tuyệt đối, cấu hình nghiệp vụ và từng bộ ID–ordinal–chuỗi. Số Worker được chọn ở mỗi lần chạy. Database thử là nguồn tiến độ duy nhất của chế độ này. Tùy chọn output ràng buộc danh tính đích xuất cho phiên. Fixture ghi kết quả trong database.

**Schema.** Bốn bảng v1 giữ nguyên dữ liệu. Bảng mới `task` lưu ID, thứ tự, trạng thái, số lần thử, chủ lease, token, hạn dùng và bằng chứng cuối danh sách. `observation` lưu từng link fixture theo query và kết quả giải quyết. `task_event` ghi thứ tự sự kiện, thời điểm, trạng thái đến, Worker, token và lý do. Khi nâng cấp bản sao v1, mọi query bắt đầu ở PENDING, không có quan sát hay sự kiện suy diễn từ cờ cũ.

**Giao thức lease.** Cấp phát và ghi nhật ký nằm trong cùng BEGIN IMMEDIATE. Trước khi cấp, hàng đợi thu hồi lease đã hết hạn. Mỗi lần cấp sinh token mới. Gia hạn, ghi link, ghi kết quả và đổi trạng thái đều kiểm tra ID, chủ sở hữu, token và hạn dùng sau khi đã lấy khóa ghi. Transaction kết thúc trước khi Worker thực hiện tác vụ tiếp theo. Dữ liệu quan sát đã commit trước crash vẫn có thể đối soát khi cấp lại.

| Từ | Sang | Điều kiện |
|---|---|---|
| PENDING, RETRY_PENDING | RUNNING | Cấp lease mới, tăng số lần thử và ghi lịch sử. |
| RUNNING | DISCOVERED | Lưu mọi link trong lô và bằng chứng cuối danh sách được adapter chấp nhận trong cùng transaction. Fixture dùng marker riêng. |
| DISCOVERED | COMPLETED | Lease còn hiệu lực, có bằng chứng cuối danh sách và không còn link đã quan sát nào thiếu kết quả. |
| RUNNING, DISCOVERED | RETRY_PENDING | Thu hồi do hết hạn hoặc trả việc có lý do. Link đã lưu vẫn thuộc query. |
| RUNNING, DISCOVERED | INCOMPLETE, RESTRICTED, REVIEW_REQUIRED | Worker báo nguyên nhân, nhả lease. Ba trạng thái này được giữ để xử lý tiếp theo. |

## Kết quả kiểm thử

| Nhóm | Trạng thái | Bằng chứng quan sát được |
|---|---|---|
| F01–F02 · Manifest và khởi tạo | PASS | So sánh từng byte với baseline 02A. Đủ 9.310 ID duy nhất, đúng thứ tự sau nhiều lần mở lại. SHA-256 của danh sách là `05dcfebfbd68505b83fa5c025075230096cdcb2636581d4c3c3102cf231cb699`. |
| F03–F04 · Cấp động và tranh việc | PASS | Tiến trình độc lập dùng chung database. Duyệt nhật ký theo thứ tự commit, mỗi ID chỉ có tối đa một token đang giữ việc, mỗi token chỉ được cấp một lần. |
| F05–F06 · Gia hạn và chặn ghi muộn | PASS | Gia hạn qua mốc hết hạn ban đầu, thu hồi chủ động rồi cấp lại cùng Worker với token mới. Thử ghi link, kết quả, gia hạn và đổi trạng thái bằng token cũ đều bị chặn. |
| F07 · Đổi số Worker | PASS | Tổng COMPLETED sau bốn lượt lần lượt là 350, 1.050, 2.450, 9.310. Các tập hoàn thành tăng đơn điệu. |
| F08 · Điều kiện hoàn thành | PASS | Từ chối tín hiệu Worker thoát, thiếu bằng chứng cuối danh sách hoặc còn link chưa giải quyết. Kiểm tra riêng ba trạng thái giữ lại để xem xét. |
| F09 · Crash và resume | PASS | SIGKILL sau khi lưu quan sát. Chính ID bị thu hồi được xử lý lại. Ca riêng khởi động lại khi lease cuối vẫn còn hiệu lực, hoàn thành sau lần cấp thứ hai. |
| F10–F11 · Cô lập và ràng buộc | PASS | Token của database khác bị từ chối dù ID và tên Worker giống nhau. Đổi thứ tự query, đích xuất hoặc nghiệp vụ đều chặn resume. |
| F12 · Đối soát theo ID | PASS | Tổng trạng thái luôn bằng 9.310 ở cả bốn mốc đo. Các tập ID được cấp, phát hiện và hoàn thành đều khớp manifest. Đối chiếu đủ từng bộ ID, link và kết quả với đáp án. |
| F13 · Migration, backup, restore | PASS | Nâng cấp trên bản sao SQLite lịch sử thật. Digest nội dung bốn bảng v1 khớp trước migration, sau migration và sau restore. Cả hai bản v2 đều có 9.310 PENDING, 0 link và 0 sự kiện mới. |
| F14 · Hồi quy 02E | PASS | Chạy lại E01–E12, crash tại checkpoint JSON, CLI ngoại tuyến 1/2/4 Worker, import động, module, kiểm tra CLI lỗi, Excel và migration dữ liệu. |

[Bằng chứng F01–F13](evidence_02f/acceptance.log) · [E01–E12](evidence_02f/e01-e12.log) · [Crash JSON](evidence_02f/e-crash.log) · [E13](evidence_02f/e13.log) · [CLI ngoại tuyến](evidence_02f/smoke.log)

**Lỗi phát hiện trong quá trình thử.** Ở lần chạy CLI bốn Worker đầu tiên, tranh khóa ghi làm hai mục còn ở RUNNING/DISCOVERED và 9.308 mục đã hoàn thành. Lần resume sớm gặp lease còn hiệu lực. Đã bổ sung khoảng nhường lượt 1 ms trong adapter fixture và kiểm tra hạn lease khi hàng đợi tạm hết việc. Phiên cũ phục hồi đủ 9.310. Kiểm tra bổ sung chạy CLI bốn Worker từ database mới và mở lại với một Worker. [Log trước và sau sửa](evidence_02f/cli-trial.log)

## Bảo toàn dữ liệu và giới hạn

Snapshot sau 02E đặt tại `/workspace/Vendor_Scrapper_backup_02f/post_02e.tar.gz`. Đã kiểm checksum, giải nén và xác minh 228 file trước khi sửa. Trong 123 file dự án có sẵn ngoài Git metadata, chỉ orchestrator.py và run_store.py thay đổi. Bảy file dữ liệu/runtime, tám đối tượng UNKNOWN và toàn bộ báo cáo cũ khớp snapshot. Thử lại migration đối soát 14.711 bản ghi, 16.878 khóa link và SHA-256 file xuất `3197d3e913e569781ea9f5a692691d04dfc07438801c395d021de9caeb63883a`. [Manifest và checksum](evidence_02f/integrity.json) · [Migration](evidence_02f/migration.json)

**Giới hạn đã biết.** SQLite tuần tự hóa thao tác ghi, khóa có thời hạn chờ 5 giây. Nếu tranh khóa kéo dài, tiến trình có thể báo lỗi và cần resume. Lease dùng đồng hồ hệ thống của cùng máy. Khả năng chịu thay đổi đồng hồ lớn, filesystem mạng và vận hành liên tục dài ngày chưa được kiểm chứng.

**Chuyển tiếp 02G.** Cần kiểm chứng bằng chứng cuối danh sách, tải chậm, Limited View và CAPTCHA trên adapter Maps trước khi cho phép adapter đó chuyển DISCOVERED. Kết quả ở đây chỉ xác nhận fixture. Định danh địa điểm liên query, chính sách retry nghiệp vụ và chuyển đổi production vẫn nằm ở các task tiếp theo.

**Chạy lại.** Từ thư mục dự án, dùng Python của môi trường và chạy `PYTHONPATH=. python tests/test_query_queue.py`. F13 đọc bản sao 02E từ `/workspace/Vendor_Scrapper_backup_02e/migration/`. Để thử qua CLI, chạy `python run.py --queue-trial /tmp/vendor-02f-trial --workers 4` rồi dùng lại cùng đường dẫn với số Worker khác. Database thử lưu toàn bộ lịch sử để kiểm tra lại.
