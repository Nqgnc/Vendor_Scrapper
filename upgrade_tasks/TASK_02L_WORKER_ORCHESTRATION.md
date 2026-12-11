# Task 02L — Điều phối 4 Worker đồng thời

**Kết luận: đủ điều kiện nghiệm thu đường chạy tích hợp ngoại tuyến.** Bốn tiến trình Chromium đã chạy đồng thời. Trong một lượt đo, Worker 2 mở trang chi tiết đầu tiên ở giây **1,541**; đến giây **2,639** Worker 4 mới kết thúc tìm kiếm. Phép thử quy mô riêng đã đối soát đủ **9.310 query**, đúng phân hoạch **2.328 / 2.328 / 2.327 / 2.327**. [Timeline trình duyệt](evidence_02l/timeline.json) · [Đối soát toàn manifest](evidence_02l/scale-final.json)

## Chạy trên VM

Từ checkout sau 02K, chạy một phiên Chromium ngoại tuyến với fixture gồm 16 query nguyên văn. Mặc định là bốn Worker. `--workers 1` hoặc `--workers 2` dùng cho **phiên mới riêng**.

```bash
cd /workspace/Vendor_Scrapper
export PLAYWRIGHT_BROWSERS_PATH=/workspace/.vendor-scrapper/browsers
py=/workspace/.vendor-scrapper/venv/bin/python
trial=$(mktemp -d)
"$py" run.py --sqlite --new --session "$trial/session" --output "$trial/restaurants.json" \
  --offline upgrade_tasks/evidence_02l/fixture.json
```

Để tiếp tục, chạy lại cùng lệnh với `--resume` thay `--new`, giữ nguyên phiên, số Worker, fixture và đích xuất. Thêm `--export-every 100` để yêu cầu xuất trung gian sau mỗi mốc 100 Place được chấp nhận. Có thể nhập bản chính lịch sử ở chế độ chỉ đọc bằng `--history data/data_restaurants.json` khi khởi tạo. Database lưu bản nguồn và checksum. Lệnh xuất thủ công từ dữ liệu đã commit là `"$py" -m restaurant.detail_export "$trial/session/session.sqlite"`. Đọc `$trial/session/status.json` để xác định trạng thái toàn phiên. Đường chạy JSON hiện hành vẫn dùng lệnh cũ. [Fixture](evidence_02l/fixture.json) · [JSON mẫu](evidence_02l/sample.json)

## Kiến trúc và điều kiện hoàn thành

Trước 02L, CLI JSON đã có bộ điều phối riêng; các adapter SQLite 02G–02K được gọi riêng và `detail.process_ready` có thể xuất cuối mỗi lượt xử lý. Hiện nay `run.py --sqlite` khởi tạo hoặc mở lại database v5 với profile `restaurant-quality/1+detail/1`. Một coordinator giữ khóa phiên, khởi chạy tiến trình bằng `spawn`, nhận trạng thái Worker và quản lý publisher. Phần được chọn bằng `ordinal % workers` trong SQLite, độc lập với PID. Phiên mới được tạo ở vị trí tạm rồi mới công bố database có đủ cấu hình; Resume kiểm tra manifest, nguồn, fixture, phân hoạch, profile, policy và đích xuất. [CLI](../restaurant/orchestrator.py) · [Coordinator](../restaurant/coordinator.py) · [Queue](../restaurant/query_queue.py)

```text
run.py --sqlite → phiên SQLite → spawn N Worker
  mỗi Worker → phase(part) → claim query → discover → ghi URL, quan hệ và bằng chứng kết thúc
                         ↳ chờ retry / bị chặn / hạn chế toàn phiên
             → hết tìm kiếm của riêng part → process_ready → attempt / advance_link → Place hoặc kết quả nghiệp vụ
  coordinator → kiểm tra mã thoát + đối soát manifest, bằng chứng, URL, Place, lease → xuất JSON → DONE
```

