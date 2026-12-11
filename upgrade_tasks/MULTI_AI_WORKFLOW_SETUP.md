# Thiết lập quy trình Multi-AI

**Kết luận đề xuất:** đủ điều kiện sử dụng bộ hồ sơ để tiếp nhận dự án từ Git. Trạng thái bàn giao của nhiệm vụ quản trị là **AWAITING_REVIEW**. Chủ dự án đã cho phép commit/push tài liệu trong yêu cầu thiết lập. Roadmap vẫn ở 14/22; 02M đã nghiệm thu ngoại tuyến và 02N chờ giao.

## Baseline, snapshot và phạm vi

Baseline Ngot là `bb4adb4fa0ab1f5d8e8ed72f2b94eddcbdb822aa`. Snapshot riêng tại `/workspace/Vendor_Scrapper_WORKFLOW.QiEUau` gồm worktree.tgz, baseline.bundle, before.sha256 và thư mục restore. Đã giải nén, đối chiếu 466 file và xác minh Git bundle chứa lịch sử dẫn tới baseline.

Hồ sơ trước đây tổng hợp theo nhóm đến 02N. AI mới còn cần danh sách 22 Task, quy tắc chuyển trạng thái và mẫu báo cáo dùng chung. Tên và thứ tự các mốc được lấy từ [trích đoạn đề bài Task 02A](evidence_multi_ai_workflow/roadmap_source.md).

## Tài liệu và cách sử dụng

- Bắt đầu bằng [AGENTS](../AGENTS.md) và [prompt tiếp nhận](../HANDOVER/AI_BOOTSTRAP.md).
- Đối chiếu [mục tiêu](../HANDOVER/PROJECT_OBJECTIVES.md), [roadmap](../HANDOVER/MASTER_ROADMAP.md), [registry](../HANDOVER/TASK_REGISTRY.json) và [tiến độ](../HANDOVER/CURRENT_PROGRESS.md).
- Tra [quyết định](../HANDOVER/TECHNICAL_DECISIONS.md), [vấn đề mở](../HANDOVER/KNOWN_ISSUES.md), [đầu vào riêng](../HANDOVER/ENVIRONMENT_SETUP.md) và [ngữ cảnh kế tiếp](../HANDOVER/NEXT_TASK_CONTEXT.md).
- Khi có nhiệm vụ, dùng [quy trình](../HANDOVER/TASK_WORKFLOW.md) và [mẫu báo cáo](../HANDOVER/REPORT_TEMPLATE.md). Sau khi bàn giao AWAITING_REVIEW, chờ quyết định của chủ dự án.

## Kiểm định và tái hiện

[Bằng chứng kiểm định](evidence_multi_ai_workflow/verification.json) ghi kết quả và danh sách tham chiếu lịch sử. PASS cho 22 ID theo đúng thứ tự, 14 ACCEPTED, 8 PLANNED và 74 liên kết nội bộ của bộ tài liệu quản trị. Trong 509 liên kết nội bộ đã rà toàn repo, 30 lượt tham chiếu lịch sử trỏ ra ngoài cây Git hiện tại (KNOWN ISSUE). Đích URL ngoài và vị trí dòng lịch sử là UNKNOWN. Đã so byte 459 file hiện hữu ngoài hồ sơ cần sửa, gồm source, dữ liệu và checkpoint. Manifest 9.310 query giữ nguyên SHA-256, tổng lịch sử vẫn có 14.711 dòng.

Tái hiện bằng cách đối chiếu từng ID, tên và phạm vi trong TASK_REGISTRY.json với MASTER_ROADMAP.md và trích đoạn đề bài 02A. Dùng `git diff --name-status bb4adb4..HEAD` tại commit thiết lập để kiểm phạm vi. Kiểm tra lại byte của dữ liệu ngoài Git bằng before.sha256 trong snapshot riêng. Hồi quy nghiệp vụ và benchmark không áp dụng cho thay đổi tài liệu này. Kết quả chạy nghiệp vụ gần nhất thuộc [02M](TASK_02M_WORKER_BROWSER_RECOVERY.md); Google Maps thật chưa nghiệm thu.

Commit thiết lập có tiêu đề `docs: establish multi-AI project workflow and handover protocol`. Đọc SHA của chính commit tạo báo cáo bằng `git log -1 --format=%H --diff-filter=A -- upgrade_tasks/MULTI_AI_WORKFLOW_SETUP.md`. Đối chiếu với `git ls-remote --heads origin Ngot` ngay sau push. SHA đã xác minh được bàn giao trong phản hồi đồng bộ.
