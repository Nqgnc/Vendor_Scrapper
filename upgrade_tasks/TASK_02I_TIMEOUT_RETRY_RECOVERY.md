# Task 02I – Timeout, retry và tự phục hồi

**Đủ điều kiện nghiệm thu chính sách phục hồi trong chế độ SQLite ngoại tuyến.** Lượt đủ 9.310 query, bốn tiến trình và 1% lỗi giả lập kết thúc sau 19,362 giây. Trong lượt này có 13.966 URL riêng biệt, 18.620 quan hệ query–URL, 233 lần thử lại cần thiết, 233 lần phục hồi và 0 lượt truy cập dư thừa. Phép đối soát so từng bộ query–URL–place. Tốc độ trên Google Maps thực tế còn UNKNOWN. [Kết quả toàn bộ manifest](evidence_02i/full.json)

## Thay đổi so với 02H

Trong đường chạy JSON hiện hành, điều hướng có timeout 20 giây/lần, nghỉ tại chỗ giữa các lần thử và chờ selector riêng. Trong SQLite v4, RETRY_PENDING đủ điều kiện nhận ngay, bộ cấp việc dùng chung chưa ràng buộc phần query và chưa lưu thời điểm thử lại hay giới hạn số lần thất bại. Adapter 02G đã có bằng chứng kết thúc, thời hạn và hàng rào truy cập. 02I giữ các điều kiện này và bổ sung chính sách phục hồi cho chế độ thử riêng. [Scraper JSON](../restaurant/maps_scraper.py) · [Adapter tìm kiếm](../restaurant/maps_access.py)

| Thành phần | Hành vi sau nâng cấp |
|---|---|
| Schema v5 | Mở bằng cấu hình phiên gồm profile chi tiết, số phần và chính sách. Migration v4 chỉ thực hiện rõ ràng trên bản sao. Giữ dữ liệu và quan hệ v4, vô hiệu hóa lease đang chạy của bản sao. Kiểm thử trên bản sao v4 có place và query đã hoàn thành. |
| Phần việc | Gán query theo thứ tự manifest bằng ordinal modulo số phần. Bốn phần có 2.328, 2.328, 2.327, 2.327 query. PID thay thế nhận lại cùng mã phần. |
| Giai đoạn tìm kiếm | Chỉ nhận query thuộc phần mình. Lô URL, nguyên nhân, bộ đếm và thời điểm retry có thể ghi cùng transaction. Còn query chờ retry hoặc lease tìm kiếm thì chưa thể lấy việc chi tiết. Query hết budget giữ phần ở trạng thái báo chưa hoàn tất. |
| Giai đoạn chi tiết | Bảng part_link lập chỉ mục các URL thuộc từng phần. Một URL chung vẫn có một nhiệm vụ, một lease và kết quả dùng chung. Một phần đã tìm kiếm xong có thể xử lý chi tiết khi phần khác còn đang tìm kiếm. `advance_link` tiếp tục trả kết quả và nhận việc cùng giai đoạn bằng một commit. |
| Khi hết việc sẵn sàng | `phase` đọc một snapshot ngắn, trả giai đoạn, mốc đánh thức sớm nhất, hoặc trạng thái blocked/done/RESTRICTED. Worker thử nghiệm ngủ đến mốc khi cần. Truy vấn claim dùng index theo phần và thời điểm; không quét mọi query/URL để tìm việc đến hạn. |
| Ghi SQLite | Replay thao tác ghi đã giữ payload trong RAM, mỗi lần đều kiểm tra token. Busy/locked được thử lại cục bộ trong ngân sách ghi. Khi hết ngân sách, hoặc gặp SQLITE_FULL/IOERR/READONLY, caller nhận `PendingWrite` để tiếp tục ghi sau khi xử lý lưu trữ. |

[Chính sách và API phục hồi](../restaurant/recovery.py) · [Query queue](../restaurant/query_queue.py) · [Link store](../restaurant/link_store.py) · [Schema và backup](../restaurant/run_store.py) · [Log CLI và index thực tế](evidence_02i/cli.log)

## Timeout, budget và trạng thái