- Mỗi Worker kết nối SQLite riêng và chỉ khởi tạo Chromium khi có công việc. Worker tái sử dụng Browser/Context, dùng trang tìm kiếm mới theo lease và tái sử dụng một Page cho chi tiết. Browser và Context đóng lúc kết thúc bình thường. Query có bằng chứng DISCOVERED đã đủ cho phase gate dù các URL chưa hoàn tất. [Adapter tìm kiếm](../restaurant/maps_access.py) · [Phase gate](../restaurant/recovery.py)
- URL dùng chung có một lease. Worker ưu tiên URL đến hạn, chờ khi hết công việc sẵn sàng, phân biệt retry, lease cũ và kết quả do phần khác xử lý. Tín hiệu đánh thức sau commit cùng việc kiểm tra lại deadline tránh vòng lặp bận. Worker gặp query hết budget trả `query_blocked`; các phần khỏe vẫn có thể hoàn tất. RESTRICTED tạm dừng toàn phiên. [Quản lý chi tiết](../restaurant/detail.py) · [Quan hệ Link–Place](../restaurant/link_store.py)
- Worker dùng lại `process_ready` với xuất cục bộ tắt. Coordinator nhận thông báo theo mốc; các thông báo đang chờ được gộp. Xuất trung gian và cuối mang nhãn riêng trong metadata. Kết quả cuối được đọc lại để kiểm tra số dòng, STT, thứ tự 12 khóa, kiểu dữ liệu, năm trường rỗng và SHA-256. Nếu byte đã xuất tại mốc vẫn giống hệt thì publisher có thể bỏ qua thao tác thay file. JSON chỉ có dữ liệu nghiệp vụ. [Publisher](../restaurant/detail_export.py)
- Báo DONE khi mọi Worker thoát hợp lệ, đúng phần, mọi query có bằng chứng kết thúc phù hợp với số cạnh, mọi link đã giải quyết, quan hệ nguồn và Place hợp lệ, không còn lease hoặc trạng thái chặn, và file cuối đã xác minh. Phiên đang chạy, bị dừng hoặc lỗi có thể đã có JSON trung gian. Khi lỗi xuất sau commit, Resume có thể tạo lại file mà không mở lại trang.

| Mã thoát | Ý nghĩa |
|---:|---|
| 0 | DONE, JSON cuối đã xác minh |
| 1 | INCOMPLETE, kể cả phần bị chặn hoặc gián đoạn |
| 2 | RESTRICTED |
| 3 | Cấu hình, phiên hoặc tham số không tương thích |
| 4 | Lỗi tiến trình/điều phối |
| 5 | Lỗi xuất JSON hoặc ghi metadata trạng thái |

## Bảo toàn và kiểm thử

Đã tạo, giải nén và kiểm tra **387 file** trước khi sửa. Snapshot `/workspace/Vendor_Scrapper_backup_02l/post_02k.tar.gz` có SHA-256 `0a7c9c7801f9c85f4d120538e245a85c3b322d6e70ac4f56210110d38308e475`. Bộ 9.310 query so từng byte và thứ tự với 02A, SHA-256 `05dcfebfbd68505b83fa5c025075230096cdcb2636581d4c3c3102cf231cb699`. File tổng, 6 file trạng thái sản xuất, 8 đối tượng UNKNOWN và báo cáo trước đó được đối chiếu với bản phục hồi. [Đối chứng](evidence_02l/integrity.json)

Đã chạy một phiên tích hợp xuất **14.713 dòng** gồm 14.711 dòng lịch sử và 2 Place mới. So sánh từng trường cho cả 14.711 dòng. Đúng **37/37** địa chỉ được chuyển có giá trị gốc nguyên văn `"N/A"`, giá trị xuất là `""`; tất cả địa chỉ khác khớp. 81 giá trị totalScore được để trống theo hợp đồng 02K. [STT và địa chỉ trước/sau](evidence_02l/addresses.json) · [Lượt xuất có lịch sử](evidence_02l/extra-final.log)

