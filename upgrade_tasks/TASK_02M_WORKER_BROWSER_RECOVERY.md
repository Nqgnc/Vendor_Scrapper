# Task 02M — Giám sát và phục hồi Worker, Browser

**Kết quả nghiệm thu ngoại tuyến.** Ở năm cặp chạy khỏe, chi phí thời gian trung vị của Supervisor là **+0,86%**. Khi SIGKILL một Worker sau commit, phân hoạch tiếp tục sau **1,13 s**, toàn phiên hoàn thành và dữ liệu khớp đối chứng. Giới hạn còn lại là quyền thu hồi zombie khi chính coordinator bị SIGKILL.

## Phạm vi và khả năng khôi phục

Đường chạy được kiểm tra là `run.py --sqlite` trên Linux, bốn phân hoạch cố định, hai giai đoạn độc lập, SQLite v5 và profile `restaurant-quality/1+detail/1`. Chromium chạy thật với context offline và fixture cục bộ. Mô hình toàn manifest dùng đầu vào DOM giả. Mốc Git là `a20b9383820d9e80c7fc351002e86ab46cdc2a5c`; baseline so sánh là **working tree sau 02L**, bao gồm file ngoài Git.

Snapshot nằm tại `/workspace/Vendor_Scrapper_backup_02m/post_02l.tar.gz`, SHA-256 `2dc15aab06cc966f376cd5f9e06e5e7cce292aa763cb807a81b7f6a87ea222ed`. Cây giải nén `restored/` đã đối chiếu đủ 422 file. Kiểm tra riêng 317 file hiện hữu ngoài Git, tám đối tượng UNKNOWN, dữ liệu lịch sử 14.711 dòng, runtime, link và checkpoint. Hai file nguồn hiện hữu có thay đổi là `restaurant/coordinator.py` và `restaurant/detail.py`; module mới là `restaurant/supervisor.py`. Manifest 9.310 query khớp từng byte, SHA-256 `05dcfebfbd68505b83fa5c025075230096cdcb2636581d4c3c3102cf231cb699`. [Đối chứng](evidence_02m/integrity.json)

## Cơ chế vận hành

| Thành phần | Quyết định và bằng chứng |
|---|---|
| Coordinator | Giữ khóa phiên của 02L. Mỗi lần spawn tạo UUID và ghi phân hoạch bền vững trước khi Worker nhận việc. Worker đăng ký owner riêng, khai báo PID và lưu PID, thời điểm sinh, session ID của Browser. Publisher vẫn tập trung. [Coordinator](../restaurant/coordinator.py) |
| Giám sát | Heartbeat cập nhật ô nhớ dùng chung mỗi 0,5 s. Luồng chính báo giai đoạn, query/URL, token, Browser, thời điểm và deadline qua pipe ở ranh giới tác vụ. Khi chờ, nó báo rõ retry, lease hoặc URL chung và kiểm tra lại hàng đợi. Một luồng đọc cho mỗi pipe ngăn frame dang dở chặn watchdog. Coordinator chờ sự kiện tối đa 0,5 s. Đồng hồ monotonic đo thời gian trong tiến trình; SQLite giữ mốc retry/lease theo chính sách 02I. [Pulse và vòng điều phối](../restaurant/supervisor.py) |
| Page và Browser | Trang tìm kiếm mở mới theo từng query. Có sự kiện crash của renderer, đóng Page/Context và mất kết nối Browser. Ở lượt xử lý tiếp theo, Worker sửa đúng cấp, mở lại route offline nếu cần. Adapter chi tiết nhận Page theo từng lease, kể cả lease kế tiếp do transaction cấp sẵn. Cấp phục hồi có deadline riêng. [Adapter](../restaurant/detail.py) |
| Worker và tiến độ | Khi Worker chết hoặc quá hạn, coordinator xác minh và dọn cây tiến trình trước khi thu hồi quyền. Transaction chỉ trả lại lease RUNNING mang owner của thế hệ cũ. Commit và phần việc kế tiếp xác định từ SQLite. Lỗi tác vụ dùng `failures`, mất lease do crash dùng `crashes`; lịch sử restart được lưu riêng. Dừng có kiểm soát trả việc chưa xong mà giữ ngân sách tác vụ. [Thu hồi](../restaurant/supervisor.py) · [Retry 02I](../restaurant/recovery.py) |
| Chống restart lặp | `supervisor_generation` lưu active, blocked và thời điểm được chạy lại; `supervisor_event` đếm theo phân hoạch và cấp; `supervisor_browser` lưu danh tính Browser. Kiểm tra hạn chế trước khi duyệt phục hồi và trước khi mở Browser/Worker. Resume dưới khóa phiên xử lý thế hệ còn active trước khi cấp quyền mới. Phiên bị dừng cứng có thể sử dụng một lượt phục hồi cho mỗi phân hoạch còn việc và còn thế hệ chưa đóng. |
| Vòng đời Linux | Worker và tiến trình kế thừa được đánh dấu bằng UUID trong môi trường. Coordinator là subreaper trong thời gian điều phối. Khi cần gửi tín hiệu, Supervisor ghim pidfd, xác minh PID, thời điểm sinh và UUID; nó chỉ wait cho con đã được nhận nuôi và nhận diện. Quét `/proc` ở ranh giới vòng đời. Cờ dừng dùng một writer để một Worker chết khi đọc không giữ khóa của toàn phiên. [Thử rào danh tính](evidence_02m/ownership.log) |
| Trạng thái cuối | Mã 0 đòi hỏi Worker đã kết thúc, đối soát manifest, token, quan hệ, Place và JSON cuối. Mã 1 cho tiến độ chưa đủ hoặc SIGTERM, 2 cho RESTRICTED, 3 cho cấu hình, 4 cho điều phối/lưu trữ hoặc hết ngân sách tiến trình, 5 cho publisher/metadata. `status.json` giữ nguyên nhân và mã thoát từng lần chạy, kể cả lần bị SIGKILL trong phiên sau đó DONE. |

