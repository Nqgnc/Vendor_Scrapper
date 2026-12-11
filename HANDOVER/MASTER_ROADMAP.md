# Roadmap 02 — 14/22 Task đã nghiệm thu

Thứ tự và tên lấy từ [yêu cầu chính thức của Task 02A](../upgrade_tasks/evidence_multi_ai_workflow/roadmap_source.md). [Registry](TASK_REGISTRY.json) lưu trạng thái và đường dẫn báo cáo tính từ gốc repo. 02M được nghiệm thu ngoại tuyến. Phạm vi tương lai dưới đây là tóm tắt chủ đề; đề bài và tiêu chí chi tiết do chủ dự án giao từng Task.

| Task | Tên | Phạm vi | Trạng thái |
|---|---|---|---|
| 02 | [Thiết kế kiến trúc nâng cấp tổng thể](../upgrade_tasks/TASK_02_UPGRADE_ARCHITECTURE.md) | Xác định thành phần, phụ thuộc và tiêu chí nghiệm thu. | ACCEPTED |
| 02A | [Rà soát và phân loại file, folder, module](../upgrade_tasks/TASK_02A_SOURCE_CODE_AUDIT.md) | Lập inventory, phân loại và bộ đối chứng. | ACCEPTED |
| 02B | [Loại bỏ bộ cào khách sạn và chức năng dư thừa](../upgrade_tasks/TASK_02B_LEGACY_REMOVAL.md) | Rút khách sạn và truy cập nguồn ngoài Maps. | ACCEPTED |
| 02C | [Hệ thống hóa cấu trúc source code](../upgrade_tasks/TASK_02C_PROJECT_RESTRUCTURING.md) | Tổ chức đường dẫn source, dữ liệu và runtime. | ACCEPTED |
| 02D | [Kiểm thử hồi quy sau tái cấu trúc](../upgrade_tasks/TASK_02D_REGRESSION_TESTING.md) | Đối chiếu hành vi, manifest và dữ liệu sau di chuyển. | ACCEPTED |
| 02E | [Bảo toàn dữ liệu, Checkpoint và Merge](../upgrade_tasks/TASK_02E_DATA_INTEGRITY_CHECKPOINT_MERGE.md) | Ghi bền vững, resume và merge an toàn. | ACCEPTED |
| 02F | [Quản lý query, phân công và trạng thái](../upgrade_tasks/TASK_02F_QUERY_ASSIGNMENT_STATE.md) | Ràng buộc manifest, phân hoạch và tiến độ từng query. | ACCEPTED |
| 02G | [Nâng cấp tìm kiếm và cuộn Google Maps](../upgrade_tasks/TASK_02G_GOOGLE_MAPS_SEARCH_SCROLL.md) | Thu mọi URL quan sát được và lưu bằng chứng kết thúc. | ACCEPTED |
| 02H | [Quản lý quan hệ Query – Link – Địa điểm](../upgrade_tasks/TASK_02H_QUERY_LINK_PLACE_RELATIONSHIP.md) | Giữ mọi quan sát nguồn, đối soát link với Place. | ACCEPTED |
| 02I | [Timeout, Retry và tự phục hồi](../upgrade_tasks/TASK_02I_TIMEOUT_RETRY_RECOVERY.md) | Phân loại lỗi và giới hạn retry cho tác vụ. | ACCEPTED |
| 02J | [Bộ lọc và nhận diện trùng lặp](../upgrade_tasks/TASK_02J_FILTER_DEDUPLICATION.md) | Lọc ở trang chi tiết, bảo toàn chi nhánh và xử lý trùng có bằng chứng. | ACCEPTED |
| 02K | [Chuẩn hóa trích xuất và lưu JSON](../upgrade_tasks/TASK_02K_DATA_EXTRACTION_JSON.md) | Chuẩn hóa sáu trường Maps và xuất đúng hợp đồng. | ACCEPTED |
| 02L | [Điều phối 4 Worker đồng thời](../upgrade_tasks/TASK_02L_WORKER_ORCHESTRATION.md) | Điều phối bốn phân hoạch với hai giai đoạn độc lập. | ACCEPTED |
| 02M | [Giám sát và phục hồi Worker, Browser](../upgrade_tasks/TASK_02M_WORKER_BROWSER_RECOVERY.md) | Phát hiện treo, phục hồi Page, Browser, Worker và Resume. | ACCEPTED |
| 02N | Kiểm soát CPU, RAM, Zombie Process và hiệu suất | Đo tài nguyên, hiệu suất và vòng đời tiến trình. | PLANNED |
| 02O | Chuẩn hóa dependencies và môi trường | Chuẩn hóa phụ thuộc và cách thiết lập runtime. | PLANNED |
| 02P | Log, thống kê và báo cáo tiến độ | Ghi log và biểu diễn tiến độ xử lý. | PLANNED |
| 02Q | Kiểm thử hồi quy toàn hệ thống | Kiểm tra hồi quy các thành phần trên đường chạy tích hợp. | PLANNED |
| 02R | Kiểm thử Google Maps thực tế | Kiểm tra hành vi trên Maps trong phạm vi truy cập hợp lệ. | PLANNED |
| 02S | Kiểm thử vận hành dài hạn với 4 Worker | Đánh giá độ ổn định của bốn Worker qua phiên kéo dài. | PLANNED |
| 02T | Nghiệm thu và hoàn thiện tài liệu | Tổng hợp bằng chứng nghiệm thu và hoàn thiện hướng dẫn. | PLANNED |
| 02U | Đồng bộ GitHub và Codex Environment | Đồng bộ phiên bản trên GitHub với môi trường Codex. | PLANNED |