| Ca | Trạng thái | Kết quả |
|---|---|---|
| L01–L03 | PASS | CLI khởi chạy thật. PID tiến trình và PID Browser riêng theo từng phần. Phân hoạch toàn manifest đúng số lượng và ordinal. |
| L04–L06 | PASS | Tìm nguyên query qua Google Maps DOM fixture, dùng marker cuối feed, bảo toàn từng URL quan sát. Không có Worker mở chi tiết trước khi kết thúc tìm kiếm phần mình. Có chồng lấn tìm kiếm–chi tiết giữa hai phần. |
| L07–L08 | PASS | Đối soát cả 12 trường, từng query–URL, Place và Alias. Fixture tranh cùng định danh có 4 URL, đúng 1 ACCEPTED, 3 DUPLICATE_VERIFIED. Fixture chung nguyên URL chỉ mở 1 trang chi tiết cho 4 query, ghi nhận chờ kết quả chia sẻ. |
| L09–L11 | PASS | Thử timeout cả tìm kiếm và chi tiết, retry đến hạn, hết budget, RESTRICTED, SIGKILL một Worker. Phần bị chặn ở tìm kiếm không bước sang chi tiết; phần khỏe về done. Dừng thật tiến trình sau commit tìm kiếm, ngay tại phase gate, giữa chi tiết và sau khi ghi retry. Resume giữ nguyên số lần xử lý của các nhiệm vụ đã giải quyết. |
| L12–L13 | PASS | Xuất ở mốc và cuối, thử lỗi publisher khi Worker còn chạy, lỗi sau commit trước bản cuối và Resume thêm 0 lượt điều hướng. Xóa cạnh nguồn trên DB thử làm phiên trở thành INCOMPLETE dù các Worker đã thoát. Đích, policy và profile 02J không tương thích bị từ chối. |
| L14 | PASS | Bốn tiến trình trên đủ 9.310 query. Đối soát từng ordinal, part, URL thô, CID của URL chuẩn, 9.310 cạnh, 4.655 Place và 4.655 dòng JSON. Thay riêng đầu vào DOM và Browser bằng mô hình để đo quy mô. |
| L15 | PASS | Suite 72 bài 02E–02K và CLI JSON ngoại tuyến, gồm merge/resume, Excel và thống kê. |
| L16 | PASS ngoại tuyến | 15 phiên Chromium độc lập, 5 lần mỗi cấu hình trên cùng workload. |
| Dài hạn, tốc độ và mức hạn chế trên Google Maps thật | UNKNOWN | Chưa chạy thực địa. |

[Kiểm thử gián đoạn thật](evidence_02l/interruptions.log) · [Lỗi và mã thoát](evidence_02l/faults-release.log) · [Alias, dữ liệu và cấu hình](evidence_02l/extra-final.log) · [Hồi quy](evidence_02l/regression-final.log) · [CLI cũ](evidence_02l/legacy-cli.log)

## Hiệu suất và timeline

Cùng 16 query, 19 URL nguyên văn, 18 Place, một số URL xuất hiện ở nhiều phần. Cấu hình offline dùng cùng khoảng ổn định cuối feed 60 ms và poll DOM 30 ms cho mọi cấu hình. Fixture làm một số query hiển thị marker muộn. Mỗi lần dùng DB và tiến trình mới; thứ tự 1/2/4 luân phiên. Tổng thời gian từ khởi chạy CLI đến khi tiến trình kết thúc, gồm cả xuất cuối. Monitor lấy mẫu cây tiến trình mỗi 100 ms; CPU là tổng thời gian quan sát được, RSS cộng các tiến trình nên có thể tính trùng vùng nhớ chung. [Mã đo](evidence_02l/trial.py) · [15 lượt và số liệu từng Worker](evidence_02l/performance.jsonl) · [Trung vị, min, max](evidence_02l/summary.json)