### Lệnh chạy và các giới hạn thời gian

```bash
cd /workspace/Vendor_Scrapper
export PLAYWRIGHT_BROWSERS_PATH=/workspace/.vendor-scrapper/browsers
export PYTHONDONTWRITEBYTECODE=1
py=/workspace/.vendor-scrapper/venv/bin/python
trial=$(mktemp -d)
"$py" run.py --sqlite --new --workers 4 --session "$trial/session" \
  --output "$trial/restaurants.json" --offline upgrade_tasks/evidence_02m/fixture.json
```

Để Resume, dùng cùng tham số, thay `--new` bằng `--resume`. Mỗi phân hoạch mặc định có `--worker-restarts 2`, `--browser-restarts 2`, `--page-restarts 3`. Backoff bắt đầu ở `--restart-backoff 0.25` giây, tăng gấp đôi. `--recovery-timeout 15` giây giới hạn thao tác phục hồi và trần backoff Worker; backoff cục bộ chặn ở nửa thời gian này. `--watchdog-grace 3` giây là biên cho watchdog. Deadline tác vụ dùng chính sách 02I cộng ngân sách ghi SQLite; fixture dùng 3 s tìm kiếm, policy chuẩn cho chi tiết là 35 s. Bộ đếm sống qua Resume. Khi một phân hoạch đã bị khóa do hết ngân sách, cần kiểm tra nguyên nhân trước khi quyết định vận hành tiếp.

Các giá trị mặc định cho phép hấp thụ hai lỗi kỹ thuật nối tiếp; fixture kiểm tra cả trường hợp đặt ngân sách bằng 0 hoặc 1. Chi phí khởi tạo, thời gian phát hiện và khoảng gián đoạn đo dưới đây là căn cứ ngoại tuyến. Ngưỡng vận hành dài hạn trên Google Maps thực tế còn UNKNOWN.

## Kiểm thử sự cố

Fixture chức năng có 16 query, 19 URL phân biệt, 44 quan hệ, 18 Place. Mỗi ca dùng thư mục riêng. Với phiên DONE, harness so từng quan hệ Query–Link, khóa địa điểm và **từng giá trị trong JSON 12 trường** với fixture. “Gián đoạn” là thời gian từ tiêm lỗi đến lượt query/link kế tiếp của cùng phân hoạch. Đây có thể là một tác vụ khác đang đủ điều kiện. [Harness](evidence_02m/exercise.py) · [Điểm tiêm lỗi](evidence_02m/inject.py) · [Đối chứng link](evidence_02m/edges-16.json)