Deadline mặc định cho tìm kiếm là **90 giây**, chi tiết **35 giây**, điều hướng **10 giây**, chờ selector chi tiết **6 giây** và replay một thao tác ghi **1 giây**. Adapter chi tiết nhận thời lượng còn lại cho mỗi thao tác Playwright. Chính sách được lưu theo phiên. Budget ghi có thể dùng để bảo toàn payload sau khi phần đọc đã kết thúc. Tác vụ khỏe không ngủ backoff. SQLite v5 dùng busy timeout 30 ms mỗi lần lấy khóa.

| Lỗi | Số lần thất bại tối đa, kể cả lần đầu | Backoff đầu |
|---|---:|---:|
| Điều hướng / timeout | 3 | 1 giây |
| Tải chậm | 3 | 2 giây |
| Mạng tạm thời | 4 | 1 giây |
| Feed bất thường, selector/thiếu dữ liệu chưa xác minh | 2 | 2 giây |
| Browser đóng | 2 | 1 giây |
| Lease hết hạn sau sự cố | 3 lần thu hồi | 1 giây |

Backoff tăng gấp đôi, trần mặc định 30 giây. Ngân sách ở bảng dùng tổng số thất bại đã tích lũy cho tác vụ và ngưỡng của loại lỗi hiện tại. Số lần cấp lease, lỗi tác vụ và thu hồi lease là ba bộ đếm riêng. Hết budget chuyển REVIEW_REQUIRED. Lỗi không nhận diện hoặc chạm giới hạn kỹ thuật thiếu bằng chứng được giữ để xem xét. Token cũ bị từ chối, không ghi đè kết quả.

Limited View, CAPTCHA và HTTP 429 dẫn đến RESTRICTED và tạm dừng cấp cả hai loại việc trong phiên. Các lô đã commit còn nguyên. Trường tùy chọn vắng đã xác minh được lưu chuỗi rỗng; adapter báo lỗi selector nếu chưa đủ bằng chứng vắng. Khi mở lại database, retry đến hạn giữ nguyên trạng thái và mốc thời gian.

## Kết quả nghiệm thu

| Ca | Kết quả | Bằng chứng chính |
|---|---|---|
| I01 | PASS | Kiểm tra phân loại lỗi, ưu tiên tín hiệu hạn chế ngay cả khi thông báo chứa timeout. |
| I02–I03 | PASS | Chromium ngoại tuyến bị giữ yêu cầu điều hướng hoặc thiếu selector; query/URL chưa hoàn tất, Worker có thể lấy việc khác. |
| I04–I06 | PASS | Query lỗi nhả lease, query khỏe chạy trước, retry chưa đến hạn bị chặn. Backoff của hai lần đầu tăng gấp đôi. |
| I07 | PASS | Ghi URL từng phần rồi thử lại; URL đã commit và quan hệ nguồn vẫn còn. |
| I08 | PASS | Khóa writer thật và SQLITE_FULL thật. Khi có thể ghi, payload hợp lệ được commit với đúng một lần đọc trang fixture. |
| I09–I10 | PASS | SIGKILL tiến trình sau commit lô đầu, thu hồi lease, thay PID, giữ đủ URL cũ và mới. Token cũ và payload chờ ghi của lease cũ đều bị từ chối. |
| I11 | PASS | Điện thoại/website vắng đã xác minh vẫn được chấp nhận; thiếu bằng chứng vắng báo lỗi kỹ thuật. |
| I12 | PASS | HTTP 429 trên Chromium và quyết định Limited View ở chi tiết dừng cả hai hàng đợi. Mở lại phiên vẫn dừng. |
| I13 | PASS | Lỗi điều hướng kéo dài và lease hết hạn lặp lại đều dừng ở REVIEW_REQUIRED; phần việc báo bị chặn. |
| I14 | PASS | 1/2/4 tiến trình thật có lỗi 10%, đối soát từng cạnh và place. Ca bốn PID ghi chi tiết trước khi phần 0 xong tìm kiếm. Tám cạnh dùng năm URL, chỉ năm lượt chi tiết. Kiểm thử riêng xác minh URL dùng chung còn đúng khi retry. |
| I15 | PASS | Hồi quy 02E–02H gồm lưu trữ, checkpoint, CLI, 9.310 ID hàng đợi, 20 ca Chromium, migration và quan hệ URL–place. |
| I16 | PASS trên fixture | Năm lần đo cho mỗi tổ hợp lỗi/chính sách, thêm đối chứng đường chạy khỏe v4 và lượt đủ manifest. |