| Worker | Giây trung vị [min–max] | Query/phút | URL/phút | Place/phút | CPU (s) | RSS đỉnh mẫu (MiB) | S | E |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 5.117 [5.106–5.310] | 187.6 | 222.8 | 211.1 | 3.49 | 448 | 1.000 | 100.0% |
| 2 | 3.720 [3.515–3.865] | 258.1 | 306.5 | 290.3 | 4.10 | 753 | 1.376 | 68.8% |
| 4 | 3.390 [3.323–3.443] | 283.2 | 336.3 | 318.6 | 6.64 | 1443 | 1.509 | 37.7% |

| Worker | Mở Browser (s) | Tìm link (s) | Đọc chi tiết (s) | Chờ shared / retry / lease cũ (s) | BEGIN IMMEDIATE (ms) | Xuất cuối (ms) | Số điều hướng [min–max] |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0.335 | 3.725 | 0.601 | 0.000 / 0.000 / 0.000 | 2.72 | 3.52 | 34 [34–34] |
| 2 | 0.396 | 1.953 | 0.360 | 0.000 / 0.000 / 0.000 | 3.03 | 4.06 | 34 [34–34] |
| 4 | 0.604 | 1.236 | 0.323 | 0.000 / 0.000 / 0.000 | 3.65 | 3.69 | 34 [34–35] |

Thời gian giai đoạn là trung vị của trung bình theo Worker trong từng phiên; thời gian xuất tính ở coordinator. BEGIN IMMEDIATE bao gồm chi phí gọi SQLite và thời gian đợi writer. Trong workload này, mức cần thiết là 34 điều hướng (16 tìm kiếm + 18 Place). Các lần đọc thêm do tranh Alias nếu có bằng số thực tế trừ 34. Nhiệm vụ chưa giải quyết bằng 0 ở cả 15 lượt.

| Worker | PID / PID Browser | Tìm kiếm cuối trả về (s) | Điều hướng chi tiết đầu (s) | Phần done (s) |
|---:|---|---:|---:|---:|
| 1 | 38242 / 38338 | 1.631 | 1.707 | 1.952 |
| 2 | 38243 / 38282 | 1.480 | 1.541 | 1.896 |
| 3 | 38244 / 38287 | 1.578 | 1.659 | 1.909 |
| 4 | 38245 / 38315 | 2.639 | 2.678 | 2.882 |

Mốc 0 là lúc Worker đầu tiên vào giai đoạn query. Trong workload ngắn này, bốn Browser giảm thời gian tìm kiếm trung bình mỗi phần; chi phí khởi tạo tiến trình, Browser, CPU và phần query chậm nhất giới hạn mức tăng tốc toàn phiên. Chờ writer chỉ ở mức vài mili giây mỗi Worker. Các nhất quán về trạng thái đã được kiểm thử độc lập với tốc độ.

## Bàn giao

- **02M:** có PID Worker, PID Browser, trạng thái phần, lease, mã thoát, lỗi xuất và trạng thái toàn phiên. Lỗi tiến trình cần Resume; tự tái sinh Worker/Browser chưa nằm trong 02L.
- **02N:** đo lại chi phí khởi tạo, RSS và chênh lệch thời gian giữa các phần trên workload dài hơn. Benchmark nhỏ không xác lập cấu hình tối ưu dài hạn hoặc tốc độ mạng thật.
- **Tái hiện:** dùng venv và biến browser ở trên, chạy lần lượt các script trial.py, faults.py, interruptions.py, extras.py và scale.py trong thư mục bằng chứng. Chạy benchmark riêng khi các suite nặng đã dừng. Lần thử quy mô ban đầu của harness gặp khóa SQLite do ghi thẳng thay vì qua chính sách ghi 02I; bản cuối dùng lại write_cached và đối soát đủ toàn manifest.
