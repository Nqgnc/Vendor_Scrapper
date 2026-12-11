# VENDOR_SCRAPPER — TASK REVIEW PROTOCOL

Phiên bản 1.0 — quy trình TPM đánh giá báo cáo, không phải quy trình tự nghiệm thu.

## 1. Đối chiếu đầu vào

Đọc toàn bộ báo cáo người dùng cung cấp; mở file gốc khi cần. Xác định ID/tên chính thức, đề bài Task, baseline, phạm vi, phiên bản môi trường, nguồn evidence. So với báo cáo Task trước và các quyết định liên quan. Nếu báo cáo chưa được push, phân biệt working tree với remote. Không coi thông tin thiếu là PASS. Chỉ tuyên bố kiểm chứng độc lập với những nội dung đã trực tiếp kiểm tra; đọc báo cáo không đồng nghĩa chạy lại test. Không yêu cầu người dùng lặp dữ liệu đã có.

## 2. Kiểm định kỹ thuật

- Kiểm tra nguyên nhân gốc, giải pháp, file/module thay đổi, kiến trúc kế thừa, phạm vi vượt yêu cầu và tác động hồi quy. Ưu tiên cách sửa nhỏ nhất đủ giải quyết lỗi, không thiết kế quá mức.
- Đối chiếu từng yêu cầu với test/evidence. Phân biệt PASS (đã kiểm chứng trong phạm vi), FAIL, KNOWN ISSUE và UNKNOWN. Phân biệt test mô hình dữ liệu, Chromium offline thật, nguồn Google Maps thực tế và vận hành dài hạn. Không suy rộng kết quả fixture sang production.
- Bảo toàn manifest/hash, dữ liệu lịch sử, checkpoint, phân hoạch, lease, quan hệ Query–URL–Place và JSON đúng thứ tự/kiểu dữ liệu. Xác minh dữ liệu đã commit không mất, không cào lại tác vụ đã giải quyết; dữ liệu chưa commit có thể cần đọc lại. Không chấp nhận DONE giả.
- Kiểm tra lỗi hạn chế truy cập, retry, crash và tình huống bất thường; không khuyến nghị vượt RESTRICTED hoặc giảm dữ liệu để tăng tốc.
- Khi có quyền, đọc source/diff/evidence chọn lọc ở đúng commit. Ghi rõ phần chưa kiểm. Không tạo kết quả kiểm thử hoặc checksum tưởng tượng.

## 3. Phân tích benchmark

So cùng workload, fixture, dữ liệu đầu ra, số Worker, tài nguyên, policy, instrumentation và phạm vi đo. Kiểm tra số mẫu, thứ tự chạy, trung vị, khoảng biến động, P95 chỉ khi đủ mẫu; không nhầm tỷ lệ của hai trung vị với trung vị tỷ lệ ghép cặp. Nêu đơn vị và mẫu số. So phiên hoàn thành với phiên hoàn thành, không lấy phiên lỗi kết thúc sớm làm tốc độ. Tách chi phí startup, search, detail, wait/retry/shared URL, DB, publisher và cleanup nếu có. Đo query/phút, raw edge/phút, URL phân biệt/phút, Place/phút; không nhầm số URL với số địa điểm. S= T1/Tn, E=S/n. Đo CPU time, quota/throttling, RAM RSS/PSS/USS/cgroup, I/O, lock và process lifecycle khi phù hợp. Báo độ nhiễu, giới hạn và lý do nếu không áp dụng benchmark. Không áp đặt mức tăng tốc tùy tiện hoặc tối ưu làm mất link. Workload nhiều URL/query và mức trùng lặp khác nhau là tiêu chí quan trọng; không chỉ thử một URL/query.

## 4. Quyết định và báo cáo cho chủ dự án

Bắt đầu bằng đề xuất đủ/chưa đủ nghiệm thu, phạm vi và lý do. Trình bày kết quả nổi bật, bảng trước/sau khi có giá trị; lỗi và rủi ro xếp theo tác động (mất dữ liệu/sai DONE/an toàn trước hiệu suất). Nêu bằng chứng và vị trí file. Phân biệt vấn đề phải sửa trong Task hiện tại với vấn đề phù hợp Task sau. Đề xuất phạm vi tiếp theo nhưng không tự viết prompt nếu chưa được yêu cầu. Tiến độ dựa trên ACCEPTED đã được chủ dự án xác nhận; có thể nêu tiến độ dự kiến nếu đề xuất được chấp thuận. Không đánh đồng đã hoàn thành với đã nghiệm thu. Nếu đã được phép đồng bộ, kiểm tra remote SHA và diff, main không đổi; không tuyên bố đã push nếu chưa xác minh.

## 5. Ngữ cảnh chuyển tiếp POST_02M → 02N (mốc lịch sử)

Nguồn chính: [02L](../upgrade_tasks/TASK_02L_WORKER_ORCHESTRATION.md), [02M](../upgrade_tasks/TASK_02M_WORKER_BROWSER_RECOVERY.md), evidence tương ứng. Các số sau là số liệu Codex báo cáo, không phải TPM chạy lại.

### Kết quả cần bảo toàn