[15 phép thử phục hồi](../tests/test_recovery.py) · [Log kiểm thử](evidence_02i/i.log) · [Dòng thời gian bốn PID](evidence_02i/stages.json) · [02E](evidence_02i/e.log) · [02F](evidence_02i/f.log) · [02G](evidence_02i/g.log) · [02H](evidence_02i/h.log) · [Lịch sử và migration](evidence_02i/history.log)

## Benchmark

Bốn tiến trình xử lý 240 query, 360 URL riêng biệt, 480 cạnh trong mỗi lượt. Hai phương án dùng cùng phân hoạch, cùng tập tác vụ lỗi và cùng ghi bền vững. Lỗi đầu mỗi tác vụ được chọn chiếm khoảng 4 ms, backoff thử là 25 ms. Phương án tại chỗ cũng ghi lỗi và nhận token mới nhưng đợi chính tác vụ đó; phương án trì hoãn được nhận việc khác. Đổi thứ tự chạy giữa các lần lặp. Thời gian tổng gồm khởi tạo database và tiến trình. Kiểm tra toàn tập thực hiện sau khoảng đo.

Các cặp số đọc theo thứ tự **tại chỗ → trì hoãn**. Giá trị là trung vị của năm lượt.

| Lỗi | Tổng giây | Query/s | URL/s | Trung bình mỗi lần xử lý (ms) | P95 (ms) | Retry thành công/lượt |
|---:|---:|---:|---:|---:|---:|---:|
| 0% | 0.573 → 0.587 | 418.6 → 408.9 | 627.9 → 613.3 | 2.17 → 2.24 | 1.87 → 1.56 | 0 |
| 1% | 0.607 → 0.566 | 395.7 → 423.7 | 593.5 → 635.6 | 2.68 → 2.52 | 1.90 → 1.72 | 6 |
| 5% | 0.853 → 0.702 | 281.2 → 341.7 | 421.9 → 512.5 | 3.62 → 3.02 | 29.81 → 9.33 | 30 |
| 10% | 1.115 → 0.765 | 215.2 → 313.8 | 322.8 → 470.7 | 4.99 → 3.38 | 33.36 → 13.50 | 60 |
| 20% | 1.499 → 0.881 | 160.1 → 272.5 | 240.2 → 408.8 | 7.16 → 3.90 | 33.65 → 23.40 | 120 |

| Lỗi | Timeout (Worker-s) | Chờ tại lỗi (Worker-s) | Nghỉ tới hạn khi hết việc (Worker-s) | CPU (s) | Đỉnh RSS một Worker (MiB) | Lấy khóa tổng (Worker-s) |
|---:|---:|---:|---:|---:|---:|---:|
| 0% | 0.000 → 0.000 | 0.000 → 0.000 | 0.000 → 0.000 | 0.243 → 0.226 | 20.3 → 20.3 | 0.585 → 0.632 |
| 1% | 0.025 → 0.025 | 0.145 → 0.000 | 0.000 → 0.030 | 0.245 → 0.230 | 20.3 → 20.3 | 0.863 → 0.868 |
| 5% | 0.123 → 0.123 | 0.727 → 0.000 | 0.000 → 0.077 | 0.262 → 0.263 | 20.3 → 20.3 | 0.818 → 1.093 |
| 10% | 0.245 → 0.246 | 1.461 → 0.000 | 0.000 → 0.102 | 0.299 → 0.297 | 20.3 → 20.3 | 0.966 → 1.294 |
| 20% | 0.492 → 0.492 | 2.915 → 0.000 | 0.000 → 0.058 | 0.365 → 0.321 | 20.3 → 20.3 | 0.965 → 1.575 |

