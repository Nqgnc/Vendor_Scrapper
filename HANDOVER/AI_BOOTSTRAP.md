# Prompt tiếp nhận dùng chung

> Tôi đang tiếp nhận Nqgnc/Vendor_Scrapper trên nhánh Ngot. Hãy đọc AGENTS.md, đối chiếu trạng thái Git và báo lại baseline, Task gần nhất đã nghiệm thu, phạm vi nghiệm thu và Task tôi thực sự giao. Đọc hồ sơ và bằng chứng trong repo. Chỉ bắt đầu khi đã xác định đúng Task và tạo snapshot có thể khôi phục. Nếu đây chỉ là yêu cầu tiếp nhận, hãy dừng sau khi tóm tắt trạng thái.

Từ gốc repo, dùng `git status --short --branch`, `git remote get-url origin`, `git rev-parse HEAD` và `git ls-remote --heads origin Ngot main`. Phân biệt baseline nghiệp vụ POST_02M với các commit tài liệu đến sau. Dùng `git merge-base --is-ancestor <baseline> HEAD` để kiểm tra lịch sử.

1. Đọc [quy tắc chung](../AGENTS.md), [tiến độ](CURRENT_PROGRESS.md), [registry](TASK_REGISTRY.json) và [roadmap](MASTER_ROADMAP.md).
2. Đọc [mục tiêu](PROJECT_OBJECTIVES.md), [quyết định](TECHNICAL_DECISIONS.md), [giới hạn](KNOWN_ISSUES.md) và [ngữ cảnh kế tiếp](NEXT_TASK_CONTEXT.md). Mở báo cáo gốc của Task liên quan.
3. Kiểm kê đầu vào theo [thiết lập môi trường](ENVIRONMENT_SETUP.md). Bản clone có thể thiếu dữ liệu lịch sử và trạng thái vận hành.
4. Thực hiện theo [quy trình](TASK_WORKFLOW.md) và [mẫu báo cáo](REPORT_TEMPLATE.md). Ghi chênh lệch hoặc thiếu bằng chứng vào báo cáo bàn giao.

Nếu được giao vai trò quản lý kỹ thuật (TPM), tiếp tục với [hồ sơ tiếp nhận TPM](TECHNICAL_MANAGER_BOOTSTRAP.md).