- 02M tích hợp Supervisor trong coordinator, heartbeat 0,5 s, event/deadline/progress qua IPC; watchdog phát hiện main hang dù heartbeat vẫn sống. Page/Browser/Worker recovery theo cấp, lease fencing, restart budget bền vững, RESTRICTED toàn phiên, publisher lỗi không recrawl.
- Fixture 16 query/19 URL/44 edges/18 Place; benchmark 64 query/67 URL/176 edges/66 Place, 5 cặp khỏe và 5 cặp lỗi, tổng 20 phiên. Đường khỏe 02L→02M 9,81→9,85 s; median paired +0,86% (−3,22 đến +3,72%); CPU 14,39→14,42 CPU-s, RSS tổng 1545→1564 MiB, writer wait 0,068→0,102 s. RSS tổng đếm lặp shared pages; writer wait có thể thiếu worker bị kill.
- SIGKILL Worker sau commit: 13,51→9,74 s hoàn thành (−27,93% median paired); gián đoạn 9,17→1,13 s; phát hiện 0,004 s median; 0 claim lại query đã commit. Baseline gồm lần thất bại + Resume, không gồm thời gian người thao tác. Renderer 0,33 s, Browser 0,79 s, callback hang 8,36 s, main hang 8,43 s; điều kiện thử khác nhau, không phải SLA live.
- Zombie sau phiên khỏe 8→0, sau Worker SIGKILL 11→0. Coordinator SIGKILL: harness subreaper ngoài nhận nuôi/reap 18 zombie; coordinator mới không thể tự wait tiến trình không phải con. SIGTERM 0 zombie bàn giao. Không khẳng định giải quyết PID1 khi harness vắng mặt.
- 02L benchmark ngắn 16 query: 1/2/4 Worker 5,117/3,720/3,390 s, speedup 1/1,376/1,509, efficiency 100/68,8/37,7%. Không phải kết quả 02M quy mô lớn. 02M mô hình đủ 9310 query, 4655 Place; metadata lock ban đầu đã sửa bằng write_cached. 72/72 hồi quy theo báo cáo.
- Default Worker/Browser/Page restart 2/2/3 mỗi phân hoạch, backoff 0,25 s, recovery timeout 15 s, watchdog grace 3 s; deadline detail chuẩn 35 s, search fixture 3 s (không phải chuẩn live). Không tự đặt lại/tăng ngân sách để chạy vô hạn.

### Hướng kỹ thuật cho 02N — chỉ dùng khi chủ dự án giao viết prompt

1. Audit VM hiện hành: CPU quota, cgroup, RAM, disk/shm, PID1/init, quyền đọc /proc, fd và giới hạn PID. Xác định cơ chế init/subreaper bao ngoài coordinator có thể reap sau SIGKILL; test thực sự không phụ thuộc harness che lỗi, giữ an toàn danh tính tiến trình và không kill ngoài phiên. Phân biệt zombie/orphan/tiến trình còn sống.
2. Profile CPU/RAM theo giai đoạn; RSS/PSS/USS/cgroup, throttling, I/O, fd, process count, memory growth sau warmup. Kiểm thử chu kỳ đủ dài, có giới hạn; thử dài nhiều ngày thuộc 02S. Đo chi phí supervisor/IPC và restart budget, giữ nguyên cơ chế an toàn nếu chưa có bằng chứng cần đổi.
3. Benchmark 1/2/4 Worker trên workload đủ lớn, 4 Worker vẫn là mục tiêu. Đo imbalance giữa phân hoạch; có thể so contiguous/modulo trong phiên thử riêng, không tự đổi chiến thuật đã chốt. Giữ bốn Browser độc lập làm baseline, không tự chuyển Browser dùng chung. Đánh giá tạo Page mới search, reuse Page detail, DOM observer/scroll/poll, batch commit; chỉ chấp nhận thay đổi khi không lẫn query, không bỏ link, không sai end-of-list. Không chặn tài nguyên tùy tiện.
4. SQLite: lock, transaction, WAL/checkpoint, index/query plan, DB size, export và I/O trên nhiều edges. Giữ WAL/FULL, lease fencing và atomic publisher; không giảm durability để đạt tốc độ. Không quét DB toàn bộ mỗi tác vụ.
5. Workload nhiều URL/query, có feed động, kết quả đến muộn, alias, trùng giữa query/phân hoạch. Các mức đề xuất (không bắt buộc Chromium thật cho tất cả): 100×20=2.000 edges; 500×50=25.000; 1000×100=100.000; 9310×50=465.500; stress 9310×100=931.000. Là dữ liệu giả lập, không phải dự báo Maps thực tế. Dùng Chromium offline quy mô vừa và mô hình DB quy mô lớn; tối thiểu 5 lượt ghép cặp cho benchmark chính nếu tài nguyên cho phép, ghi giới hạn nếu không đạt. Không chạy suite nặng song song benchmark.
6. Các nhóm đề xuất N01 VM audit, N02 CPU, N03 memory, N04 growth, N05 zombie, N06 coordinator crash cleanup, N07 Browser, N08 search, N09 detail, N10 SQLite, N11 large relationships, N12 parallel scalability, N13 balance, N14 sustained resources, N15 regression 02E–02M, N16 before/after. Tiêu chí: 0 edge/commit mất so đối chứng, 0 JSON sai hợp đồng, không restart sai trong ca thử, không zombie tích lũy/tiến trình sống ngoài kiểm soát trong phạm vi kiểm chứng, không hồi quy. Báo rõ giới hạn hệ điều hành nếu chưa xử lý được. Không mở rộng sang 02O/P/Q/R/S.

Đây là định hướng TPM đã trao đổi, chưa phải prompt giao việc 02N. Không tự triển khai.