| Nhóm | Kết quả ngoại tuyến |
|---|---|
| M01 — tích hợp | PASS. Một coordinator và bốn phân hoạch, đường vào CLI hiện hữu. SQLite và publisher xác minh kết quả cuối. |
| M02 — heartbeat | PASS. Khi ngắt riêng heartbeat trong thử nghiệm, watchdog ghi `heartbeat expired`. Khi luồng chính ngủ và heartbeat vẫn chạy, nguyên nhân là `main deadline exceeded`. [Heartbeat](evidence_02m/heartbeat.jsonl) · [Luồng chính](evidence_02m/M-hang-timeline.json) |
| M03 — treo và chờ hợp lệ | PASS. Tải fixture chậm, chờ retry/URL chung, tranh writer 0,4 s và phân hoạch nghiệp vụ bị chặn có trạng thái riêng. Thử treo luồng chính cho thấy phân hoạch có việc lại sau 8,43 s. [Khóa](evidence_02m/lock.jsonl) · [Các ca 02L](evidence_02m/regression_l.log) |
| M04 — Worker chết | PASS. SIGKILL trước commit tìm kiếm và tại chi tiết đều kết thúc DONE; thay riêng phân hoạch bị lỗi. [Tìm kiếm](evidence_02m/before.jsonl) · [Chi tiết](evidence_02m/detail.jsonl) |
| M05 — Browser chết | PASS. SIGKILL Chromium tạo đúng một sự kiện phục hồi Browser, giữ PID Worker, tiếp tục sau 0,79 s. [Timeline](evidence_02m/M-browser-timeline.json) |
| M06 — renderer, callback | PASS. `chrome://crash` làm renderer thật lỗi; thay Page trong cùng Browser sau 0,33 s. Callback Playwright treo cần thay Worker, gián đoạn 8,36 s. Khi thao tác phục hồi Browser bị treo, thời gian đến lượt tiếp là 5,63 s với timeout thử nghiệm 3 s và grace 1 s. [Renderer](evidence_02m/renderer.jsonl) · [Callback](evidence_02m/callback.jsonl) · [Tăng cấp](evidence_02m/repairhang.jsonl) |
| M07–M08 — phân hoạch, giai đoạn | PASS. Đối chiếu ordinal, query và partition trong SQLite. Sau lỗi ở chi tiết, Worker thay thế tiếp tục theo phase bền vững. Giao dịch ghi Place bị SIGKILL trước commit phải đọc lại một lượt. Khi SIGKILL sau commit, Place vừa ghi có 0 lượt xử lý lại; lease kế tiếp cấp trong cùng commit được thu hồi. [Trong transaction](evidence_02m/link-tx.jsonl) · [Sau commit](evidence_02m/link-after.jsonl) |
| M09 — token | PASS. Gọi renew bằng token cũ thực sự bị từ chối sau crash query/link. Sửa query bên trong transaction rồi SIGKILL trả lại nguyên manifest. [Rollback](evidence_02m/during.jsonl) · [Hai token bị từ chối](evidence_02m/double.jsonl) |
| M10 — ngân sách | PASS cho Worker, Browser và Page. Ở ca Worker với ngân sách 1, hai lần chết, mã 4 ở cả lần chạy đầu và Resume; phân hoạch lỗi có đúng một lần thay. [Ngân sách](evidence_02m/M-budget-timeline.json) |
| M11 — RESTRICTED, lỗi toàn phiên | PASS. Limited View xuất hiện khi phân hoạch 0 đang backoff; không khởi chạy thế hệ thay thế, mã 2. Thiếu Chromium cho mã 3. Giả lập SQLite đầy đĩa cho mã 4 và 0 restart. Publisher lỗi cho mã 5; Resume có thể xuất lại dữ liệu đã commit. [Hạn chế](evidence_02m/M-restriction-timeline.json) · [Storage](evidence_02m/storage.jsonl) · [Cấu hình](evidence_02m/config.jsonl) |
| M12 — tiến trình | PASS khi coordinator còn sống trong các ca Worker, Browser và renderer. PID/start-time sai hoặc khác UUID đều chặn tín hiệu. **KNOWN ISSUE** khi chính coordinator bị SIGKILL, xem giới hạn bên dưới. |
| M13 — hai Worker chết | PASS. Hai phân hoạch 0 và 1 gặp SIGKILL, thay đúng hai Worker. Gián đoạn tương ứng 0,96 và 1,01 s. Hai phân hoạch còn lại tiếp tục và toàn phiên DONE. [Timeline](evidence_02m/M-double-timeline.json) |
| M14 — Resume | PASS về dữ liệu. SIGTERM trả 1, Resume trả 0. Sau SIGKILL coordinator, status cũ còn RUNNING, Resume lấy lại khóa, dọn thế hệ cũ, đối soát đủ 16 query, 44 quan hệ và 18 Place. [SIGTERM](evidence_02m/term.jsonl) · [SIGKILL](evidence_02m/coordinator.jsonl) |
| M15 — hồi quy | PASS. 72/72 test 02E–02K. Hồi quy 02L gồm shared URL, blocked, hết retry, resume ở biên phase, publisher và profile. Mô hình bốn tiến trình đối soát từng ordinal và URL cho 9.310 query, đúng 2.328 / 2.328 / 2.327 / 2.327, 4.655 Place. Đợt đầu mô hình phát hiện tranh khóa ở lệnh ghi metadata thế hệ; sau khi dùng `write_cached` của 02I, toàn manifest đạt DONE. [Hồi quy](evidence_02m/regression-final.log) · [Log 02L](evidence_02m/regression-l-final.log) · [Lỗi ban đầu](evidence_02m/scale.err) · [Mô hình sau sửa](evidence_02m/scale-final.json) |
| M16 — hiệu suất | PASS ngoại tuyến. Xem kết quả ghép cặp bên dưới. |