Ở 0% lỗi, khoảng min–max thời gian tổng là 0.535–0.632 giây khi thử tại chỗ và 0.524–0.711 giây khi trì hoãn.

Ở 20% lỗi, khoảng min–max thời gian tổng là 1.351–1.664 giây khi thử tại chỗ và 0.852–1.123 giây khi trì hoãn.

**Chi phí đường chạy khỏe.** Đối chứng một Worker, 0% lỗi, v4 đạt 0.487 giây và v5 đạt 0.547 giây (+12.3%). V5 thêm cập nhật chỉ mục phần–URL, kiểm tra ranh giới giai đoạn và mốc sẵn sàng. Hai chính sách trên v5 tại 0% đều không phát sinh lượt retry. Ở 20% lỗi, trì hoãn loại bỏ thời gian đợi tại tác vụ lỗi nhưng vẫn có thời gian nghỉ tới hạn ở cuối phần. Cả hai chiến lược có cùng số lần truy cập cần thiết, 0 lượt dư thừa, 0 nhiệm vụ tồn và phục hồi 100% các lỗi đã tiêm. Không có tỷ lệ phục hồi để tính ở 0% lỗi.

CPU cộng phần điều phối và phần xử lý được đo trong Worker. Độ trễ BEGIN IMMEDIATE gồm cả chi phí câu lệnh; tổng cộng dồn có thể lớn hơn thời gian thực khi nhiều tiến trình chờ đồng thời. P95 là trung vị của các P95 từng lượt. [Số đo từng lượt](evidence_02i/final-benchmark.jsonl) · [Lượt đủ 9.310 query](evidence_02i/full.json)

## Bảo toàn và giới hạn

Đã khôi phục snapshot sau 02H, đối chiếu 308 file trước khi sửa. Archive đặt tại `/workspace/Vendor_Scrapper_backup_02i/post_02h.tar.gz`, SHA-256 `ba27656cbac6d572ea929b08d552e8f3039ca66db149b67f5278e474189dd3cc`. Trong 203 file dự án ban đầu, bốn file đã sửa là link_store.py, maps_access.py, query_queue.py và run_store.py. File tổng 14.711 nhà hàng, sáu file runtime, tám đối tượng UNKNOWN và báo cáo cũ khớp checksum. Toàn bộ 9.310 query khớp từng byte và đúng thứ tự, SHA-256 `05dcfebfbd68505b83fa5c025075230096cdcb2636581d4c3c3102cf231cb699`. [Đối chứng sau cùng](evidence_02i/integrity.json)

**Giới hạn.** Các ngưỡng là mặc định thử nghiệm, chưa hiệu chỉnh với độ trễ Maps thật. Deadline chi tiết cần adapter truyền thời gian còn lại cho thao tác có thể chặn. Một renderer hoặc callback treo cứng vẫn cần giám sát tiến trình ở 02M. Payload chỉ còn trong RAM trước commit có thể mất nếu tiến trình bị giết; các commit trước đó được phục hồi. Mốc retry lưu theo đồng hồ máy ảo. Benchmark công bố riêng thời gian chờ khóa, thời gian nghỉ khi không có việc đến hạn và thời gian chiếm Worker ở tác vụ lỗi.

**Chuyển tiếp.** 02J có thể dùng URL nguyên văn, bằng chứng quyết định và các trường hợp REVIEW_REQUIRED để kiểm chứng bộ lọc/định danh. Phân hoạch và chặn chuyển giai đoạn hiện là API đã thử nghiệm; điều phối dài hạn thuộc 02L. Hệ thống sản xuất tiếp tục sử dụng JSON.

Để tái hiện từ thư mục dự án, dùng Python của môi trường với `PYTHONPATH=.` và `PLAYWRIGHT_BROWSERS_PATH=/workspace/.vendor-scrapper/browsers`. Chạy `python tests/test_recovery.py` và `python upgrade_tasks/evidence_02i/benchmark.py`. CLI thử một query nhận thêm `--detail-profile fixture/1 --retry-trial`. [Mã benchmark](evidence_02i/benchmark.py)