**Kiểm tra bổ sung.** Khi Worker thay thế đang giữ lease hợp lệ cho chính tác vụ cũ, thử ghi payload bằng token cũ bị từ chối cho cả query và link. Hết ngân sách Page hoặc Browser cũng giữ phân hoạch bị khóa qua Resume. SIGKILL sau khi phân hoạch đã commit hết việc cho mã 0 sau đối soát, có 0 restart. Thử chạy coordinator thứ hai trên cùng phiên cho mã 3 trong khi coordinator thứ nhất hoàn thành với mã 0. Ở phép thử hai Worker chết, hai phân hoạch khỏe bắt đầu thêm lần lượt 6 và 2 tác vụ trước khi phân hoạch lỗi đầu tiên tiếp tục. [Đối chứng timeline](evidence_02m/audit.log) · [Khóa phiên](evidence_02m/dual.jsonl) · [Commit cuối](evidence_02m/terminal.jsonl)

## Benchmark ghép cặp

Mỗi phiên xử lý 64 query, 176 quan hệ nguồn và 66 Place. Có cả URL dùng chung, URL bí danh và feed tải chậm. Mỗi chế độ chạy năm cặp theo thứ tự L/M luân phiên, cùng fixture, bốn Worker, cùng instrumentation và cùng VM. Baseline lỗi bị SIGKILL ngay sau commit query đầu của phân hoạch 0, kết thúc mã 4 rồi được Resume có kiểm soát; 02M tự phục hồi trong một phiên. Thời gian hoàn thành của 02L gồm cả lượt thất bại và lượt Resume, không bao gồm thao tác chờ của người vận hành. [Fixture](evidence_02m/benchmark-fixture.json) · [Tập đối chứng](evidence_02m/edges-64.json) · [Kết quả từng phiên](evidence_02m/benchmark-release.jsonl)

Bảng ghi trung vị [nhỏ nhất–lớn nhất]. CPU là giây CPU lấy mẫu cây tiến trình mỗi 0,1 s; RSS là đỉnh tổng RSS và có thể đếm lặp trang chia sẻ. Cột khóa là tổng thời gian lấy writer ở các Worker có gửi báo cáo cuối, nên có thể thiếu phần của Worker bị giết. Năm mẫu mỗi ô chưa đủ để ước lượng ổn định P95.

| Phiên | Hoàn thành (s) | CPU (s) | RSS (MiB) | Chờ writer (s) | Zombie sau phiên |
|---|---:|---:|---:|---:|---:|
| 02L khỏe | 9,81 [9,50–10,11] | 14,39 [14,13–15,19] | 1545 [1534–1566] | 0,068 [0,067–0,105] | 8 [8–8] |
| 02M khỏe | 9,85 [9,78–10,00] | 14,42 [13,87–14,83] | 1564 [1535–1571] | 0,102 [0,055–0,133] | 0 [0–0] |
| 02L SIGKILL | 13,51 [13,13–13,67] | 15,05 [14,88–15,73] | 1203 [1191–1214] | 0,040 [0,033–0,056] | 11 [11–11] |
| 02M SIGKILL | 9,74 [9,45–10,10] | 15,15 [14,34–15,60] | 1545 [1532–1577] | 0,086 [0,082–0,118] | 0 [0–0] |

- **Đường khỏe.** Chênh lệch thời gian M so với L theo từng cặp là 0,86 [-3,22–3,72]%. Số restart sai là 0/5 phiên M.
- **Đường có lỗi.** 02L báo lỗi sau 9,49 [9,18–9,62] s, lượt Resume cần thêm 4,03 [3,95–4,05] s. 02M ghi nhận tiến trình chết sau 0,004 [0,003–0,044] s. Thời gian đến tác vụ tiếp theo của phân hoạch bị lỗi là 1,13 [1,06–1,29] s với 02M và 9,17 [8,92–9,41] s với 02L. Thời gian **hoàn thành** của 02M giảm 27,93% theo trung vị ghép cặp, khoảng 24,83–30,90%.
- **Đối soát.** Cả 20 phiên hoàn thành đều khớp 64 query, 67 URL phân biệt, 176 quan hệ và 66 Place. Mỗi phiên có đúng 130 lượt điều hướng và 0 lượt lặp cùng URL. Query đã commit tại điểm tiêm lỗi có 0 lần bị claim lại. Mỗi phiên có số đo khoảng cách giữa các tác vụ cho cả bốn phân hoạch. [Tổng hợp](evidence_02m/paired-summary.log) · [Một timeline đầy đủ](evidence_02m/M-after-0.json.gz)

## Giới hạn và kết luận

**Đủ điều kiện nghiệm thu Task 02M trong phạm vi ngoại tuyến trên VM đã kiểm tra.** Dữ liệu, lease, phục hồi đúng cấp và chi phí khi chạy khỏe đã được kiểm chứng. Python 3.12.14, SQLite 3.53.1, Playwright 1.65.3 và Chromium Headless Shell 159.0.8154.6 là tổ hợp đã đo. [Phiên bản và SHA-256 source](evidence_02m/environment.json)

- **KNOWN ISSUE cho Task 02N.** Trong ca SIGKILL cả coordinator, harness Linux bên ngoài nhận nuôi và thu hồi 18 zombie; sau đó còn 0 tiến trình sống của ca thử. Coordinator mới không phải cha của các PID này. Cần kiểm tra init/subreaper bao ngoài khi triển khai VM dài hạn. Với SIGTERM, số zombie bàn giao cho harness là 0. Hồi quy của các adapter cũ mở Chromium trực tiếp có harness riêng thu hồi 45 tiến trình con. [SIGKILL](evidence_02m/coordinator.jsonl) · [SIGTERM](evidence_02m/term.jsonl) · [Hồi quy cũ](evidence_02m/regression-final.log)
- **UNKNOWN.** SLA thực tế khi Google Maps tải chậm, tải kéo dài nhiều ngày, đồng hồ hệ thống nhảy, VM mất điện, đĩa vật lý hỏng và khả năng hệ điều hành tự khởi động lại phiên sau khi VM tắt. Phép thử đầy đĩa tiêm lỗi SQLite ở adapter; phép thử crash giữa transaction dùng SIGKILL thật. Lượt DOM chưa commit có thể cần truy cập lại. P95 dài hạn và bộ nhớ thực dùng sau khấu trừ trang chia sẻ cần đo riêng.

Có thể tái hiện toàn bộ theo thứ tự bằng `bash upgrade_tasks/evidence_02m/suite.sh` trong checkout kiểm thử cùng snapshot 02L. Harness tạo database và JSON ở thư mục tạm, ghi kết quả kiểm thử vào thư mục evidence. Các file `{L,M}-{healthy,after}-{0..4}.json.gz` lưu timeline, log và sự kiện điều hướng của từng lượt benchmark. [Bộ kiểm thử](evidence_02m/suite.sh) · [Bằng chứng](evidence_02m/)
